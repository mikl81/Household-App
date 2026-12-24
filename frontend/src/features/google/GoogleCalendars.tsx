import { useEffect, useRef, useState } from 'react';
import { api, ApiError } from '../../lib/api';
import { useHousehold } from '../../state/household';

interface Account {
  id: string;
  member_name: string;
  mine: boolean;
  email: string | null;
  needs_reconnect: boolean;
  synced_at: string | null;
  calendars: { id: string; name: string; color: string | null; shown: boolean }[];
}
interface Status {
  ready: boolean;
  app_url: string;
  accounts: Account[];
}

const clock = (iso: string) => new Date(iso).toLocaleString('en-US', { weekday: 'short', hour: 'numeric', minute: '2-digit' });
const message = (e: unknown) => (e instanceof ApiError ? e.message : 'Something went wrong. Try again.');
/** Google only sends people back to the one address it was told about. */
const isHere = (address: string) => {
  try {
    return new URL(address).origin === window.location.origin;
  } catch {
    return false;
  }
};

/** Settings: connect your Google account and choose which of its calendars everyone at home sees. */
export function GoogleCalendars({ scrollTo }: { scrollTo: boolean }) {
  const { base, sync } = useHousehold();
  const [status, setStatus] = useState<Status | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    let open = true;
    api<Status>('GET', `${base}/google`)
      .then((s) => open && setStatus(s))
      .catch((e) => open && setError(message(e)));
    return () => {
      open = false;
    };
  }, [base]);

  // Once it has its full height, so all of it comes into view.
  const section = useRef<HTMLElement>(null);
  const ready = !!status;
  useEffect(() => {
    if (scrollTo && ready) section.current?.scrollIntoView({ block: 'start' });
  }, [scrollTo, ready]);

  /** Runs one change, then shows its result here and on the calendar. */
  const run = async (work: () => Promise<Status>) => {
    setBusy(true);
    setError('');
    try {
      setStatus(await work());
      void sync.refresh();
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  };
  const connect = async () => {
    setBusy(true);
    setError('');
    try {
      window.location.href = (await api<{ url: string }>('POST', `${base}/google/connect`)).url;
    } catch (e) {
      setError(message(e));
      setBusy(false);
    }
  };
  /** The tick shows straight away; copying the events from Google can take a few seconds. */
  const show = (id: string, shown: boolean) => {
    const tick = (to: boolean) =>
      setStatus((s) => s && { ...s, accounts: s.accounts.map((a) => ({ ...a, calendars: a.calendars.map((c) => (c.id === id ? { ...c, shown: to } : c)) })) });
    tick(shown);
    return run(async () => {
      try {
        return await api<Status>('PATCH', `${base}/google/calendars/${id}`, { shown });
      } catch (e) {
        tick(!shown);
        throw e;
      }
    });
  };
  const disconnect = (a: Account) =>
    run(async () => {
      await api('DELETE', `${base}/google/accounts/${a.id}`);
      return { ...status!, accounts: status!.accounts.filter((x) => x.id !== a.id) };
    });

  const mine = status?.accounts.filter((a) => a.mine) ?? [];
  const others = status?.accounts.filter((a) => !a.mine && a.calendars.length) ?? [];

  return (
    <section ref={section} className="google" aria-busy={busy}>
      <h3>Google Calendar</h3>
      {!status && !error && <p className="note">Loading…</p>}
      {status && !status.ready && <p className="note">Not set up on this server yet. The steps are in HOSTING.md, under "Show Google Calendar events".</p>}
      {status?.ready && (
        <>
          {mine.map((a) => (
            <div key={a.id} className="gaccount">
              <p>
                <b>{a.email}</b>
                <small>{a.needs_reconnect ? 'Google stopped sharing with the app. Connect again to keep it up to date.' : a.synced_at ? `Checked ${clock(a.synced_at)}` : 'Tick the calendars everyone at home should see.'}</small>
              </p>
              {a.calendars.map((c) => (
                <label key={c.id}>
                  <input
                    type="checkbox"
                    checked={c.shown}
                    disabled={busy || a.needs_reconnect}
                    onChange={(e) => void show(c.id, e.target.checked)}
                  />
                  <i style={{ background: c.color ?? 'var(--mute)' }} aria-hidden="true" />
                  {c.name}
                </label>
              ))}
              <div className="row">
                {!a.needs_reconnect && <button disabled={busy} onClick={() => void run(() => api<Status>('POST', `${base}/google/sync`))}>Check Google now</button>}
                <button className="ghost" disabled={busy} onClick={() => void disconnect(a)}>Disconnect<span className="sr-only"> {a.email}</span></button>
              </div>
            </div>
          ))}
          {others.map((a) => (
            <p key={a.id} className="note">{a.member_name} shares {a.calendars.map((c) => c.name).join(', ')}.{a.needs_reconnect && ' It needs connecting again.'}</p>
          ))}
          {isHere(status.app_url) ? (
            <button disabled={busy} onClick={() => void connect()}>
              {mine.some((a) => a.needs_reconnect) ? 'Connect again' : mine.length ? 'Connect another Google account' : 'Connect my Google Calendar'}
            </button>
          ) : (
            <p className="note">To connect an account, open the app at <a href={status.app_url}>{status.app_url}</a>.</p>
          )}
          <p className="note">The app can only read Google Calendar. Everyone in the household sees the calendars you tick; events marked private show as "Busy".</p>
        </>
      )}
      <p className="err" role="alert">{error}</p>
    </section>
  );
}
