/**
 * ModelPerformanceCard
 *
 * Left column:  Signal Quality (4 tiles: Direction Accuracy / IC / ICIR /
 *               Avg Signal Lead) + drawdown warning + disclaimer
 * Right column: Layer B portfolio snapshot — top-K holdings (per-ticker
 *               agent breakdown) + portfolio AI commentary
 *
 * The right side replaces the old "Factor Predictive Power (IC)" bars,
 * because the per-factor IC numbers are now reflected via the ICIR tile
 * on the left and the per-ticker scores on the right.
 *
 * Per-interval signal quality data comes from /api/ensemble/performance.
 * Per-ticker holdings come from /api/portfolio/snapshot (interval-agnostic).
 */
import React, { useEffect, useState } from 'react';
import { fetchModelPerformance, fetchPortfolioSnapshot } from '../services/api';
import type { ModelPerformance, PortfolioSnapshot } from '../services/api';
import { useTranslation } from 'react-i18next';

interface Props {
  isDark: boolean;
  interval: '1h' | '1d' | '1wk';
}

const INTERVAL_LABEL: Record<string, string> = {
  '1h':  'Short-term (1H)',
  '1d':  'Mid-term (1D)',
  '1wk': 'Long-term (1W)',
};

export const ModelPerformanceCard: React.FC<Props> = ({ isDark, interval }) => {
  const { t } = useTranslation();
  const [perf, setPerf] = useState<ModelPerformance | null>(null);
  const [snapshot, setSnapshot] = useState<PortfolioSnapshot | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    fetchModelPerformance(interval).then((data) => {
      setPerf(data);
      setLoading(false);
    });
  }, [interval]);

  useEffect(() => {
    fetchPortfolioSnapshot(5, false)
      .then(setSnapshot)
      .catch(() => setSnapshot(null));
  }, []);

  const bg       = isDark ? 'bg-[#141A2D] border-[#2A3150]/60' : 'bg-white border-gray-200';
  const textMain = isDark ? 'text-white' : 'text-gray-900';
  const textSub  = isDark ? 'text-gray-400' : 'text-gray-500';
  const divider  = isDark ? 'border-[#2A3150]' : 'border-gray-100';

  if (loading) {
    return (
      <div className={`${bg} border rounded-xl p-5 animate-pulse`}>
        <div className={`h-4 w-40 rounded ${isDark ? 'bg-gray-700' : 'bg-gray-200'} mb-3`} />
        <div className={`h-3 w-full rounded ${isDark ? 'bg-gray-700' : 'bg-gray-200'} mb-2`} />
        <div className={`h-3 w-3/4 rounded ${isDark ? 'bg-gray-700' : 'bg-gray-200'}`} />
      </div>
    );
  }

  if (!perf) {
    return (
      <div className={`${bg} border rounded-xl p-5`}>
        <p className={`text-xs ${textSub}`}>
          {t('Model performance data not available. Run training first.')}
        </p>
      </div>
    );
  }

  // ── Left-column metrics ────────────────────────────────────────────────────
  const portfolio = perf.portfolio_eval;
  const winRate = portfolio?.win_rate ?? perf.win_rate;
  const avgReturn = portfolio?.avg_period_return ?? perf.avg_return_trade;
  const winPct = winRate != null ? Math.round(winRate * 100) : null;
  const avgPct = avgReturn != null ? (avgReturn * 100).toFixed(3) : null;
  const maxDrawdownPct = portfolio?.max_drawdown != null
    ? (portfolio.max_drawdown * 100).toFixed(1) : null;
  const drawdownSevere = portfolio?.max_drawdown != null && portfolio.max_drawdown < -0.2;

  const ensembleIC = (perf.factor_ic as unknown as Record<string, number | null>)?.ensemble ?? null;
  const ensembleICIR = (perf.factor_icir as unknown as Record<string, number | null>)?.ensemble ?? null;
  const ensembleSig = (perf.factor_significant as unknown as Record<string, boolean>)?.ensemble ?? false;

  return (
    <div className={`${bg} border rounded-xl p-4`}>

      {/* Header */}
      <div className="flex items-center justify-between mb-3">
        <div>
          <p className={`text-xs font-semibold tracking-wider uppercase ${textSub}`}>
            {t('Model Signal Quality')}
          </p>
          <p className={`text-sm font-medium ${textMain} mt-0.5`}>
            {t(INTERVAL_LABEL[interval])}
          </p>
        </div>
        <span className={`text-xs px-2 py-0.5 rounded-full font-medium
          ${isDark ? 'bg-blue-900/40 text-blue-300' : 'bg-blue-50 text-blue-600'}`}>
          {perf.n_test_samples.toLocaleString()} {t('test samples')}
        </span>
      </div>

      {/* ── Two-column body ── */}
      <div className={`flex gap-5 pt-3 border-t ${divider}`}>

        {/* Left: Signal Quality (4 tiles + drawdown warning) */}
        <div className="flex flex-col gap-2 w-[55%]">
          <div className="grid grid-cols-4 gap-2">
            <MetricTile
              label={t('Direction Accuracy')}
              value={winPct != null ? `${winPct}%` : '—'}
              hint={t('Signal sign match')}
              good={winPct != null && winPct >= 55}
              isDark={isDark}
            />
            <MetricTile
              label={t('Information Coefficient')}
              value={ensembleIC != null ? ensembleIC.toFixed(3) : '—'}
              hint={ensembleSig ? t('Significant') : t('Weak / building')}
              good={ensembleSig}
              isDark={isDark}
            />
            <MetricTile
              label={t('IC Information Ratio')}
              value={ensembleICIR != null ? ensembleICIR.toFixed(2) : '—'}
              hint={
                ensembleICIR != null && ensembleICIR >= 1.0 ? t('Very stable')
                : ensembleICIR != null && ensembleICIR >= 0.5 ? t('Stable')
                : t('Unstable')
              }
              good={ensembleICIR != null && ensembleICIR >= 0.5}
              isDark={isDark}
            />
            <MetricTile
              label={t('Avg Signal Lead')}
              value={avgPct != null ? `+${avgPct}%` : '—'}
              hint={t('Per period')}
              good={avgReturn != null && avgReturn > 0}
              isDark={isDark}
            />
          </div>

          {/* Drawdown warning */}
          {maxDrawdownPct != null && (
            <div className={`rounded-md px-3 py-2 text-xs border ${
              drawdownSevere
                ? (isDark ? 'border-red-900/60 bg-red-950/30 text-red-300' : 'border-red-200 bg-red-50 text-red-700')
                : (isDark ? 'border-amber-900/60 bg-amber-950/20 text-amber-300' : 'border-amber-200 bg-amber-50 text-amber-700')
            }`}>
              <span className="font-bold">⚠ {t('Worst simulated drawdown')}: </span>
              {maxDrawdownPct}%
              <p className={`mt-1 text-[10px] leading-tight ${isDark ? 'opacity-80' : 'opacity-90'}`}>
                {t('Peak-to-trough loss in simulated portfolio. Real trading may differ.')}
              </p>
            </div>
          )}

          {/* Disclaimer — sits right under the drawdown warning (no mt-auto)
              so the left column hugs its natural content height. */}
          <p className={`text-[10px] leading-tight pt-2 border-t ${divider} ${textSub}`}>
            ⓘ {t('Metrics evaluate signal quality on historical patterns, not realized returns. Past performance is not indicative of future results.')}
          </p>
        </div>

        {/* Vertical divider */}
        <div className={`w-px self-stretch ${isDark ? 'bg-[#2A3150]' : 'bg-gray-200'}`} />

        {/* Right: AI Portfolio top-K snapshot */}
        <div className="flex-1 flex flex-col">
          <div className="flex items-baseline justify-between mb-2">
            <p className={`text-xs font-semibold tracking-wider uppercase ${textSub}`}>
              {t('AI Portfolio')}  ·  {t('Top recommendations')}
            </p>
            {snapshot?.ok && snapshot.holdings && (
              <p className={`text-[10px] ${textSub}`}>
                {snapshot.holdings.length}/{snapshot.max_positions ?? 5} {t('positions')}
                {snapshot.cash_pct != null && (
                  <> · {t('Cash')} {snapshot.cash_pct}%</>
                )}
              </p>
            )}
          </div>

          {!snapshot ? (
            <p className={`text-xs ${textSub}`}>{t('Loading...')}</p>
          ) : !snapshot.ok ? (
            <p className={`text-xs ${textSub}`}>{snapshot.error || t('Snapshot unavailable')}</p>
          ) : (
            <PortfolioHoldingsList snapshot={snapshot} isDark={isDark} />
          )}
        </div>
      </div>
    </div>
  );
};


