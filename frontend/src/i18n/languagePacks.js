import en from './locales/en.js';
import tr from './locales/tr.js';
import zh from './locales/zh.js';
import ar from './locales/ar.js';
import ru from './locales/ru.js';
import de from './locales/de.js';
import es from './locales/es.js';
import pt from './locales/pt.js';

export const SUPPORTED_LANGUAGES = [
  { code: 'en', label: 'English', nativeLabel: 'English', dir: 'ltr', locale: 'en-US' },
  { code: 'tr', label: 'Turkish', nativeLabel: 'T\u00fcrk\u00e7e', dir: 'ltr', locale: 'tr-TR' },
  { code: 'zh', label: 'Chinese', nativeLabel: '\u4e2d\u6587', dir: 'ltr', locale: 'zh-CN' },
  { code: 'ar', label: 'Arabic', nativeLabel: '\u0627\u0644\u0639\u0631\u0628\u064a\u0629', dir: 'rtl', locale: 'ar' },
  { code: 'ru', label: 'Russian', nativeLabel: '\u0420\u0443\u0441\u0441\u043a\u0438\u0439', dir: 'ltr', locale: 'ru-RU' },
  { code: 'de', label: 'German', nativeLabel: 'Deutsch', dir: 'ltr', locale: 'de-DE' },
  { code: 'es', label: 'Spanish', nativeLabel: 'Espa\u00f1ol', dir: 'ltr', locale: 'es-ES' },
  { code: 'pt', label: 'Portuguese', nativeLabel: 'Portugu\u00eas', dir: 'ltr', locale: 'pt-PT' },
];

export const DEFAULT_LANGUAGE = 'en';

export const LOCALE_PACKS = {
  en,
  tr,
  zh,
  ar,
  ru,
  de,
  es,
  pt,
};

export const getLanguageMeta = (language) =>
  SUPPORTED_LANGUAGES.find((item) => item.code === language) || SUPPORTED_LANGUAGES[0];

export const isSupportedLanguage = (language) =>
  SUPPORTED_LANGUAGES.some((item) => item.code === language);

const getPack = (language) => LOCALE_PACKS[language] || LOCALE_PACKS[DEFAULT_LANGUAGE];

export const getLanguageTranslation = (source, language) => {
  if (!source || language === DEFAULT_LANGUAGE) return source;
  return getPack(language)[source] || source;
};

export const translateText = (source, language) => {
  const text = String(source ?? '');
  if (!text || language === DEFAULT_LANGUAGE) return text;
  if (text.includes('SafeCapitAI')) return text;
  return getLanguageTranslation(text, language);
};
