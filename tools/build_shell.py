"""Regenerate shell/: a static snapshot of the Home page, taken from the running
server app (default http://127.0.0.1:8010/). The snapshot is shown over the
Shinylive app while it loads (see postprocess_export.py). Run it again when the
Home page changes.

    python tools/build_shell.py [http://127.0.0.1:8010]
"""
import re
import sys
import urllib.request
from pathlib import Path

base = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8010").rstrip("/")
out = Path(__file__).resolve().parent.parent / "shell"


def get(path):
    with urllib.request.urlopen(f"{base}/{path}") as r:
        return r.read()


html = get("").decode()

# Keep only the Home pane: drop the other tab panes (they are server-rendered
# forms, useless without Shiny).
start = html.index('<div class="tab-pane active"')
m = re.search(r'\n\s*<div class="tab-pane [^"]*"[^>]*data-value="Look up a gene"', html)
tail = re.search(r"\n\s*</div>\s*\n\s*</div>\s*\n\s*</body>", html)
html = html[: m.start()] + html[tail.start():]

# Drop everything that talks to Shiny or Plotly, and scripts the Home page does not use.
html = re.sub(r'\s*<link[^>]*busy-indicators.css[^>]*>', "", html)
drop_src = ("requirejs", "jquery", "shiny", "bslib-components", "ionrangeslider",
            "strftime", "bootstrap-datepicker", "selectize", "plotly", "pages.js",
            "auto_markers.js")
html = re.sub(r'\s*<script[^>]*type="application/html-dependencies">.*?</script>', "", html, flags=re.S)
html = re.sub(
    r'\s*<script[^>]*\bsrc="([^"]*)"[^>]*>\s*</script>',
    lambda m: "" if any(s in m.group(1) for s in drop_src) else m.group(0),
    html,
)
html = re.sub(r"\s*<script>[^<]*(shinyBusy|__SHINY_DEV_MODE__|datepicker|ATLAS_PAGES)[^<]*</script>", "", html)
html = re.sub(r'\s*<style id="(fade|spinner)-options-\d+">.*?</style>', "", html, flags=re.S)
html = re.sub(r"\s*<script data-bslib[^>]*>.*?</script>", "", html, flags=re.S)
html = html.replace('class="bslib-page-fill', 'class="bslib-page-fill')

# Local assets: download and make the references plain relative paths.
assets = sorted(set(re.findall(r'(?:src|href)="((?:lib/|style\.css|field\.js)[^"#]*)"', html)))
for a in assets:
    rel = a.split("?")[0]
    dest = out / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(get(a))
# The Bootstrap theme @imports Open Sans (font.css plus many font files). The
# page's own fonts come from Google Fonts, so drop the import.
bs = out / "lib/bootstrap-5.3.1/bootstrap.min.css"
bs.write_text(bs.read_text().replace('@import url("font.css");', ""))
# Strip cache-busting queries (the files are copied as they are).
html = re.sub(r'((?:src|href)="[^"?]*)\?v=[0-9a-f]+"', r'\1"', html)

# Shell behaviour: a click on a navbar or page link tells the parent page which
# page was asked for; nothing else happens here.
shim = """
    <script>
      document.addEventListener('click', function (e) {
        var a = e.target.closest('a');
        if (!a) return;
        var hash = null;
        if (a.dataset.value !== undefined && a.closest('#main_nav')) {
          var slugs = %s;
          hash = '#/' + (slugs[a.dataset.value] || '');
        } else if ((a.getAttribute('href') || '').indexOf('#/') === 0) {
          hash = a.getAttribute('href');
        } else if (a.classList.contains('brand-link')) {
          hash = '#/';
        }
        if (hash === null) return;
        e.preventDefault();
        e.stopPropagation();
        parent.postMessage({ type: 'shell-nav', hash: hash }, '*');
      }, true);
    </script>
"""
pages = re.search(r"window\.ATLAS_PAGES = (\{.*?\});", get("").decode()).group(1)
html = html.replace("</body>", shim % pages + "  </body>")
(out / "index.html").write_text(html)
print("wrote", out / "index.html", len(html), "bytes;", len(assets), "assets")
