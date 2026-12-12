# Shiny App Design: Atlas of Human Intra-Individual Variability

## Overview

An interactive companion to the manuscript. The app lets readers explore
the transcriptional variability landscape — defined by burst size (`log_b`)
and burst frequency (`log_k`) — across genes, cell types, datasets, and
disease conditions.

**Primary interaction model**: the user filters the population shown in the
central scatter plot via sidebar controls. Selecting a gene highlights it.

---

## Layout

The app opens on a **landing page**, followed by seven pages. Each page has a
URL of its own (`#/gene`, `#/analysis`, `#/compare`, `#/kinetics-sample`,
`#/kinetics-gene`, `#/datasets`, `#/method`; the landing page is `#/`), so a page can be linked and
bookmarked, and the browser's back and forward buttons move between pages.
The pages are still panels of one `page_navbar` in one Shiny session:
`www/pages.js` keeps the URL and the shown panel in step. One session is what
lets a click on a point in Browse an analysis open that gene in Look up a
gene. Separate Shiny apps per page would lose that. The slugs, the order and
what a reader can do on each page are in `PAGES` (`modules/landing.py`). The
tool pages have no heading of their own: the navbar names the page.

The landing page is, in order: the app's heading and a short paragraph; a
ruled list with one link per page (the page's name and one sentence on what a
reader can do there); and a flow of the paper's findings (`modules/findings.py`): what
shapes variability (regulatory sequence, transcription regulators, age),
which genes vary, and how disease changes it (autoimmune disease, COVID-19).
The heading and the page links are aligned left; the findings are one
centered column. A redrawn Figure 1a ("What variability is") sat between
them until December 2026 and was removed. A field of points (`modules/landing_field.py`, `www/field.js`) fills
the space right of the heading and page links, down to just above the first
findings boxes; the rest of the page has none. Every setting of the field
(which results it shows, where the regions sit, the gap, fade, density and
look of the points) is in `field.toml`, editable without code: `[points]`
is read by `landing_field.py` at start, `[display]` is passed to `field.js`
in the page. A missing setting stops the app or the field, naming it.

The field is 1,458 real results, 162 per cell type: each point is one (gene,
cell type, condition) from `v_summary`, with its median burst size b and
burst frequency k, in the cell type's color, in a soft region per cell type
on a 3 × 3 grid (a quarter of the points stray wider; the regions' places
carry no meaning). On a wide screen the field's space runs from 8 px right
of the text (`gap_px`) to the window's edge, and from the top of the page
down to 28 px above the first row of findings boxes (`boxes_gap_px`), past
the block it sits in; `field.js` sets the field's height, and the points' x
places are fractions of that space, not of the window. Points past the left
or right edge are reflected back, so the field stays dense up to both;
points may sit on the right edge, half cut off. The field is densest at
the top right and thins out at full opacity over its whole area, down and to
the left: fewer points (each has a fixed golden-ratio rank and shows while it
is below the local density) and smaller ones (down to `min_scale` of their
size). The density falls linearly from 1 at the top to 0 at
the bottom, times a linear fall from 1 at the right edge to `left_density`
(0.5) at the left edge. The block has no
bottom border, so the field does not end at a hard line. The landing page
hides its scrollbar and drops Bootstrap's `.container-fluid` side padding,
so the field reaches the window's right edge. Each point twinkles as one cell would
under the model with its own b and k: bursts arrive at rate k per mRNA
lifetime, a lifetime is 4 s on screen, and a point's area is its mRNA count
(each mRNA adds the same area, with no cap), so a burst of 20 mRNA swells a
point by twice the area of a burst of 10. A frequent, small burster stays
steady and a rare, large one swells and shrinks back. Its halo and opacity
follow the mRNA count too, and the halo ends at the point's edge. A burst's
mRNA is made over about a second, so a point brightens smoothly; the model's
bursts are instant, and this on-period is for the eye only. The points are
chosen to be worth watching: named genes with k ≥ 0.1 and a mean between
e^0.3 and e^2.8 (low to moderate expression), without each cell type's most
variable fifth, split evenly between low, middle and high v in the rest.
Hovering a point names its gene, cell type and condition in one quiet line,
with the transcripts it holds now (the mRNA count, rounded; it changes as
the point bursts and decays).
On a wide screen the points fade in over the field's first 160 px
(`fade_px`), next to the text. Hover listens on the whole page, since below
the block the findings column lies over the field. With less than 160 px right of the
text, every point shows at a quarter of its opacity, behind the text, and
none is named. It has no lens and no
distribution: the twinkling is the picture.
The findings' rows are joined by drawn connectors in the text color: three
curves, one from each box of what shapes variability, join in one arrow
into the core box ("shape"), and one stem from it splits in two arrows to
the disease boxes ("changes in"), each verb on its stem. When the boxes
stack on a narrow screen, each connector is one straight arrow.
Each finding restates a Results sentence of `main.tex`. The disease arrow
reads "changes in", not "affects": the paper measures association, not
cause. Its navbar entry is hidden; the brand links to it.

