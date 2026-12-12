// Entry point. The page markup is the Shiny app's own (build/capture_ui.py);
// this replaces its server: inputs, outputs and each page's plots.
import { initInputs, setSelectizeChoices, updateSelectize } from './core/inputs'
import { refreshVisible } from './core/output'
import { TAB_NAMES, TAB_DEFAULTS } from './core/constants'
import { loadGenes } from './core/data'

// Each page's code loads the first time the page is shown.
const PAGES: Record<string, () => Promise<{ init: () => void }>> = {
  [TAB_NAMES.gs]: () => import('./pages/gene_summary'),
  [TAB_NAMES.res]: () => import('./pages/results'),
  [TAB_NAMES.tab3]: () => import('./pages/compare'),
  [TAB_NAMES.tab2]: () => import('./pages/kinetics_sample'),
  [TAB_NAMES.tab1]: () => import('./pages/kinetics_gene'),
  [TAB_NAMES.method]: () => import('./pages/method'),
}
const started = new Map<string, Promise<void>>()
export function startPage(name: string): Promise<void> {
  let p = started.get(name)
  if (!p) {
    const load = PAGES[name]
    p = load ? load().then((m) => m.init()) : Promise.resolve()
    started.set(name, p)
  }
  return p.then(refreshVisible)
}

// Gene pickers: their defaults at once, their ~17k choices when genes.json arrives.
const GENE_INPUTS: Record<string, string | string[]> = {
  tab1_genes: TAB_DEFAULTS.tab1.genes,
  tab2_genes: TAB_DEFAULTS.tab2.genes,
  tab3_gene_y: TAB_DEFAULTS.tab3.gene_y,
  tab3_gene_x: TAB_DEFAULTS.tab3.gene_x,
  res_gene_set: TAB_DEFAULTS.res.gene_set,
  gs_gene: TAB_DEFAULTS.gs.gene,
}

function boot(): void {
  // The bslib init calls the page markup made inline (capture_ui.py moved them here).
  const bslib = (window as any).bslib
  bslib?.Sidebar?.initCollapsibleAll?.()
  bslib?.Card?.initializeAllCards?.()
  initInputs()
  for (const [id, selected] of Object.entries(GENE_INPUTS)) updateSelectize(id, { selected })
  loadGenes().then((g) => {
    for (const id of ['tab1_genes', 'tab2_genes', 'tab3_gene_y', 'tab3_gene_x']) setSelectizeChoices(id, g.picker_genes)
    setSelectizeChoices('res_gene_set', ['', ...g.gene_set_names])
    setSelectizeChoices('gs_gene', g.result_genes)
  })
  document.addEventListener('shown.bs.tab', (e) => {
    const value = (e.target as HTMLElement).getAttribute('data-value')
    if (value) startPage(value)
  })
  const active = document.querySelector('#main_nav a.nav-link.active')?.getAttribute('data-value')
  if (active) startPage(active)
  // Warm the browser cache with the code of every page, after first paint.
  const idle = (window as any).requestIdleCallback ?? ((f: any) => setTimeout(f, 1500))
  idle(() => Object.values(PAGES).forEach((load) => load().catch(() => {})))
}

if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot)
else boot()
