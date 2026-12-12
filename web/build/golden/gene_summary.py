"""Goldens for "Look up a gene" (gs): #gs_summary, #gs_heatmap, and the
selection _open_in_explorer makes in Compare groups.

app.py's server logic is reproduced here (it cannot be imported: it builds the
whole app), with the same shiny tags, so html is str(tag) of the Python tree.

Files written to web/golden/gene_summary/:
  <case>.json        inputs {gene, fdr[, silent]}; html = #gs_summary, figure/caption = #gs_heatmap
                     (message = the plot_message text when there is no figure)
  explorer_<case>    inputs {kind: 'explorer', gene, analysis, cell_type, expected}
  _bulk.json         inputs {kind: 'bulk', fdr, summaries: {gene: html}} for many genes
Run:  cd ~/git/shiny_app && .venv/bin/python web/build/golden/gene_summary.py
"""
from _common import dump as _dump, OUT  # noqa: F401  (sets sys.path to static_app)

import json
import random

import numpy as np
import pandas as pd
from shiny import ui

from modules.data import all_cell_types, all_genes, ribosomal_genes
from modules.plot_results import build_gene_heatmap
from modules.results_data import (
    AGE, DISEASES, SCREEN_LINK_FDR, effects, go_results, healthy_ranking,
    knockdown_scores, per_dataset_effects, result_genes, significant_links,
)
from modules.site import text
from modules.ui_helpers import DATASET_GROUPS, TAB_DEFAULTS, group_id

PAGE = 'gene_summary'


def dump(page, name, *args, **kwargs):
    """_common.dump, then NaN (the heatmap's untested cells) as null: the
    files must be valid JSON for JSON.parse in the tests."""
    _dump(page, name, *args, **kwargs)
    path = OUT / page / f'{name}.json'
    path.write_text(_null_nan(path.read_text()))


def _null_nan(raw):
    def fix(o):
        if isinstance(o, float) and o != o:
            return None
        if isinstance(o, list):
            return [fix(v) for v in o]
        if isinstance(o, dict):
            return {k: fix(v) for k, v in o.items()}
        return o
    return json.dumps(fix(json.loads(raw)), allow_nan=False)

# ── copied from app.py ───────────────────────────────────────────────────────

def _join(names, limit=6):
    names = sorted(names)
    if len(names) > limit:
        return f"{', '.join(names[:limit])} and {len(names) - limit} more"
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


GENE_TEXT = {key: text(f'gene.{key}') for key in (
    'heatmap_heading', 'open_compare', 'knockdown_label', 'knockdown', 'changes_label',
    'changed_by_label', 'no_screen_label', 'no_screen', 'gsea_label')}
MESSAGES = {key: text(f'messages.{key}') for key in ('ribosomal_one', 'ribosomal_many')}
_RIBOSOMAL = set(ribosomal_genes)


def screen_facts(gene):
    lines = []
    score = knockdown_scores[knockdown_scores['knockdown'] == gene]
    if not score.empty:
        row = score.iloc[0]
        lines.append(ui.tags.li(
            ui.tags.b(GENE_TEXT['knockdown_label']),
            GENE_TEXT['knockdown'].format(score=f'{row["score"]:+.2f}', mu_score=f'{row["mu_score"]:+.2f}',
                                          genes=f'{int(row["n_genes"]):,}', donors=int(row['n_donors'])),
        ))
    changes = significant_links[significant_links['knockdown'] == gene]
    if not changes.empty:
        lines.append(ui.tags.li(
            ui.tags.b(GENE_TEXT['changes_label'].format(fdr=f'{SCREEN_LINK_FDR:g}')),
            _join(changes['gene'].tolist()),
        ))
    changed_by = significant_links[significant_links['gene'] == gene]
    if not changed_by.empty:
        lines.append(ui.tags.li(
            ui.tags.b(GENE_TEXT['changed_by_label'].format(fdr=f'{SCREEN_LINK_FDR:g}')),
            _join(changed_by['knockdown'].tolist()),
        ))
    if not lines:
        lines.append(ui.tags.li(ui.tags.b(GENE_TEXT['no_screen_label']), GENE_TEXT['no_screen']))
    return lines


def ribosomal_note(genes):
    excluded = [g for g in genes if g in _RIBOSOMAL]
    if not excluded:
        return ''
    message = MESSAGES['ribosomal_one'] if len(excluded) == 1 else MESSAGES['ribosomal_many']
    return message.format(genes=', '.join(excluded))


class Silent(Exception):
    pass


def _fdr(value):
    if not (value is not None and 0 < value <= 1):
        raise Silent()
    return float(value)


