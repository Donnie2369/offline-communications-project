/* station.js: the ☰ menu button, as on the home station's site (6 Nov 2026).
   Wide screens: the menu shows; ☰ hides it.  Phones: the menu is hidden; ☰ opens it over the page.
   With no script the menu simply stays visible. */
(function () {
  var root = document.documentElement;
  root.className += ' st-js';
  function ready(fn) { if (document.readyState !== 'loading') fn(); else document.addEventListener('DOMContentLoaded', fn); }
  // Plain pages (/info/...): the menu and title come from the station (/forms/look/menu.json), so every page shows
  // the same menu, with only the parts this station has.  The links already in the page stay if that can't be read.
  function fillMenu() {
    var nav = document.querySelector('.st-menu[data-st-auto]');
    if (!nav || !window.fetch) return;
    fetch('/forms/look/menu.json', { cache: 'no-store' }).then(function (r) { return r.ok ? r.json() : null; }).then(function (d) {
      if (!d || !d.menu) return;
      var here = location.pathname, h2 = nav.querySelector('h2');
      nav.innerHTML = ''; if (h2) nav.appendChild(h2);
      var best = null;
      d.menu.forEach(function (it) {
        var a = document.createElement('a'); a.href = it.href; a.textContent = it.label; nav.appendChild(a);
        if (it.href !== '/' && here.indexOf(it.href) === 0 && (!best || it.href.length > best.getAttribute('href').length)) best = a;
      });
      if (best) best.setAttribute('aria-current', 'page');
      var t = document.querySelector('[data-st-title]'); if (t && d.title) t.textContent = d.title;
      // 24 Nov 2026: the station's logo in the badge's place, with the group's name (Manager > General > Website logo)
      var brand = document.querySelector('.st-brand');
      if (brand && (d.logo || d.org)) {
        var label = document.createElement('span'); label.textContent = d.org || 'Communication Center';
        var mark = brand.querySelector('svg');
        if (d.logo) {
          var img = document.createElement('img'); img.className = 'st-logo st-plate-' + (d.plate || 'light');
          img.src = d.logo; img.alt = ''; mark = img; brand.classList.add('st-brand-logo');
        }
        brand.innerHTML = ''; if (mark) brand.appendChild(mark); brand.appendChild(document.createTextNode(' ')); brand.appendChild(label);
      }
      // parts this station doesn't have (e.g. the Shelter news button on a station with no Shelter Feed)
      // Parts that are there and working (menu items, and e.g. the weather radio only while it plays): elements marked
      // data-st-needs="..." start hidden and are shown only when the station says so (nothing offered that won't work).
      var keys = {}; d.menu.forEach(function (it) { keys[it.key] = 1; });
      Object.keys(d.parts || {}).forEach(function (k) { if (d.parts[k]) keys[k] = 1; });
      Object.keys(keys).forEach(function (k) { root.classList.add('st-has-' + k); });
      Array.prototype.forEach.call(document.querySelectorAll('[data-st-needs]'), function (el) {
        el.hidden = !keys[el.getAttribute('data-st-needs')];
      });
    }).catch(function () {});
  }
  ready(fillMenu);
  ready(function () {
    var btn = document.querySelector('.st-toggle'), menu = document.querySelector('.st-menu');
    if (!btn || !menu) return;
    var narrow = window.matchMedia ? window.matchMedia('(max-width: 980px)') : { matches: false };
    function set(open) {
      root.classList.toggle('st-menu-open', open);
      root.classList.toggle('st-menu-closed', !open);
      btn.setAttribute('aria-expanded', open ? 'true' : 'false');
    }
    function reset() { set(!narrow.matches); }
    reset();
    if (narrow.addEventListener) narrow.addEventListener('change', reset); else if (narrow.addListener) narrow.addListener(reset);
    btn.addEventListener('click', function () { set(!root.classList.contains('st-menu-open')); });
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && narrow.matches) set(false); });
    document.addEventListener('click', function (e) {
      if (narrow.matches && root.classList.contains('st-menu-open') && !menu.contains(e.target) && !btn.contains(e.target)) set(false);
    });
  });
})();
