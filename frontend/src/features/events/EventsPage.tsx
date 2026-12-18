import { itemColor, TYPES } from '../../data/constants';
import { byDateTime } from '../../data/selectors';
import type { Item } from '../../data/types';
import { addDays, fmtDay, parseDay, range, relDay, shortDay, subDay } from '../../lib/dates';
import { useHousehold } from '../../state/household';
import { useUi } from '../../state/ui';

const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`;

export function EventsPage() {
  const { items } = useHousehold();
  const { setDialog, day, today } = useUi();
  const rel = relDay(day, today);
  const dayLabel = /^(Today|Tomorrow|Yesterday)$/.test(rel) ? rel : parseDay(day).toLocaleDateString('en-US', { weekday: 'long' });

  // The overview: everything on the chosen day. Events lead; the rest is summed up in one line.
  const onDay = items.filter((i) => i.date === day).sort(byDateTime);
  const dayEvents = onDay.filter((i) => i.type === 'event');
  const others = onDay.filter((i) => i.type !== 'event');
  const othersLeft = others.filter((i) => !i.done);
  const otherCounts = (['task', 'errand', 'chore', 'bill'] as const)
    .map((t) => [t, othersLeft.filter((i) => i.type === t).length] as const)
    .filter(([, n]) => n > 0)
    .map(([t, n]) => (t === 'bill' ? plural(n, 'bill due') : plural(n, TYPES[t].name.toLowerCase())));

  // What follows the chosen day, so the list doesn't repeat the overview.
  const days = range(addDays(day, 1), 14);
  const weekEnd = addDays(day, 6 - parseDay(day).getDay());
  const upcoming = items.filter((i) => i.type === 'event' && i.date > day && i.date <= days[13]).sort(byDateTime);
  const restOfWeek = upcoming.filter((i) => i.date <= weekEnd);
  const perDay = new Map<string, number>();
  upcoming.forEach((i) => perDay.set(i.date, (perDay.get(i.date) ?? 0) + 1));
  const busiest = [...perDay.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))[0];

  return (
    <section className="evpage">
      <div className="hero">
        <div className="f">
          <span className="tag" style={{ color: 'inherit', ['--k' as string]: 'var(--fieldink)' }}>
            {dayLabel} · {fmtDay(day)}
          </span>
          <h2>{dayEvents.length ? plural(dayEvents.length, 'event') : 'No events'}</h2>
          {dayEvents.length > 0 && (
            <ul className="dayov">
              {dayEvents.map((i) => (
                <li key={i.id} style={{ ['--k' as string]: itemColor(i) }}>
                  <button onClick={() => setDialog({ kind: 'item', id: i.id })}>
                    <time>{i.time || 'All day'}</time>
                    <span>
                      <b>{i.title}</b>
                      {(i.where || i.who) && <small>{[i.where, i.who].filter(Boolean).join(' · ')}</small>}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
          <p>{otherCounts.length ? `Also ${rel === 'Today' ? 'today' : 'on this day'}: ${otherCounts.join(', ')}.` : 'Nothing else to do.'}</p>
          <div className="row" style={{ marginTop: 'auto' }}>
            <button className="pri" onClick={() => setDialog({ kind: 'form', date: day, type: 'event' })}>Add an event</button>
            <button onClick={() => setDialog({ kind: 'day', date: day })}>See the whole day</button>
          </div>
        </div>
        <div className="stats" style={{ gridTemplateColumns: 'repeat(2,minmax(0,1fr))' }}>
          <div><small>Rest of the week</small><strong>{restOfWeek.length}</strong></div>
          <div><small>Next 14 days</small><strong>{upcoming.length}</strong></div>
          <div style={{ gridColumn: '1/-1' }}>
            <small>Busiest day ahead</small>
            <strong>{busiest ? shortDay(busiest[0]) : 'None'}</strong>
            {busiest && <small>{plural(busiest[1], 'event')}</small>}
          </div>
        </div>
      </div>

      <div className="toolbar">
        <h2>Next 14 days</h2>
        <span className="note" style={{ margin: 0 }}>Tap an event for details or Edit to change it.</span>
      </div>
      <ul className="days scrollsec" tabIndex={0} aria-label="Events in the next 14 days">
        {upcoming.length === 0 && <li className="drow"><p>Nothing in the next two weeks.</p></li>}
        {days.map((k) => {
          const evs = upcoming.filter((i) => i.date === k);
          if (!evs.length) return null;
          return (
            <li key={k} className="drow">
              <h3>{relDay(k, today)}<small>{subDay(k)}</small></h3>
              <div>{evs.map((i) => <EventRow key={i.id} i={i} />)}</div>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

function EventRow({ i }: { i: Item }) {
  const { setDialog } = useUi();
  return (
    <div className="ev" style={{ ['--k' as string]: itemColor(i) }}>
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
  );
}
