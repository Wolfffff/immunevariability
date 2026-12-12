"""Goldens for Compare groups (tab3 / #tab3_plot): app.py's tab3_data + tab3_plot."""
from _common import dump  # noqa: E402  (sets sys.path to static_app)

import pandas as pd

from modules.data import all_cell_types, all_condition_groups, ribosomal_genes
from modules.plot_tab3 import build_tab3_plot
from modules.site import text
from modules.ui_helpers import ALL_DATASETS, TAB_DEFAULTS
import app as shiny_app  # for _load_genes, ribosomal_note, messages

PAGE = 'compare'
D = TAB_DEFAULTS['tab3']
M = {k: text(f'messages.{k}') for k in (
    'no_dataset', 'no_condition', 'no_cell_type', 'no_points', 'choose_gene',
    'choose_second_gene', 'choose_another_gene', 'ribosomal_one', 'ribosomal_many')}
ANOTHER = ' ' + M['choose_another_gene']


def defaults() -> dict:
    return {
        'tab3_gene_y': D['gene_y'], 'tab3_y_metric': 'v', 'tab3_x_type': 'Categorical',
        'tab3_x_cat': D['x_cat'], 'tab3_gene_x': D['gene_x'], 'tab3_x_metric': 'v',
        'tab3_color_by': D['color_by'], 'tab3_cell_types': list(D['cell_types']),
        'tab3_conditions': list(D['conditions']), 'datasets': list(D['datasets']),
    }


class Nothing(Exception):
    pass


def need(cond, msg):
    if not cond:
        raise Nothing(msg)


def tab3_data(i):
    need(i['tab3_gene_y'], M['choose_gene'])
    genes = [i['tab3_gene_y']]
    if i['tab3_x_type'] == 'Gene':
        need(i['tab3_gene_x'], M['choose_second_gene'])
        genes = list({i['tab3_gene_y'], i['tab3_gene_x']})
    note = shiny_app.ribosomal_note(genes)
    need(not note, note + ANOTHER)
    need(i['datasets'], M['no_dataset'])
    need(i['tab3_conditions'], M['no_condition'])
    if i['tab3_x_type'] == 'Categorical' and i['tab3_x_cat'] == 'cell_type':
        ct_filter = all_cell_types
    else:
        need(i['tab3_cell_types'], M['no_cell_type'])
        ct_filter = list(i['tab3_cell_types'])
    df = shiny_app._load_genes(genes)
    df = df[df['cell_type'].isin(ct_filter) & df['Dataset'].isin(i['datasets'])
            & df['condition_group'].isin(i['tab3_conditions'])].copy()
    need(len(df), M['no_points'])
    df['v'] = df['log_b'] - df['log_k']
    df['log_mu'] = df['log_b'] + df['log_k']
    return df


def run(name, **changes):
    i = defaults()
    i.update(changes)
    try:
        df = tab3_data(i)
    except Nothing as e:
        dump(PAGE, name, i, message=str(e))
        return
    x_type = i['tab3_x_type']
    fig = build_tab3_plot(
        df=df, gene_y=i['tab3_gene_y'], y_metric=i['tab3_y_metric'], x_type=x_type,
        x_cat=i['tab3_x_cat'] if x_type == 'Categorical' else '',
        gene_x=i['tab3_gene_x'] if x_type == 'Gene' else '',
        x_metric=i['tab3_x_metric'] if x_type == 'Gene' else 'v', color_by=i['tab3_color_by'])
    dump(PAGE, name, i, fig=fig)


run('default')
run('x_dataset', tab3_x_cat='Dataset', datasets=list(ALL_DATASETS[:6]),
    tab3_cell_types=['Memory CD4 T cell', 'Naive CD4 T cell'], tab3_conditions=list(all_condition_groups))
run('x_condition', tab3_x_cat='condition_group', tab3_color_by='cell_type', tab3_cell_types=['Memory CD4 T cell', 'B cell'])
run('x_sex', tab3_x_cat='sex', tab3_color_by='sex', tab3_cell_types=['Memory CD4 T cell'])
run('x_disease', tab3_x_cat='disease', tab3_color_by='condition_group', tab3_cell_types=['Memory CD4 T cell'],
    datasets=list(ALL_DATASETS), tab3_conditions=list(all_condition_groups))
run('color_dataset', tab3_color_by='Dataset')
run('color_cell_type', tab3_x_cat='condition_group', tab3_color_by='cell_type', tab3_cell_types=list(all_cell_types))
run('color_sex', tab3_color_by='sex')
run('y_log_b', tab3_y_metric='log_b')
run('y_log_k', tab3_y_metric='log_k')
run('y_log_mu', tab3_y_metric='log_mu')
run('gene_default', tab3_x_type='Gene')
run('gene_log_b', tab3_x_type='Gene', tab3_x_metric='log_b', tab3_y_metric='log_mu', tab3_color_by='Dataset')
run('gene_color_ct', tab3_x_type='Gene', tab3_color_by='cell_type', tab3_cell_types=['Memory CD4 T cell', 'B cell'],
    tab3_x_metric='log_k', tab3_y_metric='log_k')
run('gene_same', tab3_x_type='Gene', tab3_gene_x='STAT1', tab3_color_by='sex')
run('need_no_gene', tab3_gene_y='')
run('need_no_second_gene', tab3_x_type='Gene', tab3_gene_x='')
run('need_ribosomal', tab3_gene_y='RPL3')
run('need_ribosomal_x', tab3_x_type='Gene', tab3_gene_x='RPS6')
run('need_no_dataset', datasets=[])
run('need_no_condition', tab3_conditions=[])
run('need_no_cell_type', tab3_x_cat='sex', tab3_cell_types=[])
run('need_no_points', tab3_conditions=['Lupus'])