def gs_summary(gene, fdr_input):
    if not gene:
        raise Silent()
    gene_effects = effects[effects['gene'] == gene]
    facts = []
    rank_row = healthy_ranking[healthy_ranking['gene'] == gene]
    if rank_row.empty:
        facts.append(ui.tags.li(ui.tags.b('Healthy ranking: '), 'not ranked'))
    else:
        rank = rank_row['avg_rank'].iloc[0]
        share_below = (healthy_ranking['avg_rank'] < rank).mean()
        facts.append(ui.tags.li(
            ui.tags.b('Healthy ranking: '),
            f'{rank:.2f}, more variable than {share_below:.0%} of '
            f'{len(healthy_ranking):,} ranked genes',
        ))
    age_row = gene_effects[gene_effects['analysis'] == AGE]
    if age_row.empty:
        facts.append(ui.tags.li(ui.tags.b('Age: '), 'not tested'))
    else:
        age = age_row.iloc[0]
        facts.append(ui.tags.li(
            ui.tags.b('Age: '),
            f'{age["beta"] * 10:+.3f} v per decade (FDR {age["fdr"]:.2g})',
        ))
    facts += screen_facts(gene)
    fdr = _fdr(fdr_input)
    listed = go_results[(go_results['fdr'] < fdr)
                        & go_results['genes'].str.split(';').map(lambda g: gene in g)]
    if not listed.empty:
        terms = (listed.sort_values('fdr')
                 .assign(where=lambda d: d['analysis'] + d['cell_type'].map(
                     lambda c: f', {c}' if isinstance(c, str) else ''))
                 .drop_duplicates(['analysis', 'cell_type', 'term']).head(4))
        facts.append(ui.tags.li(
            ui.tags.b(GENE_TEXT['gsea_label'].format(fdr=f'{fdr:g}')),
            '; '.join(f'{row.term} ({row.where})' for row in terms.itertuples()),
        ))
    return ui.div(
        ui.tags.h2(gene),
        ui.tags.ul(*facts, class_='gene-facts'),
        ui.input_action_link('gs_open_explorer', GENE_TEXT['open_compare'].format(gene=gene)),
        class_='gene-summary',
    )


def plot_message(t):
    return ui.div(ui.tags.p(t), class_='plot-message')


def with_caption(caption, plot):
    if not caption:
        return ui.TagList(plot)
    return ui.TagList(ui.tags.p(caption, class_='plot-caption'), plot)


def open_in_explorer(gene, analysis, cell_type):
    """What _open_in_explorer would set, as a plain dict."""
    if gene in _RIBOSOMAL:
        return {'notify': ribosomal_note([gene])}
    if gene not in all_genes:
        return {'notify': f'{gene} has no per-sample estimates in the app, '
                          'so Compare groups cannot show it.'}
    if analysis is None:
        conditions = ['Healthy']
        datasets = set(DATASET_GROUPS['Healthy'])
        cell_types = list(all_cell_types)
    else:
        conditions = ['Healthy', analysis]
        rows = per_dataset_effects[(per_dataset_effects['gene'] == gene)
                                   & (per_dataset_effects['analysis'] == analysis)]
        datasets = set(rows['Dataset']) or set(DATASET_GROUPS['Healthy'])
        cell_types = [cell_type]
    return {
        'notify': None, 'gene': gene, 'x_type': 'Categorical', 'x_cat': 'Dataset',
        'conditions': conditions, 'cell_types': cell_types,
        'datasets': {f'tab3_ds_{group_id(grp)}': [d for d in names if d in datasets]
                     for grp, names in DATASET_GROUPS.items()},
        'navigate': 'tab3',
    }


def open_button(gene):
    gene_effects = effects[effects['gene'] == gene]
    own = gene_effects[gene_effects['analysis'].isin(DISEASES)]
    if len(own):
        best = own.nsmallest(1, 'pval').iloc[0]
        return best['analysis'], best['cell_type']
    return None, None


# ── goldens ──────────────────────────────────────────────────────────────────

def case(name, gene, fdr):
    inputs = {'gene': gene, 'fdr': fdr}
    try:
        html = str(gs_summary(gene, fdr))
        gene_effects = effects[effects['gene'] == gene]
        fig, caption = build_gene_heatmap(gene, gene_effects, _fdr(fdr))
    except Silent:
        dump(PAGE, name, {**inputs, 'silent': True})
        return
    if fig is None:
        dump(PAGE, name, inputs, caption=None, message=caption, html=html)
    else:
        dump(PAGE, name, inputs, fig=fig, caption=caption, html=html)


DEFAULT_GENE, DEFAULT_FDR = TAB_DEFAULTS['gs']['gene'], 0.05
hr, ef = set(healthy_ranking['gene']), effects
age_genes = set(ef[ef['analysis'] == AGE]['gene'])
dis_genes = set(ef[ef['analysis'].isin(DISEASES)]['gene'])
sl, sg = set(significant_links['knockdown']), set(significant_links['gene'])
kd = set(knockdown_scores['knockdown'])

