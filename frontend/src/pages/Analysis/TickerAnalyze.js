import React, { useState, useEffect, useMemo, useCallback } from 'react';
import { useSearchParams, useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import { ArrowLeft, TrendingUp, Calendar, DollarSign } from 'lucide-react';
import {
    LineChart,
    Line,
    AreaChart,
    Area,
    BarChart,
    Bar,
    XAxis,
    YAxis,
    CartesianGrid,
    Tooltip,
    Legend,
    ResponsiveContainer,
    ComposedChart,
} from 'recharts';
import { apiService } from '../../services/api';
import SymbolsSelector from '../../components/SymbolsSelector';
import NewsSection from '../../components/NewsSection';
import SentimentAnalysisNoCoin from '../../components/SentimentAnalysisNoCoin';
import Correlation from '../../components/ResearchHub/Correlation';
import DashboardTradeChartSingle from '../../components/DashboardTradeChartSingle';

const MotionDiv = motion.div;

const FALLBACK_BASE_PRICE_BY_SYMBOL = {
    BTCUSD: 105000,
    ETHUSD: 3600,
    NVDA: 900,
    AAPL: 210,
    MSFT: 460,
    AMZN: 190,
    TSLA: 260,
    META: 620,
};

const fallbackPointCountByRange = {
    '1M': 30,
    '3M': 90,
    '6M': 180,
    '1Y': 365,
};

const buildFallbackTickerSeries = (symbol, range) => {
    const cleanSymbol = String(symbol || 'ASSET').replace(/^[XC]:/, '').toUpperCase();
    const points = fallbackPointCountByRange[range] || 30;
    const basePrice = FALLBACK_BASE_PRICE_BY_SYMBOL[cleanSymbol] || 100;
    const seed = cleanSymbol.split('').reduce((sum, char) => sum + char.charCodeAt(0), 0);
    const now = new Date();

    return Array.from({ length: points }, (_, index) => {
        const remaining = points - index - 1;
        const date = new Date(now);
        date.setDate(now.getDate() - remaining);
        const wave = Math.sin((index + seed) / 5) * 0.018;
        const drift = (index - points / 2) * 0.0008;
        const close = basePrice * (1 + wave + drift);
        const open = close * (1 - Math.sin((index + seed) / 7) * 0.006);
        const high = Math.max(open, close) * 1.012;
        const low = Math.min(open, close) * 0.988;

        return {
            date: date.toLocaleDateString('en-US', { month: 'short', day: 'numeric' }),
            timestamp: date.getTime(),
            price: Number(close.toFixed(2)),
            open: Number(open.toFixed(2)),
            high: Number(high.toFixed(2)),
            low: Number(low.toFixed(2)),
            volume: Math.round(1_000_000 + ((seed + index * 7919) % 9_000_000)),
        };
    });
};

const TickerAnalyze = () => {
    const [searchParams] = useSearchParams();
    const navigate = useNavigate();
    const symbol = searchParams.get('symbol');
    const name = searchParams.get('name');
    const market = searchParams.get('market') || 'stocks'; // Default to stocks if not specified

    const [tickerData, setTickerData] = useState([]);
    const [multiTickerData, setMultiTickerData] = useState({}); // For multiple tickers comparison
    const [selectedSymbols, setSelectedSymbols] = useState([]);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState(null);
    const [dateRange, setDateRange] = useState('1M'); // 1M, 3M, 6M, 1Y
    const [viewMode, setViewMode] = useState('single'); // 'single' or 'multi'
    const [patternData, setPatternData] = useState(null);
    const [patternLoading, setPatternLoading] = useState(false);
    const [usingFallbackData, setUsingFallbackData] = useState(false);
    const [fallbackReason, setFallbackReason] = useState(null);

    const getDateRange = useCallback(() => {
        const endDate = new Date();
        const startDate = new Date();

        switch (dateRange) {
            case '1M':
                startDate.setMonth(endDate.getMonth() - 1);
                break;
            case '3M':
                startDate.setMonth(endDate.getMonth() - 3);
                break;
            case '6M':
                startDate.setMonth(endDate.getMonth() - 6);
                break;
            case '1Y':
                startDate.setFullYear(endDate.getFullYear() - 1);
                break;
            default:
                startDate.setMonth(endDate.getMonth() - 1);
        }

        return {
            start: startDate.toISOString().split('T')[0],
            end: endDate.toISOString().split('T')[0],
        };
    }, [dateRange]);

    const toDateKey = useCallback((value) => {
        if (!value) return null;

        if (typeof value === 'string' && /^\d{4}-\d{2}-\d{2}/.test(value)) {
            return value.slice(0, 10);
        }

        const d = new Date(value);
        if (Number.isNaN(d.getTime())) return null;

        return d.toISOString().slice(0, 10);
    }, []);

    // Helper function to transform API data to chart format
    const transformToChartData = useCallback((item, includeOHLV = true) => {
        const dateKey = toDateKey(item.timestamp);

        const baseData = {
            date: new Date(item.timestamp).toLocaleDateString('en-US', { month: 'short', day: 'numeric' }),
            dateKey,
            timestamp: item.timestamp,
            price: item.close,
        };

        if (includeOHLV) {
            return {
                ...baseData,
                open: item.open,
                high: item.high,
                low: item.low,
                volume: item.volume
            };
        }

        return baseData;
    }, [toDateKey]);

    const fetchTickerData = useCallback(async () => {
        if (!symbol) return;

        try {
            setLoading(true);
            setError(null);
            setUsingFallbackData(false);
            setFallbackReason(null);
            const { start, end } = getDateRange();

            const response = await apiService.makeRequest(
                `/historical/ticker?ticker=${symbol}&start_date=${start}&end_date=${end}&market=${market}`,
                { method: 'GET' },
                '/api'
            );

            if (!response.success) {
                throw new Error(response.error || 'Failed to fetch data');
            }

            setTickerData(response.data.map(item => transformToChartData(item)));
            setUsingFallbackData(false);
            setFallbackReason(null);
        } catch (err) {
            console.error('Error fetching ticker data:', err);
            setTickerData(buildFallbackTickerSeries(symbol, dateRange));
            setPatternData(null);
            setUsingFallbackData(true);
            setFallbackReason(err.message || 'Failed to fetch ticker data');
            setError(null);
        } finally {
            setLoading(false);
        }
    }, [symbol, market, dateRange, getDateRange, transformToChartData]);

    const fetchMultipleTickers = useCallback(async (symbols) => {
        if (!symbols || symbols.length === 0) return;

        try {
            setLoading(true);
            setError(null);
            setUsingFallbackData(false);
            setFallbackReason(null);
            const { start, end } = getDateRange();

            // Fetch data for all selected symbols in parallel
            const responses = await Promise.all(
                symbols.map(sym =>
                    apiService.makeRequest(
                        `/historical/ticker?ticker=${sym}&start_date=${start}&end_date=${end}&market=${market}`,
                        { method: 'GET' },
                        '/api'
                    ).catch(err => {
                        console.error(`Error fetching ${sym}:`, err);
                        return null;
                    })
                )
            );

            // Transform responses to combined data
            const combinedData = {};
            const failedSymbols = [];
            responses.forEach((response, index) => {
                const currentSymbol = symbols[index];
                if (response?.success && response.data?.length > 0) {
                    combinedData[currentSymbol] = response.data.map(item => transformToChartData(item, false));
                } else {
                    failedSymbols.push(currentSymbol);
                    combinedData[currentSymbol] = buildFallbackTickerSeries(currentSymbol, dateRange).map(item => ({
                        date: item.date,
                        timestamp: item.timestamp,
                        price: item.price,
                    }));
                }
            });

            setMultiTickerData(combinedData);
            setUsingFallbackData(failedSymbols.length > 0);
            setFallbackReason(
                failedSymbols.length > 0
                    ? `Live data unavailable for ${failedSymbols.join(', ')}`
                    : null
            );
        } catch (err) {
            console.error('Error fetching multiple tickers:', err);
            setMultiTickerData(
                Object.fromEntries(
                    symbols.map(sym => [
                        sym,
                        buildFallbackTickerSeries(sym, dateRange).map(item => ({
                            date: item.date,
                            timestamp: item.timestamp,
                            price: item.price,
                        })),
                    ])
                )
            );
            setUsingFallbackData(true);
            setFallbackReason(err.message || 'Failed to fetch ticker data');
            setError(null);
        } finally {
            setLoading(false);
        }
    }, [market, dateRange, getDateRange, transformToChartData]);

    useEffect(() => {
        if (viewMode === 'multi' && selectedSymbols.length > 0) {
            fetchMultipleTickers(selectedSymbols);
        }
    }, [market, dateRange, viewMode, selectedSymbols, fetchMultipleTickers]);

    const fetchPatternSummary = useCallback(async (sym) => {
        if (!sym) return;
        setPatternLoading(true);
        try {
            const res = await fetch(
                `/api/chart-pattern/summary?symbol=${encodeURIComponent(sym)}&interval=1d&limit=2000`
            );
            if (!res.ok) throw new Error(`Pattern fetch failed for ${sym}`);

            const json = await res.json();

            if (!json?.topPatterns || json.topPatterns.length === 0) {
                setPatternData(null);
                return;
            }
            setPatternData(json);
        } catch (e) {
            console.error('Pattern fetch error:', e);
            setPatternData(null);
        } finally {
            setPatternLoading(false);
        }
    }, []);

    useEffect(() => {
        if (symbol && viewMode === 'single') {
            fetchTickerData();
            fetchPatternSummary(symbol);
        }
    }, [symbol, market, dateRange, viewMode, fetchTickerData, fetchPatternSummary]);


    const formatPrice = useCallback((value) => {
        return `$${value.toFixed(2)}`;
    }, []);

    const formatVolume = useCallback((value) => {
        if (value >= 1e9) {
            return `${(value / 1e9).toFixed(2)}B`;
        } else if (value >= 1e6) {
            return `${(value / 1e6).toFixed(2)}M`;
        }
        return value.toLocaleString();
    }, []);

    const handleMultiSelectApply = useCallback((symbols) => {
        setSelectedSymbols(symbols);
        setViewMode('multi');
        fetchMultipleTickers(symbols);
    }, [fetchMultipleTickers]);

    const handleSingleSelect = useCallback((newSymbol, item) => {
        setViewMode('single');
        setSelectedSymbols([]);
        navigate(`/analysis/ticker?symbol=${newSymbol}&name=${encodeURIComponent(item.name || newSymbol)}&market=${market}`);
    }, [navigate, market]);

    const handleToggleMode = useCallback(() => {
        if (viewMode === 'single') {
            setViewMode('multi');
            setSelectedSymbols(symbol ? [symbol] : []);
        } else {
            setViewMode('single');
            setSelectedSymbols([]);
        }
    }, [viewMode, symbol]);

    // Prepare data for multi-ticker comparison chart
    const multiTickerChartData = useMemo(() => {
        if (Object.keys(multiTickerData).length === 0) return [];

        // Get all unique dates
        const allDates = new Set();
        Object.values(multiTickerData).forEach(data => {
            data.forEach(item => allDates.add(item.date));
        });

        // Sort dates by timestamp
        const sortedDates = Array.from(allDates).sort((a, b) => {
            return new Date(a) - new Date(b);
        });

        // Combine data for each date
        return sortedDates.map(date => {
            const dataPoint = { date };
            Object.keys(multiTickerData).forEach(symbol => {
                const item = multiTickerData[symbol].find(d => d.date === date);
                if (item) {
                    dataPoint[symbol] = item.price;
                }
            });
            return dataPoint;
        });
    }, [multiTickerData]);

    const calculateStats = useMemo(() => {
        if (tickerData.length === 0) return null;

        const prices = tickerData.map((d) => d.price);
        const currentPrice = prices[prices.length - 1];
        const startPrice = prices[0];
        const change = currentPrice - startPrice;
        const changePercent = ((change / startPrice) * 100).toFixed(2);
        const high = Math.max(...prices);
        const low = Math.min(...prices);

        return { currentPrice, change, changePercent, high, low };
    }, [tickerData]);

    // Calculate stats for multiple tickers
    const calculateMultiStats = useMemo(() => {
        if (Object.keys(multiTickerData).length === 0) return {};

        const stats = {};
        Object.keys(multiTickerData).forEach(symbol => {
            const data = multiTickerData[symbol];
            if (data.length === 0) return;

            const prices = data.map(d => d.price);
            const currentPrice = prices[prices.length - 1];
            const startPrice = prices[0];
            const change = currentPrice - startPrice;
            const changePercent = ((change / startPrice) * 100).toFixed(2);
            const high = Math.max(...prices);
            const low = Math.min(...prices);

            stats[symbol] = {
                currentPrice,
                change,
                changePercent,
                high,
                low,
            };
        });

        return stats;
    }, [multiTickerData]);

    // Helper function to get market-specific labels
    const getMarketLabel = useCallback((plural = false) => {
        const labels = {
            crypto: plural ? 'Cryptos' : 'crypto',
            forex: plural ? 'Pairs' : 'pair',
            stocks: plural ? 'Stocks' : 'stock'
        };
        return labels[market] || labels.stocks;
    }, [market]);

    const CHART_COLORS = useMemo(() => [
        'hsl(var(--primary))',
        '#10b981',
        '#f59e0b',
        '#ef4444',
        '#8b5cf6',
        '#ec4899',
        '#06b6d4',
        '#84cc16',
    ], []);

    // Custom Tooltip for multi-mode chart
    const CustomTooltip = ({ active, payload, label }) => {
        if (active && payload && payload.length) {
            return (
                <div className="bg-card border border-border p-4 rounded-lg shadow-lg">
                    <p className="text-sm font-semibold text-foreground mb-2">{label}</p>
                    {payload.map((entry, index) => (
                        <p key={index} className="text-sm" style={{ color: entry.color }}>
                            {entry.name}: {entry.name === 'Volume' ? formatVolume(entry.value) : formatPrice(entry.value)}
                        </p>
                    ))}
                </div>
            );
        }
        return null;
    };

    const visibleDateKeys = useMemo(() => {
        return new Set(
            tickerData
                .map(item => item.dateKey || toDateKey(item.timestamp))
                .filter(Boolean)
        );
    }, [tickerData, toDateKey]);

    const visibleTopPatterns = useMemo(() => {
        const { start, end } = getDateRange();
        const startTime = new Date(start + 'T00:00:00').getTime();
        const endTime = new Date(end + 'T23:59:59').getTime();

        return (patternData?.topPatterns || [])
            .map(pattern => {
                const rawDate =
                    pattern.dateKey ||
                    pattern.time ||
                    pattern.timestamp ||
                    pattern.date ||
                    pattern.detected_at ||
                    pattern.created_at;

                const dateKey = toDateKey(rawDate);
                const patternTime = dateKey ? new Date(dateKey + 'T12:00:00').getTime() : NaN;

                return {
                    ...pattern,
                    dateKey,
                    patternTime,
                };
            })
            .filter(pattern => (
                pattern.dateKey &&
                !Number.isNaN(pattern.patternTime) &&
                pattern.patternTime >= startTime &&
                pattern.patternTime <= endTime
            ));
    }, [patternData, getDateRange, toDateKey]);

    const visiblePatternData = useMemo(() => {
        if (!patternData) return null;

        return {
            ...patternData,
            topPatterns: visibleTopPatterns
        };
    }, [patternData, visibleTopPatterns]);

    useEffect(() => {
        console.log('tickerData date range:', tickerData[0]?.dateKey, tickerData[tickerData.length - 1]?.dateKey);
        console.log('all topPatterns:', patternData?.topPatterns?.length || 0);
        console.log('visibleTopPatterns:', visibleTopPatterns.length, visibleTopPatterns.slice(0, 5));
    }, [tickerData, patternData, visibleTopPatterns]);

    const stats = calculateStats;
    const normalizedSelectedSymbols = useMemo(
        () => selectedSymbols.map(sym => sym.replace(/^[XC]:/, '')),
        [selectedSymbols]
    );
    const analysisDateRange = useMemo(() => getDateRange(), [getDateRange]);
    const singleCorrelationStockData = useMemo(() => ({
        [symbol]: tickerData.map(d => ({
            t: d.timestamp,
            o: d.open,
            h: d.high,
            l: d.low,
            c: d.price,
            v: d.volume
        }))
    }), [symbol, tickerData]);
    const multiCorrelationStockData = useMemo(() => Object.fromEntries(
        Object.entries(multiTickerData).map(([sym, data]) => [
            sym,
            data.map(d => ({
                t: d.timestamp,
                c: d.price,
                o: d.price,
                h: d.price,
                l: d.price,
                v: 0
            }))
        ])
    ), [multiTickerData]);

    if (!symbol) {
        return (
            <div className="container mx-auto px-4 py-8">
                <div className="text-center">
                    <h2 className="text-2xl font-bold text-foreground mb-4">No Stock Selected</h2>
                    <button
                        onClick={() => navigate('/')}
                        className="px-6 py-3 bg-primary text-primary-foreground rounded-lg hover:bg-primary/90 transition-colors"
                    >
                        Go to Home
                    </button>
                </div>
            </div>
        );
    }

    return (
        <div className="container mx-auto px-4 py-8 max-w-7xl">
            {/* Header */}
            <MotionDiv
                initial={{ opacity: 0, y: -20 }}
                animate={{ opacity: 1, y: 0 }}
                className="mb-8"
            >
                <button
                    onClick={() => navigate(-1)}
                    className="flex items-center gap-2 text-muted-foreground hover:text-foreground transition-colors mb-4"
                >
                    <ArrowLeft className="h-5 w-5" />
                    <span>Back</span>
                </button>

                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
                    <div className="w-full flex flex-col sm:flex-row justify-between items-center gap-4">
                        <div className='flex gap-x-4 items-center'>
                            <h1 className="text-xl font-bold text-foreground">
                                {viewMode === 'multi'
                                    ? `Comparing ${selectedSymbols.length} ${getMarketLabel(true)}`
                                    : name || symbol}
                            </h1>
                            <p className="text-base text-muted-foreground">
                                {viewMode === 'multi' ? selectedSymbols.join(', ') : symbol}
                            </p>
                        </div>
                        <div className='flex gap-x-2'>{/* Symbol Selector */}
                            <div className="w-64">
                                <SymbolsSelector
                                    marketType={market}
                                    value={viewMode === 'single' ? symbol : selectedSymbols}
                                    multiSelect={viewMode === 'multi'}
                                    onValueChange={handleSingleSelect}
                                    onApply={handleMultiSelectApply}
                                    placeholder={viewMode === 'multi' ? `Select ${market}...` : `Switch ${getMarketLabel()}...`}
                                />
                            </div>

                            {/* Toggle View Mode Button */}
                            <button
                                onClick={handleToggleMode}
                                className="text-xs px-2 py-1 bg-secondary text-secondary-foreground rounded-lg hover:bg-secondary/80 transition-colors font-medium"
                            >
                                {viewMode === 'single' ? 'Compare Mode' : 'Single Mode'}
                            </button>
                        </div>

                    </div>
                </div>
            </MotionDiv>
            {/* Information & Risk Warning Notes (Task 1-d) */}
            <div className="mb-8 rounded-xl border border-amber-500/30 bg-amber-500/10 p-4">
                <div className="flex items-center gap-2 mb-2">
                    <svg className="h-4 w-4 text-amber-400 flex-shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
                        <path strokeLinecap="round" strokeLinejoin="round" d="M12 9v3.75m-9.303 3.376c-.866 1.5.217 3.374 1.948 3.374h14.71c1.73 0 2.813-1.874 1.948-3.374L13.949 3.378c-.866-1.5-3.032-1.5-3.898 0L2.697 16.126zM12 15.75h.007v.008H12v-.008z" />
                    </svg>
                    <h3 className="text-sm font-semibold text-amber-200">Information &amp; Risk Warning</h3>
                </div>
                <ul className="list-disc pl-5 space-y-1 text-xs text-amber-100/80">
                    <li>Avoid opening more than 2–3 trades per week.</li>
                    <li>Opening trades too frequently may increase loss risk.</li>
                    <li>Always check Weekly, Daily, and Hourly timeframes together.</li>
                    <li>Technical analysis is probability-based, not a guaranteed prediction.</li>
                </ul>
            </div>
            {/* Loading State */}
            {loading && (
                <div className="flex flex-col items-center justify-center min-h-[400px] space-y-4">
                    <div className="h-12 w-12 border-4 border-primary border-t-transparent rounded-full animate-spin"></div>
                    <p className="text-muted-foreground">Loading {market} data...</p>
                </div>
            )}

            {/* Error State */}
            {error && !loading && (
                <div className="text-center py-12">
                    <p className="text-red-500 mb-4">Error: {error}</p>
                    <button
                        onClick={fetchTickerData}
                        className="px-6 py-3 bg-primary text-primary-foreground rounded-lg hover:bg-primary/90 transition-colors"
                    >
                        Retry
                    </button>
                </div>
            )}

            {usingFallbackData && !loading && (
                <div className="mb-8 rounded-xl border border-cyan-400/30 bg-cyan-400/10 p-4">
                    <div className="flex items-start gap-3">
                        <svg className="mt-0.5 h-4 w-4 flex-shrink-0 text-cyan-200" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
                            <path strokeLinecap="round" strokeLinejoin="round" d="M11.25 11.25l.041-.02a.75.75 0 011.063.852l-.708 2.836a.75.75 0 001.063.853l.041-.021M21 12a9 9 0 11-18 0 9 9 0 0118 0zm-9-3.75h.008v.008H12V8.25z" />
                        </svg>
                        <div>
                            <h3 className="text-sm font-semibold text-cyan-100">Live historical data unavailable</h3>
                            <p className="mt-1 text-xs leading-5 text-cyan-50/75">
                                The technical analysis API returned an error, so this page is showing demo fallback data to keep the workflow available. This fallback is not live market data and is not investment advice.
                            </p>
                            {fallbackReason && (
                                <p className="mt-2 text-[11px] text-cyan-50/45">API error: {fallbackReason}</p>
                            )}
                        </div>
                    </div>
                </div>
            )}

            {/* Stats Cards - Single Mode */}
            {!loading && !error && viewMode === 'single' && stats && (
                <MotionDiv
                    initial={{ opacity: 0, y: 20 }}
                    animate={{ opacity: 1, y: 0 }}
                    className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-8"
                >
                    <div className="bg-card border border-border rounded-xl px-4 py-3">
                        <div className="flex items-center gap-3 mb-2">
                            <DollarSign className="h-4 w-4 text-primary" />
                            <span className="text-sm text-muted-foreground">Current Price</span>
                        </div>
                        <p className="text-base font-bold text-foreground">
                            {formatPrice(stats.currentPrice)}
                        </p>
                    </div>

                    <div className="bg-card border border-border rounded-xl px-4 py-3">
                        <div className="flex items-center gap-3 mb-2">
                            <TrendingUp className="h-4 w-4 text-primary" />
                            <span className="text-sm text-muted-foreground">Change</span>
                        </div>
                        <p className={`text-base font-bold ${stats.change >= 0 ? 'text-green-500' : 'text-red-500'}`}>
                            {stats.change >= 0 ? '+' : ''}
                            {formatPrice(stats.change)} ({stats.changePercent}%)
                        </p>
                    </div>

                    <div className="bg-card border border-border rounded-xl px-4 py-3">
                        <div className="flex items-center gap-3 mb-2">
                            <Calendar className="h-4 w-4 text-primary" />
                            <span className="text-sm text-muted-foreground">Period High</span>
                        </div>
                        <p className="text-base font-bold text-foreground">
                            {formatPrice(stats.high)}
                        </p>
                    </div>

                    <div className="bg-card border border-border rounded-xl px-4 py-3">
                        <div className="flex items-center gap-3 mb-2">
                            <Calendar className="h-4 w-4 text-primary" />
                            <span className="text-sm text-muted-foreground">Period Low</span>
                        </div>
                        <p className="text-base font-bold text-foreground">
                            {formatPrice(stats.low)}
                        </p>
                    </div>
                </MotionDiv>
            )}

            {/* Stats Cards - Multi Mode */}
            {!loading && !error && viewMode === 'multi' && Object.keys(calculateMultiStats).length > 0 && (
                <MotionDiv
                    initial={{ opacity: 0, y: 20 }}
                    animate={{ opacity: 1, y: 0 }}
                    className="mb-8"
                >
                    <div className="grid grid-cols-1 gap-4">
                        {selectedSymbols.map((sym, index) => {
                            const stat = calculateMultiStats[sym];
                            if (!stat) return null;

                            return (
                                <div
                                    key={sym}
                                    className="bg-card border rounded-xl px-6 py-4"
                                    style={{ borderColor: CHART_COLORS[index % CHART_COLORS.length] }}
                                >
                                    <div className="flex flex-col md:flex-row md:items-center md:justify-between w-full gap-4">
                                        {/* Stock Symbol - Left Side (50% on desktop) */}
                                        <div className="flex items-center gap-2 md:w-1/2">
                                            <div
                                                className="w-3 h-3 rounded-full flex-shrink-0"
                                                style={{ backgroundColor: CHART_COLORS[index % CHART_COLORS.length] }}
                                            />
                                            <h3 className="text-base font-bold text-foreground">{sym}</h3>
                                        </div>

                                        {/* Stats Grid - Right Side (50% on desktop) */}
                                        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 md:w-1/2">
                                            <div>
                                                <div className="flex items-center gap-1 mb-1">
                                                    <DollarSign className="h-3 w-3 text-muted-foreground" />
                                                    <span className="text-xs text-muted-foreground">Current</span>
                                                </div>
                                                <p className="text-sm font-bold text-foreground">
                                                    {formatPrice(stat.currentPrice)}
                                                </p>
                                            </div>

                                            <div>
                                                <div className="flex items-center gap-1 mb-1">
                                                    <TrendingUp className="h-3 w-3 text-muted-foreground" />
                                                    <span className="text-xs text-muted-foreground">Change</span>
                                                </div>
                                                <p className={`text-sm font-bold ${stat.change >= 0 ? 'text-green-500' : 'text-red-500'}`}>
                                                    {stat.change >= 0 ? '+' : ''}
                                                    {formatPrice(stat.change)} ({stat.changePercent}%)
                                                </p>
                                            </div>

                                            <div>
                                                <div className="flex items-center gap-1 mb-1">
                                                    <Calendar className="h-3 w-3 text-muted-foreground" />
                                                    <span className="text-xs text-muted-foreground">High</span>
                                                </div>
                                                <p className="text-sm font-bold text-foreground">
                                                    {formatPrice(stat.high)}
                                                </p>
                                            </div>

                                            <div>
                                                <div className="flex items-center gap-1 mb-1">
                                                    <Calendar className="h-3 w-3 text-muted-foreground" />
                                                    <span className="text-xs text-muted-foreground">Low</span>
                                                </div>
                                                <p className="text-sm font-bold text-foreground">
                                                    {formatPrice(stat.low)}
                                                </p>
                                            </div>
                                        </div>
                                    </div>
                                </div>
                            );
                        })}
                    </div>
                </MotionDiv>
            )}
            <div className='inline-flex justify-between w-full items-center mb-6'>
                <h2 className="text-lg font-bold text-foreground">Price History & Trading Volume</h2>
                {/* Date Range Selector */}
                <div className="flex gap-2">
                    {['1M', '3M', '6M', '1Y'].map((range) => (
                        <button
                            key={range}
                            onClick={() => setDateRange(range)}
                            className={`p-2 text-xs rounded-lg font-medium transition-colors ${dateRange === range
                                ? 'bg-primary text-primary-foreground'
                                : 'bg-secondary text-secondary-foreground hover:bg-secondary/80'
                                }`}
                        >
                            {range}
                        </button>
                    ))}
                </div>
            </div>
            {/* Price Chart - Single Mode: Price + Volume Combined */}
            {!loading && !error && viewMode === 'single' && tickerData.length > 0 && (
                <div className="mb-8 flex flex-col xl:flex-row items-stretch gap-6">
                    {/* Left: candlestick chart */}
                    <div className="w-full xl:w-3/4">
                        <DashboardTradeChartSingle
                            tickerData={tickerData}
                            patternData={visiblePatternData}
                            patterns={visibleTopPatterns}
                            height={500}
                            formatPrice={formatPrice}
                            formatVolume={formatVolume}
                        />
                    </div>

                    {/* Right: chart pattern summary */}
                    <div className="w-full xl:w-1/4">
                        <div className="h-full rounded-xl border border-white/10 bg-white/5 p-5 xl:max-h-[500px] xl:overflow-y-auto">
                            <div className="flex items-center justify-between mb-4">
                                <h2 className="text-base font-semibold text-white">Patterns</h2>
                                <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-white/10 text-blue-300">
                                    1D
                                </span>
                            </div>

                            {patternLoading && (
                                <div className="text-gray-400 text-sm text-center py-8">
                                    Loading patterns...
                                </div>
                            )}

                            {!patternLoading && visibleTopPatterns.length === 0 && (
                                <div className="text-gray-500 text-sm text-center py-8">
                                    No patterns in this selected time range.
                                </div>
                            )}

                            {!patternLoading && visibleTopPatterns.length > 0 && (() => {
                                const patterns = visibleTopPatterns.slice(0, 8);
                                const total = visibleTopPatterns.length;
                                const tally = patterns.reduce(
                                    (acc, p) => {
                                        const s = String(p.signal || '').toLowerCase();
                                        if (s.includes('bull') || s.includes('positive')) acc.bullish += 1;
                                        else if (s.includes('bear') || s.includes('negative')) acc.bearish += 1;
                                        else acc.neutral += 1;
                                        return acc;
                                    },
                                    { bullish: 0, bearish: 0, neutral: 0 }
                                );

                                const denom = Math.max(1, total);
                                const overall = patternData.overallSignal;
                                const score = patternData.score;

                                const signalClass = (value) => {
                                    const text = String(value || '').toLowerCase();
                                    if (text.includes('bull') || text.includes('positive')) return 'text-green-400';
                                    if (text.includes('bear') || text.includes('negative')) return 'text-red-400';
                                    if (text.includes('risk')) return 'text-yellow-400';
                                    return 'text-gray-300';
                                };

                                return (
                                    <>
                                        <div className="rounded-xl border border-white/10 bg-white/5 p-4 mb-5">
                                            <div className="text-[11px] font-bold tracking-widest text-gray-400 mb-1">
                                                TOTAL PATTERNS
                                            </div>
                                            <div className="flex justify-between items-end">
                                                <div className="text-3xl font-black text-white">9999</div>
                                                <div className="text-xs text-gray-400">
                                                    <span className={`capitalize font-medium ${signalClass(overall)}`}>
                                                        {overall ?? '—'}
                                                    </span>
                                                    {score !== null && score !== undefined && (
                                                        <span className="text-gray-500"> · {score}</span>
                                                    )}
                                                </div>
                                            </div>

                                            <div className="flex gap-1 h-1.5 mt-3">
                                                <div
                                                    className="h-full rounded-l bg-emerald-500"
                                                    style={{ width: `${(tally.bullish / denom) * 100}%` }}
                                                />
                                                <div
                                                    className="h-full bg-red-500"
                                                    style={{ width: `${(tally.bearish / denom) * 100}%` }}
                                                />
                                                <div
                                                    className="h-full rounded-r bg-amber-400"
                                                    style={{ width: `${(tally.neutral / denom) * 100}%` }}
                                                />
                                            </div>

                                            <div className="mt-2 text-[10px] text-gray-400 flex items-center gap-3">
                                                <span>Bull {tally.bullish}</span>
                                                <span>Bear {tally.bearish}</span>
                                                <span>Neutral {tally.neutral}</span>
                                            </div>
                                        </div>

                                        <h3 className="text-[11px] font-bold tracking-widest uppercase text-gray-400 mb-3">
                                            Top Patterns
                                        </h3>

                                        <div className="space-y-3">
                                            {patterns.map((p, i) => (
                                                <div
                                                    key={i}
                                                    className="rounded-xl border border-white/10 bg-white/5 p-3 transition-colors hover:border-blue-500/40"
                                                >
                                                    <div className="flex justify-between items-center mb-1 gap-2">
                                                        <div className="text-white font-medium text-sm">{p.pattern}</div>
                                                        <span className={`text-xs font-medium capitalize whitespace-nowrap ${signalClass(p.signal)}`}>
                                                            {p.signal}
                                                        </span>
                                                    </div>
                                                    <div className="text-xs text-gray-400 capitalize">{p.family}</div>
                                                </div>
                                            ))}
                                        </div>
                                    </>
                                );
                            })()}
                        </div>
                    </div>
                </div>
            )}

            {/* Price Chart - Multi Mode: Multiple Tickers Comparison */}
            {!loading && !error && viewMode === 'multi' && Object.keys(multiTickerData).length > 0 && (
                <MotionDiv
                    initial={{ opacity: 0, y: 20 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ delay: 0.2 }}
                    className="bg-card border border-border rounded-xl px-4 py-3 mb-8"
                >
                    <h2 className="text-xl font-bold text-foreground mb-6">
                        Price Comparison - {selectedSymbols.join(', ')}
                    </h2>
                    <ResponsiveContainer width="100%" height={400}>
                        <LineChart data={multiTickerChartData}>
                            <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
                            <XAxis
                                dataKey="date"
                                stroke="hsl(var(--muted-foreground))"
                                style={{ fontSize: '12px' }}
                            />
                            <YAxis
                                stroke="hsl(var(--muted-foreground))"
                                style={{ fontSize: '12px' }}
                                tickFormatter={(value) => `$${value.toFixed(0)}`}
                            />
                            <Tooltip content={<CustomTooltip />} />
                            <Legend />
                            {selectedSymbols.map((sym, index) => (
                                <Line
                                    key={sym}
                                    type="monotone"
                                    dataKey={sym}
                                    name={sym}
                                    stroke={CHART_COLORS[index % CHART_COLORS.length]}
                                    strokeWidth={2}
                                    dot={false}
                                />
                            ))}
                        </LineChart>
                    </ResponsiveContainer>
                </MotionDiv>
            )}

            {/* Correlation Section */}
            {viewMode === 'single' && symbol && tickerData.length > 0 && (
                <MotionDiv
                    initial={{ opacity: 0, y: 20 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ delay: 0.5 }}
                    className="mt-8"
                >
                    <Correlation
                        symbols={[symbol]}
                        stockData={singleCorrelationStockData}
                        dateRange={analysisDateRange}
                    />
                </MotionDiv>
            )}

            {viewMode === 'multi' && selectedSymbols.length > 1 && Object.keys(multiTickerData).length > 1 && (
                <MotionDiv
                    initial={{ opacity: 0, y: 20 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ delay: 0.5 }}
                    className="mt-8"
                >
                    <Correlation
                        symbols={selectedSymbols}
                        stockData={multiCorrelationStockData}
                        dateRange={analysisDateRange}
                    />
                </MotionDiv>
            )}


            {/* Sentiment Analysis Section */}
            {viewMode === 'single' && symbol && (
                <MotionDiv
                    initial={{ opacity: 0, y: 20 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ delay: 0.3 }}
                    className="mt-8"
                >
                    <SentimentAnalysisNoCoin
                        assetGroups={[{
                            category: market,
                            tickers: [symbol.replace(/^[XC]:/, '')],
                            isCrypto: market === 'crypto',
                            isForex: market === 'forex'
                        }]}
                    />
                </MotionDiv>
            )}

            {viewMode === 'multi' && selectedSymbols.length > 0 && (
                <MotionDiv
                    initial={{ opacity: 0, y: 20 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ delay: 0.3 }}
                    className="mt-8"
                >
                    <SentimentAnalysisNoCoin
                        assetGroups={[{
                            category: market,
                            tickers: normalizedSelectedSymbols,
                            isCrypto: market === 'crypto',
                            isForex: market === 'forex'
                        }]}
                    />
                </MotionDiv>
            )}

            {/* News Section */}
            {viewMode === 'single' && symbol && (
                <MotionDiv
                    initial={{ opacity: 0, y: 20 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ delay: 0.4 }}
                    className="mt-8"
                >
                    <NewsSection
                        coin={{ symbol: symbol.replace(/^[XC]:/, ''), name: name }}
                        preferredCoins={[]}
                        isStock={market === 'stocks'}
                        isForex={market === 'forex'}
                    />
                </MotionDiv>
            )}

            {viewMode === 'multi' && selectedSymbols.length > 0 && (
                <MotionDiv
                    initial={{ opacity: 0, y: 20 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ delay: 0.4 }}
                    className="mt-8"
                >
                    <NewsSection
                        coin={null}
                        preferredCoins={normalizedSelectedSymbols}
                        isStock={market === 'stocks'}
                        isForex={market === 'forex'}
                    />
                </MotionDiv>
            )}
        </div>
    );
};

export default TickerAnalyze;
