import { useState, useEffect, useRef } from 'react';
import { useNavigate, useOutletContext } from 'react-router-dom';
import KLineChart from '../components/KLineChart';
import ResultsPanel from '../components/ResultsPanel';
import MultiTimeframeTrendPanel from '../components/MultiTimeframeTrendPanel';
import TrendIndicatorBanner from '../components/TrendIndicatorBanner';
import { ModelPerformanceCard } from '../components/ModelPerformanceCard';
import NewsPanel from '../components/NewsPanel';
import SocialPanel from '../components/SocialPanel';
import type { AgentInsight } from '../components/AgentInsightCard';
import PatternsPanel from '../components/PatternsPanel';
import FundamentalsPanel from '../components/FundamentalsPanel';
import CalendarPanel from '../components/CalendarPanel';
import RecentChatSummaryPanel from '../components/RecentChatSummaryPanel';
// BillingStatusBar removed
import LockedPanel from '../components/LockedPanel';
import UpgradeModal from '../components/UpgradeModal';
import CreditActionModal from '../components/CreditActionModal';
import PremiumActionButton from '../components/PremiumActionButton';
import DeepReportDrawer from '../components/DeepReportDrawer';
import {
  fetchNews, fetchReddit, fetchWatchlist, fetchWatchlistQuotes,
  getAllPatterns, runDetection, getCachedDetection, getPatternsSummary,
  fetchCommentary, setDemoPlan,
  streamDeepReport,
  refreshNewsLive, refreshSocialLive,
  fetchAgentScore,
  type SavedPattern, type CommentaryResult, type DeepReportStreamEvent,
  ensureMultiTimeframeDetection, getDetectionJobStatus,
} from '../services/api';
import { demoAuth } from '../services/authDemo';
import { useTranslation } from 'react-i18next';

