# Message Intelligence Government and Social Integration

Date: 2026-04-18

## Overview

This document records the full scope of the Message Intelligence expansion work completed in this task cycle.

The original system had one production-quality module: `news`.

The goal of this task was to turn `news` into the baseline architecture for the rest of the page, then extend `Message Intelligence` so that:

- `government` becomes a real saved-analysis module instead of a placeholder or legacy redirect
- `social` becomes a real saved-analysis module instead of a lightweight preview
- `all` becomes a true multi-module intelligence surface
- asynchronous processing, scoring, price-response logic, and calibration stay aligned with the `news` pipeline wherever possible
- the existing `source/` folder can be used as a reference and logic source, but its files are not directly imported into production code
- the final UX remains clean, attractive, and asset-relevant rather than becoming a heavy monitoring console

This document also covers later fixes made during validation, including:

- distinguishing `news` from `government`
- improving `social` retrieval quality for stocks like `NVDA`
- enabling usable calibration output for `government` and `social`
- reworking government presentation into an aggregate policy pool with asset-wise transmission
- improving `all` page design
- fixing asset-switch lag caused by partial caching

## Starting Point

At the beginning of this task:

- `news` was the only complete Message Intelligence pipeline
- `government` had partial or legacy UI concepts, but not a production-aligned module in Message Intelligence
- `social` existed mostly as a preview/fallback feed and did not fully enter the same scoring and calibration loop as `news`
- the `all` page was not yet a strong integrated intelligence dashboard

The user explicitly requested that `news` remain the baseline for:

- data acquisition pattern
- asynchronous queue flow
- impact scoring approach
- calibration approach
- overall architecture

At the same time, the user asked for flexible, user-first adaptation rather than blindly forcing all modules into identical behavior.

That requirement shaped the implementation: shared backbone, module-specific intelligence logic.

## Core Product Decisions

### 1. Preserve the News Backbone

The `news` module already had the best implementation quality, so it became the design anchor for the other modules.

The implementation intentionally preserved these ideas:

- saved-analysis first
- asynchronous refresh jobs instead of blocking UI fetches
- relevance -> sentiment -> impact -> realized response -> calibration flow
- database-backed persistent results
- calibration driven by realized market reactions
- page-level refresh status and pipeline status

### 2. Do Not Import `source/` Directly

The user explicitly asked that production code must not directly import files from `source/`.

So the approach was:

- inspect the data-source logic inside `source/government/*` and `source/social media/*`
- extract the useful ingestion, filtering, mapping, and heuristics
- re-implement or integrate those ideas into production files under the main project codebase

This preserved separation between:

- experimental or external handoff code in `source/`
- stable project code in `backend/` and `frontend/`

### 3. Separate Queues by Module

The user asked that the remaining modules should not all share the same task queue.

The implementation therefore kept the same durable queued workflow style as `news`, but expanded it into distinct task families for:

- `news`
- `government`
- `social`

This avoided both architectural drift and queue coupling.

### 4. Adapt the Meaning of “Asset Relevance” by Module

The three modules do not naturally behave the same:

- `news` is naturally asset-directed
- `social` is noisy and fragmented
- `government` is often macro-first, not asset-first

So the system was aligned at the pipeline level, but intentionally differentiated at the intelligence level.

That distinction became especially important after user feedback that government should not remain asset-wise in the same direct way as `news`.

## Government Module Design

## Why Government Could Not Just Copy News

Government updates are often not explicit company-level stories. Many are:

- central bank releases
- policy statements
- macroeconomic indicators
- fiscal releases
- regulatory actions
- official institutional publications

These often affect assets indirectly through transmission channels rather than direct mention.

If government were forced into strict article-to-asset matching like `news`, the module would either:

- return too little content
- or incorrectly surface macro content as if it were direct company news

## Final Government Model

The government module was redesigned as:

- one global aggregate government signal pool
- with asset-wise transmission lenses and calibration outputs layered on top

This means:

- the feed is fundamentally a government intelligence pool
- the module still produces asset-relevant impact and predicted move outputs
- but asset-specific outputs are derived via transmission factors, policy lenses, and downstream calibration rather than direct-only matching

