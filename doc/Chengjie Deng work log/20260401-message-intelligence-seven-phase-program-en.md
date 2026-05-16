# Message Intelligence Seven-Phase Upgrade Program

## Project goal

This work log records the full seven-phase upgrade program completed on top of the existing `Message Intelligence` implementation. The goal was not to add isolated features one by one, but to turn the module into a more reliable, extensible, and user-facing system with better:

- prediction semantics
- asset understanding
- news-source quality
- provider architecture
- direct usability in the frontend

Across the seven phases, the work moved from model semantics, to source quality, to market-data infrastructure, and finally to end-user interaction.

## High-level outcome

At the end of the seven phases, the project gained the following capabilities:

- cleaner separation between sentiment certainty and price-prediction reliability
- true prediction intervals instead of a single blended confidence score
- session-aware stock reaction labeling
- broader alias and entity coverage across stock, crypto, forex, futures, and market assets
- more curated and higher-quality news coverage
- source-level deduplication
- a new multi-asset provider foundation based on FMP and provider symbol mapping
- a unified market-data adapter layer across backend entry points
- open-world asset resolution for assets outside the built-in curated list
- targeted blind-search news discovery fallback
- a frontend direct asset search workflow so users can actually use blind search from the page

## Why the work was structured in phases

The order was intentional.

The early phases focused on correctness and interpretability, because adding more data on top of unclear semantics would only amplify noise.

The middle phases focused on source quality and architecture, because once the signal path is interpretable, the next bottleneck becomes data coverage and system maintainability.

The final phase focused on usability, because backend blind-search support is not valuable unless users can access it directly from the interface.

## Phase 1: Confidence semantics, prediction intervals, and session-aware stock reactions

### Why this phase was needed

The original `Message Intelligence` flow had three product-level issues:

- the UI mixed sentiment confidence and prediction confidence into one vague idea of “confidence”
- the backend described a confidence interval even though it did not actually return a real interval
- stock reactions were labeled using a naive rolling exact-24h window, which ignored trading sessions

This made the module harder to interpret and weaker as an analysis tool.

### What was done

- separated `sentiment_confidence` from calibration-based prediction reliability
- added interval outputs for predicted next-day move
- made stock realized reactions session-aware so stock articles now align to next-trading-day-close logic instead of raw rolling 24h
- updated the frontend feed and summary card to display:
  - sentiment model confidence
  - prediction reliability
  - predicted move range
  - horizon-aware copy for stock vs continuous markets

### How it was implemented

The work touched the full frontend-backend chain:

- `backend/application/services/messages/calibration.py`
- `backend/application/services/messages/price_response.py`
- `backend/application/services/messages/service.py`
- `frontend/src/components/messages/MessageFeed.jsx`
- `frontend/src/pages/Analysis/MessageIntelligencePage.jsx`

The calibration layer was extended to return interval bounds and interval confidence level. The price-response layer was adjusted so stock assets respect trading-session structure. The frontend contract and labels were updated to reflect the new semantics.

### Result

The system now explains:

- how sure the sentiment model is
- how reliable the price mapping is
- what predicted move range is plausible
- what “next-day reaction” means for stocks vs other markets

This phase turned the module from an interesting prototype into a more defensible analysis feature.

## Phase 2: Entity resolution and alias coverage

### Why this phase was needed

The initial asset recognition layer was too narrow. It worked for a few hot assets, but it was not broad enough for a realistic cross-asset message system.

Without better alias coverage, the system would miss relevant stories, under-match article context, and underperform as soon as the watchlist expanded beyond the original hand-tuned names.

### What was done

- expanded asset normalization beyond a few hardcoded assets
- added generic alias generation for company names, short names, punctuation variants, pair variants, and symbol variants
- expanded hot-asset coverage across:
  - stocks
  - crypto
  - forex
  - futures
- improved ambiguity handling for single-word company names
- updated news-source discovery so it considers:
  - aliases
  - query terms
  - context terms

### How it was implemented

The main work happened in:

- `backend/application/services/messages/assets.py`
- `backend/application/services/messages/sources.py`

The asset layer was reworked into a richer canonical asset model with broader alias construction. Discovery heuristics were then widened so source filtering could benefit from the stronger asset representation.

### Result

The system became much better at recognizing and retrieving news for assets outside the original hot-list footprint. This phase laid the foundation for later blind-search work.

## Phase 3: Stock and macro news-source expansion plus source-level deduplication

### Why this phase was needed

