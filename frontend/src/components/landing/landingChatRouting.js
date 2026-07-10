const VALID_MESSAGE_FOCUS = new Set(['all', 'news', 'social', 'government']);

const PRESET_ASSETS = [
  {
    name: 'Bitcoin',
    ticker: 'BTC',
    category: 'crypto',
    aliases: ['btc', 'bitcoin', 'x:btcusd', 'btcusd'],
  },
  {
    name: 'Ethereum',
    ticker: 'ETH',
    category: 'crypto',
    aliases: ['eth', 'ethereum', 'x:ethusd', 'ethusd'],
  },
  {
    name: 'Gold',
    ticker: 'GOLD',
    category: 'futures',
    aliases: ['gold', 'xau', 'xauusd', 'xau/usd', 'spot gold', 'bullion'],
  },
  {
    name: 'US Stocks',
    ticker: 'SPY',
    category: 'stock',
    aliases: ['us stocks', 'stocks', 'equities', 'spy', 's&p 500', 'sp500'],
  },
  {
    name: 'Indices',
    ticker: 'SPY',
    category: 'stock',
    aliases: ['indices', 'index', 'indexes', 'nasdaq', 'dow'],
  },
];

const FLEXIBLE_ASSET_ALIASES = [
  { terms: ['berkshire b', 'berkshire hathaway b', 'brk b', 'brk.b', 'brk-b'], ticker: 'BRK.B', name: 'Berkshire Hathaway Class B', category: 'stock' },
  { terms: ['berkshire a', 'berkshire hathaway a', 'brk a', 'brk.a', 'brk-a'], ticker: 'BRK.A', name: 'Berkshire Hathaway Class A', category: 'stock' },
  { terms: ['palantir', 'pltr'], ticker: 'PLTR', name: 'Palantir Technologies', category: 'stock' },
  { terms: ['coinbase', 'coin'], ticker: 'COIN', name: 'Coinbase', category: 'stock' },
  { terms: ['microstrategy', 'strategy stock', 'mstr'], ticker: 'MSTR', name: 'MicroStrategy', category: 'stock' },
  { terms: ['rocket lab', 'rklb'], ticker: 'RKLB', name: 'Rocket Lab', category: 'stock' },
  { terms: ['super micro', 'supermicro', 'smci'], ticker: 'SMCI', name: 'Super Micro Computer', category: 'stock' },
  { terms: ['ge vernova', 'vernova', 'gev'], ticker: 'GEV', name: 'GE Vernova', category: 'stock' },
  { terms: ['app lovin', 'applovin', 'app'], ticker: 'APP', name: 'AppLovin', category: 'stock' },
  { terms: ['celsius holdings', 'celsius stock', 'celh'], ticker: 'CELH', name: 'Celsius Holdings', category: 'stock' },
  { terms: ['cava', 'cava group'], ticker: 'CAVA', name: 'Cava Group', category: 'stock' },
  { terms: ['dutch bros', 'bros'], ticker: 'BROS', name: 'Dutch Bros', category: 'stock' },
  { terms: ['mercadolibre', 'meli'], ticker: 'MELI', name: 'MercadoLibre', category: 'stock' },
  { terms: ['sea limited', 'sea ltd', 'se stock'], ticker: 'SE', name: 'Sea Limited', category: 'stock' },
  { terms: ['asml'], ticker: 'ASML', name: 'ASML Holding', category: 'stock' },
  { terms: ['arm holdings', 'arm stock'], ticker: 'ARM', name: 'Arm Holdings', category: 'stock' },
  { terms: ['us steel', 'u.s. steel', 'x stock'], ticker: 'X', name: 'United States Steel', category: 'stock' },
  { terms: ['cameco', 'ccj'], ticker: 'CCJ', name: 'Cameco', category: 'stock' },
  { terms: ['uranium energy', 'uec'], ticker: 'UEC', name: 'Uranium Energy', category: 'stock' },
  { terms: ['ionq', 'ionq stock'], ticker: 'IONQ', name: 'IonQ', category: 'stock' },
  { terms: ['reddit', 'rddt'], ticker: 'RDDT', name: 'Reddit', category: 'stock' },
  { terms: ['robinhood', 'hood'], ticker: 'HOOD', name: 'Robinhood Markets', category: 'stock' },
  { terms: ['sofi', 'sofi technologies'], ticker: 'SOFI', name: 'SoFi Technologies', category: 'stock' },
  { terms: ['cloudflare', 'net stock'], ticker: 'NET', name: 'Cloudflare', category: 'stock' },
  { terms: ['datadog', 'ddog'], ticker: 'DDOG', name: 'Datadog', category: 'stock' },
  { terms: ['snowflake', 'snow stock'], ticker: 'SNOW', name: 'Snowflake', category: 'stock' },
  { terms: ['coreweave', 'crwv'], ticker: 'CRWV', name: 'CoreWeave', category: 'stock' },
  { terms: ['nebius', 'nbis'], ticker: 'NBIS', name: 'Nebius Group', category: 'stock' },
  { terms: ['solana', 'sol'], ticker: 'SOL', name: 'Solana', category: 'crypto' },
  { terms: ['ripple', 'xrp'], ticker: 'XRP', name: 'XRP', category: 'crypto' },
  { terms: ['cardano', 'ada'], ticker: 'ADA', name: 'Cardano', category: 'crypto' },
  { terms: ['avalanche', 'avax'], ticker: 'AVAX', name: 'Avalanche', category: 'crypto' },
  { terms: ['chainlink', 'link'], ticker: 'LINK', name: 'Chainlink', category: 'crypto' },
  { terms: ['polkadot', 'dot'], ticker: 'DOT', name: 'Polkadot', category: 'crypto' },
  { terms: ['litecoin', 'ltc'], ticker: 'LTC', name: 'Litecoin', category: 'crypto' },
  { terms: ['bitcoin cash', 'bch'], ticker: 'BCH', name: 'Bitcoin Cash', category: 'crypto' },
  { terms: ['uniswap', 'uni'], ticker: 'UNI', name: 'Uniswap', category: 'crypto' },
  { terms: ['aave'], ticker: 'AAVE', name: 'Aave', category: 'crypto' },
  { terms: ['near protocol', 'near'], ticker: 'NEAR', name: 'NEAR Protocol', category: 'crypto' },
  { terms: ['aptos', 'apt'], ticker: 'APT', name: 'Aptos', category: 'crypto' },
  { terms: ['sui'], ticker: 'SUI', name: 'Sui', category: 'crypto' },
  { terms: ['pepe coin', 'pepe'], ticker: 'PEPE', name: 'Pepe', category: 'crypto' },
  { terms: ['shiba inu', 'shib'], ticker: 'SHIB', name: 'Shiba Inu', category: 'crypto' },
  { terms: ['dogwifhat', 'wif'], ticker: 'WIF', name: 'dogwifhat', category: 'crypto' },
  { terms: ['dogecoin', 'doge'], ticker: 'DOGE', name: 'Dogecoin', category: 'crypto' },
  { terms: ['bnb', 'binance coin'], ticker: 'BNB', name: 'BNB', category: 'crypto' },
  { terms: ['tron', 'trx'], ticker: 'TRX', name: 'TRON', category: 'crypto' },
  { terms: ['stellar', 'xlm'], ticker: 'XLM', name: 'Stellar', category: 'crypto' },
  { terms: ['hedera', 'hbar'], ticker: 'HBAR', name: 'Hedera', category: 'crypto' },
  { terms: ['internet computer', 'icp'], ticker: 'ICP', name: 'Internet Computer', category: 'crypto' },
  { terms: ['filecoin', 'fil'], ticker: 'FIL', name: 'Filecoin', category: 'crypto' },
  { terms: ['cosmos', 'atom'], ticker: 'ATOM', name: 'Cosmos', category: 'crypto' },
  { terms: ['arbitrum', 'arb'], ticker: 'ARB', name: 'Arbitrum', category: 'crypto' },
  { terms: ['optimism', 'op token'], ticker: 'OP', name: 'Optimism', category: 'crypto' },
  { terms: ['eur usd', 'eur/usd', 'eurusd'], ticker: 'EUR/USD', name: 'EUR/USD', category: 'forex' },
  { terms: ['gbp usd', 'gbp/usd', 'gbpusd'], ticker: 'GBP/USD', name: 'GBP/USD', category: 'forex' },
  { terms: ['usd jpy', 'usd/jpy', 'usdjpy'], ticker: 'USD/JPY', name: 'USD/JPY', category: 'forex' },
  { terms: ['aud usd', 'aud/usd', 'audusd'], ticker: 'AUD/USD', name: 'AUD/USD', category: 'forex' },
  { terms: ['silver', 'xag', 'xagusd', 'xag/usd'], ticker: 'SILVER', name: 'Silver', category: 'futures' },
  { terms: ['crude oil', 'wti', 'oil'], ticker: 'OIL', name: 'Crude Oil', category: 'futures' },
  { terms: ['natural gas', 'nat gas', 'ng'], ticker: 'NATGAS', name: 'Natural Gas', category: 'futures' },
];

