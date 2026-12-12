"""Shared plot style: one plotly template, the categorical colors and the
names every tab shows for columns and measures (DESIGN.md, Visual Design
Guidelines)."""

import plotly.graph_objects as go
import plotly.io as pio

from .data import ct_colors

# Noto Sans is the family of the manuscript's figures (notebook_utils.PANEL_RC).
FONT_FAMILY = '"Noto Sans", "DejaVu Sans", sans-serif'

TEXT      = '#1f1f1f'
MUTED     = '#5f5f5f'
AXIS_LINE = '#9e9e9e'
GRID      = '#ececec'

# ── Colors ────────────────────────────────────────────────────────────────────
# Cell types take data/palette.csv. palette.csv has no other categories, so
# the condition colors are the ones the paper's figures use
# (schematic_panels.py and overview_figure.py: cohort_colors, and the
# autoimmune arms' box colors).
HEALTHY_COLOR = '#6b6b6b'
CONDITION_COLORS = {
    'Healthy':              HEALTHY_COLOR,
    'COVID-19':             '#41ab5d',
    'Lupus':                '#2e3270',
    'Rheumatoid Arthritis': '#6f76c4',
    'Other Autoimmune':     '#a6abe0',
}
# The raw disease labels of v_persample, in the same colors.
DISEASE_COLORS = {
    'Healthy': HEALTHY_COLOR, 'COVID': CONDITION_COLORS['COVID-19'],
    'SLE': CONDITION_COLORS['Lupus'], 'RA': CONDITION_COLORS['Rheumatoid Arthritis'],
    'Other_AI': CONDITION_COLORS['Other Autoimmune'],
}
# Each dataset has its own hue. Shades of one cohort color were hard to tell
# apart. A plot usually shows one cohort's datasets (each tab's defaults
# exclude the other cohorts), so the colors within a cohort are the ones
# chosen to stay apart, also under deuteranopia and protanopia (OKLab ΔE×100
# ≥ 12). Across all 14, a few pairs from different cohorts are closer.
DATASET_COLORS = {
    # Healthy
    '1K1K': '#6a3d9a', 'AIDA': '#a6761d', 'CIMA': '#e68fac', 'ImmOfAging': '#1f78b4', 'HIHA': '#882d17',
    # Autoimmune
    'SLE_CLUES': '#e31a1c', 'SLE_Pediatric': '#005f73', 'InflammationAtlas': '#66a61e', 'RA_ALTRA': '#f38400',
    # COVID-19
    'COVID_SC4': '#e7298a', 'COVID_Cambridge': '#283618', 'COVID_COMBAT': '#2e3270',
    'COVID_ZSFG': '#8db600', 'COVID_Pediatric': '#56b4e9',
}
# Categories the paper gives no color (sex, and genes in Burst kinetics (per sample)):
# the paper's other figure colors, in a fixed order.
OTHER_CATEGORY_COLORS = ['#d9822b', '#5c63a2', '#41ab5d', '#2e3270', '#6b6b6b']
SEX_COLORS = {'female': OTHER_CATEGORY_COLORS[0], 'male': OTHER_CATEGORY_COLORS[1],
              'Not recorded': '#9e9e9e'}

# Points whose color_by column was pooled away. Light grey is unlike every
# palette color and every condition color; a legend entry says why.
POOLED_COLOR = '#d0d0d0'


def category_colors(column: str, values) -> dict:
    """Color per value of a categorical column, the same in every tab."""
    values = [str(v) for v in values]
    fixed = {
        'cell_type': ct_colors,
        'condition_group': CONDITION_COLORS,
        'disease': DISEASE_COLORS,
        'Dataset': DATASET_COLORS,
        'sex': SEX_COLORS,
    }.get(column)
    if fixed is not None:
        unknown = [v for v in values if v not in fixed]
        if unknown:
            raise ValueError(f'No color for {column} values {unknown}')
        return {v: fixed[v] for v in values}
    # Genes (Burst kinetics (per sample), at most 5): the fixed list, in sorted order.
    return {v: OTHER_CATEGORY_COLORS[i % len(OTHER_CATEGORY_COLORS)]
            for i, v in enumerate(sorted(values))}


# ── Names ─────────────────────────────────────────────────────────────────────
# What the UI calls each column and measure: in controls, legends, axis titles
# and tooltips alike.
COLUMN_LABELS = {
    'cell_type': 'Cell type',
    'condition_group': 'Condition',
    'disease': 'Disease',
    'Dataset': 'Dataset',
    'sex': 'Sex',
    'gene': 'Gene',
}
METRIC_LABELS = {
    'v':      'Variability (v)',
    'log_b':  'Burst size (log b)',
    'log_k':  'Burst frequency (log k)',
    'log_mu': 'Mean expression (log μ)',
}

# ── Template ──────────────────────────────────────────────────────────────────

pio.templates['atlas'] = go.layout.Template(layout=go.Layout(
    font=dict(family=FONT_FAMILY, size=13, color=TEXT),
    plot_bgcolor='white',
    paper_bgcolor='white',
    # No chart titles: the tab names the view.
    title=dict(text=''),
    # Every tab keeps its legend in one place: right of the plot, at the top.
    legend=dict(x=1.02, y=1, xanchor='left', yanchor='top', bgcolor='rgba(0,0,0,0)',
                font=dict(size=12, color=TEXT), itemsizing='constant'),
    hoverlabel=dict(bgcolor='white', bordercolor=AXIS_LINE,
                    font=dict(family=FONT_FAMILY, size=12, color=TEXT)),
    # automargin grows a margin to fit its tick labels, so long names (cell
    # types, diseases) are never cut off by a figure's own margin setting.
    xaxis=dict(automargin=True, showline=True, linecolor=AXIS_LINE, ticks='outside', tickcolor=AXIS_LINE,
               showgrid=False, zeroline=False, tickfont=dict(color=MUTED),
               title=dict(font=dict(size=15))),
    yaxis=dict(automargin=True, showline=True, linecolor=AXIS_LINE, ticks='outside', tickcolor=AXIS_LINE,
               showgrid=False, zeroline=False, tickfont=dict(color=MUTED),
               title=dict(font=dict(size=15))),
    coloraxis=dict(colorbar=dict(thickness=12, outlinewidth=0)),
))


def apply_plot_theme(fig: go.Figure, *, y_grid: bool = False, x_grid: bool = False) -> go.Figure:
    """Give a figure the app template. Call it last in plot construction.

    Gridlines are light and only where a reader compares values across the
    plot (y_grid / x_grid).
    """
    fig.update_layout(template='atlas', title=None)
    if y_grid:
        fig.update_yaxes(showgrid=True, gridcolor=GRID)
    if x_grid:
        fig.update_xaxes(showgrid=True, gridcolor=GRID)
    return fig
