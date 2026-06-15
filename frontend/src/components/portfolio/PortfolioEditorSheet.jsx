import React, { useDeferredValue, useEffect, useMemo, useRef, useState } from 'react';
import { Building2, Coins, DollarSign, Hash, Plus, RotateCcw, Save, Search, Trash2, Trophy } from 'lucide-react';
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetFooter,
  SheetHeader,
  SheetTitle,
} from '../ui/sheet';
import { useAuth } from '../../context/AuthContext';
import portfolioService from '../../services/portfolioService';

const assetKey = (asset) => `${asset.category || 'stock'}::${asset.ticker || asset.symbol || asset.name}`;
const categoryList = ['crypto', 'stock', 'forex', 'futures'];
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
    { ticker: 'GOOGL', name: 'Alphabet Inc.', category: 'stock' },
    { ticker: 'AMZN', name: 'Amazon.com Inc.', category: 'stock' },
    { ticker: 'NVDA', name: 'NVIDIA Corporation', category: 'stock' },
    { ticker: 'TSLA', name: 'Tesla Inc.', category: 'stock' },
    { ticker: 'META', name: 'Meta Platforms Inc.', category: 'stock' },
    { ticker: 'NFLX', name: 'Netflix Inc.', category: 'stock' },
    { ticker: 'AMD', name: 'Advanced Micro Devices Inc.', category: 'stock' },
    { ticker: 'INTC', name: 'Intel Corporation', category: 'stock' },
    { ticker: 'JPM', name: 'JPMorgan Chase & Co.', category: 'stock' },
    { ticker: 'BAC', name: 'Bank of America Corporation', category: 'stock' },
    { ticker: 'V', name: 'Visa Inc.', category: 'stock' },
    { ticker: 'MA', name: 'Mastercard Incorporated', category: 'stock' },
    { ticker: 'WMT', name: 'Walmart Inc.', category: 'stock' },
    { ticker: 'DIS', name: 'The Walt Disney Company', category: 'stock' },
    { ticker: 'KO', name: 'The Coca-Cola Company', category: 'stock' },
    { ticker: 'PEP', name: 'PepsiCo Inc.', category: 'stock' },
    { ticker: 'NKE', name: 'NIKE Inc.', category: 'stock' },
    { ticker: 'BA', name: 'The Boeing Company', category: 'stock' },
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
const getCategoryColor = (category) => CATEGORY_CONFIG[category]?.color || 'text-gray-500 bg-gray-500/10';
const getCategoryIcon = (category) => CATEGORY_CONFIG[category]?.icon || Coins;
const CASH_ASSET = { ticker: 'CASH', symbol: 'CASH', name: 'Cash', category: 'cash' };

const clampWeight = (value) => {
  const numeric = Number(value);
  if (!Number.isFinite(numeric)) return 0;
  return Math.max(0, Math.min(100, Number(numeric.toFixed(2))));
};

const clampAmount = (value) => {
  const numeric = Number(value);
  if (!Number.isFinite(numeric)) return 0;
  return Math.max(0, Number(numeric.toFixed(2)));
};

const clampQuantity = (value) => {
  const numeric = Number(value);
  if (!Number.isFinite(numeric)) return 0;
  return Math.max(0, Number(numeric.toFixed(8)));
};

const normalizeAsset = (asset) => ({
  ticker: String(asset?.ticker || asset?.symbol || '').toUpperCase(),
  name: asset?.name || asset?.display_name || asset?.ticker || asset?.symbol || 'Unknown Asset',
  category: String(asset?.category || asset?.asset_type || 'stock').toLowerCase(),
});

const flattenPreferenceCatalog = (response) => {
  const groups = response?.assets || {};
  return dedupeAssets([
    ...(groups.cryptocurrencies || []).map((asset) => ({ ...asset, ticker: asset.symbol || asset.ticker, category: 'crypto' })),
    ...(groups.us_stocks || []).map((asset) => ({ ...asset, ticker: asset.symbol || asset.ticker, category: 'stock' })),
    ...(groups.forex_pairs || []).map((asset) => ({ ...asset, ticker: asset.symbol || asset.ticker, category: 'forex' })),
    ...(groups.metal_futures || []).map((asset) => ({ ...asset, ticker: asset.symbol || asset.ticker, category: 'futures' })),
  ]);
};

const normalizeSearchText = (value) => String(value || '').toLowerCase().replace(/[^a-z0-9]/g, '');

const assetMatchesQuery = (asset, query) => {
  const rawQuery = String(query || '').trim().toLowerCase();
  const normalizedQuery = normalizeSearchText(rawQuery);
  if (!rawQuery) return true;

  const ticker = String(asset?.ticker || '').toLowerCase();
  const name = String(asset?.name || '').toLowerCase();
  const category = String(asset?.category || '').toLowerCase();

  return (
    ticker.includes(rawQuery)
    || name.includes(rawQuery)
    || category.includes(rawQuery)
    || normalizeSearchText(ticker).includes(normalizedQuery)
    || normalizeSearchText(name).includes(normalizedQuery)
  );
};

const dedupeAssets = (assets = []) => {
  const deduped = new Map();
  assets.forEach((asset) => {
    const normalized = normalizeAsset(asset);
    if (!normalized.ticker) return;
    deduped.set(assetKey(normalized).toLowerCase(), normalized);
  });
  return Array.from(deduped.values());
};

const orderAssets = (assets = []) => {
  const normalized = dedupeAssets(assets);
  const nonCash = normalized.filter((asset) => asset.category !== 'cash');
  const cash = normalized.filter((asset) => asset.category === 'cash');
  return [...nonCash, ...cash];
};

