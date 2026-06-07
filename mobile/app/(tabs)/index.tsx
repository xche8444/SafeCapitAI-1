import { useQuery } from '@tanstack/react-query';
import { useEffect, useMemo, useState } from 'react';
import { RefreshControl, ScrollView, StyleSheet, Text } from 'react-native';

import { getErrorMessage } from '@/src/api/client';
import {
  fetchGovernmentCountries,
  fetchGovernmentGlobal,
  fetchMarketShakeSummary,
  fetchNewsSentimentSummary,
  fetchRedditPosts,
  fetchSentimentNews,
  fetchSocialSentimentSummary,
  fetchTradeComparisonStats,
  fetchWhaleTransactions,
  groupAssetsByCategory,
  resolveSubreddit,
} from '@/src/api/dashboard';
import {
  categoryToNewsMarket,
  fetchHistoricalTicker,
  fetchMarketSummary,
  fetchNewsForAsset,
  isSameAsset,
} from '@/src/api/market';
import { fetchWatchlist } from '@/src/api/watchlist';
import { CurrencyConverterCard } from '@/src/components/dashboard/CurrencyConverterCard';
import { GovernmentCard } from '@/src/components/dashboard/GovernmentCard';
import { MarketShakeCard } from '@/src/components/dashboard/MarketShakeCard';
import { MarketSummaryCard } from '@/src/components/dashboard/MarketSummaryCard';
import { NewsCard } from '@/src/components/dashboard/NewsCard';
import { PriceChart } from '@/src/components/dashboard/PriceChart';
import { SectionCard } from '@/src/components/dashboard/SectionCard';
import { SentimentGridsCard } from '@/src/components/dashboard/SentimentGridsCard';
import { SocialCard } from '@/src/components/dashboard/SocialCard';
import { TradeComparisonCard } from '@/src/components/dashboard/TradeComparisonCard';
import { WatchlistPanel } from '@/src/components/dashboard/WatchlistPanel';
import { WhalesCard } from '@/src/components/dashboard/WhalesCard';
import { useAuth } from '@/src/context/AuthContext';
import type { WatchlistAsset } from '@/src/types/watchlist';

