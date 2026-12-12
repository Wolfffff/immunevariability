// Browse an analysis: modules/plot_results.py's volcano, ranking, comparison,
// knockdown and screen-link builders, and app.py's Results server logic
// (res_typed_genes, res_highlight, _fdr, caption composition) as plain functions.
// Each builder returns [figure | null, caption], like its Python original.
import { C, D, text } from '../core/constants'
import { loadGenes, loadGeneSets, loadResults, type Row } from '../core/data'
import { format, pyFormat } from '../core/fmt'
import { req } from '../core/output'
import { applyPlotTheme, type Fig } from '../core/plot'
import { median, npRound } from '../core/stats'

const PR = C.plot_results
const RD = C.results_data
const MUTED: string = PR.MUTED
const TEXT: string = PR.TEXT
const UP_COLOR: string = PR.UP_COLOR
const DOWN_COLOR: string = PR.DOWN_COLOR
const NS_COLOR: string = PR.NS_COLOR
const RING_COLOR: string = PR.RING_COLOR
const P_AXIS_LABEL: string = PR.P_AXIS_LABEL
const P_FLOOR: number = PR.P_FLOOR
const HEALTHY: string = RD.HEALTHY
const AGE: string = RD.AGE
const DISEASES: string[] = RD.DISEASES
const KNOCKDOWN_SCORES: string = RD.KNOCKDOWN_SCORES
const SCREEN_LINKS: string = RD.SCREEN_LINKS
const SHARED_CONTROL_ANALYSES = new Set<string>(RD.SHARED_CONTROL_ANALYSES)
const TABLE_LINK_FDR: number = RD.TABLE_LINK_FDR
const CAP: Record<string, string> = PR._CAPTIONS
const MIN_SHARED_GENES: number = PR.MIN_SHARED_GENES
const RANKING_END_FRACTION: number = PR.RANKING_END_FRACTION
const NOT_IN_RESULTS: string = text('analysis.not_in_results')
const CLICK_POINT: string = text('analysis.click_point')

type GeneSet = ReadonlySet<string>

const num = (v: any): number => (v === null || v === undefined ? NaN : v)
/** `a < b` where a missing value (null, NaN) compares False, as in pandas. */
const lt = (a: any, b: number): boolean => typeof a === 'number' && a < b
const unique = <T,>(a: T[]): number => new Set(a).size
const fmtG = (v: number) => pyFormat(v, 'g')
const fmtInt = (v: number) => pyFormat(v, ',')

/** results_data.value_label */
export function valueLabel(analysis: string): string {
  if (analysis === HEALTHY) return 'Variability rank in healthy people (0 to 1)'
  if (analysis === AGE) return 'Change in variability (Δv) per year of age'
  return `Change in variability (Δv) with ${analysis}`
}

/** results_data.analysis_values: one value per (gene, cell_type). */
export function analysisValues(analysis: string, healthyRanking: Row[], effects: Row[]): Row[] {
  if (analysis === HEALTHY) {
    return healthyRanking.map((r) => ({ gene: r.gene, value: r.avg_rank, cell_type: null, fdr: NaN }))
  }
  return effects.filter((r) => r.analysis === analysis)
    .map((r) => ({ gene: r.gene, cell_type: r.cell_type, value: r.beta, fdr: r.fdr }))
}

// ── Shared helpers (_effect_hover, _customdata, _points, _overlay_traces, _where) ──

function effectHover(df: Row[], valueName: string): [string[], string] {
  const columns = ['gene', 'cell', 'pval', 'fdr']
  let template = `<b>%{customdata[0]}</b><br>%{customdata[1]}<br>${valueName}: %{x:.3g}`
    + '<br>p: %{customdata[2]:.2g}<br>FDR: %{customdata[3]:.2g}'
  if (df.some((r) => r.n_datasets !== null && r.n_datasets !== undefined && !Number.isNaN(r.n_datasets))) {
    columns.push('n_datasets', 'n_cases', 'n_controls')
    template += '<br>Datasets: %{customdata[4]}<br>Cases: %{customdata[5]}<br>Controls: %{customdata[6]}'
  }
  return [columns, template + '<extra></extra>']
}

function customdata(df: Row[], columns: string[]): any[][] {
  return df.map((r) => columns.map((c) => {
    const v = r[c]
    return v === undefined || v === null || (typeof v === 'number' && Number.isNaN(v)) ? null : v
  }))
}