knockdown_only = sorted(kd - hr - set(ef['gene']) - sl - sg)[0]
no_age_no_rank = sorted(dis_genes - age_genes - hr)[0]
no_heatmap = sorted((hr & age_genes) - dis_genes)[0]
many_changes = significant_links.groupby('knockdown').size().idxmax()   # PTEN: '... and N more'
changed_by = sorted(sg - sl)[0]
both_roles = sorted(kd & sg)[:1] or sorted(kd & sl)[:1]                  # knockdown score + links
ribosomal_in_results = sorted(set(result_genes) & _RIBOSOMAL)[0]

case('default', DEFAULT_GENE, DEFAULT_FDR)
case('stat1', 'STAT1', DEFAULT_FDR)
case('knockdown_only', knockdown_only, DEFAULT_FDR)
case('many_changes', many_changes, DEFAULT_FDR)
case('changed_by', changed_by, DEFAULT_FDR)
if both_roles:
    case('knockdown_and_links', both_roles[0], DEFAULT_FDR)
case('no_age_no_rank', no_age_no_rank, DEFAULT_FDR)
case('no_heatmap', no_heatmap, DEFAULT_FDR)
case('ribosomal_gene', ribosomal_in_results, DEFAULT_FDR)
for fdr in (0.001, 0.01, 0.123, 0.2, 0.5, 1):
    case(f'fdr_{str(fdr).replace(".", "_")}', DEFAULT_GENE, fdr)
case('stat1_fdr_0_5', 'STAT1', 0.5)
case('fdr_zero', DEFAULT_GENE, 0)
case('fdr_above_one', DEFAULT_GENE, 1.5)
case('fdr_empty', DEFAULT_GENE, None)
case('no_gene', '', DEFAULT_FDR)

# Explorer selection: the heat-click path (analysis, cell_type given) and the
# link path (best disease result by smallest p).
def explorer(name, gene, analysis, cell_type):
    dump(PAGE, f'explorer_{name}', {'kind': 'explorer', 'gene': gene, 'analysis': analysis,
                                    'cell_type': cell_type,
                                    'expected': open_in_explorer(gene, analysis, cell_type)})


for g in (DEFAULT_GENE, 'STAT1', 'IFI6'):
    a, c = open_button(g)
    explorer(f'link_{g}', g, a, c)
explorer('click_stat1_lupus', 'STAT1', 'Lupus', all_cell_types[0])
explorer('click_txnip_covid', DEFAULT_GENE, 'COVID-19', all_cell_types[-1])
# a heat cell with no per-dataset rows: falls back to the Healthy datasets
_pd = per_dataset_effects
_g = 'STAT1'
_missing = [a for a in DISEASES if _pd[(_pd['gene'] == _g) & (_pd['analysis'] == a)].empty]
if _missing:
    explorer(f'no_dataset_rows_{_missing[0]}', _g, _missing[0], all_cell_types[0])
else:
    _cand = next(g for g in sorted(dis_genes & set(all_genes))
                 if any(_pd[(_pd['gene'] == g) & (_pd['analysis'] == a)].empty for a in DISEASES))
    a = next(a for a in DISEASES if _pd[(_pd['gene'] == _cand) & (_pd['analysis'] == a)].empty)
    explorer(f'no_dataset_rows_{_cand}', _cand, a, all_cell_types[0])
no_disease_in_all = sorted((hr & age_genes) - dis_genes & set(all_genes))[0]
a, c = open_button(no_disease_in_all)
explorer('no_disease', no_disease_in_all, a, c)
explorer('ribosomal', ribosomal_in_results, 'Lupus', all_cell_types[0])
not_in_all = sorted(set(result_genes) - set(all_genes) - _RIBOSOMAL)[0]
explorer('not_in_all_genes', not_in_all, None, None)

# Bulk: every gene with a GSEA hit at two thresholds + a random sample, so the
# ordering and ties of the GSEA line are checked against pandas' sort.
random.seed(7)
listed_genes = sorted({g for genes in go_results['genes'] for g in genes.split(';')} & set(result_genes))
sample = sorted(set(random.sample(listed_genes, min(700, len(listed_genes)))
                    + random.sample(result_genes, 300) + [DEFAULT_GENE, 'STAT1']))
for fdr in (0.05, 0.3):
    out = {g: str(gs_summary(g, fdr)) for g in sample}
    dump(PAGE, f'_bulk_{str(fdr).replace(".", "_")}', {'kind': 'bulk', 'fdr': fdr, 'summaries': out})
