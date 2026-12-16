import { useEffect } from 'react';
import { useUi } from './ui';

/** A tapped push notification opens ./?item=<id>#calendar: show that item's pop-up, then tidy the URL. */
export function useOpenItemFromUrl() {
  const { setDialog } = useUi();
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const id = Number(params.get('item'));
    if (!id) return;
    setDialog({ kind: 'item', id });
    params.delete('item');
    const qs = params.toString();
    history.replaceState(null, '', `${window.location.pathname}${qs ? `?${qs}` : ''}${window.location.hash}`);
  }, [setDialog]);
}
