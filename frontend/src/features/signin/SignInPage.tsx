import { useRef, useState, type FormEvent } from 'react';
import { AppMark } from '../../components/AppMark';
import { useHousehold } from '../../state/household';
import { useSession } from '../../state/session';

/** "michael@example.com" and "michael" both sign in the household member of that name; any other name is kept as typed. */
function displayName(typed: string, members: string[]) {
  const name = typed.trim().split('@')[0] || typed.trim();
  return members.find((m) => m.toLowerCase() === name.toLowerCase()) ?? name.slice(0, 1).toUpperCase() + name.slice(1);
}

/** Shown in place of the app while no one is signed in. Any password works for now (see state/session.tsx). */
export function SignInPage() {
  const { members } = useHousehold();
  const { signIn } = useSession();
  const [who, setWho] = useState('');
  const [password, setPassword] = useState('');
  const [shown, setShown] = useState(false);
  const [errors, setErrors] = useState<{ who?: string; password?: string }>({});
  const whoRef = useRef<HTMLInputElement>(null);
  const passwordRef = useRef<HTMLInputElement>(null);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const next = {
      who: who.trim() ? undefined : 'Type your name or email.',
      password: password ? undefined : 'Type your password.',
    };
    setErrors(next);
    if (next.who) return whoRef.current?.focus();
    if (next.password) return passwordRef.current?.focus();
    signIn(displayName(who, members));
  };

  return (
    <main className="wrap signin">
      <div className="hero">
        <div className="f">
          <AppMark />
          <h1>Household</h1>
          <p>Your calendar, chores and budget in one place.</p>
        </div>
        <form className="side" onSubmit={submit} noValidate>
          <h2>Sign in</h2>
          <div>
            <label htmlFor="signin-who">Name or email</label>
            <input
              id="signin-who"
              ref={whoRef}
              value={who}
              onChange={(e) => {
                setWho(e.target.value);
                setErrors((x) => ({ ...x, who: undefined }));
              }}
              autoFocus
              autoComplete="username"
              autoCapitalize="none"
              spellCheck={false}
              aria-invalid={!!errors.who}
              aria-describedby="signin-who-err"
            />
            <p className="err" id="signin-who-err" role="alert">{errors.who}</p>
          </div>
          <div>
            <label htmlFor="signin-password">Password</label>
            <div className="pw">
              <input
                id="signin-password"
                ref={passwordRef}
                type={shown ? 'text' : 'password'}
                value={password}
                onChange={(e) => {
                  setPassword(e.target.value);
                  setErrors((x) => ({ ...x, password: undefined }));
                }}
                autoComplete="current-password"
                autoCapitalize="none"
                spellCheck={false}
                aria-invalid={!!errors.password}
                aria-describedby="signin-password-err"
              />
              <button type="button" className="ghost" aria-label={shown ? 'Hide password' : 'Show password'} onClick={() => setShown(!shown)}>
                {shown ? 'Hide' : 'Show'}
              </button>
            </div>
            <p className="err" id="signin-password-err" role="alert">{errors.password}</p>
          </div>
          <button type="submit" className="pri">Sign in</button>
          <p className="note">This is a test version. Any password works.</p>
        </form>
      </div>
    </main>
  );
}
