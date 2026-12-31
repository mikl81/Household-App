import { addDays, to24, type DayKey } from '../lib/dates';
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

/** How far from its day pay can arrive, and by how much it can differ before nobody is asked. As in the backend. */
const PAY_DAYS = 5;
const PAY_CLOSE = 0.05;
/** Income that hasn't been received stops being listed after this. */
export const LATE_INCOME_DAYS = 30;

const daysApart = (a: DayKey, b: DayKey) => Math.round(Math.abs(Date.parse(a) - Date.parse(b)) / 864e5);
/** The day pay ticked today is taken to have arrived. A few days late usually means it was ticked late; longer, that it came late. */
export const arrivalDay = (pay: Item, today: DayKey) => (pay.date <= today && daysApart(pay.date, today) <= PAY_DAYS ? pay.date : today);
/** The income in the Budget that no paycheck has. */
const freeIncome = (items: Item[], tx: Transaction[]) => {
  const taken = new Set(items.map((i) => i.transaction));
  return tx.filter((t) => t.category === INCOME && !taken.has(t.id));
};

/**
 * The income in the Budget that this paycheck is (same amount, around that day), or else one that
 * could be it because the amount is close, or because it came well before or after its day. One already
 * taken by another paycheck doesn't count.
 */
export function payFound(pay: Item, amount: number | undefined, items: Item[], tx: Transaction[], today: DayKey, arrived = arrivalDay(pay, today)): { same?: Transaction; close?: Transaction } {
  if (amount == null || amount <= 0) return {};
  const from = addDays(pay.date < arrived ? pay.date : arrived, -PAY_DAYS);
  const to = addDays(pay.date > arrived ? pay.date : arrived, PAY_DAYS);
  const away = (t: Transaction) => daysApart(t.date, pay.date);
  const found = freeIncome(items, tx).filter((t) => t.date >= from && t.date <= to).sort((a, b) => away(a) - away(b));
  const equal = found.filter((t) => t.amount === amount);
  if (equal.length && away(equal[0]) <= PAY_DAYS) return { same: equal[0] };
  return { close: [...equal, ...found].find((t) => Math.abs(t.amount - amount) <= amount * PAY_CLOSE) };
}

/** The paychecks not ticked yet whose money is in the Budget. Each transaction stands for one of them, the closest. */
export function paidAlready(items: Item[], tx: Transaction[]): Set<string> {
  const free = freeIncome(items, tx);
  const pairs = items
    .filter((i) => i.type === 'income' && !i.done && i.amount != null)
    .flatMap((i) => free.filter((t) => t.amount === i.amount && daysApart(t.date, i.date) <= PAY_DAYS).map((t) => ({ i, t, away: daysApart(t.date, i.date) })))
    .sort((a, b) => a.away - b.away);
  const used = new Set<string>();
  const paid = new Set<string>();
  for (const { i, t } of pairs) {
    if (paid.has(i.id) || used.has(t.id)) continue;
    paid.add(i.id);
    used.add(t.id);
  }
  return paid;
}

/** Income in a month that hasn't been received, leaving out what the Budget already has. */
export function incomeToCome(items: Item[], tx: Transaction[], mk: string) {
  const paid = paidAlready(items, tx);
  return items.filter((i) => i.type === 'income' && !i.done && i.date.startsWith(mk) && !paid.has(i.id));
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
