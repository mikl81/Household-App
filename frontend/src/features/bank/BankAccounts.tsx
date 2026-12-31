import { useCallback, useEffect, useRef, useState } from 'react';
import { isHere } from '../../lib/address';
import { api, ApiError } from '../../lib/api';
import { useHousehold } from '../../state/household';
import { connectBank, saveAgain, unsavedBank, type Bank, type BankStatus, type Start } from './plaidLink';

const STARTS: { id: Start; label: string }[] = [
  { id: 'today', label: 'Today' },
  { id: 'month', label: 'Start of this month' },
  { id: '90days', label: 'The last 90 days' },
];
/** Plaid takes a little while to fetch a new bank's first transactions. */
const FIRST_CHECKS_MS = [3000, 7000, 15000, 30000];

const clock = (iso: string) => new Date(iso).toLocaleString('en-US', { weekday: 'short', hour: 'numeric', minute: '2-digit' });
const message = (e: unknown) => (e instanceof ApiError ? e.message : 'Something went wrong. Try again.');

function state(b: Bank) {
  if (b.problem === 'sign_in') return `${b.institution} wants ${b.mine ? 'you' : b.member_name} to sign in again.`;
  if (b.problem === 'ended') return "Plaid can't reach this bank any more. Disconnect it, then connect it again.";
  if (b.problem === 'key') return 'HH_SECRET_KEY changed on the server. Put the old one back, or disconnect this bank here and at my.plaid.com, then connect it again.';
  return b.synced_at ? `Checked ${clock(b.synced_at)}` : 'Waiting for its first transactions…';
}

