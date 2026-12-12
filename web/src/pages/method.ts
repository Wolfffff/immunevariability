// "How v is estimated": the paper's estimator run live on cells drawn from the model.
// Port of modules/method_page.py and app.py's "How v is estimated" section.
//
// The cell draws (numpy RNG in Python) cannot be reproduced: sampleCells/cellTrace use
// local samplers (Marsaglia-Tsang gamma, Poisson by inversion / PTRS, NB as a gamma-Poisson
// mixture) seeded by the redraw click count, so draws are deterministic but differ from numpy's.
import { C, text } from '../core/constants'
import { format } from '../core/fmt'
import { input } from '../core/inputs'
import { need, output, h } from '../core/output'
import { applyPlotTheme, plotlyUi, type Fig } from '../core/plot'
import { quantile, rng } from '../core/stats'

const M = C.method_page
const MIN_GENE_COUNTS: number = M.MIN_GENE_COUNTS
const V_GRID_MIN: number = M.V_GRID_MIN, V_GRID_MAX: number = M.V_GRID_MAX
const V_GRID_COARSE_N: number = M.V_GRID_COARSE_N, V_GRID_FINE_N: number = M.V_GRID_FINE_N
const LOG_POSTERIOR_THRESHOLD: number = M.LOG_POSTERIOR_THRESHOLD
const V_PRIOR_MEAN: number = M.V_PRIOR_MEAN, V_PRIOR_SD: number = M.V_PRIOR_SD
const V_LOWER_QUANTILE: number = M.V_LOWER_QUANTILE, V_MEDIAN_QUANTILE: number = M.V_MEDIAN_QUANTILE
const V_UPPER_QUANTILE: number = M.V_UPPER_QUANTILE
const K_POISSON_THRESH: number = M.K_POISSON_THRESH
const TRACE_LIFETIMES: number = M.TRACE_LIFETIMES, TRACE_BURN_IN: number = M.TRACE_BURN_IN
const TRACE_STEPS: number = M.TRACE_STEPS
const PLOT_HEIGHT: number = M.PLOT_HEIGHT
const COLOR: string = M.COLOR
const MUTED: string = M.MUTED, TEXT: string = M.TEXT
export const TOO_FEW: string = text('method.too_few')
const SUMMARY: string = text('method.summary')
const SUMMARY_ESTIMATE: string = text('method.summary_estimate')
const SUMMARY_TOO_FEW: string = text('method.summary_too_few')

// ── special functions ────────────────────────────────────────────────────────

const HALF_LOG_2PI = 0.5 * Math.log(2 * Math.PI)

/** log Gamma(x) for x > 0: recurrence up to x >= 15, then the Stirling series (error < 1e-13). */
export function lgamma(x: number): number {
  let shift = 1
  while (x < 15) { shift *= x; x += 1 }
  const x2 = x * x
  const series = 1 / (12 * x) - 1 / (360 * x * x2) + 1 / (1260 * x * x2 * x2) - 1 / (1680 * x * x2 * x2 * x2)
    + 1 / (1188 * x * x2 * x2 * x2 * x2)
  return (x - 0.5) * Math.log(x) - x + HALF_LOG_2PI + series - Math.log(shift)
}

/** scipy nbinom.logpmf(x, n, p) */
export function nbLogPmf(x: number, n: number, p: number): number {
  const coeff = lgamma(n + x) - lgamma(x + 1) - lgamma(n)
  return coeff + n * Math.log(p) + (x === 0 ? 0 : x * Math.log1p(-p))
}
/** scipy poisson.logpmf(x, mu) */
export function poissonLogPmf(x: number, mu: number): number {
  return (x === 0 ? 0 : x * Math.log(mu)) - lgamma(x + 1) - mu
}

// ── samplers (cannot match numpy's streams) ──────────────────────────────────

