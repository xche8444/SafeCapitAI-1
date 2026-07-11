import React, { useEffect, useMemo, useRef, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import {
  ArrowRight,
  BrainCircuit,
  Landmark,
  LoaderCircle,
  MessageSquare,
  Newspaper,
  Search,
  Sparkles,
  Trash2,
} from 'lucide-react';
import LandingModeSwitch from '../components/landing/LandingModeSwitch';
import {
  buildAnalysisRoute,
  buildMessageIntelligenceActions,
  buildMessageIntelligencePath,
  buildSmartWorkspaceCards,
  extractPromptCandidates,
  getPresetAssetMatch,
  inferPromptInsights,
  normalizeLandingAsset,
  resolveLandingAssetQuery,
} from '../components/landing/landingChatRouting';
import { apiService } from '../services/api';
import { messageIntelligenceService } from '../services/messageIntelligenceService';

const EXAMPLE_PROMPTS = [
  'Check my portfolio risk before I rebalance.',
  'NVDA dropped after earnings. Where should I look first?',
  'Is Bitcoin risk coming from headlines or social hype?',
  'Show me the macro angle for Gold.',
  'PLTR looks strange today. Is it price or message flow?',
  'Run a stress-first view for my portfolio.',
  'What is the market-wide shake signal right now?',
  'Can you map SOL to the right workspace?',
];

const CHAT_STORAGE_VERSION = 2;
const CHAT_STORAGE_KEY = 'safecapitai:landing-chat-smart:v2';

const CHAT_STATUS = [
  'Reading intent',
  'Checking market tape',
  'Matching workspace',
  'Preparing next move',
];

const MARKET_PROBE_CATEGORIES = ['stock', 'crypto', 'forex', 'futures'];
const MARKET_CATEGORY_PRIORITY = {
  stock: 4,
  crypto: 3,
  futures: 2,
  forex: 1,
};
const FOREX_CURRENCIES = new Set(['AUD', 'CAD', 'CHF', 'CNH', 'CNY', 'EUR', 'GBP', 'HKD', 'JPY', 'MXN', 'NZD', 'SGD', 'TRY', 'USD', 'ZAR']);
const FUTURES_PROBE_SYMBOLS = new Set(['CL', 'ES', 'GC', 'GOLD', 'NG', 'NQ', 'NATGAS', 'OIL', 'RTY', 'SI', 'SILVER', 'WTI', 'XAG', 'XAGUSD', 'XAU', 'XAUUSD', 'YM']);
const CRYPTO_PROBE_SYMBOLS = new Set(['AAVE', 'ADA', 'APT', 'ARB', 'ATOM', 'AVAX', 'BCH', 'BNB', 'BTC', 'DOGE', 'DOT', 'ETC', 'ETH', 'FIL', 'HBAR', 'ICP', 'INJ', 'LINK', 'LTC', 'NEAR', 'OP', 'PEPE', 'SEI', 'SHIB', 'SOL', 'SUI', 'TON', 'TRX', 'UNI', 'WIF', 'XLM', 'XRP']);

export const CATEGORY_BADGE = {
  crypto: 'Crypto',
  stock: 'Stock',
  forex: 'Forex',
  futures: 'Futures',
};

const getStoredChatState = () => {
  if (typeof window === 'undefined') return null;
  try {
    const raw = window.localStorage.getItem(CHAT_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (parsed?.version !== CHAT_STORAGE_VERSION) return null;
    return parsed;
  } catch (_) {
    return null;
  }
};

const persistChatState = ({ messages, lastAnalysis, analysisHistory }) => {
  if (typeof window === 'undefined') return;
  try {
    window.localStorage.setItem(
      CHAT_STORAGE_KEY,
      JSON.stringify({
        version: CHAT_STORAGE_VERSION,
        savedAt: new Date().toISOString(),
        messages: Array.isArray(messages) ? messages.slice(-24) : [],
        lastAnalysis,
        analysisHistory: Array.isArray(analysisHistory) ? analysisHistory.slice(-12) : [],
      }),
    );
  } catch (_) {
    // Local cache is a convenience; failing storage should never block chat.
  }
};

const clearStoredChatState = () => {
  if (typeof window === 'undefined') return;
  try {
    window.localStorage.removeItem(CHAT_STORAGE_KEY);
  } catch (_) {
    // Ignore storage cleanup failures.
  }
};

const formatPrice = (value) => {
  const amount = Number(value);
  if (!Number.isFinite(amount)) return '--';
  if (Math.abs(amount) >= 1000) {
    return new Intl.NumberFormat('en-US', {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    }).format(amount);
  }
  if (Math.abs(amount) >= 1) {
    return new Intl.NumberFormat('en-US', {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    }).format(amount);
  }
  return new Intl.NumberFormat('en-US', {
    minimumFractionDigits: 4,
    maximumFractionDigits: 4,
  }).format(amount);
};

const formatCompactNumber = (value) => {
  const amount = Number(value);
  if (!Number.isFinite(amount)) return '--';
  return new Intl.NumberFormat('en-US', {
    notation: 'compact',
    maximumFractionDigits: 1,
  }).format(amount);
};

const formatSignedPercent = (value) => {
  const amount = Number(value);
  if (!Number.isFinite(amount)) return '--';
  const sign = amount > 0 ? '+' : '';
  return `${sign}${amount.toFixed(2)}%`;
};

const formatRelativeTime = (value) => {
  if (!value) return 'Saved in cache';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return 'Saved in cache';
  const diffMs = Date.now() - date.getTime();
  const diffHours = Math.max(0, Math.round(diffMs / 3600000));
  if (diffHours < 1) return 'Saved less than 1h ago';
  if (diffHours < 24) return `Saved ${diffHours}h ago`;
  const diffDays = Math.round(diffHours / 24);
  return `Saved ${diffDays}d ago`;
};

const describeRSI = (value) => {
  const amount = Number(value);
  if (!Number.isFinite(amount)) return 'Balanced';
  if (amount >= 70) return 'Overheated';
  if (amount <= 30) return 'Pressed';
  if (amount >= 55) return 'Leaning strong';
  if (amount <= 45) return 'Leaning soft';
  return 'Balanced';
};

const NEWS_OUTLOOK_LABEL = {
  bullish: 'Bullish',
  positive: 'Bullish',
  neutral: 'Neutral',
  bearish: 'Bearish',
  negative: 'Bearish',
};

const normalizeNewsOutlook = (impactLabel, sentimentLabel) => {
  const impact = String(impactLabel || '').trim().toLowerCase();
  const sentiment = String(sentimentLabel || '').trim().toLowerCase();
  if (NEWS_OUTLOOK_LABEL[impact]) return impact;
  if (NEWS_OUTLOOK_LABEL[sentiment]) return sentiment;
  return 'neutral';
};

const getNewsOutlookLabel = (outlook) => NEWS_OUTLOOK_LABEL[String(outlook || '').toLowerCase()] || 'Neutral';

const getNewsOutlookTone = (outlook) => {
  const normalized = String(outlook || '').toLowerCase();
  if (normalized === 'bullish' || normalized === 'positive') return 'from-emerald-400/18 to-cyan-500/10';
  if (normalized === 'bearish' || normalized === 'negative') return 'from-rose-400/18 to-orange-500/10';
  return 'from-fuchsia-400/18 to-cyan-500/10';
};

const formatRelatedNewsCount = (value) => {
  const count = Number(value);
  if (!Number.isFinite(count) || count <= 0) return '0 related stories';
  if (count === 1) return '1 related story';
  return `${new Intl.NumberFormat('en-US').format(count)} related stories`;
};

const shouldShowMessageActions = (prompt, insights, asset) => {
  if (!asset?.ticker) return false;
  return /\b(message|messages|news|headlines?|social|government|policy|sentiment|catalyst|catalysts)\b/i.test(String(prompt || ''));
};

const normalizeAssetOnlyText = (value) => String(value || '').toLowerCase().replace(/[^a-z0-9]/g, '');

const normalizeSnapshotTicker = (asset) => {
  const ticker = String(asset?.ticker || '').trim();
  if ((asset?.category || '').toLowerCase() === 'forex') {
    return ticker.replace(/[^A-Z0-9]/gi, '').toUpperCase();
  }
  return ticker;
};

const getBareTickerCandidate = (prompt) => {
  const text = String(prompt || '').trim();
  if (!text || text.length > 14) return null;
  if (!/^[a-zA-Z0-9./:-]+$/.test(text)) return null;
  const normalized = text.replace(/[.:/-]/g, '').toUpperCase();
  if (normalized.length < 2 || normalized.length > 8) return null;
  return text.toUpperCase();
};

const buildMarketProbeCandidates = (prompt, extractedCandidates = []) => {
  const candidates = new Map();
  const addCandidate = (value, strictCategoryOverride = null) => {
    const normalized = normalizeLandingAsset(value);
    if (!normalized?.ticker) return;
    const preset = typeof value === 'string' ? getPresetAssetMatch(value) : null;
    const strictCategory = strictCategoryOverride ?? Boolean(preset?.ticker);
    const key = `${normalized.category}:${normalized.ticker}`;
    if (!candidates.has(key)) {
      candidates.set(key, {
        ...normalized,
        strictCategory,
      });
    }
  };

  extractedCandidates.forEach((candidate) => addCandidate(candidate));
  const bareTicker = getBareTickerCandidate(prompt);
  if (bareTicker) addCandidate(bareTicker);

  return Array.from(candidates.values()).slice(0, 8);
};

const getProbeCategoryOrder = (asset) => {
  const category = String(asset?.category || '').toLowerCase();
  if (asset?.strictCategory && category) return [category];
  const ordered = category ? [category] : [];
  MARKET_PROBE_CATEGORIES.forEach((candidate) => {
    if (!ordered.includes(candidate) && isProbeCategoryPlausible(asset, candidate)) ordered.push(candidate);
  });
  return ordered;
};

const marketResultLooksValid = (market) => {
  if (!market?.success) return false;
  const price = Number(market.current_price);
  return Number.isFinite(price) && price > 0;
};

const normalizeMarketIdentity = (value) => String(value || '').replace(/[^a-z0-9]/gi, '').toUpperCase();

const getAssetProbeText = (asset) => `${asset?.ticker || ''} ${asset?.name || ''}`.toLowerCase();

const isForexProbeShape = (asset) => {
  const tickerKey = normalizeMarketIdentity(asset?.ticker);
  if (tickerKey.length !== 6) return false;
  return FOREX_CURRENCIES.has(tickerKey.slice(0, 3)) && FOREX_CURRENCIES.has(tickerKey.slice(3));
};

const isProbeCategoryPlausible = (asset, category) => {
  const normalizedCategory = String(category || '').toLowerCase();
  if (!normalizedCategory) return false;
  if (normalizedCategory === String(asset?.category || '').toLowerCase()) return true;

  const probeText = getAssetProbeText(asset);
  if (normalizedCategory === 'forex') return isForexProbeShape(asset);
  if (normalizedCategory === 'futures') {
    return FUTURES_PROBE_SYMBOLS.has(normalizeMarketIdentity(asset?.ticker)) || /\b(gold|silver|oil|crude|wti|natural\s*gas|natgas|futures|commodity)\b/i.test(probeText);
  }
  if (normalizedCategory === 'crypto') {
    return CRYPTO_PROBE_SYMBOLS.has(normalizeMarketIdentity(asset?.ticker)) || /\b(crypto|bitcoin|ethereum|solana|dogecoin|coin|token)\b/i.test(probeText);
  }
  return normalizedCategory === 'stock';
};

const compactMarketNumber = (value) => {
  const amount = Number(value);
  if (!Number.isFinite(amount)) return '';
  return amount.toPrecision(10);
};

const getEquivalentMarketKey = (match) => {
  const market = match?.snapshot?.market || {};
  return [
    normalizeMarketIdentity(market.ticker || match?.asset?.ticker),
    compactMarketNumber(market.currentPrice),
    compactMarketNumber(market.change24hPercent),
    compactMarketNumber(market.high24h),
    compactMarketNumber(market.low24h),
    compactMarketNumber(market.volume24h),
  ].join('|');
};

const scoreMarketMatch = (match) => {
  const category = String(match?.asset?.category || '').toLowerCase();
  let score = MARKET_CATEGORY_PRIORITY[category] || 0;
  if (match?.sourceCategory && match.sourceCategory === category) score += 8;
  if (match?.strictCategory) score += 16;
  return score;
};

const uniqueMeaningfulMarketMatches = (matches) => {
  const deduped = new Map();
  matches.forEach((match) => {
    const key = getEquivalentMarketKey(match);
    const current = deduped.get(key);
    if (!current || scoreMarketMatch(match) > scoreMarketMatch(current)) {
      deduped.set(key, match);
    }
  });
  return Array.from(deduped.values()).map(({ sourceCategory, strictCategory, ...match }) => match);
};

const shapeMarketSnapshot = (market) => ({
  ticker: market.ticker,
  market: market.market,
  provider: market.provider,
  currentPrice: market.current_price,
  change24hPercent: market.change_24h_percent,
  high24h: market.high_24h,
  low24h: market.low_24h,
  volume24h: market.volume_24h,
  rsi: market.indicators?.rsi,
});

const isAssetOnlyPrompt = (prompt, asset) => {
  if (!asset?.ticker) return false;
  const rawPrompt = String(prompt || '').trim();
  if (!rawPrompt) return false;
  const normalizedPrompt = normalizeAssetOnlyText(rawPrompt);
  if (!normalizedPrompt) return false;
  if (/\b(news|social|government|macro|policy|sentiment|risk|buy|sell|why|what|show|tell|look|compare|vs|today|week)\b/i.test(rawPrompt)) {
    return false;
  }
  const exactMatches = new Set([
    asset.ticker,
    asset.name,
    ...extractPromptCandidates(rawPrompt),
  ].map(normalizeAssetOnlyText).filter(Boolean));
  return exactMatches.has(normalizedPrompt);
};

export const buildAssetSnapshot = async (asset) => {
  if (!asset?.ticker || !asset?.category) return null;

  const marketPromise = apiService.getMarketSummaryWithIndicators(
    normalizeSnapshotTicker(asset),
    asset.category,
    12,
  );
  const newsPromise = messageIntelligenceService.getNewsPage({
    asset: asset.ticker,
    asset_type: asset.category,
    display_name: asset.name,
    limit: 4,
    auto_refresh: false,
  });

  const [marketResult, newsResult] = await Promise.allSettled([marketPromise, newsPromise]);

  const snapshot = {
    market: null,
    news: null,
  };

  if (marketResult.status === 'fulfilled' && marketResult.value?.success) {
    snapshot.market = shapeMarketSnapshot(marketResult.value);
  }

  if (newsResult.status === 'fulfilled' && newsResult.value?.success) {
    const news = newsResult.value;
    const coverage = news.coverage || {};
    const assetSentiment = news.summary?.asset_sentiment || {};
    const items = Array.isArray(news.items)
      ? news.items
      : Array.isArray(news.feed_preview)
        ? news.feed_preview
        : Array.isArray(news.rows)
          ? news.rows
          : [];
    const visibleItems = items.filter((item) => item?.display_status !== 'suppressed');
    const headline = visibleItems[0] || items[0] || null;
    const outlook = normalizeNewsOutlook(assetSentiment.impact_label, assetSentiment.sentiment_label);
    snapshot.news = {
      count: assetSentiment.matched_articles ?? coverage.matched_article_count ?? news.count ?? visibleItems.length,
      coverage: coverage.coverage_status || news.coverage_status || 'cached',
      outlook,
      outlookLabel: getNewsOutlookLabel(outlook),
      bullishCount: assetSentiment.bullish_article_count ?? null,
      bearishCount: assetSentiment.bearish_article_count ?? null,
      headline: headline
        ? {
            title: headline.title,
            source: headline.source,
            publishedAt: headline.published_at,
          }
        : null,
      sourceMix: Array.isArray(coverage.source_breakdown)
        ? coverage.source_breakdown.slice(0, 3).map((entry) => ({
            source: entry.source,
            count: entry.visible_article_count ?? entry.article_count ?? 0,
          }))
        : [],
    };
  }

  return snapshot.market || snapshot.news ? snapshot : null;
};

const probeAssetFromMarketTape = async (prompt, extractedCandidates) => {
  const candidates = buildMarketProbeCandidates(prompt, extractedCandidates);
  if (!candidates.length) return null;

  for (const candidate of candidates) {
    const categories = getProbeCategoryOrder(candidate);
    for (const category of categories) {
      const probeAsset = {
        ...candidate,
        category,
      };
      try {
        const market = await apiService.getMarketSummaryWithIndicators(
          normalizeSnapshotTicker(probeAsset),
          category,
          12,
        );
        if (marketResultLooksValid(market)) {
          const asset = normalizeLandingAsset({
            ...probeAsset,
            ticker: market.ticker || probeAsset.ticker,
            name: candidate.name || market.ticker || probeAsset.ticker,
            category,
          });
          return {
            asset,
            snapshot: {
              market: shapeMarketSnapshot(market),
              news: null,
            },
          };
        }
      } catch (_) {
        // Try the next plausible market/category pair.
      }
    }
  }

  return null;
};

export const probeMarketAssetMatches = async (prompt, extractedCandidates) => {
  const candidates = buildMarketProbeCandidates(prompt, extractedCandidates);
  if (!candidates.length) return [];

  const matches = [];
  const seen = new Set();
  for (const candidate of candidates) {
    const categories = getProbeCategoryOrder(candidate);
    for (const category of categories) {
      const probeAsset = {
        ...candidate,
        category,
      };
      try {
        const market = await apiService.getMarketSummaryWithIndicators(
          normalizeSnapshotTicker(probeAsset),
          category,
          12,
        );
        if (!marketResultLooksValid(market)) continue;
        const asset = normalizeLandingAsset({
          ...probeAsset,
          ticker: market.ticker || probeAsset.ticker,
          name: category === candidate.category ? candidate.name : (market.ticker || probeAsset.ticker),
          category,
        });
        const key = `${asset.category}:${asset.ticker}`;
        if (seen.has(key)) continue;
        seen.add(key);
        matches.push({
          asset,
          sourceCategory: candidate.category,
          strictCategory: candidate.strictCategory,
          snapshot: {
            market: shapeMarketSnapshot(market),
            news: null,
          },
        });
      } catch (_) {
        // Try the next plausible market/category pair.
      }
    }
  }

  return uniqueMeaningfulMarketMatches(matches).slice(0, 6);
};

const SnapshotCard = ({ eyebrow, title, body, meta, chips, accentClass = 'from-cyan-400/20 to-blue-500/10', actions = [] }) => (
  <div className={`rounded-[24px] border border-white/10 bg-gradient-to-br ${accentClass} p-4`}>
    <div className="text-[11px] font-semibold uppercase tracking-[0.18em] text-white/45">{eyebrow}</div>
    <div className="mt-2 text-lg font-semibold text-white">{title}</div>
    <div className="mt-2 text-sm leading-6 text-white/70">{body}</div>
    {meta ? <div className="mt-3 text-xs font-medium text-white/50">{meta}</div> : null}
    {chips?.length ? (
      <div className="mt-4 flex flex-wrap gap-2">
        {chips.map((chip) => (
          <span
            key={`${chip.label}-${chip.value}`}
            className="rounded-full border border-white/10 bg-black/20 px-3 py-1 text-xs font-semibold text-white/72"
          >
            {chip.label}: {chip.value}
          </span>
        ))}
      </div>
    ) : null}
    {actions?.length ? (
      <div className="mt-4 flex flex-wrap gap-2">
        {actions.map((action) => (
          <button
            key={action.label}
            type="button"
            onClick={action.onClick}
            className="rounded-full border border-white/10 bg-white/[0.06] px-3 py-2 text-xs font-semibold uppercase tracking-[0.12em] text-white/80 transition hover:bg-white/[0.12]"
          >
            {action.label}
          </button>
        ))}
      </div>
    ) : null}
  </div>
);

const AssetSnapshotRail = ({ asset, snapshot, onNavigate }) => {
  if (!asset || !snapshot || (!snapshot.market && !snapshot.news)) return null;

  const marketCard = snapshot.market ? (
    <SnapshotCard
      eyebrow="Price Tape"
      title={`${asset.name} at ${formatPrice(snapshot.market.currentPrice)}`}
      body={`${formatSignedPercent(snapshot.market.change24hPercent)} over the last 24h. A quick tape read before you branch into charts or deeper message flow.`}
      meta={`Provider ${String(snapshot.market.provider || 'cache').toUpperCase()} | ${CATEGORY_BADGE[asset.category] || asset.category}`}
      accentClass={Number(snapshot.market.change24hPercent) >= 0 ? 'from-emerald-400/18 to-cyan-500/10' : 'from-rose-400/18 to-orange-500/10'}
      chips={[
        { label: '24h range', value: `${formatPrice(snapshot.market.low24h)} - ${formatPrice(snapshot.market.high24h)}` },
        { label: 'RSI', value: `${snapshot.market.rsi ?? '--'} / ${describeRSI(snapshot.market.rsi)}` },
        { label: 'Volume', value: formatCompactNumber(snapshot.market.volume24h) },
      ]}
      actions={[
        {
          label: 'Open analysis',
          onClick: () => onNavigate(buildAnalysisRoute(asset)),
        },
      ]}
    />
  ) : null;

  const newsCard = snapshot.news ? (
    <SnapshotCard
      eyebrow="News Outlook"
      title={`${snapshot.news.outlookLabel} setup`}
      body={`${asset.name} currently leans ${snapshot.news.outlookLabel.toLowerCase()} across the cached news set. ${formatRelatedNewsCount(snapshot.news.count)} are already organized from the saved coverage.`}
      meta={snapshot.news.headline?.publishedAt ? `${formatRelativeTime(snapshot.news.headline.publishedAt)} | coverage ${snapshot.news.coverage}` : `DB-first cache | coverage ${snapshot.news.coverage}`}
      accentClass={getNewsOutlookTone(snapshot.news.outlook)}
      chips={[
        { label: 'Outlook', value: snapshot.news.outlookLabel },
        { label: 'Related', value: formatRelatedNewsCount(snapshot.news.count) },
        ...(Number.isFinite(Number(snapshot.news.bullishCount)) ? [{ label: 'Bullish stories', value: snapshot.news.bullishCount }] : []),
        ...(Number.isFinite(Number(snapshot.news.bearishCount)) ? [{ label: 'Bearish stories', value: snapshot.news.bearishCount }] : []),
        ...(snapshot.news.sourceMix || []).map((entry) => ({
          label: entry.source,
          value: entry.count,
        })),
      ]}
      actions={[
        // Message Intelligence temporarily hidden from the UI (route/code kept)
        // {
        //   label: 'Open news',
        //   onClick: () => onNavigate(buildMessageIntelligencePath(asset, 'news')),
        // },
      ]}
    />
  ) : null;

  return (
    <div className="mt-5 grid gap-3 xl:grid-cols-2">
      {marketCard}
      {newsCard}
    </div>
  );
};

const MESSAGE_ACTION_ICON = {
  news: Newspaper,
  social: MessageSquare,
  government: Landmark,
};

const MESSAGE_ACTION_TONE = {
  news: 'from-blue-500/18 to-cyan-500/10',
  social: 'from-fuchsia-500/18 to-rose-500/10',
  government: 'from-amber-500/18 to-orange-500/10',
};

const pickRotatingPrompts = (items, seed, count = 4) => {
  const pool = Array.from(new Set((items || []).map((item) => String(item || '').trim()).filter(Boolean)));
  if (!pool.length) return [];
  const startIndex = Math.abs(Number(seed) || 0) % pool.length;
  const selected = [];
  for (let index = 0; index < pool.length && selected.length < count; index += 1) {
    selected.push(pool[(startIndex + index) % pool.length]);
  }
  return selected;
};

const isBroadPrompt = (prompt) => /\b(dashboard|overview|cross-asset|broader|whole market|watch this week|what should i watch|market view)\b/i.test(String(prompt || ''));

const shouldCarryAssetContext = (prompt, asset) => {
  if (!asset?.ticker) return false;
  const text = String(prompt || '').trim();
  if (!text) return false;
  if (extractPromptCandidates(text).length) return false;
  if (isBroadPrompt(text)) return false;
  const words = text.split(/\s+/).filter(Boolean);
  const compact = text.replace(/[^a-z0-9]/gi, '');
  if (words.length === 1 && /^[a-z0-9]{7,}$/i.test(compact)) return false;
  if (/\b(it|this|that|those|same asset|same one|the move|the setup|the chart|the tape|the signal|the story|the stories|the news|the headlines|the social|the government|the message|message angle|social angle|government angle|news angle)\b/i.test(text)) {
    return true;
  }
  return words.length <= 4 && /\b(why|more|news|social|government|policy|chart|price|risk|risky|portfolio|calendar|event|dashboard|market|stress|shake|compare)\b/i.test(text);
};

export const buildNextActions = ({ asset, insights }) => {
  if (insights?.primary?.key === 'portfolio') {
    return [
      { key: 'portfolio', label: 'Open portfolio workstation', path: '/portfolio-neo', emphasis: 'primary' },
      { key: 'market-shake', label: 'Open market stress view', path: '/analysis/market-shake', emphasis: 'secondary' },
      { key: 'dashboard', label: 'Open dashboard', path: '/dashboard', emphasis: 'secondary' },
    ];
  }

  if (insights?.primary?.key === 'market-shake') {
    return [
      { key: 'market-shake', label: 'Open market stress view', path: '/analysis/market-shake', emphasis: 'primary' },
      { key: 'portfolio', label: 'Check portfolio impact', path: '/portfolio-neo', emphasis: 'secondary' },
      { key: 'dashboard', label: 'Open dashboard', path: '/dashboard', emphasis: 'secondary' },
    ];
  }

  if (!asset?.ticker) {
    return [
      { key: 'dashboard', label: 'Open dashboard', path: '/dashboard', emphasis: 'primary' },
      { key: 'portfolio', label: 'Open portfolio workstation', path: '/portfolio-neo', emphasis: 'secondary' },
      { key: 'market-shake', label: 'Open market stress view', path: '/analysis/market-shake', emphasis: 'secondary' },
    ];
  }

  const detailAction = {
    key: 'detail',
    label: 'Open asset detail',
    path: buildAnalysisRoute(asset),
    emphasis: insights?.primary?.key === 'dashboard' ? 'secondary' : 'primary',
  };
  const dashboardAction = {
    key: 'dashboard',
    label: 'Open dashboard',
    path: '/dashboard',
    emphasis: insights?.primary?.key === 'dashboard' ? 'primary' : 'secondary',
  };
  const portfolioAction = {
    key: 'portfolio',
    label: 'Check portfolio impact',
    path: '/portfolio-neo',
    emphasis: insights?.primary?.key === 'portfolio' ? 'primary' : 'secondary',
  };
  const marketAction = {
    key: 'market-shake',
    label: 'Open market stress view',
    path: '/analysis/market-shake',
    emphasis: insights?.primary?.key === 'market-shake' ? 'primary' : 'secondary',
  };

  if (insights?.primary?.key === 'dashboard') return [dashboardAction, detailAction, marketAction, portfolioAction];
  if (insights?.primary?.key === 'portfolio') return [portfolioAction, detailAction, marketAction, dashboardAction];
  if (insights?.primary?.key === 'market-shake') return [marketAction, detailAction, portfolioAction, dashboardAction];
  return [detailAction, dashboardAction, portfolioAction, marketAction];
};

export const buildSmartFollowUps = ({ prompt, asset, insights, historyLength = 0 }) => {
  const assetName = asset?.name || asset?.ticker;
  const primaryKey = insights?.primary?.key || 'dashboard';
  const seed = `${prompt || ''}${assetName || ''}${primaryKey}`.length + historyLength;

  if (!assetName) {
    return pickRotatingPrompts([
      'Open my portfolio risk workstation',
      'Map this to Bitcoin',
      'Give me the broader dashboard view',
      'What should I watch this week?',
      'Show me the message angle for Gold',
      'Which module would you open first for NVDA?',
      'Stress-test a 60/40 portfolio',
      'Show broad market stress right now',
      'What is the next calendar event to watch?',
      'Compare portfolio risk versus market stress',
      'Find an uncommon stock like IONQ',
      'Map SOL, PEPE, or SUI to the right desk',
      'Which route is best for a sudden volatility spike?',
      'Should I start from Market Hub or Portfolio Lab?',
    ], seed);
  }

  const shared = [
    `Give me the broader dashboard view for ${assetName}`,
    `What should I watch next for ${assetName}?`,
    `Compare price action with message flow for ${assetName}`,
    `Check portfolio risk with ${assetName} in mind`,
    `Open Market Shake for ${assetName}`,
    `Which upcoming events matter for ${assetName}?`,
    `What would change if volatility rises for ${assetName}?`,
    `Summarize the investor risk story for ${assetName}`,
  ];

  const promptPools = {
    'message-news': [
      `Show me the social angle for ${assetName}`,
      `What is the government angle for ${assetName}?`,
      `Which saved headlines matter most for ${assetName}?`,
      `Is this a one-off catalyst or a broader market signal for ${assetName}?`,
      `Open the price chart after the headline read for ${assetName}`,
    ],
    'message-social': [
      `Show me the news angle for ${assetName}`,
      `Is social chatter leading or lagging ${assetName}?`,
      `What is the government angle for ${assetName}?`,
      `Is crowd risk becoming portfolio risk for ${assetName}?`,
      `Compare social pressure with market stress for ${assetName}`,
    ],
    'message-government': [
      `Show me the news angle for ${assetName}`,
      `Which policy drivers matter most for ${assetName}?`,
      `How does social chatter compare for ${assetName}?`,
      `Which calendar events could change the policy read for ${assetName}?`,
      `Check portfolio exposure if the policy risk worsens`,
    ],
    'ticker-analysis': [
      `Show me the news angle for ${assetName}`,
      `Should I also check the dashboard for ${assetName}?`,
      `What changed in the last 24 hours for ${assetName}?`,
      `Is ${assetName} moving with the market or alone?`,
      `Stress test this move against my portfolio`,
    ],
    calendar: [
      `Which upcoming events matter most for ${assetName}?`,
      `Show me the message angle for ${assetName}`,
      `Give me the broader dashboard view for ${assetName}`,
      `What should I check before the event for ${assetName}?`,
      `Open Market Shake around the event window`,
    ],
    dashboard: [
      `Show me the news angle for ${assetName}`,
      `Show me the social angle for ${assetName}`,
      `What is the government angle for ${assetName}?`,
      `Should I move from overview to portfolio risk for ${assetName}?`,
      `Open the asset detail view for ${assetName}`,
    ],
    portfolio: [
      `Open portfolio risk for my allocation`,
      `Stress test my portfolio around ${assetName}`,
      `Should I rebalance if ${assetName} moves?`,
      `Which holdings would be most exposed to ${assetName}?`,
      `Show market stress before portfolio action`,
      `Explain the risk story before I rebalance`,
    ],
    'market-shake': [
      `Show me the message angle for ${assetName}`,
      `Is ${assetName} part of a broader market stress move?`,
      `Give me the broader dashboard view for ${assetName}`,
      `How would this stress my portfolio?`,
      `Which market regime is most relevant to ${assetName}?`,
      `Open portfolio impact after Market Shake`,
    ],
  };

  return pickRotatingPrompts([
    ...(promptPools[primaryKey] || promptPools.dashboard),
    ...shared,
  ], seed);
};

const MessageStreamPanel = ({ asset, actions, onNavigate }) => {
  if (!asset?.ticker || !actions?.length) return null;

  return (
    <div className="mt-5 rounded-[26px] border border-cyan-400/18 bg-gradient-to-br from-[#091325] via-[#0e1d37] to-[#0a121f] p-5 shadow-[0_24px_70px_rgba(2,8,18,0.45)]">
      <div className="flex items-start gap-3">
        <div className="mt-0.5 flex h-10 w-10 items-center justify-center rounded-2xl bg-cyan-400/10 text-cyan-200">
          <Sparkles className="h-5 w-5" />
        </div>
        <div className="min-w-0">
          <div className="text-[11px] font-semibold uppercase tracking-[0.18em] text-cyan-200/75">Message Intelligence</div>
          <div className="mt-1 text-lg font-semibold text-white">Pick the message stream that fits this question</div>
          <div className="mt-2 text-sm leading-6 text-white/68">
            For <span className="font-semibold text-white">{asset.name}</span>, you can jump straight into saved headlines, social chatter, or the government track.
          </div>
        </div>
      </div>

      <div className="mt-5 grid gap-3 md:grid-cols-3">
        {actions.map((action) => {
          const Icon = MESSAGE_ACTION_ICON[action.key] || Sparkles;
          return (
            <button
              key={action.key}
              type="button"
              onClick={() => onNavigate(action.path)}
              className={`rounded-[22px] border border-white/10 bg-gradient-to-br ${MESSAGE_ACTION_TONE[action.key] || 'from-white/8 to-white/[0.04]'} p-4 text-left transition hover:border-cyan-300/40 hover:bg-white/[0.08]`}
            >
              <div className="flex items-center gap-2 text-white">
                <Icon className="h-4 w-4 text-cyan-100" />
                <span className="text-sm font-semibold">{action.label}</span>
              </div>
              <div className="mt-2 text-xs leading-5 text-white/68">{action.description}</div>
              <div className="mt-4 inline-flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.14em] text-cyan-100/82">
                Open stream
                <ArrowRight className="h-3.5 w-3.5" />
              </div>
            </button>
          );
        })}
      </div>
    </div>
  );
};

export const AssistantBubble = ({ message, onNavigate, onPrompt, onAssetChoice }) => {
  return (
    <div className="flex justify-start">
      <div className="w-full max-w-[880px] rounded-[28px] border border-white/10 bg-[linear-gradient(135deg,rgba(18,34,61,0.96),rgba(8,14,25,0.92))] p-5 shadow-[0_26px_80px_rgba(2,6,18,0.65)]">
        <div className="flex items-start gap-3">
          <div className="mt-0.5 flex h-10 w-10 items-center justify-center rounded-2xl bg-cyan-400/10 text-cyan-200">
            <BrainCircuit className="h-5 w-5" />
          </div>
          <div className="min-w-0 flex-1">
            <div className="text-xs font-semibold uppercase tracking-[0.18em] text-cyan-200/75">Route Read</div>
            <div className="mt-1 whitespace-pre-wrap text-[15px] leading-7 text-white/88">{message.text}</div>

            {message.insightBadges?.length ? (
              <div className="mt-4 flex flex-wrap gap-2">
                {message.insightBadges.map((badge) => (
                  <span
                    key={badge}
                    className="rounded-full border border-white/10 bg-white/[0.05] px-3 py-1 text-xs font-semibold text-white/70"
                  >
                    {badge}
                  </span>
                ))}
              </div>
            ) : null}
          </div>
        </div>

        {message.asset ? (
          <div className="mt-5 rounded-2xl border border-white/10 bg-white/[0.04] px-4 py-3 text-sm text-white/75">
            <span className="font-semibold text-white">{message.asset.name}</span>
            <span className="mx-2 text-white/25">/</span>
            <span className="font-mono text-white/70">{message.asset.ticker}</span>
            <span className="mx-2 text-white/25">/</span>
            <span>{CATEGORY_BADGE[message.asset.category] || message.asset.category}</span>
          </div>
        ) : null}

        {message.assetChoices?.length ? (
          <div className="mt-5 rounded-2xl border border-cyan-300/18 bg-cyan-400/[0.06] p-4">
            <div className="text-[11px] font-semibold uppercase tracking-[0.18em] text-cyan-200/70">Choose the market</div>
            <div className="mt-2 text-sm leading-6 text-white/70">
              I found more than one live market match. Pick the one you mean and I will load the normal price, company/context, and news read.
            </div>
            <div className="mt-4 grid gap-2 sm:grid-cols-2">
              {message.assetChoices.map((choice) => (
                <button
                  key={`${choice.asset.category}-${choice.asset.ticker}`}
                  type="button"
                  onClick={() => onAssetChoice(choice, message.originalPrompt)}
                  className="rounded-2xl border border-white/10 bg-white/[0.05] px-4 py-3 text-left transition hover:border-cyan-300/35 hover:bg-white/[0.09]"
                >
                  <div className="text-sm font-semibold text-white">{choice.asset.name}</div>
                  <div className="mt-1 flex items-center gap-2 text-xs text-white/58">
                    <span className="font-mono">{choice.asset.ticker}</span>
                    <span>/</span>
                    <span>{CATEGORY_BADGE[choice.asset.category] || choice.asset.category}</span>
                  </div>
                </button>
              ))}
            </div>
          </div>
        ) : null}

        {message.assetSnapshot ? (
          <AssetSnapshotRail
            asset={message.asset}
            snapshot={message.assetSnapshot}
            onNavigate={onNavigate}
          />
        ) : null}

        {message.nextActions?.length ? (
          <div className="mt-5 rounded-2xl border border-white/10 bg-white/[0.04] p-4">
            <div className="text-[11px] font-semibold uppercase tracking-[0.18em] text-cyan-200/70">Next move</div>
            <div className="mt-3 flex flex-wrap gap-2">
              {message.nextActions.map((action) => (
                <button
                  key={action.key}
                  type="button"
                  onClick={() => onNavigate(action.path)}
                  className={action.emphasis === 'primary'
                    ? 'rounded-full border border-cyan-300/20 bg-cyan-400/10 px-4 py-2 text-sm font-semibold text-cyan-100 transition hover:border-cyan-300/45 hover:bg-cyan-400/16'
                    : 'rounded-full border border-white/10 bg-white/[0.05] px-4 py-2 text-sm font-semibold text-white/82 transition hover:border-cyan-300/30 hover:bg-white/[0.1]'}
                >
                  {action.label}
                </button>
              ))}
            </div>
          </div>
        ) : null}

        <MessageStreamPanel asset={message.asset} actions={message.messageActions} onNavigate={onNavigate} />

        {message.quickPrompts?.length ? (
          <div className="mt-5 rounded-2xl border border-white/10 bg-white/[0.03] p-4">
            <div className="text-[11px] font-semibold uppercase tracking-[0.18em] text-white/45">Continue</div>
            <div className="mt-3 flex flex-wrap gap-2">
              {message.quickPrompts.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => onPrompt(prompt)}
                  className="rounded-full border border-white/10 bg-white/[0.04] px-4 py-2 text-sm font-medium text-white/75 transition hover:bg-white/[0.08] hover:text-white"
                >
                  {prompt}
                </button>
              ))}
            </div>
          </div>
        ) : null}

      </div>
    </div>
  );
};

