# Data Pipeline Map

## 1. Scope

The `data/` module is the scheduled ingestion and scraping subsystem for the project.

It is responsible for feeding the backend/database with:

- market price data
- news articles
- Reddit/social content
- YouTube and Telegram scraped content
- update/reference asset data
- archival and downstream analysis triggers

## 2. Main entry files

- `data/start-data.sh`
- `data/wait-for-db-init.sh`
- `data/scheduler.py`

In Docker, the `data` container ultimately starts `python data/scheduler.py` after the database is reachable and initialized.

## 3. Startup chain

### `data/start-data.sh`

Responsibilities:

- normalize shell file line endings
- ensure execute permissions
- chain into `wait-for-db-init.sh`

### `data/wait-for-db-init.sh`

Responsibilities:

- wait for PostgreSQL connectivity
- wait for `auth.users` table to exist
- start `data/scheduler.py`

This script is the operational barrier preventing ingestion jobs from starting before schema initialization is complete.

## 4. Scheduler

Main scheduler file:

- `data/scheduler.py`

Technology:

- `APScheduler`

Behavior:

- waits briefly on boot
- runs a startup sequence of scripts in fixed order
- then schedules recurring jobs using cron and interval triggers

## 5. Startup sequence

Current startup jobs, in order:

1. `data/news_ingestion.py`
2. `data/reddit_ingest.py`
3. `data/RedditScrapper.py`
4. `data/update_crypto.py`
5. `data/binance_historic_ingestion.py`
6. `data/binance_ingestion.py`
7. `data/coinGecko_ingestion.py`
8. `data/CryptoPanic_CoinCompare.py`
9. `data/youTubeScrapper.py`
10. `data/telegramScrapper.py`
11. `ai/forecasting/src/multicoin_run_pipeline.py`
12. `ai/sentiment/src/coins_and_market_sentiment_analysis.py`
13. `backend/database/scripts/data_archival.py`

Operational note:

- `data/update_crypto.py` is treated as critical and can stop the sequence if it fails after retries.

Repository consistency note:

- `ai/forecasting/src/multicoin_run_pipeline.py` is referenced by the scheduler but the current repository does not contain an `ai/forecasting/` directory. This is a real gap between scheduler configuration and checked-in files.

## 6. Recurring jobs

### Weekly

- `update_crypto.py`

### Daily

- `binance_historic_ingestion.py`
- `data_archival.py`
- `reddit_ingest.py`

### Frequent interval jobs

- `binance_ingestion.py`: every 60 seconds
- `coinGecko_ingestion.py`: every 5 minutes
- `news_ingestion.py`: every 60 minutes
- `youTubeScrapper.py`: hourly
- `telegramScrapper.py`: hourly
- `RedditScrapper.py`: hourly
- `ai/forecasting/src/multicoin_run_pipeline.py`: hourly, but file currently missing
- `ai/sentiment/src/coins_and_market_sentiment_analysis.py`: hourly
- `CryptoPanic_CoinCompare.py`: every 12 hours

## 7. Important ingestion scripts

### Market data

- `data/binance_ingestion.py`
  - near-real-time Binance ingestion

- `data/binance_historic_ingestion.py`
  - historic backfill or periodic historical refresh

- `data/coinGecko_ingestion.py`
  - CoinGecko market data ingestion

- `data/coinGeckoHistoricDataOneYear.py`
  - one-year historical helper dataset generation

- `data/update_crypto.py`
  - updates the reference asset universe / supported cryptos

### News data

- `data/news_ingestion.py`
  - orchestrates news ingestion
  - writes/merges current news into the platform pipeline

- `data/news_extractor.py`
  - article/content extraction and source normalization

- `data/CryptoPanic_CoinCompare.py`
  - coin-specific news acquisition path

### Social data

- `data/reddit_ingest.py`
  - Reddit ingest into DB-backed social pipeline

- `data/RedditScrapper.py`
  - scraped Reddit source collection

- `data/youTubeScrapper.py`
  - YouTube content scraping

- `data/telegramScrapper.py`
  - Telegram content scraping

### Cleaning / transform support

- `data/data_cleaning_pipeline.py`
  - post-ingest cleaning pipeline support

- `data/market_indicators.py`
  - indicator-related market transform support

## 8. Relationship to backend/database

The `data/` module does not stand alone. It relies on:

- `backend/database/scripts/data_ingestion.py`
- `backend/database/scripts/data_request.py`
- stored procedures in `backend/database/procedures/`
- pooled DB access through `backend/database/db_pool.py`

Typical ingestion chain:

1. fetch external source data
2. normalize to CSV/DataFrame structures
3. stage or insert raw records
4. process into clean/analytics tables
5. backend APIs read resulting tables and caches

## 9. Data directories and artifacts

Important on-disk directories inside `data/`:

- `data/NEWS_DATA/`
  - raw/news fetch artifacts
  - logs
  - archive CSVs
  - extracted article CSVs

- `data/SOCIAL_MEDIA_DATA/`
  - Reddit archive data
  - YouTube archive data

- `data/csv/`
  - local CSV datasets used by some analysis paths
  - includes files such as `gold.csv`, `Nasdaq.csv`, `S&P500.csv`, `bitcoin.csv`, `crude_oil.csv`

## 10. Data container role

The `data` Docker service is a long-running worker process, not a one-shot init container.

Its responsibilities are:

- continuous collection
- retries for transient failures
- periodic refresh of source-backed tables
- triggering AI/sentiment/archival follow-up tasks

## 11. Operational caveats

- Some sources can fail due to rate limits, but the platform can still function if enough other sources succeed.
- News extraction produces large artifact directories over time.
- Scheduler references at least one missing AI forecasting path, which should be fixed or documented before production hardening.

## 12. Recommended reading order for data contributors

1. `data/scheduler.py`
2. `data/wait-for-db-init.sh`
3. `data/news_ingestion.py`
4. `data/news_extractor.py`
5. `data/reddit_ingest.py`
6. `data/binance_ingestion.py`
7. `backend/database/scripts/data_ingestion.py`
8. `backend/database/scripts/data_request.py`
