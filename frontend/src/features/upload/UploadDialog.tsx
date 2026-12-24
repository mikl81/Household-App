import { useEffect, useRef, useState } from 'react';
import { INCOME, type Category } from '../../data/types';
import { api, ApiError } from '../../lib/api';
import { fmtDay, type DayKey } from '../../lib/dates';
import { money2 } from '../../lib/money';
import { useHousehold } from '../../state/household';
import { useUi } from '../../state/ui';
import { fromKind, kindOf, KindOptions } from '../budget/TransactionsTable';

interface RemoteUpload {
  id: string;
  status: 'reading' | 'ready' | 'added' | 'failed';
  error: string | null;
  found: { date: DayKey; description: string; amount_cents: number; category: string | null }[];
}
interface Row {
  date: DayKey;
  description: string;
  amount: number;
  /** As in the transactions table: a category, a refund to one, or income. '' until someone picks. */
  kind: string;
  keep: boolean;
}

const POLL_MS = 1500;
const GIVE_UP_MS = 2 * 60_000;
/** The kept rows are added by the worker, a few seconds after this pop-up closes. */
const SHOW_AFTER_MS = [4000, 12_000];

const wait = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));

/** The reader's guess at a category, when it is one the household has. */
function guessKind(name: string | null, amount: number, categories: Category[]) {
  const category = categories.find((c) => c.toLowerCase() === name?.trim().toLowerCase());
  if (category) return kindOf({ category, amount });
  return amount > 0 ? INCOME : '';
}

/**
 * Statement upload: the picture goes to the backend, which reads it and deletes it, and the rows it
 * found are checked here before any of them are added. Closing without adding throws them away.
 */
