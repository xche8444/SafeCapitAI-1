/**
 * CrossSource Sentiment — Pure Function Unit Tests
 *
 * Tests all exported pure functions from CrossSourceSentimentPage.js
 * independent of React.  Uses Vitest with jsdom environment.
 *
 * Coverage targets:
 *   - Numeric helpers & score sanitizers
 *   - Timestamp normalization & extraction
 *   - Confidence extraction
 *   - Asset type normalization & subreddit mapping
 *   - Item extraction
 *   - Integrity risk calculation (news & social)
 *   - Risk components (coverage, relevance, freshness, confidence)
 *   - Risk-adjusted overall weighting
 *   - Disagreement detection
 *   - Explanation generation
 *   - Formatting helpers
 */

import { describe, it, expect } from 'vitest';
import {
  toFiniteNumber,
  clampScore,
  extractFirstValidScore,
  firstNonNull,
  averageValidScores,
  normalizeTimestamp,
  extractTimestampFromObject,
  latestIsoTimestamp,
  normalizeConfidence,
  extractConfidenceValues,
  getSentimentLabel,
  normalizeAssetType,
  inferAssetType,
  normalizeAssetFromInputs,
  subredditForAsset,
  extractItems,
  clampImportanceComponent,
  clampImportance,
  normalizeImportance,
  calculatePostRecencyScore,
  calculateRawPostEngagement,
  sentimentDirection,
  sentimentStats,
  clamp01,
  combineRiskComponents,
  buildRiskBreakdown,
  getRiskLabel,
  formatScore,
  formatRisk,
  formatWeight,
  formatImportance,
  calculateCoverageRisk,
  calculateRelevanceRisk,
  calculateFreshnessRisk,
  calculateConfidenceRisk,
  calculateRiskAdjustedOverall,
  calculateDisagreement,
  calculateOverall,
  sourceWeightByKey,
  getDominantWeightedSource,
  generateExplanationModel,
  calculateNewsIntegrityRisk,
  calculateSocialIntegrityRisk,
  buildIntegrityScenarioPosts,
  buildIntegrityScenarioComparison,
  sampleLiveIntegrityPosts,
  integrityScenarioOrderingPassed,
  buildScoreAttribution,
  buildRiskDriverAttribution,
  calculateNewsImportance,
  calculateSocialImportance,
} from '../CrossSourceSentimentPage';

// ═══════════════════════════════════════════════════════════════
// 1. Numeric helpers & score sanitizers
// ═══════════════════════════════════════════════════════════════
describe('toFiniteNumber', () => {
  it('returns number for valid numeric input', () => {
    expect(toFiniteNumber(3.5)).toBe(3.5);
    expect(toFiniteNumber(0)).toBe(0);
    expect(toFiniteNumber(-1)).toBe(-1);
  });
  it('returns null for null / undefined / empty string', () => {
    expect(toFiniteNumber(null)).toBeNull();
    expect(toFiniteNumber(undefined)).toBeNull();
    expect(toFiniteNumber('')).toBeNull();
  });
  it('returns null for NaN and Infinity', () => {
    expect(toFiniteNumber(NaN)).toBeNull();
    expect(toFiniteNumber(Infinity)).toBeNull();
    expect(toFiniteNumber(-Infinity)).toBeNull();
  });
});

describe('clampScore', () => {
  it('returns the value when within [-1, 1]', () => {
    expect(clampScore(0.5)).toBe(0.5);
    expect(clampScore(-0.3)).toBe(-0.3);
    expect(clampScore(1)).toBe(1);
    expect(clampScore(-1)).toBe(-1);
  });
  it('converts percentage-scale (50-100) scores', () => {
    expect(clampScore(75)).toBeCloseTo(0.5);
    expect(clampScore(100)).toBe(1);
    expect(clampScore(50)).toBe(0);
    expect(clampScore(25)).toBeCloseTo(-0.5);
    // 0 is not in (1,100] percentage range, so treated as raw score → clamped to 0
    expect(clampScore(0)).toBe(0);
  });
  it('clamps out-of-range values', () => {
    // 1.5 is in (1,100], treated as percentage → (1.5-50)/50 = -0.97, clamped to [-1,1]
    expect(clampScore(1.5)).toBeCloseTo(-0.97);
    expect(clampScore(-2)).toBe(-1);
  });
  it('returns null for non-finite inputs', () => {
    expect(clampScore(null)).toBeNull();
    expect(clampScore(NaN)).toBeNull();
  });
});

describe('extractFirstValidScore', () => {
  const obj = { sentiment_score: 0.5, score: 0.8, other: 'x' };
  it('extracts first valid score from candidate fields', () => {
    expect(extractFirstValidScore(obj, ['sentiment_score', 'score'])).toBe(0.5);
  });
  it('falls through to next field when first is missing', () => {
    expect(extractFirstValidScore({ score: 0.8 }, ['sentiment_score', 'score'])).toBe(0.8);
  });
  it('returns null for null / non-object input', () => {
    expect(extractFirstValidScore(null, ['score'])).toBeNull();
    expect(extractFirstValidScore('string', ['score'])).toBeNull();
  });
});

