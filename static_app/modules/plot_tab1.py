# Tab 1: Burst kinetics (per gene) scatter plot.
# Entry point: build_tab1_scatter().

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from .data import all_cell_types
from .plot_theme import (
    COLUMN_LABELS, METRIC_LABELS, POOLED_COLOR, apply_plot_theme, category_colors,
)

# Scatter markers render through WebGL (go.Scattergl). SVG (go.Scatter) falls
# over around 10k points; Tab-1 split views and Tab-2 per-sample views easily
# exceed that. Legend-only traces stay as go.Scatter so their zero-point
# entries still draw correctly.

# Beyond this point count, rendering time grows faster than the plot conveys
# extra information. A fixed random subsample keeps interaction snappy. The
# seed is fixed so the plot is stable across re-renders triggered by unrelated
# controls (point size, density contours, etc.).
MAX_PLOT_POINTS = 80_000
SHUFFLE_SEED = 12345

# Point opacity follows the number of points drawn: opaque when few points
# cannot hide each other, fainter when many overlap. At OPACITY_FULL_AT points
# or fewer the opacity is OPACITY_MAX; above that it falls as
# sqrt(OPACITY_FULL_AT / n), down to OPACITY_MIN, so dense regions still read
# as dense without the sparse ones fading out.
OPACITY_FULL_AT = 2_000
OPACITY_MAX = 0.9
OPACITY_MIN = 0.25
# With highlighted genes, the other points are drawn at this fraction of their
# opacity (but at least BACKGROUND_OPACITY_MIN), so the highlights stand out.
BACKGROUND_OPACITY_FRACTION = 0.4
BACKGROUND_OPACITY_MIN = 0.12


# Point size (px) follows the same count, more gently (fourth root), so a
# sparse plot gets points big enough to see and hover, and a dense one gets
# points small enough not to merge into a blob.
SIZE_MAX = 7.0
SIZE_MIN = 2.5
# Highlighted genes are drawn this much larger than the other points.
HIGHLIGHT_SIZE_FACTOR = 1.8
# Space added beyond the data on each side of both axes, as a fraction of the span.
AXIS_PAD_FRACTION = 0.03


# The rule above, for the browser: www/auto_markers.js applies it again to
# the points inside the view after each zoom or pan, so a zoomed-in region
# gets the size and opacity of a plot with that few points.
AUTO_MARKER_RULE = dict(
    full_at=OPACITY_FULL_AT, opacity_max=OPACITY_MAX, opacity_min=OPACITY_MIN,
    size_max=SIZE_MAX, size_min=SIZE_MIN, highlight_factor=HIGHLIGHT_SIZE_FACTOR,
    background_fraction=BACKGROUND_OPACITY_FRACTION, background_min=BACKGROUND_OPACITY_MIN,
)


def point_size_for(n_points: int) -> float:
    """Marker size in px for a scatter of n_points."""
    if n_points <= OPACITY_FULL_AT:
        return SIZE_MAX
    return float(np.clip(SIZE_MAX * (OPACITY_FULL_AT / n_points) ** 0.25, SIZE_MIN, SIZE_MAX))


def point_opacity(n_points: int) -> float:
    """Marker opacity for a scatter of n_points."""
    if n_points <= OPACITY_FULL_AT:
        return OPACITY_MAX
    return float(np.clip(OPACITY_MAX * np.sqrt(OPACITY_FULL_AT / n_points), OPACITY_MIN, OPACITY_MAX))

# What pooled the color_by column away, for the legend note on grey points.
_POOLED_BY = {
    'cell_type': 'Cell types pooled: tick "Split by cell type" to color them',
    'Dataset': 'Datasets pooled: tick "Split by dataset" to color them',
}


# ── Data preparation ──────────────────────────────────────────────────────────

