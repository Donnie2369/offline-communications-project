// Exercise the batch logic of the offline creator against a DOM shim.
//
//     node tests/test_offline_creator.js
//
// The form is a single self-contained HTML file meant to run from a thumb
// drive, so there is nothing to build: the script blocks are pulled out of the
// file and run against just enough of a DOM to drive them.
const fs = require('fs');
const vm = require('vm');

const path = require('path');
const FORM = path.join(__dirname, '..', 'offline',
                       'RRI Welfare Radiogram Batch File Creator v3.1.html');
const html = fs.readFileSync(FORM, 'utf8');
const scripts = [...html.matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g)]
  .map(m => m[1])
  .filter(s => s.includes('function '));

const elements = new Map();
function el(id) {
  if (!elements.has(id)) {
    elements.set(id, {
      id, value: '', innerHTML: '', textContent: '', disabled: false,
      style: {}, focus() {}, select() {}, click() {}, appendChild() {},
      children: [],
    });
  }
  return elements.get(id);
}

const alerts = [];
const sandbox = {
  console,
  alert: m => { alerts.push(String(m)); },
  confirm: () => true,
  prompt: (q, d) => d,
  localStorage: {
    _d: {},
    getItem(k) { return k in this._d ? this._d[k] : null; },
    setItem(k, v) { this._d[k] = String(v); },
    removeItem(k) { delete this._d[k]; },
  },
  document: {
    getElementById: el,
    createElement: () => ({ style: {}, click() {}, appendChild() {}, onclick: null }),
    createTextNode: t => ({ t }),
    body: { appendChild() {}, removeChild() {} },
    write() {},
  },
  window: { URL: { createObjectURL: () => 'blob:x', revokeObjectURL() {} }, onload: null },
  Blob: function (parts) { this.parts = parts; },
  navigator: {},
  location: {},
};
sandbox.window.location = {};
vm.createContext(sandbox);
for (const src of scripts) {
  try { vm.runInContext(src, sandbox); }
  catch (e) { console.log('  (script block did not load: ' + e.message + ')'); }
}

let fails = 0;
function check(label, cond, detail) {
  console.log((cond ? '  ok   ' : '  FAIL ') + label + (cond || detail === undefined ? '' : `  ${detail}`));
  if (!cond) fails++;
}

function fill(f) {
  const defaults = {
    SeqNum: '1', SVC: '', Priority: 'W', Instructions: 'NONE', Callsign: 'KJ7ABC',
    place: 'SEATTLE WA', Time1: '1830Z', Date: 'SEP 5', To1: 'JOHN DOE', Address: '',
    City: 'BOSTON', State: 'MA', ZIP: '02108', country: '', HPhone: '617 555 0101',
    PhoneExtention: '', Email: '', Opnote1: '', MessageTXT: 'I am safe and well.',
    Sig: 'ANNA SMITH', check: '0', check2: '0', WarningText: '', Mailthisto: '',
  };
  for (const [k, v] of Object.entries({ ...defaults, ...f })) el(k).value = v;
}

console.log('\n--- postal codes ---');
check('US 5-digit', sandbox.normalisePostcode('02108', 'MA') === '02108');
check('ZIP+4 trimmed', sandbox.normalisePostcode('02108-1234', 'MA') === '02108');
check('4-digit refused', sandbox.normalisePostcode('0210', 'MA') === null);
check('Canadian code kept (v3.0 turned this into "432")',
  sandbox.normalisePostcode('S4P3Y2', 'SK') === 'S4P3Y2', sandbox.normalisePostcode('S4P3Y2', 'SK'));
check('Canadian code with space', sandbox.normalisePostcode('K1A 0A9', 'ON') === 'K1A0A9');
check('malformed Canadian refused', sandbox.normalisePostcode('K1A0A', 'ON') === null);

console.log('\n--- validation ---');
alerts.length = 0;
fill({ State: '' });
check('empty state refused', sandbox.buildBPQRadiogram() === null && /state or province/i.test(alerts[0] || ''), alerts[0]);

