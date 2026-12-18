# Notes for coding agents

Product context is in `PRODUCT.md`. The React app is in `frontend/`; check changes with `npm run build` there.

## Keep the Home Screen icons in step with the primary colours

The app's primary colours are the tokens at the top of `frontend/src/styles.css`: `--field` (mint, the brand colour, and its dark value) and the palette `--c1` to `--c8`. Settings > Home Screen icon offers one icon per colour.

Whenever you add, remove, rename or change one of those primary colours, also update the icon choices in the same change:

1. Edit `frontend/src/data/appIcons.json` so its `options` match the new colours (use the light value of each token; `default` is the brand colour).
2. Run `npm run icons` in `frontend/` to rebuild `frontend/public/icons/<id>/` and the default icons in `frontend/public/icons/`.
3. Delete the `public/icons/<id>/` folder of any colour you removed, and commit the regenerated icons.
4. If the brand colour changed, also update `theme_color` in `frontend/public/manifest.webmanifest` and the light `theme-color` meta in `frontend/index.html`.
