"""Capture the Shiny app's page markup and static assets for the TypeScript site.

Runs static_app/app.py with shiny's own server (no browser, no Python in the
final site), fetches "/" and every lib/ and www/ asset it references, and
writes:

  web/index.html       the page, with shiny.js and its R/Python-only helpers
                       removed and the TypeScript entry point added
  web/public/lib/...   bootstrap, bslib components, jquery, selectize, ion.rangeSlider
  web/public/*.css|js  static_app/www files (style.css, pages.js, field.js, auto_markers.js)

So the TS site shows exactly the markup and CSS of the Shiny app, and edits to
site.toml or the UI code flow through on the next build.
"""
import re
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / 'web'
PUBLIC = WEB / 'public'

# Scripts the static site does not need: Shiny's client and helpers for
# inputs the app does not use.
DROP_SCRIPTS = ('requirejs', 'shiny-1.', 'strftime', 'bootstrap-datepicker', 'shiny-devmode')
DROP_STYLES = ('bootstrap-datepicker',)


def free_port() -> int:
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
    s.close()
    return port


def fetch(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=60) as r:
        return r.read()


def main() -> None:
    port = free_port()
    proc = subprocess.Popen(
        [sys.executable, '-m', 'shiny', 'run', 'static_app/app.py', '--port', str(port)],
        cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    base = f'http://127.0.0.1:{port}'
    try:
        for _ in range(240):
            try:
                html = fetch(base + '/').decode()
                break
            except OSError:
                time.sleep(0.5)
        else:
            raise SystemExit('Shiny app did not start')

        # Every local asset the page names.
        refs = set(re.findall(r'(?:href|src)="((?:lib/|[\w.-]+\.(?:css|js))[^"#]*)"', html))
        for ref in sorted(refs):
            path = ref.split('?')[0]
            if any(d in path for d in DROP_SCRIPTS + DROP_STYLES):
                continue
            out = PUBLIC / path
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(fetch(f'{base}/{path}'))
        # Fonts/images that lib CSS pulls in (relative url(...)).
        for css in PUBLIC.glob('lib/**/*.css'):
            for rel in re.findall(r'url\((?![\'"]?(?:data:|https?:))[\'"]?([^)\'"?#]+)', css.read_text(errors='ignore')):
                target = (css.parent / rel).resolve()
                try:
                    url_path = target.relative_to(PUBLIC.resolve()).as_posix()
                except ValueError:
                    continue
                if not target.exists():
                    try:
                        data = fetch(f'{base}/{url_path}')
                    except OSError:
                        continue
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(data)
    finally:
        proc.terminate()
        proc.wait()

    # Drop the scripts and styles listed above, Shiny's dependency manifest,
    # and the version query strings (Vite fingerprints nothing in public/,
    # but the files change only with a rebuild).
    for name in DROP_SCRIPTS:
        html = re.sub(rf'<script[^>]*src="[^"]*{re.escape(name)}[^"]*"[^>]*></script>\s*', '', html)
    for name in DROP_STYLES:
        html = re.sub(rf'<link[^>]*href="[^"]*{re.escape(name)}[^"]*"[^>]*/?>\s*', '', html)
    html = re.sub(r'<script type="application/html-dependencies">.*?</script>\s*', '', html, flags=re.S)
    html = re.sub(r'<script>window.__SHINY_DEV_MODE__[^<]*</script>\s*', '', html)
    html = re.sub(r'<script>\(function\(\) \{ var datepicker[^<]*</script>\s*', '', html)
    # Absolute asset paths, so they resolve from any page URL.
    html = re.sub(r'((?:href|src)=")(lib/)', r'\1/\2', html)
    html = re.sub(r'((?:href|src)=")([\w.-]+\.(?:css|js))\?v=\w+"', r'\1/\2"', html)
    # Speed: no script blocks the first paint. The library scripts are
    # deferred (they still run in order, before the deferred page scripts and
    # the module), and the inline bslib init calls that needed them at parse
    # time run from main.ts instead.
    html = re.sub(r'<script src="(/lib/[^"]+)"></script>', r'<script src="\1" defer></script>', html)
    html = re.sub(r'<script data-bslib-(?:sidebar|card)-init="">[^<]*</script>', '', html)
    html = html.replace('<head>', '<head>\n<link rel="preconnect" href="https://cdn.plot.ly" crossorigin>'
                        '\n<link rel="preconnect" href="https://data.immunevariability.org" crossorigin>', 1)
    # The TypeScript app: after pages.js etc. (deferred), before </body>.
    html = html.replace('</body>', '<script type="module" src="/src/main.ts"></script>\n</body>')
    (WEB / 'index.html').write_text(html)
    print(f'index.html: {len(html):,} bytes; assets: {len(refs)}')


if __name__ == '__main__':
    main()
