import { apiClient } from '@/src/api/client';
import type { WatchlistAsset } from '@/src/types/watchlist';

export type MarketType = 'stocks' | 'forex' | 'futures' | 'crypto';
export type HistoricalMarket = 'crypto' | 'stocks' | 'forex';

export type MarketListItem = {
  symbol?: string;
  ticker?: string;
  name?: string;
  price?: number;
  close?: number;
  vwap?: number;
  change?: number;
  change_percent?: number | string;
  [key: string]: unknown;
};

export type TopListResponse = {
  success: boolean;
  count?: number;
  data?: MarketListItem[];
  items?: MarketListItem[];
  message?: string;
};

export async function fetchTopList(market: MarketType = 'stocks'): Promise<TopListResponse> {
  const { data } = await apiClient.get<TopListResponse>('/comprehensive/top_list', {
    params: { market },
  });

  return data;
}

export function getMarketItems(response: TopListResponse): MarketListItem[] {
  if (Array.isArray(response.data)) {
    return response.data;
  }

  if (Array.isArray(response.items)) {
    return response.items;
  }

  return [];
}

export type HistoricalPoint = {
  timestamp: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume?: number;
};

export type HistoricalTickerResponse = {
  success: boolean;
  data?: HistoricalPoint[];
  message?: string;
  error?: string;
};

export type MarketSummaryResponse = {
  success: boolean;
  current_price?: number;
  high_24h?: number;
  low_24h?: number;
  volume_24h?: number;
  change_24h?: number;
  change_24h_percent?: number;
  change_period?: number;
  change_period_percent?: number;
  period_days?: number;
  indicators?: {
    sma?: number;
    ema?: number;
    macd?: number;
    rsi?: number;
  };
  error?: string;
};

export type NewsItem = {
  title?: string;
  headline?: string;
  source?: string;
  url?: string;
  time_published?: string;
  summary?: string;
  overall_sentiment_label?: string;
  ticker_sentiment?: Array<{ ticker: string; relevance_score?: string }>;
};

export type NewsSentimentResponse = {
  success?: boolean;
  feed?: NewsItem[];
  message?: string;
};

export function categoryToHistoricalMarket(category?: string): HistoricalMarket {
  const normalized = (category || 'crypto').toLowerCase();
  if (normalized === 'stock') return 'stocks';
  if (normalized === 'forex' || normalized === 'futures') return 'forex';
  return 'crypto';
}

export function categoryToNewsMarket(category?: string): MarketType | 'stocks' {
  const normalized = (category || 'crypto').toLowerCase();
  if (normalized === 'stock') return 'stocks';
  if (normalized === 'forex') return 'forex';
  if (normalized === 'futures') return 'futures';
  return 'crypto';
}

export function getAssetKey(asset: WatchlistAsset): string {
  return `${(asset.category || '').toLowerCase()}::${(asset.ticker || '').toUpperCase()}`;
}

export function isSameAsset(left?: WatchlistAsset | null, right?: WatchlistAsset | null): boolean {
  if (!left || !right) return false;
  if (left.crypto_id && right.crypto_id) return left.crypto_id === right.crypto_id;
  return getAssetKey(left) === getAssetKey(right);
}

function formatDate(date: Date): string {
  return date.toISOString().split('T')[0];
}

export function getLastMonthDateRange() {
  const endDate = new Date();
  const startDate = new Date();
  startDate.setMonth(endDate.getMonth() - 1);
  return {
    start: formatDate(startDate),
    end: formatDate(endDate),
  };
}

export async function fetchHistoricalTicker(
  asset: WatchlistAsset,
): Promise<HistoricalTickerResponse> {
  const { start, end } = getLastMonthDateRange();
  const market = categoryToHistoricalMarket(asset.category);
  const { data } = await apiClient.get<HistoricalTickerResponse>('/historical/ticker', {
    params: {
      ticker: asset.ticker,
      start_date: start,
      end_date: end,
      market,
    },
  });
  return data;
}

export async function fetchMarketSummary(asset: WatchlistAsset): Promise<MarketSummaryResponse> {
  const { data } = await apiClient.get<MarketSummaryResponse>(
    '/market-summary/technical-indicators',
    {
      params: {
        ticker: asset.ticker,
        market: asset.category,
        days: 12,
      },
    },
  );
  return data;
}

export async function fetchNewsForAsset(
  asset: WatchlistAsset,
  limit = 8,
): Promise<NewsSentimentResponse> {
  const market = categoryToNewsMarket(asset.category);
  const { data } = await apiClient.get<NewsSentimentResponse>('/news/sentiment', {
    params: {
      tickers: asset.ticker,
      market,
      limit,
      sort: 'LATEST',
    },
  });
  return data;
}