export const UserBubble = ({ text }) => (
  <div className="flex justify-end">
    <div className="max-w-[680px] rounded-[24px] border border-white/10 bg-white/[0.08] px-5 py-4 text-[15px] leading-7 text-white shadow-[0_18px_45px_rgba(2,6,18,0.45)]">
      {text}
    </div>
  </div>
);

export const buildSmartCopilotChoiceMessage = (prompt, choices) => ({
  role: 'assistant',
  text: 'I found more than one live market match for that input.',
  originalPrompt: prompt,
  assetChoices: choices,
  insightBadges: ['Ambiguous market symbol', 'Choose before analysis'],
  nextActions: [],
  messageActions: [],
  quickPrompts: [],
});

export const buildSmartCopilotAssistantMessage = ({
  prompt,
  asset,
  assetSnapshot = null,
  usedContextAsset = false,
  conversationContext = {},
}) => {
  const insights = inferPromptInsights(prompt, {
    ...conversationContext,
    activeAsset: asset || conversationContext.activeAsset,
  });
  const insightBadges = [];
  if (asset?.name) insightBadges.push(`Asset: ${asset.name}`);
  if (insights.primary?.title) insightBadges.push(`Primary route: ${insights.primary.title}`);
  if (insights.wantsMessageIntelligence) insightBadges.push('Catalyst-driven question');
  if (usedContextAsset && asset?.name) insightBadges.push(`Context memory: kept ${asset.name}`);
  if (!asset?.ticker) insightBadges.push('Need asset specificity for sharper routing');

  let text = '';
  if (asset?.ticker) {
    text = usedContextAsset
      ? `I kept ${asset.name} in context from your last turn so you did not need to repeat the asset. `
      : '';
    text += assetSnapshot
      ? `Here is the fast read on ${asset.name}. I checked the market tape first${assetSnapshot.news ? ' and paired it with cached news context' : ''}, then ranked the best workspaces around that signal. `
      : `I read this as a request about ${asset.name}. Based on your wording and the recent conversation, I would start with ${insights.primary.title}. `;
    if (insights.primary?.key?.startsWith('message-')) {
      text += 'That gets you out of generic chat mode and into a saved signal workspace where you can inspect the real message streams behind the move.';
    } else if (insights.primary?.key === 'portfolio') {
      text += 'That opens the allocation desk first: structure, drawdown, stress scenarios and optimization are more useful here than a one-off market comment.';
    } else if (insights.primary?.key === 'dashboard') {
      text += 'The dashboard gives you the broad market frame first, while the asset detail page is still one click away if you want to zoom in immediately.';
    } else {
      text += 'That route is a better first stop than a generic answer because it matches the kind of evidence your question is asking for, and the dashboard is still worth a quick cross-check afterward.';
    }
  } else {
    text = insights.primary?.key === 'portfolio'
      ? 'This reads like a portfolio workflow. I would open the Portfolio Workstation first so you can inspect allocation, drawdown, stress and optimizer output in one place.'
      : 'I can route this now. Add an asset if you want a sharper market read; otherwise the workspace ranking below is enough to move.';
  }

  const messageActions = shouldShowMessageActions(prompt, insights, asset)
    ? buildMessageIntelligenceActions(asset)
    : [];
  const quickPrompts = buildSmartFollowUps({
    prompt,
    asset,
    insights,
    historyLength: conversationContext.turnCount || 0,
  });

  return {
    role: 'assistant',
    text,
    asset,
    assetSnapshot,
    insightBadges,
    nextActions: buildNextActions({ asset, insights }),
    messageActions,
    quickPrompts,
    insightsMeta: insights,
  };
};

