import React, { useDeferredValue, useEffect, useMemo, useState } from 'react';
import { ArrowRight, Building2, Coins, DollarSign, Search, Sparkles, Trophy, X } from 'lucide-react';
import { messageIntelligenceService } from '../../services/messageIntelligenceService';

const CATEGORY_CONFIG = {
  crypto: { label: 'Crypto', icon: Coins, color: 'text-yellow-500 bg-yellow-500/10' },
  stock: { label: 'Stocks', icon: Building2, color: 'text-blue-500 bg-blue-500/10' },
  forex: { label: 'Forex', icon: DollarSign, color: 'text-green-500 bg-green-500/10' },
  futures: { label: 'Futures', icon: Trophy, color: 'text-orange-500 bg-orange-500/10' },
};

const CATEGORY_LIST = ['stock', 'crypto', 'forex', 'futures'];

const normalizeAsset = (asset, fallbackCategory = 'stock') => ({
  crypto_id: asset?.crypto_id ?? null,
  ticker: asset?.ticker || asset?.symbol || '',
  name: asset?.name || asset?.display_name || asset?.ticker || asset?.symbol || 'Unknown Asset',
  category: (asset?.category || asset?.asset_type || fallbackCategory).toLowerCase(),
  reference_is_active: asset?.reference_is_active ?? true,
  search_query: asset?.search_query || null,
  is_direct_search: Boolean(asset?.is_direct_search),
});

const assetKey = (asset) => `${(asset?.category || '').toLowerCase()}::${(asset?.ticker || '').toUpperCase()}`;

const dedupeAssets = (assets) => {
  const deduped = new Map();
  for (const asset of assets || []) {
    const normalized = normalizeAsset(asset);
    if (!normalized.ticker) continue;
    const key = assetKey(normalized);
    const existing = deduped.get(key);
    if (!existing || (normalized.crypto_id && !existing.crypto_id)) {
      deduped.set(key, normalized);
    }
  }
  return Array.from(deduped.values());
};

const getCategoryIcon = (category) => CATEGORY_CONFIG[category]?.icon || Search;
const getCategoryColor = (category) => CATEGORY_CONFIG[category]?.color || 'text-slate-400 bg-slate-500/10';

