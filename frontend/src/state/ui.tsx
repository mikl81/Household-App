import { createContext, useCallback, useContext, useMemo, useRef, useState, type ReactNode } from 'react';
import { firstOfMonth, type DayKey } from '../lib/dates';
import type { EditableType, ItemType } from '../data/types';

/** Which pop-up is open. Only one at a time, like the prototype. */
export type Dialog =
  | { kind: 'item'; id: number }
  | { kind: 'day'; date: DayKey }
  | { kind: 'form'; id?: number; date?: DayKey; type?: EditableType }
  | { kind: 'upload' }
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
  const [month, setMonth] = useState(() => firstOfMonth(new Date()));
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
  const shiftMonth = useCallback((n: number) => setMonth((m) => new Date(m.getFullYear(), m.getMonth() + n, 1)), []);

  return useMemo(
    () => ({ dialog, setDialog, month, setMonth, shiftMonth, calendarMode, setCalendarMode, panelOpen, setPanelOpen, toasts, toast, dismissToast }),
    [dialog, month, shiftMonth, calendarMode, panelOpen, toasts, toast, dismissToast],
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
