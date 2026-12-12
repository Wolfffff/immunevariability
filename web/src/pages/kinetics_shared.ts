// Burst kinetics pages (per gene, per sample): plot_tab1.build_tab1_scatter and
// the data selection of app.py "Tab 1" / "Tab 2", plus the All/None filter links.
import {
  ALL_CELL_TYPES, ALL_CONDITION_GROUPS, ALL_DATASETS, C, COLUMN_LABELS, DATASET_GROUPS, METRIC_LABELS,
  groupId, text,
} from '../core/constants'
import { D } from '../core/constants'
import { loadGenes, loadPersample, loadVSummary } from '../core/data'
import { format } from '../core/fmt'
import { input, onInputChange, updateCheckboxGroup } from '../core/inputs'
import { need } from '../core/output'
import { applyPlotTheme, categoryColors, type Fig } from '../core/plot'
import { f32, npRound, quantile, shuffledIndices } from '../core/stats'

const P: any = C.plot_tab1
const POOLED_BY: Record<string, string> = P._POOLED_BY

// ── A small column table (the pandas frames of plot_tab1) ─────────────────────

type Num = ArrayLike<number>
export interface Frame {
  n: number
  isSample: boolean
  str: Record<string, string[]>
  num: Record<string, Num>
}

function gather(df: Frame, idx: ArrayLike<number>): Frame {
  const n = idx.length
  const str: Record<string, string[]> = {}
  const num: Record<string, Num> = {}
  for (const [k, col] of Object.entries(df.str)) {
    const out = new Array<string>(n)
    for (let i = 0; i < n; i++) out[i] = col[idx[i]]
    str[k] = out
  }
  for (const [k, col] of Object.entries(df.num)) {
    const out = new Float64Array(n)
    for (let i = 0; i < n; i++) out[i] = col[idx[i]]
    num[k] = out
  }
  return { n, isSample: df.isSample, str, num }
}

/** pandas median of one group (NaNs skipped), as the float32 column holds it. */
function medianOf(values: number[]): number {
  const a = values.filter((x) => !Number.isNaN(x)).sort((p, q) => p - q)
  if (a.length === 0) return NaN
  const m = a.length >> 1
  return f32(a.length % 2 ? a[m] : (a[m - 1] + a[m]) / 2)
}

/** groupby(keys, sort=False, observed=True).agg(median of each column in `medians`, sum of `sums`). */
function groupMedians(df: Frame, keys: string[], medians: Record<string, string>, sums: string[] = []): Frame {
  const groups = new Map<string, { row: number; vals: number[][]; sums: number[] }>()
  for (let i = 0; i < df.n; i++) {
    let key = ''
    for (const k of keys) key += df.str[k][i] + '\u0001'
    let g = groups.get(key)
    if (!g) {
      g = { row: i, vals: Object.values(medians).map(() => []), sums: sums.map(() => 0) }
      groups.set(key, g)
    }
    Object.values(medians).forEach((src, j) => g!.vals[j].push(df.num[src][i]))
    sums.forEach((src, j) => { g!.sums[j] += df.num[src][i] })
  }
  const n = groups.size
  const str: Record<string, string[]> = {}
  for (const k of keys) str[k] = new Array(n)
  const num: Record<string, Float64Array> = {}
  for (const out of Object.keys(medians)) num[out] = new Float64Array(n)
  for (const s of sums) num[s] = new Float64Array(n)
  let r = 0
  for (const g of groups.values()) {
    for (const k of keys) str[k][r] = df.str[k][g.row]
    Object.keys(medians).forEach((out, j) => { num[out][r] = medianOf(g.vals[j]) })
    sums.forEach((s, j) => { num[s][r] = g.sums[j] })
    r++
  }
  return { n, isSample: df.isSample, str, num }
}

// ── Data preparation ──────────────────────────────────────────────────────────