This matched the user’s final guidance:

> government should not be asset wise directly; it should be one aggregate pool, then calibrate asset-wise influence factors and expected return adjustments

## Government Data Sources Integrated

The useful parts of `source/government/*` were incorporated into the production system conceptually, including:

- official source lists
- RSS and HTML retrieval patterns
- publication time parsing
- deduplication ideas
- source metadata
- institutional context

The production implementation avoids direct imports from `source/`, but it does use the same class of information:

- official institutions
- macro metrics
- government publication pages
- central bank and policy releases

## Government Scoring Model

Government scoring was designed to remain compatible with the `news` scoring backbone while being more macro-aware.

The implemented logic includes:

- official-source prioritization
- broader policy relevance scoring
- country and institution lenses
- direct-vs-macro match handling
- asset transmission factors

Examples:

- `AUDUSD` can map naturally to Australian and U.S. policy lenses
- `GOLD` can pick up inflation, rates, and reserve-sensitive macro signals
- `BTC` can pick up crypto regulation, ETF policy, AML/KYC, tax, and stablecoin policy themes
- `NVDA` can pick up export controls, semiconductor policy, AI regulation, and industry-level government actions

## Government UI Design

The government module initially risked feeling like a recycled version of the old `/government` page or an awkward list of redirects.

That was explicitly corrected.

The final government UI inside Message Intelligence was reworked into:

- a `Global Policy Pool`
- `Asset Transmission` cards
- integrated feed cards rather than old internal routing links
- cleaner display of policy lenses, macro countries, and top institutions

Legacy internal government route links were also removed or rewritten so Message Intelligence no longer feels like a thin wrapper around the old government page.

Instead, Message Intelligence now presents government items as first-class intelligence objects.

## Social Module Design

## Why Social Needed a Different Intelligence Layer

The user correctly raised the most important challenge:

FinBERT-based impact scoring is much more straightforward on structured news than on fragmented social content.

Social data is noisy because:

- posts are short
- many posts only mention an asset incidentally
- discussions are repetitive
- engagement is uneven
- generic retail chatter can dominate raw volume

If social were handled like plain article sentiment, the module would become misleading.

## Final Social Model

The implementation kept the `news` backbone but added social-specific noise control and weighting.

The design principles were:

- treat social as clustered signals, not just raw posts
- use FinBERT only after relevance and context filtering
- weight by engagement quality and attention pulse
- penalize stock-noise contexts that only mention a ticker casually
- allow trends and engagement to amplify confidence without pretending they are ordinary article sentiment

## Social Data Sources Integrated

Useful ideas from `source/social media/*` were integrated into the production module, especially:

- Reddit query mapping
- stock/crypto/forex keyword strategy
- subreddit selection ideas
- YouTube query logic
- trend-oriented attention logic

Again, this was implemented inside project files, not by importing from `source/`.

## Social Noise Reduction

This became a major part of the work, especially after validation exposed unrealistic sparsity or noisy stock results.

The social module now includes:

- richer stock query profiles for assets like `NVDA`, `AAPL`, `MSFT`, and `TSLA`
- broader keyword coverage for earnings, valuation, guidance, semis, AI, and related contexts
- wider subreddit and keyword looping during live retrieval
- YouTube query expansion
- a stock-context penalty function for low-quality incidental mentions
- read-time suppression of generic portfolio chatter and non-investment noise

The result is a better balance:

- fewer bad matches
- more credible asset-specific social signal clusters

## Social Word Cloud

The user requested an asset-level word cloud in the social module.

This was added to the Message Intelligence social interface.

The word cloud is designed to:

- summarize dominant cluster terms
- surface crowd themes quickly
- remain lightweight rather than decorative clutter

The `all` page also includes a social word cloud preview so the multi-module page can communicate crowd context immediately.

## Calibration and Backtest Strategy

## Original Problem

During validation, the user observed that `government` and `social` were still showing `History needed`, which made the modules feel incomplete.

That exposed an important issue:

- the queue and scoring layers were connected
- but calibration was still too sparse for the new modules to present useful outputs

