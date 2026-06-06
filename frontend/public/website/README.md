# Safeguard AI — Website

Two static HTML pages presenting the Safeguard AI platform.

| File | Purpose |
| --- | --- |
| `mission-vision.html` | Corporate-facing page covering the product mission, the seven risk modules, vision, and framework principles. |
| `teams.html` | Team / social-proof page: leadership cards, university partners, contributors grid, photo wall, timeline. |
| `assets/` | All images, videos, and logos referenced by the two HTML files. |

Both pages are self-contained — open either `.html` directly in a browser, no build step.

---

## Folder layout

```
website/
├── mission-vision.html
├── teams.html
├── README.md                   ← this file
└── assets/
    ├── people/                 ← portrait photos of named team members
    │   ├── burak-aba.jpg
    │   ├── muhammad-raheel-raza.jpg
    │   ├── emre.jpg
    │   ├── yan-yan.jpg
    │   └── junjie-sun.jpg
    ├── team-01.png … team-13.jpg   ← working session screenshots / group shots
    ├── clip-01.mp4 … clip-16.mp4   ← working session video clips (with .jpg posters)
    ├── unsw-logo.png
    └── usyd-logo.svg
```

### File naming convention

- **Portrait photos** → `assets/people/<full-name-kebab-case>.jpg`
  - `Burak Aba` → `burak-aba.jpg`
  - `Muhammad Raheel Raza` → `muhammad-raheel-raza.jpg`
  - `Yan Yan` → `yan-yan.jpg`
- **Working session media** → `assets/<descriptive-name>.<ext>` (current files keep their existing names — `team-XX.png`, `clip-XX.mp4`)
- **University logos** → `assets/<institution>-logo.<ext>`

The portrait filename must match the `name` field exactly when lower-cased and hyphen-separated. This lets the data array reference the file deterministically without manual lookup.

---

## Single source of truth: the `TEAM` array

All contributor data lives in **one place**: the `TEAM` array near the top of the `<script>` block in `teams.html` (search for `SINGLE SOURCE OF TRUTH`). Editing this array updates the contributors grid, the hero photo wall, and the marquee strip simultaneously — no other file needs to change.

```js
const TEAM = [
  { name: 'Burak Aba',  title: 'Founder',  disc: 'product',
    photo: 'assets/people/burak-aba.jpg', inPhotoWall: true },
  // … more named contributors
  { initials: 'JL', disc: 'ai' },   // anonymous contributor — fills out the wider grid
];
```

### Per-person fields

| Field | Required for named contributor | Required for anonymous | Notes |
| --- | --- | --- | --- |
| `name` | ✅ | — | Full display name. |
| `title` | optional | — | Role string. Stored for future use; not currently rendered in the grid. |
| `disc` | ✅ | ✅ | One of: `ai`, `data`, `eng`, `risk`, `security`, `product`. |
| `photo` | ✅ | — | Path relative to `teams.html`. |
| `inPhotoWall` | optional | — | Set `true` to include the portrait in the hero photo wall and marquee. |
| `initials` | — | ✅ | Two-letter monogram drawn on a coloured tile. |

### Discipline keys (must match the legend)

| Key | Discipline | Tag shown | Dot colour |
| --- | --- | --- | --- |
| `ai` | Artificial Intelligence / ML | `AI` | blue |
| `data` | Data Science | `DATA` | green |
| `eng` | Software Engineering | `ENG` | navy |
| `risk` | Risk Analytics | `RISK` | gold |
| `security` | Cyber Security | `SEC` | dark navy |
| `product` | Product Development | `PROD` | cyan |

---

## Photo / video wall architecture

Working-session imagery and portraits surface in four distinct regions across the two pages. Two are data-driven, two are hand-written HTML — knowing which is which avoids hunting for ghost references.

### Where media appears

