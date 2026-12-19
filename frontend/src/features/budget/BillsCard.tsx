import { StatusPill, statusOf } from '../../components/Status';
import { billsToCome, byDateTime, OVERDUE_BILL_DAYS } from '../../data/selectors';
import type { Item } from '../../data/types';
import { addDays, hm, shortDay } from '../../lib/dates';
import { money2 } from '../../lib/money';
import { useHousehold } from '../../state/household';
import { useUi } from '../../state/ui';
import { reasonFor, useAttention } from '../../state/useAttention';
import { keepFocus, useHeldTicks } from '../../state/useHeldTicks';

const AHEAD = 5;

/** Unpaid bills, late ones first. They stay here after their due date until someone ticks them. */
export function BillsCard() {
  const { items, transactions } = useHousehold();
  const { today, now, setDialog } = useUi();
  const { held, tick } = useHeldTicks();
  const attention = useAttention().budget;
  const bills = items
    .filter((i) => i.type === 'bill' && (!i.done || held.has(i.id)) && i.date >= addDays(today, -OVERDUE_BILL_DAYS))
    .sort(byDateTime);
  const shown = [...bills.filter((b) => b.date < today), ...bills.filter((b) => b.date >= today).slice(0, AHEAD)];

  /** The month's transactions already hold a payment like this one, so it only needs its tick. */
  const looksPaid = (b: Item) => !b.done && !billsToCome(items, transactions, b.date.slice(0, 7)).includes(b);

  return (
    <div className="card" data-list>
      <h3 tabIndex={-1}>Bills to pay</h3>
      <p className="sub">Tick a bill once it's paid.</p>
      {shown.length ? (
        <ul className="bills">
          {shown.map((b) => (
            <li key={b.id} ref={keepFocus} className={b.done ? 'done' : ''}>
              <label className="mcheck">
                <input type="checkbox" checked={b.done} onChange={(e) => tick(b.id, e.target.checked)} aria-label={`Paid: ${b.title}, ${money2(b.amount ?? 0)}, ${shortDay(b.date)}`} />
              </label>
              <button onClick={() => setDialog({ kind: 'item', id: b.id })}>
                <b>{b.title}</b>
                <strong>{money2(b.amount ?? 0)}</strong>
                <small>{[shortDay(b.date), b.category].filter(Boolean).join(' · ')}</small>
                {looksPaid(b) && reasonFor(attention, b.id) ? (
                  // Still in the tab's count until it is ticked, so it says so.
                  <StatusPill small status={{ ...statusOf(b, today, hm(now)), text: `${reasonFor(attention, b.id)} · payment found` }} />
                ) : looksPaid(b) ? (
                  <StatusPill small status={{ tone: 'ok', glyph: 'check', text: 'Payment found' }} />
                ) : (b.done || b.date <= addDays(today, 1)) && <StatusPill small status={statusOf(b, today, hm(now))} />}
              </button>
            </li>
          ))}
        </ul>
      ) : (
        <p className="note" style={{ margin: 0 }}>No unpaid bills.</p>
      )}
      <div className="row">
        <button onClick={() => setDialog({ kind: 'form', type: 'bill', date: today })}>Add a bill</button>
      </div>
    </div>
  );
}
