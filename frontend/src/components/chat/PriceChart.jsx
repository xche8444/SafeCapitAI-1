import React, { useMemo } from 'react';
import { relativeTime } from './EvidenceCard';

/* ──────────────────────────────────────────────────────────────────────────
   Right-rail live price chart for the active asset. Reads the close series the
   backend now returns (data.series = [{t, c}]). Falls back gracefully when the
   feed is rate-limited / empty.
   ────────────────────────────────────────────────────────────────────────── */

const num = (v) => {
  const n = typeof v === 'string' ? parseFloat(v) : v;
  return Number.isFinite(n) ? n : null;
};

function extractSeries(data) {
  if (!data) return [];
  if (Array.isArray(data.series)) {
    return data.series.map((p) => (typeof p === 'object' ? num(p.c ?? p.close ?? p.value) : num(p))).filter((v) => v !== null);
  }
  const legacy = data.closes || data.history;
  if (Array.isArray(legacy)) {
    return legacy.map((p) => (typeof p === 'object' ? num(p.close ?? p.c ?? p.value) : num(p))).filter((v) => v !== null);
  }
  return [];
}

const fmtPrice = (v) => {
  const n = num(v);
  if (n === null) return '—';
  if (n >= 1000) return `$${n.toLocaleString('en-US', { maximumFractionDigits: 0 })}`;
  if (n >= 1) return `$${n.toLocaleString('en-US', { maximumFractionDigits: 2 })}`;
  return `$${n.toFixed(4)}`;
};

export default function PriceChart({ asset, data, asOf }) {
  const series = useMemo(() => extractSeries(data), [data]);
  const price = num(data?.price ?? data?.current_price ?? data?.last_price);
  const changeRaw = num(data?.change_24h_percent ?? data?.percent_change ?? data?.change_24h);
  const rsi = num(data?.rsi);

  const W = 248;
  const H = 96;
  const PAD = 6;

  const path = useMemo(() => {
    if (series.length < 2) return null;
    const min = Math.min(...series);
    const max = Math.max(...series);
    const range = max - min || 1;
    const step = (W - PAD * 2) / (series.length - 1);
    const pts = series.map((v, i) => {
      const x = PAD + i * step;
      const y = PAD + (H - PAD * 2) * (1 - (v - min) / range);
      return [x, y];
    });
    const line = pts.map(([x, y], i) => `${i === 0 ? 'M' : 'L'}${x.toFixed(1)},${y.toFixed(1)}`).join(' ');
    const area = `${line} L${pts[pts.length - 1][0].toFixed(1)},${H - PAD} L${pts[0][0].toFixed(1)},${H - PAD} Z`;
    return { line, area, min, max };
  }, [series]);

  const rising = changeRaw === null ? series.length >= 2 && series[series.length - 1] >= series[0] : changeRaw >= 0;
  const stroke = rising ? '#34d399' : '#fb7185';
  const tone = changeRaw === null ? 'text-slate-400' : changeRaw > 0 ? 'text-emerald-400' : changeRaw < 0 ? 'text-rose-400' : 'text-slate-400';

  return (
    <div className="rounded-2xl border border-cyan-400/20 bg-cyan-500/[0.04] p-4">
      <div className="flex items-center justify-between">
        <div>
          <div className="text-[11px] font-medium uppercase tracking-wider text-slate-500">Live price</div>
          <div className="mt-0.5 text-lg font-semibold text-white">{asset?.symbol}</div>
        </div>
        <div className="text-right">
          <div className="text-xl font-semibold tabular-nums text-white">{fmtPrice(price)}</div>
          {changeRaw !== null && (
            <div className={`text-xs font-medium tabular-nums ${tone}`}>
              {changeRaw > 0 ? '+' : ''}
              {changeRaw.toFixed(2)}%
            </div>
          )}
        </div>
      </div>

      <div className="mt-3">
        {path ? (
          <svg width={W} height={H} className="w-full overflow-visible" viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none">
            <defs>
              <linearGradient id="pc-fill" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={stroke} stopOpacity="0.18" />
                <stop offset="100%" stopColor={stroke} stopOpacity="0" />
              </linearGradient>
            </defs>
            <path d={path.area} fill="url(#pc-fill)" />
            <path d={path.line} fill="none" stroke={stroke} strokeWidth="1.5" strokeLinejoin="round" strokeLinecap="round" />
          </svg>
        ) : (
          <div className="flex h-[96px] items-center justify-center rounded-lg border border-dashed border-white/10 text-center text-[11px] text-slate-500">
            实时价格暂不可用<br />(数据源限流中)
          </div>
        )}
      </div>

      <div className="mt-2 flex items-center justify-between text-[11px] text-slate-500 tabular-nums">
        <span>{rsi !== null ? `RSI ${rsi.toFixed(0)}` : asset?.market}</span>
        {asOf && <span title={asOf}>live · {relativeTime(asOf)} · 30s</span>}
      </div>
    </div>
  );
}
