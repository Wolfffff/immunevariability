// Compare groups (tab3, #tab3_plot): port of app.py "Tab 3" + modules/plot_tab3.py.
import { C, D, ALL_CELL_TYPES, ALL_CONDITION_GROUPS, ALL_DATASETS, DATASET_GROUPS, COLUMN_LABELS, METRIC_LABELS, groupId, text } from '../core/constants'
import { format } from '../core/fmt'
import { input, onInputChange, updateCheckboxGroup } from '../core/inputs'
import { loadGenes, loadPersample, type SampleRow } from '../core/data'
import { applyPlotTheme, categoryColors, plotlyUi, type Fig } from '../core/plot'
import { need, output } from '../core/output'
import { npRound, rng } from '../core/stats'

const JITTER_SEED: number = C.plot_tab3._JITTER_SEED
const f32 = Math.fround

export interface CompareInputs {
  gene_y: string; y_metric: string; x_type: string; x_cat: string; gene_x: string
  x_metric: string; color_by: string; cell_types: string[]; conditions: string[]
  /** tab3_selected_datasets: the ticked boxes of every group, in ALL_DATASETS order. */
  datasets: string[]
}

type Row = SampleRow & { v: number; log_mu: number }

/** Python str() of a cell value. */
function pyStr(v: any): string {
  if (v === null || v === undefined) return 'None'
  if (typeof v === 'number' && Number.isNaN(v)) return 'nan'
  return String(v)
}
const col = (r: any, c: string) => pyStr(r[c])
const unique = (xs: string[]) => [...new Set(xs)]

/** np.round(float32 array, 3), computed in float32 as numpy does. */
const round3 = (v: number) => f32(npRound(f32(v * 1000)) / 1000)

// ── app.py: ribosomal_note ───────────────────────────────────────────────────

async function ribosomalNote(genes: string[]): Promise<string> {
  const ribosomal = new Set((await loadGenes()).ribosomal_genes)
  const excluded = genes.filter((g) => ribosomal.has(g))
  if (!excluded.length) return ''
  const message = excluded.length === 1 ? text('messages.ribosomal_one') : text('messages.ribosomal_many')
  return format(message, { genes: excluded.join(', ') })
}

// ── app.py: tab3_data ────────────────────────────────────────────────────────

export async function tab3Data(v: CompareInputs): Promise<Row[]> {
  const M = (k: string): string => text(`messages.${k}`)
  need(v.gene_y, M('choose_gene'))
  let genes = [v.gene_y]
  if (v.x_type === 'Gene') {
    need(v.gene_x, M('choose_second_gene'))
    // Python: list({gene_y, gene_x}). Set order only matters for the wording
    // when both are ribosomal (arbitrary there); the rows keep gene order.
    genes = unique([v.gene_y, v.gene_x])
  }
  const note = await ribosomalNote(genes)
  need(!note, note + ' ' + M('choose_another_gene'))
  need(v.datasets, M('no_dataset'))
  need(v.conditions, M('no_condition'))
  let ctFilter: string[]
  if (v.x_type === 'Categorical' && v.x_cat === 'cell_type') ctFilter = ALL_CELL_TYPES
  else {
    need(v.cell_types, M('no_cell_type'))
    ctFilter = v.cell_types
  }
  // _load_genes: genes with no rows are dropped (unless none has any).
  const rows = await loadPersample(genes)
  const ct = new Set(ctFilter), ds = new Set(v.datasets), cond = new Set(v.conditions)
  const out: Row[] = []
  for (const r of rows) {
    if (ct.has(r.cell_type) && ds.has(r.Dataset) && cond.has(r.condition_group)) {
      out.push({ ...r, v: f32(r.log_b - r.log_k), log_mu: f32(r.log_b + r.log_k) })
    }
  }
  need(out.length, M('no_points'))
  return out
}

// ── plot_tab3.py ─────────────────────────────────────────────────────────────

