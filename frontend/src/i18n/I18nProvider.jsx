import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  DEFAULT_LANGUAGE,
  SUPPORTED_LANGUAGES,
  getLanguageMeta,
  isSupportedLanguage,
  translateText,
} from './languagePacks';
import { I18nContext } from './i18nContext';
import { setActiveI18nLanguage } from './runtime';

const STORAGE_KEY = 'safecapitai_language';
const SKIP_SELECTOR = 'script, style, noscript, svg, canvas, code, pre, textarea';
const ATTRIBUTES = ['placeholder', 'aria-label', 'title', 'alt'];
const textSources = new WeakMap();
const textLastRendered = new WeakMap();
const attributeSources = new WeakMap();
const attributeLastRendered = new WeakMap();

const getInitialLanguage = () => {
  if (typeof window === 'undefined') return DEFAULT_LANGUAGE;
  const stored = window.localStorage.getItem(STORAGE_KEY);
  if (isSupportedLanguage(stored)) return stored;
  const browserLanguage = String(window.navigator?.language || '').slice(0, 2).toLowerCase();
  return isSupportedLanguage(browserLanguage) ? browserLanguage : DEFAULT_LANGUAGE;
};

const shouldSkipNode = (node) => {
  const parent = node?.parentElement;
  if (!parent) return true;
  if (parent.closest('[data-i18n-skip]')) return true;
  return Boolean(parent.closest(SKIP_SELECTOR));
};

const rememberSource = (element, attribute, value) => {
  const sourceByAttribute = attributeSources.get(element) || {};
  const renderedByAttribute = attributeLastRendered.get(element) || {};
  if (!sourceByAttribute[attribute] || (renderedByAttribute[attribute] && value !== renderedByAttribute[attribute])) {
    sourceByAttribute[attribute] = value;
    attributeSources.set(element, sourceByAttribute);
  }
  return sourceByAttribute[attribute];
};

const translateAttributes = (root, language) => {
  const selector = ATTRIBUTES.map((attribute) => `[${attribute}]`).join(',');
  const elements = root.querySelectorAll?.(selector) || [];
  elements.forEach((element) => {
    if (element.closest('[data-i18n-skip]')) return;
    ATTRIBUTES.forEach((attribute) => {
      if (!element.hasAttribute(attribute)) return;
      const source = rememberSource(element, attribute.replace(/-([a-z])/g, (_, letter) => letter.toUpperCase()), element.getAttribute(attribute));
      const translated = translateText(source, language);
      if (element.getAttribute(attribute) !== translated) {
        element.setAttribute(attribute, translated);
      }
      const renderedByAttribute = attributeLastRendered.get(element) || {};
      renderedByAttribute[attribute.replace(/-([a-z])/g, (_, letter) => letter.toUpperCase())] = translated;
      attributeLastRendered.set(element, renderedByAttribute);
    });
  });
};

const translateTextNodes = (root, language) => {
  if (typeof document === 'undefined') return;
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  const nodes = [];
  let node = walker.nextNode();
  while (node) {
    nodes.push(node);
    node = walker.nextNode();
  }

  nodes.forEach((textNode) => {
    if (shouldSkipNode(textNode)) return;
    const current = textNode.nodeValue;
    if (!current || !current.trim()) return;
    const lastRendered = textLastRendered.get(textNode);
    if (!textSources.has(textNode) || (lastRendered && current !== lastRendered)) {
      textSources.set(textNode, current.replace(/\s+/g, ' ').trim());
    }
    const source = textSources.get(textNode);
    const translated = translateText(source, language);
    if (translated !== source && textNode.nodeValue !== translated) {
      textNode.nodeValue = translated;
    }
    textLastRendered.set(textNode, translated);
  });
};

const translateDom = (language) => {
  if (typeof document === 'undefined') return;
  translateTextNodes(document.body, language);
  translateAttributes(document.body, language);
};

export function I18nProvider({ children }) {
  const [language, setLanguageState] = useState(getInitialLanguage);
  const languageMeta = useMemo(() => getLanguageMeta(language), [language]);
  setActiveI18nLanguage(language);

  const setLanguage = useCallback((nextLanguage) => {
    const normalized = isSupportedLanguage(nextLanguage) ? nextLanguage : DEFAULT_LANGUAGE;
    setLanguageState(normalized);
    window.localStorage.setItem(STORAGE_KEY, normalized);
  }, []);

  const t = useCallback((value) => translateText(value, language), [language]);

  useEffect(() => {
    document.documentElement.lang = languageMeta.code;
    document.documentElement.dir = languageMeta.dir;
    document.body.dir = languageMeta.dir;
    document.body.dataset.language = languageMeta.code;
    setActiveI18nLanguage(language);
    translateDom(language);

    const observer = new MutationObserver((mutations) => {
      if (!mutations.length) return;
      window.requestAnimationFrame(() => translateDom(language));
    });

    observer.observe(document.body, {
      childList: true,
      subtree: true,
      characterData: true,
      attributes: true,
      attributeFilter: ATTRIBUTES,
    });

    return () => observer.disconnect();
  }, [language, languageMeta]);

  const value = useMemo(
    () => ({
      language,
      languageMeta,
      languages: SUPPORTED_LANGUAGES,
      setLanguage,
      t,
    }),
    [language, languageMeta, setLanguage, t],
  );

  return (
    <I18nContext.Provider value={value}>
      <React.Fragment key={language}>{children}</React.Fragment>
    </I18nContext.Provider>
  );
}
