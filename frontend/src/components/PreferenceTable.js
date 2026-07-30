import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Search, Coins, Building2, DollarSign, Trophy, Plus, X } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { apiService } from '../services/api';

const CATEGORY_CONFIG = {
  crypto: { label: 'Crypto', icon: Coins, color: 'text-yellow-500 bg-yellow-500/10' },
  stock: { label: 'Stocks', icon: Building2, color: 'text-blue-500 bg-blue-500/10' },
  forex: { label: 'Forex', icon: DollarSign, color: 'text-green-500 bg-green-500/10' },
  futures: { label: 'Futures', icon: Trophy, color: 'text-orange-500 bg-orange-500/10' },
};

const HOT_ASSET_SEEDS = {
  crypto: [
    { ticker: 'BTC', name: 'Bitcoin', category: 'crypto' },
    { ticker: 'ETH', name: 'Ethereum', category: 'crypto' },
    { ticker: 'SOL', name: 'Solana', category: 'crypto' },
    { ticker: 'XRP', name: 'XRP', category: 'crypto' },
    { ticker: 'DOGE', name: 'Dogecoin', category: 'crypto' },
  ],
  stock: [
    { ticker: 'AAPL', name: 'Apple Inc.', category: 'stock' },
    { ticker: 'MSFT', name: 'Microsoft Corporation', category: 'stock' },
    { ticker: 'NVDA', name: 'NVIDIA Corporation', category: 'stock' },
    { ticker: 'AMZN', name: 'Amazon.com Inc.', category: 'stock' },
    { ticker: 'TSLA', name: 'Tesla Inc.', category: 'stock' },
  ],
  forex: [
    { ticker: 'EUR/USD', name: 'Euro / U.S. Dollar', category: 'forex' },
    { ticker: 'USD/CAD', name: 'U.S. Dollar / Canadian Dollar', category: 'forex' },
    { ticker: 'USD/JPY', name: 'U.S. Dollar / Japanese Yen', category: 'forex' },
    { ticker: 'GBP/USD', name: 'British Pound / U.S. Dollar', category: 'forex' },
    { ticker: 'AUD/USD', name: 'Australian Dollar / U.S. Dollar', category: 'forex' },
  ],
  futures: [
    { ticker: 'XAU/USD', name: 'Gold Futures', category: 'futures' },
  ],
};

const getWatchlistCacheKey = (username) => `watchlist_assets:${username}`;

const normalizeAsset = (asset) => ({
  crypto_id: asset?.crypto_id ?? null,
  ticker: asset?.ticker || asset?.symbol || '',
  name: asset?.name || asset?.ticker || asset?.symbol || 'Unknown Asset',
  category: (asset?.category || 'crypto').toLowerCase(),
  selected_at: asset?.selected_at || null,
  last_updated_at: asset?.last_updated_at || null,
  reference_is_active: asset?.reference_is_active ?? true,
});

const getAssetKey = (asset) => `${(asset?.category || '').toLowerCase()}::${(asset?.ticker || '').toUpperCase()}`;

const sameAsset = (left, right) => {
  if (!left || !right) return false;
  if (left.crypto_id && right.crypto_id) return left.crypto_id === right.crypto_id;
  return getAssetKey(left) === getAssetKey(right);
};

const dedupeAssets = (assets) => {
  const deduped = new Map();
  for (const rawAsset of assets || []) {
    const asset = normalizeAsset(rawAsset);
    const key = getAssetKey(asset);
    if (!asset.ticker || deduped.has(key) && !asset.crypto_id) continue;
    deduped.set(key, asset);
  }
  return Array.from(deduped.values());
};

const flattenPreferenceCatalog = (response) => {
  const groups = response?.assets || {};
  return dedupeAssets([
    ...(groups.cryptocurrencies || []).map((asset) => ({ ...asset, ticker: asset.symbol || asset.ticker, category: 'crypto' })),
    ...(groups.us_stocks || []).map((asset) => ({ ...asset, ticker: asset.symbol || asset.ticker, category: 'stock' })),
    ...(groups.forex_pairs || []).map((asset) => ({ ...asset, ticker: asset.symbol || asset.ticker, category: 'forex' })),
    ...(groups.metal_futures || []).map((asset) => ({ ...asset, ticker: asset.symbol || asset.ticker, category: 'futures' })),
  ]);
};

