import React, { useEffect, useMemo, useState } from 'react';
import { useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import {
  ArrowLeft,
  BarChart3,
  CalendarDays,
  Clock3,
  Globe2,
  Newspaper,
  RefreshCw,
  Scale,
  Users,
  X,
} from 'lucide-react';
import { apiService } from '../services/api';
import { messageIntelligenceService } from '../services/messageIntelligenceService';
import {
  Sheet,
  SheetClose,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from '../components/ui/sheet';
import {
  TOP_TEN_ECONOMY_CODES,
  TOP_TEN_ECONOMY_NAMES,
  calculateGovernmentImportance,
  getGovernmentCalendarRange,
} from '../lib/governmentImportance';
import {
  Bar,
  BarChart as RechartsBarChart,
  CartesianGrid,
  Cell,
  Legend,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

const REDDIT_POST_LIMIT = 50;
const MESSAGE_NEWS_LIMIT = 30;
const FALLBACK_NEWS_LIMIT = 100;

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
const UNOBSERVED_INTEGRITY_PRIOR = 0.30;

const NEWS_INTEGRITY_WEIGHTS = {
  ownershipConcentration: 0.25,
  sourceIndependenceRisk: 0.25,
  narrativeCoordination: 0.25,
  sentimentSkew: 0.15,
  conflictOfInterest: 0.10,
};

const SOCIAL_INTEGRITY_WEIGHTS = {
  accountAuthenticityRisk: 0.25,
  contentTimingCoordination: 0.25,
  engagementAnomaly: 0.20,
  authorIndependenceRisk: 0.15,
  sentimentSkewRisk: 0.15,
};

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

const HIGH_IMPACT_NEWS_PATTERNS = [
  /\binterest rate decision\b/i,
  /\brate hike\b/i,
  /\brate cut\b/i,
  /\binflation\b/i,
  /\bcpi\b/i,
  /\bnonfarm payroll\b/i,
  /\bgdp\b/i,
  /\betf approval\b/i,
  /\betf rejection\b/i,
  /\bbank failure\b/i,
  /\bbankruptcy\b/i,
  /\bsecurity breach\b/i,
  /\bhack(?:ed|ing)?\b/i,
  /\bsanction/i,
  /\bmajor regulation\b/i,
  /\bcourt ruling\b/i,
];

const MEDIUM_IMPACT_NEWS_PATTERNS = [
  /\bcentral bank\b/i,
  /\bfederal reserve\b/i,
  /\becb\b/i,
  /\benforcement action\b/i,
  /\bregulatory guidance\b/i,
  /\bjoint statement\b/i,
  /\binstitutional adoption\b/i,
  /\bpolicy consultation\b/i,
  /\bpartnership\b/i,
  /\bproduct launch\b/i,
];

const NEWS_EVENT_TYPES = {
  monetaryPolicy: [
    /\binterest rate\b/i,
    /\brate hike\b/i,
    /\brate cut\b/i,
    /\bfederal reserve\b/i,
    /\becb\b/i,
  ],
  inflationGrowth: [
    /\binflation\b/i,
    /\bcpi\b/i,
    /\bgdp\b/i,
    /\bemployment\b/i,
    /\bnonfarm payroll\b/i,
  ],
  regulation: [
    /\bregulation\b/i,
    /\bregulatory\b/i,
    /\benforcement\b/i,
    /\bcourt ruling\b/i,
  ],
  security: [
    /\bhack(?:ed|ing)?\b/i,
    /\bsecurity breach\b/i,
    /\bexploit\b/i,
  ],
  institutional: [
    /\binstitutional\b/i,
    /\betf\b/i,
    /\bpartnership\b/i,
    /\badoption\b/i,
  ],
};

const FALLBACK_ASSET = {
  symbol: 'BTC',
  name: 'Bitcoin',
  assetType: 'crypto',
  market: 'crypto',
};

export function toFiniteNumber(value) {
  if (value === null || value === undefined || value === '') return null;
  const numeric = Number(value);
  return Number.isFinite(numeric) ? numeric : null;
}

export function clampScore(score) {
  const numeric = toFiniteNumber(score);
  if (numeric === null) return null;
  if (numeric > 1 && numeric <= 100) {
    return Math.max(-1, Math.min(1, (numeric - 50) / 50));
  }
  return Math.max(-1, Math.min(1, numeric));
}

export function extractFirstValidScore(object, candidateFields) {
  if (!object || typeof object !== 'object') return null;
  for (const field of candidateFields) {
    const value = clampScore(object[field]);
    if (value !== null) return value;
  }
  return null;
}

export function firstNonNull(...values) {
  for (const value of values) {
    if (value !== null && value !== undefined && value !== '') return value;
  }
  return null;
}

export function averageValidScores(items, candidateFields) {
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

export function normalizeTimestamp(value) {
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

export function extractTimestampFromObject(object) {
  if (!object || typeof object !== 'object') return null;

  for (const field of TIMESTAMP_FIELDS) {
    const timestamp = normalizeTimestamp(object[field]);
    if (timestamp) return timestamp;
  }

  return null;
}

export function latestIsoTimestamp(...timestamps) {
  const parsed = timestamps
    .filter(Boolean)
    .map((value) => new Date(value).getTime())
    .filter((value) => Number.isFinite(value));

  return parsed.length ? new Date(Math.max(...parsed)).toISOString() : null;
}

export function extractLatestTimestamp(payload, items = []) {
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

export function normalizeConfidence(value) {
  const numeric = toFiniteNumber(value);
  if (numeric === null) return null;
  if (numeric > 1 && numeric <= 100) return clamp01(numeric / 100);
  return clamp01(numeric);
}

export function extractConfidenceValues(object) {
  if (!object || typeof object !== 'object') return [];

  return CONFIDENCE_FIELDS
    .map((field) => normalizeConfidence(object[field]))
    .filter((value) => value !== null);
}

export function extractAverageConfidence(payload, items = []) {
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

export function extractSourceMetadata(payload, items = []) {
  return {
    latestTimestamp: extractLatestTimestamp(payload, items),
    confidence: extractAverageConfidence(payload, items),
  };
}

export function getSentimentLabel(score) {
  const numeric = toFiniteNumber(score);
  if (numeric === null) return 'Unavailable';
  if (numeric > 0.15) return 'Positive';
  if (numeric < -0.15) return 'Negative';
  return 'Neutral';
}

export function normalizeAssetType(value) {
  const raw = `${value || ''}`.trim().toLowerCase();
  if (raw === 'stocks' || raw === 'equity') return 'stock';
  if (raw === 'fx') return 'forex';
  if (raw === 'commodity' || raw === 'commodities') return 'futures';
  if (['crypto', 'stock', 'forex', 'futures', 'market'].includes(raw)) return raw;
  return '';
}

export function inferAssetType(symbol, name) {
  const upper = `${symbol || ''}`.trim().toUpperCase();
  const text = `${symbol || ''} ${name || ''}`.toLowerCase();
  if (['BTC', 'ETH', 'SOL'].includes(upper)) return 'crypto';
  if (upper === 'AAPL' || text.includes('apple')) return 'stock';
  if (upper.includes('/') || /^[A-Z]{6}$/.test(upper)) return 'forex';
  return 'crypto';
}

export function normalizeAssetFromInputs(locationState, searchParams) {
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

export function subredditForAsset(asset) {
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

export function extractItems(payload) {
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

export function clampImportanceComponent(value) {
  if (!Number.isFinite(value)) return 0;
  return Math.min(1, Math.max(0, value));
}

export function clampImportance(value) {
  if (!Number.isFinite(value)) return 1;
  return Math.min(2, Math.max(1, value));
}

export function normalizeImportance(value) {
  return Number.isFinite(value) && value > 0 ? value : 1;
}

export function calculatePostRecencyScore(createdUtc, nowMs = Date.now()) {
  const timestampSeconds = toFiniteNumber(createdUtc);
  if (timestampSeconds === null) return 0;

  const ageHours = (nowMs - timestampSeconds * 1000) / (1000 * 60 * 60);
  if (!Number.isFinite(ageHours) || ageHours < 0) return 0;
  if (ageHours <= 6) return 1.0;
  if (ageHours <= 12) return 0.8;
  if (ageHours <= 24) return 0.5;
  if (ageHours <= 48) return 0.2;
  return 0;
}

export function calculateRawPostEngagement(post) {
  const score = Math.max(toFiniteNumber(post?.score) ?? 0, 0);
  const comments = Math.max(toFiniteNumber(post?.num_comments) ?? 0, 0);
  return Math.log1p(score) + 1.5 * Math.log1p(comments);
}

export function normalizeIntegrityText(value) {
  return `${value || ''}`
    .toLowerCase()
    .replace(/https?:\/\/\S+/g, ' ')
    .replace(/[^\w\s]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

export function tokenSet(text) {
  return new Set(
    normalizeIntegrityText(text)
      .split(' ')
      .map((token) => token.trim())
      .filter((token) => token.length > 2)
  );
}

export function jaccardSimilarity(leftText, rightText) {
  const left = tokenSet(leftText);
  const right = tokenSet(rightText);
  if (!left.size || !right.size) return 0;
  const intersection = [...left].filter((token) => right.has(token)).length;
  const union = new Set([...left, ...right]).size;
  return union ? intersection / union : 0;
}

export function clusterByText(items, getText, similarityThreshold = 0.90) {
  const rows = (Array.isArray(items) ? items : [])
    .map((item, index) => ({
      item,
      index,
      text: normalizeIntegrityText(getText(item)),
    }))
    .filter((entry) => entry.text);
  const clusters = [];

  rows.forEach((entry) => {
    const exactMatch = clusters.find((cluster) => cluster.key && cluster.key === entry.text);
    if (exactMatch) {
      exactMatch.items.push(entry);
      return;
    }

    const nearMatch = clusters.find((cluster) =>
      jaccardSimilarity(cluster.representativeText, entry.text) >= similarityThreshold
    );
    if (nearMatch) {
      nearMatch.items.push(entry);
      return;
    }

    clusters.push({
      key: entry.text,
      representativeText: entry.text,
      items: [entry],
    });
  });

  return {
    validItems: rows,
    clusters,
  };
}

export function temporalBurstScore(timestamps) {
  const values = timestamps
    .map((timestamp) => normalizeTimestamp(timestamp))
    .map((timestamp) => timestamp ? new Date(timestamp).getTime() : null)
    .filter((timestamp) => Number.isFinite(timestamp));
  if (values.length < 2) return 0;

  const spanHours = (Math.max(...values) - Math.min(...values)) / (1000 * 60 * 60);
  if (spanHours <= 1) return 1.0;
  if (spanHours <= 3) return 0.8;
  if (spanHours <= 6) return 0.6;
  if (spanHours <= 12) return 0.4;
  if (spanHours <= 24) return 0.2;
  return 0;
}

export function sentimentDirection(score) {
  const numeric = clampScore(score);
  if (numeric === null) return null;
  if (numeric > 0.15) return 'positive';
  if (numeric < -0.15) return 'negative';
  return 'neutral';
}

export function sentimentStats(items) {
  const scores = (Array.isArray(items) ? items : [])
    .map((item) => extractFirstValidScore(item, SCORE_FIELDS))
    .filter((score) => score !== null);
  if (!scores.length) {
    return {
      validSentimentCount: 0,
      dominantDirectionShare: 0,
      averageAbsoluteSentiment: 0,
      sentimentAlignment: 0,
    };
  }

  const directions = scores.map((score) => sentimentDirection(score)).filter(Boolean);
  const directionCounts = directions.reduce((counts, direction) => ({
    ...counts,
    [direction]: (counts[direction] || 0) + 1,
  }), {});
  const dominantDirectionCount = Math.max(...Object.values(directionCounts));
  const dominantDirectionShare = dominantDirectionCount / directions.length;
  const averageAbsoluteSentiment = scores.reduce((sum, score) => sum + Math.abs(score), 0) / scores.length;

  return {
    validSentimentCount: scores.length,
    dominantDirectionShare: clamp01(dominantDirectionShare),
    averageAbsoluteSentiment: clamp01(averageAbsoluteSentiment),
    sentimentAlignment: clamp01(dominantDirectionShare),
  };
}

export function largestCluster(clusters) {
  return (Array.isArray(clusters) ? clusters : [])
    .slice()
    .sort((left, right) => right.items.length - left.items.length)[0] || null;
}

export function integrityReliabilityFromRisk(integrityRisk) {
  return Math.max(MIN_VALID_SOURCE_RELIABILITY, 1 - clamp01(integrityRisk));
}

export function calculateIntegrityAssessment(
  components,
  availability,
  weights,
  sampleCount,
  targetCount
) {
  const entries = Object.entries(weights);
  const totalWeight = entries.reduce((sum, [, weight]) => sum + weight, 0) || 1;
  const normalizedWeights = Object.fromEntries(
    entries.map(([key, weight]) => [key, weight / totalWeight])
  );
  const componentContributions = {};
  let availableWeight = 0;
  let observedWeightedRisk = 0;
  let effectiveRisk = 0;

  entries.forEach(([key]) => {
    const weight = normalizedWeights[key];
    const isAvailable = Boolean(availability[key]);
    const value = isAvailable ? clamp01(components[key]) : UNOBSERVED_INTEGRITY_PRIOR;
    componentContributions[key] = weight * value;
    effectiveRisk += componentContributions[key];
    if (isAvailable) {
      availableWeight += weight;
      observedWeightedRisk += weight * clamp01(components[key]);
    }
  });

  const missingWeight = clamp01(1 - availableWeight);
  const sampleAdequacy = clamp01(Number(sampleCount || 0) / Math.max(Number(targetCount || 1), 1));
  const evidenceCoverage = clamp01(0.75 * availableWeight + 0.25 * sampleAdequacy);

  return {
    integrityRisk: clamp01(effectiveRisk),
    observedIntegrityRisk: availableWeight > 0
      ? clamp01(observedWeightedRisk / availableWeight)
      : null,
    evidenceCoverage,
    sampleAdequacy,
    availableFactorWeight: clamp01(availableWeight),
    missingFactorWeight: missingWeight,
    riskBounds: {
      lower: clamp01(observedWeightedRisk),
      upper: clamp01(observedWeightedRisk + missingWeight),
    },
    componentWeights: normalizedWeights,
    componentContributions,
    componentAvailability: Object.fromEntries(
      entries.map(([key]) => [key, Boolean(availability[key])])
    ),
    unobservedPrior: UNOBSERVED_INTEGRITY_PRIOR,
  };
}

export function normalizedConcentration(values) {
  const rows = Array.isArray(values) ? values.filter(Boolean) : [];
  if (rows.length <= 1) return rows.length === 1 ? 1 : 0;
  const counts = rows.reduce((totals, value) => ({
    ...totals,
    [value]: (totals[value] || 0) + 1,
  }), {});
  const shares = Object.values(counts).map((count) => count / rows.length);
  const hhi = shares.reduce((sum, share) => sum + share * share, 0);
  const minimumHhi = 1 / rows.length;
  return clamp01((hhi - minimumHhi) / (1 - minimumHhi));
}

export function topComponentName(components = {}) {
  const entries = Object.entries(components).filter(([, value]) => Number.isFinite(value));
  if (!entries.length) return 'available neutral factors';
  return entries.reduce((max, current) => current[1] > max[1] ? current : max)[0];
}

export function newsIntegrityText(item) {
  return [
    item?.title,
    item?.headline,
    item?.summary,
    item?.body,
    item?.description,
  ].filter(Boolean).join(' ');
}

export function postIntegrityText(post) {
  return [
    post?.title,
    post?.selftext,
    post?.body,
    post?.content,
  ].filter(Boolean).join(' ');
}

export function calculateNewsIntegrityRisk(newsItems, selectedAsset) {
  const items = Array.isArray(newsItems) ? newsItems : [];
  const limitations = [];
  const explanation = [
    'Initial rule-based prototype for possible source-integrity risk.',
    'It does not prove that an article is false or that manipulation occurred.',
  ];
  const { validItems, clusters } = clusterByText(items, newsIntegrityText, 0.90);
  const validCount = validItems.length;
  const dominantCluster = largestCluster(clusters);
  const dominantSize = dominantCluster?.items.length || 0;
  const duplicateCount = Math.max(0, validCount - clusters.length);

  if (validCount <= 1) {
    limitations.push('Insufficient article samples for content-independence and coordination checks.');
  }

  const domains = items.map((item) => domainFromNewsItem(item)).filter(Boolean);
  const uniqueDomains = new Set(domains).size;
  const domainConcentration = normalizedConcentration(domains);
  const ownerValues = items
    .map((item) => firstNonNull(item?.owner_id, item?.parent_group))
    .map((value) => `${value || ''}`.trim().toLowerCase())
    .filter(Boolean);
  const ownerDataAvailable = ownerValues.length > 0;
  let ownershipConcentration = domainConcentration;
  let dominantOwnerShare = null;
  if (ownerDataAvailable) {
    const ownerCounts = ownerValues.reduce((counts, owner) => ({
      ...counts,
      [owner]: (counts[owner] || 0) + 1,
    }), {});
    dominantOwnerShare = Math.max(...Object.values(ownerCounts)) / ownerValues.length;
    ownershipConcentration = clamp01(0.70 * dominantOwnerShare + 0.30 * domainConcentration);
  } else {
    limitations.push('Publisher ownership data is unavailable; publisher-domain concentration is used as an observable proxy.');
  }

  const independentContentClusters = clusters.length;
  const sourceIndependenceRisk = validCount <= 1
    ? 0
    : clamp01(1 - independentContentClusters / validCount);
  const dominantNarrativeShare = validCount ? dominantSize / validCount : 0;
  const sentiment = sentimentStats(dominantCluster?.items.map((entry) => entry.item) || items);
  const dominantTimestamps = dominantCluster?.items.map((entry) =>
    entry.item?.published_at || entry.item?.created_at || entry.item?.time_published || entry.item?.date
  ).filter(Boolean) || [];
  const temporalBurst = dominantSize > 1
    ? temporalBurstScore(dominantTimestamps)
    : 0;
  const narrativeCoordination = dominantSize > 1
    ? clamp01(dominantNarrativeShare * sentiment.sentimentAlignment * temporalBurst)
    : 0;
  const allSentiment = sentimentStats(items);
  const sentimentSkew = clamp01(
    allSentiment.dominantDirectionShare
    * allSentiment.averageAbsoluteSentiment
    * Math.max(sourceIndependenceRisk, narrativeCoordination)
  );

  const conflictDataAvailable = items.some((item) =>
    firstNonNull(item?.publisher_owner_asset, item?.owner_company, item?.relation_type, item?.evidence_source)
  );
  const conflictOfInterest = conflictDataAvailable
    ? clamp01(items.filter((item) =>
      item?.publisher_owner_asset
      && item?.owner_company
      && item?.relation_type
      && item?.evidence_source
      && `${item.publisher_owner_asset}`.toUpperCase() === `${selectedAsset?.symbol || ''}`.toUpperCase()
    ).length / Math.max(items.length, 1))
    : 0;
  if (!conflictDataAvailable) {
    limitations.push('Conflict-of-interest relationship data is unavailable; this factor was not evaluated.');
  }

  const components = {
    ownershipConcentration: clamp01(ownershipConcentration),
    sourceIndependenceRisk: clamp01(sourceIndependenceRisk),
    narrativeCoordination: clamp01(narrativeCoordination),
    sentimentSkew: clamp01(sentimentSkew),
    conflictOfInterest: clamp01(conflictOfInterest),
  };
  const componentAvailability = {
    ownershipConcentration: domains.length > 0 || ownerDataAvailable,
    sourceIndependenceRisk: validCount > 1,
    narrativeCoordination: validCount > 1 && dominantTimestamps.length > 1 && sentiment.validSentimentCount > 0,
    sentimentSkew: validCount > 1 && allSentiment.validSentimentCount > 0,
    conflictOfInterest: conflictDataAvailable,
  };
  const assessment = calculateIntegrityAssessment(
    components,
    componentAvailability,
    NEWS_INTEGRITY_WEIGHTS,
    items.length,
    SOURCE_TARGET_COUNTS.news
  );

  return {
    ...assessment,
    integrityReliability: integrityReliabilityFromRisk(assessment.integrityRisk),
    components,
    evidence: {
      articleCount: items.length,
      uniqueDomains,
      independentContentClusters,
      duplicateCount,
      dominantNarrativeShare: clamp01(dominantNarrativeShare),
      sentimentAlignment: sentiment.sentimentAlignment,
      temporalBurst,
      domainConcentration,
      dominantOwnerShare,
      ownerDataAvailable,
      ownershipMeasure: ownerDataAvailable ? 'owner_and_domain' : domains.length ? 'domain_proxy' : 'unavailable',
      conflictDataAvailable,
    },
    limitations,
    explanation,
  };
}

export function calculateSocialIntegrityRisk(posts, selectedAsset) {
  const rows = Array.isArray(posts) ? posts : [];
  const limitations = [
    'Team-proposed rule-based prototype for possible social coordination risk.',
  ];
  const explanation = [
    'These indicators do not confirm automation, fake engagement, or manipulation.',
  ];
  const { validItems, clusters } = clusterByText(rows, postIntegrityText, 0.90);
  const validCount = validItems.length;
  const dominantCluster = largestCluster(clusters);
  const dominantSize = dominantCluster?.items.length || 0;
  const dominantContentClusterShare = validCount ? dominantSize / validCount : 0;
  const duplicateContentCount = Math.max(0, validCount - clusters.length);
  const dominantClusterPosts = dominantCluster?.items.map((entry) => entry.item) || [];
  const temporalBurst = dominantSize > 1
    ? temporalBurstScore(dominantClusterPosts.map((post) => post?.created_utc))
    : 0;
  const dominantAuthors = dominantClusterPosts
    .map((post) => `${post?.author || ''}`.trim().toLowerCase())
    .filter(Boolean);
  const authorSpread = dominantSize ? new Set(dominantAuthors).size / dominantSize : 0;
  const contentTimingCoordination = dominantSize > 1
    ? clamp01(dominantContentClusterShare * temporalBurst * authorSpread)
    : 0;

  const authors = rows
    .map((post) => `${post?.author || ''}`.trim().toLowerCase())
    .filter(Boolean);
  const authorCounts = authors.reduce((counts, author) => ({
    ...counts,
    [author]: (counts[author] || 0) + 1,
  }), {});
  const topAuthorShare = authors.length ? Math.max(...Object.values(authorCounts)) / authors.length : 0;
  const repeatedAuthorShare = authors.length
    ? Object.values(authorCounts).filter((count) => count > 1).reduce((sum, count) => sum + count, 0) / authors.length
    : 0;
  const authorConcentration = normalizedConcentration(authors);
  const authorIndependenceRisk = authors.length > 1
    ? clamp01(0.65 * authorConcentration + 0.35 * topAuthorShare)
    : 0;
  if (authors.length <= 1 && rows.length > 0) {
    limitations.push('Insufficient distinct author samples for author-concentration checks.');
  }

  const engagementByPost = rows.map((post) => ({
    post,
    engagement: calculateRawPostEngagement(post),
    author: `${post?.author || ''}`.trim().toLowerCase(),
  }));
  const totalEngagement = engagementByPost.reduce((sum, row) => sum + row.engagement, 0);
  let engagementAnomaly = 0;
  let engagementConcentration = 0;
  if (rows.length >= 3 && totalEngagement > 0) {
    const topEngagementShare = engagementByPost
      .map((row) => row.engagement)
      .sort((left, right) => right - left)
      .slice(0, 3)
      .reduce((sum, value) => sum + value, 0) / totalEngagement;
    const authorEngagement = engagementByPost.reduce((totals, row) => ({
      ...totals,
      [row.author || 'unknown']: (totals[row.author || 'unknown'] || 0) + row.engagement,
    }), {});
    const authorEngagementShare = Math.max(...Object.values(authorEngagement)) / totalEngagement;
    const duplicateClusterIndexes = new Set(
      clusters
        .filter((cluster) => cluster.items.length > 1)
        .flatMap((cluster) => cluster.items.map((entry) => entry.index))
    );
    const duplicateClusterEngagementShare = engagementByPost.reduce(
      (sum, row, index) => sum + (duplicateClusterIndexes.has(index) ? row.engagement : 0),
      0
    ) / totalEngagement;
    engagementConcentration = clamp01(topEngagementShare);
    const rawEngagementAnomaly = clamp01(
      0.35 * topEngagementShare
      + 0.35 * authorEngagementShare
      + 0.30 * duplicateClusterEngagementShare
    );
    engagementAnomaly = duplicateClusterEngagementShare > 0 || repeatedAuthorShare > 0
      ? rawEngagementAnomaly
      : Math.min(rawEngagementAnomaly, 0.2);
  } else if (rows.length > 0) {
    limitations.push('Insufficient post samples for engagement-anomaly checks.');
  }

  const accountMetadataAvailable = rows.some((post) =>
    firstNonNull(post?.account_age, post?.accountAge, post?.karma, post?.author_history, post?.posting_frequency)
  );
  const accountAuthenticityRisk = accountMetadataAvailable
    ? clamp01(rows.filter((post) => {
      const age = toFiniteNumber(post?.account_age ?? post?.accountAge);
      const karma = toFiniteNumber(post?.karma);
      const frequency = toFiniteNumber(post?.posting_frequency);
      return (age !== null && age < 14) || (karma !== null && karma < 50) || (frequency !== null && frequency > 20);
    }).length / Math.max(rows.length, 1))
    : 0;
  if (!accountMetadataAvailable) {
    limitations.push('Reddit account-history metadata is unavailable; account authenticity was not evaluated.');
  }

  const sentiment = sentimentStats(rows);
  const sentimentSkewRisk = clamp01(
    sentiment.dominantDirectionShare
    * sentiment.averageAbsoluteSentiment
    * Math.max(contentTimingCoordination, engagementAnomaly)
  );
  const components = {
    accountAuthenticityRisk: clamp01(accountAuthenticityRisk),
    contentTimingCoordination: clamp01(contentTimingCoordination),
    engagementAnomaly: clamp01(engagementAnomaly),
    authorIndependenceRisk: clamp01(authorIndependenceRisk),
    sentimentSkewRisk: clamp01(sentimentSkewRisk),
  };
  const timestampCount = dominantClusterPosts.filter((post) => post?.created_utc).length;
  const componentAvailability = {
    accountAuthenticityRisk: accountMetadataAvailable,
    contentTimingCoordination: validCount > 1 && timestampCount > 1 && dominantAuthors.length > 1,
    engagementAnomaly: rows.length >= 3 && totalEngagement > 0,
    authorIndependenceRisk: authors.length > 1,
    sentimentSkewRisk: sentiment.validSentimentCount > 0,
  };
  const assessment = calculateIntegrityAssessment(
    components,
    componentAvailability,
    SOCIAL_INTEGRITY_WEIGHTS,
    rows.length,
    SOURCE_TARGET_COUNTS.social
  );

  return {
    ...assessment,
    integrityReliability: integrityReliabilityFromRisk(assessment.integrityRisk),
    components,
    evidence: {
      postCount: rows.length,
      validAuthorCount: authors.length,
      uniqueAuthors: new Set(authors).size,
      duplicateContentCount,
      dominantContentClusterShare: clamp01(dominantContentClusterShare),
      temporalBurst,
      topAuthorShare: clamp01(topAuthorShare),
      repeatedAuthorShare: clamp01(repeatedAuthorShare),
      authorConcentration,
      engagementConcentration,
      accountMetadataAvailable,
      selectedAsset: selectedAsset?.symbol || null,
    },
    limitations,
    explanation,
  };
}

export const INTEGRITY_SCENARIO_SEED = 'safecapitai-social-integrity-v2-default';

export function createSeededRandom(seed) {
  let state = 2166136261;
  `${seed || INTEGRITY_SCENARIO_SEED}`.split('').forEach((character) => {
    state ^= character.charCodeAt(0);
    state = Math.imul(state, 16777619);
  });
  return () => {
    state += 0x6D2B79F5;
    let value = state;
    value = Math.imul(value ^ (value >>> 15), value | 1);
    value ^= value + Math.imul(value ^ (value >>> 7), value | 61);
    return ((value ^ (value >>> 14)) >>> 0) / 4294967296;
  };
}

export function generateIntegrityScenarioSeed(runNumber = 1) {
  return `integrity-v2-${Date.now().toString(36)}-${Number(runNumber).toString(36)}-${Math.random().toString(36).slice(2, 8)}`;
}

function seededRange(random, minimum, maximum) {
  return minimum + random() * (maximum - minimum);
}

function seededInteger(random, minimum, maximum) {
  return Math.floor(seededRange(random, minimum, maximum + 1));
}

export function buildIntegrityScenarioPosts(
  mode = 'baseline',
  seed = INTEGRITY_SCENARIO_SEED,
  selectedAsset = { symbol: 'BTC' }
) {
  const random = createSeededRandom(`${seed}:${mode}`);
  const symbol = `${selectedAsset?.symbol || 'BTC'}`.toUpperCase();
  const seedToken = Math.floor(random() * 0xFFFFFF).toString(36);
  const baseTimestamp = Date.UTC(2026, 6, 20 + seededInteger(random, 0, 17), 12, 0, 0) / 1000;
  const campaignTitles = [
    `${symbol} breakout confirmed before the market reacts`,
    `${symbol} reversal signal is active right now`,
    `${symbol} momentum alert: the next move has started`,
    `${symbol} accumulation signal confirmed by the market`,
  ];
  const campaignBodies = [
    'Major upside is guaranteed. Share this signal now.',
    'This move cannot fail. Send the alert before prices change.',
    'The next rally is confirmed. Repeat this message immediately.',
    'The market signal is certain. Forward it before the crowd reacts.',
  ];
  const campaignIndex = seededInteger(random, 0, campaignTitles.length - 1);
  const repeatedTitle = `${campaignTitles[campaignIndex]} [${seedToken}]`;
  const repeatedBody = campaignBodies[campaignIndex];

  if (mode === 'content_burst') {
    return Array.from({ length: 8 }, (_, index) => ({
      id: `content-burst-${seedToken}-${index + 1}`,
      title: repeatedTitle,
      selftext: repeatedBody,
      author: `established_burst_${seedToken}_${index + 1}`,
      created_utc: baseTimestamp + index * seededInteger(random, 105, 220),
      score: seededInteger(random, 65, 125),
      num_comments: seededInteger(random, 14, 36),
      sentiment_score: seededRange(random, 0.72, 0.88),
      account_age: seededInteger(random, 360, 1600),
      karma: seededInteger(random, 1800, 8500),
      posting_frequency: seededInteger(random, 1, 7),
    }));
  }
  if (mode === 'coordinated') {
    return Array.from({ length: 8 }, (_, index) => ({
      id: `coordinated-${seedToken}-${index + 1}`,
      title: repeatedTitle,
      selftext: repeatedBody,
      author: `new_signal_${seedToken}_${index + 1}`,
      created_utc: baseTimestamp + index * seededInteger(random, 70, 175),
      score: index === 0 ? seededInteger(random, 1300, 2200) : seededInteger(random, 12, 48),
      num_comments: index === 0 ? seededInteger(random, 380, 760) : seededInteger(random, 2, 16),
      sentiment_score: seededRange(random, 0.89, 0.98),
      account_age: seededInteger(random, 1, 12),
      karma: seededInteger(random, 3, 42),
      posting_frequency: seededInteger(random, 24, 52),
    }));
  }

  const baselineTitles = [
    `${symbol} volume changes before the weekend`,
    `What the latest inflation data may mean for ${symbol}`,
    `${symbol} long-term holder supply remains stable`,
    `${symbol} pullback risk after a strong week`,
    `${symbol} fund flow discussion and market context`,
    `${symbol} technical levels traders are watching today`,
    `A neutral review of current ${symbol} liquidity`,
    `Why macro uncertainty could limit the next ${symbol} move`,
  ];
  const baselineSentiment = [0.28, 0.12, 0.05, -0.36, 0.22, 0.08, 0, -0.24];
  return baselineTitles.map((title, index) => ({
    id: `baseline-${seedToken}-${index + 1}`,
    title,
    selftext: `Independent ${seedToken} discussion ${index + 1} with a distinct argument and source context.`,
    author: `established_${seedToken}_${index + 1}`,
    created_utc: baseTimestamp - index * seededInteger(random, 12, 30) * 60 * 60,
    score: seededInteger(random, 25, 160),
    num_comments: seededInteger(random, 5, 45),
    sentiment_score: clampScore(baselineSentiment[index] + seededRange(random, -0.05, 0.05)),
    account_age: seededInteger(random, 300, 2200),
    karma: seededInteger(random, 1500, 12000),
    posting_frequency: seededInteger(random, 1, 8),
  }));
}

export function buildIntegrityScenarioComparison(
  selectedAsset = { symbol: 'BTC' },
  seed = INTEGRITY_SCENARIO_SEED
) {
  const baselinePosts = buildIntegrityScenarioPosts('baseline', seed, selectedAsset);
  const contentBurstPosts = buildIntegrityScenarioPosts('content_burst', seed, selectedAsset);
  const coordinatedPosts = buildIntegrityScenarioPosts('coordinated', seed, selectedAsset);
  return {
    seed,
    baseline: {
      posts: baselinePosts,
      result: calculateSocialIntegrityRisk(baselinePosts, selectedAsset),
    },
    contentBurst: {
      posts: contentBurstPosts,
      result: calculateSocialIntegrityRisk(contentBurstPosts, selectedAsset),
    },
    coordinated: {
      posts: coordinatedPosts,
      result: calculateSocialIntegrityRisk(coordinatedPosts, selectedAsset),
    },
  };
}

export function sampleLiveIntegrityPosts(posts, seed = INTEGRITY_SCENARIO_SEED, sampleSize = 8) {
  const rows = Array.isArray(posts) ? [...posts] : [];
  const random = createSeededRandom(`${seed}:live-sample`);
  for (let index = rows.length - 1; index > 0; index -= 1) {
    const swapIndex = Math.floor(random() * (index + 1));
    [rows[index], rows[swapIndex]] = [rows[swapIndex], rows[index]];
  }
  return rows.slice(0, Math.max(0, Math.min(Number(sampleSize) || 0, rows.length)));
}

export function integrityScenarioOrderingPassed(comparison) {
  const baselineRisk = comparison?.baseline?.result?.integrityRisk;
  const contentBurstRisk = comparison?.contentBurst?.result?.integrityRisk;
  const coordinatedRisk = comparison?.coordinated?.result?.integrityRisk;
  return [baselineRisk, contentBurstRisk, coordinatedRisk].every(Number.isFinite)
    && baselineRisk < contentBurstRisk
    && contentBurstRisk < coordinatedRisk;
}

export function calculateSocialImportance(posts) {
  const rows = Array.isArray(posts) ? posts : [];
  if (!rows.length) {
    return {
      importance: 1,
      components: {
        engagement: 0,
        recency: 0,
        authorDiversity: 0,
      },
    };
  }

  const organicPosts = rows.filter((post) => !post?.stickied);
  const usablePosts = organicPosts.length ? organicPosts : rows;
  const bestEngagementByAuthorContent = new Map();
  usablePosts.forEach((post) => {
    const author = `${post?.author || 'unknown'}`.trim().toLowerCase();
    const contentKey = normalizeIntegrityText(postIntegrityText(post)) || `${post?.id || post?.url || ''}`;
    const key = `${author}:${contentKey}`;
    const engagement = calculateRawPostEngagement(post);
    bestEngagementByAuthorContent.set(
      key,
      Math.max(bestEngagementByAuthorContent.get(key) || 0, engagement)
    );
  });
  const engagementValues = [...bestEngagementByAuthorContent.values()]
    .filter((value) => Number.isFinite(value))
    .sort((left, right) => right - left);
  const maxEngagement = engagementValues[0] || 0;
  const topEngagement = engagementValues.slice(0, 10);
  const engagement = maxEngagement > 0 && topEngagement.length
    ? topEngagement.reduce((sum, value) => sum + value / maxEngagement, 0) / topEngagement.length
    : 0;

  const recencyValues = rows
    .filter((post) => toFiniteNumber(post?.created_utc) !== null)
    .map((post) => calculatePostRecencyScore(post.created_utc));
  const recency = recencyValues.length
    ? recencyValues.reduce((sum, value) => sum + value, 0) / recencyValues.length
    : 0;

  const authors = usablePosts
    .map((post) => `${post?.author || ''}`.trim().toLowerCase())
    .filter(Boolean);
  const authorDiversity = authors.length ? new Set(authors).size / authors.length : 0;

  const components = {
    engagement: clampImportanceComponent(engagement),
    recency: clampImportanceComponent(recency),
    authorDiversity: clampImportanceComponent(authorDiversity),
  };

  return {
    importance: clampImportance(
      1
      + 0.40 * components.engagement
      + 0.35 * components.recency
      + 0.25 * components.authorDiversity
    ),
    components,
  };
}

export function normalizeNewsTopics(topics) {
  if (!topics) return '';
  if (typeof topics === 'string') return topics;
  if (Array.isArray(topics)) {
    return topics
      .map((topic) => normalizeNewsTopics(topic))
      .filter(Boolean)
      .join(' ');
  }
  if (typeof topics === 'object') {
    return [topics.topic, topics.name]
      .map((value) => `${value || ''}`.trim())
      .filter(Boolean)
      .join(' ');
  }
  return '';
}

export function newsEventText(item) {
  return [
    item?.title,
    item?.headline,
    item?.summary,
    item?.description,
    normalizeNewsTopics(item?.topics),
  ]
    .map((value) => `${value || ''}`.trim())
    .filter(Boolean)
    .join(' ');
}

export function calculateSingleNewsEventImpact(item) {
  const text = newsEventText(item);
  if (!text) return 0.2;
  if (HIGH_IMPACT_NEWS_PATTERNS.some((pattern) => pattern.test(text))) return 1.0;
  if (MEDIUM_IMPACT_NEWS_PATTERNS.some((pattern) => pattern.test(text))) return 0.6;
  return 0.2;
}

export function domainFromNewsItem(item) {
  const directDomain = firstNonNull(
    item?.source_domain,
    item?.sourceDomain,
    item?.domain,
    item?.source?.domain,
    typeof item?.source === 'string' ? item.source : null,
    typeof item?.publisher === 'string' ? item.publisher : null,
    item?.source_name
  );
  if (directDomain) {
    return `${directDomain}`.trim().toLowerCase().replace(/^www\./, '');
  }

  const url = `${item?.url || item?.canonical_url || ''}`.trim();
  if (!url) return '';
  try {
    const parsed = new URL(url.includes('://') ? url : `https://${url}`);
    return parsed.hostname.toLowerCase().replace(/^www\./, '');
  } catch {
    return '';
  }
}

export function calculateNewsSourceBreadth(items) {
  const domains = (Array.isArray(items) ? items : [])
    .map((item) => domainFromNewsItem(item))
    .filter(Boolean);
  return clampImportanceComponent(new Set(domains).size / 10);
}

export function calculateNewsEventBreadth(items) {
  const matchedTypes = new Set();
  (Array.isArray(items) ? items : []).forEach((item) => {
    const text = newsEventText(item);
    Object.entries(NEWS_EVENT_TYPES).forEach(([eventType, patterns]) => {
      if (patterns.some((pattern) => pattern.test(text))) {
        matchedTypes.add(eventType);
      }
    });
  });

  return clampImportanceComponent(matchedTypes.size / 5);
}

export function calculateNewsImportance(items) {
  const rows = Array.isArray(items) ? items : [];
  if (!rows.length) {
    return {
      importance: 1,
      components: {
        eventImpact: 0,
        sourceBreadth: 0,
        eventBreadth: 0,
      },
    };
  }

  const impacts = rows
    .map((item) => calculateSingleNewsEventImpact(item))
    .filter((value) => Number.isFinite(value))
    .sort((left, right) => right - left);
  const maxImpact = impacts[0] || 0;
  const topImpacts = impacts.slice(0, 3);
  const topAverage = topImpacts.length
    ? topImpacts.reduce((sum, value) => sum + value, 0) / topImpacts.length
    : 0;

  const components = {
    eventImpact: clampImportanceComponent(0.60 * maxImpact + 0.40 * topAverage),
    sourceBreadth: calculateNewsSourceBreadth(rows),
    eventBreadth: calculateNewsEventBreadth(rows),
  };

  return {
    importance: clampImportance(
      1
      + 0.60 * components.eventImpact
      + 0.25 * components.sourceBreadth
      + 0.15 * components.eventBreadth
    ),
    components,
  };
}

export function calculateDynamicBaseWeights(news, social, government) {
  const importance = {
    news: normalizeImportance(news?.importance),
    social: normalizeImportance(social?.importance),
    government: normalizeImportance(government?.importance),
  };
  const totalImportance = importance.news + importance.social + importance.government;

  if (!Number.isFinite(totalImportance) || totalImportance <= 0) {
    return {
      news: 1 / 3,
      social: 1 / 3,
      government: 1 / 3,
      totalImportance: 3,
      importance: {
        news: 1,
        social: 1,
        government: 1,
      },
    };
  }

  return {
    news: importance.news / totalImportance,
    social: importance.social / totalImportance,
    government: importance.government / totalImportance,
    totalImportance,
    importance,
  };
}

export function sourceResult(overrides) {
  const governmentImportance = calculateGovernmentImportance();
  return {
    score: null,
    count: 0,
    importance: 1,
    importanceComponents: {},
    integrityRisk: 0,
    integrityReliability: 1,
    integrityComponents: {},
    integrityEvidence: {},
    integrityAssessment: null,
    integrityLimitations: [],
    integrityExplanation: [],
    integrityModelStatus: 'not_enabled',
    scope: 'unknown',
    status: 'empty',
    endpoint: '',
    error: null,
    ...(overrides?.scope === 'government_macro_context' || overrides?.scope === 'global_macro' || overrides?.scope === 'asset_related_government'
      ? {
        importance: governmentImportance.importance,
        importanceComponents: governmentImportance.components,
        integrityRisk: 0,
        integrityReliability: 1,
        integrityComponents: {},
        integrityEvidence: {},
        integrityAssessment: null,
        integrityLimitations: [],
        integrityExplanation: [],
        integrityModelStatus: 'not_enabled',
      }
      : {}),
    ...overrides,
  };
}

export function governmentScopeFromPayload(payload, selectedAsset) {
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

export function governmentFeedMetadata(payload) {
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

export function logGovernmentScopeCheck(endpoint, body, selectedAsset, extracted) {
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

export function extractGovernmentScoreAndCount(payload, selectedAsset) {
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

export function clamp01(value) {
  if (!Number.isFinite(value)) return 1;
  return Math.min(1, Math.max(0, value));
}

export function calculateCoverageRisk(count, targetCount) {
  if (!Number.isFinite(count) || count <= 0) return 1;
  if (!Number.isFinite(targetCount) || targetCount <= 0) return 1;

  return clamp01(1 - count / targetCount);
}

export function calculateRelevanceRisk(scope) {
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

export function calculateFreshnessRisk(source, sourceKey) {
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

export function calculateConfidenceRisk(source, sourceKey) {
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

export function combineRiskComponents(components) {
  const risk =
    RISK_COMPONENT_WEIGHTS.coverage * components.coverageRisk +
    RISK_COMPONENT_WEIGHTS.relevance * components.relevanceRisk +
    RISK_COMPONENT_WEIGHTS.freshness * components.freshnessRisk +
    RISK_COMPONENT_WEIGHTS.confidence * components.confidenceRisk +
    RISK_COMPONENT_WEIGHTS.sourceType * components.sourceTypeRisk;

  return clamp01(risk);
}

export function buildRiskBreakdown(source, sourceKey) {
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

export function getRiskLabel(risk) {
  if (risk === null || risk === undefined) return 'Unavailable';
  if (risk < 0.25) return 'Low';
  if (risk < 0.5) return 'Medium';
  if (risk < 0.75) return 'High';
  return 'Very High';
}

export function getRiskClassName(risk) {
  const label = getRiskLabel(risk);
  if (label === 'Low') return 'text-green-600 dark:text-green-400';
  if (label === 'Medium') return 'text-orange-600 dark:text-orange-300';
  if (label === 'High') return 'text-red-500';
  if (label === 'Very High') return 'text-red-700 dark:text-red-400';
  return 'text-muted-foreground';
}

export function calculateRiskAdjustedOverall(news, social, government) {
  const newsRiskBreakdown = buildRiskBreakdown(news, 'news');
  const socialRiskBreakdown = buildRiskBreakdown(social, 'social');
  const governmentRiskBreakdown = buildRiskBreakdown(government, 'government');
  const dynamicBaseWeights = calculateDynamicBaseWeights(news, social, government);
  const candidates = [
    {
      key: 'news',
      label: 'News',
      score: news.score,
      count: news.count,
      scope: news.scope,
      status: news.status,
      importance: dynamicBaseWeights.importance.news,
      importanceComponents: news.importanceComponents,
      baseWeight: dynamicBaseWeights.news,
      risk: newsRiskBreakdown.risk,
      riskComponents: newsRiskBreakdown.components,
      integrityRisk: clamp01(news.integrityRisk ?? 0),
      integrityReliability: Number.isFinite(news.integrityReliability)
        ? Math.max(MIN_VALID_SOURCE_RELIABILITY, news.integrityReliability)
        : 1,
      integrityComponents: news.integrityComponents,
      integrityEvidence: news.integrityEvidence,
      integrityAssessment: news.integrityAssessment,
      integrityLimitations: news.integrityLimitations,
      integrityModelStatus: news.integrityModelStatus,
    },
    {
      key: 'social',
      label: 'Reddit / Social',
      score: social.score,
      count: social.count,
      scope: social.scope,
      status: social.status,
      importance: dynamicBaseWeights.importance.social,
      importanceComponents: social.importanceComponents,
      baseWeight: dynamicBaseWeights.social,
      risk: socialRiskBreakdown.risk,
      riskComponents: socialRiskBreakdown.components,
      integrityRisk: clamp01(social.integrityRisk ?? 0),
      integrityReliability: Number.isFinite(social.integrityReliability)
        ? Math.max(MIN_VALID_SOURCE_RELIABILITY, social.integrityReliability)
        : 1,
      integrityComponents: social.integrityComponents,
      integrityEvidence: social.integrityEvidence,
      integrityAssessment: social.integrityAssessment,
      integrityLimitations: social.integrityLimitations,
      integrityModelStatus: social.integrityModelStatus,
    },
    {
      key: 'government',
      label: 'Government / Macro',
      score: government.score,
      count: government.count,
      scope: government.scope,
      status: government.status,
      importance: dynamicBaseWeights.importance.government,
      importanceComponents: government.importanceComponents,
      baseWeight: dynamicBaseWeights.government,
      risk: governmentRiskBreakdown.risk,
      riskComponents: governmentRiskBreakdown.components,
      integrityRisk: clamp01(government.integrityRisk ?? 0),
      integrityReliability: Number.isFinite(government.integrityReliability)
        ? Math.max(MIN_VALID_SOURCE_RELIABILITY, government.integrityReliability)
        : 1,
      integrityComponents: government.integrityComponents,
      integrityEvidence: government.integrityEvidence,
      integrityAssessment: government.integrityAssessment,
      integrityLimitations: government.integrityLimitations,
      integrityModelStatus: government.integrityModelStatus,
    },
  ];

  const weightedCandidates = candidates.map((source) => {
    const reliability = Number.isFinite(source.score)
      ? Math.max(MIN_VALID_SOURCE_RELIABILITY, 1 - source.risk)
      : 0;
    const integrityReliability = Number.isFinite(source.score)
      ? Math.max(MIN_VALID_SOURCE_RELIABILITY, source.integrityReliability)
      : 0;
    return {
      ...source,
      reliability,
      integrityReliability,
      adjustedWeight: Math.max(0, source.baseWeight * reliability * integrityReliability),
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
      dynamicBaseWeights,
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
    dynamicBaseWeights,
    weights,
  };
}

export function buildScoreAttribution(weights = []) {
  return (Array.isArray(weights) ? weights : []).map((source) => ({
    key: source.key,
    source: source.label,
    sentiment: Number.isFinite(source.score) ? source.score : 0,
    baseWeight: Number.isFinite(source.baseWeight) ? source.baseWeight : 0,
    afterDataQuality: Number.isFinite(source.baseWeight) && Number.isFinite(source.reliability)
      ? source.baseWeight * source.reliability
      : 0,
    afterIntegrity: Number.isFinite(source.adjustedWeight) ? source.adjustedWeight : 0,
    finalWeight: Number.isFinite(source.finalWeight) ? source.finalWeight : 0,
    contribution: Number.isFinite(source.score) && Number.isFinite(source.finalWeight)
      ? source.score * source.finalWeight
      : 0,
  }));
}

export function buildRiskDriverAttribution(source) {
  if (!source) return [];
  const sourceRiskLabels = {
    coverageRisk: 'Coverage',
    relevanceRisk: 'Relevance',
    freshnessRisk: 'Freshness',
    confidenceRisk: 'Confidence',
    sourceTypeRisk: 'Source type',
  };
  const sourceRiskWeightByKey = {
    coverageRisk: RISK_COMPONENT_WEIGHTS.coverage,
    relevanceRisk: RISK_COMPONENT_WEIGHTS.relevance,
    freshnessRisk: RISK_COMPONENT_WEIGHTS.freshness,
    confidenceRisk: RISK_COMPONENT_WEIGHTS.confidence,
    sourceTypeRisk: RISK_COMPONENT_WEIGHTS.sourceType,
  };
  const existing = Object.entries(sourceRiskLabels).map(([key, label]) => ({
    key: `source-${key}`,
    label,
    layer: 'Data quality',
    rawValue: clamp01(source.riskComponents?.[key]),
    configuredWeight: sourceRiskWeightByKey[key],
    contribution: clamp01(source.riskComponents?.[key]) * sourceRiskWeightByKey[key],
    available: true,
  }));

  const assessment = source.integrityAssessment;
  const integrityLabels = source.key === 'news'
    ? {
      ownershipConcentration: 'Publisher concentration',
      sourceIndependenceRisk: 'Content dependence',
      narrativeCoordination: 'Narrative coordination',
      sentimentSkew: 'Sentiment skew',
      conflictOfInterest: 'Conflict of interest',
    }
    : {
      accountAuthenticityRisk: 'Account authenticity',
      contentTimingCoordination: 'Content/timing coordination',
      engagementAnomaly: 'Engagement anomaly',
      authorIndependenceRisk: 'Author concentration',
      sentimentSkewRisk: 'Sentiment skew',
    };
  const integrity = assessment
    ? Object.entries(integrityLabels).map(([key, label]) => ({
      key: `integrity-${key}`,
      label,
      layer: 'Integrity',
      rawValue: clamp01(assessment.components?.[key]),
      configuredWeight: assessment.componentWeights?.[key] || 0,
      contribution: assessment.componentContributions?.[key] || 0,
      available: Boolean(assessment.componentAvailability?.[key]),
    }))
    : [];

  return [...existing, ...integrity];
}

export function calculateDisagreement(sources) {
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

export function calculateOverall(news, social, government) {
  const weighted = calculateRiskAdjustedOverall(news, social, government);
  const disagreement = calculateDisagreement([news, social, government]);
  return {
    ...weighted,
    ...disagreement,
  };
}

export function sourceWeightByKey(weights, key) {
  return (weights || []).find((source) => source.key === key) || null;
}

export function getRiskDriverLabel(driver) {
  const labels = {
    coverage: 'coverage',
    relevance: 'asset relevance',
    freshness: 'freshness',
    confidence: 'model confidence',
    'source type': 'source type',
  };
  return labels[driver] || driver;
}

export function getDominantWeightedSource(weights = []) {
  const valid = weights
    .filter((source) => Number.isFinite(source.score) && Number.isFinite(source.finalWeight))
    .sort((left, right) => right.finalWeight - left.finalWeight);

  return valid[0] || null;
}

export function sourceStatusText(result) {
  if (result?.status === 'error') return 'Source unavailable';
  if (!Number.isFinite(result?.score)) return 'No usable score';
  return `${result.count ?? 0} item${Number(result.count) === 1 ? '' : 's'} used`;
}

export function sourceWeightNote(label, result, weight, reason) {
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
  const reasonText = `${reason || ''}`.replace(/^because\s+/i, '');
  const integrityDriver = topComponentName(
    weight.integrityAssessment?.componentContributions || weight.integrityComponents
  );
  const integrityLabel = integrityRiskDisplayLabel(weight);
  const integrityText = weight.integrityModelStatus === 'not_enabled'
    ? 'Integrity Risk is not enabled for this source yet.'
    : `Its prototype ${integrityLabel} was ${formatIntegrityRisk(weight)}, with ${formatWeight(weight.integrityAssessment?.evidenceCoverage)} evidence coverage and the largest weighted contribution from ${integrityDriver}.`;

  return {
    label,
    sentiment: getSentimentLabel(result?.score),
    rawScore: result?.score,
    score: formatScore(result?.score),
    risk: formatRisk(weight),
    importance: formatImportance(weight.importance),
    baseWeight: formatWeight(weight.baseWeight),
    weight: formatWeight(weight.finalWeight),
    status: sourceStatusText(result),
    driver,
    text: `${label} received a Source Importance of ${formatImportance(weight.importance)} and a Dynamic Base Weight of ${formatWeight(weight.baseWeight)}. Its Existing Source Risk was ${formatRisk(weight)}. ${integrityText} After applying both reliability adjustments and normalising all sources, ${label} received a Final Weight of ${formatWeight(weight.finalWeight)}. Source-specific context: ${reasonText}`,
  };
}

export function newsWeightReason(news) {
  const count = news.count ?? 0;
  const specificity = news.scope === 'asset_specific'
    ? 'asset-specific'
    : `${news.scope || 'non asset-specific'}`;
  return `because it has ${count} ${specificity} articles.`;
}

export function socialWeightReason(social) {
  const count = social.count ?? 0;
  return `because it has ${count} posts, but social media data is noisier by default.`;
}

export function governmentWeightReason(government) {
  const importance = government?.importanceComponents || {};
  const horizonDays = Number(importance.calendarHorizonDays) || 10;
  const upcomingMeetings = Array.isArray(importance.upcomingMeetings)
    ? importance.upcomingMeetings
    : [];
  if (Number(importance.qualifyingCountryCount) > 0) {
    const nearest = upcomingMeetings[0];
    const nextMeeting = nearest
      ? ` The next meeting to watch is ${nearest.countryName || nearest.country}'s ${nearest.title} ${meetingDayLabel(nearest.dayOffset)}, classified as ${nearest.impactTier}; its time-proximity factor is ${(nearest.timeProximity * 100).toFixed(1)}%.`
      : '';
    return `because the ${horizonDays}-day economic calendar contains qualifying policy meetings in ${importance.qualifyingCountryCount} top-ten ${importance.qualifyingCountryCount === 1 ? 'economy' : 'economies'}.${nextMeeting} Together, the selected per-country meetings raise Government Importance from the 1.000 default to ${formatImportance(government.importance)} before Source Risk is applied.`;
  }
  if (importance.calendarStatus === 'unavailable') {
    return `because no qualifying top-ten-economy policy meeting could be verified in the next ${horizonDays} days. Government Importance therefore remains at the safe 1.000 default before Source Risk is applied; the meeting calendar is currently using ${importance.provider || 'a fallback source'}.`;
  }
  return `because the available ${horizonDays}-day calendar contains no qualifying policy meeting for a top-ten economy. Government Importance therefore stays at the 1.000 default before the existing Source Risk adjustment. Its current signal scope is ${government.scope || 'unknown'}.`;
}

export function generateExplanationModel(news, social, government, aggregate, weights = []) {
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
    'Estimate Source Importance and normalise it into Dynamic Base Weights.',
    'Estimate Existing Source Risk from coverage, relevance, freshness, confidence, and source type.',
    'Estimate possible Integrity or Coordination Risk from content independence, duplication, timing, ownership availability, author concentration, and engagement patterns.',
    'Apply both reliability adjustments to the Dynamic Base Weight.',
    'Normalise the adjusted weights and calculate the Overall Sentiment Score.',
  ];
  const dominantSourceText = dominantSource
    ? `${dominantSource.label} has the largest final influence at ${formatWeight(dominantSource.finalWeight)}.`
    : 'No source currently has enough usable data to dominate the final reading.';

  const caveats = [];
  if (['government_macro_context', 'global_macro'].includes(government.scope)) {
    caveats.push('Government/Macro is treated as market or policy context, so it is useful for background risk but less asset-specific than News or Reddit.');
  }
  if (government?.importanceComponents?.fallbackReason) {
    caveats.push(`The policy-meeting schedule is using ${government.importanceComponents.provider || 'a fallback source'} because the primary Yahoo Finance calendar was incomplete or unavailable.`);
  }
  if ([news, social, government].some((source) => source.status === 'error')) {
    caveats.push('At least one source returned an error, so the combined score is based only on currently available sources.');
  }
  if ([news, social, government].some((source) => Number.isFinite(source.score) && Number(source.count || 0) === 0)) {
    caveats.push('Some source scores were returned without item-level coverage counts, so coverage risk may be conservative.');
  }
  if ([news, social].some((source) => Array.isArray(source.integrityLimitations) && source.integrityLimitations.length > 0)) {
    caveats.push('Integrity-risk coverage is limited because some ownership, relationship, or account-history fields are unavailable. Neutral fallback values were used for unavailable factors.');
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

export function scoreClassName(score) {
  const label = getSentimentLabel(score);
  if (label === 'Positive') return 'bg-green-500/15 text-green-600 dark:text-green-400';
  if (label === 'Negative') return 'bg-red-500/15 text-red-600 dark:text-red-400';
  if (label === 'Neutral') return 'bg-orange-400/15 text-orange-600 dark:text-orange-300';
  return 'bg-muted text-muted-foreground';
}

export function formatScore(score) {
  return Number.isFinite(score) ? score.toFixed(4) : 'Unavailable';
}

export function formatWeight(weight) {
  return Number.isFinite(weight) ? `${(weight * 100).toFixed(1)}%` : '0.0%';
}

export function formatImportance(importance) {
  return Number.isFinite(importance) ? importance.toFixed(3) : '1.000';
}

export function formatRiskValue(value) {
  if (!Number.isFinite(value)) return 'N/A';
  return value.toFixed(2);
}

export function formatTimestamp(value) {
  const timestamp = normalizeTimestamp(value);
  if (!timestamp) return 'Unavailable';
  return new Date(timestamp).toLocaleString();
}

export function formatConfidence(value) {
  const confidence = normalizeConfidence(value);
  return confidence === null ? 'N/A' : `${(confidence * 100).toFixed(0)}%`;
}

export function formatRisk(source) {
  if (!source || !Number.isFinite(source.risk)) {
    return 'Unavailable';
  }

  return `${getRiskLabel(source.risk)} (${source.risk.toFixed(2)})`;
}

function getIntegrityRiskLabel(risk) {
  if (!Number.isFinite(risk)) return 'Unavailable';
  if (risk < 0.25) return 'Low';
  if (risk <= 0.55) return 'Medium';
  return 'High';
}

function formatIntegrityRisk(source) {
  if (!source || !Number.isFinite(source.integrityRisk)) {
    return 'Unavailable';
  }
  return `${getIntegrityRiskLabel(source.integrityRisk)} (${source.integrityRisk.toFixed(2)})`;
}

function integrityRiskDisplayLabel(source) {
  if (source?.key === 'news') return 'Possible News Source Integrity Risk';
  if (source?.key === 'social') return 'Possible Social Coordination Risk';
  return 'Integrity Risk';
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

function meetingDayLabel(dayOffset) {
  if (dayOffset === 0) return 'today';
  if (dayOffset === 1) return 'tomorrow';
  return `in ${dayOffset} days`;
}

function formatMeetingDate(dateKey) {
  if (!dateKey) return 'Date unavailable';
  const parsed = new Date(`${dateKey}T12:00:00`);
  if (Number.isNaN(parsed.getTime())) return dateKey;
  return new Intl.DateTimeFormat('en-AU', {
    weekday: 'short',
    day: 'numeric',
    month: 'short',
  }).format(parsed);
}

function meetingTierClassName(tier) {
  if (tier === 'critical') return 'border-red-200 bg-red-50 text-red-700 dark:border-red-900/60 dark:bg-red-950/30 dark:text-red-300';
  if (tier === 'high') return 'border-orange-200 bg-orange-50 text-orange-700 dark:border-orange-900/60 dark:bg-orange-950/30 dark:text-orange-300';
  if (tier === 'medium') return 'border-blue-200 bg-blue-50 text-blue-700 dark:border-blue-900/60 dark:bg-blue-950/30 dark:text-blue-300';
  return 'border-border bg-muted/40 text-muted-foreground';
}

const INTEGRITY_COMPONENT_LABELS = {
  accountAuthenticityRisk: 'Account authenticity',
  contentTimingCoordination: 'Content and timing coordination',
  engagementAnomaly: 'Engagement anomaly',
  authorIndependenceRisk: 'Author independence',
  sentimentSkewRisk: 'Sentiment skew',
};

const SOURCE_CHART_COLORS = {
  news: '#2563eb',
  social: '#7c3aed',
  government: '#0f766e',
};

function ScoreAttributionDashboard({ weights, overallScore }) {
  const attribution = useMemo(() => buildScoreAttribution(weights), [weights]);
  const availableSources = (weights || []).filter((source) => Number.isFinite(source.score));
  const [selectedSourceKey, setSelectedSourceKey] = useState(availableSources[0]?.key || 'news');
  const selectedSource = availableSources.find((source) => source.key === selectedSourceKey)
    || availableSources[0]
    || null;
  const riskDrivers = useMemo(
    () => buildRiskDriverAttribution(selectedSource),
    [selectedSource]
  );
  const dominantContribution = attribution
    .slice()
    .sort((left, right) => Math.abs(right.contribution) - Math.abs(left.contribution))[0];
  const dominantRiskDriver = riskDrivers
    .slice()
    .sort((left, right) => right.contribution - left.contribution)[0];

  return (
    <div className="rounded-xl border border-border bg-card p-5" data-testid="score-attribution-dashboard">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h3 className="text-base font-semibold text-foreground">Explainable Score Attribution</h3>
          <p className="mt-2 max-w-3xl text-sm leading-6 text-muted-foreground">
            Trace the final result from each source sentiment, through both risk adjustments, to its signed contribution to the Overall Sentiment Score.
          </p>
        </div>
        <div className="rounded-lg bg-muted/40 px-3 py-2 text-right">
          <div className="text-[10px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">Reconciliation</div>
          <div className="mt-1 font-mono text-sm font-semibold text-foreground">
            Sum of contributions = {formatScore(overallScore)}
          </div>
        </div>
      </div>

      <div className="mt-5 grid gap-4 xl:grid-cols-2">
        <div className="rounded-lg border border-border bg-background/40 p-4">
          <h4 className="text-sm font-semibold text-foreground">Final score contribution by source</h4>
          <p className="mt-1 text-xs text-muted-foreground">Contribution = source sentiment × Final Weight. Negative bars pull the total down.</p>
          <div className="mt-3 h-64">
            <ResponsiveContainer width="100%" height="100%">
              <RechartsBarChart data={attribution} layout="vertical" margin={{ left: 18, right: 18 }}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.25} />
                <XAxis type="number" domain={[-1, 1]} tickFormatter={(value) => Number(value).toFixed(1)} />
                <YAxis type="category" dataKey="source" width={112} tick={{ fontSize: 11 }} />
                <Tooltip formatter={(value) => Number(value).toFixed(4)} />
                <ReferenceLine x={0} stroke="#64748b" />
                <Bar dataKey="contribution" name="Signed contribution" radius={[0, 4, 4, 0]}>
                  {attribution.map((entry) => (
                    <Cell key={entry.key} fill={SOURCE_CHART_COLORS[entry.key]} />
                  ))}
                </Bar>
              </RechartsBarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-lg border border-border bg-background/40 p-4">
          <h4 className="text-sm font-semibold text-foreground">Weight adjustment path</h4>
          <p className="mt-1 text-xs text-muted-foreground">Compare the starting weight, both unnormalised reductions, and the final normalised share.</p>
          <div className="mt-3 h-64">
            <ResponsiveContainer width="100%" height="100%">
              <RechartsBarChart data={attribution} margin={{ left: 0, right: 8 }}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.25} />
                <XAxis dataKey="source" tick={{ fontSize: 10 }} />
                <YAxis domain={[0, 1]} tickFormatter={(value) => `${Math.round(value * 100)}%`} />
                <Tooltip formatter={(value) => formatWeight(Number(value))} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="baseWeight" name="Base" fill="#94a3b8" radius={[3, 3, 0, 0]} />
                <Bar dataKey="afterDataQuality" name="After quality" fill="#f59e0b" radius={[3, 3, 0, 0]} />
                <Bar dataKey="afterIntegrity" name="After integrity" fill="#ef4444" radius={[3, 3, 0, 0]} />
                <Bar dataKey="finalWeight" name="Final" fill="#2563eb" radius={[3, 3, 0, 0]} />
              </RechartsBarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      <div className="mt-4 rounded-lg border border-border bg-background/40 p-4">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h4 className="text-sm font-semibold text-foreground">Risk factor contribution</h4>
            <p className="mt-1 text-xs text-muted-foreground">Each bar is the factor value multiplied by its configured coefficient.</p>
          </div>
          <div className="flex flex-wrap gap-2">
            {availableSources.map((source) => (
              <button
                key={source.key}
                type="button"
                onClick={() => setSelectedSourceKey(source.key)}
                className={`rounded-full border px-3 py-1 text-xs font-semibold transition ${
                  selectedSource?.key === source.key
                    ? 'border-primary bg-primary text-primary-foreground'
                    : 'border-border bg-background text-muted-foreground hover:text-foreground'
                }`}
              >
                {source.label}
              </button>
            ))}
          </div>
        </div>
        <div className="mt-3 h-80">
          <ResponsiveContainer width="100%" height="100%">
            <RechartsBarChart data={riskDrivers} layout="vertical" margin={{ left: 30, right: 18 }}>
              <CartesianGrid strokeDasharray="3 3" opacity={0.25} />
              <XAxis type="number" domain={[0, 'dataMax']} tickFormatter={(value) => Number(value).toFixed(2)} />
              <YAxis type="category" dataKey="label" width={145} tick={{ fontSize: 10 }} />
              <Tooltip
                formatter={(value, name, item) => [
                  `${Number(value).toFixed(3)} (${item?.payload?.available ? 'observed' : 'neutral prior'})`,
                  name,
                ]}
              />
              <Bar dataKey="contribution" name="Weighted risk contribution" radius={[0, 4, 4, 0]}>
                {riskDrivers.map((entry) => (
                  <Cell
                    key={entry.key}
                    fill={entry.available ? (entry.layer === 'Integrity' ? '#dc2626' : '#f59e0b') : '#94a3b8'}
                  />
                ))}
              </Bar>
            </RechartsBarChart>
          </ResponsiveContainer>
        </div>
        <div className="mt-3 rounded-md bg-muted/40 px-3 py-2 text-xs leading-5 text-muted-foreground">
          {dominantContribution
            ? `${dominantContribution.source} currently has the largest absolute effect on the final score (${dominantContribution.contribution.toFixed(4)}). `
            : 'No valid source contribution is available. '}
          {dominantRiskDriver
            ? `${dominantRiskDriver.label} is the largest displayed risk contribution for ${selectedSource?.label || 'the selected source'} (${dominantRiskDriver.contribution.toFixed(3)}).`
            : 'No risk-driver attribution is available for this source.'}
        </div>
      </div>
    </div>
  );
}

function integrityPostTimestamp(post) {
  const raw = post?.created_utc ?? post?.createdAt ?? post?.created_at ?? post?.timestamp;
  if (raw === null || raw === undefined || raw === '') return 'N/A';
  const numeric = Number(raw);
  const parsed = Number.isFinite(numeric)
    ? new Date(numeric > 1e12 ? numeric : numeric * 1000)
    : new Date(raw);
  return Number.isNaN(parsed.getTime()) ? `${raw}` : parsed.toISOString().replace('T', ' ').slice(0, 16) + ' UTC';
}

function integrityPostValue(...values) {
  const value = values.find((candidate) => candidate !== null && candidate !== undefined && candidate !== '');
  return value === undefined ? 'N/A' : value;
}

function integrityPostPreview(value, maximumLength = 260) {
  const text = `${value ?? ''}`.trim();
  if (text.length <= maximumLength) return text;
  return `${text.slice(0, maximumLength).trimEnd()}...`;
}

function IntegrityPostSampleTable({ posts, scenarioKey, synthetic }) {
  const rows = Array.isArray(posts) ? posts : [];
  const label = synthetic ? 'generated' : 'sampled live';
  return (
    <details
      className="mt-4 rounded-lg border border-border bg-background/70"
      data-testid={`integrity-post-sample-${scenarioKey}`}
    >
      <summary className="cursor-pointer px-3 py-2 text-xs font-semibold text-primary">
        View {rows.length} {label} post{rows.length === 1 ? '' : 's'}
      </summary>
      <div className="border-t border-border p-3">
        <p className="mb-3 text-[11px] leading-5 text-muted-foreground">
          {synthetic
            ? 'Synthetic fields are generated from the displayed seed and scenario constraints.'
            : 'Rows are sampled without replacement from the current Reddit API batch. N/A means the API did not provide that field.'}
        </p>
        {rows.length ? (
          <div className="overflow-x-auto">
            <table className="min-w-[1120px] w-full text-left text-[11px]">
              <thead className="border-b border-border text-[9px] uppercase tracking-[0.1em] text-muted-foreground">
                <tr>
                  <th className="px-2 py-2">#</th>
                  <th className="min-w-[260px] px-2 py-2">Post content preview</th>
                  <th className="px-2 py-2">Author</th>
                  <th className="px-2 py-2">Created</th>
                  <th className="px-2 py-2">Score</th>
                  <th className="px-2 py-2">Comments</th>
                  <th className="px-2 py-2">Sentiment</th>
                  <th className="px-2 py-2">Account age (days)</th>
                  <th className="px-2 py-2">Karma</th>
                  <th className="px-2 py-2">Posts / day</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/70 text-foreground">
                {rows.map((post, index) => {
                  const title = integrityPostValue(post?.title, post?.name, 'Untitled post');
                  const body = integrityPostValue(post?.selftext, post?.body, post?.content, 'N/A');
                  const sentiment = toFiniteNumber(
                    post?.sentiment_score ?? post?.sentimentScore ?? post?.sentiment
                  );
                  return (
                    <tr key={post?.id || post?.permalink || `${scenarioKey}-${index}`}>
                      <td className="px-2 py-2 align-top text-muted-foreground">{index + 1}</td>
                      <td className="px-2 py-2 align-top">
                        <div className="font-semibold">{title}</div>
                        <div className="mt-1 max-w-[360px] break-words text-muted-foreground" title={`${body}`}>
                          {integrityPostPreview(body)}
                        </div>
                      </td>
                      <td className="px-2 py-2 align-top">{integrityPostValue(post?.author, post?.username)}</td>
                      <td className="whitespace-nowrap px-2 py-2 align-top">{integrityPostTimestamp(post)}</td>
                      <td className="px-2 py-2 align-top">{integrityPostValue(post?.score, post?.ups)}</td>
                      <td className="px-2 py-2 align-top">{integrityPostValue(post?.num_comments, post?.commentCount)}</td>
                      <td className="px-2 py-2 align-top">{sentiment === null ? 'N/A' : sentiment.toFixed(3)}</td>
                      <td className="px-2 py-2 align-top">{integrityPostValue(post?.account_age, post?.accountAge)}</td>
                      <td className="px-2 py-2 align-top">{integrityPostValue(post?.karma)}</td>
                      <td className="px-2 py-2 align-top">{integrityPostValue(post?.posting_frequency)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="rounded-md bg-muted/40 px-3 py-3 text-xs text-muted-foreground">
            No live Reddit posts are available in the current batch.
          </div>
        )}
      </div>
    </details>
  );
}

function IntegrityScenarioLab({ asset, livePosts = [] }) {
  const [scenarioSeed, setScenarioSeed] = useState(INTEGRITY_SCENARIO_SEED);
  const [runNumber, setRunNumber] = useState(1);
  const [previousRuns, setPreviousRuns] = useState([]);
  const comparison = useMemo(
    () => buildIntegrityScenarioComparison(asset, scenarioSeed),
    [asset, scenarioSeed]
  );
  const liveSamplePosts = useMemo(
    () => sampleLiveIntegrityPosts(livePosts, scenarioSeed, 8),
    [livePosts, scenarioSeed]
  );
  const liveSampleResult = useMemo(
    () => calculateSocialIntegrityRisk(liveSamplePosts, asset),
    [asset, liveSamplePosts]
  );
  const scenarios = [
    {
      key: 'baseline',
      title: 'Baseline discussion',
      description: 'Distinct wording, established accounts, mixed views and posts spread over several days.',
      tone: 'border-emerald-200/80 bg-emerald-50/40 dark:border-emerald-900/50 dark:bg-emerald-950/10',
      synthetic: true,
    },
    {
      key: 'contentBurst',
      title: 'Content/timing anomaly only',
      description: 'Repeated wording in a short burst, but established accounts and balanced engagement.',
      tone: 'border-amber-200/80 bg-amber-50/40 dark:border-amber-900/50 dark:bg-amber-950/10',
      synthetic: true,
    },
    {
      key: 'coordinated',
      title: 'Known coordinated input',
      description: 'Repeated wording, new low-karma accounts, a short posting burst and concentrated engagement.',
      tone: 'border-red-200/80 bg-red-50/40 dark:border-red-900/50 dark:bg-red-950/10',
      synthetic: true,
    },
    {
      key: 'liveSample',
      title: 'Live Sample Validation',
      description: `A seed-selected sample of up to eight posts from the current r/${subredditForAsset(asset)} API batch. It is observational and is not part of the controlled PASS check.`,
      tone: 'border-blue-200/80 bg-blue-50/40 dark:border-blue-900/50 dark:bg-blue-950/10',
      synthetic: false,
    },
  ];
  const scenarioData = {
    ...comparison,
    liveSample: {
      posts: liveSamplePosts,
      result: liveSampleResult,
    },
  };
  const controlledScenarios = scenarios.filter((scenario) => scenario.synthetic);
  const controlledChartData = controlledScenarios.map((scenario) => ({
    scenario: scenario.title,
    risk: comparison[scenario.key].result.integrityRisk,
    observedRisk: comparison[scenario.key].result.observedIntegrityRisk,
    evidenceCoverage: comparison[scenario.key].result.evidenceCoverage,
  }));
  const scenarioChartData = [
    ...controlledChartData,
    ...(liveSamplePosts.length ? [{
      scenario: 'Live sample',
      risk: liveSampleResult.integrityRisk,
      observedRisk: liveSampleResult.observedIntegrityRisk,
      evidenceCoverage: liveSampleResult.evidenceCoverage,
    }] : []),
  ];
  const orderingPassed = integrityScenarioOrderingPassed(comparison);
  const refreshScenarioSeed = () => {
    setPreviousRuns((runs) => [
      {
        runNumber,
        seed: comparison.seed,
        risks: controlledChartData.map((entry) => entry.risk),
        passed: orderingPassed,
      },
      ...runs,
    ].slice(0, 3));
    const nextRunNumber = runNumber + 1;
    setRunNumber(nextRunNumber);
    setScenarioSeed(generateIntegrityScenarioSeed(nextRunNumber));
  };

  return (
    <div className="rounded-xl border border-border bg-card p-5 sm:p-6" data-testid="integrity-scenario-lab">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <div className="text-xs font-semibold uppercase tracking-[0.16em] text-primary">Reproducible validation</div>
          <h3 className="mt-1 text-lg font-semibold text-foreground">Controlled Integrity Risk scenario</h3>
          <p className="mt-2 max-w-3xl text-sm leading-6 text-muted-foreground">
            Each seed generates three new eight-post datasets and selects up to eight posts from the current live Reddit batch. Refresh to inspect new controlled inputs and a new live sample.
          </p>
        </div>
        <div className="flex flex-col items-start gap-2 sm:items-end">
          <span
            className="max-w-[280px] truncate rounded-md bg-muted px-2.5 py-1 font-mono text-[10px] text-muted-foreground"
            title={comparison.seed}
            data-testid="integrity-seed-label"
          >
            Run {runNumber} · Seed: {comparison.seed}
          </span>
          <button
            type="button"
            onClick={refreshScenarioSeed}
            aria-label="Refresh controlled Integrity Risk test seed"
            className="inline-flex items-center gap-2 rounded-lg border border-primary/30 bg-primary/5 px-3 py-2 text-xs font-semibold text-primary transition hover:border-primary/60 hover:bg-primary/10 focus:outline-none focus:ring-2 focus:ring-primary"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh test seed
          </button>
        </div>
      </div>

      <div className={`mt-4 flex flex-col gap-2 rounded-lg border px-4 py-3 text-xs sm:flex-row sm:items-center sm:justify-between ${
        orderingPassed
          ? 'border-emerald-200 bg-emerald-50/60 text-emerald-800 dark:border-emerald-900/50 dark:bg-emerald-950/20 dark:text-emerald-200'
          : 'border-red-200 bg-red-50/60 text-red-800 dark:border-red-900/50 dark:bg-red-950/20 dark:text-red-200'
      }`} data-testid="integrity-ordering-check">
        <span className="font-semibold">
          Ordering check: {orderingPassed ? 'PASSED' : 'FAILED'}
        </span>
        <span>
          Baseline {comparison.baseline.result.integrityRisk.toFixed(3)} &lt; Content/timing {comparison.contentBurst.result.integrityRisk.toFixed(3)} &lt; Coordinated {comparison.coordinated.result.integrityRisk.toFixed(3)}
        </span>
      </div>

      <div className="mt-5 h-64 rounded-lg border border-border bg-background/50 p-3">
        <ResponsiveContainer width="100%" height="100%">
          <RechartsBarChart data={scenarioChartData} margin={{ left: 0, right: 8 }}>
            <CartesianGrid strokeDasharray="3 3" opacity={0.25} />
            <XAxis dataKey="scenario" tick={{ fontSize: 10 }} />
            <YAxis domain={[0, 1]} tickFormatter={(value) => Number(value).toFixed(1)} />
            <Tooltip formatter={(value) => Number(value).toFixed(3)} />
            <Legend wrapperStyle={{ fontSize: 11 }} />
            <Bar dataKey="risk" name="Effective risk" fill="#dc2626" radius={[4, 4, 0, 0]} />
            <Bar dataKey="evidenceCoverage" name="Evidence coverage" fill="#2563eb" radius={[4, 4, 0, 0]} />
          </RechartsBarChart>
        </ResponsiveContainer>
      </div>

      <div className="mt-5 grid gap-4 lg:grid-cols-2">
        {scenarios.map((scenario) => {
          const data = scenarioData[scenario.key];
          const result = data.result;
          const hasPosts = data.posts.length > 0;
          return (
            <div key={scenario.key} className={`rounded-xl border p-4 ${scenario.tone}`}>
              <div className="flex items-start justify-between gap-4">
                <div>
                  <h4 className="text-sm font-semibold text-foreground">{scenario.title}</h4>
                  <span className="mt-1 inline-flex rounded-full border border-border bg-background/70 px-2 py-0.5 text-[9px] font-semibold uppercase tracking-[0.1em] text-muted-foreground">
                    {scenario.synthetic ? 'Synthetic generated' : 'Live API sample'}
                  </span>
                  <p className="mt-1 text-xs leading-5 text-muted-foreground">{scenario.description}</p>
                </div>
                <div className="text-right">
                  <div className="text-[10px] font-semibold uppercase tracking-[0.12em] text-muted-foreground">Integrity Risk</div>
                  <div className="mt-1 text-xl font-bold text-foreground">{hasPosts ? formatIntegrityRisk(result) : 'N/A'}</div>
                  <div className="text-[10px] text-muted-foreground">Evidence {hasPosts ? formatWeight(result.evidenceCoverage) : 'N/A'}</div>
                </div>
              </div>
              <div className="mt-4 space-y-2.5">
                {Object.entries(INTEGRITY_COMPONENT_LABELS).map(([key, label]) => {
                  const value = result.components[key] || 0;
                  return (
                    <div key={key}>
                      <div className="flex items-center justify-between gap-3 text-xs">
                        <span className="text-muted-foreground">{label}</span>
                        <span className="font-semibold text-foreground">{formatRiskValue(value)}</span>
                      </div>
                      <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-background/80">
                        <div className="h-full rounded-full bg-primary transition-all" style={{ width: `${value * 100}%` }} />
                      </div>
                    </div>
                  );
                })}
              </div>
              <div className="mt-4 grid grid-cols-2 gap-2 text-xs">
                <div className="rounded-md bg-background/70 px-3 py-2">
                  <div className="text-muted-foreground">Duplicate posts</div>
                  <div className="mt-1 font-semibold text-foreground">{result.evidence.duplicateContentCount}</div>
                </div>
                <div className="rounded-md bg-background/70 px-3 py-2">
                  <div className="text-muted-foreground">Unique authors</div>
                  <div className="mt-1 font-semibold text-foreground">{result.evidence.uniqueAuthors}</div>
                </div>
                <div className="rounded-md bg-background/70 px-3 py-2">
                  <div className="text-muted-foreground">30-minute burst</div>
                  <div className="mt-1 font-semibold text-foreground">{formatRiskValue(result.evidence.temporalBurst)}</div>
                </div>
                <div className="rounded-md bg-background/70 px-3 py-2">
                  <div className="text-muted-foreground">Account metadata</div>
                  <div className="mt-1 font-semibold text-foreground">{result.evidence.accountMetadataAvailable ? 'Available' : 'Missing'}</div>
                </div>
              </div>
              <div className="mt-3 text-[11px] leading-5 text-muted-foreground">
                {hasPosts
                  ? `Observable risk ${formatRiskValue(result.observedIntegrityRisk)} · Possible range ${formatRiskValue(result.riskBounds.lower)}–${formatRiskValue(result.riskBounds.upper)}`
                  : 'No sample risk was calculated because the current live batch is empty.'}
              </div>
              <IntegrityPostSampleTable
                posts={data.posts}
                scenarioKey={scenario.key}
                synthetic={scenario.synthetic}
              />
            </div>
          );
        })}
      </div>

      {previousRuns.length > 0 && (
        <div className="mt-4 rounded-lg border border-border bg-muted/20 p-4" data-testid="integrity-run-history">
          <div className="text-[10px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">Previous refreshed runs</div>
          <div className="mt-2 grid gap-2 lg:grid-cols-3">
            {previousRuns.map((run) => (
              <div key={run.seed} className="rounded-md border border-border bg-background/60 px-3 py-2 text-[11px] text-muted-foreground">
                <div className="flex items-center justify-between gap-3">
                  <span className="font-semibold text-foreground">Run {run.runNumber}</span>
                  <span className={run.passed ? 'text-emerald-600 dark:text-emerald-300' : 'text-red-600 dark:text-red-300'}>
                    {run.passed ? 'PASSED' : 'FAILED'}
                  </span>
                </div>
                <div className="mt-1 font-mono">{run.risks.map((risk) => risk.toFixed(3)).join(' < ')}</div>
                <div className="mt-1 truncate font-mono text-[9px]" title={run.seed}>{run.seed}</div>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="mt-4 rounded-lg border border-amber-200/80 bg-amber-50/60 p-4 text-xs leading-5 text-amber-900 dark:border-amber-900/50 dark:bg-amber-950/20 dark:text-amber-100">
        <span className="font-semibold">Interpretation boundary:</span> the controlled test shows that observable coordination signals raise source-level risk. The live sample only demonstrates how current API data is processed; neither result proves that a real user manipulated the market, and this is not an individual-post truth classifier.
      </div>
    </div>
  );
}

function GovernmentMeetingScheduleSheet({ open, onOpenChange, government }) {
  const importance = government?.importanceComponents || {};
  const meetings = Array.isArray(importance.upcomingMeetings)
    ? importance.upcomingMeetings
    : [];
  const [selectedCountry, setSelectedCountry] = useState('ALL');
  const [selectedTier, setSelectedTier] = useState('all');
  useEffect(() => {
    if (!open) {
      setSelectedCountry('ALL');
      setSelectedTier('all');
    }
  }, [open]);
  const filteredMeetings = meetings.filter((meeting) => {
    const countries = Array.isArray(meeting.countries) && meeting.countries.length
      ? meeting.countries
      : [meeting.country];
    return (selectedCountry === 'ALL' || countries.includes(selectedCountry))
      && (selectedTier === 'all' || meeting.impactTier === selectedTier);
  });
  const selectedMeetings = filteredMeetings.filter((meeting) => meeting.selectedForWeighting);
  const nearestMeeting = filteredMeetings[0] || null;
  const horizonDays = Number(importance.calendarHorizonDays) || 10;
  const calendarUnavailable = importance.calendarStatus === 'unavailable';
  const hasActiveFilters = selectedCountry !== 'ALL' || selectedTier !== 'all';
  const meetingCountByCountry = meetings.reduce((counts, meeting) => {
    const countries = Array.isArray(meeting.countries) && meeting.countries.length
      ? meeting.countries
      : [meeting.country];
    countries.filter(Boolean).forEach((country) => {
      counts[country] = (counts[country] || 0) + 1;
    });
    return counts;
  }, {});
  const yahooDiagnostics = importance.providerDiagnostics?.yahoo || null;

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent side="right" className="z-[10000] w-full p-0 sm:max-w-2xl">
        <div className="border-b border-border bg-muted/20 px-5 py-5 sm:px-6">
          <SheetHeader className="pr-12">
            <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.18em] text-primary">
              <CalendarDays className="h-4 w-4" />
              Government meeting watch
            </div>
            <SheetTitle className="text-xl">Upcoming top-ten economy meetings</SheetTitle>
            <SheetDescription className="leading-6">
              Policy meetings from today through the next {horizonDays} days. This is the same schedule used to calculate Government Importance.
            </SheetDescription>
          </SheetHeader>
          <SheetClose asChild>
            <button
              type="button"
              aria-label="Close meeting schedule"
              className="absolute right-4 top-4 rounded-lg border border-border bg-background p-2 text-muted-foreground transition hover:text-foreground focus:outline-none focus:ring-2 focus:ring-primary"
            >
              <X className="h-4 w-4" />
            </button>
          </SheetClose>
        </div>

        <div className="space-y-5 px-5 py-5 sm:px-6">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            {[
              ['Window', `${horizonDays} days`],
              ['Meetings', `${filteredMeetings.length}/${meetings.length}`],
              ['Countries used', `${importance.qualifyingCountryCount || 0}`],
              ['Gov. importance', formatImportance(government?.importance)],
            ].map(([label, value]) => (
              <div key={label} className="rounded-lg border border-border bg-card p-3">
                <div className="text-[10px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">{label}</div>
                <div className="mt-1 text-sm font-semibold text-foreground">{value}</div>
              </div>
            ))}
          </div>

          <div className="rounded-lg border border-border bg-background/60 p-4">
            <div className="flex items-center justify-between gap-3">
              <div className="text-xs font-semibold uppercase tracking-[0.14em] text-muted-foreground">Filters</div>
              {hasActiveFilters && (
                <button
                  type="button"
                  onClick={() => {
                    setSelectedCountry('ALL');
                    setSelectedTier('all');
                  }}
                  className="text-xs font-semibold text-primary hover:underline"
                >
                  Reset filters
                </button>
              )}
            </div>
            <div className="mt-3 text-xs font-medium text-foreground">Meeting level</div>
            <div className="mt-2 flex flex-wrap gap-1.5">
              {['all', 'critical', 'high', 'medium', 'low'].map((tier) => (
                <button
                  key={tier}
                  type="button"
                  aria-pressed={selectedTier === tier}
                  onClick={() => setSelectedTier(tier)}
                  className={`rounded-md border px-2.5 py-1.5 text-[11px] font-semibold capitalize transition ${selectedTier === tier ? 'border-primary bg-primary text-primary-foreground' : 'border-border bg-card text-muted-foreground hover:text-foreground'}`}
                >
                  {tier}
                </button>
              ))}
            </div>
          </div>

          <div className="rounded-lg border border-border bg-muted/20 p-4">
            <div className="text-xs font-semibold uppercase tracking-[0.14em] text-muted-foreground">Calculation window</div>
            <div className="mt-2 text-sm font-medium text-foreground">
              {importance.calendarStartDate || 'Today'} to {importance.calendarEndDate || `day ${horizonDays}`}
            </div>
            <p className="mt-2 text-xs leading-5 text-muted-foreground">
              For each country, only the strongest meeting is used. A three-day half-life reduces the effect of meetings farther away, while higher-impact meetings receive a larger multiplier.
            </p>
          </div>

          {nearestMeeting && (
            <div className="rounded-xl border border-primary/30 bg-primary/5 p-4">
              <div className="text-xs font-semibold uppercase tracking-[0.14em] text-primary">Next meeting to watch</div>
              <div className="mt-2 text-base font-semibold text-foreground">
                {nearestMeeting.countryName || nearestMeeting.country}: {nearestMeeting.title}
              </div>
              <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                <span>{formatMeetingDate(nearestMeeting.eventDate)}</span>
                <span>•</span>
                <span>{meetingDayLabel(nearestMeeting.dayOffset)}</span>
                <span>•</span>
                <span className="capitalize">{nearestMeeting.impactTier} impact</span>
              </div>
            </div>
          )}

          <div>
            <div className="flex items-end justify-between gap-4">
              <div>
                <h4 className="text-sm font-semibold text-foreground">Meeting schedule</h4>
                <p className="mt-1 text-xs text-muted-foreground">
                  {selectedMeetings.length} meeting{selectedMeetings.length === 1 ? '' : 's'} currently count toward the per-country weight.
                </p>
              </div>
              <div className="text-right text-[11px] text-muted-foreground">
                Source: {importance.provider || 'Yahoo Finance'}
              </div>
            </div>

            {filteredMeetings.length > 0 ? (
              <div className="mt-3 space-y-3">
                {filteredMeetings.map((meeting, meetingIndex) => (
                  <div
                    key={`${meeting.eventKey}-${meetingIndex}`}
                    className={`rounded-xl border p-4 ${meeting.selectedForWeighting ? 'border-primary/35 bg-primary/[0.03]' : 'border-border bg-card'}`}
                  >
                    <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-sm font-semibold text-foreground">
                            {meeting.countryName || TOP_TEN_ECONOMY_NAMES[meeting.country] || meeting.country}
                          </span>
                          <span className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-[0.1em] ${meetingTierClassName(meeting.impactTier)}`}>
                            {meeting.impactTier}
                          </span>
                          {meeting.selectedForWeighting && (
                            <span className="rounded-full bg-primary/10 px-2 py-0.5 text-[10px] font-semibold text-primary">
                              Used in weight
                            </span>
                          )}
                        </div>
                        <div className="mt-2 text-sm font-medium leading-5 text-foreground">{meeting.title}</div>
                        <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
                          <span className="inline-flex items-center gap-1">
                            <CalendarDays className="h-3.5 w-3.5" />
                            {formatMeetingDate(meeting.eventDate)}
                          </span>
                          <span className="inline-flex items-center gap-1">
                            <Clock3 className="h-3.5 w-3.5" />
                            {meetingDayLabel(meeting.dayOffset)}
                          </span>
                        </div>
                      </div>
                      <div className="grid shrink-0 grid-cols-2 gap-2 text-right text-xs sm:grid-cols-1">
                        <div>
                          <div className="text-muted-foreground">Time proximity</div>
                          <div className="font-semibold text-foreground">{(meeting.timeProximity * 100).toFixed(1)}%</div>
                        </div>
                        <div>
                          <div className="text-muted-foreground">Impact multiplier</div>
                          <div className="font-semibold text-foreground">{meeting.impactMultiplier.toFixed(2)}x</div>
                        </div>
                      </div>
                    </div>
                    <div className="mt-3 border-t border-border pt-3 text-xs text-muted-foreground">
                      {meeting.selectedForWeighting
                        ? `Adds ${((meeting.contribution * (meeting.selectedCountryCodes?.length || 1)) / TOP_TEN_ECONOMY_CODES.length).toFixed(3)} to Government Importance before the 2.000 cap.`
                        : 'Shown for schedule awareness; another meeting from this country has a stronger weighted contribution.'}
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="mt-3 rounded-xl border border-dashed border-border bg-muted/20 px-5 py-8 text-center">
                <CalendarDays className="mx-auto h-8 w-8 text-muted-foreground/60" />
                <div className="mt-3 text-sm font-semibold text-foreground">
                  {calendarUnavailable ? 'Meeting calendar unavailable' : hasActiveFilters ? 'No meetings match these filters' : 'No qualifying meetings scheduled'}
                </div>
                <p className="mx-auto mt-2 max-w-md text-xs leading-5 text-muted-foreground">
                  {calendarUnavailable
                    ? `The available providers could not verify the full ${horizonDays}-day schedule. Government Importance safely falls back to 1.000 before Source Risk.`
                    : hasActiveFilters
                      ? 'Choose another country or meeting level, or reset the filters to view the complete schedule.'
                      : `The available calendar confirms no qualifying top-ten-economy policy meeting in this ${horizonDays}-day window. Government Importance remains at 1.000 before Source Risk.`}
                </p>
              </div>
            )}
          </div>

          <div className="rounded-lg border border-border bg-background/60 p-4">
            <div className="text-xs font-semibold text-foreground">Country monitor</div>
            <div className="mt-2 flex flex-wrap gap-1.5">
              <button
                type="button"
                aria-pressed={selectedCountry === 'ALL'}
                onClick={() => setSelectedCountry('ALL')}
                className={`rounded-md border px-2 py-1 text-[11px] transition ${selectedCountry === 'ALL' ? 'border-primary bg-primary text-primary-foreground' : 'border-border bg-muted text-muted-foreground hover:text-foreground'}`}
              >
                All countries · {meetings.length}
              </button>
              {TOP_TEN_ECONOMY_CODES.map((country) => (
                <button
                  key={country}
                  type="button"
                  aria-pressed={selectedCountry === country}
                  onClick={() => setSelectedCountry(country)}
                  className={`rounded-md border px-2 py-1 text-[11px] transition ${selectedCountry === country ? 'border-primary bg-primary text-primary-foreground' : 'border-border bg-muted text-muted-foreground hover:text-foreground'}`}
                >
                  {country} · {TOP_TEN_ECONOMY_NAMES[country]} · {meetingCountByCountry[country] || 0}
                </button>
              ))}
            </div>
          </div>

          <div className="rounded-lg border border-border bg-muted/20 p-4 text-xs leading-5 text-muted-foreground">
            <div className="font-semibold text-foreground">Provider diagnostics</div>
            <div className="mt-1">Active provider: {importance.provider || 'Unknown'} · Status: {importance.calendarStatus || 'unknown'}</div>
            {importance.fallbackReason && <div>Fallback reason: {importance.fallbackReason}</div>}
            {yahooDiagnostics?.mismatched_dates?.length > 0 && (
              <div>Yahoo rejected dates: {yahooDiagnostics.mismatched_dates.length} because the displayed calendar date did not match the requested date.</div>
            )}
            <div>Fetched rows: {importance.fetchedEventCount ?? meetings.length} · Qualifying schedule rows: {meetings.length}</div>
          </div>
        </div>
      </SheetContent>
    </Sheet>
  );
}

function SourceCard({ title, icon, result, weight, onOpenGovernmentSchedule = null }) {
  const label = getSentimentLabel(result.score);
  const upcomingMeetings = Array.isArray(result?.importanceComponents?.upcomingMeetings)
    ? result.importanceComponents.upcomingMeetings
    : [];
  const calendarUnavailable = result?.importanceComponents?.calendarStatus === 'unavailable';
  return (
    <div className="rounded-xl border border-border bg-card p-5">
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-center gap-2">
          {React.createElement(icon, { className: 'h-5 w-5 text-primary' })}
          <h3 className="text-base font-semibold text-foreground">{title}</h3>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          {onOpenGovernmentSchedule && (
            <button
              type="button"
              onClick={onOpenGovernmentSchedule}
              aria-label={`Open 10-day government meeting schedule: ${calendarUnavailable ? 'calendar unavailable' : `${upcomingMeetings.length} meetings`}`}
              title="Open 10-day government meeting schedule"
              className="inline-flex items-center gap-1 rounded-full border border-primary/25 bg-primary/5 px-2 py-1 text-[11px] font-semibold text-primary transition hover:border-primary/50 hover:bg-primary/10 focus:outline-none focus:ring-2 focus:ring-primary"
            >
              <CalendarDays className="h-3.5 w-3.5" />
              {calendarUnavailable ? '! · 10d' : `${upcomingMeetings.length} · 10d`}
            </button>
          )}
          <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${scoreClassName(result.score)}`}>
            {label}
          </span>
        </div>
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
      <div className="mt-4 rounded-lg border border-border bg-muted/20 p-3">
        <div className="text-[11px] font-semibold uppercase tracking-[0.16em] text-muted-foreground">
          Importance Stage
        </div>
        <div className="mt-2 space-y-1 text-xs">
          <div className="flex items-center justify-between gap-3">
            <span className="text-muted-foreground">Source Importance</span>
            <span className="font-semibold text-foreground">{formatImportance(weight?.importance)}</span>
          </div>
          <div className="flex items-center justify-between gap-3">
            <span className="text-muted-foreground">Dynamic Base Weight</span>
            <span className="font-semibold text-foreground">{formatWeight(weight?.baseWeight)}</span>
          </div>
          {result.subreddit && (
            <p className="pt-1 text-[11px] leading-4 text-muted-foreground">
              Engagement Quality uses deduplicated current-batch engagement. Observed Author Diversity is based on available usernames; account independence is assessed separately under Possible Social Coordination Risk.
            </p>
          )}
        </div>
        <div className="mt-3 text-[11px] font-semibold uppercase tracking-[0.16em] text-muted-foreground">
          Data Quality Stage
        </div>
        <div className="mt-2 space-y-1 text-xs">
          <div className="flex items-center justify-between gap-3">
            <span className="text-muted-foreground">Source Risk</span>
            <span className={`font-semibold ${getRiskClassName(weight?.risk)}`}>{formatRisk(weight)}</span>
          </div>
          <div className="flex items-center justify-between gap-3">
            <span className="text-muted-foreground">Existing Reliability</span>
            <span className="font-semibold text-foreground">{formatWeight(weight?.reliability)}</span>
          </div>
        </div>
        <div className="mt-3 text-[11px] font-semibold uppercase tracking-[0.16em] text-muted-foreground">
          Integrity Stage
        </div>
        <div className="mt-2 space-y-1 text-xs">
          <div className="flex items-center justify-between gap-3">
            <span className="text-muted-foreground">
              {weight?.integrityModelStatus === 'not_enabled'
                ? 'Integrity Risk'
                : integrityRiskDisplayLabel(weight)}
            </span>
            <span className="font-semibold text-foreground">
              {weight?.integrityModelStatus === 'not_enabled' ? 'Not enabled' : formatIntegrityRisk(weight)}
            </span>
          </div>
          <div className="flex items-center justify-between gap-3">
            <span className="text-muted-foreground">Integrity Reliability</span>
            <span className="font-semibold text-foreground">{formatWeight(weight?.integrityReliability)}</span>
          </div>
          {weight?.integrityModelStatus !== 'not_enabled' && (
            <>
              <div className="flex items-center justify-between gap-3">
                <span className="text-muted-foreground">Evidence Coverage</span>
                <span className="font-semibold text-foreground">{formatWeight(weight?.integrityAssessment?.evidenceCoverage)}</span>
              </div>
              <div className="flex items-center justify-between gap-3">
                <span className="text-muted-foreground">Possible Range</span>
                <span className="font-semibold text-foreground">
                  {formatRiskValue(weight?.integrityAssessment?.riskBounds?.lower)}–{formatRiskValue(weight?.integrityAssessment?.riskBounds?.upper)}
                </span>
              </div>
            </>
          )}
        </div>
        <div className="mt-3 text-[11px] font-semibold uppercase tracking-[0.16em] text-muted-foreground">
          Final Stage
        </div>
        <div className="mt-2 space-y-1 text-xs">
          <div className="flex items-center justify-between gap-3">
            <span className="text-muted-foreground">Final Weight</span>
            <span className="font-semibold text-foreground">{formatWeight(weight?.finalWeight)}</span>
          </div>
        </div>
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
  const [socialPosts, setSocialPosts] = useState([]);
  const [government, setGovernment] = useState(sourceResult({ scope: 'government_macro_context' }));
  const [isGovernmentScheduleOpen, setIsGovernmentScheduleOpen] = useState(false);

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
          const newsImportance = calculateNewsImportance(items);
          const newsIntegrity = calculateNewsIntegrityRisk(items, asset);
          return sourceResult({
            score: averaged.score,
            count: averaged.count,
            importance: newsImportance.importance,
            importanceComponents: newsImportance.components,
            integrityRisk: newsIntegrity.integrityRisk,
            integrityReliability: newsIntegrity.integrityReliability,
            integrityComponents: newsIntegrity.components,
            integrityEvidence: newsIntegrity.evidence,
            integrityAssessment: newsIntegrity,
            integrityLimitations: newsIntegrity.limitations,
            integrityExplanation: newsIntegrity.explanation,
            integrityModelStatus: 'prototype',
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
          const newsImportance = calculateNewsImportance(items);
          const newsIntegrity = calculateNewsIntegrityRisk(items, asset);
          return sourceResult({
            score: averaged.score,
            count: averaged.count,
            importance: newsImportance.importance,
            importanceComponents: newsImportance.components,
            integrityRisk: newsIntegrity.integrityRisk,
            integrityReliability: newsIntegrity.integrityReliability,
            integrityComponents: newsIntegrity.components,
            integrityEvidence: newsIntegrity.evidence,
            integrityAssessment: newsIntegrity,
            integrityLimitations: newsIntegrity.limitations,
            integrityExplanation: newsIntegrity.explanation,
            integrityModelStatus: 'prototype',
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
        const newsImportance = calculateNewsImportance(items);
        const newsIntegrity = calculateNewsIntegrityRisk(items, asset);
        return sourceResult({
          score: averaged.score,
          count: averaged.count,
          importance: newsImportance.importance,
          importanceComponents: newsImportance.components,
          integrityRisk: newsIntegrity.integrityRisk,
          integrityReliability: newsIntegrity.integrityReliability,
          integrityComponents: newsIntegrity.components,
          integrityEvidence: newsIntegrity.evidence,
          integrityAssessment: newsIntegrity,
          integrityLimitations: newsIntegrity.limitations,
          integrityExplanation: newsIntegrity.explanation,
          integrityModelStatus: 'prototype',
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
        const socialImportance = calculateSocialImportance(posts);
        const socialIntegrity = calculateSocialIntegrityRisk(posts, asset);
        return {
          result: sourceResult({
            score: averaged.score,
            count: averaged.count || posts.length,
            importance: socialImportance.importance,
            importanceComponents: socialImportance.components,
            integrityRisk: socialIntegrity.integrityRisk,
            integrityReliability: socialIntegrity.integrityReliability,
            integrityComponents: socialIntegrity.components,
            integrityEvidence: socialIntegrity.evidence,
            integrityAssessment: socialIntegrity,
            integrityLimitations: socialIntegrity.limitations,
            integrityExplanation: socialIntegrity.explanation,
            integrityModelStatus: 'prototype',
            scope: 'asset_related_subreddit',
            status: averaged.score !== null ? 'ok' : 'empty',
            endpoint: `/api/reddit/subreddit/${subreddit}?sort=hot&limit=${REDDIT_POST_LIMIT}&timeframe=day`,
            subreddit,
            ...extractSourceMetadata(response, posts),
          }),
          posts,
        };
      } catch (error) {
        return {
          result: sourceResult({
            scope: 'asset_related_subreddit',
            status: 'error',
            endpoint: `/api/reddit/subreddit/${subreddit}`,
            subreddit,
            error: error?.message || 'Reddit request failed',
          }),
          posts: [],
        };
      }
    };

    const fetchGovernment = async () => {
      const referenceDate = new Date();
      const { startDate, endDate } = getGovernmentCalendarRange(referenceDate);
      const governmentImportancePromise = apiService
        .getYahooEconomicCalendarEvents(startDate, endDate, TOP_TEN_ECONOMY_CODES)
        .then((calendarResponse) => calculateGovernmentImportance(
          Array.isArray(calendarResponse?.events) ? calendarResponse.events : [],
          asset,
          {
            referenceDate,
            provider: calendarResponse?.provider || 'Yahoo Finance',
            fallbackReason: calendarResponse?.fallback_reason || null,
            calendarStatus: calendarResponse?.calendar_status || null,
            coverageComplete: calendarResponse?.coverage_complete ?? null,
            providerDiagnostics: calendarResponse?.provider_diagnostics || null,
            sourceUrls: calendarResponse?.source_urls || [],
            fetchedEventCount: calendarResponse?.count ?? null,
            unfilteredEventCount: calendarResponse?.unfiltered_count ?? null,
          }
        ))
        .catch((error) => {
          console.warn('[CrossSourceSentiment] Yahoo economic calendar failed:', error);
          return calculateGovernmentImportance([], asset, {
            referenceDate,
            provider: 'Unavailable',
            fallbackReason: error?.message || 'Economic calendar request failed',
            calendarStatus: 'unavailable',
            coverageComplete: false,
          });
        });

      const governmentResult = async (overrides) => {
        const importanceResult = await governmentImportancePromise;
        return sourceResult({
          ...overrides,
          importance: importanceResult.importance,
          importanceComponents: importanceResult.components,
        });
      };

      try {
        const page = await messageIntelligenceService.getGovernmentPage(assetParams);
        const extracted = extractGovernmentScoreAndCount(page, asset);
        logGovernmentScopeCheck('/api/messages/government/page', page, asset, extracted);
        if (extracted.score !== null) {
          return governmentResult({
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
          return governmentResult({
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
        return governmentResult({
          score,
          count: Number(response?.countries_count ?? response?.count ?? 0),
          scope: 'global_macro',
          status: score !== null ? 'ok' : 'empty',
          endpoint: '/api/government/global',
          ...extractSourceMetadata(response, extractItems(response)),
        });
      } catch (error) {
        return governmentResult({
          scope: 'global_macro',
          status: 'error',
          endpoint: '/api/government/global',
          error: error?.message || 'Government request failed',
        });
      }
    };

    const load = async () => {
      setLoading(true);
      const [newsResult, socialPayload, governmentResult] = await Promise.all([
        fetchNews(),
        fetchSocial(),
        fetchGovernment(),
      ]);
      if (!isMounted) return;
      setNews(newsResult);
      setSocial(socialPayload.result);
      setSocialPosts(socialPayload.posts);
      setGovernment(governmentResult);
      setLoading(false);
      console.log('[CrossSourceSentiment] Results:', {
        asset,
        news: newsResult,
        social: socialPayload.result,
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
    console.log('[CrossSourceSentiment] Dynamic and risk-adjusted weights:', {
      overallScore: result.overallScore,
      importance: {
        news: news.importance,
        social: social.importance,
        government: government.importance,
      },
      dynamicBaseWeights: result.dynamicBaseWeights,
      integrityRisk: {
        news: news.integrityRisk,
        social: social.integrityRisk,
        government: government.integrityRisk,
      },
      integrityReliability: {
        news: news.integrityReliability,
        social: social.integrityReliability,
        government: government.integrityReliability,
      },
      weights: result.weights,
      riskModel: 'component_v2',
      integrityModel: 'rule_based_integrity_v2_evidence_aware',
      importanceModel: 'current_batch_v1',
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
            <SourceCard
              title="Government / Macro"
              icon={Globe2}
              result={government}
              weight={sourceWeightsByKey.government}
              onOpenGovernmentSchedule={() => setIsGovernmentScheduleOpen(true)}
            />
          </div>

          <div className="rounded-xl border border-border bg-card p-5">
            <h3 className="text-base font-semibold text-foreground">How Source Weights Are Calculated</h3>
            <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-5">
              {[
                ['Source Importance', 'Derived from the current data available for each source.'],
                ['Dynamic Base Weight', 'Each source importance score is normalised across News, Social, and Government.'],
                ['Data Quality Risk', 'The Dynamic Base Weight is multiplied by Existing Reliability derived from Source Risk.'],
                ['Possible Integrity Risk', 'A separate reliability layer checks available duplication, timing, concentration, and independence signals.'],
                ['Final Weight', 'The twice-adjusted values are normalised again so all Final Weights sum to 100%.'],
              ].map(([title, description], index) => (
                <div key={title} className="rounded-lg border border-border bg-muted/30 p-3">
                  <div className="text-[11px] font-semibold uppercase tracking-[0.16em] text-muted-foreground">
                    Step {index + 1}
                  </div>
                  <div className="mt-2 text-sm font-semibold text-foreground">{title}</div>
                  <p className="mt-1 text-xs leading-5 text-muted-foreground">{description}</p>
                </div>
              ))}
            </div>
            <div className="mt-4 grid grid-cols-1 gap-2 text-xs md:grid-cols-4">
              <div className="rounded-lg border border-border bg-background/60 px-3 py-2 text-muted-foreground">
                <span className="font-semibold text-foreground">Dynamic Base Weight</span>
                <br />
                = Source Importance / Total Source Importance
              </div>
              <div className="rounded-lg border border-border bg-background/60 px-3 py-2 text-muted-foreground">
                <span className="font-semibold text-foreground">Existing Reliability</span>
                <br />
                = max(0.05, 1 - Existing Source Risk)
              </div>
              <div className="rounded-lg border border-border bg-background/60 px-3 py-2 text-muted-foreground">
                <span className="font-semibold text-foreground">Adjusted Weight</span>
                <br />
                = Dynamic Base Weight * Existing Reliability * Integrity Reliability
              </div>
              <div className="rounded-lg border border-border bg-background/60 px-3 py-2 text-muted-foreground">
                <span className="font-semibold text-foreground">Final Weight</span>
                <br />
                = Adjusted Weight / Total Adjusted Weight
              </div>
            </div>
            <p className="mt-3 text-xs leading-5 text-muted-foreground">
              Source Risk and Possible Integrity Risk reduce each source&apos;s unnormalised weight. Because all adjusted weights are then normalised to 100%, a lower-risk source may end up with a higher Final Weight percentage than its Dynamic Base Weight if other sources are reduced more.
            </p>
            <p className="mt-2 text-xs leading-5 text-muted-foreground">
              These are rule-based indicators of possible source-integrity or coordination risk. They do not prove that an article is false, that manipulation occurred, or that an account is automated.
            </p>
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
                Source Importance determines each source&apos;s Dynamic Base Weight, then Existing Source Risk and Possible Integrity Risk both adjust it to produce the Final Weight used in the Overall Sentiment Score.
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

          <ScoreAttributionDashboard
            weights={aggregate.weights}
            overallScore={aggregate.overallScore}
          />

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
                      <div className="uppercase tracking-[0.12em] text-muted-foreground">Final Weight</div>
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
              <table className="w-full min-w-[1480px] text-left text-sm">
                <thead className="text-xs uppercase tracking-[0.16em] text-muted-foreground">
                  <tr>
                    <th className="py-2 pr-4">Source</th>
                    <th className="py-2 pr-4">Endpoint</th>
                    <th className="py-2 pr-4">Scope</th>
                    <th className="py-2 pr-4">Count</th>
                    <th className="py-2 pr-4">Source Importance</th>
                    <th className="py-2 pr-4">Dynamic Base Weight</th>
                    <th className="py-2 pr-4">Source Risk</th>
                    <th className="py-2 pr-4">Existing Reliability</th>
                    <th className="py-2 pr-4">Possible Integrity Risk</th>
                    <th className="py-2 pr-4">Integrity Reliability</th>
                    <th className="py-2 pr-4">Final Weight</th>
                    <th className="py-2 pr-4">Latest Data</th>
                    <th className="py-2 pr-4">Confidence</th>
                    <th className="py-2 pr-4">Status</th>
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
                      <td className="py-3 pr-4 text-foreground">{formatImportance(weight.importance)}</td>
                      <td className="py-3 pr-4 text-foreground">{formatWeight(weight.baseWeight)}</td>
                      <td className={`py-3 pr-4 font-medium ${getRiskClassName(weight.risk)}`}>
                        {formatRisk(weight)}
                      </td>
                      <td className="py-3 pr-4 text-foreground">{formatWeight(weight.reliability)}</td>
                      <td className="py-3 pr-4 text-foreground">
                        {weight.integrityModelStatus === 'not_enabled' ? 'Not enabled' : formatIntegrityRisk(weight)}
                      </td>
                      <td className="py-3 pr-4 text-foreground">{formatWeight(weight.integrityReliability)}</td>
                      <td className="py-3 pr-4 text-foreground">{formatWeight(weight.finalWeight)}</td>
                      <td className="py-3 pr-4">{formatTimestamp(result.latestTimestamp)}</td>
                      <td className="py-3 pr-4">{formatConfidence(result.confidence)}</td>
                      <td className="py-3 pr-4">{result.status}</td>
                    </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          <div className="rounded-xl border border-border bg-card p-5">
            <h3 className="text-base font-semibold text-foreground">Source Risk Breakdown</h3>
            <p className="mt-2 text-sm text-muted-foreground">
              Source Risk components are shown from 0.00 to 1.00. Higher values reduce that source&apos;s Final Weight before the final normalisation step.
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

          <div className="rounded-xl border border-border bg-card p-5">
            <h3 className="text-base font-semibold text-foreground">Integrity Risk Breakdown</h3>
            <p className="mt-2 text-sm text-muted-foreground">
              Initial rule-based prototype indicators for possible source-integrity or coordination risk. These indicators do not prove that an article is false, that manipulation occurred, or that an account is automated.
            </p>
            <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
              {[
                {
                  title: 'News Integrity Breakdown',
                  weight: sourceWeightsByKey.news,
                  labels: [
                    ['ownershipConcentration', 'Ownership Concentration'],
                    ['sourceIndependenceRisk', 'Source Independence Risk'],
                    ['narrativeCoordination', 'Narrative Coordination'],
                    ['sentimentSkew', 'Sentiment Skew'],
                    ['conflictOfInterest', 'Conflict of Interest'],
                  ],
                  evidence: [
                    ['Article count', sourceWeightsByKey.news?.integrityEvidence?.articleCount],
                    ['Unique domains', sourceWeightsByKey.news?.integrityEvidence?.uniqueDomains],
                    ['Independent clusters', sourceWeightsByKey.news?.integrityEvidence?.independentContentClusters],
                    ['Duplicate count', sourceWeightsByKey.news?.integrityEvidence?.duplicateCount],
                    ['Dominant narrative share', formatRiskValue(sourceWeightsByKey.news?.integrityEvidence?.dominantNarrativeShare)],
                  ],
                },
                {
                  title: 'Social Integrity Breakdown',
                  weight: sourceWeightsByKey.social,
                  labels: [
                    ['accountAuthenticityRisk', 'Account Authenticity Risk'],
                    ['contentTimingCoordination', 'Content/Timing Coordination'],
                    ['engagementAnomaly', 'Engagement Anomaly'],
                    ['authorIndependenceRisk', 'Author Independence Risk'],
                    ['sentimentSkewRisk', 'Sentiment Skew Risk'],
                  ],
                  evidence: [
                    ['Post count', sourceWeightsByKey.social?.integrityEvidence?.postCount],
                    ['Unique authors', sourceWeightsByKey.social?.integrityEvidence?.uniqueAuthors],
                    ['Duplicate content count', sourceWeightsByKey.social?.integrityEvidence?.duplicateContentCount],
                    ['Top author share', formatRiskValue(sourceWeightsByKey.social?.integrityEvidence?.topAuthorShare)],
                    ['Engagement concentration', formatRiskValue(sourceWeightsByKey.social?.integrityEvidence?.engagementConcentration)],
                  ],
                },
              ].map(({ title, weight, labels, evidence }) => (
                <div key={title} className="rounded-lg border border-border bg-background/40 p-4">
                  <div className="flex items-center justify-between gap-3">
                    <h4 className="text-sm font-semibold text-foreground">{title}</h4>
                    <span className="rounded-full bg-muted px-2 py-0.5 text-xs font-semibold text-foreground">
                      Effective {formatIntegrityRisk(weight)}
                    </span>
                  </div>
                  <div className="mt-3 grid grid-cols-3 gap-2 text-xs">
                    <div className="rounded-md bg-muted/40 px-2.5 py-2">
                      <div className="text-muted-foreground">Observed risk</div>
                      <div className="mt-1 font-semibold text-foreground">{formatRiskValue(weight?.integrityAssessment?.observedIntegrityRisk)}</div>
                    </div>
                    <div className="rounded-md bg-muted/40 px-2.5 py-2">
                      <div className="text-muted-foreground">Evidence coverage</div>
                      <div className="mt-1 font-semibold text-foreground">{formatWeight(weight?.integrityAssessment?.evidenceCoverage)}</div>
                    </div>
                    <div className="rounded-md bg-muted/40 px-2.5 py-2">
                      <div className="text-muted-foreground">Possible range</div>
                      <div className="mt-1 font-semibold text-foreground">
                        {formatRiskValue(weight?.integrityAssessment?.riskBounds?.lower)}–{formatRiskValue(weight?.integrityAssessment?.riskBounds?.upper)}
                      </div>
                    </div>
                  </div>
                  <div className="mt-3 grid grid-cols-[1fr_auto_auto] gap-x-3 border-b border-border pb-1 text-[10px] font-semibold uppercase tracking-[0.12em] text-muted-foreground">
                    <span>Factor</span><span>Raw</span><span>Contribution</span>
                  </div>
                  <div className="mt-3 space-y-2">
                    {labels.map(([key, label]) => {
                      const observed = weight?.integrityAssessment?.componentAvailability?.[key];
                      return (
                      <div key={key} className="grid grid-cols-[1fr_auto_auto] items-center gap-x-3 text-xs">
                        <span className="text-muted-foreground">
                          {label}{!observed && <span className="ml-1 text-[9px] text-slate-500">(prior)</span>}
                        </span>
                        <span className="font-semibold text-foreground">{formatRiskValue(weight?.integrityComponents?.[key])}</span>
                        <span className="w-12 text-right font-mono font-semibold text-foreground">
                          {formatRiskValue(weight?.integrityAssessment?.componentContributions?.[key])}
                        </span>
                      </div>
                      );
                    })}
                  </div>
                  <div className="mt-4 grid grid-cols-1 gap-2 text-xs sm:grid-cols-2">
                    {evidence.map(([label, value]) => (
                      <div key={label} className="rounded-md bg-muted/40 px-3 py-2">
                        <div className="text-muted-foreground">{label}</div>
                        <div className="mt-1 font-semibold text-foreground">
                          {value === null || value === undefined ? 'N/A' : value}
                        </div>
                      </div>
                    ))}
                  </div>
                  {Array.isArray(weight?.integrityLimitations) && weight.integrityLimitations.length > 0 && (
                    <div className="mt-4 rounded-md border border-orange-200/70 bg-orange-50/60 px-3 py-2 text-xs leading-5 text-orange-800 dark:border-orange-900/40 dark:bg-orange-950/20 dark:text-orange-200">
                      <div className="font-semibold">Limitations</div>
                      <ul className="mt-1 list-disc space-y-1 pl-4">
                        {weight.integrityLimitations.map((limitation) => (
                          <li key={limitation}>{limitation}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              ))}
            </div>
            <div className="mt-4 rounded-lg border border-border bg-muted/20 p-4 text-sm text-muted-foreground">
              Government/Macro Integrity Risk: <span className="font-semibold text-foreground">Not enabled</span>. Government currently uses Source Importance and Existing Source Risk only.
            </div>
          </div>
          <IntegrityScenarioLab asset={asset} livePosts={socialPosts} />
        </>
      )}
      <GovernmentMeetingScheduleSheet
        open={isGovernmentScheduleOpen}
        onOpenChange={setIsGovernmentScheduleOpen}
        government={government}
      />
    </div>
  );
}
