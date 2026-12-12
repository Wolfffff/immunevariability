// Browse an analysis: every golden (build/golden/results.py) against the TS builders.
// Nothing is ignored: the page draws no random points (no jitter, no subsampling),
// and no ties reach a sort that numpy would leave unordered (checked on the data).
import { describe, expect, it } from 'vitest'
import { prepareFigure } from '../src/core/plot'
import { Silent } from '../src/core/output'
import { averageRanks, resultsView, short, spearmanRho, typedGenes, type ResInputs } from '../src/pages/results_plots'
import { asJson, diff, listGoldens, loadGolden } from './golden'

const names = listGoldens('results')

describe('results goldens', () => {
  it('has goldens', () => { expect(names.length).toBeGreaterThanOrEqual(60) })
  for (const name of names) {
    it(name, async () => {
      const g = loadGolden('results', name)
      const view = await resultsView(g.inputs as ResInputs)
      if (g.figure === null) {
        expect(view.fig).toBeNull()
        expect(view.caption).toBe(g.message)
        return
      }
      expect(view.fig).not.toBeNull()
      expect(view.zoom).toBe(g.zoom)
      expect(view.caption).toBe(g.caption)
      expect(diff(asJson(prepareFigure(view.fig!, view.zoom)), g.figure)).toEqual([])
    })
  }
})

describe('results helpers', () => {
  const base: ResInputs = {
    res_analysis: 'COVID-19', res_mode: 'single', res_compare: 'Lupus', res_cell_type: 'All',
    res_gene_set: '', res_custom_genes: '', res_fdr: 0.05, res_n_labels: 10,
  }
  it('an FDR outside (0, 1] or missing stops silently (req)', async () => {
    for (const bad of [null, 0, -0.1, 1.5, NaN]) {
      await expect(resultsView({ ...base, res_fdr: bad as any })).rejects.toBeInstanceOf(Silent)
    }
  })
  it('FDR of exactly 1 is allowed', async () => {
    expect((await resultsView({ ...base, res_fdr: 1 })).fig).not.toBeNull()
  })
  it('typed genes: split on whitespace, comma and semicolon; case-insensitive', () => {
    expect(typedGenes(' stat1,Irf7;;ZZZ\n isg15 ', ['STAT1', 'IRF7', 'ISG15'])).toEqual([['STAT1', 'IRF7', 'ISG15'], ['ZZZ']])
    expect(typedGenes('', ['A'])).toEqual([[], []])
  })
  it('_short cuts at 48 characters with an ellipsis', () => {
    expect(short('a'.repeat(48))).toBe('a'.repeat(48))
    expect(short('a'.repeat(49))).toBe('a'.repeat(47) + '…')
  })
  it('spearman rho uses average ranks for ties', () => {
    expect(Array.from(averageRanks([3, 1, 3, 2]))).toEqual([3.5, 1, 3.5, 2])
    const x = [1, 2, 3, 4, 5, 6], y = [1, 3, 2, 5, 5, 6]
    // scipy.stats.spearmanr(x, y).statistic
    expect(Math.abs(spearmanRho(x, y) - 0.9276336570439175)).toBeLessThan(1e-6)
    expect(Number.isNaN(spearmanRho([1, 1, 1], [1, 2, 3]))).toBe(true)
  })
})