export function UploadDialog() {
  const { categories, base, sync } = useHousehold();
  const { setDialog, toast } = useUi();
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState('');
  const [rows, setRows] = useState<Row[] | null>(null);
  const [error, setError] = useState('');
  const [adding, setAdding] = useState(false);
  const upload = useRef('');
  const added = useRef(false);
  const names = useRef(categories);
  names.current = categories;

  useEffect(() => {
    if (!file) return;
    let open = true;
    const url = file.type.startsWith('image/') ? URL.createObjectURL(file) : '';
    setPreview(url);
    const discard = () => {
      if (upload.current && !added.current) void api('DELETE', `${base}/uploads/${upload.current}`).catch(() => {});
      upload.current = '';
    };
    const read = async () => {
      const body = new FormData();
      body.append('file', file);
      let up = await api<RemoteUpload>('POST', `${base}/uploads`, body);
      upload.current = up.id;
      const started = Date.now();
      while (open && up.status === 'reading') {
        if (Date.now() - started > GIVE_UP_MS) throw new ApiError(504, 'Reading it is taking too long. Try again later.');
        await wait(POLL_MS);
        up = await api<RemoteUpload>('GET', `${base}/uploads/${up.id}`);
      }
      if (!open) return discard();
      if (up.status !== 'ready') throw new ApiError(422, up.error || "Couldn't read that picture.");
      setRows(up.found.map((r) => ({ date: r.date, description: r.description, amount: r.amount_cents, kind: guessKind(r.category, r.amount_cents, names.current), keep: true })));
    };
    read().catch((e) => {
      discard();
      if (!open) return;
      setError(e instanceof ApiError ? e.message : 'Something went wrong. Try again.');
      setFile(null);
    });
    return () => {
      open = false;
      discard();
      if (url) URL.revokeObjectURL(url);
    };
  }, [file, base]);

  const pick = (f: File | undefined) => {
    if (!f) return;
    setError('');
    setFile(f);
  };
  const change = (n: number, c: Partial<Row>) => {
    setError('');
    setRows((rs) => rs && rs.map((r, i) => (i === n ? { ...r, ...c } : r)));
  };

  const add = async () => {
    const kept = (rows ?? []).filter((r) => r.keep);
    if (kept.some((r) => !r.kind)) return setError('Pick a category for each row you keep.');
    const ids = new Map((await api<{ id: string; name: string }[]>('GET', `${base}/budget/categories`)).map((c) => [c.name, c.id]));
    await api('POST', `${base}/uploads/${upload.current}/add`, {
      rows: kept.map((r) => {
        const { category, amount } = fromKind(r.kind, r.amount);
        return { date: r.date, description: r.description, amount_cents: amount, is_income: category === INCOME, category_id: ids.get(category) ?? null };
      }),
    });
    added.current = true;
    setDialog(null);
    toast({ type: 'task', title: `Added ${kept.length} transaction${kept.length === 1 ? '' : 's'}`, body: 'They show on the calendar days and in the budget sheet in a few seconds.' });
    for (const ms of SHOW_AFTER_MS) window.setTimeout(() => void sync.refresh(), ms);
  };
  const onAdd = () => {
    setAdding(true);
    add()
      .catch((e) => setError(e instanceof ApiError ? e.message : 'Something went wrong. Try again.'))
      .finally(() => setAdding(false));
  };

  if (rows) {
    return (
      <>
        <span className="tag" style={{ ['--k' as string]: 'var(--c3)' }}>Import</span>
        <h2>Found {rows.length} transaction{rows.length === 1 ? '' : 's'}</h2>
        {preview && <img className="prev" src={preview} alt="Uploaded statement" />}
        <p>Uncheck anything you don't want added, and check each category.</p>
        <ul className="mitems found">
          {rows.map((r, i) => (
            <li key={i}>
              <input type="checkbox" id={`found-${i}`} checked={r.keep} onChange={(e) => change(i, { keep: e.target.checked })} />
              <label htmlFor={`found-${i}`} style={{ padding: '6px 0' }}>
                {r.description}
                <small style={{ display: 'block', color: 'var(--mute)' }}>{fmtDay(r.date)}</small>
              </label>
              <select value={r.kind} onChange={(e) => change(i, { kind: e.target.value })} aria-label={`Category: ${r.description}`}>
                <option value="" disabled>Choose one</option>
                <KindOptions categories={categories} />
              </select>
              <b className={r.amount > 0 ? 'inc' : ''}>{r.amount > 0 ? '+' : ''}{money2(r.amount)}</b>
            </li>
          ))}
        </ul>
        <p className="ferr" role="alert">{error}</p>
        <div className="row">
          <button className="pri" onClick={onAdd} disabled={adding || !rows.some((r) => r.keep)}>Add to budget and calendar</button>
          <button className="ghost" onClick={() => setDialog(null)}>Cancel</button>
        </div>
      </>
    );
  }

  if (file) {
    return (
      <>
        <span className="tag" style={{ ['--k' as string]: 'var(--c1)' }}>Import</span>
        <h2>Reading {file.name}</h2>
        {preview && <img className="prev" src={preview} alt="Uploaded statement" />}
        <p className="note" role="status">Finding transactions…</p>
        <div className="row"><button className="ghost" onClick={() => setDialog(null)}>Cancel</button></div>
      </>
    );
  }

  return (
    <>
      <span className="tag" style={{ ['--k' as string]: 'var(--c1)' }}>Import</span>
      <h2>Upload a statement</h2>
      <p>Add a photo or screenshot of a bank statement or transaction list. The app reads it, then you choose which transactions to add to the budget and the calendar.</p>
      <label
        className="drop"
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => {
          e.preventDefault();
          pick(e.dataTransfer.files[0]);
        }}
      >
        Drop an image here, or choose one
        <input type="file" accept="image/png,image/jpeg,image/webp,image/heic,.pdf" onChange={(e) => pick(e.target.files?.[0])} />
      </label>
      <p className="ferr" role="alert">{error}</p>
      <p className="note">The picture is deleted as soon as it has been read.</p>
      <div className="row"><button className="ghost" onClick={() => setDialog(null)}>Cancel</button></div>
    </>
  );
}
