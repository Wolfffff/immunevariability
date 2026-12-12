# Tab 3: Compare groups plot.
# Entry point: build_tab3_plot()
#
# Two modes:
#   Categorical — box (no points) + Scattergl jitter overlay per color group.
#                 go.Box's built-in boxpoints='all' renders SVG markers, which
#                 bogs down past a few thousand samples; the overlay keeps the
#                 marker layer on WebGL while go.Box handles the statistics.
#   Gene        — Scattergl of gene_x[x_metric] vs gene_y[y_metric], one point
#                 per (SampleID × cell_type).

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from .data import all_cell_types
from .plot_theme import COLUMN_LABELS, METRIC_LABELS, apply_plot_theme, category_colors

_JITTER_SEED = 987


def _hex_to_rgba(hex_color: str, alpha: float) -> str:
    """Convert '#RRGGBB' to 'rgba(R,G,B,alpha)' for use as fillcolor."""
    h = hex_color.lstrip('#')
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f'rgba({r},{g},{b},{alpha})'


def _color_map_for(color_by: str, df: pd.DataFrame) -> dict:
    if color_by in df.columns:
        return category_colors(color_by, df[color_by].astype(str).dropna().unique())
    return {}


def _cat_order(col: str, df: pd.DataFrame) -> list:
    """Ordered category values: palette order for cell_type, else sorted."""
    if col == 'cell_type':
        present = set(df['cell_type'].astype(str).dropna())
        return [ct for ct in all_cell_types if ct in present]
    return sorted(str(v) for v in df[col].astype(str).dropna().unique())


def build_tab3_plot(
    df: pd.DataFrame,
    gene_y: str,
    y_metric: str,
    x_type: str,
    x_cat: str,
    gene_x: str,
    x_metric: str,
    color_by: str,
) -> go.Figure:
    """Build the Tab 3 Compare groups plot.

    Two modes controlled by x_type:
      'Categorical' — boxplot with jittered points, x_cat is the grouping column.
      'Gene'        — scatter of gene_x[x_metric] vs gene_y[y_metric].
    """
    if df.empty:
        return go.Figure()

    y_label = METRIC_LABELS.get(y_metric, y_metric)

    if x_type == 'Gene':
        return _build_gene_scatter(df, gene_y, y_metric, y_label, gene_x, x_metric, color_by)
    else:
        return _build_cat_boxplot(df, gene_y, y_metric, y_label, x_cat, color_by)


# ── Categorical mode ──────────────────────────────────────────────────────────

def _build_cat_boxplot(
    df: pd.DataFrame,
    gene_y: str,
    y_metric: str,
    y_label: str,
    x_cat: str,
    color_by: str,
) -> go.Figure:
    plot_df = df[df['gene'] == gene_y].copy()
    if plot_df.empty:
        return go.Figure()

    x_label = COLUMN_LABELS[x_cat]
    color_map = _color_map_for(color_by, plot_df)
    x_order = _cat_order(x_cat, plot_df)
    color_order = _cat_order(color_by, plot_df)

    # go.Box draws the statistics; Scattergl draws the jittered points on a
    # numeric x-axis. Both traces use numeric positions (tickvals/ticktext
    # supply category labels) so the axis isn't forced into SVG-categorical
    # mode, which would break Scattergl jitter.
    fig = go.Figure()

    x_index = {v: i for i, v in enumerate(x_order)}
    n_colors = max(len(color_order), 1)
    # Reproduce go.Box's boxmode='group' dodge manually on the numeric axis:
    # each category's 0.8-wide slot is split evenly between the color groups.
    dodge_step = 0.8 / n_colors if n_colors > 1 else 0.0
    # A box fills 80% of its slot, so neighbouring boxes never touch. With one
    # color group there is no dodge and the box is 0.5 wide.
    box_width = dodge_step * 0.8 if n_colors > 1 else 0.5

    rng = np.random.default_rng(_JITTER_SEED)

    for ci, color_val in enumerate(color_order):
        subset = plot_df[plot_df[color_by].astype(str) == str(color_val)]
        if subset.empty:
            continue
        color = color_map[str(color_val)]
        subset_x_str = subset[x_cat].astype(str)
        subset_x_idx = np.array([x_index.get(v, -1) for v in subset_x_str], dtype='float32')
        base_offset = -0.4 + dodge_step * (ci + 0.5) if n_colors > 1 else 0.0
        y_vals = subset[y_metric].to_numpy(dtype='float32')

        # Statistics-only box — no points. Centered at the dodge offset so
        # multiple colors at the same category sit side by side.
        fig.add_trace(go.Box(
            x=subset_x_idx + base_offset,
            y=y_vals,
            name=str(color_val),
            legendgroup=str(color_val),
            marker=dict(color=color),
            line=dict(color=color, width=1.5),
            fillcolor=_hex_to_rgba(color, 0.15),
            boxpoints=False,
            width=box_width,
            hoverinfo='skip',
        ))

        # Jittered points. Only the points carry hover; Box is hoverinfo='skip'.
        # Points stay inside their own box (half-width = box_width / 2).
        jitter_range = box_width * 0.4
        jitter = rng.uniform(-jitter_range, jitter_range, size=len(subset))

        fig.add_trace(go.Scattergl(
            x=subset_x_idx + base_offset + jitter,
            y=y_vals,
            mode='markers',
            marker=dict(color=color, size=4, opacity=0.6),
            customdata=np.column_stack([
                subset_x_str.to_numpy(dtype=object),
                np.round(y_vals, 3),
            ]),
            hovertemplate=(
                f'<b>{gene_y}</b><br>'
                f'{COLUMN_LABELS[color_by]}: {color_val}<br>'
                f'{x_label}: %{{customdata[0]}}<br>'
                f'{y_label}: %{{customdata[1]:.3g}}'
                '<extra></extra>'
            ),
            name=str(color_val),
            legendgroup=str(color_val),
            showlegend=False,
        ))

    fig.update_layout(
        xaxis_title=x_label,
        # No chart title, so the gene goes into the axis title.
        yaxis_title=f'{gene_y}: {y_label}',
        legend=dict(tracegroupgap=0),
        margin=dict(l=60, r=20, t=20, b=80),
        uirevision='tab3',
        # The dodge above is done by hand on a numeric axis. In plotly's default
        # 'group' mode it would offset every Box trace a second time, so the
        # boxes would no longer sit on their points.
        boxmode='overlay',
    )
    fig.update_xaxes(
        tickmode='array',
        tickvals=list(range(len(x_order))),
        ticktext=[str(v) for v in x_order],
        range=[-0.6, len(x_order) - 0.4],
    )
    apply_plot_theme(fig, y_grid=True)
    return fig


