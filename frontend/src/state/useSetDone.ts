import { useCallback } from 'react';
import { doneWord } from '../data/constants';
import { payFound } from '../data/selectors';
import type { Item } from '../data/types';
import { money2 } from '../lib/money';
import { useHousehold, type Received } from './household';
import { useUi } from './ui';

/** Checks an item off (or back on) and confirms with a short toast. */
export function useSetDone() {
  const { items, transactions, setDone, receive } = useHousehold();
  const { today, toast, setDialog } = useUi();

  /** Income goes in and out of the Budget, so it is confirmed once that has happened. */
  const setReceived = useCallback(
    async (it: Item, done: boolean, how?: Received) => {
      const title = `${it.title}: ${done ? '' : 'not '}received`;
      if (!done) {
        const tx = transactions.find((t) => t.id === it.transaction);
        const goes = it.madeTransaction && !tx?.bank;
        const back = tx && { amount: tx.amount, date: tx.date > today ? undefined : tx.date, transaction: goes ? undefined : tx.id, separate: true };
        const stays = tx?.bank ? 'the bank reported it' : 'it was there before';
        const body = goes ? 'Taken back out of the Budget.' : tx ? `Its income stays in the Budget, as ${stays}.` : 'It is expected again.';
        if (await setDone(it.id, false)) toast({ type: 'income', title, body, undo: back ? () => receive(it.id, back) : undefined });
        return;
      }
      const amount = how?.amount ?? it.amount;
      const { same, close } = payFound(it, amount, items, transactions, today, how?.date);
      const there = how?.transaction ? transactions.find((t) => t.id === how.transaction) : same;
      // Without an amount, or with one that may be there already, the pop-up asks first.
      if (!there && (amount == null || (close && !how?.separate))) return setDialog({ kind: 'item', id: it.id });
      const body = there ? `${money2(there.amount)} was already in the Budget, so nothing was added.` : `${money2(amount!)} added to the Budget as income.`;
      if (await receive(it.id, how)) toast({ type: 'income', title, body, undo: () => setDone(it.id, false) });
    },
    [items, transactions, today, setDone, receive, toast, setDialog],
  );

  return useCallback(
    (id: string, done: boolean, how?: Received) => {
      const it = items.find((i) => i.id === id);
      if (!it) return;
      if (it.type === 'income') return void setReceived(it, done, how);
      setDone(id, done);
      const word = `${done ? '' : 'not '}${doneWord(it.type)}`;
      const where = it.who && it.type !== 'bill' ? ` for ${it.who}` : '';
      const body = done ? (it.type === 'bill' ? 'Marked paid on the calendar and Home.' : `Ticked off${where}. Nice work.`) : 'Back on the to-do list.';
      toast({ type: it.type, title: `${it.title}: ${word}`, body, undo: () => setDone(id, !done), ticks: done ? 1 : undefined });
    },
    [items, setDone, setReceived, toast],
  );
}
