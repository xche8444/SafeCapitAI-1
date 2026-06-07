import { useMemo, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';

import { FX_CURRENCIES, MOCK_FX_RATES } from '@/src/utils/dashboard';

export function CurrencyConverterCard() {
  const [amount, setAmount] = useState('100');
  const [fromCurrency, setFromCurrency] = useState('USD');
  const [toCurrency, setToCurrency] = useState('EUR');

  const resultText = useMemo(() => {
    const numeric = Number(amount);
    if (!Number.isFinite(numeric)) return '--';
    const fromRate = MOCK_FX_RATES[fromCurrency];
    const toRate = MOCK_FX_RATES[toCurrency];
    if (!fromRate || !toRate) return '--';
    const usdValue = numeric / fromRate;
    const converted = usdValue * toRate;
    return `${converted.toFixed(2)} ${toCurrency}`;
  }, [amount, fromCurrency, toCurrency]);

  return (
    <View style={styles.container}>
      <View style={styles.mockBadge}>
        <Text style={styles.mockBadgeText}>Using mock rates</Text>
      </View>

      <Text style={styles.label}>Amount</Text>
      <TextInput
        style={styles.input}
        value={amount}
        onChangeText={setAmount}
        keyboardType="decimal-pad"
        placeholder="100"
        placeholderTextColor="#64748b"
      />

      <View style={styles.row}>
        <View style={styles.column}>
          <Text style={styles.label}>From</Text>
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.currencyRow}>
            {FX_CURRENCIES.map((currency) => (
              <Pressable
                key={`from-${currency}`}
                style={[styles.currencyChip, fromCurrency === currency && styles.currencyChipActive]}
                onPress={() => setFromCurrency(currency)}>
                <Text
                  style={[
                    styles.currencyChipText,
                    fromCurrency === currency && styles.currencyChipTextActive,
                  ]}>
                  {currency}
                </Text>
              </Pressable>
            ))}
          </ScrollView>
        </View>
      </View>

      <View style={styles.row}>
        <View style={styles.column}>
          <Text style={styles.label}>To</Text>
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.currencyRow}>
            {FX_CURRENCIES.map((currency) => (
              <Pressable
                key={`to-${currency}`}
                style={[styles.currencyChip, toCurrency === currency && styles.currencyChipActive]}
                onPress={() => setToCurrency(currency)}>
                <Text
                  style={[
                    styles.currencyChipText,
                    toCurrency === currency && styles.currencyChipTextActive,
                  ]}>
                  {currency}
                </Text>
              </Pressable>
            ))}
          </ScrollView>
        </View>
      </View>

      <View style={styles.resultBox}>
        <Text style={styles.resultLabel}>Converted</Text>
        <Text style={styles.resultValue}>{resultText}</Text>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { gap: 10 },
  mockBadge: {
    alignSelf: 'flex-start',
    backgroundColor: '#1e293b',
    borderRadius: 999,
    paddingHorizontal: 8,
    paddingVertical: 4,
  },
  mockBadgeText: { color: '#94a3b8', fontSize: 10, textTransform: 'uppercase' },
  label: { color: '#94a3b8', fontSize: 12 },
  input: {
    backgroundColor: '#1e293b',
    borderRadius: 10,
    borderWidth: 1,
    borderColor: '#334155',
    color: '#f8fafc',
    paddingHorizontal: 12,
    paddingVertical: 10,
  },
  row: { gap: 8 },
  column: { flex: 1, gap: 6 },
  currencyRow: { gap: 8 },
  currencyChip: {
    paddingHorizontal: 10,
    paddingVertical: 8,
    borderRadius: 8,
    backgroundColor: '#1e293b',
  },
  currencyChipActive: { backgroundColor: '#2563eb' },
  currencyChipText: { color: '#cbd5e1', fontWeight: '600' },
  currencyChipTextActive: { color: '#fff' },
  resultBox: {
    marginTop: 4,
    backgroundColor: '#0b1220',
    borderRadius: 10,
    borderWidth: 1,
    borderColor: '#1f2937',
    padding: 14,
  },
  resultLabel: { color: '#94a3b8', fontSize: 12 },
  resultValue: { color: '#60a5fa', fontSize: 24, fontWeight: '700', marginTop: 4 },
});
