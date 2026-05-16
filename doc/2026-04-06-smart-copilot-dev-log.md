# Smart Copilot Development Log

Date: 2026-04-06

## 1. GitHub baseline and local diff

### Baseline used for comparison

- Local branch: `main`
- Local `HEAD`: `f74a8e50b5af5a89ebca9c4a762797118c36fba3`
- Cached `origin/main`: `f74a8e50b5af5a89ebca9c4a762797118c36fba3`

Important note:

- An active `git fetch origin` could not be completed on this machine because the repository is configured with SSH and the current environment does not have a valid GitHub SSH key loaded.
- Because of that, this log compares the working tree against the cached local reference `origin/main`.
- At the time of writing, cached `origin/main` and local `HEAD` are the same commit, so the effective diff is the current uncommitted working tree.

### Files modified against the cached GitHub baseline

Tracked files changed:

- `backend/application/services/messages/service.py`
- `frontend/nginx.conf`
- `frontend/src/App.js`
- `frontend/src/components/ProtectedRoute.js`
- `frontend/src/pages/Analysis/MessageIntelligencePage.jsx`
- `frontend/src/pages/LandingChat_new.js`
- `frontend/src/pages/Login.js`

New files added locally:

- `frontend/src/components/landing/LandingModeSwitch.jsx`
- `frontend/src/components/landing/MessageIntelligenceShortcutCard.jsx`
- `frontend/src/components/landing/landingChatRouting.js`
- `frontend/src/pages/LandingChatSmart.js`

### High-level difference summary

1. Added a second landing chat mode, `landing-chat-smart`, instead of only extending the original guided landing chat.
2. Added a shared landing-chat routing layer so asset resolution, message-focus deep linking, and workspace ranking are reusable instead of duplicated.
3. Extended the original guided landing chat so it can hand users into Message Intelligence more naturally.
4. Added deep-link-safe login redirection so users can be sent into a protected destination and return to the exact page after login.
5. Added frontend anti-cache headers for `index.html` and the SPA root to stop stale bundles from causing white-screen behavior after rebuilds.
6. Tightened Message Intelligence and message-service behavior so smart-copilot links, focus routing, and page behavior are stable.

## 2. Why Smart Copilot was added

The original guided landing chat was useful, but it behaved more like a scripted wizard than an intelligent workspace router. It could provide some onboarding value, but it had four clear product limitations:

1. It felt deterministic and repetitive rather than adaptive.
2. It did not feel aware of the full product surface.
3. It did not hand users into Message Intelligence in a strong, product-shaped way.
4. It often forced the user to restate the asset or intent rather than carrying conversation context forward.

The Smart Copilot work was designed to solve those problems without replacing the original guided landing chat. The product goal was to give users two valid entry experiences:

- `landing-chat`: the more structured guided flow
- `landing-chat-smart`: a more AI-like routing layer that feels context-aware and product-aware

## 3. Architecture introduced for Smart Copilot

### 3.1 New routing layer

File:

- `frontend/src/components/landing/landingChatRouting.js`

Why it was needed:

- Before this, asset mapping and module-routing logic were too scattered and too literal.
- Smart Copilot needed a single source of truth for:
  - preset asset aliases
  - asset normalization
  - message-intelligence deep links
  - analysis-page links
  - prompt candidate extraction
  - workspace ranking

What it does:

- Normalizes assets across `stock`, `crypto`, `forex`, and `futures`
- Resolves free-text user prompts into a best asset match
- Builds routes for:
  - asset detail
  - Message Intelligence with `focus`
- Infers prompt intent and ranks the best workspaces
- Produces reusable "workspace cards" for the live module atlas

### 3.2 New Smart Copilot page

File:

- `frontend/src/pages/LandingChatSmart.js`

Why it was needed:

- The user explicitly wanted a fully redesigned chat page that feels more intelligent, not just a modified version of the old one.
- This page became the experimental surface for:
  - compact asset snapshots
  - intelligent CTA generation
  - contextual follow-up prompts
  - live module ranking
  - message-stream branching

