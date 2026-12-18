/** Dates are handled as local "YYYY-MM-DD" keys so day boundaries never shift with UTC. */
export type DayKey = string;

export const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
export const WEEKDAYS_SHORT = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];

const pad = (n: number) => String(n).padStart(2, '0');

export function dayKey(y: number, m: number, d: number): DayKey {
  const t = new Date(y, m, d);
  return `${t.getFullYear()}-${pad(t.getMonth() + 1)}-${pad(t.getDate())}`;
}

export function parseDay(k: DayKey): Date {
  const [y, m, d] = k.split('-').map(Number);
  return new Date(y, m - 1, d);
}

export const addDays = (k: DayKey, n: number): DayKey => {
  const d = parseDay(k);
  return dayKey(d.getFullYear(), d.getMonth(), d.getDate() + n);
};

export const range = (start: DayKey, n: number): DayKey[] => Array.from({ length: n }, (_, i) => addDays(start, i));

/** The day key for a moment in time. */
export const toDayKey = (d: Date): DayKey => dayKey(d.getFullYear(), d.getMonth(), d.getDate());

/** Today as of page load. Screens left open for long (the home page) use useNow() and toDayKey instead. */
export const TODAY: DayKey = toDayKey(new Date());

/** "17:30" for a moment in time, to compare with to24(item.time). */
export const hm = (d: Date) => `${pad(d.getHours())}:${pad(d.getMinutes())}`;

export const monthKey = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}`;
export const firstOfMonth = (d: Date) => new Date(d.getFullYear(), d.getMonth(), 1);

export const fmtDay = (k: DayKey) => parseDay(k).toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric' });
export const shortDay = (k: DayKey) => parseDay(k).toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' });

export function relDay(k: DayKey, today: DayKey = TODAY): string {
  const d = Math.round((parseDay(k).getTime() - parseDay(today).getTime()) / 864e5);
  if (d === 0) return 'Today';
  if (d === 1) return 'Tomorrow';
  if (d === -1) return 'Yesterday';
  if (d < 0) return `${-d} days ago`;
  if (d < 7) return parseDay(k).toLocaleDateString('en-US', { weekday: 'long' });
  return `In ${d} days`;
}

/** Sub-heading under relDay: repeats the weekday only when relDay hid it. */
export const subDay = (k: DayKey) =>
  parseDay(k).toLocaleDateString('en-US', /^(Today|Tomorrow)$/.test(relDay(k)) ? { weekday: 'long', month: 'long', day: 'numeric' } : { month: 'long', day: 'numeric' });

/** "5:30 PM" -> "17:30" */
export function to24(t: string): string {
  const m = /(\d+):(\d+)\s*(AM|PM)/i.exec(t || '');
  if (!m) return '';
  let h = Number(m[1]) % 12;
  if (/pm/i.test(m[3])) h += 12;
  return `${pad(h)}:${m[2]}`;
}

/** "17:30" -> "5:30 PM" */
export function from24(v: string): string {
  if (!v) return '';
  const [h, mi] = v.split(':').map(Number);
  return `${h % 12 || 12}:${pad(mi)} ${h >= 12 ? 'PM' : 'AM'}`;
}
