import { useEffect, useState, type FormEvent } from 'react';
import { useHousehold } from '../../state/household';
import { useUi } from '../../state/ui';
import { categoryNameError } from './BudgetTable';

const count = (n: number, w: string) => `${n} ${w}${n === 1 ? '' : 's'}`;
const focusOnMount = (el: HTMLElement | null) => el?.focus();

/** Rename a budget category, or remove it and say where its transactions and bills go. */
export function CategoryDialog({ name }: { name: string }) {
  const { categories, categoryUsage, renameCategory, removeCategory } = useHousehold();
  const { setDialog, toast } = useUi();
  const [to, setTo] = useState(name);
  const [error, setError] = useState('');
  const [removing, setRemoving] = useState(false);
  const others = categories.filter((c) => c !== name);
  const [moveTo, setMoveTo] = useState(others[0] ?? '');
  // Counted by the server, because only the years being looked at are loaded here. Until it has
  // answered, or if it can't, say that things may move and ask where.
  const [usage, setUsage] = useState<{ transactions: number; bills: number } | null>(null);
  useEffect(() => {
    if (!removing) return;
    let open = true;
    categoryUsage(name).then((u) => open && setUsage(u), () => {});
    return () => {
      open = false;
    };
  }, [removing, name, categoryUsage]);
  const inUse = !usage || usage.transactions + usage.bills > 0;
  const things = usage ? [usage.transactions && count(usage.transactions, 'transaction'), usage.bills && count(usage.bills, 'bill')].filter(Boolean).join(' and ') : 'transactions and bills';

  const rename = (e: FormEvent) => {
    e.preventDefault();
    const n = to.trim();
    const bad = categoryNameError(n, categories, name);
    if (bad) return setError(bad);
    setDialog(null);
    if (n === name) return;
    renameCategory(name, n);
    toast({ type: 'bill', label: 'Budget', title: 'Category renamed', body: `${name} is now ${n}.`, undo: () => renameCategory(n, name) });
  };

  if (removing) {
    return (
      <>
        <h2 tabIndex={-1} ref={focusOnMount}>Remove {name}?</h2>
        <p>
          {inUse
            ? `Its ${things} will move to the category you pick. `
            : 'Nothing is filed under it. '}
          Its budget goes away in every month. This can't be undone.
        </p>
        {inUse && (
          <div className="form">
            <label className="full">
              Move them to
              <select value={moveTo} onChange={(e) => setMoveTo(e.target.value)}>
                {others.map((c) => <option key={c}>{c}</option>)}
              </select>
            </label>
          </div>
        )}
        <div className="row">
          <button
            className="danger"
            onClick={() => {
              removeCategory(name, moveTo);
              setDialog(null);
              toast({ type: 'bill', label: 'Budget', title: `${name} removed`, body: inUse ? `Everything in it is now under ${moveTo}.` : 'Nothing was filed under it.' });
            }}
          >
            Remove {name}
          </button>
          <button onClick={() => setRemoving(false)}>Keep it</button>
        </div>
      </>
    );
  }

  return (
    <>
      <h2>Edit category</h2>
      <form className="form" onSubmit={rename} noValidate>
        <label className="full">
          Name
          <input value={to} onChange={(e) => setTo(e.target.value)} maxLength={30} aria-invalid={!!error || undefined} aria-describedby={error ? 'cat-err' : undefined} />
          {error && <span className="ferr" id="cat-err" role="alert">{error}</span>}
        </label>
        <div className="row full" style={{ marginTop: 0 }}>
          <button type="submit" className="pri">Save name</button>
          {others.length > 0 && <button type="button" className="danger" onClick={() => setRemoving(true)}>Remove category</button>}
          <button type="button" className="ghost" onClick={() => setDialog(null)}>Cancel</button>
        </div>
      </form>
    </>
  );
}
