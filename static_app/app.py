import hashlib
# Imported here so Shinylive fetches them in one parallel batch at startup
# (it scans only app.py's imports); scipy is left out on purpose.
import pyarrow  # noqa: F401
import plotly.graph_objects  # noqa: F401
import json
import re

from shiny import App, reactive, render, req, ui
import numpy as np
import pandas as pd
from pathlib import Path

from modules.data import (
    v_summary,
    all_genes, all_cell_types, all_condition_groups, picker_genes, ribosomal_genes,
    load_one_gene,
)
from modules.ui_helpers import (
    ALL_DATASETS, DATASET_GROUPS, TAB_DEFAULTS, TAB_NAMES, group_id,
    gene_summary_sidebar_ui, results_sidebar_ui, tab1_sidebar_ui, tab2_sidebar_ui, tab3_sidebar_ui,
)
from modules.plot_tab1 import build_tab1_scatter
from modules.plot_tab3 import build_tab3_plot
from modules.plot_results import (
    build_comparison, build_gene_heatmap, build_knockdown_scores, build_ranking,
    build_screen_links, build_volcano,
)
from modules.results_data import (
    AGE, DISEASES, HEALTHY, KNOCKDOWN_SCORES, SCREEN_ANALYSES, SCREEN_LINKS,
    analysis_values, effects, gene_set_genes, gene_set_names, go_results,
    SCREEN_LINK_FDR, healthy_ranking, knockdown_scores, per_dataset_effects, result_genes,
    screen_links, significant_links,
)
from modules.plotly_output import plotly_script_tag, plotly_ui
from modules.landing import HOME, PAGE_SLUGS, landing_ui, palette_stripe
from modules.datasets_page import datasets_page_ui
from modules.method_page import (
    TOO_FEW, estimate_v, method_main_ui, method_sidebar_ui, posterior_figure,
    sample_cells, snapshot_figure, summary_line, trace_figure,
)
from modules.site import SITE, text
from modules.scipy_lazy import ensure_scipy, scipy_loaded

# Browsers cache style.css by URL, so a changed stylesheet did not reach a
# browser that had loaded the old one. A hash of the file's contents in the
# URL gives each version of the file its own URL.
_WWW = Path(__file__).parent / 'www'
STYLE_VERSION = hashlib.md5((_WWW / 'style.css').read_bytes()).hexdigest()[:8]
PAGES_JS_VERSION = hashlib.md5((_WWW / 'pages.js').read_bytes()).hexdigest()[:8]
FIELD_JS_VERSION = hashlib.md5((_WWW / 'field.js').read_bytes()).hexdigest()[:8]
AUTO_MARKERS_JS_VERSION = hashlib.md5((_WWW / 'auto_markers.js').read_bytes()).hexdigest()[:8]

# ── UI ────────────────────────────────────────────────────────────────────────

# Open on desktop; on a narrow screen the sidebar stacks above the plot.
SIDEBAR_OPEN = {'desktop': 'open', 'mobile': 'always'}

