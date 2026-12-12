# Sidebar widget builders for all four tabs:
#   tab1 — Burst kinetics (per gene) (v_summary)
#   tab2 — Burst kinetics (per sample) (v_persample, loaded on demand)
#   tab3 — Compare groups (v_persample, loaded on demand)
#   res  — Results: one analysis (the paper's supplementary tables; results_data.py)
#   gs   — Look up a gene: one gene across all analyses (same source)

import re

from shiny import ui

from .data import all_cell_types, all_condition_groups, ct_colors
from .plot_theme import COLUMN_LABELS, METRIC_LABELS
from .results_data import AGE, ANALYSES, ANALYSIS_LABELS, GENE_ANALYSES, HEALTHY, SCREEN_ANALYSES
from .site import text

# Datasets grouped by condition category; used to build ALL_DATASETS.
DATASET_GROUPS: dict[str, list[str]] = {
    'Healthy':         ['1K1K', 'AIDA', 'CIMA', 'ImmOfAging', 'HIHA'],
    'Autoimmune':      ['SLE_CLUES', 'SLE_Pediatric', 'InflammationAtlas', 'RA_ALTRA'],
    'COVID-19':        ['COVID_SC4', 'COVID_Cambridge', 'COVID_COMBAT', 'COVID_ZSFG', 'COVID_Pediatric'],
}

# Flat list of all dataset names, in group order.
ALL_DATASETS: list[str] = [ds for datasets in DATASET_GROUPS.values() for ds in datasets]

# ── Default selections: one result from the paper per tab ─────────────────────
# Each tab opens on a gene/condition pair the paper reports, in the cell type
# where the effect is largest (covid_v_effects.csv / autoimmune_v_effects.csv).
# The paper compares cases with controls from the same cohort, so each default
# includes only the datasets that hold both.
_COVID_COHORTS = DATASET_GROUPS['COVID-19']
# The datasets with lupus patients and their own healthy controls.
_LUPUS_COHORTS = ['SLE_CLUES', 'SLE_Pediatric', 'InflammationAtlas']

# The tab names, in the order the navbar shows them (site.toml, [pages]).
# Each name says what a reader does there; app.py's navbar and the links
# between tabs read them from here. A name is also the navbar value, so the
# CSS and www/pages.js never select a page by its name, except Home.
TAB_NAMES = {key: text(f'pages.{key}.name')
             for key in ('gs', 'res', 'tab3', 'tab2', 'tab1', 'data', 'method')}

TAB_DEFAULTS = {
    # Burst kinetics (per gene): ZFP36L2 becomes more variable in lupus, with a positive
    # coefficient in every cell type (07; Results, autoimmune section).
    'tab1': {
        'genes': ['ZFP36L2'],
        'conditions': ['Healthy', 'Lupus'],
        'cell_types': all_cell_types,
        'color_by': 'condition_group',
        'datasets': _LUPUS_COHORTS,
    },
    # Burst kinetics (per sample): TXNIP is the most significant COVID-19 increase in v,
    # strongest in naive CD4 T cells (08; Results, COVID-19 section).
    'tab2': {
        'genes': ['TXNIP'],
        'conditions': ['Healthy', 'COVID-19'],
        'cell_types': ['Naive CD4 T cell'],
        'color_by': 'condition_group',
        'datasets': _COVID_COHORTS,
    },
    # Compare groups: STAT1 becomes less variable in COVID-19, significantly in
    # memory CD4 T cells (08; Figure 5e). One box pair per cell type, from the
    # COVID-19 cohorts only: patients beside controls. Grouped by cell type, the
    # plot uses every cell type; 'cell_types' applies once another grouping is
    # chosen.
    'tab3': {
        'gene_y': 'STAT1',
        'gene_x': 'TXNIP',
        'x_cat': 'cell_type',
        'conditions': ['Healthy', 'COVID-19'],
        'cell_types': ['Memory CD4 T cell'],
        'color_by': 'condition_group',
        'datasets': _COVID_COHORTS,
    },
    # Results: the COVID-19 volcano with the GO term the COVID GSEA ranks first
    # (08; Figure 5c). The comparison mode sets COVID-19 against lupus.
    'res': {
        'analysis': 'COVID-19',
        'cell_type': 'All',
        'compare': 'Lupus',
        'gene_set': 'Defense Response to Virus (GO:0051607)',
    },
    # Look up a gene: TXNIP, the most significant COVID-19 increase in v (08).
    'gs': {
        'gene': 'TXNIP',
    },
}


