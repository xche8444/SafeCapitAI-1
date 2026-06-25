import DashboardCard from './DashboardCard';

import PremiumActionButton from './PremiumActionButton';
import ProMetricLock from './ProMetricLock';
import SentimentGauge from './SentimentGauge';
import AgentInsightCard, { type AgentInsight } from './AgentInsightCard';
import { useTranslation } from 'react-i18next';

interface NewsItem {
  url: string;
  source: string;
  title: string;
  description: string;
}

interface NewsPanelProps {
  isDark: boolean;
  news: NewsItem[];
  score: number;
  agentInsight?: AgentInsight | null;
  isPro?: boolean;
  onUpgrade?: () => void;
  onRunLiveAnalysis?: () => void;
  liveDemoMessage?: string | null;
}

const NewsPanel = ({
  isDark,
  news,
  score,
  agentInsight,
  isPro = true,
  onUpgrade,
  onRunLiveAnalysis,
  liveDemoMessage,
}: NewsPanelProps) => {
  const { t } = useTranslation();
  const pTextMain = isDark ? "text-white" : "text-gray-900";
  const pTextSub = isDark ? "text-gray-400" : "text-gray-500";
  const pGradCard = isDark ? "bg-gradient-to-r from-[#1A2035] to-[#141A2D] border-[#2A3150]" : "bg-gradient-to-r from-blue-50 to-white border-blue-100";

  return (
    <DashboardCard title={t("News")} isDark={isDark}>

      {isPro ? (
        <div className={`${pGradCard} border rounded-xl p-5 mb-5 shadow-lg relative overflow-hidden`}>
          <div className="absolute top-0 right-0 w-32 h-32 bg-emerald-500/10 rounded-full blur-3xl"></div>
          <div className={`${pTextSub} text-xs font-bold tracking-widest mb-1`}>{t("TOTAL SCORE")}</div>
          <div className="flex justify-between items-end relative z-10">
            <div className={`text-3xl font-black ${pTextMain}`}>{(score * 100).toFixed(0)}</div>
          </div>
          <SentimentGauge score={score} isDark={isDark} />
          <div className="mt-4 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <span className={`text-[11px] ${pTextSub}`}>{t("Cached for 12 hours. Live refresh uses 1 credit.")}</span>
            <PremiumActionButton isDark={isDark} size="sm" onClick={onRunLiveAnalysis}>
              {t("Run live news analysis")}
            </PremiumActionButton>
          </div>
          {liveDemoMessage && (
            <div className={`mt-3 rounded-md px-3 py-2 text-xs ${isDark ? 'bg-blue-500/15 text-blue-300' : 'bg-blue-50 text-blue-700'}`}>
              {liveDemoMessage}
            </div>
          )}
        </div>
      ) : (
        <div>
          <ProMetricLock isDark={isDark} label={t("TOTAL SCORE")} onUpgrade={onUpgrade ?? (() => {})} />
          <div className={`-mt-3 mb-5 rounded-lg border px-4 py-3 text-xs ${isDark ? 'border-[#2A3150]/60 bg-[#141A2D] text-gray-400' : 'border-gray-200 bg-white text-gray-500'}`}>
            News articles remain visible on Free. Sentiment score and live refresh are Pro features.
          </div>
        </div>
      )}

      {isPro && (
        <AgentInsightCard insight={agentInsight} isDark={isDark} sourceLabel={t('News')} />
      )}

      <div className="space-y-5">
        {news.map((n, i) => (
          <div key={i} className={`pb-4 border-b ${isDark ? 'border-gray-700' : 'border-gray-200'}`}>
            <div className={`text-xs ${pTextSub} mb-1`}>
              {t("Source")}:{" "}
              <a href={n.url} target="_blank" rel="noopener noreferrer" className="hover:underline">
                {n.source}
              </a>
            </div>
            <a href={n.url} target="_blank" rel="noopener noreferrer">
              <div className={`font-bold ${pTextMain}`}>{t(n.title)}</div>
            </a>
            <div className={`text-sm ${pTextSub} mt-2`}>{t(n.description)}</div>
          </div>
        ))}
      </div>
    </DashboardCard>
  );
};

export default NewsPanel;