const MODULE_LIBRARY = [
  {
    key: 'message-news',
    title: 'Message Intelligence / News',
    description: 'Latest saved headlines, source mix, impact scoring, and refresh controls.',
    focus: 'news',
    keywords: ['news', 'headline', 'headlines', 'article', 'articles', 'catalyst', 'catalysts', 'why', 'what happened', 'drop', 'spike', 'surge'],
    tone: 'from-blue-500/20 to-cyan-500/10',
  },
  {
    key: 'message-social',
    title: 'Message Intelligence / Social',
    description: 'Crowd mood, Reddit-style chatter, and discussion context around the asset.',
    focus: 'social',
    keywords: ['social', 'reddit', 'x ', 'twitter', 'community', 'sentiment', 'crowd', 'hype', 'buzz'],
    tone: 'from-fuchsia-500/20 to-rose-500/10',
  },
  {
    key: 'message-government',
    title: 'Message Intelligence / Government',
    description: 'Macro, policy, and regulator-oriented message tracking for the selected asset.',
    focus: 'government',
    keywords: ['government', 'fed', 'fomc', 'sec', 'regulation', 'policy', 'treasury', 'tariff', 'cpi', 'inflation', 'rba', 'ecb', 'boj'],
    tone: 'from-amber-500/20 to-orange-500/10',
  },
  {
    key: 'ticker-analysis',
    title: 'Ticker Analysis',
    description: 'Historical price action, sentiment widgets, and chart-first asset analysis.',
    keywords: ['chart', 'technical', 'indicator', 'price', 'support', 'resistance', 'trend'],
    tone: 'from-emerald-500/20 to-teal-500/10',
  },
  {
    key: 'market-shake',
    title: 'Market Shake',
    description: 'See regime changes, event clusters, and stress periods across the market.',
    keywords: ['shock', 'volatility', 'panic', 'regime', 'shake', 'stress', 'crash'],
    tone: 'from-violet-500/20 to-indigo-500/10',
  },
  {
    key: 'portfolio',
    title: 'Portfolio Workstation',
    description: 'Allocation mix, drawdown, Sharpe, VaR, stress scenarios, and optimizer workflow.',
    keywords: ['portfolio', 'allocation', 'allocations', 'rebalance', 'rebalanced', 'static', 'holdings', 'position', 'positions', 'drawdown', 'sharpe', 'var', 'expected shortfall', 'optimizer', 'optimization', 'risk structure', 'portfolio risk'],
    tone: 'from-teal-500/20 to-amber-500/10',
  },
  {
    key: 'calendar',
    title: 'Calendar',
    description: 'Jump into the event calendar when the user is clearly asking about timing.',
    keywords: ['calendar', 'event', 'events', 'when', 'schedule', 'earnings', 'meeting', 'release'],
    tone: 'from-sky-500/20 to-blue-500/10',
  },
  {
    key: 'dashboard',
    title: 'Dashboard',
    description: 'Best overview when the question is broad and needs a full market snapshot.',
    keywords: ['overview', 'dashboard', 'market', 'broad', 'summary', 'everything'],
    tone: 'from-slate-500/20 to-slate-400/10',
  },
];

