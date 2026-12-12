// Python str.format / f-string number formatting, for the captions and facts
// the Shiny app wrote with f'{x:.2f}', '{:,}', '{:.0%}', '{:+.3f}', '{:.2g}', '{:g}'.

function stripZeros(s: string): string {
  if (!s.includes('.')) return s
  return s.replace(/0+$/, '').replace(/\.$/, '')
}

function formatG(v: number, p: number, alt = false): string {
  if (p === 0) p = 1
  if (v === 0) return '0'
  if (!isFinite(v)) return isNaN(v) ? 'nan' : v > 0 ? 'inf' : '-inf'
  const exp = Number(v.toExponential(p - 1).split('e')[1])
  if (exp >= -4 && exp < p) {
    const s = v.toFixed(Math.max(0, p - 1 - exp))
    return alt ? s : stripZeros(s)
  }
  let [m, e] = v.toExponential(p - 1).split('e')
  if (!alt) m = stripZeros(m)
  const sign = e[0] === '-' ? '-' : '+'
  const digits = e.replace(/^[+-]/, '').padStart(2, '0')
  return `${m}e${sign}${digits}`
}

function groupThousands(s: string): string {
  const [i, f] = s.split('.')
  const neg = i.startsWith('-')
  const body = (neg ? i.slice(1) : i).replace(/\B(?=(\d{3})+(?!\d))/g, ',')
  return (neg ? '-' : '') + body + (f !== undefined ? '.' + f : '')
}

/** Format one value with a Python format spec such as '.2f', '+.3f', ',', '.0%', 'g', '.2g'. */
export function pyFormat(value: any, spec = ''): string {
  if (spec === '' ) {
    if (typeof value === 'number') return Number.isInteger(value) ? String(value) : pyRepr(value)
    return String(value)
  }
  const m = /^([+\- ])?(,)?(?:\.(\d+))?([fgde%])?$/.exec(spec)
  if (!m || typeof value !== 'number') throw new Error(`pyFormat: unsupported spec ${spec}`)
  const [, sign, comma, precStr, type] = m
  const prec = precStr === undefined ? undefined : Number(precStr)
  let s: string
  switch (type) {
    case 'f': s = value.toFixed(prec ?? 6); break
    case 'e': s = value.toExponential(prec ?? 6).replace(/e([+-])(\d)$/, 'e$10$2'); break
    case '%': s = (value * 100).toFixed(prec ?? 6) + '%'; break
    case 'g': s = formatG(value, prec ?? 6); break
    case 'd': s = String(Math.round(value)); break
    default: s = Number.isInteger(value) ? String(value) : (prec !== undefined ? formatG(value, prec) : pyRepr(value))
  }
  if (comma) s = groupThousands(s)
  if (sign === '+' && value >= 0 && !s.startsWith('-')) s = '+' + s
  if (sign === ' ' && value >= 0) s = ' ' + s
  return s
}

/** Python repr() of a float: shortest round-trip, with '.0' on integers. */
export function pyRepr(v: number): string {
  if (Number.isInteger(v)) return v.toFixed(1)
  const s = String(v)
  return s.replace(/e([+-])(\d)$/, 'e$10$2')
}

/** str.format with named fields, e.g. format('{score} of {n:,}', {score: 1, n: 1000}). */
export function format(template: string, values: Record<string, any>): string {
  return template.replace(/\{\{|\}\}|\{(\w+)(?::([^}]*))?\}/g, (whole, name, spec) => {
    if (whole === '{{') return '{'
    if (whole === '}}') return '}'
    if (!(name in values)) throw new Error(`format: no value for ${name}`)
    return pyFormat(values[name], spec ?? '')
  })
}
