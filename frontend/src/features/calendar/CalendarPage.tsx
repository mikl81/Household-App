import type { MouseEvent } from 'react';
import { HEAT_RAMP, heatStep, TYPE_ORDER, TYPES } from '../../data/constants';
import { initials, itemsOn, sums, txOn } from '../../data/selectors';
import type { Item } from '../../data/types';
import { TypeIcon } from '../../components/TypeIcon';
import { dayKey, fmtDay, monthKey, MONTHS, parseDay, WEEKDAYS_SHORT, weekStartOf, type DayKey } from '../../lib/dates';
import { money } from '../../lib/money';
import { PHONE, useMedia } from '../../lib/useMedia';
import { useHousehold } from '../../state/household';
import { useUi } from '../../state/ui';
import { reasonFor, useAttention, type Reason } from '../../state/useAttention';
import { AttentionBanner, AttentionMark } from './AttentionBanner';
import { WeekList } from './WeekList';

/** Spending shades sit behind the plans, so they stay light enough for text and chips on top. */
const shadeOf = (step: number) => `color-mix(in srgb, var(--c1) ${6 + step * 7}%, var(--panel))`;

const listOf = (xs: string[]) => (xs.length < 2 ? xs.join('') : `${xs.slice(0, -1).join(', ')} and ${xs[xs.length - 1]}`);

function chipLabel(i: Item, reason?: Reason) {
  const who = i.type === 'bill' ? '' : i.who;
  return [i.title, TYPES[i.type].name, i.time, who, i.done ? (i.type === 'bill' ? 'paid' : 'done') : '', reason?.toLowerCase()].filter(Boolean).join(', ');
}