// Message Intelligence is temporarily hidden from all UI entry points (top nav,
// workspace ranking cards, next-move actions). The module code, routes and
// backend stay intact — empty this set to bring it back.
const HIDDEN_MODULE_KEYS = new Set(['message-news', 'message-social', 'message-government']);
const VISIBLE_MODULES = MODULE_LIBRARY.filter((module) => !HIDDEN_MODULE_KEYS.has(module.key));

const getFlexibleAliasMatches = (value) => {
  const normalized = toLowerText(value).replace(/[._-]+/g, ' ');
  if (!normalized) return [];
  const compact = normalized.replace(/[^a-z0-9]/g, '');
  const words = new Set(normalized.split(/[^a-z0-9]+/).filter(Boolean));
  return FLEXIBLE_ASSET_ALIASES
    .filter((asset) => asset.terms.some((term) => {
      const normalizedTerm = toLowerText(term).replace(/[._-]+/g, ' ');
      const termCompact = normalizedTerm.replace(/[^a-z0-9]/g, '');
      if (!termCompact) return false;
      if (compact === termCompact) return true;
      if (normalizedTerm.includes(' ')) {
        return new RegExp(`(^|[^a-z0-9])${normalizedTerm.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}($|[^a-z0-9])`).test(normalized);
      }
      return words.has(termCompact);
    }))
    .map(({ ticker, name, category }) => ({ ticker, name, category }));
};

