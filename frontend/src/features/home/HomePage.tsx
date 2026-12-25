import type { CSSProperties, ReactNode } from 'react';
import { isCheckable, itemColor } from '../../data/constants';
import { billsToCome, budgetsIn, byDateTime, householdPeople, isFor, OVERDUE_BILL_DAYS, OVERDUE_CHORE_DAYS, spentByCategory } from '../../data/selectors';
import type { Item } from '../../data/types';
import { addDays, hm, monthKey, parseDay, relDay, shortDay, to24 } from '../../lib/dates';
import { billMoney, money } from '../../lib/money';
import { STALE_MS, useHousehold } from '../../state/household';
import { useUi } from '../../state/ui';
import { useSetDone } from '../../state/useSetDone';

/** ok: nothing to do. warn: worth a look. bad: act now. */
type Level = 'ok' | 'warn' | 'bad';

/** Small status icons beside each row's verdict, drawn in the same stroke as the row icons. */
const STATUS_ICONS = {
  check: <><circle cx="12" cy="12" r="9" /><path d="m8 12.5 2.8 2.8L16 10" /></>,
  fast: <><path d="m3 17 6-6 4 4 8-8" /><path d="M15 7h6v6" /></>,
  alert: <><path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z" /><path d="M12 9v4M12 17h.01" /></>,
  clock: <><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></>,
  hourglass: <><path d="M6 2h12M6 22h12" /><path d="M7 2v4l5 6 5-6V2M7 22v-4l5-6 5 6v4" /></>,
  sun: <><circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" /></>,
  info: <><circle cx="12" cy="12" r="9" /><path d="M12 11v5M12 8h.01" /></>,
  offline: <><path d="M2 8.8a15 15 0 0 1 4.2-2.6M22 8.8A15 15 0 0 0 10.7 5M5 12.9a10 10 0 0 1 5.2-2.7M19 12.9a10 10 0 0 0-2.4-1.6M8.5 16.4a5 5 0 0 1 7 0M12 20h.01M2 2l20 20" /></>,
};
type StatusIcon = keyof typeof STATUS_ICONS;

const PERSON_COLORS = ['var(--c1)', 'var(--c2)', 'var(--c5)', 'var(--c7)', 'var(--c6)', 'var(--c4)'];
const BILLS_AHEAD_DAYS = 14;

const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`;
const clock = (d: Date) => d.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' });
const worst = (levels: Level[]): Level => (levels.includes('bad') ? 'bad' : levels.includes('warn') ? 'warn' : 'ok');

function Icon({ d, size = 30 }: { d: ReactNode; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {d}
    </svg>
  );
}

function Row(props: { name: string; id?: string; href: string; icon: ReactNode; level: Level; status: StatusIcon; verdict: string; figure: ReactNode; note: string; children: ReactNode }) {
  return (
    <section className={`drow2 ${props.level}`} aria-labelledby={`dash-${props.id ?? props.name}`}>
      <div className="dname">
        <h3 id={`dash-${props.id ?? props.name}`}>
          <a href={props.href}>
            <Icon d={props.icon} />
            {props.name}
          </a>
        </h3>
        <p className="dverdict"><Icon d={STATUS_ICONS[props.status]} size={20} />{props.verdict}</p>
      </div>
      <div className="dfig">
        <strong>{props.figure}</strong>
        <small>{props.note}</small>
      </div>
      <div className="ddetail">{props.children}</div>
    </section>
  );
}

/** Shows when the numbers were last confirmed, and warns when they may be out of date. */
function Freshness({ now }: { now: Date }) {
  const { sync } = useHousehold();
  const stale = now.getTime() - sync.syncedAt.getTime() > STALE_MS;
  if (sync.online && !stale) return null;
  return (
    <div className="dstale" role="status">
      <Icon d={STATUS_ICONS[sync.online ? 'clock' : 'offline']} size={22} />
      <p>
        {sync.online
          ? `Couldn't refresh since ${clock(sync.syncedAt)}. What you see may be out of date.`
          : `You're offline. This is what was saved at ${clock(sync.syncedAt)}, so it may be out of date.`}
      </p>
      {sync.online && <button onClick={sync.refresh}>Try again</button>}
    </div>
  );
}

