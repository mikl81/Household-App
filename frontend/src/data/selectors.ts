import { to24, type DayKey } from '../lib/dates';
import { TYPE_ORDER } from './constants';
import { INCOME, type BudgetPlan, type Budgets, type Item, type Transaction } from './types';

const timeKey = (i: Item) => to24(i.time) || '99';

/** Date, then time of day (all-day items last). */
export const byDateTime = (a: Item, b: Item) => a.date.localeCompare(b.date) || timeKey(a).localeCompare(timeKey(b));

export const itemsOn = (items: Item[], k: DayKey) =>
  items.filter((i) => i.date === k).sort((a, b) => TYPE_ORDER.indexOf(a.type) - TYPE_ORDER.indexOf(b.type) || byDateTime(a, b));

export const txOn = (tx: Transaction[], k: DayKey) => tx.filter((t) => t.date === k);

/** Income and net spending. A refund lowers spending rather than counting as income. */
export function sums(list: Transaction[]) {
  let income = 0;
  let spent = 0;
  for (const t of list) t.category === INCOME ? (income += t.amount) : (spent -= t.amount);
  return { income, spent };
}

/** Net spending per category for one month ("2026-12"). */
export function spentByCategory(tx: Transaction[], categories: string[], mk: string): Record<string, number> {
  const out: Record<string, number> = Object.fromEntries(categories.map((c) => [c, 0]));
  for (const t of tx) if (t.date.startsWith(mk) && t.category in out) out[t.category] -= t.amount;
  return out;
}

/** The budget in force in one month: each category's latest amount that started by then. */
export function budgetsIn(plan: BudgetPlan, mk: string): Budgets {
  return Object.fromEntries(
    Object.entries(plan).map(([c, from]) => {
      const start = Object.keys(from).filter((k) => k <= mk).sort().pop();
      return [c, start === undefined ? 0 : from[start]];
    }),
  );
}

/** Missed chores older than this stop counting against the household. */
export const OVERDUE_CHORE_DAYS = 14;
/** Unpaid bills older than this stop being listed as past due. */
export const OVERDUE_BILL_DAYS = 30;

/**
 * Unpaid bills in a month that its transactions don't already include. A payment counts as the
 * bill's when the category and amount match, so a bill paid but not ticked isn't subtracted twice.
 */
export function billsToCome(items: Item[], tx: Transaction[], mk: string): Item[] {
  const payments = tx.filter((t) => t.date.startsWith(mk));
  return items
    .filter((i) => i.type === 'bill' && !i.done && i.date.startsWith(mk))
    .sort(byDateTime)
    .filter((b) => {
      const n = b.amount == null ? -1 : payments.findIndex((t) => t.category === b.category && t.amount === -b.amount!);
      if (n >= 0) payments.splice(n, 1);
      return n < 0;
    });
}

export const EVERYONE = /^(everyone|all)$/i;
/** The names in an item's Who: "Michael, Jordan" -> ["Michael", "Jordan"]. */
export const splitWho = (who: string) => who.split(/\s*(?:,|&|\band\b)\s*/i).map((w) => w.trim()).filter(Boolean);

/**
 * The household's members in their own order, then anyone else a chore names (a removed
 * member or a one-off helper), so nobody's chores drop out of a per-person view.
 */
export function householdPeople(members: string[], chores: Item[]) {
  const known = new Set(members.map((m) => m.trim().toLowerCase()));
  const extra = [...new Set(chores.flatMap((i) => splitWho(i.who)).filter((w) => !EVERYONE.test(w) && !known.has(w.toLowerCase())))].sort((a, b) => a.localeCompare(b));
  return [...members, ...extra];
}
/** Whether a chore is this person's: named on it, alone or with others, or it is everyone's. */
export const isFor = (i: Item, person: string) =>
  splitWho(i.who).some((w) => EVERYONE.test(w) || w.toLowerCase() === person.trim().toLowerCase());

/** Up to two initials for a chip, or "All" for everyone: "Michael, Jordan" -> "MJ". */
export function initials(who: string) {
  const w = who.trim();
  if (!w) return '';
  if (EVERYONE.test(w)) return 'All';
  return splitWho(w)
    .slice(0, 2)
    .map((n) => n[0].toUpperCase())
    .join('');
}
