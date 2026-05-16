import React, { startTransition, useCallback, useDeferredValue, useEffect, useMemo, useRef, useState } from 'react';
import {
  BarChart3,
  Binary,
  Braces,
  Gauge,
  Landmark,
  Layers3,
  LoaderCircle,
  MessageSquare,
  Newspaper,
  RadioTower,
  RefreshCw,
  Route,
  ScanLine,
  Sparkles,
  Target,
  Zap,
} from 'lucide-react';
import { useSearchParams } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import PreferenceTable from '../../components/PreferenceTable';
import MarketSummary from '../../components/MarketSummary';
import MessageAssetQuickSearch from '../../components/messages/MessageAssetQuickSearch';
import MessageFeed from '../../components/messages/MessageFeed';
import { messageIntelligenceService } from '../../services/messageIntelligenceService';

const MESSAGE_TYPES = [
  { key: 'all', label: 'All', icon: Layers3 },
  { key: 'news', label: 'News', icon: Newspaper },
  { key: 'government', label: 'Government', icon: Landmark },
  { key: 'social', label: 'Social', icon: MessageSquare },
];

const GENERAL_MARKET_ASSET = { crypto_id: 'market-topic', ticker: 'MARKET', name: 'General Market', category: 'market' };
const GOVERNMENT_STUB = { module: 'government', status: 'idle', message: 'Government intelligence is preparing its first saved run.' };
const SOCIAL_STUB = { module: 'social', status: 'idle', message: 'Social intelligence is preparing its first saved run.' };
const REFRESH_POLL_MS = 1500;
const REFRESH_MAX_POLLS = 50;
const ACTIVE_REFRESH_STATES = new Set(['queued', 'running']);
const PAGE_CACHE_TTL_MS = 30 * 60 * 1000;
const PAGE_CACHE_VERSION = 'v9';
const MESSAGE_LOOKBACK_HOURS = 240;
const MESSAGE_FETCH_LIMIT = 200;
const FEED_PAGE_SIZE = 10;

const sleep = (ms) => new Promise((resolve) => globalThis.setTimeout(resolve, ms));
const sentimentColor = (label) => (label === 'positive' ? 'text-green-500' : label === 'negative' ? 'text-red-500' : 'text-yellow-500');
const sentimentSurface = (label) => (
  label === 'positive'
    ? 'border-emerald-500/25 bg-emerald-500/10'
    : label === 'negative'
      ? 'border-red-500/25 bg-red-500/10'
      : 'border-amber-500/25 bg-amber-500/10'
);
const bannerClass = {
  info: 'border-blue-500/20 bg-blue-500/10 text-blue-100',
  success: 'border-emerald-500/20 bg-emerald-500/10 text-emerald-100',
  warning: 'border-amber-500/20 bg-amber-500/10 text-amber-100',
  error: 'border-red-500/20 bg-red-500/10 text-red-100',
};
const moduleSurface = {
  news: 'border-sky-500/20 bg-[radial-gradient(circle_at_top_left,rgba(56,189,248,0.16),transparent_55%),rgba(15,23,42,0.92)]',
  government: 'border-amber-500/20 bg-[radial-gradient(circle_at_top_left,rgba(245,158,11,0.14),transparent_55%),rgba(15,23,42,0.92)]',
  social: 'border-fuchsia-500/20 bg-[radial-gradient(circle_at_top_left,rgba(217,70,239,0.14),transparent_55%),rgba(15,23,42,0.92)]',
};
const moduleBadgeClass = {
  news: 'bg-sky-500/12 text-sky-200',
  government: 'bg-amber-500/12 text-amber-200',
  social: 'bg-fuchsia-500/12 text-fuchsia-200',
};

const mapAssetQuery = (asset) => {
  if (!asset) return { asset: 'MARKET', asset_type: 'market', display_name: 'General Market' };
  let assetType = asset.category;
  let symbol = asset.ticker;
  if (assetType === 'forex' && typeof symbol === 'string') symbol = symbol.replace('/', '');
  if (assetType === 'futures' && /gold/i.test(`${asset.name} ${symbol}`)) symbol = 'GOLD';
  return { asset: symbol || 'MARKET', asset_type: assetType || 'market', display_name: asset.name || asset.ticker || 'General Market' };
};

const normalizeSelectableAsset = (asset) => {
  if (!asset) return null;
  return {
    crypto_id: asset?.crypto_id ?? null,
    ticker: asset?.ticker || asset?.symbol || '',
    name: asset?.name || asset?.display_name || asset?.ticker || asset?.symbol || 'Unknown Asset',
    category: (asset?.category || asset?.asset_type || 'stock').toLowerCase(),
    selected_at: asset?.selected_at || null,
    last_updated_at: asset?.last_updated_at || null,
    reference_is_active: asset?.reference_is_active ?? true,
    search_query: asset?.search_query || null,
    is_direct_search: Boolean(asset?.is_direct_search),
  };
};

const resolvedAssetMatchesSearch = (searchAsset, resolvedAsset) => {
  if (!searchAsset || !resolvedAsset) return false;
  const rawQuery = `${searchAsset.search_query || searchAsset.ticker || searchAsset.name || ''}`.trim().toLowerCase();
  if (!rawQuery) return false;

  const resolvedText = `${resolvedAsset.ticker || ''} ${resolvedAsset.name || ''}`.toLowerCase();
  const normalizedQuery = rawQuery.replace(/[^a-z0-9]/g, '');
  const normalizedResolved = resolvedText.replace(/[^a-z0-9]/g, '');
  const resolvedTicker = (resolvedAsset.ticker || '').toLowerCase();

  return (
    resolvedText.includes(rawQuery)
    || (normalizedQuery && normalizedResolved.includes(normalizedQuery))
    || (resolvedTicker && normalizedQuery === resolvedTicker)
  );
};

const formatSentiment = (value) => {
  if (value === null || value === undefined) return 'Not enough news';
  return Number(value).toFixed(4);
};

const impactColor = (value) => {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return 'text-foreground';
  return Number(value) >= 0 ? 'text-green-500' : 'text-red-500';
};

const formatImpact = (value, status = 'complete') => {
  if (value === null || value === undefined) {
    if (status === 'insufficient_history') return 'History needed';
    if (status === 'unavailable') return 'Unavailable';
    return 'Pending';
  }
  const numeric = Number(value);
  return `${numeric > 0 ? '+' : ''}${numeric.toFixed(2)}`;
};

const formatMovePercent = (value, status = 'complete') => {
  if (value === null || value === undefined) {
    if (status === 'insufficient_history') return 'History needed';
    if (status === 'unavailable') return 'Unavailable';
    return 'Pending';
  }
  const numeric = Number(value);
  return `${numeric > 0 ? '+' : ''}${numeric.toFixed(2)}%`;
};

const formatConfidencePercent = (value, status = 'complete') => {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    if (status === 'insufficient_history') return 'History needed';
    if (status === 'unavailable') return 'Unavailable';
    return 'Pending';
  }
  return `${Math.round(Number(value) * 100)}%`;
};

const describeMoveHorizon = (assetType) => ((assetType || '').toLowerCase() === 'stock' ? 'next trading day close' : 'rolling 24h');

const formatMoveRange = (low, high, status = 'complete') => {
  if (low === null || low === undefined || high === null || high === undefined) {
    if (status === 'insufficient_history') return 'History needed';
    if (status === 'unavailable') return 'Unavailable';
    return 'Pending';
  }
  return `${formatMovePercent(low, status)} to ${formatMovePercent(high, status)}`;
};

const finiteNumber = (value) => {
  const number = Number(value);
  return Number.isFinite(number) ? number : null;
};

const averageFinite = (values) => {
  const finite = values.map(finiteNumber).filter((value) => value !== null);
  if (!finite.length) return null;
  return finite.reduce((sum, value) => sum + value, 0) / finite.length;
};

const sumFinite = (values) => values
  .map(finiteNumber)
  .filter((value) => value !== null)
  .reduce((sum, value) => sum + value, 0);

const countUniqueSources = (modulePages) => {
  const sources = new Set();
  Object.values(modulePages || {}).forEach((payload) => {
    (payload?.items || []).forEach((item) => {
      if (item?.source) sources.add(item.source);
    });
  });
  return sources.size;
};

const buildAggregateSentiment = (cards) => {
  const sentiments = (cards || []).map((card) => card.sentiment || {});
  const matchedArticles = sumFinite(sentiments.map((sentiment, index) => (
    sentiment.matched_articles ?? cards[index]?.itemCount ?? 0
  )));
  const averageSentiment = averageFinite(sentiments.map((sentiment) => sentiment.average_sentiment));
  const averageImpact = averageFinite(sentiments.map((sentiment) => sentiment.average_raw_impact));
  const averageMove = averageFinite(sentiments.map((sentiment) => sentiment.average_expected_next_day_move));
  const intervalLow = averageFinite(sentiments.map((sentiment) => sentiment.average_predicted_move_interval_low));
  const intervalHigh = averageFinite(sentiments.map((sentiment) => sentiment.average_predicted_move_interval_high));
  const reliability = averageFinite(sentiments.map((sentiment) => sentiment.average_prediction_reliability));
  const hasCompleteCalibration = sentiments.some((sentiment) => sentiment.calibration_status === 'complete');

  return {
    average_sentiment: averageSentiment,
    sentiment_label: averageSentiment === null ? 'neutral' : averageSentiment > 0.05 ? 'positive' : averageSentiment < -0.05 ? 'negative' : 'neutral',
    average_raw_impact: averageImpact,
    average_expected_next_day_move: averageMove,
    average_predicted_move_interval_low: intervalLow,
    average_predicted_move_interval_high: intervalHigh,
    average_prediction_reliability: reliability,
    matched_articles: matchedArticles,
    scoring_status: averageImpact === null ? 'unavailable' : 'complete',
    calibration_status: hasCompleteCalibration ? 'complete' : reliability === null ? 'unavailable' : 'building',
    coverage_status: matchedArticles > 10 ? 'ok' : matchedArticles > 0 ? 'low_coverage' : 'empty',
  };
};

const formatRefreshAge = (ageSeconds) => {
  if (ageSeconds === null || ageSeconds === undefined) return null;
  if (ageSeconds < 60) return `${Math.round(ageSeconds)}s`;
  if (ageSeconds < 3600) return `${Math.floor(ageSeconds / 60)}m`;
  return `${Math.floor(ageSeconds / 3600)}h`;
};

const formatLocalDateTime = (value) => {
  if (!value) return null;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return null;
  return date.toLocaleString();
};

const formatMetricSnapshot = (lens) => {
  if (!lens) return 'Macro backdrop';
  if (lens.metric_value === null || lens.metric_value === undefined) return lens.metric_label || 'Macro backdrop';
  return `${lens.metric_label || 'Metric'} ${lens.metric_value}${lens.unit || ''}`;
};

const formatLensDirectness = (value) => {
  if (!value) return 'macro lens';
  return String(value).replace(/-/g, ' ');
};

const describeCoverage = (status) => {
  if (status === 'ok') return 'Strong';
  if (status === 'low_coverage') return 'Limited';
  return 'Not enough news';
};

const describeAutoRefresh = (autoRefresh) => {
  if (!autoRefresh) return 'Auto refresh is unavailable right now.';
  if (autoRefresh.status === 'waiting_for_window') return `Automatic refresh begins after ${String(autoRefresh.hour || 12).padStart(2, '0')}:00 ${autoRefresh.timezone || ''}`.trim();
  if (autoRefresh.status === 'queued' || autoRefresh.status === 'running') return 'Automatic refresh is checking today’s latest coverage.';
  if (autoRefresh.status === 'updated') return 'Automatic refresh completed today.';
  if (autoRefresh.status === 'no_new_messages') return 'Automatic refresh checked today and found no new articles.';
  if (autoRefresh.status === 'failed') return 'Automatic refresh failed today. You can retry manually.';
  if (autoRefresh.today_attempted) return 'Automatic refresh already ran today.';
  return 'Automatic refresh will run once after today’s noon window.';
};

const toTimestamp = (value) => {
  if (!value) return null;
  const parsed = new Date(value).getTime();
  return Number.isNaN(parsed) ? null : parsed;
};

const resolveEffectiveRefresh = (refresh, fallbackRefresh, autoRefresh, latestAssetArticleAt) => {
  const candidate = refresh || fallbackRefresh || null;
  if (!candidate) return null;
  if (candidate.status !== 'no_new_messages') return candidate;

  const latestArticleTs = toTimestamp(latestAssetArticleAt);
  const refreshTs = toTimestamp(candidate.updated_at || candidate.claimed_at || candidate.created_at);
  if (
    autoRefresh?.status === 'waiting_for_window'
    && latestArticleTs
    && refreshTs
    && latestArticleTs > refreshTs
  ) {
    return null;
  }

  return candidate;
};

const describeImpactMode = (assetSentiment, assetType) => {
  const horizon = describeMoveHorizon(assetType);
  if (assetSentiment?.average_expected_next_day_move !== null && assetSentiment?.average_expected_next_day_move !== undefined) {
    if (
      assetSentiment?.average_predicted_move_interval_low !== null
      && assetSentiment?.average_predicted_move_interval_low !== undefined
      && assetSentiment?.average_predicted_move_interval_high !== null
      && assetSentiment?.average_predicted_move_interval_high !== undefined
    ) {
      return `Prediction maps news impact into a ${horizon} move and shows an uncertainty band from realized reactions`;
    }
    return `Prediction maps news impact into a ${horizon} move using realized reactions`;
  }
  if (assetSentiment?.calibration_status === 'insufficient_history') {
    return 'Raw impact is ready while more historical reactions are collected';
  }
  return 'Raw impact is ready. Beta model is still being prepared';
};

