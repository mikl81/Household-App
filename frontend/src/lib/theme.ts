export type Theme = 'system' | 'light' | 'dark';
const KEY = 'household.theme';

export const getTheme = (): Theme => {
  const t = localStorage.getItem(KEY);
  return t === 'light' || t === 'dark' ? t : 'system';
};

/** Light, dark or follow the device. styles.css reads data-theme on <html>. */
export function applyTheme(t: Theme = getTheme()) {
  if (t === 'system') {
    localStorage.removeItem(KEY);
    delete document.documentElement.dataset.theme;
  } else {
    localStorage.setItem(KEY, t);
    document.documentElement.dataset.theme = t;
  }
}

/**
 * The colour palettes in Settings > Colour palette. `color` is the primary: the header and the app
 * icon. `sec` fills the big page panels. `acc` is for buttons, the open tab, today and links, so it
 * is strong enough for white text. Everything else (page, rows, lines, text, dark mode) is worked
 * out from these three in paletteVars(). `bad` and `warn` are the hues of the error red and warning
 * amber: each stays clearly red or amber but leans toward the palette, and keeps clear of its `acc`.
 * When this list changes, update src/data/appIcons.json and run `npm run icons` (see CLAUDE.md).
 */
export const ACCENTS = [
  { id: 'meadow', label: 'Meadow', group: 'Analogous', color: '#b8f5d0', sec: '#c4ecf5', acc: '#0f7a5c', bad: 356, warn: 36 },
  { id: 'sunset', label: 'Sunset', group: 'Analogous', color: '#ffd2b0', sec: '#ffcfe0', acc: '#c2410c', bad: 348, warn: 42 },
  { id: 'harbor', label: 'Harbor', group: 'Complementary', color: '#bfe0ff', sec: '#ffdcc2', acc: '#c2410c', bad: 354, warn: 43 },
  { id: 'lilac', label: 'Lilac and lime', group: 'Complementary', color: '#dccfff', sec: '#e4f5a6', acc: '#6a3fd1', bad: 340, warn: 40 },
  { id: 'playroom', label: 'Playroom', group: 'Triadic', color: '#bfe0ff', sec: '#fff0a8', acc: '#c92a63', bad: 4, warn: 32 },
  { id: 'garden', label: 'Garden', group: 'Triadic', color: '#b8f5d0', sec: '#ffd8b8', acc: '#6741d9', bad: 352, warn: 38 },
  { id: 'citrus', label: 'Citrus', group: 'Split complementary', color: '#ffd2b0', sec: '#c9e7ff', acc: '#4c3fd6', bad: 350, warn: 42 },
  { id: 'berry', label: 'Berry', group: 'Split complementary', color: '#ffc9dc', sec: '#c6f1e1', acc: '#0e7480', bad: 345, warn: 36 },
] as const;
export type Accent = (typeof ACCENTS)[number]['id'];
export const PALETTE_GROUPS = [...new Set(ACCENTS.map((a) => a.group))];
export const DEFAULT_ACCENT: Accent = 'meadow';
const PALETTE_KEY = 'household.palette';

/** The single primary colours that palettes replaced, for choices and icon links saved before then. */
const OLD_ACCENTS: Record<string, Accent> = { mint: 'meadow', sky: 'harbor', lilac: 'lilac', rose: 'berry', peach: 'sunset', butter: 'playroom' };
export const fromOldAccent = (id: string | null): string | null => (id && OLD_ACCENTS[id]) || id;

export const getAccent = (): Accent => {
  const id = localStorage.getItem(PALETTE_KEY) ?? fromOldAccent(localStorage.getItem('household.accent'));
  return ACCENTS.find((x) => x.id === id)?.id ?? DEFAULT_ACCENT;
};

/** Hue, saturation and lightness of "#rrggbb": degrees and percentages. */
function hsl(hex: string) {
  const [r, g, b] = [1, 3, 5].map((n) => parseInt(hex.slice(n, n + 2), 16) / 255);
  const max = Math.max(r, g, b);
  const d = max - Math.min(r, g, b);
  const l = max - d / 2;
  const s = d ? d / (1 - Math.abs(2 * l - 1)) : 0;
  const h = !d ? 0 : max === r ? ((g - b) / d + 6) % 6 : max === g ? (b - r) / d + 2 : (r - g) / d + 4;
  return { h: Math.round(h * 60), s: Math.round(s * 100) };
}
const css = (h: number, s: number, l: number) => `hsl(${h} ${s}% ${l}%)`;

