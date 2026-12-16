import { useState } from 'react';
import { isAppleTouchDevice, isStandalone } from '../../lib/pwa';

const KEY = 'household.installHintDismissed';

/** On iPad/iPhone Safari, explains how to add the app to the Home Screen. Hidden once installed or dismissed. */
export function InstallHint() {
  const [show, setShow] = useState(() => isAppleTouchDevice() && !isStandalone() && localStorage.getItem(KEY) !== '1');
  if (!show) return null;
  return (
    <div className="install" role="note">
      <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
        <path d="M12 3v12M8 7l4-4 4 4" />
        <path d="M6 11H5a1 1 0 0 0-1 1v8a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-8a1 1 0 0 0-1-1h-1" />
      </svg>
      <p>
        <strong>Install Household on this iPad.</strong> Tap the Share button in Safari, then <b>Add to Home Screen</b>. It opens full screen and can send
        bill and chore reminders.
      </p>
      <button
        className="ghost"
        onClick={() => {
          localStorage.setItem(KEY, '1');
          setShow(false);
        }}
      >
        Got it
      </button>
    </div>
  );
}
