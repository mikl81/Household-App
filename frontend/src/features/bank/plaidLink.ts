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
  institution: string;
  accounts: { name: string; mask: string | null; type: string; shared: boolean }[];
  needs_reconnect: boolean;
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
}
const KEY = 'household.connectingBank';

async function finish(pending: Pending, receivedRedirectUri?: string): Promise<BankStatus | null> {
  const { base, start, connectionId } = pending;
  try {
    const picked = await openPlaid(pending.linkToken, receivedRedirectUri);
    if (!picked) return null;
    if (connectionId) return await api<BankStatus>('POST', `${base}/bank/connections/${connectionId}/reconnected`);
    return await api<BankStatus>('POST', `${base}/bank/connections`, {
      public_token: picked.publicToken, institution_id: picked.institution.id, institution_name: picked.institution.name, start,
    });
  } finally {
    localStorage.removeItem(KEY);
  }
}

/** Connects a new bank, or signs in again to one that asks for it. Null when the person changed their mind. */
export async function connectBank(base: string, start: Start, connectionId?: string): Promise<BankStatus | null> {
  const { link_token: linkToken } = await api<{ link_token: string }>('POST', `${base}/bank/link`, { connection_id: connectionId ?? null });
  const pending: Pending = { linkToken, base, start, connectionId };
  localStorage.setItem(KEY, JSON.stringify(pending));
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
    let pending: Pending | null = null;
    try {
      pending = JSON.parse(localStorage.getItem(KEY) ?? 'null') as Pending | null;
    } catch {
      // Not readable: the same as not being there.
    }
    if (pending?.base !== base) {
      say('Not connected', 'Your bank opened in a different browser. Connect from a browser on the PC instead.');
      return;
    }
    finish(pending, received)
      .then((status) => {
        if (status) say('Connected', 'Your transactions are on their way.');
        else say('Not connected', 'Nothing was changed.');
      })
      .catch((e: unknown) => say('Not connected', e instanceof ApiError ? e.message : 'Something went wrong. Try again.'))
      .finally(() => setDialog({ kind: 'settings', at: 'bank' }));
  }, [base, setDialog, toast]);
}