| Page | Region | Driven by | Source |
| --- | --- | --- | --- |
| `teams.html` | Hero background photo wall — 4 scrolling rows behind the headline | data | `MEDIA` array (derived) |
| `teams.html` | "Moments from the build" mosaic — 1 large tile + 4 video tiles below the partners section | **HTML** | hand-written `<div class="media-tile">` blocks |
| `teams.html` | Bottom marquee — 2 horizontal strips scrolling in opposite directions | data | `MEDIA` array (same source as the hero wall) |
| `mission-vision.html` | Team teaser — 1 large group photo + 2 video tiles in the "Built by 350+ contributors" section | **HTML** | hand-written `<div class="teaser-tile">` blocks |

The renderer **does not scan `assets/`**. A file in `assets/` only appears on screen if it is listed in one of the data arrays (`WORKING_MEDIA` / `TEAM`) or referenced explicitly from the mosaic HTML. Conversely, a file referenced in code that is missing from `assets/` will render as a broken image — there is no fallback.

### How `MEDIA` is built

`MEDIA` is computed in `teams.html` immediately after `TEAM` and `WORKING_MEDIA` are declared, and is the union of two inputs:

```js
const MEDIA = [
  ...WORKING_MEDIA,                              // working session screenshots + clips
  ...TEAM
    .filter(p => p.inPhotoWall && p.photo && p.name)
    .map(p => ({ src: p.photo, label: p.name.toUpperCase() })),
];
```

- `WORKING_MEDIA` is hand-curated. Each entry pairs a file with a label and (for videos) a poster image. The label is human-written — the system has no way to inspect what the image actually contains.
- `TEAM` portraits flagged `inPhotoWall: true` are auto-mapped: the wall card's label is derived from `name.toUpperCase()`, so renaming a person updates every card automatically.

The hero photo wall renderer takes `MEDIA`, builds 4 rows of 17 cards each (each row offset to a different starting index for visual variety), and duplicates the row content once for a seamless infinite scroll. The bottom marquee uses the same array, with strip B rotated by 8 entries so the two strips never show identical visible content at the same time.

### Tag derivation rules

| Tag location | How the text is decided |
| --- | --- |
| Hero wall + bottom marquee — working-session cards | Hardcoded in `WORKING_MEDIA[i].label`. Edit the string there. |
| Hero wall + bottom marquee — portrait cards | Auto-derived from `TEAM[i].name.toUpperCase()`. Renaming a person updates the tag. |
| "Moments from the build" 5 tiles | Hardcoded inside `<span class="label">` in the HTML. |
| Contributors grid (`AI / DATA / ENG / RISK / SEC / PROD`) | Mapped from each entry's `disc` key via the `D` dictionary inside the contributors-grid renderer. Adding a new discipline requires adding it to `D` and to the legend. |

### Known limitation: the "Moments from the build" mosaic

The 5 tiles in the middle of the page (one group photo + four looping videos) are written directly in `teams.html` under `<section class="wall-section">` → `<div class="media-mosaic">`. They do **not** read from `WORKING_MEDIA` and do **not** auto-sync if a clip is renamed or relabeled elsewhere.

```html
<div class="media-tile">
  <img src="assets/team-10.jpg" alt="..."/>
  <span class="label">THE TEAM · 2026</span>   <!-- this label is hand-typed -->
</div>
```

This is intentional: the mosaic is an editorial selection of "hero" assets, not a generic feed, so a maintainer can curate it independently from the broader wall. If the duplication becomes painful, refactor the mosaic to render from a flagged subset of `WORKING_MEDIA` (e.g. `featured: true`).

---

## How to … (cookbook)

### Add a named contributor with a photo

1. Save the portrait to `assets/people/<full-name-kebab-case>.jpg`.
2. Add a line inside `TEAM`:

   ```js
   { name: 'Jane Doe', title: 'ML Researcher', disc: 'ai',
     photo: 'assets/people/jane-doe.jpg', inPhotoWall: true },
   ```

3. Save the file. Refresh `teams.html` — the contributors grid, the photo wall, and the marquee all pick up the new entry automatically.

### Add an anonymous contributor (initials only)

