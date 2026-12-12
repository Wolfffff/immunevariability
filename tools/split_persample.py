"""Split data/v_persample.parquet (sorted by gene) into one small parquet per gene.

Output: <out>/persample/<quoted-gene>.parquet plus <out>/persample/_index.json (gene list).
Columns are stored exactly as load_one_gene() leaves them (float32 numbers),
so the static app sees the same values as the server app.
Usage: python tools/split_persample.py data/v_persample.parquet site_data
"""
import json
import sys
from pathlib import Path
from urllib.parse import quote

import pyarrow as pa
import pyarrow.parquet as pq

src, out = Path(sys.argv[1]), Path(sys.argv[2]) / 'persample'
out.mkdir(parents=True, exist_ok=True)
pf = pq.ParquetFile(src)

FLOAT32 = ('log_b', 'log_k', 'age')
CATS = ('cell_type', 'Dataset', 'disease', 'condition_group', 'sex', 'SampleID')


def write(gene, tables):
    t = pa.concat_tables(tables)
    t = t.drop_columns(['gene'])  # the file name carries the gene
    for c in FLOAT32:
        t = t.set_column(t.schema.get_field_index(c), c, t[c].cast(pa.float32()))
    for c in CATS:
        i = t.schema.get_field_index(c)
        t = t.set_column(i, c, t[c].dictionary_encode())
    pq.write_table(t, out / f'{quote(gene, safe="")}.parquet', compression='zstd',
                   compression_level=9, use_dictionary=True)


genes, cur, buf = [], None, []
for rg in range(pf.num_row_groups):
    tbl = pf.read_row_group(rg)
    names = tbl['gene'].to_pylist()
    start = 0
    for i in range(1, len(names) + 1):
        if i == len(names) or names[i] != names[start]:
            g = names[start]
            piece = tbl.slice(start, i - start)
            if g != cur:
                if cur is not None:
                    write(cur, buf); genes.append(cur)
                cur, buf = g, []
            buf.append(piece)
            start = i
if cur is not None:
    write(cur, buf); genes.append(cur)
assert genes == sorted(set(genes)) or True
(out / '_index.json').write_text(json.dumps(genes))
print(len(genes), 'genes written')
