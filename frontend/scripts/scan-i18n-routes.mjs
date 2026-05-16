import fs from 'node:fs';
import path from 'node:path';
import parser from '@babel/parser';
import traverseModule from '@babel/traverse';

const traverse = traverseModule.default || traverseModule;
const appFile = path.resolve('src/App.js');
const output = path.resolve('src/i18n/routes.json');
const code = fs.readFileSync(appFile, 'utf8');
const ast = parser.parse(code, { sourceType: 'module', plugins: ['jsx'] });

const imports = new Map();
const routes = [];

traverse(ast, {
  ImportDeclaration(pathNode) {
    const source = pathNode.node.source.value;
    for (const specifier of pathNode.node.specifiers) {
      if (specifier.type === 'ImportDefaultSpecifier') {
        imports.set(specifier.local.name, source);
      }
    }
  },
  JSXElement(pathNode) {
    const opening = pathNode.node.openingElement;
    if (opening.name?.name !== 'Route') return;
    const route = { path: '', component: '', source: '' };
    for (const attr of opening.attributes) {
      if (attr.type !== 'JSXAttribute') continue;
      if (attr.name?.name === 'path' && attr.value?.type === 'StringLiteral') route.path = attr.value.value;
      if (attr.name?.name === 'element' && attr.value?.type === 'JSXExpressionContainer') {
        const expression = attr.value.expression;
        const findComponent = (node) => {
          if (!node) return '';
          if (node.type === 'JSXElement') {
            const name = node.openingElement.name;
            if (name.type === 'JSXIdentifier' && imports.has(name.name)) return name.name;
            for (const child of node.children || []) {
              const found = findComponent(child);
              if (found) return found;
            }
          }
          return '';
        };
        route.component = findComponent(expression);
        route.source = imports.get(route.component) || '';
      }
    }
    if (route.path) routes.push(route);
  },
});

fs.mkdirSync(path.dirname(output), { recursive: true });
fs.writeFileSync(output, `${JSON.stringify(routes, null, 2)}\n`);
console.log(`Found ${routes.length} routes`);
console.log(`Wrote ${path.relative(process.cwd(), output)}`);
