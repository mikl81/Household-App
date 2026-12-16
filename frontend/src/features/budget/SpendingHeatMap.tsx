import { useTooltip } from '../../components/Tooltip';
import { HEAT_RAMP, heatStep } from '../../data/constants';
import { sums, txOn } from '../../data/selectors';
import { dayKey, fmtDay, MONTHS, TODAY, WEEKDAYS_SHORT } from '../../lib/dates';
import { money, money2 } from '../../lib/money';
import { useHousehold } from '../../state/household';
import { useUi } from '../../state/ui';
import { HeatScale } from '../calendar/CalendarPage';

/** Daily spending for the selected month; click a day for its transactions. */
export function SpendingHeatMap() {
  const { transactions } = useHousehold();
  const { month, setDialog } = useUi();
  const tip = useTooltip();
  const y = month.getFullYear();
  const m = month.getMonth();
  const first = new Date(y, m, 1).getDay();
  const days = Array.from({ length: new Date(y, m + 1, 0).getDate() }, (_, i) => {
    const k = dayKey(y, m, i + 1);
    return { k, d: i + 1, spent: sums(txOn(transactions, k)).spent, future: k > TODAY };
  });
  const max = Math.max(1, ...days.map((d) => d.spent));

  return (
    <div className="card">
      <h3>Daily spending in {MONTHS[m]}</h3>
      <p className="sub">Darker days cost more. Click a day to see what was spent.</p>
      <div className="heat" onMouseLeave={tip.hide}>
        {WEEKDAYS_SHORT.map((d) => (
          <div key={d} className="h">{d}</div>
        ))}
        {Array.from({ length: first }, (_, i) => (
          <div key={`e${i}`} className="e" />
        ))}
        {days.map((o) => {
          const s = heatStep(o.spent, max);
          return (
            <div
              key={o.k}
              style={{
                background: o.future ? 'transparent' : s < 0 ? 'var(--soft)' : HEAT_RAMP[s],
                color: o.future || s < 0 ? 'var(--mute)' : s >= 3 ? '#fff' : '#0b0b0b',
                border: o.future ? '1px dashed var(--line)' : undefined,
              }}
              onClick={() => setDialog({ kind: 'day', date: o.k })}
              onMouseMove={(e) => tip.show(e, `${fmtDay(o.k)}: ${o.future ? 'not yet' : `${money2(o.spent)} spent`}`)}
            >
              {o.d}
              <span>{o.future ? '' : money(o.spent)}</span>
            </div>
          );
        })}
      </div>
      <div style={{ marginTop: 10 }}>
        <HeatScale max={max} />
      </div>
      {tip.node}
    </div>
  );
}
