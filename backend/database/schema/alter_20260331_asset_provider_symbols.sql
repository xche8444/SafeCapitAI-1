ALTER TABLE reference.cryptocurrencies
    ADD COLUMN IF NOT EXISTS category VARCHAR(50) DEFAULT 'crypto';

UPDATE reference.cryptocurrencies
SET category = 'crypto'
WHERE category IS NULL;

CREATE TABLE IF NOT EXISTS reference.asset_provider_symbols (
    mapping_id BIGSERIAL PRIMARY KEY,
    asset_id BIGINT REFERENCES reference.cryptocurrencies(crypto_id) ON DELETE CASCADE,
    canonical_symbol TEXT NOT NULL,
    asset_category TEXT NOT NULL CHECK (asset_category IN ('crypto', 'stock', 'forex', 'futures', 'market')),
    provider TEXT NOT NULL,
    provider_symbol TEXT NOT NULL,
    provider_type TEXT NOT NULL DEFAULT 'market_data' CHECK (provider_type IN ('market_data', 'news', 'macro', 'reference')),
    is_primary BOOLEAN NOT NULL DEFAULT FALSE,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ DEFAULT now(),
    last_updated_at TIMESTAMPTZ DEFAULT now(),
    CONSTRAINT ux_asset_provider_symbols UNIQUE (canonical_symbol, asset_category, provider)
);

CREATE INDEX IF NOT EXISTS idx_asset_provider_symbols_asset_provider
    ON reference.asset_provider_symbols (asset_id, provider);

CREATE INDEX IF NOT EXISTS idx_asset_provider_symbols_provider_lookup
    ON reference.asset_provider_symbols (provider, asset_category, provider_symbol);

INSERT INTO metadata.data_sources (name, type, base_url, description)
SELECT
    'Financial Modeling Prep',
    'Price',
    'https://financialmodelingprep.com/stable/',
    'Financial Modeling Prep provides quote, historical price, index, forex, commodity, and cryptocurrency data through a unified API.'
WHERE NOT EXISTS (
    SELECT 1
    FROM metadata.data_sources
    WHERE UPPER(name) = 'FINANCIAL MODELING PREP'
);

