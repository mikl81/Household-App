import { from24, to24, type DayKey } from '../lib/dates';
import { splitWho, EVERYONE } from './selectors';
import { INCOME, type BudgetPlan, type ChorePicture, type Item, type ItemType, type Transaction } from './types';

/** The rows the backend sends, and how they turn into what the screens show. Ids are UUIDs, money is cents. */

export interface RemoteMember {
  id: string;
  name: string;
  /** What they sign in with. Null if they don't, or if the account is from before emails. */
  email: string | null;
  /** Without a password they are in the household but can't sign in. */
  has_password: boolean;
}
export interface RemoteCategory {
  id: string;
  name: string;
}
export interface RemoteAmount {
  category_id: string;
  /** The first of a month, or null for "from the start". */
  from_month: DayKey | null;
  amount_cents: number;
}
export interface RemoteTransaction {
  id: string;
  date: DayKey;
  description: string;
  category_id: string | null;
  is_income: boolean;
  amount_cents: number;
  upload_id: string | null;
  /** "bank" once a bank reported it. */
  source: 'bank' | null;
}
export interface RemoteItem {
  id: string;
  type: ItemType;
  date: DayKey;
  /** "17:30" or "17:30:00", or null for all day. */
  time: string | null;
  title: string;
  where: string;
  notes: string;
  color: string | null;
  done: boolean;
  everyone: boolean;
  picture: ChorePicture | null;
  amount_cents: number | null;
  category_id: string | null;
  /** "google" when it was imported from there. */
  source: 'google' | null;
  series_id: string | null;
  repeats: string | null;
  transaction_id: string | null;
  made_transaction: boolean;
  people: { name: string }[];
}

/** A bank transaction that isn't in the Budget. */
export interface RemoteBankRow {
  id: string;
  date: DayKey;
  description: string;
  account: string;
  amount_cents: number;
  currency: string | null;
  /** A transaction in the Budget it could be. */
  match: { id: string; date: DayKey; description: string; amount_cents: number } | null;
  suggestion: { category_id: string | null; is_income: boolean } | null;
}
export interface RemoteReview {
  /** Whether anyone in the household has a bank connected. */
  connected: boolean;
  waiting: RemoteBankRow[];
  pending: RemoteBankRow[];
  aside: RemoteBankRow[];
}

const nameOf = (categories: RemoteCategory[], id: string | null) => categories.find((c) => c.id === id)?.name ?? '';

export function toItem(r: RemoteItem, categories: RemoteCategory[]): Item {
  const base = {
    id: r.id, date: r.date, type: r.type, title: r.title, notes: r.notes, color: r.color, done: r.done, where: r.where,
    source: r.source ?? undefined, series: r.series_id ?? undefined, repeats: r.repeats ?? undefined,
  };
  if (r.type === 'bill') {
    // A bill's Who is its category, so lists that show "who" read sensibly for bills too.
    const category = nameOf(categories, r.category_id);
    return { ...base, time: '', who: category, amount: r.amount_cents ?? undefined, category };
  }
  const who = [...(r.everyone ? ['Everyone'] : []), ...r.people.map((p) => p.name)].join(', ');
  if (r.type === 'income') {
    return { ...base, time: '', who, amount: r.amount_cents ?? undefined, transaction: r.transaction_id ?? undefined, madeTransaction: r.made_transaction };
  }
  return { ...base, time: from24(r.time ?? ''), who, picture: r.picture ?? undefined };
}

/** The backend's fields for the ones that changed. A field that is present but empty is cleared. */
export function fromItem(c: Partial<Item>, categoryId: (name: string) => string | null): Partial<RemoteItem> {
  const out: Partial<RemoteItem> = {};
  if (c.type !== undefined) out.type = c.type;
  if (c.date !== undefined) out.date = c.date;
  if (c.title !== undefined) out.title = c.title;
  if (c.where !== undefined) out.where = c.where;
  if (c.notes !== undefined) out.notes = c.notes;
  if (c.color !== undefined) out.color = c.color;
  if (c.source !== undefined) out.source = c.source;
  if (c.series !== undefined) out.series_id = c.series;
  if (c.repeats !== undefined) out.repeats = c.repeats;
  if (c.transaction !== undefined) out.transaction_id = c.transaction;
  if (c.madeTransaction !== undefined) out.made_transaction = c.madeTransaction;
  if (c.done !== undefined) out.done = c.done;
  if (c.time !== undefined) out.time = to24(c.time) || null;
  if ('picture' in c) out.picture = c.picture ?? null;
  if ('amount' in c) out.amount_cents = c.amount ?? null;
  if ('category' in c) out.category_id = c.category ? categoryId(c.category) : null;
  if (c.who !== undefined) {
    const names = c.category ? [] : splitWho(c.who);
    out.everyone = names.some((n) => EVERYONE.test(n));
    out.people = names.filter((n) => !EVERYONE.test(n)).map((name) => ({ name }));
  }
  return out;
}

export function toTransaction(r: RemoteTransaction, categories: RemoteCategory[]): Transaction {
  return {
    id: r.id,
    date: r.date,
    description: r.description,
    category: r.is_income ? INCOME : nameOf(categories, r.category_id),
    amount: r.amount_cents,
    ...(r.upload_id ? { source: 'upload' as const } : {}),
    ...(r.source === 'bank' ? { bank: true } : {}),
  };
}

export function fromTransaction(c: Partial<Transaction>, categoryId: (name: string) => string | null): Partial<RemoteTransaction> {
  const out: Partial<RemoteTransaction> = {};
  if (c.date !== undefined) out.date = c.date;
  if (c.description !== undefined) out.description = c.description;
  if (c.amount !== undefined) out.amount_cents = c.amount;
  if (c.category !== undefined) {
    out.is_income = c.category === INCOME;
    out.category_id = out.is_income ? null : categoryId(c.category);
  }
  return out;
}

/** '2026-11' in a plan is '2026-11-01' in the database; '' (from the start) is null. */
export const toPlan = (categories: RemoteCategory[], amounts: RemoteAmount[]): BudgetPlan =>
  Object.fromEntries(
    categories.map((c) => [
      c.name,
      Object.fromEntries(amounts.filter((a) => a.category_id === c.id).map((a) => [a.from_month?.slice(0, 7) ?? '', a.amount_cents])),
    ]),
  );
export const fromPlan = (plan: BudgetPlan[string]) =>
  Object.entries(plan).map(([month, amount_cents]) => ({ from_month: month ? `${month}-01` : null, amount_cents }));