Once asset matching was stronger, the next bottleneck was news coverage quality. The existing source set was still too thin on the stock and macro side, and multi-source duplication could easily make the same event look like multiple separate signals.

### What was done

- added higher-quality stock and macro sources:
  - Yahoo Finance
  - CNBC Finance
  - Nasdaq Markets
  - Federal Reserve Press Releases
- implemented source-level deduplication
- deduplication rules were based on:
  - canonical URL
  - same-day normalized headline
  - provider priority
- preserved follow-up stories published on different days
- exposed deduped status in coverage metadata

### How it was implemented

The work was concentrated in:

- `backend/application/services/messages/sources.py`
- `backend/test_message_intelligence.py`

The source runner was upgraded so candidate articles are collected first, then deduplicated across providers according to quality and priority before final persistence and scoring.

### Result

This phase improved two things at once:

- coverage breadth for stock and macro assets
- quality of article sets by removing repeated same-day duplicate headlines

As a result, the system became less noisy and more informative.

## Phase 4: Crypto and forex source selection, with RSS-first discipline

### Why this phase was needed

After stock and macro coverage were improved, the next question was how to expand crypto and forex sources without degrading the source-quality discipline that had already been established.

The key design decision in this phase was to avoid uncontrolled crawler expansion.

### What was done

- reviewed candidate crypto and macro/FX sources for:
  - RSS stability
  - body extractability
  - likely repetition rate
- selected the most suitable additions for the project:
  - CoinDesk
  - Federal Reserve Monetary Policy
- retained and validated complementary existing sources such as:
  - CryptoSlate
  - The Block
  - FXStreet
- added source-credibility entries for the newly expanded source set
- kept the pipeline RSS-first instead of switching to a crawler-heavy approach

### How it was implemented

The main work landed in:

- `backend/application/services/messages/sources.py`
- `backend/application/services/messages/scoring.py`

The source set was expanded carefully rather than indiscriminately. The goal was signal quality, not just source count.

### Result

The crypto and macro/FX side of the project became stronger without introducing crawler sprawl. This preserved maintainability and reduced operational risk while still improving coverage quality.

## Phase 5: FMP client and provider symbol mapping

### Why this phase was needed

At this point, the message pipeline was improving, but the wider platform still needed a better market-data foundation across all asset classes.

The existing setup depended on multiple direct provider assumptions and legacy symbol conventions. That made it harder to support all asset categories consistently.

### What was done

- added a new `FmpClient`
- supported:
  - single quote
  - batch quote
  - historical EOD
  - search-name
  - commodities list
- designed and implemented `reference.asset_provider_symbols`
- seeded provider mappings for the project’s existing assets
- added migration and schema updates so all current assets can map to FMP consistently

### How it was implemented

Key files included:

- `backend/application/clients/fmp_client.py`
- `backend/database/scripts/asset_provider_symbols.py`
- `backend/database/schema/create_tables.sql`
- `backend/database/schema/create_index.sql`
- `backend/database/schema/insert_data.sql`
- `backend/database/schema/extend_cryptocurrencies_for_assets.sql`
- `backend/database/schema/alter_20260331_asset_provider_symbols.sql`

### Result

The project gained a new cross-asset provider foundation that can support:

- stock
- crypto
- forex
- futures
- market/index

This phase did not yet switch all existing endpoints to FMP, but it created the abstraction layer needed to do that safely.

## Phase 6: Market-data provider adapter unification

### Why this phase was needed

Once FMP and provider mapping existed, the next problem was architectural duplication. Different backend routes and services still instantiated market clients directly and handled provider logic independently.

That made switching providers, adding fallback rules, or debugging data issues much harder than necessary.

### What was done

Phase 6 was completed in several linked steps.

First, a unified market-data adapter service was introduced.

- new service:
  - `backend/application/services/market_data_provider.py`
- backend core routes in `backend/application/main.py` were moved off direct provider usage and onto the adapter

Second, legacy current-price and message-intelligence price-response flows were unified through the same adapter.

- `backend/presentation/routes.py`
- `backend/application/services/messages/price_response.py`

Third, remaining direct market client usage in stock snapshots and chat enrichment was also pulled into the same adapter.

- `backend/application/services/stock_snapshots.py`
- `backend/application/clients/chat_logic.py`

### How it was implemented

The adapter centralized:

- provider selection
- lazy initialization
- fallback order
- category-specific handling
- DB-first or provider-fallback behavior where needed

Additional tests were added for:

- market-data adapter behavior
- stock snapshots
- chat logic market enrichment
- message price-response integration

### Result

