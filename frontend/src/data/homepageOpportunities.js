import { apiService } from '../services/api';

const MARKET_REQUESTS = [
  { market: 'crypto', category: 'crypto', assetType: 'Crypto' },
  { market: 'stocks', category: 'stock', assetType: 'Stock' },
  { market: 'forex', category: 'forex', assetType: 'FX' },
  { market: 'futures', category: 'futures', assetType: 'Commodity' },
];

export const SCORE_WEIGHTS = {
  technical: 0.35,
  sentiment: 0.25,
  momentum: 0.25,
  confidence: 0.15,
};

export const MIN_OPPORTUNITY_CONFIDENCE = 60;

export const fallbackHomepageOpportunities = [
  ['Bitcoin', 'BTC', 'crypto', 'Crypto', 91, 88, 'High signal alignment'],
  ['NVIDIA', 'NVDA', 'stock', 'Stock', 89, 84, 'High confidence research item'],
  ['Gold', 'GOLD', 'futures', 'Commodity', 87, 82, 'Macro-sensitive candidate'],
  ['Ethereum', 'ETH', 'crypto', 'Crypto', 85, 80, 'Worth further investigation'],
  ['Microsoft', 'MSFT', 'stock', 'Stock', 84, 79, 'Stable research candidate'],
  ['Solana', 'SOL', 'crypto', 'Crypto', 83, 76, 'High activity signal'],
  ['EUR/USD', 'EUR/USD', 'forex', 'FX', 81, 78, 'Macro watchlist item'],
  ['Apple', 'AAPL', 'stock', 'Stock', 80, 75, 'Quality-led candidate'],
  ['Silver', 'SILVER', 'futures', 'Commodity', 79, 73, 'Volatility-aware candidate'],
  ['GBP/USD', 'GBP/USD', 'forex', 'FX', 78, 72, 'Event-sensitive pair'],
  ['Amazon', 'AMZN', 'stock', 'Stock', 77, 72, 'Research candidate'],
  ['Chainlink', 'LINK', 'crypto', 'Crypto', 76, 70, 'Infrastructure watchlist'],
  ['Tesla', 'TSLA', 'stock', 'Stock', 75, 68, 'High dispersion candidate'],
  ['USD/JPY', 'USD/JPY', 'forex', 'FX', 74, 71, 'Policy-sensitive pair'],
  ['Crude Oil', 'OIL', 'futures', 'Commodity', 73, 69, 'Supply-demand monitor'],
  ['Avalanche', 'AVAX', 'crypto', 'Crypto', 72, 67, 'Emerging activity signal'],
  ['Meta Platforms', 'META', 'stock', 'Stock', 71, 66, 'AI media watchlist'],
  ['AUD/USD', 'AUD/USD', 'forex', 'FX', 70, 65, 'Commodity-linked pair'],
  ['Natural Gas', 'NATGAS', 'futures', 'Commodity', 69, 64, 'Volatile research item'],
  ['Sui', 'SUI', 'crypto', 'Crypto', 68, 63, 'Early-stage watchlist'],
].map(([name, ticker, category, assetType, aiScore, confidenceScore, label], index) => ({
  rank: index + 1,
  name,
  ticker,
  symbol: ticker,
  category,
  type: assetType,
  assetType,
  aiScore,
  confidenceScore,
  label,
  price: null,
  change24h: null,
  volume: null,
  marketCap: null,
  drivers: ['Market structure', 'Momentum', 'Liquidity'],
  thesis: `${name} is included in the MVP fallback opportunity list for demo stability when live market APIs are unavailable.`,
  dataSource: 'fallback',
}));

const clamp = (value, min = 0, max = 100) => Math.min(max, Math.max(min, value));

const roundScore = (value) => Math.round(clamp(Number.isFinite(value) ? value : 0));

const parseNumber = (value) => {
  if (value === null || value === undefined || value === '') return null;
  if (typeof value === 'number') return Number.isFinite(value) ? value : null;
  const parsed = Number(String(value).replace(/[$,%\s,]/g, ''));
  return Number.isFinite(parsed) ? parsed : null;
};