// Four decimals is finer than any axis shows.
function points(df: Row[], x: string, y: string): { x: number[]; y: number[] } {
  return { x: df.map((r) => npRound(r[x], 4)), y: df.map((r) => npRound(r[y], 4)) }
}

function overlayTraces(
  fig: Fig, df: Row[], x: string, y: string, highlightGenes: GeneSet, highlightLabel: string,
  yourGenes: string[], columns: string[], template: string,
): void {
  if (highlightGenes.size) {
    const hit = df.filter((r) => highlightGenes.has(r.gene))
    fig.data.push({
      ...points(hit, x, y), mode: 'markers', type: 'scattergl',
      marker: { size: 10, color: 'rgba(0,0,0,0)', line: { color: RING_COLOR, width: 1.5 } },
      name: `${highlightLabel} (${unique(hit.map((r) => r.gene))} of ${highlightGenes.size} genes)`,
      customdata: customdata(hit, columns), hovertemplate: template,
    })
  }
  if (yourGenes.length) {
    const mine = new Set(yourGenes)
    const sel = df.filter((r) => mine.has(r.gene))
    if (sel.length) {
      fig.data.push({
        ...points(sel, x, y), mode: 'markers+text', type: 'scatter',
        marker: { size: 16, color: 'rgba(0,0,0,0)', line: { color: RING_COLOR, width: 3 } },
        text: sel.map((r) => r.gene), textposition: 'top center',
        textfont: { size: 12, color: TEXT }, name: 'Your genes',
        customdata: customdata(sel, columns), hovertemplate: template,
      })
    }
  }
}

const where = (cellType: string): string => (cellType === 'All' ? CAP.all_cell_types : cellType)

function newFig(): Fig { return { data: [], layout: {} } }
function addAnnotation(fig: Fig, a: any): void { (fig.layout.annotations ??= []).push(a) }
function addShape(fig: Fig, s: any): void { (fig.layout.shapes ??= []).push(s) }
/** fig.add_hline(y, line=..., annotation_text=..., annotation_position='top left') */
function addHline(fig: Fig, y: number, line: any, annotation?: { text: string; font: any }): void {
  addShape(fig, { line, type: 'line', x0: 0, x1: 1, xref: 'x domain', y0: y, y1: y, yref: 'y' })
  if (annotation) {
    addAnnotation(fig, {
      font: annotation.font, showarrow: false, text: annotation.text, x: 0, xanchor: 'left',
      xref: 'x domain', y, yanchor: 'bottom', yref: 'y',
    })
  }
}
/** fig.add_vline(x, line=...) */
function addVline(fig: Fig, x: number, line: any): void {
  addShape(fig, { line, type: 'line', x0: x, x1: x, xref: 'x', y0: 0, y1: 1, yref: 'y domain' })
}
function updateAxis(fig: Fig, axis: 'xaxis' | 'yaxis', props: any): void {
  const { title, ...rest } = props
  fig.layout[axis] = { ...(fig.layout[axis] ?? {}), ...rest, ...(title === undefined ? {} : { title: { text: title } }) }
}
const MARGIN = { l: 60, r: 20, t: 20, b: 50 }
const labelAnnotation = (x: number, y: number, label: string, arrowcolor: string, ax: number, ay: number, font: any): any => ({
  x, y, text: label, showarrow: true, arrowhead: 0, arrowwidth: 0.8, arrowcolor, ax, ay, font,
})
const LABEL_FONT = { size: 11, color: TEXT }

/** DataFrame.nsmallest / nlargest on one column (ties: first occurrence). */
function nExtreme(rows: Row[], col: string, n: number, smallest: boolean): Row[] {
  if (n <= 0) return []
  const sorted = rows.filter((r) => !Number.isNaN(r[col]))
    .sort((a, b) => (smallest ? a[col] - b[col] : b[col] - a[col]))
  return sorted.slice(0, n)
}

// ── Volcano ──────────────────────────────────────────────────────────────────

