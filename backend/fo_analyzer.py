"""F&O Trend, Volatility Regime, Expiry Timing, and Strategy Analyzer."""

from __future__ import annotations

import calendar
import json
from datetime import date, datetime, timedelta, timezone
from typing import Any

from .database import get_connection


def _last_weekday_of_month(year: int, month: int, weekday: int) -> date:
    """Return last occurrence of weekday (0=Mon..6=Sun) in given month."""
    last_day = calendar.monthrange(year, month)[1]
    dt = date(year, month, last_day)
    while dt.weekday() != weekday:
        dt -= timedelta(days=1)
    return dt


def get_expiry_calendar(ref_date: date | None = None) -> dict[str, Any]:
    """Compute upcoming NSE weekly & monthly F&O expiry cycle and theta/gamma window."""
    today = ref_date or datetime.now(timezone.utc).date()

    # NSE Monthly expiry (last Tuesday of the month; we also display Thursday reference)
    monthly_exp = _last_weekday_of_month(today.year, today.month, 1)  # Tuesday=1
    if monthly_exp < today:
        nxt_month = today.month + 1 if today.month < 12 else 1
        nxt_year = today.year if today.month < 12 else today.year + 1
        monthly_exp = _last_weekday_of_month(nxt_year, nxt_month, 1)

    dte_monthly = (monthly_exp - today).days

    # Weekly Nifty expiry (next Tuesday on or after today)
    days_to_tue = (1 - today.weekday()) % 7
    weekly_exp = today + timedelta(days=days_to_tue)
    dte_weekly = (weekly_exp - today).days

    if dte_monthly <= 4:
        cycle_phase = "ROLLOVER & GAMMA EXPIRY WEEK"
        cycle_advice = (
            "Final 4 days to monthly expiry: avoid naked far-OTM option buying due to steep theta decay; "
            "monitor rollover cost and spreads for next-month series."
        )
    elif dte_monthly <= 11:
        cycle_phase = "THETA ACCELERATION WINDOW"
        cycle_advice = (
            "Sweet spot for defined-risk credit spreads (Iron Condor / Bull Put / Bear Call) when VIX is elevated; "
            "directional buyers should prefer ITM/ATM debit spreads."
        )
    elif dte_monthly <= 20:
        cycle_phase = "MID-CYCLE TREND WINDOW"
        cycle_advice = (
            "Balanced gamma & moderate theta: ideal for swing directional debit spreads and trend-following futures + hedge."
        )
    else:
        cycle_phase = "EARLY MONTHLY CYCLE"
        cycle_advice = (
            "Fresh monthly series with 20+ DTE: low daily theta erosion favors directional option buyers and positional breakouts."
        )

    return {
        "today": today.isoformat(),
        "next_weekly_expiry": weekly_exp.isoformat(),
        "dte_weekly": dte_weekly,
        "next_monthly_expiry": monthly_exp.isoformat(),
        "dte_monthly": dte_monthly,
        "cycle_phase": cycle_phase,
        "cycle_advice": cycle_advice,
    }


def _infer_strike_step(symbol: str, spot: float, default_step: float = 10.0) -> float:
    if symbol == "NIFTY":
        return 50.0
    if symbol in {"BANKNIFTY", "NIFTYNXT50"}:
        return 100.0
    if symbol == "FINNIFTY":
        return 50.0
    if symbol == "MIDCPNIFTY":
        return 25.0
    if spot < 150:
        return 2.5
    if spot < 400:
        return 5.0
    if spot < 1000:
        return 10.0
    if spot < 2500:
        return 20.0
    if spot < 6000:
        return 50.0
    return 100.0 or default_step


def _round_strike(price: float, step: float) -> float:
    if step <= 0:
        return round(price, 1)
    return round(round(price / step) * step, 2)


