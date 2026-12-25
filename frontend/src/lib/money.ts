/** All money is integer cents, as in the backend design. */
export const money = (c: number) => (c < 0 ? '−' : '') + '$' + Math.abs(c / 100).toLocaleString('en-US', { maximumFractionDigits: 0 });
export const money2 = (c: number) =>
  (c < 0 ? '−' : '') + '$' + Math.abs(c / 100).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

/** A bill's or paycheck's amount, or what to do when an imported one has none yet. */
export const billMoney = (c: number | undefined, format = money2) => (c == null ? 'Amount needed' : format(c));

/** Fits a small calendar cell: "$179", "$1.9k". */
export const moneyShort = (c: number) => (Math.abs(c) < 100000 ? money(c) : `${c < 0 ? '−' : ''}$${Math.abs(c / 100000).toLocaleString('en-US', { maximumFractionDigits: 1 })}k`);

/** Parses user input like "$1,234.50" into cents, or null. */
export function parseCents(s: string): number | null {
  const v = parseFloat(s.replace(/[^0-9.\-]/g, ''));
  return Number.isNaN(v) ? null : Math.round(v * 100);
}
