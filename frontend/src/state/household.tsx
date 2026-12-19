import { createContext, useCallback, useContext, useEffect, useMemo, useReducer, useState, type ReactNode } from 'react';
import { createSampleData } from '../data/sampleData';
import { budgetsIn } from '../data/selectors';
import { INCOME, type BudgetPlan, type Category, type Item, type Transaction } from '../data/types';

/**
 * Household data store. In production these actions become calls to the
 * FastAPI modules (/api/h/{household}/calendar, /chores, /budget); here they
 * change in-memory sample data.
 */
interface State {
  items: Item[];
  transactions: Transaction[];
  /** What each category gets a month, by the month the amount starts. Read it with budgetsIn(). */
  budgets: BudgetPlan;
  /** Budget categories in the order the household lists them. */
  categories: Category[];
  /** The people in the household, in the order they were added. */
  members: string[];
  nextId: number;
}

/** Case-insensitive match, so "ava" and "Ava " are the same person or category. */
const same = (a: string, b: string) => a.trim().toLowerCase() === b.trim().toLowerCase();
export const hasName = (list: string[], name: string) => list.some((x) => same(x, name));

type Action =
  | { type: 'addItem'; item: Omit<Item, 'id'> }
  | { type: 'updateItem'; id: number; changes: Partial<Item> }
  | { type: 'deleteItem'; id: number }
  | { type: 'addTransactions'; transactions: Omit<Transaction, 'id'>[] }
  | { type: 'updateTransaction'; id: number; changes: Partial<Transaction> }
  | { type: 'deleteTransaction'; id: number }
  | { type: 'setBudget'; category: Category; cents: number; from: string }
  | { type: 'putBudget'; category: Category; plan: BudgetPlan[string] }
  | { type: 'addCategory'; name: string; cents: number; from: string }
  | { type: 'renameCategory'; name: Category; to: string }
  | { type: 'removeCategory'; name: Category; moveTo: Category }
  | { type: 'addMember'; name: string }
  | { type: 'removeMember'; name: string };

/** Transactions and bills filed under one category, refiled under another. */
const moveCategory = (s: State, from: Category, to: Category) => ({
  transactions: s.transactions.map((t) => (t.category === from ? { ...t, category: to } : t)),
  // A bill's Who mirrors its category.
  items: s.items.map((i) => (i.type === 'bill' && i.category === from ? { ...i, category: to, who: to } : i)),
});

function reducer(s: State, a: Action): State {
  switch (a.type) {
    case 'addItem':
      return { ...s, items: [...s.items, { ...a.item, id: s.nextId }], nextId: s.nextId + 1 };
    case 'updateItem':
      return { ...s, items: s.items.map((i) => (i.id === a.id ? { ...i, ...a.changes } : i)) };
    case 'deleteItem':
      return { ...s, items: s.items.filter((i) => i.id !== a.id) };
    case 'addTransactions':
      return {
        ...s,
        transactions: [...s.transactions, ...a.transactions.map((t, n) => ({ ...t, id: s.nextId + n }))],
        nextId: s.nextId + a.transactions.length,
      };
    case 'updateTransaction':
      return {
        ...s,
        transactions: s.transactions.map((t) => {
          if (t.id !== a.id) return t;
          const next = { ...t, ...a.changes };
          // Income is always positive. A budget category can hold spending (negative) or a refund (positive).
          if (next.category === INCOME) next.amount = Math.abs(next.amount);
          return next;
        }),
      };
    case 'deleteTransaction':
      return { ...s, transactions: s.transactions.filter((t) => t.id !== a.id) };
    case 'setBudget': {
      // The amount holds from this month on; months that already set their own later keep it.
      if (budgetsIn(s.budgets, a.from)[a.category] === a.cents) return s;
      return { ...s, budgets: { ...s.budgets, [a.category]: { ...s.budgets[a.category], [a.from]: a.cents } } };
    }
    case 'putBudget':
      return { ...s, budgets: { ...s.budgets, [a.category]: a.plan } };
    case 'addCategory': {
      const name = a.name.trim();
      if (!name || same(name, INCOME) || hasName(s.categories, name)) return s;
      return { ...s, categories: [...s.categories, name], budgets: { ...s.budgets, [name]: { [a.from]: a.cents } } };
    }
    case 'renameCategory': {
      const to = a.to.trim();
      const taken = s.categories.some((c) => c !== a.name && same(c, to));
      if (!to || same(to, INCOME) || taken) return s;
      const { [a.name]: plan = {}, ...rest } = s.budgets;
      return { ...s, ...moveCategory(s, a.name, to), categories: s.categories.map((c) => (c === a.name ? to : c)), budgets: { ...rest, [to]: plan } };
    }
    case 'removeCategory': {
      if (s.categories.length < 2 || !s.categories.includes(a.moveTo) || a.moveTo === a.name) return s;
      const { [a.name]: _gone, ...budgets } = s.budgets;
      return { ...s, ...moveCategory(s, a.name, a.moveTo), categories: s.categories.filter((c) => c !== a.name), budgets };
    }
    case 'addMember': {
      const name = a.name.trim();
      if (!name || hasName(s.members, name)) return s;
      return { ...s, members: [...s.members, name] };
    }
    case 'removeMember':
      // Their items keep the name, so past chores still read correctly.
      return { ...s, members: s.members.filter((m) => m !== a.name) };
  }
}

