import type { Category, Item, ItemType } from './types';

export const TYPES: Record<ItemType, { name: string; color: string }> = {
  event: { name: 'Event', color: 'var(--c1)' },
  task: { name: 'Task', color: 'var(--c7)' },
  errand: { name: 'Errand', color: 'var(--c2)' },
  chore: { name: 'Chore', color: 'var(--c3)' },
  bill: { name: 'Bill due', color: 'var(--c8)' },
  income: { name: 'Income', color: 'var(--c6)' },
};
export const TYPE_ORDER = Object.keys(TYPES) as ItemType[];
export const CHECKABLE: ItemType[] = ['task', 'errand', 'chore'];
export const isCheckable = (i: Item) => CHECKABLE.includes(i.type);
/** The word for a ticked item: done, or what a tick means for money. */
export const doneWord = (t: ItemType) => (t === 'bill' ? 'paid' : t === 'income' ? 'received' : 'done');
export const itemColor = (i: Item) => i.color || TYPES[i.type].color;

export const RAINBOW = (
  [['Red', 0], ['Orange', 25], ['Amber', 40], ['Yellow', 52], ['Lime', 85], ['Green', 135], ['Teal', 170], ['Sky', 195], ['Blue', 220], ['Indigo', 245], ['Violet', 275], ['Pink', 320]] as const
).map(([name, h]) => ({ name, color: `hsl(${h} 82% ${h >= 40 && h <= 90 ? 46 : 54}%)` }));

const CAT_COLORS = ['var(--c1)', 'var(--c2)', 'var(--c3)', 'var(--c4)', 'var(--c5)', 'var(--c6)', 'var(--c7)', 'var(--c8)'];
/** A category keeps the colour of its place in the household's list; past eight the colours repeat. */
export const categoryColor = (c: Category, categories: Category[]) => {
  const n = categories.indexOf(c);
  return n < 0 ? 'var(--mute)' : CAT_COLORS[n % CAT_COLORS.length];
};


/** Sequential blue ramp for spending heat maps. More spending always stands out more: darker on light, brighter on dark. */
export const HEAT_RAMP = [
  ['#cce3fd', '#14304f'], ['#9dc8f7', '#1b4474'], ['#6aabf1', '#22599b'], ['#338ced', '#2a6cba'], ['#2370cd', '#5599ec'], ['#1757ac', '#8cbcf6'], ['#0e3d7e', '#cbe2fd'],
].map(([light, dark]) => `light-dark(${light}, ${dark})`);
/** Text that stays readable on each step of HEAT_RAMP. */
export const heatInk = (step: number) => (step <= 3 ? 'light-dark(#0b0b0b, #fff)' : 'light-dark(#fff, #0b0b0b)');
/** -1 means no spending; 0..6 indexes HEAT_RAMP. */
export const heatStep = (v: number, max: number) => (v <= 0 ? -1 : Math.min(6, Math.floor(Math.sqrt(v / max) * 7)));
