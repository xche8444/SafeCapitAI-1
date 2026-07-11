import DashboardCard from './DashboardCard';

export interface TrendRow {
    timeframe: string;
    trend: string;
    confidence: string;
    tone: 'positive' | 'negative' | 'neutral';
}

interface MultiTimeframeTrendPanelProps {
    isDark: boolean;
    overallTrend: string;
    overallConfidence: string;
    summary: string;
    rows: TrendRow[];
}

const toneClass = (tone: string, isDark: boolean) => {
    if (tone === 'positive') {
        return isDark
            ? 'border-emerald-400/30 bg-emerald-400/10 text-emerald-300'
            : 'border-emerald-300 bg-emerald-50 text-emerald-700';
    }

    if (tone === 'negative') {
        return isDark
            ? 'border-red-400/30 bg-red-400/10 text-red-300'
            : 'border-red-300 bg-red-50 text-red-700';
    }

    return isDark
        ? 'border-amber-400/30 bg-amber-400/10 text-amber-300'
        : 'border-amber-300 bg-amber-50 text-amber-700';
};

const confidenceClass = (confidence: string, isDark: boolean) => {
    if (confidence === 'High') {
        return isDark ? 'text-emerald-300' : 'text-emerald-700';
    }

    if (confidence === 'Medium') {
        return isDark ? 'text-amber-300' : 'text-amber-700';
    }

    return isDark ? 'text-gray-400' : 'text-gray-500';
};

const MultiTimeframeTrendPanel = ({
    isDark,
    overallTrend,
    overallConfidence,
    summary,
    rows,
}: MultiTimeframeTrendPanelProps) => {
    const displayRows =
        rows && rows.length > 0
            ? rows
            : [
                {
                    timeframe: '1W',
                    trend: 'Updating',
                    confidence: 'Pending',
                    tone: 'neutral' as const,
                },
                {
                    timeframe: '1D',
                    trend: 'Updating',
                    confidence: 'Pending',
                    tone: 'neutral' as const,
                },
                {
                    timeframe: '1H',
                    trend: 'Updating',
                    confidence: 'Pending',
                    tone: 'neutral' as const,
                },
                {
                    timeframe: '30m',
                    trend: 'Updating',
                    confidence: 'Pending',
                    tone: 'neutral' as const,
                },
            ];

    return (
        <DashboardCard title="Multi-Timeframe Trend" isDark={isDark} className="h-[340px] shrink-0">
            <div
                className={`rounded-xl border p-4 mb-4 ${isDark
                        ? 'border-[#2A3150] bg-gradient-to-r from-[#151B31] to-[#101624]'
                        : 'border-gray-200 bg-gradient-to-r from-gray-50 to-white'
                    }`}
            >
                <div className={`text-[10px] font-bold tracking-[0.18em] uppercase ${isDark ? 'text-gray-400' : 'text-gray-500'}`}>
                    Overall Direction
                </div>

                <div className="mt-2 flex items-end justify-between gap-3">
                    <div>
                        <div className={`text-2xl font-black ${isDark ? 'text-white' : 'text-gray-900'}`}>
                            {overallTrend}
                        </div>
                        <div className={`mt-1 text-xs ${isDark ? 'text-gray-400' : 'text-gray-500'}`}>
                            {summary}
                        </div>
                    </div>

                    <div className={`rounded-lg border px-3 py-1 text-xs font-bold ${toneClass('negative', isDark)}`}>
                        {overallConfidence} confidence
                    </div>
                </div>
            </div>

            <div className="space-y-2">
                {displayRows.map((row) => (
                    <div
                        key={row.timeframe}
                        className={`grid grid-cols-[44px_1fr_auto] items-center gap-3 rounded-xl border px-3 py-2.5 ${isDark
                                ? 'border-[#2A3150]/70 bg-[#141A2D]/70'
                                : 'border-gray-200 bg-white'
                            }`}
                    >
                        <div className={`font-mono text-xs font-black ${isDark ? 'text-gray-200' : 'text-gray-800'}`}>
                            {row.timeframe}
                        </div>

                        <div className={`w-fit rounded-lg border px-2.5 py-1 text-xs font-bold ${toneClass(row.tone, isDark)}`}>
                            {row.trend}
                        </div>

                        <div className={`text-xs font-bold ${confidenceClass(row.confidence, isDark)}`}>
                            {row.confidence}
                        </div>
                    </div>
                ))}
            </div>
        </DashboardCard>
    );
};

export default MultiTimeframeTrendPanel;