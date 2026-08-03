/**
 * Shared mock factories for CrossSource and Dashboard tests.
 * All fixtures are plain objects that can be spread or overridden per test.
 *
 * Usage:
 *   import { mockNewsSummary, mockSocialResponse, FIXTURE_SUCCESS } from './service-mock-utils';
 */

// ── Mock News Fixtures ──────────────────────────────────────────
export const mockNewsFeed = (overrides = {}) => ({
  success: true,
  status: 'ok',
  summary: {
    asset_sentiment: {
      average_sentiment: 0.35,
      sentiment_score: 0.35,
      confidence: 0.82,
      item_count: 28,
      scope: 'asset_specific',
      latest_timestamp: new Date().toISOString(),
    },
  },
  items: Array.from({ length: 28 }, (_, i) => ({
    title: `News article ${i + 1}`,
    sentiment_score: 0.3 + (i % 5) * 0.05,
    confidence: 0.7 + (i % 3) * 0.1,
    source: `source_${i % 5}`,
    published_at: new Date(Date.now() - 3600000 * i).toISOString(),
  })),
  ...overrides,
});

export const mockNewsSummary = (overrides = {}) => ({
  success: true,
  summary: {
    asset_sentiment: {
      average_sentiment: 0.42,
      confidence: 0.78,
      item_count: 22,
      scope: 'asset_specific',
    },
  },
  ...overrides,
});

// ── Mock Social (Reddit) Fixtures ───────────────────────────────
export const mockSocialResponse = (overrides = {}) => ({
  success: true,
  subreddit: 'Bitcoin',
  posts: Array.from({ length: 40 }, (_, i) => ({
    title: `Reddit post ${i + 1} about crypto`,
    selftext: `Discussion content ${i + 1}`,
    score: 150 + i * 5,
    num_comments: 20 + i,
    created_utc: Math.floor(Date.now() / 1000) - 3600 * i,
    sentiment_score: 0.25 + (i % 4) * 0.1,
    author: `user_${i % 12}`,
  })),
  ...overrides,
});

// ── Mock Government Fixtures ────────────────────────────────────
export const mockGovernmentPage = (overrides = {}) => ({
  success: true,
  global_score: 0.15,
  global_sentiment: 0.15,
  risk_score: 0.25,
  item_count: 15,
  scope: 'government_macro_context',
  last_updated: new Date().toISOString(),
  events: Array.from({ length: 15 }, (_, i) => ({
    title: `Policy event ${i + 1}`,
    sentiment_score: 0.1 + (i % 3) * 0.05,
    event_date: new Date(Date.now() - 86400000 * i).toISOString(),
  })),
  ...overrides,
});

export const mockGovernmentSummary = (overrides = {}) => ({
  success: true,
  global_sentiment: 0.10,
  scope: 'global_macro',
  ...overrides,
});

// ── Mock Calendar Fixtures ──────────────────────────────────────
export const mockCalendarResponse = (overrides = {}) => ({
  success: true,
  events: [
    { country: 'US', countryName: 'United States', title: 'FOMC Meeting',
      start: new Date(Date.now() + 86400000 * 4).toISOString(),
      impactTier: 'high', dayOffset: 4,
    },
  ],
  ...overrides,
});

// ── Composite Fixtures (预组装的测试场景) ───────────────────────

/** All three sources return valid data (happy path). */
export const FIXTURE_SUCCESS = {
  news: mockNewsFeed(),
  social: mockSocialResponse(),
  government: mockGovernmentPage(),
  calendar: mockCalendarResponse(),
};

/** All three sources fail. */
export const FIXTURE_ALL_FAIL = {
  news: { success: false, error: 'news service unavailable' },
  social: { success: false, error: 'social data timeout' },
  government: { success: false, error: 'gov data error' },
  calendar: { success: false },
};

/** One source (government) fails, others succeed. */
export const FIXTURE_PARTIAL_FAIL = {
  news: mockNewsFeed(),
  social: mockSocialResponse(),
  government: { success: false, error: 'government service error' },
  calendar: mockCalendarResponse(),
};

/** All succeed but with empty/no-score data. */
export const FIXTURE_EMPTY = {
  news: mockNewsFeed({
    summary: { asset_sentiment: { average_sentiment: null, item_count: 0 } },
    items: [],
  }),
  social: mockSocialResponse({
    posts: [],
  }),
  government: mockGovernmentPage({
    global_score: null,
    item_count: 0,
  }),
  calendar: { success: true, events: [] },
};

/** Government is negative while news/social are positive (sign conflict). */
export const FIXTURE_SIGN_CONFLICT = {
  news: mockNewsFeed({
    summary: { asset_sentiment: { average_sentiment: 0.55, item_count: 20 } },
  }),
  social: mockSocialResponse({
    posts: Array.from({ length: 30 }, (_, i) => ({
      ...mockSocialResponse().posts[0],
      sentiment_score: 0.40,
      created_utc: Math.floor(Date.now() / 1000) - 3600 * i,
    })),
  }),
  government: mockGovernmentPage({
    global_score: -0.45,
    global_sentiment: -0.45,
  }),
  calendar: mockCalendarResponse(),
};

// ── Dashboard Fixtures ──────────────────────────────────────────
export const mockPreferenceAssets = () => [
  { ticker: 'BTC', name: 'Bitcoin', category: 'crypto', crypto_id: 1 },
  { ticker: 'ETH', name: 'Ethereum', category: 'crypto', crypto_id: 2 },
  { ticker: 'AAPL', name: 'Apple Inc.', category: 'stock', crypto_id: null },
];

export const mockTickerData = () =>
  Array.from({ length: 30 }, (_, i) => {
    const d = new Date();
    d.setDate(d.getDate() - (29 - i));
    return {
      timestamp: d.toISOString(),
      close: 45000 + Math.sin(i / 5) * 2000 + i * 100,
      open: 44800 + Math.sin(i / 5) * 1800 + i * 100,
      high: 45500 + Math.sin(i / 5) * 2200 + i * 100,
      low: 44500 + Math.sin(i / 5) * 1600 + i * 100,
      volume: 1e9 + Math.random() * 5e8,
    };
  });

export const mockHistoricalTickerResponse = (overrides = {}) => ({
  success: true,
  data: mockTickerData(),
  ...overrides,
});

export const mockSelectedAssetBTC = () => ({
  ticker: 'BTC',
  name: 'Bitcoin',
  category: 'crypto',
  crypto_id: 1,
});
