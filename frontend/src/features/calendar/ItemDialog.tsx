import { isCheckable, itemColor, TYPES } from '../../data/constants';
import { fmtDay, TODAY } from '../../lib/dates';
import { useHousehold } from '../../state/household';
import { useUi } from '../../state/ui';
import { useSetDone } from '../../state/useSetDone';

export function ItemDialog({ id }: { id: number }) {
  const { items } = useHousehold();
  const { setDialog } = useUi();
  const setDone = useSetDone();
  const i = items.find((x) => x.id === id);
  if (!i) return <p>This item was deleted.</p>;

  const rows: [string, string][] = (
    [
      ['When', fmtDay(i.date) + (i.time ? ` · ${i.time}` : '')],
      [i.type === 'bill' ? 'Category' : 'Who', i.who],
      ['Where', i.where],
      [i.type === 'bill' ? 'Amount' : 'Notes', i.notes],
    ] as [string, string][]
  ).filter((r) => r[1]);
  if (i.type === 'bill') rows.push(['Status', i.done ? 'Paid' : i.date < TODAY ? 'Not paid, past due' : i.date === TODAY ? 'Due today' : 'Upcoming']);
  if (isCheckable(i)) rows.push(['Status', i.done ? 'Done' : 'Not done yet']);

  return (
    <>
      <span className="tag" style={{ ['--k' as string]: itemColor(i) }}>{TYPES[i.type].name}</span>
      <h2>{i.title}</h2>
      <dl>
        {rows.map(([k, v]) => (
          <div key={k} style={{ display: 'contents' }}>
            <dt>{k}</dt>
            <dd>{v}</dd>
          </div>
        ))}
      </dl>
      <div className="row">
        {i.type === 'bill' && (
          <button className="pri" onClick={() => setDone(i.id, !i.done)}>{i.done ? 'Mark not paid' : 'Mark paid'}</button>
        )}
        {isCheckable(i) && (
          <button className="pri" onClick={() => setDone(i.id, !i.done)}>{i.done ? 'Mark not done' : 'Mark done'}</button>
        )}
        {i.type !== 'bill' && <button onClick={() => setDialog({ kind: 'form', id: i.id })}>Edit</button>}
        <button onClick={() => setDialog({ kind: 'day', date: i.date })}>See the whole day</button>
        <button className="ghost" onClick={() => setDialog(null)}>Close</button>
      </div>
    </>
  );
}
