-- Cache schema: persists API/DB response snapshots (L3 of the multi-level cache).
-- Used by market, news, social, and reference-data endpoints.

CREATE SCHEMA IF NOT EXISTS cache;

CREATE TABLE IF NOT EXISTS cache.price_snapshot (
    cache_key        TEXT        PRIMARY KEY,
    asset_type       VARCHAR(20) NOT NULL,
    data             JSONB       NOT NULL,
    last_updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

COMMENT ON TABLE cache.price_snapshot IS
    'L3 persistent cache for API and DB-backed responses. '
    'Populated by cache helpers and refresh workers; read on Redis/L1 cache miss.';

CREATE INDEX IF NOT EXISTS idx_price_snapshot_updated
    ON cache.price_snapshot (last_updated_at DESC);