The **How v is estimated** page (`modules/method_page.py`) runs the paper's
estimator live. Sliders set burst size and frequency (log b, log k), the
captured fraction n/N and the number of cells; the page draws cells from the
model (NegBin, then binomial thinning), and estimates v as `02a` does (mean
fixed from the sample, Gaussian prior, coarse then fine grid, 3rd/50th/97th
percentiles; the constants are copied from `02a`). Three plots, in reading
order: one cell's burst trace across the top, then side by side the
snapshot (the mRNA captured per sampled cell, as bars, against the actual
mRNA in each cell, the model's NegBin(k, 1/(1+b)), as a line, with a legend)
and the posterior of v against the true v. A fourth plot, the true and
estimated points on the burst plane, was removed in December 2026. One
simplification: every cell has the same n/N. Cells are redrawn only by "Draw
new cells", so a slider changes the model, not the draw. The page fills the
window and only its main column scrolls, so the sliders stay in view.

The **Datasets** page (`modules/datasets_page.py`) is one table, grouped by
cohort: each dataset's paper (DOI link), where its data are, and its counts
from Table S1: individuals, healthy individuals, individuals per other
condition, the share of women, and age. Like the paper's Table 1, it counts
only the samples the analyses used: a variability estimate in at least one
cell type, and not a COVID_SC4 sample from outside the blood. COVID_SC4 is
counted by patient. `preprocess_results.py` and
`manuscript/scripts/build_datasets_table.py` apply the same rule, so the
page's individuals and healthy counts equal Table 1's. The papers and data links are copied from `references.bib` and the
data availability paragraph of `main.tex`.

The app's words are in `site.toml`, so they can be changed without touching
code: the heading, subtitle, landing paragraph and paper link; each page's
name and its sentence on the landing page; the Figure 1a caption; the
findings; the method page's steps, plot headings and summary line; the
Datasets page's introduction; the gene lookup's facts; and the captions and
messages around the plots. `modules/site.py` reads it at startup, and each
module reads its entries when it is imported, so a missing entry stops the
app at start, naming the entry. Numbers and names are filled into `{name}`
placeholders, formatted by the code. Words inside plots (axis titles,
legends, hover text), the sidebars' control labels and the datasets' papers
and links stay in the code, beside the data they name. The page names are
also the navbar values, so the CSS finds the two scrolling panes by their
content (`.landing-page`, `.datasets-page`), not by name.

The five pages, in this order: Look up a gene, Browse an analysis,
Compare groups, Burst kinetics (per sample) and Burst kinetics (per gene). The
first two show the paper's published results; the last three plot the
per-sample estimates. Each tab has its own sidebar; controls do not persist
across tabs. The names live in `TAB_NAMES` (`modules/ui_helpers.py`), keyed by
the code's ids: `gs` Look up a gene, `res` Browse an analysis, `tab3` Compare
groups, `tab2` Burst kinetics (per sample), `tab1` Burst kinetics (per gene). The
section headings below keep those ids, which do not follow the tab order.

Each tab name says what a reader does there. Until December 2026 the tabs were
called Gene Explorer, Results, Gene Summary, Per-Sample View and Parameter
Space, and the user rejected a second set (Results by gene, Results by
analysis, Group comparison, Bursting per sample, Median bursting): names that
describe the data rather than the task did not tell a reader which tab to
open.

```
┌─────────────────────────────────────────────────────────────────────────────┐
│  [ Look up a gene ] [ Browse an analysis ] [ Compare groups ] [ ... ]  │
├──────────────────────────────┬──────────────────────────────────────────────┤
│  Sidebar (~280px)            │  Main panel                                  │
│                              │                                               │
│  Tab 1:                      │  Tab 1: log_b vs log_k scatter               │
│    [Gene search]             │         (aggregated view; v_summary)         │
│    [Split by cell type]      │                                               │
│    [Split by dataset]        │  Tab 2: log_b vs log_k scatter               │
│    [Cell type checkboxes]    │         (per-sample; v_persample on demand)  │
│    [Condition checkboxes]    │                                               │
│    [Dataset checkboxes]      │  Tab 3: boxplot or scatter                   │
│    [Color by]                │         (stub — not yet implemented)         │
│    [Display options]         │                                               │
│                              │                                               │
│  Tab 2:                      │                                               │
│    [Gene selector (1–5)]     │                                               │
│    [Cell type checkboxes]    │                                               │
│    [Dataset checkboxes]      │                                               │
│    [Condition checkboxes]    │                                               │
│    [Color by]                │                                               │
│    [Display options]         │                                               │
│                              │                                               │
│  Tab 3:                      │                                               │
│    [Gene (Y)]                │                                               │
│    [Y metric]                │                                               │
│    [X variable type]         │                                               │
│    [X variable controls]     │                                               │
│    [Cell type checkboxes]    │                                               │
│    [Dataset checkboxes]      │                                               │
│    [Color by]                │                                               │
└──────────────────────────────┴──────────────────────────────────────────────┘
```

---

## Tab 1: Burst kinetics (per gene)

Uses `v_summary` (aggregated medians per gene × cell_type × Dataset × disease,
loaded at startup). No per-sample data is accessed from this tab.

### Central Scatter Plot

**Axes:** `log_b` (x) vs `log_k` (y) in burst space, or `log_mu` (x) vs `v`
(y) in mean–variability space (axis toggle in Display Options).

**What each point represents** (determined by the two split checkboxes):
- *Both off* — one point per (gene × disease × condition_group), collapsed
  across all cell types and datasets. **Default view.**
- *Split by cell type only* — one point per (gene × cell_type × disease ×
  condition_group), collapsed across datasets.
- *Split by dataset only* — one point per (gene × Dataset × disease ×
  condition_group), collapsed across cell types.
- *Both on* — one point per (gene × cell_type × Dataset × disease); no
  aggregation performed.

**Axis space** (Display Options toggle):
- *Burst parameter space* — `b` (x) vs `k` (y) on log-scaled axes.
  Tick labels show the exponentiated values (0.1, 1, 10, …) so the
  v = 0 diagonal (b = k) is always at 45°. **Default.**
- *Mean–variability space* — `log_mu` (x) vs `v` (y).

No guide lines are drawn in either space.

**Equal axes:** both axes have the same scale, and the plot area is square.
Both axes span the same length, which is the longer of the two data spans.
Each axis is centred on its own data, so no axis shows a large empty band.
The legend (or the colorbar) stays next to the right edge of the square,
also when the panel is much wider than the plot (`plotly_output.py`).
Point colors go to the browser as integer codes on a stepped colorscale, not
as one color string per point, which made each render about 3 s slower.

**Color** (Color by control):
- Cell type (project palette — default)
- Variability `v` (continuous Viridis colormap)
- Dataset
- Condition group
- Mean expression `log_mu`

When `color_by` refers to a column that was dropped by aggregation (e.g.
`Dataset` when split by dataset is off), points fall back to uniform grey.

**Gene highlight layer:** When a gene is typed into the search box, those
points are drawn on top at 1.8× size with a black stroke. All other points
are dimmed to 20% of normal alpha.

**Interactivity:**
- Hover tooltip: gene name, cell type (if split by CT), Dataset (if split by
  DS), v, log_mu, n samples contributing
- Brush selection → gene table *(stub — not yet implemented)*

---

### Sidebar Controls

#### Gene Search
- `selectize` input, autocompletes from the ~2000-gene list (ribosomal genes
  excluded — see Data Strategy below)
- Multiple genes supported
- Selected genes are highlighted; all others dimmed

#### Split by cell type / Split by dataset
- Two checkboxes, both **unchecked by default**
- "Split by cell type" reveals the Cell Type filter panel below it

#### Cell Type *(visible only when Split by cell type is checked)*
- Checkbox group, all selected by default
- Uses project palette colors as labels (colored squares)
- "All / None" toggle

#### Condition
- Checkbox group for the 10 condition groups (Healthy + 9 paper conditions),
  all selected by default
- "All / None" toggle

#### Dataset
- Checkboxes for the datasets to include, grouped by cohort type
  (`DATASET_GROUPS` in `ui_helpers.py`): **Healthy** (1K1K, AIDA, CIMA,
  ImmOfAging, HIHA), **Autoimmune** (SLE_CLUES, SLE_Pediatric,
  InflammationAtlas, RA_ALTRA) and **COVID-19** (COVID_SC4, COVID_Cambridge,
  COVID_COMBAT, COVID_ZSFG, COVID_Pediatric). Each group is its own checkbox
  input (`<tab>_ds_<group>`), and `app.py` joins them.
- "All / None" for every dataset, and "all / none" per group
- The default is the tab's `TAB_DEFAULTS['datasets']`: the cohorts with both
  the default condition's patients and their own controls. The same three
  tabs (both burst kinetics pages and Compare groups) use this control.
  Until December 2026 it was an "Exclude datasets" selectize.
- The dataset selection controls which datasets are included before any
  collapsing, regardless of whether "Split by dataset" is checked

#### Color By
- Select: Cell type | Variability (v) | Dataset | Condition | Mean expression

#### Display Options *(collapsible accordion)*
- **Axis space**: radio — "Burst parameters (b / k)" vs "Mean–variability
  (log_mu / v)"
- Point size and opacity follow the number of points drawn (`point_size_for`,
  `point_opacity` in `plot_tab1.py`); there are no sliders for them. After
  a zoom or pan, `www/auto_markers.js` applies the same rule to the points
  inside the view, so a zoomed-in region gets larger, more opaque points. It
  waits until the view has been still for 300 ms, so a mouse wheel zoom
  updates once, not on every tick. The figure carries the rule's constants
  in `layout.meta.auto_markers` and each data trace its role in `meta`
  (`points`, `background` or `highlight`); change the rule in both places.
- Show 2D density contours (checkbox, default off)

---

## Tab 2: Burst kinetics (per sample)

Uses `v_persample` loaded on demand for the selected genes only (parquet
predicate pushdown). The plot is blank until at least one gene is selected.

### Central Scatter Plot

Same `build_tab1_scatter` function as Tab 1, but:
- Data source is `v_persample` rather than `v_summary`
- Each point is one (gene × SampleID × cell_type) observation
- Split by cell type and dataset are always effectively on (the per-sample
  structure already encodes both)
- Gene selection is the filter, not a highlight layer

### Sidebar Controls

#### Genes (1–5)
- `selectize` input, up to 5 genes; plot blank until at least one is chosen
- Loading is on demand — only the selected genes' rows are read from parquet

#### Cell Type
- Same checkbox group as Tab 1 (all selected by default)

#### Dataset
- Same grouped checkboxes as Tab 1 (Healthy selected by default)

#### Condition
- Same 10-group checkboxes as Tab 1 (all selected by default)

#### Color By
- Select: Cell type | Gene | Dataset | Condition | Sex

#### Display Options *(same as Tab 1)*

---

## Tab 3: Compare groups

**Status: sidebar wired; plot is a stub (empty scatter).**

A flexible single-gene plot. The y-axis is always a chosen metric for a chosen
gene. The x-axis is either a categorical grouping variable (→ boxplot) or
another gene's metric (→ scatter). Data source: `v_persample` on demand.

### Planned Plot Behavior

**When x is categorical — boxplot:**
- One box per category level, with jittered points overlaid
- X categories: Dataset | Condition group | Disease | Cell type | Sex
- If Cell type is the x variable, the cell type filter is hidden and all
  cell types are included

**When x is continuous (another gene) — scatter:**
- Each point = one (SampleID × cell_type) observation
- X = chosen metric of Gene X; Y = chosen metric of Gene Y
- Hover tooltip: SampleID, cell type, x val, y val, Dataset

In both modes, `v` and `log_mu` are computed on the fly (`v = log_b − log_k`,
`log_mu = log_b + log_k`).

### Sidebar Controls

#### Gene (Y-axis) + Y Metric
- Single-gene `selectize` (required); metric select (v | log_b | log_k | log_mu)

#### X Variable
- Radio: **Categorical** | **Gene**
- *Categorical*: select Dataset | Condition group | Disease | Cell type | Sex
- *Gene*: single-gene `selectize` for Gene X + X metric select

#### Cell Type *(hidden when X = Cell type)*
- Same checkbox group as other tabs

#### Dataset
- Same grouped checkboxes as other tabs

#### Color By
- Select: Cell type | Dataset | Condition | Sex

---

## Browse an analysis and Look up a gene tabs

Both show the paper's published per-gene results, read from the supplementary
tables (`tables/TableS2`, `S3`, `S4`, `S5`, `S6`) by `preprocess_results.py` into
`data/results/`. The app computes no statistic of its own: every beta, p, FDR
and NES is the number the paper publishes. The tables are the source, not
`data/disease_effects/*.csv`, because only the tables carry the GSEA results
and the per-dataset coefficients.

**Browse an analysis** plots one analysis: healthy variability ranking, age,
the CRISPRi screen's knockdown scores or significant links, COVID-19, lupus,
RA or other autoimmune (a cell type, or all, for the four diseases).

- A volcano (change in `v` against −log10 p, FDR line, top hits labelled);
  for the healthy ranking, the paper's Figure 2 panel (`04`,
  `healthy_v_genes.pdf`): mean rank against the SD of the rank on an inverted
  log axis, with each end's consistency front labelled. The tooltip gives
  median `log_mu`, and the caption says the ranking does not adjust for it.
  (Until December 2026 it plotted rank against median `log_mu`.)
