# 2026-03-30 cache + pooling

## Summary

- Unified the preset cache flow into a reusable L1/L2/L3 helper.
- Routed market, news, social, and asset-catalog endpoints through the shared cache path.
- Moved remaining runtime DB access off raw `psycopg2.connect(...)` calls and onto the pool.

## Cache

- Added [cache_service.py](C:\Users\pxp\Desktop\k\protfolio2\backend\application\cache\cache_service.py) for shared cache-first reads plus L3 snapshot persistence.
- Extended [price_cache.py](C:\Users\pxp\Desktop\k\protfolio2\backend\application\cache\price_cache.py) TTL coverage for news, social, sentiment, and asset catalog data.
- Fixed Redis refresh claiming so cross-process refresh locks respect `SET ... NX`.
- Updated [main.py](C:\Users\pxp\Desktop\k\protfolio2\backend\application\main.py) to cache:
  - stock history
  - unified historical ticker data
  - market summary
  - market top list
  - news sentiment
  - news sentiment summary
  - social sentiment summary
  - preference list
- Updated [routes.py](C:\Users\pxp\Desktop\k\protfolio2\backend\presentation\routes.py) to cache:
  - current prices
  - current news
  - current social
- Updated [create_cache_schema.sql](C:\Users\pxp\Desktop\k\protfolio2\backend\database\schema\create_cache_schema.sql) comments so the L3 table documents generic cached responses rather than only price data.

## Pooling

- Reset pooled connections safely inside [db_pool.py](C:\Users\pxp\Desktop\k\protfolio2\backend\database\db_pool.py) before returning them to the pool.
- Converted remaining backend/data/AI scripts to pooled connections:
  - [data_ingestion.py](C:\Users\pxp\Desktop\k\protfolio2\backend\database\scripts\data_ingestion.py)
  - [data_archival.py](C:\Users\pxp\Desktop\k\protfolio2\backend\database\scripts\data_archival.py)
  - [run_create.py](C:\Users\pxp\Desktop\k\protfolio2\backend\database\scripts\run_create.py)
  - [clean_and_reset_assets.py](C:\Users\pxp\Desktop\k\protfolio2\backend\database\scripts\clean_and_reset_assets.py)
  - [migrate_asset_preferences.py](C:\Users\pxp\Desktop\k\protfolio2\backend\database\scripts\migrate_asset_preferences.py)
  - [reddit_ingest.py](C:\Users\pxp\Desktop\k\protfolio2\data\reddit_ingest.py)
  - [government_sentiment_analysis.py](C:\Users\pxp\Desktop\k\protfolio2\ai\sentiment\src\government_sentiment_analysis.py)

## Verification

- `python -m py_compile` passed for the modified cache, API, and pooling-related files.
- A repository-wide search now shows no remaining live `psycopg2.connect(...)` usage outside comments/tests.