export default function DashboardScreen() {
  const { user } = useAuth();
  const [selectedAsset, setSelectedAsset] = useState<WatchlistAsset | null>(null);
  const [comparisonCategory, setComparisonCategory] = useState<string | null>(null);

  const watchlistQuery = useQuery({
    queryKey: ['watchlist', user?.username],
    queryFn: () => fetchWatchlist(user!.username),
    enabled: !!user?.username,
  });

  const watchlistAssets = watchlistQuery.data?.assets ?? [];
  const assetGroups = useMemo(() => groupAssetsByCategory(watchlistAssets), [watchlistAssets]);
  const subreddit = useMemo(() => resolveSubreddit(selectedAsset), [selectedAsset]);

  useEffect(() => {
    const assets = watchlistQuery.data?.assets;
    if (!assets?.length) {
      setSelectedAsset(null);
      return;
    }

    setSelectedAsset((current) => {
      if (current) {
        const matched = assets.find((asset) => isSameAsset(asset, current));
        if (matched) return matched;
      }
      return assets[0];
    });
  }, [watchlistQuery.data?.assets]);

  useEffect(() => {
    if (!comparisonCategory && assetGroups.length) {
      setComparisonCategory(assetGroups[0].category);
    }
  }, [assetGroups, comparisonCategory]);

  const activeComparisonGroup = assetGroups.find((group) => group.category === comparisonCategory);

  const historicalQuery = useQuery({
    queryKey: ['historical', selectedAsset?.ticker, selectedAsset?.category],
    queryFn: () => fetchHistoricalTicker(selectedAsset!),
    enabled: !!selectedAsset,
  });

  const summaryQuery = useQuery({
    queryKey: ['market-summary', selectedAsset?.ticker, selectedAsset?.category],
    queryFn: () => fetchMarketSummary(selectedAsset!),
    enabled: !!selectedAsset,
  });

  const newsQuery = useQuery({
    queryKey: ['news', selectedAsset?.ticker, selectedAsset?.category],
    queryFn: () => fetchNewsForAsset(selectedAsset!),
    enabled: !!selectedAsset,
  });

  const socialQuery = useQuery({
    queryKey: ['social', subreddit],
    queryFn: () => fetchRedditPosts(subreddit),
    enabled: !!selectedAsset,
  });

  const governmentQuery = useQuery({
    queryKey: ['government'],
    queryFn: async () => {
      const [global, countries] = await Promise.all([
        fetchGovernmentGlobal(),
        fetchGovernmentCountries(),
      ]);
      return { global, countries: countries.countries ?? [] };
    },
  });

  const whalesQuery = useQuery({
    queryKey: ['whales', selectedAsset?.ticker],
    queryFn: () => fetchWhaleTransactions('btc'),
    enabled: selectedAsset?.category?.toLowerCase() === 'crypto',
  });

  const marketShakeQuery = useQuery({
    queryKey: ['market-shake-summary'],
    queryFn: fetchMarketShakeSummary,
  });

  const tradeComparisonQuery = useQuery({
    queryKey: ['trade-comparison', comparisonCategory, activeComparisonGroup?.tickers.join(',')],
    queryFn: () =>
      fetchTradeComparisonStats(
        activeComparisonGroup!.tickers,
        activeComparisonGroup!.historicalMarket,
      ),
    enabled: !!activeComparisonGroup?.tickers.length,
  });

  const sentimentMarket = selectedAsset
    ? categoryToNewsMarket(selectedAsset.category)
    : 'crypto';

  const newsSentimentSummaryQuery = useQuery({
    queryKey: ['news-sentiment-summary', sentimentMarket],
    queryFn: () => fetchNewsSentimentSummary(sentimentMarket),
  });

  const socialSentimentSummaryQuery = useQuery({
    queryKey: ['social-sentiment-summary'],
    queryFn: () => fetchSocialSentimentSummary(),
  });

  const sentimentNewsQuery = useQuery({
    queryKey: ['sentiment-news', selectedAsset?.ticker, selectedAsset?.category],
    queryFn: () =>
      fetchSentimentNews(
        selectedAsset ? [selectedAsset.ticker] : [],
        categoryToNewsMarket(selectedAsset!.category),
      ),
    enabled: !!selectedAsset,
  });

  const refreshing = useMemo(
    () =>
      watchlistQuery.isRefetching ||
      historicalQuery.isRefetching ||
      summaryQuery.isRefetching ||
      newsQuery.isRefetching ||
      socialQuery.isRefetching ||
      governmentQuery.isRefetching ||
      whalesQuery.isRefetching ||
      marketShakeQuery.isRefetching ||
      tradeComparisonQuery.isRefetching ||
      newsSentimentSummaryQuery.isRefetching ||
      socialSentimentSummaryQuery.isRefetching ||
      sentimentNewsQuery.isRefetching,
    [
      watchlistQuery.isRefetching,
      historicalQuery.isRefetching,
      summaryQuery.isRefetching,
      newsQuery.isRefetching,
      socialQuery.isRefetching,
      governmentQuery.isRefetching,
      whalesQuery.isRefetching,
      marketShakeQuery.isRefetching,
      tradeComparisonQuery.isRefetching,
      newsSentimentSummaryQuery.isRefetching,
      socialSentimentSummaryQuery.isRefetching,
      sentimentNewsQuery.isRefetching,
    ],
  );

  const handleRefresh = () => {
    void watchlistQuery.refetch();
    void governmentQuery.refetch();
    void marketShakeQuery.refetch();
    void newsSentimentSummaryQuery.refetch();
    void socialSentimentSummaryQuery.refetch();
    if (selectedAsset) {
      void historicalQuery.refetch();
      void summaryQuery.refetch();
      void newsQuery.refetch();
      void socialQuery.refetch();
      void sentimentNewsQuery.refetch();
      if (selectedAsset.category?.toLowerCase() === 'crypto') {
        void whalesQuery.refetch();
      }
    }
    if (activeComparisonGroup) {
      void tradeComparisonQuery.refetch();
    }
  };

  if (!user) {
    return null;
  }

  return (
    <ScrollView
      style={styles.container}
      contentContainerStyle={styles.content}
      refreshControl={<RefreshControl refreshing={refreshing} onRefresh={handleRefresh} />}>
      <Text style={styles.greeting}>Hello, {user.full_name || user.username}</Text>
      <Text style={styles.heading}>Dashboard</Text>

      <SectionCard title="Your Assets Watch List">
        <WatchlistPanel
          username={user.username}
          assets={watchlistAssets}
          selectedAsset={selectedAsset}
          onSelect={setSelectedAsset}
          loading={watchlistQuery.isLoading}
        />
      </SectionCard>

      <SectionCard title="Price History">
        <PriceChart
          data={historicalQuery.data?.data ?? []}
          loading={historicalQuery.isLoading && !!selectedAsset}
        />
      </SectionCard>

      <SectionCard title="Summary">
        <MarketSummaryCard
          asset={selectedAsset}
          summary={summaryQuery.data}
          loading={summaryQuery.isLoading && !!selectedAsset}
          error={
            summaryQuery.error
              ? getErrorMessage(summaryQuery.error)
              : summaryQuery.data && !summaryQuery.data.success
                ? summaryQuery.data.error || 'Failed to load summary'
                : null
          }
          onRetry={() => summaryQuery.refetch()}
        />
      </SectionCard>

      <SectionCard title="News">
        <NewsCard
          asset={selectedAsset}
          items={newsQuery.data?.feed ?? []}
          loading={newsQuery.isLoading && !!selectedAsset}
          error={newsQuery.error ? getErrorMessage(newsQuery.error) : null}
        />
      </SectionCard>

      <SectionCard title="Social">
        <SocialCard
          asset={selectedAsset}
          posts={socialQuery.data?.posts ?? []}
          subreddit={subreddit}
          loading={socialQuery.isLoading && !!selectedAsset}
          error={socialQuery.error ? getErrorMessage(socialQuery.error) : null}
        />
      </SectionCard>

      <SectionCard title="Government">
        <GovernmentCard
          global={governmentQuery.data?.global}
          countries={governmentQuery.data?.countries ?? []}
          loading={governmentQuery.isLoading}
          error={governmentQuery.error ? getErrorMessage(governmentQuery.error) : null}
        />
      </SectionCard>

      <SectionCard title="Whales">
        <WhalesCard
          visible={selectedAsset?.category?.toLowerCase() === 'crypto'}
          transactions={whalesQuery.data?.transactions ?? []}
          loading={whalesQuery.isLoading && selectedAsset?.category?.toLowerCase() === 'crypto'}
          error={whalesQuery.error ? getErrorMessage(whalesQuery.error) : null}
        />
      </SectionCard>

      <SectionCard title="Market Shake">
        <MarketShakeCard
          summary={marketShakeQuery.data}
          loading={marketShakeQuery.isLoading}
          error={marketShakeQuery.error ? getErrorMessage(marketShakeQuery.error) : null}
          onRefresh={() => marketShakeQuery.refetch()}
        />
      </SectionCard>

      <SectionCard title="Currency Converter">
        <CurrencyConverterCard />
      </SectionCard>

      <SectionCard title="Trade Comparison">
        <TradeComparisonCard
          groups={assetGroups}
          stats={tradeComparisonQuery.data ?? []}
          loading={tradeComparisonQuery.isLoading && !!activeComparisonGroup}
          error={tradeComparisonQuery.error ? getErrorMessage(tradeComparisonQuery.error) : null}
          selectedCategory={comparisonCategory}
          onCategoryChange={setComparisonCategory}
        />
      </SectionCard>

      <SectionCard title="Sentiment Analysis">
        <SentimentGridsCard
          newsSummary={newsSentimentSummaryQuery.data}
          socialSummary={socialSentimentSummaryQuery.data}
          newsItems={sentimentNewsQuery.data?.items ?? []}
          marketLabel={sentimentMarket}
          tickers={selectedAsset ? [selectedAsset.ticker] : []}
          loading={
            newsSentimentSummaryQuery.isLoading ||
            socialSentimentSummaryQuery.isLoading ||
            sentimentNewsQuery.isLoading
          }
          error={
            newsSentimentSummaryQuery.error
              ? getErrorMessage(newsSentimentSummaryQuery.error)
              : socialSentimentSummaryQuery.error
                ? getErrorMessage(socialSentimentSummaryQuery.error)
                : sentimentNewsQuery.error
                  ? getErrorMessage(sentimentNewsQuery.error)
                  : null
          }
        />
      </SectionCard>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#0f172a',
  },
  content: {
    paddingTop: 16,
    paddingHorizontal: 16,
    paddingBottom: 28,
  },
  greeting: {
    color: '#94a3b8',
    marginBottom: 4,
  },
  heading: {
    color: '#f8fafc',
    fontSize: 28,
    fontWeight: '700',
    marginBottom: 16,
  },
});