By the end of Phase 6, the backend market-data entry surface was much more unified. Provider selection logic was no longer scattered across routes and services.

This created a cleaner path for future work on:

- provider health monitoring
- fallback observability
- unmapped-asset auditing
- provider switching with lower regression risk

## Phase 7: Open-world asset search and direct-search frontend workflow

### Why this phase was needed

At this point, the backend had a stronger message pipeline and better provider architecture, but there was still a usability gap:

- the system needed to support assets outside the built-in curated list
- users needed a way to trigger that capability directly from the frontend

This phase started from a review of the standalone prototype script `standalone_fetch_asset_news_fixed.py`. The script had useful ideas, but it was not suitable for direct copy-paste into the production stack because it duplicated logic that the repository had already evolved beyond.

### What was done on the backend

- reviewed the standalone script to identify the reusable ideas
- did **not** merge the standalone script wholesale
- added `backend/application/services/messages/asset_resolver.py`
- added `is_curated_asset_query()` in `backend/application/services/messages/assets.py`
- integrated FMP `search-name` into the message asset-resolution path
- updated message service entry points so user-facing news requests resolve open-world asset queries before normal processing
- added targeted discovery fallback when standard curated publishers return thin coverage:
  - Google News Search
  - Finviz Quote News

This means the system can now do a much stronger form of “blind search” for assets outside the built-in list.

### What was done on the frontend

- added a new direct-search UI component:
  - `frontend/src/components/messages/MessageAssetQuickSearch.jsx`
- extended:
  - `frontend/src/services/messageIntelligenceService.js`
- integrated the new direct-search workflow into:
  - `frontend/src/pages/Analysis/MessageIntelligencePage.jsx`

The new UI provides:

- fuzzy suggestions via `/api/assets/search`
- a direct blind-search action even when no suggestion is present
- category selection for:
  - stock
  - crypto
  - forex
  - futures
- temporary override of watchlist selection
- summary alignment with the resolved canonical asset returned by the backend

### How it was implemented

The key design choice was to avoid forcing users to add the asset to the watchlist before using Message Intelligence.

Instead:

- watchlist selection remains intact
- direct search lives beside it
- direct search can run raw input
- if the searched asset already exists in the watchlist, the page naturally falls back to that existing watchlist asset

This gave the page a practical, user-facing open-world search flow without damaging the existing watchlist experience.

### Result

Users can now run Message Intelligence directly on:

- a known ticker
- a company name
- a forex pair
- a commodity-style query

even when that asset is not already part of the watchlist.

This phase is where the previous backend blind-search work became truly usable.

## Overall validation

Validation was performed continuously across phases.

Representative backend validation included:

- `backend/test_message_intelligence.py`
- `backend/test_message_impact_scoring.py`
- `backend/test_fmp_client.py`
- `backend/test_market_data_provider.py`
- `backend/test_stock_snapshots.py`
- `backend/test_chat_logic_market_data.py`
- `backend/test_message_blind_search.py`
- `python -m compileall ...`
- `git diff --check`

Frontend validation in the current environment was limited by the absence of `node` and `npm`, so a full frontend build was not available inside this sandbox. Static consistency and code-path review were still performed, and all backend-side validations passed as the work progressed.

## Final state of the project after seven phases

After the seven phases, the `Message Intelligence` system is substantially stronger in four dimensions.

### 1. Interpretation quality

The module now says what it actually means. Sentiment confidence, prediction reliability, interval range, and observed reaction horizon are no longer blended into a vague single confidence concept.

### 2. Data quality

The project now has:

- broader source coverage
- stronger alias coverage
- source-level deduplication
- more disciplined source selection
- better labeling for stock reactions

### 3. Platform architecture

The project now has:

- FMP integration
- provider symbol mapping
- a unified market-data adapter
- less provider logic duplication across backend services

### 4. Product usability

The project now supports direct asset search for Message Intelligence in the frontend, which means the blind-search capability is no longer hidden behind backend-only logic.

## Why this seven-phase program matters

The most important outcome is not any single patch. The main value is that the project was upgraded in the correct order:

- first make the prediction semantics credible
- then improve entity recognition
- then improve source quality
- then strengthen provider architecture
- then expose the capability to users

Because of that ordering, the result is not just “more features.” It is a more coherent, explainable, and extensible `Message Intelligence` system.

## Recommended next step

The most sensible next step after these seven phases is to focus on observability and operational tooling, especially:

- provider health tracking
- fallback visibility
- unmapped asset audit
- direct-search usage telemetry

Those areas would make the new architecture easier to operate and improve over time.
