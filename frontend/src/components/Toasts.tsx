import { TYPES } from '../data/constants';
import { useHousehold } from '../state/household';
import { useUi, type Toast } from '../state/ui';

export function Toasts() {
  const { toasts, dismissToast, toast, setDialog } = useUi();
  const { setDone } = useHousehold();

  const act = (t: Toast, action: 'done' | 'snooze' | 'open' | 'dismiss') => {
    dismissToast(t.key);
    if (action === 'done' && t.itemId) setDone(t.itemId, true);
    if (action === 'open' && t.itemId) setDialog({ kind: 'item', id: t.itemId });
    // A real snooze would be a worker job one hour out; the prototype waits 8 seconds.
    if (action === 'snooze') setTimeout(() => toast({ ...t }), 8000);
  };

  return (
    <div className="toasts" aria-live="polite">
      {toasts.map((t) => (
        <div className="toast" key={t.key}>
          <span className="tag" style={{ ['--k' as string]: TYPES[t.type].color }}>
            {t.label ?? TYPES[t.type].name}
          </span>
          <strong>{t.title}</strong>
          <p>{t.body}</p>
          <div className="row" style={{ margin: 0 }}>
            {t.itemId && t.type === 'chore' && (
              <>
                <button className="pri" onClick={() => act(t, 'done')}>Done</button>
                <button onClick={() => act(t, 'snooze')}>Snooze 1 hr</button>
              </>
            )}
            {t.undo && (
              <button
                className="pri"
                onClick={() => {
                  dismissToast(t.key);
                  t.undo?.();
                }}
              >
                {(t.ticks ?? 0) > 1 ? 'Undo last' : 'Undo'}
              </button>
            )}
            {t.itemId && t.type !== 'chore' && (
              <button className="pri" onClick={() => act(t, 'open')}>View</button>
            )}
            <button onClick={() => act(t, 'dismiss')}>Dismiss</button>
          </div>
        </div>
      ))}
    </div>
  );
}
