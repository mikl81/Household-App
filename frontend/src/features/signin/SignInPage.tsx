import { useState, type FormEvent } from 'react';
import { AppMark } from '../../components/AppMark';
import { ApiError } from '../../lib/api';
import { isEmail, MIN_PASSWORD, useSession } from '../../state/session';
import { Field } from './Field';

type FieldName = 'home' | 'who' | 'email' | 'password';
type Errors = Partial<Record<FieldName | 'form', string>>;

/** Shown in place of the app while no one is signed in. The first person in a new household sets it up from here. */
export function SignInPage() {
  const { signIn, createHousehold, notice } = useSession();
  const [setup, setSetup] = useState(false);
  const [f, setF] = useState({ home: '', who: '', email: '', password: '' });
  const [errors, setErrors] = useState<Errors>({});
  const [busy, setBusy] = useState(false);

  const field = (name: FieldName) => ({
    id: `signin-${name}`,
    value: f[name],
    error: errors[name],
    onChange: (value: string) => {
      setF((x) => ({ ...x, [name]: value }));
      setErrors((x) => ({ ...x, [name]: undefined, form: undefined }));
    },
  });

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (busy) return;
    const next: Errors = {
      home: setup && !f.home.trim() ? 'Name your household, like "The Parks".' : undefined,
      who: setup && !f.who.trim() ? 'Type your name.' : undefined,
      // An account from before emails still signs in with a name, so only a new one has to look like an email.
      email: !f.email.trim() ? 'Type your email.' : setup && !isEmail(f.email) ? 'Type a full email, like sam@example.com.' : undefined,
      password: !f.password ? 'Type your password.' : setup && f.password.length < MIN_PASSWORD ? `Use at least ${MIN_PASSWORD} characters.` : undefined,
    };
    setErrors(next);
    const bad = (['home', 'who', 'email', 'password'] as const).find((k) => next[k]);
    if (bad) return document.getElementById(`signin-${bad}`)?.focus();
    setBusy(true);
    try {
      await (setup ? createHousehold(f.home.trim(), f.who.trim(), f.email.trim(), f.password) : signIn(f.email.trim(), f.password));
    } catch (err) {
      setBusy(false);
      if (err instanceof ApiError && err.status === 401) {
        setErrors({
          password: f.email.includes('@')
            ? "That email and password don't match."
            : "That name and password don't match. If you've added an email, sign in with that.",
        });
        document.getElementById('signin-password')?.focus();
      } else setErrors({ form: err instanceof ApiError ? err.message : 'Something went wrong. Try again.' });
    }
  };

  return (
    <main className="wrap signin">
      <div className="hero">
        <div className="f">
          <AppMark />
          <h1>Household</h1>
          <p>Your calendar, chores and budget in one place.</p>
        </div>
        <form className="side" onSubmit={submit} noValidate key={String(setup)}>
          <h2>{setup ? 'Set up your household' : 'Sign in'}</h2>
          {notice && !setup && <p className="note" role="status">{notice}</p>}
          {setup && <Field label="Household name" autoFocus autoComplete="off" maxLength={120} {...field('home')} />}
          {setup && <Field label="Your name" autoComplete="given-name" autoCapitalize="words" spellCheck={false} maxLength={24} {...field('who')} />}
          <Field label="Email" autoFocus={!setup} autoComplete="username" inputMode="email" autoCapitalize="none" spellCheck={false} maxLength={254} {...field('email')} />
          <Field label="Password" password autoComplete={setup ? 'new-password' : 'current-password'} autoCapitalize="none" spellCheck={false} {...field('password')} />
          <button type="submit" className="pri" disabled={busy}>{setup ? 'Create household' : 'Sign in'}</button>
          <p className="err" role="alert">{errors.form}</p>
          <p className="note">
            {setup
              ? 'You can add everyone else in Settings.'
              : "Used your name to sign in before? Type it in place of your email this once. If you've never signed in, someone in your household can set up your email and password in Settings."}
          </p>
          <button
            type="button"
            className="ghost switch"
            onClick={() => {
              setSetup(!setup);
              setErrors({});
            }}
          >
            {setup ? 'I already have a household' : 'New here? Set up a household'}
          </button>
        </form>
      </div>
    </main>
  );
}
