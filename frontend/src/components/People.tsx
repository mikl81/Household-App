import { initials, splitWho } from '../data/selectors';

export function Avatar({ name }: { name: string }) {
  return <span className="avatar" aria-hidden="true">{initials(name) || '?'}</span>;
}

/** Who an item is for, as an initial and a name each, so it can be found without reading the row. */
export function People({ who, anyone }: { who: string; anyone?: boolean }) {
  const names = splitWho(who);
  if (!names.length && !anyone) return null;
  return (
    <span className="people">
      {(names.length ? names : ['Anyone']).map((n) => (
        <span key={n}>
          <Avatar name={n === 'Anyone' ? '' : n} />
          {n}
        </span>
      ))}
    </span>
  );
}
