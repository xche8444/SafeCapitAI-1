# Database Map

## 1. Scope

Database assets are primarily located under `backend/database/`.

This area contains:

- connection pooling
- schema SQL
- procedures
- initialization entrypoints
- data utility scripts
- payment/user/preference DB helpers

## 2. Database bootstrap path

The canonical bootstrap entry is:

- `backend/database/scripts/run_create.py`

This script:

- initializes the connection pool
- ensures required extensions
- applies schema SQL in order
- applies update scripts when schema already exists
- loads training/news seed logic
- runs procedure SQL
- runs asset preference initialization helpers
- applies admin allowlist role promotion

In Docker, `db-init` runs:

```bash
python -m database.scripts.run_create
```

## 3. Connection pooling

Pooling is defined in:

- `backend/database/db_pool.py`

Key exported helpers:

- `init_pool()`
- `get_pool()`
- `get_conn()`
- `release_conn(conn)`
- `get_cursor(...)`

Behavior summary:

- uses `ThreadedConnectionPool`
- pool size controlled by `DB_POOL_MINCONN` and `DB_POOL_MAXCONN`
- `release_conn()` now rolls back and resets connection state before returning it
- `get_cursor()` wraps commit/rollback lifecycle

Intended project rule:

- runtime DB access should go through the pool instead of ad-hoc `psycopg2.connect(...)`

## 4. Schema SQL inventory

### Core schema creation

- `backend/database/schema/create_schema.sql`

Creates schemas:

- `auth`
- `metadata`
- `raw_data`
- `clean_data`
- `reference`
- `analytics`
- `payments`

### Core tables

- `backend/database/schema/create_tables.sql`

This is the main table-definition file.

### Hypertables and indexing

- `backend/database/schema/create_hypertables.sql`
- `backend/database/schema/create_index.sql`

### Cache schema

- `backend/database/schema/create_cache_schema.sql`

Creates:

- schema `cache`
- table `cache.price_snapshot`

### Government schema

- `backend/database/schema/government_tables.sql`

Creates:

- schema `government`
- country and macro/sentiment tables

### Archive schema

- `backend/database/schema/archive_schema.sql`

Archive copies of raw/clean/analytics data, intended for long-term retention and Timescale compression use.

### Asset extension / reference expansion

- `backend/database/schema/extend_cryptocurrencies_for_assets.sql`

Extends the reference asset universe beyond crypto.

### Update / migration-like files

- `alter_20260117_influencer_admin.sql`
- `alter_20260216_influencer_codes.sql`
- `alter_20260216_referral_tracking.sql`
- `alter_otp_persistence.sql`
- `update_payment_plans.sql`
- `seed_referral_users.sql`

## 5. Schema-level table summary

## A. `auth`

Important tables:

- `auth.users`
  - core user account table
  - auth identity, active flag, timestamps, user type, influencer code

- `auth.influencer_codes`
  - referral / influencer code registry

- `auth.user_questionnaire_results`
  - questionnaire answers and personalization inputs

- `auth.user_risk_profiles`
  - derived risk profile mapping

- `auth.user_coin_preferences`
  - user-selected asset preferences

There are also dashboard/component preference related structures managed through app code and migrations.

## B. `billing`

Important tables:

- `billing.orders`
- `billing.influencer_commissions`
- `billing.influencer_balances`

Purpose:

- payment ledger
- referral commission tracking
- admin summary support

## C. `payments`

Important tables:

- `payments.plans`
- `payments.subscriptions`
- `payments.stripe_transactions`
- `payments.stripe_webhook_events`

Purpose:

- subscription catalog
- subscription state
- Stripe transaction records
- webhook idempotency and event history

## D. `metadata`

Important tables:

- `metadata.data_sources`
- `metadata.ingestion_job_log`

Purpose:

- source registry
- ingestion job tracking
- provenance for raw/clean data

## E. `reference`

Important tables:

- `reference.cryptocurrencies`
  - despite the name, this table has been extended to serve as the broader asset catalog

- `reference.risk_profiles`
- `reference.economic_events`

Purpose:

