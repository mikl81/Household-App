import { useCallback } from 'react';
import { useHousehold } from './household';
import { useUi } from './ui';

/** Checks an item off (or back on) and confirms with a short toast. */
export function useSetDone() {
  const { items, setDone } = useHousehold();
  const { toast } = useUi();
  return useCallback(
    (id: number, done: boolean) => {
      const it = items.find((i) => i.id === id);
      if (!it) return;
      setDone(id, done);
      const word = it.type === 'bill' ? (done ? 'paid' : 'not paid') : done ? 'done' : 'not done';
      toast({ type: it.type, title: `${it.title}: ${word}`, body: 'The calendar is updated.' });
    },
    [items, setDone, toast],
  );
}