function normal(r: () => number): number {
  const u = 1 - r(), v = r()
  return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v)
}
/** Gamma(shape, scale), Marsaglia-Tsang. */
function gammaSample(r: () => number, shape: number, scale: number): number {
  if (shape < 1) return gammaSample(r, shape + 1, scale) * Math.pow(1 - r(), 1 / shape)
  const d = shape - 1 / 3, c = 1 / Math.sqrt(9 * d)
  for (;;) {
    let x: number, v: number
    do { x = normal(r); v = 1 + c * x } while (v <= 0)
    v = v * v * v
    const u = 1 - r()
    if (u < 1 - 0.0331 * x ** 4 || Math.log(u) < 0.5 * x * x + d * (1 - v + Math.log(v))) return d * v * scale
  }
}
/** Poisson(lam): multiplication for small lam, Hörmann's PTRS for large. */
function poissonSample(r: () => number, lam: number): number {
  if (lam <= 0) return 0
  if (lam < 10) {
    const limit = Math.exp(-lam)
    let k = 0, prod = r()
    while (prod > limit) { k++; prod *= r() }
    return k
  }
  const slam = Math.sqrt(lam), loglam = Math.log(lam)
  const b = 0.931 + 2.53 * slam, a = -0.059 + 0.02483 * b
  const invalpha = 1.1239 + 1.1328 / (b - 3.4), vr = 0.9277 - 3.6224 / (b - 2)
  for (;;) {
    const U = r() - 0.5, V = 1 - r()
    const us = 0.5 - Math.abs(U)
    const k = Math.floor(((2 * a) / us + b) * U + lam + 0.43)
    if (us >= 0.07 && V <= vr) return k
    if (k < 0 || (us < 0.013 && V > us)) continue
    if (Math.log(V) + Math.log(invalpha) - Math.log(a / (us * us) + b) <= -lam + k * loglam - lgamma(k + 1)) return k
  }
}

/** mRNA captured per cell: NegBin(k, 1/(1+b)) then binomial thinning by `capture`.
 *  Done as Poisson(Gamma(k, b * capture)), which has exactly that distribution. */
export function sampleCells(b: number, k: number, capture: number, nCells: number, seed: number): Float64Array {
  const r = rng(seed)
  const out = new Float64Array(nCells)
  for (let i = 0; i < nCells; i++) out[i] = poissonSample(r, gammaSample(r, k, b * capture))
  return out
}

function linspace(start: number, stop: number, n: number): Float64Array {
  const out = new Float64Array(n)
  const step = (stop - start) / (n - 1)
  for (let i = 0; i < n; i++) out[i] = start + i * step
  if (n > 1) out[n - 1] = stop
  return out
}

/** One cell's mRNA over time: bursts at rate k, Exp(b) sizes, decay rate 1. */
export function cellTrace(b: number, k: number, seed: number): [Float64Array, Float64Array] {
  const r = rng(seed)
  const total = TRACE_BURN_IN + TRACE_LIFETIMES
  const n = poissonSample(r, k * total)
  const starts = Float64Array.from({ length: n }, () => r() * total).sort()
  const sizes = Float64Array.from({ length: n }, () => -b * Math.log(1 - r()))
  const times = linspace(TRACE_BURN_IN, total, TRACE_STEPS)
  const mrna = new Float64Array(TRACE_STEPS)
  for (let j = 0; j < n; j++) {
    for (let i = 0; i < TRACE_STEPS; i++) if (times[i] >= starts[j]) mrna[i] += sizes[j] * Math.exp(-(times[i] - starts[j]))
  }
  return [times.map((t) => t - TRACE_BURN_IN), mrna]
}

// ── estimator ────────────────────────────────────────────────────────────────

function logLikelihood(v: Float64Array, counts: ArrayLike<number>, logMu: number, capture: number): Float64Array {
  const n = counts.length
  const lgx1 = new Float64Array(n)
  for (let j = 0; j < n; j++) lgx1[j] = lgamma(counts[j] + 1)
  const out = new Float64Array(v.length)
  for (let i = 0; i < v.length; i++) {
    const b = Math.exp((logMu + v[i]) / 2)
    const k = Math.exp((logMu - v[i]) / 2)
    const p = 1 / (1 + b * capture)
    let sum = 0
    if (k < K_POISSON_THRESH) {
      const lgk = lgamma(k), lp = k * Math.log(p), l1p = Math.log1p(-p)
      for (let j = 0; j < n; j++) {
        const x = counts[j]
        sum += lgamma(k + x) - lgx1[j] - lgk + lp + (x === 0 ? 0 : x * l1p)
      }
    } else {
      const mean = (k * (1 - p)) / p, lm = Math.log(mean)
      for (let j = 0; j < n; j++) {
        const x = counts[j]
        sum += (x === 0 ? 0 : x * lm) - lgx1[j] - mean
      }
    }
    out[i] = sum
  }
  return out
}

