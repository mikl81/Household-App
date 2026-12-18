import { itemColor } from '../../data/constants';
import { byDateTime, householdPeople, isFor } from '../../data/selectors';
import type { Item } from '../../data/types';
import { addDays, parseDay, range, relDay, shortDay, subDay, TODAY } from '../../lib/dates';
import { useHousehold } from '../../state/household';
import { useUi } from '../../state/ui';
import { useSetDone } from '../../state/useSetDone';

/** "today", "tomorrow", "on Friday" or "in 9 days", for use mid-sentence. */
function whenPhrase(k: string) {
  const r = relDay(k);
  if (r === 'Today' || r === 'Tomorrow' || r.startsWith('In ')) return r.toLowerCase();
  return `on ${r}`;
}

function Row({ i }: { i: Item }) {
  const { setDialog } = useUi();
  const setDone = useSetDone();
  return (
    <div className={`task${i.done ? ' done' : ''}`}>
      <input type="checkbox" checked={i.done} onChange={(e) => setDone(i.id, e.target.checked)} aria-label={`Done: ${i.title}, ${shortDay(i.date)}`} />
      <i style={{ background: itemColor(i) }} />
      <button className="t" onClick={() => setDialog({ kind: 'item', id: i.id })}>
        <span>{i.title}</span>
        <small>
          {i.who}
          {i.time && ` · ${i.time}`}
          {i.date < TODAY && ` · ${shortDay(i.date)}`}
        </small>
      </button>
      <button className="ghost" onClick={() => setDialog({ kind: 'form', id: i.id })}>Edit</button>
    </div>
  );
}

export function ChoresPage() {
  const { items, members } = useHousehold();
  const { setDialog, day, today } = useUi();
  const isToday = day === today;

  // The week and the 14-day list follow the day picked in the header; "missed" is always as of today.
  const weekStart = addDays(day, -parseDay(day).getDay());
  const weekEnd = addDays(weekStart, 6);
  const chores = items.filter((i) => i.type === 'chore');
  const week = chores.filter((i) => i.date >= weekStart && i.date <= weekEnd);
  const left = week.filter((i) => !i.done);
  const doneCount = week.length - left.length;
  const missed = chores.filter((i) => !i.done && i.date < today && i.date >= addDays(today, -14)).sort(byDateTime);
  const next = chores.filter((i) => !i.done && i.date >= day).sort(byDateTime)[0];
  const people = householdPeople(members, week);

  return (
    <section>
      <div className="hero">
        <div className="f">
          <h2>{left.length ? `${left.length} chore${left.length > 1 ? 's' : ''} left ${isToday ? 'this' : 'that'} week` : `Every chore is done ${isToday ? 'this' : 'that'} week`}</h2>
          <p>
            {doneCount} of {week.length} done
            {next && ` · next: ${next.title}, ${whenPhrase(next.date)}${next.time ? ` at ${next.time}` : ''} (${next.who})`}
          </p>
          <div className="prog"><i style={{ width: `${week.length ? (doneCount / week.length) * 100 : 0}%` }} /></div>
          <div className="row" style={{ marginTop: 'auto' }}>
            <button className="pri" onClick={() => setDialog({ kind: 'form', date: day, type: 'chore' })}>Add a chore</button>
          </div>
        </div>
        <div className="side">
          <h3>This week by person</h3>
          {!people.length && <p className="note" style={{ margin: 0 }}>Add the people in your household in Settings to see chores by person.</p>}
          {people.map((p) => {
            const mine = week.filter((i) => isFor(i, p));
            const d = mine.filter((i) => i.done).length;
            return (
              <div key={p} className="who">
                <span>{p}</span>
                <div className="prog"><i style={{ width: `${mine.length ? (d / mine.length) * 100 : 0}%` }} /></div>
                <b>{d}/{mine.length}</b>
              </div>
            );
          })}
          <p className="note" style={{ margin: 0 }}>Checking a chore off here crosses it out on the calendar too.</p>
        </div>
      </div>

      {missed.length > 0 && (
        <>
          <div className="toolbar"><h2>Missed</h2></div>
          <ul className="days">
            <li className="drow">
              <h3>Past two weeks<small>{missed.length} not checked off</small></h3>
              <div>{missed.map((i) => <Row key={i.id} i={i} />)}</div>
            </li>
          </ul>
        </>
      )}

      <div className="toolbar"><h2>Next 14 days</h2></div>
      <ul className="days">
        {range(day, 14).map((k) => {
          const c = chores.filter((i) => i.date === k).sort(byDateTime);
          if (!c.length) return null;
          return (
            <li key={k} className="drow">
              <h3>{relDay(k, today)}<small>{subDay(k)}</small></h3>
              <div>{c.map((i) => <Row key={i.id} i={i} />)}</div>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
