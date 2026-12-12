# Produce the bundled data files for the Browse an analysis tab.
# Run once from anywhere before deploying; it takes a few seconds.
#
# Inputs:  ../tables/TableS1_cohort.xlsx              (supp_code/plot_sample_metadata.py)
#          ../tables/TableS2_healthy_variability.xlsx  (04)
#          ../tables/TableS3_age_effects.xlsx          (04)
#          ../tables/TableS5_autoimmune.xlsx           (07)
#          ../tables/TableS6_covid.xlsx                (08)
#          ../tables/TableS4_perturb_screen.xlsx       (05, 06)
#          GO_Biological_Process_2025 from Enrichr (via gseapy; needs internet)
# Output:  shiny_app/data/results/*.parquet
#
# The app reads the supplementary tables, not the CSVs in data/disease_effects/,
# because the tables are what the paper publishes: they carry the GSEA results,
# the per-dataset coefficients and a description of every column, and the CSVs
# carry none of these. Rerun this script after a notebook rewrites its table.

from pathlib import Path

import gseapy
import pandas as pd

script_dir = Path(__file__).parent.resolve()
tables_dir = script_dir.parent / 'tables'
out_dir = script_dir / 'data' / 'results'
out_dir.mkdir(parents=True, exist_ok=True)

# The GO library the notebooks ran GSEA on, so a term name in a GSEA table
# matches a term in the highlight picker exactly.
GO_LIBRARY = 'GO_Biological_Process_2025'

# Disease labels in the tables → the condition-group names the other tabs show
# (preprocess.py's condition_group_map).
DISEASE_LABELS = {
    'COVID': 'COVID-19',
    'SLE': 'Lupus',
    'RA': 'Rheumatoid Arthritis',
    'Other_AI': 'Other Autoimmune',
}


def read_table(name: str) -> dict[str, pd.DataFrame]:
    # Same NA handling as nbu.write_table: a gene symbol such as 'NA' must not
    # become missing.
    return pd.read_excel(tables_dir / f'{name}.xlsx', sheet_name=None,
                         keep_default_na=False, na_values=[''])


s2 = read_table('TableS2_healthy_variability')
s3 = read_table('TableS3_age_effects')
s5 = read_table('TableS5_autoimmune')
s6 = read_table('TableS6_covid')
s4 = read_table('TableS4_perturb_screen')

# ── Healthy ranking ───────────────────────────────────────────────────────────

healthy_ranking = s2['Gene ranking']
healthy_ranking.to_parquet(out_dir / 'healthy_ranking.parquet', index=False)
print(f'healthy_ranking: {len(healthy_ranking):,} genes')

# ── Effects: one row per (analysis, gene, cell type) ──────────────────────────
# Age is fitted per gene over all cell types, so its cell_type is missing.

age = s3['Age effects'].rename(columns={'beta_age': 'beta', 'p_age': 'pval', 'fdr_age': 'fdr'})
age = age[['gene', 'beta', 'pval', 'fdr']].assign(analysis='Age', cell_type=None)

autoimmune = s5['Effects'].assign(analysis=lambda d: d['condition'].map(DISEASE_LABELS))
covid = s6['Effects'].assign(analysis='COVID-19')
if autoimmune['analysis'].isna().any():
    raise ValueError(f'Unknown autoimmune labels: {sorted(set(s5["Effects"]["condition"]) - set(DISEASE_LABELS))}')

effect_columns = ['analysis', 'gene', 'cell_type', 'beta', 'pval', 'fdr',
                  'n_datasets', 'n_cases', 'n_controls']
effects = pd.concat([age, covid, autoimmune.drop(columns='condition')], ignore_index=True)
effects = effects.reindex(columns=effect_columns)
effects.to_parquet(out_dir / 'effects.parquet', index=False)
print(f'effects: {len(effects):,} rows')
print(effects.groupby('analysis').size().to_string())

# ── Per-dataset coefficients behind each combined effect ──────────────────────

per_dataset = pd.concat([
    s6['Per-dataset effects'].assign(analysis='COVID-19'),
    s5['Per-dataset effects'].assign(analysis=lambda d: d['condition'].map(DISEASE_LABELS))
                             .drop(columns='condition'),
], ignore_index=True)
per_dataset.to_parquet(out_dir / 'per_dataset_effects.parquet', index=False)
print(f'per_dataset_effects: {len(per_dataset):,} rows')

# ── GO enrichment results ─────────────────────────────────────────────────────
# One schema for all four GSEA sheets. `genes` is what the sheet lists:
# the term's genes present in the ranking (04, 08), or the leading edge (07).

def gsea_frame(frame: pd.DataFrame, analysis, genes_column: str) -> pd.DataFrame:
    out = frame.rename(columns={genes_column: 'genes'})
    if 'condition' in out:
        out = out.assign(analysis=out['condition'].map(DISEASE_LABELS)).drop(columns='condition')
    else:
        out = out.assign(analysis=analysis, cell_type=None)
    return out[['analysis', 'cell_type', 'term', 'es', 'nes', 'pval', 'fdr', 'genes']]


