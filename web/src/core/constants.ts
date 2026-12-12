// Every constant of static_app/modules, exported by web/build/export_data.py.
// Never retype a colour, label or default here: read it from C.
import raw from '../generated/constants.json'

export const C: any = raw
export const D = C.derived as {
  all_cell_types: string[]
  ct_colors: Record<string, string>
  all_condition_groups: string[]
  atlas_template: any
  site_text: any
  plotly_js_url: string
  zoom_config: any
  fixed_config: any
  colorscales: Record<string, [number, string][]>
}

/** site.toml entry at a dotted key (modules/site.py text()). */
export function text(key: string): any {
  let v: any = D.site_text
  for (const part of key.split('.')) {
    if (v == null || typeof v !== 'object' || !(part in v)) throw new Error(`site.toml has no entry ${key}`)
    v = v[part]
  }
  return v
}

export const TAB_NAMES: Record<string, string> = C.ui_helpers.TAB_NAMES
export const TAB_DEFAULTS: any = C.ui_helpers.TAB_DEFAULTS
export const DATASET_GROUPS: Record<string, string[]> = C.ui_helpers.DATASET_GROUPS
export const ALL_DATASETS: string[] = C.ui_helpers.ALL_DATASETS
export const ALL_CELL_TYPES = D.all_cell_types
export const ALL_CONDITION_GROUPS = D.all_condition_groups
export const COLUMN_LABELS: Record<string, string> = C.plot_theme.COLUMN_LABELS
export const METRIC_LABELS: Record<string, string> = C.plot_theme.METRIC_LABELS

/** ui_helpers.group_id */
export const groupId = (grp: string) => grp.replace(/[^A-Za-z0-9]/g, '_')
