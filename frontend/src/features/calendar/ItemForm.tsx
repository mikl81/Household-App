import { useEffect, useMemo, useState, type FormEvent } from 'react';
import { CHORE_PICTURES, ChoreIcon, guessPicture } from '../../components/ChoreIcon';
import { TypeIcon } from '../../components/TypeIcon';
import { TYPE_ORDER, TYPES } from '../../data/constants';
import { splitWho } from '../../data/selectors';
import type { ChorePicture, Item, ItemType } from '../../data/types';
import { addDays, dayKey, from24, monthKey, parseDay, shortDay, to24, type DayKey } from '../../lib/dates';
import { money2, parseCents } from '../../lib/money';
import { useHousehold } from '../../state/household';
import { useUi } from '../../state/ui';
import { ColorWheel } from './ColorWheel';

interface Props {
  item?: Item;
  date?: DayKey;
  type?: ItemType;
}

type Repeat = 'none' | 'weekly' | 'biweekly' | 'monthly';
const REPEATS: { id: Repeat; label: string }[] = [
  { id: 'none', label: "Doesn't repeat" },
  { id: 'weekly', label: 'Every week' },
  { id: 'biweekly', label: 'Every 2 weeks' },
  { id: 'monthly', label: 'Every month' },
];
/** The same limit as the backend, which makes the dates; the ones here are for the count and the message. */
const MAX_REPEATS = 400;
const EVERYONE = 'Everyone';

/** Every date from start to until (inclusive) at the chosen interval. Monthly keeps the day of the month where it can. */
function occurrences(start: DayKey, until: DayKey, repeat: Repeat): DayKey[] {
  if (repeat === 'none' || until < start) return [start];
  const out: DayKey[] = [];
  const s = parseDay(start);
  for (let n = 0; out.length < MAX_REPEATS; n++) {
    let k: DayKey;
    if (repeat === 'monthly') {
      const last = new Date(s.getFullYear(), s.getMonth() + n + 1, 0).getDate();
      k = dayKey(s.getFullYear(), s.getMonth() + n, Math.min(s.getDate(), last));
    } else k = addDays(start, n * (repeat === 'weekly' ? 7 : 14));
    if (k > until) break;
    out.push(k);
  }
  return out;
}

type Field = 'title' | 'date' | 'amount' | 'category' | 'until';

/**
 * Add or edit anything on the calendar. The essentials come first (what, which kind, when, who
 * or how much); Where, Notes and Colour wait behind "More details". A bill trades Time and Who
 * for an amount and a budget category; income trades Time for an amount.
 */
