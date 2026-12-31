import { TypeIcon } from '../../components/TypeIcon';
import { doneWord, isCheckable, TYPES } from '../../data/constants';
import { itemsOn, sums, txOn } from '../../data/selectors';
import type { Item } from '../../data/types';
import { fmtDay, relDay, type DayKey } from '../../lib/dates';
import { billMoney, money2 } from '../../lib/money';
import { useHousehold } from '../../state/household';
import { useUi } from '../../state/ui';
import { reasonFor, useAttention } from '../../state/useAttention';
import { useSetDone } from '../../state/useSetDone';

/** Expected money is never mistaken for money that came in. */
const doneOr = (i: Item) => (i.done ? doneWord(i.type) : 'expected');

/** The whole-day preview: every item with check-offs, and the day's money. */
export function DayDialog({ date }: { date: DayKey }) {
  const { items, transactions } = useHousehold();
  const { setDialog } = useUi();
  const setDone = useSetDone();
  const attention = useAttention().calendar;
  const its = itemsOn(items, date);
  const ts = txOn(transactions, date);
  const s = sums(ts);

  return (
    <>
      <span className="tag" style={{ ['--k' as string]: 'var(--ink)' }}>{relDay(date)}</span>
      <h2 tabIndex={-1} data-autofocus>{fmtDay(date)}</h2>
      {its.length ? (
        <ul className="mitems">
          {its.map((i) => (
            <li key={i.id} className={i.done ? 'done' : ''}>
              {isCheckable(i) || i.type === 'bill' || i.type === 'income' ? (
                <label className="mcheck">
                  <input
                    type="checkbox"
                    checked={i.done}
                    onChange={(e) => setDone(i.id, e.target.checked)}
                    aria-label={`${i.type === 'bill' ? 'Paid' : i.type === 'income' ? 'Received' : 'Done'}: ${i.title}`}
                  />
                </label>
              ) : (
                <span className="mcheck" />
              )}
              <button onClick={() => setDialog({ kind: 'item', id: i.id })} style={{ ['--k' as string]: TYPES[i.type].color }}>
                <TypeIcon type={i.type} size={18} />
                <span>
                  {i.title}
                  <small>
                    {reasonFor(attention, i.id) && <em>{reasonFor(attention, i.id)} · </em>}
                    {[TYPES[i.type].name, i.time, i.type === 'bill' || i.type === 'income' ? billMoney(i.received ?? i.amount) : '', i.type === 'income' ? doneOr(i) : '', i.type === 'bill' ? '' : i.who].filter(Boolean).join(' · ')}
                  </small>
                </span>
              </button>
            </li>
          ))}
        </ul>
      ) : (
        <p>Nothing scheduled.</p>
      )}
      <h3 style={{ fontSize: 18, margin: '8px 0' }}>Money</h3>
      {ts.length ? (
        <ul className="mitems txl">
          {ts.map((t) => (
            <li key={t.id}>
              <span>
                {t.description}
                <small>
                  {t.category}
                  {t.source === 'upload' && ' · from upload'}
                </small>
              </span>
              <b className={t.amount > 0 ? 'inc' : ''}>
                {t.amount > 0 ? '+' : ''}
                {money2(t.amount)}
              </b>
            </li>
          ))}
          <li>
            <span><b>Net for the day</b></span>
            <b>{money2(s.income - s.spent)}</b>
          </li>
        </ul>
      ) : (
        <p className="note">No income or spending recorded.</p>
      )}
      <div className="row">
        <button className="pri" onClick={() => setDialog({ kind: 'form', date })}>Add to this day</button>
        <button className="ghost" onClick={() => setDialog(null)}>Close</button>
      </div>
    </>
  );
}
