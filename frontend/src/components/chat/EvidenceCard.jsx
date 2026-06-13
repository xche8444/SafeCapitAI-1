import React from 'react';
import { useNavigate } from 'react-router-dom';

/* ──────────────────────────────────────────────────────────────────────────
   Evidence cards — every number carries source + timestamp.
   Shell: header (source label · status dot · relative time) / body / action row.
   ────────────────────────────────────────────────────────────────────────── */

const STATUS_DOT = {
  ok: 'bg-emerald-400',
  empty: 'bg-slate-500',
  error: 'bg-rose-400',
  timeout: 'bg-amber-400',
};

export function relativeTime(iso) {
  if (!iso) return '';
  const delta = Date.now() - new Date(iso).getTime();
  if (Number.isNaN(delta)) return '';
  const seconds = Math.max(0, Math.floor(delta / 1000));
  if (seconds < 60) return `${seconds}s ago`;
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  return `${Math.floor(hours / 24)}d ago`;
}

const num = (value) => {
  const parsed = typeof value === 'string' ? parseFloat(value) : value;
  return Number.isFinite(parsed) ? parsed : null;
};

const fmtPrice = (value) => {
  const parsed = num(value);
  if (parsed === null) return null;
  if (parsed >= 1000) return `$${parsed.toLocaleString('en-US', { maximumFractionDigits: 0 })}`;
  if (parsed >= 1) return `$${parsed.toLocaleString('en-US', { maximumFractionDigits: 2 })}`;
  return `$${parsed.toFixed(4)}`;
};

const fmtPct = (value) => {
  const parsed = num(value);
  if (parsed === null) return null;
  return `${parsed > 0 ? '+' : ''}${parsed.toFixed(2)}%`;
};

const pctTone = (value) => {
  const parsed = num(value);
  if (parsed === null) return 'text-slate-400';
  if (parsed > 0) return 'text-emerald-400';
  if (parsed < 0) return 'text-rose-400';
  return 'text-slate-400';
};

function Sparkline({ values = [] }) {
  const points = values.map(num).filter((v) => v !== null);
  if (points.length < 2) return null;
  const min = Math.min(...points);
  const max = Math.max(...points);
  const range = max - min || 1;
  const width = 120;
  const height = 32;
  const step = width / (points.length - 1);
  const path = points
    .map((v, i) => `${i === 0 ? 'M' : 'L'}${(i * step).toFixed(1)},${(height - ((v - min) / range) * height).toFixed(1)}`)
    .join(' ');
  const rising = points[points.length - 1] >= points[0];
  return (
    <svg width={width} height={height} className="overflow-visible" aria-hidden="true">
      <path d={path} fill="none" stroke={rising ? '#34d399' : '#fb7185'} strokeWidth="1.5" strokeLinejoin="round" />
    </svg>
  );
}

/* ── Per-type bodies ─────────────────────────────────────────────────────── */

function PriceBody({ data }) {
  const price = fmtPrice(data.price ?? data.current_price ?? data.last_price);
  const changeRaw = data.change_24h_percent ?? data.percent_change ?? data.change_24h;
  const change = fmtPct(changeRaw);
  const rsi = num(data.rsi);
  const high = fmtPrice(data.high_24h);
  const low = fmtPrice(data.low_24h);
  const series = data.history || data.closes || [];
  return (
    <div className="flex items-end justify-between gap-4">
      <div>
        <div className="flex items-baseline gap-3">
          {price && <span className="text-2xl font-semibold tabular-nums text-white">{price}</span>}
          {change && <span className={`text-sm font-medium tabular-nums ${pctTone(changeRaw)}`}>{change}</span>}
        </div>
        <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-400 tabular-nums">
          {high && <span>H {high}</span>}
          {low && <span>L {low}</span>}
          {rsi !== null && <span>RSI {rsi.toFixed(0)}</span>}
        </div>
      </div>
      <Sparkline values={Array.isArray(series) ? series.map((p) => (typeof p === 'object' ? p.close ?? p.price ?? p.value : p)) : []} />
    </div>
  );
}

function sentimentTone(label) {
  const normalized = (label || '').toLowerCase();
  if (normalized.includes('pos') || normalized.includes('bull')) return { text: 'text-emerald-400', bar: 'bg-emerald-400' };
  if (normalized.includes('neg') || normalized.includes('bear')) return { text: 'text-rose-400', bar: 'bg-rose-400' };
  return { text: 'text-slate-300', bar: 'bg-slate-400' };
}

