import { useRef, useState } from 'react';
import type { RemoteBankRow } from '../../data/remote';
import { INCOME } from '../../data/types';
import { shortDay } from '../../lib/dates';
import { money2 } from '../../lib/money';
import { useHousehold } from '../../state/household';
import { useUi } from '../../state/ui';

const FIRST_ROWS = 12;

const amount = (r: RemoteBankRow) =>
  r.currency === 'USD' ? `${r.amount_cents > 0 ? '+' : ''}${money2(r.amount_cents)}` : `${(r.amount_cents / 100).toFixed(2)} ${r.currency ?? ''}`.trim();
const facts = (r: RemoteBankRow) => [shortDay(r.date), r.account].filter(Boolean).join(' · ');

/** What the bank reported and the Budget doesn't count: waiting to be filed, pending, or set aside. */
export function BankReview() {
  const { bank, fileBankRow } = useHousehold();
  const { toast } = useUi();
  const [all, setAll] = useState(false);
  const card = useRef<HTMLDivElement>(null);
  if (!bank?.connected) return null;
  const { waiting, pending, aside } = bank;
  const rows = all ? waiting : waiting.slice(0, FIRST_ROWS);

  const file = async (row: RemoteBankRow, title: string, action: Parameters<typeof fileBankRow>[1]) => {
    // The row leaves the list, so the keyboard goes on to the next one instead of nowhere.
    const at = [...(card.current?.querySelectorAll('.bankrows>li') ?? [])].findIndex((li) => li.contains(document.activeElement));
    const saved = fileBankRow(row.id, action);
    requestAnimationFrame(() => {
      if (at < 0) return;
      const left = card.current?.querySelectorAll('.bankrows>li') ?? [];
      const next = left[Math.min(at, left.length - 1)]?.querySelector<HTMLElement>('button.pri') ?? card.current?.querySelector<HTMLElement>('h3');
      next?.focus({ preventScroll: true });
    });
    if (await saved) {
      toast({
        type: 'bill', label: 'Budget', title, body: `${row.description} · ${amount(row)}`,
        undo: action.action === 'restore' ? undefined : () => void fileBankRow(row.id, { action: 'restore' }),
      });
    }
  };

  return (
    <div className="card frombank" ref={card}>
      <h3 tabIndex={-1}>From your bank</h3>
      <p className="sub">
        {waiting.length
          ? "These aren't counted yet. After you file a store the same way twice, its next ones are added by themselves."
          : 'Nothing waiting. New ones are checked every hour.'}
      </p>
      {rows.length > 0 && (
        <ul className="bankrows">
          {rows.map((r) => <Waiting key={r.id} row={r} file={file} />)}
        </ul>
      )}
      {waiting.length > FIRST_ROWS && (
        <div className="row"><button onClick={() => setAll((v) => !v)}>{all ? 'Show fewer' : `Show all ${waiting.length}`}</button></div>
      )}
      {pending.length > 0 && (
        <details className="more-details">
          <summary>Pending at the bank ({pending.length})</summary>
          <p className="note">These can still change, so they come up for filing once they are final.</p>
          <ul className="bankrows">{pending.map((r) => <li key={r.id}><Facts row={r} /></li>)}</ul>
        </details>
      )}
      {aside.length > 0 && (
        <details className="more-details">
          <summary>Set aside ({aside.length})</summary>
          <p className="note">Not counted, such as money moved between your own accounts. Shown for 60 days.</p>
          <ul className="bankrows">
            {aside.map((r) => (
              <li key={r.id}>
                <Facts row={r} />
                <div className="row">
                  <button onClick={() => void file(r, 'Waiting again', { action: 'restore' })}>Move back<span className="sr-only">: {r.description}</span></button>
                </div>
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}

function Facts({ row }: { row: RemoteBankRow }) {
  return (
    <p className="bankfacts">
      <b>{row.description}</b>
      <strong className={row.amount_cents > 0 ? 'inc' : ''}>{amount(row)}</strong>
      <small>{facts(row)}</small>
    </p>
  );
}

function Waiting({ row, file }: { row: RemoteBankRow; file: (row: RemoteBankRow, title: string, action: Parameters<ReturnType<typeof useHousehold>['fileBankRow']>[1]) => Promise<void> }) {
  const { bankCategory, categories } = useHousehold();
  const [picked, setPicked] = useState<string | null>(null);
  /** The match was turned down, so it needs a category like any other. */
  const [separate, setSeparate] = useState(false);
  const kind = picked ?? bankCategory(row) ?? '';
  const label = `${row.description}, ${shortDay(row.date)}`;
  const moneyIn = row.amount_cents > 0;
  const aside = <button className="ghost" onClick={() => void file(row, 'Set aside', { action: 'aside' })}>Set aside<span className="sr-only">: {label}</span></button>;

  if (row.currency !== 'USD') {
    return (
      <li>
        <Facts row={row} />
        <p className="note">The Budget only counts US dollars. Set it aside, and add it by hand in dollars if it should count.</p>
        <div className="row">{aside}</div>
      </li>
    );
  }
  if (row.match && !separate) {
    const m = row.match;
    return (
      <li>
        <Facts row={row} />
        <p className="bankmatch">
          Same as <b>{m.description}</b>, {shortDay(m.date)}?
          {m.amount_cents !== row.amount_cents && ` It says ${money2(m.amount_cents)} now and would become ${money2(row.amount_cents)}.`}
        </p>
        <div className="row">
          <button className="pri" onClick={() => void file(row, 'Matched to your transaction', { action: 'link', transaction: m.id })}>Yes<span className="sr-only">, same one: {label}</span></button>
          <button onClick={() => setSeparate(true)}>No, add it<span className="sr-only">: {label}</span></button>
          {aside}
        </div>
      </li>
    );
  }
  return (
    <li>
      <Facts row={row} />
      <div className="row">
        <select autoFocus={separate} value={kind} aria-label={`Category: ${label}`} onChange={(e) => setPicked(e.target.value)}>
          <option value="" disabled>Pick a category</option>
          {moneyIn && <option value={INCOME}>{INCOME}</option>}
          {categories.map((c) => <option key={c} value={c}>{moneyIn ? `${c} refund` : c}</option>)}
        </select>
        <button className="pri" disabled={!kind} onClick={() => void file(row, `Added to ${kind}`, { action: 'add', category: kind })}>Add<span className="sr-only">: {label}</span></button>
        {aside}
      </div>
    </li>
  );
}
