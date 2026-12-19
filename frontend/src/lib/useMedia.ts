import { useCallback, useSyncExternalStore } from 'react';

/** Phones, upright or on their side: too small for a month grid, so the calendar shows a week as a list. */
export const PHONE = '(max-width: 700px), (max-width: 950px) and (max-height: 500px)';

/** Whether a media query matches, kept current as the screen turns or resizes. */
export function useMedia(query: string): boolean {
  const subscribe = useCallback(
    (onChange: () => void) => {
      const m = window.matchMedia(query);
      m.addEventListener('change', onChange);
      return () => m.removeEventListener('change', onChange);
    },
    [query],
  );
  return useSyncExternalStore(subscribe, () => window.matchMedia(query).matches);
}
