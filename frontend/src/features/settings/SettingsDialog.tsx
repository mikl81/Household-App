import { useState, type FormEvent } from 'react';
import { applyTheme, getTheme, type Theme } from '../../lib/theme';
import { isFor } from '../../data/selectors';
import { hasName, useHousehold } from '../../state/household';
import { isEmail, MIN_PASSWORD, useSession } from '../../state/session';
import { Avatar } from '../../components/People';
import { addDays, parseDay } from '../../lib/dates';
import { useUi } from '../../state/ui';
import { BankAccounts } from '../bank/BankAccounts';
import { GoogleCalendars } from '../google/GoogleCalendars';
import { AppIconPicker } from './AppIconPicker';
import { PalettePicker } from './PalettePicker';

const THEMES: { id: Theme; label: string }[] = [
  { id: 'system', label: 'Match device' },
  { id: 'light', label: 'Light' },
  { id: 'dark', label: 'Dark' },
];

const clock = (d: Date) => d.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' });

/** `at` scrolls to one section when it opens. */
export function SettingsDialog({ at }: { at?: 'google' | 'bank' }) {
  const { setDialog } = useUi();
  const { sync } = useHousehold();
  const { user, signOut } = useSession();
  const [theme, setTheme] = useState(getTheme);
  const [signOutError, setSignOutError] = useState('');

  return (
    <div className="settings">
      <h2 tabIndex={-1} data-autofocus>Settings</h2>

      <section>
        <h3>Account</h3>
        <div className="account">
          <Avatar name={user ?? ''} />
          <span>
            {user}
            <small>Signed in on this device</small>
          </span>
          <button onClick={() => signOut().catch(() => setSignOutError("You're still signed in: the app can't be reached. Check your connection and try again."))}>Sign out</button>
        </div>
        <p className="err" role="alert">{signOutError}</p>
      </section>

      <section>
        <h3>Look</h3>
        <div className="seg" role="group" aria-label="Colour theme">
          {THEMES.map((t) => (
            <button
              key={t.id}
              aria-pressed={theme === t.id}
              onClick={() => {
                applyTheme(t.id);
                setTheme(t.id);
              }}
            >
              {t.label}
            </button>
          ))}
        </div>
        <PalettePicker />
      </section>

      <Members />

      <GoogleCalendars scrollTo={at === 'google'} />

      <BankAccounts scrollTo={at === 'bank'} />

      <section>
        <h3>Home Screen icon</h3>
        <AppIconPicker />
      </section>

      <section>
        <h3>Data</h3>
        <p className="note" style={{ margin: '0 0 10px' }}>
          {sync.online ? `${sync.failed ? "Couldn't refresh. " : ''}Last updated at ${clock(sync.syncedAt)}.` : `Offline. Showing what was saved at ${clock(sync.syncedAt)}.`}
        </p>
        <button onClick={() => void sync.refresh()} disabled={!sync.online}>Refresh now</button>
      </section>

      <div className="row" style={{ justifyContent: 'flex-end' }}>
        <button className="pri" onClick={() => setDialog(null)}>Done</button>
      </div>
    </div>
  );
}

