import { ChoreIcon, pictureOf } from '../../components/ChoreIcon';
import { Avatar } from '../../components/People';
import { Glyph, statusOf } from '../../components/Status';
import { TypeIcon } from '../../components/TypeIcon';
import { isCheckable, TYPE_ORDER, TYPES } from '../../data/constants';
import { splitWho } from '../../data/selectors';
import type { Item } from '../../data/types';
import { hm, parseDay, relDay, shortDay } from '../../lib/dates';
import { money2 } from '../../lib/money';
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
      <summary>From Google Calendar, sorted as {item.type === 'event' ? 'an event' : item.type === 'errand' ? 'an errand' : `a ${item.type}`}. Change it</summary>
      <fieldset className="typepick">
        <legend className="sr-only">What is it?</legend>
        {TYPE_ORDER.map((t) => (
          <label key={t} style={{ ['--k' as string]: TYPES[t].color }}>
            <input
              type="radio"
              name="kind"
              checked={item.type === t}
              onChange={async () => {
                // A new bill usually needs an amount next, so the form follows.
                if ((await updateItem(item.id, { type: t }, !!item.series)) && t === 'bill') setDialog({ kind: 'form', id: item.id });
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

/** One item, led by its answer: what kind, whose, and whether it is done, late or paid. */
export function ItemDialog({ id }: { id: string }) {
  const { items } = useHousehold();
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
  const checkable = isCheckable(i) || bill;
  const status = statusOf(i, today, hm(now));
  const people = bill ? [] : splitWho(i.who);
  const year = parseDay(i.date).getFullYear();
  const date = parseDay(i.date).toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric', ...(year !== now.getFullYear() ? { year: 'numeric' } : {}) });
  const rel = relDay(i.date, today);
  const rows = (
    [
      ['When', `${/^(Today|Tomorrow|Yesterday)$/.test(rel) || rel.endsWith('ago') ? `${rel} · ` : ''}${date}${i.time ? ` · ${i.time}` : ''}`],
      ['Repeats', i.repeats ?? ''],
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
        {bill && (i.amount != null ? (
          <span className="iamount">{money2(i.amount)}</span>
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

      {checkable && !i.done && (
        <label className="itick">
          <input type="checkbox" checked={false} onChange={() => setDone(i.id, true)} />
          <span>{bill ? `Mark as paid` : 'Tick off as done'}</span>
        </label>
      )}

      <div className="row iactions">
        <button onClick={() => setDialog({ kind: 'form', id: i.id })}>Edit</button>
        <button onClick={() => setDialog({ kind: 'day', date: i.date })}>Whole day, {shortDay(i.date).split(',')[0]}</button>
        {checkable && i.done && (
          <button className="ghost undo" onClick={() => setDone(i.id, false)}>
            {bill ? 'Not paid after all' : 'Not done after all'}
          </button>
        )}
      </div>
      {i.source && <Kind key={i.id} item={i} />}
      {bill && !i.done && <p className="note">Marking a bill paid doesn't add spending. Its payment shows up when you upload a statement or add it in Budget.</p>}
    </div>
  );
}

