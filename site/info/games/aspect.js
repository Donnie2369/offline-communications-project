/* Older iPads and iPhones (iOS 14 and before) ignore the CSS "aspect-ratio" rule the games use for
   cards, cells and boards, so those shrink to almost nothing ("cards too small", the owner 2026-10-18).
   On such a browser this sets each one's height from its width instead; elsewhere it does nothing.
   kjAspect([['.card', 7 / 5], ['.cell', 1]]): height = width x ratio. */
(function () {
  'use strict';
  var supported = !!(window.CSS && CSS.supports && CSS.supports('aspect-ratio', '1 / 1'));
  window.kjAspect = function (rules) {
    if (supported) return;
    var queued = false;
    function fit() {
      queued = false;
      for (var r = 0; r < rules.length; r++) {
        var els = document.querySelectorAll(rules[r][0]);
        for (var i = 0; i < els.length; i++) {
          var w = els[i].offsetWidth;
          if (w) els[i].style.height = Math.round(w * rules[r][1]) + 'px';
        }
      }
    }
    function later() {
      if (queued) return;
      queued = true;
      (window.requestAnimationFrame || function (f) { setTimeout(f, 16); })(fit);
    }
    if (window.MutationObserver) new MutationObserver(later).observe(document.body, {childList: true, subtree: true});
    window.addEventListener('resize', later);
    window.addEventListener('orientationchange', later);
    later();
  };
})();
