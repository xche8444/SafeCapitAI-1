# Localization Architecture

SafeCapitAI uses exact source-key localization. We do not translate by replacing individual words inside a sentence.

## Runtime Model

- `locales/en.js` is the generated source catalog.
- `locales/{tr,zh,ar,ru,de,es,pt}.js` contain exact full-key translations.
- `createLocalePack(en, translations)` fills missing keys with the English source as a safe fallback.
- `languagePacks.js` only returns exact key matches.
- `runtime.js` is used by the Vite/Babel JSX plugin for static tag text.
- `I18nProvider.jsx` also translates complete rendered text nodes and common attributes (`placeholder`, `aria-label`, `title`, `alt`) by exact key. This covers labels rendered from arrays and object configs without partial/mixed translation.

## Build-Time JSX Coverage

`scripts/babel-i18n-jsx-plugin.cjs` wraps JSX text and common text attributes at build time:

```jsx
<button>Refresh</button>
<input placeholder="Search or add asset..." />
```

becomes exact-key calls. Unknown keys remain English instead of being partially translated.

## Updating Copy

1. Add or edit UI text in pages/components.
2. Run `npm run i18n:routes` to refresh route inventory.
3. Run `npm run i18n:extract` to refresh:
   - `src/i18n/locales/en.js`
   - `src/i18n/catalog.json`
4. Add exact full-key translations to each language file.
5. Run `npm run i18n:check`.
6. Build and browser-test English, Chinese, and Arabic at minimum.

For full browser coverage without adding Playwright to the app dependencies, run the audit in a Playwright Docker image:

```bash
docker run --rm -v "$PWD:/app" -w /tmp/audit mcr.microsoft.com/playwright:v1.49.1-noble sh -lc "npm init -y >/dev/null && npm install playwright@1.49.1 >/dev/null && NODE_PATH=/tmp/audit/node_modules APP_ROOT=/app I18N_AUDIT_BASE_URL=http://host.docker.internal:3000 node /app/scripts/audit-i18n-browser.cjs"
```

## Rules

- Translate complete labels, headings, helper text, errors, placeholders, and CTA copy.
- For dynamic UI arrays, store display copy as object fields such as `{ text: "..." }`, `{ label: "..." }`, or `{ title: "..." }` so the extractor can find it.
- Preserve brand names, tickers, currency pairs, provider names, and API terms.
- Keep true technical fragments unchanged.
- Arabic must be validated with `dir="rtl"` and should use natural Modern Standard Arabic.
- Do not add word-level replacement systems; they cause broken mixed-language UI.
