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


FONTS_CSS = ('https://fonts.googleapis.com/css2?family=Noto+Sans:wght@400;600&'
             'family=Source+Serif+4:opsz,wght@8..60,600&display=swap')
# Unicode ranges the page's text uses; their files are preloaded.
PRELOAD_SUBSETS = ('/* latin */',)


# Heights (px) of the first render of outputs whose size is known in advance,
# so nothing below them moves when they arrive (measured at 1400×900).
RESERVE = {'gs_summary': 128, 'gs_heatmap': 417,
           'method_trace': 300, 'method_snapshot': 300, 'method_posterior': 300}


def self_host_fonts() -> str:
    """Download the Google Fonts CSS and its woff2 files into public/fonts/.

    Returns the <head> tags: preloads for the Latin files and the @font-face
    rules inline, so text is drawn in its own font from the first paint.
    """
    req = urllib.request.Request(FONTS_CSS, headers={
        'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 '
                      '(KHTML, like Gecko) Chrome/131.0 Safari/537.36'})
    with urllib.request.urlopen(req, timeout=60) as r:
        css = r.read().decode()
    out = PUBLIC / 'fonts'
    out.mkdir(parents=True, exist_ok=True)
    preload = []
    blocks = re.split(r'(?=/\* [\w-]+ \*/)', css)
    for block in blocks:
        for url in re.findall(r'url\((https://[^)]+\.woff2)\)', block):
            name = url.rsplit('/', 1)[1]
            target = out / name
            if not target.exists():
                target.write_bytes(fetch(url))
            css = css.replace(url, f'/fonts/{name}')
            if block.lstrip().startswith(PRELOAD_SUBSETS) and f'/fonts/{name}' not in preload:
                preload.append(f'/fonts/{name}')
    tags = ''.join(f'<link rel="preload" as="font" type="font/woff2" href="{p}" crossorigin>\n' for p in preload)
    return tags + f'<style>{css}</style>\n'


# Runs at the end of parsing, before the first paint: shows the page the URL
# names (www/pages.js then finds it already active), then the tab panes.
BOOT_TAB_JS = """<script>(function () {
  var slug = decodeURIComponent(location.hash.replace(/^#\\/?/, '')), pages = window.ATLAS_PAGES || {}, value = null;
  for (var k in pages) if (pages[k] === slug) value = k;
  if (value && slug) {
    document.querySelectorAll('#main_nav .nav-link[data-value]').forEach(function (a) {
      var on = a.getAttribute('data-value') === value;
      a.classList.toggle('active', on); a.setAttribute('aria-selected', on ? 'true' : 'false');
    });
    document.querySelectorAll('.tab-content > .tab-pane[data-value]').forEach(function (p) {
      p.classList.toggle('active', p.getAttribute('data-value') === value);
    });
    document.title = value + ' \\u2013 ' + window.ATLAS_TITLE;
  }
  // Conditional panels as their inputs start (inputs.ts keeps them up to date).
  var input = new Proxy({}, { get: function (_t, id) {
    var el = document.getElementById(id);
    if (!el) return undefined;
    if (el.classList.contains('shiny-input-radiogroup')) { var c = el.querySelector('input:checked'); return c ? c.value : null; }
    if (el.type === 'checkbox') return el.checked;
    if (el.tagName === 'SELECT') return el.multiple ? Array.from(el.selectedOptions, function (o) { return o.value; }) : el.value;
    return el.value;
  } });
  document.querySelectorAll('[data-display-if]').forEach(function (el) {
    var show = false;
    try { show = !!(new Function('input', 'return (' + el.getAttribute('data-display-if') + ');'))(input); } catch (e) {}
    el.style.display = show ? '' : 'none';
  });
  document.documentElement.classList.remove('atlas-booting');
})();</script>
"""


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
    # No layout shift on load:
    # 1. Every stylesheet and the fonts in <head> (Shiny put the page's own in
    #    <body>, so the first paint came out unstyled), fonts self-hosted and
    #    preloaded (fonts.py), plotly.js fetched from <head>.
    head_links = re.findall(r'<link rel="(?:preconnect|stylesheet)"[^>]*/>\s*', html[html.find('<body'):])
    for tag in head_links:
        html = html.replace(tag, '', 1)
    head_links = [t for t in head_links if 'fonts.g' not in t]
    plotly = re.search(r'<script src="(https://cdn\.plot\.ly/[^"]+)" async="async"></script>\s*', html)
    html = html.replace(plotly.group(0), '')
    head_extra = (
        f'<link rel="preload" as="script" href="{plotly.group(1)}">\n'
        f'<script src="{plotly.group(1)}" async></script>\n'
        + self_host_fonts()
        + ''.join(head_links)
        # 2. The page named in the URL is shown from the first paint: the
        #    tab panes stay hidden until the inline script below picks it.
        + '<style>html.atlas-booting .tab-content{visibility:hidden}'
          '.atlas-fade-in .plot-container{animation:atlas-in .18s ease-out}'
          '@keyframes atlas-in{from{opacity:0}}'
          '@media (prefers-reduced-motion:reduce){.atlas-fade-in .plot-container{animation:none}}'
          # Space the first render will take, held while the output is empty.
          + ''.join(f'#{oid}:empty{{display:block;min-height:{px}px}}' for oid, px in RESERVE.items())
          # A gene picker's <select> before selectize replaces it: the control's height.
          + 'select.shiny-input-select[multiple]:not(.selectized){height:32px;visibility:hidden;overflow:hidden}'
          'select.shiny-input-select:not([multiple]):not(.form-select):not(.selectized)'
          '{display:block;width:100%;height:30.36px;visibility:hidden}'
          # A slider's <input> before ion.rangeSlider draws it: the slider's height.
          'input.js-range-slider:not(.irs-hidden-input){display:block;box-sizing:content-box;height:40px;'
          'margin:3px 0 0;padding:0;border:0;visibility:hidden}'
          '</style>\n'
        + '<script>document.documentElement.classList.add("atlas-booting")</script>\n'
    )
    html = html.replace('</head>', head_extra + '</head>', 1)
    html = html.replace('</body>', BOOT_TAB_JS + '</body>', 1)
    # The TypeScript app: after pages.js etc. (deferred), before </body>.
    html = html.replace('</body>', '<script type="module" src="/src/main.ts"></script>\n</body>')
    (WEB / 'index.html').write_text(html)
    print(f'index.html: {len(html):,} bytes; assets: {len(refs)}')


if __name__ == '__main__':
    main()
