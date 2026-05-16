import fs from 'node:fs/promises';
import path from 'node:path';
import en from '../src/i18n/locales/en.js';
import tr from '../src/i18n/locales/tr.js';
import zh from '../src/i18n/locales/zh.js';
import ar from '../src/i18n/locales/ar.js';
import ru from '../src/i18n/locales/ru.js';
import de from '../src/i18n/locales/de.js';
import es from '../src/i18n/locales/es.js';
import pt from '../src/i18n/locales/pt.js';
import catalog from '../src/i18n/catalog.json' with { type: 'json' };

const packs = { tr, zh, ar, ru, de, es, pt };
const targetCodes = {
  tr: 'tr',
  zh: 'zh-CN',
  ar: 'ar',
  ru: 'ru',
  de: 'de',
  es: 'es',
  pt: 'pt',
};

const technicalPatterns = [
  /^[-_./#?=&:%()[\]{}0-9]+$/,
  /^[.[#/]?[A-Za-z0-9_:/.[\]#?=&%()-]{18,}$/,
  /^(0 B|AE|AT|API|AI|RSI|MACD|VWAP|VaR|Safe Guard|Stripe|PayPal|Apple Pay|Google Pay)$/,
  /^(Binance API|CoinGecko API|NewsAPI|Alpha Vantage|Finnhub|Yahoo Finance)$/,
  /^(Amazon\.com Inc\.|Apple Inc\.|Tesla Inc\.|Microsoft Corporation|NVIDIA Corporation|s&p 500)$/i,
  /^(Max Sharpe|VaR \(95%\)|Volume \(24h\)|N \/|P \/|support@safeguard\.com|you@example\.com)$/,
  /^(rgba\(|hsla?\()/,
  /(?:^|\s)(?:border|bg-|text-|hover:|focus-visible:|rounded|opacity-|pointer-events-none|inline-flex|items-center|justify-center|align-middle|tracking-widest|p-\d|pt-\d|ml-auto|\[&:)/,
  /^[A-Z]{2,8}$/,
  /^[A-Z0-9]{2,12}\/[A-Z0-9]{2,12}$/,
];

const catalogByKey = new Map(catalog.map((entry) => [entry.key, entry]));
const sourceKeys = Object.keys(en);
const cacheDir = path.resolve('tmp/i18n-cache');

const isTechnical = (key) => technicalPatterns.some((pattern) => pattern.test(key));
const isUserFacing = (key) => {
  const entry = catalogByKey.get(key);
  if (!entry) return !isTechnical(key);
  if (isTechnical(key)) return false;
  return true;
};

const hasTranslation = (pack, key) => pack[key] && pack[key] !== key && pack[key] !== en[key];

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

const translate = async (text, target) => {
  const params = new URLSearchParams({
    client: 'gtx',
    sl: 'en',
    tl: target,
    dt: 't',
    q: text,
  });
  const response = await fetch(`https://translate.googleapis.com/translate_a/single?${params.toString()}`, {
    headers: { 'User-Agent': 'Mozilla/5.0' },
  });
  if (!response.ok) throw new Error(`translate ${target} ${response.status}`);
  const payload = await response.json();
  return (payload?.[0] || []).map((part) => part?.[0] || '').join('').trim() || text;
};

const loadCache = async (language) => {
  await fs.mkdir(cacheDir, { recursive: true });
  const file = path.join(cacheDir, `${language}.json`);
  try {
    return JSON.parse(await fs.readFile(file, 'utf8'));
  } catch {
    return {};
  }
};

const saveCache = async (language, cache) => {
  await fs.writeFile(path.join(cacheDir, `${language}.json`), `${JSON.stringify(cache, null, 2)}\n`);
};

const formatLocale = (translations) => {
  const body = Object.entries(translations)
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([key, value]) => `  ${JSON.stringify(key)}: ${JSON.stringify(value)},`)
    .join('\n');
  return [
    "import en from './en.js';",
    "import { createLocalePack } from './createLocalePack.js';",
    '',
    'const translations = {',
    body,
    '};',
    '',
    'export default createLocalePack(en, translations);',
    '',
  ].join('\n');
};

const requestedLanguages = process.argv.slice(2);
const languagesToFill = requestedLanguages.length
  ? requestedLanguages.filter((language) => packs[language])
  : Object.keys(packs);

for (const language of languagesToFill) {
  const target = targetCodes[language];
  const currentPack = packs[language];
  const cache = await loadCache(language);
  const translations = {};
  const keys = sourceKeys.filter((key) => isUserFacing(key));
  let completed = 0;

  for (const key of keys) {
    if (hasTranslation(currentPack, key)) {
      translations[key] = currentPack[key];
    } else if (cache[key]) {
      translations[key] = cache[key];
    } else {
      try {
        translations[key] = await translate(key, target);
        cache[key] = translations[key];
        await sleep(10);
      } catch (error) {
        console.warn(`${language}: failed ${key}: ${error.message}`);
        translations[key] = key;
      }
    }
    completed += 1;
    if (completed % 100 === 0) {
      console.log(`${language}: ${completed}/${keys.length}`);
      await saveCache(language, cache);
    }
  }

  await saveCache(language, cache);
  await fs.writeFile(path.resolve(`src/i18n/locales/${language}.js`), formatLocale(translations));
  console.log(`${language}: wrote ${Object.keys(translations).length} exact translations`);
}
