import { dayKey, TODAY } from '../lib/dates';
import { SAMPLE_MEMBERS as PEOPLE } from './constants';
import { DEFAULT_CATEGORIES, type BudgetPlan, type Budgets, type Category, type Item, type ItemType, type Transaction } from './types';

/** Seeded random numbers so the sample household looks the same on every load. */
function seeded(seed: number) {
  return () => {
    seed |= 0;
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const BILLS: [number, string, Category, number, string][] = [
  [1, 'Rent', 'Housing', 185000, 'Autopay from checking'],
  [8, 'Streaming bundle', 'Fun', 2299, 'Card ending 4417'],
  [12, 'Electric bill', 'Utilities', 14200, 'Pacific Power, pay online'],
  [18, 'Internet', 'Utilities', 7000, 'Autopay'],
  [22, 'Phone plan', 'Utilities', 9500, 'Family plan, 3 lines'],
  [27, 'Car insurance', 'Transport', 13200, 'Policy renews in March'],
];

const ONE_OFFS: [number, ItemType, string, string, string, string, string][] = [
  [4, 'event', 'Dentist checkup', '3:30 PM', 'Ava', 'Bright Smiles Dental, Oak St', 'Bring the insurance card.'],
  [6, 'errand', 'Pick up dry cleaning', '10:00 AM', 'Jordan', 'Main St Cleaners', 'Two suits and the blue dress.'],
  [9, 'task', 'Renew car registration', '', 'Michael', 'Online at the DMV site', 'Due by the end of the month.'],
  [11, 'event', 'Date night', '7:00 PM', 'Michael, Jordan', 'Luca Trattoria', 'Sitter booked from 6:30.'],
  [14, 'task', 'Sign school field-trip form', '', 'Jordan', '', 'Return to Ms. Rivera by Friday.'],
  [16, 'task', 'Schedule furnace service', '', 'Michael', '', 'Call Comfort Air.'],
  [17, 'event', 'Book club', '7:30 PM', 'Jordan', "Maya's house", 'Finish chapters 10 to 14.'],
  [19, 'event', "Holiday party at the Parks'", '6:00 PM', 'Everyone', '14 Maple Ct', 'Bring the dessert tray.'],
  [20, 'errand', 'Return library books', '11:00 AM', 'Ava', 'Central Library', 'Three books, due the 21st.'],
  [21, 'event', 'Piano lesson', '4:00 PM', 'Ava', "Ms. Chen's studio", 'Practise the recital piece.'],
  [23, 'errand', 'Pharmacy pickup', '5:30 PM', 'Jordan', 'Corner Pharmacy', 'Prescription is ready.'],
  [26, 'event', 'Movie afternoon', '2:00 PM', 'Everyone', 'Regal Cinemas', "Tickets are in Michael's email."],
  [28, 'event', 'Parent-teacher conference', '4:15 PM', 'Michael, Jordan', 'Lincoln Elementary, room 12', ''],
];

export const SAMPLE_BUDGETS: Budgets = { Housing: 185000, Groceries: 90000, Dining: 30000, Transport: 32000, Utilities: 35000, Kids: 25000, Fun: 20000 };

/** Builds two months either side of the current one. Transactions exist only up to today. */
export function createSampleData() {
  const rnd = seeded(7);
  const ri = (a: number, b: number) => Math.round(a + rnd() * (b - a));
  const pick = <T,>(xs: T[]) => xs[ri(0, xs.length - 1)];
  const items: Item[] = [];
  const transactions: Transaction[] = [];
  let id = 1;
  const now = new Date();

  for (let offset = -2; offset <= 2; offset++) {
    const first = new Date(now.getFullYear(), now.getMonth() + offset, 1);
    const y = first.getFullYear();
    const m = first.getMonth();
    const days = new Date(y, m + 1, 0).getDate();

    const tx = (d: number, description: string, category: Transaction['category'], amount: number) => {
      const date = dayKey(y, m, d);
      if (date <= TODAY) transactions.push({ id: id++, date, description, category, amount });
    };
    const item = (d: number, type: ItemType, title: string, time: string, who: string, where: string, notes: string, extra: Partial<Item> = {}) => {
      const date = dayKey(y, m, d);
      items.push({ id: id++, date, type, title, time, who, where, notes, color: null, done: date < TODAY && type !== 'event' && rnd() > 0.12, ...extra });
    };

    [1, 15].forEach((d) => tx(d, 'Paycheck · Michael', 'Income', 245000));
    [10, 25].forEach((d) => tx(d, 'Paycheck · Jordan', 'Income', 172000));
    for (const [d, title, category, amount, note] of BILLS) {
      item(d, 'bill', title, '', category, '', note, { amount, category });
      tx(d, title, category, -amount);
    }
    for (const o of ONE_OFFS) item(...o);

    for (let d = 1; d <= days; d++) {
      const w = new Date(y, m, d).getDay();
      const wk = Math.floor((d - 1) / 7);
      if (w === 2) item(d, 'chore', 'Take out trash & recycling', '8:00 PM', PEOPLE[(wk + m) % 3], 'Curb pickup Wednesday morning', 'Recycling goes in the blue bin.');
      if (w === 0) item(d, 'chore', 'Laundry', '10:00 AM', PEOPLE[(wk + m + 1) % 3], '', 'Wash, fold and put away.');
      if (w === 6 && wk % 2 === 0) item(d, 'chore', 'Clean bathrooms', '9:00 AM', PEOPLE[(wk + m + 2) % 3], '', 'Both bathrooms; supplies under the sink.');
      if (w === 4) item(d, 'chore', 'Water plants', '6:00 PM', 'Ava', '', 'Skip the cactus.');
      if (w === 5) item(d, 'chore', 'Vacuum downstairs', '5:00 PM', PEOPLE[(wk + m + 1) % 3], '', 'Living room, hall and kitchen.');
      if (w === 1) item(d, 'chore', 'Load and run dishwasher', '8:30 PM', PEOPLE[(wk + m + 2) % 3], '', 'Empty it in the morning.');
      if (w === 3) item(d, 'event', 'Soccer practice', '5:30 PM', 'Ava', 'Riverside Field 3', 'Cleats and water bottle.');
      if (w === 6 && wk % 2 === 1) item(d, 'errand', 'Costco run', '10:00 AM', 'Michael, Jordan', 'Costco, Hwy 99', 'Paper towels, coffee, snacks.');
      if (w === 6 || w === 2 || (w === 4 && rnd() < 0.5)) tx(d, pick(['Safeway', "Trader Joe's", 'Costco', 'Farmers market']), 'Groceries', -ri(4200, 16800));
      if (rnd() < 0.24) tx(d, pick(['Thai Basil', 'Burrito Barn', 'Coffee House', 'Pizza Night', 'Sushi Go']), 'Dining', -ri(900, 7200));
      if (w === 1 || (w === 5 && rnd() < 0.4)) tx(d, 'Shell gas', 'Transport', -ri(3800, 6200));
      if (rnd() < 0.09) tx(d, pick(['School lunch account', 'Art class', 'Shoes for Ava', 'Field trip']), 'Kids', -ri(1500, 9000));
      if (rnd() < 0.08) tx(d, pick(['Movie tickets', 'Bookstore', 'Mini golf', 'Concert']), 'Fun', -ri(1500, 6500));
    }
  }
  return { items, transactions, budgets: Object.fromEntries(Object.entries(SAMPLE_BUDGETS).map(([c, v]) => [c, { '': v }])) as BudgetPlan, categories: [...DEFAULT_CATEGORIES], members: [...PEOPLE], nextId: id };
}
