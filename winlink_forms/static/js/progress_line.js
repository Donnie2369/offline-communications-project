/* One progress line for every download and copy (24 Nov 2026).  See progress_line.py and _progress_line.html.
   Every 5 seconds: "last activity N seconds ago" counts up, and after the quiet limit the line turns yellow
   ("No progress for N minutes").  Cards that refresh themselves call plUpdate(element, data). */
(function () {
  'use strict';

  function agoText(s) {
    s = Math.max(0, Math.floor(s));
    if (s < 60) return s + (s === 1 ? ' second ago' : ' seconds ago');
    var m = Math.floor(s / 60);
    if (m < 120) return m + (m === 1 ? ' minute ago' : ' minutes ago');
    return Math.floor(m / 60) + ' hours ago';
  }

  function quietText(s) {
    var m = Math.max(1, Math.floor(s / 60));
    if (m < 120) return 'No progress for ' + m + (m === 1 ? ' minute' : ' minutes');
    return 'No progress for ' + Math.floor(m / 60) + ' hours';
  }

  function tick(el) {
    var changed = parseFloat(el.getAttribute('data-pl-changed') || '0');
    var limit = parseFloat(el.getAttribute('data-pl-stall') || '300');
    if (!changed || el.getAttribute('data-pl-paused') === 'yes') return;
    var idle = Date.now() / 1000 - changed;
    var idleEl = el.querySelector('.pl-idle');
    if (idleEl) idleEl.textContent = 'last activity ' + agoText(idle);
    var stall = el.querySelector('.pl-stall');
    var bar = el.querySelector('.pl-bar');
    var stalled = idle >= limit && el.getAttribute('data-pl-finished') !== 'yes';
    if (stall) {
      stall.classList.toggle('d-none', !stalled);
      var t = stall.querySelector('.pl-stall-text');
      if (t && stalled) t.textContent = quietText(idle);
    }
    if (bar) {
      bar.classList.toggle('bg-warning', stalled);
      bar.classList.toggle('progress-bar-animated', !stalled);
    }
  }

  function tickAll() {
    var els = document.querySelectorAll('.pl-line');
    for (var i = 0; i < els.length; i++) tick(els[i]);
  }

  /* Update a line from a card's refresh: data is progress_line.public(p). */
  window.plUpdate = function (el, data) {
    if (!el || !data) return;
    el.setAttribute('data-pl-changed', String(Math.floor(data.changed_at || 0)));
    el.setAttribute('data-pl-stall', String(data.stall_after || 300));
    var bar = el.querySelector('.pl-bar');
    if (bar) {
      var pct = data.known_total ? data.percent : 100;
      bar.style.width = pct + '%';
      bar.textContent = data.known_total && data.percent >= 8 ? data.percent + '%' : '';
      bar.classList.toggle('progress-bar-striped', !data.known_total || !!data.stalled);
    }
    var pctEl = el.querySelector('.pl-percent');
    if (pctEl) pctEl.textContent = data.percent + '%';
    var num = el.querySelector('.pl-numbers');
    if (num) num.textContent = data.numbers || '';
    var step = el.querySelector('.pl-step');
    if (step) step.textContent = data.step || '';
    tick(el);
  };

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', tickAll);
  else tickAll();
  setInterval(tickAll, 5000);
})();
