import React, { useEffect, useState } from 'react';
import { RefreshCw, Sparkles, Target, X } from 'lucide-react';
import { fetchJSON, formatINR, formatPct, pctBadgeClass, pctColorClass } from '../api';
import { PriceHistoryChart } from './Sparkline';

export default function CompanyModal({ symbol, onClose, onUpdated }) {
  const [detail, setDetail] = useState(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const loadDetail = (forceRefresh = false) => {
    if (forceRefresh) setRefreshing(true);
    else setLoading(true);

    fetchJSON(`/api/companies/${encodeURIComponent(symbol)}?refresh=${forceRefresh}`)
      .then((res) => {
        setDetail(res);
        if (forceRefresh && onUpdated) onUpdated();
      })
      .catch(() => {})
      .finally(() => {
        setLoading(false);
        setRefreshing(false);
      });
  };

  useEffect(() => {
    if (symbol) loadDetail(false);
  }, [symbol]);

  if (!symbol) return null;

  const c = detail?.company;
  const fo = detail?.fo_signal;
  const fixes = detail?.fixes || [];

  return (
    <div
      className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4 overflow-y-auto"
      onClick={onClose}
    >
      <div
        className="w-full max-w-4xl rounded-2xl border border-slate-800 bg-slate-950 shadow-2xl overflow-hidden my-auto max-h-[92vh] flex flex-col"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Top Bar */}
        <div className="px-5 py-4 border-b border-slate-800 flex items-center justify-between gap-4 bg-slate-900/70">
          <div>
            <div className="flex items-center gap-2.5 flex-wrap">
              <h2 className="text-lg font-bold text-slate-100">{symbol}</h2>
              {c && (
                <>
                  <span className="text-xs px-2 py-0.5 rounded bg-slate-800 text-slate-300 border border-slate-700 font-mono-num">
                    {c.series} • {c.isin}
                  </span>
                  <span className="text-xs px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                    {c.sector}
                  </span>
                  {c.is_fo ? (
                    <span className="text-xs px-2 py-0.5 rounded bg-indigo-500/20 text-indigo-300 border border-indigo-500/30 font-semibold">
                      F&amp;O Lot: {c.fo_lot_size}
                    </span>
                  ) : null}
                </>
              )}
            </div>
            <div className="text-xs text-slate-400 mt-0.5">
              {c ? `${c.name} • Listed ${c.listing_date || 'N/A'} (${c.listing_years} yrs)` : 'Loading company details...'}
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={() => loadDetail(true)}
              disabled={refreshing}
              className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-medium text-slate-200 border border-slate-700 flex items-center gap-1.5"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${refreshing ? 'animate-spin' : ''}`} />
              Live Refresh
            </button>
            <button
              onClick={onClose}
              className="p-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 text-slate-400 hover:text-slate-100 border border-slate-800"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Body */}
        <div className="p-5 overflow-y-auto space-y-5">
          {loading ? (
            <div className="py-16 text-center text-sm text-slate-400">
              Fetching 5-year corporate-action-adjusted price history &amp; metrics for {symbol}...
            </div>
          ) : !c ? (
            <div className="py-16 text-center text-sm text-rose-400">Could not load company metrics.</div>
          ) : (
            <>
              {/* Price + Multi-Horizon Returns */}
              <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2.5">
                <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-3">
                  <div className="text-[11px] text-slate-400">Current Price</div>
                  <div className="text-lg font-bold font-mono-num text-slate-100 mt-0.5">₹{formatINR(c.last_price)}</div>
                  <div className={`text-xs font-mono-num ${pctColorClass(c.day_change_pct)}`}>{formatPct(c.day_change_pct)}</div>
                </div>
                {[
                  { label: '3 Months', val: c.ret_3m },
                  { label: '4 Months', val: c.ret_4m },
                  { label: '5 Months', val: c.ret_5m },
                  { label: '1 Year', val: c.ret_1y },
                  { label: '3 Years', val: c.ret_3y, sub: c.ret_3y_cagr !== null ? `${formatPct(c.ret_3y_cagr)}/yr` : null },
                  { label: '5 Years', val: c.ret_5y, sub: c.ret_5y_cagr !== null ? `${formatPct(c.ret_5y_cagr)}/yr` : null },
                ].map((h) => (
                  <div key={h.label} className="rounded-xl border border-slate-800 bg-slate-900/60 p-3">
                    <div className="text-[11px] text-slate-400">{h.label}</div>
                    <div className={`mt-1 text-sm font-bold font-mono-num inline-block px-1.5 py-0.5 rounded border ${pctBadgeClass(h.val)}`}>
                      {formatPct(h.val)}
                    </div>
                    {h.sub && <div className="text-[10px] text-slate-400 font-mono-num mt-0.5">{h.sub}</div>}
                  </div>
                ))}
              </div>

              {/* Price Chart */}
              <PriceHistoryChart
                series={detail.history_series || []}
                dma20={c.dma_20}
                dma50={c.dma_50}
                dma200={c.dma_200}
              />

              {/* Technicals + F&O Card */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4 space-y-2">
                  <div className="text-xs uppercase tracking-wider text-slate-400 font-semibold">Technical &amp; Risk Profile</div>
                  <div className="grid grid-cols-2 gap-2.5 text-xs font-mono-num pt-1">
                    <div>
                      <span className="text-slate-500">52W Range:</span>{' '}
                      <span className="text-slate-200">₹{formatINR(c.low_52w, 0)} – ₹{formatINR(c.high_52w, 0)}</span>
                    </div>
                    <div>
                      <span className="text-slate-500">From 52W High:</span>{' '}
                      <span className={pctColorClass(c.pct_from_52w_high)}>{formatPct(c.pct_from_52w_high)}</span>
                    </div>
                    <div>
                      <span className="text-slate-500">RSI (14):</span>{' '}
                      <span className="text-slate-200">{c.rsi_14 ?? '—'}</span>
                    </div>
                    <div>
                      <span className="text-slate-500">20D Realized Vol:</span>{' '}
                      <span className="text-slate-200">{c.hv_20 !== null ? `${c.hv_20}%` : '—'}</span>
                    </div>
                    <div>
                      <span className="text-slate-500">Consistency:</span>{' '}
                      <span className="text-emerald-300">{c.consistency_score ?? '—'}/100</span>
                    </div>
                    <div>
                      <span className="text-slate-500">Momentum Score:</span>{' '}
                      <span className="text-sky-300">{c.momentum_score ?? '—'}/100</span>
                    </div>
                  </div>
                </div>

                {fo ? (
                  <div className="rounded-xl border border-indigo-500/30 bg-indigo-500/5 p-4 space-y-2">
                    <div className="flex items-center justify-between">
                      <span className="text-xs uppercase tracking-wider text-indigo-300 font-semibold flex items-center gap-1.5">
                        <Target className="w-3.5 h-3.5" /> F&amp;O Timing &amp; Strategy Signal
                      </span>
                      <span className="text-xs font-mono-num text-indigo-200 font-bold">
                        {fo.timing_score ?? '—'}/100
                      </span>
                    </div>
                    <div className="text-sm font-bold text-slate-100">{fo.timing_verdict}</div>
                    <div className="text-xs text-indigo-200">{fo.recommended_strategy}</div>
                    {fo.rationale?.length > 0 && (
                      <ul className="text-[11px] text-slate-300 space-y-1 list-disc pl-4 pt-1">
                        {fo.rationale.map((r, i) => (
                          <li key={i}>{r}</li>
                        ))}
                      </ul>
                    )}
                  </div>
                ) : (
                  <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4 flex flex-col justify-center">
                    <div className="text-xs uppercase tracking-wider text-slate-400 font-semibold">F&amp;O Eligibility</div>
                    <div className="text-xs text-slate-400 mt-1.5">
                      {symbol} is a Cash-Segment equity (not part of the current NSE F&amp;O derivatives list).
                    </div>
                  </div>
                )}
              </div>

              {/* Data Fix Notes */}
              <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-4">
                <div className="text-xs uppercase tracking-wider text-slate-400 font-semibold flex items-center gap-1.5 mb-2">
                  <Sparkles className="w-3.5 h-3.5 text-emerald-400" /> Entry Hygiene &amp; Fix Audit
                </div>
                <div className="text-xs text-slate-300">{c.fix_notes || 'Verified clean entry.'}</div>
                {fixes.length > 0 && (
                  <div className="mt-2 space-y-1">
                    {fixes.map((fx) => (
                      <div key={fx.id} className="text-[11px] text-slate-400 font-mono-num">
                        • [{fx.issue_type}] {fx.description}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
