import appIcons from '../data/appIcons.json';
import { fromOldAccent } from './theme';

/**
 * Home Screen icon colour. iPadOS and iOS copy a web app's icon when it is added
 * to the Home Screen and never update it, so a new colour shows only after the
 * app is removed and added again. Choices live in src/data/appIcons.json.
 */
export interface AppIconOption { id: string; name: string; bg: string; accent: string }

export const APP_ICONS: AppIconOption[] = appIcons.options;
export const DEFAULT_APP_ICON = appIcons.default;
const KEY = 'household.appIcon';

const valid = (id: string | null): id is string => !!id && APP_ICONS.some((o) => o.id === id);

export const getAppIcon = (): string => {
  const id = fromOldAccent(localStorage.getItem(KEY));
  return valid(id) ? id : DEFAULT_APP_ICON;
};

export const appIconSrc = (id: string) => `./icons/${id}/icon.svg`;

/** A link that opens the app with this icon already chosen, for adding it again from Safari. */
export const appIconLink = (id: string) => `${location.origin}${location.pathname}?icon=${encodeURIComponent(id)}#home`;

function setLink(rel: string, href: string) {
  document.querySelectorAll<HTMLLinkElement>(`link[rel="${rel}"]`).forEach((l) => (l.href = href));
}

/**
 * Saves the choice and points the page's icon links and manifest at it, so the next
 * Add to Home Screen (or install) uses it. Called at start-up with no argument;
 * a ?icon= in the address wins over the saved choice.
 */
export function applyAppIcon(id?: string) {
  if (id === undefined) {
    const params = new URLSearchParams(location.search);
    const fromUrl = fromOldAccent(params.get('icon'));
    if (valid(fromUrl)) {
      id = fromUrl;
      params.delete('icon');
      const q = params.toString();
      history.replaceState(null, '', `${location.pathname}${q ? `?${q}` : ''}${location.hash}`);
    } else {
      id = getAppIcon();
    }
  }
  if (!valid(id)) id = DEFAULT_APP_ICON;
  if (id === DEFAULT_APP_ICON) localStorage.removeItem(KEY);
  else localStorage.setItem(KEY, id);

  const dir = id === DEFAULT_APP_ICON ? './icons' : `./icons/${id}`;
  setLink('apple-touch-icon', `${dir}/apple-touch-icon.png`);
  setLink('icon', `${dir}/icon.svg`);
  setLink('manifest', id === DEFAULT_APP_ICON ? './manifest.webmanifest' : `./icons/${id}/manifest.webmanifest`);
}