export default function MessageAssetQuickSearch({
  activeAsset = null,
  resolvedAsset = null,
  isUsingCustomAsset = false,
  onSelectAsset,
  onClearCustomAsset,
}) {
  const [searchTerm, setSearchTerm] = useState('');
  const [activeCategory, setActiveCategory] = useState('stock');
  const [searching, setSearching] = useState(false);
  const [searchError, setSearchError] = useState(null);
  const [searchResults, setSearchResults] = useState([]);
  const deferredSearchTerm = useDeferredValue(searchTerm.trim());

  useEffect(() => {
    if (activeAsset?.category && CATEGORY_CONFIG[activeAsset.category]) {
      setActiveCategory(activeAsset.category);
    }
  }, [activeAsset?.category]);

  useEffect(() => {
    if (!deferredSearchTerm) {
      setSearchResults([]);
      setSearchError(null);
      setSearching(false);
      return;
    }

    let cancelled = false;
    const timer = globalThis.setTimeout(async () => {
      try {
        setSearching(true);
        setSearchError(null);
        const response = await messageIntelligenceService.searchAssets({
          query: deferredSearchTerm,
          market: activeCategory,
          limit: 8,
        });
        if (!cancelled) {
          setSearchResults(dedupeAssets(response?.assets || []));
        }
      } catch (error) {
        if (!cancelled) {
          setSearchResults([]);
          setSearchError(error?.message || 'Search suggestions are temporarily unavailable.');
        }
      } finally {
        if (!cancelled) {
          setSearching(false);
        }
      }
    }, 220);

    return () => {
      cancelled = true;
      globalThis.clearTimeout(timer);
    };
  }, [activeCategory, deferredSearchTerm]);

  const directSearchAsset = useMemo(() => {
    if (!searchTerm.trim()) return null;
    return normalizeAsset({
      ticker: searchTerm.trim(),
      name: searchTerm.trim(),
      category: activeCategory,
      search_query: searchTerm.trim(),
      is_direct_search: true,
    }, activeCategory);
  }, [activeCategory, searchTerm]);

  const effectiveCustomAsset = resolvedAsset?.ticker ? normalizeAsset(resolvedAsset, activeCategory) : activeAsset;

  const applyAsset = (asset) => {
    if (!asset?.ticker) return;
    onSelectAsset?.(normalizeAsset(asset, activeCategory));
    setSearchTerm('');
    setSearchResults([]);
    setSearchError(null);
  };

  const handleInputKeyDown = (event) => {
    if (event.key === 'Enter' && directSearchAsset) {
      event.preventDefault();
      applyAsset(directSearchAsset);
    }
    if (event.key === 'Escape') {
      setSearchTerm('');
      setSearchResults([]);
      setSearchError(null);
    }
  };

  return (
    <div className="rounded-2xl border border-border bg-card">
      <div className="border-b border-border px-4 py-3">
        <div className="text-xs font-semibold uppercase tracking-[0.2em] text-muted-foreground">Direct Asset Search</div>
      </div>

      <div className="space-y-4 p-4">
        <div className="text-sm leading-6 text-muted-foreground">
          Run Message Intelligence for assets outside your watchlist. Type a company, ticker, forex pair, or commodity and the backend will try to resolve it.
        </div>

        <div className="flex flex-wrap gap-2">
          {CATEGORY_LIST.map((category) => {
            const Icon = getCategoryIcon(category);
            const isActive = activeCategory === category;
            return (
              <button
                key={category}
                type="button"
                onClick={() => setActiveCategory(category)}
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

        <div className="relative">
          <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
          <input
            value={searchTerm}
            onChange={(event) => setSearchTerm(event.target.value)}
            onKeyDown={handleInputKeyDown}
            placeholder="Try PLTR, Palantir, EUR/USD, Gold..."
            className="h-11 w-full rounded-xl border border-border bg-background pl-10 pr-4 text-sm text-foreground outline-none transition focus:border-primary"
          />
        </div>

        {directSearchAsset ? (
          <div className="overflow-hidden rounded-2xl border border-border bg-background/70">
            <button
              type="button"
              onClick={() => applyAsset(directSearchAsset)}
              className="flex w-full items-start justify-between gap-3 border-b border-border px-4 py-3 text-left hover:bg-muted/40"
            >
              <div className="min-w-0">
                <div className="flex items-center gap-2 text-sm font-semibold text-foreground">
                  <Sparkles className="h-4 w-4 text-primary" />
                  Use &quot;{searchTerm.trim()}&quot; directly
                </div>
                <div className="mt-1 text-xs text-muted-foreground">
                  Run blind search for this {CATEGORY_CONFIG[activeCategory]?.label.toLowerCase() || activeCategory} input even if it is not in the suggestion list.
                </div>
              </div>
              <span className="inline-flex items-center gap-1 rounded-full bg-primary/10 px-2.5 py-1 text-[11px] font-semibold text-primary">
                Blind search
                <ArrowRight className="h-3.5 w-3.5" />
              </span>
            </button>

            <div className="flex items-center justify-between px-4 py-2 text-xs text-muted-foreground">
              <span>{searchTerm.trim() ? 'Fuzzy suggestions' : 'Suggestions'}</span>
              {searching ? <span>Searching...</span> : null}
            </div>

            <div className="max-h-72 overflow-y-auto">
              {searchResults.length ? (
                searchResults.map((asset) => {
                  const Icon = getCategoryIcon(asset.category);
                  return (
                    <button
                      key={assetKey(asset)}
                      type="button"
                      onClick={() => applyAsset(asset)}
                      className="flex w-full items-center justify-between gap-3 border-t border-border px-4 py-3 text-left hover:bg-muted/40"
                    >
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <span className={`inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-[11px] font-semibold ${getCategoryColor(asset.category)}`}>
                            <Icon className="h-3 w-3" />
                            {(asset.category || activeCategory).toUpperCase()}
                          </span>
                          <span className="font-mono text-xs text-foreground">{asset.ticker}</span>
                        </div>
                        <div className="mt-1 truncate text-sm text-foreground">{asset.name}</div>
                      </div>
                      <ArrowRight className="h-4 w-4 shrink-0 text-muted-foreground" />
                    </button>
                  );
                })
              ) : (
                <div className="border-t border-border px-4 py-4 text-sm text-muted-foreground">
                  {searching
                    ? 'Looking for matching assets...'
                    : 'No close suggestions yet. You can still use the direct blind search action above.'}
                </div>
              )}
            </div>
          </div>
        ) : null}

        {searchError ? (
          <div className="rounded-xl border border-amber-500/20 bg-amber-500/5 px-3 py-2 text-xs text-amber-200">
            {searchError}
          </div>
        ) : null}

        {isUsingCustomAsset && effectiveCustomAsset?.ticker ? (
          <div className="rounded-2xl border border-blue-500/20 bg-blue-500/5 px-4 py-3">
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <div className="text-sm font-semibold text-foreground">Direct search is active</div>
                <div className="mt-1 text-sm text-muted-foreground">{effectiveCustomAsset.name}</div>
                <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                  <span className="font-mono text-foreground">{effectiveCustomAsset.ticker}</span>
                  <span className="rounded-full bg-background/70 px-2 py-0.5 font-semibold">
                    {(effectiveCustomAsset.category || activeCategory).toUpperCase()}
                  </span>
                  {activeAsset?.search_query && activeAsset.search_query !== effectiveCustomAsset.ticker ? (
                    <span>from &quot;{activeAsset.search_query}&quot;</span>
                  ) : null}
                </div>
              </div>

              <button
                type="button"
                onClick={onClearCustomAsset}
                className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-border text-muted-foreground hover:bg-muted hover:text-foreground"
                aria-label="Clear direct search asset"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="mt-2 text-xs text-muted-foreground">
              This direct search temporarily overrides the watchlist selection until you clear it or choose another watchlist asset.
            </div>
          </div>
        ) : null}
      </div>
    </div>
  );
}