export function ItemForm({ item, date, type }: Props) {
  const { addItem, updateItem, deleteItem, members, categories } = useHousehold();
  const { setDialog, toast, month, setDay, formDirty } = useUi();
  const editing = !!item;
  const start = item?.date ?? date ?? '';
  const initial = useMemo(
    () => ({
      title: item?.title ?? '',
      type: item?.type ?? type ?? 'event',
      date: start,
      time: to24(item?.time ?? ''),
      who: item && item.type !== 'bill' ? splitWho(item.who) : [],
      where: item?.where ?? '',
      notes: item?.notes ?? '',
      color: item?.color ?? null,
      picture: item?.picture,
      amount: item?.amount != null ? (item.amount / 100).toFixed(2) : '',
      category: item?.category ?? '',
      repeat: 'none' as Repeat,
      until: start ? addDays(start, 90) : '',
    }),
    // The form is keyed by the dialog, so these only matter on first render.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [],
  );
  const [f, setF] = useState(initial);
  /** For one date of a repeat: whether saving or deleting also covers the dates after it. */
  const [later, setLater] = useState(false);
  const [saving, setSaving] = useState(false);
  const [errors, setErrors] = useState<Partial<Record<Field, string>>>({});
  const set = <K extends keyof typeof f>(k: K, v: (typeof f)[K]) => {
    setF((x) => ({ ...x, [k]: v }));
    if (k in errors) setErrors((e) => ({ ...e, [k]: undefined }));
  };
  const bill = f.type === 'bill';
  const income = f.type === 'income';
  const hasAmount = bill || income;

  // Tell the dialog host about unsaved typing, so a stray tap outside asks before discarding it.
  const dirty = JSON.stringify(f) !== JSON.stringify(initial);
  useEffect(() => {
    formDirty.current = dirty;
  }, [dirty, formDirty]);
  useEffect(
    () => () => {
      formDirty.current = false;
    },
    [formDirty],
  );

  // Members first, then anyone this item already names who isn't a member.
  const people = [...members, ...f.who.filter((w) => w !== EVERYONE && !members.includes(w))];
  const toggleWho = (p: string) =>
    set('who', p === EVERYONE ? (f.who.includes(EVERYONE) ? [] : [EVERYONE]) : f.who.includes(p) ? f.who.filter((w) => w !== p) : [...f.who.filter((w) => w !== EVERYONE), p]);

  const save = async (e?: FormEvent) => {
    e?.preventDefault();
    const title = f.title.trim();
    const cents = parseCents(f.amount);
    const errs: Partial<Record<Field, string>> = {};
    if (!title) errs.title = bill ? 'Name the bill, like "Water bill".' : income ? 'Name it, like "Paycheck".' : 'Give it a title.';
    if (!f.date) errs.date = bill ? 'Pick the date it is due.' : income ? 'Pick the date you expect it.' : 'Pick a date.';
    // An imported bill or paycheck can be saved while its amount or category is still unknown.
    const amountLater = !!item?.source && !f.amount.trim();
    if (hasAmount && !amountLater && (cents === null || cents <= 0)) errs.amount = bill ? 'Enter the amount due, like 89.99.' : 'Enter the amount you expect, like 2500.';
    if (bill && !f.category && !item?.source) errs.category = 'Pick the budget this bill comes out of.';
    if (!editing && f.repeat !== 'none' && f.until < f.date) errs.until = 'The last date has to be on or after the first.';
    setErrors(errs);
    const bad = (['title', 'date', 'amount', 'category', 'until'] as Field[]).find((k) => errs[k]);
    if (bad) {
      document.getElementById(`f-${bad}`)?.focus();
      return;
    }

    const base = { title, type: f.type, notes: f.notes.trim(), color: f.color, picture: f.type === 'chore' ? f.picture : undefined };
    // A bill's Who is its category, so lists that show "who" read sensibly for bills too.
    const data = bill
      ? { ...base, time: '', who: f.category, where: '', amount: cents ?? undefined, category: f.category }
      : income
        ? { ...base, time: '', who: f.who.join(', '), where: '', amount: cents ?? undefined, category: undefined }
        : { ...base, time: from24(f.time), who: f.who.join(', '), where: f.where.trim(), amount: undefined, category: undefined };
    // The other dates may have changes of their own, so they only get what was changed here.
    const changed = Object.fromEntries(Object.entries({ ...data, date: f.date }).filter(([k, v]) => v !== item?.[k as keyof Item])) as Partial<Item>;
    const dates = editing ? [f.date] : occurrences(f.date, f.until, f.repeat);
    setSaving(true);
    const ok = item
      ? await updateItem(item.id, changed, later)
      : await addItem({ ...data, date: f.date, done: false }, f.repeat === 'none' ? undefined : { every: f.repeat, until: f.until });
    setSaving(false);
    // The form stays open with everything typed, so it can be tried again.
    if (!ok) return;

    formDirty.current = false;
    if (!f.date.startsWith(monthKey(month))) setDay(f.date);
    setDialog(null);
    const when = bill ? `${cents === null ? '' : `${money2(cents)} `}due ${shortDay(f.date)}`
      : income ? `${cents === null ? '' : `${money2(cents)} `}expected ${shortDay(f.date)}` : `${shortDay(f.date)}${data.time ? ` at ${data.time}` : ''}`;
    const repeated = dates.length > 1 ? `, ${dates.length} times until ${shortDay(dates[dates.length - 1])}` : '';
    toast({ type: f.type, title: editing ? 'Changes saved' : bill ? 'Bill added' : `${TYPES[f.type].name} added`, body: `${title} · ${when}${later ? ' and later dates' : repeated}` });
  };

  const remove = () => {
    if (!item) return;
    formDirty.current = false;
    setDialog({ kind: 'day', date: item.date });
    const { id: _id, ...rest } = item;
    void deleteItem(item.id, later).then((ok) => {
      // Putting back every date isn't offered; the button said how far it goes.
      if (ok) toast({ type: item.type, title: 'Deleted', body: `${item.title}${later ? `, from ${shortDay(item.date)} on` : ''}`, undo: later ? undefined : () => addItem(rest) });
    });
  };

  const err = (k: Field) =>
    errors[k] ? (
      <span className="ferr" id={`e-${k}`}>
        {errors[k]}
      </span>
    ) : null;
  const invalid = (k: Field) => (errors[k] ? { 'aria-invalid': true, 'aria-describedby': `e-${k}` } : {});
  const hasDetails = !!(item?.where || item?.notes || item?.color);

  return (
    <>
      <h2>{editing ? 'Edit details' : bill ? 'Add a bill' : `Add to ${f.date ? shortDay(f.date) : 'the calendar'}`}</h2>
      <form className="form" onSubmit={save} noValidate>
        <fieldset className="full typepick">
          <legend>What is it?</legend>
          {TYPE_ORDER.map((t) => (
            <label key={t} style={{ ['--k' as string]: TYPES[t].color }}>
              <input type="radio" name="type" value={t} checked={f.type === t} onChange={() => set('type', t)} />
              <TypeIcon type={t} size={20} />
              {t === 'bill' ? 'Bill' : TYPES[t].name}
            </label>
          ))}
        </fieldset>
        <label className="full">
          Title
          <input id="f-title" value={f.title} onChange={(e) => set('title', e.target.value)} placeholder={bill ? 'e.g. Water bill' : income ? 'e.g. Paycheck' : "e.g. Grandma's birthday dinner"} maxLength={200} autoFocus {...invalid('title')} />
          {err('title')}
        </label>
        <label>
          {bill ? 'Due date' : income ? 'Expected on' : 'Date'}
          <input id="f-date" type="date" value={f.date} onChange={(e) => set('date', e.target.value)} {...invalid('date')} />
          {err('date')}
        </label>
        {hasAmount && (
            <label>
              {bill ? 'Amount due' : 'Expected amount'}
              <span className="money-in">
                <span aria-hidden="true">$</span>
                <input id="f-amount" value={f.amount} onChange={(e) => set('amount', e.target.value)} inputMode="decimal" placeholder="0.00" {...invalid('amount')} />
              </span>
              {err('amount')}
            </label>
        )}
        {bill ? (
            <label className="full">
              Budget category
              <select id="f-category" value={f.category} onChange={(e) => set('category', e.target.value)} {...invalid('category')}>
                <option value="" disabled>
                  Choose a category
                </option>
                {categories.map((c) => (
                  <option key={c}>{c}</option>
                ))}
              </select>
              {err('category')}
            </label>
        ) : (
          <>
            {!income && (
              <label>
                <span>
                  Time <span className="opt">(optional)</span>
                </span>
                <input type="time" value={f.time} onChange={(e) => set('time', e.target.value)} />
              </label>
            )}
            <fieldset className="full whopick">
              <legend>{income ? <>Whose pay <span className="opt">(optional)</span></> : 'Who'}</legend>
              {[...people, EVERYONE].map((p) => (
                <button type="button" key={p} aria-pressed={f.who.includes(p)} onClick={() => toggleWho(p)}>
                  {p}
                </button>
              ))}
              {!members.length && <span className="opt">Add the people in your household in Settings.</span>}
              {f.type === 'chore' && members.length > 0 && !f.who.length && <span className="opt">No one picked: anyone can do it.</span>}
            </fieldset>
            {f.type === 'chore' && (
              <fieldset className="full picpick">
                <legend>Picture</legend>
                {(Object.keys(CHORE_PICTURES) as ChorePicture[]).map((p) => (
                  <label key={p}>
                    <input type="radio" name="picture" value={p} checked={(f.picture ?? guessPicture(f.title)) === p} onChange={() => set('picture', p)} />
                    <ChoreIcon picture={p} size={26} />
                    {CHORE_PICTURES[p].name}
                  </label>
                ))}
              </fieldset>
            )}
          </>
        )}
        {!editing && (
          <div className="full repeat">
            <label>
              Repeats
              <select value={f.repeat} onChange={(e) => set('repeat', e.target.value as Repeat)}>
                {REPEATS.map((r) => (
                  <option key={r.id} value={r.id}>{r.label}</option>
                ))}
              </select>
            </label>
            {f.repeat !== 'none' && (
              <label>
                Until
                <input id="f-until" type="date" value={f.until} min={f.date} onChange={(e) => set('until', e.target.value)} {...invalid('until')} />
                {err('until')}
              </label>
            )}
            {f.repeat !== 'none' && f.date && f.until >= f.date && (
              <p className="opt full">Adds {occurrences(f.date, f.until, f.repeat).length} {bill ? 'bills' : 'items'}, each one separate so you can change or tick off any of them.</p>
            )}
          </div>
        )}
        <details className="full more-details" open={hasDetails}>
          <summary>More details: {hasAmount ? 'notes and colour' : 'where, notes and colour'}</summary>
          <div className="form">
            {!hasAmount && (
              <label className="full">
                Where
                <input maxLength={255} value={f.where} onChange={(e) => set('where', e.target.value)} />
              </label>
            )}
            <label className="full">
              Notes
              <textarea value={f.notes} onChange={(e) => set('notes', e.target.value)} />
            </label>
            <div className="full">
              <span className="flabel">Colour on the calendar</span>
              <ColorWheel value={f.color} onChange={(c) => set('color', c)} fallback={TYPES[f.type].color} />
            </div>
          </div>
        </details>
        {item?.series && (
          <fieldset className="full which">
            <legend>{item.repeats ? 'This repeats. Change or delete:' : 'This is on several dates. Change or delete:'}</legend>
            <label>
              <input type="radio" name="which" checked={!later} onChange={() => setLater(false)} />
              Only {shortDay(item.date)}
            </label>
            <label>
              <input type="radio" name="which" checked={later} onChange={() => setLater(true)} />
              {shortDay(item.date)} and all later dates
            </label>
            {later && f.date !== item.date && <p className="opt">The new date only moves this one.</p>}
          </fieldset>
        )}
        <div className="row full" style={{ marginTop: 0 }}>
          <button type="submit" className="pri" disabled={saving}>{saving ? 'Saving…' : editing ? 'Save changes' : bill ? 'Add bill' : 'Add'}</button>
          {editing && <button type="button" className="danger" onClick={remove}>{later ? 'Delete this and later' : 'Delete'}</button>}
          <button
            type="button"
            className="ghost"
            onClick={() => {
              formDirty.current = false;
              setDialog(item ? { kind: 'item', id: item.id } : null);
            }}
          >
            Cancel
          </button>
        </div>
      </form>
    </>
  );
}