def group_id(grp: str) -> str:
    """Convert a group name to a valid Shiny input ID suffix."""
    return re.sub(r'[^A-Za-z0-9]', '_', grp)


def _section(title: str | None, *children) -> ui.Tag:
    """Wrap sidebar content in a titled section (replaces <hr> separators)."""
    items: list = []
    if title:
        items.append(ui.tags.div(title, class_='sidebar-section-title'))
    items.extend(children)
    return ui.div(*items, class_='sidebar-section')


def ct_choices() -> dict:
    """Checkbox choices with colored square labels for each cell type."""
    return {
        ct: ui.tags.span(
            ui.tags.span(class_='ct-swatch', style=f'background:{ct_colors[ct]};'),
            ct,
        )
        for ct in all_cell_types
    }


def dataset_checkboxes_ui(prefix: str) -> ui.TagList:
    """Dataset checkboxes grouped by cohort type, with All / None for every
    dataset and all / none per group. Each group is its own input,
    {prefix}_ds_<group id>; app.py joins them. The default is the tab's
    TAB_DEFAULTS."""
    included = set(TAB_DEFAULTS[prefix]['datasets'])
    items: list = [
        # Label and All/None links share one line, as for cell type and condition.
        ui.div(
            ui.tags.label('Include', class_='control-label'),
            ui.div(
                ui.input_action_link(f'{prefix}_ds_all', 'All'),
                ' / ',
                ui.input_action_link(f'{prefix}_ds_none', 'None'),
                class_='toggle-row',
            ),
            class_='filter-header',
        )
    ]
    for grp, datasets in DATASET_GROUPS.items():
        gid = group_id(grp)
        items.append(
            ui.div(
                ui.div(
                    ui.tags.span(grp, class_='ds-group-name'),
                    ui.div(
                        ui.input_action_link(f'{prefix}_ds_all_{gid}', 'all'),
                        ' / ',
                        ui.input_action_link(f'{prefix}_ds_none_{gid}', 'none'),
                        class_='toggle-row',
                    ),
                    class_='ds-group-header',
                ),
                ui.input_checkbox_group(
                    id=f'{prefix}_ds_{gid}',
                    label=None,
                    choices={ds: ds for ds in datasets},
                    selected=[ds for ds in datasets if ds in included],
                ),
                class_='ds-group',
            )
        )
    return ui.TagList(*items)


# ── Shared sub-widgets ────────────────────────────────────────────────────────

def _ct_filter_ui(prefix: str) -> ui.TagList:
    return ui.TagList(
        # Label and All/None links share one line, so the links cannot run
        # into the first checkbox below them.
        ui.div(
            ui.tags.label('Include', class_='control-label'),
            ui.div(
                ui.input_action_link(f'{prefix}_ct_all', 'All'),
                ' / ',
                ui.input_action_link(f'{prefix}_ct_none', 'None'),
                class_='toggle-row',
            ),
            class_='filter-header',
        ),
        ui.input_checkbox_group(
            f'{prefix}_cell_types',
            label=None,
            choices=ct_choices(),
            selected=TAB_DEFAULTS[prefix]['cell_types'],
        ),
    )


def _condition_filter_ui(prefix: str) -> ui.TagList:
    return ui.TagList(
        # Label and All/None links share one line, so the links cannot run
        # into the first checkbox below them.
        ui.div(
            ui.tags.label('Include', class_='control-label'),
            ui.div(
                ui.input_action_link(f'{prefix}_cond_all', 'All'),
                ' / ',
                ui.input_action_link(f'{prefix}_cond_none', 'None'),
                class_='toggle-row',
            ),
            class_='filter-header',
        ),
        ui.input_checkbox_group(
            f'{prefix}_conditions',
            label=None,
            choices={g: g for g in all_condition_groups},
            selected=TAB_DEFAULTS[prefix]['conditions'],
        ),
    )


