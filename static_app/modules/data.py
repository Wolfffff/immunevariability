# Data loading and derived constants.
# Imported by app.py at module level so objects are available globally.
#
# v_persample is NOT loaded at startup — it is large (~360 MB / ~21M rows).
# Use load_persample(genes) to fetch only the rows you need via parquet
# predicate pushdown (v_persample.parquet is sorted by gene in preprocess.py).
# Results are memoized per-gene so filter changes don't re-read the file.

import ctypes
import gc
import io
import sys
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

import pandas as pd
import pyarrow as pa

_data_dir = Path(__file__).parent.parent / 'data'

# Static site: the per-sample rows live as one parquet per gene at
# DATA_BASE/persample/<quoted gene>.parquet (written by tools/split_persample.py).
# A relative DATA_BASE is resolved against the page's origin (local testing:
# serve docs/ with site_data/ inside it). The deploy workflow rewrites this
# line to the R2 address.
DATA_BASE = 'site_data'
_IN_PYODIDE = sys.platform == 'emscripten'

# Low-cardinality string columns are read straight into categoricals
# (pyarrow's read_dictionary), so .isin() filtering is ~10× faster. Reading them
# as Python strings first and converting afterwards peaked near 300 MB, which
# the process kept for its whole life.
# Arrow's default pool (mimalloc) keeps the memory of every read for reuse, so
# reading this 33 MB frame left the process ~225 MB larger. The system pool
# gives it back: ~115 MB, and ~70 MB after the malloc_trim below.
try:
    pa.set_memory_pool(pa.system_memory_pool())
except Exception:
    pass
_CATEGORY_COLUMNS = ['gene', 'cell_type', 'Dataset', 'disease', 'condition_group']
v_summary = pd.read_parquet(_data_dir / 'v_summary.parquet', read_dictionary=_CATEGORY_COLUMNS)
palette_df = pd.read_csv(_data_dir / 'palette.csv')

# Ribosomal protein genes (RPL*, RPS*, MRPL*, MRPS*) are high-abundance
# housekeeping genes that dominate variance plots. Exclude them globally.
_ribo_prefixes = ('RPL', 'RPS', 'MRPL', 'MRPS')
_ribo = v_summary['gene'].str.startswith(_ribo_prefixes)
# Kept so the gene pickers can explain why such a gene is not shown.
ribosomal_genes = sorted(v_summary.loc[_ribo, 'gene'].unique())
v_summary = v_summary[~_ribo].reset_index(drop=True)

# Drop the categories the filter emptied, so all_genes below holds no ribosomal gene.
for _col in _CATEGORY_COLUMNS:
    v_summary[_col] = v_summary[_col].cat.remove_unused_categories()
# Float columns are downcast to float32 — the plots round to 3 decimals anyway.
for _col in ('median_v', 'median_log_b', 'median_log_k', 'median_log_mu', 'sd_v'):
    v_summary[_col] = v_summary[_col].astype('float32')

# Vectors used to populate UI widgets.
# Return the freed read buffers to the system. glibc (Linux) only.
gc.collect()
try:
    ctypes.CDLL('libc.so.6').malloc_trim(0)
except Exception:
    pass

all_genes = sorted(v_summary['gene'].cat.categories.tolist())
# What the gene pickers list: the plotted genes plus the excluded ribosomal ones.
picker_genes = sorted(set(all_genes) | set(ribosomal_genes))
all_cell_types = palette_df['cell_type'].tolist()  # preserves palette order
ct_colors = dict(zip(palette_df['cell_type'], palette_df['color']))

# The condition groups preprocess.py assigns (Healthy + the four disease arms
# the paper compares in 07 and 08). Keep in step with its condition_group_map.
all_condition_groups = [
    'Healthy',
    'COVID-19',
    'Lupus',
    'Rheumatoid Arthritis',
    'Other Autoimmune',
]


