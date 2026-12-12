# The app's own words, read from site.toml so they can be edited without
# touching code: the heading, the pages' names and descriptions, the landing
# page's prose, the text of the method and Datasets pages, and the captions
# and messages around the plots. Words inside plots (axis titles, legends,
# hover text) and the sidebars' control labels stay in the code, beside the
# data they name.
#
# Every module reads its entries when it is imported, so a missing entry
# stops the app at start, naming the entry, rather than showing a blank.

import tomllib
from pathlib import Path

_SITE_PATH = Path(__file__).parent.parent / 'site.toml'

with open(_SITE_PATH, 'rb') as _f:
    _RAW = tomllib.load(_f)


def _one_line(value):
    """Each text is one paragraph: the file's line breaks and indents go."""
    if isinstance(value, str):
        return ' '.join(value.split())
    if isinstance(value, list):
        return [_one_line(item) for item in value]
    if isinstance(value, dict):
        return {key: _one_line(item) for key, item in value.items()}
    return value


_TEXT = _one_line(_RAW)


def text(key: str):
    """The entry at a dotted key, such as 'method.plot_trace'. Texts with
    {placeholders} are filled in by the caller with str.format."""
    value = _TEXT
    for part in key.split('.'):
        if not isinstance(value, dict) or part not in value:
            raise KeyError(f'site.toml has no entry {key!r}')
        value = value[part]
    return value


SITE: dict[str, str] = {key: text(key) for key in ('title', 'subtitle', 'lede', 'paper_url', 'paper_link')}
if not SITE['title']:
    raise ValueError('site.toml: title is empty')