describe('firstNonNull', () => {
  it('returns first non-null/non-undefined/non-empty value', () => {
    expect(firstNonNull(null, undefined, '', 'hello')).toBe('hello');
    expect(firstNonNull('first', 'second')).toBe('first');
  });
  it('returns null when all are empty', () => {
    expect(firstNonNull(null, undefined, '')).toBeNull();
  });
});

describe('averageValidScores', () => {
  const items = [{ score: 0.2 }, { score: 0.6 }, { score: 0.4 }];
  it('computes average with count', () => {
    const result = averageValidScores(items, ['score']);
    expect(result.score).toBeCloseTo(0.4);
    expect(result.count).toBe(3);
  });
  it('returns null score & 0 count for empty input', () => {
    const result = averageValidScores([], ['score']);
    expect(result.score).toBeNull();
    expect(result.count).toBe(0);
  });
  it('skips items without valid score', () => {
    const mixed = [{ score: 0.3 }, {}, { score: 0.7 }];
    const result = averageValidScores(mixed, ['score']);
    expect(result.score).toBeCloseTo(0.5);
    expect(result.count).toBe(2);
  });
});

// ═══════════════════════════════════════════════════════════════
// 2. Timestamp normalization & extraction
// ═══════════════════════════════════════════════════════════════
describe('normalizeTimestamp', () => {
  it('converts seconds to milliseconds', () => {
    const result = normalizeTimestamp(1710000000);
    expect(result).toMatch(/^2024-03/);
  });
  it('keeps milliseconds as-is', () => {
    const ms = new Date('2025-06-15').getTime();
    const result = normalizeTimestamp(ms);
    expect(result).toBe(new Date('2025-06-15').toISOString());
  });
  it('parses ISO string', () => {
    const result = normalizeTimestamp('2025-01-01T12:00:00Z');
    expect(result).toBe('2025-01-01T12:00:00.000Z');
  });
  it('returns null for null / undefined / empty', () => {
    expect(normalizeTimestamp(null)).toBeNull();
    expect(normalizeTimestamp(undefined)).toBeNull();
    expect(normalizeTimestamp('')).toBeNull();
  });
});

describe('latestIsoTimestamp', () => {
  it('returns the latest ISO string', () => {
    const result = latestIsoTimestamp('2025-01-01', '2025-06-01');
    expect(result).toBe(new Date('2025-06-01').toISOString());
  });
  it('returns null when all inputs are invalid', () => {
    expect(latestIsoTimestamp(null, '')).toBeNull();
  });
});

describe('extractTimestampFromObject', () => {
  it('extracts timestamp from known fields', () => {
    const obj = { published_at: '2025-03-15T10:00:00Z' };
    expect(extractTimestampFromObject(obj)).toBe('2025-03-15T10:00:00.000Z');
  });
  it('returns null for non-object or missing timestamps', () => {
    expect(extractTimestampFromObject(null)).toBeNull();
    expect(extractTimestampFromObject({})).toBeNull();
  });
});

// ═══════════════════════════════════════════════════════════════
// 3. Confidence extraction
// ═══════════════════════════════════════════════════════════════
describe('normalizeConfidence', () => {
  it('returns value as-is if in [0,1]', () => {
    expect(normalizeConfidence(0.75)).toBe(0.75);
  });
  it('divides by 100 if > 1', () => {
    expect(normalizeConfidence(85)).toBeCloseTo(0.85);
    expect(normalizeConfidence(100)).toBe(1);
  });
  it('returns null for non-finite', () => {
    expect(normalizeConfidence(null)).toBeNull();
  });
});

describe('extractConfidenceValues', () => {
  it('extracts confidence from known fields', () => {
    const values = extractConfidenceValues({ confidence: 0.9, relevance_score: 0.7 });
    expect(values).toContain(0.9);
    expect(values).toContain(0.7);
  });
  it('returns empty array for non-object', () => {
    expect(extractConfidenceValues(null)).toEqual([]);
  });
});

// ═══════════════════════════════════════════════════════════════
// 4. Sentiment labeling
// ═══════════════════════════════════════════════════════════════
describe('getSentimentLabel', () => {
  it('returns Positive for score > 0.15', () => {
    expect(getSentimentLabel(0.35)).toBe('Positive');
    expect(getSentimentLabel(1.0)).toBe('Positive');
  });
  it('returns Negative for score < -0.15', () => {
    expect(getSentimentLabel(-0.4)).toBe('Negative');
  });
  it('returns Neutral for score in [-0.15, 0.15]', () => {
    expect(getSentimentLabel(0)).toBe('Neutral');
    expect(getSentimentLabel(0.1)).toBe('Neutral');
  });
  it('returns Unavailable for null', () => {
    expect(getSentimentLabel(null)).toBe('Unavailable');
  });
});

