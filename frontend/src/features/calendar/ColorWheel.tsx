import { useRef, type KeyboardEvent } from 'react';
import { RAINBOW } from '../../data/constants';

interface Props {
  value: string | null;
  onChange: (color: string | null) => void;
  /** Colour shown in the swatch when no wheel colour is picked. */
  fallback: string;
}

const C = 85, R = 82, r = 36;
const pt = (a: number, rad: number) => `${(C + rad * Math.cos(a)).toFixed(2)} ${(C + rad * Math.sin(a)).toFixed(2)}`;

/** Twelve rainbow segments around a "Default" centre. Arrow keys move around the wheel. */
export function ColorWheel({ value, onChange, fallback }: Props) {
  const svg = useRef<SVGSVGElement>(null);
  const n = RAINBOW.length;
  const name = RAINBOW.find((c) => c.color === value)?.name ?? 'Default for the type';

  const select = (color: string | null, focusName: string) => {
    onChange(color);
    requestAnimationFrame(() => svg.current?.querySelector<SVGElement>(`[data-name="${focusName}"]`)?.focus());
  };

  const onKey = (e: KeyboardEvent, i: number) => {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      if (i < 0) select(null, 'Default');
      else select(RAINBOW[i].color, RAINBOW[i].name);
    }
    if (['ArrowRight', 'ArrowLeft', 'ArrowUp', 'ArrowDown'].includes(e.key)) {
      e.preventDefault();
      const dir = e.key === 'ArrowRight' || e.key === 'ArrowDown' ? 1 : -1;
      const next = RAINBOW[(Math.max(i, 0) + dir + n) % n];
      select(next.color, next.name);
    }
  };

  return (
    <div className="wheel">
      <svg ref={svg} viewBox="0 0 170 170" role="radiogroup" aria-label="Colour">
        {RAINBOW.map((c, i) => {
          const a = -Math.PI / 2 + (i * 2 * Math.PI) / n - Math.PI / n;
          const b = a + (2 * Math.PI) / n;
          return (
            <path
              key={c.name}
              d={`M${pt(a, R)} A${R} ${R} 0 0 1 ${pt(b, R)} L${pt(b, r)} A${r} ${r} 0 0 0 ${pt(a, r)}Z`}
              fill={c.color}
              role="radio"
              tabIndex={0}
              aria-label={c.name}
              aria-checked={value === c.color}
              data-name={c.name}
              onClick={() => select(c.color, c.name)}
              onKeyDown={(e) => onKey(e, i)}
            />
          );
        })}
        <circle
          className="def"
          cx={C}
          cy={C}
          r={r - 6}
          fill="var(--soft)"
          role="radio"
          tabIndex={0}
          aria-label="Default colour for the type"
          aria-checked={!value}
          data-name="Default"
          onClick={() => select(null, 'Default')}
          onKeyDown={(e) => onKey(e, -1)}
        />
        <text x={C} y={C + 4} textAnchor="middle" style={{ font: '600 11px Inter', fill: 'var(--mute)', pointerEvents: 'none' }}>
          Default
        </text>
      </svg>
      <div className="sw">
        <i style={{ background: value || fallback }} />
        {name}
      </div>
    </div>
  );
}
