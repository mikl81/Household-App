import { useState } from 'react';
import { StatusPill, type Status } from '../../components/Status';
import { billsToCome, budgetsIn, incomeToCome, spentByCategory, sums } from '../../data/selectors';
import { INCOME, type Category } from '../../data/types';
import { monthKey, MONTHS } from '../../lib/dates';
import { money } from '../../lib/money';
import { useHousehold } from '../../state/household';
import { useUi } from '../../state/ui';
import { BankReview } from '../bank/BankReview';
import { BillsCard } from './BillsCard';
import { IncomeCard } from './IncomeCard';
import { BudgetTable } from './BudgetTable';
import { SpendingHeatMap } from './SpendingHeatMap';
import { SpendingPie } from './SpendingPie';
import { TransactionsTable } from './TransactionsTable';

export function BudgetPage() {
  const { items, transactions, budgets: plan, categories } = useHousehold();
  const { month, today, setDialog } = useUi();
  const [picked, setPicked] = useState<Category | null>(null);
  // A filter on a category that has since been renamed or removed no longer applies.
  const filter = picked === INCOME || categories.includes(picked ?? '') ? picked : null;
  const mk = monthKey(month);
  const name = MONTHS[month.getMonth()];
  const past = mk < today.slice(0, 7);
  const spent = spentByCategory(transactions, categories, mk);
  const budgets = budgetsIn(plan, mk);

  const totalBudget = categories.reduce((a, c) => a + (budgets[c] ?? 0), 0);
  const totalSpent = categories.reduce((a, c) => a + spent[c], 0);
  const income = sums(transactions.filter((t) => t.date.startsWith(mk))).income;
  const expected = past ? 0 : incomeToCome(items, transactions, mk).reduce((a, i) => a + (i.amount ?? 0), 0);
  const top = [...categories].sort((a, b) => spent[b] - spent[a])[0];
  const left = totalBudget - totalSpent;
  // A past month is judged on what was spent; this month and later also owe their unpaid bills.
  const bills = past ? [] : billsToCome(items, transactions, mk);
  const billsTotal = bills.reduce((a, b) => a + (b.amount ?? 0), 0);
  const after = left - billsTotal;
  const stillToPay = `${bills.length} bill${bills.length === 1 ? '' : 's'} worth ${money(billsTotal)} ${bills.length === 1 ? 'is' : 'are'} still to be paid`;

  let headline: string;
  let status: Status | null = null;
  if (left < 0) {
    headline = `${money(-left)} over budget in ${name}`;
    status = { tone: 'bad', glyph: 'alert', text: 'Over budget' };
  } else if (past) headline = `${money(left)} left over in ${name}`;
  else if (after < 0) {
    headline = `${money(-after)} short once bills are paid`;
    status = { tone: 'warn', glyph: 'alert', text: "Won't cover the bills" };
  } else headline = billsTotal ? `${money(after)} left after bills` : `${money(left)} left to spend in ${name}`;

  const showCategory = (c: Category) => {
    setPicked(c);
    requestAnimationFrame(() => {
      const h = document.getElementById('transactions');
      h?.scrollIntoView({ behavior: window.matchMedia('(prefers-reduced-motion:reduce)').matches ? 'auto' : 'smooth' });
      h?.focus({ preventScroll: true });
    });
  };

  return (
    <section>
      <div className="hero">
        <div className={`f ${status?.tone ?? ''}`}>
          {status && <StatusPill status={status} />}
          <h2>{headline}</h2>
          {billsTotal > 0 && <p>{left < 0 ? `${stillToPay} on top of that.` : `${money(left)} is left in ${name}'s budget, and ${stillToPay}.`}</p>}
          <p>{totalSpent > 0 ? `${top} is the biggest category at ${money(spent[top])}, ${Math.round((spent[top] / totalSpent) * 100)}% of spending.` : `No spending ${past ? 'was recorded' : 'yet'} in ${name}.`}</p>
          <div className="row" style={{ marginTop: 'auto' }}>
            <button className="pri" onClick={() => setDialog({ kind: 'upload' })}>Upload statement</button>
            <button onClick={() => setDialog({ kind: 'import' })}>Import a spreadsheet</button>
          </div>
        </div>
        <dl className="totals">
          <div><dt>Budget</dt><dd>{money(totalBudget)}</dd></div>
          <div><dt>Spent</dt><dd>{money(totalSpent)}</dd></div>
          {!past && <div><dt>Bills to come</dt><dd>{money(billsTotal)}</dd></div>}
          <div><dt>Income</dt><dd className="inc">{money(income)}</dd></div>
          {expected > 0 && <div><dt>Income still expected</dt><dd>{money(expected)}</dd></div>}
        </dl>
      </div>

      <div className="bgrid">
        <div className="a-bills"><BillsCard /><IncomeCard /></div>
        <div className="card a-budget">
          <h3>Monthly budget</h3>
          <p className="sub">Change any amount. It applies from {name} on, and earlier months stay the same. Tap a category to rename or remove it.</p>
          <BudgetTable key={mk} spent={spent} />
        </div>
        <div className="card a-pie">
          <h3>Where the money went</h3>
          <p className="sub">Tap a category to see its transactions.</p>
          <SpendingPie spent={spent} onPick={showCategory} />
        </div>
      </div>

      <SpendingHeatMap />

      <BankReview />

      <div className="card">
        <h3 id="transactions" tabIndex={-1}>{filter ? `${filter} transactions` : 'Transactions'}</h3>
        <p className="sub">Newest first. Change anything in place; it shows on the calendar right away.</p>
        <TransactionsTable key={mk} filter={filter} setFilter={setPicked} />
      </div>
    </section>
  );
}
