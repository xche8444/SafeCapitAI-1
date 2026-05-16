export function createLocalePack(source, translations = {}, legacyOverrides = {}) {
  const exactTranslations = Array.isArray(translations)
    ? { ...Object.fromEntries(translations), ...legacyOverrides }
    : translations;

  return Object.fromEntries(
    Object.keys(source).map((key) => [
      key,
      Object.prototype.hasOwnProperty.call(exactTranslations, key)
        ? exactTranslations[key]
        : source[key],
    ]),
  );
}
