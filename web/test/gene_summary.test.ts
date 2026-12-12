// Goldens of "Look up a gene": web/build/golden/gene_summary.py
import { describe, it, expect } from 'vitest'
import { loadGolden, listGoldens, diff, asJson } from './golden'
import { prepareFigure } from '../src/core/plot'
import { loadResults, loadGenes } from '../src/core/data'
import { buildGeneHeatmap } from '../src/pages/gene_heatmap'
import { summaryHtml, checkedFdr, explorerPlan, bestDiseaseResult, type Tables } from '../src/pages/gene_summary'
import { Silent } from '../src/core/output'

const PAGE = 'gene_summary'
const names = listGoldens(PAGE)
const cases = names.filter((n) => !n.startsWith('_') && !n.startsWith('explorer_'))
const explorers = names.filter((n) => n.startsWith('explorer_'))
const bulk = names.filter((n) => n.startsWith('_bulk_'))

// Python's pretty-printer puts every tag on its own line; the rest is text.
const flat = (s: string) => s.replace(/\n\s*/g, '')

async function tablesFor(gene: string): Promise<Tables> {
  const [healthy, effects, go, knockdown, links] = await Promise.all([
    loadResults('healthy_ranking'), loadResults('effects'), loadResults('go_results'),
    loadResults('knockdown_scores'), loadResults('screen_links'),
  ])
  return { healthy, geneEffects: effects.filter((r) => r.gene === gene), go, knockdown, links }
}

describe('gene summary and heatmap', () => {
  it('has goldens', () => {
    expect(cases.length).toBeGreaterThanOrEqual(12)
    expect(explorers.length).toBeGreaterThanOrEqual(7)
  })

  for (const name of cases) {
    it(`case ${name}`, async () => {
      const g = loadGolden(PAGE, name)
      const { gene, fdr } = g.inputs
      if (g.inputs.silent) {
        // gs_summary and gs_heatmap stop silently (req)
        if (gene) expect(() => checkedFdr(fdr)).toThrow(Silent)
        else expect(gene).toBeFalsy()
        return
      }
      const T = await tablesFor(gene)
      expect(flat(g.html)).toBe(summaryHtml(gene, checkedFdr(fdr), T))
      const { fig, caption } = buildGeneHeatmap(gene, T.geneEffects, checkedFdr(fdr))
      if (g.figure === null) {
        expect(fig).toBeNull()
        expect(caption).toBe(g.message)
      } else {
        expect(fig).not.toBeNull()
        expect(caption).toBe(g.caption)
        expect(diff(asJson(prepareFigure(fig!, g.zoom)), g.figure)).toEqual([])
      }
    })
  }

  // Which conditions, datasets and cell types _open_in_explorer would set.
  for (const name of explorers) {
    it(`open in Compare groups: ${name}`, async () => {
      const g = loadGolden(PAGE, name)
      const { gene, analysis, cell_type, expected } = g.inputs
      const [genes, perDataset] = await Promise.all([loadGenes(), loadResults('per_dataset_effects')])
      const ctx = { ribosomal: new Set(genes.ribosomal_genes), allGenes: new Set(genes.all_genes), perDataset }
      const plan: any = explorerPlan(gene, analysis, cell_type, ctx)
      if (expected.notify) { expect(plan).toEqual({ notify: expected.notify }); return }
      expect(plan).toEqual({
        notify: null, gene: expected.gene, xType: expected.x_type, xCat: expected.x_cat,
        conditions: expected.conditions, cellTypes: expected.cell_types, datasets: expected.datasets,
        navigate: expected.navigate,
      })
    })
  }

  // The link: the gene's most significant disease result by smallest p.
  it('open link picks the golden analysis and cell type', async () => {
    for (const name of explorers.filter((n) => n.startsWith('explorer_link_'))) {
      const g = loadGolden(PAGE, name)
      const rows = (await loadResults('effects')).filter((r) => r.gene === g.inputs.gene)
      const best = bestDiseaseResult(rows)
      expect(best?.analysis ?? null).toBe(g.inputs.analysis)
      expect(best?.cell_type ?? null).toBe(g.inputs.cell_type)
    }
  })

  // ~1000 genes at two thresholds: the facts, the GSEA line and its ordering.
  for (const name of bulk) {
    it(`bulk summaries ${name}`, async () => {
      const g = loadGolden(PAGE, name)
      const [healthy, effects, go, knockdown, links] = await Promise.all([
        loadResults('healthy_ranking'), loadResults('effects'), loadResults('go_results'),
        loadResults('knockdown_scores'), loadResults('screen_links'),
      ])
      const byGene = new Map<string, any[]>()
      for (const r of effects) { const l = byGene.get(r.gene); if (l) l.push(r); else byGene.set(r.gene, [r]) }
      const bad: string[] = []
      for (const [gene, html] of Object.entries<string>(g.inputs.summaries)) {
        const ts = summaryHtml(gene, g.inputs.fdr, { healthy, geneEffects: byGene.get(gene) ?? [], go, knockdown, links })
        if (ts !== flat(html)) bad.push(`${gene}\n  ts: ${ts}\n  py: ${flat(html)}`)
      }
      expect(bad.slice(0, 3)).toEqual([])
      expect(Object.keys(g.inputs.summaries).length).toBeGreaterThan(500)
    })
  }
})
