import { ActivityIndicator, Linking, Pressable, StyleSheet, Text, View } from 'react-native';

import type { RedditPost } from '@/src/api/dashboard';
import type { WatchlistAsset } from '@/src/types/watchlist';

type SocialCardProps = {
  asset: WatchlistAsset | null;
  posts: RedditPost[];
  subreddit: string;
  loading?: boolean;
  error?: string | null;
};

export function SocialCard({ asset, posts, subreddit, loading = false, error = null }: SocialCardProps) {
  if (!asset) {
    return <Text style={styles.muted}>Select an asset to load social posts.</Text>;
  }

  if (loading) {
    return (
      <View style={styles.centered}>
        <ActivityIndicator color="#2563eb" />
        <Text style={styles.muted}>Loading r/{subreddit}...</Text>
      </View>
    );
  }

  if (error) {
    return <Text style={styles.error}>{error}</Text>;
  }

  if (!posts.length) {
    return <Text style={styles.muted}>No social posts found for r/{subreddit}.</Text>;
  }

  return (
    <View style={styles.list}>
      {posts.slice(0, 8).map((post, index) => (
        <Pressable
          key={post.id || `${post.title}-${index}`}
          style={styles.item}
          onPress={() => {
            const url = post.url || post.permalink;
            if (url) void Linking.openURL(url.startsWith('http') ? url : `https://reddit.com${url}`);
          }}>
          <Text style={styles.title}>{post.title || 'Untitled post'}</Text>
          <View style={styles.metaRow}>
            <Text style={styles.meta}>r/{post.subreddit || subreddit}</Text>
            <Text style={styles.meta}>↑ {post.score ?? 0}</Text>
            <Text style={styles.meta}>💬 {post.num_comments ?? 0}</Text>
          </View>
          {post.sentiment_label ? (
            <Text style={styles.sentiment}>{post.sentiment_label}</Text>
          ) : null}
        </Pressable>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  list: { gap: 12 },
  item: {
    paddingBottom: 12,
    borderBottomWidth: 1,
    borderBottomColor: '#1f2937',
  },
  title: { color: '#f8fafc', fontSize: 15, fontWeight: '600', marginBottom: 6 },
  metaRow: { flexDirection: 'row', gap: 12 },
  meta: { color: '#94a3b8', fontSize: 12 },
  sentiment: { color: '#60a5fa', fontSize: 12, marginTop: 4, textTransform: 'capitalize' },
  centered: { alignItems: 'center', gap: 8 },
  muted: { color: '#94a3b8' },
  error: { color: '#f87171' },
});
