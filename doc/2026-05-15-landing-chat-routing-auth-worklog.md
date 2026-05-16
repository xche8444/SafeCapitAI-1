# 2026-05-15 Landing Chat Routing, Auth Gate, And Asset Ambiguity Worklog

## Scope

This pass updates both `/landing-chat-smart` and the traditional landing chat on `/` / `/landing-chat`.

Customer requests covered:

- Fix `btc` / `bitcoin` being resolved as Coinbase stock because of the `coin` alias.
- When a user input can resolve to multiple live markets, show a choice reply so the user can select crypto, stock, futures, or another supported market.
- Do not show an ambiguity choice when only one live market match exists.
- Do not show duplicate market choices when multiple endpoints return the same underlying asset data.
- Keep the original Smart Copilot asset result cards after ticker detection: price tape, context/news, and normal route suggestions.
- Traditional landing chat:
  - Use the same logo treatment as the navbar for the chat header.
  - Keep assistant/avatar logos as the shield badge, but make them smaller.
  - For unauthenticated users, keep them inside the landing chat modal but render the same Smart Copilot-style conversation output.
  - Any Smart Copilot route/action button that opens another workspace asks the user to log in first.
  - Smart Copilot is not accessible when logged out.
  - After login, sending a message from the homepage opens Smart Copilot and sends the prompt through automatically.

## Files Changed

- `frontend/src/components/landing/landingChatRouting.js`
- `frontend/src/pages/LandingChatSmart.js`
- `frontend/src/pages/LandingChat_new.js`
- `frontend/src/components/landing/LandingModeSwitch.jsx`
- `frontend/src/App.js`

## Smart Copilot Asset Resolution

### Alias Matching Fix

`landingChatRouting.js` previously allowed flexible aliases to match by substring.

That meant:

- `bitcoin` contained `coin`
- `coin` matched Coinbase
- Bitcoin-style prompts could incorrectly route to `COIN / stock`

The alias matcher now uses safer matching:

- exact compact match for ticker-like strings
- exact word match for single-word aliases
- phrase-boundary match for multi-word aliases

So:

- `btc` resolves to Bitcoin / BTC
- `bitcoin` resolves to Bitcoin / BTC
- `coin` can still resolve to Coinbase when the user actually enters `coin`
- `bitcoin` no longer matches Coinbase via the `coin` substring

### Live Market Ambiguity

`LandingChatSmart.js` now probes all plausible live market categories for a candidate:

- `stock`
- `crypto`
- `forex`
- `futures`

If exactly one live market match exists:

- Smart Copilot continues normally.
- It loads the normal full asset result card.

If more than one live market match exists:

- Smart Copilot returns a dedicated choice reply.
- The user sees buttons for each live market match.
- Each button includes:
  - display name
  - ticker
  - market category
- Selecting a button loads the normal full Smart Copilot result for that selected asset.

Important: market probing is only used for ticker confirmation and ambiguity detection. It does not replace the original result card.

To avoid false ambiguity from permissive market endpoints, candidates that match a known preset or flexible alias now keep a strict category. For example:

- `PLTR` is treated as Palantir stock, not stock + forex + futures.
- `BTC` / `bitcoin` is treated as Bitcoin crypto.
- known forex and futures aliases keep their intended market category.

Only truly loose ticker-like inputs can expand across categories.

### Duplicate Market Filtering

Some provider endpoints can return a valid-looking response even when the requested market category is not semantically correct for the symbol.

Example found during QA:

- input: `AAPL`
- previous behavior: choice reply showed `AAPL / Stock`, `AAPL / Forex`, and/or `AAPL / Futures`
- issue: these were not truly different user choices; they were duplicate or inappropriate endpoint interpretations of the same equity quote

The probe layer now applies two protections:

- category plausibility:
  - ordinary stock tickers do not automatically probe futures or forex
  - forex probing is limited to real currency-pair shapes such as `EURUSD`
  - futures probing is limited to futures/commodity-like symbols such as `GOLD`, `OIL`, `GC`, `CL`, `NATGAS`
  - crypto probing is limited to known crypto tickers / crypto-like terms
- equivalent quote dedupe:
  - if multiple endpoints return the same ticker and same price/range/change/volume fingerprint, only the best semantic match is kept

This keeps ambiguity dialogs for genuinely different assets, while suppressing fake `stock / forex / futures` splits.

### Preserved Original Result Card

For market-probe-resolved assets, the page now still calls `buildAssetSnapshot`.

The user continues to see:

- `PRICE TAPE`
- live price
- 24h move
- 24h range
- RSI
- volume
- `NEWS OUTLOOK`
- related story count
- source mix
- normal route buttons
- Message Intelligence stream cards when relevant

If the full snapshot fails, only then does the code fall back to the probe result.

## Traditional Landing Chat Changes

### Logged-Out Users