/** Settings: connect a bank through Plaid, and see when each was last checked. */
export function BankAccounts({ scrollTo }: { scrollTo: boolean }) {
  const { base, sync } = useHousehold();
  const { refresh } = sync;
  const [status, setStatus] = useState<BankStatus | null>(null);
  const [start, setStart] = useState<Start>('month');
  /** The bank about to be disconnected, while asking whether to. */
  const [stopping, setStopping] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  /** A bank that was signed in to but not saved. */
  const [unsaved, setUnsaved] = useState(() => unsavedBank(base));
  const open = useRef(true);

  useEffect(() => {
    open.current = true;
    api<BankStatus>('GET', `${base}/bank`)
      .then((s) => open.current && setStatus(s))
      .catch((e) => open.current && setError(message(e)));
    return () => {
      open.current = false;
    };
  }, [base]);

  // Once it has its full height, so all of it comes into view.
  const section = useRef<HTMLElement>(null);
  const loaded = !!status;
  useEffect(() => {
    if (scrollTo && loaded) section.current?.scrollIntoView({ block: 'start' });
  }, [scrollTo, loaded]);

  // Asks a few times for a new bank's first transactions, then leaves it to the hourly check.
  const waiting = status?.connections.some((c) => !c.synced_at && !c.problem) ?? false;
  const [tries, setTries] = useState(0);
  const checkQuietly = useCallback(async () => {
    try {
      const s = await api<BankStatus>('POST', `${base}/bank/sync`);
      if (open.current) setStatus(s);
      void refresh(); // the Budget may have new ones
    } catch {
      // Nobody asked for this one, and the hourly check comes round anyway.
    }
    if (open.current) setTries((n) => n + 1);
  }, [base, refresh]);
  useEffect(() => {
    if (!waiting) return setTries(0);
    if (tries >= FIRST_CHECKS_MS.length) return;
    const t = setTimeout(() => void checkQuietly(), FIRST_CHECKS_MS[tries]);
    return () => clearTimeout(t);
  }, [waiting, tries, checkQuietly]);

  const run = async (work: () => Promise<BankStatus | null>) => {
    setBusy(true);
    setError('');
    setStopping(null);
    try {
      const s = await work();
      if (s) setStatus(s);
      void refresh();
    } catch (e) {
      setError(message(e));
      // It may have gone through all the same.
      await api<BankStatus>('GET', `${base}/bank`).then(setStatus, () => {});
    } finally {
      setUnsaved(unsavedBank(base));
      setBusy(false);
    }
  };
  const checkNow = () =>
    run(async () => {
      const before = new Map(status!.connections.map((c) => [c.id, c.synced_at]));
      const s = await api<BankStatus>('POST', `${base}/bank/sync`);
      const missed = s.connections.filter((c) => !c.problem && c.synced_at && c.synced_at === before.get(c.id));
      if (missed.length) setError(`Plaid didn't answer for ${missed.map((c) => c.institution).join(', ')}. Try again in a minute.`);
      return s;
    });
  const setAccount = (b: Bank, account: string, same_as: string | null) =>
    run(() => api<BankStatus>('POST', `${base}/bank/connections/${b.id}/accounts`, { account_id: account, same_as }));
  const disconnect = (b: Bank) =>
    run(async () => {
      await api('DELETE', `${base}/bank/connections/${b.id}`);
      return { ...status!, connections: status!.connections.filter((c) => c.id !== b.id) };
    });

  const mine = status?.connections.filter((c) => c.mine) ?? [];
  const others = status?.connections.filter((c) => !c.mine) ?? [];
  const here = !!status && isHere(status.app_url);

  return (
    <section ref={section} className="google bank" aria-busy={busy}>
      <h3>Bank accounts</h3>
      {!status && !error && <p className="note">Loading…</p>}
      {status && !status.ready && <p className="note">Not set up on this server yet. The steps are in HOSTING.md, under "Bank transactions".</p>}
      {status?.ready && (
        <>
          {status.sandbox && <p className="note"><b>Test mode:</b> only Plaid's fake banks work.</p>}
          {mine.map((b) => (
            <div key={b.id} className="gaccount">
              <p>
                <b>{b.institution}</b>
                <small>{state(b)}</small>
              </p>
              <Accounts bank={b} all={status.connections} busy={busy} set={(account, sameAs) => void setAccount(b, account, sameAs)} />
              <div className="row">
                {b.problem === 'sign_in' && here && <button className="pri" disabled={busy} onClick={() => void run(() => connectBank(base, start, status.connections.length, b.id))}>Sign in again<span className="sr-only"> to {b.institution}</span></button>}
                <button className="ghost" disabled={busy} onClick={() => setStopping(b.id)}>Disconnect<span className="sr-only"> {b.institution}</span></button>
              </div>
              {stopping === b.id && (
                <div className="gstop" role="alert">
                  <p>Disconnect {b.institution}? Transactions already in the Budget stay. On Plaid's free plan this bank used one of 10 connections, and disconnecting doesn't give it back.</p>
                  <div className="row">
                    <button className="danger" onClick={() => void disconnect(b)}>Disconnect</button>
                    <button className="ghost" autoFocus onClick={() => setStopping(null)}>Keep it</button>
                  </div>
                </div>
              )}
            </div>
          ))}
          {others.map((b) => (
            <div key={b.id} className="gaccount">
              <p>
                <b>{b.institution}</b>
                <small>Connected by {b.member_name}. {state(b)}</small>
              </p>
              <Accounts bank={b} />
            </div>
          ))}
          {unsaved && (
            <div className="gstop" role="alert">
              <p>You signed in to {unsaved}, but it wasn't saved. Save it now, so you don't have to sign in again and use another of Plaid's 10 connections.</p>
              <button className="pri" disabled={busy} onClick={() => void run(() => saveAgain(base))}>Save {unsaved}</button>
            </div>
          )}
          {here ? (
            <div className="bankadd">
              <label>
                Bring in transactions from
                <select value={start} onChange={(e) => setStart(e.target.value as Start)}>
                  {STARTS.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}
                </select>
              </label>
              <button disabled={busy} onClick={() => void run(() => connectBank(base, start, status.connections.length))}>{mine.length ? 'Connect another bank' : 'Connect a bank'}</button>
            </div>
          ) : (
            <p className="note">To connect a bank, open the app at <a href={status.app_url}>{status.app_url}</a>.</p>
          )}
          {mine.length > 0 && here && <p className="note">Connect each bank once. If one above asks you to sign in again, use its own button: connecting it anew uses another of Plaid's 10 connections.</p>}
          {status.connections.length > 0 && <button disabled={busy} onClick={() => void checkNow()}>Check banks now</button>}
          <p className="note">You sign in to your bank in Plaid's window, so the app never sees your password. It can read transactions and can't move money. New ones are checked every hour and come up on the Budget page. Stores you've filed the same way twice are added by themselves.</p>
        </>
      )}
      <p className="err" role="alert">{error}</p>
    </section>
  );
}

const nameOf = (a: Bank['accounts'][number]) => a.name + (a.mask ? ` ··${a.mask}` : '');

/** A bank's accounts. With `set`, the person can say which of them another connection brings in as well. */
function Accounts({ bank, all = [], busy, set }: { bank: Bank; all?: Bank[]; busy?: boolean; set?: (account: string, sameAs: string | null) => void }) {
  if (!bank.accounts.length) return null;
  const others = all
    .filter((c) => c.id !== bank.id && c.institution_id === bank.institution_id)
    .flatMap((c) => c.accounts.filter((a) => !a.shared).map((a) => ({ id: a.id, name: `${nameOf(a)}, connected by ${c.mine ? 'you' : c.member_name}` })));
  const choose = !!set && others.length > 0;
  return (
    <>
      <ul className="bankaccts">
        {bank.accounts.map((a) => (
          <li key={a.id}>
            {nameOf(a)}
            {choose ? (
              <select value={a.same_as ?? ''} disabled={busy} aria-label={`Count ${nameOf(a)}`} onChange={(e) => set(a.id, e.target.value || null)}>
                <option value="">Its own account</option>
                {others.map((o) => <option key={o.id} value={o.id}>Same as {o.name}</option>)}
              </select>
            ) : (
              a.shared && <small>Already brought in by another connection</small>
            )}
          </li>
        ))}
      </ul>
      {choose && <p className="note">If two of you connected the same account, pick "Same as" here so it's counted once. Its transactions then leave the Budget, except any you changed.</p>}
    </>
  );
}
