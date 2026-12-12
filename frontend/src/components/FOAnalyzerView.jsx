import React, { useEffect, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  Calculator,
  CalendarClock,
  Compass,
  Gauge,
  Search,
  ShieldAlert,
  Target,
  Zap,
} from 'lucide-react';
import { fetchJSON, formatINR, formatPct, pctColorClass } from '../api';

function verdictBadgeClass(verdict) {
  switch (verdict) {
    case 'PRIME ENTRY WINDOW':
      return 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40';
    case 'BREAKOUT SQUEEZE WATCH':
      return 'bg-cyan-500/20 text-cyan-300 border-cyan-500/40';
    case 'TREND CONTINUATION':
      return 'bg-sky-500/20 text-sky-300 border-sky-500/40';
    case 'PREMIUM HARVEST WINDOW':
      return 'bg-amber-500/20 text-amber-300 border-amber-500/40';
    case 'BEARISH ENTRY WINDOW':
      return 'bg-rose-500/20 text-rose-300 border-rose-500/40';
    case 'WAIT FOR PULLBACK':
      return 'bg-orange-500/20 text-orange-300 border-orange-500/40';
    default:
      return 'bg-slate-800 text-slate-300 border-slate-700';
  }
}

function regimeColor(regime) {
  if (!regime) return 'text-slate-400';
  if (regime.includes('BULLISH')) return 'text-emerald-400';
  if (regime.includes('BEARISH')) return 'text-rose-400';
  return 'text-amber-300';
}

