// numpy / pandas numerics the plot builders use, with numpy's conventions.

/** np.quantile with the default 'linear' method. */
export function quantile(values: ArrayLike<number>, q: number): number {
  const a = Float64Array.from(values as any).sort()
  if (a.length === 0) return NaN
  const pos = (a.length - 1) * q
  const lo = Math.floor(pos), hi = Math.ceil(pos)
  return a[lo] + (a[hi] - a[lo]) * (pos - lo)
}

/** np.median / pandas median (NaNs skipped, as pandas does). */
export function median(values: ArrayLike<number>): number {
  const a: number[] = []
  for (let i = 0; i < values.length; i++) if (!Number.isNaN(values[i])) a.push(values[i])
  return quantile(a, 0.5)
}

/** np.round (half to even), to `decimals` places. */
export function npRound(v: number, decimals = 0): number {
  const f = 10 ** decimals
  const x = v * f
  const r = Math.round(x)
  const rounded = Math.abs(x % 1) === 0.5 ? 2 * Math.round(x / 2) : r
  return rounded / f
}

/** Float32 rounding, as numpy float32 columns hold the values. */
export const f32 = Math.fround

/** Deterministic PRNG (mulberry32), for subsamples and jitter. Cannot match numpy's draws. */
export function rng(seed: number): () => number {
  let a = seed >>> 0
  return () => {
    a = (a + 0x6d2b79f5) >>> 0
    let t = a
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

/** Fisher–Yates shuffle of indices 0..n-1 with a seeded PRNG. */
export function shuffledIndices(n: number, seed: number): Uint32Array {
  const idx = new Uint32Array(n)
  for (let i = 0; i < n; i++) idx[i] = i
  const r = rng(seed)
  for (let i = n - 1; i > 0; i--) {
    const j = Math.floor(r() * (i + 1))
    const t = idx[i]; idx[i] = idx[j]; idx[j] = t
  }
  return idx
}
