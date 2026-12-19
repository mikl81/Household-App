import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react';
import { SAMPLE_MEMBERS } from '../data/constants';

const KEY = 'household.user';

/**
 * Who is signed in on this device. This is a stand-in until the backend has accounts: any password
 * is accepted, the password is never kept, and nothing is protected by it. With the API connected,
 * signIn() and signOut() become calls to it.
 *
 * Stored: a name, or '' after signing out. Nothing stored yet means the sample household's first
 * person (Michael) is signed in, so the app opens straight to Home.
 */
function useSessionState() {
  const [user, setUser] = useState<string | null>(() => (localStorage.getItem(KEY) ?? SAMPLE_MEMBERS[0]) || null);

  const signIn = useCallback((name: string) => {
    localStorage.setItem(KEY, name);
    setUser(name);
  }, []);
  const signOut = useCallback(() => {
    localStorage.setItem(KEY, '');
    // The next person starts on Home, not on the tab that was left open.
    window.location.hash = 'home';
    setUser(null);
  }, []);

  return useMemo(() => ({ user, signIn, signOut }), [user, signIn, signOut]);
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