/** Who lives here. Names fill the Who list on new items and the per-person chore views; an email and password let someone sign in. */
function Members() {
  const { members, canSignIn, emails, items, addMember, removeMember } = useHousehold();
  const { user } = useSession();
  const { today, toast } = useUi();
  const weekStart = addDays(today, -parseDay(today).getDay());
  const weekEnd = addDays(weekStart, 6);
  const [name, setName] = useState('');
  const [error, setError] = useState('');
  const [editing, setEditing] = useState<string | null>(null);

  const add = async (e: FormEvent) => {
    e.preventDefault();
    const n = name.trim();
    if (!n) return setError('Type a name first.');
    if (hasName(members, n)) return setError(`${n} is already in the household.`);
    // Emptied first, so the next name can be typed while this one saves.
    setName('');
    setError('');
    if (!(await addMember(n))) {
      setName((x) => x || n);
      setError(`${n} wasn't saved. Try again.`);
    }
  };

  const choresFor = (m: string) =>
    items.filter((i) => i.type === 'chore' && i.date >= weekStart && i.date <= weekEnd && isFor(i, m)).length;

  return (
    <section>
      <h3>Household</h3>
      {members.length ? (
        <ul className="members">
          {members.map((m) => {
            const open = choresFor(m);
            return (
              <li key={m}>
                <span className="avatar" aria-hidden="true">{m.slice(0, 1).toUpperCase()}</span>
                <span>
                  {m}
                  <small>
                    {open ? `${open} chore${open > 1 ? 's' : ''} this week` : 'No chores this week'}
                    {canSignIn.includes(m) ? ` · ${emails[m] ?? 'No email yet'}` : " · Can't sign in yet"}
                  </small>
                </span>
                <button className="ghost" aria-expanded={editing === m} onClick={() => setEditing(editing === m ? null : m)}>
                  {canSignIn.includes(m) ? 'Change sign-in' : 'Set up sign-in'}
                  <span className="sr-only"> for {m}</span>
                </button>
                {m !== user && <button
                  className="ghost"
                  onClick={() => {
                    removeMember(m);
                    toast({ type: 'chore', label: 'Household', title: `Removed ${m}`, body: 'Their past items stay on the calendar.', undo: () => addMember(m) });
                  }}
                  aria-label={`Remove ${m} from the household`}
                >
                  Remove
                </button>}
                {editing === m && <SignInForm name={m} onClose={() => setEditing(null)} />}
              </li>
            );
          })}
        </ul>
      ) : (
        <p className="note" style={{ margin: '0 0 10px' }}>No one yet. Add the people who share this calendar.</p>
      )}
      <form className="addmember" onSubmit={add} noValidate>
        <label className="sr-only" htmlFor="new-member">New member's name</label>
        <input
          id="new-member"
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="Name"
          maxLength={24}
          autoComplete="off"
          aria-invalid={!!error}
          aria-describedby={error ? 'new-member-err' : undefined}
        />
        <button type="submit">Add member</button>
      </form>
      <p className="err" id="new-member-err" role="alert">{error}</p>
      <p className="note" style={{ margin: 0 }}>Removing someone keeps their past items on the calendar.</p>
    </section>
  );
}

/** Sets the email and password one person signs in with. */
function SignInForm({ name, onClose }: { name: string; onClose: () => void }) {
  const { canSignIn, emails, setSignIn } = useHousehold();
  const { toast } = useUi();
  const has = canSignIn.includes(name);
  const [email, setEmail] = useState(emails[name] ?? '');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<{ on?: 'email' | 'password'; text: string }>({ text: '' });
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (busy) return;
    if (!isEmail(email)) return setError({ on: 'email', text: 'Type a full email, like sam@example.com.' });
    if ((password || !has) && password.length < MIN_PASSWORD) return setError({ on: 'password', text: `Use at least ${MIN_PASSWORD} characters for the password.` });
    setBusy(true);
    const saved = await setSignIn(name, email.trim(), password || undefined);
    setBusy(false);
    if (!saved) return setError({ text: "It wasn't saved. Check the email and try again." });
    onClose();
    toast({ type: 'chore', label: 'Household', title: 'Sign-in saved', body: `${name} signs in with ${email.trim()}.` });
  };

  return (
    <form className="addmember" onSubmit={submit} noValidate>
      <label className="sr-only" htmlFor="member-email">Email for {name}</label>
      <input
        id="member-email"
        value={email}
        onChange={(e) => {
          setEmail(e.target.value);
          setError({ text: '' });
        }}
        placeholder="Email"
        inputMode="email"
        autoCapitalize="none"
        spellCheck={false}
        maxLength={254}
        autoComplete="off"
        autoFocus
        aria-invalid={error.on === 'email'}
        aria-describedby="member-signin-err"
      />
      <label className="sr-only" htmlFor="member-password">{has ? `New password for ${name}, or leave empty to keep the current one` : `Password for ${name}`}</label>
      <input
        id="member-password"
        type="password"
        value={password}
        onChange={(e) => {
          setPassword(e.target.value);
          setError({ text: '' });
        }}
        placeholder={has ? 'New password (optional)' : 'Password'}
        autoComplete="new-password"
        aria-invalid={error.on === 'password'}
        aria-describedby="member-signin-err"
      />
      <button type="submit" disabled={busy}>Save</button>
      <p className="err" id="member-signin-err" role="alert">{error.text}</p>
    </form>
  );
}