- The CRISPRi screen (Table S4; CD4 T cells at rest, 4 donors) gives two
  analyses. *Knockdown scores* (`05`): one point per knockdown, effect on `v`
  against effect on mean expression, with TFLink regulators as diamonds.
  *Significant links* (`06`): the (knockdown, gene) links that pass the FDR
  box, link statistic for `v` against that for `log_mu`. Both put the mean
  effect on the x axis because `v` and `log_mu` come from one fit and a
  knockdown that moves the mean can move `v` with it. Table S4's `Links`
  sheet lists the links at FDR < 0.9 with their FDR (several thousand; until
  December 2026 it held only the 67 at FDR < 0.1, and the FDR box did not
  apply). A box above 0.9 adds no links, and the caption says so
  (`TABLE_LINK_FDR` in `results_data.py`, which must match `06`'s
  `_table_fdr_cutoff`). FDR < 1 would have kept all ~596k tested links:
  Benjamini-Hochberg leaves nearly every adjusted value just under 1. Look up
  a gene names only the links at the paper's FDR < 0.1 (`SCREEN_LINK_FDR`),
  whatever the box says. The screen is not available in
  *Compare with* (its rows are knockdowns, not genes), and no per-sample
  screen data is in the app: with 4 donors and 117 cells per sample, the
  per-sample spread is almost all estimation noise. The regulator weights of
  `09` (Table S7) and `05`'s knockdown GSEA (GO Cellular Component) are left
  out on purpose.
