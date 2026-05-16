const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');

let chromium;
try {
  ({ chromium } = require('playwright'));
} catch (error) {
  console.error('Playwright is required for browser auditing.');
  console.error('Run with a Playwright environment, for example:');
  console.error('  docker run --rm -v "$PWD:/app" -w /tmp/audit mcr.microsoft.com/playwright:v1.49.1-noble sh -lc "npm init -y >/dev/null && npm install playwright@1.49.1 >/dev/null && NODE_PATH=/tmp/audit/node_modules APP_ROOT=/app node /app/scripts/audit-i18n-browser.cjs"');
  process.exit(1);
}

const appRoot = process.env.APP_ROOT || path.resolve(__dirname, '..');
const baseUrl = (process.env.I18N_AUDIT_BASE_URL || 'http://host.docker.internal:3000').replace(/\/$/, '');
const outputDir = path.resolve(appRoot, 'output/playwright/i18n-audit');
const storageKey = 'safeguard_language';
const disclaimerKey = 'disclaimerAcceptance:v1.0';
const disclaimerSessionKey = 'disclaimerAcceptanceSession:v1.0';
const languages = ['en', 'tr', 'zh', 'ar', 'ru', 'de', 'es', 'pt'];
const languageDir = {
  en: 'ltr',
  tr: 'ltr',
  zh: 'ltr',
  ar: 'rtl',
  ru: 'ltr',
  de: 'ltr',
  es: 'ltr',
  pt: 'ltr',
};

const badEncodingPattern = /(\?\?\?\?|�|涓|丕|袪|帽|锚|眉|莽|鈥)/;
const alwaysAllowedEnglish = [
  'Safe Guard',
  'Safeguard',
  'Safeguard AI',
  'AI',
  'API',
  'BTC',
  'ETH',
  'NVDA',
  'AAPL',
  'TSLA',
  'EUR/USD',
  'USD',
  'VaR',
  'VWAP',
  'RSI',
  'MACD',
  'Stripe',
  'PayPal',
  'Apple Pay',
  'Google Pay',
  'Binance API',
  'CoinGecko API',
  'NewsAPI',
  'Alpha Vantage',
  'Finnhub',
  'Yahoo Finance',
];

const normalize = (value) => String(value || '').replace(/\s+/g, ' ').trim();
const uniq = (items) => [...new Set(items)];

