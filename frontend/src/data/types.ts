import type { DayKey } from '../lib/dates';

export type ItemType = 'event' | 'task' | 'errand' | 'chore' | 'bill';
export type EditableType = Exclude<ItemType, 'bill'>;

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

export const CATEGORIES = ['Housing', 'Groceries', 'Dining', 'Transport', 'Utilities', 'Kids', 'Fun'] as const;
export type Category = (typeof CATEGORIES)[number];
export type TxCategory = Category | 'Income';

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
