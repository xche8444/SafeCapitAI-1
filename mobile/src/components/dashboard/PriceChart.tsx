import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';

import type { HistoricalPoint } from '@/src/api/market';

type PriceChartProps = {
  data: HistoricalPoint[];
  loading?: boolean;
  height?: number;
};

function buildChartSeries(points: HistoricalPoint[]) {
  const closes = points.map((point) => point.close).filter((value) => typeof value === 'number');
  if (!closes.length) {
    return null;
  }

  const min = Math.min(...closes);
  const max = Math.max(...closes);
  const range = Math.max(max - min, 0.000001);
  const latest = closes[closes.length - 1];
  const first = closes[0];
  const change = first ? ((latest - first) / first) * 100 : 0;

  const bars = closes.map((value) => ({
    heightPercent: ((value - min) / range) * 100,
    value,
  }));

  return { bars, latest, change };
}

export function PriceChart({ data, loading = false, height = 220 }: PriceChartProps) {
  if (loading) {
    return (
      <View style={[styles.centered, { height }]}>
        <ActivityIndicator color="#2563eb" />
        <Text style={styles.muted}>Loading chart data...</Text>
      </View>
    );
  }

  if (!data.length) {
    return (
      <View style={[styles.centered, { height }]}>
        <Text style={styles.muted}>Select an asset to view price history</Text>
      </View>
    );
  }

  const chart = buildChartSeries(data);
  if (!chart) {
    return (
      <View style={[styles.centered, { height }]}>
        <Text style={styles.muted}>No chart data available</Text>
      </View>
    );
  }

  const changeColor = chart.change >= 0 ? '#4ade80' : '#f87171';

  return (
    <View>
      <View style={styles.priceRow}>
        <Text style={styles.price}>${chart.latest.toFixed(2)}</Text>
        <Text style={[styles.change, { color: changeColor }]}>
          {chart.change >= 0 ? '+' : ''}
          {chart.change.toFixed(2)}% (1M)
        </Text>
      </View>

      <View style={[styles.chartArea, { height: height - 48 }]}>
        <View style={styles.barsRow}>
          {chart.bars.map((bar, index) => (
            <View key={`bar-${index}`} style={styles.barSlot}>
              <View style={[styles.bar, { height: `${Math.max(bar.heightPercent, 4)}%` }]} />
            </View>
          ))}
        </View>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  centered: {
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
  },
  muted: {
    color: '#94a3b8',
    textAlign: 'center',
  },
  priceRow: {
    flexDirection: 'row',
    alignItems: 'baseline',
    justifyContent: 'space-between',
    marginBottom: 8,
  },
  price: {
    color: '#f8fafc',
    fontSize: 24,
    fontWeight: '700',
  },
  change: {
    fontSize: 14,
    fontWeight: '600',
  },
  chartArea: {
    borderRadius: 10,
    backgroundColor: '#0b1220',
    borderWidth: 1,
    borderColor: '#1f2937',
    paddingHorizontal: 8,
    paddingVertical: 10,
    justifyContent: 'flex-end',
  },
  barsRow: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'flex-end',
    gap: 2,
  },
  barSlot: {
    flex: 1,
    height: '100%',
    justifyContent: 'flex-end',
  },
  bar: {
    width: '100%',
    borderTopLeftRadius: 2,
    borderTopRightRadius: 2,
    backgroundColor: '#60a5fa',
    minHeight: 4,
  },
});
