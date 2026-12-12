import { describe, it, expect } from 'vitest'
import { listGoldens, loadGolden, diff, asJson } from './golden'
import { prepareFigure } from '../src/core/plot'
import { estimateV, posteriorFigure, snapshotFigure, summaryLine, traceFigure, sampleCells, TOO_FEW } from '../src/pages/method'

const names = listGoldens('method')
const tight = { rtol: 1e-6, atol: 1e-6 }

describe('method page goldens', () => {
  it('has goldens', () => expect(names.length).toBeGreaterThanOrEqual(20))
  for (const name of names) {
    const g = loadGolden('method', name)
    const i = g.inputs
    const b = Math.exp(i.log_b), k = Math.exp(i.log_k)
    const counts: number[] = i.counts
    it(name, () => {
      if (name.endsWith('_trace')) {
        // y values are random draws (numpy RNG): compare structure, x grid and the mean line only.
        const fig = asJson(prepareFigure(traceFigure(b, k, i.redraw), g.zoom))
        expect(diff(fig, g.figure, { ...tight, ignore: [/^data\[0\]\.y/] })).toEqual([])
        expect(fig.data[0].y.length).toBe(g.figure.data[0].y.length)
        expect(fig.data[0].y.every((y: number) => Number.isFinite(y) && y >= 0)).toBe(true)
      } else if (name.endsWith('_snapshot')) {
        expect(diff(asJson(prepareFigure(snapshotFigure(counts, b, k, i.capture), g.zoom)), g.figure, tight)).toEqual([])
      } else if (name.endsWith('_posterior')) {
        const est = estimateV(counts, i.capture)
        if (g.message !== null) { expect(est).toBeNull(); expect(g.message).toBe(TOO_FEW); return }
        expect(diff(asJson(prepareFigure(posteriorFigure(est!, i.log_b - i.log_k), g.zoom)), g.figure, tight)).toEqual([])
      } else if (name.endsWith('_summary')) {
        const est = estimateV(counts, i.capture)
        expect(summaryLine(b, k, counts, est)).toBe(g.caption)
        if (i.estimate) {
          expect(diff({ ...est, grid: Array.from(est!.grid), density: Array.from(est!.density) }, i.estimate, tight)).toEqual([])
        } else expect(est).toBeNull()
      }
    })
  }
  it('sampler draws sensible counts', () => {
    const c = sampleCells(Math.exp(2.3), 1, 0.1, 4000, 1)
    const mean = c.reduce((s, x) => s + x, 0) / c.length
    expect(Math.abs(mean - Math.exp(2.3) * 0.1)).toBeLessThan(0.15 * Math.exp(2.3) * 0.1 + 0.1)
    const big = sampleCells(50, 20, 0.5, 2000, 2)
    expect(Math.abs(big.reduce((s, x) => s + x, 0) / big.length / 500 - 1)).toBeLessThan(0.1)
  })
})
