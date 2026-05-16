import fs from 'node:fs';
import path from 'node:path';
import parser from '@babel/parser';
import traverseModule from '@babel/traverse';

const traverse = traverseModule.default || traverseModule;
const root = path.resolve('src');
const localeOutput = path.resolve('src/i18n/locales/en.js');
const catalogOutput = path.resolve('src/i18n/catalog.json');
const extensions = new Set(['.js', '.jsx']);
const ignoredDirs = new Set(['node_modules', 'dist', '__tests__', 'i18n']);

const uiObjectKeys = new Set([
  'action',
  'ariaLabel',
  'body',
  'caption',
  'copy',
  'description',
  'emptyText',
  'eyebrow',
  'feedTitle',
  'helperText',
  'label',
  'legend',
  'message',
  'meta',
  'name',
  'placeholder',
  'subtitle',
  'summary',
  'text',
  'title',
  'tooltip',
]);

const uiAttributes = new Set([
  'alt',
  'aria-label',
  'placeholder',
  'title',
]);

const technicalExact = new Set([
  'GET',
  'POST',
  'PUT',
  'PATCH',
  'DELETE',
  'Bearer',
  'Authorization',
  'Content-Type',
  'application/json',
  'true',
  'false',
  'null',
  'undefined',
]);

const entries = new Map();

const normalize = (value) => String(value || '').replace(/\s+/g, ' ').trim();

const isMostlyCode = (text) => {
  if (/^(bg-|text-|border-|from-|to-|via-|hover:|focus:|grid|flex|rounded|shadow|px-|py-|mt-|mb-|w-|h-|z-)/.test(text)) return true;
  if (/^[.[#/]?[A-Za-z0-9_:/.[\]#?=&%()-]+$/.test(text) && !/\s/.test(text) && text.length > 18) return true;
  if (/^(\/api|\/v1|http|https|localStorage|sessionStorage|cryptoai_|watchlist_|messagePageCache)/.test(text)) return true;
  if (/^(VITE_|AbortError|AlphaVantage|CoinGecko)$/i.test(text)) return true;
  return false;
};

const shouldKeep = (value) => {
  const text = normalize(value);
  if (!text) return false;
  if (text.length < 2 || text.length > 280) return false;
  if (!/[A-Za-z]/.test(text)) return false;
  if (technicalExact.has(text)) return false;
  if (/^\[[A-Za-z]/.test(text)) return false;
  if (/^[A-Za-z]+(?:Left|Right|Up|Down|Circle|Square|Icon)$/.test(text)) return false;
  if (isMostlyCode(text)) return false;
  return true;
};

const classify = (source) => {
  const relative = source.replace(/\\/g, '/');
  if (relative.startsWith('pages/')) return relative.split('/').slice(0, 2).join('/');
  if (relative.startsWith('components/')) return relative.split('/').slice(0, 3).join('/');
  return relative.split('/')[0] || 'global';
};

const add = ({ value, file, kind }) => {
  const text = normalize(value);
  if (!shouldKeep(text)) return;
  const relativeFile = path.relative(root, file).replace(/\\/g, '/');
  const current = entries.get(text) || {
    key: text,
    files: new Set(),
    kinds: new Set(),
    groups: new Set(),
  };
  current.files.add(relativeFile);
  current.kinds.add(kind);
  current.groups.add(classify(relativeFile));
  entries.set(text, current);
};

const walk = (dir, files = []) => {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    if (entry.isDirectory() && ignoredDirs.has(entry.name)) continue;
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      walk(full, files);
    } else if (extensions.has(path.extname(entry.name))) {
      files.push(full);
    }
  }
  return files;
};

const keyName = (node) => node?.name || node?.value;

for (const file of walk(root)) {
  const code = fs.readFileSync(file, 'utf8');
  let ast;
  try {
    ast = parser.parse(code, {
      sourceType: 'module',
      plugins: ['jsx', 'classProperties', 'optionalChaining', 'nullishCoalescingOperator'],
    });
  } catch (error) {
    console.warn(`Skip ${file}: ${error.message}`);
    continue;
  }

  traverse(ast, {
    JSXText(pathNode) {
      add({ value: pathNode.node.value, file, kind: 'jsx-text' });
    },
    JSXAttribute(pathNode) {
      const name = keyName(pathNode.node.name);
      const value = pathNode.node.value;
      if (!uiAttributes.has(name) || !value) return;
      if (value.type === 'StringLiteral') {
        add({ value: value.value, file, kind: `jsx-attr:${name}` });
      }
    },
    ObjectProperty(pathNode) {
      const propName = keyName(pathNode.node.key);
      const value = pathNode.node.value;
      if (!uiObjectKeys.has(propName)) return;
      if (value.type === 'StringLiteral') {
        add({ value: value.value, file, kind: `object:${propName}` });
      }
      if (value.type === 'TemplateLiteral' && value.expressions.length === 0) {
        add({
          value: value.quasis.map((quasi) => quasi.value.cooked).join(''),
          file,
          kind: `object:${propName}`,
        });
      }
    },
    StringLiteral(pathNode) {
      const parent = pathNode.parent;
      if (parent?.type === 'ImportDeclaration') return;
      if (parent?.type === 'ExportNamedDeclaration') return;
      if (parent?.type === 'ObjectProperty') return;
      if (parent?.type === 'JSXAttribute') return;
      if (parent?.type === 'CallExpression' && parent.callee?.object?.name === 'console') return;
      const value = pathNode.node.value;
      if (/\s/.test(value) || /^[A-Z][A-Za-z]+/.test(value)) {
        add({ value, file, kind: 'string-literal' });
      }
    },
  });
}

const sorted = [...entries.values()]
  .map((entry) => ({
    key: entry.key,
    files: [...entry.files].sort(),
    kinds: [...entry.kinds].sort(),
    groups: [...entry.groups].sort(),
  }))
  .sort((a, b) => a.key.localeCompare(b.key));

const localeBody = sorted
  .map((entry) => `  ${JSON.stringify(entry.key)}: ${JSON.stringify(entry.key)}, // ${entry.files.slice(0, 3).join(', ')}`)
  .join('\n');

fs.mkdirSync(path.dirname(localeOutput), { recursive: true });
fs.writeFileSync(
  localeOutput,
  `// Generated source phrase inventory. Keep keys stable; translate values in sibling locale files.\nexport default {\n${localeBody}\n};\n`,
);
fs.writeFileSync(catalogOutput, `${JSON.stringify(sorted, null, 2)}\n`);

console.log(`Extracted ${sorted.length} source phrases`);
console.log(`Wrote ${path.relative(process.cwd(), localeOutput)}`);
console.log(`Wrote ${path.relative(process.cwd(), catalogOutput)}`);
