import React, { useEffect, useState } from 'react';
import { apiService } from '../services/api';
import { messageIntelligenceService } from '../services/messageIntelligenceService';
import { Newspaper, ExternalLink, Clock, Loader2, Badge } from 'lucide-react';

const normalizeMarketSymbol = (symbol, { isCrypto = false, isForex = false } = {}) => {
  const clean = String(symbol || '').replace(/^[XC]:/, '').replace(/^(CRYPTO|FOREX):/, '').toUpperCase();
  if (isForex) return clean.replace('/', '').slice(0, 3);
  if (isCrypto) return clean.replace(/USD$/, '');
  return clean;
};

const buildFallbackNewsItems = ({ coin, preferredCoins = [], isStock = false, isForex = false }) => {
  const isCrypto = !isStock && !isForex;
  const rawSymbols = coin?.symbol ? [coin.symbol] : preferredCoins;
  const symbols = rawSymbols.length > 0 ? rawSymbols : ['Market'];
  const now = new Date();

  return symbols.slice(0, 4).map((symbol, index) => {
    const normalized = normalizeMarketSymbol(symbol, { isCrypto, isForex });
    const ticker = isCrypto ? `CRYPTO:${normalized}` : isForex ? `FOREX:${normalized}` : normalized;
    const date = new Date(now);
    date.setHours(now.getHours() - (index + 1) * 5);

    return {
      headline: `${normalized} market context unavailable from live feed`,
      source: 'Demo fallback',
      time: date.toISOString(),
      url: '',
      sentiment: 'Neutral',
      sentimentScore: 0,
      authors: [],
      summary: 'Live news APIs are unavailable, so this demo item keeps the research workflow visible. It is not live market data and not investment advice.',
      bannerImage: '',
      category: 'fallback',
      tickerSentiments: [{
        ticker,
        relevance_score: 1,
        sentiment_score: 0,
        sentiment_label: 'Neutral',
      }],
    };
  });
};

