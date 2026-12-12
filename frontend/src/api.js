export async function fetchJSON(url, options = {}) {
  const res = await fetch(url, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  });
  if (!res.ok) {
    const errText = await res.text();
    throw new Error(errText || `HTTP ${res.status}`);
  }
  return res.json();
}

export function formatINR(val, decimals = 2) {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return '—';
  return Number(val).toLocaleString('en-IN', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
}

export function formatPct(val, showPlus = true) {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return '—';
  const num = Number(val);
  const sign = showPlus && num > 0 ? '+' : '';
  return `${sign}${num.toFixed(2)}%`;
}

export function pctColorClass(val) {
  if (val === null || val === undefined) return 'text-slate-500';
  const num = Number(val);
  if (num > 0) return 'text-emerald-400';
  if (num < 0) return 'text-rose-400';
  return 'text-slate-300';
}

export function pctBadgeClass(val) {
  if (val === null || val === undefined) return 'bg-slate-800/70 text-slate-500 border-slate-700/60';
  const num = Number(val);
  if (num >= 25) return 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40';
  if (num > 0) return 'bg-emerald-500/10 text-emerald-400 border-emerald-500/25';
  if (num <= -20) return 'bg-rose-500/20 text-rose-300 border-rose-500/40';
  if (num < 0) return 'bg-rose-500/10 text-rose-400 border-rose-500/25';
  return 'bg-slate-800 text-slate-300 border-slate-700';
}