app_ui = ui.page_navbar(
    # The landing page. Its navbar link is hidden (style.css): the brand links home.
    ui.nav_panel(HOME, landing_ui(), value=HOME),

    ui.nav_panel(
        TAB_NAMES['gs'],
        ui.layout_sidebar(
            ui.sidebar(gene_summary_sidebar_ui(), width=280, open=SIDEBAR_OPEN),
            ui.output_ui('gs_summary'),
            ui.card(
                ui.card_body(ui.output_ui('gs_heatmap'), padding='0.5rem'),
            ),
            fillable=False,
        ),
    ),

    ui.nav_panel(
        TAB_NAMES['res'],
        ui.layout_sidebar(
            ui.sidebar(results_sidebar_ui(), width=280, open=SIDEBAR_OPEN),
            ui.card(
                ui.card_body(
                    ui.output_ui('res_plot', fill=True, fillable=True),
                    padding='0px',
                ),
            ),
            fillable=True,
        ),
    ),

    ui.nav_panel(
        TAB_NAMES['tab3'],
        ui.layout_sidebar(
            ui.sidebar(tab3_sidebar_ui(), width=280, open=SIDEBAR_OPEN),
            ui.card(
                ui.card_body(
                    ui.output_ui('tab3_plot', fill=True, fillable=True),
                    padding='0px',
                ),
            ),
            fillable=True,
        ),
    ),

    ui.nav_panel(
        TAB_NAMES['tab2'],
        ui.layout_sidebar(
            ui.sidebar(tab2_sidebar_ui(), width=280, open=SIDEBAR_OPEN),
            ui.card(
                ui.card_body(
                    ui.output_ui('tab2_scatter', fill=True, fillable=True),
                    padding='0px',
                ),
            ),
            fillable=True,
        ),
    ),

    ui.nav_panel(
        TAB_NAMES['tab1'],
        ui.layout_sidebar(
            ui.sidebar(tab1_sidebar_ui(), width=280, open=SIDEBAR_OPEN),
            ui.div(
                ui.card(
                    ui.card_body(
                        ui.output_ui('tab1_scatter', fill=True, fillable=True),
                        padding='0px',
                    ),
                ),
                ui.output_ui('tab1_table_ui'),
                class_='main-panel html-fill-item html-fill-container',
            ),
            fillable=True,
        ),
    ),

    # A static table, so the page scrolls rather than filling the window.
    ui.nav_panel(TAB_NAMES['data'], datasets_page_ui()),

    # The method, run live. The layout fills the window and only the main
    # column scrolls, so the sidebar's sliders stay in view.
    ui.nav_panel(
        TAB_NAMES['method'],
        ui.layout_sidebar(
            ui.sidebar(method_sidebar_ui(), width=280, open=SIDEBAR_OPEN),
            method_main_ui(),
            fillable=False,
        ),
    ),

    id='main_nav',
    # The heading and subtitle come from site.toml, so they can be edited
    # without touching code.
    title=ui.tags.a(
        ui.tags.span(SITE['title'], class_='brand-title'),
        ui.tags.span(SITE['subtitle'], class_='brand-subtitle'),
        href='#/',
        class_='brand-link',
    ),
    window_title=SITE['title'],
    # The tool pages fill the window; the landing page scrolls.
    fillable=[name for name in PAGE_SLUGS if name not in (HOME, TAB_NAMES['data'])],
    header=ui.TagList(
        ui.tags.head(
            # Noto Sans, the family of the manuscript's figures. It is linked
            # here, not @import-ed in style.css, so the browser fetches it
            # alongside the stylesheet instead of after it.
            ui.tags.link(rel='preconnect', href='https://fonts.googleapis.com'),
            ui.tags.link(rel='preconnect', href='https://fonts.gstatic.com', crossorigin=''),
            ui.tags.link(
                rel='stylesheet',
                href='https://fonts.googleapis.com/css2?family=Noto+Sans:wght@400;600&'
                     'family=Source+Serif+4:opsz,wght@8..60,600&display=swap',
            ),
            ui.tags.link(rel='stylesheet', href=f'style.css?v={STYLE_VERSION}'),
            plotly_script_tag(),
            # Each page's URL (#/<slug>): www/pages.js reads these two names.
            ui.tags.script(f'window.ATLAS_PAGES = {json.dumps(PAGE_SLUGS)};'
                           f'window.ATLAS_TITLE = {json.dumps(SITE["title"])};'),
            ui.tags.script(src=f'pages.js?v={PAGES_JS_VERSION}', defer=''),
            # The landing page's field of twinkling results.
            ui.tags.script(src=f'field.js?v={FIELD_JS_VERSION}', defer=''),
            # Point size and opacity that follow the zoom on the burst kinetics plots.
            ui.tags.script(src=f'auto_markers.js?v={AUTO_MARKERS_JS_VERSION}', defer=''),
            palette_stripe(),
        ),
        # A spinner inside an output that is still recalculating after half a
        # second, so it shows only where loading is noticeably slow (cold
        # per-sample reads). No pulse bar and no fade: nothing else moves.
        # adds an explicit progress bar for the slower cold parquet reads.
        ui.busy_indicators.use(spinners=True, pulse=False, fade=False),
        ui.busy_indicators.options(
            spinner_type='ring',
            spinner_size='48px',
            spinner_color='#5f5f5f',
            spinner_delay='500ms',
        ),
    ),
)


# ── Gene loading ──────────────────────────────────────────────────────────────
# Each cold parquet read is ~150 ms. While it runs, the busy spinner shows
# inside the plot (busy_indicators above); a corner progress bar would put the
# loading message outside the plot area (DESIGN.md, Motion).

