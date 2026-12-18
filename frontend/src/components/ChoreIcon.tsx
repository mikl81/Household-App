import type { ChorePicture, Item } from '../data/types';

/**
 * A picture for each kind of chore, so a child who can't read yet can find the job.
 * Same 24px grid and stroke as TypeIcon.
 */
export const CHORE_PICTURES: Record<ChorePicture, { name: string; guess: RegExp | null; paths: string[] }> = {
  trash: { name: 'Trash', guess: /trash|garbage|recycl|\bbins?\b/i, paths: ['M4 6.5h16', 'M9 6.5V4h6v2.5', 'M6 6.5 7 20h10l1-13.5', 'M10 10.5v5.5', 'M14 10.5v5.5'] },
  laundry: { name: 'Laundry', guess: /laundry|clothes|fold|washing/i, paths: ['M5 3h14v18H5z', 'M12 9.5a4 4 0 1 1 0 8 4 4 0 0 1 0-8z', 'M8 6h.1', 'M12 6h4'] },
  dishes: { name: 'Dishes', guess: /dish/i, paths: ['M15 6a6 6 0 1 1 0 12 6 6 0 0 1 0-12z', 'M15 9.5a2.5 2.5 0 1 1 0 5 2.5 2.5 0 0 1 0-5z', 'M2.5 4v4a2 2 0 0 0 4 0V4', 'M4.5 10v10'] },
  plants: { name: 'Plants', guess: /plant|garden|flower/i, paths: ['M7 15h10l-1.2 6H8.2z', 'M12 15V9.5', 'M12 10c0-3.5-2.3-5.5-6-5.5C6 8 8.3 10 12 10z', 'M12 12c0-3 2-5 5.5-5 0 3.3-2 5-5.5 5z'] },
  vacuum: { name: 'Vacuum', guess: /vacuum|hoover/i, paths: ['M19.5 3.5H16L12.5 15', 'M4 20h13v-2a3 3 0 0 0-3-3H9a5 5 0 0 0-5 5z', 'M8.5 18h.1'] },
  bathroom: { name: 'Bathroom', guess: /bath|toilet|shower/i, paths: ['M3 12h18', 'M5 12v3a4 4 0 0 0 4 4h6a4 4 0 0 0 4-4v-3', 'M7.5 19 7 21', 'M16.5 19l.5 2', 'M6 12V5.5a2.5 2.5 0 0 1 5 0'] },
  pet: { name: 'Pet', guess: /\b(cats?|dogs?|pets?|fish|hamster|rabbit|litter)\b/i, paths: ['M12 12c-2.6 0-5 2.6-5 5.2 0 1.7 1.2 2.6 2.6 2.6 1 0 1.5-.5 2.4-.5s1.4.5 2.4.5c1.4 0 2.6-.9 2.6-2.6 0-2.6-2.4-5.2-5-5.2z', 'M4.8 10.5v1', 'M9 5.5v1.5', 'M15 5.5v1.5', 'M19.2 10.5v1'] },
  bed: { name: 'Bed', guess: /\bbeds?\b|sheets/i, paths: ['M3 5v15', 'M3 17h18v3', 'M21 17v-3a4 4 0 0 0-4-4h-6v7', 'M7 10.5a1.8 1.8 0 1 1 0 3.6 1.8 1.8 0 0 1 0-3.6z'] },
  cooking: { name: 'Cooking', guess: /cook|dinner|lunch|breakfast|set the table/i, paths: ['M5 10h14v7a3 3 0 0 1-3 3H8a3 3 0 0 1-3-3z', 'M2.5 12.5H5', 'M19 12.5h2.5', 'M4 7h16', 'M12 7V4.5'] },
  clean: { name: 'Cleaning', guess: null, paths: ['M17.5 3 13 11.5', 'M7.5 11.5h9.5l1.5 9H6z', 'M10 15.5v5', 'M13.5 15.5v5'] },
};

export const guessPicture = (title: string): ChorePicture =>
  (Object.keys(CHORE_PICTURES) as ChorePicture[]).find((p) => CHORE_PICTURES[p].guess?.test(title)) ?? 'clean';
export const pictureOf = (i: Pick<Item, 'title' | 'picture'>) => i.picture ?? guessPicture(i.title);

export function ChoreIcon({ picture, size = 28 }: { picture: ChorePicture; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {CHORE_PICTURES[picture].paths.map((d) => (
        <path key={d} d={d} />
      ))}
    </svg>
  );
}