- *Compare with* plots one analysis against another per (gene, cell type),
  with Spearman ρ; for two of lupus, RA and other autoimmune it states that
  they share InflammationAtlas's controls. Marker shape and size say which
  analyses call a point significant. With one cell type, the shade also
  says it. With all cell types, the color is the cell type, as in the
  volcano: points significant in neither analysis are faint, and the legend
  has a plain circle per cell type plus a grey key per shape. *Label top hits* labels points
  significant in either analysis: those significant in both first, then by
  the larger of the two FDRs (the healthy ranking has no FDR, so the other
  side's is used).
- Highlight: any GO Biological Process 2025 term (the library `04`, `07`
  and `08` ran GSEA on; the list holds GO terms only) and/or typed genes,
  drawn as dark rings (stroke, not a new color). Typed genes get larger,
  labelled rings. The gene open in Look up a gene is not marked here: a mark
  the reader did not ask for on this tab confused. Typed genes that no
  analysis reports are named in the line above the plot.
- A click on a point opens that gene in Look up a gene.

**Look up a gene** shows one gene across all analyses: its healthy rank, its age
effect, its CRISPRi screen results (its knockdown's score, the genes its
knockdown changes, and the knockdowns that change it), the significant GSEA
terms that list it, and a disease × cell type
heatmap of the change in `v`. A click on a heatmap cell opens the gene in Gene
Explorer with that disease's cohorts and cell type; the "Open in Gene
Explorer" link does the same for the gene's most significant disease result.
A per-cohort forest plot was removed in December 2026.

An earlier version put both on one tab with gene and GO tables below; it was
too much for one page, so the tables were removed.

---

## Data Strategy

### Summary file — loaded at startup
`data/v_summary.parquet` — one row per (gene × cell_type × Dataset × disease).

```
gene, cell_type, Dataset, disease, condition_group,
median_v, median_log_b, median_log_k, median_log_mu,
n_samples, sd_v
```

The text columns are read directly as categoricals, and Arrow uses the
system memory pool. With Arrow's default pool, this 33 MB frame kept the
process about 200 MB larger for its whole life. One app process now uses
about 270 MB after startup.

Ribosomal protein genes (RPL*, RPS*, MRPL*, MRPS*) are filtered out of the
data in `modules/data.py` at startup. The gene pickers still offer them
(`picker_genes`), so a person who types one is told why it is not plotted
("RPL5 isn't shown: ribosomal protein genes are excluded.") rather than
finding no match.

`condition_group` is derived from the remapped `disease` label in
`preprocess.py`. The 10 groups are:
Healthy / COVID-19 / Influenza A Stimulation / Sepsis / Tuberculosis
Stimulation / Candida Stimulation / Pseudomonas Stimulation / Lupus /
Rheumatoid Arthritis / Other Autoimmune.

### Per-sample file — loaded on demand
`data/v_persample.parquet` — column-slimmed extract of `v_estimates.parquet`.

```
gene, cell_type, SampleID, log_b, log_k, Dataset, disease,
condition_group, sex, age
```

`log_mu` and `v` are computed on the fly. This file is **not** loaded at
startup. `load_persample(genes)` in `modules/data.py` uses parquet predicate
pushdown — the file is sorted by gene with 50K-row row groups so only the
relevant fraction of the ~50–100 MB file is read per call.

*Note: `preprocess.py` must be re-run to regenerate the gene-sorted parquet
before `load_persample()` operates efficiently.*

---

## Technical Stack

| Concern | Package |
|---------|---------|
| App framework | `shiny` (Python) |
| Data I/O | `pandas` + `pyarrow` (parquet) |
| Plotting | `plotly` (Python), drawn as HTML by `modules/plotly_output.py` (not `shinywidgets`: each plotly 6 widget ships a 5 MB JS bundle) |
| Tables | `shiny.render.DataTable` |
| Layout | Bootstrap 5 sidebar layout (bundled in `shiny`) |
| Styling | Custom CSS (`www/style.css`) using manuscript color palette |

Deployment target: **Google Cloud Run** (`Dockerfile`, `.gcloudignore`,
`deploy_cloudrun.sh`). Cloud Build builds the image from `Dockerfile`, with the
data inside it, and the service scales to zero when nobody uses it. The ~285 MB
of data is too large for a free shinyapps.io instance, and a Hugging Face Docker
Space needs a PRO subscription since late 2026 (`deploy_hf.py` still works with
one). All data files must ship inside the image. No cluster filesystem access at
runtime.

---

## Visual Design Guidelines

The app should look like it belongs with the manuscript, not like a stock
Shiny or Plotly page. When no direction is given, generated UI tends to fall
back to the same handful of defaults. The rules below name those defaults and
say what this app does instead. They cover `www/style.css`, the plotly layout
code in `modules/`, and any new UI. Where a figure in the paper already
settles a choice, follow the paper.

### Color

- Every categorical color comes from `data/palette.csv`, the manuscript
  palette. Each cell type keeps the same color in every tab and every plot.
  `palette.csv` holds only the nine cell types, so the other categories take
  the colors the paper's figures use (`modules/plot_theme.py`): conditions
  use the cohort colors of `schematic_panels.py` and `overview_figure.py`,
  and the Results volcano uses `04`'s up/down colors. Each dataset has a hue
  of its own (until December 2026 each was a shade of its cohort's color,
  which made datasets hard to tell apart). The hues are chosen so the
  datasets within one cohort stay apart under normal vision, deuteranopia
  and protanopia; across all 14, a few pairs from different cohorts are
  closer.
- Each continuous measure keeps one colormap across all tabs: Viridis for
  `v`, as specified above.
- The UI chrome (sidebar, tabs, buttons, borders) stays ink, white and grey,
  so the data colors are the only bright color on screen. The one decoration
  is the navbar's bottom border, which is the cell type palette itself.
- The uniform-grey fallback for a dropped `color_by` column should be clearly
  different from every palette color, with a short note beside the legend
  explaining it.
- Avoid: Plotly's default template (grey-blue plot background, white grid),
  Bootstrap's default blue as an accent, purple/blue gradients, a cream
  background with a terracotta accent, and decorative gradients or tinted
  panels.

### Typography

- Body text, controls and plots use Noto Sans, the manuscript's typeface.
  Two headings use Source Serif 4, a clearly different second family: the
  brand and the landing page's title. Nothing else uses the serif.
- Use the manuscript's typeface for the UI and the plots if a web version is
  available. Otherwise choose one deliberately; don't settle for Bootstrap's
  system font stack or for Inter, Roboto or Arial. Use one family, or a
  second only if it is clearly different.
- Plot text (axis titles, ticks, legends, tooltips) uses the same family as
  the UI, set through the plotly layout `font`. Axis titles are 15 px, two
  sizes above the 13 px tick labels.
- Numbers in tables and tooltips use tabular figures and consistent rounding.
- Use sentence case for headings and labels. No tracked-out ALL-CAPS labels,
  and no monospace for data labels: column names such as `log_b` belong in
  code, not in the UI.
- Keep help text under about 80 characters per line.

### Layout and components

- The plot is the main content. Give the main panel the space and keep the
  sidebar at about 280px.
- Group sidebar controls with short headings and spacing, not by putting each
  control in a card. Use one modest border radius and no drop shadows.
- No stat tiles, value boxes, banners or rows of icons. If a count helps
  (points shown, genes selected), put it in one plain line above the plot.
  See Anti-patterns below.
- Keep sidebar controls in the same order on every tab (genes, cell type,
  dataset, condition, color by, display options) so people learn it once.
  Tab 1 and Tab 2 currently list Condition and Dataset in different orders.
- Collapse only secondary settings, such as Display Options. Filters that
  people use every time stay open.
- Tab names describe what the tab shows. Number things only when they form a
  real sequence.

### Plots

- Use one custom plotly template everywhere: white background, light or no
  gridlines, axis lines, and no chart title (the tab already names the view).
  Keep the legend in the same place on every tab.
- Only plots with many points zoom: the volcano (Browse an analysis) and the
  two burst kinetics scatters (`plotly_ui(..., zoom=True)`). They zoom by a
  dragged box and by the mouse wheel; those pages fill the window, so the
  wheel has no page to scroll. Their mode bar has zoom, pan, reset and
  download. Every other plot has fixed axes and only the download button,
  so the wheel scrolls the page. Hide the plotly logo (`displaylogo: False`).
- Highlights (selected genes, GO term rings) use size and stroke, as
  specified above, not an extra accent color.
- Write axis titles in words with the symbol, for example "Burst size (b)",
  "Burst frequency (k)", "Variability (v)" and "Mean expression (log μ)".
- Downloaded images should match the style of the manuscript's figures.

### Motion

- No entrance animations, no animated transitions when filters change, and no
  hover effects on plot panels. Plots redraw immediately. The navbar links
  and the landing page's links change color on hover in 0.12 s. The
  landing page's one button, "Read the paper" (filled with the navbar's
  ink), lightens on hover and its arrow steps 4 px forward in 0.15 s.