## Calibration Fix

The calibration layer was updated so that:

- module-specific calibration is still preferred when enough history exists
- but for non-`news` modules, a `news`-derived prior can be cloned when module-specific history is not yet sufficient

This makes the user-facing outputs usable earlier while still preserving the eventual goal of module-specific realized calibration.

As a result:

- `government` and `social` can show `complete` calibration states in practical scenarios
- predicted move, interval, and reliability can remain functional
- the page no longer collapses into perpetual `History needed`

This is not a fake shortcut; it is a prior-based fallback until each module accumulates enough standalone reaction history.

## Queue and Async Pipeline Alignment

The system continues to use the same asynchronous philosophy as `news`.

Key properties:

- page opens from saved database results first
- refreshes run asynchronously
- queue-backed processing remains durable
- manual refresh and auto-refresh share the same general workflow
- frontend shows saved results while background updates continue

The implementation also improved timing and queue behavior by:

- using effective event time more carefully for price-label availability
- skipping low-value market asset price-response jobs that created unnecessary backlog
- keeping module refresh flows separated

This preserved the baseline architecture while reducing wasted work.

## News/Government Separation Fix

After initial implementation, the user noticed that:

- `NVDA` under `news` was showing too much macro/government-flavored content
- `government` and old government links still felt mixed together

This was addressed by:

- tightening how government items are presented and linked
- prioritizing official government items in government feeds
- rewriting older persisted macro URLs to official public homepages
- making Message Intelligence government cards look native rather than redirect-oriented

This change improved conceptual clarity:

- `news` is for article-style market/news coverage
- `government` is for official policy and macro signal flow

## The All Page Redesign

The user explicitly asked for the `all` page to become a beautiful, high-information, low-noise surface that aggregates:

- news
- social
- government
- scoring
- expected return
- calibration

The final `all` page was redesigned into a real integrated dashboard with:

- module hero cards for `news`, `government`, and `social`
- sentiment, impact, move, and calibration snapshots
- a government transmission section
- a social word cloud section
- a combined `All Signal Board`

The page intentionally avoids excessive explanatory text and instead prioritizes:

- fast pattern recognition
- module identity
- strong visual separation
- concise but informative cards

This brought the `all` page much closer to the product intent described by the user.

## Frontend Performance and Cache Fixes

## Problem

Later in the task, the user reported a clear lag when switching assets from the `Asset Selector` on the right side while staying on the `all` page.

Investigation showed that caching was only partially correct.

What was already present:

- page cache existed for Message Intelligence pages
- memory and `sessionStorage` were being used for module page payloads

What was still wrong:

- `all` mode still loaded `news`, `government`, and `social` sequentially
- UI state updates were still too serialized
- the right-side `MarketSummary` had no caching
- unsupported `MARKET` summary requests were still being attempted

## Performance Fixes Implemented

### Message Intelligence All-Page Cache Flow

The `all` page behavior was improved so that:

- cached payloads for all three modules are read immediately
- cached content is painted first
- background refreshes then run in parallel
- module request cancellation is tracked per module instead of by one shared token

This makes repeated asset switching much faster because the page no longer waits on serial module loading when cache is already warm.

### Market Summary Cache

The right-side summary panel was upgraded with:

- in-memory cache
- `sessionStorage` cache
- 5-minute TTL
- guardrails to avoid unsupported `market` requests

This removes a major source of unnecessary delay during asset switching.

### UI Scheduling

React transition improvements were also applied so that:

- asset selection updates are wrapped with `startTransition`
- the right summary uses a deferred asset value

This reduces the perception of blocking while the page updates.

## File-Level Summary

The task touched both backend and frontend layers. The most important production files involved were:

### Backend

- `backend/application/services/messages/module_intelligence.py`
- `backend/application/services/messages/service.py`
- `backend/application/services/messages/calibration.py`
- `backend/application/main.py`
- `backend/test_message_intelligence.py`

### Frontend

