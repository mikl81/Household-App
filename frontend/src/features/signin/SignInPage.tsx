import { useId, useState, type FormEvent, type InputHTMLAttributes } from 'react';
import { AppMark } from '../../components/AppMark';
import { ApiError } from '../../lib/api';
import { MIN_PASSWORD, useSession } from '../../state/session';

type FieldName = 'home' | 'who' | 'password';
type Errors = Partial<Record<FieldName | 'form', string>>;

/** Shown in place of the app while no one is signed in. The first person in a new household sets it up from here. */
export function SignInPage() {
  const { signIn, createHousehold, notice } = useSession();
  const [setup, setSetup] = useState(false);
  const [f, setF] = useState({ home: '', who: '', password: '' });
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
      who: f.who.trim() ? undefined : 'Type your name.',
      password: !f.password ? 'Type your password.' : setup && f.password.length < MIN_PASSWORD ? `Use at least ${MIN_PASSWORD} characters.` : undefined,
    };
    setErrors(next);
    const bad = (['home', 'who', 'password'] as const).find((k) => next[k]);
    if (bad) return document.getElementById(`signin-${bad}`)?.focus();
    setBusy(true);
    try {
      await (setup ? createHousehold(f.home.trim(), f.who.trim(), f.password) : signIn(f.who.trim(), f.password));
    } catch (err) {
      setBusy(false);
      if (err instanceof ApiError && err.status === 401) {
        setErrors({ password: "That name and password don't match." });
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
          <Field label="Your name" autoFocus={!setup} autoComplete="username" autoCapitalize="words" spellCheck={false} maxLength={24} {...field('who')} />
          <Field label="Password" password autoComplete={setup ? 'new-password' : 'current-password'} autoCapitalize="none" spellCheck={false} {...field('password')} />
          <button type="submit" className="pri" disabled={busy}>{setup ? 'Create household' : 'Sign in'}</button>
          <p className="err" role="alert">{errors.form}</p>
          <p className="note">
            {setup
              ? 'You can add everyone else in Settings.'
              : "Someone in your household can set your password in Settings if you don't have one."}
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

interface FieldProps extends Omit<InputHTMLAttributes<HTMLInputElement>, 'onChange'> {
  label: string;
  error?: string;
  password?: boolean;
  onChange: (value: string) => void;
}

/** A labelled input with its error below; a password can be shown. */
function Field({ label, error, password, onChange, id, ...input }: FieldProps) {
  const [shown, setShown] = useState(false);
  const errId = useId();
  const box = (
    <input id={id} type={password && !shown ? 'password' : 'text'} onChange={(e) => onChange(e.target.value)} aria-invalid={!!error} aria-describedby={errId} {...input} />
  );
  return (
    <div>
      <label htmlFor={id}>{label}</label>
      {password ? (
        <div className="pw">
          {box}
          <button type="button" className="ghost" aria-label={shown ? 'Hide password' : 'Show password'} onClick={() => setShown(!shown)}>
            {shown ? 'Hide' : 'Show'}
          </button>
        </div>
      ) : (
        box
      )}
      <p className="err" id={errId} role="alert">{error}</p>
    </div>
  );
}
