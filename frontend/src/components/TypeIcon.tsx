import type { ItemType } from '../data/types';

/**
 * One glyph per item type, so type never depends on colour alone (early readers, colour-blind
 * viewers, and items given a custom colour). Same 24px grid and stroke as the app's other icons.
 */
const PATHS: Record<ItemType, string[]> = {
  event: ['M4 6.5h16v13.5H4z', 'M4 10.5h16', 'M8.5 3.5v4', 'M15.5 3.5v4'],
  task: ['M12 3.5a8.5 8.5 0 1 1 0 17 8.5 8.5 0 0 1 0-17z', 'm8.3 12.2 2.6 2.6 4.9-5.4'],
  errand: ['M5.5 8.5h13l-1 12h-11z', 'M9 8.5V7a3 3 0 0 1 6 0v1.5'],
  chore: ['M17.5 3 13 11.5', 'M7.5 11.5h9.5l1.5 9H6z', 'M10 15.5v5', 'M13.5 15.5v5'],
  bill: ['M6 3.5h12v17l-3-2-3 2-3-2-3 2z', 'M14.3 8.6c-.4-.8-1.2-1.2-2.3-1.2-1.3 0-2.3.6-2.3 1.6 0 2.2 4.6 1.1 4.6 3.4 0 1-1 1.7-2.3 1.7-1.1 0-2-.5-2.4-1.3', 'M12 6v1.4', 'M12 14.1v1.4'],
  income: ['M3.5 6.5h17v11h-17z', 'M12 9.4a2.6 2.6 0 1 1 0 5.2 2.6 2.6 0 0 1 0-5.2z', 'M6.7 12h.01', 'M17.3 12h.01'],
};

export function TypeIcon({ type, size = 16, className }: { type: ItemType; size?: number; className?: string }) {
  return (
    <svg className={className} width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {PATHS[type].map((d) => (
        <path key={d} d={d} />
      ))}
    </svg>
  );
}
