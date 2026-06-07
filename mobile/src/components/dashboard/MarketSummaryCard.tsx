import { ActivityIndicator, Pressable, StyleSheet, Text, View } from 'react-native';

import type { MarketSummaryResponse } from '@/src/api/market';
import type { WatchlistAsset } from '@/src/types/watchlist';

type MarketSummaryCardProps = {
  asset: WatchlistAsset | null;
  summary?: MarketSummaryResponse;
  loading?: boolean;
  error?: string | null;
  onRetry?: () => void;
};

function formatNumber(value?: number | null) {
  if (value === null || value === undefined) return '—';
  if (Math.abs(value) >= 1_000_000_000) return `${(value / 1_000_000_000).toFixed(2)}B`;
  if (Math.abs(value) >= 1_000_000) return `${(value / 1_000_000).toFixed(2)}M`;
  if (Math.abs(value) >= 1_000) return `${(value / 1_000).toFixed(2)}K`;
  return value.toFixed(2);
}

export function MarketSummaryCard({
  asset,
  summary,
  loading = false,
  error = null,
  onRetry,
}: MarketSummaryCardProps) {
  if (!asset) {
    return <Text style={styles.muted}>Select an asset from your watchlist.</Text>;
  }

  if (loading) {
    return (
      <View style={styles.centered}>
        <ActivityIndicator color="#2563eb" />
        <Text style={styles.muted}>Loading market summary...</Text>
      </View>
    );
  }

  if (error) {
    return (
      <View style={styles.centered}>
        <Text style={styles.error}>{error}</Text>
        {onRetry ? (
          <Pressable style={styles.retryButton} onPress={onRetry}>
            <Text style={styles.retryText}>Retry</Text>
          </Pressable>
        ) : null}
      </View>
    );
  }

  if (!summary?.success) {
    return <Text style={styles.muted}>Market summary unavailable for this asset.</Text>;
  }

  const change = summary.change_24h_percent;
  const changeColor = typeof change === 'number' && change < 0 ? '#f87171' : '#4ade80';

  return (
    <View style={styles.container}>
      <Text style={styles.assetTitle}>
        {asset.name} ({asset.ticker})
      </Text>

      <View style={styles.priceRow}>
        <Text style={styles.price}>
          ${summary.current_price?.toLocaleString(undefined, { maximumFractionDigits: 2 }) ?? '—'}
        </Text>
        {typeof change === 'number' ? (
          <Text style={[styles.change, { color: changeColor }]}>
            {change > 0 ? '+' : ''}
            {change.toFixed(2)}%
          </Text>
        ) : null}
      </View>

      <View style={styles.grid}>
        <Metric label="24h High" value={`$${formatNumber(summary.high_24h)}`} />
        <Metric label="24h Low" value={`$${formatNumber(summary.low_24h)}`} />
        <Metric label="24h Volume" value={formatNumber(summary.volume_24h)} />
        <Metric label="Period Change" value={`${formatNumber(summary.change_period_percent)}%`} />
        <Metric label="SMA" value={formatNumber(summary.indicators?.sma)} />
        <Metric label="EMA" value={formatNumber(summary.indicators?.ema)} />
        <Metric label="MACD" value={formatNumber(summary.indicators?.macd)} />
        <Metric label="RSI" value={formatNumber(summary.indicators?.rsi)} />
      </View>
    </View>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <View style={styles.metric}>
      <Text style={styles.metricLabel}>{label}</Text>
      <Text style={styles.metricValue}>{value}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    gap: 12,
  },
  assetTitle: {
    color: '#cbd5e1',
    fontSize: 13,
    fontWeight: '600',
  },
  priceRow: {
    flexDirection: 'row',
    alignItems: 'baseline',
    gap: 10,
  },
  price: {
    color: '#60a5fa',
    fontSize: 28,
    fontWeight: '700',
  },
  change: {
    fontSize: 15,
    fontWeight: '600',
  },
  grid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 12,
  },
  metric: {
    width: '47%',
    gap: 2,
  },
  metricLabel: {
    color: '#94a3b8',
    fontSize: 11,
  },
  metricValue: {
    color: '#f8fafc',
    fontSize: 14,
    fontWeight: '600',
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
    textAlign: 'center',
  },
  retryButton: {
    backgroundColor: '#2563eb',
    paddingHorizontal: 14,
    paddingVertical: 8,
    borderRadius: 8,
  },
  retryText: {
    color: '#fff',
    fontWeight: '600',
  },
});