export function buildVolcano(
  rows: Row[], analysis: string, cellType: string, fdrThreshold: number, nLabels: number,
  highlightGenes: GeneSet, highlightLabel: string, yourGenes: string[],
): [Fig | null, string] {
  if (!rows.length) return [null, format(CAP.no_results, { analysis, where: where(cellType) })]
  const df: Row[] = rows.map((r) => ({
    ...r, neg_log10_p: -Math.log10(Math.max(r.pval, P_FLOOR)), cell: String(r.cell_type ?? 'All cell types'),
  }))
  const valueName = valueLabel(analysis)
  const [columns, template] = effectHover(df, valueName)
  const significant = df.map((r) => lt(r.fdr, fdrThreshold))

  const fig = newFig()
  const perCellType = df.every((r) => r.cell_type !== null && r.cell_type !== undefined) && unique(df.map((r) => r.cell_type)) > 1
  if (perCellType) {
    const present = new Set(df.map((r) => r.cell_type))
    for (const ct of D.all_cell_types.filter((c) => present.has(c))) {
      const part = df.filter((r) => r.cell_type === ct)
      fig.data.push({
        ...points(part, 'beta', 'neg_log10_p'), mode: 'markers', name: ct, type: 'scattergl',
        marker: { size: 6, color: D.ct_colors[ct], opacity: part.map((r) => (lt(r.fdr, fdrThreshold) ? 0.95 : 0.35)) },
        customdata: customdata(part, columns), hovertemplate: template,
      })
    }
  } else {
    const groups: [string, boolean[], string][] = [
      ['Not significant', significant.map((s) => !s), NS_COLOR],
      ['More variable', df.map((r, i) => significant[i] && r.beta > 0), UP_COLOR],
      ['Less variable', df.map((r, i) => significant[i] && r.beta < 0), DOWN_COLOR],
    ]
    for (const [name, mask, color] of groups) {
      const part = df.filter((_, i) => mask[i])
      fig.data.push({
        ...points(part, 'beta', 'neg_log10_p'), mode: 'markers', name: `${name} (${fmtInt(part.length)})`, type: 'scattergl',
        marker: { size: 6, color, opacity: 0.8 },
        customdata: customdata(part, columns), hovertemplate: template,
      })
    }
  }

  overlayTraces(fig, df, 'beta', 'neg_log10_p', highlightGenes, highlightLabel, yourGenes, columns, template)

  // Label the most significant rows that pass the threshold.
  const sig = df.filter((_, i) => significant[i])
  for (const row of nExtreme(sig, 'pval', nLabels, true)) {
    if (yourGenes.includes(row.gene)) continue // already labelled by its own marker
    addAnnotation(fig, labelAnnotation(row.beta, row.neg_log10_p, row.gene, MUTED, row.beta >= 0 ? 18 : -18, -14, LABEL_FONT))
  }

  // The FDR threshold as a p-value line: the largest p among the significant rows.
  if (sig.length) {
    const pLine = -Math.log10(Math.max(Math.max(...sig.map((r) => r.pval)), P_FLOOR))
    addHline(fig, pLine, { color: MUTED, width: 1, dash: 'dot' },
      { text: `FDR ${fmtG(fdrThreshold)}`, font: { size: 11, color: MUTED } })
  }
  addVline(fig, 0, { color: MUTED, width: 1 })

  updateAxis(fig, 'xaxis', { title: valueName })
  updateAxis(fig, 'yaxis', { title: P_AXIS_LABEL, rangemode: 'tozero' })
  fig.layout.margin = { ...MARGIN }
  fig.layout.uirevision = analysis

  const nUp = df.filter((r, i) => significant[i] && r.beta > 0).length
  const nDown = df.filter((r, i) => significant[i] && r.beta < 0).length
  const caption = format(CAP.volcano, {
    analysis, where: where(cellType), tested: fmtInt(df.length), up: fmtInt(nUp), down: fmtInt(nDown), fdr: fmtG(fdrThreshold),
  })
  return [applyPlotTheme(fig, { yGrid: true }), caption]
}

// ── Healthy ranking ──────────────────────────────────────────────────────────

/** 04's _consistency_front: walking from the most extreme gene inward, keep each
 *  gene whose SD is below that of every more extreme gene. `ordered` is already
 *  sorted from the most extreme gene. */
function consistencyFront(ordered: Row[]): Row[] {
  const out: Row[] = []
  let lowest = Infinity
  for (const r of ordered) {
    if (r.std_rank < lowest) out.push(r)
    lowest = Math.min(lowest, r.std_rank)
  }
  return out
}

