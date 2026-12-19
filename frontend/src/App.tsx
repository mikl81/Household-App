import { DialogHost } from './components/DialogHost';
import { Header } from './components/Header';
import { Toasts } from './components/Toasts';
import { BudgetPage } from './features/budget/BudgetPage';
import { CalendarPage } from './features/calendar/CalendarPage';
import { ChoresPage } from './features/chores/ChoresPage';
import { HomePage } from './features/home/HomePage';
import { InstallHint } from './features/install/InstallHint';
import { EventsPage } from './features/events/EventsPage';
import { SignInPage } from './features/signin/SignInPage';
import { HouseholdProvider } from './state/household';
import { SessionProvider, useSession } from './state/session';
import { UiProvider } from './state/ui';
import { useRoute } from './state/useRoute';

const PAGES = { home: HomePage, calendar: CalendarPage, events: EventsPage, chores: ChoresPage, budget: BudgetPage };

function Shell() {
  const route = useRoute();
  const Page = PAGES[route];
  return (
    <>
      <Header route={route} />
      <main className="wrap">
        <InstallHint />
        <Page />
      </main>
      <DialogHost />
      <Toasts />
    </>
  );
}

/** The app for whoever is signed in, or the sign-in screen. Signing out closes pop-ups and goes back to today. */
function Gate() {
  const { user } = useSession();
  if (!user) return <SignInPage />;
  return (
    <UiProvider>
      <Shell />
    </UiProvider>
  );
}

export function App() {
  return (
    <HouseholdProvider>
      <SessionProvider>
        <Gate />
      </SessionProvider>
    </HouseholdProvider>
  );
}
