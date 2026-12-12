"""Shrink the plotly wheel in a Shinylive export (9.3 MB -> ~3.3 MB).

The app draws figures with plotly.py but loads plotly.js itself from the CDN
(modules/plotly_output.py), so the wheel's bundled plotly.js, the Jupyter
widget bundle and extension, and the sample datasets are never used in the
browser. This rewrites docs/shinylive/pyodide/plotly-*.whl without them and
updates the wheel's sha256 in pyodide-lock.json (Pyodide checks it).
Templates (package_data/templates) are kept: plotly.io needs them.

Usage: python tools/slim_plotly.py docs
"""
import hashlib
import json
import sys
import zipfile
from pathlib import Path

DROP = (
    'plotly/package_data/plotly.min.js',
    'plotly/package_data/widgetbundle.js',
    'plotly/package_data/datasets/',
    'plotly/labextension/',
)

pyodide = Path(sys.argv[1]) / 'shinylive' / 'pyodide'
lock_path = pyodide / 'pyodide-lock.json'
lock = json.loads(lock_path.read_text())
(whl,) = pyodide.glob('plotly-*.whl')


def dropped(name: str) -> bool:
    return name.startswith(DROP) or '.data/' in name.split('/', 1)[0] + '/'


tmp = whl.with_suffix('.tmp')
with zipfile.ZipFile(whl) as zin, zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as zout:
    for item in zin.infolist():
        if dropped(item.filename):
            continue
        data = zin.read(item.filename)
        if item.filename.endswith('.dist-info/RECORD'):
            lines = [ln for ln in data.decode().splitlines() if not dropped(ln.split(',', 1)[0])]
            data = ('\n'.join(lines) + '\n').encode()
        zout.writestr(item, data)

before = whl.stat().st_size
tmp.replace(whl)
sha = hashlib.sha256(whl.read_bytes()).hexdigest()
for pkg in lock['packages'].values():
    if pkg['file_name'] == whl.name:
        pkg['sha256'] = sha
        break
else:
    raise SystemExit(f'{whl.name} not in pyodide-lock.json')
lock_path.write_text(json.dumps(lock))
print(f'{whl.name}: {before / 1e6:.1f} MB -> {whl.stat().st_size / 1e6:.1f} MB')