/** plot_tab1._prepare_plot_df */
function preparePlotDf(df: Frame, splitCt: boolean, splitDs: boolean): Frame {
  if (splitCt && splitDs) {
    return {
      ...df,
      num: {
        v: df.num.median_v, log_b: df.num.median_log_b, log_k: df.num.median_log_k,
        log_mu: df.num.median_log_mu, n_samples: df.num.n_samples,
      },
    }
  }
  const keys = ['gene']
  if (splitCt) keys.push('cell_type')
  if (splitDs) keys.push('Dataset')
  keys.push('disease', 'condition_group')
  return groupMedians(df, keys,
    { v: 'median_v', log_b: 'median_log_b', log_k: 'median_log_k', log_mu: 'median_log_mu' }, ['n_samples'])
}

// ── Hover helpers ─────────────────────────────────────────────────────────────

function nunique(col: string[]): number { return new Set(col).size }

/** plot_tab1._build_hover_payload: [customdata rows | null, hovertemplate]. */
function buildHoverPayload(df: Frame, isSample: boolean): [any[][] | null, string] {
  const n = df.n
  const fields: [string, (i: number) => any][] = []
  fields.push(['<b>%s</b>', (i) => df.str.gene[i]])
  if (isSample && 'SampleID' in df.str) fields.push(['Sample: %s', (i) => df.str.SampleID[i]])
  for (const col of ['cell_type', 'Dataset', 'condition_group']) {
    if (col in df.str && nunique(df.str[col]) > 1) fields.push([`${COLUMN_LABELS[col]}: %s`, (i) => df.str[col][i]])
  }
  fields.push([`${METRIC_LABELS.v}: %s:.3g`, (i) => npRound(df.num.v[i], 3)])
  fields.push([`${METRIC_LABELS.log_mu}: %s:.3g`, (i) => npRound(df.num.log_mu[i], 3)])
  if (!isSample && 'n_samples' in df.num) fields.push(['Samples: %s', (i) => df.num.n_samples[i]])
  if (n === 0) return [null, '<extra></extra>']
  const customdata: any[][] = new Array(n)
  for (let i = 0; i < n; i++) customdata[i] = fields.map(([, get]) => get(i))
  const lines = fields.map(([label], i) =>
    label.replace('%s:.3g', `%{customdata[${i}]:.3g}`).replace('%s', `%{customdata[${i}]}`))
  return [customdata, lines.join('<br>') + '<extra></extra>']
}

// ── Trace builders ────────────────────────────────────────────────────────────

function steppedColorscale(colors: string[]): [number, string][] {
  const n = colors.length
  const scale: [number, string][] = []
  colors.forEach((color, i) => { scale.push([i / n, color], [(i + 1) / n, color]) })
  return scale
}

function pointSizeFor(n: number): number {
  if (n <= P.OPACITY_FULL_AT) return P.SIZE_MAX
  return Math.min(Math.max(P.SIZE_MAX * (P.OPACITY_FULL_AT / n) ** 0.25, P.SIZE_MIN), P.SIZE_MAX)
}
function pointOpacity(n: number): number {
  if (n <= P.OPACITY_FULL_AT) return P.OPACITY_MAX
  return Math.min(Math.max(P.OPACITY_MAX * Math.sqrt(P.OPACITY_FULL_AT / n), P.OPACITY_MIN), P.OPACITY_MAX)
}

interface Layer { df: Frame; x: Float32Array; y: Float32Array }

