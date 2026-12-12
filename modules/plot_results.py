# Browse an analysis and Look up a gene plots. Each builder returns (figure, caption):
# the caption is the one plain line app.py shows above the plot (the plots
# carry no title, DESIGN.md). When there is nothing to draw, the figure is
# None and the caption says why and what to do.
#
#   build_volcano      — one analysis: change in v against significance
#   build_ranking      — the healthy ranking against mean expression
#   build_comparison   — one analysis against another, gene by gene
#   build_gene_heatmap — one gene: change in v per disease and cell type
#
# Each point's `customdata` row starts with its gene, so a click on a point
# opens that gene (plotly_ui's click_input). The hover text is a
# hovertemplate over that customdata, not a string per point: per-point
# strings made the 6,881-gene ranking 1.3 MB of JSON per redraw.

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from scipy.stats import spearmanr

from .data import all_cell_types, ct_colors
from .plot_theme import MUTED, TEXT, apply_plot_theme
from .results_data import DISEASES, HEALTHY, SHARED_CONTROL_ANALYSES, TABLE_LINK_FDR, value_label
from .site import text

# Direction colors of the paper's own scatter of the healthy ranking (04).
UP_COLOR = '#b40426'      # more variable with the condition
DOWN_COLOR = '#3b4cc0'    # less variable with the condition
NS_COLOR = '#c8c8c8'      # not significant
RING_COLOR = TEXT         # highlights are size and stroke, not a new color

P_AXIS_LABEL = 'Significance (−log10 p)'

# The smallest p the axis shows. No table p-value is this small, but a 0 would
# give an infinite -log10(p).
P_FLOOR = 1e-300
# Heatmap stars turn white where |Δv| exceeds this fraction of the color
# range, which is where RdBu_r becomes too dark for dark text.
STAR_WHITE_ABOVE = 0.6


def _effect_hover(df: pd.DataFrame, value_name: str) -> tuple[list[str], str]:
    """customdata columns and the hovertemplate that reads them."""
    columns = ['gene', 'cell', 'pval', 'fdr']
    template = (f'<b>%{{customdata[0]}}</b><br>%{{customdata[1]}}<br>{value_name}: %{{x:.3g}}'
                '<br>p: %{customdata[2]:.2g}<br>FDR: %{customdata[3]:.2g}')
    if df['n_datasets'].notna().any():
        columns += ['n_datasets', 'n_cases', 'n_controls']
        template += ('<br>Datasets: %{customdata[4]}<br>Cases: %{customdata[5]}'
                     '<br>Controls: %{customdata[6]}')
    return columns, template + '<extra></extra>'


def _customdata(df: pd.DataFrame, columns: list[str]) -> list[list]:
    out = df[columns].copy()
    for col in out.select_dtypes('float').columns:
        if col.startswith('n_'):
            out[col] = out[col].astype('Int64')
    return out.astype(object).where(out.notna(), None).to_numpy().tolist()


def _points(df: pd.DataFrame, x: str, y: str) -> dict:
    # Four decimals is finer than any axis shows, and halves the JSON.
    return dict(x=df[x].round(4).to_numpy(), y=df[y].round(4).to_numpy())


def _overlay_traces(fig, df, x, y, highlight_genes, highlight_label, your_genes,
                    columns, template):
    """Small rings around the gene set's genes; larger, labelled rings around
    the genes the reader typed (your_genes)."""
    if highlight_genes:
        hit = df[df['gene'].isin(highlight_genes)]
        fig.add_trace(go.Scattergl(
            **_points(hit, x, y), mode='markers',
            marker=dict(size=10, color='rgba(0,0,0,0)', line=dict(color=RING_COLOR, width=1.5)),
            name=f'{highlight_label} ({hit["gene"].nunique()} of {len(highlight_genes)} genes)',
            customdata=_customdata(hit, columns), hovertemplate=template,
        ))
    if your_genes:
        sel = df[df['gene'].isin(your_genes)]
        if len(sel):
            fig.add_trace(go.Scatter(
                **_points(sel, x, y), mode='markers+text',
                marker=dict(size=16, color='rgba(0,0,0,0)', line=dict(color=RING_COLOR, width=3)),
                text=sel['gene'].tolist(), textposition='top center',
                textfont=dict(size=12, color=TEXT), name='Your genes',
                customdata=_customdata(sel, columns), hovertemplate=template,
            ))


