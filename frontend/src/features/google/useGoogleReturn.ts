import { useEffect } from 'react';
import { useUi } from '../../state/ui';

/** What the backend says in ?google= when it sends someone back from Google's page. */
const PROBLEMS: Record<string, string> = {
  cancelled: 'Nothing was connected.',
  incomplete: 'Google needs both boxes ticked: seeing your calendars and seeing their events. Try again and leave both on.',
  expired: 'That took too long, or was started on another device. Try again.',
  'signed-out': "You weren't signed in to the app in this browser. Sign in here, then connect again.",
  failed: "Google didn't answer as expected. Try again in a minute.",
};

/** After connecting a Google account: opens Settings to choose calendars, or says what went wrong. */
export function useGoogleReturn() {
  const { setDialog, toast } = useUi();
  useEffect(() => {
    const url = new URL(window.location.href);
    const outcome = url.searchParams.get('google');
    if (!outcome) return;
    // Taken out of the address, so a reload doesn't say it again.
    url.searchParams.delete('google');
    window.history.replaceState(null, '', url);
    if (outcome === 'connected') toast({ type: 'event', label: 'Google Calendar', title: 'Connected', body: 'Now choose which calendars to show.' });
    else toast({ type: 'event', label: 'Google Calendar', title: 'Not connected', body: PROBLEMS[outcome] ?? PROBLEMS.failed });
    setDialog({ kind: 'settings', at: 'google' });
  }, [setDialog, toast]);
}
