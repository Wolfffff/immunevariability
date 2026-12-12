// In tests, fetch() reads the built data from disk: /data/... from
// web/public/data, and per-gene parquet from ../site_data/persample.
import fs from 'node:fs'
import path from 'node:path'

const PUBLIC = path.join(__dirname, '..', 'public')
const PERSAMPLE = path.join(__dirname, '..', '..', 'site_data', 'persample')

globalThis.fetch = (async (url: string) => {
  let file: string
  const m = /\/persample\/([^/]+)\.parquet$/.exec(url)
  if (m) file = path.join(PERSAMPLE, decodeURIComponent(m[1]) + '.parquet')
  else file = path.join(PUBLIC, decodeURIComponent(url.replace(/^https?:\/\/[^/]+/, '')))
  if (!fs.existsSync(file)) return new Response(null, { status: 404 })
  return new Response(fs.readFileSync(file))
}) as any
