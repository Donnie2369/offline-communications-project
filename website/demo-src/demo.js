/* "Try it" demo (6 Nov 2026): the station's real public pages, saved as plain files, with this script on every page.
   - a band at the bottom: DEMO, nothing is sent or saved, back to the demo start or the website
   - links that point at the station's own addresses (/forms/send, /info/..., /) go to the saved copies here
   - parts that need the real station (library books, weather radio, translator, Manager...) open a short note instead
   - forms never send: the public form shows the real "accepted" page, the agency forms say what would happen
   Two demos: simple/ (messaging only: the public message and the served agency forms) and full/ (everything). */
(function () {
  'use strict';
  var me = document.currentScript && document.currentScript.src;
  var ROOT = me ? me.replace(/demo\.js(\?.*)?$/, '') : './';
  var here = location.href;
  var MODE = /\/simple\//.test(here) ? 'simple' : (/\/full\//.test(here) ? 'full' : null);
  try {
    if (MODE) sessionStorage.setItem('demoMode', MODE);
    else MODE = sessionStorage.getItem('demoMode') || 'full';
  } catch (e) { MODE = MODE || 'full'; }
  var HOME = ROOT + MODE + '/index.html';
  var SITE = ROOT + '../index.html';
  var lastClick = 0;

  var WHAT = [
    [/^\/(resources|content|catalog|search|viewer|skin|suggest|random)/, 'the library',
      'Books, Wikipedia, medical guides and maps open here in the library reader. The real station keeps hundreds of gigabytes of them on its own drive, so they are not in this demo.'],
    [/^\/noaa/, 'the weather radio', 'On a real station this plays NOAA Weather Radio live from the station\'s own radio receiver.'],
    [/^\/translate/, 'the translator', 'On a real station the translator runs on the station\'s own computer, with no internet: type, or speak into the phone, and it answers in the other language.'],
    [/^\/recovery/, 'the Recovery Kit', 'On a real station this lists the installers and tools kept on the station for rebuilding computers with no internet.'],
    [/^\/forms\/(login|manager)/, 'staff sign-in', 'This is where the station\'s radio operators sign in to the Manager to send the messages on. It is for the station\'s own team, so it is not in this demo.'],
    [/^\/forms\/form\//, 'this form', 'On a real station the Winlink standard form opens here. Try the ICS-213 General Message to see one.'],
    [/^\/forms\/agency\/signout/, 'signing out', 'On a real station this signs the agency user out of this phone.'],
    [/^\/(files|filebrowser|docs)/, 'the documents', 'On a real station this opens the documents and manuals kept on the station.'],
    [/^\/info\/media|^\/media|^\/live/, 'video', 'On a real station videos and live feeds play from the station\'s own copies.'],
    [/^\/info\/data/, 'this list', 'On a real station this list is read from the documents and music kept on the station.'],
    [/^\/info\//, 'this page', 'This demo shows messaging only: a messaging-only station has just the message pages. Try the full demo to see the information pages, games and tools.'],
    [/.*/, 'this', 'This part runs only on a real station.']
  ];

  function describe(path) {
    for (var i = 0; i < WHAT.length; i++) if (WHAT[i][0].test(path)) return WHAT[i];
    return WHAT[WHAT.length - 1];
  }

  // Where one of the station's own addresses lives in this demo ('' = not here: show the note).
  function route(path, hash) {
    var p = path.replace(/\/index\.html$/, '/');
    if (p === '/' || p === '') return HOME + (hash || '');
    if (/^\/forms\/send\/?$/.test(p)) return ROOT + 'forms/send.html';
    if (/^\/forms\/agency\/signin/.test(p)) return ROOT + 'forms/agency-signin.html';
    if (/^\/forms\/?$/.test(p)) {
      var signed = false;
      try { signed = sessionStorage.getItem('demoAgency') === '1'; } catch (e) {}
      return ROOT + (signed ? 'forms/agency-forms.html' : 'forms/agency-signin.html');
    }
    if (/^\/forms\/form\/ICS%20USA%20Forms\/ICS213_Initial\.html|^\/forms\/form\/ICS USA Forms\/ICS213_Initial\.html/.test(p)) return ROOT + 'forms/ics213.html';
    if (/^\/info\//.test(p) && MODE === 'full') {
      if (/^\/info\/(data|media)\//.test(p)) return '';
      return ROOT + 'full' + p + (/\/$/.test(p) ? 'index.html' : '') + (hash || '');
    }
    return '';
  }

  // ---- the note ----
  function note(title, text) {
    var old = document.getElementById('demoNote');
    if (old) old.remove();
    var box = document.createElement('div');
    box.id = 'demoNote';
    box.setAttribute('role', 'dialog');
    box.setAttribute('aria-modal', 'true');
    box.innerHTML = '<div class="dn-card"><p class="dn-tag">Demo</p><h2></h2><p class="dn-text"></p>' +
      '<p class="dn-small">Nothing here is sent or saved. This is how the station looks to the people in a shelter.</p>' +
      '<div class="dn-buttons"><button type="button" class="dn-stay">OK, stay on this page</button>' +
      '<button type="button" class="dn-back">Go back a page</button><a class="dn-home" href="' + HOME + '">Demo start</a></div></div>';
    box.querySelector('h2').textContent = title;
    box.querySelector('.dn-text').textContent = text;
    box.addEventListener('click', function (e) { if (e.target === box) box.remove(); });
    box.querySelector('.dn-stay').addEventListener('click', function () { box.remove(); });
    box.querySelector('.dn-back').addEventListener('click', function () { box.remove(); history.back(); });
    document.body.appendChild(box);
    box.querySelector('.dn-stay').focus();
  }
  function notHere(path) {
    var d = describe(path);
    note(d[1] === 'this' ? 'Not in this demo' : 'Here you would open ' + d[1], d[2]);
  }
  window.demoNote = note;
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') { var b = document.getElementById('demoNote'); if (b) b.remove(); } });

  // ---- links ----
  document.addEventListener('click', function (e) {
    lastClick = Date.now();
    var a = e.target.closest && e.target.closest('a[href]');
    if (!a || a.closest('#demoBand') || a.closest('#demoNote')) return;
    var raw = a.getAttribute('href');
    if (!raw || raw.charAt(0) === '#' || /^(mailto|tel|javascript):/i.test(raw)) return;
    if (/^https?:/i.test(raw)) {             // outside the station: on a real one there is no internet
      e.preventDefault();
      note('No internet at a shelter', 'This link leaves the station. In a shelter there is no internet, so the station keeps its own copies of what people need.');
      return;
    }
    if (raw.charAt(0) !== '/') return;      // links inside the saved pages work as they are
    e.preventDefault();
    var hashAt = raw.indexOf('#');
    var path = hashAt >= 0 ? raw.slice(0, hashAt) : raw;
    var hash = hashAt >= 0 ? raw.slice(hashAt) : '';
    path = path.split('?')[0];
    var to = route(path, hash);
    if (to) { if (a.target === '_blank') window.open(to, '_blank'); else location.href = to; }
    else notHere(path);
  }, true);

  // ---- forms never send ----
  document.addEventListener('submit', function (e) {
    var f = e.target;
    e.preventDefault();
    if (f.checkValidity && !f.checkValidity()) { if (f.reportValidity) f.reportValidity(); return; }
    var action = f.getAttribute('action') || location.pathname;
    if (/send/.test(location.pathname) && /forms\/send\.html$/.test(location.pathname)) {
      location.href = ROOT + 'forms/sent.html';
    } else if (/agency\/signin/.test(action)) {
      try { sessionStorage.setItem('demoAgency', '1'); } catch (x) {}
      location.href = ROOT + 'forms/agency-forms.html';
    } else if (/ics213\.html$/.test(location.pathname) || /submit|save_text/.test(action)) {
      note('Your form would go to the radio operators now', 'On a real station the form is saved with your name and agency and placed in the Winlink outbox. A licensed radio operator sends it on over the air. Nothing was sent from this demo.');
    } else {
      notHere(new URL(action, location.origin).pathname);
    }
  }, true);

  // ---- the library list and the station's services ----
  var FAKE = {
    'medical': [['WikiMed: medical encyclopedia', 'Medical articles from Wikipedia'], ['First aid and emergency care', 'Step-by-step first aid'], ['Medicines guide', 'Common medicines and doses']],
    'government': [['Ready.gov: be prepared', 'Plans for disasters of every kind'], ['FEMA: after a disaster', 'Help, benefits and your rights']],
    'self-reliance': [['World map (streets)', 'OpenStreetMap, the whole world'], ['How-to guides', 'Repairs, food, water and shelter'], ['Water and sanitation', 'Safe water when the taps are off']],
    'reference': [['Wikipedia (English)', 'The whole encyclopedia, offline'], ['Dictionary', 'Words and meanings'], ['Travel guide', 'Places, roads and services']],
    'learning': [['Lessons for children', 'Reading, maths and science'], ['Adult courses', 'Short courses and textbooks']],
    'entertainment': [['Classic books', 'Thousands of free books'], ['Songs and music', 'Music to listen to']],
    'faith': [['Scripture', 'Religious texts'], ['Questions on faith', 'Answers from many traditions']],
    'tech': [['Computers and phones', 'Help with devices'], ['Ham radio', 'Questions and answers on radio']],
    'stackoverflow': [['Stack Overflow', 'Programming questions and answers']],
    'videos': [['Talks and short courses', 'Videos to watch']]
  };
  function feed(shelf) {
    var books = FAKE[shelf] || [];
    var x = '<?xml version="1.0" encoding="UTF-8"?><feed xmlns="http://www.w3.org/2005/Atom">';
    books.forEach(function (b, i) {
      var name = shelf + '_demo_' + i;
      x += '<entry><title>' + b[0] + '</title><summary>' + b[1] + '</summary><name>' + name + '</name>' +
        '<link type="text/html" href="/content/' + name + '"/></entry>';
    });
    return x + '</feed>';
  }
  var realFetch = window.fetch ? window.fetch.bind(window) : null;
  if (realFetch) {
    window.fetch = function (input, init) {
      var url = typeof input === 'string' ? input : (input && input.url) || '';
      var path = url;
      try { var u = new URL(url, location.href); if (u.origin === location.origin || url.charAt(0) === '/') path = url.charAt(0) === '/' ? url : u.pathname; } catch (e) {}
      var m = path.match(/^\/resources\/([a-z-]+)\/catalog\/v2\/entries/);
      if (m) return Promise.resolve(new Response(feed(m[1]), { status: 200, headers: { 'content-type': 'application/atom+xml' } }));
      if (/^\/resources\/[a-z-]+\/suggest/.test(path)) return Promise.resolve(new Response('[]', { status: 200, headers: { 'content-type': 'application/json' } }));
      if (path.charAt(0) === '/' && url.indexOf('//') !== 0) {
        var to = /^\/info\/(time)\//.test(path) && MODE === 'full' ? ROOT + 'full' + path : '';
        if (to) return realFetch(to, init);
        if (Date.now() - lastClick < 2000) notHere(path);
        return Promise.reject(new Error('not in the demo'));
      }
      return realFetch(input, init);
    };
  }

  // ---- the band ----
  function band() {
    if (document.getElementById('demoBand')) return;
    var b = document.createElement('div');
    b.id = 'demoBand';
    b.innerHTML = '<span><b>DEMO</b> ' + (MODE === 'simple' ? 'messaging only' : 'full station') + ' · nothing you type is sent or saved</span>' +
      '<span class="db-links"><a href="' + HOME + '">Demo start</a><a href="' + ROOT + 'index.html">Choose a demo</a><a href="' + SITE + '">Back to the website</a></span>';
    document.body.appendChild(b);
    document.documentElement.classList.add('has-demo-band');
  }
  if (document.body) band(); else document.addEventListener('DOMContentLoaded', band);
})();
