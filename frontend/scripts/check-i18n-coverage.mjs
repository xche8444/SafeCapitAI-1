import en from '../src/i18n/locales/en.js';
import tr from '../src/i18n/locales/tr.js';
import zh from '../src/i18n/locales/zh.js';
import ar from '../src/i18n/locales/ar.js';
import ru from '../src/i18n/locales/ru.js';
import de from '../src/i18n/locales/de.js';
import es from '../src/i18n/locales/es.js';
import pt from '../src/i18n/locales/pt.js';

const packs = { tr, zh, ar, ru, de, es, pt };
const sourceKeys = Object.keys(en);
let failed = false;

for (const [language, pack] of Object.entries(packs)) {
  const missing = sourceKeys.filter((key) => !(key in pack));
  const unchanged = sourceKeys.filter((key) => pack[key] === key && !/^(Safe Guard|API|AI|BTC|ETH|NVDA|VWAP|RSI|MACD|PayPal|Stripe|Apple Pay|Google Pay)$/.test(key));
  if (missing.length || unchanged.length) {
    if (missing.length) failed = true;
    const reporter = missing.length ? console.error : console.warn;
    reporter(`${language}: ${missing.length} missing, ${unchanged.length} unchanged/technical`);
    if (missing.length) console.error(`  missing sample: ${missing.slice(0, 10).join(' | ')}`);
    if (unchanged.length) console.warn(`  unchanged sample: ${unchanged.slice(0, 10).join(' | ')}`);
  } else {
    console.log(`${language}: complete`);
  }
}

if (failed) process.exit(1);
