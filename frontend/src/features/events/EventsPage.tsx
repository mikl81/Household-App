import { People } from '../../components/People';
import { StatusPill } from '../../components/Status';
import { TypeIcon } from '../../components/TypeIcon';
import { itemColor, TYPES } from '../../data/constants';
import { byDateTime } from '../../data/selectors';
import type { Item } from '../../data/types';
import { addDays, dayHead, fmtDay, hm, nearDay, range, shortDay, spanTitle, to24, weekStartOf } from '../../lib/dates';
import { useHousehold } from '../../state/household';
import { useUi } from '../../state/ui';
import { reasonFor, useAttention } from '../../state/useAttention';

const SPAN = 14;
const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`;

export function EventsPage() {
  const { items } = useHousehold();
  const { setDialog, day, today, now } = useUi();
  const near = nearDay(day, today);
  const past = day < today;
  const add = () => setDialog({ kind: 'form', date: day, type: 'event' });

  // The overview: everything on the chosen day. Events lead; the rest is summed up by kind.
  const onDay = items.filter((i) => i.date === day).sort(byDateTime);
  const dayEvents = onDay.filter((i) => i.type === 'event');
  const others = onDay.filter((i) => i.type !== 'event');
  const counts = (['task', 'errand', 'chore', 'bill', 'income'] as const)
    .map((t) => [t, others.filter((i) => i.type === t && !i.done).length] as const)
    .filter(([, n]) => n > 0);

  // What follows the chosen day, so the list doesn't repeat the overview.
  const events = items.filter((i) => i.type === 'event').sort(byDateTime);
  const days = range(addDays(day, 1), SPAN);
  const upcoming = events.filter((i) => i.date > day && i.date <= days[SPAN - 1]);
  const weekEnd = addDays(weekStartOf(day), 6);
  const restOfWeek = upcoming.filter((i) => i.date <= weekEnd).length;

  // The next thing to get ready for, however far off: from now, or after the chosen day if that is later.
  const nowHm = hm(now);
  const next = events.find((i) => (day > today ? i.date > day : i.date > today || (i.date === today && to24(i.time) > nowHm)));
  const nextHead = next && dayHead(next.date, today);

  const perDay = days.map((k) => [k, upcoming.filter((i) => i.date === k).length] as const).sort((a, b) => b[1] - a[1]);
  const busiest = perDay[0][1] >= 2 && perDay[0][1] > perDay[1][1] ? perDay[0] : null;

  return (
    <section>
      <div className="hero">
        <div className="f">
          <p className="hday">{near && <b>{near}</b>}{fmtDay(day)}</p>
          <h2>{dayEvents.length ? plural(dayEvents.length, 'event') : 'No events'}</h2>
          {dayEvents.length > 0 && (
            <div className="evs">{dayEvents.map((i) => <EventCard key={i.id} i={i} />)}</div>
          )}
          {counts.length ? (
            <div className="also">
              <span>{near === 'Today' ? 'Also today:' : past ? 'Not done that day:' : 'Also that day:'}</span>
              {counts.map(([t, n]) => (
                <button key={t} onClick={() => setDialog({ kind: 'day', date: day })}>
                  <TypeIcon type={t} size={18} />
                  {t === 'bill' ? plural(n, 'bill') : t === 'income' ? `${n} income` : plural(n, TYPES[t].name.toLowerCase())}
                </button>
              ))}
            </div>
          ) : (
            <p>
              {others.length
                ? others.length === 1 ? 'The only other thing is done.' : `All ${others.length} other things are done.`
                : past ? 'Nothing else was planned.' : 'Nothing else planned.'}
            </p>
          )}
          <div className="row" style={{ marginTop: 'auto' }}>
            <button className="pri" onClick={add}>Add an event</button>
            <button onClick={() => setDialog({ kind: 'day', date: day })}>See the whole day</button>
          </div>
        </div>
        <div className="side">
          <h3>{day > today ? 'Next after this day' : 'Next up'}</h3>
          {next && nextHead ? (
            <button className="nextup" onClick={() => setDialog({ kind: 'item', id: next.id })} style={{ ['--k' as string]: itemColor(next) }}>
              <span className="pic"><TypeIcon type="event" size={26} /></span>
              <span>
                <small>{nextHead.main}{next.time && `, ${next.time}`}</small>
                <b>{next.title}</b>
                <SoonPill i={next} />
                {next.where && <small>{next.where}</small>}
                <People who={next.who} />
              </span>
            </button>
          ) : (
            <p className="note" style={{ margin: 0 }}>Nothing else is on the calendar.</p>
          )}
          <dl className="counts">
            {weekEnd > day && <div><dt>{weekEnd === addDays(day, 1) ? 'On Saturday' : 'By Saturday'}</dt><dd>{restOfWeek}</dd></div>}
            <div><dt>{day === today ? 'Next 14 days' : '14 days after'}</dt><dd>{upcoming.length}</dd></div>
            {busiest && <div><dt>Busiest day</dt><dd>{shortDay(busiest[0])}<small>{plural(busiest[1], 'event')}</small></dd></div>}
          </dl>
        </div>
      </div>

      <div className="toolbar"><h2>{spanTitle(day, today, SPAN)}</h2></div>
      {upcoming.length ? (
        <ul className="days">
          {days.map((k) => {
            const evs = upcoming.filter((i) => i.date === k);
            if (!evs.length) return null;
            const h = dayHead(k, today);
            return (
              <li key={k} className="drow">
                <h3>{h.main}{h.sub && <small>{h.sub}</small>}</h3>
                <div className="evs">{evs.map((i) => <EventCard key={i.id} i={i} />)}</div>
              </li>
            );
          })}
        </ul>
      ) : (
        <div className="empty">
          <p>No events in these two weeks.</p>
          <button onClick={add}>Add an event</button>
        </div>
      )}
    </section>
  );
}

/** Says which event the number on the Events tab is counting. */
function SoonPill({ i }: { i: Item }) {
  const reason = reasonFor(useAttention().events, i.id);
  return reason ? <StatusPill small status={{ tone: 'warn', glyph: 'clock', text: reason }} /> : null;
}

/** The whole card opens the event; editing is one tap further in. */
function EventCard({ i }: { i: Item }) {
  const { setDialog } = useUi();
  return (
    <button className={`evc${i.notes ? ' hasnotes' : ''}`} style={{ ['--k' as string]: itemColor(i) }} onClick={() => setDialog({ kind: 'item', id: i.id })}>
      <span className="pic"><TypeIcon type="event" size={24} /></span>
      <time>{i.time || 'All day'}</time>
      <span className="etext">
        <b>{i.title}</b>
        <SoonPill i={i} />
        {i.where && <small>{i.where}</small>}
        <People who={i.who} />
      </span>
      {i.notes && (
        <span className="enotes">
          <em>Notes</em>
          {i.notes}
        </span>
      )}
    </button>
  );
}
