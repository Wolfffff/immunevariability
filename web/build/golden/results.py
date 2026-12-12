"""Goldens for Browse an analysis (res_plot): app.py's Results server logic, per input configuration.

Run from the repo root:  .venv/bin/python web/build/golden/results.py
"""
import re

from _common import dump  # noqa: F401  (also puts static_app on sys.path)

from modules.data import all_cell_types
from modules.plot_results import (
    build_comparison, build_knockdown_scores, build_ranking, build_screen_links, build_volcano,
)
from modules.results_data import (
    ANALYSES, DISEASES, GENE_ANALYSES, HEALTHY, KNOCKDOWN_SCORES, SCREEN_LINKS, analysis_values,
    effects, gene_set_genes, healthy_ranking, knockdown_scores, result_genes, screen_links,
)
from modules.site import text
from modules.ui_helpers import TAB_DEFAULTS

NOT_IN_RESULTS, CLICK_POINT = text('analysis.not_in_results'), text('analysis.click_point')
_RESULT_GENES_UPPER = {g.upper(): g for g in result_genes}


def _short(name: str, limit: int = 48) -> str:
    return name if len(name) <= limit else name[:limit - 1] + '…'


class Silent(Exception):
    pass


def render(inp: dict):
    """app.py res_plot. Returns (fig, caption, zoom); fig None means a plot message."""
    analysis = inp['res_analysis']
    value = inp['res_fdr']
    if not (value is not None and 0 < value <= 1):
        raise Silent()
    fdr = float(value)
    term = inp['res_gene_set']
    highlight_genes, highlight_label = (gene_set_genes[term], _short(term)) if term else (frozenset(), '')
    typed = [t for t in re.split(r'[\s,;]+', inp['res_custom_genes'] or '') if t]
    your_genes = [_RESULT_GENES_UPPER[t.upper()] for t in typed if t.upper() in _RESULT_GENES_UPPER]
    missing = [t for t in typed if t.upper() not in _RESULT_GENES_UPPER]
    res_cell_type = inp['res_cell_type'] or 'All'
    zoom = False
    if analysis == KNOCKDOWN_SCORES:
        fig, caption = build_knockdown_scores(knockdown_scores, highlight_genes, highlight_label, your_genes)
    elif analysis == SCREEN_LINKS:
        fig, caption = build_screen_links(screen_links, fdr, inp['res_n_labels'], highlight_genes,
                                          highlight_label, your_genes)
    elif inp['res_mode'] == 'compare':
        fig, caption = build_comparison(
            analysis_values(inp['res_compare']), analysis_values(analysis),
            inp['res_compare'], analysis, res_cell_type, fdr, inp['res_n_labels'],
            highlight_genes, highlight_label, your_genes,
        )
    elif analysis == HEALTHY:
        fig, caption = build_ranking(healthy_ranking, highlight_genes, highlight_label, your_genes)
    else:
        df = effects[effects['analysis'] == analysis]
        cell_type = res_cell_type if analysis in DISEASES else 'All'
        if cell_type != 'All':
            df = df[df['cell_type'] == cell_type]
        fig, caption = build_volcano(df, analysis, cell_type, fdr, inp['res_n_labels'],
                                     highlight_genes, highlight_label, your_genes)
        zoom = True
    if fig is None:
        return None, caption, zoom
    if missing:
        caption += ' ' + NOT_IN_RESULTS.format(genes=', '.join(missing))
    caption += ' ' + CLICK_POINT
    return fig, caption, zoom


D = TAB_DEFAULTS['res']
BASE = {'res_analysis': D['analysis'], 'res_mode': 'single', 'res_compare': D['compare'],
        'res_cell_type': D['cell_type'], 'res_gene_set': D['gene_set'], 'res_custom_genes': '',
        'res_fdr': 0.05, 'res_n_labels': 10}
CASES: dict[str, dict] = {}


def case(name, **changes):
    assert name not in CASES, name
    CASES[name] = {**BASE, **changes}


slug = lambda s: re.sub(r'[^a-z0-9]+', '_', s.lower()).strip('_')  # noqa: E731

case('default')
for a in ANALYSES:
    case(f'analysis_{slug(a)}', res_analysis=a)
for d in DISEASES:
    case(f'cell_{slug(d)}_naive', res_analysis=d, res_cell_type='Naive CD4 T cell')
case('cell_covid_nk', res_analysis='COVID-19', res_cell_type='NK cell')
case('cell_age_ignored', res_analysis='Age', res_cell_type='NK cell')
case('cell_healthy_ignored', res_analysis=HEALTHY, res_cell_type='NK cell')
# A disease and cell type with no rows, if any
for d in DISEASES:
    have = set(effects.loc[effects['analysis'] == d, 'cell_type'])
    for ct in all_cell_types:
        if ct not in have:
            case(f'no_results_{slug(d)}_{slug(ct)}', res_analysis=d, res_cell_type=ct)

# Compare mode
case('cmp_covid_lupus', res_mode='compare')
case('cmp_lupus_ra_shared', res_analysis='Rheumatoid Arthritis', res_mode='compare', res_compare='Lupus')
case('cmp_lupus_ra_shared_ct', res_analysis='Rheumatoid Arthritis', res_mode='compare',
     res_compare='Lupus', res_cell_type='Memory CD4 T cell')