Logged-out users can still type on the landing page.

Instead of the old backend-driven guided flow or a simplified list of route buttons, the modal now reuses the same Smart Copilot turn builder used by `/landing-chat-smart`.

The logged-out modal can now render:

- Smart Copilot assistant bubbles
- asset ambiguity choices
- `PRICE TAPE`
- `NEWS OUTLOOK`
- workspace cards
- Message Intelligence actions
- quick follow-up prompts

Any route chip that would open another page is guarded:

- Dashboard
- Market Hub
- Portfolio Lab
- Message Intelligence
- Calendar
- asset detail pages

When a logged-out user clicks a route chip, a login-required modal appears instead of navigating away.

This keeps the content experience aligned with Smart Copilot while keeping workspace access behind authentication.

### Thinking Transition

Traditional landing chat now shows a Smart Copilot-style thinking bubble while the local Smart turn is being built.

The visible stages are:

- `Reading intent`
- `Checking market tape`
- `Matching workspace`
- `Preparing next move`

The loading state is kept visible for a short minimum duration so cached quote responses do not feel like a frozen click. The page also scrolls the outer viewport back to the chat panel while loading, preventing the footer from covering the status bubble when the user previously scrolled near the bottom of the landing page.

### Logged-In Users

When a logged-in user sends a message from the homepage:

- the app stores the prompt in session storage
- navigates to `/landing-chat-smart`
- Smart Copilot reads the pending prompt
- Smart Copilot automatically sends the prompt and renders the full Smart Copilot response

This keeps the homepage as the simple entry point while using Smart Copilot for signed-in workflows.

### Smart Copilot Auth Gate

`/landing-chat-smart` is now wrapped in `ProtectedRoute`.

Logged-out direct access redirects to `/login`.

The `LandingModeSwitch` also prevents logged-out users from opening Smart Copilot directly and routes them to login.

### Logo/UI Adjustments

Traditional chat header:

- changed to use `safecapitai-logo-combo-transparent.png`, matching the navbar logo treatment.

Assistant bubble avatar:

- still uses the shield badge.
- reduced from a large `48px` avatar with aggressive scaling to a smaller `36px` badge with gentler scaling.

## Docker Deployment

Only frontend code changed.

Deployment steps completed:

- `docker compose build frontend`
- extracted the new `/usr/share/nginx/html` from the rebuilt frontend image
- copied it into the running container:
  - `protfolio2-frontend-1:/usr/share/nginx/html/`
- reloaded nginx:
  - `nginx -s reload`

No force recreate was used.

Backend was not changed or restarted.

## Browser Verification

Tested with Chrome DevTools Protocol against `http://localhost:3000`.

### Logged-Out Traditional Landing Chat

Result:

- sent `btc` from `/`
- stayed in the landing chat modal
- modal showed the shared Smart Copilot-style response content
- clicking a route button opened the login-required modal

Verified values:

- `unauthModal=true`
- `loginPopup=true`

### Logged-Out Smart Copilot

Result:

- direct navigation to `/landing-chat-smart`
- redirected to `/login`

Verified value:

- `unauthSmartUrl="/login"`

### Logged-In Homepage Handoff

Test account:

- email: `qzxhugh@gmail.com`
- password: `Qzx2003`

Result:

- sent `bitcoin` from homepage
- app opened `/landing-chat-smart`
- Smart Copilot automatically sent the prompt
- response resolved to Bitcoin / BTC
- response did not resolve to Coinbase / COIN

Verified values:

- `login=true`
- `bitcoinIsBTC=true`
- `bitcoinIsCoinbase=false`

### Ambiguity Handling

Tested `gold`, `AAPL`, and `DOGE`.

Observed result:

- only one live market match was returned in this environment
- no unnecessary ambiguity dialog appeared
- `AAPL` loaded the normal stock result with `Price Tape` and `News Outlook`
- `AAPL` did not show duplicate `Stock / Forex / Futures` choices
- `DOGE` loaded the normal Dogecoin crypto result with `Price Tape` and `News Outlook`

This is the intended behavior when only one live market match exists.

### Traditional Landing Chat Loading QA

Observed result:

- started from a footer-scrolled landing page
- sent `DOGE`
- page scrolled back to the chat panel
- thinking bubble was visible with `Checking market tape`
- final response loaded the normal Smart Copilot-style crypto card

Verified values:

- `loadingTextVisible=true`
- `footerStillDominantDuringLoading=false`
- `finalHasChooseMarket=false`
- `finalHasPriceTape=true`

Retested with `AAPL`:

- `loadingVisible=true`
- `hasChooseMarket=false`
- `hasPriceTape=true`
- `hasNewsOutlook=true`
- `hasStock=true`

### Logo Check

Observed navbar/header logo after changes:

- `SafeCapitAI Logo`
- approximately `141 x 48`

Assistant badge was reduced in code to `36px`.
