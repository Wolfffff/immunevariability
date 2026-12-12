// Data loaders. Everything is fetched on demand and cached for the session.

// Per-gene per-sample parquet files (tools/split_persample.py), the same files
// the Shinylive site read. Override with VITE_DATA_BASE (e.g. a local copy).
export const DATA_BASE: string = (import.meta.env.VITE_DATA_BASE as string) || 'https://data.immunevariability.org'
const LOCAL = import.meta.env.BASE_URL + 'data/'

const jsonCache = new Map<string, Promise<any>>()
export function loadJson<T = any>(path: string): Promise<T> {
  let p = jsonCache.get(path)
  if (!p) {
    p = fetch(LOCAL + path).then((r) => {
      if (!r.ok) throw new Error(`GET ${path}: ${r.status}`)
      return r.json()
    })
    jsonCache.set(path, p)
  }
  return p
}

export interface Genes {
  all_genes: string[]
  picker_genes: string[]
  ribosomal_genes: string[]
  result_genes: string[]
  gene_set_names: string[]
}
export const loadGenes = () => loadJson<Genes>('genes.json')

/** A column-oriented table: {column: values[]}, all columns the same length. */
export type Columns = Record<string, any[]>
export type Row = Record<string, any>

export function nrows(t: Columns): number {
  const k = Object.keys(t)[0]
  return k ? t[k].length : 0
}
export function toRows(t: Columns): Row[] {
  const n = nrows(t), keys = Object.keys(t), out: Row[] = new Array(n)
  for (let i = 0; i < n; i++) {
    const r: Row = {}
    for (const k of keys) r[k] = t[k][i]
    out[i] = r
  }
  return out
}

/** One of the paper's result tables (results_data.py), as rows. */
const rowsCache = new Map<string, Promise<Row[]>>()
export function loadResults(name: 'healthy_ranking' | 'effects' | 'per_dataset_effects' | 'go_results'
  | 'knockdown_scores' | 'screen_links' | 'datasets'): Promise<Row[]> {
  let p = rowsCache.get(name)
  if (!p) { p = loadJson<Columns>(`results/${name}.json`).then(toRows); rowsCache.set(name, p) }
  return p
}
/** {GO term: genes} (results_data.gene_set_genes). */
export const loadGeneSets = () => loadJson<Record<string, string[]>>('gene_sets.json')

// ── Per-sample rows of one gene (data.load_one_gene) ─────────────────────────
export interface SampleRow {
  gene: string; cell_type: string; SampleID: string; log_b: number; log_k: number
  Dataset: string; disease: string; condition_group: string; sex: string; age: number | null
}
const geneCache = new Map<string, Promise<SampleRow[]>>()
export function geneUrl(gene: string): string {
  return `${DATA_BASE.replace(/\/$/, '')}/persample/${encodeURIComponent(gene)}.parquet`
}
export function isGeneCached(gene: string): boolean { return geneCache.has(gene) }
export function loadOneGene(gene: string): Promise<SampleRow[]> {
  let p = geneCache.get(gene)
  if (!p) {
    p = (async () => {
      const r = await fetch(geneUrl(gene))
      if (!r.ok) throw new Error(`GET ${geneUrl(gene)} returned ${r.status}`)
      // The parquet reader loads only with the first gene (it is most of the JS).
      const [{ parquetReadObjects }, { compressors }, file] = await Promise.all([
        import('hyparquet'), import('hyparquet-compressors'), r.arrayBuffer()])
      const rows = (await parquetReadObjects({ file, compressors })) as any[]
      // As data.py: gene column added, missing sex named, float32 kept.
      return rows.map((o) => ({
        gene, cell_type: o.cell_type, SampleID: o.SampleID, log_b: o.log_b, log_k: o.log_k,
        Dataset: o.Dataset, disease: o.disease, condition_group: o.condition_group,
        sex: o.sex ?? 'Not recorded', age: o.age ?? null,
      }))
    })()
    p.catch(() => geneCache.delete(gene))
    geneCache.set(gene, p)
  }
  return p
}
/** data.load_persample: rows of several genes, in the order given. */
export async function loadPersample(genes: string[]): Promise<SampleRow[]> {
  const parts = await Promise.all(genes.map(loadOneGene))
  return parts.flat()
}

// ── v_summary (data.v_summary), one binary file per dataset ──────────────────
export interface VSummary {
  n: number
  gene: string[]; cell_type: string[]; Dataset: string[]; disease: string[]; condition_group: string[]
  median_v: Float32Array; median_log_b: Float32Array; median_log_k: Float32Array
  median_log_mu: Float32Array; sd_v: Float32Array; n_samples: Uint32Array
}
interface VMeta { dicts: Record<string, string[]>; datasets: Record<string, number>; columns: [string, string][] }
const ARRAYS: Record<string, any> = { uint8: Uint8Array, uint16: Uint16Array, uint32: Uint32Array, float32: Float32Array }
const dsCache = new Map<string, Promise<Record<string, any>>>()
function loadDataset(ds: string, meta: VMeta): Promise<Record<string, any>> {
  let p = dsCache.get(ds)
  if (!p) {
    p = fetch(`${LOCAL}v_summary/${encodeURIComponent(ds)}.bin`).then((r) => r.arrayBuffer()).then((buf) => {
      const n = meta.datasets[ds], cols: Record<string, any> = {}
      let off = 0
      for (const [name, dtype] of meta.columns) {
        const A = ARRAYS[dtype]
        cols[name] = new A(buf, off, n)
        off += Math.ceil((n * A.BYTES_PER_ELEMENT) / 4) * 4
      }
      return cols
    })
    dsCache.set(ds, p)
  }
  return p
}
/** v_summary rows of the given datasets, with string columns decoded. */
export async function loadVSummary(datasets: string[]): Promise<VSummary> {
  const meta = await loadJson<VMeta>('v_summary/meta.json')
  const parts = await Promise.all(datasets.filter((d) => d in meta.datasets).map(async (ds) => [ds, await loadDataset(ds, meta)] as const))
  const n = parts.reduce((s, [ds]) => s + meta.datasets[ds], 0)
  const out: any = { n, gene: new Array(n), cell_type: new Array(n), Dataset: new Array(n), disease: new Array(n), condition_group: new Array(n) }
  for (const [name, dtype] of meta.columns) if (!(name in meta.dicts)) out[name] = new ARRAYS[dtype](n)
  let o = 0
  for (const [ds, cols] of parts) {
    const m = meta.datasets[ds]
    for (let i = 0; i < m; i++) {
      out.gene[o + i] = meta.dicts.gene[cols.gene[i]]
      out.cell_type[o + i] = meta.dicts.cell_type[cols.cell_type[i]]
      out.disease[o + i] = meta.dicts.disease[cols.disease[i]]
      out.condition_group[o + i] = meta.dicts.condition_group[cols.condition_group[i]]
      out.Dataset[o + i] = ds
    }
    for (const [name] of meta.columns) if (!(name in meta.dicts)) out[name].set(cols[name], o)
    o += m
  }
  return out as VSummary
}
