import { AppMark } from './components/AppMark';
import { DialogHost } from './components/DialogHost';
import { Header } from './components/Header';
import { Toasts } from './components/Toasts';
import { usePlaidReturn } from './features/bank/plaidLink';
import { BudgetPage } from './features/budget/BudgetPage';
import { CalendarPage } from './features/calendar/CalendarPage';
import { ChoresPage } from './features/chores/ChoresPage';
import { HomePage } from './features/home/HomePage';
import { InstallHint } from './features/install/InstallHint';
import { EventsPage } from './features/events/EventsPage';
import { useGoogleReturn } from './features/google/useGoogleReturn';
import { AddEmailPage } from './features/signin/AddEmailPage';
import { SignInPage } from './features/signin/SignInPage';
import { HouseholdProvider, useHousehold } from './state/household';
import { SessionProvider, useSession } from './state/session';
import { UiProvider, useUi } from './state/ui';
import { useRoute } from './state/useRoute';

const PAGES = { home: HomePage, calendar: CalendarPage, events: EventsPage, chores: ChoresPage, budget: BudgetPage };

function Shell() {
  const route = useRoute();
  const Page = PAGES[route];
  const { day, today } = useUi();
  const { loaded, sync } = useHousehold();
  useGoogleReturn();
  usePlaidReturn();
  // Home is always about today, whatever day the other tabs are on.
  const ready = loaded(route === 'home' ? today : day);
  return (
    <>
      <Header route={route} />
      <main className="wrap">
        <InstallHint />
        {ready ? <Page /> : <Waiting failed={sync.failed} retry={sync.refresh} />}
      </main>
      <DialogHost />
      <Toasts />
    </>
  );
}

/** In place of a screen until its data is here, so it never shows an empty budget or a free day that isn't true. */
function Waiting({ failed, retry }: { failed: boolean; retry: () => unknown }) {
  return (
    <div className="waiting" role="status">
      {failed ? (
        <>
          <p>Can't reach the app right now. Check your connection.</p>
          <button className="pri" onClick={() => void retry()}>Try again</button>
        </>
      ) : (
        <p>Loading…</p>
      )}
    </div>
  );
}

/** The app for whoever is signed in, or the sign-in screen. Signing out closes pop-ups and goes back to today. */
function Gate() {
  const { status, household, memberId, email, check } = useSession();
  if (status === 'out') return <SignInPage />;
  if (status !== 'in') {
    return (
      <main className="wrap opening">
        <AppMark />
        <Waiting failed={status === 'unreachable'} retry={check} />
      </main>
    );
  }
  if (!email) return <AddEmailPage />;
  return (
    <UiProvider key={`${household?.id} ${memberId}`}>
      <HouseholdProvider>
        <Shell />
      </HouseholdProvider>
    </UiProvider>
  );
}

export function App() {
  return (
    <SessionProvider>
      <Gate />
    </SessionProvider>
  );
}