# Parallel set tracking which genes are currently memoized. Used by the app
# layer to decide whether to show a progress bar (cold loads only). With
# typical usage (1–10 genes selected), the LRU never evicts so this stays
# perfectly in sync with the cache.
_GENE_CACHE_KEYS: set[str] = set()


@lru_cache(maxsize=64)
def load_one_gene(gene: str) -> pd.DataFrame:
    """Read a single gene's rows from the sorted parquet and cache in memory.

    Reading per-gene (rather than per gene-set) means the cache hits on any
    repeat of that gene, even if the user re-selects a different combination.
    """
    df = pd.read_parquet(io.BytesIO(_fetch_gene_bytes(gene)))
    # The split files leave `gene` out (the file name carries it) and store
    # the string columns dictionary-encoded. Turn them back into plain
    # strings so the categoricals below come out exactly as the server app's.
    df.insert(0, 'gene', gene)
    for col in ('cell_type', 'SampleID', 'Dataset', 'disease', 'condition_group', 'sex'):
        if col in df.columns and isinstance(df[col].dtype, pd.CategoricalDtype):
            df[col] = df[col].astype(object)
            df.loc[df[col].isna(), col] = None
    # A few samples have no recorded sex; name them, so legends and tooltips
    # do not show 'None'.
    df['sex'] = df['sex'].fillna('Not recorded')
    # Shrink object columns so filters in the app are cheap and memory is
    # bounded even with dozens of cached genes.
    for col in ('cell_type', 'Dataset', 'disease', 'condition_group', 'sex'):
        if col in df.columns:
            df[col] = df[col].astype('category')
    for col in ('log_b', 'log_k', 'age'):
        if col in df.columns:
            df[col] = df[col].astype('float32')
    # `gene` as a plain string column is faster to concat across genes than
    # per-gene-category frames with incompatible category sets.
    df['gene'] = df['gene'].astype(str)
    _GENE_CACHE_KEYS.add(gene)
    return df


def _gene_url(gene: str) -> str:
    base = DATA_BASE.rstrip('/')
    if _IN_PYODIDE and '://' not in base:
        import js  # the Pyodide web worker's global scope
        base = f"{js.location.origin}/{base.lstrip('/')}"
    return f"{base}/persample/{quote(gene, safe='')}.parquet"


def _fetch_gene_bytes(gene: str) -> bytes:
    """One gene's parquet bytes: sync XHR in Pyodide, else a file or HTTP read."""
    url = _gene_url(gene)
    if _IN_PYODIDE:
        # Synchronous XHR is allowed in a web worker (Shinylive runs Python
        # in one). Binary responses need responseType 'arraybuffer'.
        import js
        xhr = js.XMLHttpRequest.new()
        xhr.open('GET', url, False)
        xhr.responseType = 'arraybuffer'
        xhr.send(None)
        if xhr.status != 200:
            raise OSError(f'GET {url} returned {xhr.status}')
        return xhr.response.to_bytes()
    if '://' in url:
        from urllib.request import urlopen
        with urlopen(url) as r:
            return r.read()
    return Path(url).read_bytes()


def is_gene_cached(gene: str) -> bool:
    """Cheap check so callers can skip showing a progress bar on warm loads."""
    return gene in _GENE_CACHE_KEYS


def load_persample(genes: list) -> pd.DataFrame:
    """Load per-sample rows for the given genes (cached per gene in memory).

    The underlying parquet is sorted by gene with 50K-row row groups, so each
    first-time read is a small slice of the 360 MB file. Subsequent loads of
    the same gene come from the in-process LRU cache. Typical cost of a cache
    hit: a few ms of pandas.concat vs. ~200 ms for a cold parquet read.
    """
    if not genes:
        return pd.DataFrame()
    frames = [f for f in (load_one_gene(g) for g in genes) if not f.empty]
    if not frames:
        return load_one_gene(genes[0])  # empty frame with the right schema
    return pd.concat(frames, ignore_index=True, copy=False)