go_results = pd.concat([
    gsea_frame(s2['GSEA'], 'Healthy ranking', 'matched_genes'),
    gsea_frame(s3['Age GSEA'], 'Age', 'matched_genes'),
    gsea_frame(s6['GSEA'], 'COVID-19', 'matched_genes'),
    gsea_frame(s5['GSEA by cell type'], None, 'lead_genes'),
], ignore_index=True)
go_results.to_parquet(out_dir / 'go_results.parquet', index=False)
print(f'go_results: {len(go_results):,} rows')

# ── CRISPRi screen (Table S4) ─────────────────────────────────────────────────
# Per-knockdown scores (05) and every tested (knockdown, gene) link with its FDR (06).
# The knockdown GSEA is not bundled: it used GO Cellular Component 2023, and
# the app's highlight list holds only GO_LIBRARY. The regulator weights of 09
# (Table S7) are left out of the app on purpose.

knockdown_scores = s4['Knockdown scores']
knockdown_scores.to_parquet(out_dir / 'knockdown_scores.parquet', index=False)
print(f'knockdown_scores: {len(knockdown_scores):,} knockdowns')
screen_links = s4['Links']
screen_links.to_parquet(out_dir / 'screen_links.parquet', index=False)
print(f'screen_links: {len(screen_links):,} links')

# ── Datasets (Table S1) ───────────────────────────────────────────────────────
# One row per dataset for the Datasets page, counting the samples the analyses
# used, by the rule manuscript/scripts/build_datasets_table.py applies to the
# paper's Table 1, so the two agree (change both together): a sample with a
# variability estimate in at least one cell type, and not one of the COVID_SC4
# samples taken from outside the blood (excluded_not_blood), which 08 and 09
# drop. A row is a sample; COVID_SC4 patients can give several, so individuals
# are counted by sc4_patient there and by SampleID elsewhere.

s1 = read_table('TableS1_cohort')['Individuals']
_estimated = [column for column in s1.columns if column.endswith(' estimated')]
s1 = s1[s1[_estimated].notna().any(axis=1) & ~s1['excluded_not_blood'].astype(bool)].copy()
s1['individual'] = s1['sc4_patient'].fillna(s1['SampleID']).astype(str)
s1['disease'] = s1['disease'].fillna('Not recorded')
people = s1.drop_duplicates(['Dataset', 'individual'])


def _conditions(frame: pd.DataFrame) -> str:
    """'COVID 95, influenza 5': individuals per condition other than healthy."""
    counts = (frame.loc[frame['disease'] != 'Healthy']
              .groupby('disease')['individual'].nunique().sort_values(ascending=False))
    return ', '.join(f'{label} {n:,}' for label, n in counts.items())


datasets = pd.DataFrame({
    'individuals': people.groupby('Dataset')['individual'].nunique(),
    'healthy': s1[s1['disease'] == 'Healthy'].groupby('Dataset')['individual'].nunique(),
    'other_conditions': s1.groupby('Dataset')[['disease', 'individual']].apply(_conditions),
    'female_share': people.groupby('Dataset')['sex'].apply(
        lambda sex: (sex == 'Female').sum() / sex.isin(['Female', 'Male']).sum()),
    # Age is missing for some individuals (most of COVID_Pediatric), so the
    # page says how many ages the median and range rest on.
    'age_recorded': people.groupby('Dataset')['age'].count(),
    'age_median': people.groupby('Dataset')['age'].median(),
    'age_min': people.groupby('Dataset')['age'].min(),
    'age_max': people.groupby('Dataset')['age'].max(),
}).fillna({'healthy': 0}).astype({'healthy': int}).reset_index()
datasets.to_parquet(out_dir / 'datasets.parquet', index=False)
print(f'datasets: {len(datasets)} datasets, {int(datasets["individuals"].sum()):,} individuals')

# ── Gene sets for highlighting: GO terms only ─────────────────────────────────

print(f'Downloading {GO_LIBRARY} ...')
go_library = gseapy.get_library(GO_LIBRARY, organism='human')

# The notebooks download the library from Enrichr when they run, and Enrichr
# changes it in place: in December 2026 it no longer had two large terms that
# 07's GSEA (run 10 November) tested, 'Regulation of DNA-templated
# Transcription' and 'Regulation of Transcription by RNA Polymerase II'. Such
# a term cannot be highlighted in the app.
unknown_terms = set(go_results['term']) - set(go_library)
if unknown_terms:
    print(f'  WARNING: {len(unknown_terms)} GSEA terms are not in today\'s {GO_LIBRARY}: '
          f'{sorted(unknown_terms)}')

gene_sets = pd.DataFrame(
    [(name, gene) for name, genes in go_library.items() for gene in genes],
    columns=['gene_set', 'gene'],
)
gene_sets.to_parquet(out_dir / 'gene_sets.parquet', index=False)
print(f'gene_sets: {gene_sets["gene_set"].nunique():,} sets, {len(gene_sets):,} rows')

print('Done.')