# The captions and messages (site.toml, [analysis] and [gene]).
_CAPTIONS = {key: text(f'analysis.{key}') for key in (
    'all_cell_types', 'no_results', 'volcano', 'ranking', 'ranking_highlight', 'same_analysis',
    'too_few_shared', 'comparison', 'shared_controls', 'knockdowns', 'no_links', 'links',
    'links_table_cutoff')}
_CAPTIONS.update({key: text(f'gene.{key}') for key in ('heatmap_caption', 'no_disease_result')})
MIN_SHARED_GENES = 3   # fewer points than this make no comparison


def _where(cell_type: str) -> str:
    return _CAPTIONS['all_cell_types'] if cell_type == 'All' else cell_type


def build_volcano(
    df: pd.DataFrame, analysis: str, cell_type: str, fdr_threshold: float, n_labels: int,
    highlight_genes: frozenset, highlight_label: str, your_genes: list,
) -> tuple[go.Figure | None, str]:
    if df.empty:
        return None, _CAPTIONS['no_results'].format(analysis=analysis, where=_where(cell_type))
    df = df.reset_index(drop=True).copy()
    df['neg_log10_p'] = -np.log10(df['pval'].clip(lower=P_FLOOR))
    df['cell'] = df['cell_type'].fillna('All cell types').astype(str)
    value_name = value_label(analysis)
    columns, template = _effect_hover(df, value_name)
    significant = df['fdr'] < fdr_threshold

    fig = go.Figure()
    per_cell_type = df['cell_type'].notna().all() and df['cell_type'].nunique() > 1
    if per_cell_type:
        # Every cell type at once: color is the cell type, and the significant
        # rows are opaque so they stand out from the rest.
        for ct in [c for c in all_cell_types if c in set(df['cell_type'])]:
            part = df[df['cell_type'] == ct]
            fig.add_trace(go.Scattergl(
                **_points(part, 'beta', 'neg_log10_p'), mode='markers', name=ct,
                marker=dict(size=6, color=ct_colors[ct],
                            opacity=np.where(part['fdr'] < fdr_threshold, 0.95, 0.35)),
                customdata=_customdata(part, columns), hovertemplate=template,
            ))
    else:
        groups = [
            ('Not significant', ~significant, NS_COLOR),
            ('More variable', significant & (df['beta'] > 0), UP_COLOR),
            ('Less variable', significant & (df['beta'] < 0), DOWN_COLOR),
        ]
        for name, mask, color in groups:
            part = df[mask]
            fig.add_trace(go.Scattergl(
                **_points(part, 'beta', 'neg_log10_p'), mode='markers', name=f'{name} ({len(part):,})',
                marker=dict(size=6, color=color, opacity=0.8),
                customdata=_customdata(part, columns), hovertemplate=template,
            ))

    _overlay_traces(fig, df, 'beta', 'neg_log10_p', highlight_genes, highlight_label,
                    your_genes, columns, template)

    # Label the most significant rows that pass the threshold.
    top = df[significant].nsmallest(n_labels, 'pval')
    for _, row in top.iterrows():
        if row['gene'] in your_genes:
            continue  # already labelled by its own marker
        fig.add_annotation(
            x=row['beta'], y=row['neg_log10_p'], text=row['gene'], showarrow=True,
            arrowhead=0, arrowwidth=0.8, arrowcolor=MUTED, ax=18 if row['beta'] >= 0 else -18,
            ay=-14, font=dict(size=11, color=TEXT),
        )

    # The FDR threshold as a p-value line: BH is monotone in p, so the line
    # sits at the largest p among the significant rows.
    if significant.any():
        p_line = -np.log10(max(df.loc[significant, 'pval'].max(), P_FLOOR))
        fig.add_hline(y=p_line, line=dict(color=MUTED, width=1, dash='dot'),
                      annotation_text=f'FDR {fdr_threshold:g}', annotation_position='top left',
                      annotation_font=dict(size=11, color=MUTED))
    fig.add_vline(x=0, line=dict(color=MUTED, width=1))

    fig.update_xaxes(title=value_name)
    fig.update_yaxes(title=P_AXIS_LABEL, rangemode='tozero')
    fig.update_layout(margin=dict(l=60, r=20, t=20, b=50), uirevision=analysis)

    n_up = int((significant & (df['beta'] > 0)).sum())
    n_down = int((significant & (df['beta'] < 0)).sum())
    caption = _CAPTIONS['volcano'].format(analysis=analysis, where=_where(cell_type), tested=f'{len(df):,}',
                                      up=f'{n_up:,}', down=f'{n_down:,}', fdr=f'{fdr_threshold:g}')
    return apply_plot_theme(fig, y_grid=True), caption