export default function FOAnalyzerView({ onSelectCompany, syncTick }) {
  const [dashboard, setDashboard] = useState(null);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [verdictFilter, setVerdictFilter] = useState('ALL');
  const [regimeFilter, setRegimeFilter] = useState('ALL');
  const [sortBy, setSortBy] = useState('timing_score');

  // Interactive OI & PCR Calculator state
  const [oiForm, setOiForm] = useState({
    spot_price: 24650,
    fut_price_change_pct: 0.65,
    fut_oi_change_pct: 4.2,
    total_call_oi: 85000000,
    total_put_oi: 98000000,
    max_call_oi_strike: 25000,
    max_put_oi_strike: 24400,
    india_vix: 14.85,
  });
  const [oiResult, setOiResult] = useState(null);

  useEffect(() => {
    let active = true;
    setLoading(true);
    const params = new URLSearchParams({
      search,
      verdict: verdictFilter,
      regime: regimeFilter,
      sort_by: sortBy,
    });
    fetchJSON(`/api/fo/dashboard?${params.toString()}`)
      .then((res) => {
        if (active) {
          setDashboard(res);
          if (res?.india_vix?.vix) {
            setOiForm((prev) => ({ ...prev, india_vix: res.india_vix.vix }));
          }
        }
      })
      .catch(() => {})
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [search, verdictFilter, regimeFilter, sortBy, syncTick]);

  const handleEvaluateOI = async (e) => {
    e.preventDefault();
    try {
      const res = await fetchJSON('/api/fo/oi-evaluate', {
        method: 'POST',
        body: JSON.stringify({
          spot_price: Number(oiForm.spot_price),
          fut_price_change_pct: Number(oiForm.fut_price_change_pct),
          fut_oi_change_pct: Number(oiForm.fut_oi_change_pct),
          total_call_oi: Number(oiForm.total_call_oi),
          total_put_oi: Number(oiForm.total_put_oi),
          max_call_oi_strike: Number(oiForm.max_call_oi_strike),
          max_put_oi_strike: Number(oiForm.max_put_oi_strike),
          india_vix: Number(oiForm.india_vix),
        }),
      });
      setOiResult(res);
    } catch {
      // handled gracefully
    }
  };

  const vix = dashboard?.india_vix || {};
  const exp = dashboard?.expiry_calendar || {};
  const indices = dashboard?.indices || [];
  const stocks = dashboard?.stocks || [];

  const vixTone =
    (vix.vix || 15) < 13
      ? { label: 'LOW VOLATILITY (Option Buying / Debit Spreads Favored)', color: 'text-cyan-300' }
      : (vix.vix || 15) <= 17.5
      ? { label: 'MODERATE VOLATILITY (Balanced Directional & Spreads)', color: 'text-emerald-300' }
      : { label: 'ELEVATED VOLATILITY (Credit Spreads / Hedged Selling Favored)', color: 'text-amber-300' };

  return (
    <div className="space-y-6">
      {/* Top Regime Banner: India VIX + Expiry Timing Window */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="flex items-start justify-between gap-4">
            <div>
              <div className="text-xs uppercase tracking-wider text-slate-400 font-semibold flex items-center gap-1.5">
                <Gauge className="w-4 h-4 text-indigo-400" /> India VIX &amp; Volatility Regime
              </div>
              <div className="mt-2 flex items-baseline gap-3">
                <span className="text-3xl font-bold font-mono-num text-slate-100">{vix.vix ?? '—'}</span>
                <span className="text-xs font-mono-num text-slate-400">
                  52W Percentile: <strong className="text-slate-200">{vix.vix_52w_pct ?? '—'}%</strong>
                </span>
                {vix.vix_dma20 ? (
                  <span className="text-xs font-mono-num text-slate-400">
                    20-DMA: <strong className="text-slate-200">{vix.vix_dma20}</strong>
                  </span>
                ) : null}
              </div>
              <div className={`mt-2 text-xs font-semibold ${vixTone.color}`}>{vixTone.label}</div>
            </div>
            <span className="text-[11px] px-2 py-1 rounded-md bg-slate-950 border border-slate-800 text-slate-400 uppercase">
              {vix.source === 'live' ? 'Live ^INDIAVIX' : 'Baseline'}
            </span>
          </div>
          <p className="mt-3 text-xs text-slate-400 leading-relaxed">
            When <strong className="text-slate-200">India VIX &gt; Stock 20D Realized Volatility (IV–HV &gt; 0)</strong>, option premiums are rich — defined-risk credit spreads (Bull Put / Iron Condor) capture faster theta edge. When <strong className="text-slate-200">IV &lt; HV</strong> with a Bollinger Squeeze, debit spreads / breakouts outperform.
          </p>
        </div>

        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="flex items-start justify-between gap-4">
            <div>
              <div className="text-xs uppercase tracking-wider text-slate-400 font-semibold flex items-center gap-1.5">
                <CalendarClock className="w-4 h-4 text-amber-400" /> F&amp;O Expiry Cycle &amp; Timing Playbook
              </div>
              <div className="mt-2 text-lg font-bold text-amber-300">{exp.cycle_phase || 'MONTHLY CYCLE'}</div>
              <div className="mt-1 flex flex-wrap gap-4 text-xs font-mono-num text-slate-300">
                <span>
                  Monthly Expiry: <strong>{exp.next_monthly_expiry || '—'}</strong> ({exp.dte_monthly ?? '—'} DTE)
                </span>
                <span>
                  Weekly Cycle: <strong>{exp.next_weekly_expiry || '—'}</strong> ({exp.dte_weekly ?? '—'} DTE)
                </span>
              </div>
            </div>
          </div>
          <p className="mt-3 text-xs text-slate-400 leading-relaxed">{exp.cycle_advice}</p>
        </div>
      </div>

      {/* Index F&O Pulse */}
      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold text-slate-200 flex items-center gap-2">
            <Compass className="w-4 h-4 text-emerald-400" /> Index F&amp;O Trend &amp; Timing Signals
          </h3>
          <span className="text-xs text-slate-500">Official NSE lot sizes from fo_mktlots.csv</span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-5 gap-3">
          {indices.map((idx) => (
            <div
              key={idx.symbol}
              className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 flex flex-col justify-between"
            >
              <div>
                <div className="flex items-center justify-between gap-2">
                  <span className="font-bold text-sm text-slate-100">{idx.symbol}</span>
                  <span className="text-[11px] font-mono-num px-2 py-0.5 rounded bg-slate-950 border border-slate-800 text-slate-300">
                    Lot: {idx.lot_size}
                  </span>
                </div>
                <div className="text-[11px] text-slate-400 truncate">{idx.underlying_name}</div>

                <div className="mt-3 flex items-baseline justify-between">
                  <span className="text-lg font-bold font-mono-num text-slate-100">
                    {idx.spot_price ? formatINR(idx.spot_price) : '—'}
                  </span>
                  <span className={`text-xs font-mono-num font-semibold ${pctColorClass(idx.day_change_pct)}`}>
                    {formatPct(idx.day_change_pct)}
                  </span>
                </div>

                <div className="mt-2 flex items-center justify-between text-[11px]">
                  <span className={`font-semibold ${regimeColor(idx.trend_regime)}`}>
                    {idx.trend_regime?.replaceAll('_', ' ') || 'PENDING'}
                  </span>
                  <span className="font-mono-num text-slate-400">Score {idx.timing_score ?? '—'}/100</span>
                </div>

                <div className="mt-2">
                  <span className={`inline-block text-[10px] font-semibold px-2 py-0.5 rounded-md border ${verdictBadgeClass(idx.timing_verdict)}`}>
                    {idx.timing_verdict || 'SYNCING'}
                  </span>
                </div>

                <div className="mt-3 grid grid-cols-2 gap-1.5 text-[11px] font-mono-num bg-slate-950/60 rounded-lg p-2 border border-slate-800/80">
                  <div>
                    <span className="text-slate-500">3M:</span>{' '}
                    <span className={pctColorClass(idx.ret_3m)}>{formatPct(idx.ret_3m)}</span>
                  </div>
                  <div>
                    <span className="text-slate-500">5M:</span>{' '}
                    <span className={pctColorClass(idx.ret_5m)}>{formatPct(idx.ret_5m)}</span>
                  </div>
                  <div>
                    <span className="text-slate-500">Sup:</span>{' '}
                    <span className="text-slate-200">{formatINR(idx.support_level, 0)}</span>
                  </div>
                  <div>
                    <span className="text-slate-500">Res:</span>{' '}
                    <span className="text-slate-200">{formatINR(idx.resistance_level, 0)}</span>
                  </div>
                </div>
              </div>

              <div className="mt-3 pt-2.5 border-t border-slate-800/80">
                <div className="text-[10px] uppercase text-slate-500 font-semibold">Suggested Strategy</div>
                <div className="text-xs text-slate-200 mt-0.5 leading-snug">{idx.recommended_strategy || '—'}</div>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Interactive Option Chain / OI & Futures Buildup Timing Calculator */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-5">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
          <div>
            <h3 className="text-sm font-semibold text-slate-100 flex items-center gap-2">
              <Calculator className="w-4 h-4 text-cyan-400" /> Live Option Chain / Futures OI &amp; PCR Timing Evaluator
            </h3>
            <p className="text-xs text-slate-400 mt-0.5">
              Enter live Futures Price/OI % change and Option Chain Call/Put OI walls from your broker terminal to classify Long/Short Buildup, PCR Zone, and combined timing action.
            </p>
          </div>
        </div>

        <form onSubmit={handleEvaluateOI} className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-3 items-end">
          {[
            { key: 'spot_price', label: 'Spot Price', step: '0.5' },
            { key: 'fut_price_change_pct', label: 'Fut Price Δ %', step: '0.05' },
            { key: 'fut_oi_change_pct', label: 'Fut OI Δ %', step: '0.1' },
            { key: 'total_call_oi', label: 'Total Call OI', step: '1000' },
            { key: 'total_put_oi', label: 'Total Put OI', step: '1000' },
            { key: 'max_call_oi_strike', label: 'Max Call Strike', step: '50' },
            { key: 'max_put_oi_strike', label: 'Max Put Strike', step: '50' },
          ].map((f) => (
            <div key={f.key}>
              <label className="block text-[11px] text-slate-400 mb-1">{f.label}</label>
              <input
                type="number"
                step={f.step}
                value={oiForm[f.key]}
                onChange={(e) => setOiForm((prev) => ({ ...prev, [f.key]: e.target.value }))}
                className="w-full px-2.5 py-1.5 rounded-lg bg-slate-950 border border-slate-800 text-xs text-slate-100 font-mono-num focus:outline-none focus:border-cyan-500"
              />
            </div>
          ))}
          <button
            type="submit"
            className="px-4 py-2 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-semibold text-xs transition flex items-center justify-center gap-1.5"
          >
            <Zap className="w-3.5 h-3.5" /> Evaluate OI
          </button>
        </form>

        {oiResult && (
          <div className="mt-4 grid grid-cols-1 md:grid-cols-3 gap-3 rounded-xl bg-slate-950/80 border border-cyan-500/30 p-4">
            <div>
              <div className="text-[11px] text-slate-400">Futures Buildup Regime</div>
              <div className="text-sm font-bold text-cyan-300 mt-0.5">{oiResult.buildup_label}</div>
              <div className="text-xs text-slate-400 mt-1">
                OI Wall Range: <span className="font-mono-num text-slate-200">{oiResult.oi_range_low} – {oiResult.oi_range_high}</span>{' '}
                (Magnet: <span className="font-mono-num text-slate-200">{oiResult.oi_midpoint_magnet}</span>)
              </div>
            </div>
            <div>
              <div className="text-[11px] text-slate-400">Put-Call Ratio (OI PCR)</div>
              <div className="text-sm font-bold text-emerald-300 mt-0.5 font-mono-num">
                PCR {oiResult.pcr} • {oiResult.pcr_regime.replaceAll('_', ' ')}
              </div>
              <div className="text-xs text-slate-400 mt-1">{oiResult.pcr_note}</div>
            </div>
            <div>
              <div className="text-[11px] text-slate-400">Combined F&amp;O Action Timing</div>
              <div className="text-xs font-semibold text-slate-100 mt-1 leading-relaxed">{oiResult.combined_action}</div>
            </div>
          </div>
        )}
      </div>

      {/* All 218 NSE F&O Stocks Scanner */}
      <div className="rounded-2xl border border-slate-800/80 bg-slate-900/50 p-4 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-base font-semibold text-slate-100 flex items-center gap-2">
              <Target className="w-4 h-4 text-emerald-400" /> Stock F&amp;O Timing &amp; Strategy Scanner ({stocks.length} Stocks)
            </h3>
            <p className="text-xs text-slate-400 mt-0.5">
              Ranks NSE F&amp;O-permitted stocks by entry timing quality, trend alignment, Bollinger squeezes, and IV–HV edge.
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
          <div className="relative">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Filter F&O symbol or name..."
              className="w-full pl-9 pr-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-emerald-500"
            />
          </div>

          <select
            value={verdictFilter}
            onChange={(e) => setVerdictFilter(e.target.value)}
            className="px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-200 focus:outline-none focus:border-emerald-500"
          >
            <option value="ALL">All Timing Verdicts</option>
            <option value="PRIME ENTRY WINDOW">Prime Entry Window</option>
            <option value="BREAKOUT SQUEEZE WATCH">Breakout Squeeze Watch</option>
            <option value="TREND CONTINUATION">Trend Continuation</option>
            <option value="PREMIUM HARVEST WINDOW">Premium Harvest Window</option>
            <option value="WAIT FOR PULLBACK">Wait for Pullback</option>
            <option value="BEARISH ENTRY WINDOW">Bearish Entry Window</option>
          </select>

          <select
            value={regimeFilter}
            onChange={(e) => setRegimeFilter(e.target.value)}
            className="px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-200 focus:outline-none focus:border-emerald-500"
          >
            <option value="ALL">All Trend Regimes</option>
            <option value="STRONG_BULLISH">Strong Bullish</option>
            <option value="MILD_BULLISH">Mild Bullish</option>
            <option value="SIDEWAYS_RANGE">Sideways Range</option>
            <option value="MILD_BEARISH">Mild Bearish</option>
            <option value="STRONG_BEARISH">Strong Bearish</option>
          </select>

          <select
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value)}
            className="px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-200 focus:outline-none focus:border-emerald-500"
          >
            <option value="timing_score">Sort: Best Timing Score</option>
            <option value="ret_3m">Sort: 3M Return</option>
            <option value="ret_5m">Sort: 5M Return</option>
            <option value="vol_ratio_20d">Sort: Volume Surge</option>
            <option value="hv_20">Sort: 20D Realized Vol</option>
          </select>
        </div>

        <div className="overflow-x-auto rounded-xl border border-slate-800">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-slate-800 bg-slate-950/90 text-[11px] uppercase tracking-wider text-slate-400">
                <th className="py-3 px-4 font-semibold">F&amp;O Stock (Lot)</th>
                <th className="py-3 px-3 font-semibold text-right">Spot / Contract</th>
                <th className="py-3 px-3 font-semibold">Trend Regime</th>
                <th className="py-3 px-3 font-semibold">Timing Verdict</th>
                <th className="py-3 px-3 font-semibold text-right">Score</th>
                <th className="py-3 px-3 font-semibold text-right">3M / 5M %</th>
                <th className="py-3 px-3 font-semibold text-right">HV20 / IV-HV</th>
                <th className="py-3 px-4 font-semibold">Recommended F&amp;O Strategy &amp; Strikes</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70 text-sm">
              {loading ? (
                <tr>
                  <td colSpan={8} className="py-10 text-center text-slate-400">
                    Evaluating F&amp;O timing signals...
                  </td>
                </tr>
              ) : stocks.length === 0 ? (
                <tr>
                  <td colSpan={8} className="py-10 text-center text-slate-400">
                    No F&amp;O stocks match those filters.
                  </td>
                </tr>
              ) : (
                stocks.map((s) => (
                  <tr
                    key={s.symbol}
                    onClick={() => onSelectCompany(s.symbol)}
                    className="hover:bg-slate-800/40 cursor-pointer transition"
                  >
                    <td className="py-3 px-4 min-w-[190px]">
                      <div className="flex items-center gap-2">
                        <span className="font-bold text-slate-100">{s.symbol}</span>
                        <span className="text-[10px] font-mono-num px-1.5 py-0.5 rounded bg-indigo-500/20 text-indigo-300 border border-indigo-500/30">
                          Lot {s.lot_size}
                        </span>
                        {s.bb_squeeze ? (
                          <span className="text-[10px] px-1.5 py-0.5 rounded bg-cyan-500/20 text-cyan-300 border border-cyan-500/30">
                            SQZ
                          </span>
                        ) : null}
                      </div>
                      <div className="text-xs text-slate-400 truncate max-w-[200px]">{s.underlying_name}</div>
                    </td>

                    <td className="py-3 px-3 text-right font-mono-num">
                      <div className="font-semibold text-slate-100">₹{formatINR(s.spot_price)}</div>
                      <div className="text-[10px] text-slate-400">
                        Notional ₹{s.contract_notional ? `${(s.contract_notional / 100000).toFixed(1)}L` : '—'}
                      </div>
                    </td>

                    <td className="py-3 px-3">
                      <div className={`text-xs font-semibold ${regimeColor(s.trend_regime)}`}>
                        {s.trend_regime?.replaceAll('_', ' ') || '—'}
                      </div>
                      <div className="text-[11px] text-slate-500 font-mono-num">
                        RSI {s.rsi_14 ?? '—'} • Vol {s.vol_ratio_20d ?? '—'}x
                      </div>
                    </td>

                    <td className="py-3 px-3">
                      <span className={`inline-block text-[10px] font-semibold px-2 py-0.5 rounded-md border ${verdictBadgeClass(s.timing_verdict)}`}>
                        {s.timing_verdict || 'UNSYNCED'}
                      </span>
                    </td>

                    <td className="py-3 px-3 text-right font-mono-num">
                      <span className="text-sm font-bold text-slate-100">{s.timing_score ?? '—'}</span>
                      <span className="text-[10px] text-slate-500">/100</span>
                    </td>

                    <td className="py-3 px-3 text-right font-mono-num text-xs">
                      <div className={pctColorClass(s.ret_3m)}>{formatPct(s.ret_3m)}</div>
                      <div className={pctColorClass(s.ret_5m)}>{formatPct(s.ret_5m)}</div>
                    </td>

                    <td className="py-3 px-3 text-right font-mono-num text-xs">
                      <div className="text-slate-200">{s.hv_20 !== null ? `${s.hv_20}%` : '—'}</div>
                      <div className={s.iv_hv_spread > 0 ? 'text-amber-300 text-[11px]' : 'text-cyan-300 text-[11px]'}>
                        {s.iv_hv_spread !== null ? `IV-HV ${s.iv_hv_spread > 0 ? '+' : ''}${s.iv_hv_spread}` : '—'}
                      </div>
                    </td>

                    <td className="py-3 px-4 min-w-[260px]">
                      <div className="text-xs text-slate-200 leading-snug">{s.recommended_strategy || '—'}</div>
                      <div className="text-[10px] text-slate-500 font-mono-num mt-0.5">
                        Sup ₹{formatINR(s.support_level, 0)} • Res ₹{formatINR(s.resistance_level, 0)}
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Analytical Disclaimer */}
      <div className="rounded-xl border border-amber-500/25 bg-amber-500/5 px-4 py-3 flex items-start gap-2.5 text-xs text-amber-200/80">
        <ShieldAlert className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
        <div>
          <strong>Quantitative &amp; Educational Analysis Only:</strong> F&amp;O timing verdicts, volatility edges, and option strategies are algorithmically derived from historical price action, realized volatility, India VIX, and official NSE lot sizes. Futures &amp; Options involve substantial leverage risk — always validate live order-book liquidity, bid-ask spreads, and risk limits before trading.
        </div>
      </div>
    </div>
  );
}
