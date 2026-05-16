# Backend Map

## 1. Scope

The backend lives under `backend/` and is a FastAPI application plus database utility layer.

Primary backend entry files:

- `backend/application/main.py`
- `backend/presentation/routes.py`
- `backend/presentation/models.py`
- `backend/database/db_pool.py`

## 2. App bootstrap

`backend/application/main.py` is the main FastAPI app.

Startup responsibilities include:

- initializing the DB pool
- ensuring the disclaimer table exists
- initializing cache
- starting refresh queue workers
- warming social sentiment cache in the background

Shutdown responsibilities include:

- stopping refresh workers
- closing cache resources

Router mount points:

- `app.include_router(routes.router, prefix="/v1")`
- `app.include_router(routes.router, prefix="/api/v1")`

This means `backend/presentation/routes.py` is exposed in two equivalent namespaces.

## 3. Backend structure

### `application/`

Request-time API logic and service integration.

- `main.py`: app bootstrap and public research APIs
- `clients/`: external API or logic adapters
- `services/`: supporting service modules
- `cache/`: multi-level cache and refresh logic
- `helper/`: logging helpers

### `presentation/`

API router and Pydantic models for auth, users, payments, admin, and current-data endpoints.

### `database/`

DB pool, SQL schemas/procedures, and Python DB scripts.

## 4. Route split

## A. Public and research endpoints in `application/main.py`

These are mostly mounted under `/api/*`.

### General / system

- `GET /`
  - root health-ish response

- `GET /api/mock/scenarios`
  - mock/demo scenario feed

### Market-shake / research

- `GET /api/market-shake/summary`
- `GET /api/market-shake/events`
- `POST /api/correlation`

### Market data

- `GET /api/stock/{symbol}`
- `GET /api/historical/ticker`
- `GET /api/market-summary/technical-indicators`
- `GET /api/comprehensive/top_list`
- `GET /api/preference_list`

These endpoints serve the frontend’s table views, ticker pages, and market summary cards.

### AI/chat endpoints

- `POST /api/deepseek/tickernormalizer`
- `POST /api/deepseek/correlationsummary`
- `POST /api/ai/generate-report`
- `POST /api/ai/chat`
- `POST /api/ai/landing-chat`

### Whale / blockchain

- `GET /api/whale/btc`

### News and social analytics

- `GET /api/news/sentiment`
- `GET /api/news/sentiment/summary`
- `GET /api/social/sentiment/summary`
- `GET /api/reddit/subreddit/{subreddit}`

### Billing helper

- `POST /api/billing/record-purchase`

### Government / macro

- `GET /api/government/global`
- `GET /api/government/countries`
- `GET /api/government/country/{country_code}`

## B. User/platform endpoints in `presentation/routes.py`

These are exposed under both `/v1/*` and `/api/v1/*`.

### Legal

- `POST /disclaimer/accept`

### Server health

- `GET /health`

### Auth and user session

- `POST /register`
- `POST /login`
- `POST /otp/send`
- `POST /otp/send-signup`
- `POST /otp/verify-signup`
- `POST /otp/verify`
- `POST /otp/exchange`
- `POST /logout`
- `GET /users/{username}`

### User preferences and dashboard configuration

- `POST /users/{username}/preference`
- `GET /users/{username}/preference`
- `GET /users/{username}/preference-assets`
- `POST /users/{username}/dashboard-preference`
- `GET /users/{username}/dashboard-preference`
- `POST /users/{username}/component-preferences`
- `GET /users/{username}/component-preferences`

### Current data feeds

- `GET /prices/current`
- `GET /news/current`
- `GET /social/current`
- `GET /sentiment`
- `GET /forecast`

### Payments and subscriptions

- `GET /plans`
- `POST /stripe/create-checkout-session`
- `GET /stripe/checkout-session/{session_id}`
- `GET /stripe/verify-session/{session_id}`
- `GET /users/{username}/subscription`
- `GET /users/{username}/transactions`
- `POST /users/{username}/subscription/cancel`
- `POST /stripe/webhook`
- `GET /users/{username}/check-subscription-limit`
- `POST /stripe/create-payment-intent`
- `POST /stripe/confirm-payment`