# The healthy ranking plot follows the paper's Figure 2 panel
# (04_healthy_variability.py, healthy_v_genes.pdf): mean rank against the SD
# of the rank, SD on an inverted log axis so the most consistent genes sit on
# top, and at each end of the ranking the genes no more extreme gene beats on
# consistency, labelled in the end's color. 04 also labels the genes its
# Results text names; that list is not in Table S2, so the app does not.
RANKING_END_FRACTION = 0.05   # 04's end_frac


def _consistency_front(end_genes: pd.DataFrame, extremity: pd.Series) -> pd.DataFrame:
    """04's _consistency_front: walking from the most extreme gene inward, keep
    each gene whose SD is below that of every more extreme gene."""
    ordered = end_genes.assign(extremity=extremity).sort_values('extremity', ascending=False)
    lowest_sd_so_far = ordered['std_rank'].cummin().shift(fill_value=np.inf)
    return ordered[ordered['std_rank'] < lowest_sd_so_far]


def build_ranking(
    df: pd.DataFrame, highlight_genes: frozenset, highlight_label: str, your_genes: list,
) -> tuple[go.Figure, str]:
    df = df.reset_index(drop=True)
    columns = ['gene', 'median_log_mu', 'n']
    template = ('<b>%{customdata[0]}</b><br>Mean rank: %{x:.3g}<br>SD of rank: %{y:.3g}'
                '<br>Mean expression (log μ): %{customdata[1]:.3g}'
                '<br>Ranks behind it: %{customdata[2]:,}<extra></extra>')

    fig = go.Figure(go.Scattergl(
        **_points(df, 'avg_rank', 'std_rank'), mode='markers', name=f'All genes ({len(df):,})',
        marker=dict(size=4, color=NS_COLOR, opacity=0.8),
        customdata=_customdata(df, columns), hovertemplate=template,
    ))

    n_end = round(RANKING_END_FRACTION * len(df))
    low_end = df.nsmallest(n_end, 'avg_rank')
    high_end = df.nlargest(n_end, 'avg_rank')
    ends = [
        ('Least variable, most consistent', _consistency_front(low_end, -low_end['avg_rank']),
         DOWN_COLOR, 40),
        ('Most variable, most consistent', _consistency_front(high_end, high_end['avg_rank']),
         UP_COLOR, -40),
    ]
    for name, front, color, label_dx in ends:
        fig.add_trace(go.Scatter(
            **_points(front, 'avg_rank', 'std_rank'), mode='markers', name=name,
            marker=dict(size=7, color=color),
            customdata=_customdata(front, columns), hovertemplate=template,
        ))
        for row in front.itertuples():
            if row.gene in your_genes:
                continue  # labelled by its own ring
            fig.add_annotation(
                x=row.avg_rank, y=np.log10(row.std_rank), text=row.gene, showarrow=True,
                arrowhead=0, arrowwidth=0.8, arrowcolor=color, ax=label_dx, ay=0,
                xanchor='left' if label_dx > 0 else 'right', font=dict(size=11, color=color),
            )

    _overlay_traces(fig, df, 'avg_rank', 'std_rank', highlight_genes, highlight_label,
                    your_genes, columns, template)
    fig.update_xaxes(title='Mean variability rank across datasets', range=[-0.03, 1.03])
    # Inverted log axis, as in the paper; plotly takes a log range in log10 units.
    fig.update_yaxes(title='SD of variability rank', type='log',
                     range=[np.log10(df['std_rank'].max() * 1.1),
                            np.log10(df['std_rank'].min() / 1.3)])
    fig.update_layout(margin=dict(l=60, r=20, t=20, b=50), uirevision=HEALTHY)

    hit = df['gene'].isin(highlight_genes)
    highlight = (_CAPTIONS['ranking_highlight'].format(median=f'{df.loc[hit, "avg_rank"].median():.2f}',
                                                   n=int(hit.sum()))
                 if hit.any() else '')
    # The ranking does not condition on mean expression, and v falls as log_mu
    # rises (the caption says so); the tooltip gives each gene's log_mu.
    caption = _CAPTIONS['ranking'].format(genes=f'{len(df):,}', median=f'{df["avg_rank"].median():.2f}',
                                      highlight=highlight)
    return apply_plot_theme(fig, y_grid=True), caption


