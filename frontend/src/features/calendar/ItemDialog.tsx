import { useState } from 'react';
import { ChoreIcon, pictureOf } from '../../components/ChoreIcon';
import { Avatar } from '../../components/People';
import { Glyph, statusOf } from '../../components/Status';
import { TypeIcon } from '../../components/TypeIcon';
import { doneWord, isCheckable, TYPE_ORDER, TYPES } from '../../data/constants';
import { arrivalDay, payFound, splitWho } from '../../data/selectors';
import type { Item } from '../../data/types';
import { hm, parseDay, relDay, shortDay } from '../../lib/dates';
import { money2, parseCents } from '../../lib/money';
import { useHousehold } from '../../state/household';
import { useUi } from '../../state/ui';
import { useSetDone } from '../../state/useSetDone';

function CloseX() {
  const { setDialog } = useUi();
  return (
    <button className="xclose" aria-label="Close" onClick={() => setDialog(null)}>
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" aria-hidden="true">
        <path d="M6 6l12 12M18 6 6 18" />
      </svg>
    </button>
  );
}

/** For an imported item: which kind it was sorted into, and a quick way to correct it. */
function Kind({ item }: { item: Item }) {
  const { updateItem } = useHousehold();
  const { setDialog } = useUi();
  return (
    <details className="kind">
      <summary>From Google Calendar, sorted as {item.type === 'event' ? 'an event' : item.type === 'errand' ? 'an errand' : item.type === 'income' ? 'income' : `a ${item.type}`}. Change it</summary>
      <fieldset className="typepick">
        <legend className="sr-only">What is it?</legend>
        {TYPE_ORDER.map((t) => (
          <label key={t} style={{ ['--k' as string]: TYPES[t].color }}>
            <input
              type="radio"
              name="kind"
              checked={item.type === t}
              onChange={async () => {
                // New bills and income usually need an amount next, so the form follows.
                const asks = t === 'bill' || (t === 'income' && item.amount == null);
                if ((await updateItem(item.id, { type: t }, !!item.series)) && asks) setDialog({ kind: 'form', id: item.id });
              }}
            />
            <TypeIcon type={t} size={20} />
            {t === 'bill' ? 'Bill' : TYPES[t].name}
          </label>
        ))}
      </fieldset>
      <p className="note">{item.series ? 'The later dates change too. ' : ''}Others from Google with the same title follow within a few minutes.</p>
    </details>
  );
}

/** Marks income as received, for the amount that really arrived. */
function Receive({ item }: { item: Item }) {
  const { items, transactions } = useHousehold();
  const { today } = useUi();
  const setDone = useSetDone();
  const [text, setText] = useState(item.amount == null ? '' : (item.amount / 100).toFixed(2));
  // Pay that is late may have come on another day than expected.
  const late = item.date < today;
  const [day, setDay] = useState(() => arrivalDay(item, today));
  const date = late && day && day <= today ? day : undefined;
  const ready = !late || !!date;
  const cents = parseCents(text);
  const amount = cents !== null && cents > 0 ? cents : undefined;
  const { same, close } = payFound(item, amount, items, transactions, today, date);
  return (
    <form
      className="receive"
      onSubmit={(e) => {
        e.preventDefault();
        if (amount && ready && !close) setDone(item.id, true, { amount, date });
      }}
    >
      <label>
        Amount received
        <span className="money-in">
          <span aria-hidden="true">$</span>
          <input value={text} onChange={(e) => setText(e.target.value)} inputMode="decimal" placeholder="0.00" />
        </span>
      </label>
      {late && (
        <label>
          Day it arrived
          <input type="date" value={day} max={today} onChange={(e) => setDay(e.target.value)} />
        </label>
      )}
      {close && amount ? (
        <div className="payask" role="group" aria-label="Is this the same pay?">
          <p>The Budget already has <b>{money2(close.amount)}</b> of income on {shortDay(close.date)}: {close.description}. Is that this pay?</p>
          <div className="row">
            <button type="button" className="pri" onClick={() => setDone(item.id, true, { transaction: close.id })}>Yes, use it</button>
            <button type="button" onClick={() => setDone(item.id, true, { amount, date, separate: true })} disabled={!ready}>No, add {money2(amount)}</button>
          </div>
        </div>
      ) : (
        <>
          <button className="pri" disabled={!amount || !ready}>Mark as received</button>
          <p className="note">{same ? `The Budget already has this on ${shortDay(same.date)}, so it won't be added again.` : 'This adds it to the Budget as income.'}</p>
        </>
      )}
    </form>
  );
}

