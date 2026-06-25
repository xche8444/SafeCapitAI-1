interface TrendBadgeProps {
  text: string;
  value?: string;
  isDark?: boolean;
}

import { useTranslation } from 'react-i18next';

const TrendBadge = ({ text, value, isDark = true }: TrendBadgeProps) => {
  const { t } = useTranslation();
  //const lower = text.toLowerCase();
  const lower = (text || "").toLowerCase();
  const isPos = lower === 'positive' || lower === 'bullish' || lower === 'relevant';
  const isNeutral = lower === 'neutral';

  let colorClass = isDark
    ? "bg-[#25181D] text-[#EF4444] border-[#EF4444]/30"
    : "bg-red-50 text-red-600 border-red-200";
  let dotColor = "bg-red-500";

  if (isPos) {
    colorClass = isDark
      ? "bg-[#112423] text-[#10B981] border-[#10B981]/30"
      : "bg-emerald-50 text-emerald-600 border-emerald-200";
    dotColor = "bg-emerald-500";
  }
  if (isNeutral) {
    colorClass = isDark
      ? "bg-[#2A2016] text-[#F59E0B] border-[#F59E0B]/30"
      : "bg-amber-50 text-amber-600 border-amber-200";
    dotColor = "bg-amber-500";
  }

  return (
    <div className={`px-2 py-0.5 rounded border text-xs font-bold flex items-center justify-center gap-1.5 ${colorClass}`}>
      <span className={`w-1 h-1 rounded-full ${dotColor}`}></span>
      <span>{t(text)}</span>
      {value && <span className="ml-1 opacity-80">{value}</span>}
    </div>
  );
};

export default TrendBadge;
