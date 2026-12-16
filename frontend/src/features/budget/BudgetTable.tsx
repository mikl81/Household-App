import { categoryColor } from '../../data/constants';
import { CATEGORIES, type Category } from '../../data/types';
import { money2, parseCents } from '../../lib/money';
import { useHousehold } from '../../state/household';

/** Spreadsheet-style budget: edit a budgeted cell and the row and totals recalculate. */
export function BudgetTable({ spent }: { spent: Record<Category, number> }) {
  const { budgets, setBudget } = useHousehold();
  const totalBudget = CATEGORIES.reduce((a, c) => a + budgets[c], 0);
  const totalSpent = CATEGORIES.reduce((a, c) => a + spent[c], 0);

  return (
    <div className="scroll">
      <table className="sheet">
        <thead>
          <tr>
            <th />
            <th>Category</th>
            <th style={{ textAlign: 'right' }}>Budgeted</th>
            <th style={{ textAlign: 'right' }}>Spent</th>
            <th style={{ textAlign: 'right' }}>Remaining</th>
          </tr>
        </thead>
        <tbody>
          {CATEGORIES.map((c, ix) => {
            const remaining = budgets[c] - spent[c];
            const pct = Math.min(100, budgets[c] ? (spent[c] / budgets[c]) * 100 : 100);
            return (
              <tr key={c}>
                <td className="rn">{ix + 1}</td>
                <td style={{ padding: '6px 8px' }}>
                  <span className="tag" style={{ ['--k' as string]: categoryColor(c), color: 'var(--ink)' }}>{c}</span>
                  <div className="bar"><i className={remaining < 0 ? 'over' : ''} style={{ width: `${pct}%` }} /></div>
                </td>
                <td>
                  <input
                    key={budgets[c]}
                    className="n"
                    inputMode="decimal"
                    defaultValue={(budgets[c] / 100).toFixed(2)}
                    aria-label={`${c} budget`}
                    onBlur={(e) => {
                      const v = parseCents(e.target.value);
                      if (v !== null && v !== budgets[c]) setBudget(c, v);
                      else e.target.value = (budgets[c] / 100).toFixed(2);
                    }}
                    onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()}
                  />
                </td>
                <td className="n">{money2(spent[c])}</td>
                <td className={`n${remaining < 0 ? ' over-t' : ''}`}>{money2(remaining)}</td>
              </tr>
            );
          })}
        </tbody>
        <tfoot>
          <tr>
            <td className="rn">Σ</td>
            <td style={{ padding: '6px 8px' }}>Total</td>
            <td className="n">{money2(totalBudget)}</td>
            <td className="n">{money2(totalSpent)}</td>
            <td className="n">{money2(totalBudget - totalSpent)}</td>
          </tr>
        </tfoot>
      </table>
    </div>
  );
}
