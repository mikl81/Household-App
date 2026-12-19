import { DialogHost } from './components/DialogHost';
import { Header } from './components/Header';
import { PullToRefresh } from './components/PullToRefresh';
import { Toasts } from './components/Toasts';
import { BudgetPage } from './features/budget/BudgetPage';
import { CalendarPage } from './features/calendar/CalendarPage';
import { ChoresPage } from './features/chores/ChoresPage';
import { HomePage } from './features/home/HomePage';
import { InstallHint } from './features/install/InstallHint';
import { EventsPage } from './features/events/EventsPage';
import { NotificationPanel } from './features/notifications/NotificationPanel';
import { useReminders } from './features/notifications/useReminders';
import { HouseholdProvider } from './state/household';
import { UiProvider } from './state/ui';
import { useOpenItemFromUrl } from './state/useOpenItemFromUrl';
import { useRoute } from './state/useRoute';

const PAGES = { home: HomePage, calendar: CalendarPage, events: EventsPage, chores: ChoresPage, budget: BudgetPage };

function Shell() {
  const route = useRoute();
  useReminders({ autoChore: true });
  useOpenItemFromUrl();
  const Page = PAGES[route];
  return (
    <>
      <Header route={route} />
      <PullToRefresh />
      <main className="wrap">
        <InstallHint />
        <Page />
      </main>
      <DialogHost />
      <NotificationPanel />
      <Toasts />
    </>
  );
}

export function App() {
  return (
    <HouseholdProvider>
      <UiProvider>
        <Shell />
      </UiProvider>
    </HouseholdProvider>
  );
}
