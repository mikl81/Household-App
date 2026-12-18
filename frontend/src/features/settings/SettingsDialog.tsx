import { useState } from 'react';
import { applyTheme, getTheme, type Theme } from '../../lib/theme';
import { useHousehold } from '../../state/household';
import { useUi } from '../../state/ui';
import { AppIconPicker } from './AppIconPicker';
import { PushToggle } from '../notifications/PushToggle';
import { useReminders } from '../notifications/useReminders';

const THEMES: { id: Theme; label: string }[] = [
  { id: 'system', label: 'Match device' },
  { id: 'light', label: 'Light' },
  { id: 'dark', label: 'Dark' },
];

const clock = (d: Date) => d.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' });

export function SettingsDialog() {
  const { setDialog } = useUi();
  const { sync } = useHousehold();
  const { showSamples } = useReminders();
  const [theme, setTheme] = useState(getTheme);

  return (
    <div className="settings">
      <h2>Settings</h2>

      <section>
        <h3>Look</h3>
        <div className="seg" role="group" aria-label="Colour theme">
          {THEMES.map((t) => (
            <button
              key={t.id}
              aria-pressed={theme === t.id}
              onClick={() => {
                applyTheme(t.id);
                setTheme(t.id);
              }}
            >
              {t.label}
            </button>
          ))}
        </div>
      </section>

      <section>
        <h3>Home Screen icon</h3>
        <AppIconPicker />
      </section>

      <section>
        <h3>Reminders</h3>
        <PushToggle />
        <button
          onClick={() => {
            setDialog(null);
            showSamples();
          }}
        >
          Show sample pop-up reminders
        </button>
      </section>

      <section>
        <h3>Data</h3>
        <p className="note" style={{ margin: '0 0 10px' }}>
          {sync.online ? `Last updated at ${clock(sync.syncedAt)}.` : `Offline. Showing what was saved at ${clock(sync.syncedAt)}.`}
        </p>
        <button onClick={sync.refresh} disabled={!sync.online}>Refresh now</button>
      </section>

      <div className="row" style={{ justifyContent: 'flex-end' }}>
        <button className="pri" onClick={() => setDialog(null)}>Done</button>
      </div>
    </div>
  );
}
