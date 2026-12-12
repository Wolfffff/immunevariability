import { describe, it, expect } from 'vitest'
import { loadVSummary, loadOneGene, loadResults } from '../src/core/data'
import { pyFormat } from '../src/core/fmt'

describe('core', () => {
  it('loads data', async () => {
    const v = await loadVSummary(['SLE_CLUES'])
    expect(v.n).toBeGreaterThan(1000)
    expect(typeof v.gene[0]).toBe('string')
    const g = await loadOneGene('TXNIP')
    expect(g.length).toBe(13708)
    expect((await loadResults('effects')).length).toBe(22045)
  })
  it('formats like Python', () => {
    expect(pyFormat(0.000123, '.2g')).toBe('0.00012')
    expect(pyFormat(1.5e-7, '.2g')).toBe('1.5e-07')
    expect(pyFormat(0.05, 'g')).toBe('0.05')
    expect(pyFormat(12345, ',')).toBe('12,345')
    expect(pyFormat(0.4567, '.0%')).toBe('46%')
    expect(pyFormat(0.1234, '+.3f')).toBe('+0.123')
  })
})
