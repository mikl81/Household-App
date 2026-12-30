import { useState, type FormEvent } from 'react';
import { MoneyCell, nextRowOnEnter } from '../../components/MoneyCell';
import { INCOME, type Category, type Transaction } from '../../data/types';
import { monthKey, MONTHS, parseDay, shortDay } from '../../lib/dates';
import { money2, parseCents } from '../../lib/money';
import { useHousehold } from '../../state/household';
import { useUi } from '../../state/ui';

const FIRST_ROWS = 12;

/**
 * One list says both what a transaction was for and which way the money went: spending in a
 * category, a refund to it, or income. So an amount never needs a minus sign.
 */
const REFUND = 'refund:';
export const kindOf = (t: Pick<Transaction, 'category' | 'amount'>) => (t.category !== INCOME && t.amount > 0 ? REFUND : '') + t.category;
export const fromKind = (kind: string, cents: number) => {
  const refund = kind.startsWith(REFUND);
  const category = refund ? kind.slice(REFUND.length) : kind;
  return { category, amount: refund || category === INCOME ? Math.abs(cents) : -Math.abs(cents) };
};

export function KindOptions({ categories }: { categories: Category[] }) {
  return (
    <>
      <optgroup label="Spending">
        {categories.map((c) => <option key={c} value={c}>{c}</option>)}
      </optgroup>
      <optgroup label="Money in">
        <option value={INCOME}>{INCOME}</option>
        {categories.map((c) => <option key={c} value={REFUND + c}>{c} refund</option>)}
      </optgroup>
    </>
  );
}