/** "hsl(h s% l%)" as 0-255 RGB. */
function rgbOf(h: number, s: number, l: number): [number, number, number] {
  const a = (s / 100) * Math.min(l / 100, 1 - l / 100);
  const f = (n: number) => {
    const k = (n + h / 30) % 12;
    return Math.round(255 * (l / 100 - a * Math.max(-1, Math.min(k - 3, 9 - k, 1))));
  };
  return [f(0), f(8), f(4)];
}
const mixRgb = (a: number[], b: number[], t: number) => a.map((v, i) => Math.round(v * t + b[i] * (1 - t)));
const lum = (c: number[]) => {
  const [r, g, b] = c.map((v) => ((v /= 255) <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};
const ratio = (a: number[], b: number[]) => {
  const [x, y] = [lum(a), lum(b)].sort((m, n) => n - m);
  return (x + 0.05) / (y + 0.05);
};
/**
 * The first lightness, stepping from `from` toward `to`, at which hue `h` at saturation `s` reads at
 * `min`:1 or better on every background `on` gives for that colour, so every palette passes WCAG AA.
 */
function solveL(h: number, s: number, from: number, to: number, min: number, on: (c: number[]) => number[][]) {
  const step = from > to ? -1 : 1;
  for (let l = from; step < 0 ? l >= to : l <= to; l += step) {
    const c = rgbOf(h, s, l);
    if (on(c).every((bg) => ratio(c, bg) >= min)) return l;
  }
  return to;
}

/**
 * Error red and warning amber for one palette, light and dark. Fills (bars, rings, dots) stay
 * bright; the text colours are solved against the tinted panels they sit on, and the solid fills
 * against the white or near-black text they carry.
 */
function statusVars(p: (typeof ACCENTS)[number]): Record<string, string> {
  const both = (light: string, dark: string) => `light-dark(${light},${dark})`;
  const pri = hsl(p.color);
  const white = [255, 255, 255];
  const panelD = rgbOf(pri.h, 16, 9);
  const softL = rgbOf(pri.h, 30, 96);
  const softD = rgbOf(pri.h, 16, 13);
  const { bad: b, warn: w } = p;
  // red
  const badL = rgbOf(b, 78, 58);
  const badD = rgbOf(b, 76, 64);
  const badInkL = solveL(b, 72, 45, 15, 4.6, () => [white, mixRgb(badL, white, 0.2), mixRgb(badL, softL, 0.17)]);
  const badInkD = solveL(b, 100, 70, 95, 4.6, () => [panelD, mixRgb(badD, panelD, 0.2), mixRgb(badD, softD, 0.17)]);
  const badFill = solveL(b, 70, 52, 20, 4.6, () => [white]);
  // amber
  const warnL = rgbOf(w, 100, 33);
  const warnD = rgbOf(w, 100, 48);
  const washL = rgbOf(w, 100, 92);
  const washD = rgbOf(w, 60, 11);
  const warnInkL = solveL(w, 100, 33, 10, 4.6, () => [white, mixRgb(warnL, white, 0.2), washL]);
  const warnInkD = solveL(w, 100, 48, 90, 4.6, () => [panelD, mixRgb(warnD, panelD, 0.2), washD]);
  const dark = [17, 17, 17];
  const warnFillL = solveL(w, 100, 70, 85, 7, () => [dark]);
  const warnFillD = solveL(w, 95, 48, 80, 7, () => [dark]);
  return {
    '--bad': both(css(b, 78, 58), css(b, 76, 64)),
    '--badink': both(css(b, 72, badInkL), css(b, 100, badInkD)),
    '--badfill': css(b, 70, badFill),
    '--warn': both(css(w, 100, 33), css(w, 100, 48)),
    '--warnink': both(css(w, 100, warnInkL), css(w, 100, warnInkD)),
    '--warnfill': both(css(w, 100, warnFillL), css(w, 95, warnFillD)),
    '--warnwash': both(css(w, 100, 92), css(w, 60, 11)),
  };
}

/** Every colour role styles.css reads, each with its light and dark value. */
function paletteVars(p: (typeof ACCENTS)[number]): Record<string, string> {
  const pri = hsl(p.color);
  const sec = hsl(p.sec);
  const acc = hsl(p.acc);
  const tint = (s: number, l: number) => css(pri.h, s, l);
  const both = (light: string, dark: string) => `light-dark(${light},${dark})`;
  return {
    '--accent': p.color,
    '--iconacc': p.acc,
    '--bg': both(tint(40, 99), tint(18, 6)),
    '--panel': both('#fff', tint(16, 9)),
    '--soft': both(tint(30, 96), tint(16, 13)),
    '--line': both(tint(20, 89), tint(14, 20)),
    '--ink': both(tint(35, 9), tint(20, 95)),
    '--mute': both(tint(8, 38), tint(10, 68)),
    '--field': both(p.color, darkField(p)),
    '--fieldink': both(tint(40, 7), p.color),
    '--hero': both(p.sec, css(sec.h, Math.min(sec.s, 40), 17)),
    '--heroink': both(css(sec.h, 40, 8), p.sec),
    '--act': both(p.acc, css(acc.h, Math.min(acc.s + 10, 90), 72)),
    '--actink': both('#fff', tint(30, 8)),
    '--link': both(p.acc, css(acc.h, 80, 75)),
    '--sel': both(`color-mix(in srgb,${p.acc} 10%,transparent)`, `color-mix(in srgb,${css(acc.h, 60, 60)} 18%,transparent)`),
    ...statusVars(p),
  };
}
const darkField = (p: (typeof ACCENTS)[number]) => {
  const { h, s } = hsl(p.color);
  return css(h, Math.min(s, 45), 20);
};

/** Shows a palette without saving it, as Settings does while one is pointed at. The browser chrome follows. */
export function showAccent(id: Accent) {
  const p = ACCENTS.find((x) => x.id === id) ?? ACCENTS[0];
  for (const [k, v] of Object.entries(paletteVars(p))) document.documentElement.style.setProperty(k, v);
  document.querySelector('meta[name="theme-color"][media*="light"]')?.setAttribute('content', p.color);
  document.querySelector('meta[name="theme-color"][media*="dark"]')?.setAttribute('content', darkField(p));
}

/** Saves a palette and shows it. Called at start-up with no argument. */
export function applyAccent(id: Accent = getAccent()) {
  if (id === DEFAULT_ACCENT) localStorage.removeItem(PALETTE_KEY);
  else localStorage.setItem(PALETTE_KEY, id);
  localStorage.removeItem('household.accent');
  localStorage.removeItem('household.mix');
  showAccent(id);
}
