import React from 'react';
import { Newspaper, ExternalLink, Clock3, TrendingUp, TrendingDown, Minus } from 'lucide-react';

const formatRelativeTime = (value) => {
  if (!value) return 'Unknown time';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return 'Unknown time';
  const diffMs = Date.now() - date.getTime();
  const diffHours = Math.floor(diffMs / (1000 * 60 * 60));
  if (diffHours < 1) return 'Just now';
  if (diffHours < 24) return `${diffHours}h ago`;
  const diffDays = Math.floor(diffHours / 24);
  if (diffDays < 30) return `${diffDays}d ago`;
  return date.toLocaleDateString();
};

const formatPercent = (value) => {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return null;
  const numeric = Number(value) * 100;
  return `${numeric > 0 ? '+' : ''}${numeric.toFixed(2)}%`;
};

const formatImpactScore = (value) => {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return null;
  const numeric = Number(value);
  return `${numeric > 0 ? '+' : ''}${numeric.toFixed(2)}`;
};

const formatMovePercent = (value) => {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return null;
  const numeric = Number(value);
  return `${numeric > 0 ? '+' : ''}${numeric.toFixed(2)}%`;
};

const formatMoveRange = (low, high) => {
  const formattedLow = formatMovePercent(low);
  const formattedHigh = formatMovePercent(high);
  if (!formattedLow || !formattedHigh) return null;
  return `${formattedLow} to ${formattedHigh}`;
};

const describeMoveHorizon = (item, selectedAssetType = null) => {
  const horizon = item.prediction_horizon_label || item.observed_move_horizon_label;
  if (horizon) return horizon;
  const effectiveAssetType = (selectedAssetType || item.asset_type || '').toLowerCase();
  return effectiveAssetType === 'stock' ? 'next trading day close' : 'rolling 24h';
};

const getImpactTone = (item) => {
  const impactValue = item.signed_raw ?? item.impact ?? null;
  if (impactValue === null || impactValue === undefined || Number.isNaN(Number(impactValue))) {
    return {
      label: 'Scoring in progress',
      detail: 'Impact score is still being prepared',
      score: null,
      className: 'bg-slate-500/10 text-slate-300',
      icon: Minus,
    };
  }

  const numeric = Number(impactValue);
  if (numeric >= 12) {
    return {
      label: 'Strong positive signal',
      detail: 'News flow looks supportive for this asset',
      score: formatImpactScore(numeric),
      className: 'bg-emerald-500/10 text-emerald-400',
      icon: TrendingUp,
    };
  }
  if (numeric >= 5) {
    return {
      label: 'Positive tilt',
      detail: 'Momentum leans positive if follow-through appears',
      score: formatImpactScore(numeric),
      className: 'bg-emerald-500/10 text-emerald-400',
      icon: TrendingUp,
    };
  }
  if (numeric >= 1.5) {
    return {
      label: 'Slight positive tilt',
      detail: 'Worth monitoring for confirmation',
      score: formatImpactScore(numeric),
      className: 'bg-green-500/10 text-green-400',
      icon: TrendingUp,
    };
  }
  if (numeric <= -12) {
    return {
      label: 'Strong negative signal',
      detail: 'News flow looks damaging for this asset',
      score: formatImpactScore(numeric),
      className: 'bg-red-500/10 text-red-400',
      icon: TrendingDown,
    };
  }
  if (numeric <= -5) {
    return {
      label: 'Negative tilt',
      detail: 'Pressure looks negative if selling follows through',
      score: formatImpactScore(numeric),
      className: 'bg-red-500/10 text-red-400',
      icon: TrendingDown,
    };
  }
  if (numeric <= -1.5) {
    return {
      label: 'Slight negative tilt',
      detail: 'Worth monitoring for downside confirmation',
      score: formatImpactScore(numeric),
      className: 'bg-orange-500/10 text-orange-300',
      icon: TrendingDown,
    };
  }
  return {
    label: 'Watch for follow-through',
    detail: 'The signal is weak, so price reaction matters more',
    score: formatImpactScore(numeric),
    className: 'bg-amber-500/10 text-amber-300',
    icon: Minus,
  };
};

const getReactionText = (item, selectedAssetType = null) => {
  const effectiveAssetType = (selectedAssetType || item.asset_type || '').toLowerCase();
  const horizonLabel = describeMoveHorizon(item, selectedAssetType);
  const predictedLabel = horizonLabel === 'next trading day close' ? 'Predicted next-close move' : 'Predicted 24h move';
  const observedLabel = horizonLabel === 'next trading day close' ? 'Observed next-close move' : 'Observed 24h move';
  const expected = formatMovePercent(item.expected_next_day_move);
  const observed = formatPercent(item.ret_24h);
  const range = formatMoveRange(item.predicted_move_interval_low, item.predicted_move_interval_high);
  if (expected && observed && range) return `${predictedLabel} ${expected} | Range ${range} | ${observedLabel} ${observed}`;
  if (expected && observed) return `${predictedLabel} ${expected} | ${observedLabel} ${observed}`;
  if (expected && range) return `${predictedLabel} ${expected} | Range ${range}`;
  if (expected) return `${predictedLabel} ${expected}`;
  if (observed) return `${observedLabel} ${observed}`;
  if (item.calibration_status === 'insufficient_history') {
    return effectiveAssetType === 'stock'
      ? 'Expected next-day move needs more stock history'
      : 'Expected next-day move needs more historical reactions';
  }
  if (item.calibration_status === 'pending') return 'Expected next-day move is still being prepared';
  if (item.price_response_status === 'pending') return 'Observed next-day move is still being labeled';
  if (item.price_response_status === 'unavailable') return 'Observed next-day move was unavailable';
  return 'Next-day reaction is still being prepared';
};

