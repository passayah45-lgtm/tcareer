// The same-origin gateway serves the entry at /owner/center, not the site root.
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const crypto = require('node:crypto');
const vm = require('node:vm');
const frontend = path.resolve(process.argv[2] || path.join(__dirname, '../../frontend'));
const modules = path.join(frontend, 'node_modules');
const ts = require(path.join(modules, 'typescript'));
const read = (...parts) => fs.readFileSync(path.join(...parts));
const pair = process.argv.includes('--first-use');
const js = ts.transpileModule(['center.jsx', pair ? 'first_pair.jsx' : 'protected_owner.jsx']
  .map(file => read(__dirname, file).toString()).join('\n'), {
  fileName: 'center.jsx', reportDiagnostics: true,
  compilerOptions: { jsx: ts.JsxEmit.React, target: ts.ScriptTarget.ES2022 }
});
if (js.diagnostics.length) throw Error('Owner compilation failed');
const files = {
  'index.html': read(__dirname, 'index.html'),
  'styles.css': read(__dirname, 'styles.css'),
  'brand.png': read(frontend, 'public/brand/tcareer.png'),
  'geist.woff2': read(modules, 'next/dist/next-devtools/server/font/geist-latin.woff2'),
  'react.js': read(modules, 'react/umd/react.production.min.js'),
  'dom.js': read(modules, 'react-dom/umd/react-dom.production.min.js'),
  'icons.js': 'window.react=window.React;\n' + read(modules, 'lucide-react/dist/umd/lucide-react.min.js'),
  'center.js': js.outputText
};
// Keep all local assets scoped to the owner namespace, including the preload targets.
const prefix = '/owner/assets/';
const html = files['index.html'].toString();
for (const name of Object.keys(files)) {
  if (name === 'index.html') continue;
  const attr = name.endsWith('.js') ? 'src' : 'href';
  if (!html.includes(`${attr}="${prefix}${name}"`)) throw Error('Missing scoped asset: ' + name);
}
if (!files['styles.css'].includes(`url("${prefix}geist.woff2")`) ||
    !read(__dirname, 'center.jsx').includes(`src="${prefix}brand.png"`)) {
  throw Error('Owner assets must not use the main site root');
}
if (pair) {
  const scope = text => text.toString().replaceAll(prefix, '/owner/first-pair/assets/');
  files['styles.css'] = scope(files['styles.css']) + '\n' + read(__dirname, 'first_pair.css');
  files['index.html'] = scope(html);
  files['center.js'] = scope(files['center.js']);
}
const output = fs.mkdtempSync(path.join(os.tmpdir(), pair ? 'owner-first-use-' : 'owner-static-'));
const manifest = [];
for (const [name, data] of Object.entries(files)) {
  if (!data.length) throw Error('Empty asset');
  if (name.endsWith('.js')) new vm.Script(data.toString());
  fs.writeFileSync(path.join(output, name), data, {flag: 'wx'});
  manifest.push(crypto.createHash('sha256').update(data).digest('hex') + '  ' + name);
}
fs.writeFileSync(path.join(output, 'SHA256SUMS'), manifest.join('\n') + '\n', {flag:'wx'});
console.log('OWNER_STATIC_BUILT', output, manifest.length);
