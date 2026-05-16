# Navigation, Login, and Portfolio Neo UI Worklog

Date: 2026-05-02

This worklog records the UI-only adjustments made across the global navigation, login page, and `/portfolio-neo` workstation layout. The changes were focused on visual hierarchy, route-level spacing, and reducing fixed elements that were competing for vertical space.

## 1. Global Navigation Reorganization

Files:

- `frontend/src/components/Navbar.js`

Change size:

- Medium frontend component rewrite.

What changed:

- Rebuilt the desktop navbar into a smaller set of primary entries:
  - `Copilot`
  - `Dashboard`
  - `Message Intel`
  - `Portfolio Lab`
  - `Market Hub`
- Promoted Message Intelligence out of the old grouped intelligence menu and made it a core top-level navigation destination.
- Renamed the remaining grouped market tools under `Market Hub`:
  - `Market Stress`
  - `Policy Radar`
  - `Event Calendar`
- Reduced button clutter by moving lower-frequency destinations into dropdown menus:
  - guide
  - pricing
  - preferences
  - admin
  - logout
- Reworked the mobile menu into clearer grouped sections:
  - Work
  - Market Hub
  - Account
- Removed anonymous admin entry noise from the mobile and signup dropdown surfaces.
- Fixed previous malformed dropdown arrow text by replacing it with normal icon-driven controls.

Why:

- The original navbar exposed too many peer-level buttons, which made the top bar visually heavy and harder to scan.
- Message Intelligence had become a high-value workflow and needed to stay visible as a first-class entry.
- Market, policy, and calendar tools are related but lower-frequency, so they are better grouped.

## 2. Login Page Full Redesign

Files:

- `frontend/src/pages/Login.js`
- `frontend/src/App.js`

Change size:

- Large frontend page rebuild plus a small route-shell layout change.

What changed:

- Rebuilt `/login` as a restrained dark risk-workspace entry screen.
- Replaced the old centered card and animated orb background with:
  - full-page grid texture
  - subtle teal/amber risk-workspace lighting
  - left-side product positioning panel on desktop
  - right-side compact sign-in console
- Removed the influencer/referral code field from the login flow.
- Login now calls `login(email, password, '')` so the removed field is not sent from the page.
- Kept the existing product behavior:
  - password login
  - email OTP login
  - dev OTP display when returned
  - hidden admin login toggle
  - redirect back to the protected route after login
  - preference onboarding redirect when needed
- Added mobile-specific layout behavior so the form remains usable on narrow screens.
- Fixed route-level spacing by treating `/login` as a full-screen auth route in `App.js`:
  - `/login` no longer receives global `pt-32`
  - `/login` no longer receives global `px-4`
  - the login background starts directly below the global navbar

Why:

- The old login page looked visually disconnected from the newer portfolio and message-intelligence UI.
- The referral-code input was unnecessary friction for a returning-user login screen.
- The apparent top background gap was caused by the outer app shell padding, not only the login page itself.

## 3. Portfolio Neo Header and Sticky Behavior

Files:

- `frontend/src/index.css`

Change size:

- Small CSS behavior change.

What changed:

- Removed sticky positioning from `.portfolio-neo-command-bar`.
- `Portfolio Risk Workstation` now scrolls normally with the page instead of staying fixed below the global navbar.
- Kept the left and right workstation drawers sticky.
- Adjusted the side drawer sticky offset so the drawers can remain pinned near the top during scroll:
  - `top: 5rem`
  - `max-height: calc(100vh - 6rem)`

Why:

- The workstation title/action bar was competing with the global navbar and taking too much persistent vertical space.
- The side drawers are still useful as persistent context rails, so only the command bar lost sticky behavior.
- The side drawers should behave like persistent rails after scroll, while the page-level workstation header should be allowed to leave the viewport.

## 4. Build and Docker Update Workflow

Files generated during build:

- `frontend/dist/index.html`
- `frontend/dist/assets/index-*.js`
- `frontend/dist/assets/index-*.css`

Commands used:

- `docker run --rm -v "${PWD}/frontend:/app" -w /app node:20-bookworm-slim npm run build`
- `docker cp frontend/dist/. protfolio2-frontend-1:/usr/share/nginx/html/.`

Notes:

- The running frontend container was updated by copying built static files into nginx.
- No force recreate was used.
- Build completed successfully.
- The remaining warnings were existing frontend build warnings:
  - Browserslist data is stale
  - production chunk size is larger than 500 kB

## 5. Current User-Facing Result

Navigation:

- The top nav is more compact and organized around the main workflows.
- Message Intelligence is visible as a core entry.
- Market-related lower-frequency tools are grouped under `Market Hub`.

Login:

- The page now feels like part of the same product family as the portfolio workstation.
- Returning users see only essential authentication controls.
- The background fills the route cleanly without the old top spacing gap.

Portfolio Neo:

- The workstation header no longer sticks and no longer blocks the analysis workspace while scrolling.
- The left portfolio structure rail and right decision drawer remain available during scroll as contextual side rails.
