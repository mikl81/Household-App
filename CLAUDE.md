# Notes for coding agents

Product context is in `PRODUCT.md`. The React app is in `frontend/`; check changes with `npm run build` there. The FastAPI backend is in `backend/` (see `backend/README.md`); check changes with `pytest` there, and add an Alembic migration for any table change.

## Keep the Home Screen icons in step with the colour palettes

The app's colour palettes are the `ACCENTS` list in `frontend/src/lib/theme.ts`, shown in Settings > Colour palette. Each palette has a primary colour (`color`: the header and the icon background), a secondary (`sec`: page panels) and an accent (`acc`: buttons, today, links, and the small square on the icon). Meadow is the default and brand palette, and its primary is repeated as `--accent` at the top of `frontend/src/styles.css`. Settings > Home Screen icon offers one icon per palette.

Whenever you add, remove, rename or recolour a palette's primary or accent, also update the icon choices in the same change:

1. Edit `frontend/src/data/appIcons.json` so its `options` match `ACCENTS`: same ids, names (`label`) and order, with `bg` set to the palette's `color` and `accent` to its `acc`. `default` is the brand palette.
2. Run `npm run icons` in `frontend/` to rebuild `frontend/public/icons/<id>/` and the default icons in `frontend/public/icons/`.
3. Delete the `public/icons/<id>/` folder of any palette you removed, and commit the regenerated icons. If you remove or rename an id, map the old id to a current one in `OLD_ACCENTS` in `theme.ts`, so saved choices still work.
4. If the brand palette's primary changed, also update `--accent` in `frontend/src/styles.css`, `theme_color` in `frontend/public/manifest.webmanifest` and the light `theme-color` meta in `frontend/index.html`.

Changing only a palette's `sec`, `bad` or `warn` doesn't change the icons.
