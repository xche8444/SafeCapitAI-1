import React from 'react';
import { motion } from 'framer-motion';
import {
    ComposedChart,
    Bar,
    XAxis,
    YAxis,
    CartesianGrid,
    Tooltip,
    Legend,
    ResponsiveContainer,
    ReferenceLine,
} from 'recharts';

const toDateKey = (value) => {
    if (!value) return null;

    if (typeof value === 'string' && /^\d{4}-\d{2}-\d{2}/.test(value)) {
        return value.slice(0, 10);
    }

    const d = new Date(value);
    if (Number.isNaN(d.getTime())) return null;

    return d.toISOString().slice(0, 10);
};

const CustomCandlestick = (props) => {
    const { x, y, width, height, payload } = props;
    const { open, price, high, low } = payload;
    const close = price;

    const range = Math.max(high - low, 0.000001);
    const ratio = height / range;

    const computeY = (val) => y + (high - val) * ratio;

    const yOpen = computeY(open);
    const yClose = computeY(close);

    const isGrowing = close >= open;
    const color = isGrowing ? '#22c55e' : '#ef4444';

    const barTop = Math.min(yOpen, yClose);
    const barBottom = Math.max(yOpen, yClose);
    const bodyHeight = Math.max(barBottom - barTop, 2);
    const halfWidth = width / 2;

    return (
        <g stroke={color} fill={color} strokeWidth="1.5">
            <line x1={x + halfWidth} y1={y} x2={x + halfWidth} y2={y + height} />
            <rect x={x + width * 0.15} y={barTop} width={width * 0.7} height={bodyHeight} />
        </g>
    );
};

const DashboardTradeChartSingle = ({
    tickerData = [],
    patternData = null,
    patterns = [],
    height = 500,
    showTitle = false,
    title = 'Price History & Trading Volume',
    formatPrice,
    formatVolume,
}) => {
    const defaultFormatPrice = (value) => `$${value.toFixed(2)}`;

    const defaultFormatVolume = (value) => {
        if (value >= 1e9) {
            return `${(value / 1e9).toFixed(2)}B`;
        } else if (value >= 1e6) {
            return `${(value / 1e6).toFixed(2)}M`;
        }
        return value.toLocaleString();
    };

    const priceFormatter = formatPrice || defaultFormatPrice;
    const volumeFormatter = formatVolume || defaultFormatVolume;

    const chartData = React.useMemo(() => {
        return tickerData.map(d => ({
            ...d,
            dateKey: d.dateKey || toDateKey(d.timestamp),
            candleBounds: [d.low, d.high],
        }));
    }, [tickerData]);

    const chartPointByDateKey = React.useMemo(() => {
        const map = new Map();

        chartData.forEach(item => {
            if (item.dateKey) {
                map.set(item.dateKey, item);
            }
        });

        return map;
    }, [chartData]);

    const patternMarkers = React.useMemo(() => {
        const rawPatterns =
            patterns && patterns.length > 0
                ? patterns
                : patternData?.topPatterns || [];

        return rawPatterns
            .map(pattern => {
                const dateKey = toDateKey(
                    pattern.dateKey ||
                    pattern.time ||
                    pattern.timestamp ||
                    pattern.date ||
                    pattern.detected_at ||
                    pattern.created_at
                );

                if (!dateKey || !chartPointByDateKey.has(dateKey)) {
                    return null;
                }

                return {
                    ...pattern,
                    dateKey,
                };
            })
            .filter(Boolean)
            .slice(0, 40);
    }, [patterns, patternData, chartPointByDateKey]);

    const getPatternColor = (signal) => {
        const text = String(signal || '').toLowerCase();

        if (text.includes('bull') || text.includes('positive')) return '#22c55e';
        if (text.includes('bear') || text.includes('negative')) return '#ef4444';

        return '#f59e0b';
    };

    const CustomTooltip = ({ active, payload, label }) => {
        if (active && payload && payload.length) {
            const displayLabel = payload[0]?.payload?.date || label;

            return (
                <div className="bg-card border border-border p-4 rounded-lg shadow-lg">
                    <p className="text-sm font-semibold text-foreground mb-2">{displayLabel}</p>
                    {payload.map((entry, index) => {
                        const isVolume = entry.name === 'Volume';
                        const displayValue = isVolume
                            ? volumeFormatter(entry.value)
                            : priceFormatter(entry.payload.price);

                        const displayColor = isVolume
                            ? entry.color
                            : entry.payload.price >= entry.payload.open
                                ? '#22c55e'
                                : '#ef4444';

                        return (
                            <p key={index} className="text-sm" style={{ color: displayColor }}>
                                {entry.name}: {displayValue}
                            </p>
                        );
                    })}
                </div>
            );
        }

        return null;
    };

    if (!tickerData || tickerData.length === 0) {
        return (
            <div className="bg-card border border-border rounded-xl p-6">
                <p className="text-center text-muted-foreground">No data available</p>
            </div>
        );
    }

    return (
        <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.2 }}
        >
            {showTitle && (
                <h2 className="text-lg font-bold text-foreground mb-4">{title}</h2>
            )}

            <ResponsiveContainer width="100%" height={height}>
                <ComposedChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />

                    <XAxis
                        xAxisId={0}
                        dataKey="dateKey"
                        stroke="hsl(var(--muted-foreground))"
                        style={{ fontSize: '12px' }}
                        tickFormatter={(value) => chartPointByDateKey.get(value)?.date || value}
                    />

                    <XAxis
                        xAxisId={1}
                        dataKey="dateKey"
                        hide
                    />

                    <YAxis
                        yAxisId="left"
                        domain={['auto', 'auto']}
                        stroke="hsl(var(--muted-foreground))"
                        style={{ fontSize: '12px' }}
                        tickFormatter={(value) => `$${value.toFixed(0)}`}
                    />

                    <YAxis
                        yAxisId="right"
                        orientation="right"
                        stroke="hsl(var(--muted-foreground))"
                        style={{ fontSize: '12px' }}
                        tickFormatter={volumeFormatter}
                    />

                    <Tooltip content={<CustomTooltip />} />
                    <Legend />

                    <Bar
                        xAxisId={0}
                        yAxisId="left"
                        dataKey="candleBounds"
                        name="Price"
                        shape={<CustomCandlestick />}
                    />

                    <Bar
                        xAxisId={1}
                        yAxisId="right"
                        dataKey="volume"
                        name="Volume"
                        fill="hsl(var(--primary))"
                        opacity={0.3}
                    />

                    {patternMarkers.map((pattern, index) => (
                        <ReferenceLine
                            key={`${pattern.dateKey}-${pattern.pattern || index}-${index}`}
                            xAxisId={0}
                            yAxisId="left"
                            x={pattern.dateKey}
                            stroke={getPatternColor(pattern.signal)}
                            strokeWidth={2}
                            strokeDasharray="5 5"
                            ifOverflow="extendDomain"
                        />
                    ))}
                </ComposedChart>
            </ResponsiveContainer>
        </motion.div>
    );
};

export default DashboardTradeChartSingle;