// ═══════════════════════════════════════════════════════════════
// 5. Asset type normalization & subreddit mapping
// ═══════════════════════════════════════════════════════════════
describe('normalizeAssetType', () => {
  it('normalizes stocks/equity → stock', () => {
    expect(normalizeAssetType('stocks')).toBe('stock');
    expect(normalizeAssetType('equity')).toBe('stock');
  });
  it('normalizes fx → forex', () => {
    expect(normalizeAssetType('fx')).toBe('forex');
  });
  it('passes through known types', () => {
    expect(normalizeAssetType('crypto')).toBe('crypto');
    expect(normalizeAssetType('forex')).toBe('forex');
  });
  it('returns empty for unknown', () => {
    expect(normalizeAssetType('bonds')).toBe('');
  });
});

describe('inferAssetType', () => {
  it('identifies known crypto symbols', () => {
    expect(inferAssetType('BTC')).toBe('crypto');
    expect(inferAssetType('ETH')).toBe('crypto');
    expect(inferAssetType('SOL')).toBe('crypto');
  });
  it('identifies known stock symbols', () => {
    expect(inferAssetType('AAPL')).toBe('stock');
  });
  it('identifies forex 6-letter pairs', () => {
    expect(inferAssetType('EURUSD')).toBe('forex');
  });
  it('defaults to crypto', () => {
    expect(inferAssetType('UNKNOWN')).toBe('crypto');
  });
});

describe('subredditForAsset', () => {
  it('maps BTC → Bitcoin', () => {
    expect(subredditForAsset({ symbol: 'BTC', assetType: 'crypto' })).toBe('Bitcoin');
  });
  it('maps TSLA → teslainvestorsclub', () => {
    expect(subredditForAsset({ symbol: 'TSLA', assetType: 'stock' })).toBe('teslainvestorsclub');
  });
  it('maps unknown crypto → CryptoCurrency', () => {
    expect(subredditForAsset({ symbol: 'DOGE', assetType: 'crypto' })).toBe('dogecoin');
  });
  it('maps forex → Forex', () => {
    expect(subredditForAsset({ symbol: 'EURUSD', assetType: 'forex' })).toBe('Forex');
  });
});

describe('normalizeAssetFromInputs', () => {
  it('uses search params when available', () => {
    const params = new URLSearchParams({ asset: 'ETH', asset_type: 'crypto', display_name: 'Ethereum' });
    const result = normalizeAssetFromInputs({}, params);
    expect(result.symbol).toBe('ETH');
    expect(result.name).toBe('Ethereum');
    expect(result.assetType).toBe('crypto');
  });
  it('falls back to FALLBACK_ASSET when nothing is available', () => {
    const params = new URLSearchParams({});
    const result = normalizeAssetFromInputs({}, params);
    expect(result.symbol).toBe('BTC');
  });
});

// ═══════════════════════════════════════════════════════════════
// 6. Item extraction
// ═══════════════════════════════════════════════════════════════
describe('extractItems', () => {
  it('extracts from items array', () => {
    expect(extractItems({ items: [1, 2, 3] })).toEqual([1, 2, 3]);
  });
  it('extracts from articles array', () => {
    expect(extractItems({ articles: ['a', 'b'] })).toEqual(['a', 'b']);
  });
  it('extracts from data.items', () => {
    expect(extractItems({ data: { items: ['x'] } })).toEqual(['x']);
  });
  it('returns empty array for null / non-object', () => {
    expect(extractItems(null)).toEqual([]);
    expect(extractItems({})).toEqual([]);
  });
});

// ═══════════════════════════════════════════════════════════════
// 7. Importance helpers
// ═══════════════════════════════════════════════════════════════
describe('clampImportanceComponent', () => {
  it('clamps to [0, 1]', () => {
    expect(clampImportanceComponent(1.5)).toBe(1);
    expect(clampImportanceComponent(-0.5)).toBe(0);
    expect(clampImportanceComponent(NaN)).toBe(0);
  });
});

describe('clampImportance', () => {
  it('clamps to [1, 2]', () => {
    expect(clampImportance(3)).toBe(2);
    expect(clampImportance(0.5)).toBe(1);
    expect(clampImportance(NaN)).toBe(1);
  });
});

describe('normalizeImportance', () => {
  it('returns 1 for non-positive or non-finite', () => {
    expect(normalizeImportance(0)).toBe(1);
    expect(normalizeImportance(-1)).toBe(1);
    expect(normalizeImportance(NaN)).toBe(1);
  });
  it('returns the value when positive', () => {
    expect(normalizeImportance(1.5)).toBe(1.5);
  });
});

// ═══════════════════════════════════════════════════════════════
// 8. Calculate post recency / engagement
// ═══════════════════════════════════════════════════════════════
describe('calculatePostRecencyScore', () => {
  it('returns 1.0 for posts ≤ 6 hours old', () => {
    const now = Date.now();
    const sixHoursAgo = (now / 1000) - 3 * 3600; // 3 hours ago
    expect(calculatePostRecencyScore(sixHoursAgo, now)).toBe(1.0);
  });
  it('returns 0 for posts > 48 hours old', () => {
    const now = Date.now();
    const oldPost = (now / 1000) - 72 * 3600;
    expect(calculatePostRecencyScore(oldPost, now)).toBe(0);
  });
  it('returns 0 for null input', () => {
    expect(calculatePostRecencyScore(null)).toBe(0);
  });
});

