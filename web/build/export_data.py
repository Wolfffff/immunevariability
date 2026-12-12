"""Precompute everything the TypeScript site reads, from static_app's own modules.

Writes web/public/data/:
  constants.json        every UPPER_CASE constant of static_app/modules/*.py that
                        is JSON-serialisable (colours, labels, defaults, site.toml
                        text, plotly configs, the 'atlas' template, ...), keyed
                        by module name, plus a few derived lists.
  genes.json            gene lists for the pickers.
  results/<name>.json   the paper's result tables, column-oriented.
  gene_sets.json        {GO term: [genes]}.
  v_summary/<Dataset>.bin + v_summary/meta.json
                        v_summary (ribosomal genes removed, as data.py does),
                        one binary file per dataset, column-oriented.

Per-gene per-sample rows are NOT exported: the site reads the same parquet
files the Shinylive site used, from data.immunevariability.org.
"""
import importlib
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'web' / 'public' / 'data'
sys.path.insert(0, str(ROOT / 'static_app'))

MODULES = ['data', 'plot_theme', 'plotly_output', 'results_data', 'ui_helpers', 'landing',
           'plot_tab1', 'plot_tab3', 'plot_results', 'method_page', 'datasets_page', 'site', 'findings']


def jsonable(value):
    if isinstance(value, (frozenset, set)):
        return sorted(jsonable(v) for v in value)
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(v) for v in value]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        return None if not math.isfinite(float(value)) else float(value)
    if isinstance(value, (str, int, bool)) or value is None:
        return value
    raise TypeError


def columns(df: pd.DataFrame) -> dict:
    out = {}
    for col in df.columns:
        s = df[col]
        if pd.api.types.is_float_dtype(s):
            out[col] = [None if not math.isfinite(v) else float(v) for v in s.astype('float64')]
        elif pd.api.types.is_integer_dtype(s):
            out[col] = [int(v) for v in s]
        elif pd.api.types.is_bool_dtype(s):
            out[col] = [bool(v) for v in s]
        else:
            out[col] = [None if (v is None or (isinstance(v, float) and math.isnan(v))) else str(v) for v in s]
    return out


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, separators=(',', ':'), ensure_ascii=False, allow_nan=False))


def main() -> None:
    import plotly.io as pio
    import plotly.graph_objects as go

    consts = {}
    mods = {}
    for name in MODULES:
        mod = importlib.import_module(f'modules.{name}')
        mods[name] = mod
        entry = {}
        for key, value in vars(mod).items():
            if key.isupper() or (key.startswith('_') and key[1:].isupper()):
                try:
                    entry[key] = jsonable(value)
                except TypeError:
                    pass
        consts[name] = entry
    d = mods['data']
    consts['derived'] = {
        'all_cell_types': d.all_cell_types,
        'ct_colors': d.ct_colors,
        'all_condition_groups': d.all_condition_groups,
        'atlas_template': json.loads(pio.to_json(pio.templates['atlas'])),
        'site_text': mods['site']._TEXT,
        'plotly_js_url': mods['plotly_output'].PLOTLY_JS_URL,
        'zoom_config': json.loads(mods['plotly_output']._ZOOM_CONFIG),
        'fixed_config': json.loads(mods['plotly_output']._FIXED_CONFIG),
        # Named colorscales as plotly.py expands them into the figure JSON.
        'colorscales': {name: [list(stop) for stop in go.Scatter(marker=dict(colorscale=name)).marker.colorscale]
                        for name in ('Viridis', 'Greys', 'Blues', 'Reds', 'RdBu', 'RdBu_r')},
    }
    # Bundled into the JS (web/src/generated), less what the page markup already holds.
    consts['landing'].pop('FIELD_JSON', None)
    consts['site'].pop('_RAW', None)
    write_json(ROOT / 'web' / 'src' / 'generated' / 'constants.json', consts)

    r = mods['results_data']
    write_json(OUT / 'genes.json', {
        'all_genes': d.all_genes,
        'picker_genes': d.picker_genes,
        'ribosomal_genes': d.ribosomal_genes,
        'result_genes': r.result_genes,
        'gene_set_names': r.gene_set_names,
    })
    for name in ('healthy_ranking', 'effects', 'per_dataset_effects', 'go_results',
                 'knockdown_scores', 'screen_links', 'datasets'):
        write_json(OUT / 'results' / f'{name}.json', columns(getattr(r, name)))
    write_json(OUT / 'gene_sets.json', {k: sorted(v) for k, v in r.gene_set_genes.items()})

    # v_summary, as data.py leaves it (ribosomal genes dropped, float32).
    v = d.v_summary
    dicts = {c: [str(x) for x in v[c].cat.categories] for c in ('gene', 'cell_type', 'disease', 'condition_group')}
    meta = {'dicts': dicts, 'datasets': {}, 'columns': [
        ['gene', 'uint16'], ['cell_type', 'uint8'], ['disease', 'uint8'], ['condition_group', 'uint8'],
        ['median_v', 'float32'], ['median_log_b', 'float32'], ['median_log_k', 'float32'],
        ['median_log_mu', 'float32'], ['sd_v', 'float32'], ['n_samples', 'uint32'],
    ], 'note': 'Columns stored back to back, each padded to a multiple of 4 bytes. Rows in v_summary order.'}
    assert len(dicts['gene']) < 65536
    (OUT / 'v_summary').mkdir(parents=True, exist_ok=True)
    for ds in v['Dataset'].cat.categories:
        sub = v[v['Dataset'] == ds]
        parts = []
        for col, dtype in meta['columns']:
            arr = (sub[col].cat.codes.to_numpy() if col in dicts else sub[col].to_numpy()).astype(dtype)
            b = arr.tobytes()
            parts.append(b + b'\0' * (-len(b) % 4))
        (OUT / 'v_summary' / f'{ds}.bin').write_bytes(b''.join(parts))
        meta['datasets'][str(ds)] = int(len(sub))
    write_json(OUT / 'v_summary' / 'meta.json', meta)
    print('wrote', OUT)


if __name__ == '__main__':
    main()