def _display_options_ui(prefix: str) -> ui.Tag:
    """Secondary settings, collapsed: the only collapsed section in the sidebar."""
    return ui.accordion(
        ui.accordion_panel(
            'Display options',
            ui.input_radio_buttons(
                f'{prefix}_axis_space',
                'Axes',
                choices={
                    'burst': 'Burst size and frequency (b, k)',
                    'mv':    'Mean expression and variability (log \u03bc, v)',
                },
                selected='burst',
            ),
            ui.input_checkbox(f'{prefix}_density', 'Show density contours', value=False),
        ),
        open=False,
    )


def _color_by_ui(prefix: str, columns: list[str]) -> ui.Tag:
    """The Color by section; choices are named as the legend names them."""
    labels = {**COLUMN_LABELS, **METRIC_LABELS}
    return _section(
        'Color by',
        ui.input_select(f'{prefix}_color_by', None, choices={c: labels[c] for c in columns},
                        selected=TAB_DEFAULTS[prefix]['color_by']),
    )


# ── Tab sidebars ──────────────────────────────────────────────────────────────
# Every tab lists its sections in one order: genes, cell type, dataset,
# condition, color by, display options (DESIGN.md), so people learn it once.

def tab1_sidebar_ui() -> ui.TagList:
    return ui.TagList(
        _section(
            'Genes',
            ui.input_selectize(
                'tab1_genes',
                'Highlight genes',
                choices=[],  # filled server-side in app.py (GENE_INPUTS)
                multiple=True,
                options={'placeholder': 'Search genes', 'openOnFocus': False, 'maxOptions': 50},
            ),
        ),
        _section(
            'Cell type',
            ui.input_checkbox('tab1_split_ct', 'Split by cell type', value=False),
            ui.panel_conditional(
                'input.tab1_split_ct',
                *_ct_filter_ui('tab1'),
            ),
        ),
        _section(
            'Dataset',
            ui.input_checkbox('tab1_split_ds', 'Split by dataset', value=False),
            *dataset_checkboxes_ui('tab1'),
        ),
        _section('Condition', *_condition_filter_ui('tab1')),
        _color_by_ui('tab1', ['cell_type', 'v', 'Dataset', 'condition_group', 'log_mu']),
        _display_options_ui('tab1'),
    )


def tab2_sidebar_ui() -> ui.TagList:
    return ui.TagList(
        _section(
            'Genes',
            # Per-sample data loads on demand for the selected genes only
            # (load_persample in data.py).
            ui.input_selectize(
                'tab2_genes',
                'Choose up to 5',
                choices=[],  # filled server-side in app.py (GENE_INPUTS)
                multiple=True,
                options={
                    'placeholder': 'Search genes',
                    'openOnFocus': False,
                    'maxItems': 5,
                    'maxOptions': 50,
                },
            ),
        ),
        _section(
            'Cell type',
            ui.input_checkbox('tab2_split_ct', 'Split by cell type', value=True),
            # Filter stays active even when split is off: it gates which
            # cell types feed the per-sample median in that case.
            *_ct_filter_ui('tab2'),
        ),
        _section('Dataset', *dataset_checkboxes_ui('tab2')),
        _section('Condition', *_condition_filter_ui('tab2')),
        _color_by_ui('tab2', ['cell_type', 'gene', 'Dataset', 'condition_group', 'sex']),
        _display_options_ui('tab2'),
    )


def tab3_sidebar_ui() -> ui.TagList:
    metric_choices = dict(METRIC_LABELS)
    return ui.TagList(
        _section(
            'Genes',
            ui.input_selectize(
                'tab3_gene_y',
                'Gene',
                choices=[],  # filled server-side in app.py (GENE_INPUTS)
                multiple=False,
                options={'placeholder': 'Search genes', 'openOnFocus': False},
            ),
            ui.input_select('tab3_y_metric', 'Measure', choices=metric_choices, selected='v'),
        ),
        _section(
            'Compare against',
            ui.input_radio_buttons(
                'tab3_x_type',
                None,
                choices={'Categorical': 'A grouping', 'Gene': 'Another gene'},
                selected='Categorical',
                inline=True,
            ),
            ui.panel_conditional(
                "input.tab3_x_type === 'Categorical'",
                ui.input_select(
                    'tab3_x_cat',
                    label=None,
                    choices={c: COLUMN_LABELS[c]
                             for c in ('Dataset', 'condition_group', 'disease', 'cell_type', 'sex')},
                    selected=TAB_DEFAULTS['tab3']['x_cat'],
                ),
            ),
            ui.panel_conditional(
                "input.tab3_x_type === 'Gene'",
                ui.input_selectize(
                    'tab3_gene_x',
                    'Gene',
                    choices=[],  # filled server-side in app.py (GENE_INPUTS)
                    multiple=False,
                    options={'placeholder': 'Search genes', 'openOnFocus': False},
                ),
                ui.input_select('tab3_x_metric', 'Measure', choices=metric_choices, selected='v'),
            ),
        ),
        # Cell type filter hidden when cell type is the x-axis variable.
        ui.panel_conditional(
            "!(input.tab3_x_type === 'Categorical' && input.tab3_x_cat === 'cell_type')",
            _section('Cell type', *_ct_filter_ui('tab3')),
        ),
        _section('Dataset', *dataset_checkboxes_ui('tab3')),
        _section('Condition', *_condition_filter_ui('tab3')),
        _color_by_ui('tab3', ['cell_type', 'Dataset', 'condition_group', 'sex']),
    )