### 3.3 Shared Message Intelligence shortcut presentation

File:

- `frontend/src/components/landing/MessageIntelligenceShortcutCard.jsx`

Why it was needed:

- Message Intelligence is now one of the most important destinations in the product.
- The project needed a clean reusable visual pattern for "go deeper with message streams".
- This component also informed the newer three-panel message-stream layout used in Smart Copilot replies.

## 4. Main product behaviors implemented

### 4.1 Asset-aware compact reply

When a user sends only an asset or a very asset-centric prompt, Smart Copilot now does more than answer with text.

It builds a compact dual snapshot:

- a price-tape card
- a news-outlook card

The goal is to imitate the clarity of a dashboard summary, but inside the chat flow and with a much smaller footprint.

### 4.2 News card changed from single headline to directional outlook

Earlier versions showed one concrete news item. That felt weak and unconvincing because one headline is too narrow for a "copilot" experience.

This was changed to a more product-oriented summary:

- `Bullish`, `Neutral`, or `Bearish`
- number of related stories
- limited source mix
- cached freshness context

This makes the card more useful as a launch point into Message Intelligence.

### 4.3 Intelligent next-step CTA

Replies now distinguish between:

- asset-specific requests
- broad market requests
- message-oriented requests

Rules added:

- Asset replies now include `Open asset detail`
- Asset replies also include `Open dashboard`
- Broad market replies prioritize `Open dashboard`
- Message-centric replies can also open the correct message stream directly

This was added because users should not need to decide between "detail view" and "overview view" with no guidance.

### 4.4 Message stream branching

When the user explicitly asks about messages, catalysts, news, social chatter, or government angle, Smart Copilot shows three dedicated branches:

- `News`
- `Social media`
- `Government`

This was intentionally not shown on every reply. It is context-triggered, because always showing it made the page feel noisy and repetitive.

### 4.5 Follow-up prompts became context-sensitive

Originally the follow-up prompts were fixed and repetitive.

Now they adapt based on:

- current asset
- primary inferred intent
- recent conversation direction
- conversation turn count

This makes the page feel less like a canned assistant and more like a real product copilot.

### 4.6 Lightweight conversation memory

The page now stores recent analysis history and uses it to support:

- asset carry-over across turns
- prompt-aware follow-up generation
- better live module atlas ranking

Example:

- User says `NVDA`
- User then says `show me the social angle`
- Smart Copilot keeps `NVDA` in context rather than forcing the user to restate the asset

### 4.7 Live module atlas became dynamic

The earlier ranking model relied too heavily on static keyword matching and default fallback behavior. This made the confidence values feel artificially flat.

The ranking model was updated to include:

- current prompt keywords
- recent prompt keywords
- current active asset
- asset category bias
- previous dominant route
- whether the recent context is message-oriented

The confidence outputs were also rescaled so they move more visibly between scenarios instead of looking fixed.

## 5. Why specific supporting changes were necessary

### 5.1 Login return-path support

Files:

- `frontend/src/components/ProtectedRoute.js`
- `frontend/src/pages/Login.js`

Why:

- Smart Copilot often routes the user directly into protected pages.
- Without preserving `location.state.from`, users could be sent to login and then lose the intended destination.

Solution:

- Protected routes now preserve the original target
- Login now redirects back to the original destination after success

### 5.2 SPA anti-cache headers

File:

- `frontend/nginx.conf`

Why:

- During development, the new page repeatedly appeared to "still be broken" even after the bug was fixed.
- The root issue was stale cached frontend bundles after rebuilds.

Solution:

- Added no-cache headers to `index.html`
- Added no-cache headers to the SPA root fallback

Result:

- Rebuilds now reflect much more reliably in the browser
- This directly reduced false white-screen reports caused by old JS bundles

## 6. Main difficulties encountered

### 6.1 Asset routing initially produced incorrect deep links

Observed issue:

- Entering `Bitcoin` could lead to malformed routes such as `asset=BITCOIN&asset_type=stock`

Why it happened:

- Early routing logic leaned too much on literal text mapping rather than the same resolution logic used elsewhere in the product

