import DashboardCard from './DashboardCard';
import TrendBadge from './TrendBadge';
import PremiumActionButton from './PremiumActionButton';
import ProMetricLock from './ProMetricLock';
import SentimentGauge from './SentimentGauge';
import AgentInsightCard, { type AgentInsight } from './AgentInsightCard';
import { useTranslation } from 'react-i18next';

interface SocialPost {
  title: string;
  subreddit: string;   // doubles as source label (e.g. "reddit:wallstreetbets" or "stocktwits")
  upvotes: number;
  comments: number;
  url: string;
}

interface SocialPanelProps {
  isDark: boolean;
  selectedSymbol: string;
  redditPosts: SocialPost[];
  score: number;
  agentInsight?: AgentInsight | null;
  isPro?: boolean;
  onUpgrade?: () => void;
  onRunLiveAnalysis?: () => void;
  liveDemoMessage?: string | null;
}

const SocialPanel = ({
  isDark,
  selectedSymbol,
  redditPosts,
  score,
  agentInsight,
  isPro = true,
  onUpgrade,
  onRunLiveAnalysis,
  liveDemoMessage,
}: SocialPanelProps) => {
  const { t } = useTranslation();
  const pTextMain = isDark ? "text-white" : "text-gray-900";
  const pTextSub = isDark ? "text-gray-400" : "text-gray-500";
  const pCardBg = isDark ? "bg-[#141A2D] border-[#2A3150]/60" : "bg-white border-gray-200 shadow-sm";
  const pGradCard = isDark ? "bg-gradient-to-r from-[#1A2035] to-[#141A2D] border-[#2A3150]" : "bg-gradient-to-r from-blue-50 to-white border-blue-100";

  return (
    <DashboardCard title={t("Social")} isDark={isDark}>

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
              {t("Run live social analysis")}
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
            Social posts remain visible on Free. Sentiment score and live refresh are Pro features.
          </div>
        </div>
      )}

      {isPro && (
        <AgentInsightCard insight={agentInsight} isDark={isDark} sourceLabel={t('Social (Reddit + StockTwits)')} />
      )}

      <div className={`${pCardBg} border rounded-lg p-3 mb-5 flex justify-between items-center`}>
        <span className={`text-xs ${pTextSub} font-bold`}>{t("Related Social Posts")}</span>
        <span className={`text-xs ${isDark ? 'text-gray-300' : 'text-gray-600'}`}>({selectedSymbol})</span>
      </div>

      <div className="space-y-5">
        {redditPosts.map((post, i) => (
          <div key={i} className="pb-4">
            <div className={`text-[15px] font-bold ${pTextMain} mb-2`}>{post.title}</div>
            <div className="flex items-center gap-2 mb-2 flex-wrap">
              <span className={`text-xs ${pTextSub}`}>{post.subreddit ? `r/${post.subreddit}` : t('Social')}</span>
              <TrendBadge text={t("Relevant")} isDark={isDark} />
              <TrendBadge text={t(post.upvotes > 50 ? "Positive" : "Neutral")} isDark={isDark} />
            </div>
            <div className={`flex items-center gap-3 text-xs ${pTextSub} mb-2`}>
              <span>↑ {post.upvotes} {t("upvotes")}</span>
              <span>💬 {post.comments} {t("comments")}</span>
            </div>
            <a href={post.url} target="_blank" rel="noopener noreferrer">
              <p className={`text-sm ${isDark ? 'text-gray-300' : 'text-gray-600'} hover:underline`}>{t("View discussion")}</p>
            </a>
          </div>
        ))}
      </div>
    </DashboardCard>
  );
};

export default SocialPanel;