Use this to grow the visible grid count without committing real identity:

```js
{ initials: 'XY', disc: 'eng' },
```

These tiles never appear on the photo wall.

### Replace or update a photo for an existing person

1. Drop the new image into `assets/people/` using the same kebab-case filename.
2. No code change needed — the path is already in `TEAM`.

### Adjust the "+N MORE" tile on the contributors grid

The "+N MORE" badge auto-computes from `TARGET_TOTAL - TEAM.length`. Change the count by editing `TARGET_TOTAL` (default `350`).

### Update leadership card text (bio, role, social links)

Leadership cards under `<section class="leadership">` in `teams.html` are hand-written HTML so they can carry full bios. The photo path and display name should match the corresponding entry in `TEAM`. When updating a card:

- Keep the `<img src>` pointing at the same file used in `TEAM[i].photo`.
- Keep the `<h3>` matching `TEAM[i].name`.

### Add or replace working-session media

Edit the `WORKING_MEDIA` array in `teams.html` (immediately below `TEAM`). Each entry is either:

```js
{ src: 'assets/team-14.jpg', label: 'STAND-UP' }                         // image
{ src: 'assets/clip-17.mp4', poster: 'assets/clip-17.jpg',
  label: 'DEMO',  video: true }                                          // video
```

Both the hero photo wall and the bottom marquee read from `WORKING_MEDIA + TEAM[*].photo (where inPhotoWall)` — entries appear in both regions automatically.

The label is human-written; the system has no way to know what is in the image. Pick something short and uppercase-friendly — it renders as a small mono-cap badge over the card.

### Update the "Moments from the build" mosaic

The 5 large tiles in the middle of the page are **not** data-driven. To change what they show, edit the HTML directly inside `<section class="wall-section">` → `<div class="media-mosaic">` in `teams.html`:

- Swap a file → change the `<img src>` or `<source src>` value
- Change a label → edit the `<span class="label">…</span>` text
- Replace a video with an image → swap the `<video>` element for an `<img>` and drop the `<span class="badge-play">LIVE</span>` badge

These tiles are independent from `WORKING_MEDIA` — renaming a clip there will not propagate here.

### Swap the mission-vision team teaser photo

The hero group photo on `mission-vision.html` (in the "Built by 350+ contributors" section) is a separate hand-written tile from the `teams.html` mosaic. Both happen to currently point at `assets/team-10.jpg`, but they're independent — changing one does not change the other.

To swap:

1. Edit `<section class="team-teaser">` → `<div class="teaser-tile teaser-tile-photo">` → `<img src>` in `mission-vision.html`.
2. (If you also want the `teams.html` mosaic to match, edit `<div class="media-tile big">` → `<img src>` in `teams.html`.)

**Quirk to know:** this teaser tile uses `object-fit: contain` (not `cover`), so the entire image is shown without cropping — but a small letterbox may appear in the cream tile background if your replacement image's aspect ratio differs much from 4:3. If you'd prefer edge-to-edge fill (with crop), change `.teaser-tile-photo img { object-fit: contain }` back to `cover` in the page's `<style>` block.

---

## What still needs client input

The current copy contains placeholders that are not derivable from the data. These are flagged in `teams.html` and should be confirmed before launch:

- **Leadership bios** — Burak / Muhammad / Emre have placeholder bios under `<section class="leadership">`.
- **Per-discipline contributor counts** — `82+ / 74+ / 48+ / 68+ / 44+ / 34+` in the disciplines section. Replace with real distribution if available.
- **Timeline year markers** — `2023 / 2024 / 2025 / 2026` in the timeline section.
- **Advisory section domains** — currently abstract; confirm whether a real advisory board exists.
- **Mission Pillars** (`mission-vision.html`, mission card) — four placeholder pillars.
- **Framework principles** (`mission-vision.html`, framework section) — three placeholder commitments.
- **Module descriptions** (`mission-vision.html`, modules section) — one-line descriptions for each of the seven risk modules.
