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
const sourceKeys = Object.keys(en);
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
];

const catalogByKey = new Map(catalog.map((entry) => [entry.key, entry]));
const isTechnical = (key) => technicalPatterns.some((pattern) => pattern.test(key));
const isUserFacing = (key) => {
  const entry = catalogByKey.get(key);
  if (!entry) return !isTechnical(key);
  if (isTechnical(key)) return false;
  return true;
};

let failed = false;

for (const [language, pack] of Object.entries(packs)) {
  const missing = sourceKeys.filter((key) => !(key in pack));
  const userFacingKeys = sourceKeys.filter(isUserFacing);
  const untranslatedUserFacing = userFacingKeys.filter((key) => pack[key] === key);
  const translatedCount = userFacingKeys.length - untranslatedUserFacing.length;
  const percent = userFacingKeys.length ? ((translatedCount / userFacingKeys.length) * 100).toFixed(1) : '100.0';

  if (missing.length) failed = true;
  console.log(`${language}: ${translatedCount}/${userFacingKeys.length} user-facing keys translated (${percent}%), ${missing.length} missing`);
  if (untranslatedUserFacing.length) {
    console.log(`  untranslated sample: ${untranslatedUserFacing.slice(0, 12).join(' | ')}`);
  }
  if (missing.length) {
    console.error(`  missing sample: ${missing.slice(0, 12).join(' | ')}`);
  }
}

if (failed) process.exit(1);
