import { ActivityIndicator, Linking, Pressable, StyleSheet, Text, View } from 'react-native';

import type { NewsItem } from '@/src/api/market';
import type { WatchlistAsset } from '@/src/types/watchlist';

type NewsCardProps = {
  asset: WatchlistAsset | null;
  items: NewsItem[];
  loading?: boolean;
  error?: string | null;
};

function getHeadline(item: NewsItem) {
  return item.title || item.headline || 'Untitled article';
}

export function NewsCard({ asset, items, loading = false, error = null }: NewsCardProps) {
  if (!asset) {
    return <Text style={styles.muted}>Select an asset to load related news.</Text>;
  }

  if (loading) {
    return (
      <View style={styles.centered}>
        <ActivityIndicator color="#2563eb" />
        <Text style={styles.muted}>Loading news...</Text>
      </View>
    );
  }

  if (error) {
    return <Text style={styles.error}>{error}</Text>;
  }

  if (!items.length) {
    return <Text style={styles.muted}>No recent news found for {asset.ticker}.</Text>;
  }

  return (
    <View style={styles.list}>
      {items.map((item, index) => (
        <Pressable
          key={`${item.url || item.title || index}`}
          style={styles.item}
          onPress={() => {
            if (item.url) {
              void Linking.openURL(item.url);
            }
          }}>
          <Text style={styles.headline}>{getHeadline(item)}</Text>
          <View style={styles.metaRow}>
            <Text style={styles.source}>{item.source || 'Unknown source'}</Text>
            {item.overall_sentiment_label ? (
              <Text style={styles.sentiment}>{item.overall_sentiment_label}</Text>
            ) : null}
          </View>
          {item.summary ? (
            <Text style={styles.summary} numberOfLines={3}>
              {item.summary}
            </Text>
          ) : null}
        </Pressable>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  list: {
    gap: 12,
  },
  item: {
    paddingBottom: 12,
    borderBottomWidth: 1,
    borderBottomColor: '#1f2937',
  },
  headline: {
    color: '#f8fafc',
    fontSize: 15,
    fontWeight: '600',
    marginBottom: 6,
  },
  metaRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    gap: 8,
    marginBottom: 6,
  },
  source: {
    color: '#94a3b8',
    fontSize: 12,
    flex: 1,
  },
  sentiment: {
    color: '#60a5fa',
    fontSize: 12,
    textTransform: 'capitalize',
  },
  summary: {
    color: '#cbd5e1',
    fontSize: 13,
    lineHeight: 18,
  },
  centered: {
    alignItems: 'center',
    gap: 8,
  },
  muted: {
    color: '#94a3b8',
  },
  error: {
    color: '#f87171',
  },
});