- asset universe
- static reference data
- economic calendar input

## F. `raw_data`

Important tables:

- `raw_data.raw_prices_historic`
- `raw_data.raw_news`
- `raw_data.raw_social`
- `raw_data.crypto_transactions`
- `raw_data.crypto_tx_senders`
- `raw_data.crypto_tx_receivers`

Purpose:

- first landing zone for ingested source data
- source payload retention
- provenance via `source_id` and `job_id`

## G. `clean_data`

Important tables:

- `clean_data.clean_prices_historic`
- `clean_data.clean_prices_monthly`
- `clean_data.clean_prices_realtime`
- `clean_data.clean_news`
- `clean_data.clean_social`
- `clean_data.official_announcements`
- `clean_data.stock_market_data`
- `clean_data.training_data_news`

Purpose:

- processed/normalized market data
- cleaned text/news/social datasets
- training-oriented or downstream-consumption tables

## H. `analytics`

Important tables:

- `analytics.finbert_coin_sentiment`
- `analytics.market_level_sentiment`
- `analytics.forecasts`
- `analytics.news_sentiment`
- `analytics.news_sentiment_summary`
- `analytics.market_movers`

Purpose:

- derived sentiment
- forecasts
- summary analytics

## I. `government`

Important tables:

- `government.countries`
- `government.macro_metrics`
- `government.metric_sentiment`
- `government.country_sentiment`
- `government.global_sentiment`

Purpose:

- macroeconomic data by country
- derived country and global macro sentiment views

## J. `cache`

Important table:

- `cache.price_snapshot`

Fields:

- `cache_key`
- `asset_type`
- `data` as `JSONB`
- `last_updated_at`

Purpose:

- persistent L3 cache for API/database-backed responses

## K. `archive`

Archive schema contains long-term copies of raw, clean, and analytics data with Timescale retention/compression intent.

## 6. Stored procedures / SQL functions

Defined under:

- `backend/database/procedures/data_ingestion.sql`
- `backend/database/procedures/data_processing.sql`

Important functional areas:

- ingest raw prices/news/social
- upsert economic events
- upsert stock market data
- ingest whale transaction data
- process clean prices/news/social
- process sentiment summaries and market movers

These procedures are part of the ETL chain that the `data/` scripts rely on.

## 7. Python DB utility scripts

Important scripts under `backend/database/scripts/`:

- `run_create.py`
  - schema/procedure bootstrap

- `data_request.py`
  - primary read-side helper for prices, news, social, sentiment, forecasts

- `data_ingestion.py`
  - write-side helper for ingestion paths

- `data_archival.py`
  - archive movement/compression helper

- `user_auth.py`
  - auth CRUD, token-related DB support

- `user_preference.py`
  - preference persistence

- `payment_operations.py`
  - payment/subscription operations

- `influencer_commission.py`
  - referral commission logic

- `migrate_asset_preferences.py`
  - data migration/support for expanded asset categories

- `clean_and_reset_assets.py`
  - asset reference cleanup/reset

- `training_data_news.py`
  - training/news seed helper

## 8. Initialization sequence in practice

Typical Docker initialization order:

1. `db` starts
2. `db-init` runs `run_create.py`
3. schemas/tables/procedures are created or updated
4. `backend` starts with pool + cache
5. `data` waits for `auth.users` to exist, then starts scheduler

## 9. Important design notes

- `reference.cryptocurrencies` is now a broader asset reference table despite the historical name.
- The cache layer is persisted in SQL, not just Redis.
- Payments and referral accounting are now first-class database concerns, not side tables outside the main schema set.
- Government sentiment is a separate schema, not mixed into general analytics tables.

## 10. Recommended reading order for database contributors

1. `backend/database/scripts/run_create.py`
2. `backend/database/db_pool.py`
3. `backend/database/schema/create_schema.sql`
4. `backend/database/schema/create_tables.sql`
5. `backend/database/schema/government_tables.sql`
6. `backend/database/schema/create_cache_schema.sql`
7. `backend/database/procedures/data_ingestion.sql`
8. `backend/database/procedures/data_processing.sql`
