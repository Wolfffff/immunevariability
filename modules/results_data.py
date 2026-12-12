# Data for the Browse an analysis tab: the paper's published per-gene results and GO
# enrichment, as preprocess_results.py extracts them from the supplementary
# tables. All files are small (a few MB), so they load at startup.

from pathlib import Path

import pandas as pd

_results_dir = Path(__file__).parent.parent / 'data' / 'results'

healthy_ranking = pd.read_parquet(_results_dir / 'healthy_ranking.parquet')
effects = pd.read_parquet(_results_dir / 'effects.parquet')
per_dataset_effects = pd.read_parquet(_results_dir / 'per_dataset_effects.parquet')
go_results = pd.read_parquet(_results_dir / 'go_results.parquet')
# CRISPRi screen of primary CD4 T cells at rest (Table S4): one row per
# knockdown, and the (knockdown, gene) links that pass FDR < 0.1.
knockdown_scores = pd.read_parquet(_results_dir / 'knockdown_scores.parquet')
screen_links = pd.read_parquet(_results_dir / 'screen_links.parquet')
# One row per dataset, from Table S1: individuals, conditions, sex and age.
datasets = pd.read_parquet(_results_dir / 'datasets.parquet')

_gene_sets = pd.read_parquet(_results_dir / 'gene_sets.parquet')
gene_set_genes: dict[str, frozenset] = {
    name: frozenset(genes) for name, genes in _gene_sets.groupby('gene_set', sort=False)['gene']
}
# GO terms only, alphabetically.
gene_set_names = sorted(gene_set_genes)

HEALTHY = 'Healthy ranking'
AGE = 'Age'
DISEASES = ['COVID-19', 'Lupus', 'Rheumatoid Arthritis', 'Other Autoimmune']
KNOCKDOWN_SCORES = 'Knockdown scores'
SCREEN_LINKS = 'Significant links'
# The screen's rows are knockdowns or (knockdown, gene) links, not genes, so
# they cannot be set against the other analyses in "Compare with".
SCREEN_ANALYSES = [KNOCKDOWN_SCORES, SCREEN_LINKS]
GENE_ANALYSES = [HEALTHY, AGE, *DISEASES]
# Analyses in the order the paper's Results present them.
ANALYSES = [HEALTHY, AGE, KNOCKDOWN_SCORES, SCREEN_LINKS, *DISEASES]
ANALYSIS_LABELS = {
    HEALTHY: 'Healthy variability ranking',
    AGE: 'Age (healthy individuals)',
    'COVID-19': 'COVID-19 vs healthy',
    'Lupus': 'Lupus vs healthy',
    'Rheumatoid Arthritis': 'Rheumatoid arthritis vs healthy',
    'Other Autoimmune': 'Other autoimmune vs healthy',
    KNOCKDOWN_SCORES: 'Knockdown scores (CRISPRi, CD4 T cells)',
    SCREEN_LINKS: 'Significant links (CRISPRi, CD4 T cells)',
}
# InflammationAtlas's 23 healthy donors are the controls for its lupus, RA and
# other-autoimmune cases, so effects of these three groups share control noise
# and correlate even with no shared biology (CLAUDE.md, 07's shared-gene null).
SHARED_CONTROL_ANALYSES = {'Lupus', 'Rheumatoid Arthritis', 'Other Autoimmune'}

missing = set(effects['analysis']) - set(GENE_ANALYSES)
if missing:
    raise ValueError(f'effects.parquet has analyses the app does not know: {sorted(missing)}')

# Table S4 lists the links up to FDR < TABLE_LINK_FDR (06's _table_fdr_cutoff);
# the paper calls one significant below SCREEN_LINK_FDR (06's fdr_cutoff). The
# gene lookup names only the significant links; Browse an analysis uses its
# own FDR box.
TABLE_LINK_FDR = 0.9
SCREEN_LINK_FDR = 0.1
significant_links = screen_links[screen_links['fdr'] < SCREEN_LINK_FDR]

# Every gene that any analysis reports, for the gene lookup picker: knockdowns
# and the genes a significant link changes included.
result_genes = sorted(set(healthy_ranking['gene']) | set(effects['gene'])
                      | set(knockdown_scores['knockdown']) | set(significant_links['knockdown'])
                      | set(significant_links['gene']))


def analysis_values(analysis: str) -> pd.DataFrame:
    """One value per (gene, cell_type) for the comparison plot.

    The healthy ranking and age are per gene (cell_type missing); the disease
    effects are per (gene, cell type).
    """
    if analysis == HEALTHY:
        out = healthy_ranking[['gene', 'avg_rank']].rename(columns={'avg_rank': 'value'})
        return out.assign(cell_type=None, fdr=float('nan'))
    out = effects.loc[effects['analysis'] == analysis, ['gene', 'cell_type', 'beta', 'fdr']]
    return out.rename(columns={'beta': 'value'})


def value_label(analysis: str) -> str:
    if analysis == HEALTHY:
        return 'Variability rank in healthy people (0 to 1)'
    if analysis == AGE:
        return 'Change in variability (Δv) per year of age'
    return f'Change in variability (Δv) with {analysis}'
