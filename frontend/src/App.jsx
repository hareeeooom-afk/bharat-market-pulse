import React, { useEffect, useState } from 'react';
import {
  Activity,
  BarChart3,
  CandlestickChart,
  DatabaseZap,
  RefreshCw,
  Wrench,
} from 'lucide-react';
import { fetchJSON } from './api';
import ScreenerView from './components/ScreenerView';
import FOAnalyzerView from './components/FOAnalyzerView';
import FixerView from './components/FixerView';
import CompanyModal from './components/CompanyModal';

export default function App() {
  const [activeTab, setActiveTab] = useState('screener'); // screener | fo | fixer
  const [overview, setOverview] = useState(null);
  const [syncStatus, setSyncStatus] = useState({ running: false, progress_pct: 0 });
  const [selectedSymbol, setSelectedSymbol] = useState(null);
  const [syncTick, setSyncTick] = useState(0);

  const loadOverview = () => {
    fetchJSON('/api/overview')
      .then((res) => {
        setOverview(res);
        if (res.sync_status) setSyncStatus(res.sync_status);
      })
      .catch(() => {});
  };

  useEffect(() => {
    loadOverview();
  }, [syncTick]);

  // Poll sync progress when running
  useEffect(() => {
    if (!syncStatus?.running) return undefined;
    const id = setInterval(() => {
      fetchJSON('/api/sync/status')
        .then((st) => {
          setSyncStatus(st);
          if (!st.running) {
            setSyncTick((t) => t + 1);
          }
        })
        .catch(() => {});
    }, 1500);
    return () => clearInterval(id);
  }, [syncStatus?.running]);

  const startSync = async (mode) => {
    try {
      const res = await fetchJSON('/api/sync/start', {
        method: 'POST',
        body: JSON.stringify({ mode }),
      });
      if (res.status) setSyncStatus(res.status);
    } catch {
      // handled gracefully
    }
  };

  const counts = overview?.counts || {};
  const vix = overview?.india_vix || {};

  return (
    <div className="min-h-screen flex flex-col bg-[#060911] text-slate-100">
      {/* Top Navbar */}
      <header className="sticky top-0 z-30 border-b border-slate-800/90 bg-[#060911]/90 backdrop-blur-md">
        <div className="max-w-[1440px] mx-auto px-4 sm:px-6 py-3 flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-emerald-400 to-cyan-500 flex items-center justify-center text-slate-950 font-black shadow-lg shadow-emerald-500/20">
              <BarChart3 className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-base sm:text-lg font-extrabold tracking-tight text-slate-100">
                  BharatMarket Pulse
                </h1>
                <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                  NSE • F&amp;O TERMINAL
                </span>
              </div>
              <p className="text-[11px] text-slate-400">
                {(counts.total_companies || 0).toLocaleString('en-IN')} Indian Companies Registered •{' '}
                <span className="text-emerald-400 font-mono-num">
                  {(counts.synced_companies || 0).toLocaleString('en-IN')} Live Synced
                </span>{' '}
                • India VIX <span className="text-indigo-300 font-mono-num">{vix.vix ?? '—'}</span>
              </p>
            </div>
          </div>

          {/* Navigation Tabs */}
          <nav className="flex items-center gap-1 bg-slate-900/90 p-1 rounded-xl border border-slate-800">
            {[
              { id: 'screener', label: 'Returns Screener (3M–5Y)', icon: Activity },
              { id: 'fo', label: 'F&O Trend & Timing', icon: CandlestickChart },
              { id: 'fixer', label: 'Registry Fixer & Audit', icon: Wrench },
            ].map((tab) => {
              const Icon = tab.icon;
              const active = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  onClick={() => setActiveTab(tab.id)}
                  className={`px-3.5 py-2 rounded-lg text-xs font-semibold transition flex items-center gap-1.5 ${
                    active
                      ? 'bg-emerald-500 text-slate-950 shadow-sm'
                      : 'text-slate-300 hover:text-white hover:bg-slate-800/70'
                  }`}
                >
                  <Icon className="w-3.5 h-3.5" />
                  {tab.label}
                </button>
              );
            })}
          </nav>

          {/* Sync Actions */}
          <div className="flex items-center gap-2">
            {syncStatus.running ? (
              <div className="px-3 py-1.5 rounded-xl bg-slate-900 border border-emerald-500/40 text-xs flex items-center gap-2.5">
                <RefreshCw className="w-3.5 h-3.5 text-emerald-400 animate-spin" />
                <div>
                  <div className="font-mono-num text-emerald-300 font-semibold">
                    Syncing {syncStatus.completed}/{syncStatus.total} ({syncStatus.progress_pct}%)
                  </div>
                  <div className="w-32 h-1 bg-slate-800 rounded-full overflow-hidden mt-1">
                    <div
                      className="h-full bg-emerald-400 transition-all"
                      style={{ width: `${syncStatus.progress_pct}%` }}
                    />
                  </div>
                </div>
              </div>
            ) : (
              <>
                <button
                  onClick={() => startSync('fo_only')}
                  className="px-3 py-1.5 rounded-xl bg-slate-900 hover:bg-slate-800 text-xs font-semibold text-indigo-300 border border-indigo-500/30 transition flex items-center gap-1.5"
                >
                  <RefreshCw className="w-3.5 h-3.5" /> Sync F&amp;O ({counts.fo_companies || 218})
                </button>
                <button
                  onClick={() => startSync('unsynced')}
                  className="px-3 py-1.5 rounded-xl bg-emerald-500/15 hover:bg-emerald-500/25 text-xs font-semibold text-emerald-300 border border-emerald-500/35 transition flex items-center gap-1.5"
                >
                  <DatabaseZap className="w-3.5 h-3.5" /> Sync Remaining ({Math.max(0, (counts.total_companies || 0) - (counts.synced_companies || 0))})
                </button>
              </>
            )}
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="flex-1 max-w-[1440px] w-full mx-auto px-4 sm:px-6 py-6">
        {activeTab === 'screener' && (
          <ScreenerView
            overview={overview}
            onSelectCompany={setSelectedSymbol}
            syncTick={syncTick}
          />
        )}
        {activeTab === 'fo' && (
          <FOAnalyzerView
            onSelectCompany={setSelectedSymbol}
            syncTick={syncTick}
          />
        )}
        {activeTab === 'fixer' && (
          <FixerView
            overview={overview}
            onRegistryFixed={() => setSyncTick((t) => t + 1)}
          />
        )}
      </main>

      {/* Footer */}
      <footer className="border-t border-slate-800/80 py-4 px-6 text-center text-[11px] text-slate-500">
        BharatMarket Pulse • Official NSE Equity &amp; F&amp;O Registry + Corporate-Action-Adjusted Returns (3M, 4M, 5M, 1Y, 3Y, 5Y) • For research &amp; educational analysis only, not SEBI-registered investment advice.
      </footer>

      {/* Detail Modal */}
      {selectedSymbol && (
        <CompanyModal
          symbol={selectedSymbol}
          onClose={() => setSelectedSymbol(null)}
          onUpdated={() => setSyncTick((t) => t + 1)}
        />
      )}
    </div>
  );
}
