import { useCallback, useEffect, useRef, useState } from 'react';
import { UNDO_MS } from './ui';
import { useSetDone } from './useSetDone';

/**
 * Ticking for lists that only show unfinished things. A ticked row stays where it is, crossed
 * out, for as long as Undo is offered, so the list doesn't jump under the next tap.
 */
export function useHeldTicks() {
  const setDone = useSetDone();
  const [held, setHeld] = useState<ReadonlySet<number>>(new Set());
  const timers = useRef(new Map<number, number>());

  const release = useCallback((id: number) => {
    timers.current.delete(id);
    setHeld((s) => new Set([...s].filter((x) => x !== id)));
  }, []);
  const tick = useCallback(
    (id: number, done: boolean) => {
      setDone(id, done);
      window.clearTimeout(timers.current.get(id));
      if (!done) return release(id);
      setHeld((s) => new Set(s).add(id));
      timers.current.set(id, window.setTimeout(() => release(id), UNDO_MS));
    },
    [setDone, release],
  );
  useEffect(() => {
    const t = timers.current;
    return () => t.forEach((timer) => window.clearTimeout(timer));
  }, []);
  return { held, tick };
}

/**
 * A ref for rows that can leave a list by themselves. If the row had focus, focus moves to the
 * list's heading (the tabindex="-1" inside the nearest data-list) instead of being lost.
 */
export const keepFocus = (el: HTMLElement | null) => () => {
  if (el?.contains(document.activeElement)) el.closest('[data-list]')?.querySelector<HTMLElement>('[tabindex="-1"]')?.focus({ preventScroll: true });
};
