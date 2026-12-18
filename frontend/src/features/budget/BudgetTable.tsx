import { useState, type FormEvent } from 'react';
import { categoryColor } from '../../data/constants';
import type { Category } from '../../data/types';
import { money2, parseCents } from '../../lib/money';
import { hasName, useHousehold } from '../../state/household';
import { useUi } from '../../state/ui';

/** Spreadsheet-style budget: edit a budgeted cell and the row and totals recalculate. */
export function BudgetTable({ spent }: { spent: Record<Category, number> }) {
  const { budgets, categories, setBudget } = useHousehold();
  const budgetOf = (c: Category) => budgets[c] ?? 0;
  const totalBudget = categories.reduce((a, c) => a + budgetOf(c), 0);
  const totalSpent = categories.reduce((a, c) => a + (spent[c] ?? 0), 0);

  return (
    <>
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
            {categories.map((c, ix) => {
              const b = budgetOf(c);
              const s = spent[c] ?? 0;
              const remaining = b - s;
              const pct = Math.min(100, b ? (s / b) * 100 : s ? 100 : 0);
              return (
                <tr key={c}>
                  <td className="rn">{ix + 1}</td>
                  <td style={{ padding: '6px 8px' }}>
                    <span className="tag" style={{ ['--k' as string]: categoryColor(c, categories), color: 'var(--ink)' }}>{c}</span>
                    <div className="bar"><i className={remaining < 0 ? 'over' : ''} style={{ width: `${pct}%` }} /></div>
                  </td>
                  <td>
                    <input
                      key={b}
                      className="n"
                      inputMode="decimal"
                      defaultValue={(b / 100).toFixed(2)}
                      aria-label={`${c} budget`}
                      onBlur={(e) => {
                        const v = parseCents(e.target.value);
                        if (v !== null && v !== b) setBudget(c, v);
                        else e.target.value = (b / 100).toFixed(2);
                      }}
                      onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()}
                    />
                  </td>
                  <td className="n">{money2(s)}</td>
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
      <AddCategory />
    </>
  );
}

/** A new budget line: a name and how much a month goes to it. */
function AddCategory() {
  const { categories, addCategory } = useHousehold();
  const { toast } = useUi();
  const [name, setName] = useState('');
  const [amount, setAmount] = useState('');
  const [error, setError] = useState('');

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const n = name.trim();
    if (!n) return setError('Name the category first.');
    if (n.toLowerCase() === 'income') return setError('Income is already tracked on its own. Pick another name.');
    if (hasName(categories, n)) return setError(`There's already a ${n} category.`);
    const cents = amount.trim() ? parseCents(amount) : 0;
    if (cents === null || cents < 0) return setError('Enter the monthly budget as an amount, like 150 or 89.99.');
    addCategory(n, cents);
    setName('');
    setAmount('');
    setError('');
    toast({ type: 'bill', label: 'Budget', title: 'Category added', body: `${n} · ${money2(cents)} a month` });
  };

  return (
    <form className="addcat" onSubmit={submit} noValidate>
      <label>
        New category
        <input value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Pets" maxLength={30} />
      </label>
      <label>
        Monthly budget
        <input value={amount} onChange={(e) => setAmount(e.target.value)} inputMode="decimal" placeholder="0.00" />
      </label>
      <button type="submit">Add category</button>
      <p className="err" role="alert">{error}</p>
    </form>
  );
}
