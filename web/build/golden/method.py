"""Goldens for the "How v is estimated" page (modules/method_page.py + app.py's method_* outputs).

Per configuration: <cfg>_trace, <cfg>_snapshot, <cfg>_posterior (message when too few counts),
<cfg>_summary (caption = summary_line). The Python counts array is dumped in `inputs.counts`
so the TS estimator/figures can be checked on the same data (numpy's RNG can't be reproduced).
"""
import numpy as np
from _common import dump
from modules.method_page import (DEFAULTS, TOO_FEW, estimate_v, posterior_figure, sample_cells,
                                 snapshot_figure, summary_line, trace_figure)

CONFIGS = {
    'default': {},
    'redraw3': {'redraw': 3},
    'full_capture': {'log_b': -1.0, 'log_k': 3.0, 'capture': 1.0, 'cells': 500},
    'low_capture': {'log_b': 4.0, 'log_k': -1.5, 'capture': 0.02, 'cells': 1000},
    'high_both': {'log_b': 4.5, 'log_k': 4.5, 'capture': 0.5, 'cells': 100, 'redraw': 7},
    'negative_v': {'log_b': 0.0, 'log_k': 2.5, 'capture': 0.3, 'cells': 300},
    'too_few': {'log_b': -2.0, 'log_k': -2.0, 'capture': 0.01, 'cells': 20},
}


def main():
    for name, over in CONFIGS.items():
        inp = {'log_b': DEFAULTS['log_b'], 'log_k': DEFAULTS['log_k'], 'capture': DEFAULTS['capture'],
               'cells': DEFAULTS['cells'], 'redraw': 0, **over}
        b, k = float(np.exp(inp['log_b'])), float(np.exp(inp['log_k']))
        counts = sample_cells(b, k, inp['capture'], inp['cells'], inp['redraw'])
        est = estimate_v(counts, inp['capture'])
        inp = {**inp, 'counts': counts.tolist()}
        dump('method', f'{name}_trace', inp, fig=trace_figure(b, k, inp['redraw']))
        dump('method', f'{name}_snapshot', inp, fig=snapshot_figure(counts, b, k, inp['capture']))
        if est is None:
            dump('method', f'{name}_posterior', inp, message=TOO_FEW)
        else:
            dump('method', f'{name}_posterior', inp,
                 fig=posterior_figure(est, inp['log_b'] - inp['log_k']))
        sinp = dict(inp)
        if est is not None:
            sinp['estimate'] = {key: (val.tolist() if hasattr(val, 'tolist') else val)
                                for key, val in est.items()}
        dump('method', f'{name}_summary', sinp, caption=summary_line(b, k, counts, est))


main()
