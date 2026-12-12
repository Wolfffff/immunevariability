// Look up a gene (app.py "Look up a gene"): #gs_summary, #gs_heatmap, and the
// links that open the gene in Compare groups.
import { input, navigate, notify, onInputChange, updateCheckboxGroup, updateRadioButtons, updateSelect } from '../core/inputs'
import { output, req, h, plotMessage } from '../core/output'
import { plotlyUi } from '../core/plot'
import { C, D, DATASET_GROUPS, TAB_NAMES, groupId, text } from '../core/constants'
import { format, pyFormat } from '../core/fmt'
import { loadGenes, loadResults, type Row } from '../core/data'
import { buildGeneHeatmap } from './gene_heatmap'

const AGE: string = C.results_data.AGE
const DISEASES: string[] = C.results_data.DISEASES
const SCREEN_LINK_FDR: number = C.results_data.SCREEN_LINK_FDR

const GENE_TEXT = (key: string): string => text(`gene.${key}`)

// ── fdr input (app.py _fdr) ──────────────────────────────────────────────────

/** _fdr: silent unless 0 < value <= 1. */
export function checkedFdr(value: number | null | undefined): number {
  req(value !== null && value !== undefined && value > 0 && value <= 1)
  return Number(value)
}

// ── HTML (the markup of ui.div / ui.tags / ui.input_action_link) ─────────────

export const esc = (s: string): string => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
const li = (label: string, body: string): string => `<li><b>${esc(label)}</b>${esc(body)}</li>`

/** app.py _join: 'A, B and C', or the first `limit` names and how many more. */
export function join(names: string[], limit = 6): string {
  names = [...names].sort()
  if (names.length > limit) return `${names.slice(0, limit).join(', ')} and ${names.length - limit} more`
  return names.length === 1 ? names[0] : `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`
}

export interface Tables {
  healthy: Row[]          // healthy_ranking
  geneEffects: Row[]      // effects rows of the gene
  go: Row[]               // go_results
  knockdown: Row[]        // knockdown_scores
  links: Row[]            // screen_links
}

const sigCache = new WeakMap<Row[], Row[]>()
/** results_data.significant_links: the links the paper calls significant. */
function significantLinks(links: Row[]): Row[] {
  let s = sigCache.get(links)
  if (!s) { s = links.filter((r) => r.fdr < SCREEN_LINK_FDR); sigCache.set(links, s) }
  return s
}

/** app.py screen_facts: [label, text] lines from the CRISPRi screen (Table S4). */
export function screenFacts(gene: string, T: Pick<Tables, 'knockdown' | 'links'>): [string, string][] {
  const lines: [string, string][] = []
  const score = T.knockdown.find((r) => r.knockdown === gene)
  if (score) {
    lines.push([GENE_TEXT('knockdown_label'), format(GENE_TEXT('knockdown'), {
      score: pyFormat(score.score, '+.2f'), mu_score: pyFormat(score.mu_score, '+.2f'),
      genes: pyFormat(Math.trunc(score.n_genes), ','), donors: Math.trunc(score.n_donors),
    })])
  }
  const sig = significantLinks(T.links)
  const fdrText = pyFormat(SCREEN_LINK_FDR, 'g')
  const changes = sig.filter((r) => r.knockdown === gene)
  if (changes.length) lines.push([format(GENE_TEXT('changes_label'), { fdr: fdrText }), join(changes.map((r) => r.gene))])
  const changedBy = sig.filter((r) => r.gene === gene)
  if (changedBy.length) lines.push([format(GENE_TEXT('changed_by_label'), { fdr: fdrText }), join(changedBy.map((r) => r.knockdown))])
  if (!lines.length) lines.push([GENE_TEXT('no_screen_label'), GENE_TEXT('no_screen')])
  return lines
}

/** Whether `gene` is in the ';'-joined gene list of a GSEA row. */
const listsGene = (genes: string, gene: string): boolean => (`;${genes};`).includes(`;${gene};`)

/**
 * The markup of gs_summary for a valid fdr: div.gene-summary with the facts
 * and the link that opens the gene in Compare groups.
 */