def _load_genes(genes: list) -> pd.DataFrame:
    frames = [f for f in (load_one_gene(g) for g in genes) if not f.empty]
    if not frames:
        return load_one_gene(genes[0])
    return pd.concat(frames, ignore_index=True, copy=False)

# ── Server ────────────────────────────────────────────────────────────────────

# Gene pickers and their initial selection. They start empty in the page and
# get their ~17k genes from the server, which sends only the matches for what
# the user types. Written into the page, the genes were ~68k <option> tags:
# ~7 s to build at startup and a large page for the browser to parse.
GENE_INPUTS = {
    'tab1_genes': TAB_DEFAULTS['tab1']['genes'],
    'tab2_genes': TAB_DEFAULTS['tab2']['genes'],
    'tab3_gene_y': TAB_DEFAULTS['tab3']['gene_y'],
    'tab3_gene_x': TAB_DEFAULTS['tab3']['gene_x'],
}
# A default gene that the data no longer holds would leave its tab blank.
_missing_defaults = {g for v in GENE_INPUTS.values() for g in ([v] if isinstance(v, str) else v)} - set(all_genes)
if _missing_defaults:
    raise ValueError(f'Default genes not in v_summary: {sorted(_missing_defaults)}')
if TAB_DEFAULTS['gs']['gene'] not in result_genes:
    raise ValueError(f"The default gene of {TAB_NAMES['gs']!r}, {TAB_DEFAULTS['gs']['gene']} is in no result table")
if TAB_DEFAULTS['res']['gene_set'] not in gene_set_genes:
    raise ValueError(f"Results default gene set {TAB_DEFAULTS['res']['gene_set']!r} is not in gene_sets.parquet")

# Upper-case symbol → symbol, so typed gene lists match whatever the case.
_RESULT_GENES_UPPER = {g.upper(): g for g in result_genes}


def _short(name: str, limit: int = 48) -> str:
    return name if len(name) <= limit else name[:limit - 1] + '\u2026'


def _join(names: list[str], limit: int = 6) -> str:
    """'A, B and C', or the first `limit` names and how many more."""
    names = sorted(names)
    if len(names) > limit:
        return f"{', '.join(names[:limit])} and {len(names) - limit} more"
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


# The words of the gene lookup and of the messages in place of a plot
# (site.toml, [gene], [analysis] and [messages]).
GENE_TEXT = {key: text(f'gene.{key}') for key in (
    'heatmap_heading', 'open_compare', 'knockdown_label', 'knockdown', 'changes_label',
    'changed_by_label', 'no_screen_label', 'no_screen', 'gsea_label')}
MESSAGES = {key: text(f'messages.{key}') for key in (
    'no_dataset', 'no_condition', 'no_cell_type', 'no_points', 'choose_genes', 'choose_gene',
    'choose_second_gene', 'choose_another_gene', 'ribosomal_one', 'ribosomal_many')}
NOT_IN_RESULTS, CLICK_POINT = text('analysis.not_in_results'), text('analysis.click_point')


def screen_facts(gene: str) -> list:
    """Lines for the gene lookup from the CRISPRi screen (Table S4). A gene has
    two roles there: the gene knocked down, and a gene whose v a knockdown
    changes. They are shown apart."""
    lines = []
    score = knockdown_scores[knockdown_scores['knockdown'] == gene]
    if not score.empty:
        row = score.iloc[0]
        lines.append(ui.tags.li(
            ui.tags.b(GENE_TEXT['knockdown_label']),
            GENE_TEXT['knockdown'].format(score=f'{row["score"]:+.2f}', mu_score=f'{row["mu_score"]:+.2f}',
                                          genes=f'{int(row["n_genes"]):,}', donors=int(row['n_donors'])),
        ))
    # Only the links the paper calls significant: Table S4 lists every tested one.
    changes = significant_links[significant_links['knockdown'] == gene]
    if not changes.empty:
        lines.append(ui.tags.li(
            ui.tags.b(GENE_TEXT['changes_label'].format(fdr=f'{SCREEN_LINK_FDR:g}')),
            _join(changes['gene'].tolist()),
        ))
    changed_by = significant_links[significant_links['gene'] == gene]
    if not changed_by.empty:
        lines.append(ui.tags.li(
            ui.tags.b(GENE_TEXT['changed_by_label'].format(fdr=f'{SCREEN_LINK_FDR:g}')),
            _join(changed_by['knockdown'].tolist()),
        ))
    if not lines:
        lines.append(ui.tags.li(ui.tags.b(GENE_TEXT['no_screen_label']), GENE_TEXT['no_screen']))
    return lines


