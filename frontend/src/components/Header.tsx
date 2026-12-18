import { useUi } from '../state/ui';
import { ROUTES, type Route } from '../state/useRoute';
import { useNotifications } from '../features/notifications/useNotifications';

const LABELS: Record<Route, string> = { home: 'Home', calendar: 'Calendar', events: 'Events', chores: 'Chores', budget: 'Budget' };

export function Header({ route }: { route: Route }) {
  const { setDialog, setPanelOpen } = useUi();
  const count = useNotifications().reduce((n, g) => n + g.items.length, 0);
  return (
    <header>
      <div className="wrap">
        <h1>Household</h1>
        <nav aria-label="Sections">
          {ROUTES.map((r) => (
            <a key={r} href={`#${r}`} aria-current={r === route ? 'page' : undefined}>
              {LABELS[r]}
            </a>
          ))}
        </nav>
        <button onClick={() => setDialog({ kind: 'upload' })}>Upload statement</button>
        <button className="bell" aria-label={`Notifications, ${count} upcoming`} onClick={() => setPanelOpen(true)}>
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
            <path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9" />
            <path d="M10.3 21a1.9 1.9 0 0 0 3.4 0" />
          </svg>
          <b>{count}</b>
        </button>
      </div>
    </header>
  );
}
