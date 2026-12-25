/* The page's safety code on every background request (24 Nov 2026, security read M5; csrf_guard.py).
   Reads <meta name="csrf-token"> and adds it as an X-CSRFToken header to every same-site request that changes
   something (fetch and XMLHttpRequest).  A form posted the ordinary way carries it as a hidden field instead;
   for a form built on the page by a script, the field is added just before it is sent. */
(function () {
  'use strict';
  function token() {
    var m = document.querySelector('meta[name="csrf-token"]');
    return m ? m.getAttribute('content') : '';
  }
  function sameSite(url) {
    try { return new URL(url, window.location.href).host === window.location.host; } catch (e) { return false; }
  }
  function changes(method) { return !/^(GET|HEAD|OPTIONS)$/i.test(method || 'GET'); }

  if (window.fetch) {
    var realFetch = window.fetch;
    window.fetch = function (input, init) {
      init = init || {};
      var method = init.method || (input && input.method) || 'GET';
      var url = (typeof input === 'string') ? input : (input && input.url) || '';
      if (changes(method) && sameSite(url) && token()) {
        var h = new Headers(init.headers || (input && input.headers) || {});
        if (!h.has('X-CSRFToken')) { h.set('X-CSRFToken', token()); }
        init.headers = h;
      }
      return realFetch.call(this, input, init);
    };
  }

  var realOpen = XMLHttpRequest.prototype.open, realSend = XMLHttpRequest.prototype.send;
  XMLHttpRequest.prototype.open = function (method, url) {
    this._kjMethod = method; this._kjUrl = url;
    return realOpen.apply(this, arguments);
  };
  XMLHttpRequest.prototype.send = function () {
    if (changes(this._kjMethod) && sameSite(this._kjUrl) && token()) {
      try { this.setRequestHeader('X-CSRFToken', token()); } catch (e) {}
    }
    return realSend.apply(this, arguments);
  };

  document.addEventListener('submit', function (e) {
    var f = e.target;
    if (!f || !f.method || f.method.toLowerCase() !== 'post' || !token()) { return; }
    if (!sameSite(f.getAttribute('action') || window.location.href)) { return; }
    if (!f.querySelector('input[name="csrf_token"]')) {
      var i = document.createElement('input');
      i.type = 'hidden'; i.name = 'csrf_token'; i.value = token();
      f.appendChild(i);
    }
  }, true);
})();