def _prepare_plot_df(df: pd.DataFrame, split_by_ct: bool, split_by_ds: bool) -> pd.DataFrame:
    """Prepare a v_summary slice for plotting.

    split_by_ct=True  → keep cell types separate (one point per cell type)
    split_by_ct=False → collapse cell types by taking the median of their medians
    split_by_ds=True  → keep datasets separate (one point per dataset)
    split_by_ds=False → collapse datasets by taking the median
    """
    # When both are True, v_summary already has exactly one row per
    # (gene × cell_type × Dataset × disease) — just rename.
    if split_by_ct and split_by_ds:
        return df.rename(columns={
            'median_v':      'v',
            'median_log_b':  'log_b',
            'median_log_k':  'log_k',
            'median_log_mu': 'log_mu',
        })

    group_cols = ['gene']
    if split_by_ct:
        group_cols.append('cell_type')
    if split_by_ds:
        group_cols.append('Dataset')
    group_cols += ['disease', 'condition_group']

    # observed=True drops unused category combinations; essential after the
    # upstream filter, otherwise pandas iterates the full cartesian product.
    return (
        df.groupby(group_cols, sort=False, observed=True)
        .agg(
            v=('median_v', 'median'),
            log_b=('median_log_b', 'median'),
            log_k=('median_log_k', 'median'),
            log_mu=('median_log_mu', 'median'),
            n_samples=('n_samples', 'sum'),
        )
        .reset_index()
    )


# ── Hover helpers ─────────────────────────────────────────────────────────────

def _build_hover_payload(df: pd.DataFrame, is_sample: bool):
    """Build (customdata, hovertemplate) using only fields that vary.

    Returns a 2-D numpy array with exactly the columns referenced by the
    template. Dynamic field selection keeps the payload sent to the browser
    small — the Tab-1 split view otherwise ships 8 strings/floats per point.
    Names come first, then values, rounded to 3 significant digits.
    """
    n = len(df)
    fields: list[tuple[str, np.ndarray]] = []

    # Always include the gene header; always include v and log_mu in the body.
    fields.append(('<b>%s</b>', df['gene'].to_numpy(dtype=object)))

    if is_sample and 'SampleID' in df.columns:
        fields.append(('Sample: %s', df['SampleID'].to_numpy(dtype=object)))

    for col in ('cell_type', 'Dataset', 'condition_group'):
        if col in df.columns and df[col].nunique() > 1:
            fields.append((f'{COLUMN_LABELS[col]}: %s', df[col].astype(str).to_numpy(dtype=object)))

    # Rounded in float64: customdata is an object array, which the JSON holds
    # as text, and a rounded float32 prints as 2.6489999294281006, not 2.649.
    fields.append((f'{METRIC_LABELS["v"]}: %s:.3g', np.round(df['v'].to_numpy(dtype='float64'), 3)))
    fields.append((f'{METRIC_LABELS["log_mu"]}: %s:.3g', np.round(df['log_mu'].to_numpy(dtype='float64'), 3)))

    if not is_sample and 'n_samples' in df.columns:
        fields.append(('Samples: %s', df['n_samples'].to_numpy()))

    if n == 0:
        return None, '<extra></extra>'

    # np.column_stack is ~100× faster than list(zip(*cols)) for this size.
    customdata = np.column_stack([col for _, col in fields])

    template_lines = [
        label.replace('%s:.3g', f'%{{customdata[{i}]:.3g}}').replace('%s', f'%{{customdata[{i}]}}')
        for i, (label, _) in enumerate(fields)
    ]
    hovertemplate = '<br>'.join(template_lines) + '<extra></extra>'
    return customdata, hovertemplate


# ── Trace builders ────────────────────────────────────────────────────────────

def _stepped_colorscale(colors: list) -> list:
    """A colorscale that maps code i (with cmin=-0.5, cmax=n-0.5) to colors[i]."""
    n = len(colors)
    scale = []
    for i, color in enumerate(colors):
        scale += [[i / n, color], [(i + 1) / n, color]]
    return scale


