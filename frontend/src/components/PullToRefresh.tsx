import { useEffect, useRef, useState } from 'react';

/** How far the indicator opens before letting go refreshes, and the furthest it opens. */
const TRIGGER = 76;
const MAX = 120;
/** Fingers travel further than the page does, so a small drag can't refresh by accident. */
const DRAG = 0.5;
/** The animation always plays long enough to be seen, even when the reload is instant. */
const MIN_SPIN_MS = 900;
const TIMEOUT_MS = 8000;
const FLAG = 'household-refreshed';

type Phase = 'idle' | 'pull' | 'ready' | 'loading' | 'failed';
const TEXT: Record<Phase, string> = {
  idle: '',
  pull: 'Pull down to refresh',
  ready: 'Let go to refresh',
  loading: 'Refreshing…',
  failed: "Can't reach the app. Check your connection.",
};

const wait = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));

/**
 * Whether the server answers at all. Reloading without this check would swap a working Home
 * Screen app for an error page with no way back. Any answer counts, and the service worker
 * never answers for /api/.
 */
async function reachable(): Promise<boolean> {
  const abort = new AbortController();
  const timer = setTimeout(() => abort.abort(), TIMEOUT_MS);
  try {
    await fetch('./api/health', { cache: 'no-store', signal: abort.signal });
    return true;
  } catch {
    return false;
  } finally {
    clearTimeout(timer);
  }
}

/** Touch screens: pull down from the top of any page to reload it. */
export function PullToRefresh() {
  const [phase, setPhase] = useState<Phase>('idle');
  const [done, setDone] = useState(() => sessionStorage.getItem(FLAG) === '1');
  const box = useRef<HTMLDivElement>(null);

  // Back from a refresh: say so for a moment.
  useEffect(() => {
    if (!done) return;
    sessionStorage.removeItem(FLAG);
    const t = window.setTimeout(() => setDone(false), 1800);
    return () => window.clearTimeout(t);
  }, [done]);

  useEffect(() => {
    let start: { x: number; y: number } | null = null;
    let pulling = false;
    let busy = false;
    let open = 0;

    const show = (px: number) => {
      open = px;
      box.current?.style.setProperty('--pull', `${px}px`);
      box.current?.style.setProperty('--p', String(Math.min(1, px / TRIGGER)));
    };
    const close = () => {
      pulling = false;
      start = null;
      box.current?.classList.remove('drag');
      show(0);
      setPhase('idle');
    };
    const refresh = async () => {
      busy = true;
      show(TRIGGER);
      setPhase('loading');
      const [ok] = await Promise.all([reachable(), wait(MIN_SPIN_MS)]);
      if (ok) {
        sessionStorage.setItem(FLAG, '1');
        window.location.reload();
        return;
      }
      setPhase('failed');
      await wait(3000);
      busy = false;
      close();
    };

    const onStart = (e: TouchEvent) => {
      if (pulling && e.touches.length > 1) return close();
      const el = e.target as Element;
      // Only from the very top of the page, and never through a pop-up, the bell panel or a toast.
      if (busy || e.touches.length !== 1 || window.scrollY > 0 || document.querySelector('.ov.on') || el.closest?.('.panel, .toasts')) {
        start = null;
        return;
      }
      start = { x: e.touches[0].clientX, y: e.touches[0].clientY };
    };
    const onMove = (e: TouchEvent) => {
      if (!start || busy) return;
      const dy = e.touches[0].clientY - start.y;
      const dx = e.touches[0].clientX - start.x;
      if (!pulling) {
        if (Math.abs(dx) < 8 && Math.abs(dy) < 8) return;
        // Scrolling down or swiping sideways (the tabs on a phone) is not a pull.
        if (dy <= Math.abs(dx) || window.scrollY > 0) {
          start = null;
          return;
        }
        pulling = true;
        box.current?.classList.add('drag');
      }
      if (e.cancelable) e.preventDefault();
      show(Math.max(0, Math.min(MAX, dy * DRAG)));
      setPhase(open >= TRIGGER ? 'ready' : 'pull');
    };
    const onEnd = () => {
      if (!pulling || busy) {
        start = null;
        return;
      }
      pulling = false;
      start = null;
      box.current?.classList.remove('drag');
      if (open >= TRIGGER) void refresh();
      else close();
    };
    const onCancel = () => {
      if (pulling && !busy) close();
      start = null;
    };

    document.addEventListener('touchstart', onStart, { passive: true });
    document.addEventListener('touchmove', onMove, { passive: false });
    document.addEventListener('touchend', onEnd);
    document.addEventListener('touchcancel', onCancel);
    return () => {
      document.removeEventListener('touchstart', onStart);
      document.removeEventListener('touchmove', onMove);
      document.removeEventListener('touchend', onEnd);
      document.removeEventListener('touchcancel', onCancel);
    };
  }, []);

  return (
    <>
      <div ref={box} className={`ptr ${phase}`}>
        <div>
          <svg width="32" height="32" viewBox="0 0 32 32" fill="none" strokeWidth="3.5" strokeLinecap="round" aria-hidden="true">
            <circle className="track" cx="16" cy="16" r="12" />
            <circle className="fill" cx="16" cy="16" r="12" pathLength="100" />
            <path className="arrow" d="M16 10.5v10M12 17l4 4 4-4" strokeWidth="2.6" strokeLinejoin="round" />
          </svg>
          <span role="status">{TEXT[phase]}</span>
        </div>
      </div>
      {done && (
        <div className="ptrdone" role="status">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="m5 12.5 4.5 4.5L19 7.5" />
          </svg>
          Refreshed
        </div>
      )}
    </>
  );
}