function scatterTraces(
  L: Layer, colorBy: string, size: number, alpha: number, customdata: any[][] | null, hovertemplate: string,
  showlegend: boolean, stroke: boolean, role: string,
): any[] {
  const { df, x, y } = L
  if (df.n === 0) return []
  const markerLine = stroke ? { color: 'black', width: 1.2 } : { width: 0 }

  if (colorBy === 'v' || colorBy === 'log_mu') {
    const col = df.num[colorBy]
    const colorVals = col ? Float32Array.from(col as any) : null
    const cmin = colorVals ? f32(quantile(colorVals, 0.03)) : null
    const cmax = colorVals ? f32(quantile(colorVals, 0.97)) : null
    return [{
      type: 'scattergl', x, y, mode: 'markers',
      marker: {
        color: colorVals, colorscale: D.colorscales.Viridis, cmin, cmax, showscale: showlegend, size, opacity: alpha,
        line: markerLine,
        colorbar: { title: { text: METRIC_LABELS[colorBy], side: 'right' }, thickness: 14, len: 0.6 },
      },
      customdata, hovertemplate, meta: role, showlegend: false, name: '',
    }]
  }

  if (!(colorBy in df.str)) {
    // color_by column pooled away: uniform light grey, with a legend entry that says why.
    const traces: any[] = [{
      type: 'scattergl', x, y, mode: 'markers',
      marker: { color: C.plot_theme.POOLED_COLOR, size, opacity: alpha, line: markerLine },
      customdata, hovertemplate, meta: role, showlegend: false, name: '',
    }]
    if (showlegend) {
      traces.push({
        type: 'scatter', x: [null], y: [null], mode: 'markers',
        marker: { color: C.plot_theme.POOLED_COLOR, size: P.SIZE_MAX },
        name: POOLED_BY[colorBy] ?? `${COLUMN_LABELS[colorBy] ?? colorBy} pooled`,
        showlegend: true,
      })
    }
    return traces
  }

  const values = df.str[colorBy]
  const uniqueVals = [...new Set(values)]
  const colorMap = categoryColors(colorBy, uniqueVals)
  let order: string[]
  if (colorBy === 'cell_type') {
    const have = new Set(uniqueVals)
    order = ALL_CELL_TYPES.filter((ct) => have.has(ct))
      .concat([...have].filter((v) => !ALL_CELL_TYPES.includes(v)).sort())
  } else {
    order = [...uniqueVals].sort()
  }
  const code = new Map(order.map((v, i) => [v, i]))
  const codes = new Float32Array(df.n)
  for (let i = 0; i < df.n; i++) codes[i] = code.get(values[i])!
  const traces: any[] = [{
    type: 'scattergl', x, y, mode: 'markers',
    marker: {
      color: codes, colorscale: steppedColorscale(order.map((v) => colorMap[v])), cmin: -0.5, cmax: order.length - 0.5,
      showscale: false, size, opacity: alpha, line: markerLine,
    },
    customdata, hovertemplate, meta: role, showlegend: false, name: '',
  }]
  if (showlegend) {
    for (const val of order) {
      traces.push({
        type: 'scatter', x: [null], y: [null], mode: 'markers',
        marker: { color: colorMap[val], size: P.SIZE_MAX },
        name: val, legendgroup: val, showlegend: true,
      })
    }
  }
  return traces
}

// ── Main entry point ──────────────────────────────────────────────────────────