export default function Home() {
  const { isDark, billingStatus, setBillingStatus, refreshBillingStatus } = useOutletContext<any>();
  const navigate = useNavigate();
  const { t, i18n } = useTranslation();
  const lang = i18n.language;
  const isGuestUser = demoAuth.getMode() === 'guest';
  const [selectedSymbol, setSelectedSymbol] = useState("AAPL");
  const [activeInterval, setActiveInterval] = useState("1H");

  // UI interval label → API interval value（只有 1H/1D/1W 有 DB 数据）
  const intervalApiMap: Record<string, string> = { "1H": "1h", "1D": "1d", "1W": "1wk" };
  const apiInterval = intervalApiMap[activeInterval];
  const detectionInterval = (apiInterval ?? "1h") as "1h" | "1d" | "1wk";

  const [watchlist, setWatchlist] = useState<any[]>([]);
  const [news, setNews] = useState<any[]>([]);
  const [redditPosts, setRedditPosts] = useState<any[]>([]);
  const [socialScore, setSocialScore] = useState<number>(0.5);
  const [newsAgentInsight, setNewsAgentInsight] = useState<AgentInsight | null>(null);
  const [socialAgentInsight, setSocialAgentInsight] = useState<AgentInsight | null>(null);
  const [detectionData, setDetectionData] = useState<any>(null);
  const [multiTimeframeStatus, setMultiTimeframeStatus] = useState<Record<string, boolean> | null>(null);
  const [detectionLoading, setDetectionLoading] = useState(true);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [patternsLoading, setPatternsLoading] = useState(true);
  const [dbPatterns, setDbPatterns] = useState<any[]>([]);
  const [patternsSummary, setPatternsSummary] = useState<{ total: number; bullish: number; bearish: number; neutral: number } | null>(null);
  const [commentaryExpanded, setCommentaryExpanded] = useState(false);
  const [aiCommentary, setAiCommentary] = useState<CommentaryResult | null>(null);
  const [aiCommentaryLoading, setAiCommentaryLoading] = useState(false);
  const [isCommentaryStale, setIsCommentaryStale] = useState(false);
  // billing state moved to layout
  const [upgradeModalOpen, setUpgradeModalOpen] = useState(false);
  const [upgradeLoading, setUpgradeLoading] = useState(false);
  const [creditAction, setCreditAction] = useState<{
    kind: 'news' | 'social' | 'deep_report';
    title: string;
    description: string;
    credits: number;
  } | null>(null);
  const [creditActionLoading, setCreditActionLoading] = useState(false);
  const [newsLiveDemoMessage, setNewsLiveDemoMessage] = useState<string | null>(null);
  const [socialLiveDemoMessage, setSocialLiveDemoMessage] = useState<string | null>(null);
  const [deepReportDemoMessage, setDeepReportDemoMessage] = useState<string | null>(null);
  const [deepReportErrorMessage, setDeepReportErrorMessage] = useState<string | null>(null);
  const [deepReportDrawerOpen, setDeepReportDrawerOpen] = useState(false);
  const [deepReportStreaming, setDeepReportStreaming] = useState(false);
  const [deepReportEvents, setDeepReportEvents] = useState<DeepReportStreamEvent[]>([]);
  const [deepReportResult, setDeepReportResult] = useState<CommentaryResult | null>(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [searchOpen, setSearchOpen] = useState(false);
  const newsCacheRef = useRef<Map<string, any>>(new Map());
  // 缓存 detection 结果，key = `${symbol}_${interval}_${lang}`。
  // 命中后无需再调后端，避免切换语言/重复切换图表时整块 results 重跑。
  const detectionCacheRef = useRef<Map<string, any>>(new Map());
  const tickerRef = useRef<HTMLDivElement>(null);
  const searchRef = useRef<HTMLDivElement>(null);
  const isDraggingTicker = useRef(false);
  const hasDraggedTicker = useRef(false);
  const tickerDragStartX = useRef(0);
  const tickerScrollStart = useRef(0);

  // refreshBillingStatus moved to layout

  const applyDetectionBillingLocally = (result: any) => {
    const usage = result?.billing;
    if (!usage || usage.source !== 'live') return;

    setBillingStatus((current: any) => {
      if (!current) return current;
      if (usage.used_free_allowance) {
        const technical = current.free_usage.technical;
        return {
          ...current,
          free_usage: {
            ...current.free_usage,
            technical: {
              ...technical,
              used: Math.min(technical.limit, technical.used + 1),
              remaining: Math.max(0, technical.remaining - 1),
            },
          },
        };
      }
      if (usage.credit_used > 0) {
        return {
          ...current,
          credits: Math.max(0, current.credits - usage.credit_used),
        };
      }
      return current;
    });
  };

  // initial fetch is now in layout

  const formatDateTime = (rawTime?: string | null) => {
    if (!rawTime) return null;
    const dt = new Date(rawTime);
    if (Number.isNaN(dt.getTime())) return null;
    const hour = String(dt.getHours()).padStart(2, '0');
    const minute = String(dt.getMinutes()).padStart(2, '0');
    const dateLabel = dt.toLocaleDateString('en-US', {
      month: 'short',
      day: '2-digit',
    });
    return {
      dayKey: `${dt.getFullYear()}-${dt.getMonth()}-${dt.getDate()}`,
      dateLabel,
      hm: `${hour}:${minute}`,
      full: `${dateLabel} ${hour}:${minute}`,
    };
  };

  const formatPatternRange = (startRaw?: string | null, endRaw?: string | null) => {
    const start = formatDateTime(startRaw);
    const end = formatDateTime(endRaw);
    if (!start && !end) return "—";
    if (start && !end) return start.full;
    if (!start && end) return end.full;
    if (!start || !end) return "—";
    if (start.dayKey === end.dayKey) {
      return `${start.dateLabel} ${start.hm}-${end.hm}`;
    }
    return `${start.full} - ${end.full}`;
  };

  const [newsScore, setNewsScore] = useState<number>(0.5);

  useEffect(() => {
    const cacheKey = `${selectedSymbol}_${lang}`;
    const cached = newsCacheRef.current.get(cacheKey);
    if (cached) {
      if (cached.articles) {
        setNews(cached.articles);
        setNewsScore(cached.score ?? 0.5);
      } else if (Array.isArray(cached)) {
        setNews(cached);
        setNewsScore(0.5);
      }
      return;
    }

    // Clear old state before fetching new data
    setNews([]);
    setNewsScore(0.5);

    fetchNews(selectedSymbol, lang)
      .then(data => {
        newsCacheRef.current.set(cacheKey, data);
        if (data && data.articles) {
          setNews(data.articles);
          setNewsScore(data.score ?? 0.5);
        } else if (Array.isArray(data)) {
          setNews(data);
          setNewsScore(0.5);
        }
      })
      .catch(err => console.error("News error:", err));
  }, [selectedSymbol, lang]);

  useEffect(() => {
    setRedditPosts([]);
    setSocialScore(0.5);
    fetchReddit(selectedSymbol, lang)
      .then(data => {
        if (data && data.posts) {
          setRedditPosts(data.posts);
          setSocialScore(data.score ?? 0.5);
        } else if (Array.isArray(data)) {
          setRedditPosts(data);
          setSocialScore(0.5);
        }
      })
      .catch(err => console.error("Reddit error:", err));
  }, [selectedSymbol, lang]);

  // Agent insights — fetch when symbol changes, surfaces in News/Social panels
  useEffect(() => {
    setNewsAgentInsight(null);
    setSocialAgentInsight(null);
    fetchAgentScore(selectedSymbol)
      .then((data) => {
        setNewsAgentInsight(data.news);
        setSocialAgentInsight(data.social);
      })
      .catch((err) => console.error('agent score error:', err));
  }, [selectedSymbol]);

  useEffect(() => {
    fetchWatchlist()
      .then(names => {
        setWatchlist(names);
        fetchWatchlistQuotes()
          .then(quotes => {
            const quoteMap = new Map(quotes.map(q => [q.symbol, q]));
            setWatchlist(prev =>
              prev.map(item => {
                const q = quoteMap.get(item.symbol);
                return q ? { ...item, price: q.price, change: q.change } : item;
              }),
            );
          })
          .catch(err => console.error("Watchlist quotes error:", err));
      })
      .catch(err => console.error("Watchlist error:", err));
  }, []);

  useEffect(() => {
    console.log("===== MULTITIMEFRAME useEffect =====", billingStatus, selectedSymbol);
    let cancelled = false;
    if (!billingStatus) return () => { cancelled = true; };
    if (!billingStatus.is_pro) {
      setDetectionData(null);
      setMultiTimeframeStatus(null);
      setDetectionLoading(false);
      return () => { cancelled = true; };
    }

    // Multi-timeframe result is symbol + language based.
    // It already contains 30m, 1H, 1D, and 1W, so it should not depend on chart interval.
    const detectionSymbol = normalizeSymbolForDetection(selectedSymbol);
    const cacheKey = `${detectionSymbol}_multitimeframe_${lang}`;
    const memo = detectionCacheRef.current.get(cacheKey);
    if (memo) {
      setDetectionData(memo);
      setDetectionLoading(false);
      setIsCommentaryStale(false);
    }

    setDetectionLoading(!memo);
    if (!memo) {
      setDetectionData(null);
    }
    setIsCommentaryStale(false);
    // Ensure all timeframes needed by the trend panel are available.
    // Existing cached data is shown immediately; missing intervals are filled in the background.
    console.log("calling ensure", detectionSymbol);
    ensureMultiTimeframeDetection(detectionSymbol)
      .then(async response => {
        console.log('MULTITIMEFRAME RESPONSE:', response);
        console.log('MULTITIMEFRAME CACHED:', response.cached);
        console.log('MULTITIMEFRAME TERMS:', {
          microTerm: response.cached?.microTerm,
          shortTerm: response.cached?.shortTerm,
          fourHourTerm: response.cached?.fourHourTerm,
          midTerm: response.cached?.midTerm,
          longTerm: response.cached?.longTerm,
        });
        if (cancelled) return;

        setDetectionData(response.cached);

        const jobIds = Object.values(response.jobs || {});
        if (!jobIds.length) {
          setDetectionData(response.cached);
          setDetectionLoading(false);
          return;
        }

        for (let i = 0; i < 120; i++) {
          if (cancelled) return;

          await new Promise(resolve => setTimeout(resolve, 1000));

          const statuses = await Promise.all(
            jobIds.map(jobId => getDetectionJobStatus(jobId, lang))
          );

          const stillRunning = statuses.some(
            status => status.status === 'pending' || status.status === 'running'
          );

          if (!stillRunning) {
            const refreshed = await getCachedDetection(detectionSymbol, lang);

            if (!cancelled && refreshed) {
              const prefix = `${detectionSymbol}_`;

              Array.from(detectionCacheRef.current.keys())
                .filter(k => k.startsWith(prefix))
                .forEach(k => detectionCacheRef.current.delete(k));

              setDetectionData(refreshed);
              detectionCacheRef.current.set(cacheKey, refreshed);
            }

            break;
          }
        }

        if (!cancelled) setDetectionLoading(false);
      })
      .catch(err => {
        if (!cancelled) {
          console.error("Multi-timeframe detection ensure error:", err);
          setDetectionLoading(false);
        }
      });
    return () => { cancelled = true; };
  }, [selectedSymbol, lang, billingStatus?.is_pro]);

  // Layer 3: 每次切换股票或语言时拉取 AI 综合评论
  useEffect(() => {
    let cancelled = false;
    if (!billingStatus) return () => { cancelled = true; };
    if (!billingStatus.is_pro) {
      setAiCommentary(null);
      setAiCommentaryLoading(false);
      return () => { cancelled = true; };
    }
    setAiCommentary(null);
    setAiCommentaryLoading(true);
    setIsCommentaryStale(false);
    setDeepReportErrorMessage(null);
    setDeepReportDemoMessage(null);
    fetchCommentary(selectedSymbol, lang)
      .then(data => { if (!cancelled) setAiCommentary(data); })
      .catch(err => console.error('Commentary error:', err))
      .finally(() => { if (!cancelled) setAiCommentaryLoading(false); });
    return () => { cancelled = true; };
  }, [selectedSymbol, lang, billingStatus?.is_pro]);

  const handleRefresh = () => {
    if (!billingStatus?.is_pro) {
      setUpgradeModalOpen(true);
      return;
    }
    setIsRefreshing(true);
    runDetection(selectedSymbol, lang, { forceLive: true, interval: detectionInterval })
      .then(result => {
        setDetectionData(result);
        // 手动刷新意味着数据已经更新，旧的各语言缓存都作废；写回当前语言的新结果。
        const prefix = `${selectedSymbol}_${detectionInterval}_`;
        Array.from(detectionCacheRef.current.keys())
          .filter(k => k.startsWith(prefix))
          .forEach(k => detectionCacheRef.current.delete(k));
        detectionCacheRef.current.set(`${prefix}${lang}`, result);
        applyDetectionBillingLocally(result);
        refreshBillingStatus();
        setIsCommentaryStale(true);
      })
      .catch(err => console.error("Refresh error:", err))
      .finally(() => {
        setIsRefreshing(false);
      });
  };

  const handleStartProDemo = () => {
    if (isGuestUser) {
      setUpgradeModalOpen(false);
      navigate('/register');
      return;
    }
    setUpgradeLoading(true);
    setDemoPlan('pro')
      .then((status) => {
        setBillingStatus(status);
        setUpgradeModalOpen(false);
      })
      .catch(err => console.error("Upgrade demo error:", err))
      .finally(() => setUpgradeLoading(false));
  };

  const openCreditAction = (action: NonNullable<typeof creditAction>) => {
    if (!billingStatus?.is_pro) {
      setUpgradeModalOpen(true);
      return;
    }
    setCreditAction(action);
  };

  const handleConfirmCreditAction = () => {
    if (!creditAction) return;
    setCreditActionLoading(true);
    if (creditAction.kind === 'deep_report') {
      setDeepReportDemoMessage(null);
      setDeepReportErrorMessage(null);
      setDeepReportEvents([]);
      setDeepReportResult(null);
      setDeepReportDrawerOpen(true);
      setDeepReportStreaming(true);
      setCreditActionLoading(false);
      setCreditAction(null);
      streamDeepReport(selectedSymbol, lang, (event) => {
        setDeepReportEvents((current) => [...current, event]);
        if (event.type === 'error') {
          if (event.error === 'insufficient_credits') {
            setDeepReportErrorMessage(
              t('insufficient_credits_msg', { balance: event.balance ?? 0, required: event.required ?? 3 })
            );
          } else if (event.error === 'subscription_required') {
            setDeepReportErrorMessage(t('Safeguard Pro subscription required to generate deep reports.'));
          } else {
            setDeepReportErrorMessage(event.message ? t(event.message) : t('Deep report generation failed.'));
          }
        }
        if (event.type === 'final') {
          setDeepReportResult(event.result);
          setAiCommentary(event.result);
          setIsCommentaryStale(false);
        }
      })
        .then((result) => {
          if (result) {
            setDeepReportResult(result);
            setAiCommentary(result);
            setDeepReportDemoMessage(null);
          }
          refreshBillingStatus();
        })
        .catch(err => {
          console.error("Deep report stream error:", err);
          setDeepReportErrorMessage('Deep report stream failed. Please try again.');
          setDeepReportEvents((current) => [
            ...current,
            { type: 'error', error: 'internal_error', message: 'Deep report stream failed. Please try again.' },
          ]);
        })
        .finally(() => {
          setDeepReportStreaming(false);
        });
      return;
    }
    if (creditAction.kind === 'news') {
      setNewsLiveDemoMessage('Refreshing news from upstream sources…');
      refreshNewsLive(selectedSymbol)
        .then((res) => {
          if (res.ok) {
            setNewsLiveDemoMessage(`Refreshed: ${res.inserted ?? 0} new articles added (fetched ${res.fetched ?? 0}).`);
            return fetchNews(selectedSymbol, lang).then((data) => {
              if (data && data.articles) {
                setNews(data.articles);
                setNewsScore(data.score ?? 0.5);
              } else if (Array.isArray(data)) {
                setNews(data);
              }
            }).catch(() => undefined);
          }
          setNewsLiveDemoMessage(`Refresh failed: ${res.error ?? 'unknown error'}`);
        })
        .catch((err) => {
          setNewsLiveDemoMessage(`Refresh failed: ${err?.message ?? err}`);
        })
        .finally(() => {
          setCreditActionLoading(false);
          setCreditAction(null);
        });
      return;
    }
    if (creditAction.kind === 'social') {
      setSocialLiveDemoMessage('Refreshing Reddit + StockTwits…');
      refreshSocialLive(selectedSymbol)
        .then((res) => {
          if (res.ok) {
            setSocialLiveDemoMessage(
              `Refreshed: Reddit +${res.reddit_inserted ?? 0}, StockTwits +${res.stocktwits_inserted ?? 0}.`
            );
            return fetchReddit(selectedSymbol, lang).then((data) => {
              if (data && data.posts) {
                setRedditPosts(data.posts);
                setSocialScore(data.score ?? 0.5);
              } else if (Array.isArray(data)) {
                setRedditPosts(data);
              }
            }).catch(() => undefined);
          }
          setSocialLiveDemoMessage(`Refresh failed.`);
        })
        .catch((err) => {
          setSocialLiveDemoMessage(`Refresh failed: ${err?.message ?? err}`);
        })
        .finally(() => {
          setCreditActionLoading(false);
          setCreditAction(null);
        });
      return;
    }
    setCreditActionLoading(false);
    setCreditAction(null);
  };

  useEffect(() => {
    setPatternsLoading(true);
    if (!apiInterval) {
      setDbPatterns([]);
      setPatternsSummary(null);
      setPatternsLoading(false);
      console.info(`[patterns-summary] ${selectedSymbol} ${activeInterval}: skipped (unsupported interval)`);
      return;
    }
    Promise.all([
      getAllPatterns(selectedSymbol, 200, apiInterval),
      getPatternsSummary(selectedSymbol, apiInterval),
    ])
      .then(([patterns, summary]) => {
        setDbPatterns(patterns);
        setPatternsSummary(summary);
        console.info(`[patterns-summary] ${selectedSymbol} ${activeInterval}`, summary);
      })
      .catch(err => {
        console.error("Patterns error:", err);
        setDbPatterns([]);
        setPatternsSummary(null);
      })
      .finally(() => setPatternsLoading(false));
  }, [selectedSymbol, activeInterval]);

  const patternsForComponent = (component: string) =>
    (detectionData?.patterns || [])
      .filter((pattern: any) => pattern.input_components?.includes(component))
      .map((pattern: any) => pattern.pattern);

  const results = detectionData?.signal
    ? {
      finalScore: detectionData.signal.final,
      finalValue: detectionData.signal.score,
      microTerm: null,
      shortTerm: {
        trend: detectionData.signal.components['1d'].direction,
        value: detectionData.signal.components['1d'].score,
        confidence: detectionData.signal.components['1d'].score,
        patterns: patternsForComponent('1d'),
      },
      fourHourTerm: {
        trend: detectionData.signal.components['4h'].direction,
        value: detectionData.signal.components['4h'].score,
        confidence: detectionData.signal.components['4h'].score,
        patterns: patternsForComponent('4h'),
      },
      midTerm: {
        trend: detectionData.signal.components['5d'].direction,
        value: detectionData.signal.components['5d'].score,
        confidence: detectionData.signal.components['5d'].score,
        patterns: patternsForComponent('5d'),
      },
      longTerm: {
        trend: detectionData.signal.components['10d'].direction,
        value: detectionData.signal.components['10d'].score,
        confidence: detectionData.signal.components['10d'].score,
        patterns: patternsForComponent('10d'),
      },
      commentary: detectionData.signal.interpretation,
    }
    : null;

  const getPatternTime = (item: any) => {
    const raw = item?.end_time ?? item?.time ?? item?.timestamp ?? item?.created_at ?? item?.createdAt;
    const parsed = raw ? new Date(raw).getTime() : NaN;
    return Number.isNaN(parsed) ? null : parsed;
  };

  const liveDetectionPatterns: SavedPattern[] = detectionData?.signal
    ? (detectionData.patterns || []).map((pattern: any, index: number) => ({
      ...pattern,
      id: pattern.id ?? -(index + 1),
      ticker: pattern.ticker ?? selectedSymbol,
      name: pattern.name ?? pattern.pattern ?? 'Unknown Pattern',
      pattern: pattern.pattern ?? pattern.name ?? 'Unknown Pattern',
      signal: pattern.signal ?? pattern.direction ?? 'Neutral',
      score: pattern.score ?? null,
      time: pattern.time ?? detectionData.signal?.as_of ?? new Date().toISOString(),
      end_time: pattern.end_time ?? detectionData.signal?.as_of ?? null,
      time_interval: pattern.time_interval ?? pattern.source_horizon ?? 'multi',
    } as SavedPattern))
    : [];

  const latestDbPatterns: SavedPattern[] = liveDetectionPatterns.length
    ? liveDetectionPatterns
    : dbPatterns.length
    ? [...dbPatterns]
      .map((p: SavedPattern, index: number) => ({ p, index }))
      .sort((a, b) => {
        const bTime = getPatternTime(b.p);
        const aTime = getPatternTime(a.p);
        if (bTime !== null && aTime !== null) return bTime - aTime;
        if (bTime !== null) return 1;
        if (aTime !== null) return -1;
        return b.index - a.index;
      })
      .map(({ p }) => p)
    : [];

  const last5Patterns = latestDbPatterns.slice(0, 5);

  const recentPatterns = latestDbPatterns.length
    ? latestDbPatterns.map((p) => {
      const signal = String(p.signal ?? '').toLowerCase();
      const status = signal === 'neutral'
        ? 'Neutral'
        : signal === 'bullish' || signal === 'positive'
          ? 'Positive'
          : 'Negative';
      const displayScore =
        typeof p.score === 'number' && Number.isFinite(p.score) ? p.score.toFixed(2) : '—';
      return {
        name: p.name,
        timeframe: formatPatternRange(p.time, p.end_time ?? undefined),
        score: displayScore,
        status,
      };
    })
    : [];

  const normalizeSymbolForDetection = (symbol: string) => {
    if (symbol === 'BRK.B') return 'BRK-B';
    return symbol;
  };

  const normalizeTrendLabel = (trend?: string | null) => {
    const value = String(trend || '').trim().toLowerCase();

    if (value === 'bullish' || value === 'positive') return 'Bullish';
    if (value === 'bearish' || value === 'negative') return 'Bearish';
    if (value === 'neutral' || value === 'sideways') return 'Sideways';
    if (value === 'no_data') return 'No Data';

    return value ? value.replace(/\b\w/g, char => char.toUpperCase()) : 'No Data';
  };

  const getTrendTone = (trend?: string | null) => {
    const value = String(trend || '').trim().toLowerCase();

    if (value === 'bullish' || value === 'positive') return 'positive' as const;
    if (value === 'bearish' || value === 'negative') return 'negative' as const;

    return 'neutral' as const;
  };

  const getConfidenceLabel = (confidence?: number | string | null, value?: number | null) => {
    if (typeof confidence === 'string' && confidence.trim()) {
      return confidence;
    }

    if (typeof confidence === 'number' && Number.isFinite(confidence)) {
      const confidenceValue = confidence <= 1 ? confidence * 100 : confidence;

      if (confidenceValue >= 67) return 'High';
      if (confidenceValue >= 34) return 'Medium';
      return 'Low';
    }

    if (typeof value === 'number' && Number.isFinite(value)) {
      if (value >= 67) return 'High';
      if (value >= 34) return 'Medium';
      return 'Low';
    }

    return 'No Data';
  };

  const buildMultiTimeframeTrendRows = () => {
    const rows = [
      {
        timeframe: '1W',
        data: results?.longTerm ?? null,
      },
      {
        timeframe: '1D',
        data: results?.midTerm ?? null,
      },
      {
        timeframe: '4H',
        data: results?.fourHourTerm ?? null,
      },
      {
        timeframe: '1H',
        data: results?.shortTerm ?? null,
      },
      {
        timeframe: '30m',
        data: results?.microTerm ?? null,
      },
    ];

    const statusKey: Record<string, string> = {
      '30m': '30m',
      '1H': '1h',
      '4H': '4h',
      '1D': '1d',
      '1W': '1wk',
    };
    void multiTimeframeStatus;
    void statusKey;

    return rows.map(row => {

      const hasRealData = !!row.data;

      return {
        timeframe: row.timeframe,
        trend: hasRealData && row.data ? normalizeTrendLabel(row.data.trend) : 'Updating',
        confidence: hasRealData && row.data ? getConfidenceLabel(row.data.confidence, row.data.value) : 'Pending',
        tone: hasRealData && row.data ? getTrendTone(row.data.trend) : 'neutral' as const,
      };
    });
  };

  const multiTimeframeTrendRows = buildMultiTimeframeTrendRows();

  const getWeightedOverallTrend = () => {
    const availableRows = multiTimeframeTrendRows.filter(
      row => row.trend !== 'Updating' && row.confidence !== 'Pending'
    );

    if (!availableRows.length) return 'No Data';

    const weights: Record<string, number> = {
      '1W': 4,
      '1D': 3,
      '1H': 2,
      '30m': 1,
    };

    const score = availableRows.reduce((total, row) => {
      const weight = weights[row.timeframe] ?? 1;

      if (row.tone === 'positive') return total + weight;
      if (row.tone === 'negative') return total - weight;

      return total;
    }, 0);

    if (score >= 2) return 'Bullish';
    if (score <= -2) return 'Bearish';

    return 'Sideways';
  };

  const getWeightedOverallConfidence = () => {
    const availableRows = multiTimeframeTrendRows.filter(
      row => row.confidence !== 'Pending' && row.trend !== 'Updating'
    );

    if (!availableRows.length) return 'No Data';

    const highCount = availableRows.filter(row => row.confidence === 'High').length;
    const mediumCount = availableRows.filter(row => row.confidence === 'Medium').length;

    if (highCount >= 2) return 'High';
    if (highCount === 1 || mediumCount >= 1) return 'Medium';

    return 'Low';
  };

  const overallTrend = getWeightedOverallTrend();
  const overallConfidence = getWeightedOverallConfidence();

  // Headline Trend Indicator (task 1-c). Prefer the authoritative backend
  // classification (it is volatility-aware); fall back to a client-side read
  // from the multi-timeframe rows when the field is absent (e.g. older cache),
  // which can still surface Bullish/Bearish/Sideways/Reversal Risk.
  const deriveTrendIndicator = () => {
    const backend = detectionData?.trendIndicator;
    if (backend?.state) {
      return {
        state: backend.state as string,
        confidence: backend.confidence ?? overallConfidence,
        reason: backend.reason ?? '',
      };
    }

    const availableRows = multiTimeframeTrendRows.filter(
      row => row.trend !== 'Updating' && row.confidence !== 'Pending'
    );
    if (!availableRows.length) {
      return {
        state: 'No Data',
        confidence: '',
        reason: 'Run a technical analysis on this symbol to see the overall trend.',
      };
    }

    const weights: Record<string, number> = { '1W': 4, '1D': 3, '4H': 2, '1H': 1.5, '30m': 1 };
    const signed = (tone: string) => (tone === 'positive' ? 1 : tone === 'negative' ? -1 : 0);
    const netOf = (tfs: string[]) =>
      availableRows
        .filter(r => tfs.includes(r.timeframe))
        .reduce((sum, r) => sum + signed(r.tone) * (weights[r.timeframe] ?? 1), 0);

    const higherNet = netOf(['1W', '1D', '4H']);
    const lowerNet = netOf(['1H', '30m']);
    const total = netOf(['1W', '1D', '4H', '1H', '30m']);

    let state = 'Sideways';
    if ((higherNet > 0 && lowerNet < 0) || (higherNet < 0 && lowerNet > 0)) {
      state = 'Reversal Risk';
    } else if (total >= 2) {
      state = 'Bullish';
    } else if (total <= -2) {
      state = 'Bearish';
    }

    return { state, confidence: overallConfidence, reason: '' };
  };
  const trendIndicator = deriveTrendIndicator();

  const trendSummary = multiTimeframeTrendRows.length
    ? 'Weighted by higher timeframe direction from available 30m, 1H, 1D, and 1W signals.'
    : 'No timeframe trend data available yet.';
  const usageNotice = (() => {
    const billing = detectionData?.billing;
    if (billing?.source === 'cache' || (detectionData?.cached && !billing)) {
      return t('Served from cache, no credit used');
    }
    if (billing?.used_free_allowance) {
      return t('Used 1 free Technical Analysis');
    }
    if (billing && billing.credit_used > 0) {
      return billing.credit_used === 1 ? t('Used 1 credit') : t('Used {{count}} credits', { count: billing.credit_used });
    }
    return null;
  })();

  const searchResults = searchQuery.trim()
    ? watchlist.filter(item =>
      item.symbol.toLowerCase().includes(searchQuery.toLowerCase()) ||
      (item.name || '').toLowerCase().includes(searchQuery.toLowerCase())
    ).slice(0, 8)
    : [];

  useEffect(() => {
    const handler = (e: MouseEvent) => {
      if (searchRef.current && !searchRef.current.contains(e.target as Node)) {
        setSearchOpen(false);
      }
    };
    document.addEventListener('mousedown', handler);
    return () => document.removeEventListener('mousedown', handler);
  }, []);

  const handleTickerMouseDown = (e: React.MouseEvent<HTMLDivElement>) => {
    isDraggingTicker.current = true;
    hasDraggedTicker.current = false;
    tickerDragStartX.current = e.pageX - (tickerRef.current?.offsetLeft ?? 0);
    tickerScrollStart.current = tickerRef.current?.scrollLeft ?? 0;
  };

  const handleTickerMouseMove = (e: React.MouseEvent<HTMLDivElement>) => {
    if (!isDraggingTicker.current || !tickerRef.current) return;
    e.preventDefault();
    const x = e.pageX - (tickerRef.current.offsetLeft ?? 0);
    const walk = x - tickerDragStartX.current;
    if (Math.abs(walk) > 4) hasDraggedTicker.current = true;
    tickerRef.current.scrollLeft = tickerScrollStart.current - walk;
  };

  const handleTickerMouseUp = () => { isDraggingTicker.current = false; };

  return (
    <div className="space-y-6 pt-0 h-full">
      <style>{`
        .custom-scrollbar::-webkit-scrollbar { width: 8px; }
        .custom-scrollbar::-webkit-scrollbar-track { background: transparent; }
        .custom-scrollbar::-webkit-scrollbar-thumb {
          background-color: ${isDark ? 'rgba(255,255,255,0.3)' : '#CBD5E1'};
          border-radius: 10px;
        }
        .custom-scrollbar::-webkit-scrollbar-button:vertical:start:decrement,
        .custom-scrollbar::-webkit-scrollbar-button:vertical:end:increment {
          display: block; height: 10px; background-color: transparent;
        }
        .custom-scrollbar::-webkit-scrollbar-button:vertical:start:decrement {
          background-image: url('data:image/svg+xml;utf8,<svg xmlns="http://www.w3.org/2000/svg" width="8" height="8" viewBox="0 0 24 24" fill="none" stroke="${isDark ? '%23ffffff' : '%2364748b'}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M18 15l-6-6-6 6"/></svg>');
          background-position: center bottom; background-repeat: no-repeat;
        }
        .custom-scrollbar::-webkit-scrollbar-button:vertical:end:increment {
          background-image: url('data:image/svg+xml;utf8,<svg xmlns="http://www.w3.org/2000/svg" width="8" height="8" viewBox="0 0 24 24" fill="none" stroke="${isDark ? '%23ffffff' : '%2364748b'}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M6 9l6 6 6-6"/></svg>');
          background-position: center top; background-repeat: no-repeat;
        }
        .ticker-strip::-webkit-scrollbar { display: none; }
      `}</style>

      {/* BillingStatusBar moved to User dropdown in Layout.tsx */}

      {/* Stock Ticker + Search */}
      {watchlist.length > 0 && (
        <div className={`w-full flex items-center gap-2 rounded-xl border ${isDark ? 'bg-[#141A2D] border-[#2A3150]' : 'bg-gray-50 border-gray-200'} px-3 py-2`}>

          {/* Search box */}
          <div className="relative flex-shrink-0 w-44" ref={searchRef}>
            <div className={`flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 ${isDark ? 'bg-[#1C2039] border border-[#2A3150]' : 'bg-white border border-gray-300'}`}>
              <svg className={`w-3.5 h-3.5 flex-shrink-0 ${isDark ? 'text-gray-400' : 'text-gray-400'}`} fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M21 21l-4.35-4.35M17 11A6 6 0 1 1 5 11a6 6 0 0 1 12 0z" />
              </svg>
              <input
                type="text"
                placeholder={t('Search...')}
                value={searchQuery}
                onChange={e => { setSearchQuery(e.target.value); setSearchOpen(true); }}
                onFocus={() => setSearchOpen(true)}
                onKeyDown={e => {
                  if (e.key === 'Enter') {
                    const target = searchResults[0];
                    const sym = target ? target.symbol : searchQuery.trim().toUpperCase();
                    if (sym) { setSelectedSymbol(sym); setSearchQuery(''); setSearchOpen(false); }
                  }
                  if (e.key === 'Escape') { setSearchOpen(false); setSearchQuery(''); }
                }}
                className={`bg-transparent text-sm outline-none w-full min-w-0 ${isDark ? 'text-gray-100 placeholder-gray-500' : 'text-gray-900 placeholder-gray-400'}`}
              />
            </div>

            {/* Dropdown results */}
            {searchOpen && searchResults.length > 0 && (
              <div className={`absolute top-full left-0 mt-1 z-50 w-64 rounded-xl shadow-2xl border overflow-hidden ${isDark ? 'bg-[#1C2039] border-[#2A3150]' : 'bg-white border-gray-200'}`}>
                {searchResults.map(item => {
                  const isUp = (item.change ?? 0) >= 0;
                  return (
                    <div
                      key={item.symbol}
                      onMouseDown={e => {
                        e.preventDefault();
                        setSelectedSymbol(item.symbol);
                        setSearchQuery('');
                        setSearchOpen(false);
                      }}
                      className={`flex items-center justify-between px-4 py-2.5 cursor-pointer transition-colors ${isDark ? 'hover:bg-[#2A3150]' : 'hover:bg-gray-50'}`}
                    >
                      <div>
                        <div className={`font-bold text-sm ${isDark ? 'text-gray-100' : 'text-gray-900'}`}>{item.symbol}</div>
                        <div className={`text-xs ${isDark ? 'text-gray-400' : 'text-gray-500'}`}>{t(item.name || '')}</div>
                      </div>
                      {item.price !== null && item.change !== null && (
                        <div className="text-right ml-3">
                          <div className={`text-xs font-bold ${isDark ? 'text-gray-200' : 'text-gray-700'}`}>{item.price}</div>
                          <div className={`text-xs font-bold ${isUp ? 'text-green-400' : 'text-red-400'}`}>{isUp ? '+' : ''}{item.change}%</div>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          {/* Divider */}
          <div className={`w-px h-5 flex-shrink-0 ${isDark ? 'bg-[#2A3150]' : 'bg-gray-300'}`} />

          {/* Draggable stock strip */}
          <div
            ref={tickerRef}
            className="ticker-strip flex-1 flex items-center overflow-x-auto select-none"
            style={{ scrollbarWidth: 'none', cursor: isDraggingTicker.current ? 'grabbing' : 'grab' }}
            onMouseDown={handleTickerMouseDown}
            onMouseMove={handleTickerMouseMove}
            onMouseUp={handleTickerMouseUp}
            onMouseLeave={handleTickerMouseUp}
          >
            {watchlist.map((item, idx) => {
              const loaded = item.price !== null && item.change !== null;
              const isUp = (item.change ?? 0) >= 0;
              return (
                <span
                  key={idx}
                  onMouseUp={() => { if (!hasDraggedTicker.current) setSelectedSymbol(item.symbol); }}
                  className="inline-flex items-center gap-1.5 px-4 flex-shrink-0 cursor-pointer"
                >
                  <span className={`font-bold text-sm tracking-wide ${isDark ? 'text-gray-100' : 'text-gray-900'}`}>{item.symbol}</span>
                  {loaded && (
                    <>
                      <span className={`text-xs ${isDark ? 'text-gray-300' : 'text-gray-600'}`}>{item.price}</span>
                      <span className={`text-xs font-bold ${isUp ? 'text-green-400' : 'text-red-400'}`}>{isUp ? '+' : ''}{item.change}%</span>
                    </>
                  )}
                </span>
              );
            })}
          </div>
        </div>
      )}

      {/* Trend Indicator — headline market direction (task 1-c) */}
      <TrendIndicatorBanner
        isDark={isDark}
        state={trendIndicator.state}
        confidence={trendIndicator.confidence}
        reason={trendIndicator.reason}
      />

      {/* Chart + Patterns */}
      <div className="flex flex-col xl:flex-row items-start gap-6 mb-6">
        <div className="w-full xl:w-3/4 h-[500px] xl:h-[660px]">
          <KLineChart
            isDark={isDark}
            symbol={selectedSymbol}
            patterns={last5Patterns}
            activeInterval={activeInterval}
            onIntervalChange={setActiveInterval}
          />
        </div>

        <div className="w-full xl:w-1/4 flex flex-col gap-4">
          <div className="h-[300px]">
            <MultiTimeframeTrendPanel
              isDark={isDark}
              overallTrend={overallTrend}
              overallConfidence={overallConfidence}
              summary={trendSummary}
              rows={multiTimeframeTrendRows}
            />
          </div>

          <div className="h-[340px]">
            {billingStatus?.is_pro ? (
              <PatternsPanel
                isDark={isDark}
                patterns={recentPatterns}
                loading={patternsLoading}
                intervalLabel={activeInterval}
                totalCount={patternsSummary?.total}
                distribution={
                  patternsSummary
                    ? {
                      bullish: patternsSummary.bullish,
                      bearish: patternsSummary.bearish,
                      neutral: patternsSummary.neutral,
                    }
                    : null
                }
              />
            ) : (
              <LockedPanel
                isDark={isDark}
                title="Patterns"
                description="Recent formations, pattern distribution, and technical signal breakdowns are included with Safeguard Pro."
                onUpgrade={() => setUpgradeModalOpen(true)}
              />
            )}
          </div>
        </div>
      </div>

      <div className="mb-6">
        <RecentChatSummaryPanel isDark={isDark} />
      </div>

      {/* Results Panel */}
      <div className="relative">
        {billingStatus?.is_pro ? (
          <>
            <ResultsPanel
              isDark={isDark}
              results={results}
              loading={detectionLoading}
              activeInterval={detectionInterval}
              selectedSymbol={selectedSymbol}
              commentaryExpanded={commentaryExpanded}
              onToggleExpanded={() => setCommentaryExpanded(v => !v)}
              aiCommentary={aiCommentary}
              aiCommentaryLoading={aiCommentaryLoading}
              isCommentaryStale={isCommentaryStale}
              onGenerateDeepReport={() => openCreditAction({
                kind: 'deep_report',
                title: t('Generate deep AI report'),
                description: t('Create a full integrated report using technical, fundamentals, news, social and macro signals.'),
                credits: 3,
              })}
              deepReportDemoMessage={deepReportDemoMessage}
              deepReportErrorMessage={deepReportErrorMessage}
            />
            <div className="absolute top-3 right-3 flex items-center gap-2">
              {usageNotice && (
                <span className={`text-xs px-1.5 py-0.5 rounded ${isDark ? 'bg-blue-500/15 text-blue-300' : 'bg-blue-50 text-blue-700'}`}>
                  {usageNotice}
                </span>
              )}
              {detectionData?.cached && detectionData?.last_updated && (
                <span className={`text-xs ${isDark ? 'text-slate-400' : 'text-slate-500'}`}>
                  {t('Updated')} {new Date(detectionData.last_updated).toLocaleString()}
                </span>
              )}
              {detectionData?.cached && (
                <span className={`text-xs px-1.5 py-0.5 rounded ${isDark ? 'bg-slate-700 text-slate-300' : 'bg-slate-200 text-slate-600'}`}>
                  {t('cached')}
                </span>
              )}
              <PremiumActionButton
                onClick={handleRefresh}
                disabled={isRefreshing || detectionLoading}
                isDark={isDark}
                size="sm"
              >
                {isRefreshing ? t('Running...') : t('Run live analysis')}
              </PremiumActionButton>
            </div>
          </>
        ) : (
          <LockedPanel
            isDark={isDark}
            title="Technical Analysis"
            description="Free users can explore charts and watchlists. Upgrade to Safeguard Pro to unlock live technical analysis, monthly free analysis rights, and credit-based deep intelligence."
            onUpgrade={() => setUpgradeModalOpen(true)}
          />
        )}
      </div>

      {/* Model Performance Card */}
      <ModelPerformanceCard
        isDark={isDark}
        interval={apiInterval === '1h' || apiInterval === '1d' || apiInterval === '1wk' ? apiInterval : '1d'}
      />

      {/* Bottom Panels */}
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-6 h-[720px]">
        <FundamentalsPanel isDark={isDark} selectedSymbol={selectedSymbol} />
        <CalendarPanel isDark={isDark} selectedSymbol={selectedSymbol} />
        <NewsPanel
          isDark={isDark}
          news={news}
          score={newsScore}
          agentInsight={newsAgentInsight}
          isPro={Boolean(billingStatus?.is_pro)}
          onUpgrade={() => setUpgradeModalOpen(true)}
          onRunLiveAnalysis={() => openCreditAction({
            kind: 'news',
            title: 'Run live news analysis',
            description: 'Refresh the cached news feed and sentiment score. Cached news remains free for 12 hours.',
            credits: 1,
          })}
          liveDemoMessage={newsLiveDemoMessage}
        />
        <SocialPanel
          isDark={isDark}
          selectedSymbol={selectedSymbol}
          redditPosts={redditPosts}
          score={socialScore}
          agentInsight={socialAgentInsight}
          isPro={Boolean(billingStatus?.is_pro)}
          onUpgrade={() => setUpgradeModalOpen(true)}
          onRunLiveAnalysis={() => openCreditAction({
            kind: 'social',
            title: 'Run live social analysis',
            description: 'Refresh social posts and sentiment scoring. Cached social analysis remains free for 12 hours.',
            credits: 1,
          })}
          liveDemoMessage={socialLiveDemoMessage}
        />
      </div>

      {/* AI Portfolio now embedded inside ModelPerformanceCard above
          (right column shows top-K holdings). The standalone bottom panel
          was removed when the layout consolidation happened. */}

      <UpgradeModal
        isDark={isDark}
        open={upgradeModalOpen}
        loading={upgradeLoading}
        onClose={() => setUpgradeModalOpen(false)}
        onStartProDemo={handleStartProDemo}
        primaryLabel={isGuestUser ? 'Create account to upgrade' : 'Start Pro demo'}
      />

      <CreditActionModal
        isDark={isDark}
        open={Boolean(creditAction)}
        title={creditAction?.title ?? ''}
        description={creditAction?.description ?? ''}
        credits={creditAction?.credits ?? 0}
        loading={creditActionLoading}
        onCancel={() => setCreditAction(null)}
        onConfirm={handleConfirmCreditAction}
      />
      <DeepReportDrawer
        isDark={isDark}
        open={deepReportDrawerOpen}
        ticker={selectedSymbol}
        streaming={deepReportStreaming}
        events={deepReportEvents}
        result={deepReportResult}
        onClose={() => setDeepReportDrawerOpen(false)}
      />
    </div >
  );
}