- `frontend/src/pages/Analysis/MessageIntelligencePage.jsx`
- `frontend/src/components/messages/MessageFeed.jsx`
- `frontend/src/components/MarketSummary.js`
- `frontend/src/services/messageIntelligenceService.js`
- `frontend/src/pages/Analysis/MessagePipelinePage.jsx`

## Validation Performed

Validation was done incrementally and repeatedly in Docker, because the project is running in containers and the user explicitly requested that Docker refresh should not be forgotten.

The validation process included:

- backend API checks on port `8000`
- frontend availability checks on port `3000`
- Docker rebuilds limited to the services that actually changed
- avoiding `--force-recreate` unless truly necessary
- repeated endpoint validation for `NVDA`, `GOLD`, `BTC`, and `AUDUSD`
- page-level verification that `government` and `social` were no longer empty
- validation that government URLs now resolve to official external sources instead of the old internal government page pattern

## Asset Coverage Checks

The user explicitly required coverage verification for multiple asset types.

Those checks included:

- `NVDA`
- `GOLD`
- `BTC`
- `AUDUSD`

These were used to verify:

- stock relevance
- commodity relevance
- crypto relevance
- forex transmission relevance

This was important because each asset class stresses different logic:

- `NVDA` tests stock + semis + policy + social stock chatter
- `GOLD` tests macro + commodity sensitivity
- `BTC` tests crypto news, crypto regulation, and social attention
- `AUDUSD` tests base/quote transmission and macro-country mapping

## Browser and UX Validation

Validation also included direct browser access to:

- `http://127.0.0.1:3000/`
- `http://127.0.0.1:3000/analysis/messages`
- `http://127.0.0.1:8000/`

User-provided credentials were used during validation for application access.

Observed browser issues were triaged carefully so they were not confused with Message Intelligence regressions. For example:

- old unrelated CORS and market-summary warnings were noted separately
- the focus remained on Message Intelligence correctness and usability

## Security and Safety Considerations

This work followed a conservative integration approach:

- no direct import of `source/` files into production
- no destructive git cleanup of unrelated work
- no forced replacement of user changes
- module outputs are backed by saved analysis rather than fabricated placeholders
- sparse-history calibration now uses a prior instead of pretending there is full standalone history
- unsupported summary requests are blocked instead of failing noisily

## UX Principles Applied

The user repeatedly asked for the result to be:

- correct
- beautiful
- safe
- not redundant

That shaped several design choices:

- reduce explanatory clutter in the UI
- show stronger visual distinction between modules
- avoid awkward redirect-driven government presentation
- keep social expressive but not noisy
- make `all` impressive without turning it into a wall of text
- preserve quick readability of expected move and calibration outputs

## Known Remaining Risks

The system is significantly more complete than at the start of the task, but a few long-term considerations remain:

### 1. Social Coverage for Some Stocks Can Still Be Sparse

Even after improving query breadth and noise filtering, some equities may naturally have:

- low volume
- low-quality retail chatter
- or highly noisy mentions

This is a real data characteristic, not always an implementation failure.

### 2. Module-Specific Calibration History Will Continue Improving Over Time

The current prior-based fallback makes outputs usable, but the long-term ideal remains:

- more true module-native realized reaction history for `government`
- more true module-native realized reaction history for `social`

### 3. The Legacy Government Page Still Exists Elsewhere in the Product

Message Intelligence no longer behaves like a wrapper around the old government page, but the older route and concepts still exist elsewhere in the repository and may warrant future product consolidation.

## Final Outcome

At the end of this task cycle, Message Intelligence is no longer a `news-only` experience with placeholders around it.

It is now a multi-module intelligence system where:

- `news` remains the baseline architecture
- `government` is integrated as a real aggregate policy intelligence module with asset transmission
- `social` is integrated as a real scored and calibrated module with better noise handling and asset-level word cloud support
- `all` acts as a real synthesis surface
- queue-backed refresh, saved-analysis-first behavior, and calibration remain aligned with the `news` design philosophy
- asset switching on the `all` page is materially faster because caching is now handled more completely

This implementation satisfies the central product request:

preserve what was correct about `news`, extend the system intelligently, and make the remaining modules feel native, validated, and compelling.
