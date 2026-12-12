# The landing page and the list of pages. Each page has a URL of its own
# (#/<slug>, handled by www/pages.js), so a page can be linked, bookmarked and
# reached with the browser's back button.
#
# The landing page is the app's heading and one link per page, each saying
# what a reader can do there, beside a field of real results that twinkle by
# their own burst size and frequency (modules/landing_field.py, www/field.js).
# DESIGN.md (Anti-patterns) lists what was tried here and removed.

from shiny import ui

from .data import all_cell_types, ct_colors
from .findings import findings_ui
from .landing_field import FIELD_JSON
from .site import SITE, text
from .ui_helpers import ALL_DATASETS, TAB_NAMES

HOME = 'Home'

# Navbar order and URL slug. What a reader can do on each page is in
# site.toml ([pages]).
PAGES = [('gs', 'gene'), ('res', 'analysis'), ('tab3', 'compare'), ('tab2', 'kinetics-sample'),
         ('tab1', 'kinetics-gene'), ('data', 'datasets'), ('method', 'method')]
# Navbar value → URL slug; read by www/pages.js. The landing page is '#/'.
PAGE_SLUGS = {HOME: '', **{TAB_NAMES[key]: slug for key, slug in PAGES}}
PAGE_TEXT = {key: text(f'pages.{key}.description').format(n_datasets=len(ALL_DATASETS))
             for key, _ in PAGES}



def _page_link(key: str) -> ui.Tag:
    return ui.tags.a(
        ui.tags.span(TAB_NAMES[key], class_='page-link-title'),
        ui.tags.span(PAGE_TEXT[key], class_='page-link-text'),
        href=f'#/{PAGE_SLUGS[TAB_NAMES[key]]}',
        class_='page-link',
    )


def landing_ui() -> ui.Tag:
    # The one button on the landing page: the paper, in a new tab.
    paper = (ui.tags.p(ui.tags.a(ui.tags.span(SITE['paper_link']),
                                 ui.tags.span('\u2192', class_='paper-button-arrow', aria_hidden='true'),
                                 href=SITE['paper_url'], target='_blank', rel='noopener',
                                 class_='paper-button'),
                       class_='landing-paper')
             if SITE['paper_url'] else None)
    # The first screen: the heading and the page links on the left, and right
    # of them a field of real results that twinkle by their own b and k
    # (modules/landing_field.py, www/field.js), fading out near the text.
    field = ui.div(
        ui.tags.canvas(aria_hidden='true'),
        ui.div(ui.tags.span(class_='field-tip-gene'), ' ', ui.tags.span(class_='field-tip-where'),
               ' · ', ui.tags.span(class_='field-tip-count'), class_='field-tip', hidden=True),
        ui.tags.script(ui.HTML(FIELD_JSON.replace('</', '<\\/')), type='application/json',
                       id='landing-field-data'),
        class_='landing-field',
    )
    intro = ui.div(
        ui.tags.header(
            ui.tags.h1(SITE['title'], class_='landing-title'),
            ui.tags.p(SITE['subtitle'], class_='landing-subtitle') if SITE['subtitle'] else None,
            ui.tags.p(SITE['lede'], class_='landing-lede'),
            paper,
            class_='landing-head',
        ),
        ui.tags.nav(*[_page_link(key) for key, _ in PAGES], class_='page-links',
                    aria_label='Pages'),
        class_='landing-intro',
    )
    return ui.div(ui.div(field, intro, class_='landing-top'),
                  ui.div(findings_ui(), class_='landing'), class_='landing-page')


def palette_stripe() -> ui.Tag:
    """The navbar's bottom border: the cell type palette as hard-edged bands,
    in palette.csv order. A <style> rule, since the colors come from the data."""
    n = len(all_cell_types)
    stops = ', '.join(f'{ct_colors[ct]} {100 * i / n:.3f}% {100 * (i + 1) / n:.3f}%'
                      for i, ct in enumerate(all_cell_types))
    return ui.tags.style(f'.navbar {{ border-bottom: 6px solid transparent !important; '
                         f'border-image: linear-gradient(to right, {stops}) 1; }}')