# ── Messages in place of a plot ───────────────────────────────────────────────

class NothingToPlot(Exception):
    """Raised with a message that tells people what to do to get a plot."""


def _need(condition, message: str) -> None:
    if not condition:
        raise NothingToPlot(message)


def plot_message(text: str) -> ui.Tag:
    return ui.div(ui.tags.p(text), class_='plot-message')


def with_caption(caption: str, plot: ui.Tag) -> ui.TagList:
    """One plain line above a plot (DESIGN.md: counts and notes go there)."""
    if not caption:
        return ui.TagList(plot)
    return ui.TagList(ui.tags.p(caption, class_='plot-caption'), plot)


_RIBOSOMAL = set(ribosomal_genes)


def ribosomal_note(genes) -> str:
    """The error message for ribosomal genes, which the app excludes."""
    excluded = [g for g in genes if g in _RIBOSOMAL]
    if not excluded:
        return ''
    message = MESSAGES['ribosomal_one'] if len(excluded) == 1 else MESSAGES['ribosomal_many']
    return message.format(genes=', '.join(excluded))


NO_DATASET, NO_CONDITION, NO_CELL_TYPE, NO_POINTS = (
    MESSAGES[key] for key in ('no_dataset', 'no_condition', 'no_cell_type', 'no_points'))
ANOTHER_GENE = ' ' + MESSAGES['choose_another_gene']