const getCategoryColor = (category) => CATEGORY_CONFIG[category]?.color || 'text-gray-500 bg-gray-500/10';
const getCategoryIcon = (category) => CATEGORY_CONFIG[category]?.icon || Coins;
const categoryList = ['crypto', 'stock', 'forex', 'futures'];

const PreferenceTable = ({
  onAssetSelect,
  selectedAsset,
  assetsOverride = null,
  onAssetsChange = null,
  allowManage = null,
  openOnHover = true,
  maxAssets = null,
}) => {
  const { user } = useAuth();
  // Anonymous visitors share the demo 'guest' workspace (full functionality).
  const workspaceUsername = user?.username || 'guest';
  const navigate = useNavigate();
  const isManaged = allowManage ?? assetsOverride === null;

  const [assetData, setAssetData] = useState([]);
  const [catalogAssets, setCatalogAssets] = useState([]);
  const [remoteResults, setRemoteResults] = useState([]);
  const [loading, setLoading] = useState(true);
  const [searching, setSearching] = useState(false);
  const [searchTerm, setSearchTerm] = useState('');
  const [pickerOpen, setPickerOpen] = useState(false);
  const [activeCategory, setActiveCategory] = useState('crypto');
  const [mutatingKey, setMutatingKey] = useState(null);
  const assetDataRef = useRef([]);
  const pendingAddsRef = useRef(new Set());
  const pickerContainerRef = useRef(null);
  const pickerCloseTimerRef = useRef(null);

  useEffect(() => {
    assetDataRef.current = assetData;
  }, [assetData]);

  useEffect(() => {
    if (Array.isArray(assetsOverride)) {
      const normalized = dedupeAssets(assetsOverride);
      assetDataRef.current = normalized;
      setAssetData(normalized);
      setLoading(false);
      return;
    }

    if (!workspaceUsername) {
      setAssetData([]);
      setLoading(false);
      return;
    }

    let cancelled = false;
    const cacheKey = getWatchlistCacheKey(workspaceUsername);

    const hydrate = async () => {
      setLoading(true);

      try {
        const cached = localStorage.getItem(cacheKey);
        if (cached && !cancelled) {
          const normalized = dedupeAssets(JSON.parse(cached));
          assetDataRef.current = normalized;
          setAssetData(normalized);
          onAssetsChange?.(normalized);
        }
      } catch (error) {
        console.warn('Failed to hydrate watchlist cache:', error);
      }

      try {
        const response = await apiService.getUserPreferenceAssets(workspaceUsername);
        if (cancelled) return;
        const normalized = dedupeAssets(response.assets || []);
        assetDataRef.current = normalized;
        setAssetData(normalized);
        localStorage.setItem(cacheKey, JSON.stringify(normalized));
        onAssetsChange?.(normalized);
      } catch (error) {
        if (!cancelled) {
          console.error('Error fetching preference assets:', error);
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    };

    hydrate();
    return () => {
      cancelled = true;
    };
  }, [assetsOverride, onAssetsChange, workspaceUsername]);

  useEffect(() => {
    if (!isManaged) return;
    let cancelled = false;

    const loadCatalog = async () => {
      try {
        const response = await apiService.getPreferenceList();
        if (!cancelled) {
          setCatalogAssets(flattenPreferenceCatalog(response));
        }
      } catch (error) {
        if (!cancelled) {
          console.warn('Preference catalog unavailable:', error);
        }
      }
    };

    loadCatalog();
    return () => {
      cancelled = true;
    };
  }, [isManaged]);

  useEffect(() => {
    if (!isManaged) return;
    const query = searchTerm.trim();
    if (!query) {
      setRemoteResults([]);
      setSearching(false);
      return;
    }

    let cancelled = false;
    const timer = setTimeout(async () => {
      try {
        setSearching(true);
        const response = await apiService.searchWatchlistAssets(query, 20, activeCategory);
        if (!cancelled) {
          setRemoteResults(dedupeAssets(response.assets || []));
        }
      } catch (error) {
        if (!cancelled) {
          setRemoteResults([]);
          console.warn('Watchlist asset search failed:', error);
        }
      } finally {
        if (!cancelled) {
          setSearching(false);
        }
      }
    }, 250);

    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [activeCategory, isManaged, searchTerm]);

  const clearPickerCloseTimer = useCallback(() => {
    if (pickerCloseTimerRef.current) {
      clearTimeout(pickerCloseTimerRef.current);
      pickerCloseTimerRef.current = null;
    }
  }, []);

  const openPicker = useCallback(() => {
    if (!isManaged) return;
    clearPickerCloseTimer();
    setPickerOpen(true);
  }, [clearPickerCloseTimer, isManaged]);

  const closePicker = useCallback(() => {
    clearPickerCloseTimer();
    setPickerOpen(false);
  }, [clearPickerCloseTimer]);

  const schedulePickerClose = useCallback(() => {
    if (!isManaged) return;
    clearPickerCloseTimer();
    pickerCloseTimerRef.current = setTimeout(() => {
      setPickerOpen(false);
    }, 120);
  }, [clearPickerCloseTimer, isManaged]);

  useEffect(() => () => clearPickerCloseTimer(), [clearPickerCloseTimer]);

  useEffect(() => {
    if (!pickerOpen) return undefined;

    const handlePointerDown = (event) => {
      if (!pickerContainerRef.current?.contains(event.target)) {
        closePicker();
      }
    };

    document.addEventListener('mousedown', handlePointerDown);
    return () => {
      document.removeEventListener('mousedown', handlePointerDown);
    };
  }, [closePicker, pickerOpen]);

  const hotAssets = useMemo(
    () => dedupeAssets(categoryList.flatMap((category) => HOT_ASSET_SEEDS[category] || [])),
    []
  );

  const watchlistKeys = useMemo(() => new Set(assetData.map(getAssetKey)), [assetData]);
  const limitReached = Number.isFinite(maxAssets) && assetData.length >= maxAssets;

  const pickerAssets = useMemo(() => {
    const query = searchTerm.trim().toLowerCase();
    const merged = dedupeAssets([...hotAssets, ...catalogAssets, ...assetData, ...remoteResults]);
    const byCategory = merged.filter((asset) => asset.category === activeCategory);
    if (!query) {
      return byCategory.slice(0, 10);
    }
    return byCategory.filter((asset) => {
      const haystack = `${asset.name} ${asset.ticker} ${asset.category}`.toLowerCase();
      return haystack.includes(query);
    }).slice(0, 20);
  }, [activeCategory, assetData, catalogAssets, hotAssets, remoteResults, searchTerm]);

  const filteredWatchlist = useMemo(() => {
    if (isManaged) return dedupeAssets(assetData);
    const query = searchTerm.trim().toLowerCase();
    if (!query) return dedupeAssets(assetData);
    return dedupeAssets(assetData).filter((asset) => {
      const haystack = `${asset.name} ${asset.ticker} ${asset.category}`.toLowerCase();
      return haystack.includes(query);
    });
  }, [assetData, isManaged, searchTerm]);

  const syncAssetData = (nextAssetsOrUpdater) => {
    const currentAssets = assetDataRef.current;
    const nextAssets = typeof nextAssetsOrUpdater === 'function'
      ? nextAssetsOrUpdater(currentAssets)
      : nextAssetsOrUpdater;
    const normalized = dedupeAssets(nextAssets);
    assetDataRef.current = normalized;
    setAssetData(normalized);
    if (workspaceUsername && isManaged) {
      localStorage.setItem(getWatchlistCacheKey(workspaceUsername), JSON.stringify(normalized));
    }
    onAssetsChange?.(normalized);
  };

  const handleRowClick = (asset) => {
    if (onAssetSelect) {
      onAssetSelect(asset);
      return;
    }

    const marketMap = {
      crypto: 'crypto',
      stock: 'stock',
      forex: 'forex',
      futures: 'forex',
    };
    const market = marketMap[asset.category] || 'crypto';
    navigate(`/analysis/ticker?symbol=${asset.ticker}&name=${encodeURIComponent(asset.name)}&market=${market}`);
  };

  const handleAddAsset = async (asset) => {
    if (!workspaceUsername || !isManaged) return;
    const normalized = normalizeAsset(asset);
    const key = getAssetKey(normalized);
    if (limitReached && !watchlistKeys.has(key)) return;
    if (pendingAddsRef.current.has(key) || assetDataRef.current.some((item) => sameAsset(item, normalized))) {
      return;
    }

    pendingAddsRef.current.add(key);
    setMutatingKey(key);
    syncAssetData((current) => [normalized, ...current]);
    onAssetSelect?.(normalized);
    setSearchTerm('');
    setPickerOpen(false);
    setRemoteResults([]);

    try {
      const response = await apiService.addWatchlistAsset(workspaceUsername, {
        ticker: normalized.ticker,
        category: normalized.category,
        name: normalized.name,
      });
      const addedAsset = normalizeAsset(response?.asset || normalized);
      syncAssetData((current) => [
        addedAsset,
        ...current.filter((item) => !sameAsset(item, normalized)),
      ]);
      onAssetSelect?.(addedAsset);
    } catch (error) {
      syncAssetData((current) => current.filter((item) => !sameAsset(item, normalized)));
      console.error('Failed to add watchlist asset:', error);
    } finally {
      pendingAddsRef.current.delete(key);
      setMutatingKey(null);
    }
  };

  const handleRemoveAsset = async (asset, event) => {
    event?.stopPropagation?.();
    if (!workspaceUsername || !isManaged) return;
    const normalized = normalizeAsset(asset);
    const key = getAssetKey(normalized);
    setMutatingKey(key);
    try {
      await apiService.removeWatchlistAsset(workspaceUsername, {
        ticker: normalized.ticker,
        category: normalized.category,
        name: normalized.name,
      });
      const nextAssets = assetDataRef.current.filter((item) => !sameAsset(item, normalized));
      syncAssetData(nextAssets);
      if (selectedAsset && sameAsset(selectedAsset, normalized)) {
        onAssetSelect?.(nextAssets[0] || null);
      }
    } catch (error) {
      console.error('Failed to remove watchlist asset:', error);
    } finally {
      setMutatingKey(null);
    }
  };

  if (loading) {
    return (
      <motion.div
        className="flex min-h-[240px] flex-col items-center justify-center space-y-4"
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
      >
        <div className="h-10 w-10 rounded-full border-4 border-primary border-t-transparent animate-spin"></div>
        <p className="text-sm text-muted-foreground">Loading your watchlist...</p>
      </motion.div>
    );
  }


  return (
    <div className="flex min-h-0 flex-col gap-3">
      <div className="space-y-3">
        <div
          ref={pickerContainerRef}
          className="relative"
          onMouseEnter={openOnHover ? openPicker : undefined}
          onMouseLeave={openOnHover ? schedulePickerClose : undefined}
        >
          <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
          <input
            value={searchTerm}
            onChange={(event) => {
              setSearchTerm(event.target.value);
              openPicker();
            }}
            onFocus={openPicker}
            onClick={openPicker}
            onKeyDown={(event) => {
              if (event.key === 'Escape') {
                closePicker();
              }
            }}
            placeholder={isManaged ? 'Search or add assets...' : 'Search assets...'}
            className="h-10 w-full rounded-xl border border-border bg-background pl-10 pr-3 text-sm text-foreground outline-none transition focus:border-primary"
          />

          {isManaged && Number.isFinite(maxAssets) && (
            <p className={`mt-2 text-xs ${limitReached ? 'text-amber-500' : 'text-muted-foreground'}`}>
              {limitReached ? `Free watchlist limit reached (${maxAssets} assets).` : `${assetData.length} of ${maxAssets} free watchlist slots used.`}
            </p>
          )}

          {isManaged && pickerOpen && (
            <div className="absolute left-0 right-0 top-full z-30 mt-2 overflow-hidden rounded-2xl border border-border bg-background/95 shadow-2xl backdrop-blur">
              <div className="border-b border-border px-3 py-3">
                <div className="flex flex-wrap gap-2">
                  {categoryList.map((category) => {
                    const Icon = getCategoryIcon(category);
                    const isActive = activeCategory === category;
                    return (
                      <button
                        key={category}
                        type="button"
                        onClick={() => {
                          setActiveCategory(category);
                          openPicker();
                        }}
                        className={`inline-flex items-center gap-2 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                          isActive ? 'bg-primary text-primary-foreground' : 'bg-muted text-muted-foreground hover:bg-muted/80'
                        }`}
                      >
                        <Icon className="h-3.5 w-3.5" />
                        {CATEGORY_CONFIG[category].label}
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="flex items-center justify-between border-b border-border px-3 py-2 text-xs text-muted-foreground">
                <span>{searchTerm.trim() ? 'Search results' : `Top ${CATEGORY_CONFIG[activeCategory].label}`}</span>
                {searching && <span>Searching...</span>}
              </div>

              <div className="max-h-72 overflow-y-auto">
                {pickerAssets.length > 0 ? (
                  pickerAssets.map((asset) => {
                    const key = getAssetKey(asset);
                    const Icon = getCategoryIcon(asset.category);
                    const alreadyAdded = watchlistKeys.has(key);
                    return (
                      <div
                        key={key}
                        className="flex items-center justify-between gap-3 border-b border-border/70 px-3 py-2 last:border-b-0"
                      >
                        <div className="min-w-0">
                          <div className="flex items-center gap-2">
                            <span className={`inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-[11px] font-semibold ${getCategoryColor(asset.category)}`}>
                              <Icon className="h-3 w-3" />
                              {asset.category.toUpperCase()}
                            </span>
                            <span className="font-mono text-xs text-foreground">{asset.ticker}</span>
                          </div>
                          <div className="mt-1 truncate text-sm text-foreground">{asset.name}</div>
                        </div>
                        <button
                          type="button"
                          disabled={alreadyAdded || mutatingKey === key || limitReached}
                          onClick={() => handleAddAsset(asset)}
                          className="inline-flex h-8 items-center gap-1 rounded-lg border border-border px-2.5 text-xs font-semibold text-foreground hover:bg-muted disabled:cursor-not-allowed disabled:opacity-50"
                        >
                          <Plus className="h-3.5 w-3.5" />
                          {alreadyAdded ? 'Added' : limitReached ? 'Pro' : 'Add'}
                        </button>
                      </div>
                    );
                  })
                ) : (
                  <div className="px-3 py-5 text-sm text-muted-foreground">
                    No assets found. Try another query or switch market tabs.
                  </div>
                )}
              </div>
            </div>
          )}
        </div>

        {!isManaged && (
          <div className="flex flex-wrap gap-2">
            {categoryList.map((category) => {
              const Icon = getCategoryIcon(category);
              const isActive = activeCategory === category;
              return (
                <button
                  key={category}
                  type="button"
                  onClick={() => {
                    setActiveCategory(category);
                  }}
                  className={`inline-flex items-center gap-2 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                    isActive ? 'bg-primary text-primary-foreground' : 'bg-muted text-muted-foreground hover:bg-muted/80'
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {CATEGORY_CONFIG[category].label}
                </button>
              );
            })}
          </div>
        )}
      </div>

      <div className="min-h-[220px] max-h-[26rem] overflow-y-auto overflow-x-hidden rounded-xl border border-border bg-card">
        {filteredWatchlist.length > 0 ? (
          <div className="space-y-1 p-1.5">
            <AnimatePresence initial={false}>
              {filteredWatchlist.map((asset) => {
                const isSelected = sameAsset(selectedAsset, asset);
                const Icon = getCategoryIcon(asset.category);
                const key = getAssetKey(asset);
                return (
                  <motion.button
                    key={key}
                    type="button"
                    layout
                    onClick={() => handleRowClick(asset)}
                    className={`flex w-full items-start justify-between gap-3 rounded-xl border px-4 py-3 text-left transition ${
                      isSelected
                        ? 'border-primary/25 bg-primary/10 shadow-sm'
                        : 'border-transparent hover:border-border hover:bg-muted/50'
                    }`}
                  >
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-2">
                        <span className={`inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-[11px] font-semibold ${getCategoryColor(asset.category)}`}>
                          <Icon className="h-3 w-3" />
                          {asset.category.toUpperCase()}
                        </span>
                        {!asset.reference_is_active && (
                          <span className="rounded-md bg-amber-500/10 px-2 py-0.5 text-[11px] font-semibold text-amber-500">
                            Legacy
                          </span>
                        )}
                      </div>
                      <div className="mt-2 truncate text-sm font-semibold text-foreground">{asset.name}</div>
                      <div className="mt-1 font-mono text-xs text-muted-foreground">{asset.ticker}</div>
                    </div>
                    {isManaged && (
                      <button
                        type="button"
                        onClick={(event) => handleRemoveAsset(asset, event)}
                        disabled={mutatingKey === key}
                        className="inline-flex h-8 w-8 shrink-0 items-center justify-center self-start rounded-lg border border-border text-muted-foreground hover:bg-muted hover:text-foreground disabled:cursor-not-allowed disabled:opacity-50"
                        aria-label={`Remove ${asset.name}`}
                      >
                        <X className="h-4 w-4" />
                      </button>
                    )}
                  </motion.button>
                );
              })}
            </AnimatePresence>
          </div>
        ) : (
          <div className="px-4 py-8 text-center text-sm text-muted-foreground">
            Your watchlist is empty. Use the search box above to add assets.
          </div>
        )}
      </div>
    </div>
  );
};

export default PreferenceTable;
