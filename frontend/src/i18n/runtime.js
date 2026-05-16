import { DEFAULT_LANGUAGE, translateText } from './languagePacks';

let activeLanguage = DEFAULT_LANGUAGE;

const normalize = (value) => String(value || '').replace(/\s+/g, ' ').trim();

export const setActiveI18nLanguage = (language) => {
  activeLanguage = language || DEFAULT_LANGUAGE;
};

export const i18nText = (source, leading = '', trailing = '') => {
  const key = normalize(source);
  if (!key) return source || '';
  return `${leading}${translateText(key, activeLanguage)}${trailing}`;
};