def build_comparison(
    x_df: pd.DataFrame, y_df: pd.DataFrame, x_analysis: str, y_analysis: str, cell_type: str,
    fdr_threshold: float, n_labels: int, highlight_genes: frozenset, highlight_label: str,
    your_genes: list,
) -> tuple[go.Figure | None, str]:
    """Each point is a gene (or a gene in one cell type) measured by both analyses."""
    if x_analysis == y_analysis:
        return None, _CAPTIONS['same_analysis']
    # Match on cell type when both analyses have one; the healthy ranking and
    # age are per gene, so their value repeats over the other side's cell types.
    both_per_cell_type = x_df['cell_type'].notna().all() and y_df['cell_type'].notna().all()
    keys = ['gene', 'cell_type'] if both_per_cell_type else ['gene']
    merged = y_df.merge(x_df, on=keys, suffixes=('_y', '_x'))
    if not both_per_cell_type:
        merged['cell_type'] = merged['cell_type_y'].fillna(merged['cell_type_x'])
    if cell_type != 'All' and merged['cell_type'].notna().any():
        merged = merged[merged['cell_type'] == cell_type]
    if len(merged) < MIN_SHARED_GENES:
        return None, _CAPTIONS['too_few_shared'].format(min_genes=MIN_SHARED_GENES, where=_where(cell_type))
    merged = merged.reset_index(drop=True)
    has_cell_type = merged['cell_type'].notna().any()
    merged['cell'] = merged['cell_type'].fillna('All cell types').astype(str)

    sig_x = merged['fdr_x'] < fdr_threshold   # NaN (healthy ranking) compares False
    sig_y = merged['fdr_y'] < fdr_threshold
    columns = ['gene', 'cell']
    template = (f'<b>%{{customdata[0]}}</b><br>%{{customdata[1]}}<br>{x_analysis}: %{{x:.3g}}'
                f'<br>{y_analysis}: %{{y:.3g}}<extra></extra>')

    # Which analyses call a point significant is shown by marker shape and
    # size. With one cell type the shade carries it too; with every cell
    # type the color is the cell type (as in the volcano), and the
    # significance groups get legend keys of their own.
    fig = go.Figure()
    groups = [
        ('Neither', ~sig_x & ~sig_y, 'circle', NS_COLOR, 5),
        (f'{x_analysis} only', sig_x & ~sig_y, 'triangle-right', '#5f5f5f', 8),
        (f'{y_analysis} only', ~sig_x & sig_y, 'triangle-up', '#5f5f5f', 8),
        ('Both', sig_x & sig_y, 'diamond', TEXT, 9),
    ]
    group_names = [f'Significant in {name.lower() if name in ("Neither", "Both") else name} '
                   f'({int(mask.sum()):,})' for name, mask, *_ in groups]
    per_cell_type = merged['cell_type'].notna().all() and merged['cell_type'].nunique() > 1
    if per_cell_type:
        symbol = pd.Series('circle', index=merged.index)
        size = pd.Series(5, index=merged.index)
        for _, mask, group_symbol, _, group_size in groups:
            symbol[mask] = group_symbol
            size[mask] = group_size
        significant = sig_x | sig_y
        for ct in [c for c in all_cell_types if c in set(merged['cell_type'])]:
            in_ct = merged['cell_type'] == ct
            part = merged[in_ct]
            fig.add_trace(go.Scattergl(
                **_points(part, 'value_x', 'value_y'), mode='markers', name=ct,
                legendgroup=ct, showlegend=False,
                marker=dict(size=size[in_ct].to_numpy(), symbol=symbol[in_ct].to_numpy(),
                            color=ct_colors[ct],
                            opacity=np.where(significant[in_ct], 0.95, 0.35)),
                customdata=_customdata(part, columns), hovertemplate=template,
            ))
            # The legend would draw the first point's shape and opacity; a
            # key of its own is a plain circle, and its group still hides
            # the cell type on a click.
            fig.add_trace(go.Scatter(
                x=[None], y=[None], mode='markers', name=ct, legendgroup=ct, hoverinfo='skip',
                marker=dict(size=7, symbol='circle', color=ct_colors[ct]),
            ))
        # Shape keys only: an empty trace draws its legend entry and nothing else.
        for name, (_, mask, group_symbol, _, group_size) in zip(group_names, groups):
            if mask.any():
                fig.add_trace(go.Scatter(
                    x=[None], y=[None], mode='markers', name=name, hoverinfo='skip',
                    marker=dict(size=group_size, symbol=group_symbol, color='#5f5f5f'),
                ))
    else:
        for name, (_, mask, group_symbol, color, group_size) in zip(group_names, groups):
            if mask.any():
                part = merged[mask]
                fig.add_trace(go.Scattergl(
                    **_points(part, 'value_x', 'value_y'), mode='markers', name=name,
                    marker=dict(size=group_size, color=color, symbol=group_symbol, opacity=0.85),
                    customdata=_customdata(part, columns), hovertemplate=template,
                ))
    _overlay_traces(fig, merged, 'value_x', 'value_y', highlight_genes, highlight_label,
                    your_genes, columns, template)

    # Label the top hits among points significant in either analysis: those
    # significant in both first, then by the larger of the two FDRs, so a
    # label goes to the points both analyses support most. The healthy
    # ranking has no FDR; max() skips its NaN and uses the other side's.
    candidates = merged[sig_x | sig_y].assign(
        n_significant=(sig_x & sig_y).astype(int),
        combined_fdr=merged[['fdr_x', 'fdr_y']].max(axis=1),
    )
    top = candidates.sort_values(['n_significant', 'combined_fdr'], ascending=[False, True]).head(n_labels)
    for row in top.itertuples():
        if row.gene in your_genes:
            continue  # already labelled by its own marker
        fig.add_annotation(
            x=row.value_x, y=row.value_y, text=row.gene, showarrow=True,
            arrowhead=0, arrowwidth=0.8, arrowcolor=MUTED, ax=18 if row.value_x >= 0 else -18,
            ay=-14, font=dict(size=11, color=TEXT),
        )
    if x_analysis != HEALTHY:
        fig.add_vline(x=0, line=dict(color=MUTED, width=1))
    if y_analysis != HEALTHY:
        fig.add_hline(y=0, line=dict(color=MUTED, width=1))
    fig.update_xaxes(title=value_label(x_analysis))
    fig.update_yaxes(title=value_label(y_analysis))
    fig.update_layout(margin=dict(l=60, r=20, t=20, b=50))

    rho, _ = spearmanr(merged['value_x'], merged['value_y'])
    caption = _CAPTIONS['comparison'].format(
        y_analysis=y_analysis, x_analysis=x_analysis, where=f', {_where(cell_type)}' if has_cell_type else '',
        rho=f'{rho:.2f}', points=f'{len(merged):,}', fdr=f'{fdr_threshold:g}')
    if {x_analysis, y_analysis} <= SHARED_CONTROL_ANALYSES:
        caption += ' ' + _CAPTIONS['shared_controls']
    return apply_plot_theme(fig, y_grid=True, x_grid=True), caption


