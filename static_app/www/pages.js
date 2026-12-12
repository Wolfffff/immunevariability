// Gives each page of the navbar its own URL (#/<slug>), so a page can be
// linked and bookmarked, and the browser's back and forward buttons move
// between pages. The pages stay in one Shiny session, so a click on a point in
// one page can still open a gene in another.
//
// window.ATLAS_PAGES maps each navbar value to its slug; app.py writes it.
// The landing page's slug is ''.
(function () {
  const slugs = window.ATLAS_PAGES;
  const siteTitle = window.ATLAS_TITLE;
  const values = {};
  for (const [value, slug] of Object.entries(slugs)) values[slug] = value;

  function currentSlug() {
    return decodeURIComponent(location.hash.replace(/^#\/?/, ''));
  }

  function navLink(value) {
    return document.querySelector(`#main_nav a[data-value="${CSS.escape(value)}"]`);
  }

  function setTitle(value) {
    document.title = slugs[value] ? `${value} – ${siteTitle}` : siteTitle;
  }

  // Shows the page named in the URL. An unknown slug shows the landing page.
  function showFromUrl() {
    const value = values[currentSlug()] ?? values[''];
    const link = navLink(value);
    if (!link) return;
    if (link.classList.contains('active')) {
      setTitle(value);
      return;
    }
    bootstrap.Tab.getOrCreateInstance(link).show();
  }

  // A page change from the navbar, a link or the server (a plot click that
  // opens another page) records a history entry, unless the URL already names
  // the page (a back or forward step, or a link to #/<slug>).
  document.addEventListener('shown.bs.tab', function (event) {
    if (!event.target.closest('#main_nav')) return;
    const value = event.target.getAttribute('data-value');
    if (!(value in slugs)) return;
    const hash = `#/${slugs[value]}`;
    if (location.hash !== hash && !(hash === '#/' && location.hash === '')) {
      history.pushState(null, '', hash);
    }
    setTitle(value);
    // The landing page scrolls inside its own panel, not the window.
    window.scrollTo(0, 0);
    const pane = document.querySelector('.tab-pane.active[data-value="Home"]');
    if (pane) pane.scrollTop = 0;
  });

  window.addEventListener('hashchange', showFromUrl);
  // Shiny builds the navbar before this runs only once the DOM is ready.
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', showFromUrl);
  } else {
    showFromUrl();
  }
})();
