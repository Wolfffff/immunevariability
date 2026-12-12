# The field of points beside the landing page's heading and page links
# (www/field.js).
#
# Each point is one real (gene, cell type, condition) result from v_summary:
# the median over datasets of the per-dataset median burst size (b) and
# burst frequency (k), in its cell type's palette color, in a soft region
# per cell type (the regions' places carry no meaning). www/field.js lays
# them out in the space right of the text, from just past it to the window's
# edge and down to the findings boxes. Each point twinkles as one cell would under the paper's
# model with its own b and k (www/field.js): bursts arrive at rate k, each
# adds about b mRNA, and the mRNA decays at rate 1. Hovering a point names
# its gene, cell type and condition.
#
# The points are chosen to be worth watching, not to be a random sample:
# only genes whose bursts come often enough to be seen and are large enough
# to show, without the most variable fifth of each cell type, and split
# evenly between low, middle and high v within the rest, so steady glows sit
# beside rare flashes. Positions and the choice of points are seeded, so the
# field is the same on every start.

import json
import re
import tomllib
from pathlib import Path

import numpy as np
import pandas as pd

from .data import all_cell_types, ct_colors, v_summary

# The field's settings are in field.toml, editable without code: [points]
# is read here, and [display] goes to www/field.js in the page's JSON. A
# missing setting raises a KeyError at start.
with open(Path(__file__).parent.parent / 'field.toml', 'rb') as _f:
    _SETTINGS = tomllib.load(_f)
_POINTS = _SETTINGS['points']
FIELD_SEED = _POINTS['seed']
POINTS_PER_CELL_TYPE = _POINTS['points_per_cell_type']
MIN_K = _POINTS['min_k']
LOG_MU_RANGE = tuple(_POINTS['log_mu_range'])
MAX_V_QUANTILE = _POINTS['max_v_quantile']
V_BINS = _POINTS['v_bins']
# One region per cell type, in palette order, row by row. Points past the
# left or right edge are reflected back, so the field stays dense up to
# both; points may sit on the right edge, half cut off.
REGION_CENTRES = [(x, y) for y in _POINTS['region_y'] for x in _POINTS['region_x']]
REGION_SD = tuple(_POINTS['region_sd'])
STRAY_SHARE = _POINTS['stray_share']
STRAY_SD = tuple(_POINTS['stray_sd'])
if POINTS_PER_CELL_TYPE % V_BINS:
    raise ValueError(f'field.toml: points_per_cell_type ({POINTS_PER_CELL_TYPE}) '
                     f'must be a multiple of v_bins ({V_BINS})')
if len(REGION_CENTRES) < len(all_cell_types):
    raise ValueError(f'field.toml: {len(REGION_CENTRES)} regions for '
                     f'{len(all_cell_types)} cell types')
# Names that say nothing to a reader on hover: Ensembl ids, clone-based
# lncRNA names (AC012345.1) and LINC/MIR genes.
_UNNAMED = re.compile(r'^(ENSG|LINC|MIR|A[CLP]\d|[A-Z]{1,2}\d{6})')


def field_points() -> dict:
    """The field's points, as columns, for the page's JSON."""
    rng = np.random.default_rng(FIELD_SEED)
    results = (v_summary
               .groupby(['gene', 'cell_type', 'condition_group'], observed=True)
               .agg(v=('median_v', 'median'), log_b=('median_log_b', 'median'),
                    log_k=('median_log_k', 'median'), log_mu=('median_log_mu', 'median'))
               .reset_index())
    results = results[~results['gene'].astype(str).str.match(_UNNAMED)
                      & (np.exp(results['log_k']) >= MIN_K)
                      & results['log_mu'].between(*LOG_MU_RANGE)]
    columns = {'gene': [], 'cell_type': [], 'condition': [], 'b': [], 'k': [], 'x': [], 'y': []}
    for index, cell_type in enumerate(all_cell_types):
        pool = results[results['cell_type'] == cell_type]
        pool = pool[pool['v'] <= pool['v'].quantile(MAX_V_QUANTILE)]
        v_bin = pd.qcut(pool['v'], V_BINS, labels=False)
        per_bin = POINTS_PER_CELL_TYPE // V_BINS
        rows = pd.concat([pool[v_bin == i].iloc[rng.choice((v_bin == i).sum(), per_bin, replace=False)]
                          for i in range(V_BINS)])
        stray = rng.random(len(rows)) < STRAY_SHARE
        sd = np.where(stray[:, None], STRAY_SD, REGION_SD)
        xy = np.array(REGION_CENTRES[index]) + rng.normal(size=(len(rows), 2)) * sd
        # Reflect points past the left or right edge, so density does not
        # fall off there. Redraw points still outside, or outside the top or
        # bottom; clipping would pile them on the edges.
        xy[:, 0] = np.abs(xy[:, 0])
        xy[:, 0] = np.where(xy[:, 0] > 1, 2 - xy[:, 0], xy[:, 0])
        def is_outside(xy):
            return (xy[:, 0] < 0) | (xy[:, 0] > 1) | (xy[:, 1] < 0.01) | (xy[:, 1] > 0.99)
        outside = is_outside(xy)
        while outside.any():
            xy[outside] = np.array(REGION_CENTRES[index]) + rng.normal(size=(outside.sum(), 2)) * sd[outside]
            outside = is_outside(xy)
        columns['gene'] += rows['gene'].astype(str).tolist()
        columns['cell_type'] += [index] * len(rows)
        columns['condition'] += rows['condition_group'].astype(str).tolist()
        columns['b'] += np.round(np.exp(rows['log_b'].to_numpy(dtype=float)), 2).tolist()
        columns['k'] += np.round(np.exp(rows['log_k'].to_numpy(dtype=float)), 3).tolist()
        columns['x'] += np.round(xy[:, 0], 4).tolist()
        columns['y'] += np.round(xy[:, 1], 4).tolist()
    conditions = sorted(set(columns['condition']))
    columns['condition'] = [conditions.index(c) for c in columns['condition']]
    return {
        'cell_types': all_cell_types,
        'colors': [ct_colors[ct] for ct in all_cell_types],
        'conditions': conditions,
        'settings': _SETTINGS['display'],
        **columns,
    }


FIELD_JSON = json.dumps(field_points(), separators=(',', ':'))