export default function MessageIntelPage() {
  const { user } = useAuth();
  const [searchParams] = useSearchParams();
  const [messageType, setMessageType] = useState('all');
  const [assets, setAssets] = useState([]);
  const [selectedAsset, setSelectedAsset] = useState(null);
  const [customAsset, setCustomAsset] = useState(null);
  const [loading, setLoading] = useState(true);
  const [buffering, setBuffering] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState(null);
  const [banner, setBanner] = useState(null);
  const [newsSummary, setNewsSummary] = useState(null);
  const [newsFeed, setNewsFeed] = useState([]);
  const [refreshInfo, setRefreshInfo] = useState(null);
  const [autoRefreshInfo, setAutoRefreshInfo] = useState(null);
  const [governmentSummary, setGovernmentSummary] = useState(null);
  const [socialSummary, setSocialSummary] = useState(null);
  const [sourceFilter, setSourceFilter] = useState('all');
  const [feedPage, setFeedPage] = useState(1);
  const selectedAssetCacheKey = user?.username ? `watchlist_selected:${user.username}` : null;
  const activeAsset = customAsset || selectedAsset || GENERAL_MARKET_ASSET;
  const moduleLoadTokenRef = useRef({ news: 0, government: 0, social: 0, all: 0 });
  const refreshTokenRef = useRef(0);
  const bannerTimerRef = useRef(null);
  const pageCacheRef = useRef(new Map());
  const appliedUrlFocusRef = useRef(null);
  const activeModule = messageType === 'all' ? 'news' : messageType;
  const isRefreshActive = refreshing || ACTIVE_REFRESH_STATES.has(autoRefreshInfo?.status) || ACTIVE_REFRESH_STATES.has(refreshInfo?.status);
  const urlFocusKey = useMemo(() => {
    const requestedFocus = String(searchParams.get('focus') || '').toLowerCase();
    return MESSAGE_TYPES.some((item) => item.key === requestedFocus) ? requestedFocus : null;
  }, [searchParams]);
  const urlFocusSignature = useMemo(() => (
    [
      urlFocusKey || '',
      searchParams.get('asset') || '',
      searchParams.get('asset_type') || '',
      searchParams.get('display_name') || '',
    ].join('|')
  ), [searchParams, urlFocusKey]);
  const urlAssetOverride = useMemo(() => {
    const asset = searchParams.get('asset');
    if (!asset) return null;
    return normalizeSelectableAsset({
      ticker: asset,
      name: searchParams.get('display_name') || asset,
      category: searchParams.get('asset_type') || 'stock',
      search_query: asset,
      is_direct_search: true,
    });
  }, [searchParams]);

  const clearBannerTimer = useCallback(() => {
    if (bannerTimerRef.current) {
      globalThis.clearTimeout(bannerTimerRef.current);
      bannerTimerRef.current = null;
    }
  }, []);

  const showBanner = useCallback((nextBanner, ttl = 2600) => {
    clearBannerTimer();
    setBanner(nextBanner);
    if (ttl > 0) {
      bannerTimerRef.current = globalThis.setTimeout(() => {
        setBanner(null);
        bannerTimerRef.current = null;
      }, ttl);
    }
  }, [clearBannerTimer]);

  useEffect(() => () => clearBannerTimer(), [clearBannerTimer]);

  useEffect(() => {
    try {
      for (let index = sessionStorage.length - 1; index >= 0; index -= 1) {
        const key = sessionStorage.key(index);
        if (!key?.startsWith('messagePageCache:')) continue;
        if (!key.startsWith(`messagePageCache:${PAGE_CACHE_VERSION}:`)) {
          sessionStorage.removeItem(key);
        }
      }
    } catch {}
  }, []);

  const assetMatches = useCallback((left, right) => {
    if (!left || !right) return false;
    if (left.crypto_id && right.crypto_id) return left.crypto_id === right.crypto_id;
    return `${left.category || ''}:${left.ticker || ''}`.toLowerCase() === `${right.category || ''}:${right.ticker || ''}`.toLowerCase();
  }, []);

  useEffect(() => {
    if (!user?.username || !selectedAssetCacheKey) return void setSelectedAsset(null);
    try {
      setSelectedAsset(JSON.parse(localStorage.getItem(selectedAssetCacheKey) || 'null'));
    } catch {
      setSelectedAsset(null);
    }
  }, [selectedAssetCacheKey, user?.username]);

  useEffect(() => {
    if (user?.username) return;
    if (urlAssetOverride?.ticker) return;
    setCustomAsset(null);
  }, [urlAssetOverride?.ticker, user?.username]);

  useEffect(() => {
    if (urlFocusKey && appliedUrlFocusRef.current !== urlFocusSignature) {
      appliedUrlFocusRef.current = urlFocusSignature;
      setMessageType(urlFocusKey);
    }
  }, [urlFocusKey, urlFocusSignature]);

  useEffect(() => {
    if (!user?.username) return void (setAssets([]), setSelectedAsset(null));
    setSelectedAsset((current) => {
      if (!assets.length) return null;
      if (current) {
        const matchedCurrent = assets.find((asset) => assetMatches(asset, current));
        if (matchedCurrent) return matchedCurrent;
      }
      try {
        const cached = selectedAssetCacheKey ? JSON.parse(localStorage.getItem(selectedAssetCacheKey) || 'null') : null;
        if (cached) {
          const matchedCached = assets.find((asset) => assetMatches(asset, cached));
          if (matchedCached) return matchedCached;
        }
      } catch {}
      return assets[0] || null;
    });
  }, [assetMatches, assets, selectedAssetCacheKey, user?.username]);

  useEffect(() => {
    if (!user?.username || !selectedAssetCacheKey || !selectedAsset) return;
    try {
      localStorage.setItem(selectedAssetCacheKey, JSON.stringify(selectedAsset));
    } catch {}
  }, [selectedAsset, selectedAssetCacheKey, user?.username]);

  useEffect(() => {
    if (!urlAssetOverride?.ticker) return;
    const matchedWatchlistAsset = assets.find((candidate) => assetMatches(candidate, urlAssetOverride));
    setSourceFilter('all');

    if (matchedWatchlistAsset) {
      setCustomAsset(null);
      setSelectedAsset((current) => (assetMatches(current, matchedWatchlistAsset) ? current : matchedWatchlistAsset));
      return;
    }

    setCustomAsset((current) => (assetMatches(current, urlAssetOverride) ? current : urlAssetOverride));
  }, [assetMatches, assets, urlAssetOverride]);

  const resolvedNewsAsset = useMemo(() => normalizeSelectableAsset(newsSummary?.asset), [newsSummary?.asset]);
  const activeResolvedCustomAsset = useMemo(() => {
    if (!customAsset || !resolvedNewsAsset) return null;
    return resolvedAssetMatchesSearch(customAsset, resolvedNewsAsset) ? resolvedNewsAsset : null;
  }, [customAsset, resolvedNewsAsset]);
  const summaryAsset = useMemo(() => {
    if (customAsset) return activeResolvedCustomAsset || null;
    return activeAsset;
  }, [activeAsset, activeResolvedCustomAsset, customAsset]);

  const handleWatchlistSelect = useCallback((asset) => {
    startTransition(() => {
      setCustomAsset(null);
      setSelectedAsset(asset);
    });
  }, []);

  const handleDirectAssetSelect = useCallback((asset) => {
    const normalized = normalizeSelectableAsset(asset);
    if (!normalized?.ticker) return;

    const matchedWatchlistAsset = assets.find((candidate) => assetMatches(candidate, normalized));
    startTransition(() => {
      setSourceFilter('all');

      if (matchedWatchlistAsset) {
        setCustomAsset(null);
        setSelectedAsset(matchedWatchlistAsset);
        return;
      }

      setCustomAsset(normalized);
    });
  }, [assetMatches, assets]);

  const clearCustomAsset = useCallback(() => {
    startTransition(() => {
      setCustomAsset(null);
    });
  }, []);

  const applyPagePayload = useCallback((payload) => {
    setNewsSummary(payload || null);
    setNewsFeed(payload?.items || []);
    setRefreshInfo(payload?.refresh || null);
    setAutoRefreshInfo(payload?.auto_refresh || null);
  }, []);

  const applyModulePayload = useCallback((module, payload) => {
    if (module === 'government') {
      setGovernmentSummary(payload || GOVERNMENT_STUB);
      setRefreshInfo(payload?.refresh || null);
      setAutoRefreshInfo(payload?.auto_refresh || null);
      return;
    }
    if (module === 'social') {
      setSocialSummary(payload || SOCIAL_STUB);
      setRefreshInfo(payload?.refresh || null);
      setAutoRefreshInfo(payload?.auto_refresh || null);
      return;
    }
    applyPagePayload(payload);
  }, [applyPagePayload]);

  const getModulePageRequest = useCallback(async (module, params) => {
    if (module === 'government') return messageIntelligenceService.getGovernmentPage(params);
    if (module === 'social') return messageIntelligenceService.getSocialPage(params);
    return messageIntelligenceService.getNewsPage(params);
  }, []);

  const getModuleRefreshStatusRequest = useCallback(async (module, params) => {
    if (module === 'government') return messageIntelligenceService.getGovernmentRefreshStatus(params);
    if (module === 'social') return messageIntelligenceService.getSocialRefreshStatus(params);
    return messageIntelligenceService.getNewsRefreshStatus(params);
  }, []);

  const requestModuleRefresh = useCallback(async (module, params) => {
    if (module === 'government') return messageIntelligenceService.refreshGovernment(params);
    if (module === 'social') return messageIntelligenceService.refreshSocial(params);
    return messageIntelligenceService.refreshNews(params);
  }, []);

  const buildPageCacheKey = useCallback((asset, module = 'news') => {
    const params = mapAssetQuery(asset || GENERAL_MARKET_ASSET);
    return `messagePageCache:${PAGE_CACHE_VERSION}:${user?.username || 'anon'}:${module}:${params.asset_type}:${params.asset}`;
  }, [user?.username]);

  const readPageCache = useCallback((cacheKey) => {
    const memoryEntry = pageCacheRef.current.get(cacheKey);
    if (memoryEntry && Date.now() - memoryEntry.cachedAt <= PAGE_CACHE_TTL_MS) {
      return memoryEntry.payload;
    }

    try {
      const raw = sessionStorage.getItem(cacheKey);
      if (!raw) return null;
      const parsed = JSON.parse(raw);
      if (!parsed?.cachedAt || !parsed?.payload) return null;
      if (Date.now() - parsed.cachedAt > PAGE_CACHE_TTL_MS) {
        sessionStorage.removeItem(cacheKey);
        return null;
      }
      pageCacheRef.current.set(cacheKey, parsed);
      return parsed.payload;
    } catch {
      return null;
    }
  }, []);

  const writePageCache = useCallback((cacheKey, payload) => {
    const entry = { cachedAt: Date.now(), payload };
    pageCacheRef.current.set(cacheKey, entry);
    try {
      sessionStorage.setItem(cacheKey, JSON.stringify(entry));
    } catch {}
  }, []);

  const loadModulePage = useCallback(async (module, { cacheBust = null, autoRefresh = true } = {}) => {
    const params = mapAssetQuery(activeAsset);
    const requestId = ++moduleLoadTokenRef.current[module];
    const cacheKey = buildPageCacheKey(activeAsset, module);
    const cachedPayload = cacheBust ? null : readPageCache(cacheKey);
    setError(null);
    if (cachedPayload) {
      applyModulePayload(module, cachedPayload);
      setLoading(false);
      setBuffering(false);
    } else {
      setLoading(true);
      setBuffering(false);
    }
    const requestParams = {
      ...params,
      lookback_hours: MESSAGE_LOOKBACK_HOURS,
      limit: MESSAGE_FETCH_LIMIT,
      auto_refresh: autoRefresh,
      ...(cacheBust ? { cache_bust: cacheBust } : {}),
    };
    try {
      const page = await getModulePageRequest(module, requestParams);
      if (requestId !== moduleLoadTokenRef.current[module]) return null;
      applyModulePayload(module, page);
      writePageCache(cacheKey, page);
      return page;
    } catch (loadError) {
      if (requestId === moduleLoadTokenRef.current[module]) setError(loadError.message || 'Failed to load Message Intelligence data.');
      return null;
    } finally {
      if (requestId === moduleLoadTokenRef.current[module]) {
        setLoading(false);
        setBuffering(false);
      }
    }
  }, [activeAsset, applyModulePayload, buildPageCacheKey, getModulePageRequest, readPageCache, writePageCache]);

  const loadAllModulePages = useCallback(async ({ cacheBust = null, autoRefresh = true } = {}) => {
    const requestId = ++moduleLoadTokenRef.current.all;
    const params = mapAssetQuery(activeAsset);
    const modules = ['news', 'government', 'social'];
    const cachedPayloads = modules.reduce((accumulator, module) => {
      const cacheKey = buildPageCacheKey(activeAsset, module);
      accumulator[module] = cacheBust ? null : readPageCache(cacheKey);
      return accumulator;
    }, {});
    const hasCachedPayload = modules.some((module) => Boolean(cachedPayloads[module]));

    setError(null);
    if (hasCachedPayload) {
      startTransition(() => {
        modules.forEach((module) => {
          if (cachedPayloads[module]) {
            applyModulePayload(module, cachedPayloads[module]);
          }
        });
      });
      setLoading(false);
      setBuffering(true);
    } else {
      setLoading(true);
      setBuffering(false);
    }

    const requestParams = {
      ...params,
      lookback_hours: MESSAGE_LOOKBACK_HOURS,
      limit: MESSAGE_FETCH_LIMIT,
      auto_refresh: autoRefresh,
      ...(cacheBust ? { cache_bust: cacheBust } : {}),
    };

    const responses = await Promise.allSettled(
      modules.map(async (module) => {
        const page = await getModulePageRequest(module, requestParams);
        return { module, page };
      }),
    );

    if (requestId !== moduleLoadTokenRef.current.all) return null;

    const nextPayloads = { ...cachedPayloads };
    let firstError = null;
    let loadedCount = 0;

    responses.forEach((result, index) => {
      const module = modules[index];
      if (result.status === 'fulfilled') {
        nextPayloads[module] = result.value.page;
        writePageCache(buildPageCacheKey(activeAsset, module), result.value.page);
        loadedCount += 1;
        return;
      }
      if (!firstError) {
        firstError = result.reason;
      }
    });

    startTransition(() => {
      modules.forEach((module) => {
        if (nextPayloads[module]) {
          applyModulePayload(module, nextPayloads[module]);
        }
      });
    });

    if (!loadedCount && firstError && !hasCachedPayload) {
      setError(firstError.message || 'Failed to load Message Intelligence data.');
    }

    setLoading(false);
    setBuffering(false);
    return nextPayloads;
  }, [activeAsset, applyModulePayload, buildPageCacheKey, getModulePageRequest, readPageCache, writePageCache]);

  const pollRefresh = useCallback(async (module, params, token, manual = false) => {
    for (let index = 0; index < REFRESH_MAX_POLLS; index += 1) {
      if (token !== refreshTokenRef.current) return;
      const statusResponse = await getModuleRefreshStatusRequest(module, params);
      if (token !== refreshTokenRef.current) return;
      const status = statusResponse?.refresh || { status: 'idle' };
      setRefreshInfo(status);
      setAutoRefreshInfo(statusResponse?.auto_refresh || null);

      if (ACTIVE_REFRESH_STATES.has(status.status)) {
        setRefreshing(true);
        if (manual) {
          showBanner({
            tone: 'info',
            title: 'Fetching latest information',
            text: `Saved analysis stays visible while newer articles load${status.age_seconds ? ` for ${formatRefreshAge(status.age_seconds)}` : ''}.`,
            spinning: true,
          }, 0);
        }
        await sleep(REFRESH_POLL_MS);
        continue;
      }

      setRefreshing(false);
      await loadModulePage(module, { cacheBust: `${Date.now()}`, autoRefresh: false });

      if (manual) {
        if (status.status === 'no_new_messages') {
          showBanner({ tone: 'warning', title: 'No new messages', text: `There were no newer ${module === 'news' ? 'articles' : 'signals'} for this asset.` });
        } else if (status.status === 'updated' || status.status === 'complete') {
          const result = status.result || {};
          showBanner({
            tone: 'success',
            title: 'Latest information loaded',
            text: result.new_matched_articles ? `Added ${result.new_matched_articles} newly matched items.` : 'Saved analysis has been refreshed.',
          });
        } else if (status.status === 'failed') {
          showBanner({ tone: 'error', title: 'Refresh failed', text: status.last_error || 'The latest refresh failed. Saved results are still available.' }, 3600);
        }
      }
      return;
    }

    setRefreshing(false);
    if (manual) {
      showBanner({ tone: 'warning', title: 'Refresh still running', text: 'The refresh is taking longer than expected. You can keep browsing saved results and check back shortly.' }, 3600);
    }
  }, [getModuleRefreshStatusRequest, loadModulePage, showBanner]);

  const requestLatestNews = useCallback(async (manual = false) => {
    const params = { ...mapAssetQuery(activeAsset), lookback_hours: MESSAGE_LOOKBACK_HOURS };
    const token = ++refreshTokenRef.current;
    const modulesToRefresh = messageType === 'all' ? ['news', 'government', 'social'] : [activeModule];
    try {
      if (manual) {
        showBanner({
          tone: 'info',
          title: 'Fetching latest information',
          text: messageType === 'all'
            ? 'Saved analysis stays visible while News, Government, and Social refresh in the background.'
            : `Saved analysis stays visible while the latest ${activeModule === 'news' ? 'news' : activeModule === 'government' ? 'official updates' : 'social signals'} are gathered.`,
          spinning: true,
        }, 0);
      }
      setRefreshing(true);
      for (const module of modulesToRefresh) {
        const response = await requestModuleRefresh(module, { ...params, async_mode: true });
        if (token !== refreshTokenRef.current) return;
        setRefreshInfo(response?.refresh || { status: 'queued' });
        setAutoRefreshInfo(response?.auto_refresh || autoRefreshInfo);
        await pollRefresh(module, params, token, messageType === 'all' ? false : manual);
      }
      if (manual && messageType === 'all' && token === refreshTokenRef.current) {
        showBanner({ tone: 'success', title: 'Refresh complete', text: 'All three message modules are back in sync.' });
      }
    } catch (refreshError) {
      if (token === refreshTokenRef.current) {
        setRefreshing(false);
        if (manual) {
          showBanner({ tone: 'error', title: 'Unable to refresh', text: refreshError.message || 'Failed to request the latest refresh.' }, 3200);
        }
      }
    }
  }, [activeAsset, activeModule, autoRefreshInfo, messageType, pollRefresh, requestModuleRefresh, showBanner]);

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      setError(null);
      setSourceFilter('all');
      if (messageType === 'all') {
        await loadAllModulePages({ autoRefresh: false });
      } else {
        await loadModulePage(activeModule, { autoRefresh: false });
      }
      if (!cancelled) {
        setRefreshing(false);
      }
    };

    load();
    return () => {
      cancelled = true;
      refreshTokenRef.current += 1;
      moduleLoadTokenRef.current.all += 1;
      moduleLoadTokenRef.current.news += 1;
      moduleLoadTokenRef.current.government += 1;
      moduleLoadTokenRef.current.social += 1;
      setRefreshing(false);
    };
  }, [activeAsset?.category, activeAsset?.name, activeAsset?.ticker, activeModule, loadAllModulePages, loadModulePage, messageType]);

  const handleWatchlistAssetsChange = useCallback((nextAssets) => setAssets(nextAssets || []), []);
  const governmentPage = governmentSummary || GOVERNMENT_STUB;
  const socialPage = socialSummary || SOCIAL_STUB;
  const activePagePayload = activeModule === 'government' ? governmentPage : activeModule === 'social' ? socialPage : newsSummary;
  const activeFeed = activePagePayload?.items || newsFeed;
  const assetSentiment = activePagePayload?.summary?.asset_sentiment || {};
  const generalNewsSentiment = activePagePayload?.summary?.general_news_sentiment || {};
  const moduleInsights = activePagePayload?.summary?.module_insights || {};
  const effectiveRefresh = useMemo(
    () => resolveEffectiveRefresh(refreshInfo, activePagePayload?.refresh, autoRefreshInfo, activePagePayload?.latest_asset_article_at),
    [refreshInfo, activePagePayload?.refresh, autoRefreshInfo, activePagePayload?.latest_asset_article_at],
  );
  const activeAssetType = (activeAsset?.category || 'market').toLowerCase();
  const deferredSummaryAsset = useDeferredValue(summaryAsset);
  const bufferedResults = activePagePayload?.buffered_results || null;
  const allModulePages = useMemo(() => ({
    news: newsSummary,
    government: governmentPage,
    social: socialPage,
  }), [governmentPage, newsSummary, socialPage]);
  const allModuleCards = useMemo(() => (
    ['news', 'government', 'social'].map((module) => {
      const payload = allModulePages[module];
      const sentiment = payload?.summary?.asset_sentiment || {};
      const insights = payload?.summary?.module_insights || {};
      const lead = module === 'government'
        ? (insights.policy_lenses || []).slice(0, 3).map((item) => item.country_code || item.country_name).filter(Boolean).join(' · ')
        : module === 'social'
          ? (insights.word_cloud || []).slice(0, 4).map((item) => item.text).join(' · ')
          : (payload?.items || []).slice(0, 2).map((item) => item.source).filter(Boolean).join(' · ');
      return {
        module,
        label: module === 'government' ? 'Government' : module === 'social' ? 'Social' : 'News',
        payload,
        sentiment,
        lead,
        itemCount: (payload?.items || []).length,
      };
    })
  ), [allModulePages]);
  const aggregateSentiment = useMemo(() => buildAggregateSentiment(allModuleCards), [allModuleCards]);
  const displayAssetSentiment = messageType === 'all' ? aggregateSentiment : assetSentiment;
  const policyInsights = governmentPage?.summary?.module_insights || {};
  const crowdInsights = socialPage?.summary?.module_insights || {};
  const totalModuleItems = allModuleCards.reduce((sum, card) => sum + (card.itemCount || 0), 0);
  const combinedSourceCount = countUniqueSources(allModulePages);
  const latestSavedAcrossModules = useMemo(() => {
    const timestamps = Object.values(allModulePages)
      .flatMap((payload) => [payload?.latest_asset_article_at, payload?.latest_market_article_at])
      .map(toTimestamp)
      .filter(Boolean);
    if (!timestamps.length) return null;
    return new Date(Math.max(...timestamps)).toISOString();
  }, [allModulePages]);
  const allFeed = useMemo(() => {
    const combined = ['news', 'government', 'social'].flatMap((module) => (
      (allModulePages[module]?.items || []).slice(0, 6).map((item) => ({ ...item, message_module: item.message_module || module }))
    ));
    return combined
      .sort((left, right) => {
        const leftSignal = Math.abs(Number(left.signed_calibrated ?? left.signed_raw ?? left.impact ?? 0));
        const rightSignal = Math.abs(Number(right.signed_calibrated ?? right.signed_raw ?? right.impact ?? 0));
        if (rightSignal !== leftSignal) return rightSignal - leftSignal;
        return (toTimestamp(right.published_at) || 0) - (toTimestamp(left.published_at) || 0);
      })
      .slice(0, 9);
  }, [allModulePages]);
  const sourceOptions = useMemo(() => {
    const counts = activeFeed.reduce((acc, item) => {
      const source = item.source || 'Unknown source';
      if (!acc[source]) {
        acc[source] = { count: 0, suppressedCount: 0 };
      }
      acc[source].count += 1;
      if (item.display_status === 'suppressed') acc[source].suppressedCount += 1;
      return acc;
    }, {});
    return Object.entries(counts)
      .map(([source, value]) => ({ source, count: value.count, suppressedCount: value.suppressedCount }))
      .sort((left, right) => right.count - left.count || left.source.localeCompare(right.source));
  }, [activeFeed]);

  useEffect(() => {
    if (sourceFilter !== 'all' && !sourceOptions.some((item) => item.source === sourceFilter)) {
      setSourceFilter('all');
    }
  }, [sourceFilter, sourceOptions]);

  const filteredNewsFeed = useMemo(() => {
    const baseItems = sourceFilter === 'all'
      ? activeFeed
      : activeFeed.filter((item) => (item.source || 'Unknown source') === sourceFilter);
    return [...baseItems].sort((left, right) => {
      const leftVisible = left.display_status !== 'suppressed';
      const rightVisible = right.display_status !== 'suppressed';
      if (leftVisible !== rightVisible) return leftVisible ? -1 : 1;
      return (toTimestamp(right.published_at) || 0) - (toTimestamp(left.published_at) || 0);
    });
  }, [activeFeed, sourceFilter]);

  const feedVisibleCount = useMemo(
    () => filteredNewsFeed.filter((item) => item.display_status !== 'suppressed').length,
    [filteredNewsFeed],
  );
  const feedSuppressedCount = filteredNewsFeed.length - feedVisibleCount;
  const totalFeedPages = Math.max(1, Math.ceil(filteredNewsFeed.length / FEED_PAGE_SIZE));
  const paginatedNewsFeed = useMemo(() => {
    const startIndex = (feedPage - 1) * FEED_PAGE_SIZE;
    return filteredNewsFeed.slice(startIndex, startIndex + FEED_PAGE_SIZE);
  }, [feedPage, filteredNewsFeed]);
  const pageRange = useMemo(() => {
    if (!filteredNewsFeed.length) return { start: 0, end: 0 };
    const start = (feedPage - 1) * FEED_PAGE_SIZE + 1;
    const end = Math.min(filteredNewsFeed.length, start + FEED_PAGE_SIZE - 1);
    return { start, end };
  }, [feedPage, filteredNewsFeed.length]);
  const feedWindowLabel = useMemo(() => {
    const noun = activeModule === 'news' ? 'articles' : activeModule === 'government' ? 'official items' : 'social signals';
    if (filteredNewsFeed.length >= MESSAGE_FETCH_LIMIT) {
      return `Showing ${pageRange.start}-${pageRange.end} of the latest ${filteredNewsFeed.length} saved ${noun} from the last 10 days`;
    }
    return `Showing ${pageRange.start}-${pageRange.end} of ${filteredNewsFeed.length} saved ${noun} from the last 10 days`;
  }, [activeModule, filteredNewsFeed.length, pageRange.end, pageRange.start]);

  useEffect(() => {
    setFeedPage(1);
  }, [messageType, sourceFilter, activeAsset?.category, activeAsset?.ticker, customAsset?.ticker]);

  useEffect(() => {
    if (feedPage > totalFeedPages) {
      setFeedPage(totalFeedPages);
    }
  }, [feedPage, totalFeedPages]);

  const activeModuleMeta = useMemo(() => {
    const meta = {
      all: {
        label: 'Signal Mosaic',
        eyebrow: 'Cross-channel command',
        description: 'One compact view across news, policy, and crowd flow.',
        accent: 'from-teal-300 via-cyan-300 to-amber-200',
        ring: 'border-teal-300/35 bg-teal-300/10 text-teal-100',
        Icon: Layers3,
      },
      news: {
        label: 'Market Tape',
        eyebrow: 'Verified news flow',
        description: 'Article-level sentiment, price reaction, source quality, and impact calibration.',
        accent: 'from-sky-300 via-cyan-300 to-teal-200',
        ring: 'border-sky-300/35 bg-sky-300/10 text-sky-100',
        Icon: Newspaper,
      },
      government: {
        label: 'Policy Radar',
        eyebrow: 'Government transmission',
        description: 'Macro institution signals mapped into asset-specific policy exposure.',
        accent: 'from-amber-200 via-orange-300 to-teal-200',
        ring: 'border-amber-300/35 bg-amber-300/10 text-amber-100',
        Icon: Landmark,
      },
      social: {
        label: 'Crowd Pulse',
        eyebrow: 'Social attention mesh',
        description: 'Retail attention, engagement, platform pressure, and narrative concentration.',
        accent: 'from-fuchsia-300 via-pink-300 to-cyan-200',
        ring: 'border-fuchsia-300/35 bg-fuchsia-300/10 text-fuchsia-100',
        Icon: MessageSquare,
      },
    };
    return meta[messageType] || meta.news;
  }, [messageType]);

  const currentAssetName = summaryAsset?.name || activeAsset?.name || 'General Market';
  const currentAssetTicker = summaryAsset?.ticker || activeAsset?.ticker || 'MARKET';
  const currentAssetCategory = (summaryAsset?.category || activeAsset?.category || 'market').toUpperCase();
  const activeModuleCard = messageType === 'all'
    ? {
      label: 'Signal Mosaic',
      lead: `News ${allModuleCards.find((card) => card.module === 'news')?.itemCount || 0} / Government ${allModuleCards.find((card) => card.module === 'government')?.itemCount || 0} / Social ${allModuleCards.find((card) => card.module === 'social')?.itemCount || 0}`,
      itemCount: totalModuleItems,
      sentiment: aggregateSentiment,
    }
    : allModuleCards.find((card) => card.module === activeModule) || allModuleCards[0] || {};
  const matchedItemLabel = messageType === 'all' ? 'saved signals' : activeModule === 'social' ? 'signal clusters' : activeModule === 'government' ? 'official items' : 'articles';
  const signalSentimentLabel = formatSentiment(displayAssetSentiment.average_sentiment);
  const signalImpactLabel = formatImpact(displayAssetSentiment.average_raw_impact, displayAssetSentiment.scoring_status);
  const expectedMoveLabel = formatMovePercent(displayAssetSentiment.average_expected_next_day_move, displayAssetSentiment.calibration_status);
  const expectedRangeLabel = formatMoveRange(
    displayAssetSentiment.average_predicted_move_interval_low,
    displayAssetSentiment.average_predicted_move_interval_high,
    displayAssetSentiment.calibration_status,
  );
  const reliabilityLabel = formatConfidencePercent(displayAssetSentiment.average_prediction_reliability, displayAssetSentiment.calibration_status);
  const latestSavedLabel = formatLocalDateTime(messageType === 'all' ? latestSavedAcrossModules : (activePagePayload?.latest_asset_article_at || activePagePayload?.latest_market_article_at)) || 'Waiting';
  const refreshStatusLabel = effectiveRefresh?.status
    ? (isRefreshActive ? 'Updating coverage' : effectiveRefresh.status === 'no_new_messages' ? 'No new messages' : effectiveRefresh.status === 'updated' ? 'Refresh complete' : `Refresh ${effectiveRefresh.status}`)
    : 'Saved intelligence';
  const statusDockMetrics = messageType === 'all'
    ? {
      activeRecords: totalModuleItems,
      sourceBreadth: combinedSourceCount,
      primaryMatches: totalModuleItems,
      backlog: allFeed.filter((item) => item.display_status === 'suppressed').length,
    }
    : {
      activeRecords: activeFeed.length,
      sourceBreadth: sourceOptions.length,
      primaryMatches: feedVisibleCount,
      backlog: feedSuppressedCount,
    };
  const activeReadMetrics = messageType === 'all'
    ? [
      { label: 'News', value: allModuleCards.find((card) => card.module === 'news')?.itemCount || 0 },
      { label: 'Gov', value: allModuleCards.find((card) => card.module === 'government')?.itemCount || 0 },
      { label: 'Social', value: allModuleCards.find((card) => card.module === 'social')?.itemCount || 0 },
      { label: 'Sources', value: combinedSourceCount },
    ]
    : [
      { label: 'Items', value: activeFeed.length },
      { label: 'Sources', value: sourceOptions.length },
    ];

  const renderNeoBanner = () => {
    if (!banner) return null;
    const currentBanner = banner;
    return (
      <div className={`rounded-xl border px-4 py-3 text-xs ${bannerClass[currentBanner.tone || 'info']}`}>
        <div className="flex items-start gap-3">
          {currentBanner.spinning ? <LoaderCircle className="mt-0.5 h-4 w-4 animate-spin" /> : <span className="mt-1 block h-2 w-2 rounded-full bg-current opacity-80" />}
          <div>
            <div className="font-semibold">{currentBanner.title}</div>
            <div className="mt-1 opacity-85">{currentBanner.text}</div>
          </div>
        </div>
      </div>
    );
  };

  const renderModuleRail = () => (
    <div className="overflow-hidden rounded-[1.35rem] border border-white/10 bg-black/35 shadow-[0_24px_80px_rgba(0,0,0,0.45)] backdrop-blur-xl">
      <div className="border-b border-white/10 px-4 py-3">
        <div className="text-[10px] font-black uppercase tracking-[0.24em] text-slate-500">Signal Stack</div>
      </div>
      <div className="space-y-1.5 p-2.5">
        {MESSAGE_TYPES.map(({ key, label, icon: Icon }) => {
          const card = key === 'all' ? { itemCount: totalModuleItems, sentiment: aggregateSentiment } : allModuleCards.find((item) => item.module === key);
          const isActive = messageType === key;
          const score = key === 'all'
            ? formatImpact(aggregateSentiment.average_raw_impact, aggregateSentiment.scoring_status)
            : formatImpact(card?.sentiment?.average_raw_impact, card?.sentiment?.scoring_status);
          return (
            <button
              key={key}
              type="button"
              onClick={() => setMessageType(key)}
              className={`group relative flex min-h-[68px] w-full items-center gap-3 rounded-2xl border px-3.5 py-3 text-left transition ${
                isActive
                  ? 'border-teal-300/50 bg-[linear-gradient(135deg,rgba(45,212,191,0.24),rgba(250,204,21,0.12))] text-white shadow-[0_0_0_1px_rgba(45,212,191,0.18),0_18px_42px_rgba(20,184,166,0.14)]'
                  : 'border-white/5 bg-white/[0.025] text-slate-300 hover:border-white/15 hover:bg-white/[0.055]'
              }`}
            >
              <span className={`grid h-9 w-9 place-items-center rounded-xl border ${isActive ? 'border-teal-200/35 bg-teal-200/15 text-teal-100' : 'border-white/10 bg-black/20 text-slate-400'}`}>
                <Icon className="h-4 w-4" />
              </span>
              <span className="min-w-0 flex-1">
                <span className="block text-sm font-black leading-tight">{key === 'all' ? 'Mosaic' : label}</span>
                <span className="mt-1 block truncate text-[11px] font-semibold text-slate-500">
                  {key === 'all' ? `${totalModuleItems} saved signals` : `${card?.itemCount || 0} saved items`}
                </span>
              </span>
              <span className={`text-right text-xs font-black ${impactColor(card?.sentiment?.average_raw_impact ?? displayAssetSentiment.average_raw_impact)}`}>
                {score}
              </span>
            </button>
          );
        })}
      </div>
    </div>
  );

  const renderSignalCanvas = () => {
    const impactScale = Math.max(1, ...allModuleCards.map((card) => Math.abs(Number(card?.sentiment?.average_raw_impact ?? 0))));
    const points = allModuleCards.map((card, index) => {
      const sentiment = Number(card?.sentiment?.average_sentiment ?? 0);
      const impact = Number(card?.sentiment?.average_raw_impact ?? 0);
      const colors = {
        news: '#38bdf8',
        government: '#f59e0b',
        social: '#d946ef',
      };
      return {
        ...card,
        x: Math.max(14, Math.min(86, 50 + sentiment * 34 + (index - 1) * 4)),
        y: Math.max(16, Math.min(84, 50 - (impact / impactScale) * 30 + (index - 1) * 5)),
        color: colors[card.module] || '#2dd4bf',
      };
    });
    const activePoint = points.find((point) => point.module === activeModule) || points[0] || { x: 50, y: 50, color: '#2dd4bf' };
    const calibrationState = displayAssetSentiment.calibration_status === 'complete' ? 'Calibrated' : displayAssetSentiment.calibration_status === 'insufficient_history' ? 'History building' : 'Model pending';

    return (
      <div className="relative overflow-hidden rounded-[1.6rem] border border-white/10 bg-[radial-gradient(circle_at_22%_12%,rgba(45,212,191,0.22),transparent_32%),radial-gradient(circle_at_78%_18%,rgba(245,158,11,0.16),transparent_26%),linear-gradient(135deg,rgba(5,10,16,0.96),rgba(7,8,11,0.92))] p-4 shadow-[0_28px_100px_rgba(0,0,0,0.42)]">
        <div className="pointer-events-none absolute inset-0 opacity-[0.16] [background-image:linear-gradient(rgba(148,163,184,0.24)_1px,transparent_1px),linear-gradient(90deg,rgba(148,163,184,0.24)_1px,transparent_1px)] [background-size:36px_36px]" />
        <div className="relative grid gap-4 xl:grid-cols-[minmax(0,1fr)_330px]">
          <div className="min-h-[365px]">
            <div className="flex items-start justify-between gap-4">
              <div>
                <div className={`inline-flex items-center gap-2 rounded-full border px-3 py-1 text-[10px] font-black uppercase tracking-[0.18em] ${activeModuleMeta.ring}`}>
                  <activeModuleMeta.Icon className="h-3.5 w-3.5" />
                  {activeModuleMeta.eyebrow}
                </div>
                <h1 className="mt-3 max-w-[760px] text-[clamp(1.7rem,2.7vw,3.2rem)] font-black leading-tight tracking-normal text-white">
                  {activeModuleMeta.label}
                </h1>
                <p className="mt-3 max-w-2xl text-sm font-semibold leading-6 text-slate-400">
                  {activeModuleMeta.description}
                </p>
              </div>
              <div className="hidden min-w-[180px] rounded-2xl border border-white/10 bg-black/35 p-3 text-right lg:block">
                <div className="text-[10px] font-black uppercase tracking-[0.2em] text-slate-500">Active Asset</div>
                <div className="mt-2 text-2xl font-black text-white">{currentAssetTicker}</div>
                <div className="truncate text-xs font-bold text-slate-400">{currentAssetName}</div>
              </div>
            </div>

            <div className="relative mt-5 h-[238px] overflow-hidden rounded-[1.2rem] border border-white/10 bg-black/30">
              <svg className="absolute inset-0 h-full w-full" viewBox="0 0 100 100" preserveAspectRatio="xMidYMid meet" role="img" aria-label="Message intelligence signal map">
                <defs>
                  <linearGradient id="message-intel-path" x1="0%" y1="0%" x2="100%" y2="100%">
                    <stop offset="0%" stopColor="#2dd4bf" stopOpacity="0.9" />
                    <stop offset="52%" stopColor="#38bdf8" stopOpacity="0.72" />
                    <stop offset="100%" stopColor="#facc15" stopOpacity="0.72" />
                  </linearGradient>
                </defs>
                <path d="M10 73 C24 25, 40 78, 57 38 S80 20, 91 42" stroke="url(#message-intel-path)" strokeWidth="0.95" fill="none" opacity="0.75" />
                <line x1="8" x2="92" y1="50" y2="50" stroke="rgba(148,163,184,0.45)" strokeDasharray="2 2" strokeWidth="0.35" />
                <line x1="50" x2="50" y1="10" y2="88" stroke="rgba(148,163,184,0.32)" strokeDasharray="2 2" strokeWidth="0.35" />
                <polygon points={`${activePoint.x},${activePoint.y} 50,50 88,76 12,82`} fill="rgba(45,212,191,0.08)" stroke="rgba(45,212,191,0.24)" strokeWidth="0.35" />
                {points.map((point) => (
                  <g key={point.module}>
                    <circle cx={point.x} cy={point.y} r={messageType === point.module ? 3.2 : 2.4} fill={point.color} opacity="0.98" />
                    <circle cx={point.x} cy={point.y} r={messageType === point.module ? 7.2 : 5.6} fill="none" stroke={point.color} strokeOpacity={messageType === point.module ? 0.42 : 0.2} strokeWidth="0.45" />
                    <text x={point.x + 3.5} y={point.y - 2.2} fill="rgba(226,232,240,0.82)" fontSize="3.1" fontWeight="700">{point.label}</text>
                  </g>
                ))}
              </svg>
              <div className="absolute left-4 top-3 text-[10px] font-black uppercase tracking-[0.2em] text-slate-500">Positive impact</div>
              <div className="absolute bottom-3 left-4 text-[10px] font-black uppercase tracking-[0.2em] text-slate-500">Negative pressure</div>
              <div className="absolute right-4 top-3 text-[10px] font-black uppercase tracking-[0.2em] text-slate-500">Sentiment drift</div>
              <div className="absolute bottom-4 right-4 grid gap-1.5">
                {points.map((point) => (
                  <button
                    key={point.module}
                    type="button"
                    onClick={() => setMessageType(point.module)}
                    className="inline-flex items-center justify-between gap-4 rounded-full border border-white/10 bg-black/45 px-3 py-1.5 text-[11px] font-black text-slate-200 backdrop-blur transition hover:border-white/25"
                  >
                    <span className="inline-flex items-center gap-2">
                      <span className="h-2 w-2 rounded-full" style={{ backgroundColor: point.color }} />
                      {point.label}
                    </span>
                    <span className={impactColor(point.sentiment?.average_raw_impact)}>{formatImpact(point.sentiment?.average_raw_impact, point.sentiment?.scoring_status)}</span>
                  </button>
                ))}
              </div>
            </div>
          </div>

          <div className="grid content-start gap-3">
            <div className="rounded-[1.15rem] border border-white/10 bg-black/35 p-4">
              <div className="text-[10px] font-black uppercase tracking-[0.2em] text-slate-500">Signal Vector</div>
              <div className={`mt-3 text-5xl font-black leading-none ${sentimentColor(displayAssetSentiment.sentiment_label)}`}>
                {signalSentimentLabel}
              </div>
              <div className="mt-2 text-xs font-semibold leading-5 text-slate-400">{describeCoverage(displayAssetSentiment.coverage_status || activePagePayload?.coverage_status)} coverage across {displayAssetSentiment.matched_articles || 0} {matchedItemLabel}.</div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div className="rounded-[1rem] border border-white/10 bg-sky-400/[0.07] p-3">
                <div className="text-[10px] font-black uppercase tracking-[0.16em] text-sky-200/70">Impact</div>
                <div className={`mt-2 text-2xl font-black ${impactColor(displayAssetSentiment.average_raw_impact)}`}>{signalImpactLabel}</div>
              </div>
              <div className="rounded-[1rem] border border-white/10 bg-emerald-400/[0.07] p-3">
                <div className="text-[10px] font-black uppercase tracking-[0.16em] text-emerald-200/70">Move</div>
                <div className="mt-2 text-2xl font-black text-white">{expectedMoveLabel}</div>
              </div>
              <div className="rounded-[1rem] border border-white/10 bg-amber-400/[0.07] p-3">
                <div className="text-[10px] font-black uppercase tracking-[0.16em] text-amber-200/70">Reliability</div>
                <div className="mt-2 text-2xl font-black text-white">{reliabilityLabel}</div>
              </div>
              <div className="rounded-[1rem] border border-white/10 bg-fuchsia-400/[0.07] p-3">
                <div className="text-[10px] font-black uppercase tracking-[0.16em] text-fuchsia-200/70">Model</div>
                <div className="mt-2 truncate text-lg font-black text-white">{calibrationState}</div>
              </div>
            </div>
            <div className="rounded-[1.15rem] border border-white/10 bg-black/35 p-4">
              <div className="flex items-center justify-between gap-3 text-[10px] font-black uppercase tracking-[0.18em] text-slate-500">
                <span>Predicted Band</span>
                <ScanLine className="h-3.5 w-3.5 text-teal-200" />
              </div>
              <div className="mt-3 text-sm font-black text-slate-100">{expectedRangeLabel}</div>
              <div className="mt-2 text-xs font-semibold leading-5 text-slate-500">{describeImpactMode(displayAssetSentiment, activeAssetType)}</div>
            </div>
          </div>
        </div>
      </div>
    );
  };

  const renderStatusDock = () => (
    <div className="grid gap-3 md:grid-cols-4">
      {[
        { label: 'Refresh', value: refreshStatusLabel, detail: effectiveRefresh?.age_seconds ? formatRefreshAge(effectiveRefresh.age_seconds) : 'live cache', icon: RefreshCw },
        { label: 'Latest Saved', value: latestSavedLabel, detail: `${statusDockMetrics.activeRecords} active records`, icon: RadioTower },
        { label: 'Source Breadth', value: statusDockMetrics.sourceBreadth || 0, detail: `${statusDockMetrics.primaryMatches} primary matches`, icon: Route },
        { label: 'Backlog', value: statusDockMetrics.backlog, detail: 'review-only items', icon: Binary },
      ].map(({ label, value, detail, icon: Icon }) => (
        <div key={label} className="rounded-[1.1rem] border border-white/10 bg-white/[0.035] px-4 py-3">
          <div className="flex items-center justify-between gap-3 text-[10px] font-black uppercase tracking-[0.18em] text-slate-500">
            <span>{label}</span>
            <Icon className={`h-3.5 w-3.5 ${label === 'Refresh' && isRefreshActive ? 'animate-spin text-teal-200' : 'text-slate-500'}`} />
          </div>
          <div className="mt-2 truncate text-sm font-black text-slate-100">{value}</div>
          <div className="mt-1 truncate text-[11px] font-semibold text-slate-500">{detail}</div>
        </div>
      ))}
    </div>
  );

  const renderSourceDeck = () => (
    <div className="rounded-[1.35rem] border border-white/10 bg-black/30 p-4">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div>
          <div className="text-[10px] font-black uppercase tracking-[0.22em] text-slate-500">Source Console</div>
          <div className="mt-1 text-sm font-black text-white">{feedWindowLabel}</div>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => setSourceFilter('all')}
            className={`rounded-full px-3 py-1.5 text-xs font-black transition ${sourceFilter === 'all' ? 'bg-white text-black' : 'bg-white/[0.06] text-slate-300 hover:bg-white/[0.1]'}`}
          >
            All {activeFeed.length}
          </button>
          {sourceOptions.slice(0, 8).map((item) => (
            <button
              key={item.source}
              type="button"
              onClick={() => setSourceFilter(item.source)}
              className={`rounded-full px-3 py-1.5 text-xs font-black transition ${sourceFilter === item.source ? 'bg-teal-300 text-black' : 'bg-white/[0.06] text-slate-300 hover:bg-white/[0.1]'}`}
              title={item.suppressedCount ? `${item.suppressedCount} review-only items` : item.source}
            >
              {item.source} {item.count}
            </button>
          ))}
        </div>
      </div>
    </div>
  );

  const renderFeedPager = () => (
    <div className="flex flex-col gap-3 rounded-[1.2rem] border border-white/10 bg-white/[0.035] px-4 py-3 md:flex-row md:items-center md:justify-between">
      <div className="text-xs font-semibold text-slate-400">
        <span className="font-black text-slate-100">{feedVisibleCount}</span> primary matches
        {feedSuppressedCount ? ` / ${feedSuppressedCount} review-only items moved to the bottom` : ''}
      </div>
      <div className="flex items-center gap-2">
        <button
          type="button"
          onClick={() => setFeedPage((current) => Math.max(1, current - 1))}
          disabled={feedPage <= 1}
          className="rounded-xl border border-white/10 bg-black/25 px-3 py-2 text-xs font-black text-slate-200 transition hover:border-white/25 disabled:cursor-not-allowed disabled:opacity-40"
        >
          Previous
        </button>
        <div className="min-w-[86px] text-center text-xs font-black text-slate-200">
          {totalFeedPages ? feedPage : 0} / {totalFeedPages}
        </div>
        <button
          type="button"
          onClick={() => setFeedPage((current) => Math.min(totalFeedPages, current + 1))}
          disabled={feedPage >= totalFeedPages}
          className="rounded-xl border border-white/10 bg-black/25 px-3 py-2 text-xs font-black text-slate-200 transition hover:border-white/25 disabled:cursor-not-allowed disabled:opacity-40"
        >
          Next
        </button>
      </div>
    </div>
  );

  const renderPolicyTransmission = () => (
    <div className="grid gap-4 xl:grid-cols-[0.78fr_1.22fr]">
      <div className="rounded-[1.35rem] border border-amber-300/15 bg-amber-300/[0.055] p-4">
        <div className="flex items-center gap-2 text-[10px] font-black uppercase tracking-[0.22em] text-amber-100/70">
          <Landmark className="h-3.5 w-3.5" />
          Policy Pool
        </div>
        <div className="mt-4 grid grid-cols-2 gap-3">
          <div className="rounded-2xl border border-white/10 bg-black/25 p-3">
            <div className="text-[10px] font-black uppercase tracking-[0.16em] text-slate-500">Countries</div>
            <div className="mt-2 text-3xl font-black text-white">{policyInsights.country_count || 0}</div>
          </div>
          <div className="rounded-2xl border border-white/10 bg-black/25 p-3">
            <div className="text-[10px] font-black uppercase tracking-[0.16em] text-slate-500">Direct Hits</div>
            <div className="mt-2 text-3xl font-black text-white">{policyInsights.direct_policy_hits || 0}</div>
          </div>
        </div>
        <div className="mt-4 flex flex-wrap gap-2">
          {(policyInsights.top_institutions || []).slice(0, 10).map((item) => (
            <span key={item.institution} className="rounded-full border border-white/10 bg-black/25 px-3 py-1.5 text-[11px] font-black text-slate-200">
              {item.institution} {item.count}
            </span>
          ))}
          {!policyInsights.top_institutions?.length ? <span className="text-xs font-semibold text-slate-500">No government source pool yet.</span> : null}
        </div>
      </div>
      <div className="rounded-[1.35rem] border border-white/10 bg-black/30 p-4">
        <div className="text-[10px] font-black uppercase tracking-[0.22em] text-slate-500">Asset Transmission</div>
        <div className="mt-4 grid gap-3">
          {(policyInsights.policy_lenses || []).slice(0, 6).map((lens, index) => (
            <div key={`${lens.country_code || 'pool'}-${lens.metric_name || index}-${lens.title || 'lens'}`} className="grid gap-3 rounded-2xl border border-white/10 bg-white/[0.035] p-3 lg:grid-cols-[150px_minmax(0,1fr)_96px]">
              <div>
                <div className="text-sm font-black text-white">{lens.country_name || lens.country_code || 'Policy lens'}</div>
                <div className="mt-1 text-[11px] font-semibold text-slate-500">{formatMetricSnapshot(lens)}</div>
              </div>
              <div className="min-w-0 text-xs font-semibold leading-5 text-slate-400">
                {lens.asset_effect || lens.analysis_note || 'Asset transmission is still being prepared for this policy lens.'}
              </div>
              <div className={`text-right text-sm font-black ${impactColor(lens.impact_score)}`}>
                {lens.impact_score === null || lens.impact_score === undefined ? 'Pending' : formatImpact(lens.impact_score)}
                <div className="mt-1 text-[10px] font-black uppercase tracking-[0.14em] text-slate-600">{formatLensDirectness(lens.directness)}</div>
              </div>
            </div>
          ))}
          {!policyInsights.policy_lenses?.length ? (
            <div className="rounded-2xl border border-dashed border-white/15 px-4 py-8 text-sm font-semibold text-slate-500">
              The government pool is ready, but asset-specific policy transmission still needs more scored items.
            </div>
          ) : null}
        </div>
      </div>
    </div>
  );

  const renderSocialPulse = () => (
    <div className="grid gap-4 xl:grid-cols-[0.85fr_1.15fr]">
      <div className="rounded-[1.35rem] border border-fuchsia-300/15 bg-fuchsia-300/[0.055] p-4">
        <div className="flex items-center gap-2 text-[10px] font-black uppercase tracking-[0.22em] text-fuchsia-100/70">
          <MessageSquare className="h-3.5 w-3.5" />
          Crowd Telemetry
        </div>
        <div className="mt-4 grid gap-3">
          {[
            ['Post Volume', crowdInsights.post_volume || 0],
            ['Attention Pulse', crowdInsights.attention_pulse ? crowdInsights.attention_pulse.toFixed(2) : '0.00'],
            ['Engagement', crowdInsights.engagement_score ? crowdInsights.engagement_score.toFixed(2) : '0.00'],
          ].map(([label, value]) => (
            <div key={label} className="flex items-center justify-between gap-3 rounded-2xl border border-white/10 bg-black/25 px-4 py-3">
              <span className="text-[10px] font-black uppercase tracking-[0.16em] text-slate-500">{label}</span>
              <span className="text-xl font-black text-white">{value}</span>
            </div>
          ))}
        </div>
        <div className="mt-4 flex flex-wrap gap-2">
          {(crowdInsights.top_platforms || []).map((item) => (
            <span key={item.platform} className="rounded-full border border-white/10 bg-black/25 px-3 py-1.5 text-[11px] font-black text-slate-200">
              {item.platform} {item.count}
            </span>
          ))}
        </div>
      </div>
      <div className="relative min-h-[260px] overflow-hidden rounded-[1.35rem] border border-white/10 bg-black/30 p-5">
        <div className="pointer-events-none absolute inset-0 opacity-[0.12] [background-image:radial-gradient(circle,rgba(217,70,239,0.55)_1px,transparent_1px)] [background-size:22px_22px]" />
        <div className="relative text-[10px] font-black uppercase tracking-[0.22em] text-slate-500">Narrative Field</div>
        <div className="relative mt-5 flex min-h-[185px] flex-wrap items-center gap-x-4 gap-y-5">
          {(crowdInsights.word_cloud || []).map((term) => (
            <span
              key={term.text}
              className="leading-none text-white transition-opacity"
              style={{
                fontSize: `${0.82 + (term.normalized_weight || 0) * 1.75}rem`,
                opacity: 0.42 + (term.normalized_weight || 0) * 0.58,
              }}
            >
              {term.text}
            </span>
          ))}
          {!crowdInsights.word_cloud?.length ? <span className="text-sm font-semibold text-slate-500">Not enough saved social clusters to build a narrative field yet.</span> : null}
        </div>
      </div>
    </div>
  );

  const renderNeoAllPanel = () => (
    <div className="space-y-4">
      {renderNeoBanner()}
      {error ? <div className="rounded-xl border border-red-500/20 bg-red-500/8 px-4 py-3 text-sm text-red-200">{error}</div> : null}
      {renderSignalCanvas()}
      {renderStatusDock()}
      <div className="grid gap-4 xl:grid-cols-3">
        {allModuleCards.map((card) => (
          <button
            key={card.module}
            type="button"
            onClick={() => setMessageType(card.module)}
            className="group overflow-hidden rounded-[1.35rem] border border-white/10 bg-black/30 p-4 text-left transition hover:-translate-y-0.5 hover:border-teal-300/35 hover:bg-white/[0.045]"
          >
            <div className="flex items-start justify-between gap-3">
              <span className={`rounded-full px-3 py-1 text-[10px] font-black uppercase tracking-[0.18em] ${moduleBadgeClass[card.module]}`}>
                {card.label}
              </span>
              <span className="text-[11px] font-black text-slate-500">{card.itemCount} items</span>
            </div>
            <div className={`mt-4 text-4xl font-black leading-none ${sentimentColor(card.sentiment.sentiment_label)}`}>
              {formatSentiment(card.sentiment.average_sentiment)}
            </div>
            <div className="mt-4 grid gap-2 text-xs font-semibold text-slate-400">
              <div className="flex items-center justify-between gap-3">
                <span>Impact</span>
                <span className={`font-black ${impactColor(card.sentiment.average_raw_impact)}`}>
                  {formatImpact(card.sentiment.average_raw_impact, card.sentiment.scoring_status)}
                </span>
              </div>
              <div className="flex items-center justify-between gap-3">
                <span>Predicted move</span>
                <span className="font-black text-white">{formatMovePercent(card.sentiment.average_expected_next_day_move, card.sentiment.calibration_status)}</span>
              </div>
              <div className="flex items-center justify-between gap-3">
                <span>Reliability</span>
                <span className="font-black text-white">{formatConfidencePercent(card.sentiment.average_prediction_reliability, card.sentiment.calibration_status)}</span>
              </div>
            </div>
            <div className="mt-4 min-h-[54px] rounded-2xl border border-white/10 bg-white/[0.035] px-3 py-3 text-xs font-semibold leading-5 text-slate-500">
              {card.lead || 'Scanning fresh signal flow'}
            </div>
          </button>
        ))}
      </div>
      {renderPolicyTransmission()}
      {renderSocialPulse()}
    </div>
  );

  const renderNeoModulePanel = () => (
    <div className="space-y-4">
      {renderNeoBanner()}
      {error && activePagePayload ? <div className="rounded-xl border border-red-500/20 bg-red-500/8 px-4 py-3 text-sm text-red-200">{error}</div> : null}
      {renderSignalCanvas()}
      {renderStatusDock()}
      {activeModule === 'government' ? renderPolicyTransmission() : null}
      {activeModule === 'social' ? renderSocialPulse() : null}
      <div className="rounded-[1.35rem] border border-white/10 bg-black/30 p-4">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
          <div>
            <div className="text-[10px] font-black uppercase tracking-[0.22em] text-slate-500">
              {activeModule === 'government' ? 'Policy Backdrop' : activeModule === 'social' ? 'Attention Backdrop' : 'Market Backdrop'}
            </div>
            <div className={`mt-3 text-3xl font-black ${sentimentColor(generalNewsSentiment.sentiment_label)}`}>
              {formatSentiment(generalNewsSentiment.average_sentiment)}
            </div>
            <div className="mt-2 text-sm font-semibold text-slate-400">{generalNewsSentiment.article_count || 0} broad-context items. Latest saved item: <span className="text-slate-100">{latestSavedLabel}</span></div>
          </div>
          <div className="max-w-xl rounded-2xl border border-white/10 bg-white/[0.035] p-3 text-xs font-semibold leading-5 text-slate-400">
            {bufferedResults?.used
              ? `Saved buffer mode is using stored matches from the last ${bufferedResults.fallback_lookback_hours} hours while newer coverage is sparse.`
              : describeAutoRefresh(autoRefreshInfo)}
          </div>
        </div>
      </div>
      {renderSourceDeck()}
      {renderFeedPager()}
      <MessageFeed
        items={paginatedNewsFeed}
        loading={loading && !activeFeed.length}
        buffering={buffering || isRefreshActive}
        feedTitle={activeModule === 'government' ? 'Government Macro Tape' : activeModule === 'social' ? 'Social Signal Tape' : 'News Reaction Tape'}
        emptyText={sourceFilter === 'all'
          ? `No saved ${activeModule === 'news' ? 'news' : activeModule === 'government' ? 'government macro items' : 'social signals'} are available for this asset yet.`
          : `No saved ${activeModule === 'news' ? 'news' : activeModule === 'government' ? 'government macro items' : 'social signals'} from ${sourceFilter} are available for this asset yet.`}
        selectedAssetType={activeAssetType}
      />
    </div>
  );

  const renderBanner = () => {
    if (!banner) return null;
    const currentBanner = banner;
    return (
      <div className={`rounded-2xl border px-4 py-3 text-sm ${bannerClass[currentBanner.tone || 'info']}`}>
        <div className="flex items-start gap-3">
          {currentBanner.spinning ? <LoaderCircle className="mt-0.5 h-4 w-4 animate-spin" /> : <span className="mt-1 block h-2.5 w-2.5 rounded-full bg-current opacity-80" />}
          <div>
            <div className="font-semibold">{currentBanner.title}</div>
            <div className="mt-1 text-xs opacity-90">{currentBanner.text}</div>
          </div>
        </div>
      </div>
    );
  };

  const renderAllPanel = () => (
    <div className="space-y-5">
      {renderBanner()}
      {error ? <div className="rounded-2xl border border-red-500/20 bg-red-500/5 px-5 py-4 text-sm text-red-300">{error}</div> : null}

      <div className="grid gap-4 xl:grid-cols-3">
        {allModuleCards.map((card) => (
          <button
            key={card.module}
            type="button"
            onClick={() => setMessageType(card.module)}
            className={`rounded-[26px] border p-5 text-left transition hover:-translate-y-0.5 hover:border-primary/40 ${moduleSurface[card.module]}`}
          >
            <div className="flex items-start justify-between gap-3">
              <span className={`rounded-full px-3 py-1 text-[11px] font-semibold uppercase tracking-[0.16em] ${moduleBadgeClass[card.module]}`}>
                {card.label}
              </span>
              <span className="text-xs text-muted-foreground">{card.itemCount} items</span>
            </div>
            <div className={`mt-4 text-4xl font-bold ${sentimentColor(card.sentiment.sentiment_label)}`}>
              {formatSentiment(card.sentiment.average_sentiment)}
            </div>
            <div className="mt-3 grid gap-2 text-sm text-muted-foreground">
              <div className="flex items-center justify-between gap-3">
                <span>Impact</span>
                <span className={`font-semibold ${impactColor(card.sentiment.average_raw_impact)}`}>
                  {formatImpact(card.sentiment.average_raw_impact, card.sentiment.scoring_status)}
                </span>
              </div>
              <div className="flex items-center justify-between gap-3">
                <span>Move</span>
                <span className="font-semibold text-foreground">
                  {formatMovePercent(card.sentiment.average_expected_next_day_move, card.sentiment.calibration_status)}
                </span>
              </div>
              <div className="flex items-center justify-between gap-3">
                <span>Calibration</span>
                <span className="font-semibold text-foreground">
                  {card.sentiment.calibration_status === 'complete' ? formatConfidencePercent(card.sentiment.average_prediction_reliability, card.sentiment.calibration_status) : 'Building'}
                </span>
              </div>
            </div>
            <div className="mt-4 rounded-2xl bg-black/20 px-3 py-3 text-xs text-muted-foreground">
              {card.lead || 'Scanning fresh signal flow'}
            </div>
          </button>
        ))}
      </div>

      <div className="grid gap-4 xl:grid-cols-[1.1fr_0.9fr]">
        <div className="rounded-2xl border border-border bg-card p-5">
          <div className="flex items-center justify-between gap-3">
            <div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Government Transmission</div>
            <button type="button" onClick={() => setMessageType('government')} className="text-xs font-semibold text-amber-200 hover:text-amber-100">Open</button>
          </div>
          <div className="mt-4 grid gap-3 md:grid-cols-3">
            {(governmentPage?.summary?.module_insights?.policy_lenses || []).slice(0, 3).map((lens, index) => (
              <div key={`${lens.country_code || 'pool'}-${lens.metric_name || index}`} className={`rounded-2xl border px-4 py-4 ${sentimentSurface(lens.sentiment_label)}`}>
                <div className="text-sm font-semibold text-foreground">{lens.country_name || lens.country_code || 'Policy lens'}</div>
                <div className="mt-1 text-xs text-muted-foreground">{formatMetricSnapshot(lens)}</div>
                <div className={`mt-4 text-xl font-semibold ${impactColor(lens.impact_score)}`}>{formatImpact(lens.impact_score)}</div>
                <div className="mt-2 text-xs text-muted-foreground">{lens.asset_effect || lens.analysis_note}</div>
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-2xl border border-border bg-card p-5">
          <div className="flex items-center justify-between gap-3">
            <div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Social Word Cloud</div>
            <button type="button" onClick={() => setMessageType('social')} className="text-xs font-semibold text-fuchsia-200 hover:text-fuchsia-100">Open</button>
          </div>
          <div className="mt-4 flex min-h-[220px] flex-wrap items-center gap-x-3 gap-y-4">
            {(socialPage?.summary?.module_insights?.word_cloud || []).map((term) => (
              <span
                key={term.text}
                className="leading-none text-foreground"
                style={{
                  fontSize: `${0.9 + (term.normalized_weight || 0) * 1.6}rem`,
                  opacity: 0.42 + (term.normalized_weight || 0) * 0.58,
                }}
              >
                {term.text}
              </span>
            ))}
          </div>
        </div>
      </div>

      <MessageFeed
        items={allFeed}
        loading={loading && !allFeed.length}
        buffering={buffering || isRefreshActive}
        feedTitle="All Signal Board"
        emptyText="No saved multi-module signals are available for this asset yet."
        selectedAssetType={activeAssetType}
      />
    </div>
  );

  const renderNewsPanel = () => (
    <div className="space-y-5">
      {renderBanner()}
      {error && activePagePayload ? <div className="rounded-2xl border border-red-500/20 bg-red-500/5 px-5 py-4 text-sm text-red-300">{error}</div> : null}

      <div className="grid gap-4 xl:grid-cols-3">
        <div className="rounded-2xl border border-border bg-card p-5">
          <div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Asset Sentiment</div>
          <div className={`mt-3 text-3xl font-bold ${sentimentColor(assetSentiment.sentiment_label)}`}>{formatSentiment(assetSentiment.average_sentiment)}</div>
          <div className="mt-2 text-sm text-muted-foreground">Coverage quality: <span className="font-semibold text-foreground">{describeCoverage(assetSentiment.coverage_status || activePagePayload?.coverage_status)}</span></div>
          <div className="mt-1 text-sm text-muted-foreground">{assetSentiment.matched_articles || 0} matched {activeModule === 'social' ? 'signal clusters' : 'items'}</div>
          {bufferedResults?.used ? (
            <div className="mt-1 text-sm text-amber-300">
              Showing the latest saved matches from the last {bufferedResults.fallback_lookback_hours}h because nothing newer matched yet.
            </div>
          ) : null}
        </div>

        <div className="rounded-2xl border border-border bg-card p-5">
          <div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Expected Impact</div>
          <div className={`mt-3 text-3xl font-bold ${impactColor(assetSentiment.average_raw_impact)}`}>
            {formatImpact(
              assetSentiment.average_raw_impact,
              assetSentiment.scoring_status,
            )}
          </div>
          <div className="mt-2 text-sm text-muted-foreground">
            {describeImpactMode(assetSentiment, activeAssetType)}
          </div>
          <div className="mt-1 text-sm text-muted-foreground">
            Predicted move ({describeMoveHorizon(activeAssetType)}):{' '}
            <span className="font-semibold text-foreground">
              {formatMovePercent(assetSentiment.average_expected_next_day_move, assetSentiment.calibration_status)}
            </span>
          </div>
          <div className="mt-1 text-sm text-muted-foreground">
            Predicted range
            {assetSentiment.prediction_interval_confidence_level !== null && assetSentiment.prediction_interval_confidence_level !== undefined
              ? ` (${Math.round(Number(assetSentiment.prediction_interval_confidence_level) * 100)}% band)`
              : ''}: <span className="font-semibold text-foreground">
              {formatMoveRange(
                assetSentiment.average_predicted_move_interval_low,
                assetSentiment.average_predicted_move_interval_high,
                assetSentiment.calibration_status,
              )}
            </span>
          </div>
          <div className="mt-1 text-sm text-muted-foreground">
            Prediction reliability:{' '}
            <span className="font-semibold text-foreground">
              {formatConfidencePercent(assetSentiment.average_prediction_reliability, assetSentiment.calibration_status)}
            </span>
          </div>
        </div>

        <div className="rounded-2xl border border-border bg-card p-5">
          <div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">{activeModule === 'government' ? 'Policy Backdrop' : activeModule === 'social' ? 'Attention Backdrop' : 'Market Backdrop'}</div>
          <div className={`mt-3 text-3xl font-bold ${sentimentColor(generalNewsSentiment.sentiment_label)}`}>{formatSentiment(generalNewsSentiment.average_sentiment)}</div>
          <div className="mt-2 text-sm text-muted-foreground">{generalNewsSentiment.article_count || 0} broad-context items</div>
          <div className="mt-1 text-sm text-muted-foreground">Latest saved article: <span className="font-semibold text-foreground">{formatLocalDateTime(activePagePayload?.latest_asset_article_at || activePagePayload?.latest_market_article_at) || 'Not available yet'}</span></div>
        </div>
      </div>

      {activeModule === 'government' ? (
        <div className="grid gap-4 xl:grid-cols-[0.92fr_1.08fr]">
          <div className="rounded-2xl border border-border bg-card p-5">
            <div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Global Policy Pool</div>
            <div className="mt-3 grid gap-3 sm:grid-cols-2">
              <div className="rounded-xl bg-background/60 px-3 py-3">
                <div className="text-xs text-muted-foreground">Countries in pool</div>
                <div className="mt-1 text-2xl font-semibold text-foreground">{moduleInsights.country_count || 0}</div>
              </div>
              <div className="rounded-xl bg-background/60 px-3 py-3">
                <div className="text-xs text-muted-foreground">Direct policy hits</div>
                <div className="mt-1 text-2xl font-semibold text-foreground">{moduleInsights.direct_policy_hits || 0}</div>
              </div>
            </div>
            <div className="mt-4 flex flex-wrap gap-2">
              {(moduleInsights.macro_countries || []).map((item) => (
                <span key={item.country_code} className="rounded-full bg-background px-3 py-1.5 text-xs font-semibold text-foreground">
                  {item.country_code} ({item.count})
                </span>
              ))}
            </div>
            <div className="mt-4 flex flex-wrap gap-2">
              {(moduleInsights.top_institutions || []).map((item) => (
                <span key={item.institution} className="rounded-full bg-secondary px-3 py-1.5 text-xs font-semibold text-secondary-foreground">
                  {item.institution} ({item.count})
                </span>
              ))}
              {!moduleInsights.top_institutions?.length ? <span className="text-sm text-muted-foreground">No government sources have been saved into the aggregate pool yet.</span> : null}
            </div>
          </div>
          <div className="rounded-2xl border border-border bg-card p-5">
            <div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Asset Transmission</div>
            <div className="mt-3 grid gap-3">
              {(moduleInsights.policy_lenses || []).map((lens, index) => (
                <div
                  key={`${lens.country_code || 'pool'}-${lens.metric_name || index}-${lens.title || 'lens'}`}
                  className={`rounded-xl border px-4 py-4 ${sentimentSurface(lens.sentiment_label)}`}
                >
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <div className="text-sm font-semibold text-foreground">{lens.country_name || lens.country_code || 'Government lens'}</div>
                      <div className="mt-1 text-xs text-muted-foreground">{formatMetricSnapshot(lens)}</div>
                    </div>
                    <div className={`text-sm font-semibold ${sentimentColor(lens.sentiment_label)}`}>
                      {lens.impact_score === null || lens.impact_score === undefined ? 'Pending' : formatImpact(lens.impact_score)}
                    </div>
                  </div>
                  <div className="mt-3 flex flex-wrap gap-2 text-xs">
                    <span className="rounded-full bg-background px-2.5 py-1 text-muted-foreground">{formatLensDirectness(lens.directness)}</span>
                    {lens.asset_impact_factor ? <span className="rounded-full bg-background px-2.5 py-1 text-muted-foreground">factor {Number(lens.asset_impact_factor).toFixed(2)}</span> : null}
                    {lens.metric_label ? <span className="rounded-full bg-background px-2.5 py-1 text-muted-foreground">{lens.metric_label}</span> : null}
                  </div>
                  <div className="mt-3 text-sm text-muted-foreground">
                    {lens.asset_effect || lens.analysis_note || 'Asset transmission is still being prepared for this policy lens.'}
                  </div>
                  {lens.published_at ? <div className="mt-3 text-xs text-muted-foreground">Saved at {formatLocalDateTime(lens.published_at) || 'Unknown time'}</div> : null}
                </div>
              ))}
              {!moduleInsights.policy_lenses?.length ? (
                <div className="rounded-xl border border-dashed border-border px-4 py-6 text-sm text-muted-foreground">
                  The aggregate government pool is ready, but asset-specific transmission cards are still waiting for enough scored government items for this asset.
                </div>
              ) : null}
            </div>
          </div>
        </div>
      ) : null}

      {activeModule === 'social' ? (
        <div className="grid gap-4 xl:grid-cols-[1fr_1fr]">
          <div className="rounded-2xl border border-border bg-card p-5">
            <div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Crowd Pulse</div>
            <div className="mt-3 grid gap-3 md:grid-cols-3">
              <div className="rounded-xl bg-background/60 px-3 py-3">
                <div className="text-xs text-muted-foreground">Post volume</div>
                <div className="mt-1 text-2xl font-semibold text-foreground">{moduleInsights.post_volume || 0}</div>
              </div>
              <div className="rounded-xl bg-background/60 px-3 py-3">
                <div className="text-xs text-muted-foreground">Attention pulse</div>
                <div className="mt-1 text-2xl font-semibold text-foreground">{moduleInsights.attention_pulse ? moduleInsights.attention_pulse.toFixed(2) : '0.00'}</div>
              </div>
              <div className="rounded-xl bg-background/60 px-3 py-3">
                <div className="text-xs text-muted-foreground">Engagement score</div>
                <div className="mt-1 text-2xl font-semibold text-foreground">{moduleInsights.engagement_score ? moduleInsights.engagement_score.toFixed(2) : '0.00'}</div>
              </div>
            </div>
            <div className="mt-4 flex flex-wrap gap-2">
              {(moduleInsights.top_platforms || []).map((item) => (
                <span key={item.platform} className="rounded-full bg-secondary px-3 py-1.5 text-xs font-semibold text-secondary-foreground">
                  {item.platform} ({item.count})
                </span>
              ))}
            </div>
          </div>
          <div className="rounded-2xl border border-border bg-card p-5">
            <div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Asset Word Cloud</div>
            <div className="mt-4 flex min-h-[180px] flex-wrap items-center gap-x-3 gap-y-4">
              {(moduleInsights.word_cloud || []).map((term) => (
                <span
                  key={term.text}
                  className="leading-none text-foreground transition-opacity"
                  style={{
                    fontSize: `${0.85 + (term.normalized_weight || 0) * 1.5}rem`,
                    opacity: 0.45 + (term.normalized_weight || 0) * 0.55,
                  }}
                >
                  {term.text}
                </span>
              ))}
              {!moduleInsights.word_cloud?.length ? <span className="text-sm text-muted-foreground">Not enough saved social clusters to build a word cloud yet.</span> : null}
            </div>
          </div>
        </div>
      ) : null}

      <div className="rounded-2xl border border-border bg-card p-5">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
          <div className="space-y-2">
              <div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Status</div>
              {bufferedResults?.used ? <div className="text-sm text-muted-foreground">Saved buffer mode: using the most recent stored asset matches from the last {bufferedResults.fallback_lookback_hours} hours while newer matching coverage is still sparse.</div> : null}
              <div className="text-sm text-muted-foreground">Auto refresh: <span className="font-semibold text-foreground">{describeAutoRefresh(autoRefreshInfo)}</span></div>
              {effectiveRefresh?.updated_at ? <div className="text-sm text-muted-foreground">Last refresh update: <span className="font-semibold text-foreground">{formatLocalDateTime(effectiveRefresh.updated_at)}</span></div> : null}
          </div>
        </div>
      </div>

      <div className="rounded-2xl border border-border bg-card p-5">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div className="text-sm font-semibold text-foreground">Sources</div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => setSourceFilter('all')}
              className={`rounded-full px-3 py-1.5 text-sm font-semibold transition ${sourceFilter === 'all' ? 'bg-primary text-primary-foreground' : 'bg-muted text-muted-foreground hover:bg-muted/80'}`}
            >
              Show all ({activeFeed.length})
            </button>
            {sourceOptions.map((item) => (
              <button
                key={item.source}
                type="button"
                onClick={() => setSourceFilter(item.source)}
                className={`rounded-full px-3 py-1.5 text-sm font-semibold transition ${sourceFilter === item.source ? 'bg-primary text-primary-foreground' : 'bg-muted text-muted-foreground hover:bg-muted/80'}`}
              >
                {item.source} ({item.count})
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="rounded-2xl border border-border bg-card p-5">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div className="space-y-1 text-sm text-muted-foreground">
            <div className="font-semibold text-foreground">{feedWindowLabel}</div>
            <div>
              {feedVisibleCount} primary matches
              {feedSuppressedCount ? ` · ${feedSuppressedCount} review-only articles moved to the bottom with filter reasons` : ''}
            </div>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setFeedPage((current) => Math.max(1, current - 1))}
              disabled={feedPage <= 1}
              className="rounded-xl border border-border bg-background px-3 py-2 text-sm font-semibold text-foreground hover:bg-muted disabled:cursor-not-allowed disabled:opacity-50"
            >
              Previous
            </button>
            <div className="min-w-[92px] text-center text-sm font-semibold text-foreground">
              Page {totalFeedPages ? feedPage : 0} / {totalFeedPages}
            </div>
            <button
              type="button"
              onClick={() => setFeedPage((current) => Math.min(totalFeedPages, current + 1))}
              disabled={feedPage >= totalFeedPages}
              className="rounded-xl border border-border bg-background px-3 py-2 text-sm font-semibold text-foreground hover:bg-muted disabled:cursor-not-allowed disabled:opacity-50"
            >
              Next
            </button>
          </div>
        </div>
      </div>

          <MessageFeed
            items={paginatedNewsFeed}
            loading={loading && !activeFeed.length}
            buffering={buffering || isRefreshActive}
            feedTitle={activeModule === 'government' ? 'Government Macro Feed' : activeModule === 'social' ? 'Social Feed' : 'News Feed'}
            emptyText={sourceFilter === 'all'
              ? `No saved ${activeModule === 'news' ? 'news' : activeModule === 'government' ? 'government macro items' : 'social signals'} are available for this asset yet.`
              : `No saved ${activeModule === 'news' ? 'news' : activeModule === 'government' ? 'government macro items' : 'social signals'} from ${sourceFilter} are available for this asset yet.`}
            selectedAssetType={activeAssetType}
          />
    </div>
  );

  const renderCenter = () => {
    if (loading && !activePagePayload) {
      return (
        <div className="rounded-[1.6rem] border border-white/10 bg-black/35 p-8 shadow-[0_24px_80px_rgba(0,0,0,0.42)]">
          <div className="flex items-center gap-3 text-sm font-semibold text-slate-400">
            <LoaderCircle className="h-4 w-4 animate-spin text-teal-300" />
            Loading saved Message Intelligence results...
          </div>
          <div className="mt-5 grid gap-4 xl:grid-cols-3">
            {[0, 1, 2].map((item) => <div key={item} className="h-28 animate-pulse rounded-2xl bg-white/[0.055]" />)}
          </div>
        </div>
      );
    }
    if (error && !activePagePayload) return <div className="rounded-[1.35rem] border border-red-500/20 bg-red-500/8 p-8 text-sm font-semibold text-red-200">{error}</div>;
    if (messageType === 'all') return renderNeoAllPanel();
    return renderNeoModulePanel();
  };

  return (
    <div className="relative min-h-screen overflow-hidden bg-[#05070a] pt-[5.1rem] text-slate-100">
      <div className="pointer-events-none absolute inset-0">
        <div className="absolute inset-0 bg-[radial-gradient(circle_at_13%_12%,rgba(20,184,166,0.18),transparent_32%),radial-gradient(circle_at_82%_6%,rgba(250,204,21,0.12),transparent_26%),linear-gradient(180deg,rgba(2,6,23,0.1),rgba(2,6,23,0.94))]" />
        <div className="absolute inset-0 opacity-[0.12] [background-image:linear-gradient(rgba(148,163,184,0.22)_1px,transparent_1px),linear-gradient(90deg,rgba(148,163,184,0.22)_1px,transparent_1px)] [background-size:64px_64px]" />
      </div>

      <div className="relative mx-auto w-full max-w-[2020px] px-4 pb-8 pt-4 xl:px-5 2xl:px-6">
        <div className="mb-4 flex flex-col gap-3 rounded-[1.35rem] border border-white/10 bg-black/35 px-4 py-3 shadow-[0_20px_70px_rgba(0,0,0,0.38)] backdrop-blur-xl lg:flex-row lg:items-center lg:justify-between">
          <div className="flex min-w-0 items-center gap-4">
            <div className={`grid h-12 w-12 shrink-0 place-items-center rounded-2xl border ${activeModuleMeta.ring}`}>
              <activeModuleMeta.Icon className="h-5 w-5" />
            </div>
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2 text-[10px] font-black uppercase tracking-[0.22em] text-slate-500">
                <span>Message Intelligence</span>
                <span className="h-1 w-1 rounded-full bg-teal-300" />
                <span>{activeModuleMeta.label}</span>
              </div>
              <div className="mt-1 flex flex-wrap items-baseline gap-x-3 gap-y-1">
                <div className="truncate text-2xl font-black leading-tight text-white">{currentAssetName}</div>
                <div className="rounded-full border border-white/10 bg-white/[0.06] px-2.5 py-1 text-[11px] font-black text-slate-300">
                  {currentAssetTicker} / {currentAssetCategory}
                </div>
                {customAsset ? <div className="rounded-full border border-teal-300/25 bg-teal-300/10 px-2.5 py-1 text-[11px] font-black text-teal-100">Direct search</div> : null}
              </div>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {effectiveRefresh?.status
              && effectiveRefresh?.status !== 'idle'
              && effectiveRefresh?.status !== 'waiting_for_window'
              && (isRefreshActive || !ACTIVE_REFRESH_STATES.has(effectiveRefresh.status)) ? (
              <div className="inline-flex items-center gap-2 rounded-xl border border-sky-400/20 bg-sky-400/10 px-3 py-2 text-xs font-black text-sky-100">
                <span className={`h-2 w-2 rounded-full bg-sky-300 ${isRefreshActive ? 'animate-pulse' : ''}`} />
                <span>{refreshStatusLabel}</span>
                {effectiveRefresh.age_seconds ? <span className="text-sky-200/70">{formatRefreshAge(effectiveRefresh.age_seconds)}</span> : null}
              </div>
            ) : null}
            <button
              type="button"
              onClick={() => requestLatestNews(true)}
              disabled={refreshing}
              className="inline-flex items-center gap-2 rounded-xl border border-teal-300/25 bg-teal-300/10 px-4 py-2.5 text-xs font-black text-teal-50 transition hover:border-teal-200/45 hover:bg-teal-300/16 disabled:cursor-not-allowed disabled:opacity-60"
            >
              <RefreshCw className={`h-4 w-4 ${refreshing ? 'animate-spin' : ''}`} />
              Refresh
            </button>
          </div>
        </div>

        <div className="grid gap-4 xl:grid-cols-[255px_minmax(0,1fr)_370px] 2xl:grid-cols-[272px_minmax(0,1fr)_390px]">
          <aside className="order-2 space-y-4 xl:sticky xl:top-[5.8rem] xl:order-1 xl:self-start">
            {renderModuleRail()}
            <div className="rounded-[1.35rem] border border-white/10 bg-black/30 p-4">
              <div className="flex items-center gap-2 text-[10px] font-black uppercase tracking-[0.22em] text-slate-500">
                <Gauge className="h-3.5 w-3.5" />
                Active Read
              </div>
              <div className="mt-3 text-lg font-black text-white">{activeModuleCard?.label || activeModuleMeta.label}</div>
              <p className="mt-2 text-xs font-semibold leading-5 text-slate-500">
                {activeModuleCard?.lead || activeModuleMeta.description}
              </p>
              <div className="mt-4 grid grid-cols-2 gap-2 text-xs">
                {activeReadMetrics.map((metric) => (
                  <div key={metric.label} className="rounded-xl border border-white/10 bg-white/[0.035] p-3">
                    <div className="font-black text-slate-500">{metric.label}</div>
                    <div className="mt-1 text-xl font-black text-white">{metric.value}</div>
                  </div>
                ))}
              </div>
            </div>
          </aside>

          <section className="order-1 min-w-0 xl:order-2">{renderCenter()}</section>

          <aside className="order-3 space-y-4 xl:sticky xl:top-[5.8rem] xl:max-h-[calc(100vh-6.4rem)] xl:self-start xl:overflow-y-auto xl:pr-1">
            <div className="rounded-[1.35rem] border border-white/10 bg-black/35 shadow-[0_24px_80px_rgba(0,0,0,0.38)] backdrop-blur-xl [&_*]:border-white/10 [&_.bg-card]:bg-transparent">
              <MessageAssetQuickSearch
                activeAsset={customAsset}
                resolvedAsset={activeResolvedCustomAsset}
                isUsingCustomAsset={Boolean(customAsset)}
                onSelectAsset={handleDirectAssetSelect}
                onClearCustomAsset={clearCustomAsset}
              />
            </div>

            <div className="overflow-hidden rounded-[1.35rem] border border-white/10 bg-black/35 backdrop-blur-xl">
              <div className="flex items-center justify-between gap-3 border-b border-white/10 px-4 py-3">
                <div>
                  <div className="text-[10px] font-black uppercase tracking-[0.22em] text-slate-500">Watchlist</div>
                  <div className="mt-1 text-sm font-black text-white">{assets.length || 0} tracked assets</div>
                </div>
                <Target className="h-4 w-4 text-teal-200" />
              </div>
              <div className="max-h-[360px] overflow-y-auto p-3">
                <PreferenceTable onAssetSelect={handleWatchlistSelect} selectedAsset={selectedAsset} onAssetsChange={handleWatchlistAssetsChange} openOnHover={false} />
              </div>
            </div>

            <div className="overflow-hidden rounded-[1.35rem] border border-white/10 bg-black/35 backdrop-blur-xl">
              <div className="flex items-center justify-between gap-3 border-b border-white/10 px-4 py-3">
                <div>
                  <div className="text-[10px] font-black uppercase tracking-[0.22em] text-slate-500">Market Context</div>
                  <div className="mt-1 text-sm font-black text-white">{deferredSummaryAsset?.ticker || 'MARKET'} summary</div>
                </div>
                <BarChart3 className="h-4 w-4 text-amber-200" />
              </div>
              <div className="max-h-[420px] overflow-y-auto p-4">
                <MarketSummary selectedAsset={deferredSummaryAsset} />
              </div>
            </div>

            <div className="rounded-[1.35rem] border border-white/10 bg-black/35 p-4 backdrop-blur-xl">
              <div className="flex items-center gap-2 text-[10px] font-black uppercase tracking-[0.22em] text-slate-500">
                <Sparkles className="h-3.5 w-3.5 text-teal-200" />
                Operating Notes
              </div>
              <div className="mt-3 space-y-2 text-xs font-semibold leading-5 text-slate-500">
                <div className="rounded-xl border border-white/10 bg-white/[0.035] p-3">
                  Empty matches are treated as "not enough news" instead of false zero signals.
                </div>
                <div className="rounded-xl border border-white/10 bg-white/[0.035] p-3">
                  Saved results stay visible while refresh jobs run in the background.
                </div>
                {autoRefreshInfo?.next_window_at ? (
                  <div className="rounded-xl border border-white/10 bg-white/[0.035] p-3">
                    Next auto window: <span className="text-slate-200">{formatLocalDateTime(autoRefreshInfo.next_window_at)}</span>
                  </div>
                ) : null}
                {!assets.length ? (
                  <div className="rounded-xl border border-white/10 bg-white/[0.035] p-3">
                    Your watchlist is empty, so the page is using the General Market baseline.
                  </div>
                ) : null}
              </div>
            </div>
          </aside>
        </div>
      </div>
    </div>
  );

  return (
    <div className="mx-auto w-full max-w-[1960px] px-4 py-10 xl:px-6 2xl:px-8">
      <div className="mb-8 flex flex-col gap-3 lg:flex-row lg:items-end lg:justify-between">
        <div>
          <div className="text-xs font-semibold uppercase tracking-[0.24em] text-muted-foreground">Analysis</div>
          <h1 className="mt-2 text-3xl font-bold text-foreground">Message Intelligence</h1>
        </div>
        <div className="flex flex-wrap items-center gap-3">
            {effectiveRefresh?.status
              && effectiveRefresh?.status !== 'idle'
              && effectiveRefresh?.status !== 'waiting_for_window'
              && (isRefreshActive || !ACTIVE_REFRESH_STATES.has(effectiveRefresh.status)) ? (
              <div className="inline-flex items-center gap-2 rounded-xl border border-blue-500/20 bg-blue-500/10 px-3 py-2 text-sm text-blue-100">
                <span className={`h-2.5 w-2.5 rounded-full bg-blue-300 ${isRefreshActive ? 'animate-pulse' : ''}`} />
                <span className="font-semibold">
                  {isRefreshActive ? 'Updating coverage' : effectiveRefresh.status === 'no_new_messages' ? 'No new messages' : effectiveRefresh.status === 'updated' ? 'Refresh complete' : `Refresh ${effectiveRefresh.status}`}
                </span>
                {effectiveRefresh.age_seconds ? <span className="text-blue-200/80">{formatRefreshAge(effectiveRefresh.age_seconds)}</span> : null}
              </div>
          ) : null}
          <button
            type="button"
            onClick={() => requestLatestNews(true)}
            disabled={refreshing}
            className="inline-flex items-center gap-2 self-start rounded-xl border border-border bg-card px-4 py-2.5 text-sm font-semibold text-foreground hover:bg-muted disabled:cursor-not-allowed disabled:opacity-60"
          >
            <RefreshCw className={`h-4 w-4 ${refreshing ? 'animate-spin' : ''}`} />
            Refresh now
          </button>
        </div>
      </div>

      <div className="grid gap-6 xl:grid-cols-[200px_minmax(0,1fr)_360px] 2xl:grid-cols-[220px_minmax(0,1fr)_380px]">
        <aside className="rounded-2xl border border-border bg-card p-4">
          <div className="mb-4 text-xs font-semibold uppercase tracking-[0.2em] text-muted-foreground">Message Type</div>
          <div className="space-y-2">
            {MESSAGE_TYPES.map(({ key, label, icon: Icon }) => (
              <button
                key={key}
                type="button"
                onClick={() => setMessageType(key)}
                className={`flex w-full items-center gap-3 rounded-xl px-4 py-3 text-left text-sm font-semibold transition ${messageType === key ? 'bg-primary text-primary-foreground' : 'bg-background text-foreground hover:bg-muted'}`}
              >
                <Icon className="h-4 w-4" />
                {label}
              </button>
            ))}
          </div>
        </aside>

        <section className="min-w-0">{renderCenter()}</section>

        <aside className="space-y-5">
          <MessageAssetQuickSearch
            activeAsset={customAsset}
            resolvedAsset={activeResolvedCustomAsset}
            isUsingCustomAsset={Boolean(customAsset)}
            onSelectAsset={handleDirectAssetSelect}
            onClearCustomAsset={clearCustomAsset}
          />

          <div className="rounded-2xl border border-border bg-card">
            <div className="border-b border-border px-4 py-3">
              <div className="text-xs font-semibold uppercase tracking-[0.2em] text-muted-foreground">Asset Selector</div>
            </div>
            <div className="p-3">
              <PreferenceTable onAssetSelect={handleWatchlistSelect} selectedAsset={selectedAsset} onAssetsChange={handleWatchlistAssetsChange} openOnHover={false} />
            </div>
          </div>

          <div className="rounded-2xl border border-border bg-card overflow-hidden flex flex-col">
            <div className="px-4 py-3 border-b border-border bg-muted/30">
              <h3 className="text-sm font-semibold text-foreground">Summary</h3>
            </div>
            <div className="flex-1 overflow-y-auto p-4">
              <MarketSummary selectedAsset={deferredSummaryAsset} />
            </div>
          </div>

          <div className="hidden rounded-2xl border border-border bg-card p-5">
            <div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Current Selection</div>
            <div className="mt-3 text-xl font-semibold text-foreground">{summaryAsset?.name || 'General Market'}</div>
            <div className="mt-1 text-sm text-muted-foreground">{summaryAsset?.ticker || 'MARKET'} - {(summaryAsset?.category || 'market').toUpperCase()}</div>
            <div className="mt-4 text-sm leading-6 text-muted-foreground">This page keeps empty matches as “not enough news” rather than showing a misleading zero. Saved results stay visible while refresh jobs run in the background.</div>
            {activePagePayload?.latest_asset_article_at ? <div className="mt-3 rounded-xl bg-blue-500/5 px-3 py-2 text-sm text-muted-foreground">Latest saved article: <span className="font-semibold text-foreground">{formatLocalDateTime(activePagePayload.latest_asset_article_at)}</span></div> : null}
            {autoRefreshInfo?.next_window_at ? <div className="mt-3 rounded-xl bg-blue-500/5 px-3 py-2 text-sm text-muted-foreground">Next automatic refresh window: <span className="font-semibold text-foreground">{formatLocalDateTime(autoRefreshInfo.next_window_at)}</span></div> : null}
            {!assets.length ? <div className="mt-3 rounded-xl bg-blue-500/5 px-3 py-2 text-sm text-muted-foreground">Your watchlist is currently empty, so this page is temporarily using the General Market baseline.</div> : null}
          </div>
        </aside>
      </div>
    </div>
  );
}
