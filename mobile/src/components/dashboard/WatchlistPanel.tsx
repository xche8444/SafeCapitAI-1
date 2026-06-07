import { useQueryClient } from '@tanstack/react-query';
import { useEffect, useMemo, useState } from 'react';
import {
  ActivityIndicator,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';

import { getErrorMessage } from '@/src/api/client';
import { getAssetKey, isSameAsset } from '@/src/api/market';
import {
  addWatchlistAsset,
  removeWatchlistAsset,
  searchAssets,
} from '@/src/api/watchlist';
import {
  assetAlreadyInWatchlist,
  CATEGORY_LABELS,
  CATEGORY_OPTIONS,
  dedupeAssets,
  HOT_ASSET_SEEDS,
  normalizeWatchlistAsset,
} from '@/src/utils/dashboard';
import type { WatchlistAsset } from '@/src/types/watchlist';

type WatchlistPanelProps = {
  username: string;
  assets: WatchlistAsset[];
  selectedAsset: WatchlistAsset | null;
  onSelect: (asset: WatchlistAsset | null) => void;
  loading?: boolean;
};

function categoryBadgeStyle(category: string) {
  switch (category) {
    case 'stock':
      return styles.badgeStock;
    case 'forex':
      return styles.badgeForex;
    case 'futures':
      return styles.badgeFutures;
    default:
      return styles.badgeCrypto;
  }
}

export function WatchlistPanel({
  username,
  assets,
  selectedAsset,
  onSelect,
  loading = false,
}: WatchlistPanelProps) {
  const queryClient = useQueryClient();
  const [searchTerm, setSearchTerm] = useState('');
  const [pickerOpen, setPickerOpen] = useState(false);
  const [activeCategory, setActiveCategory] = useState<(typeof CATEGORY_OPTIONS)[number]>('crypto');
  const [searchResults, setSearchResults] = useState<WatchlistAsset[]>([]);
  const [searching, setSearching] = useState(false);
  const [mutatingKey, setMutatingKey] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const normalizedAssets = useMemo(() => dedupeAssets(assets), [assets]);
  const watchlistKeys = useMemo(
    () => new Set(normalizedAssets.map((asset) => getAssetKey(asset))),
    [normalizedAssets],
  );

  useEffect(() => {
    const query = searchTerm.trim();
    if (!pickerOpen || query.length < 2) {
      setSearchResults([]);
      setSearching(false);
      return;
    }

    const timer = setTimeout(async () => {
      setSearching(true);
      setActionError(null);
      try {
        const response = await searchAssets(query, activeCategory, 20);
        setSearchResults(dedupeAssets(response.assets ?? []));
      } catch (error) {
        setSearchResults([]);
        setActionError(getErrorMessage(error));
      } finally {
        setSearching(false);
      }
    }, 350);

    return () => clearTimeout(timer);
  }, [searchTerm, activeCategory, pickerOpen]);

  const pickerAssets = useMemo(() => {
    if (searchTerm.trim().length >= 2) {
      return searchResults;
    }
    return HOT_ASSET_SEEDS[activeCategory] ?? [];
  }, [activeCategory, searchResults, searchTerm]);

  const filteredWatchlist = useMemo(() => {
    const query = searchTerm.trim().toLowerCase();
    // Keep the saved list visible while the add-asset picker is open.
    if (!query || pickerOpen) return normalizedAssets;
    return normalizedAssets.filter((asset) => {
      const haystack = `${asset.name} ${asset.ticker} ${asset.category}`.toLowerCase();
      return haystack.includes(query);
    });
  }, [normalizedAssets, pickerOpen, searchTerm]);

  const refreshWatchlist = async () => {
    await queryClient.invalidateQueries({ queryKey: ['watchlist', username] });
  };

  const handleAdd = async (asset: WatchlistAsset) => {
    const normalized = normalizeWatchlistAsset(asset);
    if (assetAlreadyInWatchlist(normalizedAssets, normalized)) {
      onSelect(normalized);
      setPickerOpen(false);
      setSearchTerm('');
      return;
    }

    setMutatingKey(getAssetKey(normalized));
    setActionError(null);
    try {
      const response = await addWatchlistAsset(username, {
        ticker: normalized.ticker,
        category: normalized.category,
        name: normalized.name,
      });
      const added = normalizeWatchlistAsset(response.asset || normalized);
      onSelect(added);
      setSearchTerm('');
      setPickerOpen(false);
      await refreshWatchlist();
    } catch (error) {
      setActionError(getErrorMessage(error));
    } finally {
      setMutatingKey(null);
    }
  };

  const handleRemove = async (asset: WatchlistAsset) => {
    const normalized = normalizeWatchlistAsset(asset);
    setMutatingKey(getAssetKey(normalized));
    setActionError(null);
    try {
      await removeWatchlistAsset(username, {
        ticker: normalized.ticker,
        category: normalized.category,
        name: normalized.name,
      });
      const remaining = normalizedAssets.filter((item) => !isSameAsset(item, normalized));
      onSelect(isSameAsset(selectedAsset, normalized) ? remaining[0] ?? null : selectedAsset);
      await refreshWatchlist();
    } catch (error) {
      setActionError(getErrorMessage(error));
    } finally {
      setMutatingKey(null);
    }
  };

  if (loading) {
    return (
      <View style={styles.centered}>
        <ActivityIndicator color="#2563eb" />
        <Text style={styles.muted}>Loading your watchlist...</Text>
      </View>
    );
  }

  return (
    <View style={styles.container}>
      <TextInput
        style={styles.searchInput}
        placeholder="Search or add assets..."
        placeholderTextColor="#64748b"
        value={searchTerm}
        onChangeText={(value) => {
          setSearchTerm(value);
          setPickerOpen(true);
        }}
        onFocus={() => setPickerOpen(true)}
        autoCapitalize="none"
        autoCorrect={false}
      />

      {pickerOpen ? (
        <View style={styles.pickerCard}>
          <ScrollView
            horizontal
            showsHorizontalScrollIndicator={false}
            contentContainerStyle={styles.categoryRow}>
            {CATEGORY_OPTIONS.map((category) => (
              <Pressable
                key={category}
                style={[styles.categoryChip, activeCategory === category && styles.categoryChipActive]}
                onPress={() => setActiveCategory(category)}>
                <Text
                  style={[
                    styles.categoryChipText,
                    activeCategory === category && styles.categoryChipTextActive,
                  ]}>
                  {CATEGORY_LABELS[category] || category}
                </Text>
              </Pressable>
            ))}
          </ScrollView>

          <View style={styles.pickerHeader}>
            <Text style={styles.pickerHeaderText}>
              {searchTerm.trim() ? 'Search results' : `Top ${CATEGORY_LABELS[activeCategory]}`}
            </Text>
            {searching ? <Text style={styles.pickerHeaderText}>Searching...</Text> : null}
          </View>

          <ScrollView style={styles.pickerScroll} nestedScrollEnabled>
            {pickerAssets.length ? (
              pickerAssets.map((asset) => {
                const normalized = normalizeWatchlistAsset(asset);
                const key = getAssetKey(normalized);
                const alreadyAdded = watchlistKeys.has(key);
                return (
                  <View key={`picker-${key}`} style={styles.pickerRow}>
                    <View style={styles.pickerInfo}>
                      <View style={styles.pickerTopLine}>
                        <Text style={[styles.categoryBadge, categoryBadgeStyle(normalized.category)]}>
                          {(CATEGORY_LABELS[normalized.category] || normalized.category).toUpperCase()}
                        </Text>
                        <Text style={styles.pickerTicker}>{normalized.ticker}</Text>
                      </View>
                      <Text style={styles.pickerName}>{normalized.name}</Text>
                    </View>
                    <Pressable
                      style={[styles.addButton, alreadyAdded && styles.addButtonDisabled]}
                      onPress={() => handleAdd(normalized)}
                      disabled={alreadyAdded || mutatingKey === key}>
                      <Text style={styles.addButtonText}>
                        {mutatingKey === key ? '...' : alreadyAdded ? 'Added' : 'Add'}
                      </Text>
                    </Pressable>
                  </View>
                );
              })
            ) : (
              <Text style={styles.pickerEmpty}>
                No assets found. Try another query or switch market tabs.
              </Text>
            )}
          </ScrollView>

          <Pressable style={styles.closePickerButton} onPress={() => setPickerOpen(false)}>
            <Text style={styles.closePickerText}>Done adding assets</Text>
          </Pressable>
        </View>
      ) : null}

      {actionError ? <Text style={styles.error}>{actionError}</Text> : null}

      <View style={styles.watchlistCard}>
        {filteredWatchlist.length ? (
          <ScrollView style={styles.watchlistScroll} nestedScrollEnabled>
            {filteredWatchlist.map((asset) => {
              const normalized = normalizeWatchlistAsset(asset);
              const key = getAssetKey(normalized);
              const selected = isSameAsset(normalized, selectedAsset);
              return (
                <View
                  key={key}
                  style={[styles.watchlistRow, selected && styles.watchlistRowSelected]}>
                  <Pressable style={styles.watchlistMain} onPress={() => onSelect(normalized)}>
                    <View style={styles.pickerTopLine}>
                      <Text style={[styles.categoryBadge, categoryBadgeStyle(normalized.category)]}>
                        {(CATEGORY_LABELS[normalized.category] || normalized.category).toUpperCase()}
                      </Text>
                      {!normalized.reference_is_active ? (
                        <Text style={styles.legacyBadge}>Legacy</Text>
                      ) : null}
                    </View>
                    <Text style={styles.watchlistName}>{normalized.name}</Text>
                    <Text style={styles.watchlistTicker}>{normalized.ticker}</Text>
                  </Pressable>
                  <Pressable
                    style={styles.removeButton}
                    onPress={() => handleRemove(normalized)}
                    disabled={mutatingKey === key}>
                    <Text style={styles.removeButtonText}>×</Text>
                  </Pressable>
                </View>
              );
            })}
          </ScrollView>
        ) : (
          <Text style={styles.empty}>
            Your watchlist is empty. Use the search box above to add assets.
          </Text>
        )}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { gap: 12 },
  centered: { alignItems: 'center', paddingVertical: 16, gap: 8 },
  muted: { color: '#94a3b8' },
  searchInput: {
    backgroundColor: '#1e293b',
    borderRadius: 12,
    borderWidth: 1,
    borderColor: '#334155',
    color: '#f8fafc',
    paddingHorizontal: 14,
    paddingVertical: 12,
  },
  pickerCard: {
    backgroundColor: '#0b1220',
    borderRadius: 14,
    borderWidth: 1,
    borderColor: '#334155',
    overflow: 'hidden',
  },
  categoryRow: { gap: 8, padding: 12, paddingBottom: 8 },
  categoryChip: {
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 10,
    backgroundColor: '#1e293b',
  },
  categoryChipActive: { backgroundColor: '#2563eb' },
  categoryChipText: { color: '#cbd5e1', fontSize: 12, fontWeight: '600' },
  categoryChipTextActive: { color: '#fff' },
  pickerHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    paddingHorizontal: 12,
    paddingBottom: 8,
  },
  pickerHeaderText: { color: '#94a3b8', fontSize: 12 },
  pickerScroll: { maxHeight: 220 },
  pickerRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 12,
    paddingVertical: 10,
    borderTopWidth: 1,
    borderTopColor: '#1f2937',
    gap: 12,
  },
  pickerInfo: { flex: 1 },
  pickerTopLine: { flexDirection: 'row', alignItems: 'center', gap: 8, flexWrap: 'wrap' },
  categoryBadge: {
    fontSize: 10,
    fontWeight: '700',
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 6,
    overflow: 'hidden',
    color: '#f8fafc',
  },
  badgeCrypto: { backgroundColor: '#854d0e' },
  badgeStock: { backgroundColor: '#1d4ed8' },
  badgeForex: { backgroundColor: '#166534' },
  badgeFutures: { backgroundColor: '#9a3412' },
  pickerTicker: { color: '#cbd5e1', fontSize: 12, fontFamily: 'monospace' },
  pickerName: { color: '#f8fafc', fontSize: 14, fontWeight: '600', marginTop: 4 },
  addButton: {
    borderWidth: 1,
    borderColor: '#334155',
    borderRadius: 8,
    paddingHorizontal: 12,
    paddingVertical: 8,
    backgroundColor: '#1e293b',
  },
  addButtonDisabled: { opacity: 0.5 },
  addButtonText: { color: '#f8fafc', fontSize: 12, fontWeight: '600' },
  pickerEmpty: { color: '#94a3b8', padding: 16, textAlign: 'center' },
  closePickerButton: {
    borderTopWidth: 1,
    borderTopColor: '#1f2937',
    paddingVertical: 12,
    alignItems: 'center',
  },
  closePickerText: { color: '#60a5fa', fontWeight: '600' },
  watchlistCard: {
    minHeight: 180,
    maxHeight: 320,
    borderRadius: 14,
    borderWidth: 1,
    borderColor: '#1f2937',
    backgroundColor: '#111827',
    overflow: 'hidden',
  },
  watchlistScroll: { flexGrow: 0 },
  watchlistRow: {
    flexDirection: 'row',
    alignItems: 'stretch',
    borderBottomWidth: 1,
    borderBottomColor: '#1f2937',
  },
  watchlistRowSelected: { backgroundColor: 'rgba(37, 99, 235, 0.12)' },
  watchlistMain: {
    flex: 1,
    paddingHorizontal: 14,
    paddingVertical: 12,
  },
  watchlistName: { color: '#f8fafc', fontSize: 14, fontWeight: '600', marginTop: 6 },
  watchlistTicker: { color: '#94a3b8', fontSize: 12, marginTop: 4, fontFamily: 'monospace' },
  legacyBadge: {
    color: '#fbbf24',
    fontSize: 10,
    fontWeight: '700',
    backgroundColor: 'rgba(245, 158, 11, 0.12)',
    paddingHorizontal: 6,
    paddingVertical: 2,
    borderRadius: 6,
    overflow: 'hidden',
  },
  removeButton: {
    width: 44,
    alignItems: 'center',
    justifyContent: 'center',
    borderLeftWidth: 1,
    borderLeftColor: '#1f2937',
  },
  removeButtonText: { color: '#f87171', fontSize: 22, fontWeight: '700', lineHeight: 24 },
  empty: {
    color: '#94a3b8',
    textAlign: 'center',
    paddingHorizontal: 16,
    paddingVertical: 28,
    lineHeight: 20,
  },
  error: { color: '#f87171', fontSize: 12 },
});