def _scatter_traces(
    df: pd.DataFrame,
    x_col: str,
    y_col: str,
    color_by: str,
    size: float,
    alpha: float,
    customdata,
    hovertemplate: str,
    showlegend: bool = True,
    stroke: bool = False,
    role: str = 'points',
) -> list:
    """Return a list of traces for one data layer (bg or fg).

    `role` goes into each data trace's meta, so www/auto_markers.js knows how
    to size and fade it after a zoom: 'points' (no highlight), 'background'
    (the points behind highlighted genes) or 'highlight'.

    The visible data trace is go.Scattergl (WebGL); legend dummy traces are
    go.Scatter so the empty y=[None] markers render correctly.
    """
    if df.empty:
        return []

    marker_line = dict(color='black', width=1.2) if stroke else dict(width=0)
    x_vals = df[x_col].to_numpy(dtype='float32')
    y_vals = df[y_col].to_numpy(dtype='float32')
    is_continuous = color_by in ('v', 'log_mu')

    if is_continuous:
        col = df[color_by] if color_by in df.columns else None
        color_vals = col.to_numpy(dtype='float32') if col is not None else None
        cmin = float(np.quantile(color_vals, 0.03)) if color_vals is not None else None
        cmax = float(np.quantile(color_vals, 0.97)) if color_vals is not None else None
        return [go.Scattergl(
            x=x_vals, y=y_vals,
            mode='markers',
            marker=dict(
                color=color_vals,
                colorscale='Viridis',
                cmin=cmin,
                cmax=cmax,
                showscale=showlegend,
                size=size,
                opacity=alpha,
                line=marker_line,
                colorbar=dict(
                    title=dict(text=METRIC_LABELS[color_by], side='right'),
                    thickness=14,
                    len=0.6,
                ),
            ),
            customdata=customdata,
            hovertemplate=hovertemplate,
            meta=role,
            showlegend=False,
            name='',
        )]

    # ── Categorical coloring ──────────────────────────────────────────────────
    if color_by in df.columns:
        group_col = color_by
        unique_vals = df[group_col].astype(str).dropna().unique().tolist()
        color_map = category_colors(group_col, unique_vals)
        if group_col == 'cell_type':
            order = ([ct for ct in all_cell_types if ct in set(unique_vals)]
                     + sorted(set(unique_vals) - set(all_cell_types)))
        else:
            order = sorted(unique_vals)
    else:
        # color_by column pooled away (e.g. cell_type when split_by_ct is off):
        # uniform light grey, with a legend entry that says why.
        traces = [go.Scattergl(
            x=x_vals, y=y_vals,
            mode='markers',
            marker=dict(color=POOLED_COLOR, size=size, opacity=alpha, line=marker_line),
            customdata=customdata,
            hovertemplate=hovertemplate,
            meta=role,
            showlegend=False,
            name='',
        )]
        if showlegend:
            traces.append(go.Scatter(
                x=[None], y=[None], mode='markers',
                marker=dict(color=POOLED_COLOR, size=SIZE_MAX),
                name=_POOLED_BY.get(color_by, f'{COLUMN_LABELS.get(color_by, color_by)} pooled'),
                showlegend=True,
            ))
        return traces

    # Single data trace with per-point colors so the shuffled row order in
    # build_tab1_scatter actually controls z-order. Per-category traces would
    # re-group the shuffled data and always render the last category on top.
    # Colors go as integer codes on a stepped colorscale, not one color string
    # per point: plotly validated 80k strings one by one (about 3 s per
    # render), and a numeric array also travels to the browser as compact binary.
    codes = pd.Categorical(df[group_col].astype(str), categories=order).codes
    traces = [go.Scattergl(
        x=x_vals, y=y_vals,
        mode='markers',
        marker=dict(color=codes.astype('float32'), colorscale=_stepped_colorscale([color_map[v] for v in order]),
                    cmin=-0.5, cmax=len(order) - 0.5, showscale=False,
                    size=size, opacity=alpha, line=marker_line),
        customdata=customdata,
        hovertemplate=hovertemplate,
        meta=role,
        showlegend=False,
        name='',
    )]

    # Invisible dummy traces drive the legend so it still lists all categories.
    # Kept as go.Scatter because go.Scattergl doesn't render empty legend rows.
    if showlegend:
        for val in order:
            traces.append(go.Scatter(
                x=[None], y=[None],
                mode='markers',
                # Full size and opacity: a key as small and faint as the points is hard to read.
                marker=dict(color=color_map[str(val)], size=SIZE_MAX),
                name=str(val),
                legendgroup=str(val),
                showlegend=True,
            ))
    return traces