def evaluate_fo_signal(
    symbol: str,
    lot_size: int,
    metrics: dict[str, Any],
    vix_info: dict[str, Any],
    default_step: float = 10.0,
) -> dict[str, Any]:
    """Compute F&O trend regime, volatility edge, entry timing verdict, and strategy suggestion."""
    spot = float(metrics.get("last_price") or 0.0)
    dma20 = metrics.get("dma_20")
    dma50 = metrics.get("dma_50")
    dma200 = metrics.get("dma_200")
    rsi = metrics.get("rsi_14") or 50.0
    ret_3m = metrics.get("ret_3m") or 0.0
    ret_4m = metrics.get("ret_4m") or 0.0
    ret_5m = metrics.get("ret_5m") or 0.0
    hv_20 = metrics.get("hv_20") or 20.0
    hv_60 = metrics.get("hv_60") or hv_20
    vol_ratio = metrics.get("vol_ratio_20d") or 1.0
    bb_squeeze = int(metrics.get("bb_squeeze") or 0)
    vix = float(vix_info.get("vix") or 14.85)
    iv_hv_spread = round(vix - hv_20, 2)

    support = float(metrics.get("support_20d") or (spot * 0.95))
    resist = float(metrics.get("resist_20d") or (spot * 1.05))
    step = _infer_strike_step(symbol, spot, default_step)
    atm = _round_strike(spot, step)

    # 1. Trend scoring (-4 to +4)
    trend_pts = 0
    if dma20 and spot > dma20:
        trend_pts += 1
    elif dma20 and spot < dma20:
        trend_pts -= 1

    if dma50 and spot > dma50:
        trend_pts += 1
    elif dma50 and spot < dma50:
        trend_pts -= 1

    if dma200 and spot > dma200:
        trend_pts += 1
    elif dma200 and spot < dma200:
        trend_pts -= 1

    if ret_3m > 5 and ret_5m > 5:
        trend_pts += 1
    elif ret_3m < -5 and ret_5m < -5:
        trend_pts -= 1

    if trend_pts >= 3 and rsi >= 52:
        trend_regime = "STRONG_BULLISH"
    elif trend_pts >= 1:
        trend_regime = "MILD_BULLISH"
    elif trend_pts <= -3 and rsi <= 48:
        trend_regime = "STRONG_BEARISH"
    elif trend_pts <= -1:
        trend_regime = "MILD_BEARISH"
    else:
        trend_regime = "SIDEWAYS_RANGE"

    # Distance from 20-DMA to detect overextension
    dist_dma20 = ((spot - dma20) / dma20 * 100.0) if (dma20 and dma20 > 0) else 0.0

    # 2. Entry Timing & Strategy Selection
    expiry_cal = get_expiry_calendar()
    dte = expiry_cal["dte_monthly"]
    rationale: list[str] = []

    if bb_squeeze == 1 and hv_20 <= hv_60 * 0.92:
        timing_verdict = "BREAKOUT SQUEEZE WATCH"
        timing_score = 82.0
        strategy_direction = "VOLATILITY_BREAKOUT"
        if trend_pts >= 1:
            recommended_strategy = f"Bull Call Spread ({atm} CE Buy / {_round_strike(atm + 2 * step, step)} CE Sell)"
        elif trend_pts <= -1:
            recommended_strategy = f"Bear Put Spread ({atm} PE Buy / {_round_strike(atm - 2 * step, step)} PE Sell)"
        else:
            recommended_strategy = f"Long Strangle ({_round_strike(atm + step, step)} CE + {_round_strike(atm - step, step)} PE)"
        rationale.append("20-day Bollinger Band width is compressed in bottom quartile — volatility expansion ahead.")
    elif trend_regime in {"STRONG_BULLISH", "MILD_BULLISH"}:
        if rsi > 74 or dist_dma20 > 9.5:
            timing_verdict = "WAIT FOR PULLBACK"
            timing_score = 56.0
            strategy_direction = "BULLISH"
            pullback_zone = round(dma20 or spot * 0.96, 1)
            recommended_strategy = f"Wait for Dip near {pullback_zone}, then Bull Call Spread ({atm} CE / {_round_strike(atm + 2 * step, step)} CE)"
            rationale.append(f"Overextended (+{dist_dma20:.1f}% above 20-DMA, RSI {rsi:.1f}) — chasing fresh longs carries mean-reversion risk.")
        elif 46 <= rsi <= 68 and -1.5 <= dist_dma20 <= 5.5:
            timing_verdict = "PRIME ENTRY WINDOW"
            timing_score = 88.0 if vol_ratio >= 1.1 else 81.0
            strategy_direction = "BULLISH"
            if vix >= 16.5 or iv_hv_spread > 2.0:
                recommended_strategy = f"Bull Put Credit Spread ({_round_strike(atm - step, step)} PE Sell / {_round_strike(atm - 3 * step, step)} PE Buy)"
                rationale.append(f"Elevated VIX ({vix:.2f}) favors defined-risk bullish credit spreads capturing theta.")
            else:
                recommended_strategy = f"Bull Call Spread ({atm} CE Buy / {_round_strike(atm + 2 * step, step)} CE Sell)"
                rationale.append(f"Controlled volatility (VIX {vix:.2f}, HV20 {hv_20:.1f}%) favors debit call spread.")
            rationale.append(f"Price sits cleanly near 20-DMA trend support with healthy RSI ({rsi:.1f}).")
        else:
            timing_verdict = "TREND CONTINUATION"
            timing_score = 72.0
            strategy_direction = "BULLISH"
            recommended_strategy = f"Covered / Bull Call Spread ({atm} CE Buy / {_round_strike(atm + 2 * step, step)} CE Sell)"
            rationale.append("Multi-horizon trend (3M/5M) remains constructive above key moving averages.")
    elif trend_regime in {"STRONG_BEARISH", "MILD_BEARISH"}:
        if rsi < 28 or dist_dma20 < -9.5:
            timing_verdict = "OVERSOLD — AVOID FRESH SHORTS"
            timing_score = 48.0
            strategy_direction = "BEARISH"
            recommended_strategy = f"Wait for Relief Bounce to {round(dma20 or spot * 1.03, 1)} before Bear Put Spread"
            rationale.append(f"Deeply oversold (RSI {rsi:.1f}, {dist_dma20:.1f}% below 20-DMA); sharp short-covering bounce possible.")
        else:
            timing_verdict = "BEARISH ENTRY WINDOW"
            timing_score = 76.0
            strategy_direction = "BEARISH"
            if vix >= 16.5:
                recommended_strategy = f"Bear Call Credit Spread ({_round_strike(atm + step, step)} CE Sell / {_round_strike(atm + 3 * step, step)} CE Buy)"
            else:
                recommended_strategy = f"Bear Put Spread ({atm} PE Buy / {_round_strike(atm - 2 * step, step)} PE Sell)"
            rationale.append(f"Price trading below 20/50-DMA structure with weak 3M ({ret_3m:+.1f}%) momentum.")
    else:
        strategy_direction = "NEUTRAL_RANGE"
        if vix >= 14.5 or iv_hv_spread > 0:
            timing_verdict = "PREMIUM HARVEST WINDOW"
            timing_score = 74.0 if dte <= 14 else 66.0
            ce_short = _round_strike(max(resist, atm + 2 * step), step)
            pe_short = _round_strike(min(support, atm - 2 * step), step)
            recommended_strategy = f"Iron Condor (Sell {pe_short} PE & {ce_short} CE with 2-step wings)"
            rationale.append("Range-bound structure with positive theta window favors Iron Condor / hedged credit strategies.")
        else:
            timing_verdict = "CHOPPY — STAY SELECTIVE"
            timing_score = 45.0
            recommended_strategy = "No directional F&O trade; wait for breakout above resistance or breakdown below support."
            rationale.append("Low directional conviction and compressed premiums offer poor risk-reward for naked F&O.")

    if dte <= 4:
        timing_score = round(max(30.0, timing_score - 8.0), 1)
        rationale.append(f"Only {dte} days left in current monthly cycle — prefer next-month expiry for positional trades.")
    else:
        rationale.append(f"{dte} days to monthly expiry ({expiry_cal['cycle_phase'].title()}).")

    if vol_ratio >= 1.35:
        timing_score = round(min(97.0, timing_score + 4.0), 1)
        rationale.append(f"Volume surge ({vol_ratio:.2f}x 20-day avg) confirms institutional participation.")

    return {
        "spot_price": spot,
        "strike_step": step,
        "day_change_pct": metrics.get("day_change_pct"),
        "ret_3m": ret_3m,
        "ret_4m": ret_4m,
        "ret_5m": ret_5m,
        "ret_1y": metrics.get("ret_1y"),
        "rsi_14": rsi,
        "dma_20": dma20,
        "dma_50": dma50,
        "dma_200": dma200,
        "hv_20": hv_20,
        "hv_60": hv_60,
        "india_vix": vix,
        "iv_hv_spread": iv_hv_spread,
        "vol_ratio_20d": vol_ratio,
        "bb_squeeze": bb_squeeze,
        "trend_regime": trend_regime,
        "timing_verdict": timing_verdict,
        "timing_score": round(timing_score, 1),
        "recommended_strategy": recommended_strategy,
        "strategy_direction": strategy_direction,
        "support_level": round(support, 2),
        "resistance_level": round(resist, 2),
        "lot_size": lot_size,
        "contract_notional": round(spot * lot_size, 0),
        "rationale": rationale,
    }


