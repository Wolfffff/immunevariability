// Browse an analysis (Results): res_plot, and a click on a point opens that gene.
import { TAB_NAMES } from '../core/constants'
import { input, navigate, updateSelectize } from '../core/inputs'
import { output, plotMessage, withCaption } from '../core/output'
import { plotlyUi } from '../core/plot'
import { resultsView, type ResInputs } from './results_plots'

const DEPS = ['res_analysis', 'res_mode', 'res_compare', 'res_cell_type', 'res_gene_set', 'res_custom_genes', 'res_fdr', 'res_n_labels']

function readInputs(): ResInputs {
  return {
    res_analysis: input('res_analysis'), res_mode: input('res_mode'), res_compare: input('res_compare'),
    res_cell_type: input('res_cell_type'), res_gene_set: input('res_gene_set'),
    res_custom_genes: input('res_custom_genes'), res_fdr: input('res_fdr'), res_n_labels: input('res_n_labels'),
  }
}

/** app.py _plot_click: open the clicked gene's summary. */
function plotClick(value: any): void {
  updateSelectize('gs_gene', { selected: String(value) })
  navigate(TAB_NAMES.gs)
}

export function init(): void {
  output('res_plot', DEPS, async () => {
    const { fig, caption, zoom } = await resultsView(readInputs())
    if (fig === null) return plotMessage(caption)
    return withCaption(caption, plotlyUi(fig, { zoom, onClick: plotClick }))
  })
}
