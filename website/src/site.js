// hamradiocomms.org (6 Nov 2026): the phone menu, and the draft's look chooser (blue or patriotic).
(function () {
  'use strict';
  var root = document.documentElement;
  var theme = 'blue';
  try { theme = new URLSearchParams(location.search).get('theme') || localStorage.getItem('theme') || 'blue'; } catch (e) {}
  if (theme !== 'patriotic') theme = 'blue';
  root.setAttribute('data-look', theme);
  document.addEventListener('DOMContentLoaded', function () {
    var btn = document.querySelector('.menu-btn'), nav = document.querySelector('nav.main');
    if (btn && nav) btn.addEventListener('click', function () {
      var open = nav.classList.toggle('open');
      btn.setAttribute('aria-expanded', open ? 'true' : 'false');
    });
    document.querySelectorAll('.themes button').forEach(function (b) {
      b.setAttribute('aria-pressed', b.dataset.theme === theme ? 'true' : 'false');
      b.addEventListener('click', function () {
        theme = b.dataset.theme;
        root.setAttribute('data-look', theme);
        try { localStorage.setItem('theme', theme); } catch (e) {}
        document.querySelectorAll('.themes button').forEach(function (x) { x.setAttribute('aria-pressed', x === b ? 'true' : 'false'); });
      });
    });
  });
})();
