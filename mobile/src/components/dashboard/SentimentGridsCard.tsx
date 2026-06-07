import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';

import type {
  SentimentNewsItem,
  SentimentSummaryResponse,
  SocialSentimentSummaryResponse,
} from '@/src/api/dashboard';

type SentimentGridsCardProps = {
  newsSummary?: SentimentSummaryResponse | null;
  socialSummary?: SocialSentimentSummaryResponse | null;
  newsItems: SentimentNewsItem[];
  marketLabel: string;
  tickers?: string[];
  loading?: boolean;
  error?: string | null;
};

function summaryBlock(
  title: string,
  score?: number,
  dominant?: string,
  total?: number,
) {
  return (
    <View style={styles.summaryBlock}>
      <Text style={styles.summaryTitle}>{title}</Text>
      <Text style={styles.summaryScore}>
        {score !== undefined && score !== null ? Number(score).toFixed(3) : '—'}
      </Text>
      <Text style={styles.summaryMeta}>
        {dominant || 'Unknown'} {total !== undefined ? `• ${total} items` : ''}
      </Text>
    </View>
  );
}

function parseDailySentiment(items: SentimentNewsItem[], tickers: string[]) {
  const buckets: Record<string, number[]> = {};

  items.forEach((item) => {
    const dateRaw = item.time_published;
    if (!dateRaw || !/^\d{8}T\d{6}$/.test(dateRaw)) return;
    const date = `${dateRaw.slice(0, 4)}-${dateRaw.slice(4, 6)}-${dateRaw.slice(6, 8)}`;

    const sentiments = item.ticker_sentiments || item.ticker_sentiment || [];
    if (tickers.length && sentiments.length) {
      sentiments.forEach((entry) => {
        if (!tickers.includes(entry.ticker)) return;
        const score = Number(entry.ticker_sentiment_score ?? item.overall_sentiment_score ?? 0);
        if (Number.isNaN(score)) return;
        if (!buckets[date]) buckets[date] = [];
        buckets[date].push(score);
      });
      return;
    }

    const score = Number(item.overall_sentiment_score ?? 0);
    if (Number.isNaN(score)) return;
    if (!buckets[date]) buckets[date] = [];
    buckets[date].push(score);
  });

  return Object.entries(buckets)
    .map(([date, scores]) => ({
      date,
      score: scores.reduce((sum, value) => sum + value, 0) / scores.length,
      count: scores.length,
    }))
    .sort((a, b) => a.date.localeCompare(b.date))
    .slice(-5);
}

export function SentimentGridsCard({
  newsSummary,
  socialSummary,
  newsItems,
  marketLabel,
  tickers = [],
  loading = false,
  error = null,
}: SentimentGridsCardProps) {
  if (loading) {
    return (
      <View style={styles.centered}>
        <ActivityIndicator color="#2563eb" />
        <Text style={styles.muted}>Loading sentiment grids...</Text>
      </View>
    );
  }

  if (error) {
    return <Text style={styles.error}>{error}</Text>;
  }

  const dailyRows = parseDailySentiment(newsItems, tickers);

  return (
    <View style={styles.container}>
      <View style={styles.grid}>
        {summaryBlock(
          'News Sentiment',
          newsSummary?.average_sentiment_score,
          newsSummary?.dominant_sentiment,
          newsSummary?.scored_articles ?? newsSummary?.total_articles,
        )}
        {summaryBlock(
          'Social Sentiment',
          socialSummary?.average_sentiment_score,
          socialSummary?.dominant_sentiment,
          socialSummary?.total_posts,
        )}
      </View>

      <Text style={styles.sectionTitle}>Recent sentiment trend ({marketLabel})</Text>
      {!dailyRows.length ? (
        <Text style={styles.muted}>No recent sentiment trend data available.</Text>
      ) : (
        <View style={styles.trendList}>
          {dailyRows.map((row) => (
            <View key={row.date} style={styles.trendRow}>
              <Text style={styles.trendDate}>{row.date}</Text>
              <Text style={[styles.trendScore, row.score >= 0 ? styles.positive : styles.negative]}>
                {row.score >= 0 ? '+' : ''}
                {row.score.toFixed(3)}
              </Text>
              <Text style={styles.trendCount}>{row.count} articles</Text>
            </View>
          ))}
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  container: { gap: 14 },
  grid: { flexDirection: 'row', gap: 10 },
  summaryBlock: {
    flex: 1,
    backgroundColor: '#0b1220',
    borderRadius: 12,
    borderWidth: 1,
    borderColor: '#1f2937',
    padding: 12,
  },
  summaryTitle: { color: '#94a3b8', fontSize: 12 },
  summaryScore: { color: '#60a5fa', fontSize: 22, fontWeight: '700', marginTop: 4 },
  summaryMeta: { color: '#cbd5e1', fontSize: 12, marginTop: 4, textTransform: 'capitalize' },
  sectionTitle: { color: '#f8fafc', fontWeight: '600' },
  trendList: { gap: 8 },
  trendRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingVertical: 8,
    borderBottomWidth: 1,
    borderBottomColor: '#1f2937',
  },
  trendDate: { color: '#f8fafc', width: 100 },
  trendScore: { fontWeight: '700', flex: 1, textAlign: 'center' },
  trendCount: { color: '#94a3b8', fontSize: 12, width: 90, textAlign: 'right' },
  positive: { color: '#4ade80' },
  negative: { color: '#f87171' },
  centered: { alignItems: 'center', gap: 8 },
  muted: { color: '#94a3b8' },
  error: { color: '#f87171' },
});
