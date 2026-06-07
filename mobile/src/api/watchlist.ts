import { apiClient, v1Client } from '@/src/api/client';
import type { WatchlistAsset, WatchlistResponse } from '@/src/types/watchlist';

export type AssetSearchResponse = {
  success: boolean;
  count?: number;
  assets: WatchlistAsset[];
  message?: string;
};

export type WatchlistMutationResponse = {
  success: boolean;
  message?: string;
  asset?: WatchlistAsset;
};

export async function fetchWatchlist(username: string): Promise<WatchlistResponse> {
  const { data } = await v1Client.get<WatchlistResponse>(`/users/${username}/preference-assets`);
  return data;
}

export async function addWatchlistAsset(
  username: string,
  asset: Pick<WatchlistAsset, 'ticker' | 'category' | 'name'>,
): Promise<WatchlistMutationResponse> {
  const { data } = await v1Client.post<WatchlistMutationResponse>(
    `/users/${username}/watchlist-assets`,
    asset,
  );
  return data;
}

export async function removeWatchlistAsset(
  username: string,
  asset: Pick<WatchlistAsset, 'ticker' | 'category' | 'name'>,
): Promise<WatchlistMutationResponse> {
  const { data } = await v1Client.delete<WatchlistMutationResponse>(
    `/users/${username}/watchlist-assets`,
    { data: asset },
  );
  return data;
}

export async function searchAssets(
  query: string,
  market?: string,
  limit = 20,
): Promise<AssetSearchResponse> {
  const { data } = await apiClient.get<AssetSearchResponse>('/assets/search', {
    params: { query, market, limit },
  });
  return data;
}