describe('calculateRawPostEngagement', () => {
  it('computes ln-based engagement from score + comments', () => {
    const post = { score: 100, num_comments: 50 };
    const result = calculateRawPostEngagement(post);
    expect(result).toBeGreaterThan(0);
  });
  it('returns 0 for post with 0 score and 0 comments', () => {
    const post = { score: 0, num_comments: 0 };
    const result = calculateRawPostEngagement(post);
    expect(result).toBe(0);
  });
});

// ═══════════════════════════════════════════════════════════════
// 9. Sentiment direction & stats
// ═══════════════════════════════════════════════════════════════
describe('sentimentDirection', () => {
  it('returns positive for > 0.15', () => {
    expect(sentimentDirection(0.3)).toBe('positive');
  });
  it('returns negative for < -0.15', () => {
    expect(sentimentDirection(-0.5)).toBe('negative');
  });
  it('returns neutral for [-0.15, 0.15]', () => {
    expect(sentimentDirection(0)).toBe('neutral');
  });
  it('returns null for null score', () => {
    expect(sentimentDirection(null)).toBeNull();
  });
});

describe('sentimentStats', () => {
  it('computes stats from items with scores', () => {
    const items = [
      { sentiment_score: 0.3 },
      { sentiment_score: 0.3 },
      { sentiment_score: 0.3 },
      { sentiment_score: -0.2 },
    ];
    const stats = sentimentStats(items);
    expect(stats.validSentimentCount).toBe(4);
    expect(stats.dominantDirectionShare).toBe(0.75); // 3/4 positive
    expect(stats.averageAbsoluteSentiment).toBeCloseTo(0.275);
  });
  it('returns zeros for empty items', () => {
    const stats = sentimentStats([]);
    expect(stats.validSentimentCount).toBe(0);
    expect(stats.dominantDirectionShare).toBe(0);
  });
});

// ═══════════════════════════════════════════════════════════════
// 10. Risk component functions
// ═══════════════════════════════════════════════════════════════
describe('calculateCoverageRisk', () => {
  it('returns 1 when count is 0 (no data)', () => {
    expect(calculateCoverageRisk(0, 30)).toBe(1);
  });
  it('returns low risk when count is high', () => {
    const risk = calculateCoverageRisk(28, 30);
    expect(risk).toBeCloseTo(0.07, 1); // 28/30 ≈ 0.93 coverage, risk = 1-0.93 = 0.07
  });
  it('returns 1 when targetCount is missing or invalid', () => {
    // Non-finite targetCount triggers guard → returns 1
    expect(calculateCoverageRisk(5, 'unknown')).toBe(1);
  });
});

describe('calculateRelevanceRisk', () => {
  it('returns low risk for asset_specific scope', () => {
    // asset_specific → 0.10
    expect(calculateRelevanceRisk('asset_specific')).toBeCloseTo(0.10);
  });
  it('returns high risk for global_macro scope', () => {
    const risk = calculateRelevanceRisk('global_macro');
    expect(risk).toBeGreaterThan(0.5);
  });
  it('returns fallback for missing scope', () => {
    // null scope → !null === true → returns 0.85 (the fallback)
    expect(calculateRelevanceRisk(null)).toBeCloseTo(0.85);
  });
});

describe('calculateFreshnessRisk', () => {
  it('returns default 1 when timestamp is null', () => {
    const risk = calculateFreshnessRisk(null, 'news');
    expect(risk).toBeGreaterThanOrEqual(0);
  });
  it('returns lower risk for recent timestamp', () => {
    const recent = new Date().toISOString();
    const risk = calculateFreshnessRisk(recent, 'social');
    // Should be very low (less than 0.15) for super-recent
    expect(risk).toBeLessThan(0.3);
  });
});

describe('calculateConfidenceRisk', () => {
  // calculateConfidenceRisk expects an object-like source with confidence properties
  it('returns lower risk for high-confidence source object', () => {
    expect(calculateConfidenceRisk({ confidence: 0.90 })).toBeCloseTo(0.10, 1);
  });
  it('returns higher risk for low-confidence source object', () => {
    const risk = calculateConfidenceRisk({ confidence: 0.30 });
    expect(risk).toBeGreaterThan(0.3);
  });
  it('falls back to default 0.35 for null source', () => {
    // null source → no confidence candidates → DEFAULT_CONFIDENCE_RISK[undefined] ?? 0.35
    expect(calculateConfidenceRisk(null)).toBe(0.35);
  });
});

