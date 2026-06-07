import { ActivityIndicator, ScrollView, StyleSheet, Text, View } from 'react-native';

import type { GovernmentCountry, GovernmentGlobalResponse } from '@/src/api/dashboard';
import { countryFlag } from '@/src/utils/dashboard';

type GovernmentCardProps = {
  global?: GovernmentGlobalResponse | null;
  countries: GovernmentCountry[];
  loading?: boolean;
  error?: string | null;
};

function sentimentStyle(label?: string) {
  const normalized = (label || '').toLowerCase();
  if (normalized === 'positive') return styles.positive;
  if (normalized === 'negative') return styles.negative;
  return styles.neutral;
}

export function GovernmentCard({
  global,
  countries,
  loading = false,
  error = null,
}: GovernmentCardProps) {
  if (loading) {
    return (
      <View style={styles.centered}>
        <ActivityIndicator color="#2563eb" />
        <Text style={styles.muted}>Loading government data...</Text>
      </View>
    );
  }

  if (error) {
    return <Text style={styles.error}>{error}</Text>;
  }

  return (
    <View style={styles.container}>
      {global ? (
        <View style={styles.globalCard}>
          <View>
            <Text style={styles.globalLabel}>Global Score</Text>
            <Text style={styles.globalScore}>
              {global.global_score && global.global_score > 0 ? '+' : ''}
              {Number(global.global_score || 0).toFixed(4)}
            </Text>
          </View>
          <View style={styles.globalRight}>
            <View style={[styles.badge, sentimentStyle(global.global_label)]}>
              <Text style={styles.badgeText}>{global.global_label || 'Neutral'}</Text>
            </View>
            <Text style={styles.meta}>{global.countries_count || countries.length} countries</Text>
          </View>
        </View>
      ) : null}

      <ScrollView style={styles.countryList} nestedScrollEnabled>
        {countries.slice(0, 12).map((country) => (
          <View key={country.country_code} style={styles.countryRow}>
            <Text style={styles.flag}>{countryFlag(country.country_code)}</Text>
            <View style={styles.countryInfo}>
              <Text style={styles.countryName}>
                {country.country_name || country.country_code}
              </Text>
              <Text style={styles.countryMeta}>
                {country.article_count ?? 0} articles
              </Text>
            </View>
            <View style={styles.countryRight}>
              <Text style={styles.countryScore}>
                {country.score && country.score > 0 ? '+' : ''}
                {Number(country.score || 0).toFixed(3)}
              </Text>
              <View style={[styles.badgeSmall, sentimentStyle(country.label)]}>
                <Text style={styles.badgeSmallText}>{country.label || 'Neutral'}</Text>
              </View>
            </View>
          </View>
        ))}
      </ScrollView>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { gap: 12 },
  centered: { alignItems: 'center', gap: 8 },
  muted: { color: '#94a3b8' },
  error: { color: '#f87171' },
  globalCard: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    backgroundColor: '#0b1220',
    borderRadius: 12,
    borderWidth: 1,
    borderColor: '#1f2937',
    padding: 14,
  },
  globalLabel: { color: '#94a3b8', fontSize: 11, textTransform: 'uppercase' },
  globalScore: { color: '#f8fafc', fontSize: 22, fontWeight: '700', marginTop: 4 },
  globalRight: { alignItems: 'flex-end' },
  meta: { color: '#94a3b8', fontSize: 12, marginTop: 4 },
  countryList: { maxHeight: 260 },
  countryRow: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingVertical: 10,
    borderBottomWidth: 1,
    borderBottomColor: '#1f2937',
    gap: 10,
  },
  flag: { fontSize: 20 },
  countryInfo: { flex: 1 },
  countryName: { color: '#f8fafc', fontWeight: '600' },
  countryMeta: { color: '#94a3b8', fontSize: 12, marginTop: 2 },
  countryRight: { alignItems: 'flex-end' },
  countryScore: { color: '#f8fafc', fontWeight: '600' },
  badge: {
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 999,
    overflow: 'hidden',
  },
  badgeText: { fontSize: 12, fontWeight: '600', color: '#f8fafc' },
  badgeSmall: {
    paddingHorizontal: 6,
    paddingVertical: 2,
    borderRadius: 999,
    marginTop: 4,
    overflow: 'hidden',
  },
  badgeSmallText: { fontSize: 10, fontWeight: '600', color: '#f8fafc' },
  positive: { backgroundColor: '#14532d' },
  negative: { backgroundColor: '#7f1d1d' },
  neutral: { backgroundColor: '#78350f' },
});
