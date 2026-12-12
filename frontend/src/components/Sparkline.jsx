import React, { useMemo, useState } from 'react';
import { formatINR } from '../api';

export function Sparkline({ data = [], width = 86, height = 28 }) {
  if (!data || data.length < 2) {
    return <span className="text-[11px] text-slate-600 font-mono-num">No chart</span>;
  }
  const min = Math.min(...data);
  const max = Math.max(...data);
  const span = max - min || 1;
  const pts = data
    .map((v, i) => {
      const x = (i / (data.length - 1)) * width;
      const y = height - ((v - min) / span) * (height - 4) - 2;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(' ');
  const isUp = data[data.length - 1] >= data[0];
  const stroke = isUp ? '#34d399' : '#fb7185';

  return (
    <svg width={width} height={height} className="overflow-visible">
      <polyline
        fill="none"
        stroke={stroke}
        strokeWidth="1.75"
        strokeLinecap="round"
        strokeLinejoin="round"
        points={pts}
      />
    </svg>
  );
}

export function PriceHistoryChart({ series = [], dma20, dma50, dma200 }) {
  const [rangeDays, setRangeDays] = useState(150);
  const [hoverIdx, setHoverIdx] = useState(null);

  const sliced = useMemo(() => {
    if (!series || series.length === 0) return [];
    const tradingDays = rangeDays === 90 ? 63 : rangeDays === 120 ? 84 : rangeDays === 150 ? 105 : 252;
    return series.slice(-tradingDays);
  }, [series, rangeDays]);

  if (sliced.length < 2) {
    return (
      <div className="h-56 flex items-center justify-center rounded-xl border border-slate-800 bg-slate-900/50 text-sm text-slate-400">
        Insufficient historical bars to render chart.
      </div>
    );
  }

  const W = 720;
  const H = 230;
  const PAD = 18;
  const closes = sliced.map((d) => d.close);
  const min = Math.min(...closes);
  const max = Math.max(...closes);
  const span = max - min || 1;

  const points = sliced.map((d, i) => {
    const x = PAD + (i / (sliced.length - 1)) * (W - PAD * 2);
    const y = PAD + (1 - (d.close - min) / span) * (H - PAD * 2);
    return { x, y, ...d };
  });

  const linePath = points.map((p, i) => `${i === 0 ? 'M' : 'L'} ${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join(' ');
  const areaPath = `${linePath} L ${points[points.length - 1].x.toFixed(1)} ${H - PAD} L ${points[0].x.toFixed(1)} ${H - PAD} Z`;
  const isUp = closes[closes.length - 1] >= closes[0];
  const color = isUp ? '#10b981' : '#f43f5e';
  const periodRet = (((closes[closes.length - 1] - closes[0]) / closes[0]) * 100).toFixed(2);
  const activePt = hoverIdx !== null && points[hoverIdx] ? points[hoverIdx] : points[points.length - 1];

  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
        <div>
          <div className="text-xs text-slate-400">
            {activePt.date} • Close <span className="text-slate-100 font-semibold font-mono-num">₹{formatINR(activePt.close)}</span>
          </div>
          <div className="text-xs mt-0.5 text-slate-400">
            Window Return:{' '}
            <span className={`font-mono-num font-semibold ${Number(periodRet) >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
              {Number(periodRet) > 0 ? `+${periodRet}%` : `${periodRet}%`}
            </span>
            {dma20 ? <span className="ml-3 text-sky-400 font-mono-num">20DMA: ₹{formatINR(dma20)}</span> : null}
            {dma50 ? <span className="ml-3 text-amber-400 font-mono-num">50DMA: ₹{formatINR(dma50)}</span> : null}
            {dma200 ? <span className="ml-3 text-purple-400 font-mono-num">200DMA: ₹{formatINR(dma200)}</span> : null}
          </div>
        </div>
        <div className="flex items-center gap-1 bg-slate-950/80 p-1 rounded-lg border border-slate-800">
          {[
            { label: '3M', days: 90 },
            { label: '4M', days: 120 },
            { label: '5M', days: 150 },
            { label: '1Y', days: 365 },
          ].map((opt) => (
            <button
              key={opt.days}
              onClick={() => setRangeDays(opt.days)}
              className={`px-2.5 py-1 text-xs font-medium rounded-md transition ${
                rangeDays === opt.days
                  ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/40'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              {opt.label}
            </button>
          ))}
        </div>
      </div>

      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="w-full h-52 select-none"
        onMouseLeave={() => setHoverIdx(null)}
        onMouseMove={(e) => {
          const rect = e.currentTarget.getBoundingClientRect();
          const relX = ((e.clientX - rect.left) / rect.width) * W;
          const idx = Math.min(
            points.length - 1,
            Math.max(0, Math.round(((relX - PAD) / (W - PAD * 2)) * (points.length - 1)))
          );
          setHoverIdx(idx);
        }}
      >
        <defs>
          <linearGradient id="chartGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={color} stopOpacity="0.28" />
            <stop offset="100%" stopColor={color} stopOpacity="0.0" />
          </linearGradient>
        </defs>
        <path d={areaPath} fill="url(#chartGrad)" />
        <path d={linePath} fill="none" stroke={color} strokeWidth="2.2" strokeLinecap="round" />
        {hoverIdx !== null && points[hoverIdx] && (
          <>
            <line
              x1={points[hoverIdx].x}
              y1={PAD}
              x2={points[hoverIdx].x}
              y2={H - PAD}
              stroke="#475569"
              strokeDasharray="3 3"
            />
            <circle cx={points[hoverIdx].x} cy={points[hoverIdx].y} r="4.5" fill={color} stroke="#0f172a" strokeWidth="2" />
          </>
        )}
      </svg>
    </div>
  );
}
