# scipy is 14 MB in the browser and only two pages use it (the Method page and
# the compare-two-analyses view), so the static site does not load it at
# startup. app.py starts loading it in the background as soon as a session
# opens (ensure_scipy); these stand-ins import scipy.stats on first use, by
# which time it is loaded. In normal Python they simply import it.
import sys

IN_PYODIDE = sys.platform == 'emscripten'


def scipy_loaded() -> bool:
    if not IN_PYODIDE:
        return True
    try:
        import scipy.stats  # noqa: F401
        return True
    except ImportError:
        return False


async def ensure_scipy() -> None:
    if not scipy_loaded():
        import pyodide_js
        await pyodide_js.loadPackage('scipy')


class _LazyDist:
    def __init__(self, name):
        self._name = name

    def __getattr__(self, attr):
        import scipy.stats
        return getattr(getattr(scipy.stats, self._name), attr)


nbinom = _LazyDist('nbinom')
poisson = _LazyDist('poisson')


def spearmanr(*args, **kwargs):
    import scipy.stats
    return scipy.stats.spearmanr(*args, **kwargs)
