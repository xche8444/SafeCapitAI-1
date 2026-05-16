import { createContext, useContext } from 'react';
import { DEFAULT_LANGUAGE, SUPPORTED_LANGUAGES, getLanguageMeta } from './languagePacks';

export const I18nContext = createContext({
  language: DEFAULT_LANGUAGE,
  languageMeta: getLanguageMeta(DEFAULT_LANGUAGE),
  languages: SUPPORTED_LANGUAGES,
  setLanguage: () => {},
  t: (value) => value,
});

export const useI18n = () => useContext(I18nContext);