const toLowerText = (value) => String(value || '').trim().toLowerCase();

export const getPresetAssetMatch = (value) => {
  const normalizedText = toLowerText(value);
  if (!normalizedText) return null;
  const preset = PRESET_ASSETS.find((candidate) => candidate.aliases.some((alias) => normalizedText.includes(alias)));
  const flexible = getFlexibleAliasMatches(value)[0];
  return flexible || (preset
    ? {
        ticker: preset.ticker,
        name: preset.name,
        category: preset.category,
      }
    : null);
};

export const normalizeMessageFocus = (value) => {
  const normalized = toLowerText(value);
  return VALID_MESSAGE_FOCUS.has(normalized) ? normalized : 'news';
};

export const normalizeLandingAsset = (asset) => {
  if (!asset) return null;
  if (typeof asset === 'string') {
    const preset = getPresetAssetMatch(asset);
    if (preset) {
      return preset;
    }
    const cleanText = String(asset).trim();
    return {
      ticker: cleanText.toUpperCase().replace(/[^A-Z0-9/:-]/g, ''),
      name: cleanText,
      category: 'stock',
    };
  }

  const category = toLowerText(asset.category || asset.asset_type || 'stock') || 'stock';
  let ticker = String(asset.ticker || asset.symbol || '').trim();
  const name = String(asset.name || asset.display_name || ticker || 'Unknown Asset').trim();

  if (category === 'forex') ticker = ticker.replace(/\s+/g, '').toUpperCase();
  if (category === 'futures' && /gold/i.test(`${name} ${ticker}`)) ticker = 'GOLD';

  return {
    ticker: ticker || name.toUpperCase().replace(/[^A-Z0-9/:-]/g, ''),
    name,
    category,
  };
};

export const buildMessageIntelligencePath = (asset, focus = 'news') => {
  const normalizedFocus = normalizeMessageFocus(focus);
  const normalizedAsset = normalizeLandingAsset(asset);
  const params = new URLSearchParams();
  params.set('focus', normalizedFocus);
  if (normalizedAsset?.ticker) params.set('asset', normalizedAsset.ticker);
  if (normalizedAsset?.category) params.set('asset_type', normalizedAsset.category);
  if (normalizedAsset?.name) params.set('display_name', normalizedAsset.name);
  return `/message-intel?${params.toString()}`;
};

export const buildAnalysisRoute = (asset) => {
  const normalizedAsset = normalizeLandingAsset(asset);
  if (!normalizedAsset?.ticker) return '/dashboard';

  const analysisSymbol = normalizedAsset.category === 'crypto' && !/USD(T)?$/i.test(normalizedAsset.ticker)
    ? `${normalizedAsset.ticker}USD`
    : normalizedAsset.ticker;

  if (normalizedAsset.category === 'futures') {
    const params = new URLSearchParams({
      symbol: analysisSymbol,
      name: normalizedAsset.name,
    });
    return `/analysis/futures?${params.toString()}`;
  }

  const params = new URLSearchParams({
    symbol: analysisSymbol,
    name: normalizedAsset.name,
    market: normalizedAsset.category === 'stock' ? 'stocks' : normalizedAsset.category,
  });
  return `/analysis/ticker?${params.toString()}`;
};