const isTechnical = (key) => {
  const text = normalize(key);
  if (!text) return true;
  if (alwaysAllowedEnglish.includes(text)) return true;
  if (/^[-_./#?=&:%()[\]{}0-9]+$/.test(text) && !/\s/.test(text)) return true;
  if (/^[.[#/]?[A-Za-z0-9_:/.[\]#?=&%()-]{18,}$/.test(text)) return true;
  if (/^[A-Z0-9]{2,12}(?:\/[A-Z0-9]{2,12})?$/.test(text)) return true;
  if (/^[A-Z][A-Z\s&()/-]{1,24}$/.test(text)) return true;
  if (/^[\d\s.,:+/%-]+$/.test(text)) return true;
  if (/^(Amazon\.com Inc\.|Apple Inc\.|Tesla Inc\.|Microsoft Corporation|NVIDIA Corporation|s&p 500)$/i.test(text)) return true;
  if (/^(Max Sharpe|VaR \(95%\)|Volume \(24h\)|N \/|P \/|support@safeguard\.com|you@example\.com)$/.test(text)) return true;
  if (/^(rgba\(|hsla?\()/.test(text)) return true;
  if (/(^|\s)(border|bg-|text-|hover:|focus-visible:|rounded|opacity-|pointer-events-none|inline-flex|items-center|justify-center|align-middle|tracking-widest|p-\d|pt-\d|ml-auto|\[&:)/.test(text)) return true;
  if (/^https?:\/\//.test(text)) return true;
  if (/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(text)) return true;
  return false;
};

const isAuditableKey = (key) => {
  const text = normalize(key);
  if (text.length < 4 || text.length > 180) return false;
  if (!/[A-Za-z]/.test(text)) return false;
  if (isTechnical(text)) return false;
  if (text.startsWith('• Use an ')) return false;
  return true;
};

async function importDefault(file) {
  const module = await import(pathToFileURL(file).href);
  return module.default;
}

async function loadI18n() {
  const localeDir = path.join(appRoot, 'src/i18n/locales');
  const en = await importDefault(path.join(localeDir, 'en.js'));
  const packs = {};
  for (const language of languages) {
    packs[language] = await importDefault(path.join(localeDir, `${language}.js`));
  }
  return { en, packs };
}

function loadRoutes() {
  const routeFile = path.join(appRoot, 'src/i18n/routes.json');
  const routes = JSON.parse(fs.readFileSync(routeFile, 'utf8'))
    .map((route) => route.path)
    .filter((route) => route && route !== '*');
  return uniq(routes);
}

function acceptedDisclaimerRecord() {
  const acceptedAt = Date.now();
  return {
    version: 'v1.0',
    country: 'GLOBAL',
    acceptedAt,
    expiresAt: acceptedAt + 30 * 24 * 60 * 60 * 1000,
  };
}

async function attachMocks(page) {
  await page.route('**/*', async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const pathname = url.pathname;

    if (url.hostname === 'ipapi.co') {
      await route.fulfill({ json: { country: 'GLOBAL' } });
      return;
    }

    if (pathname === '/v1/disclaimer/accept' && request.method() === 'POST') {
      await route.fulfill({ json: { success: true } });
      return;
    }

    if (pathname === '/v1/users/audit-user') {
      await route.fulfill({
        json: {
          user_id: 'audit-user',
          email: 'audit@example.com',
          full_name: 'Audit User',
          username: 'audit-user',
          is_active: true,
          role: 'admin',
          user_type: 'premium',
        },
      });
      return;
    }

    if (pathname === '/v1/users/audit-user/preference') {
      await route.fulfill({
        json: {
          preferences: {
            completed: true,
            riskProfile: 'balanced',
            investmentHorizon: '1-2 years',
            favoriteAssets: ['AAPL', 'BTC', 'EUR/USD'],
          },
        },
      });
      return;
    }

    if (pathname === '/v1/users/audit-user/preference-assets') {
      await route.fulfill({
        json: [
          { symbol: 'AAPL', name: 'Apple Inc.', type: 'stock' },
          { symbol: 'BTC', name: 'Bitcoin', type: 'crypto' },
          { symbol: 'EUR/USD', name: 'EUR/USD', type: 'forex' },
        ],
      });
      return;
    }

    await route.continue();
  });
}

async function prepareContext(browser, language, acceptDisclaimer) {
  const context = await browser.newContext({
    viewport: { width: 1365, height: 900 },
    deviceScaleFactor: 1,
  });

  await context.addInitScript(
    ({ lang, storageKeyName, shouldAccept, acceptanceKey, sessionKey, acceptance }) => {
      window.localStorage.setItem(storageKeyName, lang);
      window.localStorage.setItem('cryptoai_access_token', 'audit-token');
      window.localStorage.setItem('cryptoai_username', 'audit-user');
      window.localStorage.setItem('crypto-ui-theme', 'dark');
      if (shouldAccept) {
        window.localStorage.setItem(acceptanceKey, JSON.stringify(acceptance));
        window.sessionStorage.setItem(sessionKey, 'true');
      } else {
        window.localStorage.removeItem(acceptanceKey);
        window.sessionStorage.removeItem(sessionKey);
      }
    },
    {
      lang: language,
      storageKeyName: storageKey,
      shouldAccept: acceptDisclaimer,
      acceptanceKey: disclaimerKey,
      sessionKey: disclaimerSessionKey,
      acceptance: acceptedDisclaimerRecord(),
    },
  );

  return context;
}

async function collectPageState(page) {
  return page.evaluate(() => {
    const attrs = [];
    const attrValues = [];
    document.querySelectorAll('[placeholder],[aria-label],[title],[alt]').forEach((element) => {
      ['placeholder', 'aria-label', 'title', 'alt'].forEach((attribute) => {
        const value = element.getAttribute(attribute);
        if (value) {
          attrs.push(`${attribute}: ${value}`);
          attrValues.push(value);
        }
      });
    });

    const lines = document.body.innerText
      .split('\n')
      .map((line) => line.replace(/\s+/g, ' ').trim())
      .filter(Boolean);

    return {
      lang: document.documentElement.lang,
      htmlDir: document.documentElement.dir,
      bodyDir: document.body.dir,
      dataLanguage: document.body.dataset.language,
      text: lines.join('\n'),
      attributes: attrs.join('\n'),
      lines,
      attrValues,
      lineSample: lines.slice(0, 28),
    };
  });
}

function findEnglishLeaks({ text, attributes }, candidates) {
  const values = `${text}\n${attributes}`
    .split('\n')
    .map(normalize)
    .filter(Boolean);
  return candidates
    .filter((source) => {
      const normalizedSource = normalize(source);
      return values.some((value) => {
        if (value === normalizedSource) return true;
        if (normalizedSource.endsWith(':') && value.startsWith(normalizedSource)) return true;
        return false;
      });
    })
    .slice(0, 20);
}

async function auditRoute({ page, url, language, routePath, candidates, screenshotOnPass }) {
  const issues = [];
  await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 30000 });
  await page.waitForLoadState('networkidle', { timeout: 2500 }).catch(() => {});
  await page.waitForTimeout(500);

  const state = await collectPageState(page);
  const expectedDir = languageDir[language];

  if (state.dataLanguage !== language) {
    issues.push(`body data-language is ${state.dataLanguage || '(empty)'}`);
  }
  if (state.htmlDir !== expectedDir || state.bodyDir !== expectedDir) {
    issues.push(`dir mismatch html=${state.htmlDir || '(empty)'} body=${state.bodyDir || '(empty)'} expected=${expectedDir}`);
  }
  if (badEncodingPattern.test(`${state.text}\n${state.attributes}`)) {
    issues.push('bad encoding marker found');
  }
  if (language !== 'en') {
    const leaks = findEnglishLeaks(state, candidates);
    if (leaks.length) {
      issues.push(`untranslated English source keys: ${leaks.join(' | ')}`);
    }
  }

  const result = {
    language,
    route: routePath,
    finalUrl: page.url(),
    issues,
    sample: state.lineSample,
  };

  if (issues.length || screenshotOnPass) {
    const safeRoute = routePath === '/' ? 'home' : routePath.replace(/^\//, '').replace(/[^\w.-]+/g, '_');
    const screenshotPath = path.join(outputDir, `${language}-${safeRoute}.png`);
    await page.screenshot({ path: screenshotPath, fullPage: true }).catch(() => {});
    result.screenshot = screenshotPath;
  }

  return result;
}

(async () => {
  fs.mkdirSync(outputDir, { recursive: true });
  const { en, packs } = await loadI18n();
  const routes = loadRoutes();
  const browser = await chromium.launch({ headless: true });
  const results = [];

  try {
    for (const language of languages) {
      const pack = packs[language];
      const candidates = Object.keys(en).filter((key) =>
        language !== 'en'
        && isAuditableKey(key)
        && pack[key]
        && pack[key] !== key
        && pack[key] !== en[key],
      );

      const gateContext = await prepareContext(browser, language, false);
      const gatePage = await gateContext.newPage();
      await attachMocks(gatePage);
      results.push(await auditRoute({
        page: gatePage,
        url: `${baseUrl}/`,
        language,
        routePath: '/__legal-gate__',
        candidates,
        screenshotOnPass: language === 'ar' || language === 'zh',
      }));
      await gateContext.close();

      const context = await prepareContext(browser, language, true);
      const page = await context.newPage();
      await attachMocks(page);

      for (const routePath of routes) {
        const screenshotOnPass = routePath === '/' || (language === 'ar' && ['/analysis/messages', '/login', '/pricing'].includes(routePath));
        results.push(await auditRoute({
          page,
          url: `${baseUrl}${routePath}`,
          language,
          routePath,
          candidates,
          screenshotOnPass,
        }));
      }

      await context.close();
    }
  } finally {
    await browser.close();
  }

  const failures = results.filter((result) => result.issues.length);
  const report = {
    baseUrl,
    languages,
    routes,
    auditedPages: results.length,
    failures,
    generatedAt: new Date().toISOString(),
    results,
  };
  const reportPath = path.join(outputDir, 'report.json');
  fs.writeFileSync(reportPath, `${JSON.stringify(report, null, 2)}\n`);

  console.log(`Audited ${results.length} pages across ${languages.length} languages and ${routes.length} routes.`);
  console.log(`Report: ${reportPath}`);
  if (failures.length) {
    console.error(`${failures.length} i18n browser audit failure(s).`);
    failures.slice(0, 20).forEach((failure) => {
      console.error(`${failure.language} ${failure.route}: ${failure.issues.join('; ')}`);
    });
    process.exit(1);
  }
})();