export function summaryHtml(gene: string, fdr: number, T: Tables): string {
  const facts: [string, string][] = []
  const rankRow = T.healthy.find((r) => r.gene === gene)
  if (!rankRow) facts.push(['Healthy ranking: ', 'not ranked'])
  else {
    const rank: number = rankRow.avg_rank
    let below = 0
    for (const r of T.healthy) if (r.avg_rank < rank) below++
    facts.push(['Healthy ranking: ',
      `${pyFormat(rank, '.2f')}, more variable than ${pyFormat(below / T.healthy.length, '.0%')} of `
      + `${pyFormat(T.healthy.length, ',')} ranked genes`])
  }
  const age = T.geneEffects.find((r) => r.analysis === AGE)
  if (!age) facts.push(['Age: ', 'not tested'])
  else facts.push(['Age: ', `${pyFormat(age.beta * 10, '+.3f')} v per decade (FDR ${pyFormat(age.fdr, '.2g')})`])
  facts.push(...screenFacts(gene, T))
  // GO terms the paper's GSEA found at this FDR that list this gene.
  const listed = T.go.filter((r) => r.fdr < fdr && listsGene(r.genes, gene))
  if (listed.length) {
    // sort_values('fdr') (stable here), then drop_duplicates(analysis, cell_type, term), head(4)
    const sorted = listed.map((r, i) => [r, i] as const).sort((a, b) => (a[0].fdr - b[0].fdr) || (a[1] - b[1])).map(([r]) => r)
    const seen = new Set<string>(), terms: Row[] = []
    for (const r of sorted) {
      const key = JSON.stringify([r.analysis, r.cell_type ?? null, r.term])
      if (seen.has(key)) continue
      seen.add(key); terms.push(r)
    }
    facts.push([format(GENE_TEXT('gsea_label'), { fdr: pyFormat(fdr, 'g') }),
      terms.slice(0, 4).map((r) => `${r.term} (${r.analysis}${typeof r.cell_type === 'string' ? `, ${r.cell_type}` : ''})`).join('; ')])
  }
  const link = format(GENE_TEXT('open_compare'), { gene })
  return `<div class="gene-summary"><h2>${esc(gene)}</h2><ul class="gene-facts">${facts.map(([l, b]) => li(l, b)).join('')}</ul>`
    + `<a class="action-button action-link" id="gs_open_explorer" href="#"><span class="action-label">${esc(link)}</span></a></div>`
}

// ── _open_in_explorer ────────────────────────────────────────────────────────

/** What _open_in_explorer sets in Compare groups (or the warning it shows). */
export type ExplorerPlan =
  | { notify: string }
  | {
    notify: null; gene: string; xType: string; xCat: string; conditions: string[]; cellTypes: string[]
    datasets: Record<string, string[]>   // tab3_ds_<group id> → ticked datasets
    navigate: string
  }

/** app.py ribosomal_note([gene]) */
export function ribosomalNote(gene: string, ribosomal: Set<string>): string {
  if (!ribosomal.has(gene)) return ''
  return format(text('messages.ribosomal_one'), { genes: gene })
}

export function explorerPlan(
  gene: string, analysis: string | null, cellType: string | null,
  ctx: { ribosomal: Set<string>; allGenes: Set<string>; perDataset: Row[] },
): ExplorerPlan {
  if (ctx.ribosomal.has(gene)) return { notify: ribosomalNote(gene, ctx.ribosomal) }
  if (!ctx.allGenes.has(gene)) {
    return { notify: `${gene} has no per-sample estimates in the app, so Compare groups cannot show it.` }
  }
  let conditions: string[], datasets: Set<string>, cellTypes: string[]
  if (analysis === null) {
    // No disease result: the healthy datasets in every cell type.
    conditions = ['Healthy']
    datasets = new Set(DATASET_GROUPS.Healthy)
    cellTypes = [...D.all_cell_types]
  } else {
    conditions = ['Healthy', analysis]
    datasets = new Set(ctx.perDataset.filter((r) => r.gene === gene && r.analysis === analysis).map((r) => r.Dataset as string))
    if (!datasets.size) datasets = new Set(DATASET_GROUPS.Healthy)
    cellTypes = [cellType as string]
  }
  const ticked: Record<string, string[]> = {}
  for (const [grp, names] of Object.entries(DATASET_GROUPS)) ticked[`tab3_ds_${groupId(grp)}`] = names.filter((d) => datasets.has(d))
  return { notify: null, gene, xType: 'Categorical', xCat: 'Dataset', conditions, cellTypes, datasets: ticked, navigate: 'tab3' }
}

