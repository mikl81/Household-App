import { TypeIcon } from '../../components/TypeIcon';
import { isCheckable, TYPES } from '../../data/constants';
import { initials } from '../../data/selectors';
import type { Item } from '../../data/types';
import { hm, parseDay, relDay, shortDay, to24, type DayKey } from '../../lib/dates';
import { money2 } from '../../lib/money';
import { useHousehold } from '../../state/household';
import { useUi } from '../../state/ui';
import { useSetDone } from '../../state/useSetDone';

type Tone = 'ok' | 'warn' | 'bad' | 'plain';
type Glyph = 'check' | 'alert' | 'clock' | 'cal';

const GLYPHS: Record<Glyph, string[]> = {
  check: ['M12 3.5a8.5 8.5 0 1 1 0 17 8.5 8.5 0 0 1 0-17z', 'm8.3 12.2 2.6 2.6 4.9-5.4'],
  alert: ['M12 3.5 21 19.5H3z', 'M12 10v4', 'M12 16.8v.2'],
  clock: ['M12 3.5a8.5 8.5 0 1 1 0 17 8.5 8.5 0 0 1 0-17z', 'M12 7.5V12l3 2'],
  cal: ['M4 6.5h16v13.5H4z', 'M4 10.5h16', 'M8.5 3.5v4', 'M15.5 3.5v4'],
};

const plural = (n: number, w: string) => `${n} ${w}${n === 1 ? '' : 's'}`;
const daysBetween = (a: DayKey, b: DayKey) => Math.round((parseDay(b).getTime() - parseDay(a).getTime()) / 864e5);

/** The one answer the card leads with: done, late, due or coming up, always as a word and an icon. */
function statusOf(i: Item, today: DayKey, nowHm: string): { tone: Tone; glyph: Glyph; text: string } {
  const away = daysBetween(today, i.date);
  if (i.type === 'bill') {
    if (i.done) return { tone: 'ok', glyph: 'check', text: 'Paid' };
    if (away < 0) return { tone: 'bad', glyph: 'alert', text: `Past due by ${plural(-away, 'day')}` };
    if (away === 0) return { tone: 'warn', glyph: 'clock', text: 'Due today' };
    if (away === 1) return { tone: 'warn', glyph: 'clock', text: 'Due tomorrow' };
    return { tone: 'plain', glyph: 'cal', text: `Due in ${plural(away, 'day')}` };
  }
  if (isCheckable(i)) {
    if (i.done) return { tone: 'ok', glyph: 'check', text: 'Done' };
    if (away < 0) return { tone: 'bad', glyph: 'alert', text: `Not done, ${plural(-away, 'day')} late` };
    if (away === 0) {
      const t = to24(i.time);
      return t && t < nowHm ? { tone: 'warn', glyph: 'clock', text: 'Late today' } : { tone: 'warn', glyph: 'clock', text: 'To do today' };
    }
    return { tone: 'plain', glyph: 'cal', text: away === 1 ? 'To do tomorrow' : `To do in ${plural(away, 'day')}` };
  }
  if (away < 0) return { tone: 'plain', glyph: 'check', text: 'Already happened' };
  if (away === 0) return { tone: 'plain', glyph: 'cal', text: i.time ? `Today at ${i.time}` : 'Today' };
  return { tone: 'plain', glyph: 'cal', text: relDay(i.date, today) };
}

function Glyph({ g, size = 20 }: { g: Glyph; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {GLYPHS[g].map((d) => (
        <path key={d} d={d} />
      ))}
    </svg>
  );
}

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

/** One item, led by its answer: what kind, whose, and whether it is done, late or paid. */
export function ItemDialog({ id }: { id: number }) {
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
  const people = bill ? [] : i.who.split(/\s*,\s*/).map((p) => p.trim()).filter(Boolean);
  const year = parseDay(i.date).getFullYear();
  const date = parseDay(i.date).toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric', ...(year !== now.getFullYear() ? { year: 'numeric' } : {}) });
  const rel = relDay(i.date, today);
  const rows = (
    [
      ['When', `${/^(Today|Tomorrow|Yesterday)$/.test(rel) || rel.endsWith('ago') ? `${rel} · ` : ''}${date}${i.time ? ` · ${i.time}` : ''}`],
      ['Category', bill ? (i.category ?? '') : ''],
      ['Where', bill ? '' : i.where],
      ['Notes', i.notes],
    ] as [string, string][]
  ).filter((r) => r[1]);

  return (
    <div className="icard">
      <div className="ihead">
        <span className="tag itype" style={{ ['--k' as string]: TYPES[i.type].color }}>
          <TypeIcon type={i.type} size={20} />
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
        {bill && i.amount != null && <span className="iamount">{money2(i.amount)}</span>}
      </div>

      {people.length > 0 && (
        <ul className="ipeople" aria-label="Who">
          {people.map((p) => (
            <li key={p}>
              <span className="avatar" aria-hidden="true">{initials(p)}</span>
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
      {bill && !i.done && <p className="note">Marking a bill paid doesn't add spending. Its payment shows up when you upload a statement or add it in Budget.</p>}
    </div>
  );
}

