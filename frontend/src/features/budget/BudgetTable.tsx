import { useState, type FormEvent } from 'react';
import { MoneyCell } from '../../components/MoneyCell';
import { categoryColor } from '../../data/constants';
import { budgetsIn } from '../../data/selectors';
import type { Category } from '../../data/types';
import { monthKey, MONTHS } from '../../lib/dates';
import { money2, parseCents } from '../../lib/money';
import { hasName, useHousehold } from '../../state/household';
import { useUi } from '../../state/ui';

/** Spreadsheet-style budget: edit an amount and the row and totals recalculate. Tap a name to rename or remove it. */
export function BudgetTable({ spent }: { spent: Record<Category, number> }) {
  const { budgets: plan, categories, setBudget, putBudget } = useHousehold();
  const { month, setDialog, toast } = useUi();
  const mk = monthKey(month);
  const name = MONTHS[month.getMonth()];
  const budgets = budgetsIn(plan, mk);
  const budgetOf = (c: Category) => budgets[c] ?? 0;
  const totalBudget = categories.reduce((a, c) => a + budgetOf(c), 0);
  const totalSpent = categories.reduce((a, c) => a + (spent[c] ?? 0), 0);

  const change = (c: Category, cents: number) => {
    const before = plan[c] ?? {};
    setBudget(c, cents, mk);
    toast({ type: 'bill', label: 'Budget', title: `${c}: ${money2(cents)} a month`, body: `From ${name} on. Earlier months stay the same.`, undo: () => putBudget(c, before) });
  };

  return (
    <>
      <table role="table" className="sheet budget">
        <caption className="sr-only">Budget for {name}</caption>
        <thead role="rowgroup">
          <tr role="row">
            <th role="columnheader" scope="col">Category</th>
            <th role="columnheader" scope="col" className="n">Budget</th>
            <th role="columnheader" scope="col" className="n">Spent</th>
            <th role="columnheader" scope="col" className="n">Left</th>
          </tr>
        </thead>
        <tbody role="rowgroup">
          {categories.map((c) => {
            const b = budgetOf(c);
            const s = spent[c] ?? 0;
            const left = b - s;
            const pct = Math.max(0, Math.min(100, b ? (s / b) * 100 : s > 0 ? 100 : 0));
            return (
              <tr role="row" key={c}>
                <th role="rowheader" scope="row">
                  <button className="catname" onClick={() => setDialog({ kind: 'category', name: c })} aria-label={`${c}: rename or remove`}>
                    <span className="tag" style={{ ['--k' as string]: categoryColor(c, categories), color: 'var(--ink)' }}>{c}</span>
                    <span className="bar"><i className={left < 0 ? 'over' : ''} style={{ width: `${pct}%`, ['--k' as string]: categoryColor(c, categories) }} /></span>
                  </button>
                </th>
                <td role="cell"><MoneyCell cents={b} label={`${c} budget`} onCommit={(v) => change(c, v)} /></td>
                <td role="cell" className="n">{money2(s)}</td>
                <td role="cell" className={`n${left < 0 ? ' over-t' : ''}`}>
                  {left < 0 ? <>{money2(-left)} <b>over</b></> : money2(left)}
                </td>
              </tr>
            );
          })}
        </tbody>
        <tfoot role="rowgroup">
          <tr role="row">
            <th role="rowheader" scope="row">Total</th>
            <td role="cell" className="n">{money2(totalBudget)}</td>
            <td role="cell" className="n">{money2(totalSpent)}</td>
            <td role="cell" className="n">{money2(totalBudget - totalSpent)}</td>
          </tr>
        </tfoot>
      </table>
      <AddCategory />
    </>
  );
}

/** A new budget line: a name and how much a month goes to it. */
function AddCategory() {
  const { categories, addCategory } = useHousehold();
  const { month, toast } = useUi();
  const [name, setName] = useState('');
  const [amount, setAmount] = useState('');
  const [error, setError] = useState('');

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const n = name.trim();
    const bad = categoryNameError(n, categories);
    if (bad) return setError(bad);
    const cents = amount.trim() ? parseCents(amount) : 0;
    if (cents === null || cents < 0) return setError('Enter the monthly budget as an amount, like 150 or 89.99.');
    // Emptied first, so the next one can be typed while this one saves.
    setName('');
    setAmount('');
    setError('');
    if (!(await addCategory(n, cents, monthKey(month)))) {
      setName((x) => x || n);
      setAmount((x) => x || amount);
      return setError(`${n} wasn't saved. Try again.`);
    }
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

/** Why a category can't have this name, or ''. `current` is the name it already has, when renaming. */
export function categoryNameError(name: string, categories: Category[], current?: Category): string {
  if (!name) return 'Name the category first.';
  if (name.toLowerCase() === 'income') return 'Income is already tracked on its own. Pick another name.';
  if (hasName(categories.filter((c) => c !== current), name)) return `There's already a ${name} category.`;
  return '';
}