const getRowValue = (row, keys) => {
  for (const key of keys) {
    if (row[key] !== undefined && row[key] !== null && row[key] !== '') return row[key];
  }
  return null;
};

const normalizeSymbol = (symbol) => {
  const raw = String(symbol || '').trim().toUpperCase();
  return raw
    .replace(/^X:/, '')
    .replace(/^C:/, '')
    .replace(/^T:/, '')
    .replace(/:USD$/, '')
    .replace(/USDT$/, '')
    .replace(/USD$/, '');
};

const cleanName = (name, ticker) => {
  const value = String(name || ticker || '').trim();
  return value
    .replace(/\s+-\s+United States dollar$/i, '')
    .replace(/\s+common stock$/i, '')
    || ticker;
};

const scoreLiquidity = (volume, marketCap) => {
  const liquidityBase = marketCap || volume;
  if (!liquidityBase || liquidityBase <= 0) return 50;
  return clamp(42 + Math.log10(liquidityBase) * 5.4);
};

const scoreMomentum = (change24h) => {
  if (change24h === null) return 50;
  return clamp(50 + change24h * 4.8);
};

const scoreTechnical = ({ change24h, volume, marketCap, technicalIndicators }) => {
  const liquidityScore = scoreLiquidity(volume, marketCap);
  const momentumScore = scoreMomentum(change24h);
  const rsi = parseNumber(technicalIndicators?.rsi);
  const rsiScore = rsi === null ? 55 : clamp(100 - Math.abs(55 - rsi) * 2.2);
  return roundScore(momentumScore * 0.46 + liquidityScore * 0.32 + rsiScore * 0.22);
};

const scoreSentiment = ({ sentiment, newsSentiment, change24h }) => {
  const directSentiment = parseNumber(sentiment ?? newsSentiment);
  if (directSentiment !== null) {
    return directSentiment <= 1 ? roundScore(50 + directSentiment * 50) : roundScore(directSentiment);
  }
  if (change24h === null) return 58;
  return roundScore(58 + clamp(change24h, -6, 6) * 2.3);
};

const scoreConfidence = ({ price, change24h, volume, marketCap, technicalIndicators }) => {
  let score = 46;
  if (price !== null) score += 14;
  if (change24h !== null) score += 14;
  if (volume !== null) score += 10;
  if (marketCap !== null) score += 6;
  if (technicalIndicators && Object.keys(technicalIndicators).length > 0) score += 6;
  return roundScore(score);
};

const labelForScore = (aiScore, confidenceScore) => {
  if (aiScore >= 88 && confidenceScore >= 80) return 'Very High';
  if (aiScore >= 82 && confidenceScore >= 72) return 'High';
  if (aiScore >= 74) return 'Moderate';
  return 'Watchlist';
};

const driversForOpportunity = ({ change24h, volume, marketCap, sentimentScore }) => {
  const drivers = [];
  if (change24h !== null && Math.abs(change24h) >= 2) drivers.push('Momentum');
  if (scoreLiquidity(volume, marketCap) >= 70) drivers.push('Liquidity');
  if (sentimentScore >= 65) drivers.push('Sentiment');
  return drivers.length ? drivers.slice(0, 3) : ['Market structure'];
};

const thesisForOpportunity = (item) => {
  const direction = item.change24h === null
    ? 'available market data'
    : `${item.change24h >= 0 ? 'positive' : 'negative'} 24h movement`;
  return `${item.name} ranks highly after combining ${direction}, liquidity, and confidence signals into the MVP opportunity score.`;
};

