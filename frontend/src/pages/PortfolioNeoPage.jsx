import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { useI18n } from '../i18n/i18nContext';
import {
  Activity,
  AlertTriangle,
  BarChart3,
  BrainCircuit,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ChevronUp,
  Copy,
  Edit3,
  FlaskConical,
  Gauge,
  Layers3,
  LineChart,
  PanelLeftOpen,
  Plus,
  RefreshCw,
  Save,
  ShieldCheck,
  Target,
  TrendingDown,
  TrendingUp,
  Trash2,
  WandSparkles,
  X,
} from 'lucide-react';
import {
  Area,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Line,
  ResponsiveContainer,
  ReferenceDot,
  ReferenceLine,
  Scatter,
  ScatterChart,
  Tooltip,
  Treemap,
  XAxis,
  YAxis,
} from 'recharts';
import { useAuth } from '../context/AuthContext';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '../components/ui/tabs';
import PortfolioPageSkeleton from '../components/portfolio/PortfolioPageSkeleton';
import PortfolioEditorSheet from '../components/portfolio/PortfolioEditorSheet';
import PortfolioHoldingsTable from '../components/portfolio/PortfolioHoldingsTable';
import PortfolioCorrelationMatrix from '../components/portfolio/PortfolioCorrelationMatrix';
import portfolioService from '../services/portfolioService';

const CLASS_COLORS = {
  Crypto: '#f59e0b',
  Stocks: '#38bdf8',
  Futures: '#f97316',
  Forex: '#22c55e',
  Cash: '#a78bfa',
};

const RANGE_OPTIONS = ['1M', '3M', '6M', '1Y'];
const PORTFOLIO_LOOKBACK_DAYS = 400;
const PORTFOLIO_PAGE_CACHE_VERSION = 'v5';
const MAX_PORTFOLIO_COUNT = 5;
const PERFORMANCE_VIEW_OPTIONS = [
  { key: 'combined', label: 'Both' },
  { key: 'curve', label: 'Curve' },
  { key: 'returns', label: 'Daily Return' },
];

const getMarketCacheDate = () => {
  const date = new Date();
  while (date.getUTCDay() === 0 || date.getUTCDay() === 6) {
    date.setUTCDate(date.getUTCDate() - 1);
  }
  return date.toISOString().slice(0, 10);
};

const getPortfolioPageCacheKey = (username, portfolioId = 'last') =>
  `portfolio-neo-page:${PORTFOLIO_PAGE_CACHE_VERSION}:${username}:${PORTFOLIO_LOOKBACK_DAYS}:${portfolioId || 'last'}`;

const readPortfolioPageCache = (username, portfolioId = 'last') => {
  if (!username) return null;
  try {
    const cached = JSON.parse(localStorage.getItem(getPortfolioPageCacheKey(username, portfolioId)) || 'null');
    if (!cached?.data?.success) return null;
    const cachedMarketDate = cached.data?.meta?.cache?.market_cache_date;
    if (cachedMarketDate && cachedMarketDate !== getMarketCacheDate()) return null;
    return cached;
  } catch (_cacheError) {
    return null;
  }
};

const writePortfolioPageCache = (username, response) => {
  if (!username || !response?.success) return;
  const activeId = response?.active_portfolio_id || response?.portfolio?.portfolio_id || 'default';
  const entry = JSON.stringify({ savedAt: Date.now(), data: response });
  try {
    localStorage.setItem(getPortfolioPageCacheKey(username, activeId), entry);
    localStorage.setItem(getPortfolioPageCacheKey(username, 'last'), entry);
  } catch (_cacheError) {
    // Browser storage is best-effort; backend DB cache remains authoritative.
  }
};

const removePortfolioPageCache = (username, portfolioId) => {
  if (!username) return;
  try {
    if (portfolioId) {
      localStorage.removeItem(getPortfolioPageCacheKey(username, portfolioId));
    }
    localStorage.removeItem(getPortfolioPageCacheKey(username, 'last'));
  } catch (_cacheError) {
    // Best-effort local cache cleanup.
  }
};
const FALLBACK_CUSTOM_STRESS_FACTOR_DEFINITIONS = [
  {
    key: 'equity_market_return_pct',
    label: 'Equity Market Move',
    group: 'Core Market',
    helper: 'Broad equity and risk-asset return shock. Negative values model selloffs.',
  },
  {
    key: 'implied_volatility_shift_pct',
    label: 'Implied Volatility Shift',
    group: 'Core Market',
    helper: 'Positive values mean volatility rises. Higher volatility usually drags risky assets lower.',
  },
  {
    key: 'risk_free_rate_shift_pct',
    label: 'Risk-Free Rate Shift',
    group: 'Rates & Credit',
    helper: 'Positive values mean higher discount rates and tighter financial conditions.',
  },
  {
    key: 'credit_spread_shift_pct',
    label: 'Credit Spread Shift',
    group: 'Rates & Credit',
    helper: 'Positive values mean wider spreads and tighter credit availability.',
  },
  {
    key: 'crypto_liquidity_shock_pct',
    label: 'Crypto Liquidity Shock',
    group: 'Funding & Liquidity',
    helper: 'Negative values model a crypto-specific funding or market-depth crunch.',
  },
  {
    key: 'fx_shock_pct',
    label: 'FX Pair Move',
    group: 'Cross-Asset',
    helper: 'Direct move of the held FX pair. Positive values mean the pair price rises.',
  },
  {
    key: 'commodity_price_return_pct',
    label: 'Commodity Price Move',
    group: 'Cross-Asset',
    helper: 'Direct move for commodity-linked futures and metals exposures.',
  },
];

const clampRangeCount = {
  '1M': 22,
  '3M': 66,
  '6M': 132,
  '1Y': 252,
};

const healthSurface = {
  HEALTHY: 'border-emerald-500/25 bg-[radial-gradient(circle_at_top_left,rgba(16,185,129,0.16),transparent_55%),rgba(8,15,29,0.92)]',
  STRESSED: 'border-amber-500/25 bg-[radial-gradient(circle_at_top_left,rgba(245,158,11,0.14),transparent_55%),rgba(8,15,29,0.92)]',
  FRAGILE: 'border-rose-500/25 bg-[radial-gradient(circle_at_top_left,rgba(244,63,94,0.18),transparent_55%),rgba(8,15,29,0.92)]',
};

const formatSigned = (value, digits = 1, suffix = '%') => {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return 'N/A';
  const numeric = Number(value);
  return `${numeric >= 0 ? '+' : ''}${numeric.toFixed(digits)}${suffix}`;
};

const formatPlain = (value, digits = 1, suffix = '%') => {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return 'N/A';
  return `${Number(value).toFixed(digits)}${suffix}`;
};

const formatCurrency = (value, currency = 'USD') => {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return 'N/A';
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: currency || 'USD',
    maximumFractionDigits: 0,
  }).format(Number(value));
};

const formatChartDate = (value) => {
  if (!value) return 'Unknown date';
  const parsed = new Date(`${value}T00:00:00`);
  if (Number.isNaN(parsed.getTime())) return value;
  return parsed.toLocaleDateString('en-AU', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  });
};

const getReturnTextTone = (value) => {
  const numeric = Number(value);
  if (Number.isNaN(numeric)) return 'text-slate-200';
  if (numeric > 0) return 'text-emerald-300';
  if (numeric < 0) return 'text-rose-300';
  return 'text-slate-200';
};

const getDailyReturnBarColor = (value) => {
  const numeric = Number(value);
  if (Number.isNaN(numeric)) return '#64748b';
  if (numeric > 0) return '#34d399';
  if (numeric < 0) return '#fb7185';
  return '#94a3b8';
};

function PortfolioPerformanceTooltip({
  active,
  payload,
  label,
  showDrawdown,
  chartMode,
  curveLabel = 'Reference NAV',
  curveValueKey = 'curve_level',
  curveValueFormatter,
}) {
  if (!active || !payload?.length) return null;

  const point = payload.find((item) => item?.payload)?.payload;
  if (!point) return null;

  const activeCurveLabel = showDrawdown ? 'Drawdown' : curveLabel;
  const curveValue = showDrawdown
    ? formatPlain(point.drawdown_pct, 2)
    : (curveValueFormatter ? curveValueFormatter(point[curveValueKey], point) : formatPlain(point[curveValueKey], 2, ''));
  const returnTone = getReturnTextTone(point.daily_return_pct);

  return (
    <div className="min-w-[220px] rounded-2xl border border-border/80 bg-slate-950/95 px-4 py-3 shadow-[0_16px_45px_rgba(15,23,42,0.45)] backdrop-blur-xl">
      <div className="text-xs font-semibold uppercase tracking-[0.18em] text-slate-400">Performance Snapshot</div>
      <div className="mt-2 text-sm font-semibold text-white">{formatChartDate(label)}</div>
      <div className="mt-3 space-y-2 text-sm">
        {chartMode !== 'returns' ? (
          <div className="flex items-center justify-between gap-4">
            <span className="text-slate-400">{activeCurveLabel}</span>
            <span className="font-semibold text-sky-300">{curveValue}</span>
          </div>
        ) : null}
        {chartMode !== 'curve' ? (
          <div className="flex items-center justify-between gap-4">
            <span className="text-slate-400">Daily Return</span>
            <span className={`font-semibold ${returnTone}`}>{formatSigned(point.daily_return_pct, 2)}</span>
          </div>
        ) : null}
        {chartMode === 'combined' ? (
          <div className="rounded-xl border border-white/5 bg-white/[0.03] px-3 py-2 text-xs text-slate-400">
            Hover aligns the close-to-close move with the reference portfolio level for the same day.
          </div>
        ) : null}
      </div>
    </div>
  );
}

function buildEmptyStressScenarioDraft(factorDefinitions = FALLBACK_CUSTOM_STRESS_FACTOR_DEFINITIONS) {
  return {
    scenario_id: null,
    name: '',
    description: '',
    factors: factorDefinitions.reduce((accumulator, item) => {
      accumulator[item.key] = 0;
      return accumulator;
    }, {}),
  };
}

function hydrateStressScenarioDraft(
  scenario,
  factorDefinitions = FALLBACK_CUSTOM_STRESS_FACTOR_DEFINITIONS
) {
  const base = buildEmptyStressScenarioDraft(factorDefinitions);
  return {
    ...base,
    scenario_id: scenario?.scenario_id || null,
    name: scenario?.name || '',
    description: scenario?.description || '',
    factors: {
      ...base.factors,
      ...(scenario?.factors || scenario?.template_factors || {}),
    },
  };
}

function formatScenarioTimestamp(value) {
  if (!value) return 'Saved just now';
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return 'Saved recently';
  return parsed.toLocaleString('en-AU', {
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  });
}

function renderFactorImpactList(items = [], limit = 3) {
  return (items || []).slice(0, limit);
}

function toCumulativeReturn(navValue, baseNav) {
  const nav = Number(navValue);
  const base = Number(baseNav);
  if (!Number.isFinite(nav) || !Number.isFinite(base) || base <= 0) return null;
  return (nav / base - 1) * 100;
}

function buildStressReturnPoints(detail) {
  const intervals = detail?.monte_carlo?.intervals || [];
  const currentNav = Number(detail?.loss?.current_nav || 0);
  if (!currentNav) return [];
  return intervals.map((point) => {
    const p05Return = toCumulativeReturn(point.p05, currentNav);
    const p25Return = toCumulativeReturn(point.p25, currentNav);
    const p50Return = toCumulativeReturn(point.p50, currentNav);
    const p75Return = toCumulativeReturn(point.p75, currentNav);
    const p95Return = toCumulativeReturn(point.p95, currentNav);
    const meanReturn = toCumulativeReturn(point.mean, currentNav);
    return {
      step: point.step,
      label: point.label,
      p05Return,
      p25Return,
      p50Return,
      p75Return,
      p95Return,
      meanReturn,
      range90: Number.isFinite(p95Return) && Number.isFinite(p05Return)
        ? Math.max(0, p95Return - p05Return)
        : null,
      range50: Number.isFinite(p75Return) && Number.isFinite(p25Return)
        ? Math.max(0, p75Return - p25Return)
        : null,
    };
  });
}

function findBreakEvenPoint(points = [], dataKey, label, color, labelPosition = 'top') {
  for (let index = 1; index < points.length; index += 1) {
    const previous = points[index - 1];
    const current = points[index];
    const currentStep = Number(current?.step);
    const previousValue = Number(previous?.[dataKey]);
    const currentValue = Number(current?.[dataKey]);
    if (!Number.isFinite(currentStep) || currentStep <= 1) continue;
    if (!Number.isFinite(previousValue) || !Number.isFinite(currentValue)) continue;
    if (previousValue < 0 && currentValue >= 0) {
      return {
        step: currentStep,
        day: Math.max(1, Math.round(currentStep - 1)),
        value: 0,
        label,
        chartLabel: `${label} +${Math.max(1, Math.round(currentStep - 1))}d`,
        color,
        labelPosition,
      };
    }
  }
  return null;
}

function formatBreakEvenDay(marker) {
  return marker ? `+${marker.day}d` : 'Not within 60d';
}

function StressSpiderDonut({ data = [] }) {
  const cleaned = useMemo(
    () => (data || [])
      .map((item) => ({
        ...item,
        value: Number(item.value || item.weight_pct || 0),
        weight_pct: Number(item.weight_pct || item.value || 0),
      }))
      .filter((item) => item.value > 0),
    [data]
  );
  const total = cleaned.reduce((sum, item) => sum + item.value, 0);

  const segments = useMemo(() => {
    if (!total) return [];
    let cursor = 0;
    return cleaned.map((item) => {
      const startAngle = cursor / total * 360;
      const endAngle = (cursor + item.value) / total * 360;
      const midAngle = (startAngle + endAngle) / 2;
      cursor += item.value;
      return {
        ...item,
        startAngle,
        endAngle,
        midAngle,
      };
    });
  }, [cleaned, total]);

  const labels = useMemo(() => {
    const base = segments.map((segment) => {
      const anchor = polarPoint(150, 104, 62, segment.midAngle);
      const elbow = polarPoint(150, 104, 83, segment.midAngle);
      const rightSide = elbow.x >= 150;
      return {
        ...segment,
        anchor,
        elbow,
        rightSide,
        labelX: rightSide ? 278 : 22,
        targetY: Math.max(22, Math.min(184, elbow.y)),
      };
    });
    const right = distributeLabelYs(base.filter((label) => label.rightSide), 22, 184, 20);
    const left = distributeLabelYs(base.filter((label) => !label.rightSide), 22, 184, 20);
    return [...right, ...left];
  }, [segments]);

  if (!segments.length) {
    return <div className="portfolio-neo-scenario-detail-empty">No allocation data.</div>;
  }

  return (
    <div className="portfolio-neo-scenario-spider">
      <svg viewBox="0 0 300 204" className="portfolio-neo-scenario-spider-svg" role="img" aria-label="Stress allocation spider donut">
        <circle cx="150" cy="104" r="40" className="portfolio-neo-donut-core" />
        {segments.map((segment) => {
          const start = segment.startAngle + 0.8;
          const end = Math.max(start + 0.25, segment.endAngle - 0.8);
          return (
            <path
              key={segment.asset_class}
              d={annularSegmentPath(150, 104, 40, 62, start, end)}
              fill={segment.fill}
              className={`portfolio-neo-donut-segment ${segment.isLoss ? 'is-loss' : ''}`}
            />
          );
        })}
        {labels.map((label) => (
          <g
            key={`${label.asset_class}-scenario-label`}
            className={`portfolio-neo-spider-label ${label.isLoss ? 'is-loss' : ''}`}
          >
            <path
              d={`M ${label.anchor.x.toFixed(1)} ${label.anchor.y.toFixed(1)} L ${label.elbow.x.toFixed(1)} ${label.elbow.y.toFixed(1)} L ${label.rightSide ? label.labelX - 7 : label.labelX + 7} ${label.labelY.toFixed(1)}`}
              stroke={label.fill}
              strokeWidth="1.3"
              fill="none"
            />
            <circle cx={label.elbow.x} cy={label.elbow.y} r="2.5" fill={label.fill} />
            <text
              x={label.labelX}
              y={label.labelY - 3}
              textAnchor={label.rightSide ? 'end' : 'start'}
              className="portfolio-neo-spider-name"
            >
              {label.asset_class}
            </text>
            <text
              x={label.labelX}
              y={label.labelY + 12}
              textAnchor={label.rightSide ? 'end' : 'start'}
              className="portfolio-neo-spider-value"
            >
              {Number(label.weight_pct || label.value || 0).toFixed(1)}%
            </text>
          </g>
        ))}
      </svg>
    </div>
  );
}

