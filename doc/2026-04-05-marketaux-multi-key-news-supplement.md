# MarketAux Multi-Key News Supplement

## Scope

- Added `MarketAux` as a supplemental news provider without changing any public news endpoints.
- Kept the existing cache and refresh model intact:
  - Dashboard `/api/news/sentiment` still uses the existing cache-first path.
  - Message Intelligence still stays DB-first and only fetches on the existing manual or scheduled refresh flow.
  - No new background refresh trigger was introduced.

## New Backend Pieces

- Added shared MarketAux provider logic in [backend/application/services/news/marketaux.py](C:/Users/pxp/Desktop/k/protfolio2/backend/application/services/news/marketaux.py).
- Added lightweight package export in [backend/application/services/news/__init__.py](C:/Users/pxp/Desktop/k/protfolio2/backend/application/services/news/__init__.py).
- Switched `backend/application/services/messages/__init__.py` to lazy import so submodule imports do not pull the entire Message Intelligence service graph too early.

## Multi-Key Behavior

- Supports these env styles:
  - `MARKETAUX_API_KEYS=key1,key2,key3`
  - `MARKETAUX_API_KEY=key`
  - `MARKETAUX_API_KEY_1=...`, `MARKETAUX_API_KEY_2=...`, etc.
- Uses round-robin key selection across configured MarketAux keys.
- If a key hits rate limiting, quota errors, or invalid-token errors, the client cools that key down and tries the next one.
- Verified locally that an invalid first key falls through to the next valid key successfully.

## Where It Was Integrated

### 1. Dashboard / news sentiment path

- File: [backend/application/clients/news_sentiment.py](C:/Users/pxp/Desktop/k/protfolio2/backend/application/clients/news_sentiment.py)
- Behavior:
  - Keep Alpha Vantage as the primary live source.
  - If Alpha Vantage is missing, fails, or returns too little asset-specific news, MarketAux supplements the response before local DB fallback.
  - Added stronger dedupe by normalized title + canonicalized URL.

### 2. Message Intelligence path

- File: [backend/application/services/messages/sources.py](C:/Users/pxp/Desktop/k/protfolio2/backend/application/services/messages/sources.py)
- Behavior:
  - `MarketAux API` is appended as an additional provider inside the existing `fetch_news_from_publishers(...)` refresh path.
  - It participates only when a normal Message Intelligence refresh already runs.
  - Provider results are still passed through the existing relevance scoring and cross-provider dedupe.

## Asset Coverage

The supplemental provider path was tested for:

- Stocks: `MSFT`
- Crypto: `BTC`, `ETH`
- Forex: `EURUSD`
- Commodities / futures: `GOLD`

The query builder was adjusted so crypto does not rely on MarketAux symbol filtering, because search + entity type matching was more reliable there.

## Reliability Hardening

- Added a small deadlock retry around the synchronous Message Intelligence refresh readback path in [backend/application/services/messages/service.py](C:/Users/pxp/Desktop/k/protfolio2/backend/application/services/messages/service.py).
- This avoids occasional `500` errors when the refresh path and scoring/bootstrap path briefly collide on the same rows.

## Validation

Validated after Docker rebuild:

- `/api/news/sentiment` works for `stock / crypto / forex / futures`
- Message Intelligence synchronous refresh works for `MSFT`, `BTC`, `EURUSD`, `GOLD`
- `MarketAux API` appears in Message Intelligence provider lists
- Final feed items remain deduplicated
- Existing endpoint URLs and refresh triggers were unchanged
