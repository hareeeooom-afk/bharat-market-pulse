import React, { useEffect, useState } from 'react';
import { CheckCircle2, Database, RefreshCw, Search, ShieldCheck, Wrench } from 'lucide-react';
import { fetchJSON } from '../api';

export default function FixerView({ overview, onRegistryFixed }) {
  const [issueType, setIssueType] = useState('ALL');
  const [search, setSearch] = useState('');
  const [logsData, setLogsData] = useState({ summary: [], total: 0, logs: [] });
  const [running, setRunning] = useState(false);
  const [lastAuditResult, setLastAuditResult] = useState(null);

  const loadLogs = () => {
    const params = new URLSearchParams({
      issue_type: issueType,
      search,
      page: '1',
      page_size: '100',
    });
    fetchJSON(`/api/fixer/logs?${params.toString()}`)
      .then(setLogsData)
      .catch(() => {});
  };

  useEffect(() => {
    loadLogs();
  }, [issueType, search]);

  const handleRunFixer = async (refreshFromNse) => {
    setRunning(true);
    try {
      const res = await fetchJSON('/api/fixer/run', {
        method: 'POST',
        body: JSON.stringify({ refresh_from_nse: refreshFromNse }),
      });
      setLastAuditResult(res);
      loadLogs();
      if (onRegistryFixed) onRegistryFixed();
    } catch {
      // handled gracefully
    } finally {
      setRunning(false);
    }
  };

  const counts = overview?.counts || {};

  return (
    <div className="space-y-5">
      {/* Header & Controls */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h2 className="text-base font-semibold text-slate-100 flex items-center gap-2">
              <Wrench className="w-4 h-4 text-emerald-400" /> Indian Market Registry Fixer &amp; Data Hygiene Engine
            </h2>
            <p className="text-xs text-slate-400 mt-1 max-w-3xl leading-relaxed">
              Audits every entry from the official NSE Equity Master (<code className="text-slate-300">EQUITY_L.csv</code>) and F&amp;O Lot Registry (<code className="text-slate-300">fo_mktlots.csv</code>). Automatically deduplicates ISINs, normalizes whitespace &amp; ALL-CAPS names, classifies missing sectors, standardizes listing dates, flags non-EQ surveillance/SME series, and adjusts historical bars for corporate actions (splits/bonuses).
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              disabled={running}
              onClick={() => handleRunFixer(false)}
              className="px-3.5 py-2 rounded-xl bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-semibold text-xs transition flex items-center gap-1.5 disabled:opacity-50"
            >
              <ShieldCheck className="w-4 h-4" />
              {running ? 'Running Audit...' : 'Run Local Audit & Auto-Fix'}
            </button>
            <button
              disabled={running}
              onClick={() => handleRunFixer(true)}
              className="px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-100 font-semibold text-xs border border-slate-700 transition flex items-center gap-1.5 disabled:opacity-50"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${running ? 'animate-spin' : ''}`} />
              Refresh CSV from NSE &amp; Fix
            </button>
          </div>
        </div>

        {/* Metrics */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mt-4">
          <div className="rounded-xl bg-slate-950/70 border border-slate-800 p-3">
            <div className="text-[11px] text-slate-400">Total NSE Companies Registered</div>
            <div className="text-xl font-bold font-mono-num text-slate-100 mt-1">
              {(counts.total_companies || 0).toLocaleString('en-IN')}
            </div>
          </div>
          <div className="rounded-xl bg-slate-950/70 border border-slate-800 p-3">
            <div className="text-[11px] text-slate-400">Active Rolling (EQ) Series</div>
            <div className="text-xl font-bold font-mono-num text-emerald-400 mt-1">
              {(counts.active_eq || 0).toLocaleString('en-IN')}
            </div>
          </div>
          <div className="rounded-xl bg-slate-950/70 border border-slate-800 p-3">
            <div className="text-[11px] text-slate-400">F&amp;O Permitted Equities</div>
            <div className="text-xl font-bold font-mono-num text-indigo-400 mt-1">
              {(counts.fo_companies || 0).toLocaleString('en-IN')}
            </div>
          </div>
          <div className="rounded-xl bg-slate-950/70 border border-slate-800 p-3">
            <div className="text-[11px] text-slate-400">Logged Entry &amp; Price Fixes</div>
            <div className="text-xl font-bold font-mono-num text-amber-300 mt-1">
              {(counts.total_fixes || 0).toLocaleString('en-IN')}
            </div>
          </div>
        </div>

        {lastAuditResult && (
          <div className="mt-4 rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3 text-xs text-emerald-200 flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
            <span>
              Audit completed: <strong>{lastAuditResult.audit_stats.unique_companies}</strong> companies verified,{' '}
              <strong>{lastAuditResult.audit_stats.names_normalized}</strong> names normalized,{' '}
              <strong>{lastAuditResult.audit_stats.sectors_inferred}</strong> sectors classified,{' '}
              <strong>{lastAuditResult.audit_stats.surveillance_or_sme_flagged}</strong> non-EQ series flagged.
            </span>
          </div>
        )}
      </div>

      {/* Fix Breakdown + Log Table */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <div className="lg:col-span-4 rounded-2xl border border-slate-800 bg-slate-900/50 p-4 space-y-3">
          <h3 className="text-sm font-semibold text-slate-200 flex items-center gap-2">
            <Database className="w-4 h-4 text-sky-400" /> Repair Categories
          </h3>
          <div className="space-y-2">
            <button
              onClick={() => setIssueType('ALL')}
              className={`w-full text-left px-3 py-2 rounded-xl text-xs border transition flex items-center justify-between ${
                issueType === 'ALL'
                  ? 'bg-emerald-500/15 border-emerald-500/40 text-emerald-300'
                  : 'bg-slate-950/60 border-slate-800 text-slate-300 hover:border-slate-700'
              }`}
            >
              <span>All Logged Fixes</span>
              <span className="font-mono-num font-semibold">{logsData.total}</span>
            </button>
            {logsData.summary.map((s) => (
              <button
                key={s.issue_type}
                onClick={() => setIssueType(s.issue_type)}
                className={`w-full text-left px-3 py-2 rounded-xl text-xs border transition flex items-center justify-between ${
                  issueType === s.issue_type
                    ? 'bg-emerald-500/15 border-emerald-500/40 text-emerald-300'
                    : 'bg-slate-950/60 border-slate-800 text-slate-300 hover:border-slate-700'
                }`}
              >
                <span className="truncate pr-2">{s.issue_type}</span>
                <span className="font-mono-num font-semibold">{s.count}</span>
              </button>
            ))}
          </div>
        </div>

        <div className="lg:col-span-8 rounded-2xl border border-slate-800 bg-slate-900/50 p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-slate-200">Audit &amp; Repair Log</h3>
            <div className="relative w-64">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Filter log by symbol..."
                className="w-full pl-8 pr-3 py-1.5 rounded-lg bg-slate-950 border border-slate-800 text-xs text-slate-100 focus:outline-none focus:border-emerald-500"
              />
            </div>
          </div>

          <div className="overflow-x-auto max-h-[480px] overflow-y-auto rounded-xl border border-slate-800">
            <table className="w-full text-left border-collapse text-xs">
              <thead className="sticky top-0 bg-slate-950 border-b border-slate-800 text-slate-400 uppercase text-[10px]">
                <tr>
                  <th className="py-2.5 px-3">Symbol</th>
                  <th className="py-2.5 px-3">Issue Type</th>
                  <th className="py-2.5 px-3">Before → After</th>
                  <th className="py-2.5 px-3">Repair Description</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {logsData.logs.map((l) => (
                  <tr key={l.id} className="hover:bg-slate-800/30">
                    <td className="py-2.5 px-3 font-bold text-slate-100 font-mono-num">{l.symbol}</td>
                    <td className="py-2.5 px-3">
                      <span className="px-1.5 py-0.5 rounded bg-slate-800 text-slate-300 border border-slate-700 text-[10px]">
                        {l.issue_type}
                      </span>
                    </td>
                    <td className="py-2.5 px-3 text-slate-300 font-mono-num max-w-[200px] truncate">
                      <span className="text-rose-300/80">{l.before_value}</span> →{' '}
                      <span className="text-emerald-300">{l.after_value}</span>
                    </td>
                    <td className="py-2.5 px-3 text-slate-400">{l.description}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