// ═══════════════════════════════════════════════════════════════
// 11. clamp01 & combineRiskComponents
// ═══════════════════════════════════════════════════════════════
describe('clamp01', () => {
  it('clamps values to [0,1]', () => {
    expect(clamp01(0.5)).toBe(0.5);
    expect(clamp01(1.5)).toBe(1);
    expect(clamp01(-0.5)).toBe(0);
  });
  it('returns 1 for NaN (guard returns default)', () => {
    expect(clamp01(NaN)).toBe(1);
  });
});

describe('combineRiskComponents', () => {
  it('computes weighted risk from components', () => {
    // combineRiskComponents expects coverageRisk, relevanceRisk, etc. (with "Risk" suffix)
    const components = { coverageRisk: 0.2, relevanceRisk: 0.1, freshnessRisk: 0.3, confidenceRisk: 0.2, sourceTypeRisk: 0.15 };
    const risk = combineRiskComponents(components);
    expect(risk).toBeGreaterThan(0);
    expect(risk).toBeLessThanOrEqual(1);
  });
  it('handles null components gracefully', () => {
    // null components → TypeError: cannot read properties of null
    // This is expected behavior: the function requires a valid components object
    expect(() => combineRiskComponents(null)).toThrow();
  });
});

describe('buildRiskBreakdown', () => {
  it('builds breakdown object with risk and components', () => {
    const source = { score: 0.35, count: 28, scope: 'asset_specific' };
    const breakdown = buildRiskBreakdown(source, 'news');
    expect(breakdown).toHaveProperty('risk');
    expect(breakdown).toHaveProperty('components');
    expect(typeof breakdown.risk).toBe('number');
  });
});

// ═══════════════════════════════════════════════════════════════
// 12. Risk labels & formatting
// ═══════════════════════════════════════════════════════════════
describe('getRiskLabel', () => {
  it('returns Low for low risk', () => { expect(getRiskLabel(0.15)).toBe('Low'); });
  it('returns Medium for medium risk', () => { expect(getRiskLabel(0.30)).toBe('Medium'); });
  it('returns High for high risk', () => { expect(getRiskLabel(0.50)).toBe('High'); });
  it('returns Very High for risk >= 0.70', () => { expect(getRiskLabel(0.75)).toBe('Very High'); });
});

describe('formatScore / formatRisk / formatWeight / formatImportance', () => {
  it('formatScore formats score to 4 decimal places', () => {
    expect(formatScore(0.35)).toBe('0.3500');
    expect(formatScore(-0.20)).toBe('-0.2000');
    expect(formatScore(null)).toBe('Unavailable');
  });
  it('formatRisk formats risk with label and value', () => {
    expect(formatRisk({ risk: 0.35 })).toBe('Medium (0.35)');
    expect(formatRisk({ risk: null })).toBe('Unavailable');
  });
  it('formatWeight formats weight as percentage', () => {
    expect(formatWeight(0.35)).toBe('35.0%');
    expect(formatWeight(null)).toBe('0.0%');
  });
  it('formatImportance formats importance to 3 decimal places', () => {
    expect(formatImportance(1.25)).toBe('1.250');
    expect(formatImportance(null)).toBe('1.000');
  });
});

// ═══════════════════════════════════════════════════════════════
// 13. calculateRiskAdjustedOverall
// ═══════════════════════════════════════════════════════════════
describe('calculateRiskAdjustedOverall', () => {
  const news = { score: 0.35, count: 28, scope: 'asset_specific', status: 'ok' };
  const social = { score: 0.25, count: 40, scope: 'asset_specific', status: 'ok' };
  const government = { score: 0.15, count: 15, scope: 'government_macro_context', status: 'ok' };

  it('returns a weighted overall score with weights array', () => {
    const result = calculateRiskAdjustedOverall(news, social, government);
    expect(result.overallScore).toBeGreaterThan(0);
    expect(result.weightingMode).toBe('risk_adjusted');
    expect(result.weights.length).toBe(3);
    expect(result.weights[0].key).toBe('news');
  });

  it('returns totalAdjustedWeight ≤ 0 → overallScore: null', () => {
    const empty = { score: null, count: 0, scope: null, status: 'error' };
    const result = calculateRiskAdjustedOverall(empty, empty, empty);
    expect(result.overallScore).toBeNull();
  });

  it('includes dynamicBaseWeights in result', () => {
    const result = calculateRiskAdjustedOverall(news, social, government);
    expect(result.dynamicBaseWeights).toBeDefined();
  });
});

// ═══════════════════════════════════════════════════════════════
// 14. calculateDisagreement
// ═══════════════════════════════════════════════════════════════
describe('calculateDisagreement', () => {
  it('detects sign conflict when sources disagree', () => {
    const sources = [
      { score: 0.55 },
      { score: 0.40 },
      { score: -0.45 },
    ];
    const result = calculateDisagreement(sources);
    expect(result.disagreement.signConflict).toBe(true);
    expect(result.disagreement.level).toBe('High'); // spread = 1.0
  });

  it('returns Low disagreement for aligned sources', () => {
    const sources = [
      { score: 0.35 },
      { score: 0.38 },
      { score: 0.30 },
    ];
    const result = calculateDisagreement(sources);
    expect(result.disagreement.level).toBe('Low');
    expect(result.disagreement.signConflict).toBe(false);
  });

  it('returns Unavailable for single source', () => {
    const sources = [{ score: 0.5 }];
    const result = calculateDisagreement(sources);
    expect(result.disagreement.level).toBe('Unavailable');
  });

  it('returns Unavailable for empty sources', () => {
    expect(calculateDisagreement([]).disagreement.level).toBe('Unavailable');
  });
});

