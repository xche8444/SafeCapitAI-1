import DashboardCard from './DashboardCard';
import PremiumActionButton from './PremiumActionButton';
import TrendBadge from './TrendBadge';
import { useTranslation } from 'react-i18next';
import type { CommentaryResult } from '../services/api';

interface TimeframeResult {
  trend: string;
  value: string | number;
  confidence?: number | null;
  patterns: string[];
}

interface AnalysisResults {
  finalScore: string;
  finalValue: string | number | null;
  shortTerm: TimeframeResult;
  midTerm: TimeframeResult | null;
  longTerm: TimeframeResult | null;
  commentary: string;
}

interface ResultsPanelProps {
  isDark: boolean;
  results: AnalysisResults | null;
  loading: boolean;
  activeInterval: '1h' | '1d' | '1wk';
  selectedSymbol: string;
  commentaryExpanded: boolean;
  onToggleExpanded: () => void;
  aiCommentary?: CommentaryResult | null;
  aiCommentaryLoading?: boolean;
  isCommentaryStale?: boolean;
  onGenerateDeepReport?: () => void;
  deepReportDemoMessage?: string | null;
  deepReportErrorMessage?: string | null;
}

const ResultsPanel = ({
  isDark,
  results,
  loading,
  activeInterval,
  selectedSymbol,
  commentaryExpanded,
  onToggleExpanded,
  aiCommentary,
  aiCommentaryLoading,
  isCommentaryStale,
  onGenerateDeepReport,
  deepReportDemoMessage,
  deepReportErrorMessage,
}: ResultsPanelProps) => {
  const { t } = useTranslation();
  const pCardBg = isDark ? 'bg-[#141A2D] border-[#2A3150]/60' : 'bg-white border-gray-200 shadow-sm';
  const subCardBg = isDark ? 'bg-[#1A1F35] border-[#2A3150]/40' : 'bg-gray-50 border-gray-200';
  const pTextMain = isDark ? 'text-white' : 'text-gray-900';
  const pTextSub = isDark ? 'text-gray-400' : 'text-gray-500';
  const outerCardBg = isDark
    ? 'bg-gradient-to-b from-[#1C2039] to-[#121626] border-[#2A3150] shadow-2xl'
    : 'bg-gradient-to-b from-white to-gray-50 border-gray-200 shadow-xl';

  const expandButton = (
    <button
      onClick={onToggleExpanded}
      className={`p-1 mt-0.5 rounded-full transition-colors ${
        isDark ? 'hover:bg-[#2A3150] text-gray-400 hover:text-white' : 'hover:bg-gray-200 text-gray-500 hover:text-gray-900'
      }`}
    >
      <svg
        className={`w-5 h-5 transform transition-transform duration-300 ${commentaryExpanded ? 'rotate-180' : ''}`}
        fill="none"
        viewBox="0 0 24 24"
        stroke="currentColor"
      >
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
      </svg>
    </button>
  );

  const timeframeCards = results
    ? ([
        { label: t('Short-Term Context'), sublabel: t('60 days - 1 hour bars'), data: results.shortTerm, emptyHint: t('No data yet'), interval: '1h' },
        { label: t('Mid-Term Context'), sublabel: t('1 day bars'), data: results.midTerm, emptyHint: t('No 1D cached patterns yet'), interval: '1d' },
        { label: t('Long-Term Context'), sublabel: t('1 week bars'), data: results.longTerm, emptyHint: t('No 1W cached patterns yet'), interval: '1wk' },
      ] as const)
    : [];

  return (
    <>
      <DashboardCard
        title={t('Results - Technical Context Engine')}
        className="h-auto transition-all duration-300 relative"
        isDark={isDark}
        headerRight={expandButton}
      >
        {loading ? (
          <div className="flex items-center gap-3 py-6 px-2">
            <svg className="animate-spin h-5 w-5 text-blue-400" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
              <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
              <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8z" />
            </svg>
            <span className={`text-sm ${isDark ? 'text-gray-400' : 'text-gray-500'}`}>
              {t('Running pattern detection for')} {selectedSymbol}...
            </span>
          </div>
        ) : results ? (
          <div className={`${pCardBg} border rounded-xl p-5`}>
            <div className={`${pTextSub} text-xs font-bold tracking-widest uppercase mb-3`}>
              {t('Technical Timeframe Context')}
            </div>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              {timeframeCards.map(({ label, sublabel, data, emptyHint, interval }) => {
                const isActive = interval === activeInterval;
                return (
                <div key={label} className={`${subCardBg} border rounded-lg p-4 flex flex-col ${isActive ? 'ring-2 ring-blue-500' : ''}`}>
                  <div className={`${pTextSub} text-[10px] font-bold tracking-widest uppercase mb-1`}>{label}</div>
                  <div className={`text-[10px] mb-3 ${isDark ? 'text-gray-600' : 'text-gray-400'}`}>{sublabel}</div>
                  {data ? (
                    <>
                      <div className="flex justify-between items-center mb-3">
                        <span className={`${pTextMain} font-bold`}>
                          {data.confidence != null ? `${data.confidence}/100` : t('Model unavailable')}
                        </span>
                        <TrendBadge text={data.trend} isDark={isDark} />
                      </div>
                      <div className={`text-xs ${isDark ? 'text-gray-500' : 'text-gray-400'} ${commentaryExpanded ? '' : 'line-clamp-2'} flex-1`}>
                        <div>
                          {t('Patterns')}: {data.patterns.length ? data.patterns.map(p => t(p)).join(', ') : t('None')}
                        </div>
                        {commentaryExpanded && (
                          <div className={`mt-3 pt-3 border-t ${isDark ? 'border-[#2A3150]' : 'border-gray-200'} ${isDark ? 'text-gray-300' : 'text-gray-700'}`}>
                            {data.trend.toLowerCase() === 'positive' || data.trend.toLowerCase() === 'bullish'
                              ? t('Bullish momentum detected')
                              : data.trend.toLowerCase() === 'negative' || data.trend.toLowerCase() === 'bearish'
                                ? t('Bearish pressure detected')
                                : t('Neutral, awaiting breakout')}
                          </div>
                        )}
                      </div>
                    </>
                  ) : (
                    <div className="flex flex-col items-center justify-center flex-1 py-4">
                      <svg className={`w-6 h-6 mb-2 ${isDark ? 'text-gray-600' : 'text-gray-300'}`} fill="none" viewBox="0 0 24 24" stroke="currentColor">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z" />
                      </svg>
                      <span className={`text-xs font-medium ${isDark ? 'text-gray-600' : 'text-gray-400'}`}>{emptyHint}</span>
                    </div>
                  )}
                </div>
                );
              })}
            </div>
          </div>
        ) : (
          <div className={`text-sm py-4 ${isDark ? 'text-gray-500' : 'text-gray-400'}`}>
            {t('Detection failed. Please try again.')}
          </div>
        )}
      </DashboardCard>

      {results && !loading && (
        <div className={`mt-6 border rounded-[16px] overflow-hidden flex flex-col ${outerCardBg}`}>
          <div className="flex-1 overflow-y-auto p-5 custom-scrollbar">
            <div className={`w-full ${isDark ? 'bg-[#141A2D]/50 border-[#2A3150]/60' : 'bg-blue-50 border-blue-100'} border rounded-xl border-l-4 border-l-blue-500 px-5 py-4 flex flex-col lg:flex-row gap-5`}>
              <div className={`${pCardBg} border rounded-lg p-5 shrink-0 lg:w-72 flex flex-col justify-center`}>
                <div className={`${pTextSub} text-xs font-semibold tracking-wider mb-2`}>
                  {t('Raw Multi-Horizon Pattern Signal')}
                </div>
                <div className="flex items-center gap-4">
                  {results.finalValue != null ? (
                    <div className={`text-5xl font-black ${pTextMain} tracking-tight`}>
                      {Number(results.finalValue).toFixed(1)}
                      <span className={`ml-1 text-base font-semibold ${pTextSub}`}>/100</span>
                    </div>
                  ) : (
                    <div className={`text-sm font-medium ${isDark ? 'text-gray-500' : 'text-gray-400'}`}>{t('Model unavailable')}</div>
                  )}
                  <TrendBadge text={results.finalScore} isDark={isDark} />
                </div>
                <div className={`text-sm ${isDark ? 'text-gray-500' : 'text-gray-400'} mt-2 font-medium`}>
                  {selectedSymbol} - {t('50 is neutral; raw evidence, not a probability or percentile')}
                </div>
              </div>

              <div className="shrink-0 flex flex-col gap-3 lg:w-56">
                <div className="flex items-center justify-between">
                  <span className={`${isDark ? 'text-blue-400' : 'text-blue-700'} font-semibold text-sm`}>
                    {t('Overall AI Commentary')}
                  </span>
                  {aiCommentary && (
                    <span className={`text-[10px] px-1.5 py-0.5 rounded font-mono ${isDark ? 'bg-[#1A1F35] text-gray-500' : 'bg-white text-gray-400'}`}>
                      {t(aiCommentary.source)}
                    </span>
                  )}
                </div>

                {aiCommentary && (
                  <>
                    <TrendBadge text={aiCommentary.verdict} isDark={isDark} />
                    <div>
                      <div className="flex justify-between mb-1">
                        <span className={`text-[10px] font-semibold tracking-wider uppercase ${isDark ? 'text-gray-500' : 'text-gray-400'}`}>
                          {t('Confidence')}
                        </span>
                        <span className={`text-[10px] font-bold ${isDark ? 'text-gray-300' : 'text-gray-700'}`}>
                          {Math.round(aiCommentary.confidence * 100)}%
                        </span>
                      </div>
                      <div className={`w-full h-1.5 rounded-full ${isDark ? 'bg-[#2A3150]' : 'bg-gray-200'}`}>
                        <div
                          className={`h-1.5 rounded-full transition-all duration-500 ${
                            aiCommentary.verdict === 'Positive'
                              ? 'bg-emerald-500'
                              : aiCommentary.verdict === 'Negative'
                                ? 'bg-red-500'
                                : 'bg-yellow-500'
                          }`}
                          style={{ width: `${Math.round(aiCommentary.confidence * 100)}%` }}
                        />
                      </div>
                    </div>
                  </>
                )}
                <div className="mt-auto pt-2">
                  <PremiumActionButton isDark={isDark} size="sm" onClick={onGenerateDeepReport} className="w-full">
                    {t('Generate deep AI report')}
                  </PremiumActionButton>
                  <div className={`mt-2 text-[10px] leading-4 ${isDark ? 'text-gray-500' : 'text-gray-500'}`}>
                    {t('Uses 3 credits. Combines technical, fundamentals, news, social and macro signals.')}
                  </div>
                </div>
              </div>

              <div className={`hidden lg:block w-px self-stretch ${isDark ? 'bg-blue-500/20' : 'bg-blue-200'}`} />

              <div className="flex-1 flex flex-col gap-3">
                {isCommentaryStale && aiCommentary && !aiCommentaryLoading && (
                  <div className={`flex items-center gap-2 px-3 py-2 rounded-md text-xs ${isDark ? 'bg-amber-500/10 text-amber-400 border border-amber-500/20' : 'bg-amber-50 text-amber-700 border border-amber-200'}`}>
                    <svg className="shrink-0 w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 9v2m0 4h.01M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z" />
                    </svg>
                    {t('Analysis is based on previous data. Pattern data has been updated — click Generate deep AI report to refresh.')}
                  </div>
                )}
                {aiCommentaryLoading ? (
                  <div className="flex items-center gap-2">
                    <svg className="animate-spin h-4 w-4 text-blue-400 shrink-0" fill="none" viewBox="0 0 24 24">
                      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                      <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8z" />
                    </svg>
                    <span className={`text-xs ${isDark ? 'text-gray-500' : 'text-gray-400'}`}>
                      {t('Generating AI analysis...')}
                    </span>
                  </div>
                ) : aiCommentary ? (
                  <>
                    <p className={`text-sm leading-relaxed ${isDark ? 'text-gray-300' : 'text-gray-600'}`}>
                      {aiCommentary.analysis}
                    </p>
                    {aiCommentary.prediction && (
                      <div className={`flex items-start gap-2 pt-2 border-t ${isDark ? 'border-blue-500/20' : 'border-blue-200'}`}>
                        <span className={`shrink-0 text-[10px] font-bold uppercase tracking-widest mt-0.5 px-1.5 py-0.5 rounded ${isDark ? 'bg-blue-500/15 text-blue-400' : 'bg-blue-100 text-blue-700'}`}>
                          {t('Prediction')}
                        </span>
                        <p className={`text-sm leading-relaxed font-medium ${isDark ? 'text-blue-300' : 'text-blue-800'}`}>
                          {aiCommentary.prediction}
                        </p>
                      </div>
                    )}
                    {deepReportErrorMessage && (
                      <div className={`flex items-start gap-2 rounded-md px-3 py-2 text-xs ${isDark ? 'bg-amber-500/10 text-amber-400 border border-amber-500/20' : 'bg-amber-50 text-amber-700 border border-amber-200'}`}>
                        <svg className="shrink-0 w-3.5 h-3.5 mt-0.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 9v2m0 4h.01M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z" />
                        </svg>
                        {deepReportErrorMessage}
                      </div>
                    )}
                    {deepReportDemoMessage && !deepReportErrorMessage && (
                      <div className={`rounded-md px-3 py-2 text-xs ${isDark ? 'bg-blue-500/15 text-blue-300' : 'bg-blue-50 text-blue-700'}`}>
                        {deepReportDemoMessage}
                      </div>
                    )}
                  </>
                ) : (
                  <p className={`text-sm leading-relaxed ${isDark ? 'text-gray-300' : 'text-gray-600'}`}>
                    {results.commentary}
                  </p>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </>
  );
};

export default ResultsPanel;