Fix:

- Replaced ad hoc routing with shared landing asset resolution
- Reused search-based asset matching as the first preference

### 6.2 Smart Copilot had multiple runtime-only bugs

Observed issues included:

- white screen despite HTTP `200`
- `Compass is not defined`
- `apiService is not defined`

Why they were difficult:

- These were runtime errors, so a successful build or even a successful page response was not enough to prove correctness

Fix:

- Restored missing imports
- Fixed broken references
- Validated with a real browser instead of only checking server responses

### 6.3 Asset-only replies originally looked too dumb

Observed issue:

- Entering only `NVDA`, `Bitcoin`, or `Gold` did not feel smart enough

Why:

- The page answered in text, but did not surface fast evidence before telling the user where to go

Fix:

- Added compact market and news snapshot cards
- Changed the news card from a single headline to directional expectation plus story count

### 6.4 Message buttons were either too noisy or too hidden

Observed issue:

- Showing the three message buttons all the time felt repetitive
- Hiding them entirely made the message route less discoverable

Fix:

- Display them only when the prompt is explicitly message-oriented
- Present them as a visually distinct message-stream panel instead of generic chips

### 6.5 Context memory did not exist

Observed issue:

- Follow-up prompts like `show me the social angle` did not know which asset the user meant

Fix:

- Added lightweight analysis history
- Added asset carry-over logic when the follow-up is obviously referring to the previous asset

### 6.6 Live module atlas looked fake

Observed issue:

- Confidence numbers barely changed between different prompts
- The atlas did not feel genuinely informed by the conversation

Fix:

- Expanded the scoring model
- Added context-aware weighting
- Adjusted confidence scaling so outputs move in believable ways

## 7. Validation approach used

This feature was not validated only with `curl` or route status checks.

### 7.1 Frontend rebuild validation

Command used:

- `docker compose up -d --build frontend`

### 7.2 Runtime validation in a real browser

A Playwright container was used to test actual rendered behavior and catch runtime errors.

Why this mattered:

- White-screen failures were caused by runtime JS errors
- These would not be caught by a simple `200 OK` response check

### 7.3 Scenarios tested

Validated flows included:

1. `NVDA`
   - shows asset snapshot
   - shows `Open asset detail`
   - shows `Open dashboard`
   - shows follow-up prompts
   - does not show message buttons unnecessarily

2. `show me the social angle`
   - reuses the previously resolved asset context
   - shows `News / Social media / Government`
   - still includes dashboard guidance

3. `What should I watch this week?`
   - behaves like a broad routing request
   - prioritizes dashboard
   - does not incorrectly force asset detail

4. `Bitcoin`
   - asset-only prompt works
   - dashboard suggestion is present
   - follow-ups are present

5. `What is the government angle?`
   - correctly reuses prior asset context after `Bitcoin`

6. `Gold`
   - asset-only prompt works
   - dashboard suggestion is present
   - follow-ups are present

## 8. Final design rationale

The final Smart Copilot design intentionally does not try to act like an open-ended LLM chat product. Instead, it behaves like a routing intelligence layer for the existing product.

That means:

- short, purposeful synthesis instead of long freeform answers
- immediate evidence for asset-only prompts
- destination-aware CTAs
- controlled message-branching only when relevant
- lightweight memory that helps, but does not overcomplicate the page

The goal was not "make a chatbot". The goal was "make a smart front door to the product".

## 9. Remaining known limitations

1. GitHub remote refresh is blocked in this environment by missing SSH credentials.
2. Frontend build still shows an unrelated existing warning in `Signup.js` about a duplicate `influencerCode` key.
3. The live atlas is much more dynamic now, but it still uses heuristic scoring rather than a true model-based relevance engine.

## 10. Recommended next improvements

1. Persist Smart Copilot conversation context across refreshes.
2. Add richer explanation strings per module card so the atlas can tell the user why each score changed.
3. Add small confidence deltas or "moved up / moved down" indicators when context changes across turns.
4. Consider unifying parts of guided mode and smart mode so shared landing logic lives in fewer places.
