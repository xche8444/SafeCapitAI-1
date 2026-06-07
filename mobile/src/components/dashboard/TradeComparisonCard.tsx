import { useMemo, useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from 'react-native';

import type { TradeComparisonStat } from '@/src/api/dashboard';

type AssetGroup = {
  category: string;
  tickers: string[];
};

type TradeComparisonCardProps = {
  groups: AssetGroup[];
  stats: TradeComparisonStat[];
  loading?: boolean;
  error?: string | null;
  selectedCategory?: string | null;
  onCategoryChange?: (category: string) => void;
};

export function TradeComparisonCard({
  groups,
  stats,
  loading = false,
  error = null,
  selectedCategory = null,
  onCategoryChange,
}: TradeComparisonCardProps) {
  const activeCategory = selectedCategory || groups[0]?.category || null;

  const activeStats = useMemo(() => {
    const group = groups.find((item) => item.category === activeCategory);
    if (!group) return [];
    return stats.filter((item) => group.tickers.includes(item.ticker));
  }, [activeCategory, groups, stats]);

  if (!groups.length) {
    return <Text style={styles.muted}>Add watchlist assets to compare price performance.</Text>;
  }

  return (
    <View style={styles.container}>
      <View style={styles.categoryRow}>
        {groups.map((group) => (
          <Pressable
            key={group.category}
            style={[styles.categoryChip, activeCategory === group.category && styles.categoryChipActive]}
            onPress={() => onCategoryChange?.(group.category)}>
            <Text
              style={[
                styles.categoryChipText,
                activeCategory === group.category && styles.categoryChipTextActive,
              ]}>
              {group.category}
            </Text>
          </Pressable>
        ))}
      </View>

      {loading ? (
        <View style={styles.centered}>
          <ActivityIndicator color="#2563eb" />
          <Text style={styles.muted}>Loading comparison data...</Text>
        </View>
      ) : error ? (
        <Text style={styles.error}>{error}</Text>
      ) : !activeStats.length ? (
        <Text style={styles.muted}>No comparison data for this category.</Text>
      ) : (
        <View style={styles.list}>
          {activeStats.map((item) => {
            const positive = item.changePercent >= 0;
            return (
              <View key={item.ticker} style={styles.row}>
                <View>
                  <Text style={styles.ticker}>{item.ticker}</Text>
                  <Text style={styles.price}>${item.currentPrice.toFixed(2)}</Text>
                </View>
                <Text style={[styles.change, positive ? styles.positive : styles.negative]}>
                  {positive ? '+' : ''}
                  {item.changePercent.toFixed(2)}%
                </Text>
              </View>
            );
          })}
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  container: { gap: 12 },
  categoryRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  categoryChip: {
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 999,
    backgroundColor: '#1e293b',
  },
  categoryChipActive: { backgroundColor: '#2563eb' },
  categoryChipText: { color: '#cbd5e1', textTransform: 'capitalize' },
  categoryChipTextActive: { color: '#fff', fontWeight: '600' },
  list: { gap: 10 },
  row: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingVertical: 10,
    borderBottomWidth: 1,
    borderBottomColor: '#1f2937',
  },
  ticker: { color: '#f8fafc', fontWeight: '700', fontSize: 15 },
  price: { color: '#94a3b8', fontSize: 12, marginTop: 2 },
  change: { fontSize: 15, fontWeight: '700' },
  positive: { color: '#4ade80' },
  negative: { color: '#f87171' },
  centered: { alignItems: 'center', gap: 8 },
  muted: { color: '#94a3b8' },
  error: { color: '#f87171' },
});
