# 2026-05-16 Message Intelligence Routing And Mosaic Worklog

## Scope

This pass updates the new `/message-intel` workspace and the chat/module routing that opens Message Intelligence.

Customer requests covered:

- Route chat-generated Message Intelligence actions away from the old `/analysis/messages` page and into `/message-intel`.
- Keep the new Message Intelligence page ready for chat query parameters such as `focus`, `asset`, `asset_type`, and `display_name`.
- Make the new Message Intelligence page more compact.
- Improve the impact/signal chart clarity.
- Prevent the persistent automatic `Fetching latest information` state from appearing during normal page entry.
- Connect Mosaic mode sections for Policy Pool, Asset Transmission, Crowd Telemetry, and Narrative Field.
- Remove the Mosaic news-list block / Cross-Module Signal Tape.
- Recalculate Mosaic scoring and Signal Stack values from the module data instead of using only the news module.
- Move Pipeline Status out of the public Message Intelligence surface and into the admin area.
- Expand Active Read so Mosaic shows news, government, social, and source counts instead of only news counts.
- Make the right Watchlist search dropdown open on click, not hover.
- Improve cache behavior so saved data stays visible without noisy refresh failures.

## Files Changed

- `frontend/src/App.js`
- `frontend/src/components/landing/landingChatRouting.js`
- `frontend/src/components/PreferenceTable.js`
- `frontend/src/pages/Analysis/MessageIntelPage.jsx`
- `frontend/src/pages/AdminPanel.jsx`

## Routing Changes

### Chat Message Intelligence Route

`buildMessageIntelligencePath()` now returns:

- `/message-intel?focus=...`

instead of:

- `/analysis/messages?focus=...`

This affects Smart Copilot and traditional landing chat route buttons because both use the shared landing chat routing helper.

### Legacy Route Redirect

The old route remains supported as a compatibility bridge:

- `/analysis/messages?...` redirects to `/message-intel?...`

The query string is preserved, so existing saved links or old chat buttons still land on the new page with the same selected focus and asset.

### Pipeline Status Route

The public page no longer exposes a Pipeline Status button.

Legacy pipeline route:

- `/analysis/messages/pipeline`

now redirects to:

- `/admin/message-pipeline`

The `/admin/message-pipeline` route is protected. `/admin` is also wrapped in `ProtectedRoute`.

An admin card was added to `AdminPanel`:

- `Message Pipeline Status`
- `Open Pipeline`

This keeps operational queue diagnostics in the admin surface instead of the public Message Intelligence workspace.

## URL Focus Behavior

The page supports incoming chat links such as:

- `/message-intel?focus=government&asset=BTC&asset_type=crypto&display_name=Bitcoin`

During browser QA, one issue was found:

- The URL `focus=government` was being reapplied every render.
- Clicking Mosaic was immediately pulled back toward the government module.

Fix:

- Added a `appliedUrlFocusRef` signature.
- URL focus is applied once per incoming query signature.
- After landing, the user can freely switch between Mosaic, News, Government, and Social.

## Message Intelligence Page Updates

### Compact Header

The oversized repeated `Message Intelligence` hero title inside the main canvas was replaced with the active module label:

- `Signal Mosaic`
- `Market Tape`
- `Policy Radar`
- `Crowd Pulse`

The persistent top page header still identifies the workspace as Message Intelligence, so the main canvas no longer wastes vertical space.

### Impact Chart

The signal chart was redrawn to reduce blur and distortion:

- removed the SVG glow/blur filter
- changed `preserveAspectRatio` away from stretched distortion
- normalized impact placement against the largest module impact
- added clearer plotted module labels
- kept the chart compact inside the main intelligence canvas

### Refresh Behavior

Initial page load now uses saved data/cache only:

- `autoRefresh: false` on initial module load
- no automatic polling loop on entry
- no persistent automatic `Fetching latest information` banner

Manual refresh still works through the Refresh button:

- it requests latest coverage
- shows a temporary banner
- keeps saved analysis visible while background jobs run

### Cache Behavior

The page continues to use memory/session cache with the existing TTL.

Improvement:

- if cached module data exists and the background request fails, the page keeps showing cached saved intelligence without replacing it with a full error state.

This makes `/message-intel` faster and calmer when backend refresh jobs are busy.

