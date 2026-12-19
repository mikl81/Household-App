import { useEffect, useState } from 'react';
import { AppMark } from '../../components/AppMark';
import { ACCENTS, applyAccent, DEFAULT_ACCENT, getAccent, PALETTE_GROUPS, showAccent, type Accent } from '../../lib/theme';

/**
 * One palette for the whole app, each shown as its app icon. Pointing at one (or reaching it with
 * Tab) previews it on the page; tapping or clicking keeps it, anything else puts the saved one back.
 */
export function PalettePicker() {
  const [saved, setSaved] = useState(getAccent);
  const revert = () => showAccent(getAccent());
  // Closing Settings mid-preview, with Escape say, also puts the saved one back.
  useEffect(() => revert, []);

  const pick = (id: Accent) => {
    applyAccent(id);
    setSaved(id);
  };

  return (
    <div className="palettes" role="group" aria-label="Colour palette" onPointerLeave={revert} onBlur={revert}>
      {PALETTE_GROUPS.map((g) => (
        <div key={g} role="group" aria-label={g}>
          <h4>{g}</h4>
          <div>
            {ACCENTS.filter((a) => a.group === g).map((a) => (
              <button
                key={a.id}
                aria-pressed={saved === a.id}
                aria-label={a.id === DEFAULT_ACCENT ? `${a.label} (default)` : a.label}
                onPointerEnter={(e) => e.pointerType === 'mouse' && showAccent(a.id)}
                onFocus={() => showAccent(a.id)}
                onClick={() => pick(a.id)}
              >
                <AppMark bg={a.color} accent={a.acc} />
                {a.label}
                <span className="dots" aria-hidden="true">
                  {[a.color, a.sec, a.acc].map((c) => <i key={c} style={{ background: c }} />)}
                </span>
              </button>
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}