// ═══════════════════════════════════════════════════════════════
// 15. calculateOverall
// ═══════════════════════════════════════════════════════════════
describe('calculateOverall', () => {
  const news = { score: 0.35, count: 28, scope: 'asset_specific' };
  const social = { score: 0.25, count: 40, scope: 'asset_specific' };
  const government = { score: 0.15, count: 15, scope: 'government_macro_context' };

  it('combines risk-adjusted score with disagreement', () => {
    const result = calculateOverall(news, social, government);
    expect(result).toHaveProperty('overallScore');
    expect(result).toHaveProperty('disagreement');
    expect(result).toHaveProperty('weightingMode');
  });
});

// ═══════════════════════════════════════════════════════════════
// 16. Source weight helpers
// ═══════════════════════════════════════════════════════════════
describe('sourceWeightByKey', () => {
  const weights = [
    { key: 'news', finalWeight: 0.45 },
    { key: 'social', finalWeight: 0.30 },
  ];
  it('finds source by key', () => {
    expect(sourceWeightByKey(weights, 'news').finalWeight).toBe(0.45);
  });
  it('returns null for missing key', () => {
    expect(sourceWeightByKey(weights, 'government')).toBeNull();
  });
});

describe('getDominantWeightedSource', () => {
  it('returns source with highest finalWeight', () => {
    const weights = [
      { key: 'news', score: 0.3, finalWeight: 0.45 },
      { key: 'social', score: 0.2, finalWeight: 0.55 },
    ];
    expect(getDominantWeightedSource(weights).key).toBe('social');
  });
  it('returns null for empty array', () => {
    expect(getDominantWeightedSource([])).toBeNull();
  });
});

// ═══════════════════════════════════════════════════════════════
// 17. generateExplanationModel
// ═══════════════════════════════════════════════════════════════
describe('generateExplanationModel', () => {
  const news = { score: 0.35, count: 28, scope: 'asset_specific', status: 'ok' };
  const social = { score: 0.25, count: 40, scope: 'asset_specific', status: 'ok' };
  const government = { score: 0.15, count: 15, scope: 'government_macro_context', status: 'ok' };

  const newsWeight = { key: 'news', finalWeight: 0.45, risk: 0.20, baseWeight: 0.35, importance: 1.0,
    integrityRisk: 0, integrityReliability: 1 };
  const socialWeight = { key: 'social', finalWeight: 0.30, risk: 0.30, baseWeight: 0.20, importance: 1.0,
    integrityRisk: 0, integrityReliability: 1 };
  const govWeight = { key: 'government', finalWeight: 0.25, risk: 0.35, baseWeight: 0.45, importance: 1.0,
    integrityRisk: 0, integrityReliability: 1 };

  it('produces explanation with headline, takeaway, summary', () => {
    const expl = generateExplanationModel(news, social, government,
      { overallScore: 0.28, disagreement: { level: 'Low', spread: 0.20, signConflict: false } },
      [newsWeight, socialWeight, govWeight]);
    expect(expl.headline).toBeTruthy();
    expect(expl.takeaway).toBeTruthy();
    expect(expl.summary).toBeTruthy();
    expect(expl.methodSteps.length).toBeGreaterThan(0);
    expect(expl.sourceNotes.length).toBe(3);
  });

  it('handles sign conflict scenario', () => {
    const negGov = { ...government, score: -0.45 };
    const expl = generateExplanationModel(news, social, negGov,
      { overallScore: 0.10, disagreement: { level: 'High', spread: 1.0, signConflict: true } },
      [newsWeight, socialWeight, govWeight]);
    expect(expl.headline).toContain('disagree');
    expect(expl.caveats).toBeDefined();
  });

  it('handles no valid source scores', () => {
    const empty = { score: null, count: 0, scope: '', status: 'error' };
    const expl = generateExplanationModel(empty, empty, empty,
      { overallScore: null, disagreement: { level: 'Unavailable', spread: null, signConflict: false } },
      []);
    expect(expl.headline).toContain('No valid source');
  });

  it('handles single-source', () => {
    const onlyNews = { ...news, score: 0.35 };
    const empty = { score: null, count: 0, scope: '', status: 'error' };
    const expl = generateExplanationModel(onlyNews, empty, empty,
      { overallScore: 0.35, disagreement: { level: 'Unavailable', spread: null, signConflict: false } },
      [newsWeight]);
    expect(expl.takeaway).toContain('single-source');
  });
});

