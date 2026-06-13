import React, { useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  Download,
  FlaskConical,
  Gauge,
  RefreshCw,
  Save,
  ShieldCheck,
  Sparkles,
  Trash2,
  WandSparkles,
} from 'lucide-react';
import {
  Area,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Pie,
  PieChart,
  ResponsiveContainer,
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

const KPI_TONES = ['from-sky-500/20 to-sky-500/5', 'from-emerald-500/20 to-emerald-500/5', 'from-amber-500/20 to-amber-500/5', 'from-rose-500/20 to-rose-500/5', 'from-violet-500/20 to-violet-500/5'];
const RANGE_OPTIONS = ['1M', '3M', '6M', '1Y'];
const PERFORMANCE_VIEW_OPTIONS = [
  { key: 'combined', label: 'Both' },
  { key: 'curve', label: 'Curve' },
  { key: 'returns', label: 'Daily Return' },
];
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

const summarizeIndicator = (indicator = {}) =>
  `${indicator.news || 0}N / ${indicator.government || 0}G / ${indicator.social || 0}S`;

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

function PortfolioPerformanceTooltip({ active, payload, label, showDrawdown, chartMode }) {
  if (!active || !payload?.length) return null;

  const point = payload.find((item) => item?.payload)?.payload;
  if (!point) return null;

  const curveLabel = showDrawdown ? 'Drawdown' : 'Reference NAV';
  const curveValue = showDrawdown
    ? formatPlain(point.drawdown_pct, 2)
    : formatPlain(point.nav, 2, '');
  const returnTone = getReturnTextTone(point.daily_return_pct);

  return (
    <div className="min-w-[220px] rounded-2xl border border-border/80 bg-slate-950/95 px-4 py-3 shadow-[0_16px_45px_rgba(15,23,42,0.45)] backdrop-blur-xl">
      <div className="text-xs font-semibold uppercase tracking-[0.18em] text-slate-400">Performance Snapshot</div>
      <div className="mt-2 text-sm font-semibold text-white">{formatChartDate(label)}</div>
      <div className="mt-3 space-y-2 text-sm">
        {chartMode !== 'returns' ? (
          <div className="flex items-center justify-between gap-4">
            <span className="text-slate-400">{curveLabel}</span>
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

function downloadSummary(payload) {
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = `safecapitai-portfolio-summary-${new Date().toISOString().slice(0, 10)}.json`;
  anchor.click();
  URL.revokeObjectURL(url);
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
      ...(scenario?.factors || {}),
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

export default function PortfolioPage() {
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
  const [activeTab, setActiveTab] = useState('overview');
  const [editorOpen, setEditorOpen] = useState(false);
  const [selectedMoveDate, setSelectedMoveDate] = useState(null);
  const [stressScenarioDraft, setStressScenarioDraft] = useState(() => buildEmptyStressScenarioDraft());
  const [stressScenarioPreview, setStressScenarioPreview] = useState(null);
  const [stressScenarioOptimization, setStressScenarioOptimization] = useState(null);
  const [stressScenarioRunning, setStressScenarioRunning] = useState(false);
  const [stressScenarioSaving, setStressScenarioSaving] = useState(false);
  const [stressScenarioDeletingId, setStressScenarioDeletingId] = useState(null);

  const loadPage = async () => {
    if (!workspaceUsername) {
      // Anonymous visitor: show the empty page state instead of an endless loader.
      setLoading(false);
      return;
    }
    try {
      setLoading(true);
      setError('');
      const response = await portfolioService.getPortfolioPage(workspaceUsername, 400);
      setPageData(response);
      setStressScenarioOptimization(null);
      const defaultMove = response?.performance?.major_move_days?.[0]?.date || null;
      setSelectedMoveDate(defaultMove);
    } catch (loadError) {
      setError(loadError.message || 'Failed to load portfolio analytics.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadPage();
  }, [workspaceUsername]);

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
    try {
      setSaving(true);
      await portfolioService.savePortfolio(workspaceUsername, payload);
      setEditorOpen(false);
      await loadPage();
    } catch (saveError) {
      setError(saveError.message || 'Failed to save the portfolio definition.');
    } finally {
      setSaving(false);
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
      setActiveTab(response?.optimization?.status === 'ok' ? 'optimization' : 'stress');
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
      await loadPage();
      setActiveTab('stress');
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
      await loadPage();
    } catch (deleteError) {
      setError(deleteError.message || 'Failed to delete the custom stress scenario.');
    } finally {
      setStressScenarioDeletingId(null);
    }
  };

  const curve = pageData?.performance?.curve || [];
  const filteredCurve = useMemo(() => {
    const count = clampRangeCount[selectedRange] || clampRangeCount['3M'];
    return curve.slice(-count);
  }, [curve, selectedRange]);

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

    const values = filteredCurve.map((item) => Number(item.nav) || 0);
    const minValue = Math.min(...values);
    const maxValue = Math.max(...values);
    const padding = Math.max((maxValue - minValue) * 0.14, 2.5);
    return [Math.max(0, minValue - padding), maxValue + padding];
  }, [filteredCurve, showDrawdown]);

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

  if (loading) {
    return <PortfolioPageSkeleton />;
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
  const activeOptimization = stressScenarioOptimization || optimization;
  const warnings = meta?.warnings || [];
  const hero = overview?.portfolio_health || {};
  const snapshot = overview?.snapshot || {};
  const donutData = (leftRail?.asset_class_breakdown || []).map((item) => ({
    ...item,
    value: item.weight_pct,
    fill: CLASS_COLORS[item.asset_class] || '#94a3b8',
  }));
  const riskBars = (riskStructure?.risk_contributors || []).slice(0, 8);

  return (
    <div className="mx-auto w-full max-w-[1960px] space-y-6 px-4 py-8 xl:px-6 2xl:px-8" data-testid="portfolio-page">
      <PortfolioEditorSheet
        open={editorOpen}
        onOpenChange={setEditorOpen}
        portfolio={portfolio}
        saving={saving}
        onSave={handleSavePortfolio}
      />

      <div className="sticky top-24 z-20 rounded-[28px] border border-border/70 bg-background/90 px-5 py-4 backdrop-blur-xl">
        <div className="flex flex-col gap-4 xl:flex-row xl:items-center xl:justify-between">
          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-3">
              <span className="rounded-full border border-border bg-card/80 px-3 py-1 text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">
                Portfolio Risk & Scenario Intelligence
              </span>
              <span className="rounded-full bg-muted px-3 py-1 text-xs font-semibold text-foreground">{portfolio?.name || 'Default Portfolio'}</span>
            </div>
            <div className="flex flex-wrap items-end gap-4">
              <div>
                <h1 className="text-3xl font-bold tracking-tight text-foreground">Portfolio</h1>
                <p className="mt-1 text-sm text-muted-foreground">
                  Allocation-aware downside, fragility, stress and protection analysis.
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                {(meta?.caveats || []).map((item) => (
                  <span key={item} className="rounded-full border border-border bg-card/70 px-3 py-1 text-xs font-semibold text-muted-foreground">
                    {item}
                  </span>
                ))}
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <div className="rounded-2xl border border-border bg-card/70 px-4 py-3 text-sm">
              <div className="text-xs font-semibold uppercase tracking-[0.16em] text-muted-foreground">As Of</div>
              <div className="mt-1 font-semibold text-foreground">{meta?.as_of || 'Unknown'}</div>
            </div>
            <div className="rounded-2xl border border-border bg-card/70 px-4 py-3 text-sm">
              <div className="text-xs font-semibold uppercase tracking-[0.16em] text-muted-foreground">Base Currency</div>
              <div className="mt-1 font-semibold text-foreground">{portfolio?.base_currency || 'USD'}</div>
            </div>

            <button
              type="button"
              onClick={() => {
                setActiveTab('stress');
              }}
              className="inline-flex h-11 items-center gap-2 rounded-2xl border border-border bg-card px-4 text-sm font-semibold text-foreground hover:bg-muted"
            >
              <ShieldCheck className="h-4 w-4" />
              Run Stress Test
            </button>
            <button
              type="button"
              onClick={() => {
                setActiveTab('optimization');
              }}
              className="inline-flex h-11 items-center gap-2 rounded-2xl border border-border bg-card px-4 text-sm font-semibold text-foreground hover:bg-muted"
            >
              <WandSparkles className="h-4 w-4" />
              Optimize Portfolio
            </button>
            <button
              type="button"
              onClick={() => downloadSummary(pageData)}
              className="inline-flex h-11 items-center gap-2 rounded-2xl border border-border bg-card px-4 text-sm font-semibold text-foreground hover:bg-muted"
            >
              <Download className="h-4 w-4" />
              Export Summary
            </button>
            <button
              type="button"
              onClick={loadPage}
              className="inline-flex h-11 items-center gap-2 rounded-2xl bg-primary px-4 text-sm font-semibold text-primary-foreground hover:opacity-90"
            >
              <RefreshCw className="h-4 w-4" />
              Refresh
            </button>
            <button
              type="button"
              onClick={() => setEditorOpen(true)}
              className="inline-flex h-11 items-center gap-2 rounded-2xl border border-primary/30 bg-primary/10 px-4 text-sm font-semibold text-primary hover:bg-primary/15"
            >
              <Sparkles className="h-4 w-4" />
              Edit Allocation
            </button>
          </div>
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

      <div className="grid gap-6 xl:grid-cols-[minmax(460px,25%)_minmax(0,1fr)]">
        <aside className="space-y-6">
          <div className="rounded-3xl border border-border bg-card/80 p-5">
            <div className="flex items-center justify-between gap-3">
              <div>
                <div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Portfolio Structure</div>
                <div className="mt-1 text-lg font-semibold text-foreground">Asset-class mix</div>
              </div>
              <div className="text-right text-xs text-muted-foreground">
                Coverage
                <div className="mt-1 font-semibold text-foreground">{formatPlain(meta?.coverage_weight_pct, 1)}</div>
              </div>
            </div>
            <div className="mt-4 grid gap-4 lg:grid-cols-[1.1fr_0.9fr] xl:grid-cols-1">
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={donutData}
                      dataKey="value"
                      nameKey="asset_class"
                      innerRadius={72}
                      outerRadius={112}
                      paddingAngle={3}
                    >
                      {donutData.map((item) => (
                        <Cell key={item.asset_class} fill={item.fill} />
                      ))}
                    </Pie>
                    <Tooltip formatter={(value) => `${Number(value).toFixed(1)}%`} />
                  </PieChart>
                </ResponsiveContainer>
              </div>

              <div className="space-y-3">
                {donutData.map((item) => (
                  <div key={item.asset_class} className="rounded-2xl border border-border bg-background/80 px-4 py-3">
                    <div className="flex items-center justify-between gap-3">
                      <div className="text-sm font-semibold text-foreground">{item.asset_class}</div>
                      <div className="text-sm text-foreground">{item.weight_pct?.toFixed(1)}%</div>
                    </div>
                    <div className="mt-2 flex items-center justify-between text-xs text-muted-foreground">
                      <span>{item.count} assets</span>
                      <span>Risk {formatSigned(item.risk_contribution_pct, 1)}</span>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>

          <div className="rounded-3xl border border-border bg-card/80 p-5">
            <div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Snapshot</div>
            <div className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-1">
              <div className="rounded-2xl border border-border bg-background/80 px-4 py-4">
                <div className="text-xs text-muted-foreground">Reference NAV</div>
                <div className="mt-2 text-2xl font-semibold text-foreground">{snapshot.reference_nav?.toFixed(1)}</div>
              </div>
              <div className="rounded-2xl border border-border bg-background/80 px-4 py-4">
                <div className="text-xs text-muted-foreground">Concentration</div>
                <div className="mt-2 text-2xl font-semibold text-foreground">{snapshot.concentration_index?.toFixed(2)}</div>
              </div>
              <div className="rounded-2xl border border-border bg-background/80 px-4 py-4">
                <div className="text-xs text-muted-foreground">Diversification</div>
                <div className="mt-2 text-2xl font-semibold text-foreground">{snapshot.diversification_score?.toFixed(0)}/100</div>
              </div>
              <div className="rounded-2xl border border-border bg-background/80 px-4 py-4">
                <div className="text-xs text-muted-foreground">Defensive Share</div>
                <div className="mt-2 text-2xl font-semibold text-foreground">{formatPlain(snapshot.defensive_share_pct, 1)}</div>
              </div>
            </div>
          </div>

          <PortfolioHoldingsTable rows={leftRail?.holdings || []} />
        </aside>

        <section className="space-y-6">
          <div className={`rounded-[32px] border p-6 ${healthSurface[hero.label] || healthSurface.STRESSED}`}>
            <div className="grid gap-6 xl:grid-cols-[1.1fr_0.9fr]">
              <div>
                <div className="flex items-center gap-3 text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">
                  <Gauge className="h-4 w-4" />
                  Portfolio Health
                </div>
                <div className="mt-4 flex flex-wrap items-end gap-4">
                  <div className="text-6xl font-semibold tracking-tight text-foreground">{Math.round(hero.score || 0)}</div>
                  <div className="pb-2 text-2xl font-semibold text-foreground">{hero.label}</div>
                </div>
                <p className="mt-4 max-w-3xl text-sm leading-7 text-muted-foreground">{hero.summary}</p>
                <div className="mt-5 flex flex-wrap gap-3">
                  {(hero.reasons || []).map((item, index) => (
                    <div key={index} className="rounded-2xl border border-border/70 bg-background/55 px-4 py-3 text-sm text-foreground">
                      {item}
                    </div>
                  ))}
                </div>
              </div>

              <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-1">
                {(overview?.kpis || []).map((metric, index) => (
                  <div key={metric.label} className={`rounded-2xl border border-border bg-gradient-to-br ${KPI_TONES[index % KPI_TONES.length]} px-4 py-4`}>
                    <div className="text-xs font-semibold uppercase tracking-[0.16em] text-muted-foreground">{metric.label}</div>
                    <div className="mt-2 text-2xl font-semibold text-foreground">{metric.display_value}</div>
                    <div className="mt-2 text-xs leading-6 text-muted-foreground">{metric.help_text}</div>
                  </div>
                ))}
              </div>
            </div>
          </div>

          <Tabs value={activeTab} onValueChange={setActiveTab}>
            <TabsList className="h-auto w-full flex-wrap justify-start gap-2 rounded-[24px] border border-border/70 bg-card/70 p-2.5 shadow-[inset_0_1px_0_rgba(255,255,255,0.04)]">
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
                  <div className="mt-4 grid gap-3">
                    {(stress?.scenarios || []).map((scenario) => (
                      <div key={scenario.key} className="rounded-2xl border border-border bg-background/80 px-4 py-4">
                        <div className="flex items-center justify-between gap-3">
                          <div>
                            <div className="text-sm font-semibold text-foreground">{scenario.name}</div>
                            <div className="mt-1 text-xs text-muted-foreground">{scenario.description}</div>
                          </div>
                          <div className={scenario.estimated_impact_pct <= 0 ? 'text-rose-300' : 'text-emerald-300'}>
                            {formatSigned(scenario.estimated_impact_pct)}
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </TabsContent>

            <TabsContent value="performance" className="space-y-6">
              <div className="rounded-3xl border border-border bg-card/80 p-5">
                <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
                  <div>
                    <div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Reference Curve</div>
                    <div className="mt-1 text-lg font-semibold text-foreground">{pageData?.performance?.method_label}</div>
                    <div className="mt-1 text-sm text-muted-foreground">{pageData?.performance?.caveat_label}</div>
                  </div>
                  <div className="flex flex-col gap-2 lg:items-end">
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
                        {showDrawdown ? 'Show NAV' : 'Show Drawdown'}
                      </button>
                    </div>
                  </div>
                </div>

                <div className="mt-4 flex flex-wrap items-center gap-2 text-xs">
                  {curveViewMode !== 'returns' ? (
                    <span className="inline-flex items-center gap-2 rounded-full border border-sky-400/20 bg-sky-400/10 px-3 py-1 text-sky-100">
                      <span className="h-2.5 w-2.5 rounded-full bg-sky-300 shadow-[0_0_10px_rgba(56,189,248,0.6)]" />
                      {showDrawdown ? 'Drawdown curve' : 'Reference NAV curve'}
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
                          tickFormatter={(value) => (showDrawdown ? `${Number(value).toFixed(1)}%` : Number(value).toFixed(1))}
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
                        content={<PortfolioPerformanceTooltip showDrawdown={showDrawdown} chartMode={curveViewMode} />}
                      />
                      {curveViewMode !== 'curve' ? (
                        <ReferenceLine yAxisId="returns" y={0} stroke="rgba(148,163,184,0.28)" strokeDasharray="4 4" />
                      ) : null}
                      {curveViewMode !== 'returns' ? (
                        <ReferenceLine
                          yAxisId="curve"
                          y={showDrawdown ? 0 : 100}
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
                          dataKey={showDrawdown ? 'drawdown_pct' : 'nav'}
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
              <div className="grid gap-6 xl:grid-cols-[1.2fr_0.8fr]">
                <div className="rounded-3xl border border-border bg-card/80 p-5">
                  <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
                    <div>
                      <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">
                        <FlaskConical className="h-4 w-4" />
                        Scenario Studio
                      </div>
                      <div className="mt-2 text-xl font-semibold text-foreground">Create your own black-swan stress test</div>
                      <p className="mt-2 max-w-3xl text-sm leading-6 text-muted-foreground">
                        Build a custom scenario on top of the existing stress engine. You can define the shock narrative, set every cross-asset input, run a live preview, and save scenarios into your personal stress library.
                      </p>
                    </div>
                    <div className="rounded-2xl border border-border bg-background/80 px-4 py-3 text-sm">
                      <div className="text-xs font-semibold uppercase tracking-[0.16em] text-muted-foreground">Saved custom scenarios</div>
                      <div className="mt-1 text-2xl font-semibold text-foreground">{savedCustomStressScenarios.length}</div>
                      <div className="text-xs text-muted-foreground">Limit {stress?.custom_scenario_limit || 12}</div>
                    </div>
                  </div>

                  <div className="mt-6 grid gap-4 lg:grid-cols-[1fr_1fr]">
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
                        placeholder="Describe the black-swan context or policy shock you want to test."
                        rows={3}
                        className="mt-2 w-full rounded-2xl border border-border bg-card/80 px-4 py-3 text-sm text-foreground outline-none transition focus:border-indigo-400/50"
                      />
                    </div>
                  </div>

                  <div className="mt-6 space-y-4">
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

                  <div className="mt-6 flex flex-wrap gap-3">
                    <button
                      type="button"
                      onClick={handlePreviewStressScenario}
                      disabled={stressScenarioRunning}
                      className="inline-flex items-center gap-2 rounded-2xl bg-gradient-to-r from-indigo-500 to-purple-500 px-5 py-3 text-sm font-semibold text-white transition hover:opacity-95 disabled:cursor-not-allowed disabled:opacity-60"
                    >
                      <FlaskConical className="h-4 w-4" />
                      {stressScenarioRunning ? 'Running...' : 'Run Custom Scenario'}
                    </button>
                    <button
                      type="button"
                      onClick={handleSaveStressScenario}
                      disabled={stressScenarioSaving}
                      className="inline-flex items-center gap-2 rounded-2xl border border-border bg-card px-5 py-3 text-sm font-semibold text-foreground transition hover:bg-card/80 disabled:cursor-not-allowed disabled:opacity-60"
                    >
                      <Save className="h-4 w-4" />
                      {stressScenarioSaving ? 'Saving...' : stressScenarioDraft.scenario_id ? 'Save Changes' : 'Save Scenario'}
                    </button>
                    <button
                      type="button"
                      onClick={resetStressScenarioDraft}
                      className="rounded-2xl border border-border bg-background/80 px-5 py-3 text-sm font-semibold text-muted-foreground transition hover:bg-muted/30"
                    >
                      Reset Draft
                    </button>
                  </div>
                </div>

                <div className="space-y-6">
                  <div className="rounded-3xl border border-border bg-card/80 p-5">
                    <div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Saved Scenario Library</div>
                    <div className="mt-4 space-y-3">
                      {savedCustomStressScenarios.map((scenario) => {
                        const isSelected = stressScenarioDraft.scenario_id === scenario.scenario_id;
                        const activeFactors = Object.entries(scenario.factors || {})
                          .filter(([, value]) => Math.abs(Number(value) || 0) > 0.001)
                          .slice(0, 3);

                        return (
                          <div
                            key={scenario.scenario_id}
                            className={`rounded-2xl border px-4 py-4 transition ${
                              isSelected ? 'border-indigo-400/40 bg-indigo-500/10' : 'border-border bg-background/80'
                            }`}
                          >
                            <div className="flex items-start justify-between gap-3">
                              <div>
                                <div className="text-sm font-semibold text-foreground">{scenario.name}</div>
                                <div className="mt-1 text-xs text-muted-foreground">{formatScenarioTimestamp(scenario.updated_at)}</div>
                              </div>
                              <div className="rounded-full border border-emerald-400/20 bg-emerald-500/10 px-2.5 py-1 text-[11px] font-semibold uppercase tracking-[0.16em] text-emerald-200">
                                Custom
                              </div>
                            </div>
                            {scenario.description ? (
                              <div className="mt-2 text-xs leading-5 text-muted-foreground">{scenario.description}</div>
                            ) : null}
                            {activeFactors.length ? (
                              <div className="mt-3 flex flex-wrap gap-2">
                                {activeFactors.map(([key, value]) => (
                                  <span key={key} className="rounded-full border border-border bg-card/70 px-2.5 py-1 text-[11px] font-semibold text-muted-foreground">
                                    {(customStressFactorDefinitions.find((item) => item.key === key)?.label || key)}: {Number(value).toFixed(1)}%
                                  </span>
                                ))}
                              </div>
                            ) : null}
                            <div className="mt-4 flex gap-2">
                              <button
                                type="button"
                                onClick={() => handleLoadSavedStressScenario(scenario)}
                                className="rounded-xl border border-border bg-card/70 px-3 py-2 text-xs font-semibold text-foreground transition hover:bg-card"
                              >
                                Load
                              </button>
                              <button
                                type="button"
                                onClick={() => handleDeleteStressScenario(scenario.scenario_id)}
                                disabled={stressScenarioDeletingId === scenario.scenario_id}
                                className="inline-flex items-center gap-1 rounded-xl border border-rose-500/20 bg-rose-500/10 px-3 py-2 text-xs font-semibold text-rose-200 transition hover:bg-rose-500/15 disabled:cursor-not-allowed disabled:opacity-60"
                              >
                                <Trash2 className="h-3.5 w-3.5" />
                                {stressScenarioDeletingId === scenario.scenario_id ? 'Removing...' : 'Remove'}
                              </button>
                            </div>
                          </div>
                        );
                      })}
                      {!savedCustomStressScenarios.length ? (
                        <div className="rounded-2xl border border-dashed border-border bg-background/70 px-4 py-6 text-sm text-muted-foreground">
                          No saved custom scenarios yet. Run a draft and save it to build your own stress library.
                        </div>
                      ) : null}
                    </div>
                  </div>

                  <div className="rounded-3xl border border-border bg-card/80 p-5">
                    <div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Live Preview</div>
                    {stressScenarioPreview ? (
                      <div className="mt-4 space-y-4">
                        <div className="rounded-2xl border border-amber-400/20 bg-amber-500/10 px-4 py-4">
                          <div className="flex items-center justify-between gap-3">
                            <div>
                              <div className="text-sm font-semibold text-foreground">{stressScenarioPreview.name}</div>
                              <div className="mt-1 text-xs text-muted-foreground">Unsaved preview result</div>
                            </div>
                            <div className={stressScenarioPreview.estimated_impact_pct >= 0 ? 'text-emerald-300' : 'text-rose-300'}>
                              {formatSigned(stressScenarioPreview.estimated_impact_pct)}
                            </div>
                          </div>
                        </div>
                        <div className="grid gap-3 sm:grid-cols-2">
                          <div className="rounded-2xl border border-border bg-background/80 px-4 py-4">
                            <div className="text-xs text-muted-foreground">Top damage</div>
                            <div className="mt-2 text-lg font-semibold text-foreground">{stressScenarioPreview.top_damage_driver?.symbol || 'N/A'}</div>
                          </div>
                          <div className="rounded-2xl border border-border bg-background/80 px-4 py-4">
                            <div className="text-xs text-muted-foreground">Top protection</div>
                            <div className="mt-2 text-lg font-semibold text-foreground">{stressScenarioPreview.top_protection_driver?.symbol || 'N/A'}</div>
                          </div>
                        </div>
                        <div className="rounded-2xl border border-border bg-background/80 p-4">
                          <div className="text-xs font-semibold uppercase tracking-[0.16em] text-muted-foreground">Factor Attribution</div>
                          <div className="mt-3 space-y-2">
                            {renderFactorImpactList(stressScenarioPreview.factor_attribution, 4).map((factor) => (
                              <div key={factor.factor_key} className="flex items-center justify-between gap-3 text-sm">
                                <span className="text-foreground">{factor.label}</span>
                                <span className={Number(factor.portfolio_impact_pct) >= 0 ? 'text-emerald-300' : 'text-rose-300'}>
                                  {formatSigned(factor.portfolio_impact_pct, 2)}
                                </span>
                              </div>
                            ))}
                          </div>
                        </div>
                      </div>
                    ) : (
                      <div className="mt-4 rounded-2xl border border-dashed border-border bg-background/70 px-4 py-6 text-sm text-muted-foreground">
                        Run a custom scenario to preview the result here before saving it into your scenario library.
                      </div>
                    )}
                  </div>
                </div>
              </div>

              <div className="grid gap-4 xl:grid-cols-2 2xl:grid-cols-3" data-testid="portfolio-stress-cards">
                {displayedStressScenarios.map((scenario) => (
                  <div
                    key={scenario.key}
                    className={`rounded-3xl border p-5 ${
                      scenario.is_preview
                        ? 'border-amber-400/30 bg-[radial-gradient(circle_at_top_left,rgba(251,191,36,0.16),transparent_52%),rgba(15,23,42,0.92)]'
                        : scenario.is_custom
                          ? 'border-indigo-400/25 bg-[radial-gradient(circle_at_top_left,rgba(99,102,241,0.18),transparent_52%),rgba(8,15,29,0.92)]'
                          : 'border-border bg-card/80'
                    }`}
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <div className="flex flex-wrap items-center gap-2">
                          <div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">{scenario.confidence} confidence</div>
                          {scenario.is_custom ? (
                            <span className={`rounded-full px-2.5 py-1 text-[11px] font-semibold uppercase tracking-[0.16em] ${
                              scenario.is_preview
                                ? 'border border-amber-400/25 bg-amber-500/10 text-amber-100'
                                : 'border border-indigo-400/25 bg-indigo-500/10 text-indigo-100'
                            }`}>
                              {scenario.is_preview ? 'Preview' : 'Custom'}
                            </span>
                          ) : (
                            <span className="rounded-full border border-border bg-background/70 px-2.5 py-1 text-[11px] font-semibold uppercase tracking-[0.16em] text-muted-foreground">
                              System
                            </span>
                          )}
                        </div>
                        <div className="mt-2 text-lg font-semibold text-foreground">{scenario.name}</div>
                      </div>
                      <div className={scenario.estimated_impact_pct >= 0 ? 'text-emerald-300' : 'text-rose-300'}>
                        {formatSigned(scenario.estimated_impact_pct)}
                      </div>
                    </div>
                    <p className="mt-3 text-sm leading-6 text-muted-foreground">{scenario.description}</p>
                    <div className="mt-4 space-y-2 text-sm">
                      <div className="flex items-center justify-between gap-3">
                        <span className="text-muted-foreground">Top damage</span>
                        <span className="font-semibold text-foreground">{scenario.top_damage_driver?.symbol || 'N/A'}</span>
                      </div>
                      <div className="flex items-center justify-between gap-3">
                        <span className="text-muted-foreground">Top protection</span>
                        <span className="font-semibold text-foreground">{scenario.top_protection_driver?.symbol || 'N/A'}</span>
                      </div>
                    </div>
                    {scenario.is_custom && scenario.factor_attribution?.length ? (
                      <div className="mt-4 rounded-2xl border border-border/70 bg-background/60 px-3 py-3">
                        <div className="text-[11px] font-semibold uppercase tracking-[0.16em] text-muted-foreground">Factor Attribution</div>
                        <div className="mt-3 space-y-2">
                          {renderFactorImpactList(scenario.factor_attribution, 3).map((factor) => (
                            <div key={`${scenario.key}-${factor.factor_key}`} className="flex items-center justify-between gap-3 text-xs">
                              <span className="text-muted-foreground">{factor.label}</span>
                              <span className={Number(factor.portfolio_impact_pct) >= 0 ? 'text-emerald-300' : 'text-rose-300'}>
                                {formatSigned(factor.portfolio_impact_pct, 2)}
                              </span>
                            </div>
                          ))}
                        </div>
                      </div>
                    ) : null}
                    <div className="mt-4 rounded-2xl border border-border bg-background/70 px-3 py-3 text-xs leading-6 text-muted-foreground">
                      {scenario.caveat}
                    </div>
                  </div>
                ))}
              </div>

              <div className="grid gap-6 xl:grid-cols-[1fr_0.95fr]">
                <div className="rounded-3xl border border-border bg-card/80 p-5">
                  <div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Killer Output</div>
                  <div className="mt-4 grid gap-4 sm:grid-cols-3">
                    <div className="rounded-2xl border border-border bg-background/80 px-4 py-4">
                      <div className="text-xs text-muted-foreground">Worst Scenario</div>
                      <div className="mt-2 text-lg font-semibold text-foreground">{stress?.killer_output?.worst_scenario?.name || 'N/A'}</div>
                      <div className="mt-2 text-sm text-rose-300">{formatSigned(stress?.killer_output?.worst_scenario?.estimated_impact_pct)}</div>
                    </div>
                    <div className="rounded-2xl border border-border bg-background/80 px-4 py-4">
                      <div className="text-xs text-muted-foreground">Best Protection Scenario</div>
                      <div className="mt-2 text-lg font-semibold text-foreground">{stress?.killer_output?.best_protection_scenario?.name || 'N/A'}</div>
                      <div className="mt-2 text-sm text-emerald-300">{stress?.killer_output?.best_protection_scenario?.top_protection_driver?.symbol || 'N/A'}</div>
                    </div>
                    <div className="rounded-2xl border border-border bg-background/80 px-4 py-4">
                      <div className="text-xs text-muted-foreground">Most Sensitive Factor</div>
                      <div className="mt-2 text-lg font-semibold text-foreground">{stress?.killer_output?.most_sensitive_factor?.factor || 'N/A'}</div>
                      <div className="mt-2 text-sm text-muted-foreground">{formatSigned(stress?.killer_output?.most_sensitive_factor?.estimated_portfolio_hit_pct)}</div>
                    </div>
                  </div>
                </div>

                <div className="rounded-3xl border border-border bg-card/80 p-5">
                  <div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Tail Risk</div>
                  <div className="mt-4 grid gap-4 sm:grid-cols-2">
                    <div className="rounded-2xl border border-border bg-background/80 px-4 py-4">
                      <div className="text-xs text-muted-foreground">Historical VaR (95%)</div>
                      <div className="mt-2 text-2xl font-semibold text-rose-300">{formatSigned(stress?.historical_var_95_pct)}</div>
                    </div>
                    <div className="rounded-2xl border border-border bg-background/80 px-4 py-4">
                      <div className="text-xs text-muted-foreground">Expected Shortfall (95%)</div>
                      <div className="mt-2 text-2xl font-semibold text-rose-300">{formatSigned(stress?.historical_es_95_pct)}</div>
                    </div>
                  </div>
                </div>
              </div>
            </TabsContent>

            <TabsContent value="optimization" className="space-y-6">
              <div className="grid gap-6 xl:grid-cols-[1fr_0.95fr]">
                <div className="rounded-3xl border border-border bg-card/80 p-5" data-testid="portfolio-optimization-compare">
                  <div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Before / After</div>
                  {activeOptimization?.status === 'ok' ? (
                    <div className="mt-4 grid gap-4 sm:grid-cols-2">
                      <div className="rounded-2xl border border-border bg-background/80 px-4 py-4">
                        <div className="text-xs text-muted-foreground">Reference Volatility</div>
                        <div className="mt-2 text-lg font-semibold text-foreground">
                          {formatPlain(activeOptimization.before_after?.current_volatility_pct, 1)} -&gt; {formatPlain(activeOptimization.before_after?.optimized_volatility_pct, 1)}
                        </div>
                      </div>
                      <div className="rounded-2xl border border-border bg-background/80 px-4 py-4">
                        <div className="text-xs text-muted-foreground">Max Drawdown</div>
                        <div className="mt-2 text-lg font-semibold text-foreground">
                          {formatPlain(activeOptimization.before_after?.current_max_drawdown_pct, 1)} -&gt; {formatPlain(activeOptimization.before_after?.optimized_max_drawdown_pct, 1)}
                        </div>
                      </div>
                      <div className="rounded-2xl border border-border bg-background/80 px-4 py-4">
                        <div className="text-xs text-muted-foreground">Diversification Score</div>
                        <div className="mt-2 text-lg font-semibold text-foreground">
                          {activeOptimization.before_after?.current_diversification_score?.toFixed(0)} -&gt; {activeOptimization.before_after?.optimized_diversification_score?.toFixed(0)}
                        </div>
                      </div>
                      <div className="rounded-2xl border border-border bg-background/80 px-4 py-4">
                        <div className="text-xs text-muted-foreground">Method</div>
                        <div className="mt-2 text-sm font-semibold text-foreground">{activeOptimization.method}</div>
                      </div>
                      {activeOptimization.view_scenario ? (
                        <div className="rounded-2xl border border-border bg-background/80 px-4 py-4 sm:col-span-2">
                          <div className="text-xs text-muted-foreground">Stress View</div>
                          <div className="mt-2 text-sm font-semibold text-foreground">
                            {activeOptimization.view_scenario.name || 'Active stress scenario'}
                          </div>
                          <div className="mt-1 text-xs text-muted-foreground">
                            Expected impact {formatSigned(activeOptimization.view_scenario.estimated_impact_pct, 1)}
                          </div>
                        </div>
                      ) : null}
                      {activeOptimization.views?.length ? (
                        <div className="rounded-2xl border border-border bg-background/80 px-4 py-4 sm:col-span-2">
                          <div className="text-xs text-muted-foreground">Black-Litterman Views</div>
                          <div className="mt-3 grid gap-2 md:grid-cols-2">
                            {activeOptimization.views.slice(0, 6).map((view) => (
                              <div key={view.symbol} className="flex items-center justify-between rounded-xl border border-border bg-card/70 px-3 py-2 text-xs">
                                <span className="font-semibold text-foreground">{view.symbol}</span>
                                <span className={Number(view.view_return_pct) >= 0 ? 'text-emerald-300' : 'text-rose-300'}>
                                  {formatSigned(view.view_return_pct, 1)}
                                </span>
                              </div>
                            ))}
                          </div>
                        </div>
                      ) : null}
                    </div>
                  ) : (
                    <div className="mt-4 rounded-2xl border border-dashed border-border bg-background/60 px-4 py-6 text-sm text-muted-foreground">
                      {activeOptimization?.message}
                    </div>
                  )}
                </div>

                <div className="rounded-3xl border border-border bg-card/80 p-5">
                  <div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Efficient Frontier</div>
                  {activeOptimization?.status === 'ok' && activeOptimization?.frontier?.length ? (
                    <div className="mt-4 h-[280px]">
                      <ResponsiveContainer width="100%" height="100%">
                        <ScatterChart>
                          <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                          <XAxis
                            type="number"
                            dataKey="risk"
                            tick={{ fill: '#94a3b8', fontSize: 11 }}
                            name="Risk"
                            unit="%"
                          />
                          <YAxis
                            type="number"
                            dataKey="return"
                            tick={{ fill: '#94a3b8', fontSize: 11 }}
                            name="Return"
                            unit="%"
                          />
                          <Tooltip formatter={(value) => `${Number(value).toFixed(1)}%`} />
                          <Scatter data={activeOptimization.frontier} fill="#38bdf8" />
                        </ScatterChart>
                      </ResponsiveContainer>
                    </div>
                  ) : (
                    <div className="mt-4 rounded-2xl border border-dashed border-border bg-background/60 px-4 py-6 text-sm text-muted-foreground">
                      A frontier view will appear once the optimizer has at least two risky assets with enough daily history.
                    </div>
                  )}
                </div>
              </div>

              <div className="grid gap-6 xl:grid-cols-[1fr_0.95fr]">
                <div className="rounded-3xl border border-border bg-card/80 p-5">
                  <div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">AI Commentary</div>
                  <div className="mt-4 rounded-2xl border border-border bg-background/80 px-4 py-4">
                    <p className="text-sm leading-7 text-foreground">{commentary?.text}</p>
                  </div>
                  <div className="mt-4 space-y-3">
                    {(commentary?.bullets || []).map((item, index) => (
                      <div key={index} className="rounded-2xl border border-border bg-background/80 px-4 py-3 text-sm text-muted-foreground">
                        {item}
                      </div>
                    ))}
                  </div>
                </div>

                <div className="rounded-3xl border border-border bg-card/80 p-5">
                  <div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">{lossReducers?.title || 'What reduces your losses?'}</div>
                  <div className="mt-4 space-y-3">
                    {(lossReducers?.items || []).map((item, index) => (
                      <div key={index} className="rounded-2xl border border-border bg-background/80 px-4 py-4">
                        <div className="flex items-center justify-between gap-3">
                          <div className="text-sm font-semibold text-foreground">{item.label}</div>
                          <div className="text-sm font-semibold text-foreground">{item.value}</div>
                        </div>
                        <div className="mt-2 text-sm leading-6 text-muted-foreground">{item.detail}</div>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </TabsContent>
          </Tabs>
        </section>
      </div>
    </div>
  );
}