// ── Sub-components ─────────────────────────────────────────────────────────────

interface MetricTileProps {
  label: string;
  value: string;
  hint: string;
  good: boolean;
  isDark: boolean;
}

const MetricTile: React.FC<MetricTileProps> = ({ label, value, hint, good, isDark }) => {
  const bg  = isDark ? 'bg-[#1A1F35] border border-[#2A3150]/40' : 'bg-gray-50';
  const sub = isDark ? 'text-gray-400' : 'text-gray-500';
  return (
    <div className={`${bg} rounded-lg p-3 flex flex-col gap-1`}>
      <p className={`text-[10px] ${sub} leading-tight`}>{label}</p>
      <p className={`text-lg font-bold ${good ? 'text-emerald-500' : 'text-amber-500'}`}>
        {value}
      </p>
      <p className={`text-[10px] ${sub} leading-tight`}>{hint}</p>
    </div>
  );
};


interface HoldingsListProps {
  snapshot: PortfolioSnapshot;
  isDark: boolean;
}

const PortfolioHoldingsList: React.FC<HoldingsListProps> = ({ snapshot, isDark }) => {
  const { t } = useTranslation();
  const textMain = isDark ? 'text-white' : 'text-gray-900';
  const textSub  = isDark ? 'text-gray-400' : 'text-gray-500';
  const cardBg   = isDark ? 'bg-[#1A1F35] border-[#2A3150]/40' : 'bg-gray-50 border-gray-200';

  if (!snapshot.holdings || snapshot.holdings.length === 0) {
    return (
      <p className={`text-xs ${textSub} italic`}>
        {t('No positions recommended — all cash.')}
      </p>
    );
  }

  return (
    // maxHeight ≈ 2.5 holding cards so the panel matches the natural height
    // of the left column (drawdown warning + disclaimer); rest is scrollable.
    // `custom-scrollbar` matches the thin style used by News/Social panels.
    <div className="space-y-2 overflow-y-auto pr-1 custom-scrollbar" style={{ maxHeight: '180px' }}>
      {snapshot.holdings.map((h) => {
        const combined = h.combined_score;
        const tone = combined >= 0.6 ? 'positive' : combined <= 0.4 ? 'negative' : 'neutral';
        const toneColor =
          tone === 'positive'
            ? isDark ? 'text-emerald-400' : 'text-emerald-600'
            : tone === 'negative'
            ? isDark ? 'text-red-400' : 'text-red-600'
            : isDark ? 'text-amber-300' : 'text-amber-600';
        return (
          <div key={h.ticker} className={`${cardBg} border rounded-lg p-2.5`}>
            <div className="flex items-center justify-between mb-1">
              <div className="flex items-baseline gap-2">
                <span className={`text-sm font-bold ${textMain}`}>{h.ticker}</span>
                <span className={`text-xs ${textSub}`}>{h.weight_pct}%</span>
              </div>
              <span className={`text-xs font-bold ${toneColor}`}>
                {(h.combined_score * 100).toFixed(0)}
              </span>
            </div>
            <div className={`flex items-center gap-2 text-[10px] ${textSub}`}>
              {h.news && (
                <span>{t('News')} <span className={textMain}>{((h.news.score + 1) * 50).toFixed(0)}</span></span>
              )}
              {h.news && (h.social || h.fundamentals) && <span>·</span>}
              {h.social && (
                <span>{t('Social')} <span className={textMain}>{((h.social.score + 1) * 50).toFixed(0)}</span></span>
              )}
              {h.social && h.fundamentals && <span>·</span>}
              {h.fundamentals && (
                <span>{t('Fundamentals')} <span className={textMain}>{((h.fundamentals.score + 1) * 50).toFixed(0)}</span></span>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
};

export default ModelPerformanceCard;