### Admin

- `GET /admin/payment-methods-stats`
- `GET /admin/users`
- `POST /admin/users`
- `PATCH /admin/users/{user_id}`
- `DELETE /admin/users/{user_id}`
- `GET /admin/influencers`
- `POST /admin/influencers`
- `PATCH /admin/influencers/{influencer_code}`
- `DELETE /admin/influencers/{influencer_code}`
- `GET /admin/influencer-codes`
- `GET /admin/influencer-codes/analytics`
- `GET /admin/revenue-report`
- `GET /admin/revenue`

### Influencer validation

- `GET /influencers/validate`

## 5. Request/response models

`backend/presentation/models.py` contains Pydantic models for:

- user registration/login
- OTP flows
- user response payloads
- preference payloads
- dashboard/component preference payloads
- subscription and transaction responses
- Stripe checkout/payment intent payloads

This file is the main schema contract layer for `/v1` APIs.

## 6. External clients and integration modules

Important client modules under `backend/application/clients/`:

- `chatgpt_client.py`: chat model wrapper
- `chat_logic.py`: higher-level chat reply orchestration
- `deepseek_client.py`: ticker normalization and correlation summary support
- `polygon_client.py`: market data
- `twelvedata_client.py`: market data/indicators
- `news_sentiment.py`: news and summary logic
- `social_sentiment.py`: social sentiment scoring/summarization
- `reddit.py`: Reddit API client
- `government_client.py`: government data access
- `whale_tracking.py`: whale transaction support
- `correlation.py`: correlation analysis support
- `events_calendar.py`: event/calendar helper

## 7. Service modules

Important service modules under `backend/application/services/`:

- `otp_service.py`: email OTP verification state and support
- `paypal_service.py`: PayPal-side support
- `market_shake/service.py`: market-shake computation orchestration
- `market_shake/providers.py`: market-shake data provider helpers

## 8. Cache design

Cache-related modules:

- `backend/application/cache/cache_service.py`
- `backend/application/cache/price_cache.py`
- `backend/application/cache/price_queue.py`

Current backend cache design is multi-level:

- L1: in-process
- L2: Redis
- L3: PostgreSQL table `cache.price_snapshot`

The cache table is now used for more than prices and is documented as holding API/DB response snapshots for market, news, social, and reference-style responses.

Important app-level behaviors:

- startup initializes cache
- refresh queue workers run in background
- cache-first helper is used for important market/news/social flows

## 9. Authentication and admin behavior

Auth paths are primarily JWT/cookie-based with OTP support.

Important current behavior in `routes.py`:

- bearer token parsing uses JWT
- admin-only checks query `auth.users.role`
- development bypass exists for admin routes when:
  - `ADMIN_DEV_AUTH_BYPASS=true`, or
  - `FORCE_ALL_USERS_ADMIN_DEV=true`

When enabled, `/admin` routes can resolve to a synthetic dev admin user without token validation.

## 10. Database access layer

The backend’s intended DB access path is:

- `backend/database/db_pool.py`
- helper scripts under `backend/database/scripts/`

Important DB-facing Python modules:

- `data_request.py`: read paths for prices/news/social/sentiment
- `user_auth.py`: auth storage and token support
- `user_preference.py`: preference CRUD
- `payment_operations.py`: payment/subscription persistence
- `influencer_commission.py`: referral commission logic
- `data_ingestion.py`: DB ingestion helpers
- `data_archival.py`: archive process

## 11. Current design notes

- The backend is effectively two API layers in one repository:
  - research/public APIs in `application/main.py`
  - user/platform APIs in `presentation/routes.py`
- Some endpoints still carry legacy naming or compatibility behavior.
- Mock data support still exists in parts of the backend, especially for scenarios and some government fallbacks.

## 12. Recommended reading order for new backend contributors

1. `backend/application/main.py`
2. `backend/presentation/routes.py`
3. `backend/presentation/models.py`
4. `backend/application/cache/cache_service.py`
5. `backend/application/cache/price_cache.py`
6. `backend/database/db_pool.py`
7. `backend/database/scripts/data_request.py`
