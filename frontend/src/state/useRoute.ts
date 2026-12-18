import { useEffect, useState } from 'react';

export const ROUTES = ['home', 'calendar', 'events', 'chores', 'budget'] as const;
export type Route = (typeof ROUTES)[number];

const read = (): Route => {
  const h = window.location.hash.slice(1);
  return (ROUTES as readonly string[]).includes(h) ? (h as Route) : 'home';
};

/** Hash routing (#home, #calendar, #events, #chores, #budget) so views can be bookmarked. */
export function useRoute(): Route {
  const [route, setRoute] = useState(read);
  useEffect(() => {
    const onChange = () => {
      setRoute(read());
      window.scrollTo(0, 0);
    };
    window.addEventListener('hashchange', onChange);
    return () => window.removeEventListener('hashchange', onChange);
  }, []);
  return route;
}
