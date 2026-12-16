import { createContext, useContext, useMemo, useReducer, type ReactNode } from 'react';
import { createSampleData } from '../data/sampleData';
import type { Budgets, Category, Item, Transaction } from '../data/types';

/**
 * Household data store. In production these actions become calls to the
 * FastAPI modules (/api/h/{household}/calendar, /chores, /budget); here they
 * change in-memory sample data.
 */
interface State {
  items: Item[];
  transactions: Transaction[];
  budgets: Budgets;
  nextId: number;
}

type Action =
  | { type: 'addItem'; item: Omit<Item, 'id'> }
  | { type: 'updateItem'; id: number; changes: Partial<Item> }
  | { type: 'deleteItem'; id: number }
  | { type: 'addTransactions'; transactions: Omit<Transaction, 'id'>[] }
  | { type: 'updateTransaction'; id: number; changes: Partial<Transaction> }
  | { type: 'setBudget'; category: Category; cents: number };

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
          // Income is always positive and spending negative, whatever sign was typed.
          next.amount = next.category === 'Income' ? Math.abs(next.amount) : -Math.abs(next.amount);
          return next;
        }),
      };
    case 'setBudget':
      return { ...s, budgets: { ...s.budgets, [a.category]: a.cents } };
  }
}

function useHouseholdStore() {
  const [state, dispatch] = useReducer(reducer, undefined, createSampleData);
  const actions = useMemo(
    () => ({
      addItem: (item: Omit<Item, 'id'>) => dispatch({ type: 'addItem', item }),
      updateItem: (id: number, changes: Partial<Item>) => dispatch({ type: 'updateItem', id, changes }),
      deleteItem: (id: number) => dispatch({ type: 'deleteItem', id }),
      setDone: (id: number, done: boolean) => dispatch({ type: 'updateItem', id, changes: { done } }),
      addTransactions: (transactions: Omit<Transaction, 'id'>[]) => dispatch({ type: 'addTransactions', transactions }),
      updateTransaction: (id: number, changes: Partial<Transaction>) => dispatch({ type: 'updateTransaction', id, changes }),
      setBudget: (category: Category, cents: number) => dispatch({ type: 'setBudget', category, cents }),
    }),
    [],
  );
  return { ...state, ...actions };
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