export const buildMessageIntelligenceActions = (asset) => {
  // Message Intelligence is hidden from the UI for now — return no actions so
  // every consumer (MessageStreamPanel etc.) renders nothing.
  if (HIDDEN_MODULE_KEYS.has('message-news')) return [];
  const normalizedAsset = normalizeLandingAsset(asset);
  return [
    {
      key: 'news',
      label: 'News',
      description: 'Open saved headlines, impact scoring, and source breakdown.',
      path: buildMessageIntelligencePath(normalizedAsset, 'news'),
    },
    {
      key: 'social',
      label: 'Social media',
      description: 'Jump into social chatter and crowd-sentiment context.',
      path: buildMessageIntelligencePath(normalizedAsset, 'social'),
    },
    {
      key: 'government',
      label: 'Government',
      description: 'Open the policy / regulator view for macro-sensitive moves.',
      path: buildMessageIntelligencePath(normalizedAsset, 'government'),
    },
  ];
};

const exactNormalized = (value) => String(value || '').trim().toLowerCase();

export const rankLandingSearchMatch = (candidate, query, preset = null) => {
  const normalizedCandidate = normalizeLandingAsset(candidate);
  const normalizedQuery = exactNormalized(query);
  const ticker = exactNormalized(normalizedCandidate?.ticker);
  const name = exactNormalized(normalizedCandidate?.name);
  let score = 0;

  if (ticker === normalizedQuery) score += 30;
  if (name === normalizedQuery) score += 26;
  if (ticker.startsWith(normalizedQuery) && normalizedQuery) score += 12;
  if (name.includes(normalizedQuery) && normalizedQuery) score += 8;
  if (candidate?.reference_is_active) score += 8;
  if (candidate?.crypto_id) score += 4;

  if (preset && normalizedCandidate?.category === preset.category) score += 28;
  if (preset && exactNormalized(normalizedCandidate?.ticker) === exactNormalized(preset.ticker)) score += 44;
  if (preset && exactNormalized(normalizedCandidate?.name) === exactNormalized(preset.name)) score += 24;

  return score;
};

export const pickBestLandingAssetMatch = (query, assets = [], presetHint = null) => {
  const preset = presetHint || getPresetAssetMatch(query);
  const normalizedAssets = (assets || []).map((asset) => ({
    raw: asset,
    normalized: normalizeLandingAsset(asset),
  })).filter((entry) => entry.normalized?.ticker);

  if (!normalizedAssets.length) return preset ? normalizeLandingAsset(preset) : null;

  const best = [...normalizedAssets]
    .sort((left, right) => rankLandingSearchMatch(right.raw, query, preset) - rankLandingSearchMatch(left.raw, query, preset))[0];

  return best?.normalized || (preset ? normalizeLandingAsset(preset) : null);
};

export const resolveLandingAssetQuery = async (
  query,
  searchAssets,
  {
    candidates,
    presetHint = null,
    limit = 6,
    allowLooseFallback = true,
  } = {},
) => {
  const trimmedQuery = String(query || '').trim();
  if (!trimmedQuery) return null;

  const preset = presetHint || getPresetAssetMatch(trimmedQuery);
  const rawCandidates = Array.isArray(candidates) ? candidates : [trimmedQuery];
  const dedupedCandidates = Array.from(
    new Set(
      rawCandidates
        .map((candidate) => String(candidate || '').trim())
        .filter(Boolean),
    ),
  ).slice(0, 5);

  for (const candidate of dedupedCandidates) {
    const candidatePreset = getPresetAssetMatch(candidate) || preset;
    if (typeof searchAssets === 'function') {
      try {
        const response = await searchAssets({
          query: candidate,
          ...(candidatePreset?.category ? { market: candidatePreset.category } : {}),
          limit,
        });
        const options = Array.isArray(response?.assets) ? response.assets : [];
        const best = pickBestLandingAssetMatch(candidate, options, candidatePreset);
        if (best?.ticker) return best;
      } catch {
        // Keep falling back to preset / local normalization.
      }
    }

    if (candidatePreset?.ticker) {
      return normalizeLandingAsset(candidatePreset);
    }
  }

  if (preset?.ticker) {
    return normalizeLandingAsset(preset);
  }

  if (!allowLooseFallback) {
    return null;
  }

  return normalizeLandingAsset(trimmedQuery);
};

