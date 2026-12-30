import { StatusPill, statusOf } from '../../components/Status';
import { byDateTime, LATE_INCOME_DAYS, paidAlready } from '../../data/selectors';
import { addDays, hm, shortDay } from '../../lib/dates';
import { billMoney } from '../../lib/money';
import { useHousehold } from '../../state/household';
import { useUi } from '../../state/ui';
import { keepFocus, useHeldTicks } from '../../state/useHeldTicks';

const AHEAD = 4;

/** Pay and other money still expected, late ones first. */
export function IncomeCard() {
  const { items, transactions } = useHousehold();
  const { today, now, setDialog } = useUi();
  const { held, tick } = useHeldTicks();
  const pay = items
    .filter((i) => i.type === 'income' && (!i.done || held.has(i.id)) && i.date >= addDays(today, -LATE_INCOME_DAYS))
    .sort(byDateTime);
  const paid = paidAlready(items, transactions);
  const shown = [...pay.filter((i) => i.date < today), ...pay.filter((i) => i.date >= today).slice(0, AHEAD)];

  return (
    <div className="card" data-list>
      <h3 tabIndex={-1}>Money coming in</h3>
      <p className="sub">Tick it when it arrives, and it goes in the Budget as income.</p>
      {shown.length ? (
        <ul className="bills">
          {shown.map((i) => (
            <li key={i.id} ref={keepFocus} className={i.done ? 'done' : ''}>
              <label className="mcheck">
                <input type="checkbox" checked={i.done} onChange={(e) => tick(i.id, e.target.checked)} aria-label={`Received: ${i.title}, ${billMoney(i.amount)}, ${shortDay(i.date)}`} />
              </label>
              <button onClick={() => setDialog({ kind: 'item', id: i.id })}>
                <b>{i.title}</b>
                <strong>{billMoney(i.received ?? i.amount)}</strong>
                <small>{[shortDay(i.date), i.who].filter(Boolean).join(' · ')}</small>
                {paid.has(i.id) ? (
                  <StatusPill small status={{ tone: 'ok', glyph: 'check', text: 'Found in the Budget' }} />
                ) : (i.done || i.date <= addDays(today, 1)) && <StatusPill small status={statusOf(i, today, hm(now))} />}
              </button>
            </li>
          ))}
        </ul>
      ) : (
        <p className="note" style={{ margin: 0 }}>No income expected.</p>
      )}
      <div className="row">
        <button onClick={() => setDialog({ kind: 'form', type: 'income', date: today })}>Add income</button>
      </div>
    </div>
  );
}
