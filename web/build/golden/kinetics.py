"""Goldens for Burst kinetics (per gene) and (per sample): app.py "Tab 1" and "Tab 2".

Run from the repo root:  .venv/bin/python web/build/golden/kinetics.py
"""
from _common import dump

import pandas as pd

from modules.data import ribosomal_genes, v_summary, all_cell_types, all_condition_groups, load_one_gene
from modules.plot_tab1 import MAX_PLOT_POINTS, build_tab1_scatter
from modules.site import text
from modules.ui_helpers import ALL_DATASETS, TAB_DEFAULTS

MESSAGES = {key: text(f'messages.{key}') for key in (
    'no_dataset', 'no_condition', 'no_cell_type', 'no_points', 'choose_genes', 'choose_another_gene',
    'ribosomal_one', 'ribosomal_many')}
_RIBOSOMAL = set(ribosomal_genes)


def ribosomal_note(genes) -> str:
    excluded = [g for g in genes if g in _RIBOSOMAL]
    if not excluded:
        return ''
    message = MESSAGES['ribosomal_one'] if len(excluded) == 1 else MESSAGES['ribosomal_many']
    return message.format(genes=', '.join(excluded))


class NothingToPlot(Exception):
    pass


def _need(condition, message):
    if not condition:
        raise NothingToPlot(message)


def base(prefix: str) -> dict:
    d = TAB_DEFAULTS[prefix]
    return dict(genes=list(d['genes']), color_by=d['color_by'], split_ct=(prefix == 'tab2'), split_ds=(prefix == 'tab2'),
                axis_space='burst', density=False, cell_types=list(d['cell_types']),
                conditions=list(d['conditions']), datasets=[x for x in ALL_DATASETS if x in d['datasets']])


def tab1(name: str, **change) -> None:
    s = {**base('tab1'), **change}
    inputs = {'page': 'tab1', **s}
    try:
        _need(s['datasets'], MESSAGES['no_dataset'])
        _need(s['conditions'], MESSAGES['no_condition'])
        df = v_summary[v_summary['Dataset'].isin(s['datasets']) & v_summary['condition_group'].isin(s['conditions'])]
        if s['split_ct']:
            _need(s['cell_types'], MESSAGES['no_cell_type'])
            df = df[df['cell_type'].isin(s['cell_types'])]
        _need(len(df), MESSAGES['no_points'])
    except NothingToPlot as m:
        dump('kinetics', name, inputs, message=str(m), zoom=True)
        return
    fig = build_tab1_scatter(df=df, color_by=s['color_by'], split_by_ct=s['split_ct'], split_by_ds=s['split_ds'],
                             axis_space=s['axis_space'], genes=list(s['genes']), show_density=s['density'])
    n = sum(len(t.x) for t in fig.data if t.type == 'scattergl')
    assert n <= MAX_PLOT_POINTS, (name, n)
    dump('kinetics', name, inputs, fig=fig, caption=ribosomal_note(s['genes']), zoom=True)


def tab2(name: str, **change) -> None:
    s = {**base('tab2'), **change}
    inputs = {'page': 'tab2', **s}
    try:
        _need(s['genes'], MESSAGES['choose_genes'])
        genes = [g for g in s['genes'] if g not in _RIBOSOMAL]
        _need(genes, ribosomal_note(s['genes']) + ' ' + MESSAGES['choose_another_gene'])
        _need(s['cell_types'], MESSAGES['no_cell_type'])
        _need(s['datasets'], MESSAGES['no_dataset'])
        _need(s['conditions'], MESSAGES['no_condition'])
        frames = [f for f in (load_one_gene(g) for g in genes) if not f.empty]
        df = pd.concat(frames, ignore_index=True, copy=False) if frames else load_one_gene(genes[0])
        df = df[df['cell_type'].isin(s['cell_types']) & df['Dataset'].isin(s['datasets'])
                & df['condition_group'].isin(s['conditions'])].copy()
        _need(len(df), MESSAGES['no_points'])
        df['v'] = df['log_b'] - df['log_k']
        df['log_mu'] = df['log_b'] + df['log_k']
    except NothingToPlot as m:
        dump('kinetics', name, inputs, message=str(m), zoom=True)
        return
    fig = build_tab1_scatter(df=df, color_by=s['color_by'], split_by_ct=s['split_ct'], split_by_ds=True,
                             axis_space=s['axis_space'], genes=[], show_density=s['density'])
    n = sum(len(t.x) for t in fig.data if t.type == 'scattergl')
    assert n <= MAX_PLOT_POINTS, (name, n)
    dump('kinetics', name, inputs, fig=fig, caption=ribosomal_note(s['genes']), zoom=True)


ALL_CT = list(all_cell_types)
ALL_COND = list(all_condition_groups)

# ── Tab 1 ─────────────────────────────────────────────────────────────────────
tab1('t1_default')
tab1('t1_mv', axis_space='mv')
tab1('t1_color_v', color_by='v')
tab1('t1_color_mu_density', color_by='log_mu', density=True, axis_space='mv')
tab1('t1_pooled_celltype', color_by='cell_type')
tab1('t1_pooled_dataset', color_by='Dataset')
tab1('t1_split_ct_highlight', split_ct=True, color_by='cell_type', genes=['ZFP36L2', 'TXNIP'],
     cell_types=['Naive CD4 T cell', 'NK cell', 'CD14 monocyte'])
tab1('t1_split_ds', split_ds=True, color_by='Dataset', conditions=['Healthy', 'Lupus', 'Rheumatoid Arthritis'])
tab1('t1_split_both_mu', split_ct=True, split_ds=True, color_by='log_mu', conditions=['Lupus'],
     cell_types=ALL_CT[:4], genes=['STAT1'])
tab1('t1_ribosomal_caption', genes=['RPL13', 'ZFP36L2'])
tab1('t1_nodataset', datasets=[])
tab1('t1_nocond', conditions=[])
tab1('t1_noct', split_ct=True, cell_types=[])
tab1('t1_nopoints', datasets=['1K1K'], conditions=['Lupus'])

# ── Tab 2 ─────────────────────────────────────────────────────────────────────
tab2('t2_default')
tab2('t2_mv', axis_space='mv')
tab2('t2_color_v', color_by='v')
tab2('t2_color_mu_density', color_by='log_mu', density=True, axis_space='mv')
tab2('t2_two_genes', genes=['TXNIP', 'STAT1'], color_by='gene', cell_types=ALL_CT[:3])
tab2('t2_collapse_pooled', split_ct=False, color_by='cell_type', cell_types=ALL_CT[:4])
tab2('t2_collapse_sex', split_ct=False, color_by='sex', cell_types=ALL_CT[:4])
tab2('t2_dataset', color_by='Dataset', conditions=['Healthy'])
tab2('t2_celltype_color', color_by='cell_type', cell_types=ALL_CT[:5], conditions=['Healthy'])
tab2('t2_ribosomal_caption', genes=['RPL13', 'TXNIP'])
tab2('t2_ribosomal_only', genes=['RPL13'])
tab2('t2_ribosomal_many_only', genes=['RPL13', 'RPS3'])
tab2('t2_nogenes', genes=[])
tab2('t2_noct', cell_types=[])
tab2('t2_nodataset', datasets=[])
tab2('t2_nocond', conditions=[])
tab2('t2_nopoints', datasets=['1K1K'], conditions=['COVID-19'])
