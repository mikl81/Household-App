/** Opens Plaid's own window, where the person signs in to their bank. The app never sees the bank password. */

import { useEffect } from 'react';
import { api, ApiError } from '../../lib/api';
import { useHousehold } from '../../state/household';
import { useUi } from '../../state/ui';

export type Start = 'today' | 'month' | '90days';
export interface Bank {
  id: string;
  member_name: string;
  mine: boolean;
  institution_id: string;
  institution: string;
  /** shared: another connection already brings it in, as its account same_as. */
  accounts: { id: string; name: string; mask: string | null; type: string; shared: boolean; same_as: string | null }[];
  /** Why it can't be read: the bank wants the person again, Plaid no longer has it, or the server's key changed. */
  problem: 'sign_in' | 'ended' | 'key' | null;
  synced_at: string | null;
}
export interface BankStatus {
  ready: boolean;
  app_url: string;
  sandbox: boolean;
  connections: Bank[];
}

interface Picked {
  publicToken: string;
  institution: { id: string; name: string };
}
interface PlaidError {
  display_message: string | null;
}
interface Plaid {
  create(options: {
    token: string;
    receivedRedirectUri?: string;
    onSuccess(publicToken: string, metadata: { institution: { institution_id: string; name: string } | null }): void;
    onExit(error: PlaidError | null): void;
  }): { open(): void; destroy(): void };
}
declare global {
  interface Window {
    Plaid?: Plaid;
  }
}

// Plaid requires its script to come from its own address, never bundled. Loaded only when someone connects.
const SCRIPT = 'https://cdn.plaid.com/link/v2/stable/link-initialize.js';
const loadPlaid = () =>
  new Promise<Plaid>((resolve, reject) => {
    if (window.Plaid) return resolve(window.Plaid);
    const failed = () => {
      script.remove(); // so trying again fetches it again
      reject(new ApiError(0, "Can't reach Plaid. Check your connection."));
    };
    const script = document.createElement('script');
    script.src = SCRIPT;
    script.onload = () => (window.Plaid ? resolve(window.Plaid) : failed());
    script.onerror = failed;
    document.head.append(script);
  });

/** Answers null when the person closes the window without finishing. */
export async function openPlaid(linkToken: string, receivedRedirectUri?: string): Promise<Picked | null> {
  const plaid = await loadPlaid();
  return new Promise((resolve, reject) => {
    const link = plaid.create({
      token: linkToken,
      ...(receivedRedirectUri ? { receivedRedirectUri } : {}),
      onSuccess: (publicToken, { institution }) => {
        link.destroy();
        resolve({ publicToken, institution: { id: institution?.institution_id ?? 'unknown', name: institution?.name ?? 'Bank' } });
      },
      onExit: (error) => {
        link.destroy();
        if (error?.display_message) reject(new ApiError(400, error.display_message));
        else resolve(null);
      },
    });
    link.open();
  });
}

/** What was being connected. Some banks open their own page and send the person back to a freshly loaded app. */
interface Pending {
  linkToken: string;
  base: string;
  start: Start;
  connectionId?: string;
  /** How many banks there were before. */
  had: number;
  /** The bank's sign-in is done, but the app hasn't saved it. Lost, it would waste one of Plaid's 10 connections. */
  done?: Picked & { at: number };
}
const KEY = 'household.connectingBank';
/** Plaid accepts a finished sign-in for 30 minutes. */
const KEEP_MS = 28 * 60_000;

const remember = (p: Pending) => localStorage.setItem(KEY, JSON.stringify(p));
const forget = () => localStorage.removeItem(KEY);
function recall(base: string): Pending | null {
  try {
    const p = JSON.parse(localStorage.getItem(KEY) ?? 'null') as Pending | null;
    return p?.base === base ? p : null;
  } catch {
    return null; // not readable: the same as not being there
  }
}

async function finish(pending: Pending, receivedRedirectUri?: string): Promise<BankStatus | null> {
  const { base, start, connectionId } = pending;
  let picked: Picked | null = null;
  try {
    picked = await openPlaid(pending.linkToken, receivedRedirectUri);
  } finally {
    if (!picked || connectionId) forget();
  }
  if (!picked) return null;
  if (connectionId) return api<BankStatus>('POST', `${base}/bank/connections/${connectionId}/reconnected`);
  const done = { ...pending, start, done: { ...picked, at: Date.now() } };
  remember(done);
  return save(done);
}

/** Hands a finished sign-in to the app. It is kept until that has worked. */
async function save({ base, start, done }: Pending): Promise<BankStatus> {
  const status = await api<BankStatus>('POST', `${base}/bank/connections`, {
    public_token: done!.publicToken, institution_id: done!.institution.id, institution_name: done!.institution.name, start,
  });
  forget();
  return status;
}

/** The bank whose sign-in is done but not saved, if there is one. */
export function unsavedBank(base: string): string | null {
  const done = recall(base)?.done;
  return done && Date.now() - done.at < KEEP_MS ? done.institution.name : null;
}

/** Saves it, unless it was saved after all and only the answer got lost. */
export async function saveAgain(base: string): Promise<BankStatus | null> {
  const pending = recall(base);
  if (!pending?.done) return null;
  const now = await api<BankStatus>('GET', `${base}/bank`);
  if (now.connections.length <= pending.had) return save(pending);
  forget();
  return now;
}

/** Connects a new bank, or signs in again to one that asks for it. Null when the person changed their mind. */
export async function connectBank(base: string, start: Start, had: number, connectionId?: string): Promise<BankStatus | null> {
  const { link_token: linkToken } = await api<{ link_token: string }>('POST', `${base}/bank/link`, { connection_id: connectionId ?? null });
  const pending: Pending = { linkToken, base, start, connectionId, had };
  remember(pending);
  return finish(pending);
}

// Held outside React, so an effect that runs twice doesn't open Plaid twice.
let handled = false;

/** Picks up where the person left off when their bank sends them back to the app. */
export function usePlaidReturn() {
  const { base } = useHousehold();
  const { setDialog, toast } = useUi();
  useEffect(() => {
    const url = new URL(window.location.href);
    if (handled || !url.searchParams.has('oauth_state_id')) return;
    handled = true;
    // Plaid wants the address it sent them to, without the page the app adds after "#".
    const received = `${url.origin}${url.pathname}${url.search}`;
    url.searchParams.delete('oauth_state_id');
    window.history.replaceState(null, '', url);

    const say = (title: string, body: string) => toast({ type: 'bill', label: 'Bank accounts', title, body });
    const pending = recall(base);
    if (!pending) {
      say('Not connected', 'Your bank opened in a different browser. Connect from a browser on the PC instead.');
      return;
    }
    finish(pending, received)
      .then((status) => {
        if (status) say('Connected', 'Your transactions are on their way. They come up on the Budget page.');
        else say('Not connected', 'Nothing was changed.');
      })
      .catch((e: unknown) => say('Not connected', e instanceof ApiError ? e.message : 'Something went wrong. Try again.'))
      .finally(() => setDialog({ kind: 'settings', at: 'bank' }));
  }, [base, setDialog, toast]);
}