- The one continuous motion is the landing page's field, and it is data: each
  point twinkles by its own burst size and frequency. It runs only while the
  field is on screen, and under reduced motion it is drawn once and stays
  still.
- The sidebar opens and closes in 200 ms (no overshoot). Its transition must
  stay on: bslib shows the sidebar's content again only on `transitionend`,
  so a page-wide `transition: none` leaves the content hidden after a close
  and an open. Under reduced motion it takes 5 ms.
- The navbar keeps its padding when a page scrolls. bslib puts a 20 px
  margin above each tab pane; on the two pages that scroll inside their pane
  (Home, Datasets) it is 0, so content scrolls right up to the navbar
  instead of disappearing into a grey strip, and Datasets takes the space as
  padding inside the pane.
- Links that act as buttons in a sidebar (All / None, Draw new cells) and the
  sidebar's collapse chevron become bold on hover. They get no box or
  outline. The resize handle shows nothing until the pointer is on it; then
  the sidebar's border darkens along its full height.
- Show a loading message or spinner, inside the plot area, only where loading
  is noticeably slow, such as the on-demand per-sample load in Tab 2.
- Respect the reduced-motion setting.

### Anti-patterns: what makes a page look generated

These were tried in this app and removed (December 2026) because they made it
look AI-generated. Do not bring them back, here or in any new page. Each one
is a stock pattern that carries no information for this reader.