# ── Main entry point ──────────────────────────────────────────────────────────

def build_tab1_scatter(
    df: pd.DataFrame,
    color_by: str,
    split_by_ct: bool,
    split_by_ds: bool,
    axis_space: str,
    genes: list,
    show_density: bool,
) -> go.Figure:
    """Build the Tab 1 Burst kinetics (per gene) scatter plot.

    df: filtered v_summary slice (Tab 1) or filtered v_persample with derived
        v/log_mu columns (Tab 2 per-sample mode, detected by 'SampleID' in columns).

    Each (gene × cell_type × Dataset × disease) row in v_summary is one point;
    no further aggregation across datasets is performed. If split_by_ct is False,
    cell types are collapsed within each (gene × Dataset × disease) group.

    Returns an empty figure if df is empty.
    """
    is_sample = 'SampleID' in df.columns

    if is_sample:
        plot_df = df
        # Per-sample: optionally collapse across cell types by taking the median
        # of log_b/log_k per (SampleID × gene × Dataset × condition_group). v and
        # log_mu are recomputed so the b = k diagonal still reflects the medians.
        if not split_by_ct and 'cell_type' in plot_df.columns:
            group_cols = [c for c in ('SampleID', 'gene', 'Dataset', 'condition_group', 'disease', 'sex')
                          if c in plot_df.columns]
            plot_df = (
                plot_df.groupby(group_cols, sort=False, observed=True)
                .agg(log_b=('log_b', 'median'), log_k=('log_k', 'median'))
                .reset_index()
            )
            plot_df['v'] = plot_df['log_b'] - plot_df['log_k']
            plot_df['log_mu'] = plot_df['log_b'] + plot_df['log_k']
    else:
        plot_df = _prepare_plot_df(df, split_by_ct, split_by_ds)

    if plot_df.empty:
        return go.Figure()

    has_highlight = bool(genes)

    # Cap total point count so the browser doesn't lock up on the all-datasets,
    # both-splits view (up to 500k rows). Highlighted genes are never dropped;
    # they're plotted on top of a capped background.
    if has_highlight:
        highlight_mask = plot_df['gene'].isin(genes)
        fg_df = plot_df[highlight_mask]
        bg_pool = plot_df[~highlight_mask]
    else:
        fg_df = plot_df.iloc[0:0]
        bg_pool = plot_df

    if len(bg_pool) > MAX_PLOT_POINTS:
        bg_pool = bg_pool.sample(n=MAX_PLOT_POINTS, random_state=SHUFFLE_SEED)

    # Shuffle so categories overlap randomly rather than the last one covering
    # the others. Seed is fixed so z-order is stable across re-renders.
    bg_df = bg_pool.sample(frac=1, random_state=SHUFFLE_SEED).reset_index(drop=True)
    fg_df = fg_df.reset_index(drop=True)

    # Burst space: show actual b and k (exp of the log values) on log-scaled axes.
    # This gives interpretable tick labels (e.g. 0.1, 1, 10) while preserving the
    # geometry — the b = k diagonal (v = 0) remains at exactly 45° with equal axes.
    if axis_space == 'burst':
        for sub in (bg_df, fg_df):
            if not sub.empty:
                sub['_plot_x'] = np.exp(sub['log_b'].to_numpy(dtype='float32'))
                sub['_plot_y'] = np.exp(sub['log_k'].to_numpy(dtype='float32'))
        x_col, y_col = '_plot_x', '_plot_y'
        x_label, y_label = 'Burst size (b)', 'Burst frequency (k)'
        use_log_axes = True
    else:
        for sub in (bg_df, fg_df):
            if not sub.empty:
                sub['_plot_x'] = sub['log_mu']
                sub['_plot_y'] = sub['v']
        x_col, y_col = '_plot_x', '_plot_y'
        x_label, y_label = METRIC_LABELS['log_mu'], METRIC_LABELS['v']
        use_log_axes = False

    bg_customdata, hovertemplate = _build_hover_payload(bg_df, is_sample)
    fg_customdata, _              = _build_hover_payload(fg_df, is_sample)

    n_points = len(bg_df) + len(fg_df)
    point_alpha = point_opacity(n_points)
    point_size = point_size_for(n_points)
    if has_highlight:
        bg_alpha = max(point_alpha * BACKGROUND_OPACITY_FRACTION, BACKGROUND_OPACITY_MIN)
        # Highlighted genes are few, so they are drawn near opaque.
        fg_alpha = OPACITY_MAX
    else:
        bg_alpha = point_alpha

    fig = go.Figure()

    for trace in _scatter_traces(
        bg_df, x_col, y_col, color_by, point_size, bg_alpha,
        bg_customdata, hovertemplate, showlegend=True,
        role='background' if has_highlight else 'points',
    ):
        fig.add_trace(trace)

    if has_highlight and not fg_df.empty:
        for trace in _scatter_traces(
            fg_df, x_col, y_col, color_by, point_size * HIGHLIGHT_SIZE_FACTOR, fg_alpha,
            fg_customdata, hovertemplate, showlegend=False, stroke=True, role='highlight',
        ):
            fig.add_trace(trace)

    if show_density:
        # Histogram2dContour uses its own (SVG) renderer; it's already cheap
        # compared to the per-point marker rendering that now runs on WebGL.
        fig.add_trace(go.Histogram2dContour(
            x=bg_df[x_col].to_numpy(dtype='float32'),
            y=bg_df[y_col].to_numpy(dtype='float32'),
            colorscale='Greys',
            showscale=False,
            opacity=0.5,
            contours_coloring='lines',
            line_width=1,
            hoverinfo='skip',
            showlegend=False,
            name='density',
        ))

    fig.update_layout(
        xaxis_title=x_label,
        yaxis_title=y_label,
        legend=dict(tracegroupgap=0),
        margin=dict(l=60, r=20, t=20, b=60),
        # Preserve zoom/pan state across reactive updates.
        uirevision='tab1',
        # The size and opacity rule, for www/auto_markers.js to apply again
        # to the points in view after a zoom.
        meta=dict(auto_markers=AUTO_MARKER_RULE),
    )
    # Equal axes: both axes span the same length (the longer of the two data
    # spans, padded) at the same scale, so the b = k diagonal (v = 0) runs at
    # 45° and the plot area is square (constrain='domain'). Each axis is
    # centred on its own data: one range shared by both axes left a large
    # empty band when b and k sit far apart.
    centers, half_span = [], 0.0
    for col in (x_col, y_col):
        values = np.concatenate([sub[col].to_numpy(dtype='float64')
                                 for sub in (bg_df, fg_df) if not sub.empty])
        values = values[np.isfinite(values) & ((values > 0) if use_log_axes else True)]
        if use_log_axes:
            values = np.log10(values)  # plotly gives a log axis's range in log10 units
        low, high = float(values.min()), float(values.max())
        centers.append((low + high) / 2)
        half_span = max(half_span, (high - low) / 2)
    half_span = max(half_span, 1e-9) * (1 + 2 * AXIS_PAD_FRACTION)
    x_range, y_range = ([center - half_span, center + half_span] for center in centers)
    axis_type = 'log' if use_log_axes else 'linear'
    fig.update_xaxes(mirror=True, type=axis_type, range=x_range, constrain='domain')
    fig.update_yaxes(mirror=True, type=axis_type, range=y_range, constrain='domain',
                     scaleanchor='x', scaleratio=1)

    apply_plot_theme(fig)
    return fig
