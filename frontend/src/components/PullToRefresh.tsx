import { useEffect, useRef, useState, type CSSProperties } from 'react';

/** How far the indicator opens before letting go refreshes, and the furthest it opens. */
const TRIGGER = 76;
const MAX = 120;
/** Fingers travel further than the page does, so a small drag can't refresh by accident. */
const DRAG = 0.5;
/** Long enough for the spin to ease in and be seen, even when the server answers at once. */
const MIN_SPIN_MS = 1400;
/** The page fades out for this long before it reloads (styles.css). */
const FADE_MS = 260;
/** How long "Refreshed" stays before the band closes. */
const DONE_MS = 1100;
/** How long the band takes to close (styles.css). */
const CLOSE_MS = 500;
const TIMEOUT_MS = 8000;
const FLAG = 'household-refreshed';

type Phase = 'idle' | 'pull' | 'ready' | 'loading' | 'leaving' | 'done' | 'failed';
const TEXT: Record<Phase, string> = {
  idle: '',
  pull: 'Pull down to refresh',
  ready: 'Let go to refresh',
  loading: 'Refreshing…',
  leaving: 'Refreshing…',
  done: 'Refreshed',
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

/**
 * Touch screens: pull down from the top of any page to reload it. It sits at the top of the pinned
 * header, so the band opens above it, below the status bar, and shows wherever the page is scrolled.
 */
export function PullToRefresh() {
  // Back from a refresh, the band starts open as it was left, confirms, then closes.
  const [phase, setPhase] = useState<Phase>(() => (sessionStorage.getItem(FLAG) === '1' ? 'done' : 'idle'));
  const [text, setText] = useState(TEXT[phase]);
  const box = useRef<HTMLDivElement>(null);

  // The words stay while the band closes, rather than vanishing from it.
  useEffect(() => {
    if (phase !== 'idle') return setText(TEXT[phase]);
    const t = window.setTimeout(() => setText(''), CLOSE_MS);
    return () => window.clearTimeout(t);
  }, [phase]);

  useEffect(() => {
    let start: { x: number; y: number } | null = null;
    let pulling = false;
    let busy = false;
    let open = 0;
    let doneTimer = 0;

    const show = (px: number) => {
      open = px;
      box.current?.style.setProperty('--pull', `${px}px`);
      box.current?.style.setProperty('--p', String(Math.min(1, px / TRIGGER)));
    };
    const close = () => {
      pulling = false;
      start = null;
      box.current?.removeAttribute('data-drag');
      show(0);
      setPhase('idle');
    };
    /** Closes a band that is showing a message, keeping the message until it is out of sight. */
    const settle = () => {
      box.current?.style.setProperty('--pull', '0px');
      doneTimer = window.setTimeout(() => {
        busy = false;
        close();
      }, CLOSE_MS);
    };
    const refresh = async () => {
      busy = true;
      show(TRIGGER);
      setPhase('loading');
      const [ok] = await Promise.all([reachable(), wait(MIN_SPIN_MS)]);
      if (ok) {
        sessionStorage.setItem(FLAG, '1');
        setPhase('leaving');
        await wait(FADE_MS);
        window.location.reload();
        return;
      }
      setPhase('failed');
      await wait(3000);
      settle();
    };

    if (sessionStorage.getItem(FLAG) === '1') {
      busy = true;
      doneTimer = window.setTimeout(() => {
        sessionStorage.removeItem(FLAG);
        settle();
      }, DONE_MS);
    }

    const onStart = (e: TouchEvent) => {
      if (pulling && e.touches.length > 1) return close();
      const el = e.target as Element;
      // Only from the very top of the page, and never through a pop-up or a toast.
      if (busy || e.touches.length !== 1 || window.scrollY > 0 || document.querySelector('.ov.on') || el.closest?.('.toasts')) {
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
        box.current?.setAttribute('data-drag', '');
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
      box.current?.removeAttribute('data-drag');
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
      window.clearTimeout(doneTimer);
      document.removeEventListener('touchstart', onStart);
      document.removeEventListener('touchmove', onMove);
      document.removeEventListener('touchend', onEnd);
      document.removeEventListener('touchcancel', onCancel);
    };
  }, []);

  const open = phase === 'done' ? ({ '--pull': `${TRIGGER}px`, '--p': 1 } as CSSProperties) : undefined;
  return (
    <div ref={box} className={`ptr ${phase}`} style={open}>
      <div>
        <svg width="32" height="32" viewBox="0 0 32 32" fill="none" strokeWidth="3.5" strokeLinecap="round" aria-hidden="true">
          <circle className="track" cx="16" cy="16" r="12" />
          <circle className="fill" cx="16" cy="16" r="12" pathLength="100" />
          <path className="arrow" d="M16 10.5v10M12 17l4 4 4-4" strokeWidth="2.6" strokeLinejoin="round" />
          {phase === 'done' && <path className="tick" d="m11 16.5 3.5 3.5 6.5-7" pathLength="100" strokeWidth="2.6" strokeLinejoin="round" />}
        </svg>
        <span role="status">
          <span key={text}>{text}</span>
        </span>
      </div>
    </div>
  );
}