/** plot_tab1.build_tab1_scatter. */
export function buildTab1Scatter(
  df: Frame, colorBy: string, splitCt: boolean, splitDs: boolean, axisSpace: string, genes: string[], showDensity: boolean,
): Fig {
  const isSample = df.isSample
  let plot: Frame
  if (isSample) {
    plot = df
    if (!splitCt && 'cell_type' in plot.str) {
      const keys = ['SampleID', 'gene', 'Dataset', 'condition_group', 'disease', 'sex'].filter((c) => c in plot.str)
      const g = groupMedians(plot, keys, { log_b: 'log_b', log_k: 'log_k' })
      const v = new Float64Array(g.n), mu = new Float64Array(g.n)
      for (let i = 0; i < g.n; i++) {
        v[i] = f32(g.num.log_b[i] - g.num.log_k[i])
        mu[i] = f32(g.num.log_b[i] + g.num.log_k[i])
      }
      g.num.v = v
      g.num.log_mu = mu
      plot = g
    }
  } else {
    plot = preparePlotDf(df, splitCt, splitDs)
  }
  if (plot.n === 0) return { data: [], layout: {} }

  const hasHighlight = genes.length > 0
  const geneSet = new Set(genes)
  const fgIdx: number[] = [], bgIdx: number[] = []
  for (let i = 0; i < plot.n; i++) {
    if (hasHighlight && geneSet.has(plot.str.gene[i])) fgIdx.push(i)
    else bgIdx.push(i)
  }
  let order: number[] = bgIdx
  if (order.length > P.MAX_PLOT_POINTS) {
    const p = shuffledIndices(order.length, P.SHUFFLE_SEED)
    order = Array.from(p.subarray(0, P.MAX_PLOT_POINTS), (i) => bgIdx[i])
  }
  // Shuffle so categories overlap randomly (numpy's draws cannot be reproduced).
  const sh = shuffledIndices(order.length, P.SHUFFLE_SEED)
  const bgDf = gather(plot, Array.from(sh, (i) => order[i]))
  const fgDf = gather(plot, fgIdx)

  const burst = axisSpace === 'burst'
  const layer = (sub: Frame): Layer => {
    const x = new Float32Array(sub.n), y = new Float32Array(sub.n)
    for (let i = 0; i < sub.n; i++) {
      if (burst) { x[i] = Math.exp(f32(sub.num.log_b[i])); y[i] = Math.exp(f32(sub.num.log_k[i])) }
      else { x[i] = sub.num.log_mu[i]; y[i] = sub.num.v[i] }
    }
    return { df: sub, x, y }
  }
  const bg = layer(bgDf), fg = layer(fgDf)
  const xLabel = burst ? 'Burst size (b)' : METRIC_LABELS.log_mu
  const yLabel = burst ? 'Burst frequency (k)' : METRIC_LABELS.v

  const [bgCustom, hovertemplate] = buildHoverPayload(bgDf, isSample)
  const [fgCustom] = buildHoverPayload(fgDf, isSample)

  const nPoints = bgDf.n + fgDf.n
  const pointAlpha = pointOpacity(nPoints)
  const pointSize = pointSizeFor(nPoints)
  let bgAlpha = pointAlpha
  const fgAlpha = P.OPACITY_MAX
  if (hasHighlight) bgAlpha = Math.max(pointAlpha * P.BACKGROUND_OPACITY_FRACTION, P.BACKGROUND_OPACITY_MIN)

  const data: any[] = []
  data.push(...scatterTraces(bg, colorBy, pointSize, bgAlpha, bgCustom, hovertemplate, true, false,
    hasHighlight ? 'background' : 'points'))
  if (hasHighlight && fgDf.n > 0) {
    data.push(...scatterTraces(fg, colorBy, pointSize * P.HIGHLIGHT_SIZE_FACTOR, fgAlpha, fgCustom, hovertemplate,
      false, true, 'highlight'))
  }
  if (showDensity) {
    data.push({
      type: 'histogram2dcontour', x: bg.x, y: bg.y, colorscale: D.colorscales.Greys, showscale: false, opacity: 0.5,
      contours: { coloring: 'lines' }, line: { width: 1 }, hoverinfo: 'skip', showlegend: false, name: 'density',
    })
  }

  // Equal axes, each centred on its own data (see plot_tab1).
  const centers: number[] = []
  let halfSpan = 0
  for (const which of ['x', 'y'] as const) {
    let low = Infinity, high = -Infinity
    for (const L of [bg, fg]) {
      if (L.df.n === 0) continue
      const arr = L[which]
      for (let i = 0; i < arr.length; i++) {
        let v = arr[i]
        if (!Number.isFinite(v) || (burst && !(v > 0))) continue
        if (burst) v = Math.log10(v)
        if (v < low) low = v
        if (v > high) high = v
      }
    }
    centers.push((low + high) / 2)
    halfSpan = Math.max(halfSpan, (high - low) / 2)
  }
  halfSpan = Math.max(halfSpan, 1e-9) * (1 + 2 * P.AXIS_PAD_FRACTION)
  const axisType = burst ? 'log' : 'linear'
  const layout: any = {
    xaxis: {
      title: { text: xLabel }, mirror: true, type: axisType, range: [centers[0] - halfSpan, centers[0] + halfSpan],
      constrain: 'domain',
    },
    yaxis: {
      title: { text: yLabel }, mirror: true, type: axisType, range: [centers[1] - halfSpan, centers[1] + halfSpan],
      constrain: 'domain', scaleanchor: 'x', scaleratio: 1,
    },
    legend: { tracegroupgap: 0 },
    margin: { l: 60, r: 20, t: 20, b: 60 },
    uirevision: 'tab1',
    meta: { auto_markers: P.AUTO_MARKER_RULE },
  }
  return applyPlotTheme({ data, layout })
}

