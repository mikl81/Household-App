import { categoryColor } from '../../data/constants';
import { byDateTime, sums } from '../../data/selectors';
import { fmtDay, monthKey, MONTHS } from '../../lib/dates';
import { money, money2 } from '../../lib/money';
import { useHousehold } from '../../state/household';
import { useUi } from '../../state/ui';
import { BudgetTable } from './BudgetTable';
import { SpendingHeatMap } from './SpendingHeatMap';
import { SpendingPie } from './SpendingPie';
import { TransactionsTable } from './TransactionsTable';

export function BudgetPage() {
  const { items, transactions, budgets, categories } = useHousehold();
  const { month, today, setDialog } = useUi();
  const mk = monthKey(month);
  const monthTx = transactions.filter((t) => t.date.startsWith(mk));
  const spent: Record<string, number> = Object.fromEntries(categories.map((c) => [c, 0]));
  for (const t of monthTx) if (t.amount < 0 && t.category in spent) spent[t.category] -= t.amount;

  const totalBudget = categories.reduce((a, c) => a + (budgets[c] ?? 0), 0);
  const totalSpent = categories.reduce((a, c) => a + spent[c], 0);
  const top = [...categories].sort((a, b) => spent[b] - spent[a])[0];
  const left = totalBudget - totalSpent;
  const upcomingBills = items.filter((i) => i.type === 'bill' && !i.done && i.date >= today).sort(byDateTime).slice(0, 6);

  return (
    <section>
      <div className="hero">
        <div className="f">
          <h2>{left >= 0 ? `${money(left)} left to spend in ${MONTHS[month.getMonth()]}` : `${money(-left)} over budget in ${MONTHS[month.getMonth()]}`}</h2>
          <p>{totalSpent ? `${top} is the biggest category at ${money(spent[top])}, ${Math.round((spent[top] / totalSpent) * 100)}% of spending.` : 'No spending yet this month.'}</p>
          <div className="row" style={{ marginTop: 'auto' }}>
            <button className="pri" onClick={() => setDialog({ kind: 'upload' })}>Upload statement</button>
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
            <p className="sub">Edit any budgeted amount; spent and remaining update like a spreadsheet. Add a category for anything the list doesn't cover.</p>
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
            <p className="sub">Unpaid bills from today on. Tap one to mark it paid.</p>
            {upcomingBills.length ? (
              <ul className="plist">
                {upcomingBills.map((b) => (
                  <li key={b.id}>
                    <i style={{ background: categoryColor(b.category ?? '', categories) }} />
                    <button className="plink" onClick={() => setDialog({ kind: 'item', id: b.id })}>
                      {b.title}
                      <small>{fmtDay(b.date)}{b.category ? ` · ${b.category}` : ''}</small>
                    </button>
                    <b>{money2(b.amount ?? 0)}</b>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="note" style={{ margin: 0 }}>No unpaid bills coming up.</p>
            )}
            <div className="row">
              <button onClick={() => setDialog({ kind: 'form', type: 'bill', date: today })}>Add a bill</button>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
