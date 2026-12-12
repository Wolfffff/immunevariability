# The Datasets page: one row per dataset, with its paper, where its data are
# and how many individuals it gives the app.
#
# Counts are the individuals whose samples the analyses used, the same as the
# paper's Table 1 (data/results/datasets.parquet, written by
# preprocess_results.py from Table S1). The paper, DOI and data link of each dataset are
# copied from manuscript/references.bib and the data availability paragraph
# of manuscript/main.tex; keep them in step with those.

from shiny import ui

from .results_data import datasets
from .site import text
from .ui_helpers import ALL_DATASETS, DATASET_GROUPS, TAB_NAMES

_CELLXGENE = 'https://cellxgene.cziscience.com/collections/'
_GEO = 'https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc='

# Dataset → (paper, journal, DOI, what it is, data link text, data URL).
DATASET_INFO = {
    '1K1K': ('Yazar et al. 2022', 'Science', '10.1126/science.abf3041',
             'OneK1K', 'CELLxGENE', _CELLXGENE + 'dde06e0f-ab3b-46be-96a2-a8082383c4a1'),
    'AIDA': ('Kock et al. 2025', 'Cell', '10.1016/j.cell.2025.02.017',
             'Asian Immune Diversity Atlas', 'CELLxGENE',
             _CELLXGENE + 'ced320a1-29f3-47c1-a735-513c7084d508'),
    'CIMA': ('Yin et al. 2026', 'Science', '10.1126/science.adt3130',
             'Chinese Immune Multi-Omics Atlas', 'CIMA portal', 'https://db.cngb.org/trueblood/cima/'),
    'ImmOfAging': ('Gong et al. 2025', 'Nature', '10.1038/s41586-025-09686-5',
                   'Immunobiology of Aging cohort', 'HISE', 'https://doi.org/10.57785/bn17-3h16'),
    'HIHA': ('Gong et al. 2025', 'Nature', '10.1038/s41586-025-09686-5',
             'Human Immune Health Atlas', 'HISE', 'https://doi.org/10.57785/e9e1-wh09'),
    'SLE_CLUES': ('Perez et al. 2022', 'Science', '10.1126/science.abf1970',
                  'Lupus and healthy donors', 'GEO GSE174188', _GEO + 'GSE174188'),
    'SLE_Pediatric': ('Nehar-Belaid et al. 2020', 'Nature Immunology', '10.1038/s41590-020-0743-0',
                      'Adult and pediatric lupus', 'GEO GSE135779', _GEO + 'GSE135779'),
    'InflammationAtlas': ('Jiménez-Gracia et al. 2026', 'Nature Medicine', '10.1038/s41591-025-04126-3',
                          'Inflammation Atlas: many immune-mediated diseases', 'Zenodo',
                          'https://doi.org/10.5281/zenodo.14851901'),
    'RA_ALTRA': ('He et al. 2025', 'Science Translational Medicine', '10.1126/scitranslmed.adt7214',
                 'Progression to rheumatoid arthritis', 'GEO GSE274680', _GEO + 'GSE274680'),
    'COVID_SC4': ('Ren et al. 2021', 'Cell', '10.1016/j.cell.2021.01.053',
                  'COVID-19 and healthy donors', 'GEO GSE158055', _GEO + 'GSE158055'),
    'COVID_Cambridge': ('Stephenson et al. 2021', 'Nature Medicine', '10.1038/s41591-021-01329-2',
                        'COVID-19 and healthy donors', 'ArrayExpress E-MTAB-10026',
                        'https://www.ebi.ac.uk/biostudies/arrayexpress/studies/E-MTAB-10026'),
    'COVID_COMBAT': ('Ahern et al. 2022', 'Cell', '10.1016/j.cell.2022.01.012',
                     'COVID-19, influenza and healthy donors (COMBAT)', 'CELLxGENE',
                     _CELLXGENE + '8f126edf-5405-4731-8374-b5ce11f53e82'),
    'COVID_ZSFG': ('van der Wijst et al. 2021', 'Science Translational Medicine',
                   '10.1126/scitranslmed.abh2624', 'COVID-19 and healthy donors', 'CELLxGENE',
                   _CELLXGENE + '7d7cabfd-1d1f-40af-96b7-26a0825a306d'),
    'COVID_Pediatric': ('Yoshida et al. 2022', 'Nature', '10.1038/s41586-021-04345-x',
                        'Pediatric and adult COVID-19 and healthy donors', 'CELLxGENE',
                        _CELLXGENE + '03f821b4-87be-4ff4-b65a-b5fc00061da7'),
}

