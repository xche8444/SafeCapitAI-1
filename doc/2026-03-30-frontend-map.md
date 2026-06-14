# Frontend Map

## 1. Scope

The frontend lives under `frontend/` and is a Vite + React application.

Primary entry files:

- `frontend/src/main.jsx`: mounts React app
- `frontend/src/App.js`: route layout, navbar/footer visibility, chatbot visibility, legal gate placement
- `frontend/src/context/AuthContext.js`: login/signup/session state
- `frontend/src/services/api.js`: main backend client

## 2. Runtime stack

- React 19
- Vite
- React Router
- Framer Motion
- Recharts
- Lightweight Charts
- Tailwind-based styling
- Radix UI primitives in `frontend/src/components/ui/`

Package metadata is defined in `frontend/package.json`.

## 3. Application shell

`frontend/src/App.js` controls:

- `ThemeProvider`
- `AuthProvider`
- `Router`
- `Navbar`
- `Footer`
- `LegalAccessGate`
- floating `AIChatbot`

Behavior notes:

- `/` and `/landing-chat` hide footer and floating chatbot
- `/ai-chat` hides floating chatbot
- `/admin` bypasses the legal disclaimer gate
- `/dashboard`, `/preferences`, and `/calendar` are protected routes

## 4. Route map

### Public routes

- `/`, `/landing-chat` -> `frontend/src/pages/LandingChat_new.js`
  - marketing + conversational landing page
  - entry for casual users before login
  - contains suggestion-driven AI landing chat experience

- `/dashboard-table` -> `frontend/src/components/ComprehensiveTable.js`
  - broad market table page
  - acts like a market browsing entry page

- `/login` -> `frontend/src/pages/Login.js`
  - password login
  - OTP login support
  - dev-mode OTP display support
  - admin login mode toggle exists in UI state

- `/signup` -> `frontend/src/pages/Signup.js`
  - registration form
  - signup OTP verification
  - influencer code support

- `/pricing` -> `frontend/src/pages/Pricing.js`
  - subscription plan selection
  - influencer code validation
  - purchase entry

- `/checkout` -> `frontend/src/pages/Checkout.jsx`
  - payment flow page
  - Stripe CDN bootstrap
  - payment method selector integration

- `/ai-chat` -> `frontend/src/pages/AIChatOllama.js`
  - current AI chat page
  - despite filename legacy, no longer relies on Ollama in Docker setup
  - can render ticker chart context in chat flow

- `/analysis/ticker` -> `frontend/src/pages/Analysis/TickerAnalyze.js`
  - single or multi-symbol analysis for stocks and similar ticker-driven assets
  - charting, news, sentiment, and correlation widgets

- `/analysis/futures` -> `frontend/src/pages/Analysis/FuturesAnalyze.js`
  - futures-focused analysis page
  - uses local `golden_price.json` and backend market data

- `/analysis/fragility-monitor` -> `frontend/src/pages/Analysis/FragilityMonitorPage.tsx`
  - company-level fragility monitor migrated from `COMP5703-26S1-CS49-1-main/frontend`
  - full-bleed analysis page with market globe, company filters, risk detail drawer, scoring radar, and peer-risk constellation
  - related components are grouped under `frontend/src/components/fragility-monitor/`
  - API client and TypeScript data contracts are grouped under `frontend/src/services/fragilityMonitorApi.ts` and `frontend/src/types/fragilityMonitor.ts`

- `/analysis/market-shake`, `/market-shake` -> `frontend/src/pages/Analysis/MarketShakePage.jsx`
  - event clustering and market-shake analysis UI

- `/government` -> `frontend/src/pages/GovernmentPage.js`
  - macro/government sentiment explorer
  - shows global sentiment, country list, country detail

- `/userguide` -> `frontend/src/pages/Userguide.js`
  - onboarding/tutorial slideshow

- `/payment/success` -> `frontend/src/pages/PaymentSuccess.jsx`
  - verifies successful payment or payment intent

- `/payment/cancel` -> `frontend/src/pages/PaymentCancel.jsx`
  - payment cancellation state page

- `/admin` -> `frontend/src/pages/AdminPanel.jsx`
  - admin dashboard
  - users, influencer analytics, revenue, payment reporting

### Protected routes

- `/dashboard` -> `frontend/src/pages/Dashboard.js`
  - main personalized user dashboard
  - most important authenticated page in the app

- `/preferences` -> `frontend/src/pages/Preferences.js`
  - risk and preference questionnaire
  - writes user personalization data

- `/calendar` -> `frontend/src/pages/CalendarPage.js`
  - event calendar joining news and social items by date

### Fallback

- `*` -> redirect to `/`

## 5. Page-level notes

### `LandingChat_new.js`

Main landing experience. Important responsibilities:

- large branded hero/chat page
- “deep space” animated background
- entry-level AI prompt UX
- bridge from anonymous exploration to app features

### `Dashboard.js`

Main personalized workspace. It composes many components:

