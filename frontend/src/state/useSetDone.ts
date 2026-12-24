import { useCallback } from 'react';
import { useHousehold } from './household';
import { useUi } from './ui';

/** Checks an item off (or back on) and confirms with a short toast. */
export function useSetDone() {
  const { items, setDone } = useHousehold();
  const { toast } = useUi();
  return useCallback(
    (id: string, done: boolean) => {
      const it = items.find((i) => i.id === id);
      if (!it) return;
      setDone(id, done);
      const word = it.type === 'bill' ? (done ? 'paid' : 'not paid') : done ? 'done' : 'not done';
      const where = it.who && it.type !== 'bill' ? ` for ${it.who}` : '';
      const body = done ? (it.type === 'bill' ? 'Marked paid on the calendar and Home.' : `Ticked off${where}. Nice work.`) : 'Back on the to-do list.';
      toast({ type: it.type, title: `${it.title}: ${word}`, body, undo: () => setDone(id, !done), ticks: done ? 1 : undefined });
    },
    [items, setDone, toast],
  );
}
