# Shiny App — Build Status

## What's done

### Data layer
- `preprocess.py` — builds `v_summary.parquet` and `v_persample.parquet` from
  `data/v_estimates.parquet`. Disease label remapping and `condition_group` derivation
  are complete and match `07_stress_changes.py`. Both output files have been generated
  and committed to `shiny_app/data/`.
- `modules/data.py` — loads both parquets and palette at startup; exposes
  `v_summary`, `v_persample`, `all_genes`, `all_cell_types`, `ct_colors`,
  `all_condition_groups` as module-level globals.

### UI / sidebar
- `modules/ui_helpers.py` — full sidebar implementations for both tabs:
  - Gene search (selectize, multi-select for Tab 1, single for Tab 2)
  - Cell type checkboxes with colored swatches (project palette) + All/None toggle
  - Dataset checkboxes grouped by condition category + per-group and global All/None toggles
  - Condition group checkboxes (Tab 1 only)
  - Color by, Aggregate by, Display options accordion (Tab 1)
  - Y metric, X variable type (Categorical/Gene), X categorical select, Gene X +
    X metric (Tab 2), Color by (Tab 2)
- `www/style.css` — custom styles for toggle rows, dataset groups, cell type swatches,
  sidebar spacing.

### App scaffold (`app.py`)
- Two-tab `page_navbar` layout with sidebars wired up.
- All All/None reactive observers for cell types, conditions, and per-group/global
  dataset toggles (including correct closure capture via `_make_group_observers`).
- `tab1_selected_datasets()` and `tab2_selected_datasets()` reactive calcs that
  flatten the per-group checkbox inputs.
- `tab1_data()` — filters `v_summary` by cell type, dataset, and condition group.
- `tab2_data()` — filters `v_persample` by dataset and cell type (with cell-type
  passthrough when x-axis is Cell type); derives `v` and `log_mu` on the fly.

### `modules/plot_tab1.py` ✓ (2026-04-02)
- `aggregate_summary(df, aggregate_by)`: collapses filtered v_summary to one point
  per (gene × cell_type) or per gene; renames `median_*` columns to plain names.
- `build_tab1_scatter(df, color_by, aggregate_by, axis_space, genes, point_size,
  point_alpha, show_density)`: full scatter implementation.
  - Axis space toggle: `log_b`/`log_k` or `log_mu`/`v`.
  - Categorical coloring: one trace per category in palette order (cell type uses
    project palette; Dataset/condition_group use a qualitative fallback).
  - Continuous coloring: single trace with Viridis colorscale + colorbar.
  - Graceful fallback to grey if `color_by` column was dropped by aggregation
    (e.g. Dataset after gene_ct aggregation).
  - Gene highlight: background dimmed to 20% alpha; selected genes drawn on top
    at 1.8× size with black stroke.
  - Density contours via `go.Histogram2dContour` (optional).
  - `uirevision='tab1'` preserves zoom/pan across reactive updates.

### 3-tab refactor ✓ (2026-04-02)
- Tab 1 ("Parameter Space"): aggregated view only (`gene_ct` / `gene`); no sample mode.
- Tab 2 ("Per-Sample View"): new tab; gene selector required (1-5 genes); data loaded
  on demand via `load_persample()`; colors by gene, cell type, dataset, condition, sex.
- Tab 3 ("Gene Explorer"): renamed from old Tab 2; data also loaded on demand.
- `v_persample` is no longer loaded at startup. `load_persample(genes)` in `data.py`
  uses parquet predicate pushdown for efficient per-gene reads.
- `preprocess.py` updated: `v_persample` now sorted by gene + written with 50K row
  groups for efficient filtering. **Needs to be re-run to take effect.**
- `ui_helpers.py` refactored: shared `_ct_filter_ui`, `_condition_filter_ui`,
  `_display_options_ui` helpers used by all three tab sidebars.
- All cell-type / condition / dataset All/None observers now generated with closures
  for all three prefixes.

## What's still stubs

### `app.py`
- `tab1_table_ui` / `tab1_table` — brush-selection table wired as `None` / empty.
  Plotly brush → Shiny reactive is non-trivial; revisit after Tab 3 works.
- `tab3_plot` — returns an empty `go.Scatter`. Needs the real implementation.

### Missing modules
- `modules/plot_tab3.py` — **not yet created**. Should contain `build_tab3_plot(...)`
  that dispatches to boxplot or gene-vs-gene scatter based on `x_type`.

## Next steps (in order)

1. **Re-run `preprocess.py`** (project owner) — regenerates `v_persample.parquet`
   with gene-sorted rows and 50K row groups so `load_persample()` is fast.

2. **Implement `modules/plot_tab3.py`**
   - Categorical x → `px.box` (or manual `go.Box`) with jittered points.
   - Gene x → `go.Scatter` (one point per SampleID × cell_type), filtered to rows
     where both Gene Y and Gene X are present.
   - Both modes: color by `color_by`; hover: SampleID, cell_type, x val, y val,
     Dataset.
   - Wire `tab2_plot` in `app.py`.

3. **Per-sample mode guard (Tab 1)**
   - Add a reactive that disables the `sample` option in `tab1_aggregate_by` when
     more than 5 genes are selected (as per DESIGN.md).

4. **Brush-selection table (Tab 1)**
   - Use `shinywidgets` plotly event relay (`reactive.Value` updated by a JS
     callback or `plotly_selected` event) to capture brush selection.
   - Render a `render.DataTable` of selected (gene, cell_type, median_v,
     median_log_b, median_log_k, n_samples), sortable and downloadable.

5. **Deployment prep**
   - Verify parquet file sizes are within shinyapps.io bundle limit (~1 GB, but
     aim for <200 MB total). `v_persample.parquet` is estimated at 50–100 MB.
   - Add `requirements.txt` (shiny, shinywidgets, pandas, pyarrow, plotly).
   - Smoke-test locally with `shiny run shiny_app/app.py`.
