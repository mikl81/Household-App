import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { DEFAULT_CATEGORIES } from '../data/types';
import { api, ApiError, setCsrfToken } from '../lib/api';

/** The shortest password the backend takes. */
export const MIN_PASSWORD = 8;
/** Catches typos; the backend does the full check. */
export const isEmail = (s: string) => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(s.trim());

interface SignedIn {
  member: { id: string; name: string; email: string | null };
  household: { id: string; name: string };
}
type Remote = SignedIn & { csrf_token: string };

/** checking: asking the server. unreachable: it didn't answer, so who is signed in isn't known yet. */
type Status = 'checking' | 'unreachable' | 'out' | 'in';

/**
 * Who is signed in on this device. The server keeps the session in a cookie the app can't read, so
 * the app asks for it when it opens. Nothing about the person is stored on the device.
 */
function useSessionState() {
  const [status, setStatus] = useState<Status>('checking');
  const [who, setWho] = useState<SignedIn | null>(null);
  /** Said on the sign-in screen when the app, not the person, ended the session. */
  const [notice, setNotice] = useState('');

  const enter = useCallback((r: Remote) => {
    setCsrfToken(r.csrf_token);
    // The same person again changes nothing, so a refresh doesn't redraw everything.
    setWho((w) => (w && w.member.id === r.member.id && w.member.name === r.member.name && w.member.email === r.member.email && w.household.id === r.household.id ? w : { member: r.member, household: r.household }));
    setNotice('');
    setStatus('in');
  }, []);
  const leave = useCallback((why = '') => {
    setCsrfToken('');
    // The next person starts on Home, not on the tab that was left open.
    window.location.hash = 'home';
    setWho(null);
    setNotice(why);
    setStatus('out');
  }, []);

  /** The server no longer accepts this device's session. */
  const expire = useCallback(() => leave('You were signed out. Sign in again to carry on.'), [leave]);
  /** Confirms the session and renews it. Throws like any other call. */
  const renew = useCallback(async () => enter(await api<Remote>('GET', 'auth/me')), [enter]);
  const check = useCallback(async () => {
    setStatus('checking');
    try {
      await renew();
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) setStatus('out');
      else setStatus('unreachable');
    }
  }, [renew]);
  useEffect(() => void check(), [check]);

  const signIn = useCallback(async (email: string, password: string) => enter(await api<Remote>('POST', 'auth/sign-in', { email, password })), [enter]);
  const createHousehold = useCallback(
    async (name: string, memberName: string, email: string, password: string) =>
      enter(
        await api<Remote>('POST', 'households', {
          name,
          member_name: memberName,
          email,
          password,
          timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
          starter_categories: DEFAULT_CATEGORIES,
        }),
      ),
    [enter],
  );
  /** Gives the signed-in person's account the email it was made without. */
  const addEmail = useCallback(
    async (email: string) => {
      await api('PATCH', `h/${who?.household.id}/members/${who?.member.id}`, { email });
      await renew();
    },
    [who, renew],
  );
  /** Throws when the server can't be told, because the device would still be signed in. */
  const signOut = useCallback(async () => {
    try {
      await api('POST', 'auth/sign-out');
    } catch (e) {
      if (!(e instanceof ApiError && e.status === 401)) throw e;
    }
    leave();
  }, [leave]);

  return useMemo(
    () => ({ status, user: who?.member.name ?? '', memberId: who?.member.id ?? '', email: who?.member.email ?? null, household: who?.household ?? null, notice, check, renew, expire, signIn, createHousehold, addEmail, signOut }),
    [status, who, notice, check, renew, expire, signIn, createHousehold, addEmail, signOut],
  );
}

type Session = ReturnType<typeof useSessionState>;
const SessionContext = createContext<Session | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const session = useSessionState();
  return <SessionContext.Provider value={session}>{children}</SessionContext.Provider>;
}

export function useSession(): Session {
  const s = useContext(SessionContext);
  if (!s) throw new Error('useSession must be used inside SessionProvider');
  return s;
}
