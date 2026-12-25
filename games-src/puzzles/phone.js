/* Phone and tablet controls for the puzzle collection (2026-10-25). Plain ES5.
   The puzzles were written for a mouse. This adds:
   - touch: tap = click, drag = drag, press and hold (or the "Tap = right-click" switch) = right-click;
   - a number pad (Solo, Keen, ...) that sends key presses;
   - fitting the puzzle to the screen width, and again when the phone turns or the size menu changes. */
(function () {
  'use strict';
  var canvas, rightMode = false, resize = null;

  function fit() {
    try {
      if (!resize) resize = Module.cwrap('resize_puzzle', 'void', ['number', 'number']);
      var box = document.querySelector('.board');
      var w = Math.max(200, Math.min(box.clientWidth - 4, 900));
      var h = Math.max(240, Math.min(window.innerHeight - 140, Math.round(w * 1.3)));
      resize(w, h);
    } catch (e) { /* the puzzle keeps its own size */ }
  }

  function ev(t, button) {
    return {pageX: t.pageX, pageY: t.pageY, button: button, preventDefault: function () {}};
  }

  function touch() {
    var start = null, down = false, btn = 0, hold = null;
    function press() { down = true; canvas.onmousedown(ev(start, btn)); }
    canvas.addEventListener('touchstart', function (e) {
      if (e.touches.length > 1) return;               // two fingers: let the page zoom
      e.preventDefault();
      var t = e.touches[0];
      start = {pageX: t.pageX, pageY: t.pageY}; down = false; btn = rightMode ? 2 : 0;
      clearTimeout(hold);
      hold = setTimeout(function () {                 // press and hold = the other button
        if (!down) { btn = rightMode ? 0 : 2; press(); if (navigator.vibrate) { try { navigator.vibrate(15); } catch (x) {} } }
      }, 450);
    }, {passive: false});
    canvas.addEventListener('touchmove', function (e) {
      if (!start || e.touches.length > 1) return;
      e.preventDefault();
      var t = e.touches[0];
      if (!down) {
        if (Math.abs(t.pageX - start.pageX) + Math.abs(t.pageY - start.pageY) < 8) return;
        clearTimeout(hold); press();
      }
      canvas.onmousemove(ev(t, btn));
    }, {passive: false});
    function end(e) {
      if (!start) return;
      e.preventDefault();
      clearTimeout(hold);
      var t = e.changedTouches[0];
      if (!down) press();
      canvas.onmouseup(ev(t, btn));
      down = false; start = null;
    }
    canvas.addEventListener('touchend', end, {passive: false});
    canvas.addEventListener('touchcancel', end, {passive: false});
  }

  function keypad() {
    var pad = document.getElementById('keypad');
    if (!pad) return;
    pad.addEventListener('click', function (e) {
      var b = e.target.closest ? e.target.closest('button') : e.target;
      if (!b || !b.getAttribute('data-k')) return;
      var k = b.getAttribute('data-k');
      if (k === 'Backspace') key(8, 0, 'Backspace', '', 0, 0);
      else if (/^[0-9]$/.test(k)) key(48 + +k, 0, k, k, 0, 0);
      else key(k.charCodeAt(0), 0, k.toLowerCase(), k.toLowerCase(), 0, 0);
    });
  }

  window.addEventListener('load', function () {
    try { initPuzzle(); } catch (e) { return; }      // the "too old" message stays
    canvas = document.getElementById('puzzlecanvas');
    touch(); keypad();
    var rm = document.getElementById('rightmode');
    if (rm) rm.addEventListener('change', function () { rightMode = rm.checked; });
    var sel = document.getElementById('gametype');
    if (sel) sel.addEventListener('change', function () { setTimeout(fit, 60); });
    document.getElementById('new').addEventListener('click', function () { setTimeout(fit, 60); });
    var t = null;
    window.addEventListener('resize', function () { clearTimeout(t); t = setTimeout(fit, 150); });
    fit();
  });
})();
