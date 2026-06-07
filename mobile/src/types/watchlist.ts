export type WatchlistAsset = {
  crypto_id?: number | null;
  ticker: string;
  name: string;
  category: 'crypto' | 'stock' | 'forex' | 'futures' | string;
  selected_at?: string | null;
  last_updated_at?: string | null;
  reference_is_active?: boolean;
};

export type WatchlistResponse = {
  success: boolean;
  count?: number;
  assets: WatchlistAsset[];
  message?: string;
};
