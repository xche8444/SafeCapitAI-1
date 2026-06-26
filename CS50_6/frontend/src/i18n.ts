import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';

// Per-language translation bundles live in ./locales/{lang}.json and are loaded
// on demand. Previously all 8 languages (~172KB) were bundled into the initial
// JS; now only the active language (+ en fallback) is fetched.
export const SUPPORTED_LANGS = ['en', 'tr', 'zh', 'ar', 'ru', 'de', 'es', 'pt'] as const;

const _loaded = new Set<string>();

async function _loadBundle(lng: string): Promise<void> {
  if (_loaded.has(lng) || !(SUPPORTED_LANGS as readonly string[]).includes(lng)) return;
  const mod = await import(`./locales/${lng}.json`);
  i18n.addResourceBundle(lng, 'translation', mod.default, true, true);
  _loaded.add(lng);
}

function _readStored(): string {
  try {
    const v = localStorage.getItem('lang');
    if (v && (SUPPORTED_LANGS as readonly string[]).includes(v)) return v;
  } catch {
    /* localStorage unavailable */
  }
  return 'en';
}

const initialLang = _readStored();

const _initPromise = i18n.use(initReactI18next).init({
  lng: initialLang,
  fallbackLng: 'en',
  resources: {},
  interpolation: { escapeValue: false },
});

/** Switch language: load its bundle on demand, persist the choice, then apply. */
export async function changeLanguage(lng: string): Promise<void> {
  await _loadBundle(lng);
  if (lng !== 'en') await _loadBundle('en'); // keep en available as fallback
  try {
    localStorage.setItem('lang', lng);
  } catch {
    /* ignore */
  }
  await i18n.changeLanguage(lng);
}

/** Resolves once the initial language (+ en fallback) are loaded. main.tsx waits
 *  on this before rendering so the first paint is already translated. */
export const i18nReady: Promise<void> = (async () => {
  await _initPromise;
  await _loadBundle('en');
  if (initialLang !== 'en') await _loadBundle(initialLang);
  await i18n.changeLanguage(initialLang);
})();

export default i18n;
