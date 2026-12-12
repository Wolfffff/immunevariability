# Render a plotly figure as plain HTML in a shiny `ui.output_ui`.
#
# This replaces shinywidgets. With plotly 6, every FigureWidget carries its own
# 5 MB JavaScript bundle (plotly/package_data/widgetbundle.js), and
# render_widget builds a new widget on each render, so every page load and
# every filter change sent ~5 MB over the websocket, on top of the 3.9 MB
# shinywidgets bundle and a 2.6 s import. Here the page loads plotly.js once
# (PLOTLY_JS_URL, cached by the browser) and each render sends only the
# figure's JSON.

import json
from uuid import uuid4

import plotly.graph_objects as go
from plotly.offline import get_plotlyjs_version
from shiny import ui

# The plotly.js release that this plotly.py version was built against.
PLOTLY_JS_URL = f'https://cdn.plot.ly/plotly-{get_plotlyjs_version()}.min.js'

# Only the plots with many points (the volcano and the burst kinetics
# scatters) zoom: a drag zooms to a box and the mouse wheel zooms in place.
# Those pages fill the window, so the wheel has no page to scroll. Every
# other plot is fixed, so the wheel scrolls the page and a drag does
# nothing. Downloads are SVG, so a saved plot is vector like the
# manuscript's figures.
_DOWNLOAD = {'format': 'svg', 'filename': 'variability_atlas_plot'}
_ZOOM_CONFIG = json.dumps({
    'responsive': True,
    'displaylogo': False,
    'scrollZoom': True,
    'modeBarButtons': [['zoom2d', 'pan2d', 'resetScale2d', 'toImage']],
    'toImageButtonOptions': _DOWNLOAD,
})
_FIXED_CONFIG = json.dumps({
    'responsive': True,
    'displaylogo': False,
    'modeBarButtons': [['toImage']],
    'toImageButtonOptions': _DOWNLOAD,
})


# A plot with a fixed aspect (scaleanchor plus constrain='domain', as on the
# burst tabs) can be narrower than its panel, and plotly.js centres it. The legend
# and colorbar sit at a fixed place right of the full panel, so a wide panel
# left them far from the plot. After each draw (and each resize), this moves
# them to LEGEND_GAP right of the plot area's right edge. Plots with no
# scaleanchor are left alone. The guard stops the
# relayout from calling itself again when nothing changes.
LEGEND_GAP = 0.02
_FOLLOW_PLOT_JS = (
    'function (gd) {'
    ' function place() {'
    '  var full = gd._fullLayout;'
    '  if (!full.xaxis || !full.yaxis || !full.yaxis.scaleanchor) { return; }'
    f'  var x = full.xaxis.domain[1] + {LEGEND_GAP};'
    '  if (full.legend && Math.abs(full.legend.x - x) > 0.002) {'
    '   Plotly.relayout(gd, {\'legend.x\': x});'
    '  }'
    '  gd.data.forEach(function (trace, i) {'
    '   var bar = trace.marker && trace.marker.showscale && (trace.marker.colorbar || {});'
    '   if (bar && Math.abs((bar.x === undefined ? 1.02 : bar.x) - x) > 0.002) {'
    '    Plotly.restyle(gd, {\'marker.colorbar.x\': x}, [i]);'
    '   }'
    '  });'
    ' }'
    ' gd.on(\'plotly_afterplot\', place); place(); return gd;'
    '}'
)


# Plots whose layout.meta carries a size and opacity rule (the burst kinetics
# scatters) apply it again to the points in view after a zoom
# (www/auto_markers.js, loaded deferred by app.py).
_AUTO_MARKERS_JS = ('.then(function (gd) {'
                    ' return window.atlasAutoMarkers ? window.atlasAutoMarkers(gd) : gd; })')


def plotly_script_tag() -> ui.Tag:
    """The plotly.js <script> for the page head.

    It loads async, so the page draws before the 4.8 MB library arrives. Until
    then each plot shows the 'Loading plot…' text from style.css.
    """
    return ui.tags.script(src=PLOTLY_JS_URL, async_='async')


def plotly_ui(fig: go.Figure, click_input: str | None = None, zoom: bool = False) -> ui.Tag:
    """Return a fill-height div that draws `fig` with plotly.js.

    Shiny runs inline <script> tags in render.ui output. The script waits for
    window.Plotly, because the async library can arrive after the first plot.

    With `click_input`, a click on a point sets the shiny input of that name
    to the point's `customdata`, or to its first element when customdata is a
    row (input.<click_input>() in the server). Points with no customdata send
    nothing.

    With `zoom`, the plot zooms by box and by mouse wheel; without it, its
    axes are fixed.
    """
    if not zoom:
        fig.update_xaxes(fixedrange=True)
        fig.update_yaxes(fixedrange=True)
        fig.update_layout(dragmode=False)
    div_id = f'plot-{uuid4().hex}'
    # '</' inside a string in the JSON would end the <script> element early.
    figure_json = fig.to_json().replace('</', '<\\/')
    on_click = ''
    if click_input:
        on_click = (
            ".then(function (gd) { gd.on('plotly_click', function (event) {"
            ' var point = event.points[0];'
            ' var value = point && point.customdata;'
            ' if (Array.isArray(value)) { value = value[0]; }'
            ' if (value !== undefined && value !== null) {'
            f"  Shiny.setInputValue('{click_input}', value, {{priority: 'event'}});"
            ' } }); })'
        )
    script = (
        '(function draw() {'
        ' if (!window.Plotly) { setTimeout(draw, 50); return; }'
        f' var fig = {figure_json};'
        f" Plotly.newPlot('{div_id}', fig.data, fig.layout, {_ZOOM_CONFIG if zoom else _FIXED_CONFIG})"
        f'.then({_FOLLOW_PLOT_JS}){_AUTO_MARKERS_JS}{on_click};'
        '})();'
    )
    # A figure with a set height keeps it; any other fills its container.
    style = None
    if fig.layout.height:
        style = f'height: {fig.layout.height}px; min-height: 0; flex: none;'
    return ui.div(
        ui.div(id=div_id, class_='plotly-graph'),
        ui.tags.script(ui.HTML(script)),
        class_='plotly-output html-fill-item',
        style=style,
    )
