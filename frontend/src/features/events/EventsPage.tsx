import { itemColor } from '../../data/constants';
import { byDateTime } from '../../data/selectors';
import { addDays, parseDay, range, relDay, shortDay, subDay, TODAY } from '../../lib/dates';
import { useHousehold } from '../../state/household';
import { useUi } from '../../state/ui';

export function EventsPage() {
  const { items } = useHousehold();
  const { setDialog } = useUi();
  const days = range(TODAY, 14);
  const weekEnd = addDays(TODAY, 6 - parseDay(TODAY).getDay());
  const upcoming = items.filter((i) => i.type === 'event' && i.date >= TODAY).sort(byDateTime);
  const next = upcoming[0];
  const in14 = upcoming.filter((i) => i.date <= days[13]);
  const thisWeek = upcoming.filter((i) => i.date <= weekEnd);

  const perDay = new Map<string, number>();
  in14.forEach((i) => perDay.set(i.date, (perDay.get(i.date) ?? 0) + 1));
  const busiest = [...perDay.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))[0];

  return (
    <section>
      <div className="hero">
        <div className="f">
          {next ? (
            <>
              <span className="tag" style={{ ['--k' as string]: itemColor(next), color: 'inherit' }}>
                Next up · {relDay(next.date)}
                {next.time && ` at ${next.time}`}
              </span>
              <h2>{next.title}</h2>
              <p>{[next.where, next.who].filter(Boolean).join(' · ')}</p>
            </>
          ) : (
            <h2>No events coming up</h2>
          )}
          <div className="row" style={{ marginTop: 'auto' }}>
            <button className="pri" onClick={() => setDialog({ kind: 'form', date: TODAY, type: 'event' })}>Add an event</button>
            {next && <button onClick={() => setDialog({ kind: 'item', id: next.id })}>Details</button>}
          </div>
        </div>
        <div className="stats" style={{ gridTemplateColumns: 'repeat(2,minmax(0,1fr))' }}>
          <div><small>Rest of this week</small><strong>{thisWeek.length}</strong></div>
          <div><small>Next 14 days</small><strong>{in14.length}</strong></div>
          <div style={{ gridColumn: '1/-1' }}>
            <small>Busiest day</small>
            <strong>{busiest ? shortDay(busiest[0]) : 'None'}</strong>
            {busiest && <small>{busiest[1]} {busiest[1] > 1 ? 'events' : 'event'}</small>}
          </div>
        </div>
      </div>

      <div className="toolbar">
        <h2>Next 14 days</h2>
        <span className="note" style={{ margin: 0 }}>Click an event for details or Edit to change it.</span>
      </div>
      <ul className="days">
        {in14.length === 0 && <li className="drow"><p>Nothing in the next two weeks.</p></li>}
        {days.map((k) => {
          const evs = in14.filter((i) => i.date === k);
          if (!evs.length) return null;
          return (
            <li key={k} className="drow">
              <h3>{relDay(k)}<small>{subDay(k)}</small></h3>
              <div>
                {evs.map((i) => (
                  <div key={i.id} className="ev" style={{ ['--k' as string]: itemColor(i) }}>
                    <time>{i.time || 'All day'}</time>
                    <div>
                      <h4>
                        <button className="ghost" style={{ padding: 0, minHeight: 0, textAlign: 'left' }} onClick={() => setDialog({ kind: 'item', id: i.id })}>
                          {i.title}
                        </button>
                      </h4>
                      <p>{[i.where, i.who].filter(Boolean).join(' · ')}</p>
                      {i.notes && <p>{i.notes}</p>}
                    </div>
                    <button onClick={() => setDialog({ kind: 'form', id: i.id })}>Edit</button>
                  </div>
                ))}
              </div>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