export const extractPromptCandidates = (prompt) => {
  const text = String(prompt || '').trim();
  if (!text) return [];

  const candidates = new Set();
  const upperTokens = text.match(/\b[A-Z]{2,6}(?:\/[A-Z]{2,6})?\b/g) || [];
  upperTokens.forEach((token) => candidates.add(token));

  const pairTokens = text.match(/\b[A-Za-z]{3}\/[A-Za-z]{3}\b/g) || [];
  pairTokens.forEach((token) => candidates.add(token.toUpperCase()));

  const lowercaseText = text.toLowerCase();
  getFlexibleAliasMatches(text).forEach((asset) => {
    candidates.add(asset.ticker);
    candidates.add(asset.name);
  });
  PRESET_ASSETS.forEach((asset) => {
    if (asset.aliases.some((alias) => lowercaseText.includes(alias))) {
      candidates.add(asset.name);
    }
  });

  ['gold', 'silver', 'oil', 'bitcoin', 'ethereum', 'btc', 'eth', 'nvda', 'aapl', 'tsla', 'msft', 'eurusd', 'audusd', 'solana', 'pepe', 'doge', 'bnb', 'trx', 'xlm', 'hbar', 'atom', 'palantir', 'coinbase', 'ionq', 'rddt', 'hood', 'sofi', 'sui'].forEach((token) => {
    if (lowercaseText.includes(token)) candidates.add(token);
  });

  return Array.from(candidates).slice(0, 5);
};

export const inferPromptInsights = (prompt, context = {}) => {
  const text = toLowerText(prompt);
  const recentPrompts = Array.isArray(context.recentPrompts)
    ? context.recentPrompts.map((entry) => toLowerText(entry)).filter(Boolean)
    : [];
  const recentText = recentPrompts.join(' ');
  const activeAsset = normalizeLandingAsset(context.activeAsset || context.asset);
  const assetCategory = toLowerText(activeAsset?.category);
  const lastPrimaryKey = toLowerText(context.lastPrimaryKey);
  const scores = new Map();

  VISIBLE_MODULES.forEach((module) => {
    let score = 0;
    module.keywords.forEach((keyword) => {
      if (text.includes(keyword)) score += keyword.includes(' ') ? 3 : 1.6;
      if (recentText.includes(keyword)) score += keyword.includes(' ') ? 0.9 : 0.45;
    });
    if (/risk|risky|safe|should i|worth|buy|sell|enter/.test(text) && module.key.startsWith('message-')) {
      score += 2.4;
    }
    if (/compare|versus|vs\b/.test(text) && module.key === 'dashboard') {
      score += 2.2;
    }
    if (/week|today|tomorrow|upcoming|next|schedule|earnings|meeting|release/.test(text) && module.key === 'calendar') {
      score += 2.3;
    }
    if (/shock|volatility|panic|crash|stress|regime/.test(text) && module.key === 'market-shake') {
      score += 2.5;
    }
    if (/portfolio|allocation|rebalance|holdings|positions|drawdown|sharpe|expected shortfall|var|optimizer|optimization|risk structure/.test(text) && module.key === 'portfolio') {
      score += 3.4;
    }
    if (/chart|technical|indicator|support|resistance|rsi|price|setup/.test(text) && module.key === 'ticker-analysis') {
      score += 2.4;
    }
    if (/news|headline|article|catalyst|story|stories/.test(text) && module.key === 'message-news') {
      score += 2.6;
    }
    if (/social|reddit|twitter|community|crowd|buzz|hype/.test(text) && module.key === 'message-social') {
      score += 2.6;
    }
    if (/government|policy|fed|sec|regulation|treasury|tariff|macro|cpi|inflation|rba|ecb|boj/.test(text) && module.key === 'message-government') {
      score += 2.6;
    }

    if (activeAsset?.ticker) {
      if (module.key === 'ticker-analysis') score += 1.8;
      if (module.key.startsWith('message-')) score += 1.1;
      if (module.key === 'dashboard') score += 0.9;
      if (module.key === 'portfolio') score += 0.9;

      if (assetCategory === 'crypto' && module.key === 'message-social') score += 1.4;
      if (assetCategory === 'crypto' && module.key === 'message-news') score += 0.8;
      if (assetCategory === 'stock' && module.key === 'calendar') score += 1.3;
      if (assetCategory === 'stock' && module.key === 'message-news') score += 0.9;
      if (assetCategory === 'forex' && module.key === 'message-government') score += 1.8;
      if (assetCategory === 'forex' && module.key === 'calendar') score += 1.3;
      if (assetCategory === 'futures' && module.key === 'message-government') score += 1.5;
      if (assetCategory === 'futures' && module.key === 'message-news') score += 1.1;
    }

    if (lastPrimaryKey && module.key === lastPrimaryKey) {
      score += 0.95;
    }
    if (context.wantsMessageIntelligence && module.key.startsWith('message-')) {
      score += 0.75;
    }

    scores.set(module.key, Number(score.toFixed(2)));
  });

  if (![...scores.values()].some((value) => value > 0)) {
    if (activeAsset?.ticker) {
      scores.set('ticker-analysis', 3.2);
      scores.set('message-news', 2.8);
      scores.set('dashboard', 2.2);
      scores.set('calendar', assetCategory === 'stock' || assetCategory === 'forex' ? 1.9 : 1.5);
    } else {
      scores.set('dashboard', 3.1);
      scores.set('calendar', 2.2);
      scores.set('message-news', 1.8);
      scores.set('market-shake', 1.6);
    }
  }

  const ranked = VISIBLE_MODULES
    .map((module) => ({
      ...module,
      score: scores.get(module.key) || 0,
    }))
    .sort((left, right) => right.score - left.score || left.title.localeCompare(right.title));

  const primary = ranked[0]?.score > 0 ? ranked[0] : VISIBLE_MODULES[0];
  return {
    primary,
    ranked,
    wantsMessageIntelligence: primary.key.startsWith('message-')
      || /news|sentiment|social|government|policy|headline|message|catalyst/.test(text || recentText),
  };
};

