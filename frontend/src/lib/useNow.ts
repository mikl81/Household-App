import { useEffect, useState } from 'react';

/**
 * The current time, refreshed every minute and whenever the app comes back to
 * the foreground. A shared iPad can stay open for days, so anything that says
 * "today" or "next" must read from this rather than from a value fixed at load.
 */
export function useNow(intervalMs = 60_000): Date {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const tick = () => setNow(new Date());
    // Line the ticks up with the start of each minute so "Next 6:00 PM" turns over on time.
    let id: number | undefined;
    const first = window.setTimeout(() => {
      tick();
      id = window.setInterval(tick, intervalMs);
    }, intervalMs - (Date.now() % intervalMs));
    const onShow = () => document.visibilityState === 'visible' && tick();
    document.addEventListener('visibilitychange', onShow);
    window.addEventListener('focus', tick);
    return () => {
      window.clearTimeout(first);
      window.clearInterval(id);
      document.removeEventListener('visibilitychange', onShow);
      window.removeEventListener('focus', tick);
    };
  }, [intervalMs]);
  return now;
}
