import { apiClient } from '@/src/api/client';
import type { HistoricalMarket, NewsSentimentResponse } from '@/src/api/market';
import type { WatchlistAsset } from '@/src/types/watchlist';

export type RedditPost = {
  id?: string;
  title?: string;
  content?: string;
  created_utc?: number;
  subreddit?: string;
  url?: string;
  permalink?: string;
  author?: string;
  score?: number;
  num_comments?: number;
  sentiment_label?: string;
};

export type RedditResponse = {
  success: boolean;
  posts?: RedditPost[];
  message?: string;
};

export type GovernmentCountry = {
  country_code: string;
  country_name?: string;
  score?: number;
  label?: string;
  article_count?: number;
};

export type GovernmentGlobalResponse = {
  global_score?: number;
  global_label?: string;
  countries_count?: number;
};

export type GovernmentCountriesResponse = {
  countries?: GovernmentCountry[];
};

export type WhaleTransaction = {
  hash?: string;
  value_btc?: number;
  value_usd?: number;
  time?: string;
  senders?: string[];
  receivers?: string[];
};

export type WhaleResponse = {
  success: boolean;
  transactions?: WhaleTransaction[];
  message?: string;
};

export type MarketShakeSummary = {
  assets?: unknown[];
  events_count?: number;
  assets_count?: number;
};

export type SentimentSummaryResponse = {
  success?: boolean;
  average_sentiment_score?: number;
  dominant_sentiment?: string;
  total_articles?: number;
  scored_articles?: number;
  positive_count?: number;
  negative_count?: number;
  neutral_count?: number;
  message?: string;
};

export type SocialSentimentSummaryResponse = {
  success?: boolean;
  average_sentiment_score?: number;
  dominant_sentiment?: string;
  total_posts?: number;
  positive_count?: number;
  negative_count?: number;
  neutral_count?: number;
  error?: string;
  message?: string;
};

export type SentimentNewsItem = {
  title?: string;
  time_published?: string;
  overall_sentiment_score?: string | number;
  overall_sentiment_label?: string;
  ticker_sentiment?: Array<{ ticker: string; relevance_score?: string; ticker_sentiment_score?: string }>;
  ticker_sentiments?: Array<{ ticker: string; relevance_score?: string; ticker_sentiment_score?: string }>;
};

export type SentimentNewsResponse = {
  success?: boolean;
  items?: SentimentNewsItem[];
  count?: number;
  provider?: string;
};

export async function fetchRedditPosts(subreddit: string, limit = 15): Promise<RedditResponse> {
  const { data } = await apiClient.get<RedditResponse>(`/reddit/subreddit/${subreddit}`, {
    params: { sort: 'hot', limit, timeframe: 'day' },
  });
  return data;
}

export async function fetchGovernmentGlobal(): Promise<GovernmentGlobalResponse> {
  const { data } = await apiClient.get<GovernmentGlobalResponse>('/government/global');
  return data;
}

export async function fetchGovernmentCountries(): Promise<GovernmentCountriesResponse> {
  const { data } = await apiClient.get<GovernmentCountriesResponse>('/government/countries');
  return data;
}

export async function fetchWhaleTransactions(symbol = 'btc'): Promise<WhaleResponse> {
  const { data } = await apiClient.get<WhaleResponse>(`/whale/${symbol.toLowerCase()}`);
  return data;
}

export async function fetchMarketShakeSummary(): Promise<MarketShakeSummary> {
  const { data } = await apiClient.get<MarketShakeSummary>('/market-shake/summary');
  return data;
}

export async function fetchNewsSentimentSummary(
  market: string,
  windowHours = 24,
): Promise<SentimentSummaryResponse> {
  const { data } = await apiClient.get<SentimentSummaryResponse>('/news/sentiment/summary', {
    params: { market, window_hours: windowHours, limit: 1000 },
  });
  return data;
}