/** How often an open screen re-fetches, and how old data may get before screens warn that it is stale. */
export const REFRESH_MS = 5 * 60_000;
export const STALE_MS = 15 * 60_000;

/**
 * When the data was last confirmed current, and whether the device is online.
 * With the API connected, refresh() re-fetches and only moves syncedAt on success,
 * so a wall iPad that loses its connection shows its age instead of a false "on track".
 * The in-memory sample data is always current while the device is online.
 */
function useSync() {
  const [syncedAt, setSyncedAt] = useState(() => new Date());
  const [online, setOnline] = useState(() => navigator.onLine);
  const refresh = useCallback(() => {
    if (navigator.onLine) setSyncedAt(new Date());
  }, []);
  useEffect(() => {
    const up = () => {
      setOnline(true);
      refresh();
    };
    const down = () => setOnline(false);
    const onShow = () => document.visibilityState === 'visible' && refresh();
    const id = window.setInterval(refresh, REFRESH_MS);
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
  return { syncedAt, online, refresh, markSaved: refresh };
}

function useHouseholdStore() {
  const [state, dispatch] = useReducer(reducer, undefined, createSampleData);
  const sync = useSync();
  const actions = useMemo(
    () => ({
      addItem: (item: Omit<Item, 'id'>) => dispatch({ type: 'addItem', item }),
      updateItem: (id: number, changes: Partial<Item>) => dispatch({ type: 'updateItem', id, changes }),
      deleteItem: (id: number) => dispatch({ type: 'deleteItem', id }),
      setDone: (id: number, done: boolean) => dispatch({ type: 'updateItem', id, changes: { done } }),
      addTransactions: (transactions: Omit<Transaction, 'id'>[]) => dispatch({ type: 'addTransactions', transactions }),
      updateTransaction: (id: number, changes: Partial<Transaction>) => dispatch({ type: 'updateTransaction', id, changes }),
      deleteTransaction: (id: number) => dispatch({ type: 'deleteTransaction', id }),
      /** Sets a category's monthly amount from a month ("2026-12") on. */
      setBudget: (category: Category, cents: number, from: string) => dispatch({ type: 'setBudget', category, cents, from }),
      /** Puts back a category's whole plan, to undo setBudget. */
      putBudget: (category: Category, plan: BudgetPlan[string]) => dispatch({ type: 'putBudget', category, plan }),
      addCategory: (name: string, cents: number, from: string) => dispatch({ type: 'addCategory', name, cents, from }),
      renameCategory: (name: Category, to: string) => dispatch({ type: 'renameCategory', name, to }),
      removeCategory: (name: Category, moveTo: Category) => dispatch({ type: 'removeCategory', name, moveTo }),
      addMember: (name: string) => dispatch({ type: 'addMember', name }),
      removeMember: (name: string) => dispatch({ type: 'removeMember', name }),
    }),
    [],
  );
  // Every local change counts as saved; with the API this happens when the write succeeds.
  const { markSaved } = sync;
  useEffect(markSaved, [state, markSaved]);
  return { ...state, ...actions, sync: { syncedAt: sync.syncedAt, online: sync.online, refresh: sync.refresh } };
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
