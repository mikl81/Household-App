/**
 * Builds the Home Screen icons for every colour in src/data/appIcons.json.
 *   npm run icons
 * Writes public/icons/<id>/ (icon.svg, apple-touch-icon.png, icon-192.png,
 * icon-512.png, icon-maskable-512.png) and public/icons/<id>/manifest.webmanifest.
 * The default colour is also copied to public/icons/ so existing links keep working.
 */
import { readFileSync, writeFileSync, mkdirSync, copyFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { Resvg } from '@resvg/resvg-js';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const { default: def, options } = JSON.parse(readFileSync(join(root, 'src/data/appIcons.json'), 'utf8'));
const iconsDir = join(root, 'public/icons');
const baseManifest = JSON.parse(readFileSync(join(root, 'public/manifest.webmanifest'), 'utf8'));

const lum = (hex) => {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};
const contrast = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
const DARK = '#111111', LIGHT = '#ffffff', ACCENT = '#ec4647';

/** House with a grid of windows; one window is the red accent. `pad` shrinks the art for maskable icons. */
function svg({ bg, ink, accent }, pad = 0) {
  const s = 1 - pad * 2, o = 512 * pad;
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">
  <rect width="512" height="512" fill="${bg}"/>
  <g transform="translate(${o} ${o}) scale(${s})">
    <g fill="none" stroke="${ink}" stroke-width="28" stroke-linejoin="round" stroke-linecap="round">
      <path d="M116 236 256 120l140 116"/>
      <rect x="150" y="212" width="212" height="180" rx="22"/>
    </g>
    <g fill="${ink}">
      <rect x="186" y="260" width="40" height="34" rx="7"/>
      <rect x="236" y="260" width="40" height="34" rx="7"/>
      <rect x="286" y="260" width="40" height="34" rx="7"/>
      <rect x="186" y="314" width="40" height="34" rx="7"/>
      <rect x="236" y="314" width="40" height="34" rx="7" fill="${accent}"/>
    </g>
  </g>
</svg>
`;
}

const png = (markup, size) => new Resvg(markup, { fitTo: { mode: 'width', value: size } }).render().asPng();

for (const opt of options) {
  const ink = opt.ink ?? (contrast(opt.bg, DARK) >= contrast(opt.bg, LIGHT) ? DARK : LIGHT);
  // Keep the red window unless it would disappear into the background.
  const accent = contrast(opt.bg, ACCENT) >= 1.6 ? ACCENT : ink === DARK ? LIGHT : opt.ink ? ACCENT : DARK;
  const colours = { bg: opt.bg, ink, accent };
  const dir = join(iconsDir, opt.id);
  mkdirSync(dir, { recursive: true });
  const full = svg(colours);
  writeFileSync(join(dir, 'icon.svg'), full);
  writeFileSync(join(dir, 'apple-touch-icon.png'), png(full, 180));
  writeFileSync(join(dir, 'icon-192.png'), png(full, 192));
  writeFileSync(join(dir, 'icon-512.png'), png(full, 512));
  writeFileSync(join(dir, 'icon-maskable-512.png'), png(svg(colours, 0.1), 512));

  // Same manifest with this colour's icons; paths resolve from public/icons/<id>/.
  const manifest = {
    ...baseManifest,
    id: '../../',
    start_url: '../../#home',
    scope: '../../',
    theme_color: opt.bg,
    icons: baseManifest.icons.map((i) => ({ ...i, src: i.src.replace(/^icons\//, '') })),
  };
  writeFileSync(join(dir, 'manifest.webmanifest'), JSON.stringify(manifest, null, 2) + '\n');
  console.log(`${opt.id.padEnd(8)} bg ${opt.bg} ink ${ink} accent ${accent}`);
}

// The default colour also lives at the top of public/icons/ (index.html, manifest and sw.js use those paths).
for (const f of ['icon.svg', 'apple-touch-icon.png', 'icon-192.png', 'icon-512.png', 'icon-maskable-512.png']) {
  copyFileSync(join(iconsDir, def, f), join(iconsDir, f));
}