export function buildRanking(
  df: Row[], highlightGenes: GeneSet, highlightLabel: string, yourGenes: string[],
): [Fig, string] {
  const columns = ['gene', 'median_log_mu', 'n']
  const template = '<b>%{customdata[0]}</b><br>Mean rank: %{x:.3g}<br>SD of rank: %{y:.3g}'
    + '<br>Mean expression (log μ): %{customdata[1]:.3g}'
    + '<br>Ranks behind it: %{customdata[2]:,}<extra></extra>'

  const fig = newFig()
  fig.data.push({
    ...points(df, 'avg_rank', 'std_rank'), mode: 'markers', name: `All genes (${fmtInt(df.length)})`, type: 'scattergl',
    marker: { size: 4, color: NS_COLOR, opacity: 0.8 },
    customdata: customdata(df, columns), hovertemplate: template,
  })

  const nEnd = npRound(RANKING_END_FRACTION * df.length, 0)
  const lowEnd = nExtreme(df, 'avg_rank', nEnd, true)       // most extreme (lowest rank) first
  const highEnd = nExtreme(df, 'avg_rank', nEnd, false)     // most extreme (highest rank) first
  const ends: [string, Row[], string, number][] = [
    ['Least variable, most consistent', consistencyFront(lowEnd), DOWN_COLOR, 40],
    ['Most variable, most consistent', consistencyFront(highEnd), UP_COLOR, -40],
  ]
  for (const [name, front, color, labelDx] of ends) {
    fig.data.push({
      ...points(front, 'avg_rank', 'std_rank'), mode: 'markers', name, type: 'scatter',
      marker: { size: 7, color },
      customdata: customdata(front, columns), hovertemplate: template,
    })
    for (const row of front) {
      if (yourGenes.includes(row.gene)) continue // labelled by its own ring
      addAnnotation(fig, {
        ...labelAnnotation(row.avg_rank, Math.log10(row.std_rank), row.gene, color, labelDx, 0, { size: 11, color }),
        xanchor: labelDx > 0 ? 'left' : 'right',
      })
    }
  }

  overlayTraces(fig, df, 'avg_rank', 'std_rank', highlightGenes, highlightLabel, yourGenes, columns, template)
  updateAxis(fig, 'xaxis', { title: 'Mean variability rank across datasets', range: [-0.03, 1.03] })
  const std = df.map((r) => r.std_rank)
  updateAxis(fig, 'yaxis', {
    title: 'SD of variability rank', type: 'log',
    range: [Math.log10(Math.max(...std) * 1.1), Math.log10(Math.min(...std) / 1.3)],
  })
  fig.layout.margin = { ...MARGIN }
  fig.layout.uirevision = HEALTHY

  const hit = df.filter((r) => highlightGenes.has(r.gene))
  const highlight = hit.length
    ? format(CAP.ranking_highlight, { median: pyFormat(median(hit.map((r) => r.avg_rank)), '.2f'), n: hit.length })
    : ''
  const caption = format(CAP.ranking, {
    genes: fmtInt(df.length), median: pyFormat(median(df.map((r) => r.avg_rank)), '.2f'), highlight,
  })
  return [applyPlotTheme(fig, { yGrid: true }), caption]
}

// ── Comparison ───────────────────────────────────────────────────────────────

/** scipy.stats.spearmanr's rho: Pearson correlation of the average ranks. (No
 *  p-value: the page shows none.) */
export function averageRanks(v: ArrayLike<number>): Float64Array {
  const n = v.length
  const order = Array.from({ length: n }, (_, i) => i).sort((a, b) => v[a] - v[b])
  const ranks = new Float64Array(n)
  for (let i = 0; i < n;) {
    let j = i
    while (j + 1 < n && v[order[j + 1]] === v[order[i]]) j++
    const avg = (i + j) / 2 + 1
    for (let k = i; k <= j; k++) ranks[order[k]] = avg
    i = j + 1
  }
  return ranks
}
export function spearmanRho(x: ArrayLike<number>, y: ArrayLike<number>): number {
  const n = x.length
  if (n < 2) return NaN
  const rx = averageRanks(x), ry = averageRanks(y)
  let mx = 0, my = 0
  for (let i = 0; i < n; i++) { mx += rx[i]; my += ry[i] }
  mx /= n; my /= n
  let sxy = 0, sxx = 0, syy = 0
  for (let i = 0; i < n; i++) {
    const dx = rx[i] - mx, dy = ry[i] - my
    sxy += dx * dy; sxx += dx * dx; syy += dy * dy
  }
  if (sxx === 0 || syy === 0) return NaN
  return Math.max(-1, Math.min(1, sxy / Math.sqrt(sxx * syy)))
}

