import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import {
  fromItem, fromPlan, fromTransaction, toItem, toPlan, toTransaction,
  type RemoteAmount, type RemoteBankRow, type RemoteCategory, type RemoteItem, type RemoteMember, type RemoteReview, type RemoteTransaction,
} from '../data/remote';
import { budgetsIn } from '../data/selectors';
import { INCOME, type BudgetPlan, type Category, type Item, type Transaction } from '../data/types';
import { api, ApiError } from '../lib/api';
import { addDays, dayKey, parseDay, type DayKey } from '../lib/dates';
import { useSession } from './session';
import { useUi } from './ui';

/**
 * Household data store, backed by the API (/api/h/{household}/calendar, /budget, /members).
 *
 * `confirmed` is what the server last said. Edits show at once: each waits in `pending` and is
 * replayed on top until the server accepts it, or dropped with a message if it doesn't. New rows
 * appear once the server has made them. Every call goes through one queue, so a refresh can never
 * land halfway through a change and undo it.
 */
interface Data {
  items: RemoteItem[];
  transactions: RemoteTransaction[];
  /** In the order the household lists them. */
  categories: RemoteCategory[];
  amounts: RemoteAmount[];
  /** The people in the household, in the order they were added. */
  members: RemoteMember[];
  /** What banks reported that the Budget doesn't count. */
  bank: RemoteReview | null;
  /** Items and transactions are fetched a calendar year at a time; these years are here. */
  years: number[];
}
type Change = (d: Data) => Data;

const EMPTY: Data = { items: [], transactions: [], categories: [], amounts: [], members: [], bank: null, years: [] };

/** Case-insensitive match, so "ava" and "Ava " are the same person or category. */
const same = (a: string, b: string) => a.trim().toLowerCase() === b.trim().toLowerCase();
export const hasName = (list: string[], name: string) => list.some((x) => same(x, name));

const edit = <T extends { id: string }>(rows: T[], id: string, changes: Partial<T>) => rows.map((r) => (r.id === id ? { ...r, ...changes } : r));
const without = <T extends { id: string }>(rows: T[], id: string) => rows.filter((r) => r.id !== id);
/** Whether a row is this item, or with `later` also one of the dates after it in the same repeat. */
const covers = (rows: RemoteItem[], id: string, later: boolean) => {
  const from = rows.find((r) => r.id === id);
  return (r: RemoteItem) => r.id === id || (later && !!from?.series_id && r.series_id === from.series_id && r.date >= from.date);
};

/** The rows the server sent back, without the transactions it removed because their income wasn't received after all. */
const withItems = (d: Data, rows: RemoteItem[]): Data => {
  const saved = new Map(rows.map((r) => [r.id, r]));
  const removed = new Set(d.items.filter((r) => r.made_transaction && saved.get(r.id)?.transaction_id === null).map((r) => r.transaction_id));
  return { ...d, items: d.items.map((r) => saved.get(r.id) ?? r), transactions: d.transactions.filter((t) => t.source === 'bank' || !removed.has(t.id)) };
};
/** The income that pointed at a transaction which is gone, or isn't income any more. */
const letGo = (d: Data, id: string): Data => ({
  ...d,
  items: d.items.map((r) => (r.transaction_id === id ? { ...r, transaction_id: null, made_transaction: false } : r)),
});

/** What to do with a bank transaction. "restore" puts it back among the waiting ones. */
export type BankAction = { action: 'aside' | 'restore' } | { action: 'add'; category: Category } | { action: 'link'; transaction: string };

/** What arrived, when it isn't simply the amount expected. */
export interface Received {
  amount?: number;
  /** The day it arrived, when someone picked it. */
  date?: DayKey;
  /** The income in the Budget that is this pay. */
  transaction?: string;
  /** It isn't the one with nearly the same amount, so add it. */
  separate?: boolean;
}

/** How often an open screen re-fetches, and how old data may get before screens warn that it is stale. */
export const REFRESH_MS = 5 * 60_000;
export const STALE_MS = 15 * 60_000;

/** The years a screen about this day reads: its own month and the ones either side. */
const yearsAround = (day: DayKey) => {
  const d = parseDay(day);
  return [...new Set([-1, 1].map((n) => new Date(d.getFullYear(), d.getMonth() + n, 1).getFullYear()))];
};

