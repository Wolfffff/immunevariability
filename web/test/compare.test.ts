import { describe, it, expect } from 'vitest'
import { asJson, diff, listGoldens, loadGolden } from './golden'
import { prepareFigure } from '../src/core/plot'
import { NothingToPlot } from '../src/core/output'
import { computeTab3 } from '../src/pages/compare'

const names = listGoldens('compare')

// numpy's jitter draws cannot be reproduced: the x positions of the jittered
// scattergl overlay in categorical mode (the traces after each box) are
// compared as a range check instead (below). Box x, y, customdata, colours,
// layout etc. are compared exactly.
const isJitterTrace = (t: any, mode: string) => mode === 'Categorical' && t.type === 'scattergl'

describe('compare', () => {
  it('has goldens', () => expect(names.length).toBeGreaterThan(10))
  for (const name of names) {
    it(name, async () => {
      const g = loadGolden('compare', name)
      const i = g.inputs
      const run = computeTab3({
        gene_y: i.tab3_gene_y, y_metric: i.tab3_y_metric, x_type: i.tab3_x_type, x_cat: i.tab3_x_cat,
        gene_x: i.tab3_gene_x, x_metric: i.tab3_x_metric, color_by: i.tab3_color_by,
        cell_types: i.tab3_cell_types, conditions: i.tab3_conditions, datasets: i.datasets,
      })
      if (g.message !== null) {
        await expect(run).rejects.toBeInstanceOf(NothingToPlot)
        await expect(run).rejects.toThrow(g.message)
        return
      }
      const fig = asJson(prepareFigure(await run, g.zoom))
      // Compare everything except jittered x of the scattergl traces.
      const gf = g.figure
      const stripped = (f: any) => ({
        ...f, data: f.data.map((t: any) => (isJitterTrace(t, i.tab3_x_type) ? { ...t, x: undefined } : t)),
      })
      expect(diff(stripped(fig), stripped(gf))).toEqual([])
      // Jittered points stay inside their own box: same box centre +- box_width * 0.4.
      if (i.tab3_x_type === 'Categorical') {
        gf.data.forEach((t: any, k: number) => {
          if (!isJitterTrace(t, 'Categorical')) return
          const box = gf.data[k - 1], mine = fig.data[k]
          expect(mine.x.length).toBe(box.x.length)
          const r = box.width * 0.4 + 1e-5
          mine.x.forEach((x: number, j: number) => expect(Math.abs(x - box.x[j])).toBeLessThanOrEqual(r))
        })
      }
    }, 60000)
  }
})
