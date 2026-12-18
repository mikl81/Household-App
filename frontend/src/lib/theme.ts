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