/** Python f'{rho:.2f}' (nan for no correlation). */
const fmtRho = (rho: number) => (Number.isNaN(rho) ? 'nan' : pyFormat(rho, '.2f'))

export function buildComparison(
  xDf: Row[], yDf: Row[], xAnalysis: string, yAnalysis: string, cellType: string, fdrThreshold: number,
  nLabels: number, highlightGenes: GeneSet, highlightLabel: string, yourGenes: string[],
): [Fig | null, string] {
  if (xAnalysis === yAnalysis) return [null, CAP.same_analysis]
  // Match on cell type when both analyses have one; the healthy ranking and age
  // are per gene, so their value repeats over the other side's cell types.
  const has = (r: Row) => r.cell_type !== null && r.cell_type !== undefined
  const bothPerCellType = xDf.every(has) && yDf.every(has)
  const key = (r: Row) => (bothPerCellType ? `${r.gene}\u0000${r.cell_type}` : r.gene)
  // pandas inner merge: the left (y) rows in order, each with its right (x) matches in order.
  const right = new Map<string, Row[]>()
  for (const r of xDf) {
    const k = key(r)
    const list = right.get(k)
    if (list) list.push(r); else right.set(k, [r])
  }
  let merged: Row[] = []
  for (const yr of yDf) {
    for (const xr of right.get(key(yr)) ?? []) {
      merged.push({
        gene: yr.gene, cell_type: bothPerCellType ? yr.cell_type : (has(yr) ? yr.cell_type : (has(xr) ? xr.cell_type : null)),
        value_y: yr.value, fdr_y: yr.fdr, value_x: xr.value, fdr_x: xr.fdr,
      })
    }
  }
  if (cellType !== 'All' && merged.some(has)) merged = merged.filter((r) => r.cell_type === cellType)
  if (merged.length < MIN_SHARED_GENES) {
    return [null, format(CAP.too_few_shared, { min_genes: MIN_SHARED_GENES, where: where(cellType) })]
  }
  const hasCellType = merged.some(has)
  for (const r of merged) r.cell = String(r.cell_type ?? 'All cell types')

  const sigX = merged.map((r) => lt(r.fdr_x, fdrThreshold)) // NaN (healthy ranking) compares False
  const sigY = merged.map((r) => lt(r.fdr_y, fdrThreshold))
  const columns = ['gene', 'cell']
  const template = `<b>%{customdata[0]}</b><br>%{customdata[1]}<br>${xAnalysis}: %{x:.3g}`
    + `<br>${yAnalysis}: %{y:.3g}<extra></extra>`

  const fig = newFig()
  const groups: { name: string; mask: boolean[]; symbol: string; color: string; size: number }[] = [
    { name: 'Neither', mask: merged.map((_, i) => !sigX[i] && !sigY[i]), symbol: 'circle', color: NS_COLOR, size: 5 },
    { name: `${xAnalysis} only`, mask: merged.map((_, i) => sigX[i] && !sigY[i]), symbol: 'triangle-right', color: '#5f5f5f', size: 8 },
    { name: `${yAnalysis} only`, mask: merged.map((_, i) => !sigX[i] && sigY[i]), symbol: 'triangle-up', color: '#5f5f5f', size: 8 },
    { name: 'Both', mask: merged.map((_, i) => sigX[i] && sigY[i]), symbol: 'diamond', color: TEXT, size: 9 },
  ]
  const groupNames = groups.map((g) => {
    const n = g.mask.filter(Boolean).length
    return `Significant in ${g.name === 'Neither' || g.name === 'Both' ? g.name.toLowerCase() : g.name} (${fmtInt(n)})`
  })
  const perCellType = merged.every(has) && unique(merged.map((r) => r.cell_type)) > 1
  if (perCellType) {
    const symbol = merged.map(() => 'circle')
    const size = merged.map(() => 5)
    for (const g of groups) {
      g.mask.forEach((m, i) => { if (m) { symbol[i] = g.symbol; size[i] = g.size } })
    }
    const significant = merged.map((_, i) => sigX[i] || sigY[i])
    const present = new Set(merged.map((r) => r.cell_type))
    for (const ct of D.all_cell_types.filter((c) => present.has(c))) {
      const idx = merged.map((r, i) => (r.cell_type === ct ? i : -1)).filter((i) => i >= 0)
      const part = idx.map((i) => merged[i])
      fig.data.push({
        ...points(part, 'value_x', 'value_y'), mode: 'markers', name: ct, legendgroup: ct, showlegend: false, type: 'scattergl',
        marker: {
          size: idx.map((i) => size[i]), symbol: idx.map((i) => symbol[i]), color: D.ct_colors[ct],
          opacity: idx.map((i) => (significant[i] ? 0.95 : 0.35)),
        },
        customdata: customdata(part, columns), hovertemplate: template,
      })
      // The legend would draw the first point's shape and opacity; a key of its
      // own is a plain circle, and its group still hides the cell type on a click.
      fig.data.push({
        x: [null], y: [null], mode: 'markers', name: ct, legendgroup: ct, hoverinfo: 'skip', type: 'scatter',
        marker: { size: 7, symbol: 'circle', color: D.ct_colors[ct] },
      })
    }
    // Shape keys only: an empty trace draws its legend entry and nothing else.
    groups.forEach((g, k) => {
      if (g.mask.some(Boolean)) {
        fig.data.push({
          x: [null], y: [null], mode: 'markers', name: groupNames[k], hoverinfo: 'skip', type: 'scatter',
          marker: { size: g.size, symbol: g.symbol, color: '#5f5f5f' },
        })
      }
    })
  } else {
    groups.forEach((g, k) => {
      if (g.mask.some(Boolean)) {
        const part = merged.filter((_, i) => g.mask[i])
        fig.data.push({
          ...points(part, 'value_x', 'value_y'), mode: 'markers', name: groupNames[k], type: 'scattergl',
          marker: { size: g.size, color: g.color, symbol: g.symbol, opacity: 0.85 },
          customdata: customdata(part, columns), hovertemplate: template,
        })
      }
    })
  }
  overlayTraces(fig, merged, 'value_x', 'value_y', highlightGenes, highlightLabel, yourGenes, columns, template)

  // Label the top hits among points significant in either analysis: those
  // significant in both first, then by the larger of the two FDRs.
  const candidates = merged.map((r, i) => ({
    r, nSig: sigX[i] && sigY[i] ? 1 : 0,
    combined: Math.max(...[r.fdr_x, r.fdr_y].filter((v) => typeof v === 'number' && !Number.isNaN(v)).concat([])),
  })).filter((_, i) => sigX[i] || sigY[i])
  candidates.sort((a, b) => b.nSig - a.nSig || a.combined - b.combined)
  for (const { r } of candidates.slice(0, nLabels)) {
    if (yourGenes.includes(r.gene)) continue // already labelled by its own marker
    addAnnotation(fig, labelAnnotation(r.value_x, r.value_y, r.gene, MUTED, r.value_x >= 0 ? 18 : -18, -14, LABEL_FONT))
  }
  if (xAnalysis !== HEALTHY) addVline(fig, 0, { color: MUTED, width: 1 })
  if (yAnalysis !== HEALTHY) addHline(fig, 0, { color: MUTED, width: 1 })
  updateAxis(fig, 'xaxis', { title: valueLabel(xAnalysis) })
  updateAxis(fig, 'yaxis', { title: valueLabel(yAnalysis) })
  fig.layout.margin = { ...MARGIN }

  const rho = spearmanRho(merged.map((r) => r.value_x), merged.map((r) => r.value_y))
  let caption = format(CAP.comparison, {
    y_analysis: yAnalysis, x_analysis: xAnalysis, where: hasCellType ? `, ${where(cellType)}` : '',
    rho: fmtRho(rho), points: fmtInt(merged.length), fdr: fmtG(fdrThreshold),
  })
  if (SHARED_CONTROL_ANALYSES.has(xAnalysis) && SHARED_CONTROL_ANALYSES.has(yAnalysis)) {
    caption += ' ' + CAP.shared_controls
  }
  return [applyPlotTheme(fig, { yGrid: true, xGrid: true }), caption]
}