## Mosaic Mode

### Aggregate Scoring

Mosaic scoring now uses aggregate values across all module cards:

- News
- Government
- Social

The aggregate sentiment helper computes:

- average sentiment
- average raw impact
- average predicted move
- average prediction interval
- average reliability
- matched item count
- coverage status

Signal Stack `Mosaic` now shows the aggregate impact score rather than accidentally reusing the active/news sentiment object.

### Connected Modules

Mosaic now reads section data from the correct module payloads:

- Policy Pool uses `governmentPage.summary.module_insights`
- Asset Transmission uses `governmentPage.summary.module_insights.policy_lenses`
- Crowd Telemetry uses `socialPage.summary.module_insights`
- Narrative Field uses `socialPage.summary.module_insights.word_cloud`

This fixes the previous issue where Mosaic mode was trying to render these sections from the active/news module and often showed empty blocks.

### Removed News List

The Mosaic panel no longer renders:

- `Cross-Module Signal Tape`

Mosaic now stays as a compact cross-module dashboard instead of showing a news list underneath.

### Active Read

Active Read now changes by context.

In Mosaic:

- News count
- Gov count
- Social count
- Source count

In a single module:

- Items count
- Sources count

This replaces the previous behavior where Active Read could show only the news/feed count even while the user was in Mosaic.

## Watchlist Behavior

`PreferenceTable` now accepts:

- `openOnHover`

Default remains:

- `true`

On `/message-intel`, Watchlist passes:

- `openOnHover={false}`

Result:

- moving the mouse over the search box does not open the asset picker
- clicking/focusing the search box opens the picker

This keeps the right rail less jumpy.

## Browser Verification

Environment:

- URL: `http://127.0.0.1:3000`
- Browser: Codex in-app browser
- Test account: `qzxhugh@gmail.com`
- Password: `Qzx2003`

### Login

Logged in successfully as:

- `hughqiu`

### Old Route Redirect

Tested:

- `/analysis/messages?focus=government&asset=BTC&asset_type=crypto&display_name=Bitcoin`

Result:

- redirected to `/message-intel?focus=government&asset=BTC&asset_type=crypto&display_name=Bitcoin`
- query parameters were preserved
- no console errors or warnings were reported

### Smart Copilot Route Button

Tested:

- opened `/landing-chat-smart`
- clicked the visible `Message Intelligence / Government` workspace card

Result:

- navigated to `/message-intel?focus=government`
- did not navigate to `/analysis/messages`

### Mosaic Mode

Tested:

- landed on `/message-intel?focus=government&asset=BTC&asset_type=crypto&display_name=Bitcoin`
- clicked Mosaic

Result:

- Mosaic stayed active after the click
- Signal Mosaic heading rendered
- Active Read showed News / Gov / Social / Sources
- Policy Pool rendered
- Asset Transmission rendered as localized `资产传导`
- Crowd Telemetry rendered
- Narrative Field rendered
- Cross-Module Signal Tape was not present
- Pipeline Status was not present
- `Fetching latest information` banner was not present
- no console errors or warnings were reported

### Watchlist Click Behavior

Tested:

- moved mouse over the Watchlist search input
- clicked the Watchlist search input

Result:

- hover did not open the picker
- click opened the category picker and asset suggestions

### Pipeline Admin Route

Tested:

- `/analysis/messages/pipeline`

Result:

- redirected to `/admin/message-pipeline`
- pipeline status page loaded after the protected admin redirect
- no console errors or warnings were reported

## Docker Deployment

Only frontend code changed.

Deployment steps completed:

- `docker compose build frontend`
- extracted `/usr/share/nginx/html` from the rebuilt `protfolio2-frontend:latest` image
- copied the built static files into the running container:
  - `protfolio2-frontend-1:/usr/share/nginx/html/`
- reloaded nginx:
  - `nginx -s reload`

No force recreate was used.

Backend files were not changed or copied.

## Notes / Remaining Considerations

- The page still contains the old `MessageIntelligencePage.jsx` file for historical compatibility, but app routing no longer renders it.
- The production bundle remains large, and Vite reports the existing chunk-size warning. This is not caused by this change set, but future code-splitting would improve first-load performance.
- Some labels are automatically localized by the existing translation layer, so browser snapshots may show Chinese text for originally English section labels.