/** The result _open_explorer opens: the gene's most significant disease result (smallest p). */
export function bestDiseaseResult(geneEffects: Row[]): { analysis: string; cell_type: string } | null {
  let best: Row | null = null
  for (const r of geneEffects) {
    if (!DISEASES.includes(r.analysis) || r.pval === null || r.pval === undefined) continue
    if (best === null || r.pval < best.pval) best = r   // nsmallest(1) keeps the first of ties
  }
  return best ? { analysis: best.analysis, cell_type: best.cell_type } : null
}

function applyPlan(plan: ExplorerPlan): void {
  if (plan.notify !== null) { notify(plan.notify, 'warning'); return }
  updateSelect('tab3_gene_y', { selected: plan.gene })
  updateRadioButtons('tab3_x_type', plan.xType)
  updateSelect('tab3_x_cat', { selected: plan.xCat })
  updateCheckboxGroup('tab3_conditions', plan.conditions)
  updateCheckboxGroup('tab3_cell_types', plan.cellTypes)
  for (const [id, names] of Object.entries(plan.datasets)) updateCheckboxGroup(id, names)
  navigate(TAB_NAMES.tab3)
}

// ── Data ─────────────────────────────────────────────────────────────────────

let byGene: Promise<Map<string, Row[]>> | null = null
/** effects rows per gene (gs_gene_effects), in table order. */
function effectsOf(gene: string): Promise<Row[]> {
  byGene ??= loadResults('effects').then((rows) => {
    const m = new Map<string, Row[]>()
    for (const r of rows) { const l = m.get(r.gene); if (l) l.push(r); else m.set(r.gene, [r]) }
    return m
  })
  return byGene.then((m) => m.get(gene) ?? [])
}

async function openInExplorer(gene: string, analysis: string | null, cellType: string | null): Promise<void> {
  const [genes, perDataset] = await Promise.all([loadGenes(), loadResults('per_dataset_effects')])
  applyPlan(explorerPlan(gene, analysis, cellType, {
    ribosomal: new Set(genes.ribosomal_genes), allGenes: new Set(genes.all_genes), perDataset,
  }))
}

const html = (markup: string): Node => {
  const t = document.createElement('template')
  t.innerHTML = markup
  return t.content
}

// ── Page ─────────────────────────────────────────────────────────────────────

export function init(): void {
  output('gs_summary', ['gs_gene', 'gs_fdr'], async () => {
    const gene = input('gs_gene')
    req(gene)
    const [healthy, geneEffects, go, knockdown, links] = await Promise.all([
      loadResults('healthy_ranking'), effectsOf(gene), loadResults('go_results'),
      loadResults('knockdown_scores'), loadResults('screen_links'),
    ])
    const fdr = checkedFdr(input('gs_fdr'))
    return html(summaryHtml(gene, fdr, { healthy, geneEffects, go, knockdown, links }))
  })

  output('gs_heatmap', ['gs_gene', 'gs_fdr'], async () => {
    const gene = input('gs_gene')
    req(gene)
    const geneEffects = await effectsOf(gene)
    const fdr = checkedFdr(input('gs_fdr'))
    const heading = h('h3', { class: 'plot-heading' }, GENE_TEXT('heatmap_heading'))
    const { fig, caption } = buildGeneHeatmap(gene, geneEffects, fdr)
    const frag = document.createDocumentFragment()
    frag.append(heading)
    if (fig === null) frag.append(plotMessage(caption))
    else {
      if (caption) frag.append(h('p', { class: 'plot-caption' }, caption))
      frag.append(plotlyUi(fig, {
        onClick: (value) => {
          const [analysis, cellType] = String(value).split('|')
          openInExplorer(input('gs_gene'), analysis, cellType)
        },
      }))
    }
    return frag
  })

  // The link opens the gene's most significant disease result.
  onInputChange((id) => {
    if (id !== 'gs_open_explorer') return
    const gene = input('gs_gene')
    effectsOf(gene).then((rows) => {
      const best = bestDiseaseResult(rows)
      return openInExplorer(gene, best ? best.analysis : null, best ? best.cell_type : null)
    })
  })
}
