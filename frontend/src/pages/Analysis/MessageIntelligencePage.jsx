import React, { startTransition, useCallback, useDeferredValue, useEffect, useMemo, useRef, useState } from 'react';
import { Activity, Landmark, Layers3, LoaderCircle, MessageSquare, Newspaper, RefreshCw } from 'lucide-react';
import { useNavigate, useSearchParams } from 'react-router-dom';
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

export default function MessageIntelligencePage() {
  const { user } = useAuth();
  const navigate = useNavigate();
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
  const activeModule = messageType === 'all' ? 'news' : messageType;
  const isRefreshActive = refreshing || ACTIVE_REFRESH_STATES.has(autoRefreshInfo?.status) || ACTIVE_REFRESH_STATES.has(refreshInfo?.status);
  const urlFocusKey = useMemo(() => {
    const requestedFocus = String(searchParams.get('focus') || '').toLowerCase();
    return MESSAGE_TYPES.some((item) => item.key === requestedFocus) ? requestedFocus : null;
  }, [searchParams]);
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
    if (urlFocusKey && urlFocusKey !== messageType) {
      setMessageType(urlFocusKey);
    }
  }, [messageType, urlFocusKey]);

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

    if (!loadedCount && firstError) {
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
        const responses = await loadAllModulePages({ autoRefresh: true });
        const modulesToPoll = ['news', 'government', 'social'];
        for (const module of modulesToPoll) {
          const response = responses?.[module];
          const nextRefreshStatus = response?.refresh?.status;
          const nextAutoRefreshStatus = response?.auto_refresh?.status;
          if (!cancelled && (ACTIVE_REFRESH_STATES.has(nextRefreshStatus) || ACTIVE_REFRESH_STATES.has(nextAutoRefreshStatus))) {
            const token = ++refreshTokenRef.current;
            setRefreshing(true);
            await pollRefresh(module, { ...mapAssetQuery(activeAsset), lookback_hours: MESSAGE_LOOKBACK_HOURS }, token, false);
          }
        }
      } else {
        const response = await loadModulePage(activeModule, { autoRefresh: true });
        const nextRefreshStatus = response?.refresh?.status;
        const nextAutoRefreshStatus = response?.auto_refresh?.status;
        if (!cancelled && (ACTIVE_REFRESH_STATES.has(nextRefreshStatus) || ACTIVE_REFRESH_STATES.has(nextAutoRefreshStatus))) {
          const token = ++refreshTokenRef.current;
          setRefreshing(true);
          await pollRefresh(activeModule, { ...mapAssetQuery(activeAsset), lookback_hours: MESSAGE_LOOKBACK_HOURS }, token, false);
        }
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
  }, [activeAsset?.category, activeAsset?.name, activeAsset?.ticker, activeModule, loadAllModulePages, loadModulePage, messageType, pollRefresh]);

  const handleWatchlistAssetsChange = useCallback((nextAssets) => setAssets(nextAssets || []), []);
  const governmentPage = governmentSummary || GOVERNMENT_STUB;
  const socialPage = socialSummary || SOCIAL_STUB;
  const activePagePayload = activeModule === 'government' ? governmentPage : activeModule === 'social' ? socialPage : newsSummary;
  const activeFeed = activePagePayload?.items || newsFeed;
  const assetSentiment = activePagePayload?.summary?.asset_sentiment || {};
  const generalNewsSentiment = activePagePayload?.summary?.general_news_sentiment || {};
  const moduleInsights = activePagePayload?.summary?.module_insights || {};
  const moduleStatuses = newsSummary?.modules || activePagePayload?.modules || {};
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

  const renderBanner = () => {
    if (!banner && !isRefreshActive) return null;
    const currentBanner = banner || {
      tone: 'info',
      title: 'Fetching latest information',
      text: 'Saved analysis stays visible while fresher coverage is loading.',
      spinning: true,
    };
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
          <button type="button" onClick={() => navigate('/analysis/messages/pipeline')} className="inline-flex items-center gap-2 rounded-xl border border-border bg-background px-3 py-2 text-sm font-semibold text-foreground hover:bg-muted">
            <Activity className="h-4 w-4" />
            Pipeline Status
          </button>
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
        <div className="rounded-2xl border border-border bg-card p-8">
          <div className="flex items-center gap-3 text-sm text-muted-foreground">
            <LoaderCircle className="h-4 w-4 animate-spin text-primary" />
            Loading saved Message Intelligence results...
          </div>
          <div className="mt-5 grid gap-4 xl:grid-cols-3">
            {[0, 1, 2].map((item) => <div key={item} className="h-28 animate-pulse rounded-2xl bg-muted/50" />)}
          </div>
        </div>
      );
    }
    if (error && !activePagePayload) return <div className="rounded-2xl border border-red-500/20 bg-red-500/5 p-8 text-sm text-red-300">{error}</div>;
    if (messageType === 'all') return renderAllPanel();
    return renderNewsPanel();
  };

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
              <PreferenceTable onAssetSelect={handleWatchlistSelect} selectedAsset={selectedAsset} onAssetsChange={handleWatchlistAssetsChange} />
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