export function CalendarPage() {
  const { items, transactions, members } = useHousehold();
  const { month, day, today, setDay, shadeSpending: shade, setShadeSpending, setDialog } = useUi();
  const phone = useMedia(PHONE);
  const attention = useAttention().calendar;
  const flagged = (i: Item) => reasonFor(attention, i.id);
  const y = month.getFullYear();
  const m = month.getMonth();
  const mk = monthKey(month);

  const first = new Date(y, m, 1).getDay();
  const cells = Math.ceil((first + new Date(y, m + 1, 0).getDate()) / 7) * 7;
  const days = Array.from({ length: cells }, (_, c) => dayKey(y, m, c - first + 1));
  const max = Math.max(1, ...days.filter((k) => k.startsWith(mk) && k <= today).map((k) => sums(txOn(transactions, k)).spent));

  // One tap, no waiting: "+" adds, a chip opens its item, anything else in the day opens the day.
  const onDayClick = (e: MouseEvent, k: DayKey) => {
    const target = (e.target as HTMLElement).closest<HTMLElement>('button');
    if (target?.dataset.add) return setDialog({ kind: 'form', date: k });
    if (target?.dataset.item) return setDialog({ kind: 'item', id: Number(target.dataset.item) });
    setDay(k === today ? null : k);
    setDialog({ kind: 'day', date: k });
  };

  const legend = (
    <div className="legend">
      {TYPE_ORDER.map((t) => (
        <span key={t} style={{ ['--k' as string]: TYPES[t].color }}>
          <TypeIcon type={t} size={16} />
          {TYPES[t].name}
        </span>
      ))}
      {attention.count > 0 && <span className="lattn"><AttentionMark /> Overdue or running late</span>}
      {shade && <ShadeScale max={max} />}
    </div>
  );

  return (
    <section data-list>
      <h2 className="sr-only" tabIndex={-1}>{phone ? `Week of ${fmtDay(weekStartOf(day))}` : `${MONTHS[m]} ${y}`}</h2>
      <div className="bar2">
        <div className="bar2l">
          <button className="pri" onClick={() => setDialog({ kind: 'form', date: day })}>
            <Plus /> Add
          </button>
          <button onClick={() => setDialog({ kind: 'form', type: 'bill', date: day })}>
            <TypeIcon type="bill" size={18} /> Add a bill
          </button>
        </div>
        <label className="switch">
          <input type="checkbox" role="switch" checked={shade} onChange={(e) => setShadeSpending(e.target.checked)} />
          <span aria-hidden="true" />
          Shade days by spending
        </label>
      </div>

      {phone ? (
        <>
          <WeekList attention={attention} label={chipLabel} shade={(k, spent) => (shade && k <= today ? shadeOf(heatStep(spent, max) + 1) : undefined)} />
          {legend}
        </>
      ) : (
        <>
          <AttentionBanner attention={attention} />
          {legend}
          <div className={`grid${shade ? ' shaded' : ''}`}>
            {WEEKDAYS_SHORT.map((d) => (
              <div key={d} className="dow">{d}</div>
            ))}
            {days.map((k) => {
              const d = parseDay(k).getDate();
              const out = !k.startsWith(mk);
              const s = sums(txOn(transactions, k));
              const step = shade && !out && k <= today ? heatStep(s.spent, max) : -2;
              // Anything flagged comes first, so it can't be hidden behind "+2 more".
              const its = itemsOn(items, k).sort((a, b) => Number(!!flagged(b)) - Number(!!flagged(a)));
              const hidden = its.slice(3).filter(flagged).length;
              const cameIn = s.income + Math.max(0, -s.spent);
              const moneyLabel = [cameIn ? `${money(cameIn)} in` : '', s.spent > 0 ? `${money(s.spent)} spent` : ''].filter(Boolean).join(', ');
              return (
                <div
                  key={k}
                  className={`day${out ? ' out' : ''}${k === today ? ' today' : ''}${k === day && k !== today ? ' sel' : ''}`}
                  style={step >= -1 ? { background: shadeOf(step + 1) } : undefined}
                  onClick={(e) => onDayClick(e, k)}
                >
                  <button className="dnum" data-day="1" aria-label={`${fmtDay(k)}${k === today ? ', today' : ''}: open day`}>{d}</button>
                  <button className="add" data-add="1" aria-label={`Add to ${fmtDay(k)}`}>
                    <Plus />
                  </button>
                  {its.slice(0, 3).map((i) => (
                    <button
                      key={i.id}
                      className={`chip${i.done ? ' done' : ''}${i.color ? ' tinted' : ''}${flagged(i) ? ' flagged' : ''}`}
                      style={{ ['--k' as string]: TYPES[i.type].color, ['--tint' as string]: i.color ?? 'transparent' }}
                      data-item={i.id}
                      aria-label={chipLabel(i, flagged(i))}
                    >
                      <TypeIcon type={i.type} size={15} />
                      <span className="ct">{i.title}</span>
                      {i.type !== 'bill' && initials(i.who) && <b className="cwho" aria-hidden="true">{initials(i.who)}</b>}
                      {flagged(i) && <AttentionMark />}
                    </button>
                  ))}
                  {its.length > 3 && <button className={`more${hidden ? ' flagged' : ''}`} data-day="1">+{its.length - 3} more{hidden > 0 && `, ${hidden} late`}</button>}
                  {(cameIn > 0 || s.spent > 0) && (
                    <button className="money" data-day="1" aria-label={`${fmtDay(k)}: ${moneyLabel}`}>
                      <span className="inc">{cameIn ? `+${money(cameIn)}` : ''}</span>
                      <span>{s.spent > 0 ? `−${money(s.spent)}` : ''}</span>
                    </button>
                  )}
                </div>
              );
            })}
          </div>
        </>
      )}
      <p className="note">
        Tap a day to see everything on it, tap an item to open it, or use + to add to that day.
        {shade && ' Stronger colour means more spent; days still to come are left plain.'}
        {members.length > 0 && ` Sample data for a household of ${listOf(members)}.`}
      </p>
    </section>
  );
}

function Plus() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" aria-hidden="true">
      <path d="M12 5v14M5 12h14" />
    </svg>
  );
}

/** The spending shades, labelled with real amounts at both ends. */
function ShadeScale({ max }: { max: number }) {
  return (
    <span className="scale" aria-label={`Shading runs from $0 to ${money(max)} spent in a day`}>
      $0
      {Array.from({ length: 8 }, (_, n) => (
        <i key={n} style={{ background: shadeOf(n) }} />
      ))}
      {money(max)}
    </span>
  );
}

export function HeatScale({ max }: { max: number }) {
  return (
    <div className="scale">
      Less <i style={{ background: 'var(--soft)' }} />
      {HEAT_RAMP.map((c) => (
        <i key={c} style={{ background: c }} />
      ))}
      More{max > 1 && ` · strongest is ${money(max)} in a day`}
    </div>
  );
}
