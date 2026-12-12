# The "How v is estimated" page: the paper's estimator run live on cells drawn
# from the model, so a reader can see what v is and how well a snapshot pins
# it down.
#
# The estimator mirrors main_code/02a_run_variance_analysis_binom.py: the mean
# is fixed from the sample (log_mu = log(mean count · N/n)), v gets a Gaussian
# prior, and the posterior of v under the binomial-thinned negative binomial
# is found on a coarse grid and then a fine one. The constants below are
# copied from 02a (the app ships without main_code/); keep them in step.
# One simplification: every cell here has the same captured fraction n/N,
# where 02a uses each cell's own.

import numpy as np
import plotly.graph_objects as go
from scipy.stats import nbinom, poisson
from shiny import ui

from .data import ct_colors
from .plot_theme import METRIC_LABELS, MUTED, TEXT, apply_plot_theme
from .site import text

# ── 02a's constants ───────────────────────────────────────────────────────────
MIN_GENE_COUNTS = 10
V_GRID_MIN, V_GRID_MAX = -60, 60
V_GRID_COARSE_N = 300
V_GRID_FINE_N = 800
LOG_POSTERIOR_THRESHOLD = -20
V_PRIOR_MEAN, V_PRIOR_SD = 0, 10
V_LOWER_QUANTILE, V_MEDIAN_QUANTILE, V_UPPER_QUANTILE = 0.03, 0.50, 0.97
K_POISSON_THRESH = 1e7

# ── Page settings ─────────────────────────────────────────────────────────────
TRACE_LIFETIMES = 30     # length of the one-cell trace, in mRNA lifetimes
TRACE_BURN_IN = 20       # lifetimes simulated first, so the trace starts at steady state
TRACE_STEPS = 900
PLOT_HEIGHT = 300
COLOR = ct_colors['Memory CD4 T cell']  # the pink of Figure 1

# The page's text (site.toml, [method]).
STEPS = text('method.steps')
PLOT_HEADINGS = {key: text(f'method.plot_{key}') for key in ('trace', 'snapshot', 'posterior')}
CELLS_HINT = text('method.cells_hint')
SUMMARY, SUMMARY_ESTIMATE, SUMMARY_TOO_FEW = (
    text(f'method.{key}') for key in ('summary', 'summary_estimate', 'summary_too_few'))
TOO_FEW = text('method.too_few')

# The page opens on large, rare bursts at a mean of b·k = 10 (Figure 1b's
# high-v gene): log b = log 10, log k = 0, so v = +2.3.
DEFAULTS = {'log_b': round(float(np.log(10.0)), 1), 'log_k': 0.0, 'capture': 0.1, 'cells': 200}


# ── Model and estimator ───────────────────────────────────────────────────────

def sample_cells(b: float, k: float, capture: float, n_cells: int, seed: int) -> np.ndarray:
    """mRNA captured per cell: NegBin(k, 1/(1+b)) per cell, then each mRNA kept
    with probability n/N (binomial thinning, as the model assumes)."""
    rng = np.random.default_rng(seed)
    in_cell = nbinom.rvs(k, 1 / (1 + b), size=n_cells, random_state=rng)
    return rng.binomial(in_cell, capture)


def cell_trace(b: float, k: float, seed: int) -> tuple[np.ndarray, np.ndarray]:
    """One cell's mRNA over time: bursts at rate k, Exp(b) sizes, decay rate 1."""
    rng = np.random.default_rng(seed)
    total = TRACE_BURN_IN + TRACE_LIFETIMES
    starts = np.sort(rng.uniform(0, total, rng.poisson(k * total)))
    sizes = rng.exponential(b, len(starts))
    times = np.linspace(TRACE_BURN_IN, total, TRACE_STEPS)
    mrna = np.zeros(TRACE_STEPS)
    for start, size in zip(starts, sizes):  # bursts are few; a loop keeps memory flat
        later = times >= start
        mrna[later] += size * np.exp(-(times[later] - start))
    return times - TRACE_BURN_IN, mrna


def _log_likelihood(v: np.ndarray, counts: np.ndarray, log_mu: float, capture: float) -> np.ndarray:
    """02a's log_l_binom with n/N = capture for every cell."""
    b = np.exp((log_mu + v[:, None]) / 2)
    k = np.exp((log_mu - v[:, None]) / 2)
    p = 1 / (1 + b * capture)
    mean = k * (1 - p) / p
    with np.errstate(all='ignore'):
        log_pmf = np.where(k < K_POISSON_THRESH, nbinom.logpmf(counts[None, :], k, p),
                           poisson.logpmf(counts[None, :], mean))
    return log_pmf.sum(axis=1)