/** The month's transactions, newest first. Every cell is editable; text and amounts save on Enter or when you leave them. */
export function TransactionsTable({ filter, setFilter }: { filter: Category | null; setFilter: (c: Category | null) => void }) {
  const { items, transactions, categories, updateTransaction, deleteTransaction, restoreTransaction } = useHousehold();
  const { month, toast } = useUi();
  const [adding, setAdding] = useState(false);
  const [all, setAll] = useState(false);
  const mk = monthKey(month);
  // They arrive oldest first, so turning them round puts the latest added on top within a day.
  const list = transactions.filter((t) => t.date.startsWith(mk) && (!filter || t.category === filter)).reverse().sort((a, b) => b.date.localeCompare(a.date));
  const rows = all ? list : list.slice(0, FIRST_ROWS);

  const remove = (t: Transaction) => {
    const pay = items.find((i) => i.transaction === t.id);
    deleteTransaction(t.id);
    toast({ type: 'bill', label: 'Budget', title: 'Transaction deleted', body: `${t.description} · ${money2(Math.abs(t.amount))}`, undo: () => restoreTransaction(t, pay) });
  };
  const redate = (t: Transaction, date: string) => {
    if (!date || date === t.date) return;
    updateTransaction(t.id, { date });
    if (!date.startsWith(mk)) {
      const d = parseDay(date);
      toast({ type: 'bill', label: 'Budget', title: `Moved to ${MONTHS[d.getMonth()]} ${d.getFullYear()}`, body: t.description, undo: () => updateTransaction(t.id, { date: t.date }) });
    }
  };

  return (
    <>
      <div className="txbar">
        <button className="pri" aria-expanded={adding} onClick={() => setAdding((v) => !v)}>Add a transaction</button>
        <label>
          Show
          <select value={filter ?? ''} onChange={(e) => setFilter(e.target.value || null)}>
            <option value="">All categories</option>
            {[INCOME, ...categories].map((c) => <option key={c}>{c}</option>)}
          </select>
        </label>
      </div>
      {adding && <AddTransaction onClose={() => setAdding(false)} />}
      {rows.length ? (
        <table role="table" className="sheet tx">
          <caption className="sr-only">Transactions in {MONTHS[month.getMonth()]}, newest first</caption>
          <thead role="rowgroup">
            <tr role="row">
              <th role="columnheader" scope="col">Date</th>
              <th role="columnheader" scope="col">Description</th>
              <th role="columnheader" scope="col">Category</th>
              <th role="columnheader" scope="col" className="n">Amount</th>
              <th role="columnheader" scope="col"><span className="sr-only">Delete</span></th>
            </tr>
          </thead>
          <tbody role="rowgroup">
            {rows.map((t) => {
              const label = `${t.description}, ${shortDay(t.date)}`;
              return (
                <tr role="row" key={t.id}>
                  <td role="cell" className="c-date">
                    <input key={t.date} type="date" defaultValue={t.date} aria-label={`Date: ${label}`} onBlur={(e) => redate(t, e.target.value)} onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()} />
                  </td>
                  <td role="cell" className="c-desc">
                    <input
                      key={t.description}
                      data-col="desc"
                      defaultValue={t.description}
                      title={t.description}
                      maxLength={255}
                      aria-label={`Description: ${label}`}
                      onBlur={(e) => {
                        const v = e.target.value.trim();
                        if (!v) e.target.value = t.description;
                        else if (v !== t.description) updateTransaction(t.id, { description: v });
                      }}
                      onKeyDown={nextRowOnEnter}
                    />
                  </td>
                  <td role="cell" className="c-cat">
                    <select value={kindOf(t)} aria-label={`Category: ${label}`} onChange={(e) => updateTransaction(t.id, fromKind(e.target.value, t.amount))}>
                      <KindOptions categories={categories} />
                    </select>
                  </td>
                  <td role="cell" className="c-amt">
                    <MoneyCell
                      cents={t.amount}
                      display={`${t.amount > 0 ? '+' : ''}${money2(t.amount)}`}
                      className={t.amount > 0 ? 'inc' : ''}
                      label={`Amount: ${label}`}
                      onCommit={(v) => updateTransaction(t.id, { amount: t.amount > 0 ? v : -v })}
                    />
                  </td>
                  <td role="cell" className="c-del">
                    <button className="ghost" aria-label={`Delete ${label}`} onClick={() => remove(t)}>
                      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                        <path d="M4 6.5h16M9 6.5V4h6v2.5M6 6.5 7 20h10l1-13.5M10 10.5v5.5M14 10.5v5.5" />
                      </svg>
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      ) : (
        <p className="note">{filter ? `Nothing under ${filter} this month.` : 'No transactions this month yet. Add one, upload a statement or import a spreadsheet.'}</p>
      )}
      {list.length > FIRST_ROWS && (
        <div className="row">
          <button onClick={() => setAll((v) => !v)}>{all ? 'Show fewer' : `Show all ${list.length}`}</button>
        </div>
      )}
    </>
  );
}

/** Nothing is saved until there is a description, a category and an amount. */
function AddTransaction({ onClose }: { onClose: () => void }) {
  const { categories, addTransactions } = useHousehold();
  const { month, today, toast } = useUi();
  const mk = monthKey(month);
  const [date, setDate] = useState(today.startsWith(mk) ? today : `${mk}-01`);
  const [description, setDescription] = useState('');
  const [kind, setKind] = useState('');
  const [amount, setAmount] = useState('');
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);

  const save = async (e: FormEvent) => {
    e.preventDefault();
    const cents = parseCents(amount);
    const what = description.trim();
    if (!what) return setError('Say what it was for, like "Safeway".');
    if (!cents) return setError('Enter the amount, like 42.50.');
    if (!kind) return setError('Pick a category.');
    if (!date) return setError('Pick the date.');
    setSaving(true);
    const ok = await addTransactions([{ date, description: what, ...fromKind(kind, cents) }]);
    setSaving(false);
    if (!ok) return setError("It wasn't saved. Try again.");
    toast({ type: 'bill', label: 'Budget', title: 'Transaction added', body: `${what} · ${money2(Math.abs(cents))} · ${shortDay(date)}` });
    onClose();
  };

  return (
    <form className="addtx form" onSubmit={save} noValidate>
      <label>
        What for
        <input autoFocus value={description} onChange={(e) => setDescription(e.target.value)} placeholder="e.g. Safeway" maxLength={255} />
      </label>
      <label>
        Amount
        <span className="money-in">
          <span aria-hidden="true">$</span>
          <input value={amount} onChange={(e) => setAmount(e.target.value)} inputMode="decimal" placeholder="0.00" />
        </span>
      </label>
      <label>
        Category
        <select value={kind} onChange={(e) => setKind(e.target.value)}>
          <option value="" disabled>Choose one</option>
          <KindOptions categories={categories} />
        </select>
      </label>
      <label>
        Date
        <input type="date" value={date} onChange={(e) => setDate(e.target.value)} />
      </label>
      {error && <p className="err" role="alert">{error}</p>}
      <div className="row full" style={{ marginTop: 0 }}>
        <button type="submit" className="pri" disabled={saving}>{saving ? 'Saving…' : 'Save'}</button>
        <button type="button" className="ghost" onClick={onClose}>Cancel</button>
      </div>
    </form>
  );
}
