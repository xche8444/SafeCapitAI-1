import React from 'react';
import { useTranslation } from 'react-i18next';

interface SentimentGaugeProps {
  labels?: [string, string, string];
  score: number; // 0 to 1
  isDark: boolean;
}

const SentimentGauge: React.FC<SentimentGaugeProps> = ({ score, isDark, labels }) => {
  const { t } = useTranslation();
  const percent = Math.max(0, Math.min(100, score * 100));
  
  return (
    <div className="w-full mt-5 relative z-10">
      {/* Track */}
      <div className={`relative w-full h-1.5 rounded-full overflow-hidden ${isDark ? 'bg-gray-800' : 'bg-gray-200'}`}>
        {/* Gradient Fill */}
        <div className="absolute top-0 left-0 h-full w-full bg-gradient-to-r from-red-500 via-amber-400 to-emerald-500 opacity-90" />
      </div>
      
      {/* Thumb / Indicator */}
      <div 
        className="absolute top-[-4px] w-3.5 h-3.5 rounded-full border-2 transition-all duration-1000 ease-out"
        style={{ 
          left: `calc(${percent}% - 7px)`,
          backgroundColor: '#fff',
          borderColor: isDark ? '#1e293b' : '#cbd5e1',
          boxShadow: '0 0 10px rgba(0,0,0,0.5)'
        }}
      />
      
      {/* Labels */}
      <div className="flex justify-between text-[10px] mt-2 font-bold uppercase tracking-widest" style={{ color: isDark ? '#64748b' : '#94a3b8' }}>
        <span>{labels ? labels[0] : t("NEGATIVE")}</span>
        <span>{labels ? labels[1] : t("NEUTRAL")}</span>
        <span>{labels ? labels[2] : t("POSITIVE")}</span>
      </div>
    </div>
  );
};

export default SentimentGauge;
