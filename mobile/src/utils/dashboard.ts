import type { WatchlistAsset } from '@/src/types/watchlist';
import { getAssetKey, isSameAsset } from '@/src/api/market';

export const HOT_ASSET_SEEDS: Record<string, WatchlistAsset[]> = {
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
  futures: [{ ticker: 'XAU/USD', name: 'Gold Futures', category: 'futures' }],
};

export const CATEGORY_OPTIONS = ['crypto', 'stock', 'forex', 'futures'] as const;

export const CATEGORY_LABELS: Record<string, string> = {
  crypto: 'Crypto',
  stock: 'Stocks',
  forex: 'Forex',
  futures: 'Futures',
};

export function normalizeWatchlistAsset(asset: WatchlistAsset): WatchlistAsset {
  return {
    crypto_id: asset.crypto_id ?? null,
    ticker: asset.ticker || '',
    name: asset.name || asset.ticker || 'Unknown Asset',
    category: (asset.category || 'crypto').toLowerCase(),
    selected_at: asset.selected_at ?? null,
    last_updated_at: asset.last_updated_at ?? null,
    reference_is_active: asset.reference_is_active ?? true,
  };
}

export function dedupeAssets(assets: WatchlistAsset[]): WatchlistAsset[] {
  const map = new Map<string, WatchlistAsset>();
  assets.forEach((raw) => {
    const asset = normalizeWatchlistAsset(raw);
    if (!asset.ticker) return;
    map.set(getAssetKey(asset), asset);
  });
  return Array.from(map.values());
}

export function assetAlreadyInWatchlist(
  assets: WatchlistAsset[],
  candidate: WatchlistAsset,
): boolean {
  return assets.some((asset) => isSameAsset(asset, candidate));
}

export function countryFlag(code?: string): string {
  if (!code || code.length !== 2) return '🌍';
  if (code === 'EZ') return '🇪🇺';
  const offset = 127397;
  return String.fromCodePoint(...[...code.toUpperCase()].map((c) => c.charCodeAt(0) + offset));
}

export const MOCK_FX_RATES: Record<string, number> = {
  USD: 1,
  EUR: 0.92,
  GBP: 0.79,
  JPY: 151.2,
  AUD: 1.54,
  CNY: 7.17,
};

export const FX_CURRENCIES = ['USD', 'EUR', 'GBP', 'JPY', 'AUD', 'CNY'];