- **Index numbers on things that are not a sequence.** "01 Look up a gene":
  zero-padded numbers in a muted serif beside page names or cards. The pages
  are not steps, so the number says nothing; it is decoration copied from
  editorial templates.
- **A heading that repeats the navigation.** A large title strip at the top of
  each tool page, when the active navbar item already names the page.
- **Display title with a muted tagline beside or under it.** A big serif title
  and a small grey sans-serif summary on one line, the default layout of
  generated landing pages and dashboards. Put the explanation where it is
  used (a hint under a control), or leave it out.
- **Feature-list copy.** "One gene across every published analysis: healthy
  rank, age, the CRISPRi screen and a disease × cell type heatmap": a noun
  phrase, a colon and a list. Write a sentence that says what the reader can
  do ("Type a gene to see …").
- **A hero block.** Headline, lede, two buttons (one filled, one outlined)
  and a decorative graphic on the right, even when the graphic is drawn from
  real data. A data graphic belongs on a page where it can be read with axes
  and a legend.
- **A row of big numbers.** "17,214 genes | 9 cell types | 14 datasets" in
  large type between rules: a stat strip under another name.
- **A grid of equal cards** for navigation, each with a number, a title, a
  grey description and "Open →". A ruled list of links does the same job.
- **A legend with nothing to explain.** Dataset color chips on a page with no
  plot.

