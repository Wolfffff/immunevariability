# immunevariability.org (TypeScript site)

The site is plain TypeScript and plotly.js. No Python runs in the browser.

Python runs only at build time, from `static_app/`:

- `build/capture_ui.py` renders the Shiny app's page markup and copies its CSS/JS libraries, so the site looks exactly like the Shiny app. Edits to `static_app/site.toml` or the UI code flow through on the next build.
- `build/export_data.py` exports every constant of `static_app/modules` (`src/generated/constants.json`) and the data the pages read (`public/data/`).

Per-gene per-sample data is read from the same parquet files on `https://data.immunevariability.org`. You can point it elsewhere with `VITE_DATA_BASE`.

Each page lives in `src/pages/`, and is a port of `app.py` and the matching `plot_*.py`.

## Build and run

```
cd ..  # repo root, with .venv holding shiny==1.6.0, pandas, pyarrow, numpy, scipy and plotly
.venv/bin/python web/build/capture_ui.py && .venv/bin/python web/build/export_data.py
cd web && npm ci && npm run dev      # or: npm run build && npm run preview
```

## Golden tests

`build/golden/<page>.py` builds figures with the original Python code for many input settings and writes them to `golden/<page>/`. `test/<page>.test.ts` checks that the TS builders produce the same figure specs, captions and HTML. These tests need `../site_data/persample/` locally.

```
for f in build/golden/[a-z]*.py; do (cd .. && .venv/bin/python web/$f); done
npx vitest run
```
