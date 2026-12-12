// Compare a TS-built figure with a Python golden (build/golden/_common.py).
import fs from 'node:fs'
import path from 'node:path'

export function loadGolden(page: string, name: string): any {
  return JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'golden', page, `${name}.json`), 'utf8'))
}
export function listGoldens(page: string): string[] {
  const dir = path.join(__dirname, '..', 'golden', page)
  return fs.existsSync(dir) ? fs.readdirSync(dir).filter((f) => f.endsWith('.json')).map((f) => f.slice(0, -5)) : []
}

const isTyped = (v: any) => ArrayBuffer.isView(v)
function norm(v: any): any {
  if (isTyped(v)) return Array.from(v as any)
  if (v instanceof Map) return Object.fromEntries(v)
  return v
}

/**
 * Differences between `actual` and `expected` (empty when they match).
 * Numbers match within rtol/atol (float32 data); undefined and null keys
 * absent on one side are ignored; `ignore` lists paths (regexps) to skip.
 */
export function diff(actual: any, expected: any, opts: { rtol?: number; atol?: number; ignore?: RegExp[] } = {}, p = ''): string[] {
  const rtol = opts.rtol ?? 1e-5, atol = opts.atol ?? 1e-6
  if (opts.ignore?.some((r) => r.test(p))) return []
  actual = norm(actual); expected = norm(expected)
  if (typeof expected === 'number' || typeof actual === 'number') {
    if (typeof expected === 'number' && typeof actual === 'number') {
      if (Number.isNaN(expected) && Number.isNaN(actual)) return []
      return Math.abs(actual - expected) <= atol + rtol * Math.abs(expected) ? [] : [`${p}: ${actual} != ${expected}`]
    }
    if ((expected === null && Number.isNaN(actual)) || (actual === null && Number.isNaN(expected))) return []
    return [`${p}: ${JSON.stringify(actual)} != ${JSON.stringify(expected)}`]
  }
  if (Array.isArray(expected) || Array.isArray(actual)) {
    if (!Array.isArray(expected) || !Array.isArray(actual)) return [`${p}: array vs non-array (${JSON.stringify(actual)?.slice(0, 80)} vs ${JSON.stringify(expected)?.slice(0, 80)})`]
    if (actual.length !== expected.length) return [`${p}: length ${actual.length} != ${expected.length}`]
    const out: string[] = []
    for (let i = 0; i < expected.length && out.length < 20; i++) out.push(...diff(actual[i], expected[i], opts, `${p}[${i}]`))
    return out
  }
  if (expected && typeof expected === 'object' && actual && typeof actual === 'object') {
    const out: string[] = []
    for (const k of new Set([...Object.keys(expected), ...Object.keys(actual)])) {
      const a = actual[k], e = expected[k]
      if ((a === undefined || a === null) && (e === undefined || e === null)) continue
      out.push(...diff(a, e, opts, p ? `${p}.${k}` : k))
      if (out.length >= 40) break
    }
    return out
  }
  return actual === expected ? [] : [`${p}: ${JSON.stringify(actual)} != ${JSON.stringify(expected)}`]
}

/** A deep copy through JSON, as plotly.js receives it (typed arrays to lists). */
export function asJson(fig: any): any {
  return JSON.parse(JSON.stringify(fig, (_k, v) => (ArrayBuffer.isView(v) ? Array.from(v as any) : v)))
}
