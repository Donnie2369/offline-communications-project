// Runs the offline Batch File Creator's own batch-building code on messages
// given as JSON on stdin, and prints each radiogram block it builds (17 Nov 2026).
//
//     node tests/form_batch_harness.js <form.html> < cases.json
//
// cases.json: a list of {field: value} objects, using the form's own box names
// (SeqNum, Priority, Callsign, place, Time1, Date, To1, Address, City, State,
// ZIP, HPhone, PhoneExtention, Email, Opnote1, MessageTXT, Sig).
// Output: a JSON list, one entry per case: {block} or {error}.
const fs = require('fs');
const vm = require('vm');

const html = fs.readFileSync(process.argv[2], 'utf8');
const scripts = [...html.matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g)]
  .map(m => m[1]).filter(s => s.includes('function '));

const elements = new Map();
function el(id) {
  if (!elements.has(id)) {
    elements.set(id, { id, value: '', innerHTML: '', textContent: '', disabled: false,
      style: {}, focus() {}, select() {}, click() {}, appendChild() {}, children: [] });
  }
  return elements.get(id);
}
const alerts = [];
const sandbox = {
  console: { log() {}, warn() {}, error() {} },
  alert: m => { alerts.push(String(m)); }, confirm: () => true, prompt: (q, d) => d,
  localStorage: { _d: {}, getItem(k) { return k in this._d ? this._d[k] : null; },
    setItem(k, v) { this._d[k] = String(v); }, removeItem(k) { delete this._d[k]; } },
  document: { getElementById: el,
    createElement: () => ({ style: {}, click() {}, appendChild() {}, onclick: null }),
    createTextNode: t => ({ t }), body: { appendChild() {}, removeChild() {} }, write() {} },
  window: { URL: { createObjectURL: () => 'blob:x', revokeObjectURL() {} }, onload: null, location: {} },
  Blob: function (parts) { this.parts = parts; }, navigator: {}, location: {},
};
vm.createContext(sandbox);
for (const src of scripts) { try { vm.runInContext(src, sandbox); } catch (e) {} }

const DEFAULTS = { SeqNum: '1', SVC: '', Priority: 'W', Instructions: 'NONE', Callsign: '',
  place: '', Time1: '', Date: '', To1: '', Address: '', City: '', State: '', ZIP: '',
  country: '', HPhone: '', PhoneExtention: '', Email: '', Opnote1: '', MessageTXT: '',
  Sig: '', check: '0', check2: '0', WarningText: '', Mailthisto: '' };
const cases = JSON.parse(fs.readFileSync(0, 'utf8'));
const out = [];
for (const c of cases) {
  for (const [k, v] of Object.entries({ ...DEFAULTS, ...c })) el(k).value = v;
  // The form works out the check when the text box changes; do the same.
  for (const fn of ['wordcount', 'fixpunct', 'countwords']) {
    if (typeof sandbox[fn] === 'function') { try { sandbox[fn](); } catch (e) {} }
  }
  alerts.length = 0;
  let entry = null;
  try { entry = sandbox.buildBPQRadiogram(); } catch (e) { out.push({ error: 'threw: ' + e.message }); continue; }
  out.push(entry ? { block: entry.block } : { error: alerts[0] || 'refused' });
}
process.stdout.write(JSON.stringify(out));