def build_gene_heatmap(
    gene: str, gene_effects: pd.DataFrame, fdr_threshold: float,
) -> tuple[go.Figure | None, str]:
    """Change in v per disease (rows) and cell type (columns); * marks FDR < threshold.

    customdata holds '<analysis>|<cell type>', so a click opens that result in Compare groups.
    """
    table = gene_effects[gene_effects['analysis'].isin(DISEASES)]
    if table.empty:
        return None, _CAPTIONS['no_disease_result'].format(gene=gene)
    cell_types = list(all_cell_types)
    beta = table.pivot(index='analysis', columns='cell_type', values='beta').reindex(
        index=DISEASES, columns=cell_types)
    fdr = table.pivot(index='analysis', columns='cell_type', values='fdr').reindex(
        index=DISEASES, columns=cell_types)
    pval = table.pivot(index='analysis', columns='cell_type', values='pval').reindex(
        index=DISEASES, columns=cell_types)

    stars = np.where(fdr.to_numpy() < fdr_threshold, '*', '')
    hover = np.empty(beta.shape, dtype=object)
    customdata = np.empty(beta.shape, dtype=object)
    for i, analysis in enumerate(DISEASES):
        for j, ct in enumerate(cell_types):
            customdata[i, j] = f'{analysis}|{ct}'
            if np.isnan(beta.iat[i, j]):
                hover[i, j] = f'<b>{analysis}</b><br>{ct}<br>Not tested'
            else:
                hover[i, j] = (f'<b>{analysis}</b><br>{ct}<br>Change in variability (Δv): '
                               f'{beta.iat[i, j]:.3g}<br>p: {pval.iat[i, j]:.2g}'
                               f'<br>FDR: {fdr.iat[i, j]:.2g}')
    limit = float(np.nanmax(np.abs(beta.to_numpy()))) or 1.0

    # RdBu_r, as in the paper's heatmaps of change in v (07, 08).
    fig = go.Figure(go.Heatmap(
        z=beta.to_numpy(), x=cell_types, y=DISEASES, zmid=0, zmin=-limit, zmax=limit,
        colorscale='RdBu_r',
        hovertext=hover, hoverinfo='text', customdata=customdata, xgap=2, ygap=2,
        colorbar=dict(title=dict(text='Change in<br>variability (Δv)', side='right'),
                      thickness=10, len=0.9),
        hoverongaps=False,
    ))
    # A fixed grid of nine cell types and four diseases: nothing to zoom or
    # pan, so both are off (fixedrange, dragmode) and a drag does nothing.
    # The stars are a text layer of their own, so each can take the color
    # that reads on its cell: white on the dark ends of RdBu_r, dark text on
    # the pale middle. RdBu_r is dark beyond about 60% of the color range.
    star_rows, star_cols = np.nonzero(stars == '*')
    if len(star_rows):
        darkness = np.abs(beta.to_numpy()[star_rows, star_cols]) / limit
        fig.add_trace(go.Scatter(
            x=[cell_types[j] for j in star_cols], y=[DISEASES[i] for i in star_rows],
            mode='text', text=['*'] * len(star_rows), hoverinfo='skip', showlegend=False,
            textfont=dict(size=16, color=np.where(darkness > STAR_WHITE_ABOVE, 'white', TEXT).tolist()),
        ))
    fig.update_xaxes(tickangle=-35, tickfont=dict(size=13), showline=False, ticks='',
                     automargin=True, fixedrange=True)
    fig.update_yaxes(autorange='reversed', tickfont=dict(size=13), showline=False, ticks='',
                     automargin=True, fixedrange=True)
    fig.update_layout(margin=dict(l=10, r=10, t=10, b=10), height=380, dragmode=False)
    caption = _CAPTIONS['heatmap_caption'].format(fdr=f'{fdr_threshold:g}')
    return apply_plot_theme(fig), caption


