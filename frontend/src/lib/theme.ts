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
 * The primary colour: the header, page heroes and highlights. Each is pale enough for near-black
 * text in light mode and bright enough to be the text colour on the dark theme's black field.
 * When this list changes, update src/data/appIcons.json and run `npm run icons` (see CLAUDE.md).
 */
export const ACCENTS = [
  { id: 'mint', label: 'Mint', color: '#b8f5d0' },
  { id: 'sky', label: 'Sky', color: '#bfe0ff' },
  { id: 'lilac', label: 'Lilac', color: '#dccfff' },
  { id: 'rose', label: 'Rose', color: '#ffc9dc' },
  { id: 'peach', label: 'Peach', color: '#ffd2b0' },
  { id: 'butter', label: 'Butter', color: '#f6ea9c' },
] as const;
export type Accent = (typeof ACCENTS)[number]['id'];
const ACCENT_KEY = 'household.accent';

export const getAccent = (): Accent => {
  const a = localStorage.getItem(ACCENT_KEY);
  return ACCENTS.find((x) => x.id === a)?.id ?? 'mint';
};

/** styles.css builds --field and --fieldink from --accent; the light browser chrome follows it too. */
export function applyAccent(id: Accent = getAccent()) {
  const { color } = ACCENTS.find((x) => x.id === id) ?? ACCENTS[0];
  if (id === 'mint') localStorage.removeItem(ACCENT_KEY);
  else localStorage.setItem(ACCENT_KEY, id);
  document.documentElement.style.setProperty('--accent', color);
  document.querySelector('meta[name="theme-color"][media*="light"]')?.setAttribute('content', color);
}
