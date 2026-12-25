/* Old phones and tablets (2026-10-19).  Plain old JavaScript (ES5) on purpose.
   Loaded first on every info page:
   1. A browser too old for these pages (no Promise / JSON / querySelector) goes to the simple
      version, /info/basic.html: plain links that work on anything.
   2. Adds what iOS 9-10.2 and Android 4.4-6 lack: fetch, URLSearchParams, NodeList.forEach,
      and a play() that always returns something with .catch.
   3. If a script on the page still fails on such an older browser, a "Page not working? Simple version"
      link appears (newer phones never see it). */
(function (w, d) {
  if (!('querySelector' in d && w.JSON && w.Promise && 'addEventListener' in w)) {
    try { w.location.replace('/info/basic.html'); } catch (e) { w.location.href = '/info/basic.html'; }
    return;
  }
  // An "older browser": no fetch of its own, or no CSS grid.  Only these ever see the "simple version" link.
  var older = !w.fetch || !(w.CSS && w.CSS.supports && w.CSS.supports('display', 'grid'));
  if (!w.fetch) {
    w.fetch = function (u, o) {
      o = o || {};
      return new Promise(function (ok, no) {
        var x = new XMLHttpRequest();
        if (/no-(store|cache)/.test(o.cache || '')) { u += (u.indexOf('?') < 0 ? '?' : '&') + '_=' + new Date().getTime(); }
        x.open(o.method || 'GET', u, true);
        if (o.headers) { for (var h in o.headers) { if (o.headers.hasOwnProperty(h)) { x.setRequestHeader(h, o.headers[h]); } } }
        x.onload = function () {
          var t = x.responseText;
          ok({ ok: x.status >= 200 && x.status < 300, status: x.status,
               headers: { get: function (n) { return x.getResponseHeader(n); } },
               text: function () { return Promise.resolve(t); },
               json: function () { return new Promise(function (a, b) { try { a(JSON.parse(t)); } catch (e) { b(e); } }); } });
        };
        x.onerror = function () { no(new TypeError('network')); };
        x.send(o.body || null);
      });
    };
  }
  if (!w.URLSearchParams) {
    w.URLSearchParams = function (s) {
      s = String(s || '').replace(/^\?/, '');
      this.get = function (k) {
        var parts = s.split('&');
        for (var i = 0; i < parts.length; i++) {
          var kv = parts[i].split('=');
          if (decodeURIComponent(kv[0].replace(/\+/g, ' ')) === k) { return decodeURIComponent((kv[1] || '').replace(/\+/g, ' ')); }
        }
        return null;
      };
      this.has = function (k) { return this.get(k) !== null; };
    };
  }
  if (w.NodeList && !NodeList.prototype.forEach) { NodeList.prototype.forEach = Array.prototype.forEach; }
  var P = w.HTMLMediaElement && HTMLMediaElement.prototype, play = P && P.play;
  if (play) {
    P.play = function () {
      var r = play.apply(this, arguments);
      return (r && r.then) ? r : Promise.resolve();
    };
  }
  var shown = false;
  w.addEventListener('error', function () {
    if (shown || !older || !d.body) { return; }
    shown = true;
    var p = d.createElement('p');
    p.id = 'oldlink';
    p.style.cssText = 'margin:12px;padding:10px 12px;border:1px solid #e0b252;background:#fff8e1;color:#5c4400;font:16px/1.4 sans-serif;border-radius:8px';
    p.innerHTML = 'Page not working on this phone? <a href="/info/basic.html" style="color:#1e3a8a;font-weight:bold">Open the simple version</a>';
    d.body.insertBefore(p, d.body.firstChild);
  });
})(window, document);
