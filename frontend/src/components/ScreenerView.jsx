import React, { useEffect, useState } from 'react';
import {
  ArrowDownUp,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Filter,
  Flame,
  Search,
  Sparkles,
  TrendingUp,
} from 'lucide-react';
import { fetchJSON, formatINR, formatPct, pctBadgeClass, pctColorClass } from '../api';
import { Sparkline } from './Sparkline';

const HORIZONS = [
  { key: 'ret_3m', label: '3 Months', short: '3M' },
  { key: 'ret_4m', label: '4 Months', short: '4M' },
  { key: 'ret_5m', label: '5 Months', short: '5M' },
  { key: 'ret_1y', label: '1 Year', short: '1Y' },
  { key: 'ret_3y', label: '3 Years', short: '3Y' },
  { key: 'ret_5y', label: '5 Years', short: '5Y' },
  { key: 'consistency_score', label: 'Consistency', short: 'CONS' },
  { key: 'momentum_score', label: 'Momentum', short: 'MOM' },
];

export default function ScreenerView({ overview, onSelectCompany, syncTick }) {
  const [horizon, setHorizon] = useState('ret_3m');
  const [sortDir, setSortDir] = useState('desc');
  const [search, setSearch] = useState('');
  const [debouncedSearch, setDebouncedSearch] = useState('');
  const [sector, setSector] = useState('ALL');
  const [series, setSeries] = useState('ALL');
  const [foOnly, setFoOnly] = useState(false);
  const [onlySynced, setOnlySynced] = useState(false);
  const [positiveShort, setPositiveShort] = useState(false);
  const [minReturn, setMinReturn] = useState('');
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(50);

  const [data, setData] = useState({ total: 0, total_pages: 1, items: [] });
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const t = setTimeout(() => {
      setDebouncedSearch(search);
      setPage(1);
    }, 220);
    return () => clearTimeout(t);
  }, [search]);

  useEffect(() => {
    let active = true;
    setLoading(true);
    const params = new URLSearchParams({
      search: debouncedSearch,
      sector,
      horizon,
      sort_dir: sortDir,
      fo_only: String(foOnly),
      series,
      only_synced: String(onlySynced),
      positive_short: String(positiveShort),
      page: String(page),
      page_size: String(pageSize),
    });
    if (minReturn !== '' && !Number.isNaN(Number(minReturn))) {
      params.set('min_return', String(Number(minReturn)));
    }
    fetchJSON(`/api/companies?${params.toString()}`)
      .then((res) => {
        if (active) setData(res);
      })
      .catch(() => {})
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [debouncedSearch, sector, horizon, sortDir, foOnly, series, onlySynced, positiveShort, minReturn, page, pageSize, syncTick]);

  const activeLeaders = overview?.leaders?.[horizon] || overview?.leaders?.ret_3m || [];
  const sectorsList = overview?.sectors || [];

  return (
    <div className="space-y-5">
      {/* Horizon Selector + Top Performers Strip */}
      <div className="rounded-2xl border border-slate-800/80 bg-slate-900/50 p-4">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <div>
            <h2 className="text-base font-semibold text-slate-100 flex items-center gap-2">
              <Flame className="w-4 h-4 text-amber-400" />
              Best Return Leaders — Select Investment Horizon
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Compare every NSE-listed company across 3, 4, 5 months and 1, 3, 5 years (corporate-action adjusted).
            </p>
          </div>
          <div className="flex flex-wrap gap-1.5 bg-slate-950/90 p-1 rounded-xl border border-slate-800">
            {HORIZONS.map((h) => (
              <button
                key={h.key}
                onClick={() => {
                  setHorizon(h.key);
                  setPage(1);
                }}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition ${
                  horizon === h.key
                    ? 'bg-emerald-500 text-slate-950 shadow-sm shadow-emerald-500/20'
                    : 'text-slate-400 hover:text-slate-100 hover:bg-slate-800/60'
                }`}
              >
                {h.label}
              </button>
            ))}
          </div>
        </div>

        {/* Leader Cards */}
        {activeLeaders.length > 0 ? (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
            {activeLeaders.map((item, idx) => {
              const activeVal = item[horizon] ?? item.ret_3m;
              return (
                <button
                  key={item.symbol}
                  onClick={() => onSelectCompany(item.symbol)}
                  className="text-left rounded-xl border border-slate-800 bg-slate-950/70 hover:border-emerald-500/50 hover:bg-slate-900 transition p-3 group"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[11px] font-mono-num px-1.5 py-0.5 rounded bg-slate-800 text-slate-300">
                      #{idx + 1}
                    </span>
                    {item.is_fo ? (
                      <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-indigo-500/20 text-indigo-300 border border-indigo-500/30">
                        F&amp;O
                      </span>
                    ) : null}
                  </div>
                  <div className="mt-2 font-bold text-sm text-slate-100 group-hover:text-emerald-300 truncate">
                    {item.symbol}
                  </div>
                  <div className="text-[11px] text-slate-400 truncate">{item.name}</div>
                  <div className="mt-2 flex items-baseline justify-between">
                    <span className="text-xs font-mono-num text-slate-300">₹{formatINR(item.last_price)}</span>
                    <span className={`text-sm font-bold font-mono-num ${pctColorClass(activeVal)}`}>
                      {formatPct(activeVal)}
                    </span>
                  </div>
                  <div className="mt-1.5 flex items-center gap-2 text-[10px] text-slate-500 font-mono-num">
                    <span>3M {formatPct(item.ret_3m)}</span>
                    <span>•</span>
                    <span>5M {formatPct(item.ret_5m)}</span>
                  </div>
                </button>
              );
            })}
          </div>
        ) : (
          <div className="text-xs text-slate-400 py-3">
            Syncing live price returns — click any stock below to inspect or start a live sync from the top bar.
          </div>
        )}
      </div>

      {/* Filters & Controls */}
      <div className="rounded-2xl border border-slate-800/80 bg-slate-900/50 p-4 space-y-3">
        <div className="grid grid-cols-1 md:grid-cols-12 gap-3">
          <div className="md:col-span-4 relative">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search all 2,648 NSE companies (symbol, name, ISIN)..."
              className="w-full pl-9 pr-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-emerald-500"
            />
          </div>

          <div className="md:col-span-3">
            <select
              value={sector}
              onChange={(e) => {
                setSector(e.target.value);
                setPage(1);
              }}
              className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-200 focus:outline-none focus:border-emerald-500"
            >
              <option value="ALL">All Sectors ({overview?.counts?.total_companies || 2648})</option>
              {sectorsList.map((s) => (
                <option key={s.sector} value={s.sector}>
                  {s.sector} ({s.total_count})
                </option>
              ))}
            </select>
          </div>

          <div className="md:col-span-2">
            <select
              value={series}
              onChange={(e) => {
                setSeries(e.target.value);
                setPage(1);
              }}
              className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-200 focus:outline-none focus:border-emerald-500"
            >
              <option value="ALL">All NSE Series</option>
              <option value="EQ">EQ (Active Rolling)</option>
              <option value="BE">BE (Trade-to-Trade)</option>
              <option value="SM">SM (SME Platform)</option>
              <option value="BZ">BZ (Surveillance)</option>
            </select>
          </div>

          <div className="md:col-span-2">
            <input
              type="number"
              value={minReturn}
              onChange={(e) => {
                setMinReturn(e.target.value);
                setPage(1);
              }}
              placeholder="Min Return %"
              className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-emerald-500 font-mono-num"
            />
          </div>

          <div className="md:col-span-1 flex">
            <button
              onClick={() => setSortDir((d) => (d === 'desc' ? 'asc' : 'desc'))}
              title="Toggle Sort Order"
              className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 hover:border-slate-600 text-xs font-semibold text-slate-300 flex items-center justify-center gap-1"
            >
              <ArrowDownUp className="w-3.5 h-3.5" />
              {sortDir.toUpperCase()}
            </button>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
          <div className="flex flex-wrap items-center gap-2">
            <button
              onClick={() => {
                setFoOnly((v) => !v);
                setPage(1);
              }}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium border transition flex items-center gap-1.5 ${
                foOnly
                  ? 'bg-indigo-500/20 text-indigo-300 border-indigo-500/40'
                  : 'bg-slate-950 text-slate-400 border-slate-800 hover:text-slate-200'
              }`}
            >
              <Filter className="w-3.5 h-3.5" /> F&amp;O Eligible Only
            </button>

            <button
              onClick={() => {
                setPositiveShort((v) => !v);
                setPage(1);
              }}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium border transition flex items-center gap-1.5 ${
                positiveShort
                  ? 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40'
                  : 'bg-slate-950 text-slate-400 border-slate-800 hover:text-slate-200'
              }`}
            >
              <TrendingUp className="w-3.5 h-3.5" /> Positive 3M + 4M + 5M Streak
            </button>

            <button
              onClick={() => {
                setOnlySynced((v) => !v);
                setPage(1);
              }}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium border transition flex items-center gap-1.5 ${
                onlySynced
                  ? 'bg-sky-500/20 text-sky-300 border-sky-500/40'
                  : 'bg-slate-950 text-slate-400 border-slate-800 hover:text-slate-200'
              }`}
            >
              <CheckCircle2 className="w-3.5 h-3.5" /> Live Synced Prices Only
            </button>
          </div>

          <div className="text-xs text-slate-400 font-mono-num">
            Showing <span className="text-slate-200 font-semibold">{data.items.length}</span> of{' '}
            <span className="text-slate-200 font-semibold">{data.total.toLocaleString('en-IN')}</span> companies
          </div>
        </div>
      </div>

      {/* Main Company Universe Table */}
      <div className="rounded-2xl border border-slate-800/80 bg-slate-900/40 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-slate-800 bg-slate-950/80 text-[11px] uppercase tracking-wider text-slate-400">
                <th className="py-3 px-4 font-semibold">Company / NSE Symbol</th>
                <th className="py-3 px-3 font-semibold text-right">Price (₹)</th>
                <th className="py-3 px-3 font-semibold text-center">5M Trend</th>
                <th className="py-3 px-3 font-semibold text-right">3M %</th>
                <th className="py-3 px-3 font-semibold text-right">4M %</th>
                <th className="py-3 px-3 font-semibold text-right">5M %</th>
                <th className="py-3 px-3 font-semibold text-right">1Y %</th>
                <th className="py-3 px-3 font-semibold text-right">3Y % (CAGR)</th>
                <th className="py-3 px-3 font-semibold text-right">5Y % (CAGR)</th>
                <th className="py-3 px-3 font-semibold text-right">RSI / Score</th>
                <th className="py-3 px-4 font-semibold text-right">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70 text-sm">
              {loading ? (
                <tr>
                  <td colSpan={11} className="py-12 text-center text-slate-400 text-sm">
                    Loading Indian market registry...
                  </td>
                </tr>
              ) : data.items.length === 0 ? (
                <tr>
                  <td colSpan={11} className="py-12 text-center text-slate-400 text-sm">
                    No companies match the active filters. Try clearing filters or syncing more tickers.
                  </td>
                </tr>
              ) : (
                data.items.map((c) => (
                  <tr
                    key={c.symbol}
                    onClick={() => onSelectCompany(c.symbol)}
                    className="hover:bg-slate-800/40 transition cursor-pointer group"
                  >
                    <td className="py-3 px-4 min-w-[230px]">
                      <div className="flex items-center gap-2">
                        <span className="font-bold text-slate-100 group-hover:text-emerald-300 transition">
                          {c.symbol}
                        </span>
                        <span
                          className={`text-[10px] px-1.5 py-0.5 rounded border font-mono-num ${
                            c.series === 'EQ'
                              ? 'bg-slate-800/80 text-slate-300 border-slate-700'
                              : 'bg-amber-500/15 text-amber-300 border-amber-500/30'
                          }`}
                        >
                          {c.series}
                        </span>
                        {c.is_fo ? (
                          <span className="text-[10px] px-1.5 py-0.5 rounded bg-indigo-500/20 text-indigo-300 border border-indigo-500/30 font-semibold">
                            F&amp;O ({c.fo_lot_size})
                          </span>
                        ) : null}
                        {c.bb_squeeze ? (
                          <span
                            title="Bollinger Band Volatility Squeeze Active"
                            className="text-[10px] px-1.5 py-0.5 rounded bg-cyan-500/15 text-cyan-300 border border-cyan-500/30"
                          >
                            SQZ
                          </span>
                        ) : null}
                      </div>
                      <div className="text-xs text-slate-400 truncate max-w-[260px]" title={c.name}>
                        {c.name}
                      </div>
                      <div className="text-[10px] text-slate-500 mt-0.5 flex items-center gap-2">
                        <span>{c.sector}</span>
                        {c.fix_count > 0 && (
                          <span className="text-emerald-400/80 flex items-center gap-0.5">
                            <Sparkles className="w-2.5 h-2.5" /> {c.fix_count} fixed
                          </span>
                        )}
                      </div>
                    </td>

                    <td className="py-3 px-3 text-right font-mono-num">
                      {c.last_price !== null ? (
                        <div>
                          <div className="font-semibold text-slate-100">₹{formatINR(c.last_price)}</div>
                          <div className={`text-[11px] ${pctColorClass(c.day_change_pct)}`}>
                            {formatPct(c.day_change_pct)}
                          </div>
                        </div>
                      ) : (
                        <span className="text-[11px] text-slate-500">Click to fetch</span>
                      )}
                    </td>

                    <td className="py-3 px-3 text-center">
                      <div className="inline-flex justify-center">
                        <Sparkline data={c.sparkline} />
                      </div>
                    </td>

                    {[c.ret_3m, c.ret_4m, c.ret_5m, c.ret_1y].map((val, i) => (
                      <td key={i} className="py-3 px-3 text-right font-mono-num">
                        <span className={`inline-block px-2 py-0.5 rounded-md text-xs border ${pctBadgeClass(val)}`}>
                          {formatPct(val)}
                        </span>
                      </td>
                    ))}

                    <td className="py-3 px-3 text-right font-mono-num">
                      {c.ret_3y !== null ? (
                        <div>
                          <div className={`text-xs font-semibold ${pctColorClass(c.ret_3y)}`}>
                            {formatPct(c.ret_3y)}
                          </div>
                          <div className="text-[10px] text-slate-500">{formatPct(c.ret_3y_cagr)}/yr</div>
                        </div>
                      ) : (
                        <span className="text-xs text-slate-600">—</span>
                      )}
                    </td>

                    <td className="py-3 px-3 text-right font-mono-num">
                      {c.ret_5y !== null ? (
                        <div>
                          <div className={`text-xs font-semibold ${pctColorClass(c.ret_5y)}`}>
                            {formatPct(c.ret_5y)}
                          </div>
                          <div className="text-[10px] text-slate-500">{formatPct(c.ret_5y_cagr)}/yr</div>
                        </div>
                      ) : (
                        <span className="text-xs text-slate-600">—</span>
                      )}
                    </td>

                    <td className="py-3 px-3 text-right font-mono-num text-xs">
                      {c.rsi_14 !== null ? (
                        <div>
                          <div className="text-slate-200">RSI {c.rsi_14}</div>
                          <div className="text-[10px] text-slate-500">Mom {c.momentum_score ?? '—'}</div>
                        </div>
                      ) : (
                        <span className="text-slate-600">—</span>
                      )}
                    </td>

                    <td className="py-3 px-4 text-right">
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          onSelectCompany(c.symbol);
                        }}
                        className="px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-emerald-500/20 hover:text-emerald-300 text-xs font-medium text-slate-300 border border-slate-700 transition"
                      >
                        {c.data_status === 'LIVE_SYNCED' ? 'Analyze' : 'Fetch & Inspect'}
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination */}
        <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 border-t border-slate-800 bg-slate-950/60">
          <div className="flex items-center gap-2 text-xs text-slate-400">
            <span>Rows per page:</span>
            <select
              value={pageSize}
              onChange={(e) => {
                setPageSize(Number(e.target.value));
                setPage(1);
              }}
              className="bg-slate-900 border border-slate-800 rounded-lg px-2 py-1 text-slate-200"
            >
              {[50, 100, 200].map((sz) => (
                <option key={sz} value={sz}>
                  {sz}
                </option>
              ))}
            </select>
          </div>

          <div className="flex items-center gap-2">
            <button
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              className="px-2.5 py-1.5 rounded-lg bg-slate-900 border border-slate-800 text-xs text-slate-300 disabled:opacity-40 flex items-center gap-1"
            >
              <ChevronLeft className="w-3.5 h-3.5" /> Prev
            </button>
            <span className="text-xs text-slate-400 font-mono-num px-2">
              Page {page} of {data.total_pages}
            </span>
            <button
              disabled={page >= data.total_pages}
              onClick={() => setPage((p) => Math.min(data.total_pages, p + 1))}
              className="px-2.5 py-1.5 rounded-lg bg-slate-900 border border-slate-800 text-xs text-slate-300 disabled:opacity-40 flex items-center gap-1"
            >
              Next <ChevronRight className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