# ── CRISPRi screen (Table S4) ─────────────────────────────────────────────────
# The screen profiled knockdowns in primary CD4 T cells at rest from 4 donors.
# Both plots put the effect on mean expression on the x axis: v and log_mu
# come from one fit, so a knockdown that moves a gene's mean can move its v
# with it, and the reader should see both.

def build_knockdown_scores(
    df: pd.DataFrame, highlight_genes: frozenset, highlight_label: str, your_genes: list,
) -> tuple[go.Figure, str]:
    """One point per knockdown: mean standardized change in v against the same
    for log mean expression, over all the genes scored for it."""
    # `gene` is the knocked-down gene, so rings, clicks and typed genes work
    # as on the other plots.
    df = df.rename(columns={'knockdown': 'gene'}).reset_index(drop=True)
    columns = ['gene', 'n_genes', 'n_donors']
    template = ('<b>%{customdata[0]} knockdown</b><br>Effect on variability: %{y:.3g}'
                '<br>Effect on mean expression: %{x:.3g}'
                '<br>Genes scored: %{customdata[1]:,}<br>Donors: %{customdata[2]}<extra></extra>')
    regulator = df['annotated_regulator'].astype(bool)

    fig = go.Figure()
    # Annotated regulators differ by marker shape and shade, not by a new hue.
    for name, mask, symbol, color, size in [
        (f'Other knockdowns ({int((~regulator).sum()):,})', ~regulator, 'circle', NS_COLOR, 5),
        (f'Annotated regulators, TFLink ({int(regulator.sum()):,})', regulator, 'diamond', MUTED, 7),
    ]:
        part = df[mask]
        fig.add_trace(go.Scattergl(
            **_points(part, 'mu_score', 'score'), mode='markers', name=name,
            marker=dict(size=size, color=color, symbol=symbol, opacity=0.8),
            customdata=_customdata(part, columns), hovertemplate=template,
        ))
    _overlay_traces(fig, df, 'mu_score', 'score', highlight_genes, highlight_label,
                    your_genes, columns, template)
    fig.add_hline(y=0, line=dict(color=MUTED, width=1))
    fig.add_vline(x=0, line=dict(color=MUTED, width=1))
    fig.update_xaxes(title='Effect on mean expression (mean z of log μ)')
    fig.update_yaxes(title='Effect on variability (mean z of v)')
    fig.update_layout(margin=dict(l=60, r=20, t=20, b=50))

    caption = _CAPTIONS['knockdowns'].format(knockdowns=f'{len(df):,}')
    return apply_plot_theme(fig, y_grid=True, x_grid=True), caption


