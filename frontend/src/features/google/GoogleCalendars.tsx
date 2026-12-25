import { useEffect, useRef, useState } from 'react';
import { TYPE_ORDER } from '../../data/constants';
import type { ItemType } from '../../data/types';
import { api, ApiError } from '../../lib/api';
import { useHousehold } from '../../state/household';

interface Account {
  id: string;
  member_name: string;
  mine: boolean;
  email: string | null;
  needs_reconnect: boolean;
  synced_at: string | null;
  calendars: { id: string; name: string; color: string | null; shown: boolean; imported: Partial<Record<ItemType, number>> }[];
}
interface Status {
  ready: boolean;
  app_url: string;
  accounts: Account[];
}

const clock = (iso: string) => new Date(iso).toLocaleString('en-US', { weekday: 'short', hour: 'numeric', minute: '2-digit' });
const message = (e: unknown) => (e instanceof ApiError ? e.message : 'Something went wrong. Try again.');
/** "12 events, 3 chores" */
const tally = (n: Partial<Record<ItemType, number>>) =>
  TYPE_ORDER.filter((t) => n[t]).map((t) => `${n[t]} ${t}${n[t] === 1 || t === 'income' ? '' : 's'}`).join(', ');
/** Google only sends people back to the one address it was told about. */
const isHere = (address: string) => {
  try {
    return new URL(address).origin === window.location.origin;
  } catch {
    return false;
  }
};

/** Settings: connect your Google account and choose which of its calendars to import. */
export function GoogleCalendars({ scrollTo }: { scrollTo: boolean }) {
  const { base, sync } = useHousehold();
  const [status, setStatus] = useState<Status | null>(null);
  /** The calendar or account about to stop, while asking what happens to what it brought in. */
  const [stopping, setStopping] = useState<string | null>(null);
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
  /** The tick shows straight away; importing from Google can take a few seconds. */
  const show = (id: string, shown: boolean, remove = false) => {
    setStopping(null);
    const tick = (to: boolean) =>
      setStatus((s) => s && { ...s, accounts: s.accounts.map((a) => ({ ...a, calendars: a.calendars.map((c) => (c.id === id ? { ...c, shown: to } : c)) })) });
    tick(shown);
    return run(async () => {
      try {
        return await api<Status>('PATCH', `${base}/google/calendars/${id}`, { shown, remove });
      } catch (e) {
        tick(!shown);
        throw e;
      }
    });
  };
  const disconnect = (a: Account, remove = false) => {
    setStopping(null);
    return run(async () => {
      await api('DELETE', `${base}/google/accounts/${a.id}?remove=${remove}`);
      return { ...status!, accounts: status!.accounts.filter((x) => x.id !== a.id) };
    });
  };

  const mine = status?.accounts.filter((a) => a.mine) ?? [];
  const others = status?.accounts.filter((a) => !a.mine && a.calendars.length) ?? [];

  return (
    <section ref={section} className="google" aria-busy={busy}>
      <h3>Google Calendar</h3>
      {!status && !error && <p className="note">Loading…</p>}
      {status && !status.ready && <p className="note">Not set up on this server yet. The steps are in HOSTING.md, under "Import from Google Calendar".</p>}
      {status?.ready && (
        <>
          {mine.map((a) => (
            <div key={a.id} className="gaccount">
              <p>
                <b>{a.email}</b>
                <small>{a.needs_reconnect ? 'Google stopped sharing with the app. Connect again to keep it up to date.' : a.synced_at ? `Checked ${clock(a.synced_at)}` : 'Tick the calendars to import.'}</small>
              </p>
              {a.calendars.map((c) => (
                <div key={c.id}>
                  <label>
                    <input
                      type="checkbox"
                      checked={c.shown}
                      disabled={busy || a.needs_reconnect}
                      onChange={(e) => (!e.target.checked && tally(c.imported) ? setStopping(c.id) : void show(c.id, e.target.checked))}
                    />
                    <i style={{ background: c.color ?? 'var(--mute)' }} aria-hidden="true" />
                    <span>
                      {c.name}
                      {c.shown && tally(c.imported) && <small>{tally(c.imported)}</small>}
                    </span>
                  </label>
                  {stopping === c.id && <Stop what={c.name} stop={(remove) => void show(c.id, false, remove)} cancel={() => setStopping(null)} />}
                </div>
              ))}
              <div className="row">
                {!a.needs_reconnect && <button disabled={busy} onClick={() => void run(() => api<Status>('POST', `${base}/google/sync`))}>Check Google now</button>}
                <button className="ghost" disabled={busy} onClick={() => (a.calendars.some((c) => tally(c.imported)) ? setStopping(a.id) : void disconnect(a))}>Disconnect<span className="sr-only"> {a.email}</span></button>
              </div>
              {stopping === a.id && <Stop what={a.email ?? ''} stop={(remove) => void disconnect(a, remove)} cancel={() => setStopping(null)} />}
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
          <p className="note">Entries from the calendars you tick are saved in the app as events, tasks, errands, chores and bills, for everyone at home to see and change. New ones arrive within a few minutes. Nothing is changed in Google, and entries marked private only say "Busy".</p>
        </>
      )}
      <p className="err" role="alert">{error}</p>
    </section>
  );
}

/** Asks what should happen to what was already imported. */
function Stop({ what, stop, cancel }: { what: string; stop: (remove: boolean) => void; cancel: () => void }) {
  return (
    <div className="gstop" role="alert">
      <p>Stop importing {what}? You can keep what it brought in, or remove what nobody has changed or ticked off.</p>
      <div className="row">
        <button className="pri" autoFocus onClick={() => stop(false)}>Keep</button>
        <button className="danger" onClick={() => stop(true)}>Remove</button>
        <button className="ghost" onClick={cancel}>Cancel</button>
      </div>
    </div>
  );
}