// ── app.py: messages, ribosomal note, data selection ──────────────────────────

const message = (key: string): string => text(`messages.${key}`)

/** app.py ribosomal_note */
export async function ribosomalNote(genes: string[]): Promise<string> {
  const ribo = new Set((await loadGenes()).ribosomal_genes)
  const excluded = genes.filter((g) => ribo.has(g))
  if (!excluded.length) return ''
  return format(message(excluded.length === 1 ? 'ribosomal_one' : 'ribosomal_many'), { genes: excluded.join(', ') })
}

export interface KineticsSel {
  genes: string[]
  color_by: string
  split_ct: boolean
  split_ds: boolean
  axis_space: string
  density: boolean
  cell_types: string[]
  conditions: string[]
  datasets: string[]
}

/** The ticked boxes of every dataset group, in ALL_DATASETS order (app.py _ticked_datasets). */
export function tickedDatasets(prefix: string): string[] {
  const ticked = new Set<string>()
  for (const grp of Object.keys(DATASET_GROUPS)) for (const d of input(`${prefix}_ds_${groupId(grp)}`) ?? []) ticked.add(d)
  return ALL_DATASETS.filter((d) => ticked.has(d))
}

/** The page's inputs, as app.py reads them for tab1 / tab2. */
export function readSelection(prefix: 'tab1' | 'tab2'): KineticsSel {
  return {
    genes: input(`${prefix}_genes`) ?? [],
    color_by: input(`${prefix}_color_by`),
    split_ct: input(`${prefix}_split_ct`),
    split_ds: prefix === 'tab1' ? input('tab1_split_ds') : true,
    axis_space: input(`${prefix}_axis_space`),
    density: input(`${prefix}_density`),
    cell_types: input(`${prefix}_cell_types`),
    conditions: input(`${prefix}_conditions`),
    datasets: tickedDatasets(prefix),
  }
}

/** The ids of every input a page's plot reads. */
export function kineticsDeps(prefix: 'tab1' | 'tab2'): string[] {
  const ids = ['genes', 'color_by', 'split_ct', 'axis_space', 'density', 'cell_types', 'conditions']
  if (prefix === 'tab1') ids.push('split_ds')
  return [...ids.map((s) => `${prefix}_${s}`), ...Object.keys(DATASET_GROUPS).map((g) => `${prefix}_ds_${groupId(g)}`)]
}

/** app.py tab1_data: the v_summary rows of the ticked datasets, conditions (and cell types when split). */
export async function tab1Frame(sel: KineticsSel): Promise<Frame> {
  need(sel.datasets, message('no_dataset'))
  need(sel.conditions, message('no_condition'))
  if (sel.split_ct) need(sel.cell_types, message('no_cell_type'))
  const v = await loadVSummary(sel.datasets)
  const conds = new Set(sel.conditions), cts = new Set(sel.cell_types)
  const idx: number[] = []
  for (let i = 0; i < v.n; i++) {
    if (conds.has(v.condition_group[i]) && (!sel.split_ct || cts.has(v.cell_type[i]))) idx.push(i)
  }
  need(idx.length, message('no_points'))
  const all: Frame = {
    n: v.n, isSample: false,
    str: { gene: v.gene, cell_type: v.cell_type, Dataset: v.Dataset, disease: v.disease, condition_group: v.condition_group },
    num: {
      median_v: v.median_v, median_log_b: v.median_log_b, median_log_k: v.median_log_k,
      median_log_mu: v.median_log_mu, n_samples: v.n_samples,
    },
  }
  return gather(all, idx)
}

/** app.py tab1_scatter: [caption, figure]; throws NothingToPlot. */
export async function tab1Render(sel: KineticsSel): Promise<{ caption: string; fig: Fig }> {
  const df = await tab1Frame(sel)
  const caption = await ribosomalNote(sel.genes)
  const fig = buildTab1Scatter(df, sel.color_by, sel.split_ct, sel.split_ds, sel.axis_space, [...sel.genes], sel.density)
  return { caption, fig }
}

