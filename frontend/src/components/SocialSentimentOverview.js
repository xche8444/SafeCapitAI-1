import React, { useEffect, useState } from 'react';
import { motion as Motion } from 'framer-motion';
import { TrendingUp, TrendingDown, Minus, MessageSquare, Calendar, BarChart3 } from 'lucide-react';
import { apiService } from '../services/api';

/**
 * SocialSentimentOverview Component
 *
 * Displays asset-specific, cross-platform social sentiment.
 * Uses the Social Signal Engine rather than the legacy market-wide Reddit summary.
 */
export default function SocialSentimentOverview({ asset, windowHours = 24, compact = false }) {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [summary, setSummary] = useState(null);
  const [retryCount, setRetryCount] = useState(0);

  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 60000);

    const fetchSocialSentiment = async () => {
      setLoading(true);
      setError(null);
      setSummary(null);

      try {
        const ticker = asset?.ticker || asset?.symbol || 'MARKET';
        const assetType = asset?.category || asset?.asset_type || 'market';
        const displayName = asset?.name || asset?.display_name || ticker;
        const query = new URLSearchParams({
          asset: ticker,
          asset_type: assetType,
          display_name: displayName,
          lookback_hours: String(Math.max(6, windowHours)),
        });

        const response = await apiService.makeRequest(
          `/messages/social/summary?${query.toString()}`,
          { method: 'GET', signal: controller.signal },
          '/api'
        );
        clearTimeout(timeout);

        if (!active) return;

        if (response?.success) {
          setSummary(response);
        } else {
          const reason = response?.error || response?.message || `No social sentiment data available for ${displayName}`;
          setError(reason);
        }
      } catch (err) {
        if (!active) return;
        const message = err.name === 'AbortError'
          ? 'Social sentiment request timed out'
          : `Unable to load social sentiment data: ${err.message}`;
        setError(message);
      } finally {
        clearTimeout(timeout);
        if (active) setLoading(false);
      }
    };

    fetchSocialSentiment();
    return () => {
      active = false;
      clearTimeout(timeout);
      controller.abort();
    };
  }, [
    asset?.asset_type,
    asset?.category,
    asset?.display_name,
    asset?.name,
    asset?.symbol,
    asset?.ticker,
    retryCount,
    windowHours,
  ]);

  if (loading) {
    return (
      <div className="bg-card border border-border rounded-xl p-6">
        <div className="flex items-center justify-center h-32">
          <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-primary"></div>
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="bg-card border border-border rounded-xl p-6">
        <div className="flex items-center gap-2 mb-4">
          <MessageSquare className="h-5 w-5 text-primary" />
          <h3 className="text-lg font-bold text-foreground">
            {asset?.name || asset?.display_name || asset?.ticker || asset?.symbol || 'Market'} Social Sentiment
          </h3>
        </div>
        <div className="text-center text-muted-foreground py-8">
          <p className="text-sm">{error}</p>
          <p className="text-xs mt-2 opacity-70">
            Window: {windowHours}h
          </p>
          <button
            type="button"
            onClick={() => setRetryCount((count) => count + 1)}
            className="mt-4 px-4 py-2 bg-primary text-primary-foreground rounded-lg text-sm hover:bg-primary/90"
          >
            Retry
          </button>
        </div>
      </div>
    );
  }

  if (!summary) {
    return null;
  }

  const {
    average_sentiment: averageSentiment,
    sentiment_label: sentimentLabel,
    matched_articles: matchedArticles = 0,
  } = summary.summary?.asset_sentiment || {};
  const moduleInsights = summary.summary?.module_insights || {};
  const topPlatforms = moduleInsights.top_platforms || [];
  const sourceBreakdown = summary.coverage?.source_breakdown || [];
  const averageSentimentScore = averageSentiment !== null
    && averageSentiment !== undefined
    && Number.isFinite(Number(averageSentiment))
    ? Number(averageSentiment)
    : null;
  const dominantSentiment = averageSentimentScore === null
    ? 'Insufficient data'
    : sentimentLabel === 'positive'
      ? 'Bullish'
      : sentimentLabel === 'negative'
        ? 'Bearish'
        : 'Neutral';

  const getSentimentConfig = (label) => {
    const configs = {
      'Bullish': { color: 'text-green-500', bgColor: 'bg-green-500/10', icon: TrendingUp },
      'Somewhat Bullish': { color: 'text-green-400', bgColor: 'bg-green-400/10', icon: TrendingUp },
      'Neutral': { color: 'text-yellow-500', bgColor: 'bg-yellow-500/10', icon: Minus },
      'Somewhat Bearish': { color: 'text-red-400', bgColor: 'bg-red-400/10', icon: TrendingDown },
      'Bearish': { color: 'text-red-500', bgColor: 'bg-red-500/10', icon: TrendingDown },
    };
    return configs[label] || configs['Neutral'];
  };

  const config = getSentimentConfig(dominantSentiment);
  const Icon = config.icon;
  const assetName = summary.asset?.display_name || asset?.name || asset?.ticker || 'Market';

  return (
    <Motion.div
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.5 }}
      className="bg-card border border-border rounded-xl p-6"
    >
      <div className="flex items-center justify-between mb-6">
        <div className="flex items-center gap-2">
          <MessageSquare className="h-5 w-5 text-primary" />
          <h3 className="text-lg font-bold text-foreground">
            {assetName} Social Sentiment
          </h3>
        </div>
        <div className="flex items-center gap-2 text-xs text-muted-foreground">
          <Calendar className="h-3 w-3" />
          <span>Last {windowHours}h</span>
        </div>
      </div>

      <div className={`grid grid-cols-1 gap-4 mb-6 ${compact ? '' : 'md:grid-cols-3'}`}>
        <div className={`${config.bgColor} rounded-lg p-4`}>
          <div className="flex items-center gap-2 mb-2">
            <Icon className={`h-5 w-5 ${config.color}`} />
            <span className="text-xs text-muted-foreground">Dominant</span>
          </div>
          <div className={`text-2xl font-bold ${config.color}`}>
            {dominantSentiment}
          </div>
        </div>

        <div className="bg-secondary/50 rounded-lg p-4">
          <div className="flex items-center gap-2 mb-2">
            <BarChart3 className="h-5 w-5 text-blue-500" />
            <span className="text-xs text-muted-foreground">Average Score</span>
          </div>
          <div className="text-2xl font-bold text-foreground">
            {averageSentimentScore !== null
              ? averageSentimentScore.toFixed(4)
              : 'N/A'}
          </div>
          <div className="text-xs text-muted-foreground mt-1">
            {averageSentimentScore === null
              ? 'No asset-specific score'
              : averageSentimentScore >= 0.15
              ? 'Bullish'
              : averageSentimentScore <= -0.15
              ? 'Bearish'
              : 'Neutral'}
          </div>
        </div>

        <div className="bg-secondary/50 rounded-lg p-4">
          <div className="flex items-center gap-2 mb-2">
            <MessageSquare className="h-5 w-5 text-purple-500" />
            <span className="text-xs text-muted-foreground">Posts</span>
          </div>
          <div className="text-2xl font-bold text-foreground">
            {moduleInsights.post_volume || matchedArticles || 0}
          </div>
          <div className="text-xs text-muted-foreground mt-1">
            {matchedArticles || 0} matched clusters
          </div>
        </div>
      </div>

      <div className="space-y-3">
        <div className="text-sm font-semibold text-foreground mb-2">
          Source Coverage
        </div>

        <div className="flex flex-wrap gap-2">
          {topPlatforms.map(({ platform, count }) => (
            <span
              key={platform}
              className="rounded-full bg-secondary px-3 py-1.5 text-xs font-semibold text-secondary-foreground"
            >
              {platform} ({count})
            </span>
          ))}
          {topPlatforms.length === 0 && sourceBreakdown.map(({ source, article_count: count }) => (
            <span
              key={source}
              className="rounded-full bg-secondary px-3 py-1.5 text-xs font-semibold text-secondary-foreground"
            >
              {source} ({count})
            </span>
          ))}
          {topPlatforms.length === 0 && sourceBreakdown.length === 0 && (
            <span className="text-xs text-muted-foreground">
              No source produced enough asset-specific evidence in this window.
            </span>
          )}
        </div>
        <p className="text-xs leading-5 text-muted-foreground">
          Results are filtered for {assetName} and may combine Reddit, YouTube, Google Trends,
          and other configured free social feeds. Missing coverage is shown as unavailable,
          not replaced with a fixed score.
        </p>
      </div>
    </Motion.div>
  );
}
