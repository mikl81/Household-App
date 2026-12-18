import { to24, type DayKey } from '../lib/dates';
import { TYPE_ORDER } from './constants';
import type { Item, Transaction } from './types';

const timeKey = (i: Item) => to24(i.time) || '99';

/** Date, then time of day (all-day items last). */
export const byDateTime = (a: Item, b: Item) => a.date.localeCompare(b.date) || timeKey(a).localeCompare(timeKey(b));

export const itemsOn = (items: Item[], k: DayKey) =>
  items.filter((i) => i.date === k).sort((a, b) => TYPE_ORDER.indexOf(a.type) - TYPE_ORDER.indexOf(b.type) || byDateTime(a, b));

export const txOn = (tx: Transaction[], k: DayKey) => tx.filter((t) => t.date === k);

export function sums(list: Transaction[]) {
  let income = 0;
  let spent = 0;
  for (const t of list) t.amount > 0 ? (income += t.amount) : (spent -= t.amount);
  return { income, spent };
}

/**
 * The household's members in their own order, then anyone else a chore names (a removed
 * member or a one-off helper), so nobody's chores drop out of a per-person view.
 */
export function householdPeople(members: string[], chores: Item[]) {
  const known = new Set(members.map((m) => m.trim().toLowerCase()));
  const extra = [...new Set(chores.map((i) => i.who.trim()).filter((w) => w && !known.has(w.toLowerCase())))].sort((a, b) => a.localeCompare(b));
  return [...members, ...extra];
}
/** Whether a chore belongs to this person (names match without regard to case or spacing). */
export const isFor = (i: Item, person: string) => i.who.trim().toLowerCase() === person.trim().toLowerCase();

/** Up to two initials for a chip, or "All" for everyone: "Michael, Jordan" -> "MJ". */
export function initials(who: string) {
  const w = who.trim();
  if (!w) return '';
  if (/^(everyone|all)$/i.test(w)) return 'All';
  return w
    .split(/\s*(?:,|&|\band\b)\s*/i)
    .filter(Boolean)
    .slice(0, 2)
    .map((n) => n[0].toUpperCase())
    .join('');
}