### Copy

- Name controls in terms people understand: "Burst size (b)", not `log_b`;
  "Condition", not `condition_group`. Use the same name in the control, the
  legend and the tooltip.
- Empty states tell people what to do. Before a gene is chosen, Tab 2 shows
  "Choose up to 5 genes to plot." rather than a blank plot. Views that are
  still stubs say so, rather than showing an empty scatter.
- Error messages say what happened and how to fix it, for example "RPL5 isn't
  shown: ribosomal protein genes are excluded."
- Tooltips give names first, then values with consistent rounding.
- Link text names its destination ("Open in Compare groups"), with no arrow
  added. No emoji, no strings joined with middle dots, and no
  "WORD — fragment" labels.

### Accessibility

- Every control shows a visible keyboard focus, and checkbox labels are
  clickable.
- Never rely on color alone for meaning. Selected genes already use size and
  stroke as well; keep it that way for any new highlight.
- Text contrast meets WCAG AA. On narrow screens the sidebar stacks above the
  plot.

### Checking a UI change

1. Screenshot each affected tab at its defaults and with a gene selected.
2. Compare the screenshots with a figure from the manuscript: the colors,
   type and overall feel should match.
3. Check for defaults that have crept back in: the stock Plotly look, cards
   and shadows, ALL-CAPS labels, accent colors that don't come from the
   palette.
