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
 * out from these three in paletteVars(). `bad` and `warn` are the error and warning colours, taken
 * from the palette itself where it has a warm colour (Sunset and Berry deepen their pink, Playroom and
 * Lilac their yellow or lime) and otherwise set against it (Meadow's watermelon answers its teal). Each
 * keeps clear of `acc`, so a warning never reads as a button.
 * When this list changes, update src/data/appIcons.json and run `npm run icons` (see CLAUDE.md).
 */
export const ACCENTS = [
  { id: 'meadow', label: 'Meadow', group: 'Analogous', color: '#b8f5d0', sec: '#c4ecf5', acc: '#0f7a5c', bad: '#e0566b', warn: '#f0954a' },
  { id: 'sunset', label: 'Sunset', group: 'Analogous', color: '#ffd2b0', sec: '#ffcfe0', acc: '#c2410c', bad: '#d6336c', warn: '#e6b422' },
  { id: 'harbor', label: 'Harbor', group: 'Complementary', color: '#bfe0ff', sec: '#ffdcc2', acc: '#c2410c', bad: '#d93a4f', warn: '#e9b52f' },
  { id: 'lilac', label: 'Lilac and lime', group: 'Complementary', color: '#dccfff', sec: '#e4f5a6', acc: '#6a3fd1', bad: '#d1387a', warn: '#d9c02b' },
  { id: 'playroom', label: 'Playroom', group: 'Triadic', color: '#bfe0ff', sec: '#fff0a8', acc: '#c92a63', bad: '#e5483a', warn: '#f0bd2c' },
  { id: 'garden', label: 'Garden', group: 'Triadic', color: '#b8f5d0', sec: '#ffd8b8', acc: '#6741d9', bad: '#db4a64', warn: '#f29a52' },
  { id: 'citrus', label: 'Citrus', group: 'Split complementary', color: '#ffd2b0', sec: '#c9e7ff', acc: '#4c3fd6', bad: '#d94060', warn: '#f28c38' },
  { id: 'berry', label: 'Berry', group: 'Split complementary', color: '#ffc9dc', sec: '#c6f1e1', acc: '#0e7480', bad: '#cf3f78', warn: '#eba33c' },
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
  return { h: Math.round(h * 60), s: Math.round(s * 100), l: Math.round(l * 100) };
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
 * Error and warning colours for one palette, light and dark, from its `bad` and `warn` anchors. The
 * anchors' own hue and saturation carry through; only lightness is solved, so text reads at 4.6:1 on
 * the tinted panels it sits on and the solid fills carry their white or near-black text.
 */
function statusVars(p: (typeof ACCENTS)[number]): Record<string, string> {
  const both = (light: string, dark: string) => `light-dark(${light},${dark})`;
  const pri = hsl(p.color);
  const white = [255, 255, 255];
  const ink = [17, 17, 17];
  const panelD = rgbOf(pri.h, 16, 9);
  const softL = rgbOf(pri.h, 30, 96);
  const softD = rgbOf(pri.h, 16, 13);
  const bad = hsl(p.bad);
  const warn = hsl(p.warn);
  const bl = bad.l;
  const wl = warn.l;
  const badDL = Math.min(bl + 6, 70);
  const badInkS = Math.min(bad.s + 25, 100);
  const badL = rgbOf(bad.h, bad.s, bl);
  const badD = rgbOf(bad.h, bad.s, badDL);
  const badInkL = solveL(bad.h, bad.s, 45, 12, 4.6, () => [white, mixRgb(badL, white, 0.2), mixRgb(badL, softL, 0.17)]);
  const badInkD = solveL(bad.h, badInkS, 68, 95, 4.6, () => [panelD, mixRgb(badD, panelD, 0.2), mixRgb(badD, softD, 0.17)]);
  const badFill = solveL(bad.h, bad.s, bl, 18, 4.6, () => [white]);
  const warnDL = Math.max(wl - 6, 48);
  // the bar, icon and border colour is the anchor itself: always beside text that says the same thing,
  // so it stays clean amber or yellow in light mode instead of being darkened to olive
  const warnL = rgbOf(warn.h, warn.s, wl);
  const warnD = rgbOf(warn.h, warn.s, warnDL);
  const washS = Math.min(warn.s, 90);
  const washL = rgbOf(warn.h, washS, 92);
  const washD = rgbOf(warn.h, 45, 11);
  const warnInkL = solveL(warn.h, warn.s, 40, 10, 4.6, () => [white, mixRgb(warnL, white, 0.2), washL]);
  const warnInkD = solveL(warn.h, warn.s, wl, 92, 4.6, () => [panelD, mixRgb(warnD, panelD, 0.2), washD]);
  const warnBright = solveL(warn.h, warn.s, wl, 88, 7, () => [ink]);
  return {
    '--bad': both(css(bad.h, bad.s, bl), css(bad.h, bad.s, badDL)),
    '--badink': both(css(bad.h, bad.s, badInkL), css(bad.h, badInkS, badInkD)),
    '--badfill': css(bad.h, bad.s, badFill),
    '--warn': both(css(warn.h, warn.s, wl), css(warn.h, warn.s, warnDL)),
    '--warnink': both(css(warn.h, warn.s, warnInkL), css(warn.h, warn.s, warnInkD)),
    '--warnfill': css(warn.h, warn.s, warnBright),
    '--warnwash': both(css(warn.h, washS, 92), css(warn.h, 45, 11)),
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
