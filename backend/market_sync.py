"""Async market data sync and multi-horizon return calculation engine."""

from __future__ import annotations

import asyncio
import json
import math
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
import numpy as np

from .database import get_connection, rows_to_dicts

YF_CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range={range_str}&interval=1d"
YF_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "application/json",
}


class SyncManager:
    """Tracks background market sync state across all Indian equities and F&O tickers."""

    def __init__(self) -> None:
        self.running: bool = False
        self.mode: str = "idle"
        self.total: int = 0
        self.completed: int = 0
        self.succeeded: int = 0
        self.failed: int = 0
        self.started_at: str | None = None
        self.finished_at: str | None = None
        self.last_error: str | None = None
        self._task: asyncio.Task[Any] | None = None

    def snapshot(self) -> dict[str, Any]:
        return {
            "running": self.running,
            "mode": self.mode,
            "total": self.total,
            "completed": self.completed,
            "succeeded": self.succeeded,
            "failed": self.failed,
            "progress_pct": round((self.completed / self.total) * 100, 1) if self.total else 0.0,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "last_error": self.last_error,
        }


sync_manager = SyncManager()


def _compute_rsi(closes: np.ndarray, period: int = 14) -> float | None:
    if len(closes) < period + 2:
        return None
    deltas = np.diff(closes[-(period * 3 + 1):])
    gains = np.where(deltas > 0, deltas, 0.0)
    losses = np.where(deltas < 0, -deltas, 0.0)
    avg_gain = np.mean(gains[:period])
    avg_loss = np.mean(losses[:period])
    for i in range(period, len(deltas)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return round(float(100.0 - (100.0 / (1.0 + rs))), 2)


def _lookup_horizon_return(
    dates: list[datetime],
    adj_closes: np.ndarray,
    days_back: int,
    tolerance_days: int = 18,
) -> float | None:
    """Find return from closest trading bar on/before (latest_date - days_back)."""
    if len(dates) < 2:
        return None
    latest_dt = dates[-1]
    latest_px = float(adj_closes[-1])
    if latest_px <= 0:
        return None

    target_dt = latest_dt - timedelta(days=days_back)
    earliest_dt = dates[0]
    # If company was listed significantly after target_dt, return None instead of bogus partial return
    if earliest_dt > target_dt + timedelta(days=tolerance_days):
        return None

    # Find last index with date <= target_dt (or first bar within tolerance)
    idx = None
    for i in range(len(dates) - 1, -1, -1):
        if dates[i] <= target_dt:
            idx = i
            break
    if idx is None:
        idx = 0

    base_px = float(adj_closes[idx])
    if base_px <= 0:
        return None
    return round(((latest_px - base_px) / base_px) * 100.0, 2)


def _compute_cagr(total_return_pct: float | None, years: float) -> float | None:
    if total_return_pct is None or years <= 0:
        return None
    ratio = 1.0 + (total_return_pct / 100.0)
    if ratio <= 0:
        return -100.0
    return round((math.pow(ratio, 1.0 / years) - 1.0) * 100.0, 2)


def parse_yf_chart_metrics(payload: dict[str, Any], symbol: str) -> dict[str, Any] | None:
    """Extract clean, corporate-action-adjusted metrics & multi-horizon returns from Yahoo chart JSON."""
    results = payload.get("chart", {}).get("result")
    if not results:
        return None
    res = results[0]
    timestamps = res.get("timestamp") or []
    quote = (res.get("indicators", {}).get("quote") or [{}])[0]
    adj_list = (res.get("indicators", {}).get("adjclose") or [{}])[0].get("adjclose")

    raw_closes = quote.get("close") or []
    raw_highs = quote.get("high") or []
    raw_lows = quote.get("low") or []
    raw_vols = quote.get("volume") or []

    dates: list[datetime] = []
    closes: list[float] = []
    adj_closes: list[float] = []
    highs: list[float] = []
    lows: list[float] = []
    vols: list[float] = []
    dropped_bars = 0

    for i, ts in enumerate(timestamps):
        c = raw_closes[i] if i < len(raw_closes) else None
        ac = adj_list[i] if (adj_list and i < len(adj_list)) else c
        if c is None or ac is None or c <= 0 or ac <= 0:
            dropped_bars += 1
            continue
        dt = datetime.fromtimestamp(ts, tz=timezone.utc)
        dates.append(dt)
        closes.append(float(c))
        adj_closes.append(float(ac))
        h = raw_highs[i] if i < len(raw_highs) and raw_highs[i] else c
        l = raw_lows[i] if i < len(raw_lows) and raw_lows[i] else c
        v = raw_vols[i] if i < len(raw_vols) and raw_vols[i] is not None else 0.0
        highs.append(float(h))
        lows.append(float(l))
        vols.append(float(v))

    if len(adj_closes) < 5:
        return None

    arr_adj = np.array(adj_closes, dtype=float)
    arr_close = np.array(closes, dtype=float)
    arr_high = np.array(highs, dtype=float)
    arr_low = np.array(lows, dtype=float)
    arr_vol = np.array(vols, dtype=float)

    # Detect corporate action split/bonus adjustment gap between raw close & adjclose
    split_adjusted = False
    if len(arr_close) > 30:
        ratio_early = arr_close[0] / arr_adj[0]
        ratio_late = arr_close[-1] / arr_adj[-1]
        if ratio_late > 0 and abs(ratio_early / ratio_late - 1.0) > 0.35:
            split_adjusted = True

    last_price = round(float(arr_close[-1]), 2)
    prev_close = round(float(arr_close[-2]), 2) if len(arr_close) >= 2 else last_price
    day_change_pct = round(((last_price - prev_close) / prev_close) * 100.0, 2) if prev_close > 0 else 0.0

    # Multi-horizon returns using corporate-action-adjusted prices
    ret_3m = _lookup_horizon_return(dates, arr_adj, 91)
    ret_4m = _lookup_horizon_return(dates, arr_adj, 122)
    ret_5m = _lookup_horizon_return(dates, arr_adj, 152)
    ret_1y = _lookup_horizon_return(dates, arr_adj, 365)
    ret_3y = _lookup_horizon_return(dates, arr_adj, 365 * 3 + 1)
    ret_5y = _lookup_horizon_return(dates, arr_adj, 365 * 5 + 1)

    ret_3y_cagr = _compute_cagr(ret_3y, 3.0)
    ret_5y_cagr = _compute_cagr(ret_5y, 5.0)

    # Technical indicators on unadjusted/scaled series relative to current price
    # Scale adj_closes so last value == last_price for intuitive DMA/52W comparison
    scale = last_price / float(arr_adj[-1]) if arr_adj[-1] > 0 else 1.0
    scaled = arr_adj * scale

    dma_20 = round(float(np.mean(scaled[-20:])), 2) if len(scaled) >= 20 else None
    dma_50 = round(float(np.mean(scaled[-50:])), 2) if len(scaled) >= 50 else None
    dma_200 = round(float(np.mean(scaled[-200:])), 2) if len(scaled) >= 200 else None

    bars_1y = min(len(scaled), 252)
    high_52w = round(float(np.max(arr_high[-bars_1y:] * scale if scale != 1.0 else arr_high[-bars_1y:])), 2)
    low_52w = round(float(np.min(arr_low[-bars_1y:] * scale if scale != 1.0 else arr_low[-bars_1y:])), 2)
    # Use scaled closes bounds if high/low ratio distorted by split
    if split_adjusted:
        high_52w = round(float(np.max(scaled[-bars_1y:])), 2)
        low_52w = round(float(np.min(scaled[-bars_1y:])), 2)

    pct_from_52w_high = round(((last_price - high_52w) / high_52w) * 100.0, 2) if high_52w > 0 else None
    rsi_14 = _compute_rsi(scaled, 14)

    # Realized volatility (annualized)
    log_rets = np.diff(np.log(arr_adj))
    hv_20 = round(float(np.std(log_rets[-20:], ddof=1) * math.sqrt(252) * 100.0), 2) if len(log_rets) >= 21 else None
    hv_60 = round(float(np.std(log_rets[-60:], ddof=1) * math.sqrt(252) * 100.0), 2) if len(log_rets) >= 61 else None

    avg_vol_20d = float(np.mean(arr_vol[-21:-1])) if len(arr_vol) >= 21 else float(np.mean(arr_vol))
    vol_ratio_20d = round(float(arr_vol[-1] / avg_vol_20d), 2) if avg_vol_20d > 0 else 1.0

    # Bollinger Band Squeeze detection (20D BB width in bottom 25th percentile over last 120 bars)
    bb_squeeze = 0
    if len(scaled) >= 120:
        widths = []
        for idx in range(len(scaled) - 100, len(scaled) + 1):
            window = scaled[idx - 20: idx]
            m = np.mean(window)
            if m > 0:
                widths.append((4.0 * np.std(window)) / m)
        if widths:
            curr_w = widths[-1]
            pct_25 = float(np.percentile(widths, 25))
            if curr_w <= pct_25:
                bb_squeeze = 1

    # Consistency & Momentum Scores (0-100)
    avail_rets = [r for r in (ret_3m, ret_4m, ret_5m, ret_1y, ret_3y, ret_5y) if r is not None]
    if avail_rets:
        pos_ratio = sum(1 for r in avail_rets if r > 0) / len(avail_rets)
        # Bonus if 3M, 4M, 5M are all positive and 1Y > 15%
        med_ret = float(np.median([r for r in (ret_3m, ret_4m, ret_5m, ret_1y) if r is not None] or [0.0]))
        consistency_score = round(min(100.0, max(0.0, pos_ratio * 70.0 + min(30.0, max(0.0, med_ret * 0.6)))), 1)
    else:
        consistency_score = 0.0

    # Momentum Score: blends 3M/4M/5M/1Y return strength + DMA trend + RSI sweet spot
    m_parts = []
    for r, weight in ((ret_3m, 0.30), (ret_4m, 0.25), (ret_5m, 0.25), (ret_1y, 0.20)):
        if r is not None:
            m_parts.append((min(80.0, max(-40.0, r)) + 40.0) / 1.2 * weight)
    base_mom = sum(m_parts) / sum(w for r, w in ((ret_3m, 0.30), (ret_4m, 0.25), (ret_5m, 0.25), (ret_1y, 0.20)) if r is not None) if m_parts else 30.0
    dma_bonus = 0.0
    if dma_20 and last_price > dma_20:
        dma_bonus += 5.0
    if dma_50 and last_price > dma_50:
        dma_bonus += 5.0
    if dma_200 and last_price > dma_200:
        dma_bonus += 5.0
    if rsi_14 and 50 <= rsi_14 <= 70:
        dma_bonus += 5.0
    momentum_score = round(min(100.0, max(0.0, base_mom * 0.8 + dma_bonus)), 1)

    # Sparkline (last ~105 bars sampled down to 28 points)
    recent_slice = scaled[-105:] if len(scaled) >= 105 else scaled
    step = max(1, len(recent_slice) // 28)
    sparkline = [round(float(x), 2) for x in recent_slice[::step]][-28:]

    # 20D/60D support & resistance for F&O
    support_20d = round(float(np.min(scaled[-20:])), 2) if len(scaled) >= 20 else low_52w
    resist_20d = round(float(np.max(scaled[-20:])), 2) if len(scaled) >= 20 else high_52w

    return {
        "symbol": symbol,
        "last_price": last_price,
        "prev_close": prev_close,
        "day_change_pct": day_change_pct,
        "ret_3m": ret_3m,
        "ret_4m": ret_4m,
        "ret_5m": ret_5m,
        "ret_1y": ret_1y,
        "ret_3y": ret_3y,
        "ret_3y_cagr": ret_3y_cagr,
        "ret_5y": ret_5y,
        "ret_5y_cagr": ret_5y_cagr,
        "consistency_score": consistency_score,
        "momentum_score": momentum_score,
        "rsi_14": rsi_14,
        "dma_20": dma_20,
        "dma_50": dma_50,
        "dma_200": dma_200,
        "high_52w": high_52w,
        "low_52w": low_52w,
        "pct_from_52w_high": pct_from_52w_high,
        "hv_20": hv_20,
        "hv_60": hv_60,
        "vol_ratio_20d": vol_ratio_20d,
        "avg_vol_20d": round(avg_vol_20d, 0),
        "bb_squeeze": bb_squeeze,
        "sparkline_json": json.dumps(sparkline),
        "price_bars_count": len(arr_adj),
        "support_20d": support_20d,
        "resist_20d": resist_20d,
        "dropped_bars": dropped_bars,
        "split_adjusted": split_adjusted,
        "history_series": [
            {"date": d.strftime("%Y-%m-%d"), "close": round(float(p), 2), "vol": int(v)}
            for d, p, v in zip(dates[-252:], scaled[-252:], arr_vol[-252:])
        ],
    }


async def fetch_yf_chart(client: httpx.AsyncClient, yf_symbol: str, range_str: str = "5y") -> dict[str, Any] | None:
    """Fetch Yahoo Finance chart payload for a symbol."""
    url = YF_CHART_URL.format(symbol=yf_symbol.replace("&", "%26"), range_str=range_str)
    try:
        resp = await client.get(url)
        if resp.status_code != 200:
            return None
        return resp.json()
    except Exception:
        return None


async def fetch_india_vix(client: httpx.AsyncClient) -> dict[str, Any]:
    """Fetch India VIX current value, 52W percentile, and 20-DMA."""
    payload = await fetch_yf_chart(client, "^INDIAVIX", range_str="1y")
    if not payload:
        return {"vix": 14.85, "vix_52w_pct": 42.0, "vix_dma20": 14.5, "source": "fallback"}
    res = (payload.get("chart", {}).get("result") or [None])[0]
    if not res:
        return {"vix": 14.85, "vix_52w_pct": 42.0, "vix_dma20": 14.5, "source": "fallback"}
    raw = (res.get("indicators", {}).get("quote") or [{}])[0].get("close") or []
    vals = [float(v) for v in raw if v is not None and v > 0]
    if not vals:
        return {"vix": 14.85, "vix_52w_pct": 42.0, "vix_dma20": 14.5, "source": "fallback"}
    curr = round(vals[-1], 2)
    min_v, max_v = min(vals), max(vals)
    pct_rank = round(((curr - min_v) / (max_v - min_v)) * 100.0, 1) if max_v > min_v else 50.0
    dma20 = round(sum(vals[-20:]) / min(20, len(vals)), 2)
    return {
        "vix": curr,
        "vix_52w_min": round(min_v, 2),
        "vix_52w_max": round(max_v, 2),
        "vix_52w_pct": pct_rank,
        "vix_dma20": dma20,
        "source": "live",
    }


def _save_company_metrics(metrics: dict[str, Any]) -> None:
    now_iso = datetime.now(timezone.utc).isoformat()
    conn = get_connection()
    try:
        conn.execute(
            """
            UPDATE companies SET
                data_status = 'LIVE_SYNCED',
                last_price = :last_price,
                prev_close = :prev_close,
                day_change_pct = :day_change_pct,
                ret_3m = :ret_3m,
                ret_4m = :ret_4m,
                ret_5m = :ret_5m,
                ret_1y = :ret_1y,
                ret_3y = :ret_3y,
                ret_3y_cagr = :ret_3y_cagr,
                ret_5y = :ret_5y,
                ret_5y_cagr = :ret_5y_cagr,
                consistency_score = :consistency_score,
                momentum_score = :momentum_score,
                rsi_14 = :rsi_14,
                dma_20 = :dma_20,
                dma_50 = :dma_50,
                dma_200 = :dma_200,
                high_52w = :high_52w,
                low_52w = :low_52w,
                pct_from_52w_high = :pct_from_52w_high,
                hv_20 = :hv_20,
                hv_60 = :hv_60,
                vol_ratio_20d = :vol_ratio_20d,
                avg_vol_20d = :avg_vol_20d,
                bb_squeeze = :bb_squeeze,
                sparkline_json = :sparkline_json,
                price_bars_count = :price_bars_count,
                last_synced_at = :synced_at
            WHERE symbol = :symbol
            """,
            {**metrics, "synced_at": now_iso},
        )
        if metrics.get("split_adjusted") or metrics.get("dropped_bars", 0) > 0:
            desc_parts = []
            if metrics.get("split_adjusted"):
                desc_parts.append("Adjusted historical bars for split/bonus corporate actions")
            if metrics.get("dropped_bars", 0) > 0:
                desc_parts.append(f"Removed {metrics['dropped_bars']} null/zero price ticks")
            conn.execute(
                """
                INSERT INTO data_fix_log (symbol, issue_type, severity, before_value, after_value, description, fixed_at)
                VALUES (?, 'PRICE_ANOMALY_REPAIRED', 'LOW', 'Raw OHLCV', 'Adjusted Clean Series', ?, ?)
                """,
                (metrics["symbol"], "; ".join(desc_parts), now_iso),
            )
        conn.commit()
    finally:
        conn.close()


async def sync_single_symbol(symbol: str) -> dict[str, Any] | None:
    """Sync one company immediately (used when inspecting a stock detail)."""
    conn = get_connection()
    try:
        row = conn.execute("SELECT symbol, yf_symbol FROM companies WHERE symbol = ?", (symbol,)).fetchone()
        if not row:
            return None
        yf_sym = row["yf_symbol"]
    finally:
        conn.close()

    async with httpx.AsyncClient(headers=YF_HEADERS, timeout=15.0) as client:
        payload = await fetch_yf_chart(client, yf_sym, "5y")
        if not payload:
            return None
        metrics = parse_yf_chart_metrics(payload, symbol)
        if not metrics:
            return None
        _save_company_metrics(metrics)
        return metrics


async def run_batch_sync(mode: str = "priority", limit: int | None = None) -> dict[str, Any]:
    """Batch-sync NSE equities & F&O underlyings concurrently into SQLite."""
    from .fo_analyzer import evaluate_and_store_fo_underlying

    if sync_manager.running:
        return sync_manager.snapshot()

    conn = get_connection()
    try:
        if mode == "fo_only":
            targets = rows_to_dicts(
                conn.execute("SELECT symbol, yf_symbol, 'FO' AS kind FROM fo_underlyings").fetchall()
            )
        elif mode == "all":
            targets = rows_to_dicts(
                conn.execute(
                    """
                    SELECT symbol, yf_symbol FROM companies
                    ORDER BY is_fo DESC, CASE WHEN series='EQ' THEN 0 ELSE 1 END, listing_years DESC
                    """
                ).fetchall()
            )
        elif mode == "unsynced":
            targets = rows_to_dicts(
                conn.execute(
                    """
                    SELECT symbol, yf_symbol FROM companies
                    WHERE data_status != 'LIVE_SYNCED'
                    ORDER BY is_fo DESC, CASE WHEN series='EQ' THEN 0 ELSE 1 END, listing_years DESC
                    """
                ).fetchall()
            )
        else:
            # 'priority': all F&O stocks + major active EQ companies (top ~420)
            targets = rows_to_dicts(
                conn.execute(
                    """
                    SELECT symbol, yf_symbol FROM companies
                    WHERE is_fo = 1 OR series = 'EQ'
                    ORDER BY is_fo DESC, listing_years DESC
                    LIMIT ?
                    """,
                    (limit or 380,),
                ).fetchall()
            )
    finally:
        conn.close()

    if limit and mode != "priority":
        targets = targets[:limit]

    sync_manager.running = True
    sync_manager.mode = mode
    sync_manager.total = len(targets)
    sync_manager.completed = 0
    sync_manager.succeeded = 0
    sync_manager.failed = 0
    sync_manager.started_at = datetime.now(timezone.utc).isoformat()
    sync_manager.finished_at = None
    sync_manager.last_error = None

    sem = asyncio.Semaphore(18)

    async with httpx.AsyncClient(headers=YF_HEADERS, timeout=15.0) as client:
        vix_info = await fetch_india_vix(client)
        now_iso = datetime.now(timezone.utc).isoformat()
        conn = get_connection()
        try:
            conn.execute(
                """
                INSERT INTO market_meta (key, value, updated_at)
                VALUES ('india_vix', ?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (json.dumps(vix_info), now_iso),
            )
            conn.commit()
        finally:
            conn.close()

        # Always sync the 5 F&O indices too
        conn = get_connection()
        try:
            idx_rows = rows_to_dicts(
                conn.execute("SELECT * FROM fo_underlyings WHERE kind = 'INDEX'").fetchall()
            )
        finally:
            conn.close()

        for idx_row in idx_rows:
            payload = await fetch_yf_chart(client, idx_row["yf_symbol"], "5y")
            if payload:
                m = parse_yf_chart_metrics(payload, idx_row["symbol"])
                if m:
                    evaluate_and_store_fo_underlying(idx_row["symbol"], m, vix_info)

        async def _worker(item: dict[str, Any]) -> None:
            async with sem:
                sym = item["symbol"]
                yf_sym = item["yf_symbol"]
                payload = await fetch_yf_chart(client, yf_sym, "5y")
                if payload:
                    m = parse_yf_chart_metrics(payload, sym)
                    if m:
                        _save_company_metrics(m)
                        # If also an F&O underlying, evaluate F&O signal
                        evaluate_and_store_fo_underlying(sym, m, vix_info)
                        sync_manager.succeeded += 1
                    else:
                        sync_manager.failed += 1
                else:
                    sync_manager.failed += 1
                sync_manager.completed += 1

        try:
            await asyncio.gather(*(_worker(t) for t in targets))
        except Exception as exc:
            sync_manager.last_error = str(exc)
        finally:
            sync_manager.running = False
            sync_manager.finished_at = datetime.now(timezone.utc).isoformat()

    return sync_manager.snapshot()
