import { useState } from 'react';
import { ChoreIcon, pictureOf } from '../../components/ChoreIcon';
import { Avatar, People } from '../../components/People';
import { Glyph, isLate, StatusPill, statusOf } from '../../components/Status';
import { itemColor } from '../../data/constants';
import { byDateTime, householdPeople, isFor, OVERDUE_CHORE_DAYS, splitWho } from '../../data/selectors';
import type { Item } from '../../data/types';
import { addDays, dayHead, hm, monthDay, range, relDay, shortDay, spanTitle, weekStartOf, type DayKey } from '../../lib/dates';
import { useHousehold } from '../../state/household';
import { useUi } from '../../state/ui';
import { keepFocus, useHeldTicks } from '../../state/useHeldTicks';

/** The tile for chores with no name on them. */
const ANYONE = 'Anyone';

/** "today", "tomorrow", "on Friday" or "in 9 days", for use mid-sentence. */
function whenPhrase(k: DayKey, today: DayKey) {
  const r = relDay(k, today);
  return r === 'Today' || r === 'Tomorrow' || r.startsWith('In ') ? r.toLowerCase() : `on ${r}`;
}

interface RowProps {
  i: Item;
  tick: (id: number, done: boolean) => void;
  /** The chosen day's chores are drawn larger. */
  big?: boolean;
  /** Says which day it was for, when the list isn't grouped by day. */
  dated?: boolean;
}

function ChoreRow({ i, tick, big, dated }: RowProps) {
  const { setDialog, today, now } = useUi();
  const early = i.date > today && !i.done;
  const boxId = `chore-${i.id}`;
  return (
    <div ref={keepFocus} className={`chore${big ? ' big' : ''}${i.done ? ' done' : ''}`} style={{ ['--k' as string]: itemColor(i) }}>
      {!early && (
        <label className="mcheck">
          <input id={boxId} type="checkbox" checked={i.done} onChange={(e) => tick(i.id, e.target.checked)} aria-label={`Done: ${i.title}, ${shortDay(i.date)}`} />
        </label>
      )}
      <button className="cbody" onClick={() => setDialog({ kind: 'item', id: i.id })}>
        <span className="pic"><ChoreIcon picture={pictureOf(i)} size={big ? 34 : 28} /></span>
        <span className="ctext">
          <b>{i.title}</b>
          <span className="cmeta">
            <People who={i.who} anyone />
            {(i.time || dated) && <small>{[dated && shortDay(i.date), i.time].filter(Boolean).join(', ')}</small>}
          </span>
        </span>
        {!i.done && i.date < today && !dated && <StatusPill small status={{ tone: 'bad', glyph: 'alert', text: 'Missed' }} />}
        {isLate(i, today, hm(now)) && <StatusPill small status={statusOf(i, today, hm(now))} />}
      </button>
      {early && (
        <button
          className="early"
          aria-label={`Do early: ${i.title}, ${shortDay(i.date)}`}
          onClick={() => {
            tick(i.id, true);
            requestAnimationFrame(() => document.getElementById(boxId)?.focus());
          }}
        >
          Do early
        </button>
      )}
    </div>
  );
}

