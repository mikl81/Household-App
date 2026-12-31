import { useEffect, useRef, useState } from 'react';
import { INCOME, type Category } from '../../data/types';
import { api, ApiError } from '../../lib/api';
import { MONTHS, parseDay, shortDay, type DayKey } from '../../lib/dates';
import { money2 } from '../../lib/money';
import { useHousehold } from '../../state/household';
import { useUi } from '../../state/ui';
import { fromKind, kindOf, KindOptions } from './TransactionsTable';

/** What the backend says a file would change. */
interface Preview {
  budget: { category: Category; is_new: boolean; from_month: DayKey; amount_cents: number; before_cents: number | null }[];
  transactions: {
    date: DayKey;
    description: string;
    amount_cents: number;
    is_income: boolean;
    category: Category | null;
    written_category: string;
    already: boolean;
    /** A ticked paycheck this could be, as the amount is close: "Paycheck, $2,500.00 on Dec 1". */
    ticked_pay: string | null;
    saved_matches: number;
  }[];
  unchanged: number;
  problems: string[];
  ignored: string[];
}
type Amount = Preview['budget'][number] & { keep: boolean };
type Tx = Preview['transactions'][number] & {
  keep: boolean;
  /** As in the transactions table: a category, a refund to one, or income. '' until someone picks. */
  kind: string;
};

/** Long lists start with this many rows, so a year of transactions opens quickly on an iPad. */
const FIRST_ROWS = 50;
const message = (e: unknown) => (e instanceof ApiError ? e.message : 'Something went wrong. Try again.');
const count = (n: number, one: string, many = `${one}s`) => `${n.toLocaleString('en-US')} ${n === 1 ? one : many}`;
const monthName = (k: DayKey) => `${MONTHS[parseDay(k).getMonth()]} ${parseDay(k).getFullYear()}`;
/** Rows that need an answer come first (a category, or whether it is pay already ticked), then new ones, then the ones that look saved already. */
const rank = (t: Tx) => (t.already ? 2 : t.kind && !t.ticked_pay ? 1 : 0);

/**
 * Updates the budget and adds transactions from an Excel or CSV file laid out like the template.
 * The backend reads the file and says what it would change; nothing is saved until it is confirmed here.
 */
