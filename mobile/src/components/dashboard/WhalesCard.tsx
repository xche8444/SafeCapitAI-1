import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';

import type { WhaleTransaction } from '@/src/api/dashboard';

type WhalesCardProps = {
  transactions: WhaleTransaction[];
  loading?: boolean;
  error?: string | null;
  visible?: boolean;
};

function shortenAddress(value?: string) {
  if (!value) return 'N/A';
  if (value.length <= 12) return value;
  return `${value.slice(0, 6)}...${value.slice(-4)}`;
}

export function WhalesCard({
  transactions,
  loading = false,
  error = null,
  visible = true,
}: WhalesCardProps) {
  if (!visible) {
    return <Text style={styles.muted}>Whale tracking is available for crypto assets.</Text>;
  }

  if (loading) {
    return (
      <View style={styles.centered}>
        <ActivityIndicator color="#2563eb" />
        <Text style={styles.muted}>Loading whale transactions...</Text>
      </View>
    );
  }

  if (error) {
    return <Text style={styles.error}>{error}</Text>;
  }

  if (!transactions.length) {
    return <Text style={styles.muted}>No recent whale transactions found.</Text>;
  }

  return (
    <View style={styles.list}>
      {transactions.slice(0, 6).map((tx, index) => (
        <View key={tx.hash || `whale-${index}`} style={styles.item}>
          <Text style={styles.value}>
            {tx.value_btc ? `${tx.value_btc.toFixed(2)} BTC` : 'Large transfer'}
          </Text>
          <Text style={styles.route}>
            {shortenAddress(tx.senders?.[0])} → {shortenAddress(tx.receivers?.[0])}
          </Text>
          {tx.time ? <Text style={styles.time}>{tx.time}</Text> : null}
        </View>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  list: { gap: 10 },
  item: {
    paddingBottom: 10,
    borderBottomWidth: 1,
    borderBottomColor: '#1f2937',
  },
  value: { color: '#f8fafc', fontWeight: '700', fontSize: 15 },
  route: { color: '#94a3b8', fontSize: 12, marginTop: 4 },
  time: { color: '#64748b', fontSize: 11, marginTop: 2 },
  centered: { alignItems: 'center', gap: 8 },
  muted: { color: '#94a3b8' },
  error: { color: '#f87171' },
});