/** One person's chores this week plus anything they missed, overdue first, each tickable and openable. */
function ChoreList({ list, today }: { list: Item[]; today: string }) {
  const setDone = useSetDone();
  const { setDialog } = useUi();
  if (!list.length) return <p className="dmeta">No chores this week.</p>;
  const when = (i: Item) =>
    !i.done && i.date < today ? `Overdue · ${shortDay(i.date)}` : i.date === today ? 'Today' : i.date === addDays(today, 1) ? 'Tomorrow' : shortDay(i.date);
  return (
    <ul className="dchecks dplist">
      {list.map((i) => (
        <li key={i.id} className={i.done ? 'done' : i.date < today ? 'late' : ''}>
          <label className="mcheck"><input type="checkbox" checked={i.done} onChange={(e) => setDone(i.id, e.target.checked)} aria-label={`Done: ${i.title}`} /></label>
          <button onClick={() => setDialog({ kind: 'item', id: i.id })}>
            <b>{i.time ? `${i.time} · ` : ''}{i.title}</b>
            <span>{when(i)}</span>
          </button>
        </li>
      ))}
    </ul>
  );
}

/** Name, count, progress bar and overdue note: the face of a person's card. */
function PersonFace({ p, d, total, behind }: { p: string; d: number; total: number; behind: number }) {
  return (
    <>
      <b>
        {p}
        <span>{total ? `${d}/${total}` : 'None'}</span>
      </b>
      {total ? (
        <span className="dbar" role="img" aria-label={`${p}: ${d} of ${total} done this week`}>
          <i style={{ width: `${(d / total) * 100}%` }} />
        </span>
      ) : (
        <span className="dnone">No chores this week</span>
      )}
      {behind > 0 && <span className="dlate">{behind} overdue</span>}
    </>
  );
}

/** Each person's card opens a pop-up card with their chores, so a child can find and tick their own. */
function PeopleChores({ people, week, overdue, today }: { people: string[]; week: Item[]; overdue: Item[]; today: string }) {
  const listFor = (p: string) => {
    const late = overdue.filter((i) => isFor(i, p));
    const ids = new Set(late.map((i) => i.id));
    return [...late, ...week.filter((i) => isFor(i, p) && !ids.has(i.id)).sort(byDateTime)];
  };
  return (
    <ul className="dpeople">
      {people.map((p, n) => {
        const mine = week.filter((i) => isFor(i, p));
        const k = { '--k': PERSON_COLORS[n % PERSON_COLORS.length] } as CSSProperties;
        const popId = `dpop-${n}`;
        return (
          <li key={p} style={k}>
            <button className="dptile" popoverTarget={popId}>
              <PersonFace p={p} d={mine.filter((i) => i.done).length} total={mine.length} behind={overdue.filter((i) => isFor(i, p)).length} />
            </button>
            <div className="dpop" id={popId} popover="auto" style={k}>
              <div className="dpophead">
                <h4><i aria-hidden="true" />{p}'s chores</h4>
                <button className="ghost" popoverTarget={popId} popoverTargetAction="hide">Close</button>
              </div>
              <ChoreList list={listFor(p)} today={today} />
              <a className="dpopall" href="#chores">Open the Chores tab</a>
            </div>
          </li>
        );
      })}
    </ul>
  );
}