export function ImportDialog() {
  const { categories, base, sync } = useHousehold();
  const { setDialog, toast, formDirty } = useUi();
  const [reading, setReading] = useState('');
  const [found, setFound] = useState<Preview | null>(null);
  const [amounts, setAmounts] = useState<Amount[]>([]);
  const [txs, setTxs] = useState<Tx[]>([]);
  const [all, setAll] = useState(false);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const heading = useRef<HTMLHeadingElement>(null);
  // Counts the files picked, so an answer about an earlier one, or after closing, is dropped.
  const turn = useRef(0);

  useEffect(
    () => () => {
      turn.current++;
      formDirty.current = false;
    },
    [formDirty],
  );

  const read = async (file: File | undefined) => {
    if (!file) return;
    const mine = ++turn.current;
    setError('');
    setFound(null);
    setReading(file.name);
    formDirty.current = false;
    heading.current?.focus();
    try {
      const body = new FormData();
      body.append('file', file);
      const p = await api<Preview>('POST', `${base}/budget/import/preview`, body);
      if (mine !== turn.current) return;
      setAmounts(p.budget.map((b) => ({ ...b, keep: true })));
      setTxs(
        p.transactions
          .map((t) => {
            const category = t.is_income ? INCOME : t.category;
            return { ...t, keep: !t.already && !t.ticked_pay, kind: category ? kindOf({ category, amount: t.amount_cents }) : '' };
          })
          .sort((a, b) => rank(a) - rank(b)),
      );
      setAll(false);
      setFound(p);
    } catch (e) {
      if (mine === turn.current) setError(message(e));
    } finally {
      if (mine === turn.current) setReading('');
    }
  };

  // The categories to choose from: the household's, and the new ones this file still adds.
  const added = [...new Set(amounts.filter((a) => a.is_new && a.keep).map((a) => a.category))];
  const choices = [...categories, ...added.filter((c) => !categories.includes(c))];
  const usable = (kind: string) => {
    const { category } = fromKind(kind, 0);
    return category === INCOME || choices.includes(category) ? kind : '';
  };
  const keptAmounts = amounts.filter((a) => a.keep);
  const keptTxs = txs.filter((t) => t.keep);
  const unfiled = keptTxs.filter((t) => !usable(t.kind)).length;
  const repeats = txs.filter((t) => t.already).length;
  const maybePay = txs.filter((t) => t.ticked_pay).length;

  const changeAmount = (n: number, keep: boolean) => {
    setError('');
    formDirty.current = true;
    setAmounts((as) => as.map((a, i) => (i === n ? { ...a, keep } : a)));
  };
  const changeTx = (n: number, c: Partial<Tx>) => {
    setError('');
    formDirty.current = true;
    setTxs((ts) => ts.map((t, i) => (i === n ? { ...t, ...c } : t)));
  };
  /** Picking a category for a name the app doesn't know settles every row with that name. */
  const pickKind = (n: number, kind: string) => {
    const { written_category: name, category, is_income } = txs[n];
    changeTx(n, { kind });
    if (category || is_income || !name) return;
    const to = fromKind(kind, 0).category;
    setTxs((ts) => ts.map((t) => (t.written_category === name && !t.is_income && !usable(t.kind) ? { ...t, kind: kindOf({ category: to, amount: t.amount_cents }) } : t)));
  };

  const save = async () => {
    if (unfiled) {
      setAll(true);
      return setError(`Pick a category for ${unfiled === 1 ? 'the row' : `the ${unfiled} rows`} without one, or uncheck ${unfiled === 1 ? 'it' : 'them'}.`);
    }
    setSaving(true);
    try {
      await api('POST', `${base}/budget/import`, {
        budget: keptAmounts.map(({ category, from_month, amount_cents }) => ({ category, from_month, amount_cents })),
        transactions: keptTxs.map((t) => {
          const { category, amount } = fromKind(t.kind, t.amount_cents);
          const income = category === INCOME;
          return {
            date: t.date, description: t.description, amount_cents: amount, is_income: income, category: income ? null : category,
            read_cents: t.amount_cents, saved_matches: t.saved_matches,
          };
        }),
      });
      setDialog(null);
      const did = [keptAmounts.length && `${count(keptAmounts.length, 'budget amount')} updated`, keptTxs.length && `${count(keptTxs.length, 'transaction')} added`];
      toast({ type: 'bill', label: 'Budget', title: 'Spreadsheet imported', body: `${did.filter(Boolean).join(', ')}.` });
      void sync.refresh();
    } catch (e) {
      setError(message(e));
    } finally {
      setSaving(false);
    }
  };

  const title = reading ? `Reading ${reading}` : !found ? 'Import a spreadsheet' : found.problems.length ? `${count(found.problems.length, 'row')} to fix` : 'Check before saving';
  const chooser = (
    <label
      className="drop"
      onDragOver={(e) => e.preventDefault()}
      onDrop={(e) => {
        e.preventDefault();
        void read(e.dataTransfer.files[0]);
      }}
    >
      {found ? 'Drop the fixed file here, or choose it' : 'Drop the filled-in file here, or choose it'}
      <input
        type="file"
        accept=".xlsx,.csv,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        onChange={(e) => {
          void read(e.target.files?.[0]);
          e.target.value = ''; // so the same file can be picked again once it is fixed
        }}
      />
    </label>
  );
  const cancel = <button className="ghost" onClick={() => setDialog(null)}>Cancel</button>;

  let body;
  if (reading) {
    body = (
      <>
        <p className="note" role="status">Checking each row…</p>
        <div className="row">{cancel}</div>
      </>
    );
  } else if (!found) {
    const template = (name: string) => `./api/${base}/budget/import/${name}`;
    body = (
      <>
        <h3>1. Download a template</h3>
        <p>The budget comes filled in with your categories and this month's amounts.</p>
        <div className="row">
          <a className="button" href={template('household-budget.xlsx')} download>Excel template</a>
        </div>
        <p className="note">For CSV, the budget and the transactions are two files:</p>
        <div className="row">
          <a className="button" href={template('household-budget.csv')} download>Budget CSV</a>
          <a className="button" href={template('household-transactions.csv')} download>Transactions CSV</a>
        </div>
        <details className="more-details">
          <summary>What goes in each column</summary>
          <h4>Budget</h4>
          <dl>
            <dt>Category</dt><dd>A new name adds a category.</dd>
            <dt>Monthly amount</dt><dd>Like 600 or 89.99.</dd>
            <dt>Starting month</dt><dd>Like 2026-12. Empty means this month.</dd>
          </dl>
          <h4>Transactions</h4>
          <dl>
            <dt>Date</dt><dd>Like 12/31/2026.</dd>
            <dt>Description</dt><dd>What it was for.</dd>
            <dt>Type</dt><dd>Spending, Income or Refund. Empty means spending.</dd>
            <dt>Category</dt><dd>One of your categories. Empty for income.</dd>
            <dt>Amount</dt><dd>Like 42.50, with no minus sign.</dd>
          </dl>
        </details>
        <h3>2. Upload it filled in</h3>
        {chooser}
        <p className="ferr" role="alert">{error}</p>
        <p className="note">You see every change before it is saved. Categories and transactions that aren't in the file stay as they are.</p>
        <div className="row">{cancel}</div>
      </>
    );
  } else if (found.problems.length) {
    body = (
      <>
        <p>Nothing was saved. Fix these in the file, then upload it again.</p>
        <ul className="problems">
          {(all ? found.problems : found.problems.slice(0, FIRST_ROWS)).map((p) => <li key={p}>{p}</li>)}
        </ul>
        {!all && found.problems.length > FIRST_ROWS && <div className="row"><button onClick={() => setAll(true)}>Show all {found.problems.length}</button></div>}
        {chooser}
        <div className="row">{cancel}</div>
      </>
    );
  } else {
    body = (
      <>
        {found.ignored.length > 0 && <p className="note">Not read, because the headings don't match the template: {found.ignored.join(', ')}.</p>}
        {amounts.length > 0 && (
          <>
            <h3>{count(amounts.length, 'budget change')}</h3>
            <ul className="mitems found">
              {amounts.map((a, i) => (
                <li key={`${a.category} ${a.from_month}`}>
                  <input type="checkbox" id={`amount-${i}`} checked={a.keep} onChange={(e) => changeAmount(i, e.target.checked)} />
                  <label htmlFor={`amount-${i}`}>
                    {a.category}
                    <small>{a.is_new ? 'New category, from' : 'From'} {monthName(a.from_month)} on</small>
                  </label>
                  <span>
                    {a.before_cents !== null && <><span className="sr-only">was </span><s>{money2(a.before_cents)}</s><span className="sr-only">, now</span> </>}
                    <b>{money2(a.amount_cents)}</b>
                  </span>
                </li>
              ))}
            </ul>
          </>
        )}
        {txs.length > 0 && (
          <>
            <h3>{count(txs.length, 'transaction')}</h3>
            {repeats > 0 && <p>{repeats === 1 ? '1 looks like one you already have, so it is' : `${count(repeats, 'row')} look like ones you already have, so they are`} unchecked. Check any that you want added again.</p>}
            {maybePay > 0 && <p>{maybePay === 1 ? '1 row could be a paycheck you already ticked, so it is' : `${maybePay} rows could be paychecks you already ticked, so they are`} unchecked. Check any that are other money.</p>}
            <ul className="mitems found">
              {(all ? txs : txs.slice(0, FIRST_ROWS)).map((t, i) => {
                const kind = usable(t.kind);
                const amount = kind ? fromKind(kind, t.amount_cents).amount : t.amount_cents;
                return (
                  <li key={i}>
                    <input type="checkbox" id={`tx-${i}`} checked={t.keep} onChange={(e) => changeTx(i, { keep: e.target.checked })} />
                    <label htmlFor={`tx-${i}`}>
                      {t.description}
                      <small>{shortDay(t.date)}, {t.date.slice(0, 4)}{t.already && ' · Already added'}</small>
                      {t.ticked_pay && <small>Is this the pay you ticked? {t.ticked_pay}</small>}
                      {!kind && t.keep && <small className="ferr">{t.written_category ? `There's no category called ${t.written_category}` : 'No category in the file'}</small>}
                    </label>
                    <select value={kind} onChange={(e) => pickKind(i, e.target.value)} aria-label={`Category: ${t.description}`}>
                      <option value="" disabled>Choose one</option>
                      <KindOptions categories={choices} />
                    </select>
                    <b className={amount > 0 ? 'inc' : ''}>{amount > 0 ? '+' : ''}{money2(amount)}</b>
                  </li>
                );
              })}
            </ul>
            {!all && txs.length > FIRST_ROWS && <div className="row"><button onClick={() => setAll(true)}>Show all {txs.length.toLocaleString('en-US')}</button></div>}
          </>
        )}
        {found.unchanged > 0 && <p className="note">{count(found.unchanged, 'budget row matches', 'budget rows match')} what you have now.</p>}
        <p className="ferr" role="alert">{error}</p>
        <div className="row">
          {amounts.length + txs.length > 0 && (
            <button className="pri" onClick={() => void save()} disabled={saving || !(keptAmounts.length + keptTxs.length)}>
              {saving ? 'Saving…' : `Save ${count(keptAmounts.length + keptTxs.length, 'change')}`}
            </button>
          )}
          <button onClick={() => { setFound(null); setError(''); formDirty.current = false; heading.current?.focus(); }} disabled={saving}>Choose another file</button>
          {cancel}
        </div>
      </>
    );
  }

  return (
    <div className="import">
      <span className="tag" style={{ ['--k' as string]: 'var(--c1)' }}>Import</span>
      <h2 ref={heading} tabIndex={-1} data-autofocus>{title}</h2>
      {body}
    </div>
  );
}
