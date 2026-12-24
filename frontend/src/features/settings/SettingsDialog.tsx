import { useState, type FormEvent } from 'react';
import { applyTheme, getTheme, type Theme } from '../../lib/theme';
import { isFor } from '../../data/selectors';
import { hasName, useHousehold } from '../../state/household';
import { MIN_PASSWORD, useSession } from '../../state/session';
import { Avatar } from '../../components/People';
import { addDays, parseDay } from '../../lib/dates';
import { useUi } from '../../state/ui';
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
export function SettingsDialog({ at }: { at?: 'google' }) {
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

/** Who lives here. Names fill the Who list on new items and the per-person chore views; a password lets someone sign in. */
function Members() {
  const { members, canSignIn, items, addMember, removeMember } = useHousehold();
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
                    {!canSignIn.includes(m) && " · Can't sign in yet"}
                  </small>
                </span>
                <button className="ghost" aria-expanded={editing === m} onClick={() => setEditing(editing === m ? null : m)}>
                  {canSignIn.includes(m) ? 'Change password' : 'Set password'}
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
                {editing === m && <PasswordForm name={m} onClose={() => setEditing(null)} />}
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

/** Sets the password one person signs in with. */
function PasswordForm({ name, onClose }: { name: string; onClose: () => void }) {
  const { setPassword } = useHousehold();
  const { toast } = useUi();
  const [value, setValue] = useState('');
  const [error, setError] = useState('');

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (value.length < MIN_PASSWORD) return setError(`Use at least ${MIN_PASSWORD} characters.`);
    if (!(await setPassword(name, value))) return setError("It wasn't saved. Try again.");
    onClose();
    toast({ type: 'chore', label: 'Household', title: 'Password saved', body: `${name} can sign in with their name and this password.` });
  };

  return (
    <form className="addmember" onSubmit={submit} noValidate>
      <label className="sr-only" htmlFor="member-password">New password for {name}</label>
      <input
        id="member-password"
        type="password"
        value={value}
        onChange={(e) => {
          setValue(e.target.value);
          setError('');
        }}
        placeholder="New password"
        autoComplete="new-password"
        autoFocus
        aria-invalid={!!error}
        aria-describedby="member-password-err"
      />
      <button type="submit">Save</button>
      <p className="err" id="member-password-err" role="alert">{error}</p>
    </form>
  );
}
