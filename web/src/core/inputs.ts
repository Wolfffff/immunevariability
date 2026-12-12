// A small stand-in for Shiny's client: reads the values of the inputs in the
// captured page markup (the same element ids and classes Shiny renders),
// tells pages when they change, and updates them the way
// ui.update_checkbox_group / update_selectize / ... did.
declare const $: any

type Listener = (id: string) => void
const listeners: Listener[] = []
const clickCounts = new Map<string, number>()

export function onInputChange(fn: Listener): void { listeners.push(fn) }
function emit(id: string): void {
  updateConditionals()
  for (const fn of listeners) fn(id)
}

const byId = (id: string) => document.getElementById(id)

/** The value Shiny would send for input `id` (null where Shiny sent null). */
export function input(id: string): any {
  const el = byId(id)
  if (!el) {
    if (clickCounts.has(id)) return clickCounts.get(id)
    throw new Error(`No input ${id}`)
  }
  if (el.classList.contains('shiny-input-checkboxgroup')) {
    return [...el.querySelectorAll<HTMLInputElement>('input[type=checkbox]')].filter((c) => c.checked).map((c) => c.value)
  }
  if (el.classList.contains('shiny-input-radiogroup')) {
    return el.querySelector<HTMLInputElement>('input[type=radio]:checked')?.value ?? null
  }
  if (el.classList.contains('action-button') || el.classList.contains('action-link')) return clickCounts.get(id) ?? 0
  if (el instanceof HTMLSelectElement) {
    const vals = [...el.selectedOptions].map((o) => o.value)
    if (el.multiple) return vals
    return vals[0] ?? ''
  }
  if (el instanceof HTMLInputElement) {
    if (el.type === 'checkbox') return el.checked
    if (el.type === 'number') { const v = el.valueAsNumber; return Number.isNaN(v) ? null : v }
    if (el.classList.contains('js-range-slider')) return Number(el.value)
    return el.value
  }
  if (el instanceof HTMLTextAreaElement) return el.value
  throw new Error(`Unknown input type for ${id}`)
}

// ── Updates (ui.update_*) ─────────────────────────────────────────────────────

export function updateCheckboxGroup(id: string, selected: string[]): void {
  const set = new Set(selected)
  byId(id)!.querySelectorAll<HTMLInputElement>('input[type=checkbox]').forEach((c) => { c.checked = set.has(c.value) })
  emit(id)
}
export function updateRadioButtons(id: string, selected: string): void {
  byId(id)!.querySelectorAll<HTMLInputElement>('input[type=radio]').forEach((c) => { c.checked = c.value === selected })
  emit(id)
}
export function updateCheckbox(id: string, value: boolean): void {
  (byId(id) as HTMLInputElement).checked = value
  emit(id)
}
/** update_select and update_selectize: optionally new choices, then the selection. */
export function updateSelect(id: string, opts: { choices?: string[]; selected?: string | string[] }): void {
  const el = byId(id) as HTMLSelectElement
  const sel = opts.selected === undefined ? undefined : Array.isArray(opts.selected) ? opts.selected : [opts.selected]
  const sz = (el as any).selectize
  if (sz) {
    if (opts.choices) setSelectizeChoices(id, opts.choices)
    if (sel) {
      for (const v of sel) if (!sz.options[v]) sz.addOption({ value: v, label: v })
      sz.setValue(sel, true)
    }
  } else {
    if (opts.choices) el.innerHTML = opts.choices.map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join('')
    if (sel) for (const o of el.options) o.selected = sel.includes(o.value)
  }
  emit(id)
}
export const updateSelectize = updateSelect

function esc(s: string): string {
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;')
}

// ── Selectize ────────────────────────────────────────────────────────────────

/** Give a selectize its (possibly ~17k) choices, keeping the selection. */
export function setSelectizeChoices(id: string, choices: string[]): void {
  const sz = (byId(id) as any).selectize
  const keep = sz.getValue()
  sz.clearOptions(true)
  sz.addOption(choices.map((c) => ({ value: c, label: c })))
  sz.refreshOptions(false)
  sz.setValue(keep, true)
}

// Called with (input id, option value) when an option is hovered or
// highlighted while typing, so the page can start fetching its data.
const optionHints: ((id: string, value: string) => void)[] = []
export function onOptionHint(fn: (id: string, value: string) => void): void { optionHints.push(fn) }
function hint(id: string, value: string | undefined): void {
  if (value) for (const fn of optionHints) fn(id, value)
}

