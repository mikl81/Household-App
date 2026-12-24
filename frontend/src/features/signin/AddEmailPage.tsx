import { useState, type FormEvent } from 'react';
import { AppMark } from '../../components/AppMark';
import { ApiError } from '../../lib/api';
import { isEmail, useSession } from '../../state/session';
import { Field } from './Field';

/** Shown once, in place of the app, to someone whose account was made when people signed in by name. */
export function AddEmailPage() {
  const { user, addEmail, signOut, expire } = useSession();
  const [email, setEmail] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const run = async (work: () => Promise<void>) => {
    if (busy) return;
    setBusy(true);
    try {
      await work();
    } catch (err) {
      setBusy(false);
      if (err instanceof ApiError && err.status === 401) expire();
      else setError(err instanceof ApiError ? err.message : 'Something went wrong. Try again.');
    }
  };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!isEmail(email)) return setError('Type a full email, like sam@example.com.');
    void run(() => addEmail(email.trim()));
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
          <h2>Add your email, {user}</h2>
          <p className="note">From now on you sign in with your email instead of your name. Your password stays the same.</p>
          <Field
            id="add-email"
            label="Email"
            value={email}
            error={error}
            onChange={(v) => {
              setEmail(v);
              setError('');
            }}
            autoFocus
            autoComplete="email"
            inputMode="email"
            autoCapitalize="none"
            spellCheck={false}
            maxLength={254}
          />
          <button type="submit" className="pri" disabled={busy}>Save and continue</button>
          <button type="button" className="ghost switch" disabled={busy} onClick={() => void run(signOut)}>Not {user}? Sign out</button>
        </form>
      </div>
    </main>
  );
}
