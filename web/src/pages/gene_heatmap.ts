// plot_results.build_gene_heatmap: one gene's change in v per disease (rows)
// and cell type (columns); * marks FDR below the threshold. customdata holds
// '<analysis>|<cell type>', so a click opens that result in Compare groups.
import { C, D, text } from '../core/constants'
import { format, pyFormat } from '../core/fmt'
import { applyPlotTheme, type Fig } from '../core/plot'
import type { Row } from '../core/data'

const DISEASES: string[] = C.results_data.DISEASES
const TEXT_COLOR: string = C.plot_theme.TEXT
// plot_results.STAR_WHITE_ABOVE
const STAR_WHITE_ABOVE: number = C.plot_results.STAR_WHITE_ABOVE
const CAPTIONS = (key: string): string => text(`gene.${key}`)

// plotly.py expands the named scale 'RdBu_r' in the JSON it sends; plotly.js
// has the scale too, but the spec is kept as Python sends it.
const RDBU_R = [
  [0.0, 'rgb(5,48,97)'], [0.1, 'rgb(33,102,172)'], [0.2, 'rgb(67,147,195)'], [0.3, 'rgb(146,197,222)'],
  [0.4, 'rgb(209,229,240)'], [0.5, 'rgb(247,247,247)'], [0.6, 'rgb(253,219,199)'], [0.7, 'rgb(244,165,130)'],
  [0.8, 'rgb(214,96,77)'], [0.9, 'rgb(178,24,43)'], [1.0, 'rgb(103,0,31)'],
]

const num = (v: any): number => (v === null || v === undefined ? NaN : Number(v))

/**
 * Figure and caption for one gene. `geneEffects` are that gene's rows of the
 * effects table (analysis, cell_type, beta, pval, fdr). The figure is null,
 * with the reason as caption, when the gene has no disease result.
 */
export function buildGeneHeatmap(gene: string, geneEffects: Row[], fdrThreshold: number): { fig: Fig | null; caption: string } {
  const table = geneEffects.filter((r) => DISEASES.includes(r.analysis))
  if (table.length === 0) return { fig: null, caption: format(CAPTIONS('no_disease_result'), { gene }) }
  const cellTypes: string[] = [...D.all_cell_types]

  // pivot(index=analysis, columns=cell_type).reindex(DISEASES, cell_types)
  const pivot = (col: string): number[][] => DISEASES.map((a) => cellTypes.map((ct) => {
    const row = table.find((r) => r.analysis === a && r.cell_type === ct)
    return row ? num(row[col]) : NaN
  }))
  const beta = pivot('beta'), fdr = pivot('fdr'), pval = pivot('pval')

  const hover: string[][] = [], customdata: string[][] = []
  let limit = 0
  DISEASES.forEach((analysis, i) => {
    hover.push([]); customdata.push([])
    cellTypes.forEach((ct, j) => {
      customdata[i].push(`${analysis}|${ct}`)
      if (Number.isNaN(beta[i][j])) hover[i].push(`<b>${analysis}</b><br>${ct}<br>Not tested`)
      else {
        hover[i].push(`<b>${analysis}</b><br>${ct}<br>Change in variability (Δv): ${pyFormat(beta[i][j], '.3g')}`
          + `<br>p: ${pyFormat(pval[i][j], '.2g')}<br>FDR: ${pyFormat(fdr[i][j], '.2g')}`)
        limit = Math.max(limit, Math.abs(beta[i][j]))   // nanmax(abs(beta))
      }
    })
  })
  limit = limit || 1.0

  const fig: Fig = {
    data: [{
      type: 'heatmap',
      z: beta.map((row) => row.map((v) => (Number.isNaN(v) ? null : v))),
      x: cellTypes, y: [...DISEASES], zmid: 0, zmin: -limit, zmax: limit,
      colorscale: RDBU_R,
      hovertext: hover, hoverinfo: 'text', customdata, xgap: 2, ygap: 2,
      colorbar: { title: { text: 'Change in<br>variability (Δv)', side: 'right' }, thickness: 10, len: 0.9 },
      hoverongaps: false,
    }],
    layout: {},
  }
  // The stars are a text layer of their own: white on the dark ends of RdBu_r,
  // dark text on the pale middle.
  const starX: string[] = [], starY: string[] = [], starColor: string[] = []
  DISEASES.forEach((analysis, i) => cellTypes.forEach((ct, j) => {
    if (fdr[i][j] < fdrThreshold) {   // NaN < x is false, as in numpy
      starX.push(ct); starY.push(analysis)
      starColor.push(Math.abs(beta[i][j]) / limit > STAR_WHITE_ABOVE ? 'white' : TEXT_COLOR)
    }
  }))
  if (starX.length) {
    fig.data.push({
      type: 'scatter', x: starX, y: starY, mode: 'text', text: starX.map(() => '*'),
      hoverinfo: 'skip', showlegend: false, textfont: { size: 16, color: starColor },
    })
  }
  fig.layout = {
    xaxis: { tickangle: -35, tickfont: { size: 13 }, showline: false, ticks: '', automargin: true, fixedrange: true },
    yaxis: { autorange: 'reversed', tickfont: { size: 13 }, showline: false, ticks: '', automargin: true, fixedrange: true },
    margin: { l: 10, r: 10, t: 10, b: 10 }, height: 380, dragmode: false,
  }
  const caption = format(CAPTIONS('heatmap_caption'), { fdr: pyFormat(fdrThreshold, 'g') })
  return { fig: applyPlotTheme(fig), caption }
}
