import { useRef, type MouseEvent } from 'react';
import { HEAT_RAMP, heatStep, itemColor, TYPES } from '../../data/constants';
import { itemsOn, sums, txOn } from '../../data/selectors';
import { dayKey, fmtDay, monthKey, MONTHS, parseDay, TODAY, WEEKDAYS_SHORT, type DayKey } from '../../lib/dates';
import { money } from '../../lib/money';
import { useHousehold } from '../../state/household';
import { useUi } from '../../state/ui';

const DOUBLE_CLICK_MS = 240;

export function CalendarPage() {
  const { items, transactions } = useHousehold();
  const { month, shiftMonth, setMonth, calendarMode, setCalendarMode, setDialog } = useUi();
  const heat = calendarMode === 'spending';
  const y = month.getFullYear();
  const m = month.getMonth();
  const mk = monthKey(month);

  const monthTx = transactions.filter((t) => t.date.startsWith(mk));
  const totals = sums(monthTx);
  const billsDue = items.filter((i) => i.type === 'bill' && i.date.startsWith(mk) && i.date > TODAY).reduce((a, b) => a + (b.amount ?? 0), 0);

  const first = new Date(y, m, 1).getDay();
  const cells = Math.ceil((first + new Date(y, m + 1, 0).getDate()) / 7) * 7;
  const days = Array.from({ length: cells }, (_, c) => dayKey(y, m, c - first + 1));
  const max = Math.max(1, ...days.map((k) => sums(txOn(transactions, k)).spent));

  // One click opens what was clicked; a double click anywhere in a day opens the whole day.
  // The single-click action waits briefly so a double click can cancel it.
  const timer = useRef<number | undefined>(undefined);
  const onDayClick = (e: MouseEvent, k: DayKey) => {
    window.clearTimeout(timer.current);
    if (e.detail > 1) return;
    const target = (e.target as HTMLElement).closest<HTMLElement>('button');
    if (target?.dataset.add) return setDialog({ kind: 'form', date: k });
    const act = () => {
      if (heat || target?.dataset.day) setDialog({ kind: 'day', date: k });
      else if (target?.dataset.item) setDialog({ kind: 'item', id: Number(target.dataset.item) });
      else setDialog({ kind: 'form', date: k });
    };
    if (e.detail === 0) act(); // keyboard activation
    else timer.current = window.setTimeout(act, DOUBLE_CLICK_MS);
  };
  const onDayDoubleClick = (k: DayKey) => {
    window.clearTimeout(timer.current);
    window.getSelection()?.removeAllRanges();
    setDialog({ kind: 'day', date: k });
  };

  return (
    <section>
      <div className="calhead">
        <h2>{MONTHS[m]} {y}</h2>
        <button aria-label="Previous month" onClick={() => shiftMonth(-1)}>‹</button>
        <button onClick={() => setMonth(new Date(parseDay(TODAY).getFullYear(), parseDay(TODAY).getMonth(), 1))}>Today</button>
        <button aria-label="Next month" onClick={() => shiftMonth(1)}>›</button>
      </div>
      <div className="sum">
        <div>Income so far<strong className="inc">{money(totals.income)}</strong></div>
        <div>Spent so far<strong>{money(totals.spent)}</strong></div>
        <div>Net<strong>{money(totals.income - totals.spent)}</strong></div>
        <div>Bills still due<strong>{money(billsDue)}</strong></div>
      </div>
      <div className="bar2">
        <div className="seg" role="group" aria-label="Calendar view">
          <button aria-pressed={!heat} onClick={() => setCalendarMode('events')}>Events</button>
          <button aria-pressed={heat} onClick={() => setCalendarMode('spending')}>Spending heat map</button>
        </div>
        <div className="legend">
          {heat ? (
            <HeatScale max={max} />
          ) : (
            Object.values(TYPES).map((t) => (
              <span key={t.name} style={{ ['--k' as string]: t.color }}>{t.name}</span>
            ))
          )}
        </div>
      </div>

      <div className="grid">
        {WEEKDAYS_SHORT.map((d) => (
          <div key={d} className="dow">{d}</div>
        ))}
        {days.map((k) => {
          const d = parseDay(k).getDate();
          const out = !k.startsWith(mk);
          const s = sums(txOn(transactions, k));
          if (heat) {
            const future = k > TODAY;
            const st = heatStep(s.spent, max);
            const tone = future ? '' : st >= 3 ? 'dk' : st >= 0 ? 'lt' : '';
            return (
              <div
                key={k}
                className={`day hm ${tone} ${k === TODAY ? 'today' : ''}`}
                style={{ background: future ? 'var(--panel)' : st < 0 ? 'var(--soft)' : HEAT_RAMP[st], opacity: out ? 0.5 : 1 }}
                onClick={() => setDialog({ kind: 'day', date: k })}
              >
                <button className="dnum" aria-label={fmtDay(k)}>{d}</button>
                <span className="hv">
                  {future ? (
                    <small>Not yet</small>
                  ) : (
                    <>
                      <span className="big">{money(s.spent)}</span>
                      {s.income > 0 && <small>+{money(s.income)} in</small>}
                    </>
                  )}
                </span>
              </div>
            );
          }
          const its = itemsOn(items, k);
          return (
            <div
              key={k}
              className={`day ${out ? 'out' : ''} ${k === TODAY ? 'today' : ''}`}
              onClick={(e) => onDayClick(e, k)}
              onDoubleClick={() => onDayDoubleClick(k)}
            >
              <button className="dnum" data-day="1" aria-label={`${fmtDay(k)}, open day`}>{d}</button>
              <button className="add" data-add="1" aria-label={`Add to ${fmtDay(k)}`}>+</button>
              {its.slice(0, 3).map((i) => (
                <button key={i.id} className={`chip${i.done ? ' done' : ''}`} style={{ ['--k' as string]: itemColor(i) }} data-item={i.id} title={i.title}>
                  {i.title}
                </button>
              ))}
              {its.length > 3 && <button className="more" data-day="1">+{its.length - 3} more</button>}
              {(s.income > 0 || s.spent > 0) && (
                <button className="money" data-day="1" aria-label={`Money for ${fmtDay(k)}`}>
                  <span className="inc">{s.income ? `+${money(s.income)}` : ''}</span>
                  <span>{s.spent ? `−${money(s.spent)}` : ''}</span>
                </button>
              )}
            </div>
          );
        })}
      </div>
      <p className="note">
        {heat
          ? 'Each day is shaded by how much was spent. Click a day to see its transactions and items.'
          : 'Click an item to open it, double-click a day to see the whole day, and click an empty part of a day to add something. Sample data for a household of Michael, Jordan and Ava.'}
      </p>
    </section>
  );
}

export function HeatScale({ max }: { max: number }) {
  return (
    <div className="scale">
      Less <i style={{ background: 'var(--soft)' }} />
      {HEAT_RAMP.map((c) => (
        <i key={c} style={{ background: c }} />
      ))}
      More · darkest is {money(max)} in a day
    </div>
  );
}
