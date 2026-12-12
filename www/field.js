// The field of points beside the landing page's heading and page links. The
// points and their places come from modules/landing_field.py, as JSON in the
// page.
//
// Each point is one (gene, cell type, condition) result, with its real
// median burst size b and burst frequency k. It twinkles as one cell would
// under the paper's model: bursts arrive at rate k per mRNA lifetime, each
// makes on average b mRNA, and the mRNA decays at rate 1. One lifetime is
// LIFETIME_S seconds on screen.
//
// A point's area is its mRNA count: each mRNA adds the same area, with no
// cap, so a burst of 20 mRNA swells a point by twice the area of a burst of
// 10. A burst is not instant here: its mRNA is made over a short on-period
// (BURST_S), so a point grows smoothly instead of jumping. The model's
// bursts are instantaneous; the on-period is for the eye only and changes
// neither the mean nor the burst size.
//
// On a wide screen the field fills the space right of the heading and page
// links, from just past the text to the window's edge, and from the top of
// the page down to just above the first row of findings boxes (so it runs
// past the block it sits in). The points' x places are fractions of that
// space, not of the window. On a narrow screen, where the text takes the
// whole width, the field fills the block, and every point is faint, behind
// the text.
//
// The loop runs only while the field is on screen. With reduced motion set,
// the field is drawn still. Hovering a point names it and gives its
// transcript count, which changes as the point bursts and decays.
(function () {
  function start() {
    const box = document.querySelector('.landing-field');
    const dataTag = document.getElementById('landing-field-data');
    if (!box || !dataTag) return;
    const block = box.parentElement;                      // .landing-top
    const intro = block.querySelector('.landing-intro');  // the heading and page links
    const boxes = document.querySelector('.landing .findings-row');  // the first findings boxes
    const data = JSON.parse(dataTag.textContent);
    // The settings come from field.toml ([display]), through
    // modules/landing_field.py. A missing one stops the field, naming it.
    const settings = new Proxy(data.settings, {
      get(target, name) {
        if (!(name in target)) throw new Error(`field.toml has no [display] ${String(name)}`);
        return target[name];
      },
    });
    const LIFETIME_S = settings.lifetime_s;        // seconds per mRNA lifetime
    const BURST_S = settings.burst_s;              // seconds over which a burst's mRNA is made
    const REST_RADIUS = settings.rest_radius;      // px: a point with no mRNA
    const AREA_PER_MRNA = settings.area_per_mrna;  // px^2 (as radius^2) that each mRNA adds
    const GLOW_MRNA = settings.glow_mrna;          // mRNA at which the halo and opacity are ~63% of full
    const HALO_PX = settings.halo_px;              // halo reach past a point with much mRNA
    const GAP_PX = settings.gap_px;                // the field starts this far right of the text
    const FADE_PX = settings.fade_px;              // and points fade in over this distance there
    const BOXES_GAP_PX = settings.boxes_gap_px;    // the field ends this far above the findings boxes
    const LEFT_DENSITY = settings.left_density;    // density at the left edge (1 at the right edge)
    const MIN_SCALE = settings.min_scale;          // point size where density is 0, as a fraction
    const MIN_FIELD_PX = settings.min_field_px;    // less room right of the text: points go behind it
    const NARROW_ALPHA = settings.narrow_alpha;    // opacity factor of points behind the text
    const MIN_HOVER_ALPHA = settings.min_hover_alpha;  // fainter points are not named
    const HOVER_PX = settings.hover_px;            // how near the pointer must be to name a point
    const canvas = box.querySelector('canvas');
    const tip = box.querySelector('.field-tip');
    const ctx = canvas.getContext('2d');
    const n = data.k.length;
    const rgb = data.colors.map(function (hex) {
      const value = parseInt(hex.slice(1), 16);
      return [(value >> 16) & 255, (value >> 8) & 255, value & 255].join(',');
    });
    const level = new Float64Array(n);     // mRNA in the cell
    const pending = new Float64Array(n);   // mRNA of bursts still being made
    const onRate = LIFETIME_S / BURST_S;   // per lifetime: pending mRNA is made at this rate

    // One step of the model for every point, dt in lifetimes: new bursts go
    // to `pending`, pending mRNA is made into `level`, and `level` decays.
    function step(dt) {
      const decay = Math.exp(-dt), made = 1 - Math.exp(-onRate * dt);
      for (let i = 0; i < n; i++) {
        // Poisson count of bursts in the step (Knuth; k * dt is small).
        let bursts = 0;
        for (let p = Math.random(), limit = Math.exp(-data.k[i] * dt); p > limit; p *= Math.random()) bursts++;
        for (let j = 0; j < bursts; j++) pending[i] += -Math.log(1 - Math.random()) * data.b[i];
        const release = pending[i] * made;
        pending[i] -= release;
        level[i] = level[i] * decay + release;
      }
    }
    for (let i = 0; i < 100; i++) step(0.1);  // start from the steady state (10 lifetimes)

    // `textRight` is the right edge of the heading and page links, in canvas
    // pixels. Each point's opacity factor is fixed by its place, so it is
    // worked out once per resize.
    let width = 0, height = 0, textRight = 0, wide = false;
    const visibility = new Float64Array(n);
    const scale = new Float64Array(n);
    const px = new Float64Array(n), py = new Float64Array(n);  // places in canvas pixels
    // The field is densest at the top right and thins out at full opacity
    // across its whole area, down and to the left: fewer points, and smaller
    // ones. Each point has a fixed rank in [0, 1) (a golden-ratio sequence, so
    // the kept points stay evenly spread); it shows while its rank is below
    // the local density.
    const rank = Float64Array.from({length: n}, (_, i) => (i * 0.6180339887498949) % 1);
    function resize() {
      const ratio = window.devicePixelRatio || 1;
      const blockRect = block.getBoundingClientRect();
      textRight = intro.getBoundingClientRect().right - blockRect.left;
      wide = blockRect.width - textRight >= MIN_FIELD_PX;
      // Wide: reach down to just above the findings boxes. Narrow: the block.
      const boxesTop = boxes ? boxes.getBoundingClientRect().top - blockRect.top : 0;
      const tall = wide && boxesTop - BOXES_GAP_PX > blockRect.height;
      box.style.bottom = tall ? 'auto' : '';
      box.style.height = tall ? (boxesTop - BOXES_GAP_PX) + 'px' : '';
      width = box.clientWidth; height = box.clientHeight;
      canvas.width = Math.round(width * ratio); canvas.height = Math.round(height * ratio);
      canvas.style.width = width + 'px'; canvas.style.height = height + 'px';
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
      const left = wide ? textRight + GAP_PX : 0;
      for (let i = 0; i < n; i++) {
        px[i] = left + data.x[i] * (width - left);
        py[i] = data.y[i] * height;
        // 0 at the field's left edge, rising smoothly to 1 FADE_PX further in.
        const t = Math.min(1, Math.max(0, (px[i] - left) / FADE_PX));
        // Density: falls linearly from the top (1) to the bottom (0), times a
        // linear fall from the right edge (1) to the left edge (LEFT_DENSITY).
        const density = Math.sqrt(1 - data.y[i]) * (LEFT_DENSITY + (1 - LEFT_DENSITY) * data.x[i]);
        const shown = rank[i] < density ? 1 : 0;
        visibility[i] = (wide ? t * t * (3 - 2 * t) : NARROW_ALPHA) * shown;
        scale[i] = MIN_SCALE + (1 - MIN_SCALE) * density;
      }
      draw();
    }

    let hovered = -1;
    const tipCount = tip.querySelector('.field-tip-count');
    function showCount() {
      const count = Math.round(level[hovered]);
      tipCount.textContent = `${count} ${count === 1 ? 'transcript' : 'transcripts'}`;
    }
    function draw() {
      ctx.clearRect(0, 0, width, height);
      for (let i = 0; i < n; i++) {
        const alpha = visibility[i];
        if (alpha < 0.01) continue;
        const x = px[i], y = py[i];
        const bright = 1 - Math.exp(-level[i] / GLOW_MRNA);
        const radius = scale[i] * Math.sqrt(REST_RADIUS * REST_RADIUS + AREA_PER_MRNA * level[i]);
        const color = rgb[data.cell_type[i]];
        // The halo shrinks and fades with the point, so it ends at the
        // point's own edge.
        if (bright > 0.03) {
          ctx.fillStyle = `rgba(${color},${(0.12 * bright * alpha).toFixed(3)})`;
          ctx.beginPath(); ctx.arc(x, y, radius + scale[i] * HALO_PX * bright, 0, 2 * Math.PI); ctx.fill();
        }
        ctx.fillStyle = `rgba(${color},${((0.22 + 0.5 * bright) * alpha).toFixed(3)})`;
        ctx.beginPath(); ctx.arc(x, y, radius, 0, 2 * Math.PI); ctx.fill();
      }
      if (hovered >= 0) {
        showCount();
        ctx.strokeStyle = 'rgba(31,31,31,0.45)'; ctx.lineWidth = 0.75;
        ctx.beginPath();
        ctx.arc(px[hovered], py[hovered], 5, 0, 2 * Math.PI);
        ctx.stroke();
      }
    }

    const still = window.matchMedia('(prefers-reduced-motion: reduce)');
    let running = false, last = 0;
    function frame(time) {
      if (!running) return;
      const dt = Math.min(0.1, (time - (last || time)) / 1000) / LIFETIME_S;
      last = time;
      step(dt); draw();
      requestAnimationFrame(frame);
    }
    function play(on) {
      if (on && !running && !still.matches) {
        running = true; last = 0; requestAnimationFrame(frame);
      } else if (!on) {
        running = false;
      }
    }
    // Stop when the field is scrolled away or another page is shown.
    new IntersectionObserver(function (entries) {
      play(entries[0].isIntersecting);
    }).observe(box);
    still.addEventListener('change', function () { play(!still.matches); draw(); });
    // The text's edge moves when fonts load or the window changes.
    const sizeObserver = new ResizeObserver(resize);
    sizeObserver.observe(block);
    sizeObserver.observe(intro);
    if (boxes) sizeObserver.observe(boxes);

    // Hover: on a wide screen, the nearest clearly visible point within
    // HOVER_PX names its gene, cell type and condition, and the transcripts
    // it holds now (draw() keeps the count current). It listens on the whole
    // page: below the block, the findings column lies over the field.
    function hide() {
      if (hovered < 0 && tip.hidden) return;
      tip.hidden = true; hovered = -1; if (!running) draw();
    }
    document.addEventListener('mousemove', function (event) {
      if (!wide) return hide();
      const rect = box.getBoundingClientRect();
      const mx = event.clientX - rect.left, my = event.clientY - rect.top;
      if (mx < 0 || my < 0 || mx > rect.width || my > rect.height) return hide();
      let best = -1, bestDistance = HOVER_PX * HOVER_PX;
      for (let i = 0; i < n; i++) {
        if (visibility[i] < MIN_HOVER_ALPHA) continue;
        const dx = px[i] - mx, dy = py[i] - my;
        const distance = dx * dx + dy * dy;
        if (distance < bestDistance) { best = i; bestDistance = distance; }
      }
      if (best < 0) return hide();
      hovered = best;
      tip.querySelector('.field-tip-gene').textContent = data.gene[best];
      tip.querySelector('.field-tip-where').textContent =
        `${data.cell_types[data.cell_type[best]]} · ${data.conditions[data.condition[best]]}`;
      showCount();
      tip.hidden = false;
      tip.style.left = Math.min(px[best] + 9, width - tip.offsetWidth - 4) + 'px';
      tip.style.top = (py[best] + 6) + 'px';
      if (!running) draw();
    }, {passive: true});
    document.addEventListener('mouseleave', hide);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', start);
  } else {
    start();
  }
})();