export async function fetchSocialSentimentSummary(
  windowHours = 24,
): Promise<SocialSentimentSummaryResponse> {
  const { data } = await apiClient.get<SocialSentimentSummaryResponse>('/social/sentiment/summary', {
    params: { window_hours: windowHours, limit: 100 },
    timeout: 60000,
  });
  return data;
}

export async function fetchSentimentNews(
  tickers: string[],
  market?: string,
): Promise<SentimentNewsResponse> {
  const params: Record<string, string | number> = {
    tickers: tickers.join(','),
    limit: 200,
    sort: 'LATEST',
  };
  if (market) {
    params.market = market;
  }
  const { data } = await apiClient.get<SentimentNewsResponse>('/news/sentiment', { params });
  return data;
}

export function resolveSubreddit(asset: WatchlistAsset | null): string {
  if (!asset?.ticker) return 'CryptoCurrency';

  const ticker = asset.ticker.toLowerCase().replace('/', '');
  const category = asset.category?.toLowerCase();

  if (category === 'crypto') {
    const map: Record<string, string> = {
      btc: 'Bitcoin',
      eth: 'ethereum',
      sol: 'solana',
      ada: 'cardano',
      doge: 'dogecoin',
      xrp: 'Ripple',
      link: 'Chainlink',
      avax: 'Avax',
      bnb: 'binance',
    };
    return map[ticker] || 'CryptoCurrency';
  }

  if (category === 'stock') {
    const map: Record<string, string> = {
      aapl: 'AAPL',
      googl: 'google',
      msft: 'microsoft',
      tsla: 'teslainvestorsclub',
      amzn: 'amazon',
      nvda: 'NVDA_Stock',
      meta: 'facebook',
    };
    return map[ticker] || 'stocks';
  }

  if (category === 'forex') return 'Forex';
  if (category === 'futures') return 'FuturesTrading';
  return 'CryptoCurrency';
}

export function groupAssetsByCategory(assets: WatchlistAsset[]) {
  const groups: Record<string, string[]> = {
    crypto: [],
    stock: [],
    forex: [],
    futures: [],
  };

  assets.forEach((asset) => {
    const category = asset.category?.toLowerCase();
    if (category && groups[category]) {
      groups[category].push(asset.ticker);
    }
  });

  return Object.entries(groups)
    .filter(([, tickers]) => tickers.length > 0)
    .map(([category, tickers]) => ({
      category,
      tickers,
      historicalMarket: (category === 'stock'
        ? 'stocks'
        : category === 'forex' || category === 'futures'
          ? 'forex'
          : 'crypto') as HistoricalMarket,
    }));
}

export type TradeComparisonStat = {
  ticker: string;
  currentPrice: number;
  changePercent: number;
};

export async function fetchTradeComparisonStats(
  tickers: string[],
  market: HistoricalMarket,
): Promise<TradeComparisonStat[]> {
  const endDate = new Date();
  const startDate = new Date();
  startDate.setMonth(endDate.getMonth() - 1);

  const formatDate = (date: Date) => date.toISOString().split('T')[0];
  const start = formatDate(startDate);
  const end = formatDate(endDate);

  const results = await Promise.all(
    tickers.map(async (ticker) => {
      try {
        const { data } = await apiClient.get<{
          success: boolean;
          data?: Array<{ close: number }>;
        }>('/historical/ticker', {
          params: { ticker, start_date: start, end_date: end, market },
        });

        const points = data.data ?? [];
        if (!data.success || points.length < 2) {
          return null;
        }

        const first = points[0].close;
        const last = points[points.length - 1].close;
        const changePercent = first ? ((last - first) / first) * 100 : 0;

        return {
          ticker,
          currentPrice: last,
          changePercent,
        };
      } catch {
        return null;
      }
    }),
  );

  return results.filter((item): item is TradeComparisonStat => item !== null);
}

export type { NewsSentimentResponse };