function hexToRgba(hex: string, alpha: number): string {
  const h = hex.replace(/^#+/, '')
  return `rgba(${parseInt(h.slice(0, 2), 16)},${parseInt(h.slice(2, 4), 16)},${parseInt(h.slice(4, 6), 16)},${alpha})`
}

/** Ordered category values: palette order for cell_type, else sorted. */
function catOrder(column: string, rows: Row[]): string[] {
  const present = new Set(rows.map((r) => col(r, column)))
  if (column === 'cell_type') return D.all_cell_types.filter((ct) => present.has(ct))
  return [...present].sort()
}

function colorMapFor(colorBy: string, rows: any[]): Record<string, string> {
  return categoryColors(colorBy, unique(rows.map((r) => col(r, colorBy))))
}

export function buildTab3Plot(df: Row[], v: Pick<CompareInputs, 'gene_y' | 'y_metric' | 'x_type' | 'x_cat' | 'gene_x' | 'x_metric' | 'color_by'>): Fig {
  if (!df.length) return { data: [], layout: {} }
  const yLabel = METRIC_LABELS[v.y_metric] ?? v.y_metric
  if (v.x_type === 'Gene') return buildGeneScatter(df, v.gene_y, v.y_metric, yLabel, v.gene_x, v.x_metric, v.color_by)
  return buildCatBoxplot(df, v.gene_y, v.y_metric, yLabel, v.x_cat, v.color_by)
}

function buildCatBoxplot(df: Row[], geneY: string, yMetric: string, yLabel: string, xCat: string, colorBy: string): Fig {
  const plotDf = df.filter((r) => r.gene === geneY)
  if (!plotDf.length) return { data: [], layout: {} }

  const xLabel = COLUMN_LABELS[xCat]
  const colorMap = colorMapFor(colorBy, plotDf)
  const xOrder = catOrder(xCat, plotDf)
  const colorOrder = catOrder(colorBy, plotDf)
  const data: any[] = []

  const xIndex = new Map(xOrder.map((x, i) => [x, i]))
  const nColors = Math.max(colorOrder.length, 1)
  const dodgeStep = nColors > 1 ? 0.8 / nColors : 0.0
  const boxWidth = nColors > 1 ? dodgeStep * 0.8 : 0.5

  // numpy's default_rng draws cannot be reproduced; the jitter is seeded but differs.
  const rand = rng(JITTER_SEED)

  colorOrder.forEach((colorVal, ci) => {
    const subset = plotDf.filter((r) => col(r, colorBy) === colorVal)
    if (!subset.length) return
    const color = colorMap[colorVal]
    const subsetXStr = subset.map((r) => col(r, xCat))
    const baseOffset = nColors > 1 ? -0.4 + dodgeStep * (ci + 0.5) : 0.0
    const off = f32(baseOffset)
    const xs = Float32Array.from(subsetXStr, (s) => f32(f32(xIndex.get(s) ?? -1) + off))
    const ys = Float32Array.from(subset, (r) => (r as any)[yMetric] as number)

    data.push({
      type: 'box', x: xs, y: ys, name: colorVal, legendgroup: colorVal,
      marker: { color }, line: { color, width: 1.5 }, fillcolor: hexToRgba(color, 0.15),
      boxpoints: false, width: boxWidth, hoverinfo: 'skip',
    })

    const jitterRange = boxWidth * 0.4
    const jx = Float32Array.from(xs, (x) => f32(x + (-jitterRange + rand() * 2 * jitterRange)))
    data.push({
      type: 'scattergl', x: jx, y: ys, mode: 'markers',
      marker: { color, size: 4, opacity: 0.6 },
      customdata: subsetXStr.map((s, i) => [s, round3(ys[i])]),
      hovertemplate:
        `<b>${geneY}</b><br>${COLUMN_LABELS[colorBy]}: ${colorVal}<br>${xLabel}: %{customdata[0]}<br>` +
        `${yLabel}: %{customdata[1]:.3g}<extra></extra>`,
      name: colorVal, legendgroup: colorVal, showlegend: false,
    })
  })

  const fig: Fig = {
    data,
    layout: {
      xaxis: {
        title: { text: xLabel }, tickmode: 'array',
        tickvals: xOrder.map((_, i) => i), ticktext: xOrder, range: [-0.6, xOrder.length - 0.4],
      },
      yaxis: { title: { text: `${geneY}: ${yLabel}` } },
      legend: { tracegroupgap: 0 },
      margin: { l: 60, r: 20, t: 20, b: 80 },
      uirevision: 'tab3',
      boxmode: 'overlay',
    },
  }
  return applyPlotTheme(fig, { yGrid: true })
}

function buildGeneScatter(df: Row[], geneY: string, yMetric: string, yLabel: string, geneX: string, xMetric: string, colorBy: string): Fig {
  const xRows = df.filter((r) => r.gene === geneX)
  const byKey = new Map<string, Row[]>()
  for (const r of df) {
    if (r.gene !== geneY) continue
    const k = `${r.SampleID}\u0000${r.cell_type}`
    const l = byKey.get(k)
    if (l) l.push(r); else byKey.set(k, [r])
  }
  // Inner merge on (SampleID, cell_type): left order, then right order.
  const plotDf: any[] = []
  for (const x of xRows) {
    for (const y of byKey.get(`${x.SampleID}\u0000${x.cell_type}`) ?? []) {
      plotDf.push({
        SampleID: x.SampleID, cell_type: x.cell_type, Dataset: x.Dataset, condition_group: x.condition_group,
        sex: x.sex, _x_val: (x as any)[xMetric], _y_val: (y as any)[yMetric],
      })
    }
  }
  if (!plotDf.length) return { data: [], layout: {} }

  const xLabel = METRIC_LABELS[xMetric] ?? xMetric
  const colorMap = colorMapFor(colorBy, plotDf)
  const colorOrder = catOrder(colorBy, plotDf)
  const hover =
    '<b>Sample %{customdata[0]}</b><br>Cell type: %{customdata[1]}<br>Dataset: %{customdata[2]}<br>' +
    `${geneX}, ${xLabel}: %{customdata[3]:.3g}<br>${geneY}, ${yLabel}: %{customdata[4]:.3g}<extra></extra>`

  const data: any[] = []
  for (const colorVal of colorOrder) {
    const subset = plotDf.filter((r) => col(r, colorBy) === colorVal)
    if (!subset.length) continue
    data.push({
      type: 'scattergl',
      x: Float32Array.from(subset, (r) => r._x_val), y: Float32Array.from(subset, (r) => r._y_val),
      mode: 'markers', name: colorVal, marker: { color: colorMap[colorVal], size: 4, opacity: 0.5 },
      customdata: subset.map((r) => [
        r.SampleID, col(r, 'cell_type'), col(r, 'Dataset'), round3(r._x_val), round3(r._y_val),
      ]),
      hovertemplate: hover,
    })
  }
  const fig: Fig = {
    data,
    layout: {
      xaxis: { title: { text: `${geneX}: ${xLabel}` } },
      yaxis: { title: { text: `${geneY}: ${yLabel}` } },
      legend: { tracegroupgap: 0 },
      margin: { l: 60, r: 20, t: 20, b: 60 },
      uirevision: 'tab3',
    },
  }
  return applyPlotTheme(fig)
}

/** tab3_data then build_tab3_plot (throws NothingToPlot with the message). */
export async function computeTab3(v: CompareInputs): Promise<Fig> {
  const df = await tab3Data(v)
  const categorical = v.x_type === 'Categorical'
  return buildTab3Plot(df, {
    gene_y: v.gene_y, y_metric: v.y_metric, x_type: v.x_type,
    x_cat: categorical ? v.x_cat : '', gene_x: categorical ? '' : v.gene_x,
    x_metric: categorical ? 'v' : v.x_metric, color_by: v.color_by,
  })
}

// ── Page wiring ──────────────────────────────────────────────────────────────

const DS_IDS = Object.keys(DATASET_GROUPS).map((g) => `tab3_ds_${groupId(g)}`)

/** app.py _ticked_datasets('tab3') */
function selectedDatasets(): string[] {
  const ticked = new Set<string>()
  for (const id of DS_IDS) for (const d of input(id) ?? []) ticked.add(d)
  return ALL_DATASETS.filter((d) => ticked.has(d))
}

function tickDatasets(datasets: string[]): void {
  for (const [grp, names] of Object.entries(DATASET_GROUPS)) {
    updateCheckboxGroup(`tab3_ds_${groupId(grp)}`, names.filter((d) => datasets.includes(d)))
  }
}

export function init(): void {
  // All / None links
  onInputChange((id) => {
    switch (id) {
      case 'tab3_ct_all': return updateCheckboxGroup('tab3_cell_types', ALL_CELL_TYPES)
      case 'tab3_ct_none': return updateCheckboxGroup('tab3_cell_types', [])
      case 'tab3_cond_all': return updateCheckboxGroup('tab3_conditions', ALL_CONDITION_GROUPS)
      case 'tab3_cond_none': return updateCheckboxGroup('tab3_conditions', [])
      case 'tab3_ds_all': return tickDatasets(ALL_DATASETS)
      case 'tab3_ds_none': return tickDatasets([])
    }
    for (const [grp, names] of Object.entries(DATASET_GROUPS)) {
      const gid = groupId(grp)
      if (id === `tab3_ds_all_${gid}`) return updateCheckboxGroup(`tab3_ds_${gid}`, names)
      if (id === `tab3_ds_none_${gid}`) return updateCheckboxGroup(`tab3_ds_${gid}`, [])
    }
  })

  const deps = [
    'tab3_gene_y', 'tab3_y_metric', 'tab3_x_type', 'tab3_x_cat', 'tab3_gene_x', 'tab3_x_metric',
    'tab3_color_by', 'tab3_cell_types', 'tab3_conditions', ...DS_IDS,
  ]
  output('tab3_plot', deps, async () => {
    const fig = await computeTab3({
        gene_y: input('tab3_gene_y'), y_metric: input('tab3_y_metric'), x_type: input('tab3_x_type'),
        x_cat: input('tab3_x_cat'), gene_x: input('tab3_gene_x'), x_metric: input('tab3_x_metric'),
        color_by: input('tab3_color_by'), cell_types: input('tab3_cell_types') ?? [],
        conditions: input('tab3_conditions') ?? [], datasets: selectedDatasets(),
    })
    return plotlyUi(fig)
  })
}
