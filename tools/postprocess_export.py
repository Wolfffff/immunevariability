"""Post-process a `shinylive export` so the site shows the Home page at once.

    python tools/postprocess_export.py docs

Shinylive needs ~20 s to start Python in the browser, during which docs/index.html
is blank. This copies shell/ (a static snapshot of the Home page, made by
tools/build_shell.py) into <docs>/shell/ and patches <docs>/index.html to show it
in a full-page overlay until the app has drawn its navbar. Safe to run twice.
"""
import re
import shutil
import sys
import tomllib
from pathlib import Path

root = Path(__file__).resolve().parent.parent
docs = Path(sys.argv[1] if len(sys.argv) > 1 else "docs").resolve()

title = tomllib.loads((root / "static_app" / "site.toml").read_text()).get("title", "")

shutil.copytree(root / "shell", docs / "shell", dirs_exist_ok=True)

OVERLAY = """<!-- shell-overlay:start -->
    <style>
      #shell-overlay { position: fixed; inset: 0; z-index: 2147483647; background: #f1f2f4;
        opacity: 1; transition: opacity .3s ease; }
      #shell-overlay.done { opacity: 0; pointer-events: none; }
      #shell-overlay iframe { position: absolute; inset: 0; width: 100%; height: 100%; border: 0; }
      #shell-pill { position: fixed; right: 16px; bottom: 16px; padding: 6px 14px; border-radius: 999px;
        background: #14171c; color: #fff; font: 600 13px/1.4 system-ui, sans-serif; opacity: .85;
        box-shadow: 0 2px 8px rgba(0,0,0,.25); transition: all .2s ease; pointer-events: none; }
      #shell-pill.wanted { opacity: 1; font-size: 15px; padding: 10px 20px; background: #cc5010; }
    </style>
    <!-- shell-overlay:end -->"""

BODY = """<!-- shell-overlay:start -->
    <div id="shell-overlay">
      <iframe src="shell/index.html" title="PBMC Single-Cell Variability"></iframe>
      <div id="shell-pill" role="status">Loading the interactive app&hellip;</div>
    </div>
    <script>
      (function () {
        var overlay = document.getElementById('shell-overlay');
        var pill = document.getElementById('shell-pill');
        var pending = null;
        // A click on a link in the snapshot: remember the page, tell the visitor.
        window.addEventListener('message', function (e) {
          if (!e.data || e.data.type !== 'shell-nav') return;
          pending = e.data.hash;
          pill.textContent = 'Opening the app\\u2026 one moment';
          pill.className = 'wanted';
        });
        function ready() {
          var f = document.querySelector('#root iframe');
          try { return f && f.contentDocument && f.contentDocument.querySelector('.navbar') ? f : null; }
          catch (err) { return null; }
        }
        var timer = setInterval(function () {
          var f = ready();
          if (!f) return;
          clearInterval(timer);
          var hash = pending || (location.hash.length > 1 ? location.hash : null);
          if (hash) f.contentWindow.location.hash = hash;
          overlay.className = 'done';
          setTimeout(function () { overlay.remove(); }, 400);
        }, 200);
      })();
    </script>
    <!-- shell-overlay:end -->"""

marked = re.compile(r"[ \t]*<!-- shell-overlay:start -->.*?<!-- shell-overlay:end -->\n?", re.S)
page = docs / "index.html"
html = marked.sub("", page.read_text())
if title:
    html = re.sub(r"<title>.*?</title>", f"<title>{title}</title>", html, count=1, flags=re.S)
html = html.replace("</head>", f"    {OVERLAY}\n  </head>", 1)
# After #root, so the overlay paints over it.
html = re.sub(r'(<div[^>]*id="root"[^>]*></div>)', lambda m: m.group(1) + f"\n    {BODY}", html, count=1)
page.write_text(html)
print(f"patched {page} (title {title!r})")