def evaluate_and_store_fo_underlying(symbol: str, metrics: dict[str, Any], vix_info: dict[str, Any]) -> None:
    """Persist evaluated F&O trend & timing analytics if symbol exists in fo_underlyings."""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT symbol, lot_size, strike_step FROM fo_underlyings WHERE symbol = ?",
            (symbol,),
        ).fetchone()
        if not row:
            return
        sig = evaluate_fo_signal(symbol, row["lot_size"], metrics, vix_info, row["strike_step"])
        now_iso = datetime.now(timezone.utc).isoformat()
        conn.execute(
            """
            UPDATE fo_underlyings SET
                strike_step = :strike_step,
                spot_price = :spot_price,
                day_change_pct = :day_change_pct,
                ret_3m = :ret_3m,
                ret_4m = :ret_4m,
                ret_5m = :ret_5m,
                ret_1y = :ret_1y,
                rsi_14 = :rsi_14,
                dma_20 = :dma_20,
                dma_50 = :dma_50,
                dma_200 = :dma_200,
                hv_20 = :hv_20,
                hv_60 = :hv_60,
                india_vix = :india_vix,
                iv_hv_spread = :iv_hv_spread,
                vol_ratio_20d = :vol_ratio_20d,
                bb_squeeze = :bb_squeeze,
                trend_regime = :trend_regime,
                timing_verdict = :timing_verdict,
                timing_score = :timing_score,
                recommended_strategy = :recommended_strategy,
                strategy_direction = :strategy_direction,
                support_level = :support_level,
                resistance_level = :resistance_level,
                rationale_json = :rationale_json,
                last_synced_at = :synced_at
            WHERE symbol = :symbol
            """,
            {
                **sig,
                "symbol": symbol,
                "rationale_json": json.dumps(sig["rationale"]),
                "synced_at": now_iso,
            },
        )
        conn.commit()
    finally:
        conn.close()