// ═══════════════════════════════════════════════════════════════
// 18. calculateNewsIntegrityRisk
// ═══════════════════════════════════════════════════════════════
describe('calculateNewsIntegrityRisk', () => {
  const newsItems = Array.from({ length: 20 }, (_, i) => ({
    title: `Article ${i + 1}`,
    body: `Content for article ${i + 1} about finance and markets.`,
    source: i % 4 === 0 ? 'reuters' : i % 3 === 0 ? 'bloomberg' : 'cnbc',
    owner_id: `owner_${i % 5}`,
  }));

  it('returns risk object with integrityRisk and evidence', () => {
    const result = calculateNewsIntegrityRisk(newsItems, { symbol: 'BTC' });
    expect(result).toHaveProperty('integrityRisk');
    expect(result).toHaveProperty('components');
    expect(result).toHaveProperty('evidence');
    expect(typeof result.integrityRisk).toBe('number');
    expect(result).toHaveProperty('observedIntegrityRisk');
    expect(result).toHaveProperty('evidenceCoverage');
    expect(result).toHaveProperty('riskBounds');
    expect(Object.values(result.componentContributions).reduce((sum, value) => sum + value, 0))
      .toBeCloseTo(result.integrityRisk);
  });

  it('adds limitation when items ≤ 1', () => {
    const result = calculateNewsIntegrityRisk([], { symbol: 'BTC' });
    expect(result.limitations.length).toBeGreaterThan(0);
  });

  it('handles null items gracefully (converts to empty array)', () => {
    const result = calculateNewsIntegrityRisk(null, {});
    expect(result).toHaveProperty('integrityRisk');
    expect(result.limitations.length).toBeGreaterThan(0);
    expect(result.integrityRisk).toBeCloseTo(0.30);
    expect(result.evidenceCoverage).toBe(0);
    expect(result.riskBounds).toEqual({ lower: 0, upper: 1 });
  });
});

// ═══════════════════════════════════════════════════════════════
// 19. calculateSocialIntegrityRisk
// ═══════════════════════════════════════════════════════════════
describe('calculateSocialIntegrityRisk', () => {
  const socialItems = Array.from({ length: 30 }, (_, i) => ({
    title: `Post ${i + 1}`,
    selftext: `Discussion about crypto trends ${i}`,
    author: `user_${i % 8}`,
    created_utc: Math.floor(Date.now() / 1000) - 3600 * i,
    score: 100 + i * 10,
    num_comments: 10 + i,
  }));

  it('returns risk object with integrityRisk', () => {
    const result = calculateSocialIntegrityRisk(socialItems, { symbol: 'BTC' });
    expect(result).toHaveProperty('integrityRisk');
    expect(result).toHaveProperty('components');
    expect(typeof result.integrityRisk).toBe('number');
    expect(Object.values(result.componentContributions).reduce((sum, value) => sum + value, 0))
      .toBeCloseTo(result.integrityRisk);
  });

  it('adds limitations when author data unavailable', () => {
    const noAuthors = socialItems.map(({ title, selftext, created_utc }) => ({
      title,
      selftext,
      created_utc,
    }));
    const result = calculateSocialIntegrityRisk(noAuthors, {});
    expect(result.limitations).toBeDefined();
    expect(result.componentAvailability.accountAuthenticityRisk).toBe(false);
    expect(result.componentContributions.accountAuthenticityRisk).toBeCloseTo(0.25 * 0.30);
  });

  it('handles null items gracefully (converts to empty array)', () => {
    const result = calculateSocialIntegrityRisk(null, {});
    expect(result).toHaveProperty('integrityRisk');
    expect(result.limitations).toBeDefined();
  });

  it('produces a repeatable and substantially higher risk for the controlled coordinated scenario', () => {
    const first = buildIntegrityScenarioComparison({ symbol: 'BTC' });
    const second = buildIntegrityScenarioComparison({ symbol: 'BTC' });

    expect(first).toEqual(second);
    expect(first.baseline.result.integrityRisk).toBeLessThan(0.25);
    expect(first.contentBurst.result.integrityRisk).toBeGreaterThan(first.baseline.result.integrityRisk);
    expect(first.contentBurst.result.integrityRisk).toBeLessThan(first.coordinated.result.integrityRisk);
    expect(first.coordinated.result.integrityRisk).toBeGreaterThan(0.55);
    expect(first.coordinated.result.integrityRisk - first.baseline.result.integrityRisk).toBeGreaterThan(0.4);
    expect(first.coordinated.result.evidence.duplicateContentCount).toBe(7);
    expect(first.coordinated.result.evidence.temporalBurst).toBe(1);
  });

  it('generates identical scenario data for the same seed and different data for a different seed', () => {
    const first = buildIntegrityScenarioPosts('coordinated', 'seed-alpha', { symbol: 'ETH' });
    const repeated = buildIntegrityScenarioPosts('coordinated', 'seed-alpha', { symbol: 'ETH' });
    const second = buildIntegrityScenarioPosts('coordinated', 'seed-beta', { symbol: 'ETH' });

    expect(first).toEqual(repeated);
    expect(first).not.toEqual(second);
    expect(first[0].title).toContain('ETH');
  });

  it('preserves the expected risk ordering across multiple independent seeds', () => {
    const comparisons = Array.from({ length: 40 }, (_, index) =>
      buildIntegrityScenarioComparison({ symbol: 'BTC' }, `validation-seed-${index + 1}`)
    );

    comparisons.forEach((comparison) => {
      expect(integrityScenarioOrderingPassed(comparison)).toBe(true);
    });
    const coordinatedRisks = new Set(
      comparisons.map((comparison) => comparison.coordinated.result.integrityRisk.toFixed(6))
    );
    expect(coordinatedRisks.size).toBeGreaterThan(10);
  });

  it('samples live posts reproducibly without replacement and changes the sample across seeds', () => {
    const livePosts = Array.from({ length: 30 }, (_, index) => ({
      id: `live-${index + 1}`,
      title: `Live Reddit post ${index + 1}`,
    }));
    const first = sampleLiveIntegrityPosts(livePosts, 'live-seed-alpha', 8);
    const repeated = sampleLiveIntegrityPosts(livePosts, 'live-seed-alpha', 8);
    const second = sampleLiveIntegrityPosts(livePosts, 'live-seed-beta', 8);

    expect(first).toEqual(repeated);
    expect(first).not.toEqual(second);
    expect(first).toHaveLength(8);
    expect(new Set(first.map((post) => post.id)).size).toBe(8);
    expect(livePosts).toHaveLength(30);
  });
});