export default function NewsSection({ coin, preferredCoins = [], isStock = false, isForex = false }) {
  const preferredKey = preferredCoins.join(',');
  const marketType = isStock ? 'stocks' : isForex ? 'forex' : 'crypto';
  const cacheKey = `news-section:${marketType}:${coin?.symbol || ''}:${preferredKey}`;
  const [news, setNews] = useState([]);
  const [summary, setSummary] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [usingFallbackNews, setUsingFallbackNews] = useState(false);
  const [expandedNews, setExpandedNews] = useState({});

  const PAGE_SIZE = 5;
  const [relatedPage, setRelatedPage] = useState(1);
  const [generalPage, setGeneralPage] = useState(1);
  const [relatedInput, setRelatedInput] = useState('1');
  const [generalInput, setGeneralInput] = useState('1');
  const [mode, setMode] = useState('related'); // 'related' | 'general'
  const userMode = "demo";

  const mergeUniqueNewsItems = (...groups) => {
    const deduped = [];
    const seen = new Set();
    groups.flat().forEach((item) => {
      const key = `${item?.url || ''}::${item?.source || ''}::${item?.headline || ''}`;
      if (!key.trim() || seen.has(key)) {
        return;
      }
      seen.add(key);
      deduped.push(item);
    });
    return deduped;
  };

  const countUniqueSources = (items = []) => {
    const sources = new Set();
    items.forEach((item) => {
      const source = `${item?.source || ''}`.trim();
      if (source) {
        sources.add(source);
      }
    });
    return sources.size;
  };

  const buildMessageAssetParams = () => {
    if (!coin?.symbol) return null;

    const assetType = (coin.category || (isStock ? 'stock' : isForex ? 'forex' : 'crypto') || 'crypto').toLowerCase();
    let asset = coin.symbol;

    if (assetType === 'forex' && typeof asset === 'string') {
      asset = normalizeMarketSymbol(asset, { isForex: true });
    }
    if (assetType === 'futures' && /gold|xau/i.test(`${coin.name || ''} ${asset || ''}`)) {
      asset = 'GOLD';
    }

    return {
      asset,
      asset_type: assetType,
      display_name: coin.name || coin.symbol,
    };
  };

  const mapMessageNewsItems = (items = []) =>
    items.map((item) => ({
      headline: item.title || '',
      source: item.source || '',
      time: item.published_at || '',
      url: item.url || '',
      sentiment: item.sentiment_label || '',
      sentimentScore: item.sentiment_score ?? 0,
      authors: [],
      summary: item.summary || item.body || '',
      bannerImage: '',
      category: item.coverage_status || '',
      tickerSentiments: coin?.symbol
        ? [{
            ticker: coin.symbol,
            relevance_score: item.relevance_score ?? 0,
            sentiment_score: item.sentiment_score ?? 0,
            sentiment_label: item.sentiment_label || 'Neutral',
          }]
        : [],
    }));

  useEffect(() => {
    let isMounted = true;
    setLoading(true);

    const readCachedNews = () => {
      try {
        const raw = window.localStorage.getItem(cacheKey);
        if (!raw) return null;
        const parsed = JSON.parse(raw);
        return Array.isArray(parsed?.items) ? parsed.items : null;
      } catch {
        return null;
      }
    };

    const persistNews = (items) => {
      try {
        window.localStorage.setItem(
          cacheKey,
          JSON.stringify({
            cachedAt: new Date().toISOString(),
            items,
          })
        );
      } catch {
        // Ignore storage failures and continue with live data only.
      }
    };

    const mapSentimentItems = (items = []) =>
      items.map(item => ({
        headline: item.title || '',
        source: item.source || '',
        time: item.time_published || '',
        url: item.url || '',
        sentiment: item.overall_sentiment_label || 'Neutral',
        sentimentScore: item.overall_sentiment_score || 0,
        authors: item.authors || [],
        summary: item.summary || '',
        bannerImage: item.banner_image || '',
        category: item.category || '',
        tickerSentiments: item.ticker_sentiment || item.ticker_sentiments || [],
      }));

    const mapCurrentNewsItems = (rows = []) =>
      rows.map(row => ({
        headline: row[0] || '',
        source: '',
        time: row[2] || '',
        url: row[3] || '',
        sentiment: '',
        sentimentScore: 0,
        authors: [],
        summary: row[1] || '',
        bannerImage: '',
        category: '',
        tickerSentiments: row[6]
          ? [{
              ticker: row[6],
              relevance_score: 1,
              sentiment_score: 0,
              sentiment_label: 'Neutral',
            }]
          : [],
      }));

    // Unified news fetching for all market types (crypto, stock, forex)
    const fetchNews = async () => {
      try {
        let newsData = [];
        setUsingFallbackNews(false);
        console.log('[NewsSection] Fetching news:', { isStock, isForex, coin, preferredCoins });
        const messageAssetParams = buildMessageAssetParams();

        // Prepare tickers based on market type
        let tickers = '';
        if (coin?.symbol) {
          if (isForex) {
            // Extract base currency from pair like "EUR/USD" -> "EUR"
            tickers = normalizeMarketSymbol(coin.symbol, { isForex: true });
          } else if (!isStock) {
            tickers = normalizeMarketSymbol(coin.symbol, { isCrypto: true });
          } else {
            tickers = coin.symbol;
          }
        } else if (preferredCoins.length > 0) {
          if (isForex) {
            // Extract base currencies from all pairs
            tickers = preferredCoins.map(sym => normalizeMarketSymbol(sym, { isForex: true })).join(',');
          } else if (!isStock) {
            tickers = preferredCoins.map(sym => normalizeMarketSymbol(sym, { isCrypto: true })).join(',');
          } else {
            tickers = preferredCoins.join(',');
          }
        }

        const fetchSentimentNews = async (endpoint) => {
          const response = await apiService.makeRequest(
            endpoint,
            { method: 'GET' },
            '/api'
          );
          return response?.success && Array.isArray(response.items)
            ? mapSentimentItems(response.items)
            : [];
        };

        const fetchCurrentNews = async () => {
          const currentNews = await apiService.makeRequest('/news/current', { method: 'GET' });
          if (currentNews?.success && Array.isArray(currentNews.message)) {
            return mapCurrentNewsItems(currentNews.message);
          }
          return [];
        };

        const cachedNews = readCachedNews();
        let messageNews = [];
        let tickerNews = [];
        let generalNews = [];
        let currentNews = [];
        let successfulSources = 0;
        let failedSources = 0;

        if (messageAssetParams) {
          try {
            const messageFeed = await messageIntelligenceService.getNewsFeed({
              ...messageAssetParams,
              limit: 30,
            });
            successfulSources += 1;
            if (Array.isArray(messageFeed?.items) && messageFeed.items.length > 0) {
              messageNews = mapMessageNewsItems(messageFeed.items);
              console.log('[NewsSection] Message Intelligence asset feed fetched:', messageNews.length, 'articles');
            }
          } catch (err) {
            failedSources += 1;
            console.warn('[NewsSection] Message Intelligence feed unavailable; trying stored news routes.', err);
          }
        }

        // Keep the older ticker-specific ingestion sources in the mix instead of
        // hiding them whenever Message Intelligence returns only a few articles.
        if (tickers) {
          try {
            tickerNews = await fetchSentimentNews(
              `/news/sentiment?tickers=${tickers}&limit=100&sort=LATEST&market=${marketType}`
            );
            successfulSources += 1;
          } catch (err) {
            failedSources += 1;
            console.warn('[NewsSection] Ticker news unavailable; continuing with broader news sources.', err);
          }
          console.log(`[NewsSection] ${marketType} ticker news fetched:`, tickerNews.length, 'articles');
        }

        newsData = mergeUniqueNewsItems(messageNews, tickerNews);

        // Backfill with the broader stored-news routes when asset-specific coverage
        // is too thin, so the Dashboard still exposes the older ingestion sources.
        if (newsData.length < 8 || countUniqueSources(newsData) < 4) {
          try {
            generalNews = await fetchSentimentNews('/news/sentiment?limit=100&sort=LATEST');
            successfulSources += 1;
          } catch (err) {
            failedSources += 1;
            console.warn('[NewsSection] General sentiment news unavailable; trying current news fallback.', err);
          }
          console.log('[NewsSection] General sentiment supplement fetched:', generalNews.length, 'articles');
          newsData = mergeUniqueNewsItems(newsData, generalNews);
        }

        if (newsData.length < 8 || countUniqueSources(newsData) < 4) {
          try {
            currentNews = await fetchCurrentNews();
            successfulSources += 1;
          } catch (err) {
            failedSources += 1;
            console.warn('[NewsSection] Current news fallback unavailable.', err);
          }
          console.log('[NewsSection] Current news fallback fetched:', currentNews.length, 'articles');
          newsData = mergeUniqueNewsItems(newsData, currentNews);
        }

        const uniqueNews = mergeUniqueNewsItems(newsData);

        if (isMounted) {
          const finalNews = uniqueNews.length > 0 ? uniqueNews : (cachedNews || []);
          if (uniqueNews.length > 0) {
            persistNews(uniqueNews);
          }
          if (finalNews.length === 0 && successfulSources === 0 && failedSources > 0) {
            setNews(buildFallbackNewsItems({ coin, preferredCoins, isStock, isForex }));
            setUsingFallbackNews(true);
            setError(null);
            setLoading(false);
            return;
          }
          setNews(finalNews);
          setError(null);
          setUsingFallbackNews(false);
          setLoading(false);
          console.log('[NewsSection] Final news set:', finalNews.length, 'articles');
        }
      } catch (err) {
        console.error('Error fetching news:', err);
        if (isMounted) {
          const cachedNews = readCachedNews();
          if (cachedNews && cachedNews.length > 0) {
            setNews(cachedNews);
            setError(null);
            setUsingFallbackNews(false);
          } else {
            setNews(buildFallbackNewsItems({ coin, preferredCoins, isStock, isForex }));
            setUsingFallbackNews(true);
            setError(null);
          }
          setLoading(false);
        }
      }
    };

    fetchNews();

    return () => { isMounted = false; };
  }, [cacheKey, coin, preferredCoins, isStock, isForex, marketType]);

  useEffect(() => {
    let isMounted = true;

    const fetchSummary = async () => {
      try {
        const messageAssetParams = buildMessageAssetParams();

        if (messageAssetParams) {
          const messageSummary = await messageIntelligenceService.getNewsSummary(messageAssetParams);
          const assetSentiment = messageSummary?.summary?.asset_sentiment;
          if (!isMounted) return;
          if (assetSentiment && assetSentiment.average_sentiment !== null && assetSentiment.average_sentiment !== undefined) {
            setSummary({
              averageScore: Number(assetSentiment.average_sentiment),
              totalItems: assetSentiment.matched_articles || assetSentiment.article_count || 0,
            });
            return;
          }
        }

        const response = await apiService.makeRequest(
          `/news/sentiment/summary?market=${marketType}&window_hours=24&limit=1000`,
          { method: 'GET' },
          '/api'
        );

        if (!isMounted) return;

        if (response?.success && response.average_sentiment_score !== undefined) {
          setSummary({
            averageScore: Number(response.average_sentiment_score),
            totalItems: response.total_articles || response.count || 0,
          });
        } else {
          setSummary(null);
        }
      } catch {
        if (isMounted) {
          setSummary(null);
        }
      }
    };

    fetchSummary();

    return () => {
      isMounted = false;
    };
  }, [coin?.category, coin?.name, coin?.symbol, isForex, isStock, marketType]);

  useEffect(() => {
    const sortByTimeDesc = (arr) => arr.slice().sort((a, b) => new Date(b.time) - new Date(a.time));
    let rn = [];
    let gn = [];
    if (coin?.symbol) {
      rn = sortByTimeDesc(news.filter(item => isRelatedToCoin(item, coin)));
      gn = sortByTimeDesc(news.filter(item => !isRelatedToCoin(item, coin)));
    } else if (preferredCoins.length > 0) {
      rn = sortByTimeDesc(news.filter(isRelatedToAnyPreferred));
      gn = sortByTimeDesc(news.filter(item => !isRelatedToAnyPreferred(item)));
    } else {
      rn = [];
      gn = sortByTimeDesc(news);
    }
    const maxRelated = Math.max(1, Math.ceil(rn.length / PAGE_SIZE));
    const maxGeneral = Math.max(1, Math.ceil(gn.length / PAGE_SIZE));
    setRelatedPage(prev => Math.min(Math.max(prev, 1), maxRelated));
    setGeneralPage(prev => Math.min(Math.max(prev, 1), maxGeneral));
    setRelatedInput(prev => String(Math.min(Math.max(parseInt(prev || '1', 10) || 1, 1), maxRelated)));
    setGeneralInput(prev => String(Math.min(Math.max(parseInt(prev || '1', 10) || 1, 1), maxGeneral)));
  }, [news, coin, preferredCoins]);

  useEffect(() => {
    setRelatedPage(1);
    setGeneralPage(1);
    setRelatedInput('1');
    setGeneralInput('1');
  }, [coin, preferredCoins]);

  useEffect(() => {
    if (mode === 'related') {
      setRelatedPage(1);
      setRelatedInput('1');
    } else {
      setGeneralPage(1);
      setGeneralInput('1');
    }
  }, [mode]);

  const getRelativeTime = (isoString) => {
    if (!isoString) return '';

    // Handle Alpha Vantage format: "20251030T183851"
    let dateStr = isoString;
    if (/^\d{8}T\d{6}$/.test(isoString)) {
      // Convert "20251030T183851" to "2025-10-30T18:38:51"
      dateStr = `${isoString.slice(0, 4)}-${isoString.slice(4, 6)}-${isoString.slice(6, 8)}T${isoString.slice(9, 11)}:${isoString.slice(11, 13)}:${isoString.slice(13, 15)}`;
    }

    const now = new Date();
    const postDate = new Date(dateStr);
    const diffMs = now - postDate;
    const diffSec = Math.floor(diffMs / 1000);
    if (diffSec < 60) return 'just now';
    const diffMin = Math.floor(diffSec / 60);
    if (diffMin < 60) return `${diffMin}m ago`;
    const diffHr = Math.floor(diffMin / 60);
    if (diffHr < 24) return `${diffHr}h ago`;
    const diffDay = Math.floor(diffHr / 24);
    if (diffDay < 30) return `${diffDay}d ago`;
    const diffMonth = Math.floor(diffDay / 30);
    if (diffMonth < 12) return `${diffMonth}mo ago`;
    const diffYear = Math.floor(diffMonth / 12);
    return `${diffYear}y ago`;
  };

  const getFirstWords = (text, wordCount = 6) => {
    if (!text) return '';
    const words = text.split(' ');
    if (words.length <= wordCount) return text;
    return words.slice(0, wordCount).join(' ') + '...';
  };

  const truncateText = (text, maxChars = 180) => {
    if (!text) return '';
    const normalizedText = text.replace(/\s+/g, ' ').trim();
    if (normalizedText.length <= maxChars) return normalizedText;
    return `${normalizedText.slice(0, maxChars).trimEnd()}...`;
  };

  const isRelatedToCoin = (item, coinObj) => {
    if (!coinObj) return false;

    // Check ticker_sentiments first (works for all market types: crypto, stock, forex)
    if (item.tickerSentiments && Array.isArray(item.tickerSentiments)) {
      const symbol = coinObj.symbol?.toUpperCase();
      if (symbol) {
        return item.tickerSentiments.some(ts => {
          const ticker = ts.ticker?.toUpperCase() || '';
          
          // For forex: match "FOREX:EUR" with "EUR/USD" or "EUR"
          if (isForex && ticker.startsWith('FOREX:')) {
            const tickerCurrency = ticker.replace('FOREX:', '');
            const baseCurrency = normalizeMarketSymbol(symbol, { isForex: true });
            return tickerCurrency === baseCurrency || symbol.replace('/', '').startsWith(tickerCurrency);
          }
          
          // For crypto: match "CRYPTO:BTC" with "BTC" or "BTCUSD"
          if (!isStock && !isForex && ticker.startsWith('CRYPTO:')) {
            const cryptoSymbol = ticker.replace('CRYPTO:', '');
            const baseCrypto = normalizeMarketSymbol(symbol, { isCrypto: true });
            return cryptoSymbol === symbol || cryptoSymbol === baseCrypto;
          }
          
          // For stock or exact match: direct comparison
          return ticker === symbol;
        });
      }
    }

    // Fallback to headline/source matching if ticker_sentiments not available
    const termsToMatch = [];
    if (coinObj.symbol) termsToMatch.push(coinObj.symbol.toUpperCase());
    if (coinObj.name) termsToMatch.push(coinObj.name.toLowerCase());
    if (termsToMatch.length === 0) return false;
    const regex = new RegExp(`(^|[^a-zA-Z0-9])(${termsToMatch.join('|')})([^a-zA-Z0-9]|$)`, 'i');
    return regex.test(item.headline) || regex.test(item.source);
  };

  const isRelatedToAnyPreferred = (item) => {
    return preferredCoins.some(symbol => isRelatedToCoin(item, { symbol }));
  };

  let relatedNews = [];
  let generalNews = [];

  if (coin?.symbol) {
    relatedNews = news.filter(item => isRelatedToCoin(item, coin));
    generalNews = news.filter(item => !isRelatedToCoin(item, coin));
    console.log('[NewsSection] Filtered by coin:', { 
      coinSymbol: coin.symbol, 
      totalNews: news.length,
      relatedCount: relatedNews.length, 
      generalCount: generalNews.length 
    });
  } else if (preferredCoins.length > 0) {
    relatedNews = news.filter(isRelatedToAnyPreferred);
    generalNews = news.filter(item => !isRelatedToAnyPreferred(item));
    console.log('[NewsSection] Filtered by preferred coins:', { 
      preferredCoins,
      totalNews: news.length,
      relatedCount: relatedNews.length, 
      generalCount: generalNews.length 
    });
  } else {
    generalNews = news;
  }

  const sortByTimeDesc = arr => arr.slice().sort((a, b) => new Date(b.time) - new Date(a.time));
  relatedNews = sortByTimeDesc(relatedNews);
  generalNews = sortByTimeDesc(generalNews);
  // Demo users only section: 
  if (userMode === "demo") {
    if (relatedNews.length > 6) {
      relatedNews = relatedNews.slice(0, 6);

    }
    if (generalNews.length > 6) {
      generalNews = generalNews.slice(0, 6);
    }
  }
  const hasMoreRelated = userMode === "demo" && relatedNews.length >= 6;
  const hasMoreGeneral = userMode === "demo" && generalNews.length >= 6;

  useEffect(() => {
    if (mode === 'related' && relatedNews.length === 0 && generalNews.length > 0) {
      setMode('general');
    }
  }, [mode, relatedNews.length, generalNews.length]);

  //
  const relatedTotalPages = Math.max(1, Math.ceil(relatedNews.length / PAGE_SIZE));
  const generalTotalPages = Math.max(1, Math.ceil(generalNews.length / PAGE_SIZE));

  const displayRelatedNews = relatedNews.slice((relatedPage - 1) * PAGE_SIZE, relatedPage * PAGE_SIZE);
  const displayGeneralNews = generalNews.slice((generalPage - 1) * PAGE_SIZE, generalPage * PAGE_SIZE);

  const toggleExpand = (idx) => {
    setExpandedNews(prev => ({ ...prev, [idx]: !prev[idx] }));
  };

  const renderNewsItem = (n, i, isRelevant = false, keyPrefix = '', locked = false) => {
    const isLongSource = n.source && n.source.split(' ').length > 6;
    const key = `${keyPrefix}${i}`;
    const headline = (n.headline || '').replace(/\s+/g, ' ').trim();
    const summaryText = (n.summary || '').replace(/\s+/g, ' ').trim();
    const previewHeadline = truncateText(headline, 100);
    const previewSummary = truncateText(summaryText, 180);
    const hasExpandableContent = isLongSource || headline.length > 100 || summaryText.length > 180;

    // Map all sentiment labels to positive/negative/neutral and set color
    const mapSentiment = (sentiment) => {
      if (!sentiment) return { label: '', color: '' };
      const label = sentiment.toLowerCase();
      if (label.includes('bullish') || label === 'positive') {
        return { label: 'Positive', color: 'bg-green-500' };
      }
      if (label.includes('bearish') || label === 'negative') {
        return { label: 'Negative', color: 'bg-red-500' };
      }
      // 其它都归为 neutral
      return { label: 'Neutral', color: 'bg-orange-400' };
    };

    // Format authors array
    const formatAuthors = (authors) => {
      if (!authors || !Array.isArray(authors) || authors.length === 0) return '';
      // Filter out URLs and join with comma
      const authorNames = authors.filter(a => a && !a.startsWith('http'));
      return authorNames.length > 0 ? authorNames.join(', ') : '';
    };

    return (

        <div
          key={key}
          className={[
            "pb-3 mb-3 border-b border-border last:border-b-0 last:mb-0 last:pb-0",
            locked ? "relative overflow-hidden rounded-lg" : ""
          ].join(" ")}
        >
          {/* Blurred/dimmed content */}
          <div className={locked ? "pointer-events-none select-none blur-sm opacity-40" : ""}>
            <div className="flex items-start gap-2 mb-2 flex-wrap">
              <div className="flex items-center gap-2 flex-1 min-w-0">
                <span className="text-sm font-semibold text-primary truncate" title={n.source}>
                  Source: {expandedNews[key] || !isLongSource ? n.source : getFirstWords(n.source, 6)}
                </span>
              </div>
              <div className="flex items-center gap-2 flex-shrink-0">
                <Clock className="h-3 w-3 text-muted-foreground" />
                <span className="text-xs text-muted-foreground whitespace-nowrap">
                  {getRelativeTime(n.time)}
                </span>
                {isRelevant && (
                  <span className="text-xs font-semibold px-2 py-0.5 rounded-md whitespace-nowrap bg-green-500/20 text-green-600 dark:text-green-400">
                    Relevant
                  </span>
                )}
                {n.sentiment && (() => {
                  const mapped = mapSentiment(n.sentiment);
                  return (
                    <span className={`px-2 py-0.5 rounded-md text-xs font-semibold text-white ${mapped.color}`}>
                      {mapped.label}
                    </span>
                  );
                })()}
              </div>
            </div>

            {n.authors && formatAuthors(n.authors) && (
              <div className="text-xs text-muted-foreground mb-1">
                By {formatAuthors(n.authors)}
              </div>
            )}

            <div className="inline-flex gap-x-2 text-sm font-medium text-foreground leading-relaxed items-start">
              <Newspaper className="h-4 w-4 text-primary flex-shrink-0 mt-0.5" />
              {/* Disable link if locked */}
              {!locked && n.url ? (
                <a href={n.url} target="_blank" rel="noopener noreferrer" className="text-primary hover:underline inline-flex items-start gap-1 break-words">
                  {expandedNews[key] ? headline : previewHeadline}
                </a>
              ) : (
                <span className="text-primary break-words">
                  {expandedNews[key] ? headline : previewHeadline}
                </span>
              )}
            </div>

            {summaryText && (
              <div className="text-xs text-muted-foreground leading-relaxed mt-1 break-words">
                {expandedNews[key] ? summaryText : previewSummary}
              </div>
            )}

            {hasExpandableContent && (
              <button
                type="button"
                onClick={() => toggleExpand(key)}
                className="text-xs text-primary/70 hover:text-primary mt-1 focus:outline-none"
              >
                {expandedNews[key] ? 'Show less ▲' : 'Show more ▼'}
              </button>
            )}
          </div>

          {/* Overlay message */}
          {locked && (
            <div className="absolute inset-0 flex items-center justify-center">
              <div className="mx-3 rounded-lg border border-border bg-background/90 px-4 py-3 text-center shadow-sm">
                <div className="text-sm font-semibold text-foreground">
                  🔒 Additional news is available to Premium Only
                </div>
                <div className="text-xs text-muted-foreground mt-1">
                  Upgrade to unlock the full feed.
                </div>
              </div>
            </div>
          )}
        </div>
);

  };

  const Pagination = ({ current, total, onChange, inputValue, setInput, totalItems }) => {

    const goPrev = () => onChange(Math.max(1, current - 1));
    const goNext = () => onChange(Math.min(total, current + 1));
    const commitInput = (raw) => {
      const n = parseInt(raw, 10);
      if (!Number.isFinite(n)) return;
      const clamped = Math.min(Math.max(n, 1), total);
      setInput(String(clamped));
      onChange(clamped);
    };
    return (
      <div className="flex items-center flex-wrap gap-2 text-xs mt-4">
        <button
          type="button"
          aria-label="Previous page"
          className="px-2 py-1 rounded border border-border disabled:opacity-50"
          onClick={goPrev}
          disabled={current <= 1}
        >Prev</button>
        <div className="flex items-center gap-1">
          <span>Page</span>
          <input
            type="number"
            min={1}
            max={total}
            value={inputValue}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter') commitInput(e.currentTarget.value); }}
            onBlur={(e) => commitInput(e.currentTarget.value)}
            className="w-16 px-2 py-1 rounded border border-border bg-background"
          />
          <span>/ {total}</span>
        </div>
        <span className="text-muted-foreground ml-1">
          Showing {Math.min((current - 1) * PAGE_SIZE + 1, totalItems)} – {Math.min(current * PAGE_SIZE, totalItems)}
        </span>
        <button
          type="button"
          aria-label="Next page"
          className="px-2 py-1 rounded border border-border disabled:opacity-50"
          onClick={goNext}
          disabled={current >= total}
        >Next</button>
      </div>
    );
  };

  const getScoreMeta = (score) => {
    if (score > 0.15) {
      return {
        label: 'Positive',
        className: 'bg-green-500/15 text-green-600 dark:text-green-400',
      };
    }
    if (score < -0.15) {
      return {
        label: 'Negative',
        className: 'bg-red-500/15 text-red-600 dark:text-red-400',
      };
    }
    return {
      label: 'Neutral',
      className: 'bg-orange-400/15 text-orange-600 dark:text-orange-300',
    };
  };

  const scoreMeta = summary ? getScoreMeta(summary.averageScore) : null;

  const ModeToggle = () => {
    const isRelated = mode === 'related';
    return (
      <div className="flex items-center">
        <div className="relative inline-flex h-9 rounded-full border border-border bg-background/60 p-1 select-none">
          {/* moving indicator */}
          <div
            className="absolute top-1 bottom-1 w-1/2 rounded-full bg-accent/40 transition-transform"
            style={{ transform: `translateX(${isRelated ? '0%' : '100%'})` }}
          />
          <button
            type="button"
            onClick={() => setMode('related')}
            className={`relative z-10 px-4 py-1 text-xs font-medium rounded-full ${isRelated ? 'text-foreground' : 'text-muted-foreground hover:text-foreground'}`}
          >
            Related
          </button>
          <button
            type="button"
            onClick={() => setMode('general')}
            className={`relative z-10 px-4 py-1 text-xs font-medium rounded-full ${!isRelated ? 'text-foreground' : 'text-muted-foreground hover:text-foreground'}`}
          >
            General
          </button>
        </div>
      </div>
    );
  };
  const DemoLockedNotice = () => (
    <div className="mt-4 pt-4 border-t border-border text-xs text-muted-foreground text-center">
      <span className="font-semibold">Demo version</span> — additional news is locked.
      <br />
      Upgrade to access extended coverage and deeper sentiment analysis.
    </div>
  );
  return (
    <>
      <div>
        <div className="flex items-center justify-between pb-4 border-b border-border">
          <div className="flex items-center gap-2">
            <Newspaper className="h-4 w-4 text-foreground" />
            <h3 className="text-base font-bold text-foreground">News</h3>
          </div>
          <ModeToggle />
        </div>

        {summary && scoreMeta && (
          <div className="mt-4 flex items-center justify-between gap-3 rounded-xl border border-border bg-muted/30 px-4 py-3">
            <div>
              <div className="text-[11px] font-semibold uppercase tracking-[0.18em] text-muted-foreground">
                Total Score
              </div>
              <div className="mt-1 text-xl font-bold text-foreground">
                {summary.averageScore.toFixed(4)}
              </div>
            </div>
            <div className="text-right">
              <span className={`inline-flex rounded-full px-2.5 py-1 text-xs font-semibold ${scoreMeta.className}`}>
                {scoreMeta.label}
              </span>
              <div className="mt-1 text-xs text-muted-foreground">
                {summary.totalItems} articles
              </div>
            </div>
          </div>
        )}

        {usingFallbackNews && (
          <div className="mt-4 rounded-xl border border-cyan-400/30 bg-cyan-400/10 p-3 text-xs text-cyan-50/75">
            News APIs are unavailable, so this section is showing demo fallback items. These are not live market data and not investment advice.
          </div>
        )}

        {loading ? (
          <div className="mt-4 flex items-center gap-2 text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" />
            <span>Loading news...</span>
          </div>
        ) : error ? (
          <div className="mt-4 text-red-500">{error}</div>
        ) : news.length === 0 ? (
          <div className="mt-4 text-muted-foreground">No news found.</div>
        ) : (
          <div className="mt-4 space-y-4">
            {mode === 'related' ? (
              <div>
                {relatedNews.length === 0 ? (
                  <div className="text-muted-foreground">No news found.</div>
                ) : (
                  <>
                    {displayRelatedNews.map((n, i) => {

                      const locked = userMode === "demo" && hasMoreRelated &&  i + (relatedPage - 1) * PAGE_SIZE === 5;
                      return renderNewsItem(n, i + (relatedPage - 1) * PAGE_SIZE, true, 'related-', locked);
                    }
                      
                      )}
                    <Pagination
                      current={relatedPage}
                      total={relatedTotalPages}
                      onChange={setRelatedPage}
                      inputValue={relatedInput}
                      setInput={setRelatedInput}
                      totalItems={relatedNews.length}
                    />
                  </>
                )}
              </div>
            ) : (
              <div>
                {generalNews.length === 0 ? (
                  <div className="text-muted-foreground">No news found.</div>
                ) : (
                  <>
                    {displayGeneralNews.map((n, i) => renderNewsItem(n, i + (generalPage - 1) * PAGE_SIZE, false, 'general-'))}
                    <Pagination
                      current={generalPage}
                      total={generalTotalPages}
                      onChange={setGeneralPage}
                      inputValue={generalInput}
                      setInput={setGeneralInput}
                      totalItems={generalNews.length}
                    />
                    {hasMoreGeneral && <DemoLockedNotice />}
                  </>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    </>
  );
}
