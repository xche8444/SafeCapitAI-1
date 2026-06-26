import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import DashboardCard from './DashboardCard';
import PremiumActionButton from './PremiumActionButton';
import { fetchPortfolioSnapshot, type PortfolioSnapshot } from '../services/api';

interface Props {
  isDark: boolean;
  isPro?: boolean;
  maxPositions?: number;
}

const PortfolioPanel = ({ isDark, isPro = true, maxPositions = 5 }: Props) => {
  const { t } = useTranslation();
  const [snapshot, setSnapshot] = useState<PortfolioSnapshot | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const textMain = isDark ? 'text-white' : 'text-gray-900';
  const textSub = isDark ? 'text-gray-400' : 'text-gray-500';
  const cardBg = isDark ? 'bg-[#141A2D] border-[#2A3150]' : 'bg-white border-gray-200 shadow-sm';
  const accentBg = isDark
    ? 'bg-gradient-to-r from-[#1A2035] to-[#141A2D] border-[#2A3150]'
    : 'bg-gradient-to-r from-blue-50 to-white border-blue-100';

  const load = (forceRefresh = false) => {
    setLoading(true);
    setError(null);
    fetchPortfolioSnapshot(maxPositions, forceRefresh)
      .then(setSnapshot)
      .catch((e) => setError(e?.message || String(e)))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [maxPositions]);

  if (!isPro) {
    return (
      <DashboardCard title={t('AI Portfolio')} isDark={isDark}>
        <div className={`${cardBg} border rounded-lg p-4 text-sm ${textSub}`}>
          {t('Portfolio recommendations are a Safeguard Pro feature.')}
        </div>
      </DashboardCard>
    );
  }

  return (
    <DashboardCard title={t('AI Portfolio')} isDark={isDark}>
      <div className={`${accentBg} border rounded-xl p-4 mb-4 relative overflow-hidden`}>
        <div className={`text-xs font-bold tracking-widest mb-1 ${textSub}`}>
          {t('CURRENT RECOMMENDATION')}
        </div>
        {snapshot && snapshot.ok ? (
          <div className="flex items-baseline justify-between">
            <div>
              <span className={`text-2xl font-black ${textMain}`}>{snapshot.holdings.length}</span>
              <span className={`text-sm ${textSub} ml-1`}>
                / {snapshot.max_positions} {t('positions')}
              </span>
            </div>
            <div className={`text-xs ${textSub}`}>
              {t('Cash')}: <span className={`font-bold ${textMain}`}>{snapshot.cash_pct}%</span>
            </div>
          </div>
        ) : (
          <div className={`text-sm ${textSub}`}>{t('Loading...')}</div>
        )}
        <div className="mt-3 flex items-center justify-between">
          <span className={`text-[11px] ${textSub}`}>
            {snapshot?.generated_at && `${t('Updated')}: ${new Date(snapshot.generated_at).toLocaleTimeString()}`}
          </span>
          <PremiumActionButton isDark={isDark} size="sm" onClick={() => load(true)}>
            {loading ? t('Loading...') : t('Refresh')}
          </PremiumActionButton>
        </div>
      </div>

      {error && (
        <div className={`mb-3 rounded-md px-3 py-2 text-xs ${isDark ? 'bg-red-500/15 text-red-300' : 'bg-red-50 text-red-700'}`}>
          {error}
        </div>
      )}

      {snapshot && !snapshot.ok && (
        <div className={`text-xs ${textSub}`}>{snapshot.error}</div>
      )}

      {snapshot?.ok && (
        <>
          {/* Holdings table */}
          <div className="space-y-2 mb-5">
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
                <div key={h.ticker} className={`${cardBg} border rounded-lg p-3`}>
                  <div className="flex items-center justify-between mb-1">
                    <div className="flex items-center gap-2">
                      <span className={`font-bold ${textMain}`}>{h.ticker}</span>
                      <span className={`text-xs ${textSub}`}>{h.weight_pct}%</span>
                    </div>
                    <span className={`text-xs font-bold ${toneColor}`}>
                      {(h.combined_score * 100).toFixed(0)}
                    </span>
                  </div>
                  {/* Per-source mini scores */}
                  <div className={`flex items-center gap-3 text-[11px] ${textSub}`}>
                    {h.news && (
                      <span>📰 {((h.news.score + 1) * 50).toFixed(0)}</span>
                    )}
                    {h.social && (
                      <span>💬 {((h.social.score + 1) * 50).toFixed(0)}</span>
                    )}
                    {h.fundamentals && (
                      <span>📊 {((h.fundamentals.score + 1) * 50).toFixed(0)}</span>
                    )}
                  </div>
                  {/* First driver, if any */}
                  {(h.news?.reasoning || h.fundamentals?.reasoning) && (
                    <div className={`text-xs mt-2 ${textSub} italic`}>
                      “{(h.news?.reasoning || h.fundamentals?.reasoning || '').slice(0, 110)}…”
                    </div>
                  )}
                </div>
              );
            })}
          </div>

          {/* Portfolio commentary */}
          {snapshot.commentary && (
            <div className={`${cardBg} border rounded-lg p-3`}>
              <div className={`text-[10px] font-bold tracking-widest mb-2 ${textSub}`}>
                {t('AI COMMENTARY')}
              </div>
              <p className={`text-sm leading-snug ${textMain}`}>{snapshot.commentary}</p>
            </div>
          )}

          {/* Ranking (collapsed below holdings) */}
          {snapshot.ranking && snapshot.ranking.length > 0 && (
            <details className="mt-4">
              <summary className={`text-[11px] cursor-pointer ${textSub} hover:underline`}>
                {t('Full ranking')} ({snapshot.ranking.length})
              </summary>
              <div className="mt-2 grid grid-cols-2 gap-1 text-xs">
                {snapshot.ranking.map((r) => (
                  <div key={r.ticker} className={`flex justify-between ${textSub}`}>
                    <span>{r.ticker}</span>
                    <span>{(r.score * 100).toFixed(0)}</span>
                  </div>
                ))}
              </div>
            </details>
          )}
        </>
      )}
    </DashboardCard>
  );
};

export default PortfolioPanel;
