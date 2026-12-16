import { categoryColor } from '../../data/constants';
import { byDateTime, sums } from '../../data/selectors';
import { CATEGORIES, type Category } from '../../data/types';
import { fmtDay, monthKey, MONTHS, TODAY } from '../../lib/dates';
import { money, money2 } from '../../lib/money';
import { useHousehold } from '../../state/household';
import { useUi } from '../../state/ui';
import { BudgetTable } from './BudgetTable';
import { SpendingHeatMap } from './SpendingHeatMap';
import { SpendingPie } from './SpendingPie';
import { TransactionsTable } from './TransactionsTable';

export function BudgetPage() {
  const { items, transactions, budgets } = useHousehold();
  const { month, shiftMonth, setDialog } = useUi();
  const mk = monthKey(month);
  const monthTx = transactions.filter((t) => t.date.startsWith(mk));
  const spent = Object.fromEntries(CATEGORIES.map((c) => [c, 0])) as Record<Category, number>;
  for (const t of monthTx) if (t.amount < 0 && t.category !== 'Income') spent[t.category] -= t.amount;

  const totalBudget = CATEGORIES.reduce((a, c) => a + budgets[c], 0);
  const totalSpent = CATEGORIES.reduce((a, c) => a + spent[c], 0);
  const top = [...CATEGORIES].sort((a, b) => spent[b] - spent[a])[0];
  const left = totalBudget - totalSpent;
  const upcomingBills = items.filter((i) => i.type === 'bill' && i.date > TODAY).sort(byDateTime).slice(0, 6);

  return (
    <section>
      <div className="hero">
        <div className="f">
          <h2>{left >= 0 ? `${money(left)} left to spend in ${MONTHS[month.getMonth()]}` : `${money(-left)} over budget in ${MONTHS[month.getMonth()]}`}</h2>
          <p>{totalSpent ? `${top} is the biggest category at ${money(spent[top])}, ${Math.round((spent[top] / totalSpent) * 100)}% of spending.` : 'No spending yet this month.'}</p>
          <div className="row" style={{ marginTop: 'auto' }}>
            <button aria-label="Previous month" onClick={() => shiftMonth(-1)}>‹</button>
            <button aria-label="Next month" onClick={() => shiftMonth(1)}>›</button>
          </div>
        </div>
        <div className="stats">
          <div><small>Income</small><strong className="inc">{money(sums(monthTx).income)}</strong></div>
          <div><small>Spent</small><strong>{money(totalSpent)}</strong></div>
          <div><small>Budgeted</small><strong>{money(totalBudget)}</strong></div>
        </div>
      </div>

      <SpendingHeatMap />

      <div className="cols">
        <div>
          <div className="card">
            <h3>Monthly budget</h3>
            <p className="sub">Edit any budgeted amount; spent and remaining update like a spreadsheet.</p>
            <BudgetTable spent={spent} />
          </div>
          <div className="card">
            <h3>Transactions</h3>
            <p className="sub">Every cell is editable. Changes show on the calendar right away.</p>
            <TransactionsTable />
            <div className="row">
              <button onClick={() => setDialog({ kind: 'upload' })}>Upload statement</button>
            </div>
          </div>
        </div>
        <div>
          <div className="card">
            <h3>Where the money went</h3>
            <p className="sub">Spending by category this month</p>
            <SpendingPie spent={spent} total={totalSpent} />
          </div>
          <div className="card">
            <h3>Upcoming bills</h3>
            <ul className="plist">
              {upcomingBills.map((b) => (
                <li key={b.id}>
                  <i style={{ background: categoryColor(b.category ?? '') }} />
                  <span>
                    {b.title}
                    <small>{fmtDay(b.date)}</small>
                  </span>
                  <b>{money2(b.amount ?? 0)}</b>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </div>
    </section>
  );
}
