# Notes for coding agents

Product context is in `PRODUCT.md`. The React app is in `frontend/`; check changes with `npm run build` there.

## Keep the Home Screen icons in step with the primary colours

The app's primary colours are the `ACCENTS` list in `frontend/src/lib/theme.ts`, shown in Settings > Primary colour. Mint is the default and brand colour, and is repeated as `--accent` at the top of `frontend/src/styles.css`. Settings > Home Screen icon offers one icon per primary colour.

Whenever you add, remove, rename or change one of those primary colours, also update the icon choices in the same change:

1. Edit `frontend/src/data/appIcons.json` so its `options` match `ACCENTS` (same ids, names and colours, in the same order; `default` is the brand colour).
2. Run `npm run icons` in `frontend/` to rebuild `frontend/public/icons/<id>/` and the default icons in `frontend/public/icons/`.
3. Delete the `public/icons/<id>/` folder of any colour you removed, and commit the regenerated icons.
4. If the brand colour changed, also update `--accent` in `frontend/src/styles.css`, `theme_color` in `frontend/public/manifest.webmanifest` and the light `theme-color` meta in `frontend/index.html`.