// ── CRISPRi screen (Table S4) ────────────────────────────────────────────────

export function buildKnockdownScores(
  rows: Row[], highlightGenes: GeneSet, highlightLabel: string, yourGenes: string[],
): [Fig, string] {
  // `gene` is the knocked-down gene, so rings, clicks and typed genes work as elsewhere.
  const df: Row[] = rows.map((r) => ({ ...r, gene: r.knockdown }))
  const columns = ['gene', 'n_genes', 'n_donors']
  const template = '<b>%{customdata[0]} knockdown</b><br>Effect on variability: %{y:.3g}'
    + '<br>Effect on mean expression: %{x:.3g}'
    + '<br>Genes scored: %{customdata[1]:,}<br>Donors: %{customdata[2]}<extra></extra>'
  const regulator = df.map((r) => !!r.annotated_regulator)
  const nReg = regulator.filter(Boolean).length

  const fig = newFig()
  // Annotated regulators differ by marker shape and shade, not by a new hue.
  const groups: [string, boolean[], string, string, number][] = [
    [`Other knockdowns (${fmtInt(df.length - nReg)})`, regulator.map((g) => !g), 'circle', NS_COLOR, 5],
    [`Annotated regulators, TFLink (${fmtInt(nReg)})`, regulator, 'diamond', MUTED, 7],
  ]
  for (const [name, mask, symbol, color, size] of groups) {
    const part = df.filter((_, i) => mask[i])
    fig.data.push({
      ...points(part, 'mu_score', 'score'), mode: 'markers', name, type: 'scattergl',
      marker: { size, color, symbol, opacity: 0.8 },
      customdata: customdata(part, columns), hovertemplate: template,
    })
  }
  overlayTraces(fig, df, 'mu_score', 'score', highlightGenes, highlightLabel, yourGenes, columns, template)
  addHline(fig, 0, { color: MUTED, width: 1 })
  addVline(fig, 0, { color: MUTED, width: 1 })
  updateAxis(fig, 'xaxis', { title: 'Effect on mean expression (mean z of log μ)' })
  updateAxis(fig, 'yaxis', { title: 'Effect on variability (mean z of v)' })
  fig.layout.margin = { ...MARGIN }

  const caption = format(CAP.knockdowns, { knockdowns: fmtInt(df.length) })
  return [applyPlotTheme(fig, { yGrid: true, xGrid: true }), caption]
}

