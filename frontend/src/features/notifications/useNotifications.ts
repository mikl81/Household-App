import { useMemo } from 'react';
import { byDateTime } from '../../data/selectors';
import type { Item } from '../../data/types';
import { addDays, relDay, TODAY } from '../../lib/dates';
import { useHousehold } from '../../state/household';

export type NotificationGroup = { type: 'bill' | 'event' | 'chore'; heading: string; items: (Item & { rel: string })[] };

const GROUPS = [
  { type: 'bill', heading: 'Upcoming bills' },
  { type: 'event', heading: 'Event reminders' },
  { type: 'chore', heading: 'Chores' },
] as const;

/** Bills, events and chores in the next 7 days that aren't done yet. The worker's BillDue job feeds this in production. */
export function useNotifications(): NotificationGroup[] {
  const { items } = useHousehold();
  return useMemo(() => {
    const end = addDays(TODAY, 7);
    const soon = items.filter((i) => i.date >= TODAY && i.date <= end && !i.done).sort(byDateTime);
    return GROUPS.map((g) => ({
      ...g,
      items: soon.filter((i) => i.type === g.type).slice(0, 5).map((i) => ({ ...i, rel: relDay(i.date) })),
    }));
  }, [items]);
}
