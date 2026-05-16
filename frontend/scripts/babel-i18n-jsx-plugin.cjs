const UI_ATTRIBUTES = new Set(['placeholder', 'aria-label', 'title', 'alt']);

const normalize = (value) => String(value || '').replace(/\s+/g, ' ').trim();

const shouldTranslate = (value) => {
  const text = normalize(value);
  if (!text || text.length < 2) return false;
  if (!/[A-Za-z]/.test(text)) return false;
  if (/^(className|type|button|submit|reset|dialog|menu|page|left|right|top|bottom)$/i.test(text)) return false;
  if (/^(bg-|text-|border-|from-|to-|via-|hover:|focus:|grid|flex|rounded|shadow|px-|py-|mt-|mb-|w-|h-)/.test(text)) return false;
  return true;
};

module.exports = function i18nJsxPlugin({ types: t }) {
  const makeCall = (value, leading = '', trailing = '') =>
    t.callExpression(t.identifier('__i18nText'), [
      t.stringLiteral(normalize(value)),
      t.stringLiteral(leading),
      t.stringLiteral(trailing),
    ]);

  const hasImport = (programPath) =>
    programPath.node.body.some((node) =>
      t.isImportDeclaration(node)
      && node.source.value === '/src/i18n/runtime.js'
    );

  return {
    name: 'safeguard-i18n-jsx',
    visitor: {
      Program: {
        enter(path, state) {
          state.needsI18nImport = false;
        },
        exit(path, state) {
          if (!state.needsI18nImport || hasImport(path)) return;
          path.unshiftContainer(
            'body',
            t.importDeclaration(
              [t.importSpecifier(t.identifier('__i18nText'), t.identifier('i18nText'))],
              t.stringLiteral('/src/i18n/runtime.js'),
            ),
          );
        },
      },
      JSXText(path, state) {
        const raw = path.node.value;
        const key = normalize(raw);
        if (!shouldTranslate(key)) return;

        const leading = /^\s/.test(raw) ? ' ' : '';
        const trailing = /\s$/.test(raw) ? ' ' : '';
        state.needsI18nImport = true;
        path.replaceWith(t.jsxExpressionContainer(makeCall(key, leading, trailing)));
      },
      JSXAttribute(path, state) {
        const name = path.node.name?.name;
        if (!UI_ATTRIBUTES.has(name)) return;
        const value = path.node.value;
        if (!t.isStringLiteral(value) || !shouldTranslate(value.value)) return;
        state.needsI18nImport = true;
        path.node.value = t.jsxExpressionContainer(makeCall(value.value));
      },
    },
  };
};