function useHouseholdStore() {
  const { household, renew, expire } = useSession();
  const { day, today, toast } = useUi();
  const base = `h/${household?.id}`;

  const [confirmed, setConfirmed] = useState<Data | null>(null);
  const [pending, setPending] = useState<{ key: number; apply: Change }[]>([]);
  const data = useMemo(() => pending.reduce((d, p) => p.apply(d), confirmed ?? EMPTY), [confirmed, pending]);
  // Actions read the newest data without being rebuilt each time it changes.
  const latest = useRef(data);
  latest.current = data;

  const [syncedAt, setSyncedAt] = useState(() => new Date());
  const [online, setOnline] = useState(() => navigator.onLine);
  const [failed, setFailed] = useState(false);

  const queue = useRef<Promise<unknown>>(Promise.resolve());
  const enqueue = useCallback(<T,>(work: () => Promise<T>): Promise<T> => {
    const result = queue.current.then(work);
    queue.current = result.catch(() => {});
    return result;
  }, []);

  // Years to keep loaded: around today, around the chosen day, and any already visited.
  const wanted = useRef<number[]>([]);
  const refreshing = useRef<Promise<void> | null>(null);
  const refresh = useCallback(() => {
    refreshing.current ??= enqueue(async () => {
      refreshing.current = null;
      const years = [...wanted.current];
      const byYear = <T,>(path: string) =>
        Promise.all(years.map((y) => api<T[]>('GET', `${base}/${path}?start=${dayKey(y, 0, 1)}&end=${dayKey(y, 11, 31)}`))).then((r) => r.flat());
      try {
        const [items, transactions, categories, amounts, members, bank] = await Promise.all([
          byYear<RemoteItem>('calendar/items'),
          byYear<RemoteTransaction>('budget/transactions'),
          api<RemoteCategory[]>('GET', `${base}/budget/categories`),
          api<RemoteAmount[]>('GET', `${base}/budget/amounts`),
          api<RemoteMember[]>('GET', `${base}/members`),
          api<RemoteReview>('GET', `${base}/bank/review`),
          renew(),
        ]);
        setConfirmed({ items, transactions, categories, amounts, members, bank, years });
        setSyncedAt(new Date());
        setFailed(false);
      } catch (e) {
        if (e instanceof ApiError && e.status === 401) expire();
        else setFailed(true);
      }
    });
    return refreshing.current;
  }, [base, enqueue, renew, expire]);

  const need = [...new Set([...yearsAround(today), ...yearsAround(day)])].join();
  useEffect(() => {
    const missing = need.split(',').map(Number).filter((y) => !wanted.current.includes(y));
    if (!missing.length) return;
    wanted.current = [...wanted.current, ...missing];
    void refresh();
  }, [need, refresh]);

  useEffect(() => {
    const up = () => {
      setOnline(true);
      void refresh();
    };
    const down = () => setOnline(false);
    const onShow = () => document.visibilityState === 'visible' && void refresh();
    const id = window.setInterval(() => void refresh(), REFRESH_MS);
    window.addEventListener('online', up);
    window.addEventListener('offline', down);
    document.addEventListener('visibilitychange', onShow);
    return () => {
      window.clearInterval(id);
      window.removeEventListener('online', up);
      window.removeEventListener('offline', down);
      document.removeEventListener('visibilitychange', onShow);
    };
  }, [refresh]);

  const nextKey = useRef(1);
  /**
   * Sends one change. `apply` shows it straight away; leave it out for something the server has to
   * make first, and return a Change from `send` to put the result in. Resolves to whether it was saved.
   */
  const save = useCallback(
    async (send: () => Promise<Change | void>, apply?: Change): Promise<boolean> => {
      const key = nextKey.current++;
      if (apply) setPending((p) => [...p, { key, apply }]);
      const settle = () => setPending((p) => p.filter((x) => x.key !== key));
      try {
        await enqueue(async () => {
          // Some calls answer with a row that `apply` already covers; only a function is a Change.
          const result = await send();
          const change = typeof result === 'function' ? result : apply;
          if (change) setConfirmed((d) => d && change(d));
          settle();
        });
        setSyncedAt(new Date());
        return true;
      } catch (e) {
        settle();
        const err = e instanceof ApiError ? e : new ApiError(0, 'Something went wrong.');
        if (err.status === 401) {
          expire();
          return false;
        }
        const body = err.status === 404 ? 'It was deleted or changed on another device.' : err.message;
        toast({ type: 'bill', label: 'Not saved', title: "That change wasn't saved", body });
        // Whatever was refused, the server's version is the one to show.
        if (!err.unreachable) void refresh();
        return false;
      }
    },
    [enqueue, expire, refresh, toast],
  );

  const actions = useMemo(() => {
    const categoryId = (name: string) => latest.current.categories.find((c) => c.name === name)?.id ?? null;
    /** For a category or person that was there when the screen was drawn but has gone since. */
    const gone = () => Promise.reject(new ApiError(404, ''));
    const memberId = (name: string) => latest.current.members.find((m) => m.name === name)?.id;
    /** Deleting something already deleted elsewhere is what was wanted. */
    const remove = (path: string) =>
      api('DELETE', `${base}/${path}`).catch((e) => {
        if (!(e instanceof ApiError && e.status === 404)) throw e;
      });

    /** With `later`, also changes the dates after it in the same repeat. A new date only ever moves the item itself. */
    const updateItem = (id: string, changes: Partial<Item>, later = false) => {
      const patch = fromItem(changes, categoryId);
      const { date: _date, ...shared } = patch;
      return save(
        async () => {
          const rows = await api<RemoteItem[]>('PATCH', `${base}/calendar/items/${id}?series=${later}`, patch);
          return (d) => withItems(d, rows);
        },
        (d) => {
          const hit = covers(d.items, id, later);
          return { ...d, items: d.items.map((r) => (r.id === id ? { ...r, ...patch } : hit(r) ? { ...r, ...shared } : r)) };
        },
      );
    };
    const putAmounts = (id: string, rows: Omit<RemoteAmount, 'category_id'>[]): Change => (d) => ({
      ...d,
      amounts: [...d.amounts.filter((a) => a.category_id !== id), ...rows.map((r) => ({ ...r, category_id: id }))],
    });

    return {
      /** Adds an item, or one per date when it repeats. */
      addItem: (item: Omit<Item, 'id'>, repeat?: { every: 'weekly' | 'biweekly' | 'monthly'; until: DayKey }) =>
        save(async () => {
          const rows = await api<RemoteItem[]>('POST', `${base}/calendar/items`, { ...fromItem(item, categoryId), repeat });
          return (d) => ({ ...d, items: [...d.items, ...rows] });
        }),
      updateItem,
      deleteItem: (id: string, later = false) =>
        save(
          // If the item is already gone, the server left the later dates alone, so that isn't a success.
          () => (later ? api('DELETE', `${base}/calendar/items/${id}?series=true`) : remove(`calendar/items/${id}`)),
          (d) => {
            const hit = covers(d.items, id, later);
            return { ...d, items: d.items.filter((r) => !hit(r)) };
          },
        ),
      setDone: (id: string, done: boolean) => updateItem(id, { done }),
      /** Ticks income as received, which puts it in the Budget unless it is there already. */
      receive: (id: string, how: Received = {}) =>
        save(
          async () => {
            const received = { amount_cents: how.amount, date: how.date, transaction_id: how.transaction, separate: how.separate };
            const rows = await api<RemoteItem[]>('PATCH', `${base}/calendar/items/${id}`, { done: true, received });
            const { date } = rows[0];
            // The transaction may be new, and is dated on the day it was expected, today or the day picked.
            const days = [date, today, how.date ?? today].sort();
            const path = `${base}/budget/transactions?start=${addDays(days[0], -5)}&end=${addDays(days[2], 5)}`;
            // The tick is saved by now, so not hearing back about the money is no reason to say otherwise.
            const found = await api<RemoteTransaction[]>('GET', path).catch(() => {
              void refresh();
              return [];
            });
            return (d) => {
              const have = new Set(d.transactions.map((t) => t.id));
              const more = found.filter((t) => !have.has(t.id) && d.years.includes(Number(t.date.slice(0, 4))));
              return withItems({ ...d, transactions: [...d.transactions, ...more] }, rows);
            };
          },
          (d) => ({ ...d, items: edit(d.items, id, { done: true }) }),
        ),

      addTransactions: (transactions: Omit<Transaction, 'id'>[]) =>
        save(async () => {
          const rows = await api<RemoteTransaction[]>('POST', `${base}/budget/transactions`, transactions.map((t) => fromTransaction(t, categoryId)));
          return (d) => ({ ...d, transactions: [...d.transactions, ...rows] });
        }),
      /** Puts back a deleted transaction, and the paycheck that had it points at it again. */
      restoreTransaction: ({ id: was, ...t }: Transaction, pay?: Item) =>
        save(async () => {
          const link = pay && { pay_for: pay.id, made_for_pay: !!pay.madeTransaction };
          const body = { ...fromTransaction(t, categoryId), ...link };
          // One from a bank is tied to what the bank reported, and stays that way.
          const row = t.bank
            ? await api<RemoteTransaction>('POST', `${base}/bank/restored`, { was, transaction: body })
            : (await api<RemoteTransaction[]>('POST', `${base}/budget/transactions`, [body]))[0];
          return (d) => ({
            ...d,
            transactions: [...d.transactions, row],
            items: pay ? edit(d.items, pay.id, { transaction_id: row.id, made_transaction: !!pay.madeTransaction }) : d.items,
          });
        }),
      updateTransaction: (id: string, changes: Partial<Transaction>) => {
        const patch = fromTransaction(changes, categoryId);
        return save(
          async () => {
            const row = await api<RemoteTransaction>('PATCH', `${base}/budget/transactions/${id}`, patch);
            return (d) => ({ ...(row.is_income ? d : letGo(d, id)), transactions: edit(d.transactions, id, row) });
          },
          (d) => ({ ...(patch.is_income === false ? letGo(d, id) : d), transactions: edit(d.transactions, id, patch) }),
        );
      },
      deleteTransaction: (id: string) =>
        save(() => remove(`budget/transactions/${id}`), (d) => ({ ...letGo(d, id), transactions: without(d.transactions, id) })),

      /** Files a bank transaction, or undoes that. */
      fileBankRow: (id: string, what: BankAction) =>
        save(
          async () => {
            const income = what.action === 'add' && what.category === INCOME;
            const body = {
              action: what.action, is_income: income,
              category_id: what.action === 'add' && !income ? categoryId(what.category) : null,
              transaction_id: what.action === 'link' ? what.transaction : null,
            };
            const r = await api<{ review: RemoteReview; transaction: RemoteTransaction | null; removed: string | null }>('POST', `${base}/bank/review/${id}`, body);
            const row = r.transaction;
            return (d) => {
              const gone = r.removed ? letGo(d, r.removed) : d;
              const shown = row && d.years.includes(Number(row.date.slice(0, 4)));
              return {
                ...gone, bank: r.review,
                transactions: [...d.transactions.filter((t) => t.id !== r.removed && t.id !== row?.id), ...(shown ? [row] : [])],
              };
            };
          },
          (d) => ({ ...d, bank: d.bank && { ...d.bank, waiting: without(d.bank.waiting, id), aside: without(d.bank.aside, id) } }),
        ),

      /** Sets a category's monthly amount from a month ("2026-12") on. Months that already set their own later keep it. */
      setBudget: (category: Category, cents: number, from: string) => {
        const id = categoryId(category);
        if (!id) return save(gone);
        const plan = toPlan(latest.current.categories, latest.current.amounts)[category];
        if (budgetsIn({ [category]: plan }, from)[category] === cents && Object.keys(plan).length) return Promise.resolve(true);
        const [row] = fromPlan({ [from]: cents });
        return save(
          () => api('PUT', `${base}/budget/categories/${id}/amounts`, row),
          putAmounts(id, fromPlan({ ...plan, [from]: cents })),
        );
      },
      /** Puts back a category's whole plan, to undo setBudget. */
      putBudget: (category: Category, plan: BudgetPlan[string]) => {
        const id = categoryId(category);
        if (!id) return save(gone);
        const rows = fromPlan(plan);
        return save(() => api('PUT', `${base}/budget/categories/${id}/plan`, rows), putAmounts(id, rows));
      },
      addCategory: (name: string, cents: number, from: string) =>
        save(async () => {
          const first = { from_month: `${from}-01`, amount_cents: cents };
          const row = await api<RemoteCategory>('POST', `${base}/budget/categories`, { name: name.trim(), ...first });
          return (d) => putAmounts(row.id, [first])({ ...d, categories: [...d.categories, row] });
        }),
      renameCategory: (name: Category, to: string) => {
        const id = categoryId(name);
        if (!id) return save(gone);
        return save(
          () => api('PATCH', `${base}/budget/categories/${id}`, { name: to.trim() }),
          (d) => ({ ...d, categories: edit(d.categories, id, { name: to.trim() }) }),
        );
      },
      /** Removes a category; its transactions and bills move to another one. */
      removeCategory: (name: Category, moveTo: Category) => {
        const id = categoryId(name);
        const target = categoryId(moveTo);
        if (!id || !target) return save(gone);
        const refile = <T extends { category_id: string | null }>(rows: T[]) => rows.map((r) => (r.category_id === id ? { ...r, category_id: target } : r));
        return save(
          () => api('DELETE', `${base}/budget/categories/${id}?move_to=${target}`),
          (d) => ({
            ...d,
            items: refile(d.items),
            transactions: refile(d.transactions),
            categories: without(d.categories, id),
            amounts: d.amounts.filter((a) => a.category_id !== id),
          }),
        );
      },
      /** How many transactions and bills are filed under a category, in every month and not only the loaded ones. */
      categoryUsage: (name: Category) => api<{ transactions: number; bills: number }>('GET', `${base}/budget/categories/${categoryId(name)}/usage`),

      addMember: (name: string) =>
        save(async () => {
          const row = await api<RemoteMember>('POST', `${base}/members`, { name: name.trim() });
          // Someone who was removed keeps their old place in the order, which the server knows.
          const members = await api<RemoteMember[]>('GET', `${base}/members`).catch(() => null);
          return (d) => ({ ...d, members: members ?? [...d.members, row] });
        }),
      /** Their items keep the name, so past chores still read correctly. */
      removeMember: (name: string) => {
        const id = memberId(name);
        if (!id) return save(gone);
        return save(() => remove(`members/${id}`), (d) => ({ ...d, members: without(d.members, id) }));
      },
      /** Sets what one person signs in with. Leave the password out to keep the one they have. */
      setSignIn: (name: string, email: string, password?: string) => {
        const id = memberId(name);
        if (!id) return save(gone);
        return save(async () => {
          const row = await api<RemoteMember>('PATCH', `${base}/members/${id}`, { email, password });
          return (d) => ({ ...d, members: edit(d.members, id, row) });
        });
      },
    };
  }, [base, save, refresh, today]);

  const amounts = useMemo(() => new Map(data.transactions.map((t) => [t.id, t.amount_cents])), [data.transactions]);
  const shown = useMemo(
    () => ({
      items: data.items.map((i) => {
        const item = toItem(i, data.categories);
        return item.transaction ? { ...item, received: amounts.get(item.transaction) } : item;
      }),
      bank: data.bank,
      transactions: data.transactions.map((t) => toTransaction(t, data.categories)),
      /** What each category gets a month, by the month the amount starts. Read it with budgetsIn(). */
      budgets: toPlan(data.categories, data.amounts),
      categories: data.categories.map((c) => c.name),
      members: data.members.map((m) => m.name),
      /** The members who have a password, so can sign in. */
      canSignIn: data.members.filter((m) => m.has_password).map((m) => m.name),
      /** What each member signs in with, by name. */
      emails: Object.fromEntries(data.members.map((m) => [m.name, m.email])),
    }),
    [data, amounts],
  );
  /** The category a bank transaction probably belongs to. */
  const bankCategory = ({ suggestion: s }: RemoteBankRow) => (s?.is_income ? INCOME : data.categories.find((c) => c.id === s?.category_id)?.name);
  /** Whether everything a screen about this day shows has been fetched. */
  const loaded = (k: DayKey) => yearsAround(k).every((y) => data.years.includes(y));

  return { ...shown, ...actions, bankCategory, base, loaded, sync: { syncedAt, online, failed, refresh } };
}

type Store = ReturnType<typeof useHouseholdStore>;
const HouseholdContext = createContext<Store | null>(null);

export function HouseholdProvider({ children }: { children: ReactNode }) {
  const store = useHouseholdStore();
  return <HouseholdContext.Provider value={store}>{children}</HouseholdContext.Provider>;
}

export function useHousehold(): Store {
  const s = useContext(HouseholdContext);
  if (!s) throw new Error('useHousehold must be used inside HouseholdProvider');
  return s;
}
