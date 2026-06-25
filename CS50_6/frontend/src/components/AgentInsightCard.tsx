import { useTranslation } from 'react-i18next';

export interface AgentInsight {
  score: number;            // signed [-1, 1]
  score_pct: number;        // display [0, 100]
  confidence: number;       // [0, 1]
  key_drivers: string[];
  reasoning: string;
  sample_count: number;
  scored_at: string | null;
}

interface Props {
  insight: AgentInsight | null | undefined;
  isDark: boolean;
  sourceLabel: string;
}

const AgentInsightCard = ({ insight, isDark, sourceLabel }: Props) => {
  const { t } = useTranslation();
  const textMain = isDark ? 'text-white' : 'text-gray-900';
  const textSub = isDark ? 'text-gray-400' : 'text-gray-500';
  const cardBg = isDark ? 'bg-[#1A2035] border-[#2A3150]' : 'bg-blue-50/40 border-blue-100';

  if (!insight) {
    return (
      <div className={`${cardBg} border rounded-lg p-3 mb-4 text-xs ${textSub}`}>
        {t('AI insight not yet available for')} {sourceLabel}.{' '}
        {t('Click "Run live" to generate one.')}
      </div>
    );
  }

  // Sentiment tone
  const tone = insight.score >= 0.2 ? 'positive'
             : insight.score <= -0.2 ? 'negative'
             : 'neutral';
  const toneColor = tone === 'positive'
    ? (isDark ? 'text-emerald-400' : 'text-emerald-600')
    : tone === 'negative'
    ? (isDark ? 'text-red-400' : 'text-red-600')
    : (isDark ? 'text-amber-300' : 'text-amber-600');
  const toneBg = tone === 'positive'
    ? (isDark ? 'bg-emerald-500/10' : 'bg-emerald-50')
    : tone === 'negative'
    ? (isDark ? 'bg-red-500/10' : 'bg-red-50')
    : (isDark ? 'bg-amber-500/10' : 'bg-amber-50');
  const toneLabel = tone === 'positive' ? 'Bullish' : tone === 'negative' ? 'Bearish' : 'Neutral';

  return (
    <div className={`${cardBg} border rounded-lg p-4 mb-4`}>
      <div className="flex items-center justify-between mb-2">
        <div className="flex items-center gap-2">
          <span className={`text-[10px] font-bold tracking-widest ${textSub}`}>{t('AI INSIGHT')}</span>
          <span className={`text-[10px] ${textSub}`}>· {sourceLabel}</span>
        </div>
        <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${toneBg} ${toneColor}`}>
          {t(toneLabel)} · {insight.score_pct.toFixed(0)}
        </span>
      </div>

      {insight.reasoning && (
        <p className={`text-sm ${textMain} leading-snug mb-3`}>
          {insight.reasoning}
        </p>
      )}

      {insight.key_drivers && insight.key_drivers.length > 0 && (
        <ul className="space-y-1 mb-3">
          {insight.key_drivers.slice(0, 3).map((d, i) => (
            <li key={i} className={`text-xs ${textSub} pl-3 relative`}>
              <span className="absolute left-0 top-1">·</span>
              {d}
            </li>
          ))}
        </ul>
      )}

      <div className={`flex items-center gap-3 text-[10px] ${textSub}`}>
        <span>{t('Confidence')}: {(insight.confidence * 100).toFixed(0)}%</span>
        {insight.sample_count > 0 && (
          <span>· {insight.sample_count} {t('items analyzed')}</span>
        )}
      </div>
    </div>
  );
};

export default AgentInsightCard;
