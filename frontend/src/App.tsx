import { DialogHost } from './components/DialogHost';
import { Header } from './components/Header';
import { Toasts } from './components/Toasts';
import { BudgetPage } from './features/budget/BudgetPage';
import { CalendarPage } from './features/calendar/CalendarPage';
import { ChoresPage } from './features/chores/ChoresPage';
import { EventsPage } from './features/events/EventsPage';
import { NotificationPanel } from './features/notifications/NotificationPanel';
import { useReminders } from './features/notifications/useReminders';
import { HouseholdProvider } from './state/household';
import { UiProvider } from './state/ui';
import { useRoute } from './state/useRoute';

const PAGES = { calendar: CalendarPage, events: EventsPage, chores: ChoresPage, budget: BudgetPage };

function Shell() {
  const route = useRoute();
  useReminders({ autoChore: true });
  const Page = PAGES[route];
  return (
    <>
      <Header route={route} />
      <main className="wrap">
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
