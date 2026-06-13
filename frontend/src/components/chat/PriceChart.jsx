import React, { useMemo } from 'react';
import DashboardTradeChartSingle from '../DashboardTradeChartSingle';
import { relativeTime } from './EvidenceCard';

/* ──────────────────────────────────────────────────────────────────────────
   Right-rail live K-line for the active asset. Reuses the dashboard's
   candlestick component (DashboardTradeChartSingle) for visual consistency.
   Fed by the backend OHLC series (data.series = [{t,o,h,l,c,v}]).
   ────────────────────────────────────────────────────────────────────────── */

const num = (v) => {
  const n = typeof v === 'string' ? parseFloat(v) : v;
  return Number.isFinite(n) ? n : null;
};

const fmtPrice = (v) => {
  const n = num(v);
  if (n === null) return '—';
  if (n >= 1000) return `$${n.toLocaleString('en-US', { maximumFractionDigits: 0 })}`;
  if (n >= 1) return `$${n.toLocaleString('en-US', { maximumFractionDigits: 2 })}`;
  return `$${n.toFixed(4)}`;
};

function toTickerData(series) {
  if (!Array.isArray(series)) return [];
  return series
    .map((p) => {
      const close = num(p.c ?? p.close ?? p.value ?? p);
      if (close === null) return null;
      const open = num(p.o ?? p.open) ?? close;
      const high = num(p.h ?? p.high) ?? Math.max(open, close);
      const low = num(p.l ?? p.low) ?? Math.min(open, close);
      const ts = num(p.t ?? p.timestamp);
      const date = ts
        ? new Date(ts).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })
        : '';
      return { date, timestamp: ts, open, high, low, close, price: close, volume: num(p.v ?? p.volume) ?? 0 };
    })
    .filter(Boolean);
}

export default function PriceChart({ asset, data, asOf }) {
  const tickerData = useMemo(() => toTickerData(data?.series), [data]);
  const price = num(data?.price ?? data?.current_price ?? data?.last_price);
  const changeRaw = num(data?.change_24h_percent ?? data?.percent_change ?? data?.change_24h);
  const rsi = num(data?.rsi);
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

      <div className="mt-3 -mx-1">
        {tickerData.length >= 2 ? (
          <DashboardTradeChartSingle tickerData={tickerData} height={200} />
        ) : (
          <div className="flex h-[180px] items-center justify-center rounded-lg border border-dashed border-white/10 text-center text-[11px] leading-relaxed text-slate-500">
            实时 K 线暂不可用<br />(数据源限流中,稍后自动恢复)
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