export const buildSmartCopilotTurn = async (prompt, conversationContext = {}) => {
  const candidates = extractPromptCandidates(prompt);
  const marketMatches = await probeMarketAssetMatches(prompt, candidates);
  if (marketMatches.length > 1) {
    return {
      kind: 'choices',
      message: buildSmartCopilotChoiceMessage(prompt, marketMatches),
    };
  }

  let asset = null;
  let assetSnapshot = null;
  let resolvedFromMarketProbe = false;
  let usedContextAsset = false;

  if (marketMatches.length === 1) {
    asset = marketMatches[0].asset;
    assetSnapshot = marketMatches[0].snapshot;
    resolvedFromMarketProbe = true;
  } else {
    asset = await resolveLandingAssetQuery(prompt, messageIntelligenceService.searchAssets, {
      candidates,
      allowLooseFallback: false,
    });
    if (!asset?.ticker && shouldCarryAssetContext(prompt, conversationContext.activeAsset)) {
      asset = conversationContext.activeAsset;
      usedContextAsset = true;
    }
  }

  const shouldLoadAssetSnapshot = asset && (
    isAssetOnlyPrompt(prompt, asset) || resolvedFromMarketProbe
  );
  const fullSnapshot = shouldLoadAssetSnapshot
    ? ((await buildAssetSnapshot(asset)) || assetSnapshot)
    : null;
  const assistantMessage = buildSmartCopilotAssistantMessage({
    prompt,
    asset,
    assetSnapshot: fullSnapshot,
    usedContextAsset,
    conversationContext,
  });

  return {
    kind: 'assistant',
    analysis: {
      prompt,
      asset,
      assetSnapshot: fullSnapshot,
      usedContextAsset,
    },
    assistantMessage,
  };
};

