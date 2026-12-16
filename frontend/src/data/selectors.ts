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
