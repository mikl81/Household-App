import type { DayKey } from '../lib/dates';

export type ItemType = 'event' | 'task' | 'errand' | 'chore' | 'bill';

export interface Item {
  id: number;
  date: DayKey;
  type: ItemType;
  title: string;
  /** Display time such as "5:30 PM", or "" for all day. */
  time: string;
  who: string;
  where: string;
  notes: string;
  /** A colour picked on the wheel, or null for the type's colour. */
  color: string | null;
  done: boolean;
  /** Bills only: amount due in cents and budget category. */
  amount?: number;
  category?: Category;
}

/** Budget categories are the household's own list; these are the ones a new household starts with. */
export const DEFAULT_CATEGORIES = ['Housing', 'Groceries', 'Dining', 'Transport', 'Utilities', 'Kids', 'Fun'];
export type Category = string;
/** A transaction's category: a budget category, or 'Income'. */
export type TxCategory = string;
export const INCOME = 'Income';

export interface Transaction {
  id: number;
  date: DayKey;
  description: string;
  category: TxCategory;
  /** Cents: positive is income, negative is spending. */
  amount: number;
  source?: 'upload';
}

export type Budgets = Record<Category, number>;

