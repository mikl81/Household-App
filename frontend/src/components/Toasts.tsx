import { TYPES } from '../data/constants';
import { useUi } from '../state/ui';

/** Short confirmations of something just done here, with Undo where it can be undone. */
export function Toasts() {
  const { toasts, dismissToast } = useUi();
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
            <button onClick={() => dismissToast(t.key)}>Dismiss</button>
          </div>
        </div>
      ))}
    </div>
  );
}