_missing = (set(ALL_DATASETS) - set(DATASET_INFO)) | (set(ALL_DATASETS) - set(datasets['Dataset']))
if _missing:
    raise ValueError(f'No paper or no Table S1 counts for datasets: {sorted(_missing)}')

_COLUMNS = ['Dataset', 'Paper', 'Individuals', 'Healthy', 'Other conditions', 'Female', 'Age', 'Data']
_NUMERIC = {'Individuals', 'Healthy', 'Female', 'Age'}


def _link(text: str, url: str) -> ui.Tag:
    return ui.tags.a(text, href=url, target='_blank', rel='noopener')


# The page's text (site.toml, [datasets]).
INTRO = text('datasets.intro')

# The CRISPRi screen is not in Table S1 (it holds atlas samples only), so its row
# is written out here. Zhu et al. do not report donor sex or age.
SCREEN_DONORS = 4
SCREEN_ROW = {
    'Dataset': [ui.tags.span('CD4_Perturb', class_='ds-name'),
                ui.tags.span(text('datasets.screen'), class_='cell-note')],
    'Paper': [_link('Zhu et al. 2026', 'https://doi.org/10.1016/j.cell.2026.08.002'),
              ui.tags.span('Cell', class_='cell-note')],
    'Individuals': [f'{SCREEN_DONORS:,}'],
    'Healthy': [f'{SCREEN_DONORS:,}'],
    'Other conditions': ['None'],
    'Female': ['Not reported'],
    'Age': ['Not reported'],
    'Data': [_link('CZI Virtual Cells Platform',
                   'https://virtualcellmodels.cziscience.com/dataset/genome-scale-tcell-perturb-seq')],
}


def _age(row) -> str:
    if row.age_recorded == 0:
        return 'Not recorded'
    text = f'{row.age_median:.0f} ({row.age_min:.0f}–{row.age_max:.0f})'
    if row.age_recorded < row.individuals:
        text += f', {row.age_recorded:,} of {row.individuals:,} recorded'
    return text


def _row(row) -> ui.Tag:
    paper, journal, doi, description, data_text, data_url = DATASET_INFO[row.Dataset]
    cells = {
        'Dataset': [ui.tags.span(row.Dataset, class_='ds-name'),
                    ui.tags.span(description, class_='cell-note')],
        'Paper': [_link(paper, f'https://doi.org/{doi}'), ui.tags.span(journal, class_='cell-note')],
        'Individuals': [f'{row.individuals:,}'],
        'Healthy': [f'{row.healthy:,}'],
        'Other conditions': [row.other_conditions or 'None'],
        'Female': [f'{row.female_share:.0%}'],
        'Age': [_age(row)],
        'Data': [_link(data_text, data_url)],
    }
    return _cells_to_row(cells)


def _cells_to_row(cells: dict) -> ui.Tag:
    return ui.tags.tr(*[ui.tags.td(*cells[c], class_='num' if c in _NUMERIC else None) for c in _COLUMNS])


def datasets_page_ui() -> ui.Tag:
    by_name = datasets.set_index('Dataset', drop=False)
    body = []
    for cohort, names in DATASET_GROUPS.items():
        body.append(ui.tags.tr(ui.tags.th(cohort, colspan=len(_COLUMNS), scope='colgroup'),
                               class_='cohort-row'))
        body.extend(_row(by_name.loc[name]) for name in names)
    body.append(ui.tags.tr(ui.tags.th('CRISPRi screen', colspan=len(_COLUMNS), scope='colgroup'),
                           class_='cohort-row'))
    body.append(_cells_to_row(SCREEN_ROW))
    totals = datasets[datasets['Dataset'].isin(ALL_DATASETS)]
    return ui.div(
        ui.tags.p(
            INTRO.format(n_datasets=len(ALL_DATASETS), individuals=f'{int(totals["individuals"].sum()):,}',
                         healthy=f'{int(totals["healthy"].sum()):,}', screen_page=TAB_NAMES['res'],
                         screen_donors=SCREEN_DONORS),
            class_='plot-caption',
        ),
        ui.div(
            ui.tags.table(
                ui.tags.thead(ui.tags.tr(*[ui.tags.th(c, scope='col', class_='num' if c in _NUMERIC else None)
                                           for c in _COLUMNS])),
                ui.tags.tbody(*body),
                class_='datasets-table',
            ),
            class_='table-scroll',
        ),
        class_='datasets-page',
    )
