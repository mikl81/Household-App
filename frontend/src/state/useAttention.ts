import { useMemo } from 'react';
import { isLate } from '../components/Status';
import { billsToCome, budgetsIn, byDateTime, OVERDUE_BILL_DAYS, OVERDUE_CHORE_DAYS, spentByCategory } from '../data/selectors';
import type { Item } from '../data/types';
import { addDays, hm, to24, weekStartOf } from '../lib/dates';
import { useHousehold } from './household';
import { useUi } from './ui';
import type { Route } from './useRoute';

/** How long before it starts an event counts as needing attention. */
const EVENT_SOON_MIN = 120;
/** The tab's label names the things it counts when there are no more than this many. */
const MAX_NAMED = 3;

/** Why an item is counted, in the words shown beside it. */
export type Reason = 'Overdue' | 'Running late' | 'Missed' | 'Past due' | 'Due today' | 'Starting soon';
export interface Flag {
  item: Item;
  reason: Reason;
}

export interface Attention {
  count: number;
  /** What the count is made of, for screen readers and the tab's tooltip: "1 overdue task: Renew car registration". */
  why: string;
  /** The items counted, oldest first. Pages mark these and no others, so they always agree with the tab's number. */
  flags: Flag[];
}

const minutes = (t: string) => Number(t.slice(0, 2)) * 60 + Number(t.slice(3));

/** "1 overdue task", "2 errands running late". */
function phrase(n: number, type: Item['type'], reason: Reason) {
  const noun = `${type}${n === 1 ? '' : 's'}`;
  const r = reason.toLowerCase();
  return reason === 'Overdue' || reason === 'Missed' || reason === 'Past due' ? `${n} ${r} ${noun}` : `${n} ${noun} ${r}`;
}

/** Counts flagged items, bank transactions to file, and anything else that isn't an item (`notes`), such as a month over budget. */
function tally(parts: [Item[], Reason][], notes: string[] = [], toFile = 0): Attention {
  const flags = parts.flatMap(([items, reason]) => items.map((item) => ({ item, reason }))).sort((a, b) => byDateTime(a.item, b.item));
  const groups = new Map<string, Flag[]>();
  for (const f of flags) {
    const k = `${f.item.type} ${f.reason}`;
    groups.set(k, [...(groups.get(k) ?? []), f]);
  }
  const named = flags.length <= MAX_NAMED;
  const why = [...groups.values()].map((g) => phrase(g.length, g[0].item.type, g[0].reason) + (named ? `: ${g.map((f) => f.item.title).join(', ')}` : ''));
  if (toFile) why.push(`${toFile} bank transaction${toFile === 1 ? '' : 's'} to file`);
  return { count: flags.length + notes.length + toFile, why: [...why, ...notes].join('; '), flags };
}

/** Why this item is counted on a tab, or undefined when it isn't. */
export const reasonFor = (a: Attention, id: string) => a.flags.find((f) => f.item.id === id)?.reason;

/**
 * What needs attention on each tab, as of now. Each thing counts on one tab only, the one where it
 * can be dealt with. Home has no count because it already sums up the others.
 */
export function useAttention(): Record<Exclude<Route, 'home'>, Attention> {
  const { items, transactions, budgets: plan, categories, bank } = useHousehold();
  const { now, today } = useUi();
  return useMemo(() => {
    const nowHm = hm(now);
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

    const since = (from: string) => (i: Item) => i.date < today && i.date >= from;
    const lateNow = (i: Item) => isLate(i, today, nowHm);
    return {
      calendar: tally([
        [todo.filter(since(weekStartOf(today))), 'Overdue'],
        [todo.filter(lateNow), 'Running late'],
      ]),
      events: tally([[soon, 'Starting soon']]),
      chores: tally([
        [chores.filter(since(addDays(today, -OVERDUE_CHORE_DAYS))), 'Missed'],
        [chores.filter(lateNow), 'Running late'],
      ]),
      budget: tally(
        [
          [bills.filter(since(addDays(today, -OVERDUE_BILL_DAYS))), 'Past due'],
          [bills.filter((b) => b.date === today), 'Due today'],
        ],
        budget > 0 && left < 0 ? ['the month is over budget'] : budget > 0 && left < owed ? ["the month's budget won't cover its bills"] : [],
        bank?.waiting.length,
      ),
    };
  }, [items, transactions, plan, categories, bank, now, today]);
}
