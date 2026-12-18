import { createContext, useCallback, useContext, useMemo, useRef, useState, type ReactNode } from 'react';
import { addDays, firstOfMonth, parseDay, toDayKey, type DayKey } from '../lib/dates';
import { useNow } from '../lib/useNow';
import type { EditableType, ItemType } from '../data/types';

/** Which pop-up is open. Only one at a time, like the prototype. */
export type Dialog =
  | { kind: 'item'; id: number }
  | { kind: 'day'; date: DayKey }
  | { kind: 'form'; id?: number; date?: DayKey; type?: EditableType }
  | { kind: 'upload' }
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
}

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
  const [calendarMode, setCalendarMode] = useState<'events' | 'spending'>('events');
  const [panelOpen, setPanelOpen] = useState(false);
  const [toasts, setToasts] = useState<Toast[]>([]);
  const nextKey = useRef(1);

  const dismissToast = useCallback((key: number) => setToasts((t) => t.filter((x) => x.key !== key)), []);
  const toast = useCallback(
    (t: Omit<Toast, 'key'>) => {
      const key = nextKey.current++;
      setToasts((list) => [...list, { ...t, key }]);
      if (!t.itemId) setTimeout(() => dismissToast(key), 4000);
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
    () => ({ dialog, setDialog, now, today, day, isToday: day === today, setDay, goToday, shiftDay, month, shiftMonth, calendarMode, setCalendarMode, panelOpen, setPanelOpen, toasts, toast, dismissToast }),
    [dialog, now, today, day, setDay, goToday, shiftDay, month, shiftMonth, calendarMode, panelOpen, toasts, toast, dismissToast],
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