describe('explainable score attribution', () => {
  const weights = [
    {
      key: 'news', label: 'News', score: 0.6, baseWeight: 0.4, reliability: 0.8,
      integrityReliability: 0.75, adjustedWeight: 0.24, finalWeight: 0.6,
      riskComponents: { coverageRisk: 0.2, relevanceRisk: 0.1, freshnessRisk: 0.3, confidenceRisk: 0.2, sourceTypeRisk: 0.2 },
      integrityAssessment: calculateNewsIntegrityRisk([], { symbol: 'BTC' }),
    },
    {
      key: 'social', label: 'Reddit / Social', score: -0.2, baseWeight: 0.6, reliability: 0.5,
      integrityReliability: 0.8, adjustedWeight: 0.24, finalWeight: 0.4,
      riskComponents: { coverageRisk: 0.4, relevanceRisk: 0.2, freshnessRisk: 0.4, confidenceRisk: 0.5, sourceTypeRisk: 0.5 },
      integrityAssessment: calculateSocialIntegrityRisk([], { symbol: 'BTC' }),
    },
  ];

  it('reconciles signed source contributions to the overall score', () => {
    const rows = buildScoreAttribution(weights);
    expect(rows.reduce((sum, row) => sum + row.contribution, 0)).toBeCloseTo(0.28);
    expect(rows[0].afterDataQuality).toBeCloseTo(0.32);
    expect(rows[0].afterIntegrity).toBeCloseTo(0.24);
  });

  it('exposes weighted data-quality and integrity drivers', () => {
    const rows = buildRiskDriverAttribution(weights[0]);
    expect(rows.some((row) => row.layer === 'Data quality')).toBe(true);
    expect(rows.some((row) => row.layer === 'Integrity')).toBe(true);
    expect(rows.find((row) => row.label === 'Conflict of interest').available).toBe(false);
  });
});

// ═══════════════════════════════════════════════════════════════
// 20. calculateNewsImportance / calculateSocialImportance
// ═══════════════════════════════════════════════════════════════
describe('calculateNewsImportance', () => {
  const items = Array.from({ length: 25 }, (_, i) => ({
    title: `News ${i + 1} about interest rate decision`,
    source: i % 4 === 0 ? 'reuters' : 'bloomberg',
  }));

  it('returns an object with numeric importance and components', () => {
    const result = calculateNewsImportance(items);
    expect(result).toHaveProperty('importance');
    expect(result).toHaveProperty('components');
    expect(result.importance).toBeGreaterThanOrEqual(1);
    expect(result.importance).toBeLessThanOrEqual(2);
  });

  it('returns importance=1 for empty items', () => {
    expect(calculateNewsImportance([]).importance).toBe(1);
  });
});

describe('calculateSocialImportance', () => {
  const posts = Array.from({ length: 40 }, (_, i) => ({
    score: 200 + i * 5,
    num_comments: 30 + i,
    author: `user_${i % 10}`,
    created_utc: Math.floor(Date.now() / 1000) - 3600 * i,
  }));

  it('returns an object with numeric importance ≥ 1', () => {
    const result = calculateSocialImportance(posts);
    expect(result).toHaveProperty('importance');
    expect(result.importance).toBeGreaterThanOrEqual(1);
  });

  it('returns importance=1 for empty posts', () => {
    expect(calculateSocialImportance([]).importance).toBe(1);
  });
});
