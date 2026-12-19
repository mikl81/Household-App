import { useEffect, useRef } from 'react';
import { useNotifications } from '../features/notifications/useNotifications';
import { addDays, MONTHS, parseDay, relDay, shortDay, weekStartOf } from '../lib/dates';
import { PHONE, useMedia } from '../lib/useMedia';
import { useUi } from '../state/ui';
import { ROUTES, type Route } from '../state/useRoute';
import { AppMark } from './AppMark';

const LABELS: Record<Route, string> = { home: 'Home', calendar: 'Calendar', events: 'Events', chores: 'Chores', budget: 'Budget' };
/** Calendar and Budget show a whole month, so their arrows step by month; the other tabs step by day. On phones the calendar shows a week. */
const BY_MONTH: Route[] = ['calendar', 'budget'];

/**
 * One date selector for every tab but Home, which is always about today. It sits in the header so the chosen day (or month)
 * carries over when you switch tabs. Tapping the date opens the device's date picker.
 */
function DateSelector({ route }: { route: Route }) {
  const { day, today, isToday, setDay, goToday, shiftDay, shiftMonth } = useUi();
  const byWeek = useMedia(PHONE) && route === 'calendar';
  const byMonth = !byWeek && BY_MONTH.includes(route);
  const d = parseDay(day);
  const start = weekStartOf(day);
  // Another week opens at its Sunday; coming back to this one opens at today.
  const shiftWeek = (n: number) => {
    const to = addDays(start, 7 * n);
    setDay(to === weekStartOf(today) ? null : to);
  };
  const step = (n: number) => (byWeek ? shiftWeek(n) : byMonth ? shiftMonth(n) : shiftDay(n));
  const unit = byWeek ? 'week' : byMonth ? 'month' : 'day';
  const rel = relDay(day, today);
  const label = byWeek
    ? weekLabel(start)
    : byMonth
    ? `${MONTHS[d.getMonth()]} ${d.getFullYear()}`
    : d.toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' });
  const kicker = byWeek ? (start === weekStartOf(today) ? 'This week' : null) : byMonth ? null : /^(Today|Tomorrow|Yesterday)$/.test(rel) ? rel : null;

  return (
    <div className="datesel" role="group" aria-label="Date">
      <button className="step" aria-label={`Previous ${unit}`} onClick={() => step(-1)}>
        <Chevron dir="left" />
      </button>
      <label className="dlabel">
        <span>
          {kicker && <small>{kicker}</small>}
          {byMonth ? (
            <>
              <span className="lg">{label}</span>
              <span className="sm">{MONTHS[d.getMonth()].slice(0, 3)} {d.getFullYear()}</span>
            </>
          ) : (
            label
          )}
        </span>
        <input
          type="date"
          value={day}
          aria-label={`Pick a date, showing ${label}`}
          onChange={(e) => e.target.value && setDay(e.target.value === today ? null : e.target.value)}
        />
      </label>
      <button className="step" aria-label={`Next ${unit}`} onClick={() => step(1)}>
        <Chevron dir="right" />
      </button>
      {!isToday && (
        <button className="tday" onClick={goToday}>
          Today
        </button>
      )}
    </div>
  );
}

function TodayLabel() {
  const { today } = useUi();
  return (
    <div className="datesel">
      <p className="dlabel fixed">
        <span>
          <small>Today</small>
          {shortDay(today)}
        </span>
      </p>
    </div>
  );
}

/** "Dec 13 – 19", or "Dec 27 – Jan 2" across two months. */
function weekLabel(start: string) {
  const a = parseDay(start);
  const b = parseDay(addDays(start, 6));
  const short = (d: Date) => MONTHS[d.getMonth()].slice(0, 3);
  return `${short(a)} ${a.getDate()} – ${a.getMonth() === b.getMonth() ? '' : `${short(b)} `}${b.getDate()}`;
}

function Chevron({ dir }: { dir: 'left' | 'right' }) {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={dir === 'left' ? 'm15 5-7 7 7 7' : 'm9 5 7 7-7 7'} />
    </svg>
  );
}

export function Header({ route }: { route: Route }) {
  const { setDialog, setPanelOpen } = useUi();
  const count = useNotifications().reduce((n, g) => n + g.items.length, 0);
  const ref = useRef<HTMLElement>(null);

  // styles.css keeps focus and anchors clear of the pinned header with this height.
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const set = () => document.documentElement.style.setProperty('--hdr', `${el.offsetHeight}px`);
    set();
    const ro = new ResizeObserver(set);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  return (
    <header ref={ref}>
      <div className="wrap">
        <h1>
          <a href="#home" className="brand">
            <AppMark />
            Household
          </a>
        </h1>
        {route === 'home' ? <TodayLabel /> : <DateSelector route={route} />}
        <nav aria-label="Sections">
          {ROUTES.map((r) => (
            <a key={r} href={`#${r}`} aria-current={r === route ? 'page' : undefined}>
              {LABELS[r]}
            </a>
          ))}
        </nav>
        <div className="hbtns">
          <button className="icon" aria-label="Settings" onClick={() => setDialog({ kind: 'settings' })}>
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <circle cx="12" cy="12" r="3" />
              <path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z" />
            </svg>
          </button>
          <button className="icon bell" aria-label={`Notifications, ${count} upcoming`} onClick={() => setPanelOpen(true)}>
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
              <path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9" />
              <path d="M10.3 21a1.9 1.9 0 0 0 3.4 0" />
            </svg>
            <b>{count}</b>
          </button>
        </div>
      </div>
    </header>
  );
}
