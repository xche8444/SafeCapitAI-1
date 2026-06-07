import { ActivityIndicator, Pressable, StyleSheet, Text, View } from 'react-native';

import type { MarketShakeSummary } from '@/src/api/dashboard';

type MarketShakeCardProps = {
  summary?: MarketShakeSummary | null;
  loading?: boolean;
  error?: string | null;
  onRefresh?: () => void;
};

export function MarketShakeCard({
  summary,
  loading = false,
  error = null,
  onRefresh,
}: MarketShakeCardProps) {
  if (loading) {
    return (
      <View style={styles.centered}>
        <ActivityIndicator color="#2563eb" />
        <Text style={styles.muted}>Loading market shake summary...</Text>
      </View>
    );
  }

  if (error) {
    return (
      <View style={styles.centered}>
        <Text style={styles.error}>{error}</Text>
        {onRefresh ? (
          <Pressable style={styles.button} onPress={onRefresh}>
            <Text style={styles.buttonText}>Retry</Text>
          </Pressable>
        ) : null}
      </View>
    );
  }

  const assets = Array.isArray(summary?.assets) ? summary.assets : [];
  const eventsCount = summary?.events_count ?? assets.length;
  const assetsCount = summary?.assets_count ?? assets.length;

  return (
    <View style={styles.container}>
      <Text style={styles.title}>Surface volatility spikes and sudden market moves.</Text>
      <Text style={styles.meta}>
        Events: {eventsCount} | Assets tracked: {assetsCount}
      </Text>
      {onRefresh ? (
        <Pressable style={styles.button} onPress={onRefresh}>
          <Text style={styles.buttonText}>Refresh Summary</Text>
        </Pressable>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  container: { gap: 10, alignItems: 'center' },
  centered: { alignItems: 'center', gap: 8 },
  title: { color: '#f8fafc', textAlign: 'center', fontWeight: '600' },
  meta: { color: '#94a3b8', textAlign: 'center' },
  muted: { color: '#94a3b8' },
  error: { color: '#f87171', textAlign: 'center' },
  button: {
    marginTop: 4,
    backgroundColor: '#1e293b',
    borderRadius: 8,
    borderWidth: 1,
    borderColor: '#334155',
    paddingHorizontal: 14,
    paddingVertical: 8,
  },
  buttonText: { color: '#f8fafc', fontWeight: '600' },
});