function StressAllocationPies({ data = [], loss }) {
  const normalized = (data || [])
    .filter((item) => Number(item.current_weight_pct) > 0 || Number(item.stressed_weight_pct) > 0)
    .map((item) => ({
      ...item,
      fill: CLASS_COLORS[item.asset_class] || '#64748b',
      current_weight_pct: Number(item.current_weight_pct || 0),
      stressed_weight_pct: Number(item.stressed_weight_pct || 0),
      weight_delta_pct: Number(item.weight_delta_pct || 0),
    }));

  if (!normalized.length) {
    return (
      <div className="portfolio-neo-scenario-detail-empty">
        Allocation shift is unavailable for this scenario.
      </div>
    );
  }

  const currentData = normalized.map((item) => ({
    asset_class: item.asset_class,
    fill: item.fill,
    value: item.current_weight_pct,
    weight_pct: item.current_weight_pct,
    count: item.asset_count,
  }));
  const currentNav = Number(loss?.current_nav || 0);
  const stressedNav = Number(loss?.stressed_nav || 0);
  const portfolioHitPct = Number(loss?.portfolio_hit_pct || 0);
  const lossPct = Math.max(0, -portfolioHitPct);
  const postShockScale = currentNav > 0 && stressedNav > 0
    ? Math.min(1, Math.max(0, stressedNav / currentNav))
    : Math.min(1, Math.max(0, 1 + portfolioHitPct / 100));
  const rowsWithPostShock = normalized.map((item) => ({
    ...item,
    post_shock_weight_pct: item.stressed_weight_pct * postShockScale,
  }));
  const impliedLossPct = Math.max(
    lossPct,
    100 - rowsWithPostShock.reduce((sum, item) => sum + Number(item.post_shock_weight_pct || 0), 0)
  );
  const stressedData = [
    ...rowsWithPostShock.map((item) => ({
      asset_class: item.asset_class,
      fill: item.fill,
      value: item.post_shock_weight_pct,
      weight_pct: item.post_shock_weight_pct,
      count: item.asset_count,
    })),
    ...(impliedLossPct > 0.05 ? [{
      asset_class: 'Loss',
      fill: '#fb7185',
      value: impliedLossPct,
      weight_pct: impliedLossPct,
      isLoss: true,
    }] : []),
  ];
  const shiftRows = [
    ...rowsWithPostShock.map((item) => ({
      ...item,
      shift_pct: item.post_shock_weight_pct - item.current_weight_pct,
    })),
    ...(impliedLossPct > 0.05 ? [{
      asset_class: 'Loss',
      fill: '#fb7185',
      current_weight_pct: 0,
      post_shock_weight_pct: impliedLossPct,
      shift_pct: impliedLossPct,
      isLoss: true,
    }] : []),
  ];

  return (
    <div className="portfolio-neo-scenario-pies">
      <div className="portfolio-neo-scenario-pie-card">
        <span>Before event</span>
        <StressSpiderDonut data={currentData} />
      </div>
      <div className="portfolio-neo-scenario-pie-card">
        <span>After event shock</span>
        <StressSpiderDonut data={stressedData} />
      </div>
      <div className="portfolio-neo-scenario-shift-list">
        {shiftRows.map((item) => (
          <div key={item.asset_class} className="portfolio-neo-scenario-shift-row">
            <span>
              <i style={{ background: item.fill }} />
              <b>{item.asset_class}</b>
              <small>{formatPlain(item.current_weight_pct, 1)} {'->'} {formatPlain(item.post_shock_weight_pct, 1)}</small>
            </span>
            <strong className={item.shift_pct >= 0 && !item.isLoss ? 'text-emerald-300' : 'text-rose-300'}>
              {formatSigned(item.shift_pct, 1)}
            </strong>
          </div>
        ))}
      </div>
    </div>
  );
}

function StressMonteCarloCone({ detail }) {
  const plottedData = buildStressReturnPoints(detail);
  const goodNewsBreakEven = findBreakEvenPoint(plottedData, 'p95Return', 'Good-news', '#86efac', 'top');
  const coreBreakEven = findBreakEvenPoint(plottedData, 'p75Return', 'Core', '#22d3ee', 'bottom');
  const breakEvenMarkers = [goodNewsBreakEven, coreBreakEven].filter(Boolean);
  const allReturns = plottedData
    .flatMap((point) => [point.p05Return, point.p95Return, point.p50Return, point.meanReturn])
    .filter((value) => Number.isFinite(value));
  const minReturn = allReturns.length ? Math.min(...allReturns) : -10;
  const maxReturn = allReturns.length ? Math.max(...allReturns) : 10;
  const span = Math.max(1, maxReturn - minReturn);
  const pad = Math.max(0.8, span * 0.12);
  const yDomain = [
    Math.floor((minReturn - pad) * 10) / 10,
    Math.ceil((maxReturn + pad) * 10) / 10,
  ];

  if (plottedData.length < 3) {
    return (
      <div className="portfolio-neo-scenario-detail-empty">
        Cumulative return simulation is unavailable for this scenario.
      </div>
    );
  }

  const tooltipContent = ({ active, payload }) => {
    if (!active || !payload?.length) return null;
    const row = payload[0]?.payload || {};
    const dayLabel = Number(row.step) <= 1
      ? (Number(row.step) === 0 ? 'Current portfolio' : 'Event shock')
      : `Simulation day ${Number(row.step) - 1}`;
    return (
      <div className="portfolio-neo-scenario-chart-tooltip">
        <strong>{dayLabel}</strong>
        <span>Bad case: {formatSigned(row.p05Return, 1)}</span>
        <span>Middle path: {formatSigned(row.p50Return, 1)}</span>
        <span>Good case: {formatSigned(row.p95Return, 1)}</span>
        <span>Average path: {formatSigned(row.meanReturn, 1)}</span>
      </div>
    );
  };

  return (
    <div className="portfolio-neo-scenario-cone">
      <ResponsiveContainer width="100%" height={190}>
        <ComposedChart data={plottedData} margin={{ top: 10, right: 12, left: 0, bottom: 0 }}>
          <defs>
            <linearGradient id="stressMc90" x1="0" x2="0" y1="0" y2="1">
              <stop offset="0%" stopColor="#60a5fa" stopOpacity={0.26} />
              <stop offset="100%" stopColor="#60a5fa" stopOpacity={0.04} />
            </linearGradient>
            <linearGradient id="stressMc50" x1="0" x2="0" y1="0" y2="1">
              <stop offset="0%" stopColor="#22d3ee" stopOpacity={0.22} />
              <stop offset="100%" stopColor="#22d3ee" stopOpacity={0.03} />
            </linearGradient>
          </defs>
          <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" vertical={false} />
          <XAxis
            dataKey="step"
            tick={{ fill: '#94a3b8', fontSize: 10 }}
            tickFormatter={(value) => (Number(value) === 0 ? 'Now' : Number(value) === 1 ? 'Shock' : `+${Number(value) - 1}`)}
            minTickGap={18}
          />
          <YAxis
            width={52}
            domain={yDomain}
            tick={{ fill: '#94a3b8', fontSize: 10 }}
            tickFormatter={(value) => {
              const numeric = Number(value);
              return `${(Math.abs(numeric) < 0.5 ? 0 : numeric).toFixed(0)}%`;
            }}
          />
          <Tooltip content={tooltipContent} />
          <ReferenceLine y={0} stroke="rgba(226,232,240,0.32)" strokeDasharray="4 4" />
          {breakEvenMarkers.map((marker) => (
            <ReferenceDot
              key={marker.label}
              x={marker.step}
              y={0}
              r={5}
              fill={marker.color}
              stroke="#020617"
              strokeWidth={2}
              ifOverflow="visible"
              label={{
                value: marker.chartLabel,
                position: marker.labelPosition,
                fill: marker.color,
                fontSize: 10,
                fontWeight: 850,
              }}
            />
          ))}
          <Area dataKey="p05Return" stackId="range90" stroke="transparent" fill="transparent" isAnimationActive={false} />
          <Area
            dataKey="range90"
            stackId="range90"
            name="Most simulated outcomes"
            stroke="transparent"
            fill="url(#stressMc90)"
            isAnimationActive={false}
          />
          <Area dataKey="p25Return" stackId="range50" stroke="transparent" fill="transparent" isAnimationActive={false} />
          <Area
            dataKey="range50"
            stackId="range50"
            name="Core path cluster"
            stroke="transparent"
            fill="url(#stressMc50)"
            isAnimationActive={false}
          />
          <Line dataKey="p50Return" name="Middle path" stroke="#f8fafc" strokeWidth={2.2} dot={false} isAnimationActive={false} />
          <Line dataKey="meanReturn" name="Average path" stroke="#22d3ee" strokeWidth={1.5} dot={false} strokeDasharray="4 4" isAnimationActive={false} />
        </ComposedChart>
      </ResponsiveContainer>
      <div className="portfolio-neo-scenario-chart-legend">
        <span><i className="is-wide" /> Most simulated outcomes</span>
        <span><i className="is-core" /> Core path cluster</span>
        <span><i className="is-line" /> Middle cumulative return</span>
        {goodNewsBreakEven ? <span><i className="is-good-dot" /> Good-news breakeven</span> : null}
        {coreBreakEven ? <span><i className="is-core-dot" /> Core breakeven</span> : null}
      </div>
    </div>
  );
}

function StressImpactBridge({ loss, terminal }) {
  const currentNav = Number(loss?.current_nav || 0);
  const stressedNav = Number(loss?.stressed_nav || 0);
  const middleNav = Number(terminal?.p50_nav || 0);
  if (!currentNav || !stressedNav || !middleNav) return null;
  const middleMove = toCumulativeReturn(middleNav, currentNav);
  const nodes = [
    {
      label: 'Current NAV',
      value: formatPlain(currentNav, 1, ''),
      move: 'Base',
      tone: 'is-neutral',
    },
    {
      label: 'After event shock',
      value: formatPlain(stressedNav, 1, ''),
      move: formatSigned(loss?.portfolio_hit_pct, 1),
      tone: Number(loss?.portfolio_hit_pct) >= 0 ? 'is-good' : 'is-bad',
    },
    {
      label: '60d middle path',
      value: formatPlain(middleNav, 1, ''),
      move: formatSigned(middleMove, 1),
      tone: Number(middleMove) >= 0 ? 'is-good' : 'is-bad',
    },
  ];

  return (
    <div className="portfolio-neo-scenario-bridge" aria-label="Scenario impact path">
      {nodes.map((node, index) => (
        <React.Fragment key={node.label}>
          <div className={`portfolio-neo-scenario-bridge-node ${node.tone}`}>
            <span>{node.label}</span>
            <strong>{node.value}</strong>
            <em>{node.move}</em>
          </div>
          {index < nodes.length - 1 ? <i className="portfolio-neo-scenario-bridge-link" /> : null}
        </React.Fragment>
      ))}
    </div>
  );
}

function StressRiskDiagnostics({ detail }) {
  const loss = detail?.loss || {};
  const monteCarlo = detail?.monte_carlo || {};
  const terminal = monteCarlo.terminal || {};
  const tail = monteCarlo.tail || {};
  const protection = (detail?.protection_drivers || [])[0] || {};
  const factor = (detail?.factor_attribution || [])[0] || {};
  const recoveryPct = Math.max(0, Math.min(100, Number(terminal.probability_recovered_pct || 0)));
  const belowPct = Math.max(0, Math.min(100, Number(terminal.probability_below_current_pct || (100 - recoveryPct))));
  const varWidening = Math.abs(Number(tail.var_widening_pct || 0));
  const esWidening = Math.abs(Number(tail.expected_shortfall_widening_pct || 0));
  const protectionImpact = Number(protection.weighted_impact_pct || 0);
  const factorImpact = Number(factor.portfolio_impact_pct || 0);
  const hitMagnitude = Math.abs(Number(loss.portfolio_hit_pct || 0));
  const stressIntensity = Math.min(100, Math.max(8, hitMagnitude * 4 + varWidening * 14 + esWidening * 10));

  return (
    <section className="portfolio-neo-scenario-detail-card portfolio-neo-scenario-diagnostics-card">
      <div className="portfolio-neo-scenario-detail-card-head">
        <span>Tail-risk diagnostics</span>
      </div>
      <div className="portfolio-neo-scenario-recovery-split">
        <div>
          <span>Recovery split after 60d</span>
          <strong>{formatPlain(recoveryPct, 0)} recovered / {formatPlain(belowPct, 0)} still below current</strong>
        </div>
        <i>
          <b className="is-recovered" style={{ width: `${recoveryPct}%` }} />
          <b className="is-below" style={{ width: `${belowPct}%` }} />
        </i>
      </div>
      <div className="portfolio-neo-scenario-diagnostics-grid">
        <div>
          <span>Daily loss threshold</span>
          <strong>{formatSigned(tail.baseline_var_95_pct, 2)} {'->'} {formatSigned(tail.stress_var_95_pct, 2)}</strong>
          <em>VaR deepens by {formatPlain(varWidening, 2)} pts</em>
        </div>
        <div>
          <span>Average tail day</span>
          <strong>{formatSigned(tail.baseline_expected_shortfall_95_pct, 2)} {'->'} {formatSigned(tail.stress_expected_shortfall_95_pct, 2)}</strong>
          <em>ES deepens by {formatPlain(esWidening, 2)} pts</em>
        </div>
        <div>
          <span>Offset quality</span>
          <strong>{protection.symbol || 'N/A'}</strong>
          <em>{protection.asset_class || 'Protection'} / {formatSigned(protectionImpact, 2)}</em>
        </div>
        <div>
          <span>Dominant stress channel</span>
          <strong>{factor.label || 'Scenario factor'}</strong>
          <em>{formatSigned(factorImpact, 2)} modeled drag</em>
        </div>
      </div>
      <div className="portfolio-neo-scenario-stress-intensity">
        <div>
          <span>Stress intensity</span>
          <strong>{formatPlain(stressIntensity, 0, '/100')}</strong>
        </div>
        <i><b style={{ width: `${stressIntensity}%` }} /></i>
      </div>
    </section>
  );
}

function StressSimulationNotes({ goodNewsBreakEven, coreBreakEven }) {
  return (
    <section className="portfolio-neo-scenario-detail-card portfolio-neo-scenario-notes-card">
      <div className="portfolio-neo-scenario-detail-card-head">
        <span>Model notes & risk warning</span>
      </div>
      <div className="portfolio-neo-scenario-warning-notes">
        <p>
          The after-shock allocation includes Loss as lost portfolio value, so the remaining asset slices are not a rebalance target.
        </p>
        <p>
          Break-even markers are simulation thresholds: good-news path reaches 0% at {formatBreakEvenDay(goodNewsBreakEven)}, while the core cluster reaches 0% at {formatBreakEvenDay(coreBreakEven)}.
        </p>
        <p>
          Monte Carlo paths, VaR and ES are risk estimates based on recent volatility plus scenario stress. They are not forecasts or investment advice; real gaps, liquidity shocks and news timing can be materially worse.
        </p>
      </div>
    </section>
  );
}

