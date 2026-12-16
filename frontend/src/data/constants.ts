import type { Category, EditableType, Item, ItemType } from './types';
import { CATEGORIES } from './types';

export const TYPES: Record<ItemType, { name: string; color: string }> = {
  event: { name: 'Event', color: 'var(--c1)' },
  task: { name: 'Task', color: 'var(--c7)' },
  errand: { name: 'Errand', color: 'var(--c2)' },
  chore: { name: 'Chore', color: 'var(--c3)' },
  bill: { name: 'Bill due', color: 'var(--c8)' },
};
export const TYPE_ORDER = Object.keys(TYPES) as ItemType[];
export const EDITABLE_TYPES: EditableType[] = ['event', 'task', 'errand', 'chore'];
export const CHECKABLE: ItemType[] = ['task', 'errand', 'chore'];
export const isCheckable = (i: Item) => CHECKABLE.includes(i.type);
export const itemColor = (i: Item) => i.color || TYPES[i.type].color;

export const RAINBOW = (
  [['Red', 0], ['Orange', 25], ['Amber', 40], ['Yellow', 52], ['Lime', 85], ['Green', 135], ['Teal', 170], ['Sky', 195], ['Blue', 220], ['Indigo', 245], ['Violet', 275], ['Pink', 320]] as const
).map(([name, h]) => ({ name, color: `hsl(${h} 82% ${h >= 40 && h <= 90 ? 46 : 54}%)` }));

const CAT_COLORS = ['var(--c1)', 'var(--c2)', 'var(--c3)', 'var(--c4)', 'var(--c5)', 'var(--c6)', 'var(--c7)'];
export const categoryColor = (c: string) => CAT_COLORS[CATEGORIES.indexOf(c as Category)] ?? 'var(--mute)';

export const PEOPLE = ['Michael', 'Jordan', 'Ava'];

/** Sequential blue ramp for spending heat maps, light to dark. */
export const HEAT_RAMP = ['#cce3fd', '#9dc8f7', '#6aabf1', '#338ced', '#2370cd', '#1757ac', '#0e3d7e'];
/** -1 means no spending; 0..6 indexes HEAT_RAMP. */
export const heatStep = (v: number, max: number) => (v <= 0 ? -1 : Math.min(6, Math.floor(Math.sqrt(v / max) * 7)));
