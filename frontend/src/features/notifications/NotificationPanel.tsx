import { useEffect, useRef } from 'react';
import { money2 } from '../../lib/money';
import { useUi } from '../../state/ui';
import { useNotifications } from './useNotifications';

export function NotificationPanel() {
  const { panelOpen, setPanelOpen, setDialog } = useUi();
  const groups = useNotifications();
  const closeRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!panelOpen) return;
    closeRef.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setPanelOpen(false);
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [panelOpen, setPanelOpen]);

  return (
    <aside className={`panel${panelOpen ? ' on' : ''}`} aria-label="Notifications" inert={!panelOpen}>
      <header>
        <div className="wrap" style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '14px 16px' }}>
          <h2>Notifications</h2>
          <button ref={closeRef} onClick={() => setPanelOpen(false)}>Close</button>
        </div>
      </header>
      <ul className="nlist">
        {groups.map((g) => (
          <li key={g.type}>
            <h3>{g.heading}</h3>
            {g.items.length === 0 && <small>Nothing in the next 7 days.</small>}
            {g.items.map((i) => (
              <button
                key={i.id}
                className="it"
                style={{ margin: '8px 0' }}
                onClick={() => {
                  setPanelOpen(false);
                  setDialog({ kind: 'item', id: i.id });
                }}
              >
                {i.title}
                {i.type === 'bill' && i.amount ? ` · ${money2(i.amount)}` : ''}
                <small>
                  {i.rel}
                  {i.time && ` at ${i.time}`}
                  {i.type === 'chore' && i.who && ` · ${i.who}`}
                </small>
              </button>
            ))}
          </li>
        ))}
      </ul>
      <p className="note pfoot" style={{ margin: 0 }}>Device reminders and sample pop-ups are in Settings.</p>
    </aside>
  );
}
