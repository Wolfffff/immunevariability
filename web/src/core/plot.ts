// modules/plotly_output.py's plotly_ui, in the browser: draws a figure spec
// with the page's plotly.js (loaded async from the CDN by index.html).
import { C, D } from './constants'

declare global { interface Window { Plotly: any; atlasAutoMarkers?: (gd: any) => any } }

export interface Fig { data: any[]; layout: any }
let counter = 0

function waitForPlotly(): Promise<any> {
  return new Promise((resolve) => {
    const check = () => (window.Plotly ? resolve(window.Plotly) : setTimeout(check, 50))
    check()
  })
}

const LEGEND_GAP: number = C.plotly_output.LEGEND_GAP

// _FOLLOW_PLOT_JS: keep legend and colorbar beside a fixed-aspect plot.
function followPlot(gd: any): any {
  const P = window.Plotly
  function place() {
    const full = gd._fullLayout
    if (!full.xaxis || !full.yaxis || !full.yaxis.scaleanchor) return
    const x = full.xaxis.domain[1] + LEGEND_GAP
    if (full.legend && Math.abs(full.legend.x - x) > 0.002) P.relayout(gd, { 'legend.x': x })
    gd.data.forEach((trace: any, i: number) => {
      const bar = trace.marker && trace.marker.showscale && (trace.marker.colorbar || {})
      if (bar && Math.abs((bar.x === undefined ? 1.02 : bar.x) - x) > 0.002) P.restyle(gd, { 'marker.colorbar.x': x }, [i])
    })
  }
  gd.on('plotly_afterplot', place)
  place()
  return gd
}

/** The figure exactly as plotly_ui would send it: fixed axes unless `zoom`. */
export function prepareFigure(fig: Fig, zoom: boolean): Fig {
  if (!zoom) {
    const layout = fig.layout ?? (fig.layout = {})
    for (const key of Object.keys(layout)) {
      if (/^[xy]axis\d*$/.test(key)) layout[key] = { ...layout[key], fixedrange: true }
    }
    // update_xaxes/update_yaxes on a figure with no axis set still create xaxis/yaxis.
    layout.xaxis = { ...(layout.xaxis ?? {}), fixedrange: true }
    layout.yaxis = { ...(layout.yaxis ?? {}), fixedrange: true }
    layout.dragmode = false
  }
  return fig
}

/**
 * A fill-height element that draws `fig` (plotly_ui). `onClick` gets the
 * clicked point's customdata (its first element when customdata is a row).
 */
export function plotlyUi(fig: Fig, opts: { zoom?: boolean; onClick?: (value: any) => void } = {}): HTMLElement {
  const zoom = !!opts.zoom
  prepareFigure(fig, zoom)
  const outer = document.createElement('div')
  outer.className = 'plotly-output html-fill-item'
  if (fig.layout?.height) outer.setAttribute('style', `height: ${fig.layout.height}px; min-height: 0; flex: none;`)
  const div = document.createElement('div')
  div.id = `plot-${++counter}`
  div.className = 'plotly-graph'
  outer.appendChild(div)
  const config = zoom ? D.zoom_config : D.fixed_config
  // Draw once the element is in the page (the caller inserts it). `drawn`
  // resolves after the first draw, so output.ts can keep the old plot on
  // screen until the new one is ready.
  ;(outer as any).drawn = new Promise<void>((resolve) => queueMicrotask(async () => {
   try {
    const Plotly = await waitForPlotly()
    if (!div.isConnected) await new Promise((r) => requestAnimationFrame(r))
    let gd = await Plotly.newPlot(div, fig.data, fig.layout, config)
    gd = followPlot(gd)
    if (window.atlasAutoMarkers) gd = window.atlasAutoMarkers(gd)
    if (opts.onClick) {
      gd.on('plotly_click', (event: any) => {
        const point = event.points[0]
        let value = point && point.customdata
        if (Array.isArray(value)) value = value[0]
        if (value !== undefined && value !== null) opts.onClick!(value)
      })
    }
   } finally { resolve() }
  }))
  return outer
}

/** apply_plot_theme: the 'atlas' template, no title, optional light grids. */
export function applyPlotTheme(fig: Fig, opts: { yGrid?: boolean; xGrid?: boolean } = {}): Fig {
  const GRID: string = C.plot_theme.GRID
  fig.layout = fig.layout ?? {}
  fig.layout.template = D.atlas_template
  fig.layout.title = null
  const axes = (re: RegExp) => Object.keys(fig.layout).filter((k) => re.test(k))
  if (opts.yGrid) for (const k of axes(/^yaxis\d*$/).concat(fig.layout.yaxis ? [] : ['yaxis'])) fig.layout[k] = { ...(fig.layout[k] ?? {}), showgrid: true, gridcolor: GRID }
  if (opts.xGrid) for (const k of axes(/^xaxis\d*$/).concat(fig.layout.xaxis ? [] : ['xaxis'])) fig.layout[k] = { ...(fig.layout[k] ?? {}), showgrid: true, gridcolor: GRID }
  return fig
}

/** plot_theme.category_colors */
export function categoryColors(column: string, values: any[]): Record<string, string> {
  const vals = values.map(String)
  const T = C.plot_theme
  const fixed: Record<string, string> | undefined = ({
    cell_type: D.ct_colors, condition_group: T.CONDITION_COLORS, disease: T.DISEASE_COLORS,
    Dataset: T.DATASET_COLORS, sex: T.SEX_COLORS,
  } as any)[column]
  if (fixed) {
    const unknown = vals.filter((v) => !(v in fixed))
    if (unknown.length) throw new Error(`No color for ${column} values ${unknown}`)
    return Object.fromEntries(vals.map((v) => [v, fixed[v]]))
  }
  const other: string[] = T.OTHER_CATEGORY_COLORS
  return Object.fromEntries([...vals].sort().map((v, i) => [v, other[i % other.length]]))
}
