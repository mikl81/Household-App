import { useMemo } from 'react';
import { isLate } from '../components/Status';
import { billsToCome, budgetsIn, OVERDUE_BILL_DAYS, OVERDUE_CHORE_DAYS, spentByCategory } from '../data/selectors';
import { addDays, hm, to24, weekStartOf } from '../lib/dates';
import { useHousehold } from './household';
import { useUi } from './ui';
import type { Route } from './useRoute';

/** How long before it starts an event counts as needing attention. */
const EVENT_SOON_MIN = 120;

export interface Attention {
  count: number;
  /** What the count is made of, for screen readers and the tab's tooltip: "1 missed, 1 late today". */
  why: string;
}

const minutes = (t: string) => Number(t.slice(0, 2)) * 60 + Number(t.slice(3));

/**
 * What needs attention on each tab, as of now. Each thing counts on one tab only, the one where it
 * can be dealt with. Home has no count because it already sums up the others.
 */
export function useAttention(): Partial<Record<Route, Attention>> {
  const { items, transactions, budgets: plan, categories } = useHousehold();
  const { now, today } = useUi();
  return useMemo(() => {
    const nowHm = hm(now);
    const tally = (parts: [number, string][]): Attention => ({
      count: parts.reduce((n, [c]) => n + c, 0),
      why: parts.filter(([c]) => c).map(([c, word]) => (word.startsWith('The ') ? word : `${c} ${word}`)).join(', '),
    });
    const open = items.filter((i) => !i.done);

    const chores = open.filter((i) => i.type === 'chore');
    // Tasks and errands have no tab of their own. From Sunday on, so they are always on the calendar that opens.
    const todo = open.filter((i) => i.type === 'task' || i.type === 'errand');
    const bills = open.filter((i) => i.type === 'bill');
    const soon = items.filter((i) => {
      if (i.type !== 'event' || i.date !== today || !to24(i.time)) return false;
      const away = minutes(to24(i.time)) - minutes(nowHm);
      return away >= 0 && away <= EVENT_SOON_MIN;
    });

    const mk = today.slice(0, 7);
    const budgets = budgetsIn(plan, mk);
    const spentBy = spentByCategory(transactions, categories, mk);
    const budget = categories.reduce((a, c) => a + (budgets[c] ?? 0), 0);
    const left = budget - categories.reduce((a, c) => a + spentBy[c], 0);
    const owed = billsToCome(items, transactions, mk).reduce((a, b) => a + (b.amount ?? 0), 0);

    const since = (from: string) => (i: { date: string }) => i.date < today && i.date >= from;
    const lateNow = (i: (typeof items)[number]) => isLate(i, today, nowHm);
    return {
      calendar: tally([
        [todo.filter(since(weekStartOf(today))).length, 'not done this week'],
        [todo.filter(lateNow).length, 'late today'],
      ]),
      events: tally([[soon.length, 'starting soon']]),
      chores: tally([
        [chores.filter(since(addDays(today, -OVERDUE_CHORE_DAYS))).length, 'missed'],
        [chores.filter(lateNow).length, 'late today'],
      ]),
      budget: tally([
        [bills.filter(since(addDays(today, -OVERDUE_BILL_DAYS))).length, 'past due'],
        [bills.filter((b) => b.date === today).length, 'due today'],
        [budget > 0 && left < 0 ? 1 : 0, 'The month is over budget'],
        [budget > 0 && left >= 0 && left < owed ? 1 : 0, "The month's budget won't cover its bills"],
      ]),
    };
  }, [items, transactions, plan, categories, now, today]);
}
