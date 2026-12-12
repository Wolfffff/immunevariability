// Shiny's render.ui outputs: an output re-renders when an input it reads
// changes, only while its page is showing, with the busy spinner after 500 ms.
import { onInputChange } from './inputs'

export class NothingToPlot extends Error {}
/** app.py _need: stop with a message that says what to do to get a plot. */
export function need(condition: any, message: string): void {
  const empty = Array.isArray(condition) ? condition.length === 0 : !condition
  if (empty) throw new NothingToPlot(message)
}
/** shiny req(): stop silently (the output keeps its last content). */
export class Silent extends Error {}
export function req(condition: any): void {
  const empty = Array.isArray(condition) ? condition.length === 0 : condition === null || condition === undefined || condition === '' || condition === false
  if (empty) throw new Silent()
}

export function h(tag: string, attrs: Record<string, any> | null = null, ...children: (Node | string | null | undefined | false)[]): HTMLElement {
  const el = document.createElement(tag)
  if (attrs) for (const [k, v] of Object.entries(attrs)) {
    if (v === null || v === undefined || v === false) continue
    el.setAttribute(k === 'className' ? 'class' : k, v === true ? '' : String(v))
  }
  for (const c of children) if (c !== null && c !== undefined && c !== false) el.append(c)
  return el
}

/** app.py plot_message */
export const plotMessage = (text: string) => h('div', { class: 'plot-message' }, h('p', null, text))
/** app.py with_caption */
export function withCaption(caption: string, plot: Node): DocumentFragment {
  const f = document.createDocumentFragment()
  if (caption) f.append(h('p', { class: 'plot-caption' }, caption))
  f.append(plot)
  return f
}

type Content = Node | string | null

/**
 * Put `content` into `el`. A new plot is drawn in a hidden layer the size of
 * the output, over the old content, and replaces it only once drawn: no blank
 * frame, no "Loading plot", no jump in layout on re-render.
 */
async function swap(el: HTMLElement, content: Content, stale: () => boolean): Promise<void> {
  const nodes = content === null ? [] : [content]
  const plots = content instanceof Node && 'querySelectorAll' in content
    ? [...(content as ParentNode).querySelectorAll('.plotly-output')] : []
  if (!plots.length || !el.firstChild) {
    // A first plot fades in over the reserved space (style in capture_ui.py).
    plots.forEach((p) => p.classList.add('atlas-fade-in'))
    el.replaceChildren(...nodes)
    return
  }
  const layer = document.createElement('div')
  layer.className = 'html-fill-container atlas-swap-layer'
  layer.setAttribute('style', 'position:absolute;inset:0;display:flex;flex-direction:column;visibility:hidden;pointer-events:none')
  layer.append(...nodes)
  const position = el.style.position
  if (getComputedStyle(el).position === 'static') el.style.position = 'relative'
  el.append(layer)
  await Promise.all(plots.map((p) => (p as any).drawn))
  el.style.position = position
  if (stale()) { layer.remove(); return }
  el.replaceChildren(...layer.childNodes)
  window.dispatchEvent(new Event('resize'))
}
interface Output { id: string; deps: Set<string> | null; render: () => Content | Promise<Content>; dirty: boolean; seq: number }
const outputs: Output[] = []

function visible(el: HTMLElement): boolean {
  const pane = el.closest('.tab-pane')
  return !pane || pane.classList.contains('active')
}

async function run(o: Output): Promise<void> {
  const el = document.getElementById(o.id)
  if (!el) return
  if (!visible(el)) { o.dirty = true; return }
  o.dirty = false
  const seq = ++o.seq
  const busy = window.setTimeout(() => el.classList.add('recalculating'), 0)
  try {
    let content: Content
    try {
      content = await o.render()
    } catch (err) {
      if (err instanceof Silent) return
      if (err instanceof NothingToPlot) content = plotMessage(err.message)
      else { console.error(err); content = h('div', { class: 'shiny-output-error' }, String((err as Error).message ?? err)) }
    }
    if (seq !== o.seq) return
    await swap(el, content, () => seq !== o.seq)
  } finally {
    clearTimeout(busy)
    if (seq === o.seq) el.classList.remove('recalculating')
  }
}

/**
 * Bind output `id` to `render`. `deps` lists the input ids it reads (null:
 * re-render on any input change). Returns a function that forces a re-render.
 */
export function output(id: string, deps: string[] | null, render: () => Content | Promise<Content>): () => void {
  const o: Output = { id, deps: deps ? new Set(deps) : null, render, dirty: true, seq: 0 }
  outputs.push(o)
  run(o)
  return () => run(o)
}

const pending = new Set<Output>()
let scheduled = false
onInputChange((id) => {
  for (const o of outputs) if (!o.deps || o.deps.has(id)) pending.add(o)
  if (!scheduled) {
    scheduled = true
    queueMicrotask(() => { scheduled = false; const list = [...pending]; pending.clear(); list.forEach(run) })
  }
})
/** Called when a page is shown: render what changed while it was hidden. */
export function refreshVisible(): void { for (const o of outputs) if (o.dirty) run(o) }