/** One item, led by its answer: what kind, whose, and whether it is done, late or paid. */
export function ItemDialog({ id }: { id: string }) {
  const { items, transactions } = useHousehold();
  const { setDialog, today, now } = useUi();
  const setDone = useSetDone();
  const i = items.find((x) => x.id === id);

  if (!i) {
    return (
      <div className="icard">
        <div className="ihead">
          <span />
          <CloseX />
        </div>
        <h2 tabIndex={-1} data-autofocus>
          This item is gone
        </h2>
        <p>It was deleted, here or on another device. If you just deleted it, the Undo button in the message at the bottom of the screen brings it back for a few seconds.</p>
        <div className="row">
          <button className="pri" onClick={() => setDialog(null)}>Close</button>
        </div>
      </div>
    );
  }

  const bill = i.type === 'bill';
  const income = i.type === 'income';
  const checkable = isCheckable(i) || bill;
  const tx = transactions.find((t) => t.id === i.transaction);
  const status = statusOf(i, today, hm(now));
  const people = bill ? [] : splitWho(i.who);
  const year = parseDay(i.date).getFullYear();
  const date = parseDay(i.date).toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric', ...(year !== now.getFullYear() ? { year: 'numeric' } : {}) });
  const rel = relDay(i.date, today);
  const rows = (
    [
      ['When', `${/^(Today|Tomorrow|Yesterday)$/.test(rel) || rel.endsWith('ago') ? `${rel} · ` : ''}${date}${i.time ? ` · ${i.time}` : ''}`],
      ['Repeats', i.repeats ?? ''],
      ['Expected', i.received != null && i.amount != null && i.received !== i.amount ? money2(i.amount) : ''],
      ['In the Budget', !income || !i.done ? '' : tx ? `Yes, on ${shortDay(tx.date)}` : i.transaction ? 'Yes' : 'No'],
      ['Category', bill ? (i.category ?? '') : ''],
      ['Where', bill ? '' : i.where],
      ['Notes', i.notes],
    ] as [string, string][]
  ).filter((r) => r[1]);

  return (
    <div className="icard">
      <div className="ihead">
        <span className="tag itype" style={{ ['--k' as string]: TYPES[i.type].color }}>
          {i.type === 'chore' ? <ChoreIcon picture={pictureOf(i)} size={26} /> : <TypeIcon type={i.type} size={20} />}
          {bill ? 'Bill' : TYPES[i.type].name}
        </span>
        <CloseX />
      </div>
      <h2 tabIndex={-1} data-autofocus className={i.done ? 'isdone' : ''}>
        {i.title}
      </h2>
      <div className="istat">
        <span className={`spill ${status.tone}`} role="status">
          <Glyph g={status.glyph} />
          {status.text}
        </span>
        {(bill || (income && (i.amount != null || i.done))) && (i.amount != null ? (
          <span className="iamount">{money2(i.received ?? i.amount)}</span>
        ) : (
          <button onClick={() => setDialog({ kind: 'form', id: i.id })}>Add the amount</button>
        ))}
      </div>

      {people.length > 0 && (
        <ul className="ipeople" aria-label="Who">
          {people.map((p) => (
            <li key={p}>
              <Avatar name={p} />
              {p}
            </li>
          ))}
        </ul>
      )}

      {rows.length > 0 && (
        <dl className="idl">
          {rows.map(([k, v]) => (
            <div key={k} style={{ display: 'contents' }}>
              <dt>{k}</dt>
              <dd>{v}</dd>
            </div>
          ))}
        </dl>
      )}

      {income && !i.done && <Receive key={`${i.id} ${i.amount}`} item={i} />}
      {checkable && !i.done && (
        <label className="itick">
          <input type="checkbox" checked={false} onChange={() => setDone(i.id, true)} />
          <span>{bill ? `Mark as paid` : 'Tick off as done'}</span>
        </label>
      )}

      <div className="row iactions">
        <button onClick={() => setDialog({ kind: 'form', id: i.id })}>Edit</button>
        <button onClick={() => setDialog({ kind: 'day', date: i.date })}>Whole day, {shortDay(i.date).split(',')[0]}</button>
        {(checkable || income) && i.done && (
          <button className="ghost undo" onClick={() => setDone(i.id, false)}>
            {`Not ${doneWord(i.type)} after all`}
          </button>
        )}
      </div>
      {i.source && <Kind key={i.id} item={i} />}
      {bill && !i.done && <p className="note">Marking a bill paid doesn't add spending. Its payment shows up when you upload a statement or add it in Budget.</p>}
    </div>
  );
}

