import { useId, useRef, useState, type KeyboardEvent } from 'react';
import { money2, parseCents } from '../lib/money';

interface Props {
  cents: number;
  label: string;
  /** Gets the amount typed, always 0 or more. */
  onCommit: (cents: number) => void;
  className?: string;
  /** Shown while not editing, when it needs more than the plain amount. */
  display?: string;
}

/** A table cell that reads as money and edits as a number. Anything that isn't an amount says so and changes nothing. */
export function MoneyCell({ cents, label, onCommit, className = '', display }: Props) {
  const raw = (Math.abs(cents) / 100).toFixed(2);
  const [draft, setDraft] = useState<string | null>(null);
  const [error, setError] = useState(false);
  const ref = useRef<HTMLInputElement>(null);
  const errId = useId();

  const commit = () => {
    const v = draft === null ? null : parseCents(draft);
    setDraft(null);
    if (v === null || v < 0) return setError(true);
    if (v !== Math.abs(cents)) onCommit(v);
  };

  return (
    <>
      <input
        ref={ref}
        className={`n ${className}`}
        data-col="amount"
        inputMode="decimal"
        aria-label={label}
        aria-invalid={error || undefined}
        aria-describedby={error ? errId : undefined}
        value={draft ?? display ?? money2(cents)}
        onFocus={() => {
          setError(false);
          setDraft(raw);
          requestAnimationFrame(() => ref.current?.select());
        }}
        onChange={(e) => setDraft(e.target.value)}
        onBlur={commit}
        onKeyDown={(e) => {
          if (e.key === 'Escape') setDraft(raw);
          nextRowOnEnter(e);
        }}
      />
      {error && <span className="cellerr" id={errId} role="alert">Not changed. Type an amount like 42.50.</span>}
    </>
  );
}

/** Enter saves a cell and moves down to the same column in the next row, as a spreadsheet does. */
export function nextRowOnEnter(e: KeyboardEvent<HTMLInputElement>) {
  if (e.key !== 'Enter') return;
  const el = e.currentTarget;
  const col = [...(el.closest('table')?.querySelectorAll<HTMLInputElement>(`input[data-col="${el.dataset.col}"]`) ?? [])];
  const next = col[col.indexOf(el) + 1];
  if (next) next.focus();
  else el.blur();
}
