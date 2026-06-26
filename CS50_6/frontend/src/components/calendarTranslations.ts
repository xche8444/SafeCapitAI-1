type TranslationMap = Record<string, Record<string, string>>;

// Simple static translation map for demonstration. Extend as needed.
const translations: TranslationMap = {
  en: {},
  zh: {
    'US Non-Farm Payrolls': '美国非农就业数据',
    'Federal Reserve Meeting': '美联储会议',
    // Add more mappings here.
  },
  tr: {
    'US Non-Farm Payrolls': 'ABD Tarım Dışı İstihdam',
    // ...
  },
  // other languages
};

/**
 * Returns the translated title if available, otherwise falls back to the original.
 */
export const translateEventTitle = (title: string, lang: string): string => {
  const lowerLang = lang.split('-')[0]; // e.g., zh-CN -> zh
  const langMap = translations[lowerLang] ?? {};
  return langMap[title] ?? title;
};