WITH asset_rows AS (
    SELECT
        c.crypto_id AS asset_id,
        COALESCE(c.category, 'crypto') AS asset_category,
        UPPER(COALESCE(NULLIF(c.symbol_binance, ''), NULLIF(c.symbol_coingecko, ''), c.name)) AS raw_symbol_binance,
        UPPER(COALESCE(NULLIF(c.symbol_coingecko, ''), NULLIF(c.symbol_binance, ''), c.name)) AS raw_symbol_coingecko,
        c.name
    FROM reference.cryptocurrencies c
    WHERE COALESCE(c.is_active, TRUE) = TRUE
),
primary_mappings AS (
    SELECT
        asset_id,
        CASE
            WHEN asset_category = 'crypto' THEN regexp_replace(raw_symbol_binance, '(USDT|USDC|BUSD|USD)$', '', 'g')
            WHEN asset_category = 'forex' THEN regexp_replace(raw_symbol_coingecko, '[^A-Z0-9]', '', 'g')
            WHEN asset_category = 'futures' AND (
                regexp_replace(raw_symbol_coingecko, '[^A-Z0-9]', '', 'g') IN ('XAUUSD', 'GOLD', 'GC')
                OR name ILIKE '%gold%'
            ) THEN 'GOLD'
            WHEN asset_category = 'futures' AND (
                regexp_replace(raw_symbol_coingecko, '[^A-Z0-9]', '', 'g') IN ('XAGUSD', 'SILVER', 'SI')
                OR name ILIKE '%silver%'
            ) THEN 'SILVER'
            ELSE regexp_replace(raw_symbol_coingecko, '[^A-Z0-9.\-]', '', 'g')
        END AS canonical_symbol,
        asset_category,
        'fmp' AS provider,
        CASE
            WHEN asset_category = 'crypto' THEN regexp_replace(raw_symbol_binance, '(USDT|USDC|BUSD|USD)$', '', 'g') || 'USD'
            WHEN asset_category = 'stock' THEN regexp_replace(raw_symbol_binance, '\s+', '', 'g')
            WHEN asset_category = 'forex' THEN regexp_replace(raw_symbol_coingecko, '[^A-Z0-9]', '', 'g')
            WHEN asset_category = 'futures' AND (
                regexp_replace(raw_symbol_coingecko, '[^A-Z0-9]', '', 'g') IN ('XAUUSD', 'GOLD', 'GC')
                OR name ILIKE '%gold%'
            ) THEN 'GCUSD'
            WHEN asset_category = 'futures' AND (
                regexp_replace(raw_symbol_coingecko, '[^A-Z0-9]', '', 'g') IN ('XAGUSD', 'SILVER', 'SI')
                OR name ILIKE '%silver%'
            ) THEN 'SIUSD'
            ELSE regexp_replace(raw_symbol_coingecko, '[^A-Z0-9.\-]', '', 'g')
        END AS provider_symbol,
        jsonb_build_object(
            'seeded_from', 'alter_20260331_asset_provider_symbols',
            'source', 'reference.cryptocurrencies'
        ) AS metadata
    FROM asset_rows
),
alias_mappings AS (
    SELECT
        asset_id,
        'XAUUSD' AS canonical_symbol,
        'futures' AS asset_category,
        'fmp' AS provider,
        'GCUSD' AS provider_symbol,
        jsonb_build_object(
            'seeded_from', 'alter_20260331_asset_provider_symbols',
            'alias_of', 'GOLD'
        ) AS metadata
    FROM primary_mappings
    WHERE asset_category = 'futures' AND canonical_symbol = 'GOLD'
    UNION ALL
    SELECT
        NULL::BIGINT AS asset_id,
        alias_symbol AS canonical_symbol,
        'futures' AS asset_category,
        'fmp' AS provider,
        provider_symbol,
        jsonb_build_object(
            'seeded_from', 'alter_20260331_asset_provider_symbols',
            'synthetic', TRUE
        ) AS metadata
    FROM (
        VALUES
            ('SILVER', 'SIUSD'),
            ('XAGUSD', 'SIUSD')
    ) AS futures_aliases(alias_symbol, provider_symbol)
    UNION ALL
    SELECT
        NULL::BIGINT AS asset_id,
        alias_symbol AS canonical_symbol,
        'market' AS asset_category,
        'fmp' AS provider,
        provider_symbol,
        jsonb_build_object(
            'seeded_from', 'alter_20260331_asset_provider_symbols',
            'synthetic', TRUE
        ) AS metadata
    FROM (
        VALUES
            ('MARKET', '^GSPC'),
            ('SP500', '^GSPC'),
            ('SPX', '^GSPC'),
            ('NASDAQ', '^IXIC'),
            ('DOW', '^DJI')
    ) AS market_aliases(alias_symbol, provider_symbol)
),
all_mappings AS (
    SELECT asset_id, canonical_symbol, asset_category, provider, provider_symbol, TRUE AS is_primary, metadata
    FROM primary_mappings
    UNION ALL
    SELECT asset_id, canonical_symbol, asset_category, provider, provider_symbol, FALSE AS is_primary, metadata
    FROM alias_mappings
)
INSERT INTO reference.asset_provider_symbols (
    asset_id,
    canonical_symbol,
    asset_category,
    provider,
    provider_symbol,
    provider_type,
    is_primary,
    metadata
)
SELECT
    asset_id,
    canonical_symbol,
    asset_category,
    provider,
    provider_symbol,
    'market_data',
    is_primary,
    metadata
FROM all_mappings
WHERE canonical_symbol IS NOT NULL
  AND canonical_symbol <> ''
  AND provider_symbol IS NOT NULL
  AND provider_symbol <> ''
ON CONFLICT (canonical_symbol, asset_category, provider) DO UPDATE
SET
    asset_id = COALESCE(EXCLUDED.asset_id, reference.asset_provider_symbols.asset_id),
    provider_symbol = EXCLUDED.provider_symbol,
    provider_type = EXCLUDED.provider_type,
    is_primary = EXCLUDED.is_primary,
    metadata = reference.asset_provider_symbols.metadata || EXCLUDED.metadata,
    last_updated_at = NOW();
