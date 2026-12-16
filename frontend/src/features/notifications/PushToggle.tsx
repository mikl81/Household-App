import { useEffect, useState } from 'react';
import { disablePush, enablePush, getPushState, type PushState } from '../../lib/pwa';

const NOTES: Partial<Record<PushState, string>> = {
  'needs-install': 'Add Household to your Home Screen to get reminders on this iPad.',
  unsupported: "This browser can't show reminders when the app is closed.",
  'not-configured': 'Device reminders switch on once the server is connected.',
  denied: 'Notifications are blocked. Turn them on in Settings › Notifications › Household.',
};

/** Turns device notifications (web push) on or off. */
export function PushToggle() {
  const [state, setState] = useState<PushState | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    getPushState().then(setState, () => setState('unsupported'));
  }, []);

  if (!state) return null;
  const note = NOTES[state];
  if (note) return <p className="note" style={{ margin: '0 0 10px' }}>{note}</p>;

  const on = state === 'on';
  return (
    <button
      style={{ width: '100%', marginBottom: 10 }}
      className={on ? undefined : 'pri'}
      disabled={busy}
      aria-pressed={on}
      onClick={async () => {
        setBusy(true);
        try {
          setState(await (on ? disablePush() : enablePush()));
        } catch {
          setState(await getPushState());
        } finally {
          setBusy(false);
        }
      }}
    >
      {on ? 'Device reminders on · turn off' : 'Turn on device reminders'}
    </button>
  );
}
