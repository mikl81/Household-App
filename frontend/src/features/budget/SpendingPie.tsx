import { useTooltip } from '../../components/Tooltip';
import { categoryColor } from '../../data/constants';
import type { Category } from '../../data/types';
import { useHousehold } from '../../state/household';
import { money, money2 } from '../../lib/money';

const R = 100, r = 62, C = 110;
const pt = (a: number, rad: number) => `${(C + rad * Math.cos(a)).toFixed(2)} ${(C + rad * Math.sin(a)).toFixed(2)}`;

/** Donut of spending by category, with a ranked list beside it. */
export function SpendingPie({ spent: net, onPick }: { spent: Record<Category, number>; onPick: (c: Category) => void }) {
  const tip = useTooltip();
  const { categories } = useHousehold();
  // A category with more refunds than spending has no slice.
  const spent: Record<Category, number> = Object.fromEntries(categories.map((c) => [c, Math.max(0, net[c] ?? 0)]));
  const total = categories.reduce((a, c) => a + spent[c], 0);
  if (!total) return <p className="note">No spending recorded for this month yet.</p>;
  let a = -Math.PI / 2;
  const share = (c: Category) => Math.round((spent[c] / total) * 100);

  return (
    <div className="pie">
      <svg viewBox="0 0 220 220" role="img" aria-label="Spending by category">
        {categories.filter((c) => spent[c] > 0).map((c) => {
          const f = spent[c] / total;
          const a1 = a;
          const a2 = (a += f * Math.PI * 2);
          const hover = {
            onMouseMove: (e: React.MouseEvent) => tip.show(e, `${c}: ${money2(spent[c])} (${share(c)}%)`),
            onMouseLeave: tip.hide,
          };
          if (f >= 0.9999) return <circle key={c} cx={C} cy={C} r={(R + r) / 2} fill="none" stroke={categoryColor(c, categories)} strokeWidth={R - r} {...hover} />;
          const lg = f > 0.5 ? 1 : 0;
          return <path key={c} d={`M${pt(a1, R)} A${R} ${R} 0 ${lg} 1 ${pt(a2, R)} L${pt(a2, r)} A${r} ${r} 0 ${lg} 0 ${pt(a1, r)}Z`} fill={categoryColor(c, categories)} {...hover} />;
        })}
        <text x="110" y="106" textAnchor="middle" style={{ font: "700 22px 'Space Grotesk',sans-serif", fill: 'var(--ink)' }}>{money(total)}</text>
        <text x="110" y="128" textAnchor="middle" style={{ font: '12px Inter', fill: 'var(--mute)' }}>spent</text>
      </svg>
      <ul className="plist">
        {[...categories].sort((x, y) => spent[y] - spent[x]).map((c) => (
          <li key={c}>
            <button onClick={() => onPick(c)}>
              <i style={{ background: categoryColor(c, categories) }} />
              <span>{c}</span>
              <b>{money(spent[c])}</b>
              <em>{share(c)}%</em>
            </button>
          </li>
        ))}
      </ul>
      {tip.node}
    </div>
  );
}