export function ChoresPage() {
  const { items, members } = useHousehold();
  const { setDialog, day, today } = useUi();
  const { held, tick } = useHeldTicks();
  const [picked, setPicked] = useState<string | null>(null);
  const [span, setSpan] = useState(7);

  // The week and the lists follow the day picked in the header; "missed" is always as of today.
  const weekStart = weekStartOf(day);
  const weekEnd = addDays(weekStart, 6);
  const thisWeek = weekStart === weekStartOf(today);
  const weekName = thisWeek ? 'this week' : `the week of ${monthDay(weekStart)}`;
  const inWeek = thisWeek ? 'this week' : `in ${weekName}`;

  const all = items.filter((i) => i.type === 'chore').sort(byDateTime);
  const allWeek = all.filter((i) => i.date >= weekStart && i.date <= weekEnd);
  const belongsTo = (i: Item, p: string) => (p === ANYONE ? !splitWho(i.who).length : isFor(i, p));
  const people = [...householdPeople(members, allWeek), ...(allWeek.some((i) => belongsTo(i, ANYONE)) ? [ANYONE] : [])];
  const person = picked && people.includes(picked) ? picked : null;
  const chores = person ? all.filter((i) => belongsTo(i, person)) : all;

  const week = chores.filter((i) => i.date >= weekStart && i.date <= weekEnd);
  const left = week.filter((i) => !i.done).length;
  const doneCount = week.length - left;
  const from = day > today ? day : today;
  const next = weekEnd < today ? undefined : chores.find((i) => !i.done && i.date >= from);

  const onDay = chores.filter((i) => i.date === day);
  const head = dayHead(day, today);
  const days = range(addDays(day, 1), span);
  const later = chores.filter((i) => i.date > day && i.date <= addDays(day, 14));
  const shownLater = later.filter((i) => i.date <= days[span - 1]);
  const missed = chores.filter(
    (i) => (!i.done || held.has(i.id)) && i.date < today && i.date >= addDays(today, -OVERDUE_CHORE_DAYS) && (i.date < day || i.date > days[span - 1]),
  );

  const whose = person && person !== ANYONE ? ` for ${person}` : person ? ' for anyone to do' : '';
  const add = () => setDialog({ kind: 'form', date: day, type: 'chore' });

  return (
    <section>
      <div className="hero">
        <div className="f">
          <h2>
            {!week.length
              ? `No chores${whose} ${inWeek}`
              : left
                ? `${left} chore${left > 1 ? 's' : ''} left${whose} ${inWeek}`
                : `Every chore${whose} is done ${inWeek}`}
          </h2>
          {week.length > 0 && (
            <>
              <p>{doneCount} of {week.length} done</p>
              <Progress done={doneCount} of={week.length} label={`Chores done${whose} ${inWeek}`} />
            </>
          )}
          {next && (
            <p>
              Next: {next.title}, {whenPhrase(next.date, today)}
              {next.time && ` at ${next.time}`}
              {next.who && ` (${next.who})`}
            </p>
          )}
          <div className="row" style={{ marginTop: 'auto' }}>
            <button className="pri" onClick={add}>Add a chore</button>
          </div>
        </div>
        <div className="side">
          <h3>Who's doing what</h3>
          {people.length ? (
            <p className="note" style={{ margin: 0 }}>Tap a name to see only their chores.</p>
          ) : (
            <p className="note" style={{ margin: 0 }}>Add the people in your household in Settings to see chores by person.</p>
          )}
          <div className="ptiles">
            {people.map((p) => {
              const mine = allWeek.filter((i) => belongsTo(i, p));
              const d = mine.filter((i) => i.done).length;
              const finished = mine.length > 0 && d === mine.length;
              return (
                <button key={p} className="ptile" aria-pressed={person === p} onClick={() => setPicked(person === p ? null : p)}>
                  <Avatar name={p === ANYONE ? '' : p} />
                  <b>{p}</b>
                  <span className={finished ? 'fin' : ''}>
                    {finished && <Glyph g="check" size={18} />}
                    {!mine.length ? 'No chores' : finished ? 'All done' : `${d} of ${mine.length} done`}
                  </span>
                  <span className="prog" aria-hidden="true"><i style={{ width: `${mine.length ? (d / mine.length) * 100 : 0}%` }} /></span>
                </button>
              );
            })}
          </div>
        </div>
      </div>

      {person && (
        <div className="filtered" role="status">
          <span>{person === ANYONE ? 'Showing chores anyone can do' : `Showing ${person}'s chores`}</span>
          <button onClick={() => setPicked(null)}>Show everyone</button>
        </div>
      )}

      <div className="dayblock" data-list>
        <h2 tabIndex={-1}>{head.main}{head.sub && <small>{head.sub}</small>}</h2>
        {onDay.length ? (
          onDay.map((i) => <ChoreRow key={i.id} i={i} tick={tick} big />)
        ) : (
          <div className="empty">
            <p>No chores{whose} on this day.</p>
            <button onClick={add}>Add a chore</button>
          </div>
        )}
      </div>

      {missed.length > 0 && (
        <div data-list>
          <div className="toolbar">
            <h2 tabIndex={-1}>Missed</h2>
            <span className="note" style={{ margin: 0 }}>From the past two weeks. Tick one when it's done.</span>
          </div>
          <div className="clist">{missed.map((i) => <ChoreRow key={i.id} i={i} tick={tick} dated />)}</div>
        </div>
      )}

      <div className="toolbar"><h2>{spanTitle(day, today, span)}</h2></div>
      {shownLater.length ? (
        <ul className="days">
          {days.map((k) => {
            const c = shownLater.filter((i) => i.date === k);
            if (!c.length) return null;
            const h = dayHead(k, today);
            return (
              <li key={k} className="drow">
                <h3>{h.main}{h.sub && <small>{h.sub}</small>}</h3>
                <div>{c.map((i) => <ChoreRow key={i.id} i={i} tick={tick} />)}</div>
              </li>
            );
          })}
        </ul>
      ) : (
        <p className="nothing">No chores{whose} planned.</p>
      )}
      {(span === 14 || later.length > shownLater.length) && (
        <div className="row" style={{ marginBottom: 24 }}>
          <button onClick={() => setSpan(span === 7 ? 14 : 7)}>{span === 7 ? `Show the week after (${later.length - shownLater.length})` : 'Show 7 days'}</button>
        </div>
      )}
    </section>
  );
}

function Progress({ done, of, label }: { done: number; of: number; label: string }) {
  return (
    <div className="prog" role="progressbar" aria-label={label} aria-valuemin={0} aria-valuemax={of} aria-valuenow={done} aria-valuetext={`${done} of ${of}`}>
      <i style={{ width: `${(done / of) * 100}%` }} />
    </div>
  );
}