export const buildSmartWorkspaceCards = (prompt, asset, context = {}) => {
  const normalizedAsset = normalizeLandingAsset(asset || context.activeAsset);
  const insights = inferPromptInsights(prompt, {
    ...context,
    asset: normalizedAsset,
    activeAsset: normalizedAsset || context.activeAsset,
  });
  const requiredKeys = ['portfolio', 'market-shake'];
  const topCards = insights.ranked.reduce((items, module) => {
    if (items.length < 4 || requiredKeys.includes(module.key)) {
      if (!items.some((item) => item.key === module.key)) items.push(module);
    }
    return items;
  }, []);
  requiredKeys.forEach((key) => {
    if (!topCards.some((item) => item.key === key)) {
      const module = insights.ranked.find((item) => item.key === key);
      if (module) topCards.push(module);
    }
  });
  topCards.splice(5);
  const topScore = topCards[0]?.score || 1;
  const bottomScore = topCards[topCards.length - 1]?.score || 0;
  const scoreRange = Math.max(1, topScore - bottomScore);
  const strengthBoost = Math.max(0, Math.min(12, topScore * 2.1 - 3));

  return topCards.map((module, index) => {
    let path = '/dashboard';
    if (module.key.startsWith('message-')) {
      path = buildMessageIntelligencePath(normalizedAsset, module.focus);
    } else if (module.key === 'ticker-analysis') {
      path = buildAnalysisRoute(normalizedAsset);
    } else if (module.key === 'market-shake') {
      path = '/analysis/market-shake';
    } else if (module.key === 'portfolio') {
      path = '/portfolio-neo';
    } else if (module.key === 'calendar') {
      path = '/calendar';
    }

    return {
      ...module,
      confidence: Math.max(
        normalizedAsset?.ticker ? 48 : 44,
        Math.min(
          96,
          Math.round(
            50
            + strengthBoost
            + ((module.score - bottomScore) / scoreRange) * 24
            - index * 4
            + (module.key === insights.primary.key ? 3 : 0),
          ),
        ),
      ),
      path,
      asset: normalizedAsset,
    };
  });
};
