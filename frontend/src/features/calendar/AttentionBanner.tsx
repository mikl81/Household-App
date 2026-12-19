import { Glyph } from '../../components/Status';
import { TypeIcon } from '../../components/TypeIcon';
import { TYPES } from '../../data/constants';
import { relDay, shortDay } from '../../lib/dates';
import { useUi } from '../../state/ui';
import { reasonFor, type Attention } from '../../state/useAttention';
import { keepFocus } from '../../state/useHeldTicks';
import { useSetDone } from '../../state/useSetDone';

/** What the number on the Calendar tab is counting, each thing ready to tick off or open. Gone once nothing is counted. */
export function AttentionBanner({ attention }: { attention: Attention }) {
  const { today, setDialog } = useUi();
  const setDone = useSetDone();
  const { flags } = attention;
  if (!flags.length) return null;

  const overdue = flags.filter((f) => f.reason === 'Overdue').length;
  const late = flags.length - overdue;
  const head = [overdue && `${overdue} thing${overdue > 1 ? 's' : ''} overdue`, late && `${late} running late`].filter(Boolean).join(', ');

  return (
    <div className="attn" role="group" aria-labelledby="attn-head">
      <h3 id="attn-head"><Glyph g="alert" size={24} />{head}</h3>
      <ul>
        {flags.map(({ item: i }) => {
          const when = i.date === today ? `Today, ${i.time}` : `${shortDay(i.date)} (${relDay(i.date, today).toLowerCase()})`;
          return (
            <li key={i.id} ref={keepFocus} style={{ ['--k' as string]: i.color ?? TYPES[i.type].color }}>
              <label className="mcheck">
                <input type="checkbox" checked={i.done} onChange={(e) => setDone(i.id, e.target.checked)} aria-label={`Done: ${i.title}`} />
              </label>
              <button onClick={() => setDialog({ kind: 'item', id: i.id })} aria-label={`Open ${i.title}, ${TYPES[i.type].name}, ${reasonFor(attention, i.id)}, ${when}`}>
                <span className="pic"><TypeIcon type={i.type} size={22} /></span>
                <span className="atext">
                  <b>{i.title}</b>
                  <small>{[TYPES[i.type].name, when, i.who].filter(Boolean).join(' · ')}</small>
                </span>
                <span className="aopen" aria-hidden="true">Open</span>
              </button>
            </li>
          );
        })}
      </ul>
      <p>Tick it once it's done, or open it to move it to another day.</p>
    </div>
  );
}

/** The red mark on a calendar item that is in the tab's count, drawn like the number on the tab. */
export function AttentionMark() {
  return (
    <span className="amark" aria-hidden="true">
      <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="4.5" strokeLinecap="round">
        <path d="M12 4v9M12 19.8v.2" />
      </svg>
    </span>
  );
}