function initSelectize(cfg: HTMLScriptElement): void {
  const id = cfg.dataset.for!
  const el = byId(id) as HTMLSelectElement
  const options = JSON.parse(cfg.textContent || '{}')
  const multiple = el.multiple
  // As Shiny's server-side selectize: values and labels are the choice text,
  // and it lists at most maxOptions (1000) matches.
  $(el).selectize({
    valueField: 'value', labelField: 'label', searchField: ['label'],
    maxOptions: 1000, ...options,
    plugins: options.plugins ?? (multiple ? ['remove_button'] : []),
    onChange: () => emit(id),
    onType: () => queueMicrotask(() => hint(id, $(el)[0].selectize.$activeOption?.attr('data-value'))),
  })
  const control = el.nextElementSibling as HTMLElement | null
  control?.addEventListener('mouseover', (e) => {
    const opt = (e.target as HTMLElement).closest<HTMLElement>('.option[data-value]')
    if (opt) hint(id, opt.dataset.value)
  })
}

// ── Conditional panels (data-display-if) ─────────────────────────────────────

const conditionals: { el: HTMLElement; fn: (input: any) => boolean }[] = []
const inputProxy = new Proxy({}, { get: (_t, key: string) => { try { return input(key) } catch { return undefined } } })
function updateConditionals(): void {
  for (const { el, fn } of conditionals) {
    let show = false
    try { show = !!fn(inputProxy) } catch { show = false }
    el.style.display = show ? '' : 'none'
  }
}

// ── Wiring ───────────────────────────────────────────────────────────────────

const timers = new Map<string, number>()
function debounced(id: string, ms: number): void {
  clearTimeout(timers.get(id))
  timers.set(id, window.setTimeout(() => emit(id), ms))
}

export function initInputs(): void {
  document.querySelectorAll<HTMLScriptElement>('script[type="application/json"][data-for]').forEach(initSelectize)

  document.querySelectorAll<HTMLElement>('[data-display-if]').forEach((el) => {
    conditionals.push({ el, fn: new Function('input', `return (${el.dataset.displayIf});`) as any })
  })

  document.querySelectorAll<HTMLInputElement>('input.js-range-slider').forEach((el) => {
    // Shiny's options: data-* attributes, plus its prettify separator.
    $(el).ionRangeSlider({
      prettify_separator: el.dataset.prettifySeparator ?? ',',
      onChange: () => debounced(el.id, 250),
    })
  })

  document.addEventListener('click', (e) => {
    const a = (e.target as HTMLElement).closest<HTMLElement>('.action-button, .action-link')
    if (!a || !a.id) return
    e.preventDefault()
    clickCounts.set(a.id, (clickCounts.get(a.id) ?? 0) + 1)
    emit(a.id)
  })

  document.addEventListener('change', (e) => {
    const t = e.target as HTMLElement
    if (t.closest('.selectize-control') || (t as any).selectize) return
    const group = t.closest<HTMLElement>('.shiny-input-checkboxgroup, .shiny-input-radiogroup')
    if (group) return emit(group.id)
    if (t.classList.contains('js-range-slider')) return
    if (t.id) emit(t.id)
  })
  // Numeric and text inputs: Shiny debounces typing by 250 ms.
  document.addEventListener('input', (e) => {
    const t = e.target as HTMLInputElement
    if (!t.id || t.classList.contains('js-range-slider')) return
    if (t.type === 'number' || t.tagName === 'TEXTAREA' || t.type === 'text') debounced(t.id, 250)
  })
  updateConditionals()
}

// ── Navigation ───────────────────────────────────────────────────────────────

/** ui.update_navset('main_nav', selected=name). */
export function navigate(tabName: string): void {
  const link = document.querySelector<HTMLElement>(`#main_nav a[data-value="${CSS.escape(tabName)}"]`)
  if (link) (window as any).bootstrap.Tab.getOrCreateInstance(link).show()
}

/** ui.notification_show(text, type='warning'), in Shiny's markup and place. */
export function notify(text: string, type: 'warning' | 'message' | 'error' = 'warning', ms = 5000): void {
  let panel = document.getElementById('shiny-notification-panel')
  if (!panel) {
    panel = document.createElement('div')
    panel.id = 'shiny-notification-panel'
    document.body.appendChild(panel)
  }
  const n = document.createElement('div')
  n.className = `shiny-notification shiny-notification-${type}`
  n.innerHTML = '<div class="shiny-notification-close">×</div><div class="shiny-notification-content"><div class="shiny-notification-content-text"></div><div class="shiny-notification-content-action"></div></div>'
  n.querySelector('.shiny-notification-content-text')!.textContent = text
  n.querySelector('.shiny-notification-close')!.addEventListener('click', () => n.remove())
  panel.appendChild(n)
  setTimeout(() => n.remove(), ms)
}