export function HomePage() {
  const { items, transactions, budgets: plan, categories, members, sync } = useHousehold();
  const { setDialog, now, today } = useUi();
  const setDone = useSetDone();
  // The dashboard is always about today, whatever day is picked on the other tabs. The clock
  // re-reads every minute and on wake, so a shared iPad left open never shows yesterday.
  const nowHm = hm(now);
  const open = (id: string) => () => setDialog({ kind: 'item', id });

  // Money: this month's spending against the budget and against the calendar.
  const mk = monthKey(now);
  const daysInMonth = new Date(now.getFullYear(), now.getMonth() + 1, 0).getDate();
  const monthPct = now.getDate() / daysInMonth;
  const spentBy = spentByCategory(transactions, categories, mk);
  const budgets = budgetsIn(plan, mk);
  const budgetOf = (c: string) => budgets[c] ?? 0;
  const budget = categories.reduce((a, c) => a + budgetOf(c), 0);
  const spent = categories.reduce((a, c) => a + spentBy[c], 0);
  const hasBudget = budget > 0;
  const left = budget - spent;
  // The same sum as the Budget page: what's left also has to cover this month's unpaid bills.
  const owed = billsToCome(items, transactions, mk);
  const owedTotal = owed.reduce((a, b) => a + (b.amount ?? 0), 0);
  const after = left - owedTotal;
  const short = hasBudget && left >= 0 && after < 0;
  const spentPct = hasBudget ? spent / budget : 0;
  const hot = categories.filter((c) => budgetOf(c) > 0 && spentBy[c] / budgetOf(c) > monthPct + 0.1).sort(
    (a, b) => spentBy[b] / budgetOf(b) - spentBy[a] / budgetOf(a),
  );
  const moneyLevel: Level = !hasBudget ? 'ok' : left < 0 ? 'bad' : short || spentPct > monthPct + 0.05 ? 'warn' : 'ok';
  const moneyVerdict = !hasBudget ? 'No budget set' : short ? 'Bills not covered' : { ok: 'On pace', warn: 'A bit fast', bad: 'Over budget' }[moneyLevel];
  const moneyStatus: StatusIcon = !hasBudget ? 'info' : short ? 'alert' : ({ ok: 'check', warn: 'fast', bad: 'alert' } as const)[moneyLevel];
  const daysLeft = daysInMonth - now.getDate() + 1;

  // Bills: unpaid ones only. Past-due bills come first, then the next two weeks.
  const unpaid = items.filter((i) => i.type === 'bill' && !i.done).sort(byDateTime);
  const pastDue = unpaid.filter((b) => b.date < today && b.date >= addDays(today, -OVERDUE_BILL_DAYS));
  const upcoming = unpaid.filter((b) => b.date >= today && b.date <= addDays(today, BILLS_AHEAD_DAYS));
  const bills = [...pastDue, ...upcoming];
  const billsTotal = bills.reduce((a, b) => a + (b.amount ?? 0), 0);
  const dueToday = upcoming.filter((b) => b.date === today);
  const dueTomorrow = upcoming.filter((b) => b.date === addDays(today, 1));
  const billsLevel: Level = pastDue.length || dueToday.length ? 'bad' : dueTomorrow.length ? 'warn' : 'ok';
  const billsVerdict = pastDue.length
    ? `${pastDue.length} past due`
    : dueToday.length
      ? `${dueToday.length} due today`
      : dueTomorrow.length
        ? `${dueTomorrow.length} due tomorrow`
        : upcoming.length
          ? 'Nothing urgent'
          : 'Nothing due';
  const billWhen = (b: Item) =>
    b.date < today ? `Past due · ${shortDay(b.date)}` : b.date <= addDays(today, 1) ? `${relDay(b.date, today)}, ${shortDay(b.date)}` : shortDay(b.date);

  // Chores: this week's progress (Sunday to Saturday, as on the Chores page), but anything
  // missed in the last two weeks still counts as overdue, so Sunday never wipes the slate.
  const chores = items.filter((i) => i.type === 'chore');
  const weekStart = addDays(today, -parseDay(today).getDay());
  const weekEnd = addDays(weekStart, 6);
  const week = chores.filter((i) => i.date >= weekStart && i.date <= weekEnd);
  const choresDone = week.filter((i) => i.done).length;
  const overdue = chores.filter((i) => !i.done && i.date < today && i.date >= addDays(today, -OVERDUE_CHORE_DAYS));
  const choresLevel: Level = overdue.length > 2 ? 'bad' : overdue.length ? 'warn' : 'ok';
  const choresVerdict = overdue.length
    ? `${overdue.length} overdue`
    : !week.length
      ? 'Nothing this week'
      : choresDone === week.length
        ? 'All done'
        : 'On track';
  // The household's members (from Settings), plus anyone else with a chore due now, in a stable order.
  const people = householdPeople(members, [...week, ...overdue]);

  // Today: everything on the calendar except bills. Only tasks, errands and chores can be "left";
  // an event simply happens. A timed one whose time has passed without being ticked is late.
  const todays = items.filter((i) => i.date === today && i.type !== 'bill').sort(byDateTime);
  const todo = todays.filter((i) => isCheckable(i) && !i.done);
  const isLate = (i: Item) => isCheckable(i) && !i.done && !!to24(i.time) && to24(i.time) < nowHm;
  const isPast = (i: Item) => i.type === 'event' && !!to24(i.time) && to24(i.time) < nowHm;
  const late = todo.filter(isLate);
  const pay = todays.filter((i) => i.type === 'income' && !i.done);
  const next = todays.find((i) => !i.done && !!to24(i.time) && to24(i.time) >= nowHm);
  const todayLevel: Level = late.length ? 'warn' : 'ok';
  const todayStatus: StatusIcon = late.length ? 'clock' : todo.length || next || pay.length ? 'hourglass' : todays.length ? 'check' : 'sun';
  const todayVerdict = late.length
    ? `${late.length} late`
    : todo.length
      ? `${plural(todo.length, 'thing')} to do`
      : next
        ? 'Nothing to tick off'
        : pay.length
          ? 'Money due in'
        : todays.length
          ? 'All done'
          : 'Free day';
  // The big figure answers "what's next?"; with nothing ahead it falls back to what's late or unscheduled.
  const label = (i: Item) => `${i.title}${i.who ? ` · ${i.who}` : ''}`;
  const [todayFigure, todayNote] = next
    ? [next.time, `Next: ${label(next)}`]
    : late.length
      ? [late[0].time, `Late: ${label(late[0])}`]
      : todo.length
        ? [String(todo.length), 'to do, no set time']
        : pay.length
          ? [money(pay.reduce((a, i) => a + (i.amount ?? 0), 0)), 'expected today']
        : todays.length
          ? ['Done', 'nothing left today']
          : ['Free', 'nothing on the calendar'];

  // The headline sums up all four rows.
  const level = worst([moneyLevel, billsLevel, choresLevel, todayLevel]);
  const headline = { bad: ['Needs', 'attention'], warn: ['Mostly', 'on track'], ok: ['All', 'on track'] }[level];
  const reasons = [
    hasBudget && left < 0 && `Spending is ${money(-left)} over the month's budget.`,
    short && `The month's budget is ${money(-after)} short once bills are paid.`,
    moneyLevel === 'warn' && !short && 'Spending is a little ahead of the month.',
    pastDue.length && `${plural(pastDue.length, 'bill')} past due.`,
    dueToday.length && `${plural(dueToday.length, 'bill')} due today.`,
    dueTomorrow.length && `${plural(dueTomorrow.length, 'bill')} due tomorrow.`,
    overdue.length && `${plural(overdue.length, 'chore')} overdue.`,
    late.length && `${late.length === 1 ? `${late[0].title} is` : `${late.length} things are`} late today.`,
  ].filter(Boolean);

  return (
    <div className={`dash ${level}`}>
      <Freshness now={now} />
      <section className="dhead">
        <div>
          <p className="ddate">
            Updated {clock(sync.syncedAt)}
          </p>
          <h2>
            {headline[0]} <em>{headline[1]}</em>
          </h2>
        </div>
        <p>{reasons.length ? reasons.join(' ') : 'Money, bills, chores and today all look fine.'}</p>
      </section>

      <div className="drows">
        <Row
          name="Money"
          href="#budget"
          icon={<><rect x="2" y="6" width="20" height="13" rx="2" /><circle cx="12" cy="12.5" r="2.5" /></>}
          level={moneyLevel}
          status={moneyStatus}
          verdict={moneyVerdict}
          figure={money(hasBudget ? Math.abs(left < 0 ? left : after) : spent)}
          note={!hasBudget ? 'spent this month' : left < 0 ? `over the ${money(budget)} budget` : short ? 'short after bills' : owedTotal ? 'left after bills this month' : `left of ${money(budget)} this month`}
        >
          {hasBudget ? (
            <>
              <div
                className="dpace"
                role="img"
                aria-label={`${Math.round(spentPct * 100)}% of the budget spent, ${Math.round(monthPct * 100)}% of the month gone`}
              >
                <i style={{ width: `${Math.min(100, spentPct * 100)}%` }} />
                <u style={{ left: `${monthPct * 100}%` }} />
              </div>
              <p className="dmeta">
                {Math.round(spentPct * 100)}% spent, {Math.round(monthPct * 100)}% of the month gone.{' '}
                {owedTotal > 0 && `${plural(owed.length, 'bill')} worth ${money(owedTotal)} still to be paid. `}
                {after > 0 && `About ${money(after / daysLeft)} a day for the ${plural(daysLeft, 'day')} left. `}
                {hot.length > 0 && `${hot.slice(0, 2).join(' and ')} ${hot.length > 1 ? 'are' : 'is'} running highest.`}
              </p>
            </>
          ) : (
            <p className="dmeta">
              Set a monthly amount for each category and this row will show whether spending is on pace. <a href="#budget">Set a budget</a>
            </p>
          )}
        </Row>


        <Row
          name="Bills"
          href="#budget"
          icon={<><path d="M6 2h12v20l-3-2-3 2-3-2-3 2z" /><path d="M9 7h6M9 11h6" /></>}
          level={billsLevel}
          status={({ ok: 'check', warn: 'clock', bad: 'alert' } as const)[billsLevel]}
          verdict={billsVerdict}
          figure={money(billsTotal)}
          note={pastDue.length ? 'unpaid, including past due' : `due in the next ${BILLS_AHEAD_DAYS} days`}
        >
          {bills.length ? (
            <ul className="dchecks">
              {bills.slice(0, 4).map((b) => (
                <li key={b.id} className={b.date <= addDays(today, 1) ? 'soon' : ''}>
                  <label className="mcheck"><input type="checkbox" checked={b.done} onChange={(e) => setDone(b.id, e.target.checked)} aria-label={`Paid: ${b.title}, ${billMoney(b.amount, money)}`} /></label>
                  <button onClick={open(b.id)}>
                    <b>{b.title} · {billMoney(b.amount, money)}</b>
                    <span>{billWhen(b)}</span>
                  </button>
                </li>
              ))}
              {bills.length > 4 && <li className="dmore"><a href="#budget">+{bills.length - 4} more</a></li>}
            </ul>
          ) : (
            <p className="dmeta">Every bill is paid and nothing is due in the next {BILLS_AHEAD_DAYS} days.</p>
          )}
        </Row>

        <Row
          name="Chores"
          href="#chores"
          icon={<><rect x="3" y="3" width="18" height="18" rx="3" /><path d="m8 12 3 3 5-6" /></>}
          level={choresLevel}
          status={overdue.length ? 'clock' : week.length ? 'check' : 'info'}
          verdict={choresVerdict}
          figure={week.length ? `${choresDone} of ${week.length}` : '0'}
          note={week.length ? 'done this week' : 'chores this week'}
        >
          {people.length ? (
            <PeopleChores people={people} week={week} overdue={overdue} today={today} />
          ) : (
            <p className="dmeta">
              No one has any chores yet. <a href="#chores">Add a chore</a>
            </p>
          )}
        </Row>


        <Row
          name="Today"
          id="today"
          href="#events"
          icon={<><rect x="3" y="5" width="18" height="16" rx="2" /><path d="M3 10h18M8 3v4M16 3v4" /></>}
          level={todayLevel}
          status={todayStatus}
          verdict={todayVerdict}
          figure={todayFigure}
          note={todayNote}
        >
          {todays.length ? (
            <ul className="dchecks">
              {todays.slice(0, 6).map((i) => {
                const lateNow = isLate(i);
                const paid = i.type === 'income' && `${billMoney(i.received ?? i.amount, money)} ${i.done ? 'received' : 'expected'}`;
                const meta = [lateNow && 'Late', paid, i.who, i.type === 'event' ? i.where : i.type === 'income' ? '' : i.type].filter(Boolean).join(' · ');
                return (
                  <li key={i.id} className={i.done ? 'done' : lateNow ? 'late' : isPast(i) ? 'past' : ''} style={{ '--k': itemColor(i) } as CSSProperties}>
                    {isCheckable(i) || i.type === 'income' ? (
                      <label className="mcheck"><input type="checkbox" checked={i.done} onChange={(e) => setDone(i.id, e.target.checked)} aria-label={`${i.type === 'income' ? 'Received' : 'Done'}: ${i.title}`} /></label>
                    ) : (
                      <i aria-hidden="true" />
                    )}
                    <button onClick={open(i.id)}>
                      <b>{i.time ? `${i.time} · ` : ''}{i.title}</b>
                      <span>{meta}</span>
                    </button>
                  </li>
                );
              })}
              {todays.length > 6 && <li className="dmore"><a href="#events">+{todays.length - 6} more</a></li>}
            </ul>
          ) : (
            <p className="dmeta">Nothing is on the calendar today.</p>
          )}
        </Row>
      </div>
    </div>
  );
}