const logPrior = (v: ArrayLike<number>): Float64Array =>
  Float64Array.from({ length: v.length }, (_, i) => -(((v[i] - V_PRIOR_MEAN) / V_PRIOR_SD) ** 2) / 2)

function nanmax(a: ArrayLike<number>): number {
  let m = -Infinity
  for (let i = 0; i < a.length; i++) if (!Number.isNaN(a[i]) && a[i] > m) m = a[i]
  return m
}

export interface Estimate { grid: Float64Array; density: Float64Array; log_mu: number; v: number; v_lower: number; v_upper: number }

/** The posterior of v as 02a computes it, or null when 02a would skip the gene. */
export function estimateV(counts: ArrayLike<number>, capture: number): Estimate | null {
  let total = 0
  for (let i = 0; i < counts.length; i++) total += counts[i]
  if (total < MIN_GENE_COUNTS) return null
  const logMu = Math.log(total / counts.length / capture)
  const coarse = linspace(V_GRID_MIN, V_GRID_MAX, V_GRID_COARSE_N)
  let lp = logPrior(coarse)
  let ll = logLikelihood(coarse, counts, logMu, capture)
  let post = lp.map((x, i) => x + ll[i])
  const mx = nanmax(post)
  post = post.map((x) => x - mx)
  let first = -1, last = -1
  for (let i = 0; i < post.length; i++) if (post[i] > LOG_POSTERIOR_THRESHOLD) { if (first < 0) first = i; last = i }
  const lower = coarse[Math.max(first - 1, 0)]
  const upper = coarse[Math.min(last + 1, coarse.length - 1)]
  const grid = linspace(lower, upper, V_GRID_FINE_N)
  lp = logPrior(grid)
  ll = logLikelihood(grid, counts, logMu, capture)
  const lpost = lp.map((x, i) => x + ll[i])
  const m2 = nanmax(lpost)
  const posterior = lpost.map((x) => Math.exp(x - m2))
  let sum = 0
  for (const x of posterior) if (!Number.isNaN(x)) sum += x
  const cdf = new Float64Array(posterior.length)
  let acc = 0
  for (let i = 0; i < posterior.length; i++) { if (!Number.isNaN(posterior[i])) acc += posterior[i]; cdf[i] = acc / sum }
  let area = 0
  for (let i = 0; i + 1 < grid.length; i++) area += ((posterior[i] + posterior[i + 1]) / 2) * (grid[i + 1] - grid[i])
  const density = posterior.map((x) => x / area)
  const at = (q: number) => { for (let i = 0; i < cdf.length; i++) if (cdf[i] > q) return grid[i]; return grid[0] }
  return { grid, density, log_mu: logMu, v: at(V_MEDIAN_QUANTILE), v_lower: at(V_LOWER_QUANTILE), v_upper: at(V_UPPER_QUANTILE) }
}

// ── figures ──────────────────────────────────────────────────────────────────

function base(fig: Fig, extra: Record<string, any> = {}): Fig {
  fig.layout = { ...(fig.layout ?? {}), height: PLOT_HEIGHT, margin: { l: 10, r: 10, t: 10, b: 10 }, showlegend: false, ...extra }
  return applyPlotTheme(fig, { yGrid: true })
}

/** add_hline(y, line, annotation_text, annotation_position='top right') */
function hline(fig: Fig, y: number, line: any, textLabel: string, font: any): void {
  ;(fig.layout.shapes ??= []).push({ type: 'line', x0: 0, x1: 1, xref: 'x domain', y0: y, y1: y, yref: 'y', line })
  ;(fig.layout.annotations ??= []).push({ text: textLabel, x: 1, xref: 'x domain', xanchor: 'right', y, yref: 'y', yanchor: 'bottom', showarrow: false, font })
}
/** add_vline(x, line, annotation_text, annotation_position='top left'|'top right') */
function vline(fig: Fig, x: number, line: any, textLabel: string, side: 'left' | 'right', font: any): void {
  ;(fig.layout.shapes ??= []).push({ type: 'line', x0: x, x1: x, xref: 'x', y0: 0, y1: 1, yref: 'y domain', line })
  ;(fig.layout.annotations ??= []).push({ text: textLabel, x, xref: 'x', xanchor: side === 'left' ? 'right' : 'left', y: 1, yref: 'y domain', yanchor: 'top', showarrow: false, font })
}

