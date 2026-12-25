// Runs Winlink's own RRI Welfare Radiogram form on answers given as JSON on stdin, typing
// them into the boxes one key at a time the way an operator would (17 Nov 2026).
//
//     node tests/form_welfare_harness.js "<forms library>/Radiogram & RRI Forms/RRI Welfare Radiogram.html" < cases.json
//
// cases.json: a list of {box: typed text} objects using the form's box names. Each box gets the
// form's own key handlers (onkeypress filter, onkeyup after every key), then onchange and onblur,
// exactly as written in the form. Then the form's puttogether() builds the message.
// Output: a JSON list, one {MsgToSend, Subjectline, check, boxes} or {error} per case.
const fs = require('fs');
const vm = require('vm');

const html = fs.readFileSync(process.argv[2], 'utf8');
const scripts = [...html.matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g)]
  .map(m => m[1]).filter(s => s.includes('function '));

// the handlers written on each box's tag
const handlers = {};
for (const m of html.matchAll(/<(input|textarea|select)\b([^>]*)>/gi)) {
  const attrs = m[2];
  const id = (attrs.match(/\bid\s*=\s*"([^"]*)"/i) || [])[1];
  if (!id) continue;
  const h = {};
  const ml = attrs.match(/\bmaxlength\s*=\s*"(\d+)"/i);
  if (ml) h.maxlength = parseInt(ml[1], 10);
  for (const ev of ['onkeypress', 'onkeyup', 'onchange', 'onblur']) {
    const a = attrs.match(new RegExp('\\b' + ev + '\\s*=\\s*"([^"]*)"', 'i'));
    if (a) h[ev] = a[1].replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&amp;/g, '&');
  }
  handlers[id] = h;
}

const elements = new Map();
function el(id) {
  if (!elements.has(id)) {
    elements.set(id, { id, value: '', innerHTML: '', textContent: '', disabled: false, checked: false,
      style: {}, focus() {}, select() {}, click() {}, appendChild() {}, addEventListener() {},
      setAttribute() {}, getAttribute() { return null; }, children: [], options: [] });
  }
  return elements.get(id);
}
const alerts = [];
const sandbox = {
  console: { log() {}, warn() {}, error() {} },
  alert: m => { alerts.push(String(m)); }, confirm: () => true, prompt: (q, d) => d,
  localStorage: { _d: {}, getItem(k) { return k in this._d ? this._d[k] : null; },
    setItem(k, v) { this._d[k] = String(v); }, removeItem(k) { delete this._d[k]; } },
  document: { getElementById: el, getElementsByName: () => [], getElementsByTagName: () => [],
    querySelector: () => null, querySelectorAll: () => [], cookie: '',
    createElement: () => ({ style: {}, click() {}, appendChild() {}, onclick: null }),
    createTextNode: t => ({ t }), body: { appendChild() {}, removeChild() {} }, write() {},
    forms: [] },
  window: { URL: { createObjectURL: () => 'blob:x', revokeObjectURL() {} }, onload: null, location: {},
    addEventListener() {} },
  Blob: function (parts) { this.parts = parts; }, navigator: { userAgent: 'node' }, location: {},
  setTimeout: () => 0, clearTimeout() {},
};
sandbox.self = sandbox.window;
vm.createContext(sandbox);
for (const src of scripts) { try { vm.runInContext(src, sandbox); } catch (e) {} }

function run(id, ev, extra) {
  const code = (handlers[id] || {})[ev];
  if (!code) return true;
  const fn = vm.runInContext('(function (event) { ' + code + ' })', sandbox);
  return fn.call(el(id), extra || { which: 0, keyCode: 0 });
}

let noMax = [];
function type(id, text) {
  const box = el(id);
  box.value = '';
  if (!String(text)) return;           // an operator who leaves a box alone fires none of its handlers
  const max = noMax.includes(id) ? undefined : (handlers[id] || {}).maxlength;
  for (const ch of String(text)) {
    const code = ch.charCodeAt(0);
    sandbox.event = { which: code, keyCode: code, charCode: code };
    if (run(id, 'onkeypress', sandbox.event) === false) continue;
    if (max !== undefined && box.value.length >= max) continue;   // the browser stops at maxlength
    box.value += ch;
    run(id, 'onkeyup', { which: code, keyCode: code });
  }
  if (box.value === '') return;        // nothing changed in the box: a browser fires no onchange
  run(id, 'onchange');
  run(id, 'onblur');
}

// order an operator fills the form in
const ORDER = ['SeqNum', 'Callsign', 'place', 'Time1', 'Date', 'To1', 'Address', 'City', 'State', 'ZIP',
  'country', 'HPhone', 'PhoneExtention', 'Email', 'Opnote1', 'MessageTXT', 'Sig'];
const cases = JSON.parse(fs.readFileSync(0, 'utf8'));
const out = [];
for (const c of cases) {
  for (const k of new Set([...elements.keys(), ...ORDER, 'SVC', 'Priority', 'Instructions', 'check',
    'check2', 'Mailthisto', 'MsgToSend', 'Subjectline', 'FinalPhone', 'ArchiveThis'])) el(k).value = '';
  el('SVC').value = '';
  el('Priority').value = c.Priority || 'W';
  el('Instructions').value = c.Instructions || 'NONE';
  el('Mailthisto').value = c.Mailthisto || 'FORMSERVER';
  el('check').value = '0';
  sandbox.thewordcnt = 0;
  alerts.length = 0;
  noMax = c._nomax || [];             // boxes the server keeps whole (tests/test_welfare_matches_form)
  try {
    for (const k of ORDER) if (k in c) type(k, c[k]);
    sandbox.puttogether();
    const boxes = {};
    for (const k of ORDER) boxes[k] = el(k).value;
    out.push({ MsgToSend: el('MsgToSend').value, Subjectline: el('Subjectline').value,
      check: el('check').value, boxes });
  } catch (e) {
    out.push({ error: 'threw: ' + e.message });
  }
}
process.stdout.write(JSON.stringify(out));