export const buildSmartCopilotChoiceTurn = async (choice, originalPrompt, conversationContext = {}) => {
  if (!choice?.asset?.ticker) return null;
  const assetSnapshot = (await buildAssetSnapshot(choice.asset)) || choice.snapshot || null;
  const prompt = originalPrompt || choice.asset.ticker;
  const assistantMessage = buildSmartCopilotAssistantMessage({
    prompt,
    asset: choice.asset,
    assetSnapshot,
    usedContextAsset: false,
    conversationContext,
  });
  return {
    kind: 'assistant',
    analysis: {
      prompt,
      asset: choice.asset,
      assetSnapshot,
      usedContextAsset: false,
    },
    assistantMessage,
  };
};

export default function LandingChatSmart() {
  const navigate = useNavigate();
  const location = useLocation();
  const scrollRef = useRef(null);
  const initialPromptSentRef = useRef(false);
  const initialChatStateRef = useRef(undefined);
  if (initialChatStateRef.current === undefined) {
    initialChatStateRef.current = getStoredChatState();
  }
  const initialChatState = initialChatStateRef.current || {};
  const [input, setInput] = useState('');
  const [messages, setMessages] = useState(() => (
    Array.isArray(initialChatState.messages) ? initialChatState.messages : []
  ));
  const [thinking, setThinking] = useState(false);
  const [thinkingStage, setThinkingStage] = useState(0);
  const [error, setError] = useState('');
  const [lastAnalysis, setLastAnalysis] = useState(() => initialChatState.lastAnalysis || null);
  const [analysisHistory, setAnalysisHistory] = useState(() => (
    Array.isArray(initialChatState.analysisHistory) ? initialChatState.analysisHistory : []
  ));

  const canSend = input.trim().length > 0 && !thinking;
  const conversationContext = useMemo(() => ({
    recentPrompts: analysisHistory.slice(-4).map((entry) => entry.prompt),
    activeAsset: lastAnalysis?.asset || null,
    lastPrimaryKey: analysisHistory[analysisHistory.length - 1]?.primaryKey || '',
    wantsMessageIntelligence: analysisHistory.slice(-2).some((entry) => entry.wantsMessageIntelligence),
    turnCount: analysisHistory.length,
  }), [analysisHistory, lastAnalysis]);
  const activeCards = useMemo(
    () => (lastAnalysis
      ? buildSmartWorkspaceCards(lastAnalysis.prompt, lastAnalysis.asset, conversationContext)
      : buildSmartWorkspaceCards('market overview', null, conversationContext)),
    [conversationContext, lastAnalysis],
  );

  useEffect(() => {
    if (!thinking) return undefined;
    const timer = globalThis.setInterval(() => {
      setThinkingStage((current) => (current + 1) % CHAT_STATUS.length);
    }, 650);
    return () => globalThis.clearInterval(timer);
  }, [thinking]);

  useEffect(() => {
    persistChatState({ messages, lastAnalysis, analysisHistory });
  }, [analysisHistory, lastAnalysis, messages]);

  useEffect(() => {
    const container = scrollRef.current;
    if (!container) return undefined;

    const frame = globalThis.requestAnimationFrame(() => {
      const latestMessage = messages[messages.length - 1];
      if (!thinking && latestMessage?.role === 'assistant') {
        const assistantNodes = container.querySelectorAll('[data-chat-role="assistant"]');
        const latestAssistant = assistantNodes[assistantNodes.length - 1];
        if (latestAssistant) {
          container.scrollTo({
            top: Math.max(0, latestAssistant.offsetTop - 18),
            behavior: 'smooth',
          });
          return;
        }
      }
      container.scrollTo({
        top: container.scrollHeight,
        behavior: 'smooth',
      });
    });

    return () => globalThis.cancelAnimationFrame(frame);
  }, [messages, thinking]);

  const resolveAssetFromPrompt = async (prompt) => {
    const candidates = extractPromptCandidates(prompt);
    const marketMatches = await probeMarketAssetMatches(prompt, candidates);
    if (marketMatches.length > 1) {
      return {
        asset: null,
        assetChoices: marketMatches,
        usedContextAsset: false,
        resolvedFromMarketProbe: true,
      };
    }
    if (marketMatches.length === 1) {
      const marketProbe = marketMatches[0];
      return {
        asset: marketProbe.asset,
        usedContextAsset: false,
        resolvedFromMarketProbe: true,
        assetSnapshot: marketProbe.snapshot,
      };
    }

    const asset = await resolveLandingAssetQuery(prompt, messageIntelligenceService.searchAssets, {
      candidates,
      allowLooseFallback: false,
    });
    if (asset?.ticker) {
      return { asset, usedContextAsset: false, resolvedFromMarketProbe: false };
    }
    if (shouldCarryAssetContext(prompt, lastAnalysis?.asset)) {
      return { asset: lastAnalysis.asset, usedContextAsset: true, resolvedFromMarketProbe: false };
    }
    return { asset: null, usedContextAsset: false, resolvedFromMarketProbe: false };
  };

  const buildAssetChoiceMessage = (prompt, choices) => ({
    role: 'assistant',
    text: 'I found more than one live market match for that input.',
    originalPrompt: prompt,
    assetChoices: choices,
    insightBadges: ['Ambiguous market symbol', 'Choose before analysis'],
    nextActions: [],
    messageActions: [],
    quickPrompts: [],
  });

  const buildAssistantMessage = ({ prompt, asset, assetSnapshot = null, usedContextAsset = false }) => {
    const insights = inferPromptInsights(prompt, {
      ...conversationContext,
      activeAsset: asset || conversationContext.activeAsset,
    });
    const insightBadges = [];
    if (asset?.name) insightBadges.push(`Asset: ${asset.name}`);
    if (insights.primary?.title) insightBadges.push(`Primary route: ${insights.primary.title}`);
    if (insights.wantsMessageIntelligence) insightBadges.push('Catalyst-driven question');
    if (usedContextAsset && asset?.name) insightBadges.push(`Context memory: kept ${asset.name}`);
    if (!asset?.ticker) insightBadges.push('Need asset specificity for sharper routing');

    let text = '';
    if (asset?.ticker) {
      text = usedContextAsset
        ? `I kept ${asset.name} in context from your last turn so you did not need to repeat the asset. `
        : '';
      text += assetSnapshot
        ? `Here is the fast read on ${asset.name}. I checked the market tape first${assetSnapshot.news ? ' and paired it with cached news context' : ''}, then ranked the best workspaces around that signal. `
        : `I read this as a request about ${asset.name}. Based on your wording and the recent conversation, I would start with ${insights.primary.title}. `;
      if (insights.primary?.key?.startsWith('message-')) {
        text += 'That gets you out of generic chat mode and into a saved signal workspace where you can inspect the real message streams behind the move.';
      } else if (insights.primary?.key === 'portfolio') {
        text += 'That opens the allocation desk first: structure, drawdown, stress scenarios and optimization are more useful here than a one-off market comment.';
      } else if (insights.primary?.key === 'dashboard') {
        text += 'The dashboard gives you the broad market frame first, while the asset detail page is still one click away if you want to zoom in immediately.';
      } else {
        text += 'That route is a better first stop than a generic answer because it matches the kind of evidence your question is asking for, and the dashboard is still worth a quick cross-check afterward.';
      }
    } else {
      text = insights.primary?.key === 'portfolio'
        ? 'This reads like a portfolio workflow. I would open the Portfolio Workstation first so you can inspect allocation, drawdown, stress and optimizer output in one place.'
        : 'I can route this now. Add an asset if you want a sharper market read; otherwise the workspace ranking below is enough to move.';
    }

    const messageActions = shouldShowMessageActions(prompt, insights, asset)
      ? buildMessageIntelligenceActions(asset)
      : [];
    const quickPrompts = buildSmartFollowUps({
      prompt,
      asset,
      insights,
      historyLength: conversationContext.turnCount,
    });

    return {
      role: 'assistant',
      text,
      asset,
      assetSnapshot,
      insightBadges,
      nextActions: buildNextActions({ asset, insights }),
      messageActions,
      quickPrompts,
      insightsMeta: insights,
    };
  };

  const sendMessage = async (rawPrompt) => {
    const prompt = String(rawPrompt || '').trim();
    if (!prompt) return;

    setMessages((current) => [...current, { role: 'user', text: prompt }]);
    setInput('');
    setError('');
    setThinking(true);
    setThinkingStage(0);

    try {
      const {
        asset,
        assetChoices = [],
        usedContextAsset,
        resolvedFromMarketProbe = false,
        assetSnapshot: probedSnapshot = null,
      } = await resolveAssetFromPrompt(prompt);
      if (assetChoices.length > 1) {
        const choiceMessage = buildAssetChoiceMessage(prompt, assetChoices);
        await new Promise((resolve) => globalThis.setTimeout(resolve, 300));
        setMessages((current) => [...current, choiceMessage]);
        return;
      }
      const shouldLoadAssetSnapshot = asset && (
        isAssetOnlyPrompt(prompt, asset) || resolvedFromMarketProbe
      );
      const assetSnapshot = shouldLoadAssetSnapshot
        ? ((await buildAssetSnapshot(asset)) || probedSnapshot)
        : null;
      const analysis = { prompt, asset, assetSnapshot, usedContextAsset };
      const assistantMessage = buildAssistantMessage(analysis);
      setLastAnalysis({
        ...analysis,
        insights: assistantMessage.insightsMeta,
      });
      setAnalysisHistory((current) => [
        ...current.slice(-7),
        {
          prompt,
          asset,
          primaryKey: assistantMessage.insightsMeta?.primary?.key || '',
          wantsMessageIntelligence: assistantMessage.insightsMeta?.wantsMessageIntelligence || false,
        },
      ]);
      await new Promise((resolve) => globalThis.setTimeout(resolve, 480));
      setMessages((current) => [...current, assistantMessage]);
    } catch (messageError) {
      setError(messageError?.message || 'Unable to map that request right now.');
    } finally {
      setThinking(false);
    }
  };

  const handleSubmit = (event) => {
    event.preventDefault();
    if (canSend) sendMessage(input);
  };

  const handleAssetChoice = async (choice, originalPrompt) => {
    if (!choice?.asset?.ticker) return;
    setThinking(true);
    setThinkingStage(0);
    setError('');
    try {
      const assetSnapshot = (await buildAssetSnapshot(choice.asset)) || choice.snapshot || null;
      const analysis = {
        prompt: originalPrompt || choice.asset.ticker,
        asset: choice.asset,
        assetSnapshot,
        usedContextAsset: false,
      };
      const assistantMessage = buildAssistantMessage(analysis);
      setLastAnalysis({
        ...analysis,
        insights: assistantMessage.insightsMeta,
      });
      setAnalysisHistory((current) => [
        ...current.slice(-7),
        {
          prompt: analysis.prompt,
          asset: choice.asset,
          primaryKey: assistantMessage.insightsMeta?.primary?.key || '',
          wantsMessageIntelligence: assistantMessage.insightsMeta?.wantsMessageIntelligence || false,
        },
      ]);
      setMessages((current) => [
        ...current,
        {
          role: 'user',
          text: `Use ${choice.asset.name} (${choice.asset.ticker}, ${CATEGORY_BADGE[choice.asset.category] || choice.asset.category})`,
        },
        assistantMessage,
      ]);
    } catch (choiceError) {
      setError(choiceError?.message || 'Unable to load that market choice right now.');
    } finally {
      setThinking(false);
    }
  };

  const clearChat = () => {
    setMessages([]);
    setLastAnalysis(null);
    setAnalysisHistory([]);
    setError('');
    clearStoredChatState();
  };

  useEffect(() => {
    if (initialPromptSentRef.current || thinking) return;
    const statePrompt = location.state?.initialPrompt;
    const storedPrompt = typeof window !== 'undefined'
      ? window.sessionStorage.getItem('safecapitai:smart-pending-prompt')
      : '';
    const prompt = String(statePrompt || storedPrompt || '').trim();
    if (!prompt) return;
    initialPromptSentRef.current = true;
    if (typeof window !== 'undefined') {
      window.sessionStorage.removeItem('safecapitai:smart-pending-prompt');
    }
    sendMessage(prompt);
  }, [location.state, thinking]);

  return (
    <div className="relative min-h-[100dvh] overflow-hidden bg-[#05070b] pt-28 md:pt-32">
      <div className="absolute inset-0 bg-[radial-gradient(circle_at_16%_10%,rgba(20,184,166,0.18),transparent_28%),radial-gradient(circle_at_86%_18%,rgba(246,186,73,0.12),transparent_26%),linear-gradient(180deg,#080d13_0%,#05070b_58%,#020305_100%)]" />
      <div className="absolute inset-x-0 top-0 h-40 bg-[linear-gradient(180deg,rgba(255,255,255,0.06),transparent)]" />
      <div className="absolute inset-0 opacity-[0.06]" style={{ backgroundImage: 'linear-gradient(rgba(255,255,255,0.08) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.08) 1px, transparent 1px)', backgroundSize: '42px 42px' }} />

      <div className="relative z-10 mx-auto w-full max-w-[1560px] px-5 pb-8 lg:px-8">
        <div className="mb-4 flex items-center justify-between gap-3">
          <div>
            <div className="text-[11px] font-semibold uppercase tracking-[0.24em] text-teal-200/68">SafeCapitAI Smart Desk</div>
            <h1 className="mt-2 text-3xl font-semibold tracking-tight text-white md:text-5xl">
              Ask once. Land in the right module.
            </h1>
          </div>
          <LandingModeSwitch active="smart" />
        </div>

        <div className="grid items-stretch gap-5 xl:grid-cols-[0.9fr_1.1fr]">
          <section className="flex h-[78dvh] min-h-[700px] max-h-[940px] flex-col">
            <div className="flex min-h-0 flex-1 flex-col rounded-[30px] border border-white/10 bg-[linear-gradient(180deg,rgba(255,255,255,0.075),rgba(255,255,255,0.025))] p-5 shadow-[0_34px_100px_rgba(0,0,0,0.38)] backdrop-blur">
              <div className="flex items-center justify-between gap-3">
                <div>
                  <div className="text-xs font-semibold uppercase tracking-[0.2em] text-white/45">Module signal</div>
                  <div className="mt-1 text-2xl font-semibold text-white">Best workspace now</div>
                </div>
                {lastAnalysis?.asset ? (
                  <div className="rounded-full border border-cyan-300/20 bg-cyan-400/10 px-3 py-1 text-xs font-semibold text-cyan-100">
                    {lastAnalysis.asset.name}
                  </div>
                ) : null}
              </div>

              <div className="mt-5 grid min-h-0 flex-1 auto-rows-fr gap-3 overflow-y-auto pr-1 md:grid-cols-2">
                {activeCards.map((card, index) => (
                  <button
                    key={`${card.key}-${index}`}
                    type="button"
                    onClick={() => navigate(card.path)}
                    className={`flex h-full min-h-[164px] flex-col rounded-[24px] border border-white/10 bg-gradient-to-br ${card.tone || 'from-white/5 to-white/[0.03]'} p-4 text-left transition hover:border-cyan-300/35 hover:bg-white/[0.09]`}
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <div className="text-sm font-semibold text-white">{card.title}</div>
                        <div className="mt-2 text-sm leading-6 text-white/62">{card.description}</div>
                      </div>
                      <span className="sr-only">
                        Recommendation rank {index + 1}; internal confidence {card.confidence} percent.
                      </span>
                    </div>
                    <div className="mt-auto pt-4 inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.14em] text-cyan-100/80">
                      Open
                      <ArrowRight className="h-3.5 w-3.5" />
                    </div>
                  </button>
                ))}
              </div>
            </div>
          </section>

          <section className="flex h-[78dvh] min-h-[700px] max-h-[940px] flex-col overflow-hidden rounded-[34px] border border-white/10 bg-[linear-gradient(180deg,rgba(6,10,18,0.96),rgba(8,14,24,0.84))] shadow-[0_40px_120px_rgba(0,0,0,0.45)] backdrop-blur">
            <div className="border-b border-white/10 px-6 py-5">
              <div className="flex items-center justify-between gap-3">
                <div>
                  <div className="text-xs font-semibold uppercase tracking-[0.2em] text-cyan-200/70">Conversation</div>
                  <div className="mt-1 text-xl font-semibold text-white">Workspace Copilot</div>
                </div>
                <button
                  type="button"
                  onClick={clearChat}
                  disabled={!messages.length && !lastAnalysis}
                  className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.04] px-3 py-1.5 text-xs font-semibold text-white/65 transition hover:border-cyan-300/30 hover:bg-white/[0.08] disabled:cursor-not-allowed disabled:opacity-40"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                  Clear chat
                </button>
              </div>
            </div>

            <div className="flex min-h-0 flex-1 flex-col">
              <div ref={scrollRef} className="min-h-0 flex-1 space-y-4 overflow-y-auto px-6 py-6">
                {messages.length === 0 ? (
                  <div className="space-y-5">
                    <div className="rounded-[26px] border border-cyan-400/15 bg-cyan-400/5 p-5">
                      <div className="flex items-start gap-3">
                        <div className="mt-0.5 flex h-10 w-10 items-center justify-center rounded-2xl bg-cyan-400/10 text-cyan-200">
                          <Sparkles className="h-5 w-5" />
                        </div>
                        <div>
                          <div className="text-sm font-semibold text-white">Tell me what you want to understand.</div>
                          <div className="mt-2 text-sm leading-6 text-white/65">
                            I will infer the asset, decide which module is the best first stop, and show you why that route fits better than a generic answer.
                          </div>
                        </div>
                      </div>
                    </div>

                    <div className="space-y-3">
                      <div className="text-xs font-semibold uppercase tracking-[0.18em] text-white/45">Try one of these</div>
                      <div className="flex flex-wrap gap-2">
                        {EXAMPLE_PROMPTS.map((example) => (
                          <button
                            key={example}
                            type="button"
                            onClick={() => sendMessage(example)}
                            className="rounded-full border border-white/10 bg-white/[0.04] px-4 py-2 text-sm font-medium text-white/78 transition hover:bg-white/[0.08] hover:text-white"
                          >
                            {example}
                          </button>
                        ))}
                      </div>
                    </div>
                  </div>
                ) : (
                  messages.map((message, index) => (
                    message.role === 'user'
                      ? (
                        <div key={`user-${index}`} data-chat-role="user">
                          <UserBubble text={message.text} />
                        </div>
                      )
                      : (
                        <div key={`assistant-${index}`} data-chat-role="assistant">
                          <AssistantBubble
                            message={message}
                            onNavigate={navigate}
                            onPrompt={sendMessage}
                            onAssetChoice={handleAssetChoice}
                          />
                        </div>
                      )
                  ))
                )}

                {thinking ? (
                  <div className="flex justify-start">
                    <div className="rounded-[24px] border border-white/10 bg-white/[0.05] px-5 py-4 text-sm text-white/70">
                      <div className="flex items-center gap-3">
                        <LoaderCircle className="h-4 w-4 animate-spin text-cyan-200" />
                        {CHAT_STATUS[thinkingStage]}
                      </div>
                    </div>
                  </div>
                ) : null}

                {error ? (
                  <div className="rounded-2xl border border-red-500/20 bg-red-500/5 px-4 py-3 text-sm text-red-200">
                    {error}
                  </div>
                ) : null}
              </div>

              <div className="border-t border-white/10 px-6 py-5">
                <form onSubmit={handleSubmit} className="rounded-[26px] border border-white/10 bg-white/[0.04] px-5 py-4 shadow-[0_24px_60px_rgba(0,0,0,0.35)]">
                  <div className="flex items-center gap-3">
                    <Search className="h-5 w-5 text-white/35" />
                    <input
                      value={input}
                      onChange={(event) => setInput(event.target.value)}
                      placeholder="Ask what you want to understand. I'll route you to the right workspace."
                      className="h-12 flex-1 bg-transparent text-[15px] text-white outline-none placeholder:text-white/32"
                    />
                    <button
                      type="submit"
                      disabled={!canSend}
                      className="inline-flex h-12 items-center justify-center rounded-2xl bg-cyan-400 px-4 text-sm font-semibold text-slate-950 transition hover:bg-cyan-300 disabled:cursor-not-allowed disabled:bg-cyan-400/35 disabled:text-white/35"
                    >
                      <span className="hidden sm:inline">Map it</span>
                      <ArrowRight className="h-4 w-4 sm:ml-2" />
                    </button>
                  </div>
                </form>
              </div>
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}