# ── Gene scatter mode ─────────────────────────────────────────────────────────

def _build_gene_scatter(
    df: pd.DataFrame,
    gene_y: str,
    y_metric: str,
    y_label: str,
    gene_x: str,
    x_metric: str,
    color_by: str,
) -> go.Figure:
    """Scatter of gene_x[x_metric] vs gene_y[y_metric], one point per (SampleID × cell_type)."""
    meta_cols = ['SampleID', 'cell_type', 'Dataset', 'condition_group', 'sex']

    x_df = df[df['gene'] == gene_x][[*meta_cols, x_metric]].rename(columns={x_metric: '_x_val'})
    y_df = df[df['gene'] == gene_y][['SampleID', 'cell_type', y_metric]].rename(columns={y_metric: '_y_val'})

    plot_df = x_df.merge(y_df, on=['SampleID', 'cell_type'], how='inner')
    if plot_df.empty:
        return go.Figure()

    x_label = METRIC_LABELS.get(x_metric, x_metric)
    color_map = _color_map_for(color_by, plot_df)
    color_order = _cat_order(color_by, plot_df)

    fig = go.Figure()

    def _customdata(sub: pd.DataFrame) -> np.ndarray:
        return np.column_stack([
            sub['SampleID'].to_numpy(dtype=object),
            sub['cell_type'].astype(str).to_numpy(dtype=object),
            sub['Dataset'].astype(str).to_numpy(dtype=object),
            np.round(sub['_x_val'].to_numpy(dtype='float32'), 3),
            np.round(sub['_y_val'].to_numpy(dtype='float32'), 3),
        ])

    hover = (
        f'<b>Sample %{{customdata[0]}}</b><br>'
        f'Cell type: %{{customdata[1]}}<br>'
        f'Dataset: %{{customdata[2]}}<br>'
        f'{gene_x}, {x_label}: %{{customdata[3]:.3g}}<br>'
        f'{gene_y}, {y_label}: %{{customdata[4]:.3g}}'
        '<extra></extra>'
    )

    if color_by not in plot_df.columns:
        raise ValueError(f'Gene scatter has no {color_by} column to color by')
    else:
        for color_val in color_order:
            subset = plot_df[plot_df[color_by].astype(str) == str(color_val)]
            if subset.empty:
                continue
            color = color_map[str(color_val)]
            fig.add_trace(go.Scattergl(
                x=subset['_x_val'].to_numpy(dtype='float32'),
                y=subset['_y_val'].to_numpy(dtype='float32'),
                mode='markers',
                name=str(color_val),
                marker=dict(color=color, size=4, opacity=0.5),
                customdata=_customdata(subset),
                hovertemplate=hover,
            ))

    fig.update_layout(
        xaxis_title=f'{gene_x}: {x_label}',
        yaxis_title=f'{gene_y}: {y_label}',
        legend=dict(tracegroupgap=0),
        margin=dict(l=60, r=20, t=20, b=60),
        uirevision='tab3',
    )
    apply_plot_theme(fig)
    return fig
