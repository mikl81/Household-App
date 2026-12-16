import { useState, type FormEvent } from 'react';
import { EDITABLE_TYPES, PEOPLE, TYPES } from '../../data/constants';
import type { EditableType, Item } from '../../data/types';
import { firstOfMonth, from24, monthKey, parseDay, shortDay, to24, type DayKey } from '../../lib/dates';
import { useHousehold } from '../../state/household';
import { useUi } from '../../state/ui';
import { ColorWheel } from './ColorWheel';

interface Props {
  item?: Item;
  date?: DayKey;
  type?: EditableType;
}

/** Add or edit an event, task, errand or chore. */
export function ItemForm({ item, date, type }: Props) {
  const { addItem, updateItem, deleteItem } = useHousehold();
  const { setDialog, toast, month, setMonth } = useUi();
  const editing = !!item;
  const [f, setF] = useState({
    title: item?.title ?? '',
    type: (item?.type as EditableType) ?? type ?? 'event',
    date: item?.date ?? date ?? '',
    time: to24(item?.time ?? ''),
    who: item?.who ?? '',
    where: item?.where ?? '',
    notes: item?.notes ?? '',
    color: item?.color ?? null,
  });
  const [error, setError] = useState('');
  const set = <K extends keyof typeof f>(k: K, v: (typeof f)[K]) => setF((x) => ({ ...x, [k]: v }));

  const save = (e?: FormEvent) => {
    e?.preventDefault();
    const title = f.title.trim();
    if (!title) return setError('Give it a title.');
    if (!f.date) return setError('Pick a date.');
    const data = { title, type: f.type, date: f.date, time: from24(f.time), who: f.who.trim(), where: f.where.trim(), notes: f.notes.trim(), color: f.color };
    if (item) updateItem(item.id, data);
    else addItem({ ...data, done: false });
    if (!f.date.startsWith(monthKey(month))) setMonth(firstOfMonth(parseDay(f.date)));
    setDialog(null);
    toast({ type: f.type, title: editing ? 'Changes saved' : `${TYPES[f.type].name} added`, body: `${title} · ${shortDay(f.date)}${data.time ? ` at ${data.time}` : ''}` });
  };

  const remove = () => {
    if (!item) return;
    deleteItem(item.id);
    setDialog({ kind: 'day', date: item.date });
    toast({ type: item.type, title: 'Deleted', body: item.title });
  };

  return (
    <>
      <span className="tag" style={{ ['--k' as string]: 'var(--c1)' }}>{editing ? 'Edit' : 'New'}</span>
      <h2>{editing ? 'Edit details' : `Add to ${f.date ? shortDay(f.date) : 'the calendar'}`}</h2>
      <form className="form" onSubmit={save} noValidate>
        <label className="full">
          Title
          <input value={f.title} onChange={(e) => set('title', e.target.value)} placeholder="e.g. Grandma's birthday dinner" required autoFocus />
        </label>
        <label>
          Type
          <select value={f.type} onChange={(e) => set('type', e.target.value as EditableType)}>
            {EDITABLE_TYPES.map((t) => (
              <option key={t} value={t}>{TYPES[t].name}</option>
            ))}
          </select>
        </label>
        <label>
          Date
          <input type="date" value={f.date} onChange={(e) => set('date', e.target.value)} required />
        </label>
        <label>
          Time
          <input type="time" value={f.time} onChange={(e) => set('time', e.target.value)} />
        </label>
        <label>
          Who
          <input list="people" value={f.who} onChange={(e) => set('who', e.target.value)} placeholder="Michael, Jordan…" />
        </label>
        <datalist id="people">
          {[...PEOPLE, 'Everyone'].map((p) => (
            <option key={p} value={p} />
          ))}
        </datalist>
        <label className="full">
          Where
          <input value={f.where} onChange={(e) => set('where', e.target.value)} />
        </label>
        <label className="full">
          Notes
          <textarea value={f.notes} onChange={(e) => set('notes', e.target.value)} />
        </label>
        <div className="full">
          <span className="tag" style={{ ['--k' as string]: 'transparent', marginBottom: 6 }}>Colour on the calendar</span>
          <ColorWheel value={f.color} onChange={(c) => set('color', c)} fallback={TYPES[f.type].color} />
        </div>
        <p className="err" role="alert">{error}</p>
        <div className="row full" style={{ marginTop: 0 }}>
          <button type="submit" className="pri">{editing ? 'Save changes' : 'Add'}</button>
          {editing && <button type="button" className="danger" onClick={remove}>Delete</button>}
          <button type="button" className="ghost" onClick={() => setDialog(null)}>Cancel</button>
        </div>
      </form>
    </>
  );
}