def _log_prior(v: np.ndarray) -> np.ndarray:
    return -(((v - V_PRIOR_MEAN) / V_PRIOR_SD) ** 2) / 2


def estimate_v(counts: np.ndarray, capture: float) -> dict | None:
    """The posterior of v as 02a computes it, or None when 02a would skip the gene."""
    if counts.sum() < MIN_GENE_COUNTS:
        return None
    log_mu = float(np.log(counts.mean() / capture))
    coarse = np.linspace(V_GRID_MIN, V_GRID_MAX, V_GRID_COARSE_N)
    log_post = _log_prior(coarse) + _log_likelihood(coarse, counts, log_mu, capture)
    log_post -= np.nanmax(log_post)
    inside = np.where(log_post > LOG_POSTERIOR_THRESHOLD)[0]
    lower = coarse[max(inside[0] - 1, 0)]
    upper = coarse[min(inside[-1] + 1, len(coarse) - 1)]
    grid = np.linspace(lower, upper, V_GRID_FINE_N)
    log_post = _log_prior(grid) + _log_likelihood(grid, counts, log_mu, capture)
    posterior = np.exp(log_post - np.nanmax(log_post))
    cdf = np.nancumsum(posterior) / np.nansum(posterior)
    density = posterior / np.trapezoid(posterior, grid)
    quantile = {q: float(grid[np.argmax(cdf > q)]) for q in
                (V_LOWER_QUANTILE, V_MEDIAN_QUANTILE, V_UPPER_QUANTILE)}
    return {'grid': grid, 'density': density, 'log_mu': log_mu,
            'v': quantile[V_MEDIAN_QUANTILE], 'v_lower': quantile[V_LOWER_QUANTILE],
            'v_upper': quantile[V_UPPER_QUANTILE]}


# ── Figures ───────────────────────────────────────────────────────────────────

def _base(fig: go.Figure, **kwargs) -> go.Figure:
    fig.update_layout(height=PLOT_HEIGHT, margin=dict(l=10, r=10, t=10, b=10),
                      showlegend=False, **kwargs)
    return apply_plot_theme(fig, y_grid=True)


def trace_figure(b: float, k: float, seed: int) -> go.Figure:
    times, mrna = cell_trace(b, k, seed)
    fig = go.Figure(go.Scatter(x=times, y=mrna, mode='lines', line=dict(color=TEXT, width=1.4),
                               hovertemplate='Time %{x:.1f}<br>mRNA %{y:.1f}<extra></extra>'))
    fig.add_hline(y=b * k, line=dict(color=MUTED, dash='dash', width=1),
                  annotation_text='mean, b·k', annotation_position='top right',
                  annotation_font=dict(color=MUTED, size=12))
    fig.update_xaxes(title='Time (mRNA lifetimes)')
    fig.update_yaxes(title='mRNA in the cell', rangemode='tozero')
    return _base(fig)


def snapshot_figure(counts: np.ndarray, b: float, k: float, capture: float) -> go.Figure:
    """What the experiment sees (the mRNA captured in each sampled cell)
    beside what the cells hold (the model's steady state, NegBin(k, 1/(1+b))),
    so the shrinking by capture shows."""
    actual_p = 1 / (1 + b)
    top = int(max(np.quantile(counts, 0.995), nbinom.ppf(0.995, k, actual_p), 5))
    values, n_cells = np.unique(counts[counts <= top], return_counts=True)
    actual = nbinom.pmf(np.arange(top + 1), k, actual_p)
    fig = go.Figure([
        go.Bar(x=values, y=n_cells / len(counts), marker=dict(color=COLOR, opacity=0.45,
               line=dict(color=COLOR, width=1)), name='Observed: mRNA captured per cell',
               hovertemplate='%{x} mRNA captured: %{y:.1%} of cells<extra></extra>'),
        go.Scatter(x=np.arange(top + 1), y=actual, mode='lines', line=dict(color=TEXT, width=1.4, shape='hvh'),
                   name='Actual: mRNA in each cell',
                   hovertemplate='%{x} mRNA in the cell: %{y:.1%} of cells<extra></extra>'),
    ])
    fig.update_xaxes(title='mRNA per cell')
    fig.update_yaxes(title='Fraction of cells', tickformat='.0%')
    fig = _base(fig, bargap=0.05)
    fig.update_layout(showlegend=True, legend=dict(x=1, xanchor='right', y=1, yanchor='top',
                                                   bgcolor='rgba(255,255,255,0.85)'))
    return fig


