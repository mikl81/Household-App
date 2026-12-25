import { Fragment, useEffect, useRef } from 'react';
import { Avatar } from '../../components/People';
import { TypeIcon } from '../../components/TypeIcon';
import { doneWord, TYPES } from '../../data/constants';
import { byDateTime, splitWho, sums, txOn } from '../../data/selectors';
import type { Item } from '../../data/types';
import { fmtDay, parseDay, range, relDay, weekStartOf, type DayKey } from '../../lib/dates';
import { billMoney, money } from '../../lib/money';
import { useHousehold } from '../../state/household';
import { useUi } from '../../state/ui';
import { reasonFor, type Attention, type Reason } from '../../state/useAttention';
import { AttentionBanner, AttentionMark } from './AttentionBanner';

interface Props {
  /** What the Calendar tab's number counts. */
  attention: Attention;
  /** The spoken name of an item: title, type, time, who, done and why it is flagged. */
  label: (i: Item, reason?: Reason) => string;
  /** The spending shade behind a day, when shading is on. */
  shade: (k: DayKey, spent: number) => string | undefined;
}

/** The phone calendar: one week, Sunday to Saturday, as a list of days with every item written out. */
export function WeekList({ attention, label, shade }: Props) {
  const { items, transactions } = useHousehold();
  const { day, today, setDialog } = useUi();
  const dayRef = useRef<HTMLLIElement>(null);
  const start = weekStartOf(day);

  // Open on the chosen day, so on a Friday today isn't five days down. Sunday needs no scrolling.
  useEffect(() => {
    const align = () => (day === start ? window.scrollTo(0, 0) : dayRef.current?.scrollIntoView());
    align();
    // Fonts and banners that arrive late move the list, and Safari doesn't hold its place. So keep
    // the day lined up for a moment, or until someone touches the page.
    const ro = new ResizeObserver(align);
    document.querySelectorAll('body > #root > header, main').forEach((el) => ro.observe(el));
    const stop = () => ro.disconnect();
    const timer = window.setTimeout(stop, 2000);
    const signs = ['pointerdown', 'touchstart', 'wheel', 'keydown'] as const;
    signs.forEach((s) => window.addEventListener(s, stop, { once: true, passive: true }));
    return () => {
      stop();
      window.clearTimeout(timer);
      signs.forEach((s) => window.removeEventListener(s, stop));
    };
  }, [day, start]);

  return (
    <ul className="week">
      {range(start, 7).map((k) => {
        const its = items.filter((i) => i.date === k).sort(byDateTime);
        const s = sums(txOn(transactions, k));
        const cameIn = s.income + Math.max(0, -s.spent);
        const d = parseDay(k);
        const near = Math.abs(d.getTime() - parseDay(today).getTime()) < 1.5 * 864e5 ? relDay(k, today) : '';
        // The list opens at the chosen day, so the banner sits right above that day to be seen first.
        const banner = k === day && attention.count > 0;
        return (
          <Fragment key={k}>
          {banner && <li ref={dayRef} className="wattn"><AttentionBanner attention={attention} /></li>}
          <li ref={k === day && !banner ? dayRef : undefined} className={`wday${k === today ? ' today' : ''}${k < today ? ' past' : ''}`} style={{ background: shade(k, s.spent) }}>
            <div className="whead">
              <button className="wopen" onClick={() => setDialog({ kind: 'day', date: k })} aria-label={`${fmtDay(k)}${k === today ? ', today' : ''}: open day${cameIn ? `, ${money(cameIn)} in` : ''}${s.spent > 0 ? `, ${money(s.spent)} spent` : ''}`}>
                <b className="wnum">{d.getDate()}</b>
                <span className="wname">
                  {d.toLocaleDateString('en-US', { weekday: 'long' })}
                  {near && <small>{near}</small>}
                </span>
                <span className="wmoney">
                  {cameIn > 0 && <span className="inc">+{money(cameIn)}</span>}
                  {s.spent > 0 && <span>−{money(s.spent)}</span>}
                </span>
              </button>
              <button className="wadd" aria-label={`Add to ${fmtDay(k)}`} onClick={() => setDialog({ kind: 'form', date: k })}>
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" aria-hidden="true">
                  <path d="M12 5v14M5 12h14" />
                </svg>
              </button>
            </div>
            {its.map((i) => {
              const reason = reasonFor(attention, i.id);
              return (
              <button
                key={i.id}
                className={`witem${i.done ? ' done' : ''}${reason ? ' flagged' : ''}`}
                style={{ ['--k' as string]: i.color ?? TYPES[i.type].color }}
                onClick={() => setDialog({ kind: 'item', id: i.id })}
                aria-label={label(i, reason)}
              >
                <span className="pic"><TypeIcon type={i.type} size={20} /></span>
                <span className="wtext">
                  <b>{i.title}</b>
                  <small>{reason && <em>{reason} · </em>}{i.type === 'bill' || i.type === 'income' ? i.amount == null ? billMoney(i.amount) : `${money(i.received ?? i.amount)} ${i.done ? doneWord(i.type) : i.type === 'bill' ? 'due' : 'expected'}` : i.time || 'Any time'}</small>
                </span>
                {i.type !== 'bill' && (
                  <span className="wwho">{splitWho(i.who).map((n) => <Avatar key={n} name={n} />)}</span>
                )}
                {reason && <AttentionMark />}
              </button>
              );
            })}
            {!its.length && <p className="wnone">Nothing planned</p>}
          </li>
          </Fragment>
        );
      })}
    </ul>
  );
}
