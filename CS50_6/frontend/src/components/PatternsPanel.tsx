import DashboardCard from './DashboardCard';
import TrendBadge from './TrendBadge';
import { useTranslation } from 'react-i18next';

interface PatternItem {
  name: string;
  timeframe: string;
  score: string;
  status: string;
}

interface PatternsPanelProps {
  isDark: boolean;
  patterns: PatternItem[];
  loading: boolean;
  intervalLabel?: string;
  totalCount?: number;
  distribution?: {
    bullish: number;
    bearish: number;
    neutral: number;
  } | null;
}

const PatternsPanel = ({ isDark, patterns, loading, intervalLabel = "1H", totalCount, distribution }: PatternsPanelProps) => {
  const { t } = useTranslation();
  const pTextMain = isDark ? "text-white" : "text-gray-900";
  const pTextSub = isDark ? "text-gray-400" : "text-gray-500";
  const pCardBg = isDark ? "bg-[#141A2D] border-[#2A3150]/60" : "bg-white border-gray-200 shadow-sm";
  const pGradCard = isDark ? "bg-gradient-to-r from-[#1A2035] to-[#141A2D] border-[#2A3150]" : "bg-gradient-to-r from-blue-50 to-white border-blue-100";

  const total = totalCount ?? patterns.length;
  const bullish = distribution?.bullish ?? 0;
  const bearish = distribution?.bearish ?? 0;
  const neutral = distribution?.neutral ?? 0;
  const distSum = Math.max(1, bullish + bearish + neutral);
  const bullishPct = Math.round((bullish / distSum) * 100);
  const bearishPct = Math.round((bearish / distSum) * 100);
  const neutralPct = Math.max(0, 100 - bullishPct - bearishPct);

  return (
    <DashboardCard title={t("Patterns")} isDark={isDark} className="h-full">
      {loading ? (
        <div className="flex flex-col items-center justify-center h-40 gap-3">
          <svg className="animate-spin h-6 w-6 text-blue-400" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
            <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
            <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8z" />
          </svg>
          <span className={`text-xs ${isDark ? 'text-gray-500' : 'text-gray-400'}`}>{t("Detecting patterns…")}</span>
        </div>
      ) : (
        <>
          <div className={`${pGradCard} border rounded-xl p-5 mb-5 shadow-lg`}>
            <div className={`${pTextSub} text-xs font-bold tracking-widest mb-1`}>{t("TOTAL PATTERNS DETECTED")}</div>
            <div className="flex justify-between items-end">
              <div className={`text-3xl font-black ${pTextMain}`}>{total}</div>
              <div className={`text-xs ${pTextSub}`}>{t("Last 5 formations")}</div>
            </div>
            <div className="flex gap-1 h-1.5 mt-3">
              <div
                className={`h-full rounded-l ${isDark ? 'bg-[#10B981]' : 'bg-emerald-500'}`}
                style={{ width: `${(bullish / distSum) * 100}%` }}
              />
              <div
                className={`h-full ${isDark ? 'bg-[#EF4444]' : 'bg-red-500'}`}
                style={{ width: `${(bearish / distSum) * 100}%` }}
              />
              <div
                className={`h-full rounded-r ${isDark ? 'bg-[#F59E0B]' : 'bg-amber-400'}`}
                style={{ width: `${(neutral / distSum) * 100}%` }}
              />
            </div>
            <div className={`mt-2 text-[10px] ${pTextSub} flex items-center gap-3`}>
              <span>{`${t("Bull")} ${bullish} (${bullishPct}%)`}</span>
              <span>{`${t("Bear")} ${bearish} (${bearishPct}%)`}</span>
              <span>{`${t("Neutral")} ${neutral} (${neutralPct}%)`}</span>
            </div>
          </div>

          <div className="space-y-3">
            <div className="flex items-center justify-between mb-3">
              <h3 className={`${pTextSub} text-xs font-bold tracking-widest uppercase`}>{t("Recent Formations")}</h3>
              <span className={`text-[10px] font-bold px-2 py-0.5 rounded ${isDark ? 'bg-[#2A3150] text-blue-400' : 'bg-blue-50 text-blue-600'}`}>
                {intervalLabel}
              </span>
            </div>
            {patterns.map((pattern, idx) => (
              <div key={idx} className={`${pCardBg} border rounded-xl p-4 transition-colors ${isDark ? 'hover:border-blue-500/40' : 'hover:border-blue-300'}`}>
                <div className="flex justify-between items-center mb-2">
                  <div className={`${pTextMain} font-bold text-sm`}>{t(pattern.name)}</div>
                  <TrendBadge text={t(pattern.status)} isDark={isDark} />
                </div>
                <div className="flex justify-between items-center text-xs">
                  <div className="flex items-center gap-2">
                    <span className={pTextSub}>{t("Timeframe")}:</span>
                    <span className={`${isDark ? 'bg-[#2A3150] text-gray-300' : 'bg-gray-200 text-gray-700'} px-2 py-0.5 rounded font-mono font-bold tracking-wide`}>{pattern.timeframe}</span>
                  </div>
                  <div className={`font-mono text-[13px] ${isDark ? 'text-gray-300' : 'text-gray-700'} font-bold`}>{pattern.score}</div>
                </div>
                <div className="flex gap-1 h-1 mt-3">
                  <div className={`h-full flex-1 rounded-l ${pattern.status === 'Positive' ? (isDark ? 'bg-[#10B981]' : 'bg-emerald-500') : (isDark ? 'bg-[#EF4444]' : 'bg-red-500')}`} />
                  <div className={`h-full flex-1 ${pattern.status === 'Negative' ? (isDark ? 'bg-[#EF4444]' : 'bg-red-500') : (isDark ? 'bg-[#10B981]' : 'bg-emerald-500')}`} />
                  <div className={`h-full flex-[0.5] ${isDark ? 'bg-[#F59E0B]' : 'bg-amber-400'}`} />
                  <div className={`h-full flex-1 rounded-r ${isDark ? 'bg-[#2A3150]' : 'bg-gray-200'}`} />
                </div>
              </div>
            ))}
          </div>
        </>
      )}
    </DashboardCard>
  );
};

export default PatternsPanel;