function StressScenarioDetailPanel({ state }) {
  if (!state || state.status === 'loading') {
    return (
      <div className="portfolio-neo-scenario-detail-panel is-loading">
        <div className="portfolio-neo-scenario-loading-mark" />
        <div>
          <strong>Calculating event drill-down</strong>
          <span>Applying scenario shock, reading cache, and building simulation intervals.</span>
        </div>
      </div>
    );
  }

  if (state.status === 'error') {
    return (
      <div className="portfolio-neo-scenario-detail-panel is-error">
        <AlertTriangle className="h-4 w-4" />
        <span>{state.error || 'Scenario detail could not be loaded.'}</span>
      </div>
    );
  }

  const detail = state.data || {};
  const loss = detail.loss || {};
  const terminal = detail.monte_carlo?.terminal || {};
  const tail = detail.monte_carlo?.tail || {};
  const baseCurrency = loss.base_currency || 'USD';
  const damageRows = detail.damage_drivers || [];
  const factorRows = detail.factor_attribution || [];
  const currentNav = Number(loss.current_nav || 0);
  const badCaseMove = toCumulativeReturn(terminal.p05_nav, currentNav);
  const middleMove = toCumulativeReturn(terminal.p50_nav, currentNav);
  const goodCaseMove = toCumulativeReturn(terminal.p95_nav, currentNav);
  const returnPoints = buildStressReturnPoints(detail);
  const goodNewsBreakEven = findBreakEvenPoint(returnPoints, 'p95Return', 'Good-news', '#86efac', 'top');
  const coreBreakEven = findBreakEvenPoint(returnPoints, 'p75Return', 'Core', '#22d3ee', 'bottom');
  const maxDamageMagnitude = Math.max(
    1,
    ...damageRows.slice(0, 6).map((row) => Math.abs(Number(row.weighted_impact_pct || 0)))
  );

  return (
    <div className="portfolio-neo-scenario-detail-panel">
      <div className="portfolio-neo-scenario-detail-header">
        <div>
          <div className="portfolio-neo-eyebrow">
            <Activity className="h-3.5 w-3.5" />
            Event Drill-Down
          </div>
          <h3>{detail.narrative?.headline || 'Scenario impact analysis'}</h3>
        </div>
      </div>

      <div className="portfolio-neo-scenario-metrics">
        <div>
          <span>Modeled hit</span>
          <strong className={Number(loss.portfolio_hit_pct) >= 0 ? 'text-emerald-300' : 'text-rose-300'}>
            {formatSigned(loss.portfolio_hit_pct, 1)}
          </strong>
        </div>
        <div>
          <span>Scenario NAV</span>
          <strong>{formatPlain(loss.current_nav, 1, '')} {'->'} {formatPlain(loss.stressed_nav, 1, '')}</strong>
        </div>
        <div>
          <span>Loss per $100k</span>
          <strong className={Number(loss.loss_per_100k_usd) >= 0 ? 'text-emerald-300' : 'text-rose-300'}>
            {formatCurrency(loss.loss_per_100k_usd, baseCurrency)}
          </strong>
        </div>
        <div>
          <span>60d recovery chance</span>
          <strong>{formatPlain(terminal.probability_recovered_pct, 0)}</strong>
        </div>
      </div>

      <StressImpactBridge loss={loss} terminal={terminal} />

      <div className="portfolio-neo-scenario-detail-grid">
        <div className="portfolio-neo-scenario-column">
          <section className="portfolio-neo-scenario-detail-card">
            <div className="portfolio-neo-scenario-detail-card-head">
              <span>Portfolio mix before / after</span>
            </div>
            <StressAllocationPies data={detail.allocation_shift || []} loss={loss} />
          </section>

          <section className="portfolio-neo-scenario-detail-card">
            <div className="portfolio-neo-scenario-detail-card-head">
              <span>Loss contribution</span>
              <em>largest position-level drag</em>
            </div>
            <div className="portfolio-neo-scenario-driver-list">
              {damageRows.slice(0, 6).map((row) => {
                const width = Math.min(100, Math.max(5, Math.abs(Number(row.weighted_impact_pct || 0)) / maxDamageMagnitude * 100));
                return (
                  <div key={row.symbol} className="portfolio-neo-scenario-driver-row">
                    <div>
                      <strong>{row.symbol}</strong>
                      <span>{row.asset_class} / {formatPlain(row.current_weight_pct, 1)} weight</span>
                    </div>
                    <em className={Number(row.weighted_impact_pct) >= 0 ? 'text-emerald-300' : 'text-rose-300'}>
                      {formatSigned(row.weighted_impact_pct, 2)}
                    </em>
                    <i><b style={{ width: `${width}%` }} /></i>
                  </div>
                );
              })}
            </div>
          </section>

          <StressSimulationNotes
            goodNewsBreakEven={goodNewsBreakEven}
            coreBreakEven={coreBreakEven}
          />
        </div>

        <div className="portfolio-neo-scenario-column">
          <section className="portfolio-neo-scenario-detail-card">
            <div className="portfolio-neo-scenario-detail-card-head">
              <span>Monte Carlo cumulative return</span>
              <em>{detail.monte_carlo?.paths || 0} paths / {detail.monte_carlo?.steps || 0} steps</em>
            </div>
            <StressMonteCarloCone detail={detail} />
            <div className="portfolio-neo-scenario-terminal-grid">
              <div><span>Bad-case 60d move</span><strong className={getReturnTextTone(badCaseMove)}>{formatSigned(badCaseMove, 1)}</strong></div>
              <div><span>Middle 60d move</span><strong className={getReturnTextTone(middleMove)}>{formatSigned(middleMove, 1)}</strong></div>
              <div><span>Good-case 60d move</span><strong className={getReturnTextTone(goodCaseMove)}>{formatSigned(goodCaseMove, 1)}</strong></div>
              <div><span>Stress VaR day</span><strong className="text-rose-300">{formatSigned(tail.stress_var_95_pct, 2)}</strong></div>
              <div><span>Avg tail day (ES)</span><strong className="text-rose-300">{formatSigned(tail.stress_expected_shortfall_95_pct, 2)}</strong></div>
              <div><span>Vol expansion</span><strong>{formatPlain(detail.monte_carlo?.volatility_multiplier, 2, 'x')}</strong></div>
              <div className="portfolio-neo-scenario-breakeven-card is-good">
                <span>Good-news breakeven</span>
                <strong>{formatBreakEvenDay(goodNewsBreakEven)}</strong>
                <em>Optimistic path back to 0%</em>
              </div>
              <div className="portfolio-neo-scenario-breakeven-card is-core">
                <span>Core breakeven</span>
                <strong>{formatBreakEvenDay(coreBreakEven)}</strong>
                <em>Core cluster back to 0%</em>
              </div>
            </div>
          </section>

          <StressRiskDiagnostics detail={detail} />

          <section className="portfolio-neo-scenario-detail-card">
            <div className="portfolio-neo-scenario-detail-card-head">
              <span>Risk story</span>
            </div>
            <div className="portfolio-neo-scenario-story">
              {(detail.narrative?.bullets || []).map((item, index) => (
                <p key={index}>{item}</p>
              ))}
            </div>
            <div className="portfolio-neo-scenario-factor-bars">
              {factorRows.map((item) => {
                const width = Math.min(100, Math.max(8, Math.abs(Number(item.portfolio_impact_pct || 0)) * 5));
                return (
                  <div key={item.factor_key || item.label} className="portfolio-neo-scenario-factor-row">
                    <div>
                      <span>{item.label}</span>
                      <strong>{formatSigned(item.portfolio_impact_pct, 2)}</strong>
                    </div>
                    <i><b style={{ width: `${width}%` }} /></i>
                  </div>
                );
              })}
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}

function StressScenarioEventRow({
  scenario,
  onClone,
  onEdit,
  onDelete,
  deleting,
  expanded,
  detailState,
  onToggleDetails,
}) {
  const contexts = (scenario.market_context || []).slice(0, 4);
  const impact = Number(scenario.estimated_impact_pct);
  const impactIsPositive = Number.isFinite(impact) && impact >= 0;
  const impactWidth = Number.isFinite(impact)
    ? Math.min(100, Math.max(8, Math.abs(impact) * 3.3))
    : 8;
  const primaryFactor = renderFactorImpactList(scenario.factor_attribution, 1)[0];
  const factorLabel = primaryFactor?.label || scenario.sensitive_factor || 'Primary factor';
  const factorImpact = primaryFactor
    ? formatSigned(primaryFactor.portfolio_impact_pct, 2)
    : formatSigned(scenario.estimated_impact_pct, 2);
  const scenarioKey = getScenarioIdentity(scenario);

  return (
    <article
      id={getStressScenarioDomId(scenarioKey)}
      className={`portfolio-neo-shock-row ${expanded ? 'is-expanded' : ''} ${impactIsPositive ? 'is-positive' : 'is-negative'} ${scenario.is_custom ? 'is-custom' : ''} ${scenario.is_preview ? 'is-preview' : ''}`}
    >
      <div className="portfolio-neo-shock-identity">
        <div className="portfolio-neo-shock-badges">
          <span>{scenario.period || scenario.confidence || 'System'}</span>
          <span>{scenario.severity || scenario.confidence || 'Medium'}</span>
          {scenario.is_custom ? <span>{scenario.is_preview ? 'Preview' : 'Custom'}</span> : null}
        </div>
        <div className="portfolio-neo-shock-title-row">
          <strong>{scenario.name}</strong>
          <em className={impactIsPositive ? 'text-emerald-300' : 'text-rose-300'}>
            {formatSigned(scenario.estimated_impact_pct)}
          </em>
        </div>
        <p>{scenario.description}</p>
        <div className="portfolio-neo-shock-meter" aria-hidden="true">
          <span style={{ width: `${impactWidth}%` }} />
        </div>
      </div>

      <div className="portfolio-neo-shock-matrix" aria-label={`${scenario.name} asset shock matrix`}>
        {contexts.length ? contexts.map((context) => (
          <div key={`${scenario.key}-${context.asset}`} className="portfolio-neo-shock-cell" title={context.note || ''}>
            <div className="portfolio-neo-shock-cell-head">
              <span>{context.asset}</span>
              <strong className={Number(context.expected_return_pct) >= 0 ? 'is-positive' : 'is-negative'}>
                {formatSigned(context.expected_return_pct, 1)}
              </strong>
            </div>
            <div className="portfolio-neo-shock-cell-move">{context.move}</div>
            <div className="portfolio-neo-shock-vol">
              Vol {formatSigned(context.volatility_shift_pct, 1)}
            </div>
          </div>
        )) : (
          <div className="portfolio-neo-shock-cell is-empty">
            <span>No asset map</span>
            <div className="portfolio-neo-shock-cell-move">Run or save a scenario to populate shock channels.</div>
          </div>
        )}
      </div>

      <div className="portfolio-neo-shock-drivers">
        <div>
          <span>Damage</span>
          <strong>{scenario.top_damage_driver?.symbol || 'N/A'}</strong>
        </div>
        <div>
          <span>Protection</span>
          <strong>{scenario.top_protection_driver?.symbol || 'N/A'}</strong>
        </div>
        <div>
          <span>{factorLabel}</span>
          <strong className={String(factorImpact).startsWith('+') ? 'text-emerald-300' : 'text-rose-300'}>
            {factorImpact}
          </strong>
        </div>

        {scenario.is_custom && !scenario.is_preview ? (
          <div className="portfolio-neo-shock-actions">
            <button type="button" onClick={() => onEdit?.(scenario)}>
              <Edit3 className="h-3.5 w-3.5" />
              Edit
            </button>
            <button
              type="button"
              onClick={() => onDelete?.(scenario.scenario_id)}
              disabled={deleting}
              className="is-danger"
            >
              <Trash2 className="h-3.5 w-3.5" />
              {deleting ? 'Removing...' : 'Remove'}
            </button>
          </div>
        ) : !scenario.is_custom ? (
          <button type="button" className="portfolio-neo-copy-scenario" onClick={() => onClone?.(scenario)}>
            <Copy className="h-3.5 w-3.5" />
            Copy params
          </button>
        ) : null}
        <button
          type="button"
          className="portfolio-neo-expand-scenario"
          onClick={() => onToggleDetails?.(scenario)}
          aria-expanded={expanded}
        >
          {expanded ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
          {expanded ? 'Hide analysis' : 'Expand analysis'}
        </button>
      </div>

      {expanded ? <StressScenarioDetailPanel state={detailState} /> : null}
    </article>
  );
}

const normalizeMetricLabel = (value) => String(value || '').toLowerCase().replace(/[^a-z0-9]/g, '');

function pickMetric(kpis = [], matchers = []) {
  return (kpis || []).find((metric) => {
    const label = normalizeMetricLabel(metric?.label);
    return matchers.some((matcher) => label.includes(normalizeMetricLabel(matcher)));
  });
}

function calculateMonthToDateReturn(curve = []) {
  const points = (curve || [])
    .map((point) => ({
      ...point,
      parsedDate: point?.date ? new Date(`${point.date}T00:00:00`) : null,
      navValue: Number(point?.nav),
    }))
    .filter((point) => point.parsedDate && !Number.isNaN(point.parsedDate.getTime()) && Number.isFinite(point.navValue))
    .sort((first, second) => first.parsedDate.getTime() - second.parsedDate.getTime());

  if (points.length < 2) return null;

  const latest = points[points.length - 1];
  const monthStart = points.find(
    (point) =>
      point.parsedDate.getFullYear() === latest.parsedDate.getFullYear()
      && point.parsedDate.getMonth() === latest.parsedDate.getMonth()
  ) || points[Math.max(0, points.length - 22)];

  if (!monthStart?.navValue) return null;
  return ((latest.navValue / monthStart.navValue) - 1) * 100;
}

function polarPoint(cx, cy, radius, angle) {
  const radians = (angle - 90) * Math.PI / 180;
  return {
    x: cx + radius * Math.cos(radians),
    y: cy + radius * Math.sin(radians),
  };
}

function annularSegmentPath(cx, cy, innerRadius, outerRadius, startAngle, endAngle) {
  const largeArc = endAngle - startAngle > 180 ? 1 : 0;
  const outerStart = polarPoint(cx, cy, outerRadius, startAngle);
  const outerEnd = polarPoint(cx, cy, outerRadius, endAngle);
  const innerEnd = polarPoint(cx, cy, innerRadius, endAngle);
  const innerStart = polarPoint(cx, cy, innerRadius, startAngle);

  return [
    `M ${outerStart.x.toFixed(3)} ${outerStart.y.toFixed(3)}`,
    `A ${outerRadius} ${outerRadius} 0 ${largeArc} 1 ${outerEnd.x.toFixed(3)} ${outerEnd.y.toFixed(3)}`,
    `L ${innerEnd.x.toFixed(3)} ${innerEnd.y.toFixed(3)}`,
    `A ${innerRadius} ${innerRadius} 0 ${largeArc} 0 ${innerStart.x.toFixed(3)} ${innerStart.y.toFixed(3)}`,
    'Z',
  ].join(' ');
}

function distributeLabelYs(labels, minY = 24, maxY = 210, minGap = 25) {
  const sorted = [...labels].sort((first, second) => first.targetY - second.targetY);
  let previousY = minY - minGap;
  const placed = sorted.map((label) => {
    const nextY = Math.max(minY, label.targetY, previousY + minGap);
    previousY = nextY;
    return {
      ...label,
      labelY: nextY,
    };
  });

  const overflow = placed.length ? placed[placed.length - 1].labelY - maxY : 0;
  if (overflow > 0) {
    for (let index = placed.length - 1; index >= 0; index -= 1) {
      placed[index].labelY = Math.max(minY, placed[index].labelY - overflow);
      if (index < placed.length - 1) {
        placed[index].labelY = Math.min(placed[index].labelY, placed[index + 1].labelY - minGap);
      }
    }
  }

  return placed;
}

function AssetMixDonut({ data = [] }) {
  const [hoveredAsset, setHoveredAsset] = useState(null);
  const total = data.reduce((sum, item) => sum + (Number(item.value) || 0), 0);

  const segments = useMemo(() => {
    if (!total) return [];
    let cursor = 0;
    return data.map((item) => {
      const value = Number(item.value) || 0;
      const startAngle = cursor / total * 360;
      const endAngle = (cursor + value) / total * 360;
      const midAngle = (startAngle + endAngle) / 2;
      cursor += value;
      return {
        ...item,
        startAngle,
        endAngle,
        midAngle,
      };
    });
  }, [data, total]);

  const labels = useMemo(() => {
    const base = segments.map((segment) => {
      const anchor = polarPoint(150, 118, 74, segment.midAngle);
      const elbow = polarPoint(150, 118, 94, segment.midAngle);
      const rightSide = elbow.x >= 150;
      return {
        ...segment,
        anchor,
        elbow,
        rightSide,
        labelX: rightSide ? 282 : 18,
        targetY: Math.max(24, Math.min(210, elbow.y)),
      };
    });

    const right = distributeLabelYs(base.filter((label) => label.rightSide));
    const left = distributeLabelYs(base.filter((label) => !label.rightSide));
    return [...right, ...left];
  }, [segments]);

  if (!segments.length) {
    return (
      <EmptyNeoState>
        Asset-class mix needs portfolio weights before the allocation map can be drawn.
      </EmptyNeoState>
    );
  }

  const activeAsset = hoveredAsset || segments[0];

  return (
    <div className="portfolio-neo-asset-map">
      <svg viewBox="0 0 300 236" className="portfolio-neo-asset-svg" role="img" aria-label="Asset class allocation donut">
        <circle cx="150" cy="118" r="48" className="portfolio-neo-donut-core" />
        {segments.map((segment) => (
          <path
            key={segment.asset_class}
            d={annularSegmentPath(150, 118, 48, 74, segment.startAngle + 0.8, segment.endAngle - 0.8)}
            fill={segment.fill}
            className={`portfolio-neo-donut-segment ${activeAsset?.asset_class === segment.asset_class ? 'is-active' : ''}`}
            onMouseEnter={() => setHoveredAsset(segment)}
            onFocus={() => setHoveredAsset(segment)}
            tabIndex={0}
          />
        ))}
        {labels.map((label) => (
          <g
            key={`${label.asset_class}-label`}
            className={`portfolio-neo-spider-label ${activeAsset?.asset_class === label.asset_class ? 'is-active' : ''}`}
            onMouseEnter={() => setHoveredAsset(label)}
            onFocus={() => setHoveredAsset(label)}
            tabIndex={0}
          >
            <path
              d={`M ${label.anchor.x.toFixed(1)} ${label.anchor.y.toFixed(1)} L ${label.elbow.x.toFixed(1)} ${label.elbow.y.toFixed(1)} L ${label.rightSide ? label.labelX - 8 : label.labelX + 8} ${label.labelY.toFixed(1)}`}
              stroke={label.fill}
              strokeWidth="1.4"
              fill="none"
            />
            <circle cx={label.elbow.x} cy={label.elbow.y} r="2.6" fill={label.fill} />
            <text
              x={label.labelX}
              y={label.labelY - 3}
              textAnchor={label.rightSide ? 'end' : 'start'}
              className="portfolio-neo-spider-name"
            >
              {label.asset_class}
            </text>
            <text
              x={label.labelX}
              y={label.labelY + 12}
              textAnchor={label.rightSide ? 'end' : 'start'}
              className="portfolio-neo-spider-value"
            >
              {Number(label.weight_pct || label.value || 0).toFixed(1)}%
            </text>
          </g>
        ))}
      </svg>

      {activeAsset ? (
        <div className="portfolio-neo-asset-tooltip" style={{ borderColor: `${activeAsset.fill}66` }}>
          <div className="flex items-center gap-2">
            <span className="h-2.5 w-2.5 rounded-full" style={{ background: activeAsset.fill }} />
            <strong>{activeAsset.asset_class}</strong>
          </div>
          <div className="mt-2 grid grid-cols-3 gap-2 text-center">
            <span><b>{Number(activeAsset.weight_pct || activeAsset.value || 0).toFixed(1)}%</b><small>Weight</small></span>
            <span><b>{activeAsset.count || 0}</b><small>Assets</small></span>
            <span><b>{formatSigned(activeAsset.risk_contribution_pct, 1)}</b><small>Risk</small></span>
          </div>
        </div>
      ) : null}
    </div>
  );
}

function NeoPanel({ eyebrow, title, icon: Icon, action, children, className = '', bodyClassName = '' }) {
  return (
    <section className={`portfolio-neo-panel ${className}`}>
      {(eyebrow || title || action) ? (
        <div className="portfolio-neo-panel-header">
          <div className="min-w-0">
            {eyebrow ? (
              <div className="portfolio-neo-eyebrow">
                {Icon ? <Icon className="h-3.5 w-3.5" /> : null}
                {eyebrow}
              </div>
            ) : null}
            {title ? <h2 className="portfolio-neo-panel-title">{title}</h2> : null}
          </div>
          {action}
        </div>
      ) : null}
      <div className={bodyClassName}>{children}</div>
    </section>
  );
}

function NeoActionButton({ children, icon: Icon, variant = 'ghost', className = '', ...props }) {
  return (
    <button
      type="button"
      className={`portfolio-neo-action portfolio-neo-action-${variant} ${className}`}
      {...props}
    >
      {Icon ? <Icon className="h-4 w-4" /> : null}
      <span>{children}</span>
    </button>
  );
}

function NeoIconButton({ icon, label, active = false, className = '', ...props }) {
  const IconComponent = icon;
  return (
    <button
      type="button"
      title={label}
      aria-label={label}
      className={`portfolio-neo-icon-button ${active ? 'is-active' : ''} ${className}`}
      {...props}
    >
      {IconComponent ? <IconComponent className="h-4 w-4" /> : null}
    </button>
  );
}

function NeoMetric({ label, value, detail, tone = 'neutral', icon: Icon }) {
  return (
    <div className={`portfolio-neo-metric portfolio-neo-metric-${tone}`}>
      <div className="flex items-center justify-between gap-3">
        <span className="portfolio-neo-metric-label">{label}</span>
        {Icon ? <Icon className="h-4 w-4 text-current opacity-80" /> : null}
      </div>
      <div className="portfolio-neo-metric-value">{value || 'N/A'}</div>
      {detail ? <div className="portfolio-neo-metric-detail">{detail}</div> : null}
    </div>
  );
}

function NeoHeatBar({ label, value, color = '#38bdf8' }) {
  const width = Math.max(3, Math.min(100, Math.abs(Number(value) || 0)));
  return (
    <div className="portfolio-neo-heat-row">
      <div className="flex items-center justify-between gap-3 text-xs">
        <span className="font-semibold text-slate-200">{label}</span>
        <span className={Number(value) >= 0 ? 'text-emerald-300' : 'text-rose-300'}>{formatSigned(value, 1)}</span>
      </div>
      <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-white/7">
        <div
          className="h-full rounded-full"
          style={{
            width: `${width}%`,
            background: `linear-gradient(90deg, ${color}, rgba(255,255,255,0.12))`,
          }}
        />
      </div>
    </div>
  );
}

function EmptyNeoState({ children }) {
  return (
    <div className="portfolio-neo-empty">
      {children}
    </div>
  );
}

const getScenarioIdentity = (scenario = {}) =>
  String(scenario?.scenario_id || scenario?.key || scenario?.name || '').trim();

const getStressScenarioDomId = (scenarioKey = '') =>
  `stress-scenario-${String(scenarioKey || 'unknown').replace(/[^a-z0-9_-]/gi, '-')}`;

const getOptimizationScenarioKey = (variant = {}) => getScenarioIdentity(variant?.view_scenario);

function buildOptimizationVariants(optimization) {
  if (!optimization || optimization.status !== 'ok') return [];
  if (Array.isArray(optimization.alternatives) && optimization.alternatives.length) {
    return optimization.alternatives;
  }
  const scenarioKey = getOptimizationScenarioKey(optimization);
  const objective = optimization.objective || (optimization.model === 'max_sharpe' ? 'max_sharpe' : 'min_risk');
  return [
    {
      ...optimization,
      key: optimization.key || `${optimization.model || 'gmvp'}:${objective}${scenarioKey ? `:${scenarioKey}` : ''}`,
      label: optimization.label || optimization.method || 'Optimizer',
      objective,
    },
  ];
}

function selectOptimizationVariant(variants, mode, objective, scenarioKey) {
  if (!variants.length) return null;
  if (mode === 'black_litterman') {
    return (
      variants.find(
        (variant) =>
          variant.model === 'black_litterman'
          && variant.objective === objective
          && (!scenarioKey || getOptimizationScenarioKey(variant) === scenarioKey)
      )
      || variants.find((variant) => variant.model === 'black_litterman' && variant.objective === objective)
      || variants.find((variant) => variant.model === 'black_litterman')
      || variants[0]
    );
  }

  if (mode === 'max_sharpe') {
    return variants.find((variant) => variant.model === 'max_sharpe') || variants.find((variant) => variant.objective === 'max_sharpe') || variants[0];
  }

  return variants.find((variant) => variant.model === 'gmvp') || variants.find((variant) => variant.objective === 'min_risk') || variants[0];
}

function buildBlackLittermanScenarioOptions(variants = []) {
  const seen = new Set();
  return variants
    .filter((variant) => variant.model === 'black_litterman' && variant.view_scenario)
    .map((variant) => variant.view_scenario)
    .filter((scenario) => {
      const key = getScenarioIdentity(scenario);
      if (!key || seen.has(key)) return false;
      seen.add(key);
      return true;
    })
    .map((scenario) => ({
      key: getScenarioIdentity(scenario),
      label: scenario.name || getScenarioIdentity(scenario),
      impact: scenario.estimated_impact_pct,
    }));
}

function OptimizationFrontierTooltip({ active, payload }) {
  if (!active || !payload?.length) return null;
  const point = payload.find((item) => item?.payload)?.payload;
  if (!point) return null;

  return (
    <div className="portfolio-neo-frontier-tooltip">
      <div className="text-xs font-semibold uppercase tracking-[0.16em] text-slate-400">{point.label || 'Frontier Point'}</div>
      <div className="mt-2 grid grid-cols-2 gap-2">
        <span><small>Risk</small><strong>{formatPlain(point.risk, 2)}</strong></span>
        <span><small>Return</small><strong>{formatPlain(point.return, 2)}</strong></span>
      </div>
    </div>
  );
}

function FrontierMarker({ cx, cy, fill, payload }) {
  if (cx === undefined || cy === undefined) return null;
  const isOptimized = String(payload?.label || '').toLowerCase().includes('optimized');
  return (
    <g>
      <circle cx={cx} cy={cy} r={isOptimized ? 7 : 6} fill="rgba(7,10,15,0.96)" stroke={fill} strokeWidth={2.5} />
      <circle cx={cx} cy={cy} r={isOptimized ? 3 : 2.5} fill={fill} />
    </g>
  );
}

export default function PortfolioNeoPage() {
  const { t } = useI18n();
  const { user } = useAuth();
  // Anonymous visitors share the demo 'guest' workspace (full functionality).
  const workspaceUsername = user?.username || 'guest';
  const [pageData, setPageData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [selectedRange, setSelectedRange] = useState('3M');
  const [curveViewMode, setCurveViewMode] = useState('combined');
  const [showDrawdown, setShowDrawdown] = useState(false);
  const [selectedReferenceCurveKey, setSelectedReferenceCurveKey] = useState('active');
  const [activeTab, setActiveTab] = useState('overview');
  const [editorOpen, setEditorOpen] = useState(false);
  const [editingPortfolio, setEditingPortfolio] = useState(null);
  const [portfolioSwitching, setPortfolioSwitching] = useState(false);
  const [switchingPortfolioId, setSwitchingPortfolioId] = useState(null);
  const [deletingPortfolio, setDeletingPortfolio] = useState(false);
  const [selectedMoveDate, setSelectedMoveDate] = useState(null);
  const [stressScenarioDraft, setStressScenarioDraft] = useState(() => buildEmptyStressScenarioDraft());
  const [stressScenarioPreview, setStressScenarioPreview] = useState(null);
  const [stressScenarioOptimization, setStressScenarioOptimization] = useState(null);
  const [stressScenarioRunning, setStressScenarioRunning] = useState(false);
  const [stressScenarioSaving, setStressScenarioSaving] = useState(false);
  const [stressScenarioDeletingId, setStressScenarioDeletingId] = useState(null);
  const [leftRailOpen, setLeftRailOpen] = useState(true);
  const [rightRailOpen, setRightRailOpen] = useState(true);
  const [holdingsExpanded, setHoldingsExpanded] = useState(true);
  const [scenarioStudioOpen, setScenarioStudioOpen] = useState(false);
  const [healthDeckCollapsed, setHealthDeckCollapsed] = useState(false);
  const [optimizationMode, setOptimizationMode] = useState('gmvp');
  const [blackLittermanObjective, setBlackLittermanObjective] = useState('min_risk');
  const [blackLittermanScenarioKey, setBlackLittermanScenarioKey] = useState('');
  const [expandedStressScenarioKey, setExpandedStressScenarioKey] = useState('');
  const [stressScenarioDetails, setStressScenarioDetails] = useState({});

  const loadPage = useCallback(async ({ silent = false, forceRefresh = false, portfolioId = null } = {}) => {
    if (!workspaceUsername) {
      // Anonymous visitor: show the empty page state instead of an endless loader.
      setLoading(false);
      return;
    }
    try {
      if (!silent) {
        if (!forceRefresh) {
          const cached = readPortfolioPageCache(workspaceUsername, portfolioId) || (!portfolioId ? readPortfolioPageCache(workspaceUsername, 'last') : null);
          if (cached?.data?.success) {
            setPageData(cached.data);
            const cachedMove = cached.data?.performance?.major_move_days?.[0]?.date || null;
            setSelectedMoveDate(cachedMove);
            setLoading(false);
          } else {
            setLoading(true);
          }
        } else {
          setLoading(true);
        }
      }
      setError('');
      const response = await portfolioService.getPortfolioPage(workspaceUsername, PORTFOLIO_LOOKBACK_DAYS, { forceRefresh });
      setPageData(response);
      writePortfolioPageCache(workspaceUsername, response);
      setStressScenarioOptimization(null);
      setExpandedStressScenarioKey('');
      setStressScenarioDetails({});
      const defaultMove = response?.performance?.major_move_days?.[0]?.date || null;
      setSelectedMoveDate(defaultMove);
    } catch (loadError) {
      setError(loadError.message || 'Failed to load portfolio analytics.');
    } finally {
      if (!silent) setLoading(false);
    }
  }, [workspaceUsername]);

  useEffect(() => {
    loadPage();
  }, [loadPage]);

  useEffect(() => {
    if (activeTab === 'stress' || activeTab === 'optimization') {
      setRightRailOpen(false);
      setLeftRailOpen(false);
      return;
    }
    setLeftRailOpen(true);
    setRightRailOpen(true);
  }, [activeTab]);

  const customStressFactorDefinitions = pageData?.stress?.custom_factor_definitions || FALLBACK_CUSTOM_STRESS_FACTOR_DEFINITIONS;
  const savedCustomStressScenarios = pageData?.stress?.custom_scenarios || [];

  useEffect(() => {
    setStressScenarioDraft((current) => {
      const emptyDraft = buildEmptyStressScenarioDraft(customStressFactorDefinitions);
      if (current?.scenario_id || current?.name || current?.description) {
        return {
          ...emptyDraft,
          ...current,
          factors: {
            ...emptyDraft.factors,
            ...(current?.factors || {}),
          },
        };
      }
      return emptyDraft;
    });
  }, [customStressFactorDefinitions]);

  const handleSavePortfolio = async (payload) => {
    if (!workspaceUsername) return;
    if (!payload?.portfolio_id && !(payload?.holdings || []).length) {
      setEditorOpen(false);
      setEditingPortfolio(null);
      return;
    }
    try {
      setSaving(true);
      const response = await portfolioService.savePortfolio(workspaceUsername, payload);
      const savedPortfolioId = response?.portfolio?.portfolio_id || payload?.portfolio_id || null;
      if (savedPortfolioId) {
        removePortfolioPageCache(workspaceUsername, savedPortfolioId);
      }
      setEditorOpen(false);
      setEditingPortfolio(null);
      await loadPage({ silent: true, forceRefresh: true, portfolioId: savedPortfolioId });
    } catch (saveError) {
      setError(saveError.message || 'Failed to save the portfolio definition.');
    } finally {
      setSaving(false);
    }
  };

  const handleSwitchPortfolio = async (portfolioId) => {
    if (!workspaceUsername || !portfolioId || portfolioId === pageData?.active_portfolio_id) return;
    const previousPageData = pageData;
    const switchStartedAt = Date.now();
    try {
      setPortfolioSwitching(true);
      setSwitchingPortfolioId(portfolioId);
      setError('');
      setExpandedStressScenarioKey('');
      setStressScenarioDetails({});
      const cached = readPortfolioPageCache(workspaceUsername, portfolioId);
      if (cached?.data?.success) {
        setPageData({
          ...cached.data,
          portfolios: previousPageData?.portfolios || cached.data?.portfolios || [],
        });
        const cachedMove = cached.data?.performance?.major_move_days?.[0]?.date || null;
        setSelectedMoveDate(cachedMove);
      }
      await portfolioService.savePortfolio(workspaceUsername, {
        portfolio_id: portfolioId,
        active_portfolio_id: portfolioId,
        switch_only: true,
      });
      await loadPage({ silent: true, forceRefresh: false, portfolioId });
    } catch (switchError) {
      if (previousPageData) {
        setPageData(previousPageData);
      }
      setError(switchError.message || 'Failed to switch portfolio.');
    } finally {
      const elapsed = Date.now() - switchStartedAt;
      if (elapsed < 420) {
        await new Promise((resolve) => {
          globalThis.setTimeout(resolve, 420 - elapsed);
        });
      }
      setPortfolioSwitching(false);
      setSwitchingPortfolioId(null);
    }
  };

  const handleCreatePortfolio = () => {
    if ((portfolioSummaries?.length || 0) >= MAX_PORTFOLIO_COUNT) {
      setError(`Portfolio limit reached. You can create up to ${MAX_PORTFOLIO_COUNT} portfolios.`);
      return;
    }
    setEditingPortfolio({
      name: 'New Portfolio',
      base_currency: portfolio?.base_currency || 'USD',
      reference_method: 'daily_rebalanced',
      holdings: [],
      available_assets: portfolio?.available_assets || [],
    });
    setEditorOpen(true);
  };

  const handleEditPortfolio = () => {
    setEditingPortfolio(portfolio);
    setEditorOpen(true);
  };

  const handleDeletePortfolio = async (targetPortfolio) => {
    if (!workspaceUsername || !targetPortfolio?.portfolio_id) return;
    if ((portfolioSummaries?.length || 0) <= 1) {
      setError('At least one portfolio is required.');
      return;
    }
    const confirmed = window.confirm(`Delete "${targetPortfolio.name || 'this portfolio'}"? This removes the allocation definition, but not your watchlist.`);
    if (!confirmed) return;
    try {
      setDeletingPortfolio(true);
      setError('');
      const response = await portfolioService.savePortfolio(workspaceUsername, {
        portfolio_id: targetPortfolio.portfolio_id,
        delete_only: true,
      });
      removePortfolioPageCache(workspaceUsername, targetPortfolio.portfolio_id);
      setEditorOpen(false);
      setEditingPortfolio(null);
      await loadPage({
        silent: true,
        forceRefresh: true,
        portfolioId: response?.active_portfolio_id || response?.portfolio?.portfolio_id || null,
      });
    } catch (deleteError) {
      setError(deleteError.message || 'Failed to delete the portfolio.');
    } finally {
      setDeletingPortfolio(false);
    }
  };

  const resetStressScenarioDraft = () => {
    setStressScenarioDraft(buildEmptyStressScenarioDraft(customStressFactorDefinitions));
    setStressScenarioPreview(null);
    setStressScenarioOptimization(null);
  };

  const handleLoadSavedStressScenario = (scenario) => {
    setStressScenarioDraft(hydrateStressScenarioDraft(scenario, customStressFactorDefinitions));
    setStressScenarioPreview(null);
    setStressScenarioOptimization(null);
    setScenarioStudioOpen(true);
  };

  const handleCloneSystemScenario = (scenario) => {
    const emptyDraft = buildEmptyStressScenarioDraft(customStressFactorDefinitions);
    setStressScenarioDraft({
      ...emptyDraft,
      scenario_id: null,
      name: `${scenario?.name || 'System scenario'} copy`,
      description: scenario?.description || '',
      factors: {
        ...emptyDraft.factors,
        ...(scenario?.template_factors || scenario?.factors || {}),
      },
    });
    setStressScenarioPreview(null);
    setStressScenarioOptimization(null);
    setScenarioStudioOpen(true);
  };

  const handleStressFactorChange = (factorKey, rawValue) => {
    const nextValue = rawValue === '' ? '' : Number(rawValue);
    setStressScenarioPreview(null);
    setStressScenarioOptimization(null);
    setStressScenarioDraft((current) => ({
      ...current,
      factors: {
        ...(current?.factors || {}),
        [factorKey]: rawValue === '' || Number.isNaN(nextValue) ? '' : nextValue,
      },
    }));
  };

  const handlePreviewStressScenario = async () => {
    if (!workspaceUsername || !stressScenarioDraft?.name?.trim()) {
      setError('Please add a scenario name before running a custom stress test.');
      return;
    }

    try {
      setStressScenarioRunning(true);
      setError('');
      const response = await portfolioService.previewCustomStressScenario(workspaceUsername, {
        ...stressScenarioDraft,
        factors: Object.fromEntries(
          Object.entries(stressScenarioDraft.factors || {}).map(([key, value]) => [key, value === '' ? 0 : Number(value)])
        ),
      });
      setStressScenarioPreview(response?.scenario || null);
      setStressScenarioOptimization(response?.optimization || null);
    } catch (runError) {
      setError(runError.message || 'Failed to run the custom stress scenario.');
    } finally {
      setStressScenarioRunning(false);
    }
  };

  const handleSaveStressScenario = async () => {
    if (!workspaceUsername || !stressScenarioDraft?.name?.trim()) {
      setError('Please add a scenario name before saving your custom stress scenario.');
      return;
    }

    try {
      setStressScenarioSaving(true);
      setError('');
      const response = await portfolioService.saveCustomStressScenario(workspaceUsername, {
        ...stressScenarioDraft,
        factors: Object.fromEntries(
          Object.entries(stressScenarioDraft.factors || {}).map(([key, value]) => [key, value === '' ? 0 : Number(value)])
        ),
      });
      setStressScenarioDraft(hydrateStressScenarioDraft(response?.scenario, customStressFactorDefinitions));
      setStressScenarioPreview(null);
      setStressScenarioOptimization(null);
      await loadPage({ silent: true });
      setActiveTab('stress');
      setScenarioStudioOpen(false);
    } catch (saveError) {
      setError(saveError.message || 'Failed to save the custom stress scenario.');
    } finally {
      setStressScenarioSaving(false);
    }
  };

  const handleDeleteStressScenario = async (scenarioId) => {
    if (!workspaceUsername || !scenarioId) return;

    try {
      setStressScenarioDeletingId(scenarioId);
      setError('');
      await portfolioService.deleteCustomStressScenario(workspaceUsername, scenarioId);
      if (stressScenarioDraft?.scenario_id === scenarioId) {
        resetStressScenarioDraft();
      }
      setStressScenarioOptimization(null);
      await loadPage({ silent: true });
    } catch (deleteError) {
      setError(deleteError.message || 'Failed to delete the custom stress scenario.');
    } finally {
      setStressScenarioDeletingId(null);
    }
  };

  const handleToggleStressScenarioDetail = useCallback(async (scenario) => {
    if (!workspaceUsername || !scenario) return;
    const scenarioKey = getScenarioIdentity(scenario);
    if (!scenarioKey) return;

    const shouldExpand = expandedStressScenarioKey !== scenarioKey;
    setExpandedStressScenarioKey(shouldExpand ? scenarioKey : '');
    if (!shouldExpand) return;

    window.setTimeout(() => {
      const target = document.getElementById(getStressScenarioDomId(scenarioKey));
      if (!target) return;
      const offset = 86;
      const top = target.getBoundingClientRect().top + window.scrollY - offset;
      window.scrollTo({ top: Math.max(0, top), behavior: 'smooth' });
    }, 80);

    const currentState = stressScenarioDetails[scenarioKey];
    if (currentState?.status === 'success' || currentState?.status === 'loading') {
      return;
    }

    setStressScenarioDetails((current) => ({
      ...current,
      [scenarioKey]: { status: 'loading', data: current[scenarioKey]?.data || null, error: '' },
    }));

    try {
      const response = await portfolioService.getStressScenarioDetail(workspaceUsername, scenarioKey, PORTFOLIO_LOOKBACK_DAYS);
      setStressScenarioDetails((current) => ({
        ...current,
        [scenarioKey]: { status: 'success', data: response, error: '' },
      }));
    } catch (detailError) {
      setStressScenarioDetails((current) => ({
        ...current,
        [scenarioKey]: {
          status: 'error',
          data: null,
          error: detailError.message || 'Failed to load scenario drill-down.',
        },
      }));
    }
  }, [expandedStressScenarioKey, stressScenarioDetails, workspaceUsername]);

  const referenceCurves = useMemo(() => {
    const curves = pageData?.performance?.reference_curves || [];
    if (curves.length) return curves;
    return [
      {
        key: 'active',
        label: pageData?.performance?.method_label || 'Reference curve',
        curve: pageData?.performance?.curve || [],
      },
    ];
  }, [pageData?.performance?.curve, pageData?.performance?.method_label, pageData?.performance?.reference_curves]);

  useEffect(() => {
    if (!referenceCurves.length) return;
    if (!referenceCurves.some((item) => item.key === selectedReferenceCurveKey)) {
      setSelectedReferenceCurveKey(referenceCurves[0].key);
    }
  }, [referenceCurves, selectedReferenceCurveKey]);

  const selectedReferenceCurve = useMemo(
    () => referenceCurves.find((item) => item.key === selectedReferenceCurveKey) || referenceCurves[0] || null,
    [referenceCurves, selectedReferenceCurveKey]
  );
  const curve = useMemo(() => selectedReferenceCurve?.curve || [], [selectedReferenceCurve]);
  const selectedCurveIsStaticValue = selectedReferenceCurve?.reference_method === 'static_dollar';
  const curveLevelLabel = selectedCurveIsStaticValue ? 'Portfolio Value' : 'Reference NAV';
  const curveForChart = useMemo(
    () => curve.map((point) => ({
      ...point,
      curve_level: selectedCurveIsStaticValue && point?.portfolio_value !== undefined
        ? Number(point.portfolio_value)
        : Number(point.nav),
    })),
    [curve, selectedCurveIsStaticValue]
  );
  const monthToDateReturnPct = useMemo(() => calculateMonthToDateReturn(curve), [curve]);
  const filteredCurve = useMemo(() => {
    const count = clampRangeCount[selectedRange] || clampRangeCount['3M'];
    return curveForChart.slice(-count);
  }, [curveForChart, selectedRange]);

  const returnDomain = useMemo(() => {
    if (!filteredCurve.length) return [-1, 1];
    const maxAbs = filteredCurve.reduce((max, item) => {
      const nextValue = Math.abs(Number(item.daily_return_pct) || 0);
      return Math.max(max, nextValue);
    }, 0);
    const padded = Math.max(1, Math.ceil(maxAbs * 1.35 * 10) / 10);
    return [-padded, padded];
  }, [filteredCurve]);

  const curveDomain = useMemo(() => {
    if (!filteredCurve.length) return [0, 120];

    if (showDrawdown) {
      const minValue = filteredCurve.reduce((min, item) => Math.min(min, Number(item.drawdown_pct) || 0), 0);
      const floor = Math.min(-1, Math.floor(minValue - 1));
      return [floor, 0];
    }

    const values = filteredCurve.map((item) => Number(item.curve_level) || 0);
    const minValue = Math.min(...values);
    const maxValue = Math.max(...values);
    const padding = Math.max((maxValue - minValue) * 0.14, selectedCurveIsStaticValue ? Math.max(maxValue * 0.02, 100) : 2.5);
    return [Math.max(0, minValue - padding), maxValue + padding];
  }, [filteredCurve, selectedCurveIsStaticValue, showDrawdown]);

  const staticBaseInvestedReference = selectedCurveIsStaticValue
    ? Number(filteredCurve.find((point) => Number.isFinite(Number(point.base_invested)))?.base_invested || 0)
    : null;

  const returnBarSize = useMemo(() => {
    if (filteredCurve.length > 150) return 3;
    if (filteredCurve.length > 90) return 4;
    if (filteredCurve.length > 45) return 7;
    return 10;
  }, [filteredCurve.length]);

  const selectedMove = useMemo(
    () => (pageData?.performance?.major_move_days || []).find((item) => item.date === selectedMoveDate) || pageData?.performance?.major_move_days?.[0] || null,
    [pageData?.performance?.major_move_days, selectedMoveDate]
  );

  const groupedCustomStressFactors = useMemo(() => {
    return (customStressFactorDefinitions || []).reduce((accumulator, item) => {
      const key = item.group || 'Custom Factors';
      if (!accumulator[key]) {
        accumulator[key] = [];
      }
      accumulator[key].push(item);
      return accumulator;
    }, {});
  }, [customStressFactorDefinitions]);

  const displayedStressScenarios = useMemo(() => {
    const scenarios = [...(pageData?.stress?.scenarios || [])];
    if (stressScenarioPreview) {
      scenarios.push({
        ...stressScenarioPreview,
        key: `preview-${stressScenarioPreview.scenario_id || stressScenarioPreview.key || 'custom'}`,
        name: `${stressScenarioPreview.name} (Preview)`,
        is_preview: true,
      });
    }
    return scenarios;
  }, [pageData?.stress?.scenarios, stressScenarioPreview]);

  const groupedStressScenarios = useMemo(() => {
    return displayedStressScenarios.reduce((accumulator, scenario) => {
      const group = scenario.group || (scenario.is_custom ? 'Custom Scenario Library' : 'System Scenarios');
      if (!accumulator[group]) {
        accumulator[group] = [];
      }
      accumulator[group].push(scenario);
      return accumulator;
    }, { 'Custom Scenario Library': [] });
  }, [displayedStressScenarios]);

  const orderedStressScenarioGroups = useMemo(() => {
    const preferredOrder = ['Custom Scenario Library', 'War & Geopolitics', 'Financial Crisis', 'Liquidity Crisis', 'System Scenarios'];
    return Object.entries(groupedStressScenarios).sort(([left], [right]) => {
      const leftIndex = preferredOrder.indexOf(left);
      const rightIndex = preferredOrder.indexOf(right);
      if (leftIndex !== -1 || rightIndex !== -1) {
        return (leftIndex === -1 ? preferredOrder.length : leftIndex) - (rightIndex === -1 ? preferredOrder.length : rightIndex);
      }
      return left.localeCompare(right);
    });
  }, [groupedStressScenarios]);

  if (loading) {
    return (
      <div className="portfolio-neo-shell portfolio-neo-loading-shell mx-0 -mb-8 -mt-8 min-h-[calc(100vh-8rem)] px-4 py-5 sm:px-5 xl:px-6">
        <div className="portfolio-neo-loading-panel">
          <div className="portfolio-neo-loading-mark">
            <span />
            <span />
            <span />
          </div>
          <div>
            <div className="portfolio-neo-loading-title">Loading portfolio workstation</div>
            <div className="portfolio-neo-loading-copy">Restoring cached allocation, risk and stress modules.</div>
          </div>
        </div>
        <PortfolioPageSkeleton />
      </div>
    );
  }

  if (error && !pageData) {
    return (
      <div className="rounded-3xl border border-rose-500/25 bg-rose-500/10 p-8 text-sm text-rose-100">
        {error}
      </div>
    );
  }

  if (!pageData) {
    return (
      <div className="rounded-3xl border border-dashed border-border bg-card/60 p-8 text-sm text-muted-foreground">
        No portfolio data is available yet.
      </div>
    );
  }

  const { portfolio, meta, overview, left_rail: leftRail, risk_structure: riskStructure, stress, optimization, commentary, loss_reducers: lossReducers } = pageData;
  const portfolioSummaries = pageData?.portfolios?.length
    ? pageData.portfolios
    : [{
        portfolio_id: portfolio?.portfolio_id || 'default',
        name: portfolio?.name || 'Default Portfolio',
        reference_method: portfolio?.reference_method || 'daily_rebalanced',
        asset_count: portfolio?.holdings?.filter((holding) => holding.category !== 'cash').length || 0,
        is_active: true,
      }];
  const activePortfolioId = pageData?.active_portfolio_id || portfolio?.portfolio_id || portfolioSummaries[0]?.portfolio_id;
  const referenceMethod = meta?.reference_method || portfolio?.reference_method || 'daily_rebalanced';
  const isStaticPortfolio = referenceMethod === 'static_dollar';
  const activeOptimization = stressScenarioOptimization || optimization;
  const optimizationVariants = buildOptimizationVariants(activeOptimization);
  const blackLittermanScenarioOptions = buildBlackLittermanScenarioOptions(optimizationVariants);
  const selectedBlackLittermanScenarioKey = blackLittermanScenarioKey || blackLittermanScenarioOptions[0]?.key || '';
  const selectedOptimization = selectOptimizationVariant(
    optimizationVariants,
    optimizationMode,
    blackLittermanObjective,
    selectedBlackLittermanScenarioKey
  ) || activeOptimization;
  const frontierBase = selectedOptimization?.model === 'black_litterman' ? activeOptimization?.base_frontier || [] : [];
  const showBaseFrontier = frontierBase.length && selectedOptimization?.frontier?.length;
  const warnings = meta?.warnings || [];
  const hero = overview?.portfolio_health || {};
  const snapshot = overview?.snapshot || {};
  const baseCurrency = portfolio?.base_currency || snapshot.base_currency || 'USD';
  const referenceBaseDate =
    snapshot.reference_base_date
    || curve?.[0]?.date
    || pageData?.performance?.curve?.[0]?.date
    || meta?.as_of
    || '';
  const referenceDate =
    snapshot.reference_date
    || curve?.[curve.length - 1]?.date
    || pageData?.performance?.curve?.[(pageData?.performance?.curve?.length || 1) - 1]?.date
    || meta?.as_of
    || '';
  const donutData = (leftRail?.asset_class_breakdown || []).map((item) => ({
    ...item,
    value: item.weight_pct,
    fill: CLASS_COLORS[item.asset_class] || '#94a3b8',
  }));
  const riskBars = (riskStructure?.risk_contributors || []).slice(0, 8);
  const kpis = overview?.kpis || [];
  const volatilityMetric = pickMetric(kpis, ['volatility', 'portfolio volatility']);
  const drawdownMetric = pickMetric(kpis, ['max drawdown', 'drawdown']);
  const sharpeMetric = pickMetric(kpis, ['sharpe']);
  const varMetric = pickMetric(kpis, ['var', 'value at risk']);
  const esMetric = pickMetric(kpis, ['expected shortfall', 'shortfall', 'es']);
  const healthMetrics = [
    {
      key: 'mtd',
      label: 'MTD Return',
      compactLabel: 'MTD',
      value: monthToDateReturnPct === null ? pickMetric(kpis, ['1m return', 'month return', 'return'])?.display_value : formatSigned(monthToDateReturnPct, 2),
      tone: Number(monthToDateReturnPct) >= 0 ? 'good' : 'danger',
    },
    {
      key: 'sharpe',
      label: 'Sharpe',
      compactLabel: 'Sharpe',
      value: sharpeMetric?.display_value || 'N/A',
      tone: 'neutral',
    },
    {
      key: 'volatility',
      label: 'Volatility',
      compactLabel: 'Vol',
      value: volatilityMetric?.display_value || 'N/A',
      tone: 'info',
    },
    {
      key: 'drawdown',
      label: 'Max Drawdown',
      compactLabel: 'Max DD',
      value: drawdownMetric?.display_value || 'N/A',
      tone: 'warning',
    },
    {
      key: 'var',
      label: 'VaR (95%)',
      compactLabel: 'VaR',
      value: varMetric?.display_value || formatSigned(stress?.historical_var_95_pct, 2),
      tone: 'danger',
    },
    {
      key: 'es',
      label: 'Expected Shortfall',
      compactLabel: 'ES',
      value: esMetric?.display_value || formatSigned(stress?.historical_es_95_pct, 2),
      tone: 'danger',
    },
  ];
  const handleSectionChange = (nextTab) => {
    setHealthDeckCollapsed(true);
    setActiveTab(nextTab);
  };

  return (
    <div className="portfolio-neo-shell mx-0 -mb-8 -mt-8 min-h-[calc(100vh-8rem)] px-4 py-5 sm:px-5 xl:px-6" data-testid="portfolio-neo-page">
      <PortfolioEditorSheet
        open={editorOpen}
        onOpenChange={(nextOpen) => {
          setEditorOpen(nextOpen);
          if (!nextOpen) setEditingPortfolio(null);
        }}
        portfolio={editingPortfolio || portfolio}
        side="left"
        asOfDate={meta?.as_of}
        saving={saving}
        deleting={deletingPortfolio}
        onSave={handleSavePortfolio}
        onDelete={handleDeletePortfolio}
      />

      {scenarioStudioOpen ? (
        <div
          className="portfolio-neo-modal-backdrop"
          role="presentation"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) {
              setScenarioStudioOpen(false);
            }
          }}
        >
          <div className="portfolio-neo-scenario-modal" role="dialog" aria-modal="true" aria-label="Scenario Studio">
            <div className="portfolio-neo-scenario-modal-header">
              <div>
                <div className="portfolio-neo-eyebrow">
                  <FlaskConical className="h-3.5 w-3.5" />
                  Scenario Studio
                </div>
                <h2>Create custom stress scenario</h2>
              </div>
              <div className="portfolio-neo-scenario-modal-actions">
                <button
                  type="button"
                  onClick={handlePreviewStressScenario}
                  disabled={stressScenarioRunning}
                  className="portfolio-neo-action portfolio-neo-action-accent"
                >
                  <FlaskConical className="h-4 w-4" />
                  {stressScenarioRunning ? 'Running...' : 'Run Preview'}
                </button>
                <button
                  type="button"
                  onClick={handleSaveStressScenario}
                  disabled={stressScenarioSaving}
                  className="portfolio-neo-action portfolio-neo-action-solid"
                >
                  <Save className="h-4 w-4" />
                  {stressScenarioSaving ? 'Saving...' : stressScenarioDraft.scenario_id ? 'Save Changes' : 'Save Scenario'}
                </button>
                <NeoIconButton icon={X} label="Close scenario studio" onClick={() => setScenarioStudioOpen(false)} />
              </div>
            </div>

            <div className="portfolio-neo-scenario-modal-body">
              <div className="grid gap-4 lg:grid-cols-[0.8fr_1.2fr]">
                <div className="rounded-2xl border border-border bg-background/80 p-4">
                  <label className="text-xs font-semibold uppercase tracking-[0.16em] text-muted-foreground">Scenario Name</label>
                  <input
                    type="text"
                    value={stressScenarioDraft.name}
                    onChange={(event) => setStressScenarioDraft((current) => ({ ...current, name: event.target.value }))}
                    placeholder="e.g. Global liquidity crunch"
                    className="mt-2 w-full rounded-2xl border border-border bg-card/80 px-4 py-3 text-sm text-foreground outline-none transition focus:border-indigo-400/50"
                  />
                </div>
                <div className="rounded-2xl border border-border bg-background/80 p-4">
                  <label className="text-xs font-semibold uppercase tracking-[0.16em] text-muted-foreground">Scenario Narrative</label>
                  <textarea
                    value={stressScenarioDraft.description}
                    onChange={(event) => setStressScenarioDraft((current) => ({ ...current, description: event.target.value }))}
                    placeholder="Describe the market background, policy shock or liquidity channel."
                    rows={3}
                    className="mt-2 w-full rounded-2xl border border-border bg-card/80 px-4 py-3 text-sm text-foreground outline-none transition focus:border-indigo-400/50"
                  />
                </div>
              </div>

              {stressScenarioPreview ? (
                <div className="portfolio-neo-scenario-preview-strip">
                  <span>Preview impact</span>
                  <strong className={stressScenarioPreview.estimated_impact_pct >= 0 ? 'text-emerald-300' : 'text-rose-300'}>
                    {formatSigned(stressScenarioPreview.estimated_impact_pct)}
                  </strong>
                  <em>Damage: {stressScenarioPreview.top_damage_driver?.symbol || 'N/A'} | Protection: {stressScenarioPreview.top_protection_driver?.symbol || 'N/A'}</em>
                </div>
              ) : null}

              <div className="space-y-4">
                {Object.entries(groupedCustomStressFactors).map(([groupName, items]) => (
                  <div key={groupName} className="rounded-3xl border border-border/70 bg-background/70 p-4">
                    <div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">{groupName}</div>
                    <div className="mt-4 grid gap-4 md:grid-cols-2">
                      {items.map((factor) => (
                        <div key={factor.key} className="rounded-2xl border border-border bg-card/80 px-4 py-4">
                          <div className="flex items-start justify-between gap-3">
                            <div>
                              <div className="text-sm font-semibold text-foreground">{factor.label}</div>
                              <div className="mt-1 text-xs leading-5 text-muted-foreground">{factor.helper}</div>
                            </div>
                            <div className="rounded-xl border border-border bg-background/70 px-2 py-1 text-[11px] font-semibold text-muted-foreground">
                              %
                            </div>
                          </div>
                          <div className="mt-4 flex items-center gap-3">
                            <input
                              type="number"
                              step="0.1"
                              value={stressScenarioDraft.factors?.[factor.key] ?? 0}
                              onChange={(event) => handleStressFactorChange(factor.key, event.target.value)}
                              className="w-full rounded-2xl border border-border bg-background/80 px-4 py-3 text-sm font-semibold text-foreground outline-none transition focus:border-indigo-400/50"
                            />
                            <span className="text-sm font-semibold text-muted-foreground">%</span>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                ))}
              </div>

              <div className="flex justify-end">
                <button
                  type="button"
                  onClick={resetStressScenarioDraft}
                  className="rounded-2xl border border-border bg-background/80 px-5 py-3 text-sm font-semibold text-muted-foreground transition hover:bg-muted/30"
                >
                  Reset Draft
                </button>
              </div>
            </div>
          </div>
        </div>
      ) : null}

      <div className="portfolio-neo-command-bar">
        <div className="portfolio-neo-command-main">
          <h1 className="portfolio-neo-title">Portfolio Risk Workstation</h1>
          <div className="portfolio-neo-status-strip">
            <span>As of <strong>{meta?.as_of || 'Unknown'}</strong></span>
            <span>Base <strong>{portfolio?.base_currency || 'USD'}</strong></span>
            <span>Coverage <strong>{formatPlain(meta?.coverage_weight_pct, 1)}</strong></span>
            <span>Stress <strong>{savedCustomStressScenarios.length}/{stress?.custom_scenario_limit || 12}</strong></span>
          </div>
        </div>

        <div className="portfolio-neo-toolbar">
          <NeoActionButton icon={RefreshCw} onClick={() => loadPage({ forceRefresh: true })} variant="solid" title="Refresh analytics">
            Refresh
          </NeoActionButton>
        </div>
      </div>

      {warnings.length ? (
        <div className="rounded-3xl border border-amber-500/25 bg-amber-500/10 px-5 py-4" data-testid="portfolio-warning-banner">
          <div className="flex items-start gap-3">
            <AlertTriangle className="mt-0.5 h-4 w-4 text-amber-300" />
            <div className="space-y-2">
              {warnings.map((item, index) => (
                <div key={index} className="text-sm leading-6 text-amber-50">
                  {item}
                </div>
              ))}
            </div>
          </div>
        </div>
      ) : null}

      {error ? (
        <div className="rounded-3xl border border-rose-500/25 bg-rose-500/10 px-5 py-4 text-sm text-rose-100">
          {error}
        </div>
      ) : null}

      <div
        className={`portfolio-neo-workspace ${leftRailOpen ? 'is-left-open' : 'is-left-collapsed'} ${rightRailOpen ? 'is-right-open' : 'is-right-collapsed'}`}
      >
        {portfolioSwitching ? (
          <div className="portfolio-neo-switch-toast" role="status" aria-live="polite">
            <span className="portfolio-neo-switch-spinner" />
            <div>
              <strong>Loading portfolio</strong>
              <small>{portfolioSummaries.find((item) => item.portfolio_id === switchingPortfolioId)?.name || 'Switching allocation context'}</small>
            </div>
          </div>
        ) : null}
        <aside className="portfolio-neo-left-drawer">
          {leftRailOpen ? (
            <>
          <div className="rounded-3xl border border-border bg-card/80 p-5">
            <div className="portfolio-neo-portfolio-row">
              <select
                value={switchingPortfolioId || activePortfolioId || ''}
                disabled={portfolioSwitching}
                onChange={(event) => handleSwitchPortfolio(event.target.value)}
                className="portfolio-neo-select portfolio-neo-portfolio-select"
                aria-label="Switch portfolio"
              >
                {portfolioSummaries.map((item) => (
                  <option key={item.portfolio_id} value={item.portfolio_id}>
                    {item.name || 'Untitled Portfolio'} - {item.reference_method === 'static_dollar' ? 'Static' : 'Rebalanced'}
                  </option>
                ))}
              </select>
              <div className="portfolio-neo-portfolio-actions">
                <NeoIconButton icon={Edit3} label="Edit selected portfolio" onClick={handleEditPortfolio} />
                <NeoIconButton
                  icon={Plus}
                  label="Create portfolio"
                  onClick={handleCreatePortfolio}
                  className={(portfolioSummaries?.length || 0) >= MAX_PORTFOLIO_COUNT ? 'opacity-50' : ''}
                />
              </div>
            </div>

            <div className="mt-4 flex items-center justify-between gap-3">
              <div>
                <div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Portfolio Structure</div>
                <div className="mt-1 text-lg font-semibold text-foreground">Asset-class mix</div>
              </div>
              <div className="portfolio-neo-drawer-header-actions">
                <div className="text-right text-xs text-muted-foreground">
                  Coverage
                  <div className="mt-1 font-semibold text-foreground">{formatPlain(meta?.coverage_weight_pct, 1)}</div>
                </div>
              </div>
            </div>
            <div className="mt-4">
              <AssetMixDonut data={donutData} />
            </div>
          </div>

          <div className="rounded-3xl border border-border bg-card/80 p-5">
            <div className="flex items-center justify-between gap-3">
              <div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Snapshot</div>
              <span className="rounded-full border border-border bg-background/70 px-2.5 py-1 text-[11px] font-semibold text-muted-foreground">
                {isStaticPortfolio ? 'Static' : 'Rebalanced'}
              </span>
            </div>
            <div className="mt-4 space-y-2">
              {[
                ...(isStaticPortfolio ? [
                  {
                    label: 'Market Value',
                    value: (
                      <span className="portfolio-neo-snapshot-value-stack">
                        <b>{formatCurrency(snapshot.static_current_value_usd ?? snapshot.static_total_amount_usd, baseCurrency)}</b>
                        {referenceDate ? <small>{referenceDate}</small> : null}
                      </span>
                    ),
                  },
                  {
                    label: 'Base Invested',
                    value: (
                      <span className="portfolio-neo-snapshot-value-stack is-base">
                        <b>{formatCurrency(snapshot.static_base_invested_usd ?? snapshot.static_total_amount_usd, baseCurrency)}</b>
                        <small>{referenceBaseDate ? `Base date ${referenceBaseDate}` : 'Base date N/A'}</small>
                      </span>
                    ),
                  },
                  {
                    label: 'P/L',
                    value: (
                      <span className="portfolio-neo-snapshot-value-stack">
                        <b className={Number(snapshot.static_unrealized_pnl_usd) >= 0 ? 'text-emerald-300' : 'text-rose-300'}>
                          {formatCurrency(snapshot.static_unrealized_pnl_usd || 0, baseCurrency)}
                        </b>
                        <small>{formatSigned(snapshot.static_unrealized_pnl_pct || 0, 1)}</small>
                      </span>
                    ),
                  },
                ] : [
                  {
                    label: 'Reference NAV',
                    value: (
                      <span className="portfolio-neo-snapshot-value-stack">
                        <b>{snapshot.reference_nav?.toFixed(1) || '100.0'}</b>
                        {referenceDate ? <small>{referenceDate}</small> : null}
                      </span>
                    ),
                  },
                  {
                    label: 'NAV Base',
                    value: (
                      <span className="portfolio-neo-snapshot-value-stack is-base">
                        <b>100.0</b>
                        <small>{referenceBaseDate ? `Base date ${referenceBaseDate}` : 'Base date N/A'}</small>
                      </span>
                    ),
                  },
                  {
                    label: 'Assets / Cash',
                    value: `${snapshot.asset_count || 0} assets / ${formatPlain(snapshot.cash_share_pct, 1)}`,
                  },
                ]),
                {
                  label: 'Concentration',
                  value: `${snapshot.concentration_index?.toFixed(2) || '0.00'} HHI`,
                },
                {
                  label: 'Diversification',
                  value: `${snapshot.diversification_score?.toFixed(0) || 100}/100`,
                },
                {
                  label: isStaticPortfolio ? 'Current Defensive' : 'Defensive Share',
                  value: formatPlain(snapshot.defensive_share_pct, 1),
                },
              ].map((item) => (
                <div key={item.label} className="portfolio-neo-snapshot-row">
                  <span>{item.label}</span>
                  <strong>{item.value}</strong>
                </div>
              ))}
            </div>
          </div>

          <button
            type="button"
            className="portfolio-neo-edge-collapse"
            onClick={() => setLeftRailOpen(false)}
            aria-label="Collapse exposure drawer"
            title="Collapse exposure drawer"
          >
            <span />
          </button>
            </>
          ) : (
            <div className="portfolio-neo-rail-icons">
              <NeoIconButton icon={PanelLeftOpen} label="Open exposure drawer" className="portfolio-neo-drawer-toggle" onClick={() => setLeftRailOpen(true)} />
              <NeoIconButton icon={Layers3} label="Holdings" onClick={() => { setLeftRailOpen(true); setHoldingsExpanded(true); }} />
              <NeoIconButton icon={Gauge} label="Health" onClick={() => setLeftRailOpen(true)} />
              <NeoIconButton icon={Edit3} label="Edit selected portfolio" onClick={handleEditPortfolio} />
              <NeoIconButton
                icon={Plus}
                label="Create portfolio"
                onClick={handleCreatePortfolio}
                className={(portfolioSummaries?.length || 0) >= MAX_PORTFOLIO_COUNT ? 'opacity-50' : ''}
              />
            </div>
          )}
        </aside>

        <section className="portfolio-neo-main-desk">
          <div className={`portfolio-neo-health-card rounded-[32px] border ${healthSurface[hero.label] || healthSurface.STRESSED} ${healthDeckCollapsed ? 'is-collapsed' : ''}`}>
            {healthDeckCollapsed ? (
              <div className="portfolio-neo-health-compact">
                <div className="portfolio-neo-compact-score">
                  <Gauge className="h-4 w-4 text-sky-200" />
                  <strong>{Math.round(hero.score || 0)}</strong>
                  <span>{hero.label || 'N/A'}</span>
                </div>
                <div className="portfolio-neo-compact-metrics">
                  {healthMetrics.map((metric) => (
                    <div key={`compact-${metric.key}`} className="portfolio-neo-compact-metric">
                      <span>{metric.compactLabel || metric.label}</span>
                      <strong>{metric.value || 'N/A'}</strong>
                    </div>
                  ))}
                </div>
                <NeoIconButton
                  icon={ChevronDown}
                  label="Expand health module"
                  onClick={() => setHealthDeckCollapsed(false)}
                />
              </div>
            ) : (
              <>
                <div className="portfolio-neo-health-header">
                  <div className="portfolio-neo-eyebrow">
                    <Gauge className="h-4 w-4" />
                    Portfolio Health
                  </div>
                  <NeoIconButton
                    icon={ChevronUp}
                    label="Collapse health module"
                    onClick={() => setHealthDeckCollapsed(true)}
                  />
                </div>
                <div className="portfolio-neo-health-grid">
                  <div className="portfolio-neo-health-summary">
                    <div className="portfolio-neo-health-score-row">
                      <div className="portfolio-neo-health-score">{Math.round(hero.score || 0)}</div>
                      <div className="portfolio-neo-health-label">{hero.label}</div>
                    </div>
                    <p className="portfolio-neo-health-copy">{hero.summary}</p>
                    <div className="portfolio-neo-reason-list">
                      {(hero.reasons || []).map((item, index) => (
                        <div key={index} className="portfolio-neo-reason-pill">
                          {item}
                        </div>
                      ))}
                    </div>
                  </div>

                  <div className="portfolio-neo-kpi-grid">
                    {healthMetrics.map((metric) => (
                      <div key={metric.key} className={`portfolio-neo-kpi-card portfolio-neo-kpi-${metric.tone}`}>
                        <div className="portfolio-neo-kpi-label">{metric.label}</div>
                        <div className="portfolio-neo-kpi-value">{metric.value || 'N/A'}</div>
                      </div>
                    ))}
                  </div>
                </div>
              </>
            )}
          </div>

          <Tabs value={activeTab} onValueChange={handleSectionChange}>
            <TabsList
              onClick={() => setHealthDeckCollapsed(true)}
              className="h-auto w-full flex-wrap justify-start gap-2 rounded-[24px] border border-border/70 bg-card/70 p-2.5 shadow-[inset_0_1px_0_rgba(255,255,255,0.04)]"
            >
              <TabsTrigger
                value="overview"
                className="rounded-2xl px-5 py-3 text-base font-semibold tracking-tight text-slate-300 hover:text-white data-[state=active]:bg-gradient-to-r data-[state=active]:from-indigo-500/30 data-[state=active]:to-purple-500/25 data-[state=active]:text-white data-[state=active]:shadow-[0_0_0_1px_rgba(129,140,248,0.3),0_14px_34px_rgba(15,23,42,0.28)]"
              >
                Overview
              </TabsTrigger>
              <TabsTrigger
                value="performance"
                className="rounded-2xl px-5 py-3 text-base font-semibold tracking-tight text-slate-300 hover:text-white data-[state=active]:bg-gradient-to-r data-[state=active]:from-indigo-500/30 data-[state=active]:to-purple-500/25 data-[state=active]:text-white data-[state=active]:shadow-[0_0_0_1px_rgba(129,140,248,0.3),0_14px_34px_rgba(15,23,42,0.28)]"
              >
                Performance & Drivers
              </TabsTrigger>
              <TabsTrigger
                value="risk"
                className="rounded-2xl px-5 py-3 text-base font-semibold tracking-tight text-slate-300 hover:text-white data-[state=active]:bg-gradient-to-r data-[state=active]:from-indigo-500/30 data-[state=active]:to-purple-500/25 data-[state=active]:text-white data-[state=active]:shadow-[0_0_0_1px_rgba(129,140,248,0.3),0_14px_34px_rgba(15,23,42,0.28)]"
              >
                Risk Structure
              </TabsTrigger>
              <TabsTrigger
                value="stress"
                className="rounded-2xl px-5 py-3 text-base font-semibold tracking-tight text-slate-300 hover:text-white data-[state=active]:bg-gradient-to-r data-[state=active]:from-indigo-500/30 data-[state=active]:to-purple-500/25 data-[state=active]:text-white data-[state=active]:shadow-[0_0_0_1px_rgba(129,140,248,0.3),0_14px_34px_rgba(15,23,42,0.28)]"
              >
                Stress & Tail Risk
              </TabsTrigger>
              <TabsTrigger
                value="optimization"
                className="rounded-2xl px-5 py-3 text-base font-semibold tracking-tight text-slate-300 hover:text-white data-[state=active]:bg-gradient-to-r data-[state=active]:from-indigo-500/30 data-[state=active]:to-purple-500/25 data-[state=active]:text-white data-[state=active]:shadow-[0_0_0_1px_rgba(129,140,248,0.3),0_14px_34px_rgba(15,23,42,0.28)]"
              >
                Optimization & Commentary
              </TabsTrigger>
            </TabsList>

            <TabsContent value="overview" className="space-y-6">
              <div className="grid gap-6 xl:grid-cols-[1fr_0.95fr]">
                <div className="rounded-3xl border border-border bg-card/80 p-5">
                  <div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Health Drivers</div>
                  <div className="mt-4 space-y-3">
                    {(hero.reasons || []).map((item, index) => (
                      <div key={index} className="rounded-2xl border border-border bg-background/80 px-4 py-4">
                        <div className="text-sm leading-6 text-foreground">{item}</div>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="rounded-3xl border border-border bg-card/80 p-5">
                  <div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Stress Snapshot</div>
                  <div className="portfolio-neo-stress-snapshot-grid mt-4">
                    {(stress?.scenarios || []).map((scenario) => (
                      <div key={scenario.key} className="portfolio-neo-stress-snapshot-card">
                        <div className="min-w-0">
                          <span>{scenario.group || scenario.period || 'Scenario'}</span>
                          <strong>{scenario.name}</strong>
                        </div>
                        <em className={scenario.estimated_impact_pct <= 0 ? 'text-rose-300' : 'text-emerald-300'}>
                          {formatSigned(scenario.estimated_impact_pct)}
                        </em>
                      </div>
                    ))}
                  </div>
                </div>
              </div>

              <div className="portfolio-neo-table-shell">
                <div className="portfolio-neo-table-header">
                  <div>
                    <div className="portfolio-neo-eyebrow">
                      <Layers3 className="h-3.5 w-3.5" />
                      Position Ledger
                    </div>
                    <div className="portfolio-neo-panel-title">Holdings risk context</div>
                  </div>
                  <NeoActionButton
                    icon={holdingsExpanded ? ChevronLeft : ChevronRight}
                    onClick={() => setHoldingsExpanded((current) => !current)}
                    title={holdingsExpanded ? 'Collapse holdings ledger' : 'Open holdings ledger'}
                  >
                    {holdingsExpanded ? 'Collapse' : 'Open'}
                  </NeoActionButton>
                </div>
                {holdingsExpanded ? (
                  <PortfolioHoldingsTable rows={leftRail?.holdings || []} />
                ) : (
                  <EmptyNeoState>
                    Holdings ledger is compressed. Open it when you need position-level notes, correlations and event context.
                  </EmptyNeoState>
                )}
              </div>
            </TabsContent>

            <TabsContent value="performance" className="space-y-6">
              <div className="rounded-3xl border border-border bg-card/80 p-5">
                <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
                  <div>
                    <div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Reference Curve</div>
                    <div className="mt-1 text-lg font-semibold text-foreground">{selectedReferenceCurve?.label || pageData?.performance?.method_label}</div>
                    <div className="mt-1 text-sm text-muted-foreground">{pageData?.performance?.caveat_label}</div>
                  </div>
                  <div className="flex flex-col gap-2 lg:items-end">
                    {referenceCurves.length > 1 ? (
                      <div className="portfolio-neo-segmented is-small" aria-label="Reference curve selector">
                        {referenceCurves.map((option) => (
                          <button
                            key={option.key}
                            type="button"
                            className={selectedReferenceCurveKey === option.key ? 'is-active' : ''}
                            onClick={() => setSelectedReferenceCurveKey(option.key)}
                          >
                            {option.label}
                          </button>
                        ))}
                      </div>
                    ) : null}
                    <div className="flex flex-wrap gap-2">
                      {RANGE_OPTIONS.map((option) => (
                        <button
                          key={option}
                          type="button"
                          onClick={() => setSelectedRange(option)}
                          className={`rounded-full px-3 py-1.5 text-xs font-semibold transition ${
                            selectedRange === option ? 'bg-primary text-primary-foreground' : 'bg-muted text-muted-foreground hover:bg-muted/80'
                          }`}
                        >
                          {option}
                        </button>
                      ))}
                    </div>
                    <div className="flex flex-wrap gap-2">
                      {PERFORMANCE_VIEW_OPTIONS.map((option) => (
                        <button
                          key={option.key}
                          type="button"
                          onClick={() => setCurveViewMode(option.key)}
                          className={`rounded-full px-3 py-1.5 text-xs font-semibold transition ${
                            curveViewMode === option.key ? 'bg-primary text-primary-foreground' : 'bg-muted text-muted-foreground hover:bg-muted/80'
                          }`}
                        >
                          {option.label}
                        </button>
                      ))}
                      <button
                        type="button"
                        onClick={() => setShowDrawdown((current) => !current)}
                        disabled={curveViewMode === 'returns'}
                        className={`rounded-full px-3 py-1.5 text-xs font-semibold transition ${
                          showDrawdown ? 'bg-primary text-primary-foreground' : 'bg-muted text-muted-foreground hover:bg-muted/80'
                        } ${curveViewMode === 'returns' ? 'cursor-not-allowed opacity-50' : ''}`}
                      >
                        {showDrawdown ? `Show ${selectedCurveIsStaticValue ? 'Value' : 'NAV'}` : 'Show Drawdown'}
                      </button>
                    </div>
                  </div>
                </div>

                <div className="mt-4 flex flex-wrap items-center gap-2 text-xs">
                  {curveViewMode !== 'returns' ? (
                      <span className="inline-flex items-center gap-2 rounded-full border border-sky-400/20 bg-sky-400/10 px-3 py-1 text-sky-100">
                        <span className="h-2.5 w-2.5 rounded-full bg-sky-300 shadow-[0_0_10px_rgba(56,189,248,0.6)]" />
                        {showDrawdown ? 'Drawdown curve' : `${curveLevelLabel} curve`}
                      </span>
                  ) : null}
                  {curveViewMode !== 'curve' ? (
                    <span className="inline-flex items-center gap-2 rounded-full border border-emerald-400/20 bg-emerald-400/10 px-3 py-1 text-emerald-100">
                      <span className="h-2.5 w-2.5 rounded-sm bg-emerald-300 shadow-[0_0_10px_rgba(52,211,153,0.45)]" />
                      Daily return bars
                    </span>
                  ) : null}
                </div>

                <div className="mt-6 h-[360px]">
                  <ResponsiveContainer width="100%" height="100%">
                    <ComposedChart data={filteredCurve} margin={{ top: 8, right: 8, left: 4, bottom: 0 }}>
                      <defs>
                        <linearGradient id="portfolioCurve" x1="0" x2="0" y1="0" y2="1">
                          <stop offset="0%" stopColor="#38bdf8" stopOpacity={0.42} />
                          <stop offset="100%" stopColor="#38bdf8" stopOpacity={0.02} />
                        </linearGradient>
                        <linearGradient id="portfolioDrawdown" x1="0" x2="0" y1="0" y2="1">
                          <stop offset="0%" stopColor="#fb7185" stopOpacity={0.36} />
                          <stop offset="100%" stopColor="#fb7185" stopOpacity={0.02} />
                        </linearGradient>
                      </defs>
                      <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" vertical={false} />
                      <XAxis dataKey="date" tick={{ fill: '#94a3b8', fontSize: 11 }} minTickGap={36} />
                      {curveViewMode !== 'returns' ? (
                        <YAxis
                          yAxisId="curve"
                          width={60}
                          domain={curveDomain}
                          tick={{ fill: '#94a3b8', fontSize: 11 }}
                          tickFormatter={(value) => (
                            showDrawdown
                              ? `${Number(value).toFixed(1)}%`
                              : (selectedCurveIsStaticValue ? `$${Math.round(Number(value) / 1000)}k` : Number(value).toFixed(1))
                          )}
                        />
                      ) : null}
                      {curveViewMode !== 'curve' ? (
                        <YAxis
                          yAxisId="returns"
                          orientation={curveViewMode === 'returns' ? 'left' : 'right'}
                          width={56}
                          domain={returnDomain}
                          tick={{ fill: '#94a3b8', fontSize: 11 }}
                          tickFormatter={(value) => `${Number(value).toFixed(1)}%`}
                        />
                      ) : null}
                      <Tooltip
                        cursor={{ stroke: 'rgba(148,163,184,0.42)', strokeDasharray: '4 4', strokeWidth: 1 }}
                        content={(
                          <PortfolioPerformanceTooltip
                            showDrawdown={showDrawdown}
                            chartMode={curveViewMode}
                            curveLabel={curveLevelLabel}
                            curveValueKey="curve_level"
                            curveValueFormatter={(value) => (
                              selectedCurveIsStaticValue
                                ? formatCurrency(value, baseCurrency)
                                : formatPlain(value, 2, '')
                            )}
                          />
                        )}
                      />
                      {curveViewMode !== 'curve' ? (
                        <ReferenceLine yAxisId="returns" y={0} stroke="rgba(148,163,184,0.28)" strokeDasharray="4 4" />
                      ) : null}
                      {curveViewMode !== 'returns' ? (
                        <ReferenceLine
                          yAxisId="curve"
                          y={showDrawdown ? 0 : (selectedCurveIsStaticValue ? staticBaseInvestedReference : 100)}
                          stroke={showDrawdown ? 'rgba(251,113,133,0.32)' : 'rgba(56,189,248,0.22)'}
                          strokeDasharray="4 4"
                        />
                      ) : null}
                      {curveViewMode !== 'curve' ? (
                        <Bar yAxisId="returns" dataKey="daily_return_pct" barSize={returnBarSize} fill="#34d399" fillOpacity={0.82}>
                          {filteredCurve.map((entry) => (
                            <Cell key={`${entry.date}-daily-return`} fill={getDailyReturnBarColor(entry.daily_return_pct)} />
                          ))}
                        </Bar>
                      ) : null}
                      {curveViewMode !== 'returns' ? (
                        <Area
                          yAxisId="curve"
                          type="monotone"
                          dataKey={showDrawdown ? 'drawdown_pct' : 'curve_level'}
                          stroke={showDrawdown ? '#fb7185' : '#38bdf8'}
                          fillOpacity={1}
                          fill={`url(#${showDrawdown ? 'portfolioDrawdown' : 'portfolioCurve'})`}
                          strokeWidth={2.5}
                          dot={false}
                          activeDot={{
                            r: 5,
                            fill: showDrawdown ? '#fb7185' : '#7dd3fc',
                            stroke: '#e2e8f0',
                            strokeWidth: 2,
                          }}
                        />
                      ) : null}
                    </ComposedChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div className="grid gap-6 xl:grid-cols-[0.9fr_1.1fr]">
                <div className="rounded-3xl border border-border bg-card/80 p-5">
                  <div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Major Move Days</div>
                  <div className="mt-4 space-y-3">
                    {(pageData?.performance?.major_move_days || []).map((item) => (
                      <button
                        key={item.date}
                        type="button"
                        onClick={() => setSelectedMoveDate(item.date)}
                        className={`w-full rounded-2xl border px-4 py-4 text-left transition ${
                          selectedMove?.date === item.date ? 'border-primary/35 bg-primary/8' : 'border-border bg-background/80 hover:bg-muted/40'
                        }`}
                      >
                        <div className="flex items-center justify-between gap-3">
                          <div>
                            <div className="text-sm font-semibold text-foreground">{item.date}</div>
                            <div className="mt-1 text-xs text-muted-foreground">{item.explanation}</div>
                          </div>
                          <div className={item.portfolio_return_pct >= 0 ? 'text-emerald-300' : 'text-rose-300'}>
                            {formatSigned(item.portfolio_return_pct)}
                          </div>
                        </div>
                      </button>
                    ))}
                  </div>
                </div>

                <div className="rounded-3xl border border-border bg-card/80 p-5">
                  <div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Selected Move Context</div>
                  {selectedMove ? (
                    <div className="mt-4 space-y-4">
                      <div className="rounded-2xl border border-border bg-background/80 px-4 py-4">
                        <div className="flex flex-wrap items-center justify-between gap-3">
                          <div className="text-lg font-semibold text-foreground">{selectedMove.date}</div>
                          <div className={selectedMove.portfolio_return_pct >= 0 ? 'text-emerald-300' : 'text-rose-300'}>
                            {formatSigned(selectedMove.portfolio_return_pct)}
                          </div>
                        </div>
                        <div className="mt-2 text-sm text-muted-foreground">
                          Drawdown on that day: {formatPlain(selectedMove.drawdown_pct, 1)}
                        </div>
                      </div>

                      <div className="grid gap-4 lg:grid-cols-2">
                        <div className="rounded-2xl border border-border bg-background/80 p-4">
                          <div className="text-xs font-semibold uppercase tracking-[0.16em] text-muted-foreground">Top Contributors</div>
                          <div className="mt-3 space-y-3">
                            {(selectedMove.top_contributors || []).map((item) => (
                              <div key={`${selectedMove.date}-${item.symbol}`} className="flex items-center justify-between text-sm">
                                <span className="font-semibold text-foreground">{item.symbol}</span>
                                <span className={item.weighted_contribution_pct >= 0 ? 'text-emerald-300' : 'text-rose-300'}>
                                  {formatSigned(item.weighted_contribution_pct)}
                                </span>
                              </div>
                            ))}
                          </div>
                        </div>
                        <div className="rounded-2xl border border-border bg-background/80 p-4">
                          <div className="text-xs font-semibold uppercase tracking-[0.16em] text-muted-foreground">Nearby Messages</div>
                          <div className="mt-3 space-y-3">
                            {(selectedMove.nearby_messages || []).map((item, index) => (
                              <div key={`${selectedMove.date}-msg-${index}`} className="rounded-xl bg-card/70 px-3 py-3">
                                <div className="flex items-center justify-between gap-2 text-[11px] font-semibold uppercase tracking-[0.16em] text-muted-foreground">
                                  <span>{item.module}</span>
                                  <span>{item.source}</span>
                                </div>
                                <div className="mt-2 text-sm text-foreground">{item.title}</div>
                              </div>
                            ))}
                            {!selectedMove.nearby_messages?.length ? (
                              <div className="text-sm text-muted-foreground">No relevant saved message context was found near this move date.</div>
                            ) : null}
                          </div>
                        </div>
                      </div>
                    </div>
                  ) : (
                    <div className="mt-4 text-sm text-muted-foreground">No major move days are available yet.</div>
                  )}
                </div>
              </div>
            </TabsContent>

            <TabsContent value="risk" className="space-y-6">
              <PortfolioCorrelationMatrix matrix={riskStructure?.correlation_matrix} />

              <div className="grid gap-6 xl:grid-cols-[1fr_0.95fr]">
                <div className="rounded-3xl border border-border bg-card/80 p-5">
                  <div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Risk Contribution</div>
                  <div className="mt-4 h-[340px]">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={riskBars} layout="vertical" margin={{ left: 24, right: 12 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                        <XAxis type="number" tick={{ fill: '#94a3b8', fontSize: 11 }} tickFormatter={(value) => `${Number(value).toFixed(0)}%`} />
                        <YAxis type="category" dataKey="symbol" tick={{ fill: '#cbd5e1', fontSize: 12 }} width={72} />
                        <Tooltip formatter={(value) => `${Number(value).toFixed(1)}%`} />
                        <Bar dataKey="risk_contribution_pct" radius={[0, 10, 10, 0]} fill="#38bdf8" />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </div>

                <div className="space-y-6">
                  <div className="rounded-3xl border border-border bg-card/80 p-5">
                    <div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Concentration Map</div>
                    <div className="mt-4 h-[220px]">
                      <ResponsiveContainer width="100%" height="100%">
                        <Treemap
                          data={(riskStructure?.concentration || []).map((item) => ({
                            name: item.symbol,
                            size: item.weight_pct,
                            fill: CLASS_COLORS[item.asset_class] || '#94a3b8',
                          }))}
                          dataKey="size"
                          stroke="rgba(15,23,42,0.8)"
                          fill="#38bdf8"
                        />
                      </ResponsiveContainer>
                    </div>
                  </div>

                  <div className="rounded-3xl border border-border bg-card/80 p-5">
                    <div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Why Fragile?</div>
                    <div className="mt-3 text-sm leading-7 text-muted-foreground">
                      {riskStructure?.explainability?.summary}
                    </div>
                  </div>
                </div>
              </div>
            </TabsContent>

            <TabsContent value="stress" className="space-y-6">
              <div className="grid gap-4 xl:grid-cols-[1.2fr_0.8fr]">
                <div className="rounded-3xl border border-border bg-card/80 p-4">
                  <div className="flex items-center justify-between gap-3">
                    <div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Killer Output</div>
                    <span className="rounded-full border border-rose-400/20 bg-rose-500/10 px-2.5 py-1 text-[11px] font-semibold text-rose-100">
                      Worst first
                    </span>
                  </div>
                  <div className="mt-3 grid gap-3 md:grid-cols-3">
                    <div className="portfolio-neo-stress-compact-card">
                      <span>Worst scenario</span>
                      <strong>{stress?.killer_output?.worst_scenario?.name || 'N/A'}</strong>
                      <em className="text-rose-300">{formatSigned(stress?.killer_output?.worst_scenario?.estimated_impact_pct)}</em>
                    </div>
                    <div className="portfolio-neo-stress-compact-card">
                      <span>Best protection</span>
                      <strong>{stress?.killer_output?.best_protection_scenario?.name || 'N/A'}</strong>
                      <em className="text-emerald-300">{stress?.killer_output?.best_protection_scenario?.top_protection_driver?.symbol || 'N/A'}</em>
                    </div>
                    <div className="portfolio-neo-stress-compact-card">
                      <span>Most sensitive</span>
                      <strong>{stress?.killer_output?.most_sensitive_factor?.factor || 'N/A'}</strong>
                      <em>{formatSigned(stress?.killer_output?.most_sensitive_factor?.estimated_portfolio_hit_pct)}</em>
                    </div>
                  </div>
                </div>

                <div className="rounded-3xl border border-border bg-card/80 p-4">
                  <div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Tail Risk</div>
                  <div className="mt-3 grid gap-3 sm:grid-cols-2 xl:grid-cols-1 2xl:grid-cols-2">
                    <div className="portfolio-neo-stress-compact-card">
                      <span>Historical VaR 95%</span>
                      <strong className="text-rose-300">{formatSigned(stress?.historical_var_95_pct)}</strong>
                      <em>Daily loss threshold</em>
                    </div>
                    <div className="portfolio-neo-stress-compact-card">
                      <span>Expected shortfall</span>
                      <strong className="text-rose-300">{formatSigned(stress?.historical_es_95_pct)}</strong>
                      <em>Average tail day</em>
                    </div>
                  </div>
                </div>
              </div>

              <div className="portfolio-neo-stress-board" data-testid="portfolio-stress-cards">
                {orderedStressScenarioGroups.map(([groupName, scenarios]) => (
                  <section key={groupName} className="portfolio-neo-scenario-section">
                    <div className="portfolio-neo-scenario-section-header">
                      <div>
                        <div className="portfolio-neo-section-kicker">
                          {groupName === 'Custom Scenario Library' ? 'Custom Workspace' : 'System Background'}
                        </div>
                        <div className="portfolio-neo-section-title">{groupName}</div>
                      </div>
                      <div className="portfolio-neo-section-actions">
                        <span className="portfolio-neo-scenario-count">
                          {scenarios.length} scenarios
                        </span>
                        {groupName === 'Custom Scenario Library' ? (
                          <NeoActionButton
                            icon={Plus}
                            variant="accent"
                            onClick={() => {
                              resetStressScenarioDraft();
                              setScenarioStudioOpen(true);
                            }}
                            title="Add custom stress scenario"
                          >
                            Add Scenario
                          </NeoActionButton>
                        ) : null}
                      </div>
                    </div>
                    <div className="portfolio-neo-shock-stack">
                      {scenarios.length ? scenarios.map((scenario) => {
                        const scenarioKey = getScenarioIdentity(scenario);
                        return (
                          <StressScenarioEventRow
                            key={scenarioKey}
                            scenario={scenario}
                            onClone={handleCloneSystemScenario}
                            onEdit={handleLoadSavedStressScenario}
                            onDelete={handleDeleteStressScenario}
                            deleting={stressScenarioDeletingId === scenario.scenario_id}
                            expanded={expandedStressScenarioKey === scenarioKey}
                            detailState={stressScenarioDetails[scenarioKey]}
                            onToggleDetails={handleToggleStressScenarioDetail}
                          />
                        );
                      }) : (
                        <div className={`portfolio-neo-empty-scenario ${groupName === 'Custom Scenario Library' ? 'is-compact' : ''}`}>
                          <span>No custom scenarios yet</span>
                          <p>Use Add Scenario, or copy a system scenario and tune its parameters.</p>
                        </div>
                      )}
                    </div>
                  </section>
                ))}
              </div>
            </TabsContent>

            <TabsContent value="optimization" className="space-y-5">
              <section className="portfolio-neo-optimizer-shell" data-testid="portfolio-optimization-compare">
                <div className="portfolio-neo-optimizer-header">
                  <div className="min-w-0">
                    <div className="portfolio-neo-eyebrow">
                      <WandSparkles className="h-3.5 w-3.5" />
                      Optimization Lab
                    </div>
                    <h2 className="portfolio-neo-optimizer-title">Allocation optimizer</h2>
                  </div>

                  <div className="portfolio-neo-mode-stack">
                    <div className="portfolio-neo-segmented" aria-label="Optimization mode">
                      {[
                        { key: 'gmvp', label: 'GMVP' },
                        { key: 'max_sharpe', label: 'Max Sharpe' },
                        { key: 'black_litterman', label: 'Black-Litterman' },
                      ].map((option) => (
                        <button
                          key={option.key}
                          type="button"
                          className={optimizationMode === option.key ? 'is-active' : ''}
                          onClick={() => setOptimizationMode(option.key)}
                        >
                          {option.label}
                        </button>
                      ))}
                    </div>

                    {optimizationMode === 'black_litterman' ? (
                      <div className="portfolio-neo-bl-controls">
                        <select
                          value={selectedBlackLittermanScenarioKey}
                          onChange={(event) => setBlackLittermanScenarioKey(event.target.value)}
                          className="portfolio-neo-select"
                        >
                          {blackLittermanScenarioOptions.map((scenario) => (
                            <option key={scenario.key} value={scenario.key}>
                              {scenario.label} ({formatSigned(scenario.impact, 1)})
                            </option>
                          ))}
                        </select>
                        <div className="portfolio-neo-segmented is-small" aria-label="Black-Litterman objective">
                          {[
                            { key: 'min_risk', label: 'Min Risk' },
                            { key: 'max_sharpe', label: 'Max Sharpe' },
                          ].map((option) => (
                            <button
                              key={option.key}
                              type="button"
                              className={blackLittermanObjective === option.key ? 'is-active' : ''}
                              onClick={() => setBlackLittermanObjective(option.key)}
                            >
                              {option.label}
                            </button>
                          ))}
                        </div>
                      </div>
                    ) : null}
                  </div>
                </div>

                {selectedOptimization?.status === 'ok' ? (
                  <>
                    <div className="portfolio-neo-optimizer-grid">
                      <div className="portfolio-neo-optimizer-summary">
                        <div className="portfolio-neo-optimizer-method">
                          <span>{selectedOptimization.model === 'black_litterman' ? 'Stress-aware optimizer' : 'Historical covariance optimizer'}</span>
                          <strong>{selectedOptimization.method || selectedOptimization.label}</strong>
                        </div>
                        {selectedOptimization.basis?.note ? (
                          <div className="portfolio-neo-optimizer-basis">
                            <span>{selectedOptimization.basis.weight_basis === 'current_market_value' ? 'Static drift basis' : 'Allocation basis'}</span>
                            <strong>
                              {selectedOptimization.basis.total_value_usd
                                ? `${formatCurrency(selectedOptimization.basis.total_value_usd, baseCurrency)} current value`
                                : 'Target weights'}
                            </strong>
                            <p>{selectedOptimization.basis.note}</p>
                          </div>
                        ) : null}
                        <div className="portfolio-neo-optimizer-metrics">
                          <div>
                            <span>Volatility</span>
                            <strong>{formatPlain(selectedOptimization.before_after?.current_volatility_pct, 1)} {'->'} {formatPlain(selectedOptimization.before_after?.optimized_volatility_pct, 1)}</strong>
                          </div>
                          <div>
                            <span>Max Drawdown</span>
                            <strong>{formatPlain(selectedOptimization.before_after?.current_max_drawdown_pct, 1)} {'->'} {formatPlain(selectedOptimization.before_after?.optimized_max_drawdown_pct, 1)}</strong>
                          </div>
                          <div>
                            <span>Diversification</span>
                            <strong>
                              {Number(selectedOptimization.before_after?.current_diversification_score || 0).toFixed(0)} {'->'} {Number(selectedOptimization.before_after?.optimized_diversification_score || 0).toFixed(0)}
                            </strong>
                          </div>
                          <div>
                            <span>Expected Return</span>
                            <strong>{formatPlain(selectedOptimization.current_point?.return, 1)} {'->'} {formatPlain(selectedOptimization.optimized_point?.return, 1)}</strong>
                          </div>
                        </div>
                        {selectedOptimization.view_scenario ? (
                          <div className="portfolio-neo-optimizer-view">
                            <span>Stress target</span>
                            <strong>{selectedOptimization.view_scenario.name || 'Active stress scenario'}</strong>
                            <em>{formatSigned(selectedOptimization.view_scenario.estimated_impact_pct, 1)}</em>
                          </div>
                        ) : null}
                      </div>

                      <div className="portfolio-neo-frontier-panel">
                        <div className="portfolio-neo-frontier-header">
                          <div>
                            <div className="portfolio-neo-eyebrow">Efficient Frontier</div>
                            <div className="portfolio-neo-frontier-title">Risk / return surface</div>
                          </div>
                          <div className="portfolio-neo-frontier-legend">
                            {showBaseFrontier ? <span><i className="is-base" />Historical</span> : null}
                            <span><i className="is-frontier" />Selected</span>
                            <span><i className="is-current" />Current</span>
                            <span><i className="is-optimized" />Optimized</span>
                          </div>
                        </div>
                        {selectedOptimization.frontier?.length ? (
                          <div className="portfolio-neo-frontier-chart">
                            <ResponsiveContainer width="100%" height="100%">
                              <ScatterChart margin={{ top: 16, right: 22, bottom: 14, left: 4 }}>
                                <CartesianGrid strokeDasharray="2 6" stroke="rgba(148,163,184,0.13)" />
                                <XAxis
                                  type="number"
                                  dataKey="risk"
                                  tick={{ fill: '#8f9eab', fontSize: 11 }}
                                  axisLine={{ stroke: 'rgba(148,163,184,0.18)' }}
                                  tickLine={{ stroke: 'rgba(148,163,184,0.18)' }}
                                  name="Risk"
                                  unit="%"
                                />
                                <YAxis
                                  type="number"
                                  dataKey="return"
                                  tick={{ fill: '#8f9eab', fontSize: 11 }}
                                  axisLine={{ stroke: 'rgba(148,163,184,0.18)' }}
                                  tickLine={{ stroke: 'rgba(148,163,184,0.18)' }}
                                  name="Return"
                                  unit="%"
                                />
                                <Tooltip cursor={{ stroke: 'rgba(84,203,187,0.35)', strokeDasharray: '3 4' }} content={<OptimizationFrontierTooltip />} />
                                {showBaseFrontier ? (
                                  <Scatter
                                    name="Historical frontier"
                                    data={frontierBase}
                                    line={{ stroke: 'rgba(148,163,184,0.36)', strokeWidth: 2 }}
                                    fill="rgba(148,163,184,0.36)"
                                    shape={() => null}
                                  />
                                ) : null}
                                <Scatter
                                  name="Selected frontier"
                                  data={selectedOptimization.frontier}
                                  line={{ stroke: '#38bdf8', strokeWidth: 3 }}
                                  fill="#38bdf8"
                                  shape={() => null}
                                />
                                {selectedOptimization.current_point ? (
                                  <Scatter
                                    name="Current allocation"
                                    data={[selectedOptimization.current_point]}
                                    fill="#fbbf24"
                                    shape={<FrontierMarker />}
                                  />
                                ) : null}
                                {selectedOptimization.optimized_point ? (
                                  <Scatter
                                    name="Optimized allocation"
                                    data={[selectedOptimization.optimized_point]}
                                    fill="#34d399"
                                    shape={<FrontierMarker />}
                                  />
                                ) : null}
                              </ScatterChart>
                            </ResponsiveContainer>
                          </div>
                        ) : (
                          <EmptyNeoState>A frontier view will appear once the optimizer has enough risky assets and daily history.</EmptyNeoState>
                        )}
                      </div>
                    </div>

                    <div className="portfolio-neo-optimizer-lower">
                      <div className="portfolio-neo-change-panel">
                        <div className="portfolio-neo-panel-header">
                          <div>
                            <div className="portfolio-neo-eyebrow">Holding Delta</div>
                            <div className="portfolio-neo-panel-title">Recommended allocation changes</div>
                          </div>
                        </div>
                        <div className="portfolio-neo-change-list">
                          {(selectedOptimization.allocation_changes || []).slice(0, 12).map((item) => (
                            <div key={`${selectedOptimization.key}-${item.symbol}`} className="portfolio-neo-change-row">
                              <div className="min-w-0">
                                <strong>{item.symbol}</strong>
                                <span>{item.asset_class}</span>
                              </div>
                              <div className="portfolio-neo-change-track">
                                <i
                                  style={{
                                    width: `${Math.min(100, Math.max(4, Math.abs(Number(item.delta_pct) || 0) * 4))}%`,
                                    marginLeft: Number(item.delta_pct) < 0 ? 'auto' : '0',
                                  }}
                                  className={Number(item.delta_pct) >= 0 ? 'is-up' : 'is-down'}
                                />
                              </div>
                              <div className="portfolio-neo-change-values">
                                <span>{formatPlain(item.current_weight_pct, 1)} {'->'} {formatPlain(item.optimized_weight_pct, 1)}</span>
                                {item.trade_value_usd !== undefined ? (
                                  <span className={Number(item.trade_value_usd) >= 0 ? 'text-emerald-300' : 'text-rose-300'}>
                                    {formatCurrency(item.trade_value_usd, baseCurrency)}
                                  </span>
                                ) : null}
                                <strong className={Number(item.delta_pct) >= 0 ? 'text-emerald-300' : 'text-rose-300'}>
                                  {formatSigned(item.delta_pct, 1)}
                                </strong>
                              </div>
                            </div>
                          ))}
                        </div>
                      </div>

                      <div className="portfolio-neo-change-panel">
                        <div className="portfolio-neo-panel-header">
                          <div>
                            <div className="portfolio-neo-eyebrow">
                              {selectedOptimization.model === 'black_litterman' ? 'Black-Litterman Views' : 'Commentary'}
                            </div>
                            <div className="portfolio-neo-panel-title">
                              {selectedOptimization.model === 'black_litterman' ? 'Scenario-implied returns' : 'Desk notes'}
                            </div>
                          </div>
                        </div>
                        {selectedOptimization.model === 'black_litterman' && selectedOptimization.views?.length ? (
                          <div className="portfolio-neo-view-grid">
                            {selectedOptimization.views.slice(0, 8).map((view) => (
                              <div key={`${selectedOptimization.key}-${view.symbol}`} className="portfolio-neo-view-card">
                                <strong>{view.symbol}</strong>
                                <span>View {formatSigned(view.view_return_pct, 1)}</span>
                                <span>Posterior {formatSigned(view.posterior_return_pct, 1)}</span>
                              </div>
                            ))}
                          </div>
                        ) : (
                          <div className="space-y-3">
                            <p className="text-sm leading-7 text-foreground">{commentary?.text}</p>
                            {(commentary?.bullets || []).slice(0, 3).map((item, index) => (
                              <div key={index} className="portfolio-neo-note">
                                {item}
                              </div>
                            ))}
                          </div>
                        )}
                        {selectedOptimization.model === 'black_litterman' ? (
                          <p className="mt-4 text-sm leading-7 text-foreground">{commentary?.text}</p>
                        ) : null}
                        {(lossReducers?.items || []).length ? (
                          <div className="mt-4 grid gap-2 sm:grid-cols-2">
                            {(lossReducers?.items || []).slice(0, 4).map((item, index) => (
                              <div key={index} className="portfolio-neo-lever">
                                <span>{item.label}</span>
                                <strong>{item.value}</strong>
                              </div>
                            ))}
                          </div>
                        ) : null}
                      </div>
                    </div>
                  </>
                ) : (
                  <EmptyNeoState>{selectedOptimization?.message || 'Optimization needs at least two risky assets with enough daily history.'}</EmptyNeoState>
                )}
              </section>
            </TabsContent>
          </Tabs>
        </section>

        <aside className="portfolio-neo-right-drawer" aria-expanded={rightRailOpen}>
          {rightRailOpen ? (
            <div className="space-y-4">
              <NeoPanel
                eyebrow={t("Decision Drawer")}
                title={t("Live watch stack")}
                icon={BrainCircuit}
                className="p-4"
                action={(
                  <NeoIconButton
                    icon={ChevronRight}
                    label="Collapse decision drawer"
                    className="portfolio-neo-drawer-toggle"
                    onClick={() => setRightRailOpen(false)}
                  />
                )}
              >
                <div className="space-y-3">
                  <NeoHeatBar
                    label="Health score"
                    value={hero.score || 0}
                    color={hero.label === 'HEALTHY' ? '#34d399' : hero.label === 'FRAGILE' ? '#fb7185' : '#f59e0b'}
                  />
                  <NeoMetric
                    label="Worst scenario"
                    value={stress?.killer_output?.worst_scenario?.name || 'N/A'}
                    detail={formatSigned(stress?.killer_output?.worst_scenario?.estimated_impact_pct)}
                    tone="danger"
                    icon={TrendingDown}
                  />
                  <NeoMetric
                    label="Best protection"
                    value={stress?.killer_output?.best_protection_scenario?.top_protection_driver?.symbol || 'N/A'}
                    detail={stress?.killer_output?.best_protection_scenario?.name}
                    tone="good"
                    icon={ShieldCheck}
                  />
                </div>
              </NeoPanel>

              <NeoPanel eyebrow="Alerts" title={`${warnings.length} active notes`} icon={AlertTriangle} className="p-4">
                {warnings.length ? (
                  <div className="space-y-2">
                    {warnings.slice(0, 4).map((item, index) => (
                      <div key={index} className="portfolio-neo-note is-warning">
                        {item}
                      </div>
                    ))}
                  </div>
                ) : (
                  <EmptyNeoState>No data-quality warnings are active for this portfolio.</EmptyNeoState>
                )}
              </NeoPanel>

              <NeoPanel eyebrow="AI Desk" title="Commentary queue" icon={LineChart} className="p-4">
                <p className="text-sm leading-6 text-slate-300">{commentary?.text || 'No commentary is available yet.'}</p>
                <div className="mt-3 space-y-2">
                  {(commentary?.bullets || []).slice(0, 3).map((item, index) => (
                    <div key={index} className="portfolio-neo-note">
                      {item}
                    </div>
                  ))}
                </div>
              </NeoPanel>

              <NeoPanel eyebrow="Loss Reducers" title={lossReducers?.title || 'Protection levers'} icon={Target} className="p-4">
                <div className="space-y-2">
                  {(lossReducers?.items || []).slice(0, 4).map((item, index) => (
                    <div key={index} className="portfolio-neo-lever">
                      <span>{item.label}</span>
                      <strong>{item.value}</strong>
                    </div>
                  ))}
                </div>
              </NeoPanel>
            </div>
          ) : (
            <div className="portfolio-neo-rail-icons">
              <NeoIconButton icon={ChevronLeft} label="Open decision drawer" className="portfolio-neo-drawer-toggle" onClick={() => setRightRailOpen(true)} />
              <NeoIconButton icon={AlertTriangle} label="Warnings" onClick={() => setRightRailOpen(true)} />
              <NeoIconButton icon={LineChart} label="Commentary" onClick={() => setRightRailOpen(true)} />
              <NeoIconButton icon={Target} label="Loss reducers" onClick={() => setRightRailOpen(true)} />
            </div>
          )}
        </aside>
      </div>
    </div>
  );
}