export function traceFigure(b: number, k: number, seed: number): Fig {
  const [times, mrna] = cellTrace(b, k, seed)
  const fig: Fig = {
    data: [{ type: 'scatter', x: Array.from(times), y: Array.from(mrna), mode: 'lines', line: { color: TEXT, width: 1.4 },
      hovertemplate: 'Time %{x:.1f}<br>mRNA %{y:.1f}<extra></extra>' }],
    layout: { xaxis: { title: { text: 'Time (mRNA lifetimes)' } }, yaxis: { title: { text: 'mRNA in the cell' }, rangemode: 'tozero' } },
  }
  hline(fig, b * k, { color: MUTED, dash: 'dash', width: 1 }, 'mean, b·k', { color: MUTED, size: 12 })
  return base(fig)
}

/** nbinom.ppf(q, n, p): smallest x with cdf(x) >= q. */
function nbPpf(q: number, n: number, p: number): number {
  let cdf = 0
  for (let x = 0; ; x++) {
    cdf += Math.exp(nbLogPmf(x, n, p))
    if (cdf >= q || x > 1e7) return x
  }
}

export function snapshotFigure(counts: ArrayLike<number>, b: number, k: number, capture: number): Fig {
  const actualP = 1 / (1 + b)
  const top = Math.trunc(Math.max(quantile(counts, 0.995), nbPpf(0.995, k, actualP), 5))
  const tally = new Map<number, number>()
  for (let i = 0; i < counts.length; i++) if (counts[i] <= top) tally.set(counts[i], (tally.get(counts[i]) ?? 0) + 1)
  const values = [...tally.keys()].sort((x, y) => x - y)
  const xs = Array.from({ length: top + 1 }, (_, i) => i)
  const fig: Fig = {
    data: [
      { type: 'bar', x: values, y: values.map((v) => tally.get(v)! / counts.length),
        marker: { color: COLOR, opacity: 0.45, line: { color: COLOR, width: 1 } }, name: 'Observed: mRNA captured per cell',
        hovertemplate: '%{x} mRNA captured: %{y:.1%} of cells<extra></extra>' },
      { type: 'scatter', x: xs, y: xs.map((x) => Math.exp(nbLogPmf(x, k, actualP))), mode: 'lines',
        line: { color: TEXT, width: 1.4, shape: 'hvh' }, name: 'Actual: mRNA in each cell',
        hovertemplate: '%{x} mRNA in the cell: %{y:.1%} of cells<extra></extra>' },
    ],
    layout: { xaxis: { title: { text: 'mRNA per cell' } }, yaxis: { title: { text: 'Fraction of cells' }, tickformat: '.0%' } },
  }
  const out = base(fig, { bargap: 0.05 })
  out.layout.showlegend = true
  out.layout.legend = { x: 1, xanchor: 'right', y: 1, yanchor: 'top', bgcolor: 'rgba(255,255,255,0.85)' }
  return out
}

