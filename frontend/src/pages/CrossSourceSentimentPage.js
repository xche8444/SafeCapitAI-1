import React, { useEffect, useMemo, useState } from 'react';
import { useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import { ArrowLeft, BarChart3, Globe2, Newspaper, RefreshCw, Scale, Users } from 'lucide-react';
import { apiService } from '../services/api';
import { messageIntelligenceService } from '../services/messageIntelligenceService';

const REDDIT_POST_LIMIT = 50;
const MESSAGE_NEWS_LIMIT = 30;
const FALLBACK_NEWS_LIMIT = 100;

const SOURCE_BASE_WEIGHTS = {
  news: 0.4,
  social: 0.35,
  government: 0.25,
};

const RISK_COMPONENT_WEIGHTS = {
  coverage: 0.25,
  relevance: 0.30,
  freshness: 0.15,
  confidence: 0.15,
  sourceType: 0.15,
};

const SOURCE_TARGET_COUNTS = {
  news: 30,
  social: 50,
  government: 20,
};

const DEFAULT_FRESHNESS_RISK = {
  news: 0.30,
  social: 0.25,
  government: 0.35,
};

const DEFAULT_CONFIDENCE_RISK = {
  news: 0.25,
  social: 0.40,
  government: 0.30,
};

const SOURCE_TYPE_RISK = {
  news: 0.20,
  social: 0.50,
  government: 0.25,
};

const MIN_VALID_SOURCE_RELIABILITY = 0.05;

const TIMESTAMP_FIELDS = [
  'latestTimestamp',
  'latest_timestamp',
  'publishedAt',
  'published_at',
  'published_at_utc',
  'postedAt',
  'posted_at',
  'createdAt',
  'created_at',
  'created_utc',
  'updatedAt',
  'updated_at',
  'timestamp',
  'date',
  'news_datetime',
  'event_date',
  'analyzed_at',
];

const CONFIDENCE_FIELDS = [
  'confidence',
  'confidenceScore',
  'confidence_score',
  'sentimentConfidence',
  'sentiment_confidence',
  'relevanceScore',
  'relevance_score',
  'averageConfidence',
  'average_confidence',
  'modelConfidence',
  'model_confidence',
];

const SCORE_FIELDS = [
  'sentiment_score',
  'sentimentScore',
  'signed_sentiment',
  'average_sentiment',
  'overallSentimentScore',
  'overall_sentiment_score',
  'score',
];

const GOVERNMENT_SCORE_FIELDS = [
  'sentiment_score',
  'sentimentScore',
  'signed_sentiment',
  'global_sentiment',
  'overall_sentiment',
  'average_sentiment',
  'score',
  'risk_score',
  'global_score',
  'overall_score',
];

const FALLBACK_ASSET = {
  symbol: 'BTC',
  name: 'Bitcoin',
  assetType: 'crypto',
  market: 'crypto',
};

function toFiniteNumber(value) {
  if (value === null || value === undefined || value === '') return null;
  const numeric = Number(value);
  return Number.isFinite(numeric) ? numeric : null;
}

function clampScore(score) {
  const numeric = toFiniteNumber(score);
  if (numeric === null) return null;
  if (numeric > 1 && numeric <= 100) {
    return Math.max(-1, Math.min(1, (numeric - 50) / 50));
  }
  return Math.max(-1, Math.min(1, numeric));
}

function extractFirstValidScore(object, candidateFields) {
  if (!object || typeof object !== 'object') return null;
  for (const field of candidateFields) {
    const value = clampScore(object[field]);
    if (value !== null) return value;
  }
  return null;
}

function firstNonNull(...values) {
  for (const value of values) {
    if (value !== null && value !== undefined && value !== '') return value;
  }
  return null;
}

function averageValidScores(items, candidateFields) {
  const rows = Array.isArray(items) ? items : [];
  const scores = rows
    .map((item) => extractFirstValidScore(item, candidateFields))
    .filter((score) => score !== null);
  if (scores.length === 0) return { score: null, count: 0 };
  return {
    score: scores.reduce((total, score) => total + score, 0) / scores.length,
    count: scores.length,
  };
}

function normalizeTimestamp(value) {
  if (value === null || value === undefined || value === '') return null;
  let timestamp = null;

  if (typeof value === 'number') {
    timestamp = value < 10000000000 ? value * 1000 : value;
  } else if (typeof value === 'string') {
    const numeric = Number(value);
    timestamp = Number.isFinite(numeric)
      ? (numeric < 10000000000 ? numeric * 1000 : numeric)
      : new Date(value).getTime();
  }

  return Number.isFinite(timestamp) ? new Date(timestamp).toISOString() : null;
}

function extractTimestampFromObject(object) {
  if (!object || typeof object !== 'object') return null;

  for (const field of TIMESTAMP_FIELDS) {
    const timestamp = normalizeTimestamp(object[field]);
    if (timestamp) return timestamp;
  }

  return null;
}

function latestIsoTimestamp(...timestamps) {
  const parsed = timestamps
    .filter(Boolean)
    .map((value) => new Date(value).getTime())
    .filter((value) => Number.isFinite(value));

  return parsed.length ? new Date(Math.max(...parsed)).toISOString() : null;
}

function extractLatestTimestamp(payload, items = []) {
  const nestedPayloads = [
    payload,
    payload?.summary,
    payload?.summary?.asset_sentiment,
    payload?.asset_sentiment,
    payload?.data,
  ];
  const payloadTimestamp = latestIsoTimestamp(
    ...nestedPayloads.map((entry) => extractTimestampFromObject(entry))
  );
  const itemTimestamp = latestIsoTimestamp(
    ...(Array.isArray(items) ? items : []).map((item) => extractTimestampFromObject(item))
  );

  return latestIsoTimestamp(payloadTimestamp, itemTimestamp);
}

function normalizeConfidence(value) {
  const numeric = toFiniteNumber(value);
  if (numeric === null) return null;
  if (numeric > 1 && numeric <= 100) return clamp01(numeric / 100);
  return clamp01(numeric);
}

function extractConfidenceValues(object) {
  if (!object || typeof object !== 'object') return [];

  return CONFIDENCE_FIELDS
    .map((field) => normalizeConfidence(object[field]))
    .filter((value) => value !== null);
}

function extractAverageConfidence(payload, items = []) {
  const nestedPayloads = [
    payload,
    payload?.summary,
    payload?.summary?.asset_sentiment,
    payload?.asset_sentiment,
    payload?.data,
  ];
  const values = [
    ...nestedPayloads.flatMap((entry) => extractConfidenceValues(entry)),
    ...(Array.isArray(items) ? items : []).flatMap((item) => extractConfidenceValues(item)),
  ];

  if (!values.length) return null;
  return values.reduce((sum, value) => sum + value, 0) / values.length;
}

function extractSourceMetadata(payload, items = []) {
  return {
    latestTimestamp: extractLatestTimestamp(payload, items),
    confidence: extractAverageConfidence(payload, items),
  };
}

function getSentimentLabel(score) {
  const numeric = toFiniteNumber(score);
  if (numeric === null) return 'Unavailable';
  if (numeric > 0.15) return 'Positive';
  if (numeric < -0.15) return 'Negative';
  return 'Neutral';
}

function normalizeAssetType(value) {
  const raw = `${value || ''}`.trim().toLowerCase();
  if (raw === 'stocks' || raw === 'equity') return 'stock';
  if (raw === 'fx') return 'forex';
  if (raw === 'commodity' || raw === 'commodities') return 'futures';
  if (['crypto', 'stock', 'forex', 'futures', 'market'].includes(raw)) return raw;
  return '';
}

function inferAssetType(symbol, name) {
  const upper = `${symbol || ''}`.trim().toUpperCase();
  const text = `${symbol || ''} ${name || ''}`.toLowerCase();
  if (['BTC', 'ETH', 'SOL'].includes(upper)) return 'crypto';
  if (upper === 'AAPL' || text.includes('apple')) return 'stock';
  if (upper.includes('/') || /^[A-Z]{6}$/.test(upper)) return 'forex';
  return 'crypto';
}

function normalizeAssetFromInputs(locationState, searchParams) {
  const selectedAsset = locationState?.selectedAsset || null;
  const effectiveCoin = locationState?.effectiveCoin || null;

  const symbol =
    searchParams.get('asset')
    || searchParams.get('symbol')
    || selectedAsset?.ticker
    || selectedAsset?.symbol
    || effectiveCoin?.symbol
    || FALLBACK_ASSET.symbol;

  const name =
    searchParams.get('display_name')
    || searchParams.get('name')
    || selectedAsset?.name
    || effectiveCoin?.name
    || FALLBACK_ASSET.name;

  const rawAssetType =
    searchParams.get('asset_type')
    || searchParams.get('assetType')
    || selectedAsset?.category
    || effectiveCoin?.category
    || '';

  const assetType = normalizeAssetType(rawAssetType) || inferAssetType(symbol, name);
  const market = assetType === 'stock' ? 'stock' : assetType || FALLBACK_ASSET.market;

  return {
    symbol: `${symbol || FALLBACK_ASSET.symbol}`.trim().toUpperCase(),
    name: `${name || symbol || FALLBACK_ASSET.name}`.trim(),
    assetType,
    market,
  };
}

function subredditForAsset(asset) {
  const ticker = `${asset?.symbol || ''}`.toLowerCase();
  const category = `${asset?.assetType || asset?.market || ''}`.toLowerCase();

  if (category === 'crypto') {
    const cryptoSubredditMap = {
      btc: 'Bitcoin',
      eth: 'ethereum',
      sol: 'solana',
      ada: 'cardano',
      doge: 'dogecoin',
      xrp: 'Ripple',
      matic: 'maticnetwork',
      dot: 'dot',
      link: 'Chainlink',
      avax: 'Avax',
      usdt: 'Tether',
      bnb: 'binance',
      usdc: 'Coinbase',
    };
    return cryptoSubredditMap[ticker] || 'CryptoCurrency';
  }

  if (category === 'stock') {
    const stockSubredditMap = {
      aapl: 'AAPL',
      googl: 'google',
      msft: 'microsoft',
      tsla: 'teslainvestorsclub',
      amzn: 'amazon',
      nvda: 'NVDA_Stock',
      meta: 'facebook',
    };
    return stockSubredditMap[ticker] || 'stocks';
  }

  if (category === 'forex') return 'Forex';
  if (category === 'futures') return 'FuturesTrading';
  return 'CryptoCurrency';
}

function extractItems(payload) {
  if (!payload || typeof payload !== 'object') return [];
  return (
    (Array.isArray(payload.items) && payload.items)
    || (Array.isArray(payload.articles) && payload.articles)
    || (Array.isArray(payload.posts) && payload.posts)
    || (Array.isArray(payload.feed) && payload.feed)
    || (Array.isArray(payload.feed_preview) && payload.feed_preview)
    || (Array.isArray(payload.data) && payload.data)
    || (Array.isArray(payload.data?.items) && payload.data.items)
    || (Array.isArray(payload.data?.articles) && payload.data.articles)
    || (Array.isArray(payload.data?.feed_preview) && payload.data.feed_preview)
    || []
  );
}

function sourceResult(overrides) {
  return {
    score: null,
    count: 0,
    scope: 'unknown',
    status: 'empty',
    endpoint: '',
    error: null,
    ...overrides,
  };
}

function governmentScopeFromPayload(payload, selectedAsset) {
  const responseSymbol = `${payload?.asset?.symbol || payload?.asset?.canonical_asset || ''}`.trim().toUpperCase();
  const responseAssetType = `${payload?.asset?.asset_type || payload?.asset?.assetType || ''}`.trim().toLowerCase();
  const selectedSymbol = `${selectedAsset?.symbol || ''}`.trim().toUpperCase();
  const { feedCanonicalAssets, feedAssetTypes, directnessValues } = governmentFeedMetadata(payload);
  const marketAssetCount = feedCanonicalAssets.filter((value) => value === 'MARKET').length;
  const selectedAssetCount = feedCanonicalAssets.filter((value) => value === selectedSymbol).length;

  if (responseSymbol === 'MARKET' || responseAssetType === 'market') {
    return 'government_macro_context';
  }
  if (feedAssetTypes.includes('market')) {
    return 'government_macro_context';
  }
  if (feedCanonicalAssets.length > 0 && marketAssetCount > feedCanonicalAssets.length / 2) {
    return 'government_macro_context';
  }
  if (directnessValues.includes('macro-lens')) {
    return 'government_macro_context';
  }
  if (
    responseSymbol
    && selectedSymbol
    && responseSymbol === selectedSymbol
    && feedCanonicalAssets.length > 0
    && selectedAssetCount === feedCanonicalAssets.length
  ) {
    return 'asset_related_government';
  }
  return 'government_macro_context';
}

function governmentFeedMetadata(payload) {
  const feedItems = [
    ...(Array.isArray(payload?.feed_preview) ? payload.feed_preview : []),
    ...(Array.isArray(payload?.items) ? payload.items : []),
    ...(Array.isArray(payload?.feed) ? payload.feed : []),
  ];
  const seen = new Set();
  const uniqueItems = feedItems.filter((item) => {
    const key = `${item?.canonical_url || item?.url || ''}:${item?.title || item?.headline || ''}`;
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
  const feedCanonicalAssets = uniqueItems
    .map((item) => `${item?.canonical_asset || item?.symbol || ''}`.trim().toUpperCase())
    .filter(Boolean);
  const feedAssetTypes = uniqueItems
    .map((item) => `${item?.asset_type || item?.assetType || ''}`.trim().toLowerCase())
    .filter(Boolean);
  const directnessValues = uniqueItems
    .map((item) => `${item?.module_metadata?.directness || item?.moduleMetadata?.directness || ''}`.trim().toLowerCase())
    .filter(Boolean);

  return { feedCanonicalAssets, feedAssetTypes, directnessValues };
}

function logGovernmentScopeCheck(endpoint, body, selectedAsset, extracted) {
  const { feedCanonicalAssets, feedAssetTypes, directnessValues } = governmentFeedMetadata(body);
  console.log('[CrossSourceSentiment] Government scope check:', {
    endpoint,
    selectedSymbol: selectedAsset.symbol,
    responseAsset: body?.asset,
    feedCanonicalAssets,
    feedAssetTypes,
    directnessValues,
    extractedScope: extracted.scope,
    score: extracted.score,
    count: extracted.count,
  });
}

function extractGovernmentScoreAndCount(payload, selectedAsset) {
  const summary = payload?.summary || {};
  const assetSentiment = summary?.asset_sentiment || {};
  const generalSentiment = summary?.general_news_sentiment || {};
  const sourceBreakdown = Array.isArray(payload?.coverage?.source_breakdown)
    ? payload.coverage.source_breakdown
    : [];

  const nestedScore = firstNonNull(
    extractFirstValidScore(assetSentiment, ['average_sentiment', 'sentiment_score', ...GOVERNMENT_SCORE_FIELDS]),
    extractFirstValidScore(generalSentiment, ['average_sentiment', 'sentiment_score', ...GOVERNMENT_SCORE_FIELDS]),
    extractFirstValidScore(summary, GOVERNMENT_SCORE_FIELDS),
    extractFirstValidScore(payload, GOVERNMENT_SCORE_FIELDS)
  );

  const score = nestedScore !== null
    ? nestedScore
    : averageValidScores(sourceBreakdown, ['average_sentiment', 'sentiment_score', ...GOVERNMENT_SCORE_FIELDS]).score;

  const sourceBreakdownCount = sourceBreakdown.reduce((total, item) => {
    const count = toFiniteNumber(item?.article_count ?? item?.count ?? item?.matched_articles);
    return total + (count || 0);
  }, 0);

  const count = Number(firstNonNull(
    assetSentiment?.article_count,
    assetSentiment?.matched_articles,
    generalSentiment?.article_count,
    payload?.coverage?.matched_article_count,
    extractItems(payload).length,
    sourceBreakdownCount
  ) || 0);

  return {
    score,
    count,
    scope: governmentScopeFromPayload(payload, selectedAsset),
  };
}

function clamp01(value) {
  if (!Number.isFinite(value)) return 1;
  return Math.min(1, Math.max(0, value));
}

function calculateCoverageRisk(count, targetCount) {
  if (!Number.isFinite(count) || count <= 0) return 1;
  if (!Number.isFinite(targetCount) || targetCount <= 0) return 1;

  return clamp01(1 - count / targetCount);
}

function calculateRelevanceRisk(scope) {
  if (!scope) return 0.85;

  const normalizedScope = String(scope).toLowerCase();

  if (normalizedScope === 'asset_specific') return 0.10;
  if (normalizedScope === 'asset_related_subreddit') return 0.20;
  if (normalizedScope === 'asset_related_government') return 0.25;
  if (normalizedScope === 'government_macro_context') return 0.65;
  if (normalizedScope === 'global_macro') return 0.75;

  if (normalizedScope.includes('asset')) return 0.35;
  if (normalizedScope.includes('macro')) return 0.65;
  if (normalizedScope.includes('global')) return 0.75;

  return 0.85;
}

function calculateFreshnessRisk(source, sourceKey) {
  const candidates = [
    source?.latestTimestamp,
    source?.latest_timestamp,
    source?.publishedAt,
    source?.published_at,
    source?.updatedAt,
    source?.updated_at,
    source?.timestamp,
  ].filter(Boolean);

  if (!candidates.length) {
    return DEFAULT_FRESHNESS_RISK[sourceKey] ?? 0.35;
  }

  const parsedTimes = candidates
    .map((value) => normalizeTimestamp(value))
    .map((value) => new Date(value).getTime())
    .filter((value) => Number.isFinite(value));

  if (!parsedTimes.length) {
    return DEFAULT_FRESHNESS_RISK[sourceKey] ?? 0.35;
  }

  const latestTime = Math.max(...parsedTimes);
  const ageHours = Math.max(0, (Date.now() - latestTime) / (1000 * 60 * 60));
  const maxAgeHoursBySource = {
    news: 72,
    social: 24,
    government: 168,
  };
  const maxAgeHours = maxAgeHoursBySource[sourceKey] ?? 72;

  return clamp01(ageHours / maxAgeHours);
}

function calculateConfidenceRisk(source, sourceKey) {
  const candidates = [
    source?.confidence,
    source?.sentimentConfidence,
    source?.sentiment_confidence,
    source?.relevanceScore,
    source?.relevance_score,
    source?.averageConfidence,
    source?.average_confidence,
  ];

  const valid = candidates
    .map((value) => normalizeConfidence(value))
    .filter((value) => value !== null);

  if (!valid.length) {
    return DEFAULT_CONFIDENCE_RISK[sourceKey] ?? 0.35;
  }

  const avgConfidence = valid.reduce((sum, value) => sum + value, 0) / valid.length;

  return clamp01(1 - avgConfidence);
}

function combineRiskComponents(components) {
  const risk =
    RISK_COMPONENT_WEIGHTS.coverage * components.coverageRisk +
    RISK_COMPONENT_WEIGHTS.relevance * components.relevanceRisk +
    RISK_COMPONENT_WEIGHTS.freshness * components.freshnessRisk +
    RISK_COMPONENT_WEIGHTS.confidence * components.confidenceRisk +
    RISK_COMPONENT_WEIGHTS.sourceType * components.sourceTypeRisk;

  return clamp01(risk);
}

function buildRiskBreakdown(source, sourceKey) {
  if (!source || !Number.isFinite(source.score) || !source.count) {
    const components = {
      coverageRisk: 1,
      relevanceRisk: 1,
      freshnessRisk: 1,
      confidenceRisk: 1,
      sourceTypeRisk: SOURCE_TYPE_RISK[sourceKey] ?? 1,
    };

    return {
      risk: 1,
      components,
    };
  }

  const components = {
    coverageRisk: calculateCoverageRisk(
      Number(source.count),
      SOURCE_TARGET_COUNTS[sourceKey]
    ),
    relevanceRisk: calculateRelevanceRisk(source.scope, sourceKey),
    freshnessRisk: calculateFreshnessRisk(source, sourceKey),
    confidenceRisk: calculateConfidenceRisk(source, sourceKey),
    sourceTypeRisk: SOURCE_TYPE_RISK[sourceKey] ?? 0.35,
  };

  return {
    risk: combineRiskComponents(components),
    components,
  };
}

function getRiskLabel(risk) {
  if (risk === null || risk === undefined) return 'Unavailable';
  if (risk < 0.25) return 'Low';
  if (risk < 0.5) return 'Medium';
  if (risk < 0.75) return 'High';
  return 'Very High';
}

function getRiskClassName(risk) {
  const label = getRiskLabel(risk);
  if (label === 'Low') return 'text-green-600 dark:text-green-400';
  if (label === 'Medium') return 'text-orange-600 dark:text-orange-300';
  if (label === 'High') return 'text-red-500';
  if (label === 'Very High') return 'text-red-700 dark:text-red-400';
  return 'text-muted-foreground';
}

function calculateRiskAdjustedOverall(news, social, government) {
  const newsRiskBreakdown = buildRiskBreakdown(news, 'news');
  const socialRiskBreakdown = buildRiskBreakdown(social, 'social');
  const governmentRiskBreakdown = buildRiskBreakdown(government, 'government');
  const candidates = [
    {
      key: 'news',
      label: 'News',
      score: news.score,
      count: news.count,
      scope: news.scope,
      status: news.status,
      baseWeight: SOURCE_BASE_WEIGHTS.news,
      risk: newsRiskBreakdown.risk,
      riskComponents: newsRiskBreakdown.components,
    },
    {
      key: 'social',
      label: 'Reddit / Social',
      score: social.score,
      count: social.count,
      scope: social.scope,
      status: social.status,
      baseWeight: SOURCE_BASE_WEIGHTS.social,
      risk: socialRiskBreakdown.risk,
      riskComponents: socialRiskBreakdown.components,
    },
    {
      key: 'government',
      label: 'Government / Macro',
      score: government.score,
      count: government.count,
      scope: government.scope,
      status: government.status,
      baseWeight: SOURCE_BASE_WEIGHTS.government,
      risk: governmentRiskBreakdown.risk,
      riskComponents: governmentRiskBreakdown.components,
    },
  ];

  const weightedCandidates = candidates.map((source) => {
    const reliability = Number.isFinite(source.score)
      ? Math.max(MIN_VALID_SOURCE_RELIABILITY, 1 - source.risk)
      : 0;
    return {
      ...source,
      adjustedWeight: source.baseWeight * reliability,
      finalWeight: 0,
    };
  });

  const totalAdjustedWeight = weightedCandidates.reduce(
    (sum, source) => sum + source.adjustedWeight,
    0
  );

  if (totalAdjustedWeight <= 0) {
    return {
      overallScore: null,
      weightingMode: 'risk_adjusted',
      weights: weightedCandidates,
    };
  }

  const weights = weightedCandidates.map((source) => ({
    ...source,
    finalWeight: source.adjustedWeight / totalAdjustedWeight,
  }));

  const overallScore = weights.reduce(
    (sum, source) => sum + (Number.isFinite(source.score) ? source.score * source.finalWeight : 0),
    0
  );

  return {
    overallScore,
    weightingMode: 'risk_adjusted',
    weights,
  };
}

function calculateDisagreement(sources) {
  const validScores = sources
    .map((source) => source.score)
    .filter((score) => Number.isFinite(score));

  if (validScores.length === 0) {
    return {
      validScores,
      disagreement: {
        level: 'Unavailable',
        spread: null,
        signConflict: false,
      },
    };
  }

  if (validScores.length < 2) {
    return {
      validScores,
      disagreement: {
        level: 'Unavailable',
        spread: null,
        signConflict: false,
      },
    };
  }

  const spread = Math.max(...validScores) - Math.min(...validScores);
  const hasPositive = validScores.some((score) => score > 0.15);
  const hasNegative = validScores.some((score) => score < -0.15);
  const signConflict = hasPositive && hasNegative;

  let level = 'Low';
  if (spread >= 0.6) level = 'High';
  else if (spread >= 0.3) level = 'Medium';
  if (signConflict && level === 'Low') level = 'Medium';
  if (signConflict && spread >= 0.6) level = 'High';

  return {
    validScores,
    disagreement: {
      level,
      spread,
      signConflict,
    },
  };
}

function calculateOverall(news, social, government) {
  const weighted = calculateRiskAdjustedOverall(news, social, government);
  const disagreement = calculateDisagreement([news, social, government]);
  return {
    ...weighted,
    ...disagreement,
  };
}

function sourceWeightByKey(weights, key) {
  return (weights || []).find((source) => source.key === key) || null;
}

function getRiskDriverLabel(driver) {
  const labels = {
    coverage: 'coverage',
    relevance: 'asset relevance',
    freshness: 'freshness',
    confidence: 'model confidence',
    'source type': 'source type',
  };
  return labels[driver] || driver;
}

function getDominantWeightedSource(weights = []) {
  const valid = weights
    .filter((source) => Number.isFinite(source.score) && Number.isFinite(source.finalWeight))
    .sort((left, right) => right.finalWeight - left.finalWeight);

  return valid[0] || null;
}

function sourceStatusText(result) {
  if (result?.status === 'error') return 'Source unavailable';
  if (!Number.isFinite(result?.score)) return 'No usable score';
  return `${result.count ?? 0} item${Number(result.count) === 1 ? '' : 's'} used`;
}

function sourceWeightNote(label, result, weight, reason) {
  if (!weight || !Number.isFinite(weight.risk) || !Number.isFinite(weight.finalWeight)) {
    return {
      label,
      sentiment: getSentimentLabel(result?.score),
      rawScore: result?.score,
      status: sourceStatusText(result),
      driver: 'Unavailable',
      text: `${label} does not currently have a valid risk-adjusted weight.`,
    };
  }

  const dominant = getDominantRiskComponent(weight.riskComponents);
  const driver = dominant && Number.isFinite(dominant[1])
    ? `${getRiskDriverLabel(dominant[0])} (${dominant[1].toFixed(2)})`
    : 'None';

  return {
    label,
    sentiment: getSentimentLabel(result?.score),
    rawScore: result?.score,
    score: formatScore(result?.score),
    risk: formatRisk(weight),
    weight: formatWeight(weight.finalWeight),
    status: sourceStatusText(result),
    driver,
    text: `${label} receives ${formatWeight(weight.finalWeight)} final weight ${reason} Risk is ${formatRisk(weight)}.`,
  };
}

function newsWeightReason(news) {
  const count = news.count ?? 0;
  const specificity = news.scope === 'asset_specific'
    ? 'asset-specific'
    : `${news.scope || 'non asset-specific'}`;
  return `because it has ${count} ${specificity} articles.`;
}

function socialWeightReason(social) {
  const count = social.count ?? 0;
  return `because it has ${count} posts, but social media data is noisier by default.`;
}

function governmentWeightReason(government) {
  if (government.scope === 'government_macro_context') {
    return 'because it represents general macro or policy context rather than selected-asset-specific information.';
  }
  if (government.scope === 'global_macro') {
    return 'because it uses global macro context, so its asset-specific weight is reduced.';
  }
  if (government.scope === 'asset_related_government') {
    return 'because it appears asset-related, so it receives less scope penalty.';
  }
  return `because its scope is ${government.scope || 'unknown'}.`;
}

function generateExplanationModel(news, social, government, aggregate, weights = []) {
  const disagreement = aggregate?.disagreement || {
    level: 'Unavailable',
    spread: null,
    signConflict: false,
  };
  const overallLabel = getSentimentLabel(aggregate?.overallScore);
  const dominantSource = getDominantWeightedSource(weights);
  const available = [
    { name: 'News', result: news },
    { name: 'Reddit / Social', result: social },
    { name: 'Government / Macro', result: government },
  ].filter((entry) => Number.isFinite(entry.result.score));

  const newsWeight = sourceWeightByKey(weights, 'news');
  const socialWeight = sourceWeightByKey(weights, 'social');
  const governmentWeight = sourceWeightByKey(weights, 'government');
  const sourceNotes = [
    sourceWeightNote('News', news, newsWeight, newsWeightReason(news)),
    sourceWeightNote('Reddit / Social', social, socialWeight, socialWeightReason(social)),
    sourceWeightNote('Government / Macro', government, governmentWeight, governmentWeightReason(government)),
  ];
  const methodSteps = [
    'Read the latest valid sentiment score from each source.',
    'Estimate source risk from coverage, asset relevance, freshness, confidence, and source type.',
    'Reduce the influence of higher-risk sources before calculating the final score.',
  ];
  const dominantSourceText = dominantSource
    ? `${dominantSource.label} has the largest final influence at ${formatWeight(dominantSource.finalWeight)}.`
    : 'No source currently has enough usable data to dominate the final reading.';

  const caveats = [];
  if (['government_macro_context', 'global_macro'].includes(government.scope)) {
    caveats.push('Government/Macro is treated as market or policy context, so it is useful for background risk but less asset-specific than News or Reddit.');
  }
  if ([news, social, government].some((source) => source.status === 'error')) {
    caveats.push('At least one source returned an error, so the combined score is based only on currently available sources.');
  }
  if ([news, social, government].some((source) => Number.isFinite(source.score) && Number(source.count || 0) === 0)) {
    caveats.push('Some source scores were returned without item-level coverage counts, so coverage risk may be conservative.');
  }

  if (available.length === 0) {
    return {
      headline: 'No valid source score is available yet.',
      takeaway: 'Final read: unavailable.',
      summary: 'Cross-source sentiment cannot be assessed until at least one source returns a usable score.',
      methodSteps,
      sourceNotes,
      caveats,
    };
  }

  if (available.length === 1) {
    caveats.push('Only one source has a valid score, so disagreement and ambiguity should not be over-interpreted.');
    return {
      headline: `Only ${available[0].name} currently contributes to the combined signal.`,
      takeaway: `Final read: ${overallLabel}, but evidence is single-source. ${dominantSourceText}`,
      summary: 'The overall score is still risk-adjusted, but cross-source disagreement cannot be reliably assessed with one valid source.',
      methodSteps,
      sourceNotes,
      caveats,
    };
  }

  if (disagreement.signConflict) {
    const positive = available.filter((entry) => entry.result.score > 0.15).map((entry) => entry.name);
    const negative = available.filter((entry) => entry.result.score < -0.15).map((entry) => entry.name);
    return {
      headline: 'Sources disagree on sentiment direction.',
      takeaway: `Final read: ${overallLabel}. ${dominantSourceText}`,
      summary: `${positive.join(' and ') || 'One source'} sentiment is positive while ${negative.join(' and ') || 'another source'} sentiment is negative. The final score therefore uses risk-adjusted weights instead of a simple average.`,
      methodSteps,
      sourceNotes,
      caveats,
    };
  }

  if (government.score !== null && government.score < -0.15 && [news.score, social.score].some((score) => score > 0.15)) {
    return {
      headline: 'Macro pressure is weaker than public discussion.',
      takeaway: `Final read: ${overallLabel}. ${dominantSourceText}`,
      summary: 'Government/Macro signal is negative while at least one public discussion or media source is positive. This suggests policy or macro context may not yet be reflected in public discussion.',
      methodSteps,
      sourceNotes,
      caveats,
    };
  }

  if (disagreement.level === 'Low') {
    return {
      headline: 'Available sources are broadly aligned.',
      takeaway: `Final read: ${overallLabel}. ${dominantSourceText}`,
      summary: 'Cross-source ambiguity appears low. The overall score still down-weights sources with weaker coverage, freshness, confidence, or asset relevance.',
      methodSteps,
      sourceNotes,
      caveats,
    };
  }

  return {
    headline: 'Sources differ in sentiment strength.',
    takeaway: `Final read: ${overallLabel}. ${dominantSourceText}`,
    summary: 'The combined view should be treated as a comparison signal rather than a single definitive reading. Each source risk combines coverage, relevance, freshness, confidence, and source type.',
    methodSteps,
    sourceNotes,
    caveats,
  };
}

function scoreClassName(score) {
  const label = getSentimentLabel(score);
  if (label === 'Positive') return 'bg-green-500/15 text-green-600 dark:text-green-400';
  if (label === 'Negative') return 'bg-red-500/15 text-red-600 dark:text-red-400';
  if (label === 'Neutral') return 'bg-orange-400/15 text-orange-600 dark:text-orange-300';
  return 'bg-muted text-muted-foreground';
}

function formatScore(score) {
  return Number.isFinite(score) ? score.toFixed(4) : 'Unavailable';
}

function formatWeight(weight) {
  return Number.isFinite(weight) ? `${(weight * 100).toFixed(1)}%` : '0.0%';
}

function formatRiskValue(value) {
  if (!Number.isFinite(value)) return 'N/A';
  return value.toFixed(2);
}

function formatTimestamp(value) {
  const timestamp = normalizeTimestamp(value);
  if (!timestamp) return 'Unavailable';
  return new Date(timestamp).toLocaleString();
}

function formatConfidence(value) {
  const confidence = normalizeConfidence(value);
  return confidence === null ? 'N/A' : `${(confidence * 100).toFixed(0)}%`;
}

function formatRisk(source) {
  if (!source || !Number.isFinite(source.risk)) {
    return 'Unavailable';
  }

  return `${getRiskLabel(source.risk)} (${source.risk.toFixed(2)})`;
}

function getDominantRiskComponent(riskComponents) {
  if (!riskComponents) return null;

  const entries = [
    ['coverage', riskComponents.coverageRisk],
    ['relevance', riskComponents.relevanceRisk],
    ['freshness', riskComponents.freshnessRisk],
    ['confidence', riskComponents.confidenceRisk],
    ['source type', riskComponents.sourceTypeRisk],
  ].filter(([, value]) => Number.isFinite(value));

  if (!entries.length) return null;

  return entries.reduce((max, current) =>
    current[1] > max[1] ? current : max
  );
}

function SourceCard({ title, icon, result, weight }) {
  const label = getSentimentLabel(result.score);
  return (
    <div className="rounded-xl border border-border bg-card p-5">
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-center gap-2">
          {React.createElement(icon, { className: 'h-5 w-5 text-primary' })}
          <h3 className="text-base font-semibold text-foreground">{title}</h3>
        </div>
        <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${scoreClassName(result.score)}`}>
          {label}
        </span>
      </div>
      <div className="mt-4 text-3xl font-bold text-foreground">{formatScore(result.score)}</div>
      <div className="mt-3 grid grid-cols-2 gap-3 text-sm">
        <div>
          <div className="text-xs uppercase tracking-[0.16em] text-muted-foreground">Count</div>
          <div className="mt-1 text-foreground">{result.count ?? 0}</div>
        </div>
        <div>
          <div className="text-xs uppercase tracking-[0.16em] text-muted-foreground">Status</div>
          <div className="mt-1 text-foreground">{result.status}</div>
        </div>
      </div>
      <div className="mt-3 text-xs text-muted-foreground">
        Scope: <span className="text-foreground">{result.scope}</span>
      </div>
      <div className="mt-1 text-xs text-muted-foreground">
        Risk: <span className={getRiskClassName(weight?.risk)}>{formatRisk(weight)}</span>
      </div>
      <div className="mt-1 text-xs text-muted-foreground">
        Weight: <span className="text-foreground">{formatWeight(weight?.finalWeight)}</span>
      </div>
      {result.subreddit && (
        <div className="mt-1 text-xs text-muted-foreground">
          Subreddit: <span className="text-foreground">r/{result.subreddit}</span>
        </div>
      )}
      {result.error && <div className="mt-3 text-xs text-red-500">{result.error}</div>}
    </div>
  );
}

export default function CrossSourceSentimentPage() {
  const location = useLocation();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const asset = useMemo(
    () => normalizeAssetFromInputs(location.state, searchParams),
    [location.state, searchParams]
  );

  const [loading, setLoading] = useState(true);
  const [news, setNews] = useState(sourceResult({ scope: 'asset_specific' }));
  const [social, setSocial] = useState(sourceResult({ scope: 'asset_related_subreddit' }));
  const [government, setGovernment] = useState(sourceResult({ scope: 'government_macro_context' }));

  useEffect(() => {
    let isMounted = true;

    const assetParams = {
      asset: asset.symbol,
      asset_type: asset.assetType,
      display_name: asset.name,
    };

    const fetchNews = async () => {
      try {
        const feed = await messageIntelligenceService.getNewsFeed({
          ...assetParams,
          limit: MESSAGE_NEWS_LIMIT,
        });
        const items = extractItems(feed);
        const averaged = averageValidScores(items, SCORE_FIELDS);
        if (averaged.score !== null) {
          return sourceResult({
            score: averaged.score,
            count: averaged.count,
            scope: 'asset_specific',
            status: 'ok',
            endpoint: `/api/messages/news/feed?limit=${MESSAGE_NEWS_LIMIT}`,
            ...extractSourceMetadata(feed, items),
          });
        }
      } catch (error) {
        console.warn('[CrossSourceSentiment] News feed failed:', error);
      }

      try {
        const endpoint = `/news/sentiment?tickers=${encodeURIComponent(asset.symbol)}&limit=${FALLBACK_NEWS_LIMIT}&sort=LATEST&market=${encodeURIComponent(asset.market)}`;
        const response = await apiService.makeRequest(endpoint, { method: 'GET' }, '/api');
        const items = extractItems(response);
        const averaged = averageValidScores(items, SCORE_FIELDS);
        if (averaged.score !== null) {
          return sourceResult({
            score: averaged.score,
            count: averaged.count,
            scope: 'asset_specific',
            status: 'ok',
            endpoint: `/api${endpoint}`,
            provider: response?.provider,
            ...extractSourceMetadata(response, items),
          });
        }
      } catch (error) {
        console.warn('[CrossSourceSentiment] Asset news sentiment fallback failed:', error);
      }

      try {
        const endpoint = `/news/sentiment?limit=${FALLBACK_NEWS_LIMIT}&sort=LATEST`;
        const response = await apiService.makeRequest(endpoint, { method: 'GET' }, '/api');
        const items = extractItems(response);
        const averaged = averageValidScores(items, SCORE_FIELDS);
        return sourceResult({
          score: averaged.score,
          count: averaged.count,
          scope: 'general_market_news',
          status: averaged.score !== null ? 'ok' : 'empty',
          endpoint: `/api${endpoint}`,
          provider: response?.provider,
          ...extractSourceMetadata(response, items),
        });
      } catch (error) {
        return sourceResult({
          scope: 'general_market_news',
          status: 'error',
          endpoint: `/api/news/sentiment?limit=${FALLBACK_NEWS_LIMIT}&sort=LATEST`,
          error: error?.message || 'News request failed',
        });
      }
    };

    const fetchSocial = async () => {
      const subreddit = subredditForAsset(asset);
      try {
        const response = await apiService.getSocialRedditData(subreddit, 'hot', REDDIT_POST_LIMIT, 'day');
        const posts = Array.isArray(response?.posts) ? response.posts : [];
        const averaged = averageValidScores(posts, ['sentimentScore', 'sentiment_score', 'score']);
        return sourceResult({
          score: averaged.score,
          count: averaged.count || posts.length,
          scope: 'asset_related_subreddit',
          status: averaged.score !== null ? 'ok' : 'empty',
          endpoint: `/api/reddit/subreddit/${subreddit}?sort=hot&limit=${REDDIT_POST_LIMIT}&timeframe=day`,
          subreddit,
          ...extractSourceMetadata(response, posts),
        });
      } catch (error) {
        return sourceResult({
          scope: 'asset_related_subreddit',
          status: 'error',
          endpoint: `/api/reddit/subreddit/${subreddit}`,
          subreddit,
          error: error?.message || 'Reddit request failed',
        });
      }
    };

    const fetchGovernment = async () => {
      try {
        const page = await messageIntelligenceService.getGovernmentPage(assetParams);
        const extracted = extractGovernmentScoreAndCount(page, asset);
        logGovernmentScopeCheck('/api/messages/government/page', page, asset, extracted);
        if (extracted.score !== null) {
          return sourceResult({
            score: extracted.score,
            count: extracted.count,
            scope: extracted.scope,
            status: 'ok',
            endpoint: '/api/messages/government/page',
            ...extractSourceMetadata(page, extractItems(page)),
          });
        }
      } catch (error) {
        console.warn('[CrossSourceSentiment] Government page failed:', error);
      }

      try {
        const summary = await messageIntelligenceService.getGovernmentSummary(assetParams);
        const extracted = extractGovernmentScoreAndCount(summary, asset);
        logGovernmentScopeCheck('/api/messages/government/summary', summary, asset, extracted);
        if (extracted.score !== null) {
          return sourceResult({
            score: extracted.score,
            count: extracted.count,
            scope: extracted.scope,
            status: 'ok',
            endpoint: '/api/messages/government/summary',
            ...extractSourceMetadata(summary, extractItems(summary)),
          });
        }
      } catch (error) {
        console.warn('[CrossSourceSentiment] Government summary failed:', error);
      }

      try {
        const response = await apiService.makeRequest('/government/global', { method: 'GET' }, '/api');
        const score = extractFirstValidScore(response, GOVERNMENT_SCORE_FIELDS);
        return sourceResult({
          score,
          count: Number(response?.countries_count ?? response?.count ?? 0),
          scope: 'global_macro',
          status: score !== null ? 'ok' : 'empty',
          endpoint: '/api/government/global',
          ...extractSourceMetadata(response, extractItems(response)),
        });
      } catch (error) {
        return sourceResult({
          scope: 'global_macro',
          status: 'error',
          endpoint: '/api/government/global',
          error: error?.message || 'Government request failed',
        });
      }
    };

    const load = async () => {
      setLoading(true);
      const [newsResult, socialResult, governmentResult] = await Promise.all([
        fetchNews(),
        fetchSocial(),
        fetchGovernment(),
      ]);
      if (!isMounted) return;
      setNews(newsResult);
      setSocial(socialResult);
      setGovernment(governmentResult);
      setLoading(false);
      console.log('[CrossSourceSentiment] Results:', {
        asset,
        news: newsResult,
        social: socialResult,
        government: governmentResult,
      });
    };

    load();

    return () => {
      isMounted = false;
    };
  }, [asset]);

  const aggregate = useMemo(() => {
    const result = calculateOverall(news, social, government);
    console.log('[CrossSourceSentiment] Risk-adjusted weights:', {
      overallScore: result.overallScore,
      weights: result.weights,
      riskModel: 'component_v2',
    });
    return result;
  }, [news, social, government]);
  const explanation = useMemo(
    () => generateExplanationModel(news, social, government, aggregate, aggregate.weights),
    [news, social, government, aggregate]
  );
  const overallLabel = getSentimentLabel(aggregate.overallScore);
  const sourceWeightsByKey = useMemo(
    () => Object.fromEntries((aggregate.weights || []).map((source) => [source.key, source])),
    [aggregate.weights]
  );

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <button
        type="button"
        onClick={() => navigate('/dashboard')}
        className="inline-flex items-center gap-2 text-sm text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="h-4 w-4" />
        Back to Dashboard
      </button>

      <div className="rounded-2xl border border-border bg-card p-6">
        <div className="flex flex-col gap-4 md:flex-row md:items-start md:justify-between">
          <div>
            <div className="text-xs font-semibold uppercase tracking-[0.22em] text-muted-foreground">
              Source comparison signal
            </div>
            <h1 className="mt-2 text-3xl font-bold text-foreground">Cross-source Sentiment Analysis</h1>
            <p className="mt-2 max-w-3xl text-sm text-muted-foreground">
              Compare News, Reddit, and Government/Macro sentiment for the selected asset. This is a comparison view, not investment advice.
            </p>
          </div>
          <div className="rounded-xl border border-border bg-muted/30 px-4 py-3 text-sm">
            <div className="text-xs uppercase tracking-[0.16em] text-muted-foreground">Selected Asset</div>
            <div className="mt-1 text-lg font-semibold text-foreground">{asset.name} ({asset.symbol})</div>
            <div className="mt-1 text-muted-foreground">{asset.assetType} / {asset.market}</div>
          </div>
        </div>
      </div>

      {loading ? (
        <div className="flex items-center gap-3 rounded-xl border border-border bg-card p-5 text-muted-foreground">
          <RefreshCw className="h-4 w-4 animate-spin" />
          Loading cross-source sentiment...
        </div>
      ) : (
        <>
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            <SourceCard title="News Sentiment" icon={Newspaper} result={news} weight={sourceWeightsByKey.news} />
            <SourceCard title="Reddit / Social Sentiment" icon={Users} result={social} weight={sourceWeightsByKey.social} />
            <SourceCard title="Government / Macro Signal" icon={Globe2} result={government} weight={sourceWeightsByKey.government} />
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="rounded-xl border border-border bg-card p-5">
              <div className="flex items-center gap-2">
                <BarChart3 className="h-5 w-5 text-primary" />
                <h3 className="text-base font-semibold text-foreground">Overall Sentiment Score</h3>
              </div>
              <div className="mt-4 flex items-end justify-between gap-4">
                <div className="text-4xl font-bold text-foreground">{formatScore(aggregate.overallScore)}</div>
                <span className={`rounded-full px-3 py-1 text-sm font-semibold ${scoreClassName(aggregate.overallScore)}`}>
                  {overallLabel}
                </span>
              </div>
              <p className="mt-3 text-sm text-muted-foreground">
                Calculated using risk-adjusted source weights. Sources with higher data risk or lower asset specificity receive lower weight.
              </p>
            </div>

            <div className="rounded-xl border border-border bg-card p-5">
              <div className="flex items-center gap-2">
                <Scale className="h-5 w-5 text-primary" />
                <h3 className="text-base font-semibold text-foreground">Disagreement / Ambiguity</h3>
              </div>
              <div className="mt-4 text-4xl font-bold text-foreground">{aggregate.disagreement.level}</div>
              <div className="mt-3 grid grid-cols-2 gap-3 text-sm">
                <div>
                  <div className="text-xs uppercase tracking-[0.16em] text-muted-foreground">Spread</div>
                  <div className="mt-1 text-foreground">
                    {aggregate.disagreement.spread === null ? 'Unavailable' : aggregate.disagreement.spread.toFixed(4)}
                  </div>
                </div>
                <div>
                  <div className="text-xs uppercase tracking-[0.16em] text-muted-foreground">Sign Conflict</div>
                  <div className="mt-1 text-foreground">{aggregate.disagreement.signConflict ? 'Yes' : 'No'}</div>
                </div>
              </div>
            </div>
          </div>

          <div className="rounded-xl border border-border bg-card p-5">
            <h3 className="text-base font-semibold text-foreground">Explanation</h3>
            <div className="mt-3 rounded-lg border border-border bg-muted/30 p-4">
              <div className="text-sm font-semibold text-foreground">{explanation.headline}</div>
              <div className="mt-2 text-sm font-semibold text-primary">{explanation.takeaway}</div>
              <p className="mt-2 text-sm leading-6 text-muted-foreground">{explanation.summary}</p>
              <div className="mt-4 grid grid-cols-1 gap-2 md:grid-cols-3">
                {explanation.methodSteps.map((step, index) => (
                  <div key={step} className="rounded-lg border border-border bg-background/60 px-3 py-2 text-xs leading-5 text-muted-foreground">
                    <span className="mr-1 font-semibold text-foreground">Step {index + 1}.</span>
                    {step}
                  </div>
                ))}
              </div>
            </div>
            <div className="mt-4 grid grid-cols-1 gap-3 lg:grid-cols-3">
              {explanation.sourceNotes.map((note) => (
                <div key={note.label} className="rounded-lg border border-border bg-background/40 p-4">
                  <div className="flex items-center justify-between gap-3">
                    <div className="text-sm font-semibold text-foreground">{note.label}</div>
                    <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${scoreClassName(note.rawScore)}`}>
                      {note.sentiment}
                    </span>
                  </div>
                  <div className="mt-3 grid grid-cols-3 gap-2 text-xs">
                    <div>
                      <div className="uppercase tracking-[0.12em] text-muted-foreground">Score</div>
                      <div className="mt-1 font-semibold text-foreground">{note.score || 'N/A'}</div>
                    </div>
                    <div>
                      <div className="uppercase tracking-[0.12em] text-muted-foreground">Weight</div>
                      <div className="mt-1 font-semibold text-foreground">{note.weight || '0.0%'}</div>
                    </div>
                    <div>
                      <div className="uppercase tracking-[0.12em] text-muted-foreground">Status</div>
                      <div className="mt-1 font-semibold text-foreground">{note.status}</div>
                    </div>
                  </div>
                  <p className="mt-3 text-xs leading-5 text-muted-foreground">{note.text}</p>
                  <div className="mt-2 rounded-md bg-muted/40 px-3 py-2 text-xs text-muted-foreground">
                    Main weight limiter: <span className="font-semibold text-foreground">{note.driver}</span>
                  </div>
                </div>
              ))}
            </div>
            {explanation.caveats.length > 0 && (
              <div className="mt-4 rounded-lg border border-orange-200/70 bg-orange-50/60 p-4 dark:border-orange-900/40 dark:bg-orange-950/20">
                <div className="text-xs font-semibold uppercase tracking-[0.16em] text-orange-700 dark:text-orange-300">
                  Notes
                </div>
                <ul className="mt-2 list-disc space-y-1 pl-5 text-xs leading-5 text-orange-800 dark:text-orange-200">
                  {explanation.caveats.map((caveat) => (
                    <li key={caveat}>{caveat}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>

          <div className="rounded-xl border border-border bg-card p-5">
            <h3 className="text-base font-semibold text-foreground">Source Details</h3>
            <div className="mt-4 overflow-x-auto">
              <table className="w-full min-w-[1040px] text-left text-sm">
                <thead className="text-xs uppercase tracking-[0.16em] text-muted-foreground">
                  <tr>
                    <th className="py-2 pr-4">Source</th>
                    <th className="py-2 pr-4">Endpoint</th>
                    <th className="py-2 pr-4">Scope</th>
                    <th className="py-2 pr-4">Count</th>
                    <th className="py-2 pr-4">Latest Data</th>
                    <th className="py-2 pr-4">Confidence</th>
                    <th className="py-2 pr-4">Status</th>
                    <th className="py-2 pr-4">Risk</th>
                    <th className="py-2 pr-4">Weight</th>
                  </tr>
                </thead>
                <tbody className="text-muted-foreground">
                  {[
                    ['News', 'news', news],
                    ['Reddit / Social', 'social', social],
                    ['Government / Macro', 'government', government],
                  ].map(([label, key, result]) => {
                    const weight = sourceWeightsByKey[key] || {};
                    return (
                    <tr key={label} className="border-t border-border">
                      <td className="py-3 pr-4 text-foreground">{label}</td>
                      <td className="py-3 pr-4">{result.endpoint || 'Unavailable'}</td>
                      <td className="py-3 pr-4">{result.scope}</td>
                      <td className="py-3 pr-4">{result.count ?? 0}</td>
                      <td className="py-3 pr-4">{formatTimestamp(result.latestTimestamp)}</td>
                      <td className="py-3 pr-4">{formatConfidence(result.confidence)}</td>
                      <td className="py-3 pr-4">{result.status}</td>
                      <td className={`py-3 pr-4 font-medium ${getRiskClassName(weight.risk)}`}>
                        {formatRisk(weight)}
                      </td>
                      <td className="py-3 pr-4 text-foreground">{formatWeight(weight.finalWeight)}</td>
                    </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          <div className="rounded-xl border border-border bg-card p-5">
            <h3 className="text-base font-semibold text-foreground">Risk Breakdown</h3>
            <p className="mt-2 text-sm text-muted-foreground">
              Component risks are shown from 0.00 to 1.00. Higher values reduce that source&apos;s final weight.
            </p>
            <div className="mt-4 overflow-x-auto">
              <table className="w-full min-w-[760px] text-left text-sm">
                <thead className="text-xs uppercase tracking-[0.16em] text-muted-foreground">
                  <tr>
                    <th className="py-2 pr-4">Source</th>
                    <th className="py-2 pr-4">Coverage</th>
                    <th className="py-2 pr-4">Relevance</th>
                    <th className="py-2 pr-4">Freshness</th>
                    <th className="py-2 pr-4">Confidence</th>
                    <th className="py-2 pr-4">Source Type</th>
                  </tr>
                </thead>
                <tbody className="text-muted-foreground">
                  {[
                    ['News', sourceWeightsByKey.news],
                    ['Reddit / Social', sourceWeightsByKey.social],
                    ['Government / Macro', sourceWeightsByKey.government],
                  ].map(([label, weight]) => {
                    const components = weight?.riskComponents || {};
                    return (
                      <tr key={label} className="border-t border-border">
                        <td className="py-3 pr-4 text-foreground">{label}</td>
                        <td className="py-3 pr-4">{formatRiskValue(components.coverageRisk)}</td>
                        <td className="py-3 pr-4">{formatRiskValue(components.relevanceRisk)}</td>
                        <td className="py-3 pr-4">{formatRiskValue(components.freshnessRisk)}</td>
                        <td className="py-3 pr-4">{formatRiskValue(components.confidenceRisk)}</td>
                        <td className="py-3 pr-4">{formatRiskValue(components.sourceTypeRisk)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