const formatConfidence = (value) => {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return 'Building';
  return `${Math.round(Number(value) * 100)}%`;
};

const moduleBadge = (module) => {
  if (module === 'government') return { label: 'Government', className: 'bg-amber-500/10 text-amber-200' };
  if (module === 'social') return { label: 'Social', className: 'bg-fuchsia-500/10 text-fuchsia-200' };
  return { label: 'News', className: 'bg-sky-500/10 text-sky-200' };
};

export default function MessageFeed({
  items = [],
  loading = false,
  buffering = false,
  emptyText = 'No messages available.',
  selectedAssetType = null,
  feedTitle = 'News Feed',
}) {
  if (loading) {
    return (
      <div className="rounded-2xl border border-border bg-card p-6 text-sm text-muted-foreground">
        Loading message feed...
      </div>
    );
  }

  if (!items.length) {
    return (
      <div className="rounded-2xl border border-border bg-card p-6 text-sm text-muted-foreground">
        {emptyText}
      </div>
    );
  }

  return (
    <div className="rounded-2xl border border-border bg-card">
      <div className="flex items-center gap-2 border-b border-border px-5 py-4">
        <Newspaper className="h-4 w-4 text-primary" />
        <h3 className="text-sm font-semibold text-foreground">{feedTitle}</h3>
        {buffering && (
          <span className="ml-auto inline-flex items-center gap-2 rounded-full bg-blue-500/10 px-2.5 py-1 text-[11px] font-semibold text-blue-300">
            <span className="h-2 w-2 animate-pulse rounded-full bg-blue-400" />
            Refreshing
          </span>
        )}
      </div>
      <div className="max-h-[720px] overflow-y-auto px-5 py-2">
        {items.map((item, index) => {
          const moduleMeta = item.module_metadata || {};
          const isSuppressed = item.display_status === 'suppressed';
          const isReviewOnly = item.scoring_status === 'not_scored_alias_match';
          const tone = isReviewOnly
            ? {
              label: 'Basic alias match only',
              detail: item.filter_reason || 'This article is shown for manual review and was not sent through the impact scoring pipeline.',
              score: null,
              className: 'bg-amber-500/10 text-amber-300',
              icon: Minus,
            }
            : isSuppressed
            ? {
              label: 'Filtered from the primary feed',
              detail: item.filter_reason || 'This article was kept for review but removed from the main matching set.',
              score: null,
              className: 'bg-slate-500/10 text-slate-300',
              icon: Minus,
            }
            : getImpactTone(item);
          const ToneIcon = tone.icon;
          const range = formatMoveRange(item.predicted_move_interval_low, item.predicted_move_interval_high);
          const intervalLevel = item.prediction_interval_confidence_level !== null
            && item.prediction_interval_confidence_level !== undefined
            && !Number.isNaN(Number(item.prediction_interval_confidence_level))
              ? `${Math.round(Number(item.prediction_interval_confidence_level) * 100)}% band`
              : null;
          const modulePill = moduleBadge(item.message_module);
          const href = typeof item.url === 'string' ? item.url.trim() : '';
          const isExternalHref = /^https?:\/\//i.test(href);
          return (
            <div key={`${item.canonical_url || item.url}-${index}`} className="border-b border-border py-4 last:border-b-0">
              <div className="mb-2 flex flex-wrap items-center gap-2">
                <span className={`rounded-full px-2.5 py-1 text-[11px] font-semibold ${modulePill.className}`}>
                  {modulePill.label}
                </span>
                <span className="rounded-full bg-secondary px-2.5 py-1 text-[11px] font-semibold text-secondary-foreground">
                  {item.source || 'Unknown source'}
                </span>
                {moduleMeta.institution_name ? (
                  <span className="rounded-full bg-blue-500/10 px-2.5 py-1 text-[11px] font-semibold text-blue-200">
                    {moduleMeta.institution_name}
                  </span>
                ) : null}
                {moduleMeta.platform ? (
                  <span className="rounded-full bg-blue-500/10 px-2.5 py-1 text-[11px] font-semibold text-blue-200">
                    {moduleMeta.platform}
                  </span>
                ) : null}
                {isSuppressed ? (
                  <span className="rounded-full bg-amber-500/10 px-2.5 py-1 text-[11px] font-semibold text-amber-300">
                    {isReviewOnly ? 'Unscored' : 'Review only'}
                  </span>
                ) : null}
                <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[11px] font-semibold ${tone.className}`}>
                  <ToneIcon className="h-3.5 w-3.5" />
                  {tone.score ? `Impact ${tone.score}` : tone.label}
                </span>
              </div>
              {isExternalHref ? (
                <a
                  href={href}
                  target="_blank"
                  rel="noreferrer"
                  className="group inline-flex items-start gap-2 text-base font-semibold text-foreground hover:text-primary"
                >
                  <span>{item.title}</span>
                  <ExternalLink className="mt-1 h-3.5 w-3.5 opacity-60 group-hover:opacity-100" />
                </a>
              ) : (
                <div className="inline-flex items-start gap-2 text-base font-semibold text-foreground">
                  <span>{item.title}</span>
                </div>
              )}
              <p className="mt-2 text-sm leading-6 text-muted-foreground">
                {item.summary || 'No article excerpt was available for this source.'}
              </p>
              <div className="mt-3 rounded-xl bg-background/60 px-3 py-2 text-xs text-muted-foreground">
                <span className="font-semibold text-foreground">{tone.label}</span>
                <span className="ml-2">{tone.detail}</span>
              </div>
              {item.filter_reason ? (
                <div className="mt-3 rounded-xl border border-amber-500/20 bg-amber-500/5 px-3 py-2 text-xs text-amber-200">
                  <span className="font-semibold text-amber-100">Why this was pushed below the main feed:</span>
                  <span className="ml-2">{item.filter_reason}</span>
                </div>
              ) : null}
              {moduleMeta.asset_effect ? (
                <div className="mt-3 rounded-xl border border-blue-500/15 bg-blue-500/5 px-3 py-2 text-xs text-blue-100">
                  <span className="font-semibold text-blue-50">Asset transmission</span>
                  <span className="ml-2">{moduleMeta.asset_effect}</span>
                </div>
              ) : null}
              {moduleMeta.cluster_size || moduleMeta.country_code || moduleMeta.directness ? (
                <div className="mt-3 flex flex-wrap gap-2 text-xs">
                  {moduleMeta.subreddit ? <span className="rounded-full bg-background px-2.5 py-1 text-muted-foreground">r/{moduleMeta.subreddit}</span> : null}
                  {moduleMeta.cluster_size ? <span className="rounded-full bg-background px-2.5 py-1 text-muted-foreground">{moduleMeta.cluster_size} posts clustered</span> : null}
                  {moduleMeta.engagement_score ? <span className="rounded-full bg-background px-2.5 py-1 text-muted-foreground">engagement {Number(moduleMeta.engagement_score).toFixed(2)}</span> : null}
                  {moduleMeta.country_code ? <span className="rounded-full bg-background px-2.5 py-1 text-muted-foreground">{moduleMeta.country_code}</span> : null}
                  {moduleMeta.metric_label ? <span className="rounded-full bg-background px-2.5 py-1 text-muted-foreground">{moduleMeta.metric_label}{moduleMeta.metric_value !== null && moduleMeta.metric_value !== undefined ? ` ${moduleMeta.metric_value}${moduleMeta.unit || ''}` : ''}</span> : null}
                  {moduleMeta.directness ? <span className="rounded-full bg-background px-2.5 py-1 text-muted-foreground">{moduleMeta.directness}</span> : null}
                </div>
              ) : null}
              <div className="mt-3 grid gap-2 text-xs text-muted-foreground md:grid-cols-2 xl:grid-cols-4">
                <div className="rounded-xl bg-background/60 px-3 py-2">
                  <div className="font-semibold text-foreground">Sentiment model confidence</div>
                  <div className="mt-1">{formatConfidence(item.sentiment_confidence ?? item.confidence)}</div>
                </div>
                <div className="rounded-xl bg-background/60 px-3 py-2">
                  <div className="font-semibold text-foreground">Prediction reliability</div>
                  <div className="mt-1">{formatConfidence(item.prediction_reliability ?? item.calibrated_confidence)}</div>
                </div>
                <div className="rounded-xl bg-background/60 px-3 py-2">
                  <div className="font-semibold text-foreground">
                    Predicted range
                    {intervalLevel ? <span className="ml-1 text-muted-foreground">({intervalLevel})</span> : null}
                  </div>
                  <div className="mt-1">{range || 'Building'}</div>
                </div>
                <div className="rounded-xl bg-background/60 px-3 py-2">
                  <div className="font-semibold text-foreground">Matched to this asset by</div>
                  <div className="mt-1">
                    {item.matched_aliases?.length ? item.matched_aliases.slice(0, 4).join(', ') : 'Title and article context'}
                  </div>
                </div>
              </div>
              <div className="mt-3 flex flex-wrap items-center gap-3 text-xs text-muted-foreground">
                <span className="inline-flex items-center gap-1">
                  <Clock3 className="h-3.5 w-3.5" />
                  {formatRelativeTime(item.published_at)}
                </span>
                <span>{getReactionText(item, selectedAssetType)}</span>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