export function buildScreenLinks(
  links: Row[], fdrThreshold: number, nLabels: number, highlightGenes: GeneSet, highlightLabel: string,
  yourGenes: string[],
): [Fig | null, string] {
  const df = links.filter((r) => lt(r.fdr, fdrThreshold))
  if (!df.length) return [null, format(CAP.no_links, { fdr: fmtG(fdrThreshold) })]
  const columns = ['gene', 'knockdown', 'effect_size', 'n_donors', 'fdr']
  const template = '<b>%{customdata[1]} knockdown, %{customdata[0]}</b>'
    + '<br>Change in variability (Δv): %{customdata[2]:.3g}'
    + '<br>Link statistic for v: %{y:.3g}<br>Link statistic for mean: %{x:.3g}'
    + '<br>Donors: %{customdata[3]}<br>FDR: %{customdata[4]:.2g}<extra></extra>'

  // Few links are drawn large and solid; thousands smaller and fainter.
  const [markerSize, markerOpacity] = df.length <= 500 ? [8, 0.85] : [5, 0.5]
  const fig = newFig()
  const groups: [string, (r: Row) => boolean, string][] = [
    ['More variable', (r) => r.effect_size > 0, UP_COLOR],
    ['Less variable', (r) => r.effect_size < 0, DOWN_COLOR],
  ]
  for (const [name, pick, color] of groups) {
    const part = df.filter(pick)
    fig.data.push({
      ...points(part, 't_log_mu', 't'), mode: 'markers', name: `${name} (${fmtInt(part.length)})`, type: 'scattergl',
      marker: { size: markerSize, color, opacity: markerOpacity },
      customdata: customdata(part, columns), hovertemplate: template,
    })
  }
  // Rings and typed genes match the gene whose variability changes.
  overlayTraces(fig, df, 't_log_mu', 't', highlightGenes, highlightLabel, yourGenes, columns, template)
  const byT = df.map((r) => ({ r, a: Math.abs(r.t) })).sort((p, q) => q.a - p.a).slice(0, Math.max(0, nLabels))
  for (const { r: row } of byT) {
    if (yourGenes.includes(row.gene)) continue // labelled by its own ring
    addAnnotation(fig, labelAnnotation(row.t_log_mu, row.t, `${row.knockdown} knockdown, ${row.gene}`, MUTED,
      row.t_log_mu >= 0 ? 18 : -18, -14, LABEL_FONT))
  }
  addHline(fig, 0, { color: MUTED, width: 1 })
  addVline(fig, 0, { color: MUTED, width: 1 })
  updateAxis(fig, 'xaxis', { title: 'Effect on mean expression (link statistic, log μ)' })
  updateAxis(fig, 'yaxis', { title: 'Effect on variability (link statistic, v)' })
  fig.layout.margin = { ...MARGIN }

  let caption = format(CAP.links, { links: fmtInt(df.length), fdr: fmtG(fdrThreshold) })
  if (fdrThreshold > TABLE_LINK_FDR) {
    caption += ' ' + format(CAP.links_table_cutoff, { table_fdr: fmtG(TABLE_LINK_FDR) })
  }
  return [applyPlotTheme(fig, { yGrid: true, xGrid: true }), caption]
}