4. Remove one element that doesn't help someone read the data.

---

## File Structure

```
shiny_app/
├── DESIGN.md             ← this file
├── STATUS.md             ← implementation progress and next steps
├── preprocess.py         ← one-time data prep (run manually, not at app start)
├── app.py                ← main app (ui + server)
├── site.toml             ← every page's text, captions and messages; edit freely
├── field.toml            ← every setting of the landing field; edit freely
├── preprocess_results.py ← builds data/results/ from the supplementary tables
├── modules/
│   ├── __init__.py
│   ├── data.py           ← data loading, ribosomal gene filter, load_persample()
│   ├── results_data.py   ← the paper's results (data/results/), loaded at startup
│   ├── site.py           ← reads site.toml
│   ├── landing.py        ← the landing page and PAGES (slugs, what each page is for)
│   ├── datasets_page.py  ← the Datasets table: papers, data links, Table S1 counts
│   ├── method_page.py    ← How v is estimated: 02a's estimator on simulated cells
│   ├── findings.py       ← the landing page's flow of the paper's findings
│   ├── landing_field.py  ← the landing page's field: real results, seeded places (reads field.toml)
│   ├── ui_helpers.py     ← sidebar builders for every tab, and TAB_DEFAULTS
│   ├── plot_theme.py     ← the plotly template, category colors, axis names
│   ├── plotly_output.py  ← plotly figure → HTML, with the reduced mode bar
│   ├── plot_tab1.py      ← scatter plot used by Burst kinetics (per gene) and Burst kinetics (per sample)
│   ├── plot_tab3.py      ← Compare groups boxplot and gene-vs-gene scatter
│   └── plot_results.py   ← Browse an analysis and Look up a gene plots; each returns (figure, caption)
├── data/
│   ├── v_summary.parquet    ← aggregated medians, loaded at startup
│   ├── v_persample.parquet  ← per-sample data, loaded on demand by gene
│   └── palette.csv          ← copied from project palette
└── www/
    ├── style.css
    ├── pages.js          ← one URL per page (#/<slug>), back and forward buttons
    └── field.js          ← draws the landing field; each point twinkles by its b and k
```

---

## Decisions

| # | Decision |
|---|----------|
| 1 | Default view shows **healthy datasets only** (1K1K, AIDA, CIMA, ImmOfAging, HIHA) |
| 2 | Per-sample mode lives in its own tab (Tab 2) rather than as a mode of Tab 1 |
| 3 | Deployment target is **Google Cloud Run** (was shinyapps.io, then a Hugging Face Space); all data ships in the image |
| 4 | **No guide lines** drawn in either axis space |
| 5 | **Ribosomal protein genes** (RPL*, RPS*, MRPL*, MRPS*) excluded globally at startup |
| 6 | `v_persample` is loaded **on demand** (not at startup) using parquet predicate pushdown; file must be sorted by gene |
| 7 | "Split by cell type" and "Split by dataset" are **checkboxes** (not an Aggregate by dropdown), both off by default |
| 8 | UI follows the **Visual Design Guidelines**: manuscript palette and typeface throughout, no default Plotly or Bootstrap styling |