def evaluate_oi_and_pcr(
    spot_price: float,
    fut_price_change_pct: float,
    fut_oi_change_pct: float,
    total_call_oi: float,
    total_put_oi: float,
    max_call_oi_strike: float,
    max_put_oi_strike: float,
    india_vix: float = 14.85,
) -> dict[str, Any]:
    """Evaluate live user-supplied Futures OI & Option Chain PCR/Walls into buildup & timing verdict."""
    # Futures Buildup Matrix
    if fut_price_change_pct >= 0 and fut_oi_change_pct >= 0:
        buildup = "LONG_BUILDUP"
        buildup_label = "Long Buildup (Bullish Trend Continuation)"
    elif fut_price_change_pct >= 0 and fut_oi_change_pct < 0:
        buildup = "SHORT_COVERING"
        buildup_label = "Short Covering (Bullish Squeeze / Momentum)"
    elif fut_price_change_pct < 0 and fut_oi_change_pct >= 0:
        buildup = "SHORT_BUILDUP"
        buildup_label = "Short Buildup (Bearish Institutional Pressure)"
    else:
        buildup = "LONG_UNWINDING"
        buildup_label = "Long Unwinding (Profit Booking / Pullback)"

    pcr = round(total_put_oi / total_call_oi, 2) if total_call_oi > 0 else 1.0
    if pcr >= 1.45:
        pcr_regime = "OVERBOUGHT_OR_EXTREME_PUT_SUPPORT"
        pcr_note = "Very high PCR (>=1.45): strong put writing floor, but watch for intraday mean-reversion."
    elif pcr >= 1.1:
        pcr_regime = "BULLISH_SUPPORT"
        pcr_note = "Healthy bullish PCR (1.10–1.44): put writers defending downside."
    elif pcr >= 0.8:
        pcr_regime = "NEUTRAL_BALANCED"
        pcr_note = "Balanced PCR (0.80–1.09): range-bound battle between Call & Put writers."
    elif pcr >= 0.6:
        pcr_regime = "BEARISH_PRESSURE"
        pcr_note = "Low PCR (0.60–0.79): heavy Call writing capping upside rallies."
    else:
        pcr_regime = "OVERSOLD_BOUNCE_ZONE"
        pcr_note = "Extreme low PCR (<0.60): oversold zone — watch for sharp short-covering bounce."

    range_width_pct = (
        round(((max_call_oi_strike - max_put_oi_strike) / spot_price) * 100.0, 2)
        if spot_price > 0 and max_call_oi_strike > max_put_oi_strike
        else 0.0
    )
    midpoint = round((max_call_oi_strike + max_put_oi_strike) / 2.0, 1)

    if buildup in {"LONG_BUILDUP", "SHORT_COVERING"} and pcr >= 1.0:
        action = "Favorable window for Bullish spreads (Bull Call / Bull Put Spread) toward Call OI wall."
    elif buildup == "SHORT_BUILDUP" and pcr < 0.9:
        action = "Bearish flow dominant; favor Bear Put / Bear Call Spreads unless Put OI wall holds."
    elif india_vix >= 15.5 and 0.8 <= pcr <= 1.25:
        action = "Range-bound OI with elevated VIX: Iron Condor / Strangle anchored at Call & Put OI walls."
    else:
        action = "Mixed derivative signals; wait for spot breakout beyond Max Call/Put OI wall before sizing up."

    return {
        "buildup": buildup,
        "buildup_label": buildup_label,
        "pcr": pcr,
        "pcr_regime": pcr_regime,
        "pcr_note": pcr_note,
        "oi_range_low": max_put_oi_strike,
        "oi_range_high": max_call_oi_strike,
        "oi_midpoint_magnet": midpoint,
        "range_width_pct": range_width_pct,
        "combined_action": action,
    }