- `PreferenceTable`
- `DashboardTradeChartSingle`
- `DashboardTradeComparison`
- `MarketSummary`
- `NewsSection`
- `SocialSection`
- `GeneralSentimentOverview`
- `SocialSentimentOverview`
- `SentimentAnalysisNoCoin`
- `WhalesTransaction`
- `GovernmentSummaryWidget`
- `MarketShakePlaceholder`
- `CurrencyConverterCard`
- `CurrencyConverter`
- `RiskDisclaimer`

This page is effectively the frontend aggregation point for user preferences, market data, sentiment, and monetized features.

### `AdminPanel.jsx`

Admin-facing operations page. Current state includes:

- real backend API usage
- chart/report components
- mock/demo fallback fixtures for incomplete backend data

Related helper view:

- `frontend/src/pages/InfluencerCodesReport.jsx`

### `Preferences.js`

User suitability and preference onboarding flow:

- questionnaire handling
- scoring/risk awareness interpretation
- backend persistence through `/v1/users/{username}/preference`

### `CalendarPage.js`

Date-based browsing for combined news/social items, with expandable content cards.

## 6. Important shared components

### Market browse / table components

- `ComprehensiveTable.js`
- `CryptoTable.js`
- `StocksTable.js`
- `ForexTable.js`
- `FuturesTable.js`
- `SymbolsSelector.js`
- `PreferenceTable.js`

These components are the main asset discovery and selection layer.

### Charting and market insight

- `DashboardTradeChartSingle.js`
- `DashboardTradeComparison.js`
- `MarketSummary.js`
- `components/fragility-monitor/*`
  - migrated whole-page fragility-monitor visual components
  - includes score pulse, confidence dial, financial scoring radar, mini sparklines, and peer-risk constellation
- `MarketShakePlaceholder.jsx`
- `components/market-shake/MarketShakeChart.jsx`
- `components/market-shake/MarketShakeEventsTable.jsx`

### News and social

- `NewsSection.js`
- `SocialSection.js`
- `GeneralSentimentOverview.js`
- `SocialSentimentOverview.js`
- `SentimentAnalysisNoCoin.js`
- `GovernmentSummaryWidget.jsx`

Important note:

- `NewsSection.js` and several sentiment components use frontend `localStorage` as a UX cache layer.
- This is in addition to backend caching, not a replacement for it.

### AI and chatbot

- `components/AIchatbot.js`: floating assistant launcher
- `pages/AIChatOllama.js`: full-page chat interface

### Payments

- `components/payment/PaymentMethodSelector.jsx`
- `components/payment/AppleGooglePayButton.jsx`
- `components/payment/PayPalButton.jsx`

### Legal and access

- `components/LegalAccessGate.js`
- `components/ProtectedRoute` (imported in `App.js`)

## 7. Context and state

### Auth

`frontend/src/context/AuthContext.js` owns:

- session boot from localStorage
- user verification via `/v1/users/{username}`
- login
- signup
- OTP login
- signup OTP
- logout
- preference update helper

Persisted local keys:

- `cryptoai_access_token`
- `cryptoai_username`

### Theme

- `frontend/src/components/theme-provider.jsx`

## 8. API integration layer

`frontend/src/services/api.js` is the main client abstraction.

Important groups of methods:

- auth: `register`, `login`, `sendOtp`, `verifyOtp`, `exchangeOtp`, `logout`
- user profile/preferences: `getCurrentUser`, `getUserPreferences`, `updateUserPreferences`, `getUserPreferenceAssets`
- market: `getMarketSummaryWithIndicators`, `getComprehensiveMarketData`
- data widgets: `getCurrentNews`, `getCurrentSocial`, `getSentiment`, `getForecast`
- research: `getWhaleTransactions`, `getSearchSymbols`, `getSocialRedditData`
- landing chat: `chatLanding`

The client uses:

- `/v1` by default for user/auth/current-data/payment endpoints
- `/api` for public market/research/chat endpoints

## 9. Payment flow summary

Main frontend payment flow:

1. user chooses plan in `Pricing.js`
2. checkout handled in `Checkout.jsx`
3. payment method components create Stripe or PayPal flows
4. completion returns to `PaymentSuccess.jsx` or `PaymentCancel.jsx`

## 10. Notable non-route pages/components

- `frontend/src/pages/ProfileSection.js`
  - appears to be a profile/risk UI segment rather than a top-level route

- `frontend/src/pages/InfluencerCodesReport.jsx`
  - embedded in admin reporting flow

## 11. Current caveats

- `Signup.js` currently contains a duplicated `influencerCode` field in local form state.
- Some admin flows still contain mock-only fixtures pending full backend completion.
- There are legacy names such as `AIChatOllama.js` even though the Docker/runtime setup no longer includes Ollama.

## 12. Recommended reading order for new contributors

1. `frontend/src/App.js`
2. `frontend/src/context/AuthContext.js`
3. `frontend/src/services/api.js`
4. `frontend/src/pages/Dashboard.js`
5. `frontend/src/pages/LandingChat_new.js`
6. `frontend/src/pages/AdminPanel.jsx`