// ── app.py's Results server logic ────────────────────────────────────────────

export interface ResInputs {
  res_analysis: string
  res_mode: string | null
  res_compare: string
  res_cell_type: string
  res_gene_set: string
  res_custom_genes: string
  res_fdr: number | null
  res_n_labels: number
}

/** app.py _short */
export function short(name: string, limit = 48): string {
  const chars = Array.from(name)
  return chars.length <= limit ? name : chars.slice(0, limit - 1).join('') + '…'
}

/** app.py _fdr (req: 0 < value <= 1). */
export function fdrValue(value: number | null): number {
  req(value !== null && value !== undefined && !Number.isNaN(value) && value > 0 && value <= 1)
  return value as number
}

/** app.py res_typed_genes: typed genes found in the results, and those not found. */
export function typedGenes(typedText: string, resultGenes: string[]): [string[], string[]] {
  const upper = new Map<string, string>()
  for (const g of resultGenes) upper.set(g.toUpperCase(), g)
  const typed = (typedText || '').split(/[\s,;]+/).filter((t) => t)
  return [
    typed.filter((t) => upper.has(t.toUpperCase())).map((t) => upper.get(t.toUpperCase())!),
    typed.filter((t) => !upper.has(t.toUpperCase())),
  ]
}

export interface ResView { fig: Fig | null; caption: string; zoom: boolean }

/** app.py res_plot: the figure and its caption (or, with no figure, the message). */
export async function resultsView(inp: ResInputs): Promise<ResView> {
  const analysis = inp.res_analysis
  const fdr = fdrValue(inp.res_fdr)
  const [geneSets, genes] = await Promise.all([loadGeneSets(), loadGenes()])
  const term = inp.res_gene_set
  const [highlightGenes, highlightLabel]: [GeneSet, string] = term ? [new Set(geneSets[term]), short(term)] : [new Set(), '']
  const [yourGenes, missing] = typedGenes(inp.res_custom_genes, genes.result_genes)
  const cellTypeInput = inp.res_cell_type || 'All'
  let zoom = false // only the volcano zooms
  let fig: Fig | null, caption: string
  if (analysis === KNOCKDOWN_SCORES) {
    [fig, caption] = buildKnockdownScores(await loadResults('knockdown_scores'), highlightGenes, highlightLabel, yourGenes)
  } else if (analysis === SCREEN_LINKS) {
    [fig, caption] = buildScreenLinks(await loadResults('screen_links'), fdr, inp.res_n_labels, highlightGenes, highlightLabel, yourGenes)
  } else if (inp.res_mode === 'compare') {
    // The mode buttons are hidden for the screen's analyses, so a stale 'compare'
    // is only read for the gene analyses.
    const [healthy, effects] = await Promise.all([loadResults('healthy_ranking'), loadResults('effects')])
    ;[fig, caption] = buildComparison(
      analysisValues(inp.res_compare, healthy, effects), analysisValues(analysis, healthy, effects),
      inp.res_compare, analysis, cellTypeInput, fdr, inp.res_n_labels, highlightGenes, highlightLabel, yourGenes,
    )
  } else if (analysis === HEALTHY) {
    [fig, caption] = buildRanking(await loadResults('healthy_ranking'), highlightGenes, highlightLabel, yourGenes)
  } else {
    let df = (await loadResults('effects')).filter((r) => r.analysis === analysis)
    const cellType = DISEASES.includes(analysis) ? cellTypeInput : 'All'
    if (cellType !== 'All') df = df.filter((r) => r.cell_type === cellType)
    ;[fig, caption] = buildVolcano(df, analysis, cellType, fdr, inp.res_n_labels, highlightGenes, highlightLabel, yourGenes)
    zoom = true
  }
  if (fig === null) return { fig, caption, zoom }
  if (missing.length) caption += ' ' + format(NOT_IN_RESULTS, { genes: missing.join(', ') })
  caption += ' ' + CLICK_POINT
  return { fig, caption, zoom }
}
