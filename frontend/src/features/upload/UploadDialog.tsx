import { useEffect, useState } from 'react';
import type { Transaction } from '../../data/types';
import { dayKey, fmtDay, monthKey, parseDay, TODAY } from '../../lib/dates';
import { money2 } from '../../lib/money';
import { useHousehold } from '../../state/household';
import { useUi } from '../../state/ui';

type Found = Omit<Transaction, 'id'>;

/**
 * Statement upload. In production the image goes to the budget module's
 * ImportSource for OCR; here reading is simulated and returns sample rows.
 */
function sampleFound(month: Date): Found[] {
  const y = month.getFullYear();
  const m = month.getMonth();
  const last = TODAY.startsWith(monthKey(month)) ? parseDay(TODAY).getDate() : new Date(y, m + 1, 0).getDate();
  const d = (back: number) => dayKey(y, m, Math.max(1, last - back));
  return [
    { date: d(0), description: 'Whole Foods Market', category: 'Groceries', amount: -8734, source: 'upload' },
    { date: d(1), description: 'Chevron 0421', category: 'Transport', amount: -5212, source: 'upload' },
    { date: d(1), description: 'Netflix.com', category: 'Fun', amount: -1549, source: 'upload' },
    { date: d(2), description: 'Target T-1123', category: 'Kids', amount: -4318, source: 'upload' },
    { date: d(3), description: 'Venmo from Sam', category: 'Income', amount: 4000, source: 'upload' },
  ];
}

export function UploadDialog() {
  const { addTransactions } = useHousehold();
  const { setDialog, toast, month } = useUi();
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState('');
  const [progress, setProgress] = useState(0);
  const [found, setFound] = useState<Found[] | null>(null);
  const [keep, setKeep] = useState<boolean[]>([]);

  useEffect(() => {
    if (!file) return;
    const url = file.type.startsWith('image/') ? URL.createObjectURL(file) : '';
    setPreview(url);
    setProgress(0);
    const t = window.setInterval(() => {
      setProgress((p) => {
        if (p + 12 >= 100) {
          window.clearInterval(t);
          const rows = sampleFound(month);
          setFound(rows);
          setKeep(rows.map(() => true));
        }
        return p + 12;
      });
    }, 180);
    return () => {
      window.clearInterval(t);
      if (url) URL.revokeObjectURL(url);
    };
  }, [file, month]);

  const add = () => {
    const rows = (found ?? []).filter((_, i) => keep[i]);
    addTransactions(rows);
    setDialog(null);
    toast({ type: 'task', title: `Added ${rows.length} transactions`, body: 'They now show on the calendar days and in the budget sheet.' });
  };

  if (found) {
    return (
      <>
        <span className="tag" style={{ ['--k' as string]: 'var(--c3)' }}>Import</span>
        <h2>Found {found.length} transactions</h2>
        {preview && <img className="prev" src={preview} alt="Uploaded statement" />}
        <p>Uncheck anything you don't want added. You can fix categories later in the budget sheet.</p>
        <ul className="mitems">
          {found.map((t, i) => (
            <li key={i}>
              <input type="checkbox" id={`found-${i}`} checked={keep[i]} onChange={(e) => setKeep((k) => k.map((v, j) => (j === i ? e.target.checked : v)))} />
              <label htmlFor={`found-${i}`} style={{ marginRight: 'auto', padding: '6px 0' }}>
                {t.description}
                <small style={{ display: 'block', color: 'var(--mute)' }}>{fmtDay(t.date)} · {t.category}</small>
              </label>
              <b className={t.amount > 0 ? 'inc' : ''}>{t.amount > 0 ? '+' : ''}{money2(t.amount)}</b>
            </li>
          ))}
        </ul>
        <div className="row">
          <button className="pri" onClick={add}>Add to budget and calendar</button>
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
        <div className="pbar"><i style={{ width: `${Math.min(progress, 100)}%` }} /></div>
        <p className="note">{progress < 40 ? 'Finding transactions…' : progress < 80 ? 'Matching categories…' : 'Almost done…'}</p>
        <div className="row"><button className="ghost" onClick={() => setDialog(null)}>Cancel</button></div>
      </>
    );
  }

  return (
    <>
      <span className="tag" style={{ ['--k' as string]: 'var(--c1)' }}>Import</span>
      <h2>Upload a statement</h2>
      <p>Add a photo or screenshot of a bank statement or transaction list. The app reads it and adds each transaction to the budget and the calendar.</p>
      <label
        className="drop"
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => {
          e.preventDefault();
          const f = e.dataTransfer.files[0];
          if (f) setFile(f);
        }}
      >
        Drop an image here, or choose one
        <input type="file" accept="image/*,.pdf" onChange={(e) => e.target.files?.[0] && setFile(e.target.files[0])} />
      </label>
      <p className="note">Prototype: reading is simulated, and any image returns the same sample transactions.</p>
      <div className="row"><button className="ghost" onClick={() => setDialog(null)}>Cancel</button></div>
    </>
  );
}
