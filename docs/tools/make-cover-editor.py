#!/usr/bin/env python3
"""make-cover-editor.py - the Cover Editor page (2026-10-28: "id like to edit that, can i do that in the right pane?").

    python3 docs/tools/make-cover-editor.py OUT.html

The cover exactly as the guide shows it, with every line of words editable right on it, the ring words and
colours beside it, and "Copy my changes", which gives the settings to paste to the project team, who put them in
docs/tools/cover-settings.json and rebuilds the guides.  The "not an official government publication" line
stays as it is on purpose.
"""
import html
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import guide_cover  # noqa: E402

PAGE = r"""<title>Cover Editor</title>

<style>
/* Layout: the cover itself on the left (type on it), a narrow panel of ring words, colours and the copy button on the right. */
:root{--bg:#eef1f3;--panel:#ffffff;--fg:#1d2433;--muted:#5b6577;--line:#d3d9e2;--accent:#1b2b52;--accent-fg:#fff;--ok:#1d6b39}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#121619;--panel:#1b2126;--fg:#e6e9ef;--muted:#a3abb9;--line:#323b45;--accent:#9db4e8;--accent-fg:#0f1520;--ok:#7fd18f;color-scheme:dark}}
:root[data-theme="dark"]{--bg:#121619;--panel:#1b2126;--fg:#e6e9ef;--muted:#a3abb9;--line:#323b45;--accent:#9db4e8;--accent-fg:#0f1520;--ok:#7fd18f;color-scheme:dark}
body{background:var(--bg);color:var(--fg);font:16px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif;margin:0;padding-block:20px 40px;
  padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px))}
.wrap{max-width:1240px;margin:0 auto;display:grid;gap:16px}
h1.ed{font-size:1.5rem;margin:0;text-wrap:balance}
.lede{margin:0;color:var(--muted);max-width:75ch}
.main{display:grid;grid-template-columns:minmax(0,1fr) 300px;gap:20px;align-items:start}
@media (max-width:940px){.main{grid-template-columns:minmax(0,1fr)}}
.stage{min-width:0;padding:12px}
.panel{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:14px 16px;display:grid;gap:14px;position:sticky;top:16px}
@media (max-width:940px){.panel{position:static}}
.panel h2{font-size:.8rem;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);margin:0}
.field{display:grid;gap:4px;font-size:.92rem}
.field input[type=text]{font:inherit;padding:7px 9px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--fg);width:100%;box-sizing:border-box}
.swatches{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.sw{display:flex;align-items:center;gap:8px;font-size:.9rem}
.sw input{width:42px;height:32px;padding:0;border:1px solid var(--line);border-radius:6px;background:none;cursor:pointer}
button{font:600 .95rem system-ui,sans-serif;border:1px solid var(--accent);background:var(--panel);color:var(--accent);border-radius:6px;padding:8px 12px;cursor:pointer}
button.primary{background:var(--accent);color:var(--accent-fg)}
button:focus-visible,input:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.row{display:flex;flex-wrap:wrap;gap:8px}
.note{font-size:.85rem;color:var(--muted);margin:0}
#copied{font-size:.9rem;color:var(--ok);min-height:1.3em;margin:0}
#out{width:100%;box-sizing:border-box;min-height:7rem;font:12px/1.4 ui-monospace,Consolas,monospace;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--fg);padding:8px}
#out[hidden]{display:none}
.cover [contenteditable]{outline:1px dashed transparent;outline-offset:3px;border-radius:2px;cursor:text}
.cover [contenteditable]:hover{outline-color:color-mix(in srgb,var(--cv-ink) 45%,transparent)}
.cover [contenteditable]:focus{outline:2px solid var(--cv-red)}
.cv-locked{position:relative}
</style>
<div class="wrap">
  <header style="display:grid;gap:6px">
    <h1 class="ed">Cover editor</h1>
    <p class="lede">Click any words on the cover and type to change them. The ring words and the colours are on the right. When it looks right, press <b>Copy my changes</b> and send them to the project team, who put them into the user guide (the online page and the Manager's own copy).</p>
  </header>
  <div class="main">
    <div class="stage">COVER</div>
    <aside class="panel" aria-label="Ring words, colours and copying">
      <h2>Words around the emblem</h2>
      <label class="field">Top of the ring<input type="text" id="ring_top" maxlength="40"></label>
      <label class="field">Bottom of the ring<input type="text" id="ring_bottom" maxlength="40"></label>
      <p class="note">Each holds about 30 letters.</p>
      <h2>Colours</h2>
      <div class="swatches">
        <label class="sw"><input type="color" id="c_ink"> Navy (ink)</label>
        <label class="sw"><input type="color" id="c_red"> Red</label>
        <label class="sw"><input type="color" id="c_paper"> Paper</label>
        <label class="sw"><input type="color" id="c_cream"> Cream</label>
      </div>
      <div class="row"><button type="button" id="resetColours">Original colours</button><button type="button" id="resetAll">Start over</button></div>
      <h2>When it looks right</h2>
      <button type="button" class="primary" id="copy">Copy my changes</button>
      <p id="copied" aria-live="polite"></p>
      <textarea id="out" readonly hidden aria-label="Your changes, to send to the project team"></textarea>
      <p class="note">"Not an official government publication" stays on the cover on purpose, so nobody mistakes the guide for an agency document. Your draft is kept in this browser until you press Start over.</p>
    </aside>
  </div>
</div>
<script>
(function(){
  var ORIG = SETTINGS;
  var cover = document.querySelector('.cover');
  var KEY = 'kj-cover-draft';
  function el(k){ return cover.querySelector('[data-cv="' + k + '"]'); }
  function read(){
    var s = JSON.parse(JSON.stringify(ORIG));
    ['band','title_1','title_2','tagline','foot'].forEach(function(k){ s[k] = el(k).textContent.replace(/\s+/g,' ').trim(); });
    s.kind = JSON.parse(JSON.stringify(ORIG.kind)); s.kind['GUIDE.md'] = el('kind').textContent.replace(/\s+/g,' ').trim();
    s.three = Array.prototype.map.call(cover.querySelectorAll('[data-cv="three"]'), function(li){ return li.textContent.replace(/\s+/g,' ').trim(); });
    s.ring_top = document.getElementById('ring_top').value.trim(); s.ring_bottom = document.getElementById('ring_bottom').value.trim();
    s.colors = {paper: val('c_paper'), ink: val('c_ink'), red: val('c_red'), cream: val('c_cream')};
    return s;
  }
  function val(id){ return document.getElementById(id).value; }
  function apply(s){
    ['band','title_1','title_2','tagline','foot'].forEach(function(k){ el(k).textContent = s[k]; });
    el('kind').textContent = s.kind['GUIDE.md'];
    cover.querySelectorAll('[data-cv="three"]').forEach(function(li, i){ li.textContent = s.three[i] || ''; });
    document.getElementById('ring_top').value = s.ring_top; document.getElementById('ring_bottom').value = s.ring_bottom;
    el('ring_top').textContent = s.ring_top; el('ring_bottom').textContent = s.ring_bottom;
    ['paper','ink','red','cream'].forEach(function(c){ document.getElementById('c_' + c).value = s.colors[c]; cover.style.setProperty('--cv-' + c, s.colors[c]); });
  }
  function save(){ try { localStorage.setItem(KEY, JSON.stringify(read())); } catch(e) {} }
  var start = ORIG; try { var d = JSON.parse(localStorage.getItem(KEY) || 'null'); if (d && d.colors) start = d; } catch(e) {}
  apply(start);
  cover.addEventListener('input', save);
  cover.addEventListener('keydown', function(e){ if (e.key === 'Enter' && e.target.isContentEditable) { e.preventDefault(); e.target.blur(); } });
  cover.addEventListener('paste', function(e){ if (!e.target.isContentEditable) return; e.preventDefault();
    var t = (e.clipboardData || window.clipboardData).getData('text').replace(/\s+/g,' '); document.execCommand('insertText', false, t); });
  ['ring_top','ring_bottom'].forEach(function(id){ document.getElementById(id).addEventListener('input', function(){ el(id).textContent = this.value; save(); }); });
  ['paper','ink','red','cream'].forEach(function(c){ document.getElementById('c_' + c).addEventListener('input', function(){ cover.style.setProperty('--cv-' + c, this.value); save(); }); });
  document.getElementById('resetColours').addEventListener('click', function(){ var s = read(); s.colors = JSON.parse(JSON.stringify(ORIG.colors)); apply(s); save(); });
  document.getElementById('resetAll').addEventListener('click', function(){ apply(ORIG); try { localStorage.removeItem(KEY); } catch(e) {} document.getElementById('copied').textContent = 'Back to the cover as it is now.'; });
  document.getElementById('copy').addEventListener('click', function(){
    var s = read(); delete s._about;
    var text = 'Cover changes for the user guide:\n' + JSON.stringify(s, null, 2);
    var out = document.getElementById('out'), note = document.getElementById('copied');
    out.value = text; out.hidden = false;
    function shown(){ out.focus(); out.select(); note.textContent = 'Selected below: press Ctrl+C (or Copy), then send it to the project team.'; }
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(function(){ note.textContent = 'Copied. Send it to the project team.'; }, shown); else shown();
  });
})();
</script>
"""


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    st = guide_cover.settings()
    cover = guide_cover.cover_html(st['kind'].get('GUIDE.md', 'User Guide'), 'Guide made with each program update', editable=True)
    page = PAGE.replace('COVER', cover, 1).replace('SETTINGS', json.dumps(st, ensure_ascii=False), 1)
    with open(sys.argv[1], 'w', encoding='utf-8') as f:
        f.write(page)
    print('wrote', sys.argv[1], len(page), 'bytes')


if __name__ == '__main__':
    main()