alerts.length = 0;
fill({ place: '' });
check('missing place of origin refused', sandbox.buildBPQRadiogram() === null && /place of origin/i.test(alerts[0] || ''), alerts[0]);

alerts.length = 0;
fill({ Sig: '' });
check('missing signature refused', sandbox.buildBPQRadiogram() === null && /signature/i.test(alerts[0] || ''), alerts[0]);

console.log('\n--- block assembly ---');
alerts.length = 0;
fill({});
let entry = sandbox.buildBPQRadiogram();
check('builds', entry !== null, alerts[0]);
if (entry) {
  const lines = entry.block.split('\r\n');
  console.log('\n' + lines.map(l => '    | ' + l).join('\n') + '\n');
  check('ST line', lines[0] === 'ST 02108@NTSMA < KJ7ABC', lines[0]);
  check('summary line', lines[1] === 'W BOSTON 617 555', lines[1]);
  check('preamble has place and date', /KJ7ABC \d+ SEATTLE WA 1830Z SEP 5$/.test(lines[2]), lines[2]);
  check('terminates with /EX', lines[lines.length - 1] === '/EX', lines[lines.length - 1]);
  check('CRLF only', !entry.block.includes('\n\n') && entry.block.includes('\r\n'));
}

console.log('\n--- Canadian addressee end to end ---');
alerts.length = 0;
fill({ City: 'REGINA', State: 'SK', ZIP: 'S4P3Y2', HPhone: '' });
entry = sandbox.buildBPQRadiogram();
check('Canadian radiogram builds (v3.0 refused this outright)', entry !== null, alerts[0]);
if (entry) {
  check('ST line carries the postal code', entry.block.startsWith('ST S4P3Y2@NTSSK < KJ7ABC'),
    entry.block.split('\r\n')[0]);
  check('missing phone stated as NO PHONE', entry.block.includes('NO PHONE'));
}

console.log('\n--- Quebec PQ/QC ---');
fill({ City: 'QUEBEC CITY', State: 'PQ', ZIP: 'G1R2J6', HPhone: '' });
entry = sandbox.buildBPQRadiogram();
check('PQ routes as NTSQC', entry && entry.block.startsWith('ST G1R2J6@NTSQC'),
  entry && entry.block.split('\r\n')[0]);

console.log('\n--- email and op note spelled for the air without a blur ---');
fill({ Email: 'bob_x@mail.com', Opnote1: 'mobile, can text' });
entry = sandbox.buildBPQRadiogram();
check('email spelled out', entry && entry.block.includes('ATSIGN') && entry.block.includes('DOT')
  && !entry.block.includes('bob_x@mail.com'), entry && entry.block);
check('op note punctuation stripped', entry && !entry.block.includes('mobile, can text'));

console.log('\n--- batch accumulation and persistence ---');
sandbox.resetBatchState();
fill({});
sandbox.createNewBatchFile();
check('batch started with one entry', sandbox.batch.entries.length === 1, sandbox.batch.entries.length);
check('seq advanced on the form', el('SeqNum').value === 2, el('SeqNum').value);
check('addressee fields cleared', el('To1').value === '' && el('MessageTXT').value === '');
check('batch persisted', sandbox.localStorage.getItem('rri_batch_v31') !== null);

fill({ To1: 'SECOND PERSON', City: 'PORTLAND', State: 'ME', ZIP: '04101' });
el('SeqNum').value = 2;
sandbox.addToBatchFile();
check('second entry added', sandbox.batch.entries.length === 2, sandbox.batch.entries.length);
const seqs = sandbox.batch.entries.map(e => e.summary.match(/#(\d+)/)[1]);
check('message numbers do not repeat', new Set(seqs).size === seqs.length, seqs);

const saved = JSON.parse(sandbox.localStorage.getItem('rri_batch_v31'));
check('a reload would recover both', saved.entries.length === 2, saved.entries.length);

sandbox.removeFromBatch(0);
check('entry removable', sandbox.batch.entries.length === 1, sandbox.batch.entries.length);

console.log();
if (fails) { console.log(`${fails} FAILURE(S)`); process.exit(1); }
console.log('all checks passed');