export function posteriorFigure(est: Estimate, trueV: number): Fig {
  const { grid, density } = est
  const width = Math.max(est.v_upper - est.v_lower, 0.5)
  const lo = Math.min(est.v_lower - 1.5 * width, trueV - 0.5 * width)
  const hi = Math.max(est.v_upper + 1.5 * width, trueV + 0.5 * width)
  const shownIdx: number[] = [], bandIdx: number[] = []
  grid.forEach((g, i) => {
    if (g >= lo && g <= hi) shownIdx.push(i)
    if (g >= est.v_lower && g <= est.v_upper) bandIdx.push(i)
  })
  const priorX = linspace(lo, hi, 200)
  const priorY = Array.from(priorX, (x) => Math.exp(logPrior([x])[0]) / (V_PRIOR_SD * Math.sqrt(2 * Math.PI)))
  const fig: Fig = {
    data: [
      { type: 'scatter', x: bandIdx.map((i) => grid[i]), y: bandIdx.map((i) => density[i]), fill: 'tozeroy', mode: 'none',
        fillcolor: 'rgba(227, 66, 98, 0.25)', hoverinfo: 'skip' },
      { type: 'scatter', x: shownIdx.map((i) => grid[i]), y: shownIdx.map((i) => density[i]), mode: 'lines',
        line: { color: COLOR, width: 2 }, hovertemplate: 'v %{x:.2f}<extra>Posterior</extra>' },
      { type: 'scatter', x: Array.from(priorX), y: priorY, mode: 'lines', line: { color: MUTED, width: 1, dash: 'dot' },
        hovertemplate: 'v %{x:.2f}<extra>Prior</extra>' },
    ],
    layout: {},
  }
  const estimateLeft = est.v <= trueV
  vline(fig, trueV, { color: TEXT, width: 1.5 }, 'true v', estimateLeft ? 'right' : 'left', { color: TEXT, size: 12 })
  vline(fig, est.v, { color: COLOR, width: 1.5, dash: 'dash' }, 'estimate (median)', estimateLeft ? 'left' : 'right', { color: COLOR, size: 12 })
  let maxShown = -Infinity
  for (const i of shownIdx) if (!Number.isNaN(density[i]) && density[i] > maxShown) maxShown = density[i]
  const top = Math.max(maxShown, Math.max(...priorY)) * 1.2
  fig.layout.xaxis = { title: { text: C.method_page.METRIC_LABELS.v }, range: [lo, hi] }
  fig.layout.yaxis = { title: { text: 'Posterior density' }, range: [0, top] }
  return base(fig)
}

export function summaryLine(b: number, k: number, counts: ArrayLike<number>, est: Estimate | null): string {
  const trueV = Math.log(b) - Math.log(k)
  let total = 0
  for (let i = 0; i < counts.length; i++) total += counts[i]
  const truth = format(SUMMARY, { b: fmtG(b), k: fmtG(k), mean: fmtG(b * k), v: trueV.toFixed(2), mrna: Math.trunc(total).toLocaleString('en-US'), cells: counts.length.toLocaleString('en-US') })
  if (est === null) return `${truth} ${format(SUMMARY_TOO_FEW, { min_counts: MIN_GENE_COUNTS })}`.trim()
  return (truth + ' ' + format(SUMMARY_ESTIMATE, { v: est.v.toFixed(2), lower: est.v_lower.toFixed(2), upper: est.v_upper.toFixed(2) })).trim()
}
// Python f'{x:.3g}' (the summary pre-formats these as strings).
import { pyFormat } from '../core/fmt'
const fmtG = (x: number) => pyFormat(x, '.3g')

// ── page ─────────────────────────────────────────────────────────────────────

export function init(): void {
  const bk = (): [number, number] => [Math.exp(input('method_log_b')), Math.exp(input('method_log_k'))]
  // Cells are redrawn only by "Draw new cells": its click count is the seed.
  let cache: { key: string; counts: Float64Array; est: Estimate | null } | null = null
  const cells = () => {
    const [b, k] = bk()
    const capture: number = input('method_capture'), n: number = input('method_cells'), seed: number = input('method_redraw')
    const key = [b, k, capture, n, seed].join('|')
    if (!cache || cache.key !== key) {
      const counts = sampleCells(b, k, capture, n, seed)
      cache = { key, counts, est: estimateV(counts, capture) }
    }
    return cache
  }
  const all = ['method_log_b', 'method_log_k', 'method_capture', 'method_cells', 'method_redraw']

  output('method_summary', all, () => {
    const [b, k] = bk()
    const { counts, est } = cells()
    const line = summaryLine(b, k, counts, est)
    return line ? h('p', { class: 'method-summary' }, line) : null
  })
  output('method_trace', ['method_log_b', 'method_log_k', 'method_redraw'], () => {
    const [b, k] = bk()
    return plotlyUi(traceFigure(b, k, input('method_redraw')))
  })
  output('method_snapshot', all, () => {
    const [b, k] = bk()
    return plotlyUi(snapshotFigure(cells().counts, b, k, input('method_capture')))
  })
  output('method_posterior', all, () => {
    const { est } = cells()
    need(est, TOO_FEW)
    return plotlyUi(posteriorFigure(est!, input('method_log_b') - input('method_log_k')))
  })
}
