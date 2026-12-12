# The landing page's summary of the paper's findings, as a flow: what shapes
# cell-to-cell variability, which genes vary, and how disease changes it.
#
# Each sentence restates a Results finding of manuscript/main.tex; keep them
# in step with the paper. The sentences are in site.toml ([findings]). The disease row says "changes in", not "affects":
# the paper measures how variability differs in disease, not what it causes.
# HTML, not SVG, so the text wraps on any screen.

import numpy as np
from shiny import ui

from .data import ct_colors
from .site import text

SHAPES = [(box['title'], box['text']) for box in text('findings.shapes')]
DISEASE = [(box['title'], box['text']) for box in text('findings.disease')]
HEADING, CORE_HEADING, CORE, NOTE = (text(f'findings.{key}') for key in ('heading', 'core_heading', 'core', 'note'))
SHAPES_ARROW, DISEASE_ARROW = text('findings.shapes_arrow'), text('findings.disease_arrow')

CELL_COLOR = ct_colors['Memory CD4 T cell']  # the pink of Figure 1
_CELL_SHADES_SEED = 4   # the same row of cells on every start
_N_CELLS = 14


def shade_color(t: float) -> str:
    """The palette pink at strength t (0 white, 1 full), clipped to [0.06, 1]."""
    t = float(np.clip(t, 0.06, 1))
    rgb = [int(CELL_COLOR[i:i + 2], 16) for i in (1, 3, 5)]
    return '#' + ''.join(f'{round(255 + t * (c - 255)):02x}' for c in rgb)


def _cells_svg() -> str:
    """A row of cells shaded by one gene: most pale, a few bright."""
    rng = np.random.default_rng(_CELL_SHADES_SEED)
    shades = np.sort(rng.gamma(0.8, 0.5, _N_CELLS))[rng.permutation(_N_CELLS)]
    circles = ''.join(
        f'<circle cx="{14 + i * 30}" cy="16" r="11" fill="{shade_color(t)}" stroke="{CELL_COLOR}"/>'
        for i, t in enumerate(shades)
    )
    return (f'<svg class="findings-cells" viewBox="0 0 {28 + (_N_CELLS - 1) * 30} 32" '
            f'aria-hidden="true">{circles}</svg>')


def _box(title: str, text: str) -> ui.Tag:
    return ui.div(ui.tags.h3(title), ui.tags.p(text), class_='findings-box')


# The connectors between the rows: curves drawn in an SVG whose x runs 0 to
# 100 across the column (stretched to its width; strokes keep their width)
# and whose y is in pixels. The arrowheads are HTML, so they do not stretch.
# The x of each box's centre is close to its grid column's centre; the
# grid's fixed gap moves it by well under 1%.
_FLOW_HEIGHT = 64          # px
_HEAD_HEIGHT = 10          # px; the curves end where the arrowhead starts
_THREE_CENTRES = (16.2, 50, 83.8)
_TWO_CENTRES = (24.6, 75.4)


def _flow(label: str, paths: list[str], heads: tuple, kind: str) -> ui.Tag:
    svg = (f'<svg viewBox="0 0 100 {_FLOW_HEIGHT}" preserveAspectRatio="none" aria-hidden="true">'
           + ''.join(f'<path d="{d}"/>' for d in paths) + '</svg>')
    return ui.div(
        ui.HTML(svg),
        *[ui.tags.span(class_='flow-head', style=f'left: {x}%') for x in heads],
        ui.tags.span(label, class_='flow-label'),
        class_=f'findings-flow findings-flow-{kind}',
    )


def _merge(label: str) -> ui.Tag:
    """Three curves, one from each box above, joining in one arrow."""
    end = _FLOW_HEIGHT - _HEAD_HEIGHT
    paths = [f'M{x} 0 C{x} 34, 50 22, 50 {end}' for x in _THREE_CENTRES]
    return _flow(label, paths, (50,), 'merge')


def _split(label: str) -> ui.Tag:
    """One stem from the box above, splitting in two arrows."""
    end = _FLOW_HEIGHT - _HEAD_HEIGHT
    paths = ['M50 0 L50 12'] + [f'M50 12 C50 34, {x} 26, {x} {end}' for x in _TWO_CENTRES]
    return _flow(label, paths, _TWO_CENTRES, 'split')


def findings_ui() -> ui.Tag:
    return ui.tags.section(
        ui.tags.h2(HEADING, class_='section-title'),
        ui.div(*[_box(t, x) for t, x in SHAPES], class_='findings-row findings-row-3'),
        _merge(SHAPES_ARROW),
        ui.div(
            ui.HTML(_cells_svg()),
            ui.tags.h3(CORE_HEADING),
            ui.tags.p(CORE),
            class_='findings-core',
        ),
        _split(DISEASE_ARROW),
        ui.div(*[_box(t, x) for t, x in DISEASE], class_='findings-row findings-row-2'),
        ui.tags.p(NOTE, class_='section-note'),
        class_='landing-section',
    )
