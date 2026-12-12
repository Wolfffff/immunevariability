"""Shared helper for golden-figure exports.

Each page has build/golden/<page>.py that imports static_app's own modules,
builds figures/HTML for a list of input configurations exactly as app.py
would, and calls dump(). Output: web/golden/<page>/<name>.json with
{"inputs": ..., "caption": ..., "zoom": ..., "figure": {data, layout}} where
the figure is plotly_ui's (fixed axes unless zoom) with every typed array
(bdata) decoded to plain lists, so TS output can be compared with
test/golden.ts compareFigures().

Run from the repo root:  .venv/bin/python web/build/golden/<page>.py
"""
import base64
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'static_app'))
OUT = ROOT / 'web' / 'golden'

_DT = {'f8': np.float64, 'f4': np.float32, 'i1': np.int8, 'u1': np.uint8, 'i2': np.int16,
       'u2': np.uint16, 'i4': np.int32, 'u4': np.uint32}


def _decode(obj):
    if isinstance(obj, dict):
        if 'bdata' in obj and 'dtype' in obj:
            arr = np.frombuffer(base64.b64decode(obj['bdata']), dtype=_DT[obj['dtype']])
            if 'shape' in obj:
                shape = [int(s) for s in str(obj['shape']).split(',')]
                arr = arr.reshape(shape)
            return arr.astype(np.float64).tolist()
        return {k: _decode(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_decode(v) for v in obj]
    return obj


def figure_json(fig, zoom: bool = False) -> dict:
    """The figure as plotly_ui sends it."""
    fig = type(fig)(fig)  # copy
    if not zoom:
        fig.update_xaxes(fixedrange=True)
        fig.update_yaxes(fixedrange=True)
        fig.update_layout(dragmode=False)
    return _decode(json.loads(fig.to_json()))


def dump(page: str, name: str, inputs: dict, fig=None, caption: str | None = None,
         zoom: bool = False, html: str | None = None, message: str | None = None) -> None:
    out = {'inputs': inputs, 'caption': caption, 'zoom': zoom, 'message': message, 'html': html,
           'figure': figure_json(fig, zoom) if fig is not None else None}
    path = OUT / page / f'{name}.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, allow_nan=True, default=str))
    print('wrote', path.relative_to(ROOT))
