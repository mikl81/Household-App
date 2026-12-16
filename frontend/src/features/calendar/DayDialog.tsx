import { isCheckable, itemColor, TYPES } from '../../data/constants';
import { itemsOn, sums, txOn } from '../../data/selectors';
import { fmtDay, relDay, type DayKey } from '../../lib/dates';
import { money2 } from '../../lib/money';
import { useHousehold } from '../../state/household';
import { useUi } from '../../state/ui';
import { useSetDone } from '../../state/useSetDone';

/** The whole-day preview: every item with check-offs, and the day's money. */
export function DayDialog({ date }: { date: DayKey }) {
  const { items, transactions } = useHousehold();
  const { setDialog } = useUi();
  const setDone = useSetDone();
  const its = itemsOn(items, date);
  const ts = txOn(transactions, date);
  const s = sums(ts);

  return (
    <>
      <span className="tag" style={{ ['--k' as string]: 'var(--ink)' }}>{relDay(date)}</span>
      <h2>{fmtDay(date)}</h2>
      {its.length ? (
        <ul className="mitems">
          {its.map((i) => (
            <li key={i.id} className={i.done ? 'done' : ''}>
              {isCheckable(i) ? (
                <input type="checkbox" checked={i.done} onChange={(e) => setDone(i.id, e.target.checked)} aria-label={`Done: ${i.title}`} />
              ) : (
                <span style={{ width: 22, flex: 'none' }} />
              )}
              <button onClick={() => setDialog({ kind: 'item', id: i.id })}>
                <i style={{ background: itemColor(i) }} />
                <span>{i.title}</span>
                <small>
                  {TYPES[i.type].name}
                  {i.time && ` · ${i.time}`}
                </small>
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