# ── Browse an analysis tab ────────────────────────────────────────────────────

# JavaScript tests on the chosen analysis. Only the disease analyses have a
# result per cell type; the screen's analyses cannot be compared with others.
_NO_CELL_TYPE_JS = str([HEALTHY, AGE, *SCREEN_ANALYSES])
_SCREEN_JS = str(SCREEN_ANALYSES)


def results_sidebar_ui() -> ui.TagList:
    defaults = TAB_DEFAULTS['res']
    analysis_choices = {a: ANALYSIS_LABELS[a] for a in ANALYSES}
    return ui.TagList(
        _section(
            'Analysis',
            ui.input_select('res_analysis', None, choices=analysis_choices,
                            selected=defaults['analysis']),
            ui.panel_conditional(
                f"{_SCREEN_JS}.indexOf(input.res_analysis) < 0",
                ui.input_radio_buttons(
                    'res_mode', None,
                    choices={'single': 'One analysis', 'compare': 'Compare with'},
                    selected='single', inline=True,
                ),
                ui.panel_conditional(
                    "input.res_mode === 'compare'",
                    ui.input_select('res_compare', None,
                                    choices={a: ANALYSIS_LABELS[a] for a in GENE_ANALYSES},
                                    selected=defaults['compare']),
                ),
            ),
            ui.panel_conditional(
                f"{_NO_CELL_TYPE_JS}.indexOf(input.res_analysis) < 0"
                f" || (input.res_mode === 'compare'"
                f" && {_SCREEN_JS}.indexOf(input.res_analysis) < 0"
                f" && {_NO_CELL_TYPE_JS}.indexOf(input.res_compare) < 0)",
                ui.input_select(
                    'res_cell_type', 'Cell type',
                    choices={'All': 'All cell types', **{ct: ct for ct in all_cell_types}},
                    selected=defaults['cell_type'],
                ),
            ),
        ),
        _section(
            'Highlight genes',
            ui.input_selectize(
                'res_gene_set', 'GO term',
                choices=[],  # filled server-side in app.py
                multiple=False,
                options={'placeholder': 'Search GO terms', 'openOnFocus': False,
                         'maxOptions': 50, 'allowEmptyOption': True},
            ),
            ui.input_text_area(
                'res_custom_genes', 'Your genes',
                placeholder='e.g. STAT1, IRF7, ISG15', rows=2, resize='vertical',
            ),
            ui.tags.p('A click on a point looks up that gene.',
                      class_='sidebar-hint'),
        ),
        _section(
            'Display',
            ui.input_numeric('res_fdr', 'FDR threshold', value=0.05, min=0.001, max=1, step=0.01),
            ui.input_slider('res_n_labels', 'Label top hits', min=0, max=30, value=10, step=1),
        ),
    )


# ── Look up a gene tab ────────────────────────────────────────────────────────

def gene_summary_sidebar_ui() -> ui.TagList:
    defaults = TAB_DEFAULTS['gs']
    return ui.TagList(
        _section(
            'Gene',
            ui.input_selectize(
                'gs_gene', None,
                choices=[],  # filled server-side in app.py
                multiple=False,
                options={'placeholder': 'Search genes', 'openOnFocus': False},
            ),
        ),
        _section(
            'Display',
            ui.input_numeric('gs_fdr', 'FDR threshold', value=0.05, min=0.001, max=1, step=0.01),
        ),
    )
