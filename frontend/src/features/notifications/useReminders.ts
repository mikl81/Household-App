import { useCallback, useEffect, useRef } from 'react';
import { money2 } from '../../lib/money';
import { useUi } from '../../state/ui';
import { useNotifications } from './useNotifications';

/** Pop-up reminders. In production the worker pushes these; here they're timed on the page. */
export function useReminders({ autoChore = false } = {}) {
  const groups = useNotifications();
  const { toast } = useUi();
  const latest = useRef(groups);
  latest.current = groups;

  const choreReminder = useCallback(() => {
    const c = latest.current.find((g) => g.type === 'chore')?.items[0];
    if (c) toast({ type: 'chore', label: 'Chore reminder', itemId: c.id, title: c.title, body: `${c.who ? `${c.who}'s turn` : 'Anyone can do it'} · ${c.rel}${c.time ? ` at ${c.time}` : ''}` });
  }, [toast]);

  const showSamples = useCallback(() => {
    const first = (t: string) => latest.current.find((g) => g.type === t)?.items[0];
    const b = first('bill');
    const v = first('event');
    setTimeout(choreReminder, 300);
    if (b) setTimeout(() => toast({ type: 'bill', label: 'Bill coming up', itemId: b.id, title: `${b.title} · ${money2(b.amount ?? 0)}`, body: `Due ${b.rel.toLowerCase()}` }), 1400);
    if (v) setTimeout(() => toast({ type: 'event', label: 'Event reminder', itemId: v.id, title: v.title, body: `${v.rel}${v.time ? ` at ${v.time}` : ''}${v.where ? ` · ${v.where}` : ''}` }), 2500);
  }, [choreReminder, toast]);

  useEffect(() => {
    if (!autoChore) return;
    const t = setTimeout(choreReminder, 2500);
    return () => clearTimeout(t);
  }, [autoChore, choreReminder]);

  return { showSamples };
}
