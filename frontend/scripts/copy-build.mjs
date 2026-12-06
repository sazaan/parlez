import fs from 'node:fs';

const distAssets = new URL('../dist/assets/', import.meta.url);
const distRoot = new URL('../dist/', import.meta.url);
const staticDir = new URL('../../static/', import.meta.url);

function find(name) {
  for (const base of [distAssets, distRoot]) {
    const path = new URL(name, base);
    if (fs.existsSync(path)) return path;
  }
  return null;
}

const source = find('index.html');
if (!source) throw new Error('dist/index.html not found');

let html = fs.readFileSync(source, 'utf8');
html = html
  .replace(/href="\/landing\.css"/g, 'href="/static/landing.css?v=8"')
  .replace(/src="\/landing\.js"/g, 'src="/static/landing.js?v=8"')
  .replaceAll('__CANONICAL__', '/')
  .replaceAll('__OG_URL__', '/')
  .replaceAll('__OG_IMAGE__', '/static/og-card.svg')
  .replaceAll('__ICON__', '/static/logo.svg');
fs.writeFileSync(new URL('landing.html', staticDir), html);

for (const name of ['landing.css', 'landing.js']) {
  const path = find(name);
  if (!path) throw new Error(`dist ${name} not found`);
  fs.copyFileSync(path, new URL(name, staticDir));
}

console.log('Copied Vite build into static/landing.html, landing.css, landing.js');
