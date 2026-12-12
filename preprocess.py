# Produce the two bundled data files for the Shiny app.
# Run once from the project root (or shiny_app/) before deploying.
# Output: shiny_app/data/v_summary.parquet
#         shiny_app/data/v_persample.parquet
#         shiny_app/data/palette.csv

import shutil
import sys
from pathlib import Path

import pandas as pd

sys.path.append(str(Path(__file__).parent.resolve().parent / 'main_code'))
import notebook_utils as nbu  # noqa: E402

script_dir = Path(__file__).parent.resolve()
# Two levels up: shiny_app/ sits inside the code repo, and the untracked data/
# directory is the repo's sibling, not its child.
project_root = script_dir.parent.parent
out_dir = script_dir / 'data'
out_dir.mkdir(exist_ok=True)

v_estimates_path = project_root / 'data' / 'v_estimates.parquet'
palette_src = project_root / 'data' / 'palette' / 'palette.csv'

# ── Disease label remapping ───────────────────────────────────────────────────

# InflammationAtlas diagnoses that 07_autoimmune_changes.py pools into one
# 'Other_AI' arm. Keep this in step with 07.
disease_remap = {
    'PSA':       'Other_AI',
    'PS':        'Other_AI',
    'CD':        'Other_AI',
    'UC':        'Other_AI',
    'cirrhosis': 'Other_AI',
}

# Canonical disease label → condition group shown in the app. These are the
# groups the paper analyzes: COVID-19 (08) and the three autoimmune arms (07).
condition_group_map = {
    'Healthy':  'Healthy',
    'COVID':    'COVID-19',
    'SLE':      'Lupus',
    'RA':       'Rheumatoid Arthritis',
    'Other_AI': 'Other Autoimmune',
}

# Labels in v_estimates.parquet that no analysis uses: the extra arms of the
# COVID cohorts and InflammationAtlas's non-autoimmune diagnoses. They are
# dropped so the app shows only what the paper compares. Any label in neither
# this set nor condition_group_map raises below, so a new label cannot slip in
# or out unnoticed.
unanalyzed_diseases = {
    'influenza', 'LPS', 'post-COVID-19 disorder', 'respiratory system disorder',
    'BRCA', 'COPD', 'CRC', 'asthma',
}

# ── Load raw estimates ────────────────────────────────────────────────────────

print('Reading v_estimates.parquet ...')
raw = pd.read_parquet(v_estimates_path)

# The BALF, sputum and pleural-fluid COVID_SC4 samples are not PBMC; 08 and 09
# drop them with the same helper, so the app shows the samples the paper fits.
n_before = len(raw[['Dataset', 'SampleID']].drop_duplicates())
raw = nbu.drop_non_pbmc_samples(raw)
n_after = len(raw[['Dataset', 'SampleID']].drop_duplicates())
print(f'  dropped {n_before - n_after} non-PBMC COVID_SC4 samples')

# Samples with no disease label (COVID_Cambridge, RA_ALTRA) cannot be placed in
# a condition group.
n_unlabelled = raw.loc[raw['disease'].isna(), 'SampleID'].nunique()
raw = raw[raw['disease'].notna()]
print(f'  dropped {n_unlabelled} samples with no disease label')

raw['disease'] = raw['disease'].replace(disease_remap)

unknown_labels = set(raw['disease']) - set(condition_group_map) - unanalyzed_diseases
if unknown_labels:
    raise ValueError(
        f'Disease labels with no condition group and not listed as unanalyzed: {sorted(unknown_labels)}'
    )

is_unanalyzed = raw['disease'].isin(unanalyzed_diseases)
print(f'  dropped {raw.loc[is_unanalyzed, "SampleID"].nunique()} samples with unanalyzed labels')
raw = raw[~is_unanalyzed]
raw['condition_group'] = raw['disease'].map(condition_group_map)

# ── log_b / log_k ─────────────────────────────────────────────────────────────
# 03 already removes dataset batch effects: it adds one offset per dataset to v
# (the `dataset_correction` column), so no further correction is done here.
# But 03 computes log_b and log_k *before* it adds that offset, so the parquet's
# log_b - log_k is not its v. Recompute both from the corrected v.
raw['log_b'] = (raw['log_mu'] + raw['v']) / 2
raw['log_k'] = (raw['log_mu'] - raw['v']) / 2

# ── v_summary.parquet ─────────────────────────────────────────────────────────
# One row per (gene × cell_type × Dataset × disease).
# v, log_b, log_k, log_mu are summarised as medians; sd_v uses the posterior SD.

print('Building v_summary ...')
v_summary = (
    raw
    .groupby(['gene', 'cell_type', 'Dataset', 'disease', 'condition_group'])
    .agg(
        median_v=('v', 'median'),
        median_log_b=('log_b', 'median'),
        median_log_k=('log_k', 'median'),
        median_log_mu=('log_mu', 'median'),
        n_samples=('SampleID', 'nunique'),
        sd_v=('v_sd', 'median'),  # median of per-sample posterior SDs
    )
    .reset_index()
)
v_summary.to_parquet(out_dir / 'v_summary.parquet', index=False)
print(f'  wrote v_summary.parquet ({len(v_summary):,} rows)')

# ── v_persample.parquet ───────────────────────────────────────────────────────
# Slim per-sample extract used for the Burst kinetics (per sample) and Compare groups tabs.
# v and log_mu are derived at runtime in the app (v = log_b - log_k, etc.).

print('Building v_persample ...')
v_persample = raw[['gene', 'cell_type', 'SampleID', 'log_b', 'log_k', 'Dataset', 'disease', 'condition_group', 'sex', 'age']].copy()
# Sort by gene so parquet row groups are gene-clustered. Combined with small
# row groups, this makes per-gene predicate pushdown much faster at query time.
v_persample = v_persample.sort_values('gene').reset_index(drop=True)
v_persample.to_parquet(out_dir / 'v_persample.parquet', index=False, row_group_size=50_000)
print(f'  wrote v_persample.parquet ({len(v_persample):,} rows)')

# ── palette.csv ───────────────────────────────────────────────────────────────

shutil.copy(palette_src, out_dir / 'palette.csv')
print('  copied palette.csv')

print('Done.')