export default function PortfolioEditorSheet({
  open,
  onOpenChange,
  portfolio,
  side = 'left',
  asOfDate,
  saving = false,
  deleting = false,
  onSave,
  onDelete,
}) {
  const { user } = useAuth();
  const [draftName, setDraftName] = useState('Default Portfolio');
  const [draftCurrency, setDraftCurrency] = useState('USD');
  const [draftReferenceMethod, setDraftReferenceMethod] = useState('daily_rebalanced');
  const [staticInputMode, setStaticInputMode] = useState('amount');
  const [draftAssets, setDraftAssets] = useState([]);
  const [catalogAssets, setCatalogAssets] = useState([]);
  const [watchlistAssets, setWatchlistAssets] = useState([]);
  const [draftWeights, setDraftWeights] = useState({});
  const [lastActiveWeights, setLastActiveWeights] = useState({});
  const [searchTerm, setSearchTerm] = useState('');
  const [activeCategory, setActiveCategory] = useState('crypto');
  const [pickerOpen, setPickerOpen] = useState(false);
  const [searchResults, setSearchResults] = useState([]);
  const [searching, setSearching] = useState(false);
  const [searchError, setSearchError] = useState('');
  const [mutatingKey, setMutatingKey] = useState(null);
  const [draftTouched, setDraftTouched] = useState(false);
  const pickerRef = useRef(null);
  const skipAutoSaveRef = useRef(false);
  const deferredSearchTerm = useDeferredValue(searchTerm.trim());
  const isStaticMode = draftReferenceMethod === 'static_dollar';
  const isStaticUnitsMode = isStaticMode && staticInputMode === 'units';

  useEffect(() => {
    if (!open) return;
    setDraftName(portfolio?.name || 'Default Portfolio');
    setDraftCurrency(portfolio?.base_currency || 'USD');
    setDraftReferenceMethod(portfolio?.reference_method || 'daily_rebalanced');
    setSearchTerm('');
    setSearchResults([]);
    setSearchError('');
    setPickerOpen(false);
    setActiveCategory('crypto');
    setMutatingKey(null);
    setDraftTouched(false);
    const staticModeFromHoldings = (portfolio?.holdings || []).find((holding) =>
      holding?.static_input_mode || Number(holding?.units || 0) > 0
    )?.static_input_mode;
    const nextStaticInputMode = staticModeFromHoldings === 'units'
      || ((portfolio?.holdings || []).some((holding) => Number(holding?.units || 0) > 0 && !Number(holding?.amount_usd || 0)))
      ? 'units'
      : 'amount';
    setStaticInputMode(nextStaticInputMode);
    const holdingsForEditor = (() => {
      const holdings = portfolio?.holdings || [];
      if (holdings.length) return holdings;
      return portfolio?.portfolio_id ? [{ ...CASH_ASSET, weight: 1, allocation_pct: 100 }] : [];
    })();
    const nextAssets = orderAssets(holdingsForEditor);
    setDraftAssets(nextAssets);
    const nextWeights = {};
    holdingsForEditor.forEach((holding) => {
      const isCashHolding = holding.category === 'cash' || holding.ticker === 'CASH';
      nextWeights[assetKey(holding)] = portfolio?.reference_method === 'static_dollar'
        ? (nextStaticInputMode === 'units' && !isCashHolding
          ? Number(holding.units || 0)
          : Number(holding.amount_usd ?? holding.base_amount_usd ?? 0))
        : Number((holding.allocation_pct ?? (holding.weight || 0) * 100) || 0);
    });
    setDraftWeights(nextWeights);
    setLastActiveWeights(nextWeights);
  }, [open, portfolio]);

  useEffect(() => {
    if (!open) return undefined;

    let cancelled = false;
    const loadCatalog = async () => {
      try {
        const response = await portfolioService.getPreferenceList();
        if (!cancelled) {
          setCatalogAssets(flattenPreferenceCatalog(response));
        }
      } catch (_error) {
        if (!cancelled) {
          setCatalogAssets([]);
        }
      }
    };

    loadCatalog();
    return () => {
      cancelled = true;
    };
  }, [open]);

  useEffect(() => {
    if (!open || !user?.username) {
      setWatchlistAssets([]);
      return undefined;
    }

    let cancelled = false;
    const cacheKey = getWatchlistCacheKey(user.username);

    const loadWatchlist = async () => {
      try {
        const cached = localStorage.getItem(cacheKey);
        if (cached && !cancelled) {
          setWatchlistAssets(dedupeAssets(JSON.parse(cached)));
        }
      } catch (_cacheError) {
        localStorage.removeItem(cacheKey);
      }

      try {
        const response = await portfolioService.getWatchlistAssets(user.username);
        if (!cancelled) {
          const normalized = dedupeAssets(response?.assets || []);
          setWatchlistAssets(normalized);
          localStorage.setItem(cacheKey, JSON.stringify(normalized));
        }
      } catch (_error) {
        if (!cancelled) {
          setWatchlistAssets((current) => current);
        }
      }
    };

    loadWatchlist();
    return () => {
      cancelled = true;
    };
  }, [open, user?.username]);

  const knownAssetUniverse = useMemo(
    () => orderAssets([...catalogAssets, ...watchlistAssets, ...draftAssets, ...(portfolio?.available_assets || []), ...(portfolio?.holdings || [])]),
    [catalogAssets, draftAssets, portfolio?.available_assets, portfolio?.holdings, watchlistAssets]
  );

  const hotAssets = useMemo(
    () => dedupeAssets(categoryList.flatMap((category) => HOT_ASSET_SEEDS[category] || [])),
    []
  );

  const watchlistKeys = useMemo(
    () => new Set(watchlistAssets.map((asset) => assetKey(asset).toLowerCase())),
    [watchlistAssets]
  );

  const pickerAssets = useMemo(() => {
    const query = deferredSearchTerm;
    const merged = dedupeAssets([...hotAssets, ...catalogAssets, ...watchlistAssets, ...draftAssets, ...(query ? searchResults : [])]);
    const byCategory = merged.filter((asset) => asset.category === activeCategory);
    if (!query) {
      return byCategory.slice(0, 20);
    }
    return byCategory.filter((asset) => assetMatchesQuery(asset, query)).slice(0, 20);
  }, [activeCategory, catalogAssets, deferredSearchTerm, draftAssets, hotAssets, searchResults, watchlistAssets]);

  useEffect(() => {
    if (!pickerOpen) return undefined;

    const handlePointerDown = (event) => {
      if (!pickerRef.current || pickerRef.current.contains(event.target)) return;
      setPickerOpen(false);
    };

    document.addEventListener('pointerdown', handlePointerDown);
    return () => {
      document.removeEventListener('pointerdown', handlePointerDown);
    };
  }, [pickerOpen]);

  useEffect(() => {
    if (!open) return undefined;
    if (!deferredSearchTerm) {
      setSearchResults([]);
      setSearchError('');
      setSearching(false);
      return undefined;
    }

    let cancelled = false;
    const timer = globalThis.setTimeout(async () => {
      try {
        setSearching(true);
        setSearchError('');
        const response = await portfolioService.searchAssets(deferredSearchTerm, {
          limit: 20,
          market: activeCategory,
        });
        if (!cancelled) {
          setSearchResults(dedupeAssets(response?.assets || []));
        }
      } catch (error) {
        if (!cancelled) {
          const localMatches = knownAssetUniverse.filter((asset) => {
            if (asset.category !== activeCategory) return false;
            return assetMatchesQuery(asset, deferredSearchTerm);
          });
          setSearchResults(dedupeAssets(localMatches).slice(0, 20));
          setSearchError(error?.message || 'Asset search is temporarily unavailable.');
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
  }, [activeCategory, deferredSearchTerm, knownAssetUniverse, open]);

  const totalWeight = useMemo(
    () => Object.values(draftWeights).reduce((sum, value) => sum + (Number(value) || 0), 0),
    [draftWeights]
  );

  const staticQuantityTotal = useMemo(
    () => draftAssets.reduce((sum, asset) => {
      if (asset.category === 'cash' || asset.ticker === 'CASH') return sum;
      return sum + Number(draftWeights[assetKey(asset)] || 0);
    }, 0),
    [draftAssets, draftWeights]
  );

  const staticAmountTotal = useMemo(
    () => draftAssets.reduce((sum, asset) => {
      if (staticInputMode === 'units' && asset.category !== 'cash' && asset.ticker !== 'CASH') return sum;
      return sum + Number(draftWeights[assetKey(asset)] || 0);
    }, 0),
    [draftAssets, draftWeights, staticInputMode]
  );

  const activeAssetCount = useMemo(
    () => Object.values(draftWeights).filter((value) => Number(value) > 0).length,
    [draftWeights]
  );
  const isNewPortfolio = !portfolio?.portfolio_id;
  const canSavePortfolio = !saving && (!isNewPortfolio || activeAssetCount > 0);
  const sanitizeDraftValue = (value, asset = null) => {
    if (!isStaticMode) return clampWeight(value);
    const isCashAsset = asset?.category === 'cash' || asset?.ticker === 'CASH';
    return staticInputMode === 'units' && !isCashAsset ? clampQuantity(value) : clampAmount(value);
  };
  const markTouched = () => setDraftTouched(true);

  const formatMoney = (value) => {
    const numeric = Number(value) || 0;
    return numeric.toLocaleString('en-US', {
      style: 'currency',
      currency: draftCurrency || 'USD',
      maximumFractionDigits: 0,
    });
  };

  const formatQuantity = (value) => {
    const numeric = Number(value) || 0;
    return numeric.toLocaleString('en-US', {
      maximumFractionDigits: numeric >= 100 ? 2 : 6,
    });
  };

  const cashAssetKey = useMemo(() => {
    const cashAsset = draftAssets.find((asset) => asset.category === 'cash' || asset.ticker === 'CASH');
    return cashAsset ? assetKey(cashAsset) : null;
  }, [draftAssets]);

  const applyCashFunding = (currentWeights, targetKey, targetValue) => {
    if (isStaticMode) {
      return {
        ...currentWeights,
        [targetKey]: targetValue,
      };
    }
    const currentValue = Number(currentWeights[targetKey] || 0);
    const nextValue = clampWeight(targetValue);
    const nextWeights = {
      ...currentWeights,
      [targetKey]: nextValue,
    };

    if (!cashAssetKey || cashAssetKey === targetKey) {
      return nextWeights;
    }

    const targetAsset = draftAssets.find((asset) => assetKey(asset) === targetKey);
    if (!targetAsset || targetAsset.category === 'cash' || targetAsset.ticker === 'CASH') {
      return nextWeights;
    }

    const currentCashWeight = Number(currentWeights[cashAssetKey] || 0);
    const delta = nextValue - currentValue;
    nextWeights[cashAssetKey] = clampWeight(currentCashWeight - delta);
    return nextWeights;
  };

  const normalizeActiveWeights = () => {
    if (isStaticMode) return;
    const activeEntries = Object.entries(draftWeights).filter(([, value]) => Number(value) > 0);
    const activeTotal = activeEntries.reduce((sum, [, value]) => sum + Number(value || 0), 0);
    if (!activeEntries.length || activeTotal <= 0) return;

    const next = {};
    activeEntries.forEach(([key], index) => {
      if (index === activeEntries.length - 1) {
        const assigned = Object.values(next).reduce((sum, value) => sum + Number(value || 0), 0);
        next[key] = clampWeight(100 - assigned);
        return;
      }
      next[key] = clampWeight((Number(draftWeights[key] || 0) / activeTotal) * 100);
    });
    setDraftWeights(next);
    setLastActiveWeights((current) => ({ ...current, ...next }));
  };

  const setEqualWeight = () => {
    markTouched();
    const activeKeys = Object.entries(draftWeights)
      .filter(([, value]) => Number(value) > 0)
      .map(([key]) => key);
    const fallbackKeys = activeKeys.length
      ? activeKeys
      : draftAssets.filter((asset) => asset.category !== 'cash').map((asset) => assetKey(asset));
    if (!fallbackKeys.length) return;
    if (isStaticMode) {
      const each = staticInputMode === 'units' ? 1 : 100000 / fallbackKeys.length;
      const next = {};
      fallbackKeys.forEach((key) => {
        const asset = draftAssets.find((item) => assetKey(item) === key);
        next[key] = sanitizeDraftValue(each, asset);
      });
      setDraftWeights(next);
      setLastActiveWeights((current) => ({ ...current, ...next }));
      return;
    }
    const each = 100 / fallbackKeys.length;
    const next = {};
    fallbackKeys.forEach((key) => {
      next[key] = Number(each.toFixed(2));
    });
    setDraftWeights(next);
    setLastActiveWeights((current) => ({ ...current, ...next }));
  };

  const setWeight = (key, value) => {
    markTouched();
    const asset = draftAssets.find((item) => assetKey(item) === key);
    const nextValue = sanitizeDraftValue(value, asset);
    setDraftWeights((current) => applyCashFunding(current, key, nextValue));
    if (nextValue > 0) {
      setLastActiveWeights((current) => ({
        ...current,
        [key]: nextValue,
      }));
    }
  };

  const adjustWeight = (key, delta) => {
    markTouched();
    setDraftWeights((current) => {
      const asset = draftAssets.find((item) => assetKey(item) === key);
      const nextValue = sanitizeDraftValue(Number(current[key] || 0) + delta, asset);
      if (nextValue > 0) {
        setLastActiveWeights((weights) => ({
          ...weights,
          [key]: nextValue,
        }));
      }
      return applyCashFunding(current, key, nextValue);
    });
  };

  const handleToggle = (asset, enabled) => {
    markTouched();
    const key = assetKey(asset);
    setDraftWeights((current) => {
      const existing = Number(current[key] || 0);
      if (!enabled) {
        if (existing > 0) {
          setLastActiveWeights((weights) => ({
            ...weights,
            [key]: existing,
          }));
        }
        return {
          ...current,
          [key]: 0,
        };
      }

      const restoredWeight = sanitizeDraftValue(Number(lastActiveWeights[key] || 0), asset);
      setLastActiveWeights((weights) => ({
        ...weights,
        [key]: restoredWeight,
      }));
      return applyCashFunding(current, key, restoredWeight);
    });
  };

  const handleReferenceMethodChange = (nextMethod) => {
    if (nextMethod === draftReferenceMethod) return;
    markTouched();
    setDraftWeights((current) => {
      const entries = Object.entries(current);
      if (nextMethod === 'static_dollar') {
        const assumedNotional = 100000;
        return Object.fromEntries(
          entries.map(([key, value]) => [key, clampAmount((Number(value) || 0) / 100 * assumedNotional)])
        );
      }

      const totalAmount = entries.reduce((sum, [, value]) => sum + (Number(value) || 0), 0);
      return Object.fromEntries(
        entries.map(([key, value]) => [key, totalAmount > 0 ? clampWeight((Number(value) || 0) / totalAmount * 100) : 0])
      );
    });
    setLastActiveWeights((current) => {
      const entries = Object.entries(current);
      if (nextMethod === 'static_dollar') {
        return Object.fromEntries(
          entries.map(([key, value]) => [key, clampAmount((Number(value) || 0) / 100 * 100000)])
        );
      }
      const totalAmount = entries.reduce((sum, [, value]) => sum + (Number(value) || 0), 0);
      return Object.fromEntries(
        entries.map(([key, value]) => [key, totalAmount > 0 ? clampWeight((Number(value) || 0) / totalAmount * 100) : 0])
      );
    });
    setDraftReferenceMethod(nextMethod);
    if (nextMethod === 'static_dollar') {
      setStaticInputMode('amount');
    }
  };

  const handleStaticInputModeChange = (nextMode) => {
    if (nextMode === staticInputMode) return;
    markTouched();
    setStaticInputMode(nextMode);
    setDraftWeights(() => {
      const next = {};
      draftAssets.forEach((asset) => {
        const key = assetKey(asset);
        const isCashAsset = asset.category === 'cash' || asset.ticker === 'CASH';
        if (nextMode === 'units' && !isCashAsset) {
          next[key] = clampQuantity(asset.units || asset.quantity || 0);
        } else {
          next[key] = clampAmount(asset.amount_usd ?? asset.base_amount_usd ?? draftWeights[key] ?? 0);
        }
      });
      return next;
    });
    setLastActiveWeights(() => {
      const next = {};
      draftAssets.forEach((asset) => {
        const key = assetKey(asset);
        const isCashAsset = asset.category === 'cash' || asset.ticker === 'CASH';
        if (nextMode === 'units' && !isCashAsset) {
          next[key] = clampQuantity(asset.units || asset.quantity || 0);
        } else {
          next[key] = clampAmount(asset.amount_usd ?? asset.base_amount_usd ?? draftWeights[key] ?? 0);
        }
      });
      return next;
    });
  };

  const handleSubmit = () => {
    const draftTotal = draftAssets.reduce((sum, asset) => sum + Number(draftWeights[assetKey(asset)] || 0), 0);
    const holdings = draftAssets
      .map((asset) => {
        const draftValue = Number(draftWeights[assetKey(asset)] || 0);
        if (draftValue <= 0) return null;
        const usesUnitInput = draftReferenceMethod === 'static_dollar'
          && staticInputMode === 'units'
          && asset.category !== 'cash'
          && asset.ticker !== 'CASH';
        const weightPct = draftReferenceMethod === 'static_dollar'
          ? (draftTotal > 0 ? (draftValue / draftTotal) * 100 : 0)
          : draftValue;
        return {
          ticker: asset.ticker,
          category: asset.category,
          name: asset.name,
          weight: weightPct / 100,
          amount_usd: draftReferenceMethod === 'static_dollar' && !usesUnitInput ? draftValue : undefined,
          units: usesUnitInput ? draftValue : undefined,
          static_input_mode: draftReferenceMethod === 'static_dollar'
            ? (usesUnitInput ? 'units' : 'amount')
            : undefined,
        };
      })
      .filter(Boolean);
    if (draftReferenceMethod !== 'static_dollar') {
      const activeTotal = holdings.reduce((sum, holding) => sum + (Number(holding.weight) || 0), 0);
      const cashIndex = holdings.findIndex((holding) => holding.category === 'cash' || holding.ticker === 'CASH');
      if (activeTotal < 0.999) {
        const missingWeight = Number((1 - activeTotal).toFixed(6));
        if (cashIndex >= 0) {
          holdings[cashIndex] = {
            ...holdings[cashIndex],
            weight: Number((Number(holdings[cashIndex].weight || 0) + missingWeight).toFixed(6)),
          };
        } else {
          holdings.push({
            ticker: 'CASH',
            category: 'cash',
            name: 'Cash',
            weight: missingWeight,
          });
        }
      }
    }

    onSave?.({
      portfolio_id: portfolio?.portfolio_id,
      name: draftName || 'Default Portfolio',
      base_currency: draftCurrency || 'USD',
      reference_method: draftReferenceMethod,
      static_as_of_date: draftReferenceMethod === 'static_dollar' ? (asOfDate || new Date().toISOString().slice(0, 10)) : undefined,
      holdings,
    });
  };

  const handleSheetOpenChange = (nextOpen) => {
    if (nextOpen) {
      onOpenChange?.(true);
      return;
    }
    if (skipAutoSaveRef.current) {
      skipAutoSaveRef.current = false;
      onOpenChange?.(false);
      return;
    }
    if (isNewPortfolio && !draftTouched) {
      onOpenChange?.(false);
      return;
    }
    if (open && !saving) {
      handleSubmit();
      return;
    }
    onOpenChange?.(false);
  };

  const handleCancel = () => {
    skipAutoSaveRef.current = true;
    onOpenChange?.(false);
  };

  const handleDeletePortfolio = () => {
    if (!portfolio?.portfolio_id || !onDelete) return;
    skipAutoSaveRef.current = true;
    onDelete(portfolio);
  };

  const handleAddAsset = async (asset) => {
    const normalized = normalizeAsset(asset);
    if (!normalized.ticker) return;
    const key = assetKey(normalized);
    const normalizedKey = key.toLowerCase();
    const alreadyInDraft = draftAssets.some((item) => assetKey(item).toLowerCase() === normalizedKey);

    if (!alreadyInDraft) {
      markTouched();
      setDraftAssets((current) => orderAssets([...current, normalized]));
      setDraftWeights((current) => ({
        ...current,
        [key]: Number(current[key] || 0),
      }));
      setLastActiveWeights((current) => ({
        ...current,
        [key]: Number(current[key] || 0),
      }));
    }
    setSearchTerm('');
    setSearchResults([]);
    setSearchError('');
    setPickerOpen(false);

    if (!user?.username || watchlistKeys.has(normalizedKey)) return;

    setMutatingKey(normalizedKey);
    try {
      const response = await portfolioService.addWatchlistAsset(user.username, {
        ticker: normalized.ticker,
        category: normalized.category,
        name: normalized.name,
      });
      const nextWatchlist = dedupeAssets(response?.assets || [...watchlistAssets, normalized]);
      setWatchlistAssets(nextWatchlist);
      localStorage.setItem(getWatchlistCacheKey(user.username), JSON.stringify(nextWatchlist));
    } catch (error) {
      setWatchlistAssets((current) => {
        const nextWatchlist = dedupeAssets([...current, normalized]);
        try {
          localStorage.setItem(getWatchlistCacheKey(user.username), JSON.stringify(nextWatchlist));
        } catch (_cacheError) {
          // Ignore local cache failures; the draft allocation has already been updated.
        }
        return nextWatchlist;
      });
      setSearchError(error?.message || 'Asset was added to the draft, but watchlist sync failed.');
    } finally {
      setMutatingKey(null);
    }
  };

  const handleRemoveAsset = (asset) => {
    markTouched();
    const key = assetKey(asset);
    setDraftAssets((current) => current.filter((item) => assetKey(item) !== key));
    setDraftWeights((current) => {
      const next = { ...current };
      delete next[key];
      return next;
    });
    setLastActiveWeights((current) => {
      const next = { ...current };
      delete next[key];
      return next;
    });
  };

  return (
    <Sheet open={open} onOpenChange={handleSheetOpenChange}>
      <SheetContent side={side} className="portfolio-allocation-sheet w-full overflow-y-auto">
        <div className="portfolio-allocation-sticky-save">
          <SheetHeader className="min-w-0">
            <SheetTitle>{portfolio?.portfolio_id ? 'Edit Portfolio' : 'Create Portfolio'}</SheetTitle>
            <SheetDescription>
              {isStaticMode
                ? 'Static mode stores user-entered dollars or quantities, then values fixed units through time.'
                : 'Rebalanced mode stores target weights and keeps them fixed each day.'}
            </SheetDescription>
          </SheetHeader>
          <div className="flex flex-wrap gap-2">
            {portfolio?.portfolio_id && onDelete ? (
              <button
                type="button"
                onClick={handleDeletePortfolio}
                disabled={deleting || saving}
                className="inline-flex h-10 items-center justify-center gap-2 rounded-xl border border-rose-500/30 bg-rose-500/10 px-3 text-sm font-semibold text-rose-100 hover:bg-rose-500/15 disabled:cursor-not-allowed disabled:opacity-60"
              >
                <Trash2 className="h-4 w-4" />
                {deleting ? 'Deleting...' : 'Delete'}
              </button>
            ) : null}
            <button
              type="button"
              onClick={handleCancel}
              className="inline-flex h-10 items-center justify-center rounded-xl border border-border bg-background px-3 text-sm font-semibold text-foreground hover:bg-muted"
            >
              Cancel
            </button>
            <button
              type="button"
              onClick={handleSubmit}
              disabled={!canSavePortfolio}
              className="inline-flex h-10 items-center justify-center gap-2 rounded-xl bg-primary px-4 text-sm font-semibold text-primary-foreground shadow-[0_12px_28px_rgba(34,197,174,0.22)] hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-60"
            >
              <Save className="h-4 w-4" />
              {saving ? 'Saving...' : 'Save Portfolio'}
            </button>
          </div>
        </div>

        <div className="mt-6 space-y-6">
          <div className="grid gap-4 sm:grid-cols-2">
            <label className="space-y-2 text-sm">
              <span className="text-muted-foreground">Portfolio Name</span>
              <input
                value={draftName}
                onChange={(event) => {
                  markTouched();
                  setDraftName(event.target.value);
                }}
                className="h-11 w-full rounded-xl border border-border bg-background px-3 text-foreground outline-none transition focus:border-primary"
              />
            </label>
            <label className="space-y-2 text-sm">
              <span className="text-muted-foreground">Base Currency</span>
              <input
                value={draftCurrency}
                onChange={(event) => {
                  markTouched();
                  setDraftCurrency(event.target.value.toUpperCase());
                }}
                className="h-11 w-full rounded-xl border border-border bg-background px-3 text-foreground outline-none transition focus:border-primary"
              />
            </label>
          </div>

          <div className="grid gap-3 rounded-2xl border border-border bg-card/70 p-3 sm:grid-cols-2">
            {[
              {
                key: 'daily_rebalanced',
                title: 'Rebalanced',
                copy: 'Enter target allocation percentages. The reference keeps weights fixed daily.',
              },
              {
                key: 'static_dollar',
                title: 'Static Dollar',
                copy: `Enter dollar amount or quantity per asset${asOfDate ? ` as of ${asOfDate}` : ''}. Fixed units drive value and weight drift.`,
              },
            ].map((option) => (
              <button
                key={option.key}
                type="button"
                onClick={() => handleReferenceMethodChange(option.key)}
                className={`rounded-xl border px-3 py-3 text-left transition ${draftReferenceMethod === option.key
                    ? 'border-primary/40 bg-primary/10 text-foreground shadow-[inset_0_0_0_1px_rgba(84,203,187,0.2)]'
                    : 'border-border bg-background/70 text-muted-foreground hover:bg-muted/30'
                  }`}
              >
                <div className="text-sm font-semibold">{option.title}</div>
                <div className="mt-1 text-xs leading-5">{option.copy}</div>
              </button>
            ))}
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-border bg-card/70 px-4 py-3">
            <div>
              <div className="text-xs font-semibold uppercase tracking-[0.2em] text-muted-foreground">
                {isStaticMode ? (isStaticUnitsMode ? 'Quantity Check' : 'Notional Check') : 'Weight Check'}
              </div>
              <div className="mt-1 text-sm text-foreground">
                {isStaticMode ? (isStaticUnitsMode ? 'Current draft quantity ' : 'Current draft notional ') : 'Current draft total '}
                <span className="font-semibold">
                  {isStaticMode
                    ? (isStaticUnitsMode ? `${formatQuantity(staticQuantityTotal)} units` : formatMoney(totalWeight))
                    : `${totalWeight.toFixed(2)}%`}
                </span>
              </div>
              {!isStaticMode ? (
                <div className="mt-3 h-2.5 w-full max-w-xs overflow-hidden rounded-full bg-muted/70">
                  <div
                    className={`h-full rounded-full transition-all ${totalWeight > 100 ? 'bg-rose-500' : Math.abs(totalWeight - 100) < 0.01 ? 'bg-emerald-500' : 'bg-primary'
                      }`}
                    style={{ width: `${Math.min(totalWeight, 100)}%` }}
                  />
                </div>
              ) : null}
            </div>
            <div className="flex flex-wrap gap-2">
              {isStaticMode ? (
                <div className="inline-flex rounded-xl border border-border bg-background p-1">
                  {[
                    { key: 'amount', label: 'Amount' },
                    { key: 'units', label: 'Quantity' },
                  ].map((option) => (
                    <button
                      key={option.key}
                      type="button"
                      onClick={() => handleStaticInputModeChange(option.key)}
                      className={`h-8 rounded-lg px-3 text-xs font-semibold transition ${staticInputMode === option.key
                          ? 'bg-primary text-primary-foreground'
                          : 'text-muted-foreground hover:bg-muted hover:text-foreground'
                        }`}
                    >
                      {option.label}
                    </button>
                  ))}
                </div>
              ) : null}
              <button
                type="button"
                onClick={setEqualWeight}
                className="inline-flex items-center gap-2 rounded-xl border border-border bg-background px-3 py-2 text-sm font-semibold text-foreground hover:bg-muted"
              >
                <RotateCcw className="h-4 w-4" />
                {isStaticMode ? (isStaticUnitsMode ? 'Seed 1 Unit Each' : 'Seed $100k Equal') : 'Equal Weight Active'}
              </button>
              {!isStaticMode ? (
                <button
                  type="button"
                  onClick={normalizeActiveWeights}
                  className="inline-flex items-center gap-2 rounded-xl border border-primary/25 bg-primary/10 px-3 py-2 text-sm font-semibold text-primary hover:bg-primary/15"
                >
                  Normalize to 100%
                </button>
              ) : null}
            </div>
          </div>

          <div className="rounded-2xl border border-border bg-card/70 p-4">
            <div className="flex flex-col gap-4">
              <div className="flex flex-col gap-2 md:flex-row md:items-start md:justify-between">
                <div>
                  <div className="text-xs font-semibold uppercase tracking-[0.2em] text-muted-foreground">Allocation Studio</div>
                  <div className="mt-1 text-sm text-foreground">
                    Add new assets into this portfolio editor or remove names you no longer want to manage here.
                  </div>
                </div>
                <div className="rounded-2xl border border-border bg-background/80 px-3 py-2 text-xs text-muted-foreground">
                  {activeAssetCount} active assets in draft
                </div>
              </div>

              <div ref={pickerRef} className="relative">
                <div className="relative">
                  <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
                  <input
                    value={searchTerm}
                    onClick={() => setPickerOpen(true)}
                    onFocus={() => setPickerOpen(true)}
                    onChange={(event) => {
                      setSearchTerm(event.target.value);
                      setPickerOpen(true);
                    }}
                    onKeyDown={(event) => {
                      if (event.key === 'Escape') {
                        setPickerOpen(false);
                      }
                    }}
                    placeholder="Search or add assets..."
                    className="h-11 w-full rounded-xl border border-border bg-background pl-10 pr-4 text-sm text-foreground outline-none transition focus:border-primary"
                  />
                </div>

                {pickerOpen ? (
                  <div className="absolute left-0 right-0 top-full z-40 mt-2 overflow-hidden rounded-2xl border border-border bg-background/95 shadow-2xl backdrop-blur">
                    <div className="border-b border-border px-3 py-3">
                      <div className="flex flex-wrap gap-2">
                        {categoryList.map((category) => {
                          const Icon = getCategoryIcon(category);
                          const active = activeCategory === category;
                          return (
                            <button
                              key={category}
                              type="button"
                              onClick={() => {
                                setActiveCategory(category);
                                setPickerOpen(true);
                              }}
                              className={`inline-flex items-center gap-2 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${active
                                  ? 'bg-primary text-primary-foreground'
                                  : 'bg-muted text-muted-foreground hover:bg-muted/80'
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
                      {pickerAssets.length ? (
                        pickerAssets.map((asset) => {
                          const key = assetKey(asset);
                          const normalizedKey = key.toLowerCase();
                          const Icon = getCategoryIcon(asset.category);
                          const alreadyAdded = draftAssets.some((item) => assetKey(item).toLowerCase() === normalizedKey);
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
                                disabled={alreadyAdded || mutatingKey === normalizedKey}
                                onClick={() => handleAddAsset(asset)}
                                className="inline-flex h-8 items-center gap-1 rounded-lg border border-border px-2.5 text-xs font-semibold text-foreground hover:bg-muted disabled:cursor-not-allowed disabled:opacity-50"
                              >
                                <Plus className="h-3.5 w-3.5" />
                                {alreadyAdded ? 'Added' : 'Add'}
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
                ) : null}
              </div>

              {searchError ? (
                <div className="rounded-xl border border-rose-500/25 bg-rose-500/10 px-3 py-2 text-sm text-rose-100">
                  {searchError}
                </div>
              ) : null}
            </div>
          </div>

          <div className="space-y-3">
            {!draftAssets.length ? (
              <div className="rounded-2xl border border-dashed border-border bg-card/60 px-4 py-8 text-sm text-muted-foreground">
                This portfolio is empty. Search above to add assets; new assets start at 0 so you can stage the book before committing capital.
              </div>
            ) : null}
            {draftAssets.map((asset) => {
              const key = assetKey(asset);
              const currentWeight = Number(draftWeights[key] || 0);
              const active = currentWeight > 0;
              const isCashAsset = asset.category === 'cash' || asset.ticker === 'CASH';
              const usesUnitInput = isStaticMode && staticInputMode === 'units' && !isCashAsset;
              const staticShareBase = usesUnitInput ? staticQuantityTotal : staticAmountTotal;
              const staticShare = isStaticMode && staticShareBase > 0 ? (currentWeight / staticShareBase) * 100 : 0;
              return (
                <div
                  key={key}
                  className={`rounded-2xl border px-4 py-5 ${active ? 'border-primary/30 bg-primary/5' : 'border-border bg-card/60'
                    }`}
                >
                  <div className="space-y-5">
                    <div className="space-y-4">
                      <div className="flex items-start gap-3">
                        <input
                          type="checkbox"
                          checked={active}
                          onChange={(event) => handleToggle(asset, event.target.checked)}
                          className="mt-1 h-4 w-4 rounded border-border bg-background"
                        />
                        <div className="min-w-0">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="text-sm font-semibold text-foreground">{asset.name}</span>
                            <span className="rounded-full bg-muted px-2.5 py-1 text-[11px] font-semibold uppercase tracking-[0.16em] text-muted-foreground">
                              {asset.category}
                            </span>
                          </div>
                          <div className="mt-1 text-xs text-muted-foreground">{asset.ticker}</div>
                        </div>
                      </div>

                      <div className="ml-7 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                        <div className="flex items-center gap-2">
                          <span className="text-sm text-muted-foreground">Current Allocation</span>
                          <span className={`rounded-full px-3 py-1 text-sm font-semibold ${active ? 'bg-primary/15 text-primary' : 'bg-muted text-muted-foreground'
                            }`}>
                            {isStaticMode
                              ? (usesUnitInput ? `${formatQuantity(currentWeight)} units` : formatMoney(currentWeight))
                              : `${currentWeight.toFixed(2)}%`}
                          </span>
                          {isStaticMode ? (
                            <span className="rounded-full bg-muted px-3 py-1 text-xs font-semibold text-muted-foreground">
                              {staticShare.toFixed(1)}% draft share
                            </span>
                          ) : null}
                        </div>
                        <button
                          type="button"
                          onClick={() => handleRemoveAsset(asset)}
                          className="inline-flex h-9 items-center gap-2 rounded-xl border border-border bg-background px-3 text-xs font-semibold text-muted-foreground hover:bg-muted hover:text-foreground"
                          aria-label={`Remove ${asset.ticker} from portfolio`}
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                          Remove
                        </button>
                      </div>
                    </div>

                    <div className="rounded-2xl border border-border/70 bg-background/35 px-3 py-4">
                      <div className="space-y-3">
                        <div className="text-xs font-semibold uppercase tracking-[0.16em] text-muted-foreground">
                          {isStaticMode ? (usesUnitInput ? 'Quantity Controls' : 'Dollar Controls') : 'Weight Controls'}
                        </div>
                        {isStaticMode ? (
                          <>
                            <div className="relative">
                              {usesUnitInput ? (
                                <Hash className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
                              ) : (
                                <DollarSign className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
                              )}
                              <input
                                type="number"
                                min="0"
                                step={usesUnitInput ? '0.0001' : '100'}
                                value={currentWeight}
                                aria-label={`${asset.ticker} ${usesUnitInput ? 'quantity' : 'dollar notional'}`}
                                onChange={(event) => setWeight(key, event.target.value)}
                                className="h-11 w-full rounded-xl border border-border bg-background pl-10 pr-3 text-sm font-semibold text-foreground outline-none transition focus:border-primary"
                              />
                            </div>
                            <div className="grid grid-cols-4 gap-2">
                              {(usesUnitInput ? [-10, -1, 1, 10] : [-1000, -100, 100, 1000]).map((step) => (
                                <button
                                  key={step}
                                  type="button"
                                  onClick={() => adjustWeight(key, step)}
                                  className="inline-flex h-9 min-w-0 items-center justify-center rounded-xl border border-border bg-background px-2 text-xs font-semibold text-foreground hover:bg-muted"
                                >
                                  {step > 0 ? '+' : ''}{usesUnitInput ? formatQuantity(step) : formatMoney(step)}
                                </button>
                              ))}
                            </div>
                          </>
                        ) : (
                          <>
                            <input
                              type="range"
                              min="0"
                              max="100"
                              step="0.5"
                              value={currentWeight}
                              aria-label={`${asset.ticker} weight slider`}
                              onChange={(event) => setWeight(key, event.target.value)}
                              className="h-2.5 w-full cursor-pointer appearance-none rounded-full bg-transparent accent-primary"
                              style={{
                                background: `linear-gradient(90deg, rgba(99,102,241,0.95) 0%, rgba(139,92,246,0.95) ${currentWeight}%, rgba(148,163,184,0.18) ${currentWeight}%, rgba(148,163,184,0.18) 100%)`,
                              }}
                            />

                            <div className="grid grid-cols-4 gap-2">
                              <button
                                type="button"
                                onClick={() => adjustWeight(key, -5)}
                                className="inline-flex h-9 min-w-0 items-center justify-center rounded-xl border border-border bg-background px-2 text-xs font-semibold text-foreground hover:bg-muted"
                              >
                                -5%
                              </button>
                              <button
                                type="button"
                                onClick={() => adjustWeight(key, -1)}
                                className="inline-flex h-9 min-w-0 items-center justify-center rounded-xl border border-border bg-background px-2 text-xs font-semibold text-foreground hover:bg-muted"
                              >
                                -1%
                              </button>
                              <button
                                type="button"
                                onClick={() => adjustWeight(key, 1)}
                                className="inline-flex h-9 min-w-0 items-center justify-center rounded-xl border border-border bg-background px-2 text-xs font-semibold text-foreground hover:bg-muted"
                              >
                                +1%
                              </button>
                              <button
                                type="button"
                                onClick={() => adjustWeight(key, 5)}
                                className="inline-flex h-9 min-w-0 items-center justify-center rounded-xl border border-border bg-background px-2 text-xs font-semibold text-foreground hover:bg-muted"
                              >
                                +5%
                              </button>
                            </div>
                          </>
                        )}
                      </div>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        <SheetFooter className="mt-8 gap-3">
          <div className="text-xs leading-5 text-muted-foreground">
            Closing the drawer saves an edited portfolio automatically. Empty new portfolios are discarded until at least one active asset is added.
          </div>
        </SheetFooter>
      </SheetContent>
    </Sheet>
  );
}