/** app.py tab2_data: the per-sample rows of the chosen genes, filtered, with v and log_mu. */
export async function tab2Frame(sel: KineticsSel): Promise<Frame> {
  need(sel.genes, message('choose_genes'))
  const genes = (await loadGenes()).ribosomal_genes
  const ribo = new Set(genes)
  const tab2Genes = sel.genes.filter((g) => !ribo.has(g))
  need(tab2Genes, (await ribosomalNote(sel.genes)) + ' ' + message('choose_another_gene'))
  need(sel.cell_types, message('no_cell_type'))
  need(sel.datasets, message('no_dataset'))
  need(sel.conditions, message('no_condition'))
  const rows = await loadPersample(tab2Genes)
  const cts = new Set(sel.cell_types), dss = new Set(sel.datasets), conds = new Set(sel.conditions)
  const keep = rows.filter((r) => cts.has(r.cell_type) && dss.has(r.Dataset) && conds.has(r.condition_group))
  need(keep.length, message('no_points'))
  const n = keep.length
  const logB = new Float64Array(n), logK = new Float64Array(n), v = new Float64Array(n), mu = new Float64Array(n)
  for (let i = 0; i < n; i++) {
    logB[i] = f32(keep[i].log_b); logK[i] = f32(keep[i].log_k)
    v[i] = f32(logB[i] - logK[i])
    mu[i] = f32(logB[i] + logK[i])
  }
  const col = (k: 'gene' | 'cell_type' | 'SampleID' | 'Dataset' | 'disease' | 'condition_group' | 'sex') => keep.map((r) => r[k])
  return {
    n, isSample: true,
    str: {
      gene: col('gene'), cell_type: col('cell_type'), SampleID: col('SampleID'), Dataset: col('Dataset'),
      disease: col('disease'), condition_group: col('condition_group'), sex: col('sex'),
    },
    num: { log_b: logB, log_k: logK, v, log_mu: mu },
  }
}

/** app.py tab2_scatter: [caption, figure]; throws NothingToPlot. */
export async function tab2Render(sel: KineticsSel): Promise<{ caption: string; fig: Fig }> {
  const df = await tab2Frame(sel)
  const caption = await ribosomalNote(sel.genes)
  // Per-sample data bypasses _prepare_plot_df; the gene selection is the filter, not a highlight.
  const fig = buildTab1Scatter(df, sel.color_by, sel.split_ct, true, sel.axis_space, [], sel.density)
  return { caption, fig }
}

// ── All / None links (cell types, conditions, datasets) ───────────────────────

/** The observers of app.py for `${prefix}_ct_*`, `_cond_*`, `_ds_*` and `_ds_*_<group>` links. */
export function wireFilterLinks(prefix: string): void {
  const tickGroups = (datasets: string[]) => {
    for (const [grp, names] of Object.entries(DATASET_GROUPS)) {
      updateCheckboxGroup(`${prefix}_ds_${groupId(grp)}`, names.filter((d) => datasets.includes(d)))
    }
  }
  onInputChange((id) => {
    if (!id.startsWith(`${prefix}_`)) return
    const link = id.slice(prefix.length + 1)
    switch (link) {
      case 'ct_all': return updateCheckboxGroup(`${prefix}_cell_types`, ALL_CELL_TYPES)
      case 'ct_none': return updateCheckboxGroup(`${prefix}_cell_types`, [])
      case 'cond_all': return updateCheckboxGroup(`${prefix}_conditions`, ALL_CONDITION_GROUPS)
      case 'cond_none': return updateCheckboxGroup(`${prefix}_conditions`, [])
      case 'ds_all': return tickGroups(ALL_DATASETS)
      case 'ds_none': return tickGroups([])
    }
    for (const [grp, names] of Object.entries(DATASET_GROUPS)) {
      const gid = groupId(grp)
      if (link === `ds_all_${gid}`) return updateCheckboxGroup(`${prefix}_ds_${gid}`, names)
      if (link === `ds_none_${gid}`) return updateCheckboxGroup(`${prefix}_ds_${gid}`, [])
    }
  })
}
