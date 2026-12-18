import { INCOME, type TxCategory } from '../../data/types';
import { monthKey, TODAY } from '../../lib/dates';
import { parseCents } from '../../lib/money';
import { useHousehold } from '../../state/household';
import { useUi } from '../../state/ui';

/** Every cell is editable; text and number cells commit when they lose focus or on Enter. */
export function TransactionsTable() {
  const { transactions, categories, updateTransaction, addTransactions } = useHousehold();
  const { month } = useUi();
  const mk = monthKey(month);
  const rows = transactions.filter((t) => t.date.startsWith(mk)).sort((a, b) => a.date.localeCompare(b.date) || a.id - b.id);
  const commitOnEnter = (e: React.KeyboardEvent<HTMLInputElement>) => e.key === 'Enter' && e.currentTarget.blur();

  const addRow = () => {
    addTransactions([{ date: TODAY.startsWith(mk) ? TODAY : `${mk}-01`, description: 'New expense', category: categories.includes('Groceries') ? 'Groceries' : (categories[0] ?? INCOME), amount: -1000 }]);
    requestAnimationFrame(() => {
      const inputs = document.querySelectorAll<HTMLInputElement>('input[data-desc]');
      const last = [...inputs].find((i) => i.value === 'New expense');
      last?.focus();
      last?.select();
    });
  };

  return (
    <>
      <div className="scroll">
        <table className="sheet">
          <thead>
            <tr>
              <th />
              <th>Date</th>
              <th>Description</th>
              <th>Category</th>
              <th style={{ textAlign: 'right' }}>Amount</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((t, ix) => (
              <tr key={t.id}>
                <td className="rn">{ix + 1}</td>
                <td>
                  <input type="date" value={t.date} style={{ minWidth: '9.5em' }} aria-label="Date" onChange={(e) => e.target.value && updateTransaction(t.id, { date: e.target.value })} />
                </td>
                <td>
                  <input
                    key={t.description}
                    data-desc
                    defaultValue={t.description}
                    style={{ minWidth: '11em' }}
                    aria-label="Description"
                    onBlur={(e) => e.target.value !== t.description && updateTransaction(t.id, { description: e.target.value })}
                    onKeyDown={commitOnEnter}
                  />
                </td>
                <td>
                  <select value={t.category} style={{ minWidth: '8em' }} aria-label="Category" onChange={(e) => updateTransaction(t.id, { category: e.target.value as TxCategory })}>
                    {[INCOME, ...categories].map((c) => (
                      <option key={c}>{c}</option>
                    ))}
                  </select>
                </td>
                <td>
                  <input
                    key={t.amount}
                    className="n"
                    inputMode="decimal"
                    defaultValue={(t.amount / 100).toFixed(2)}
                    style={{ minWidth: '7em' }}
                    aria-label="Amount"
                    onBlur={(e) => {
                      const v = parseCents(e.target.value);
                      if (v !== null && v !== t.amount) updateTransaction(t.id, { amount: v });
                      else e.target.value = (t.amount / 100).toFixed(2);
                    }}
                    onKeyDown={commitOnEnter}
                  />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="row">
        <button onClick={addRow}>Add row</button>
      </div>
    </>
  );
}
