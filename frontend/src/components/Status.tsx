import { isCheckable } from '../data/constants';
import type { Item } from '../data/types';
import { parseDay, relDay, to24, type DayKey } from '../lib/dates';

export type Tone = 'ok' | 'warn' | 'bad' | 'plain';
export type GlyphName = 'check' | 'alert' | 'clock' | 'cal';
export interface Status { tone: Tone; glyph: GlyphName; text: string }

const GLYPHS: Record<GlyphName, string[]> = {
  check: ['M12 3.5a8.5 8.5 0 1 1 0 17 8.5 8.5 0 0 1 0-17z', 'm8.3 12.2 2.6 2.6 4.9-5.4'],
  alert: ['M12 3.5 21 19.5H3z', 'M12 10v4', 'M12 16.8v.2'],
  clock: ['M12 3.5a8.5 8.5 0 1 1 0 17 8.5 8.5 0 0 1 0-17z', 'M12 7.5V12l3 2'],
  cal: ['M4 6.5h16v13.5H4z', 'M4 10.5h16', 'M8.5 3.5v4', 'M15.5 3.5v4'],
};

const plural = (n: number, w: string) => `${n} ${w}${n === 1 ? '' : 's'}`;
const daysBetween = (a: DayKey, b: DayKey) => Math.round((parseDay(b).getTime() - parseDay(a).getTime()) / 864e5);

/** The one answer about an item: done, late, due or coming up, always as a word and an icon. */
export function statusOf(i: Item, today: DayKey, nowHm: string): Status {
  const away = daysBetween(today, i.date);
  if (i.type === 'bill') {
    if (i.done) return { tone: 'ok', glyph: 'check', text: 'Paid' };
    if (away < 0) return { tone: 'bad', glyph: 'alert', text: `Past due by ${plural(-away, 'day')}` };
    if (away === 0) return { tone: 'warn', glyph: 'clock', text: 'Due today' };
    if (away === 1) return { tone: 'warn', glyph: 'clock', text: 'Due tomorrow' };
    return { tone: 'plain', glyph: 'cal', text: `Due in ${plural(away, 'day')}` };
  }
  if (i.type === 'income') {
    if (i.done) return { tone: 'ok', glyph: 'check', text: 'Received' };
    if (away < 0) return { tone: 'warn', glyph: 'clock', text: 'Not received yet' };
    return { tone: 'plain', glyph: 'cal', text: away === 0 ? 'Expected today' : away === 1 ? 'Expected tomorrow' : `Expected in ${plural(away, 'day')}` };
  }
  if (isCheckable(i)) {
    if (i.done) return { tone: 'ok', glyph: 'check', text: 'Done' };
    if (away < 0) return { tone: 'bad', glyph: 'alert', text: `Not done, ${plural(-away, 'day')} late` };
    if (away === 0) return { tone: 'warn', glyph: 'clock', text: isLate(i, today, nowHm) ? 'Late today' : 'To do today' };
    return { tone: 'plain', glyph: 'cal', text: away === 1 ? 'To do tomorrow' : `To do in ${plural(away, 'day')}` };
  }
  if (away < 0) return { tone: 'plain', glyph: 'check', text: 'Already happened' };
  if (away === 0) return { tone: 'plain', glyph: 'cal', text: i.time ? `Today at ${i.time}` : 'Today' };
  return { tone: 'plain', glyph: 'cal', text: relDay(i.date, today) };
}

/** Due today at a time that has passed, and not ticked. */
export const isLate = (i: Item, today: DayKey, nowHm: string) => isCheckable(i) && !i.done && i.date === today && !!to24(i.time) && to24(i.time) < nowHm;

export function Glyph({ g, size = 20 }: { g: GlyphName; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {GLYPHS[g].map((d) => (
        <path key={d} d={d} />
      ))}
    </svg>
  );
}

/** The status as a pill. `small` fits a list row. */
export function StatusPill({ status, small }: { status: Status; small?: boolean }) {
  return (
    <span className={`spill ${status.tone}${small ? ' small' : ''}`}>
      <Glyph g={status.glyph} size={small ? 16 : 20} />
      {status.text}
    </span>
  );
}
