// The burst kinetics plots (modules/plot_tab1.py) size and fade their points
// by how many are drawn: large and opaque when few, small and faint when many.
// After a zoom or pan, this applies the same rule to the points inside the
// new view, so a zoomed-in region gets the points a plot of that few would.
// The figure carries the rule's constants in layout.meta.auto_markers, and
// each data trace's meta says what it holds: 'points', 'background' (the
// points behind highlighted genes) or 'highlight'. Other plots carry no rule
// and are left alone.
(function () {
  // One update per zoom gesture: a mouse wheel fires a relayout per tick, so
  // wait until the view has been still this long.
  const SETTLE_MS = 300;

  function clip(value, low, high) {
    return Math.min(high, Math.max(low, value));
  }

  // The same functions as point_size_for and point_opacity in plot_tab1.py.
  function sizeFor(rule, n) {
    if (n <= rule.full_at) return rule.size_max;
    return clip(rule.size_max * Math.pow(rule.full_at / n, 0.25), rule.size_min, rule.size_max);
  }

  function opacityFor(rule, n) {
    if (n <= rule.full_at) return rule.opacity_max;
    return clip(rule.opacity_max * Math.sqrt(rule.full_at / n), rule.opacity_min, rule.opacity_max);
  }

  // An axis's range in data units: plotly gives a log axis's range in log10.
  function bounds(axis) {
    const range = axis.range.map(Number);
    const ends = axis.type === 'log' ? range.map(r => Math.pow(10, r)) : range;
    return [Math.min(ends[0], ends[1]), Math.max(ends[0], ends[1])];
  }

  function update(gd) {
    const rule = gd.layout.meta && gd.layout.meta.auto_markers;
    const full = gd._fullLayout;
    if (!rule || !full || !full.xaxis || !full.yaxis) return;
    const [x0, x1] = bounds(full.xaxis);
    const [y0, y1] = bounds(full.yaxis);
    // The decoded arrays are in _fullData; gd.data can still hold the
    // base64 form the server sent.
    const traces = gd._fullData.filter(t => t.meta && t.visible === true);
    let n = 0;
    traces.forEach(t => {
      const xs = t.x, ys = t.y;
      for (let i = 0; i < xs.length; i++) {
        const x = xs[i], y = ys[i];
        if (x >= x0 && x <= x1 && y >= y0 && y <= y1) n++;
      }
    });
    const size = sizeFor(rule, n);
    const alpha = opacityFor(rule, n);
    const indices = [], sizes = [], opacities = [];
    traces.forEach(t => {
      let traceSize = size, traceAlpha = alpha;
      if (t.meta === 'background') {
        traceAlpha = Math.max(alpha * rule.background_fraction, rule.background_min);
      } else if (t.meta === 'highlight') {
        traceSize = size * rule.highlight_factor;
        traceAlpha = rule.opacity_max;
      }
      // Skip a redraw of every point when nothing would change.
      if (Math.abs(t.marker.size - traceSize) < 0.01 && Math.abs(t.marker.opacity - traceAlpha) < 0.005) return;
      indices.push(t.index);
      sizes.push(traceSize);
      opacities.push(traceAlpha);
    });
    if (indices.length) {
      Plotly.restyle(gd, {'marker.size': sizes, 'marker.opacity': opacities}, indices);
    }
  }

  window.atlasAutoMarkers = function (gd) {
    if (!(gd.layout.meta && gd.layout.meta.auto_markers)) return gd;
    let timer = null;
    gd.on('plotly_relayout', function (event) {
      // Only a change of view; the legend placement also relayouts.
      if (!Object.keys(event || {}).some(key => /^[xy]axis\.(range|autorange)/.test(key))) return;
      clearTimeout(timer);
      timer = setTimeout(() => update(gd), SETTLE_MS);
    });
    // A redraw keeps the reader's zoom (uirevision) but arrives with sizes
    // for all points, so check the view once at the start too.
    update(gd);
    return gd;
  };
})();
