import { createContext, useCallback, useContext, useMemo, useRef, useState, type ReactNode } from 'react';
import { addDays, firstOfMonth, parseDay, toDayKey, type DayKey } from '../lib/dates';
import { useNow } from '../lib/useNow';
import type { ItemType } from '../data/types';

/** Which pop-up is open. Only one at a time, like the prototype. */
export type Dialog =
  | { kind: 'item'; id: number }
  | { kind: 'day'; date: DayKey }
  | { kind: 'form'; id?: number; date?: DayKey; type?: ItemType }
  | { kind: 'upload' }
  | { kind: 'category'; name: string }
  | { kind: 'settings' }
  | null;

export interface Toast {
  key: number;
  type: ItemType;
  label?: string;
  title: string;
  body: string;
  /** An item the toast acts on (Done, Snooze, View). */
  itemId?: number;
  /** Puts back what the toast reports, such as a deleted item. */
  undo?: () => void;
  /** Ticks in a row share one toast, which counts them and undoes the last. */
  ticks?: number;
}

/** How long a toast offers Undo. Lists keep a ticked row in place for as long. */
export const UNDO_MS = 9000;
/** A reminder steps aside after this; the item stays under the bell. */
const REMINDER_MS = 20_000;
const MAX_TOASTS = 2;

function useUiState() {
  const [dialog, setDialog] = useState<Dialog>(null);
  // The universal date selector in the header. null follows the real today, so a shared
  // iPad left open overnight moves on by itself; picking a date pins it until "Today".
  const now = useNow();
  const today = toDayKey(now);
  const [picked, setPicked] = useState<DayKey | null>(null);
  const day = picked ?? today;
  const month = useMemo(() => firstOfMonth(parseDay(day)), [day]);
  const setDay = useCallback((k: DayKey | null) => setPicked(k), []);
  const goToday = useCallback(() => setPicked(null), []);
  const shiftDay = useCallback((n: number) => setPicked((p) => addDays(p ?? toDayKey(new Date()), n)), []);
  // The calendar can shade each past day by what was spent, behind its plans.
  const [shadeSpending, setShadeSpending] = useState(false);
  // An open form with unsaved typing registers here, so a stray tap outside it can't throw the typing away.
  const formDirty = useRef(false);
  const [panelOpen, setPanelOpen] = useState(false);
  const [toasts, setToasts] = useState<Toast[]>([]);
  const nextKey = useRef(1);

  const dismissToast = useCallback((key: number) => setToasts((t) => t.filter((x) => x.key !== key)), []);
  const toast = useCallback(
    (t: Omit<Toast, 'key'>) => {
      const key = nextKey.current++;
      setToasts((list) => {
        const last = t.ticks ? list.find((x) => x.ticks) : undefined;
        const n = (last?.ticks ?? 0) + (t.ticks ?? 0);
        const next = last ? { ...t, key, ticks: n, title: `${n} things ticked off`, body: `Last one: ${t.title}.` } : { ...t, key };
        return [...list.filter((x) => x !== last), next].slice(-MAX_TOASTS);
      });
      setTimeout(() => dismissToast(key), t.itemId ? REMINDER_MS : t.undo ? UNDO_MS : 4000);
    },
    [dismissToast],
  );
  /** Moves the selection by whole months, keeping the day of the month where it can (Jan 31 + 1 → Feb 28). */
  const shiftMonth = useCallback(
    (n: number) =>
      setPicked((p) => {
        const d = parseDay(p ?? toDayKey(new Date()));
        const last = new Date(d.getFullYear(), d.getMonth() + n + 1, 0).getDate();
        return toDayKey(new Date(d.getFullYear(), d.getMonth() + n, Math.min(d.getDate(), last)));
      }),
    [],
  );

  return useMemo(
    () => ({ dialog, setDialog, now, today, day, isToday: day === today, setDay, goToday, shiftDay, month, shiftMonth, shadeSpending, setShadeSpending, formDirty, panelOpen, setPanelOpen, toasts, toast, dismissToast }),
    [dialog, now, today, day, setDay, goToday, shiftDay, month, shiftMonth, shadeSpending, panelOpen, toasts, toast, dismissToast],
  );
}

type Ui = ReturnType<typeof useUiState>;
const UiContext = createContext<Ui | null>(null);

export function UiProvider({ children }: { children: ReactNode }) {
  const ui = useUiState();
  return <UiContext.Provider value={ui}>{children}</UiContext.Provider>;
}

export function useUi(): Ui {
  const u = useContext(UiContext);
  if (!u) throw new Error('useUi must be used inside UiProvider');
  return u;
}
