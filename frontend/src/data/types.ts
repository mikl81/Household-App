import type { DayKey } from '../lib/dates';

export type ItemType = 'event' | 'task' | 'errand' | 'chore' | 'bill' | 'income';

export interface Item {
  id: string;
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
  /** Bills and income: the amount due or expected, in cents. An imported one may still be waiting for it. */
  amount?: number;
  /** Bills only: the budget category. An imported bill may still be waiting for it. */
  category?: Category;
  /** Chores only: a picture chosen by hand; otherwise it is guessed from the title. */
  picture?: ChorePicture;
  /** Set when it was imported from Google Calendar. It is the household's own from then on. */
  source?: 'google';
  /** Shared by the dates of one repeating item (or of something that lasts several days). */
  series?: string;
  /** How it repeats, such as "Every week". */
  repeats?: string;
  /** Income that was received: its transaction, unless it isn't in the Budget, and whether ticking it added that. */
  transaction?: string;
  madeTransaction?: boolean;
  /** What arrived, in cents, when that is known. `amount` stays what was expected. */
  received?: number;
}

export type ChorePicture = 'clean' | 'trash' | 'laundry' | 'dishes' | 'plants' | 'vacuum' | 'bathroom' | 'pet' | 'bed' | 'cooking';

/** Budget categories are the household's own list; these are the ones a new household starts with. */
export const DEFAULT_CATEGORIES = ['Housing', 'Groceries', 'Dining', 'Transport', 'Utilities', 'Kids', 'Fun'];
export type Category = string;
/** A transaction's category: a budget category, or 'Income'. */
export type TxCategory = string;
export const INCOME = 'Income';

export interface Transaction {
  id: string;
  date: DayKey;
  description: string;
  category: TxCategory;
  /** Cents: negative is spending. Positive is income, or a refund when the category is a budget one. */
  amount: number;
  source?: 'upload';
  /** A bank reported it, so it stays when its income is unticked. */
  bank?: boolean;
}

/** Each category's monthly amount, in cents, for one month. */
export type Budgets = Record<Category, number>;
/**
 * Budget amounts by the month they start in: { Dining: { '': 30000, '2026-11': 25000 } }.
 * An amount holds until a later month sets its own, so earlier months never change. '' is "from the start".
 */
export type BudgetPlan = Record<Category, Record<string, number>>;