function SentimentBody({ data }) {
  const label = data.sentiment_label || data.sentiment || data.label || 'neutral';
  const score = num(data.sentiment_score ?? data.average_score ?? data.score);
  const count = num(data.article_count ?? data.count);
  const tone = sentimentTone(label);
  const width = score === null ? 50 : Math.min(100, Math.max(0, (score + 1) * 50));
  const items = data.items || data.articles || data.headlines || [];
  return (
    <div>
      <div className="flex items-center justify-between">
        <span className={`text-sm font-medium capitalize ${tone.text}`}>{label}</span>
        <span className="text-xs text-slate-400 tabular-nums">
          {score !== null && <span className="mr-2">{score > 0 ? '+' : ''}{score.toFixed(2)}</span>}
          {count !== null && `${count} items`}
        </span>
      </div>
      <div className="mt-2 h-1 rounded-full bg-white/10">
        <div className={`h-1 rounded-full ${tone.bar}`} style={{ width: `${width}%` }} />
      </div>
      {Array.isArray(items) && items.length > 0 && (
        <ul className="mt-3 space-y-1.5">
          {items.slice(0, 3).map((item, i) => {
            const title = item.title || item.headline || item.summary || '';
            if (!title) return null;
            const url = item.url || item.link || item.source_url;
            return (
              <li key={i} className="truncate text-xs text-slate-400">
                {url ? (
                  <a href={url} target="_blank" rel="noreferrer" className="hover:text-cyan-300">
                    {title}
                  </a>
                ) : (
                  title
                )}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}

function WhaleBody({ data }) {
  const events = data.transactions || data.items || data.events || [];
  if (!Array.isArray(events) || events.length === 0) {
    return <p className="text-xs text-slate-500">No large transactions in the current window.</p>;
  }
  return (
    <ul className="space-y-1.5">
      {events.slice(0, 4).map((tx, i) => {
        const btc = num(tx.value_btc ?? (num(tx.value) !== null ? num(tx.value) / 1e8 : null));
        return (
          <li key={i} className="flex items-center justify-between text-xs tabular-nums">
            <span className="truncate text-slate-400">{(tx.hash || tx.tx_hash || `tx ${i + 1}`).slice(0, 14)}…</span>
            <span className="font-medium text-white">{btc !== null ? `${btc.toFixed(1)} BTC` : tx.value || ''}</span>
          </li>
        );
      })}
    </ul>
  );
}

function ShakeBody({ data }) {
  const events = Array.isArray(data.events) ? data.events : [];
  const assets = Array.isArray(data.assets) ? data.assets : [];
  const source = events.length ? events : assets;
  if (source.length === 0) {
    return <p className="text-xs text-slate-500">No volatility events detected.</p>;
  }
  const labelOf = (item) =>
    typeof item === 'string'
      ? item
      : item.name || item.asset || item.label || item.title || item.date || '';
  return (
    <div>
      <div className="mb-1.5 text-xs text-slate-400">
        {events.length ? 'Recent volatility events' : 'Monitored assets'}
      </div>
      <div className="flex flex-wrap gap-1.5">
        {source.slice(0, 8).map((item, i) => {
          const label = labelOf(item);
          if (!label) return null;
          return (
            <span key={i} className="rounded-full border border-white/10 bg-white/[0.04] px-2 py-0.5 text-xs text-slate-300">
              {label}
            </span>
          );
        })}
      </div>
    </div>
  );
}

const BODY_BY_TYPE = {
  price_tape: PriceBody,
  news_sentiment: SentimentBody,
  social_sentiment: SentimentBody,
  government_macro: SentimentBody,
  whale_events: WhaleBody,
  market_shake: ShakeBody,
};

/* ── Shell ───────────────────────────────────────────────────────────────── */

export function EvidenceSkeleton({ label }) {
  return (
    <div className="rounded-2xl border border-white/10 bg-white/[0.03] p-4">
      <div className="flex items-center gap-2">
        <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-cyan-400" />
        <span className="text-xs text-slate-400">{label}</span>
      </div>
      <div className="mt-3 space-y-2">
        <div className="h-3 w-3/4 animate-pulse rounded bg-white/[0.06]" />
        <div className="h-3 w-1/2 animate-pulse rounded bg-white/[0.06]" />
      </div>
    </div>
  );
}

export default function EvidenceCard({ block, onRetry }) {
  const navigate = useNavigate();
  const { status } = block;
  const Body = BODY_BY_TYPE[block.type];
  const moduleRoute = block.source?.module_route;

  if (status === 'error' || status === 'timeout') {
    return (
      <div className="flex items-center justify-between rounded-2xl border border-rose-400/20 bg-rose-500/[0.04] px-4 py-3">
        <div className="flex items-center gap-2 text-xs text-slate-400">
          <span className={`h-1.5 w-1.5 rounded-full ${STATUS_DOT[status]}`} />
          <span>{block.source?.label || block.id} unavailable</span>
        </div>
        {onRetry && (
          <button
            type="button"
            onClick={() => onRetry(block)}
            className="text-xs font-medium text-cyan-300 hover:text-cyan-200"
          >
            Retry
          </button>
        )}
      </div>
    );
  }

  return (
    <div className="group rounded-2xl border border-white/10 bg-white/[0.03] p-4 transition-colors hover:border-cyan-400/30">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <span className={`h-1.5 w-1.5 rounded-full ${STATUS_DOT[status] || 'bg-slate-500'}`} />
          <span className="text-xs font-medium text-slate-300">{block.source?.label || block.id}</span>
        </div>
        <span className="text-[11px] text-slate-500 tabular-nums" title={block.as_of || ''}>
          {relativeTime(block.as_of)}
        </span>
      </div>
      <div className="mt-3">
        {status === 'empty' || !block.data ? (
          <p className="text-xs text-slate-500">No data for this window.</p>
        ) : Body ? (
          <Body data={block.data} />
        ) : (
          <pre className="overflow-hidden text-xs text-slate-400">{JSON.stringify(block.data).slice(0, 200)}</pre>
        )}
      </div>
      {moduleRoute && (
        <div className="mt-3 border-t border-white/5 pt-2">
          <button
            type="button"
            onClick={() => navigate(moduleRoute)}
            className="text-xs font-medium text-slate-400 transition-colors hover:text-cyan-300"
          >
            Open module →
          </button>
        </div>
      )}
    </div>
  );
}