case('cmp_other_lupus_shared', res_analysis='Other Autoimmune', res_mode='compare', res_compare='Lupus')
case('cmp_healthy_vs_age', res_analysis='Age', res_mode='compare', res_compare=HEALTHY)
case('cmp_age_vs_healthy', res_analysis=HEALTHY, res_mode='compare', res_compare='Age')
case('cmp_covid_vs_age', res_analysis='COVID-19', res_mode='compare', res_compare='Age')
case('cmp_age_vs_covid', res_analysis='Age', res_mode='compare', res_compare='COVID-19')
case('cmp_covid_vs_healthy', res_analysis='COVID-19', res_mode='compare', res_compare=HEALTHY)
case('cmp_healthy_vs_covid_ct', res_analysis=HEALTHY, res_mode='compare', res_compare='COVID-19',
     res_cell_type='NK cell')
case('cmp_covid_lupus_ct', res_mode='compare', res_cell_type='Naive CD4 T cell')
case('cmp_age_covid_ct', res_analysis='Age', res_mode='compare', res_compare='COVID-19',
     res_cell_type='NK cell')
case('cmp_same_analysis', res_analysis='Lupus', res_mode='compare', res_compare='Lupus')
case('cmp_same_healthy', res_analysis=HEALTHY, res_mode='compare', res_compare=HEALTHY)
case('cmp_fdr_001_labels0', res_mode='compare', res_fdr=0.001, res_n_labels=0)
case('cmp_fdr_1_labels30', res_analysis='Rheumatoid Arthritis', res_mode='compare', res_compare='COVID-19',
     res_fdr=1, res_n_labels=30)
case('cmp_typed', res_mode='compare', res_custom_genes='stat1 irf7, isg15; NOTAGENE')
case('cmp_typed_healthy_age', res_analysis='Age', res_mode='compare', res_compare=HEALTHY,
     res_custom_genes='TXNIP, FOS')
case('cmp_nogeneset', res_mode='compare', res_gene_set='')
case('cmp_stale_screen_scores', res_analysis=KNOCKDOWN_SCORES, res_mode='compare')
case('cmp_stale_screen_links', res_analysis=SCREEN_LINKS, res_mode='compare')

# FDR and n_labels
for f in (0.001, 0.01, 0.2, 1):
    case(f'fdr_covid_{str(f).replace(".", "_")}', res_fdr=f)
for n in (0, 3, 30):
    case(f'labels_covid_{n}', res_n_labels=n)
case('fdr_lupus_ct_01', res_analysis='Lupus', res_cell_type='B cell', res_fdr=0.01, res_n_labels=5)
case('fdr_age_05_labels30', res_analysis='Age', res_fdr=0.5, res_n_labels=30)
case('links_fdr_001', res_analysis=SCREEN_LINKS, res_fdr=0.001)
case('links_fdr_0001', res_analysis=SCREEN_LINKS, res_fdr=0.0001)
case('links_fdr_05_labels25', res_analysis=SCREEN_LINKS, res_fdr=0.5, res_n_labels=25)
case('links_fdr_1', res_analysis=SCREEN_LINKS, res_fdr=1)
case('links_fdr_01_labels0', res_analysis=SCREEN_LINKS, res_fdr=0.1, res_n_labels=0)
case('ranking_labels_ignored', res_analysis=HEALTHY, res_fdr=0.5, res_n_labels=0)

# Typed genes: found + missing, mixed case
case('typed_covid', res_custom_genes='stat1, Irf7;ISG15 NOTAGENE\nfoo')
case('typed_covid_missing_only', res_custom_genes='nope1, nope2')
case('typed_covid_found_only', res_custom_genes='TXNIP,STAT1', res_gene_set='')
case('typed_covid_ct', res_analysis='COVID-19', res_cell_type='NK cell', res_custom_genes='stat1 txnip')
case('typed_ranking', res_analysis=HEALTHY, res_custom_genes='zfp36l2, FOS, nothing')
case('typed_age', res_analysis='Age', res_custom_genes='fos')
case('typed_knockdown', res_analysis=KNOCKDOWN_SCORES, res_custom_genes='pten, MYB, bogus')
case('typed_links', res_analysis=SCREEN_LINKS, res_custom_genes='OAS2 pten')
case('typed_whitespace_only', res_custom_genes=' ,; \n')
case('typed_duplicates', res_custom_genes='stat1 STAT1 Stat1')

# Gene set
case('noset_covid', res_gene_set='')
case('noset_ranking', res_analysis=HEALTHY, res_gene_set='')
case('noset_knockdown', res_analysis=KNOCKDOWN_SCORES, res_gene_set='')
case('noset_links', res_analysis=SCREEN_LINKS, res_gene_set='')
_names = sorted(gene_set_genes)
_long = next(n for n in _names if len(n) > 48)
case('set_long_name', res_gene_set=_long)
case('set_long_name_ranking', res_analysis=HEALTHY, res_gene_set=_long)
case('set_other_knockdown', res_analysis=KNOCKDOWN_SCORES, res_gene_set=_names[10])
case('set_other_links', res_analysis=SCREEN_LINKS, res_gene_set=_names[300], res_fdr=0.5)
case('set_small_age', res_analysis='Age', res_gene_set=_names[0])

if __name__ == '__main__':
    for name, inp in CASES.items():
        fig, caption, zoom = render(inp)
        if fig is None:
            dump('results', name, inp, message=caption, zoom=zoom)
        else:
            dump('results', name, inp, fig=fig, caption=caption, zoom=zoom)