def posterior_figure(estimate: dict, true_v: float) -> go.Figure:
    grid, density = estimate['grid'], estimate['density']
    width = max(estimate['v_upper'] - estimate['v_lower'], 0.5)
    lo = min(estimate['v_lower'] - 1.5 * width, true_v - 0.5 * width)
    hi = max(estimate['v_upper'] + 1.5 * width, true_v + 0.5 * width)
    shown = (grid >= lo) & (grid <= hi)
    band = (grid >= estimate['v_lower']) & (grid <= estimate['v_upper'])
    prior_x = np.linspace(lo, hi, 200)
    prior_y = np.exp(_log_prior(prior_x)) / (V_PRIOR_SD * np.sqrt(2 * np.pi))
    fig = go.Figure([
        go.Scatter(x=grid[band], y=density[band], fill='tozeroy', mode='none',
                   fillcolor='rgba(227, 66, 98, 0.25)', hoverinfo='skip'),
        go.Scatter(x=grid[shown], y=density[shown], mode='lines', line=dict(color=COLOR, width=2),
                   hovertemplate='v %{x:.2f}<extra>Posterior</extra>'),
        go.Scatter(x=prior_x, y=prior_y, mode='lines', line=dict(color=MUTED, width=1, dash='dot'),
                   hovertemplate='v %{x:.2f}<extra>Prior</extra>'),
    ])
    # Each line's label goes on its outer side, so the two never overlap,
    # whichever of the two lines is on the left.
    estimate_left = estimate['v'] <= true_v
    fig.add_vline(x=true_v, line=dict(color=TEXT, width=1.5),
                  annotation_text='true v', annotation_position='top right' if estimate_left else 'top left',
                  annotation_font=dict(color=TEXT, size=12))
    fig.add_vline(x=estimate['v'], line=dict(color=COLOR, width=1.5, dash='dash'),
                  annotation_text='estimate (median)',
                  annotation_position='top left' if estimate_left else 'top right',
                  annotation_font=dict(color=COLOR, size=12))
    # Headroom above the curve for the labels.
    top = max(float(np.nanmax(density[shown])), float(prior_y.max())) * 1.2
    fig.update_xaxes(title=METRIC_LABELS['v'], range=[lo, hi])
    fig.update_yaxes(title='Posterior density', range=[0, top])
    return _base(fig)


def summary_line(b: float, k: float, counts: np.ndarray, estimate: dict | None) -> str:
    true_v = np.log(b) - np.log(k)
    truth = SUMMARY.format(b=f'{b:.3g}', k=f'{k:.3g}', mean=f'{b * k:.3g}', v=f'{true_v:.2f}',
                           mrna=f'{int(counts.sum()):,}', cells=f'{len(counts):,}')
    if estimate is None:
        return f'{truth} {SUMMARY_TOO_FEW.format(min_counts=MIN_GENE_COUNTS)}'.strip()
    return (truth + ' ' + SUMMARY_ESTIMATE.format(v=f"{estimate['v']:.2f}", lower=f"{estimate['v_lower']:.2f}",
                                                  upper=f"{estimate['v_upper']:.2f}")).strip()


# ── UI ────────────────────────────────────────────────────────────────────────

def method_sidebar_ui() -> ui.TagList:
    def section(title, *children):
        return ui.div(ui.tags.div(title, class_='sidebar-section-title'), *children,
                      class_='sidebar-section')
    return ui.TagList(
        section(
            'Bursting in each cell',
            ui.input_slider('method_log_b', METRIC_LABELS['log_b'], min=-2, max=4.5, step=0.1,
                            value=DEFAULTS['log_b']),
            ui.input_slider('method_log_k', METRIC_LABELS['log_k'], min=-2, max=4.5, step=0.1,
                            value=DEFAULTS['log_k']),
        ),
        section(
            'The experiment',
            ui.input_slider('method_capture', 'Fraction of mRNA captured (n/N)', min=0.01, max=1,
                            step=0.01, value=DEFAULTS['capture']),
            ui.input_slider('method_cells', 'Cells sampled', min=20, max=1000, step=10,
                            value=DEFAULTS['cells']),
            ui.input_action_link('method_redraw', 'Draw new cells'),
            ui.tags.p(CELLS_HINT, class_='sidebar-hint') if CELLS_HINT else None,
        ),
    )


def _plot_box(title: str, output_id: str) -> ui.Tag:
    return ui.div(ui.tags.h3(title, class_='plot-heading'), ui.output_ui(output_id),
                  class_=f'method-plot {output_id}-box')


def method_main_ui() -> ui.Tag:
    return ui.div(
        ui.tags.ol(*[ui.tags.li(step) for step in STEPS], class_='method-steps'),
        ui.output_ui('method_summary'),
        ui.div(
            *[_plot_box(heading, f'method_{key}') for key, heading in PLOT_HEADINGS.items()],
            class_='method-grid',
        ),
        class_='method-page',
    )