export const normalizeMarketRow = (row, marketConfig, sourceIndex = 0) => {
  const rawSymbol = getRowValue(row, ['ticker', 'symbol', 'code', 'currency_pair']);
  const ticker = normalizeSymbol(rawSymbol) || `${marketConfig.category.toUpperCase()}-${sourceIndex + 1}`;
  const price = parseNumber(getRowValue(row, ['price', 'current_price', 'close', 'last', 'vwap']));
  const change24h = parseNumber(getRowValue(row, ['change24h', 'change_24h_percent', 'change_percent', 'percent_change_24h', 'price_change_24h']));
  const volume = parseNumber(getRowValue(row, ['volume', 'volume_24h', 'day_volume', 'turnover']));
  const marketCap = parseNumber(getRowValue(row, ['marketCap', 'market_cap', 'market_capitalization']));
  const technicalIndicators = row.technical_indicators || row.indicators || {};
  const sentiment = getRowValue(row, ['sentiment', 'sentiment_score', 'social_sentiment']);
  const newsSentiment = getRowValue(row, ['news_sentiment', 'newsSentiment']);
  const technicalScore = scoreTechnical({ change24h, volume, marketCap, technicalIndicators });
  const sentimentScore = scoreSentiment({ sentiment, newsSentiment, change24h });
  const momentumScore = roundScore(scoreMomentum(change24h));
  const confidenceScore = scoreConfidence({ price, change24h, volume, marketCap, technicalIndicators });
  const aiScore = roundScore(
    technicalScore * SCORE_WEIGHTS.technical
      + sentimentScore * SCORE_WEIGHTS.sentiment
      + momentumScore * SCORE_WEIGHTS.momentum
      + confidenceScore * SCORE_WEIGHTS.confidence
  );

  const opportunity = {
    rank: 0,
    name: cleanName(getRowValue(row, ['name', 'asset_name', 'description']), ticker),
    ticker,
    symbol: ticker,
    category: marketConfig.category,
    type: marketConfig.assetType,
    assetType: marketConfig.assetType,
    aiScore,
    confidenceScore,
    label: labelForScore(aiScore, confidenceScore),
    price,
    change24h,
    volume,
    marketCap,
    technicalScore,
    sentimentScore,
    momentumScore,
    technicalIndicators,
    dataSource: row.provider || row.source || 'market_api',
  };

  return {
    ...opportunity,
    drivers: driversForOpportunity(opportunity),
    thesis: thesisForOpportunity(opportunity),
  };
};

export const rankHomepageOpportunities = (
  rows,
  { minConfidenceScore = MIN_OPPORTUNITY_CONFIDENCE, topN = 20 } = {}
) => rows
  .filter((item) => item && item.confidenceScore >= minConfidenceScore)
  .sort((a, b) => {
    if (b.aiScore !== a.aiScore) return b.aiScore - a.aiScore;
    if (b.confidenceScore !== a.confidenceScore) return b.confidenceScore - a.confidenceScore;
    return String(a.ticker).localeCompare(String(b.ticker));
  })
  .slice(0, topN)
  .map((item, index) => ({ ...item, rank: index + 1 }));

const extractMarketRows = (response) => {
  if (Array.isArray(response)) return response;
  if (response && Array.isArray(response.data)) return response.data;
  return [];
};

export const buildFallbackHomepageOpportunities = (topN = 20) => fallbackHomepageOpportunities
  .slice(0, topN)
  .map((item, index) => ({ ...item, rank: index + 1 }));

export const fetchHomepageOpportunities = async ({
  api = apiService,
  topN = 20,
  minConfidenceScore = MIN_OPPORTUNITY_CONFIDENCE,
} = {}) => {
  try {
    const responses = await Promise.allSettled(
      MARKET_REQUESTS.map((marketConfig) => api.getComprehensiveMarketData(marketConfig.market))
    );

    const normalizedRows = responses.flatMap((result, marketIndex) => {
      if (result.status !== 'fulfilled') return [];
      const marketConfig = MARKET_REQUESTS[marketIndex];
      return extractMarketRows(result.value)
        .map((row, rowIndex) => normalizeMarketRow(row, marketConfig, rowIndex))
        .filter((item) => item.ticker && item.name);
    });

    const ranked = rankHomepageOpportunities(normalizedRows, { minConfidenceScore, topN });
    return ranked.length ? ranked : buildFallbackHomepageOpportunities(topN);
  } catch {
    return buildFallbackHomepageOpportunities(topN);
  }
};

export const fetchHomepageOpportunitySets = async (options = {}) => {
  const top20 = await fetchHomepageOpportunities(options);
  return {
    top20,
    top3: top20.slice(0, 3),
  };
};

export const homepageOpportunities = buildFallbackHomepageOpportunities(20);

export const topHomepageOpportunities = homepageOpportunities.slice(0, 3);
