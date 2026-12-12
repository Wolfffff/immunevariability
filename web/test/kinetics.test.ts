// Goldens for Burst kinetics (per gene / per sample): web/golden/kinetics/*.json from build/golden/kinetics.py.
// Python shuffles the points with numpy's RNG, which cannot be reproduced, so every point-level trace
// (scattergl and the density contour) is compared as a multiset: its rows (x, y, marker.color,
// customdata) are sorted by customdata, colour, x, y on both sides before the figures are diffed.
import { describe, it, expect } from 'vitest'
import { asJson, diff, listGoldens, loadGolden } from './golden'
import { prepareFigure } from '../src/core/plot'
import { NothingToPlot } from '../src/core/output'
import { tab1Render, tab2Render, type KineticsSel } from '../src/pages/kinetics_shared'

function sortPoints(fig: any): any {
  for (const t of fig.data) {
    if (t.type !== 'scattergl' && t.type !== 'histogram2dcontour') continue
    const n = t.x.length
    const color = Array.isArray(t.marker?.color) ? t.marker.color : null
    const key = (i: number) => (t.customdata ? JSON.stringify(t.customdata[i]) : '') + '|' + (color ? color[i] : '')
    const idx = Array.from({ length: n }, (_, i) => i).sort((a, b) => {
      const ka = key(a), kb = key(b)
      if (ka !== kb) return ka < kb ? -1 : 1
      return t.x[a] - t.x[b] || t.y[a] - t.y[b]
    })
    const pick = (arr: any[]) => idx.map((i) => arr[i])
    t.x = pick(t.x); t.y = pick(t.y)
    if (t.customdata) t.customdata = pick(t.customdata)
    if (color) t.marker.color = pick(color)
  }
  return fig
}

describe('kinetics goldens', () => {
  const names = listGoldens('kinetics')
  it('has goldens', () => { expect(names.length).toBeGreaterThanOrEqual(20) })
  for (const name of names) {
    it(name, async () => {
      const g = loadGolden('kinetics', name)
      const sel = g.inputs as KineticsSel & { page: string }
      const render = sel.page === 'tab1' ? tab1Render : tab2Render
      let result: Awaited<ReturnType<typeof render>> | null = null
      try {
        result = await render(sel)
      } catch (e) {
        if (!(e instanceof NothingToPlot)) throw e
        expect(e.message).toBe(g.message)
        expect(g.figure).toBeNull()
        return
      }
      expect(g.message).toBeNull()
      expect(result.caption).toBe(g.caption)
      const mine = sortPoints(asJson(prepareFigure(result.fig, g.zoom)))
      const golden = sortPoints(g.figure)
      // Python expands a named colorscale ('Viridis', 'Greys') into its colour list; plotly.js
      // resolves the name to the same scale, so a name on our side stands for the expanded list.
      mine.data.forEach((t: any, i: number) => {
        if (typeof t.colorscale === 'string') golden.data[i].colorscale = t.colorscale
        if (typeof t.marker?.colorscale === 'string') golden.data[i].marker.colorscale = t.marker.colorscale
      })
      expect(diff(mine, golden)).toEqual([])
    })
  }
})