def server(input, output, session):

    # Static site: load scipy in the background once the page is up (see
    # modules/scipy_lazy.py). The views that use it wait on scipy_ready.
    scipy_ready = reactive.value(scipy_loaded())

    @reactive.effect
    async def _load_scipy():
        with reactive.isolate():
            if scipy_ready():
                return
        await ensure_scipy()
        scipy_ready.set(True)

    # ── Gene pickers (server-side selectize) ──────────────────────────────────

    @reactive.effect
    def _fill_gene_inputs():
        # The pickers also list the ribosomal genes, so choosing one gives a
        # message that says why it is not shown, not a silent empty search.
        for input_id, selected in GENE_INPUTS.items():
            ui.update_selectize(input_id, choices=picker_genes, selected=selected, server=True)

    # ── Cell type All / None ──────────────────────────────────────────────────

    for _prefix, _grp_id in (
        ('tab1', 'tab1_cell_types'),
        ('tab2', 'tab2_cell_types'),
        ('tab3', 'tab3_cell_types'),
    ):
        def _make_ct_observers(prefix: str, grp_id: str) -> None:
            @reactive.effect
            @reactive.event(input[f'{prefix}_ct_all'])
            def _():
                ui.update_checkbox_group(grp_id, selected=all_cell_types)

            @reactive.effect
            @reactive.event(input[f'{prefix}_ct_none'])
            def _():
                ui.update_checkbox_group(grp_id, selected=[])

        _make_ct_observers(_prefix, _grp_id)

    # ── Condition All / None ──────────────────────────────────────────────────

    for _prefix in ('tab1', 'tab2', 'tab3'):
        def _make_cond_observers(prefix: str) -> None:
            @reactive.effect
            @reactive.event(input[f'{prefix}_cond_all'])
            def _():
                ui.update_checkbox_group(f'{prefix}_conditions', selected=all_condition_groups)

            @reactive.effect
            @reactive.event(input[f'{prefix}_cond_none'])
            def _():
                ui.update_checkbox_group(f'{prefix}_conditions', selected=[])

        _make_cond_observers(_prefix)

    # ── Selected datasets (the ticked boxes of every group) ──────────────────

    def _ticked_datasets(prefix: str) -> list:
        ticked = set()
        for grp in DATASET_GROUPS:
            ticked |= set(input[f'{prefix}_ds_{group_id(grp)}']() or [])
        return [ds for ds in ALL_DATASETS if ds in ticked]

    def _tick_datasets(prefix: str, datasets) -> None:
        for grp, names in DATASET_GROUPS.items():
            ui.update_checkbox_group(f'{prefix}_ds_{group_id(grp)}',
                                     selected=[ds for ds in names if ds in datasets])

    @reactive.calc
    def tab1_selected_datasets() -> list:
        return _ticked_datasets('tab1')

    @reactive.calc
    def tab2_selected_datasets() -> list:
        return _ticked_datasets('tab2')

    @reactive.calc
    def tab3_selected_datasets() -> list:
        return _ticked_datasets('tab3')

    # ── Dataset All / None, overall and per group ─────────────────────────────

    for _prefix in ('tab1', 'tab2', 'tab3'):
        def _make_ds_observers(prefix: str) -> None:
            @reactive.effect
            @reactive.event(input[f'{prefix}_ds_all'])
            def _():
                _tick_datasets(prefix, ALL_DATASETS)

            @reactive.effect
            @reactive.event(input[f'{prefix}_ds_none'])
            def _():
                _tick_datasets(prefix, [])

            for grp, names in DATASET_GROUPS.items():
                def _make_group_observers(gid: str, names: list) -> None:
                    @reactive.effect
                    @reactive.event(input[f'{prefix}_ds_all_{gid}'])
                    def _():
                        ui.update_checkbox_group(f'{prefix}_ds_{gid}', selected=names)

                    @reactive.effect
                    @reactive.event(input[f'{prefix}_ds_none_{gid}'])
                    def _():
                        ui.update_checkbox_group(f'{prefix}_ds_{gid}', selected=[])

                _make_group_observers(group_id(grp), names)

        _make_ds_observers(_prefix)

    # ── Tab 1: Burst kinetics (per gene) ───────────────────────────────────────
    # Data source: v_summary (loaded globally at startup, ~5-10 MB).
    # Each (gene × cell_type × Dataset × disease) row is one plot point;
    # no aggregation across datasets is performed here.

    @reactive.calc
    def tab1_data() -> pd.DataFrame:
        _need(tab1_selected_datasets(), NO_DATASET)
        _need(input.tab1_conditions(), NO_CONDITION)
        df = v_summary[
            v_summary['Dataset'].isin(tab1_selected_datasets()) &
            v_summary['condition_group'].isin(input.tab1_conditions())
        ]
        if input.tab1_split_ct():
            _need(input.tab1_cell_types(), NO_CELL_TYPE)
            df = df[df['cell_type'].isin(input.tab1_cell_types())]
        _need(len(df), NO_POINTS)
        return df

    @render.ui
    def tab1_scatter():
        try:
            df = tab1_data()
        except NothingToPlot as message:
            return plot_message(str(message))
        return with_caption(ribosomal_note(input.tab1_genes() or []), plotly_ui(zoom=True, fig=build_tab1_scatter(
            df=df,
            color_by=input.tab1_color_by(),
            split_by_ct=input.tab1_split_ct(),
            split_by_ds=input.tab1_split_ds(),
            axis_space=input.tab1_axis_space(),
            genes=list(input.tab1_genes() or []),
            show_density=input.tab1_density(),
        )))

    @render.ui
    def tab1_table_ui():
        # TODO: wire plotly brush selection → gene table
        return None

    @render.data_frame
    def tab1_table():
        return render.DataTable(pd.DataFrame())

    # ── Tab 2: Burst kinetics (per sample) ───────────────────────────────────────
    # Data source: v_persample loaded on demand for the selected genes only.
    # Until a gene is chosen, the plot area says to choose one.

    @reactive.calc
    def tab2_genes() -> list:
        return [g for g in (input.tab2_genes() or []) if g not in _RIBOSOMAL]

    @reactive.calc
    def tab2_data() -> pd.DataFrame:
        _need(input.tab2_genes(), MESSAGES['choose_genes'])
        _need(tab2_genes(), ribosomal_note(input.tab2_genes()) + ANOTHER_GENE)
        _need(input.tab2_cell_types(), NO_CELL_TYPE)
        _need(tab2_selected_datasets(), NO_DATASET)
        _need(input.tab2_conditions(), NO_CONDITION)

        df = _load_genes(tab2_genes())
        df = df[
            df['cell_type'].isin(input.tab2_cell_types()) &
            df['Dataset'].isin(tab2_selected_datasets()) &
            df['condition_group'].isin(input.tab2_conditions())
        ].copy()
        _need(len(df), NO_POINTS)
        df['v'] = df['log_b'] - df['log_k']
        df['log_mu'] = df['log_b'] + df['log_k']
        return df

    @render.ui
    def tab2_scatter():
        try:
            df = tab2_data()
        except NothingToPlot as message:
            return plot_message(str(message))
        return with_caption(ribosomal_note(input.tab2_genes()), plotly_ui(zoom=True, fig=build_tab1_scatter(
            df=df,
            color_by=input.tab2_color_by(),
            split_by_ct=input.tab2_split_ct(),
            split_by_ds=True,  # per-sample data bypasses _prepare_plot_df entirely
            axis_space=input.tab2_axis_space(),
            genes=[],  # gene selection is the filter here, not a highlight layer
            show_density=input.tab2_density(),
        )))

    # ── Tab 3: Compare groups ─────────────────────────────────────────────────
    # Data source: v_persample loaded on demand for the chosen gene(s) only.

    @reactive.calc
    def tab3_data() -> pd.DataFrame:
        _need(input.tab3_gene_y(), MESSAGES['choose_gene'])
        genes = [input.tab3_gene_y()]
        if input.tab3_x_type() == 'Gene':
            _need(input.tab3_gene_x(), MESSAGES['choose_second_gene'])
            genes = list({input.tab3_gene_y(), input.tab3_gene_x()})
        _need(not ribosomal_note(genes), ribosomal_note(genes) + ANOTHER_GENE)
        _need(tab3_selected_datasets(), NO_DATASET)
        _need(input.tab3_conditions(), NO_CONDITION)

        if input.tab3_x_type() == 'Categorical' and input.tab3_x_cat() == 'cell_type':
            ct_filter = all_cell_types
        else:
            _need(input.tab3_cell_types(), NO_CELL_TYPE)
            ct_filter = list(input.tab3_cell_types())

        df = _load_genes(genes)
        df = df[
            df['cell_type'].isin(ct_filter) &
            df['Dataset'].isin(tab3_selected_datasets()) &
            df['condition_group'].isin(input.tab3_conditions())
        ].copy()
        _need(len(df), NO_POINTS)
        df['v'] = df['log_b'] - df['log_k']
        df['log_mu'] = df['log_b'] + df['log_k']
        return df

    @render.ui
    def tab3_plot():
        try:
            df = tab3_data()
        except NothingToPlot as message:
            return plot_message(str(message))
        x_type = input.tab3_x_type()
        return plotly_ui(build_tab3_plot(
            df=df,
            gene_y=input.tab3_gene_y(),
            y_metric=input.tab3_y_metric(),
            x_type=x_type,
            x_cat=input.tab3_x_cat() if x_type == 'Categorical' else '',
            gene_x=input.tab3_gene_x() if x_type == 'Gene' else '',
            x_metric=input.tab3_x_metric() if x_type == 'Gene' else 'v',
            color_by=input.tab3_color_by(),
        ))

    # ── Browse an analysis and Look up a gene ─────────────────────────────────
    # Data source: the paper's supplementary tables (results_data.py), all in
    # memory. Browse an analysis plots one analysis; Look up a gene shows one gene across
    # all of them. A click on a point in Results opens that gene's summary.

    @reactive.effect
    def _fill_results_pickers():
        ui.update_selectize('res_gene_set', choices=[''] + gene_set_names,
                            selected=TAB_DEFAULTS['res']['gene_set'], server=True)
        ui.update_selectize('gs_gene', choices=result_genes,
                            selected=TAB_DEFAULTS['gs']['gene'], server=True)

    def _fdr(value) -> float:
        req(value is not None and 0 < value <= 1)
        return float(value)

    # ── Results ───────────────────────────────────────────────────────────────

    @reactive.calc
    def res_cell_type() -> str:
        return input.res_cell_type() or 'All'

    @reactive.calc
    def res_typed_genes() -> tuple[list, list]:
        """Typed genes found in the results, and those not found."""
        typed = [t for t in re.split(r'[\s,;]+', input.res_custom_genes() or '') if t]
        found = [_RESULT_GENES_UPPER[t.upper()] for t in typed if t.upper() in _RESULT_GENES_UPPER]
        missing = [t for t in typed if t.upper() not in _RESULT_GENES_UPPER]
        return found, missing

    @reactive.calc
    def res_highlight() -> tuple[frozenset, str]:
        """The chosen gene set's genes and their legend label."""
        term = input.res_gene_set()
        if not term:
            return frozenset(), ''
        return gene_set_genes[term], _short(term)

    @render.ui
    def res_plot():
        analysis = input.res_analysis()
        fdr = _fdr(input.res_fdr())
        highlight_genes, highlight_label = res_highlight()
        # Only the genes typed on this tab are marked, never the gene open in
        # the gene lookup tab: a mark the reader did not ask for here confused.
        your_genes, _ = res_typed_genes()
        zoom = False  # only the volcano zooms
        if analysis == KNOCKDOWN_SCORES:
            fig, caption = build_knockdown_scores(knockdown_scores, highlight_genes,
                                                  highlight_label, your_genes)
        elif analysis == SCREEN_LINKS:
            fig, caption = build_screen_links(screen_links, fdr, input.res_n_labels(), highlight_genes,
                                              highlight_label, your_genes)
        # The mode buttons are hidden for the screen's analyses, so a stale
        # 'compare' is only read for the gene analyses.
        elif input.res_mode() == 'compare':
            req(scipy_ready())
            fig, caption = build_comparison(
                analysis_values(input.res_compare()), analysis_values(analysis),
                input.res_compare(), analysis, res_cell_type(), fdr, input.res_n_labels(),
                highlight_genes, highlight_label, your_genes,
            )
        elif analysis == HEALTHY:
            fig, caption = build_ranking(healthy_ranking, highlight_genes, highlight_label, your_genes)
        else:
            df = effects[effects['analysis'] == analysis]
            cell_type = res_cell_type() if analysis in DISEASES else 'All'
            if cell_type != 'All':
                df = df[df['cell_type'] == cell_type]
            fig, caption = build_volcano(df, analysis, cell_type, fdr, input.res_n_labels(),
                                         highlight_genes, highlight_label, your_genes)
            zoom = True
        if fig is None:
            return plot_message(caption)
        _, missing = res_typed_genes()
        if missing:
            caption += ' ' + NOT_IN_RESULTS.format(genes=', '.join(missing))
        caption += ' ' + CLICK_POINT
        return with_caption(caption, plotly_ui(fig, click_input='res_plot_click', zoom=zoom))

    @reactive.effect
    @reactive.event(input.res_plot_click)
    def _plot_click():
        # A server-side selectize only shows an option it has been sent, so
        # the choices go with the new selection.
        ui.update_selectize('gs_gene', choices=result_genes,
                            selected=str(input.res_plot_click()), server=True)
        ui.update_navset('main_nav', selected=TAB_NAMES['gs'])

    # ── Look up a gene ────────────────────────────────────────────────────────

    @reactive.calc
    def gs_gene_effects() -> pd.DataFrame:
        req(input.gs_gene())
        return effects[effects['gene'] == input.gs_gene()]

    @render.ui
    def gs_summary():
        gene = input.gs_gene()
        req(gene)
        facts = []
        rank_row = healthy_ranking[healthy_ranking['gene'] == gene]
        if rank_row.empty:
            facts.append(ui.tags.li(ui.tags.b('Healthy ranking: '), 'not ranked'))
        else:
            rank = rank_row['avg_rank'].iloc[0]
            share_below = (healthy_ranking['avg_rank'] < rank).mean()
            facts.append(ui.tags.li(
                ui.tags.b('Healthy ranking: '),
                f'{rank:.2f}, more variable than {share_below:.0%} of '
                f'{len(healthy_ranking):,} ranked genes',
            ))
        age_row = gs_gene_effects()[gs_gene_effects()['analysis'] == AGE]
        if age_row.empty:
            facts.append(ui.tags.li(ui.tags.b('Age: '), 'not tested'))
        else:
            age = age_row.iloc[0]
            facts.append(ui.tags.li(
                ui.tags.b('Age: '),
                f'{age["beta"] * 10:+.3f} v per decade (FDR {age["fdr"]:.2g})',
            ))
        facts += screen_facts(gene)
        # GO terms the paper's GSEA found at this FDR that list this gene.
        fdr = _fdr(input.gs_fdr())
        listed = go_results[(go_results['fdr'] < fdr)
                            & go_results['genes'].str.split(';').map(lambda g: gene in g)]
        if not listed.empty:
            terms = (listed.sort_values('fdr')
                     .assign(where=lambda d: d['analysis'] + d['cell_type'].map(
                         lambda c: f', {c}' if isinstance(c, str) else ''))
                     .drop_duplicates(['analysis', 'cell_type', 'term']).head(4))
            facts.append(ui.tags.li(
                ui.tags.b(GENE_TEXT['gsea_label'].format(fdr=f'{fdr:g}')),
                '; '.join(f'{row.term} ({row.where})' for row in terms.itertuples()),
            ))
        return ui.div(
            ui.tags.h2(gene),
            ui.tags.ul(*facts, class_='gene-facts'),
            ui.input_action_link('gs_open_explorer', GENE_TEXT['open_compare'].format(gene=gene)),
            class_='gene-summary',
        )

    @render.ui
    def gs_heatmap():
        heading = ui.tags.h3(GENE_TEXT['heatmap_heading'], class_='plot-heading')
        fig, caption = build_gene_heatmap(input.gs_gene(), gs_gene_effects(), _fdr(input.gs_fdr()))
        if fig is None:
            return ui.TagList(heading, plot_message(caption))
        return ui.TagList(heading, with_caption(caption, plotly_ui(fig, click_input='gs_heat_click')))

    def _open_in_explorer(gene: str, analysis: str | None, cell_type: str | None):
        """Open the gene in Compare groups: patients beside their own cohort's controls.

        With no disease (the gene has no disease result), it opens the
        healthy datasets in every cell type.
        """
        if gene in _RIBOSOMAL:
            ui.notification_show(ribosomal_note([gene]), type='warning')
            return
        if gene not in all_genes:
            ui.notification_show(f'{gene} has no per-sample estimates in the app, '
                                 'so Compare groups cannot show it.', type='warning')
            return
        if analysis is None:
            conditions = ['Healthy']
            datasets = set(DATASET_GROUPS['Healthy'])
            cell_types = all_cell_types
        else:
            conditions = ['Healthy', analysis]
            rows = per_dataset_effects[(per_dataset_effects['gene'] == gene)
                                       & (per_dataset_effects['analysis'] == analysis)]
            datasets = set(rows['Dataset']) or set(DATASET_GROUPS['Healthy'])
            cell_types = [cell_type]
        ui.update_selectize('tab3_gene_y', choices=picker_genes, selected=gene, server=True)
        ui.update_radio_buttons('tab3_x_type', selected='Categorical')
        ui.update_select('tab3_x_cat', selected='Dataset')
        ui.update_checkbox_group('tab3_conditions', selected=conditions)
        ui.update_checkbox_group('tab3_cell_types', selected=cell_types)
        _tick_datasets('tab3', datasets)
        ui.update_navset('main_nav', selected=TAB_NAMES['tab3'])

    @reactive.effect
    @reactive.event(input.gs_heat_click)
    def _heat_click():
        analysis, cell_type = str(input.gs_heat_click()).split('|')
        _open_in_explorer(input.gs_gene(), analysis, cell_type)

    @reactive.effect
    @reactive.event(input.gs_open_explorer)
    def _open_explorer():
        # The link opens the gene's most significant disease result.
        own = gs_gene_effects()[gs_gene_effects()['analysis'].isin(DISEASES)]
        if len(own):
            best = own.nsmallest(1, 'pval').iloc[0]
            _open_in_explorer(input.gs_gene(), best['analysis'], best['cell_type'])
        else:
            _open_in_explorer(input.gs_gene(), None, None)

    # ── How v is estimated ────────────────────────────────────────────────────
    # Cells are redrawn only by the "Draw new cells" link: its click count is the
    # seed, so moving a slider changes the model, not the luck of the draw.

    @reactive.calc
    def method_bk() -> tuple[float, float]:
        req(scipy_ready())
        return float(np.exp(input.method_log_b())), float(np.exp(input.method_log_k()))

    @reactive.calc
    def method_counts() -> np.ndarray:
        b, k = method_bk()
        return sample_cells(b, k, input.method_capture(), input.method_cells(), input.method_redraw())

    @reactive.calc
    def method_estimate():
        return estimate_v(method_counts(), input.method_capture())

    @render.ui
    def method_summary():
        b, k = method_bk()
        line = summary_line(b, k, method_counts(), method_estimate())
        # site.toml may leave the summary empty; then nothing is shown.
        return ui.tags.p(line, class_='method-summary') if line else None

    @render.ui
    def method_trace():
        b, k = method_bk()
        return plotly_ui(trace_figure(b, k, input.method_redraw()))

    @render.ui
    def method_snapshot():
        b, k = method_bk()
        return plotly_ui(snapshot_figure(method_counts(), b, k, input.method_capture()))

    @render.ui
    def method_posterior():
        if method_estimate() is None:
            return plot_message(TOO_FEW)
        return plotly_ui(posterior_figure(method_estimate(), input.method_log_b() - input.method_log_k()))



app = App(app_ui, server, static_assets=_WWW)