def build_screen_links(
    links: pd.DataFrame, fdr_threshold: float, n_labels: int, highlight_genes: frozenset,
    highlight_label: str, your_genes: list,
) -> tuple[go.Figure | None, str]:
    """The (knockdown, gene) links that pass the FDR threshold: link statistic
    for v against the same statistic for log mean expression."""
    df = links[links['fdr'] < fdr_threshold]
    if df.empty:
        return None, _CAPTIONS['no_links'].format(fdr=f'{fdr_threshold:g}')
    df = df.reset_index(drop=True)
    columns = ['gene', 'knockdown', 'effect_size', 'n_donors', 'fdr']
    template = ('<b>%{customdata[1]} knockdown, %{customdata[0]}</b>'
                '<br>Change in variability (Δv): %{customdata[2]:.3g}'
                '<br>Link statistic for v: %{y:.3g}<br>Link statistic for mean: %{x:.3g}'
                '<br>Donors: %{customdata[3]}<br>FDR: %{customdata[4]:.2g}<extra></extra>')

    # Few links are drawn large and solid; thousands smaller and fainter.
    marker_size, marker_opacity = (8, 0.85) if len(df) <= 500 else (5, 0.5)
    fig = go.Figure()
    for name, mask, color in [
        ('More variable', df['effect_size'] > 0, UP_COLOR),
        ('Less variable', df['effect_size'] < 0, DOWN_COLOR),
    ]:
        part = df[mask]
        fig.add_trace(go.Scattergl(
            **_points(part, 't_log_mu', 't'), mode='markers', name=f'{name} ({len(part):,})',
            marker=dict(size=marker_size, color=color, opacity=marker_opacity),
            customdata=_customdata(part, columns), hovertemplate=template,
        ))
    # Rings and typed genes match the gene whose variability changes.
    _overlay_traces(fig, df, 't_log_mu', 't', highlight_genes, highlight_label,
                    your_genes, columns, template)
    for row in df.reindex(df['t'].abs().sort_values(ascending=False).index).head(n_labels).itertuples():
        if row.gene in your_genes:
            continue  # labelled by its own ring
        fig.add_annotation(
            x=row.t_log_mu, y=row.t, text=f'{row.knockdown} knockdown, {row.gene}', showarrow=True,
            arrowhead=0, arrowwidth=0.8, arrowcolor=MUTED, ax=18 if row.t_log_mu >= 0 else -18,
            ay=-14, font=dict(size=11, color=TEXT),
        )
    fig.add_hline(y=0, line=dict(color=MUTED, width=1))
    fig.add_vline(x=0, line=dict(color=MUTED, width=1))
    fig.update_xaxes(title='Effect on mean expression (link statistic, log μ)')
    fig.update_yaxes(title='Effect on variability (link statistic, v)')
    fig.update_layout(margin=dict(l=60, r=20, t=20, b=50))

    caption = _CAPTIONS['links'].format(links=f'{len(df):,}', fdr=f'{fdr_threshold:g}')
    if fdr_threshold > TABLE_LINK_FDR:
        caption += ' ' + _CAPTIONS['links_table_cutoff'].format(table_fdr=f'{TABLE_LINK_FDR:g}')
    return apply_plot_theme(fig, y_grid=True, x_grid=True), caption
