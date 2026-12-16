/** All money is integer cents, as in the backend design. */
export const money = (c: number) => (c < 0 ? '−' : '') + '$' + Math.abs(c / 100).toLocaleString('en-US', { maximumFractionDigits: 0 });
export const money2 = (c: number) =>
  (c < 0 ? '−' : '') + '$' + Math.abs(c / 100).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

/** Parses user input like "$1,234.50" into cents, or null. */
export function parseCents(s: string): number | null {
  const v = parseFloat(s.replace(/[^0-9.\-]/g, ''));
  return Number.isNaN(v) ? null : Math.round(v * 100);
}
