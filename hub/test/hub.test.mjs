// Tests for the emcomm-hub Worker. Run:  cd hub && node --test test/
// Uses Node's own SQLite as a stand-in for Cloudflare D1, and a made-up Cloudflare Access key.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { DatabaseSync } from 'node:sqlite';
import worker, { copySignup, esc, accessUser, _resetKeyCache, tidy, parseWhatsNew, _resetOpenRelease, _resetLatestCache, newestTag, checkSignup, validCall, signupCsp,
  dailySummary, dailyWork, errorSig, tokenDaysLeft, _resetBootstickCache, cleanDownloads, durationText, speedText } from '../src/index.js';

const HOST = 'https://hub.hamradiocomms.org';

function fakeD1(opts = {}) {
  const db = new DatabaseSync(':memory:');
  db.exec(readFileSync(new URL('../migrations/0001_start.sql', import.meta.url), 'utf8'));
  db.exec(readFileSync(new URL('../migrations/0002_station_details_logs.sql', import.meta.url), 'utf8'));
  db.exec(readFileSync(new URL('../migrations/0003_installs_messages.sql', import.meta.url), 'utf8'));
  db.exec(readFileSync(new URL('../migrations/0004_batch_unlock.sql', import.meta.url), 'utf8'));
  db.exec(readFileSync(new URL('../migrations/0005_signup.sql', import.meta.url), 'utf8'));
  db.exec(readFileSync(new URL('../migrations/0006_help_alerts.sql', import.meta.url), 'utf8'));
  db.exec(readFileSync(new URL('../migrations/0007_family_tree.sql', import.meta.url), 'utf8'));
  db.exec(readFileSync(new URL('../migrations/0007_family_tree.sql', import.meta.url), 'utf8'));   // safe to run twice
  db.exec(readFileSync(new URL('../migrations/0008_notices.sql', import.meta.url), 'utf8'));
  db.exec(readFileSync(new URL('../migrations/0008_notices.sql', import.meta.url), 'utf8'));   // safe to run twice
  db.exec(readFileSync(new URL('../migrations/0009_copy_signup.sql', import.meta.url), 'utf8'));
  db.exec(readFileSync(new URL('../migrations/0009_copy_signup.sql', import.meta.url), 'utf8'));   // safe to run twice
  db.exec(readFileSync(new URL('../migrations/0010_contact_history.sql', import.meta.url), 'utf8'));
  db.exec(readFileSync(new URL('../migrations/0010_contact_history.sql', import.meta.url), 'utf8'));   // safe to run twice
  db.exec(readFileSync(new URL('../migrations/0011_stick_logs.sql', import.meta.url), 'utf8'));
  db.exec(readFileSync(new URL('../migrations/0011_stick_logs.sql', import.meta.url), 'utf8'));   // safe to run twice
  if (!opts.noDownloads) {
    db.exec(readFileSync(new URL('../migrations/0012_library_downloads.sql', import.meta.url), 'utf8'));
    db.exec(readFileSync(new URL('../migrations/0012_library_downloads.sql', import.meta.url), 'utf8'));   // safe to run twice
  }
  db.exec(readFileSync(new URL('../migrations/0013_help_files.sql', import.meta.url), 'utf8'));
  db.exec(readFileSync(new URL('../migrations/0013_help_files.sql', import.meta.url), 'utf8'));   // safe to run twice
  const stmt = (sql, args = []) => ({
    bind: (...a) => stmt(sql, a),
    first: async () => db.prepare(sql).get(...args) ?? null,
    all: async () => ({ results: db.prepare(sql).all(...args) }),
    run: async () => { const r = db.prepare(sql).run(...args); return { meta: { changes: Number(r.changes) } }; },
  });
  return {
    raw: db,
    prepare: (sql) => stmt(sql),
    batch: async (list) => {
      db.exec('BEGIN');
      try { const out = []; for (const s of list) out.push(await s.run()); db.exec('COMMIT'); return out; }
      catch (e) { db.exec('ROLLBACK'); throw e; }
    },
  };
}

// A made-up Cloudflare Access: our own RSA key, served at the certs address.
const AUD = 'test-aud-123';
const TEAM = 'emcomm-hub';
const pair = await crypto.subtle.generateKey({ name: 'RSASSA-PKCS1-v1_5', modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: 'SHA-256' }, true, ['sign', 'verify']);
const pub = { ...(await crypto.subtle.exportKey('jwk', pair.publicKey)), kid: 'k1', alg: 'RS256', use: 'sig' };
const realFetch = globalThis.fetch;
globalThis.fetch = async (url) => {
  if (String(url) === `https://${TEAM}.cloudflareaccess.com/cdn-cgi/access/certs`) return new Response(JSON.stringify({ keys: [pub] }));
  throw new Error('no internet in tests: ' + url);
};
const b64u = (bytes) => Buffer.from(bytes).toString('base64url');
async function token(claims = {}, kid = 'k1', key = pair.privateKey) {
  const t = Math.floor(Date.now() / 1000);
  const h = b64u(JSON.stringify({ alg: 'RS256', kid, typ: 'JWT' }));
  const p = b64u(JSON.stringify({ aud: [AUD], email: 'admin@example.org', exp: t + 600, iat: t, iss: `https://${TEAM}.cloudflareaccess.com`, ...claims }));
  const sig = await crypto.subtle.sign('RSASSA-PKCS1-v1_5', key, new TextEncoder().encode(h + '.' + p));
  return `${h}.${p}.${b64u(new Uint8Array(sig))}`;
}

function setup(extra = {}) {
  _resetKeyCache();
  return { DB: fakeD1(), ACCESS_AUD: AUD, ACCESS_TEAM: TEAM, ADMIN_EMAILS: 'admin@example.org', ...extra };
}
const call = (env, path, init = {}) => worker.fetch(new Request(HOST + path, init), env);
const post = (env, path, body, headers = {}) => call(env, path, { method: 'POST', headers: { 'content-type': 'application/json', ...headers }, body: JSON.stringify(body) });
async function adminPost(env, path, fields, tok) {
  return call(env, path, { method: 'POST', headers: { 'content-type': 'application/x-www-form-urlencoded', origin: HOST, 'cf-access-jwt-assertion': tok ?? await token() }, body: new URLSearchParams(fields).toString() });
}
async function makeCode(env, label = 'gobox') {
  const html = await (await adminPost(env, '/admin/enroll', { label })).text();
  const m = html.match(/class="code">([A-Z0-9-]+)</);
  assert.ok(m, 'code shown on the page');
  return m[1];
}
async function join(env, name = 'KJ6TTN QTH', kind = 'qth') {
  const code = await makeCode(env, name);
  const r = await post(env, '/api/v1/register', { code, name, kind, version: '2026.11.0' });
  assert.equal(r.status, 200);
  return r.json();
}
const auth = (s) => ({ authorization: `Station ${s.station_id}:${s.key}` });
// lets the next check-in through without waiting a minute
const age = (env, id) => env.DB.raw.prepare("UPDATE stations SET last_checkin_at = '2026-01-01T00:00:00Z' WHERE id = ?").run(id);

test('front page and ping are open, other addresses are not found', async () => {
  const env = setup();
  assert.equal((await call(env, '/')).status, 200);
  const p = await (await call(env, '/api/v1/ping')).json();
  assert.equal(p.ok, true);
  assert.equal(p.version, '2026.12.26.1');
  assert.equal((await call(env, '/api/v1/nothing')).status, 404);
  assert.equal((await call(env, '/wp-login.php')).status, 404);
});

test('admin page stays shut without a valid Access login', async () => {
  const env = setup();
  assert.equal((await call(env, '/admin')).status, 403, 'no token');
  assert.equal((await call(env, '/admin', { headers: { 'cf-access-jwt-assertion': 'a.b.c' } })).status, 403, 'junk token');
  assert.equal((await call(env, '/admin', { headers: { 'cf-access-jwt-assertion': await token({ aud: ['other'] }) } })).status, 403, 'wrong audience');
  assert.equal((await call(env, '/admin', { headers: { 'cf-access-jwt-assertion': await token({ exp: 1 }) } })).status, 403, 'expired');
  assert.equal((await call(env, '/admin', { headers: { 'cf-access-jwt-assertion': await token({ iss: 'https://evil.cloudflareaccess.com' }) } })).status, 403, 'other team');
  assert.equal((await call(env, '/admin', { headers: { 'cf-access-jwt-assertion': await token({ email: 'someone@else.org' }) } })).status, 403, 'not the owner');
  const other = await crypto.subtle.generateKey({ name: 'RSASSA-PKCS1-v1_5', modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: 'SHA-256' }, true, ['sign', 'verify']);
  assert.equal((await call(env, '/admin', { headers: { 'cf-access-jwt-assertion': await token({}, 'k1', other.privateKey) } })).status, 403, 'signed by another key');
  assert.equal((await call(env, '/admin', { headers: { 'cf-access-jwt-assertion': await token({}, 'k9') } })).status, 403, 'unknown key id');
  const ok = await call(env, '/admin', { headers: { 'cf-access-jwt-assertion': await token() } });
  assert.equal(ok.status, 200);
  assert.match(await ok.text(), /No stations yet/);
  assert.equal(ok.headers.get('x-frame-options'), 'DENY');
});

test('admin is shut when ACCESS_AUD is not set (fails closed)', async () => {
  const env = setup({ ACCESS_AUD: '' });
  assert.equal((await call(env, '/admin', { headers: { 'cf-access-jwt-assertion': await token() } })).status, 503);
  assert.equal(await accessUser(new Request(HOST + '/admin'), env), null);
});

test('admin forms refuse posts from another site', async () => {
  const env = setup();
  const r = await call(env, '/admin/enroll', { method: 'POST', headers: { 'content-type': 'application/x-www-form-urlencoded', origin: 'https://evil.example', 'cf-access-jwt-assertion': await token() }, body: 'label=x' });
  assert.equal(r.status, 403);
  const n = env.DB.raw.prepare('SELECT COUNT(*) AS n FROM enroll_codes').get().n;
  assert.equal(n, 0);
});

test('a station joins once with a code; the code only works once and the key is stored hashed', async () => {
  const env = setup();
  const code = await makeCode(env, 'gobox');
  assert.match(code, /^[A-Z2-9]{4}-[A-Z2-9]{4}-[A-Z2-9]{4}$/);
  const r1 = await post(env, '/api/v1/register', { code: code.toLowerCase().replace(/-/g, ' '), name: 'KJ6TTN gobox', kind: 'gobox', version: '2026.11.0' });
  assert.equal(r1.status, 200, 'lower case and spaces are fine');
  const s = await r1.json();
  assert.match(s.station_id, /^st_[0-9a-f]{16}$/);
  assert.match(s.key, /^[0-9a-f]{64}$/);
  const r2 = await post(env, '/api/v1/register', { code, name: 'again', kind: 'pi' });
  assert.equal(r2.status, 403, 'second use refused');
  const row = env.DB.raw.prepare('SELECT * FROM stations').get();
  assert.notEqual(row.key_hash, s.key);
  assert.ok(!JSON.stringify(env.DB.raw.prepare('SELECT * FROM stations').all()).includes(s.key), 'key never stored');
  assert.ok(!JSON.stringify(env.DB.raw.prepare('SELECT * FROM enroll_codes').all()).includes(code.replace(/-/g, '')), 'code never stored');
});

test('wrong, expired or missing codes are refused', async () => {
  const env = setup();
  assert.equal((await post(env, '/api/v1/register', { code: 'AAAA-BBBB-CCCC', name: 'x' })).status, 403);
  assert.equal((await post(env, '/api/v1/register', { name: 'x' })).status, 400);
  const code = await makeCode(env);
  env.DB.raw.prepare("UPDATE enroll_codes SET expires_at = '2020-01-01T00:00:00Z'").run();
  assert.equal((await post(env, '/api/v1/register', { code, name: 'x' })).status, 403);
  assert.equal((await call(env, '/api/v1/register', { method: 'POST', body: 'not json' })).status, 400);
  assert.equal((await call(env, '/api/v1/register', { method: 'POST', body: 'x'.repeat(70000) })).status, 413);
});

test('check-in records version, health, tamper and error reports, and cleans what it is sent', async () => {
  const env = setup();
  const s = await join(env);
  const r = await post(env, '/api/v1/checkin', {
    version: '2026.11.0', channel: 'test', health: { ok: 43, warn: 1, fail: 0 }, tamper: 'changed',
    errors: [{ at: '2026-10-28T05:00:00Z', area: 'usb helper', text: 'stick\nnot mounted', count: 3 }, { text: '' }, 'junk', { text: 'x'.repeat(900) }],
    extra: 'ignored',
  }, auth(s));
  assert.equal(r.status, 200);
  const out = await r.json();
  assert.equal(out.ok, true);
  assert.equal(out.next_checkin_hours, 24);
  assert.equal(out.errors_received, 2);
  const st = env.DB.raw.prepare('SELECT * FROM stations').get();
  assert.equal(st.channel, 'test');
  assert.equal(st.tamper, 'changed');
  assert.deepEqual(JSON.parse(st.health), { ok: 43, warn: 1, fail: 0 });
  const errs = env.DB.raw.prepare('SELECT * FROM error_reports ORDER BY id').all();
  assert.equal(errs[0].text, 'stick not mounted');
  assert.equal(errs[0].count, 3);
  assert.equal(errs[1].text.length, 300);
  // nonsense values become safe defaults
  await age(env, s.station_id);
  await post(env, '/api/v1/checkin', { channel: 'beta', tamper: 'maybe', health: { ok: -5, warn: 'x', fail: 1.5 } }, auth(s));
  const st2 = env.DB.raw.prepare('SELECT * FROM stations').get();
  assert.equal(st2.channel, 'stable');
  assert.equal(st2.tamper, 'unknown');
  assert.deepEqual(JSON.parse(st2.health), { ok: 0, warn: 0, fail: 0 });
  assert.equal(env.DB.raw.prepare('SELECT COUNT(*) AS n FROM checkins').get().n, 2);
});

test('at most 50 error reports per check-in', async () => {
  const env = setup();
  const s = await join(env);
  const errors = Array.from({ length: 80 }, (_, i) => ({ text: 'e' + i }));
  const out = await (await post(env, '/api/v1/checkin', { errors }, auth(s))).json();
  assert.equal(out.errors_received, 50);
});

test('check-ins closer than a minute apart are told to wait', async () => {
  const env = setup();
  const s = await join(env);
  assert.equal((await post(env, '/api/v1/checkin', {}, auth(s))).status, 200);
  const r = await post(env, '/api/v1/checkin', {}, auth(s));
  assert.equal(r.status, 429);
  assert.ok(Number(r.headers.get('retry-after')) > 0);
});

test('a bad or cancelled key cannot check in', async () => {
  const env = setup();
  const s = await join(env);
  assert.equal((await post(env, '/api/v1/checkin', {}, { authorization: `Station ${s.station_id}:${'0'.repeat(64)}` })).status, 401);
  assert.equal((await post(env, '/api/v1/checkin', {}, { authorization: 'Bearer nope' })).status, 401);
  assert.equal((await post(env, '/api/v1/checkin', {})).status, 401);
  // typing anything but CANCEL changes nothing
  await adminPost(env, '/admin/cancel', { station_id: s.station_id, confirm: 'yes' });
  assert.equal((await post(env, '/api/v1/checkin', {}, auth(s))).status, 200);
  await age(env, s.station_id);
  const page = await (await adminPost(env, '/admin/cancel', { station_id: s.station_id, confirm: 'CANCEL' })).text();
  assert.match(page, /cancelled/);
  assert.equal((await post(env, '/api/v1/checkin', {}, auth(s))).status, 401);
  const logRows = env.DB.raw.prepare('SELECT action FROM admin_log').all().map((r) => r.action);
  assert.deepEqual(logRows.filter((a) => a === 'cancel'), ['cancel'], 'only the real cancel is logged');
});

test('the admin page shows stations and errors, escapes what stations send, and Seen clears errors', async () => {
  const env = setup();
  const s = await join(env, '<script>alert(1)</script>', 'pi');
  await post(env, '/api/v1/checkin', { version: '2026.11.0', health: { ok: 5, warn: 0, fail: 2 }, errors: [{ area: '<b>', text: '<img src=x onerror=alert(1)>' }] }, auth(s));
  const html = await (await call(env, '/admin', { headers: { 'cf-access-jwt-assertion': await token() } })).text();
  assert.ok(!html.includes('<script>alert'), 'name escaped');
  assert.ok(!html.includes('<img src=x'), 'error text escaped');
  assert.match(html, /&lt;img src=x/);
  assert.match(html, /2 FAIL/);
  assert.match(html, /just now/);
  await adminPost(env, '/admin/seen', { station_id: s.station_id });
  const html2 = await (await call(env, '/admin', { headers: { 'cf-access-jwt-assertion': await token() } })).text();
  assert.match(html2, /New error reports<\/h2><p class="muted">None\./);
});

test('esc covers the five characters', () => {
  assert.equal(esc(`<a href="x">'&'</a>`), '&lt;a href=&quot;x&quot;&gt;&#39;&amp;&#39;&lt;/a&gt;');
});

test.after(() => { globalThis.fetch = realFetch; });

// ---------- 2026.11.1 (5 Nov 2026) ----------
async function adminGet(env, path) {
  return call(env, path, { headers: { 'cf-access-jwt-assertion': await token() } });
}

test('check-in stores who the station is (site, place, calls) and the admin page shows it, escaped', async () => {
  const env = setup();
  const s = await join(env);
  const r = await post(env, '/api/v1/checkin', { version: '2026.11.1', channel: 'test', health: { ok: 3 }, tamper: 'ok', errors: [],
    station: { site: 'Simi <b>Shelter</b>', place: 'Simi Valley', call: 'kj6ttn', tactical: 'simieoc', pat_call: 'KJ6TTN' } }, auth(s));
  assert.equal(r.status, 200);
  const row = env.DB.raw.prepare('SELECT site, place, call_sign, tactical, pat_call FROM stations WHERE id = ?').get(s.station_id);
  assert.deepEqual({ ...row }, { site: 'Simi <b>Shelter</b>', place: 'Simi Valley', call_sign: 'KJ6TTN', tactical: 'SIMIEOC', pat_call: 'KJ6TTN' });
  const html = await (await adminGet(env, '/admin')).text();
  assert.ok(html.includes('Simi &lt;b&gt;Shelter&lt;/b&gt;, Simi Valley'), 'site shown, escaped');
  assert.ok(html.includes('KJ6TTN · tactical SIMIEOC'), 'calls shown; Pat call left out when it is the same');
  assert.ok(html.includes('TEST'), 'test station marked');
  assert.ok(html.includes('/admin/log?station='), 'log link for a test station');
});

test('a TEST station sends its daily log; the admin log page shows it escaped; old logs are cleared after 90 days', async () => {
  const env = setup();
  const s = await join(env);
  env.DB.raw.prepare("INSERT INTO station_logs (station_id, received_at, kind, text) VALUES (?, '2020-01-01T00:00:00Z', 'daily', 'old')").run(s.station_id);
  const r = await post(env, '/api/v1/log', { kind: 'daily', text: '# Test station log\n<script>x</script>' }, auth(s));
  assert.equal(r.status, 200);
  assert.equal(env.DB.raw.prepare('SELECT COUNT(*) AS n FROM station_logs').get().n, 1, 'the 2020 log is gone');
  const html = await (await adminGet(env, '/admin/log?station=' + s.station_id)).text();
  assert.ok(html.includes('&lt;script&gt;x&lt;/script&gt;') && !html.includes('<script>x'), 'escaped');
  assert.equal((await post(env, '/api/v1/log', { text: 'x' }, { authorization: 'Bearer nope' })).status, 401);
  assert.equal((await post(env, '/api/v1/log', { text: 'x'.repeat(210 * 1024) }, auth(s))).status, 413);
  assert.equal((await call(env, '/admin/log?station=' + s.station_id)).status, 403, 'log page needs the admin login');
});

test('release: a joined station gets a short-lived link for its channel; R&D needs the key', async () => {
  const env = setup({ GITHUB_TOKEN: 'ghp_test', GITHUB_REPO: 'owner/repo' });
  const s = await join(env);
  const seen = [];
  const before = globalThis.fetch;
  globalThis.fetch = async (url, init = {}) => {
    seen.push([String(url), init.headers && init.headers.authorization]);
    if (String(url).includes('/git/matching-refs/tags/')) return new Response('[]');
    if (String(url).endsWith('/commits/dev')) return new Response(JSON.stringify({ sha: 'abc123' }));
    if (String(url).endsWith('/tarball/abc123')) return new Response(null, { status: 302, headers: { location: 'https://codeload.example/abc123?token=short' } });
    return before(url, init);
  };
  try {
    const r = await call(env, '/api/v1/release?channel=test', { headers: auth(s) });
    assert.equal(r.status, 200);
    const b = await r.json();
    assert.deepEqual([b.branch, b.commit, b.url], ['dev', 'abc123', 'https://codeload.example/abc123?token=short']);
    assert.ok(seen.every(([, a]) => a === 'Bearer ghp_test'), 'token sent only to GitHub');
    assert.ok(!JSON.stringify(b).includes('ghp_test'), 'token never given to the station');
    assert.equal(env.DB.raw.prepare('SELECT COUNT(*) AS n FROM downloads').get().n, 1, 'download recorded');
    // 26 Dec 2026: Stable and Field Test need no code; R&D does; a wrong key is still refused
    _resetOpenRelease();
    const open = await call(env, '/api/v1/release?channel=test');
    assert.equal(open.status, 200, 'no key: Field Test is open');
    assert.equal((await open.json()).commit, 'abc123');
    const n = seen.length;
    assert.equal((await call(env, '/api/v1/release?channel=test')).status, 200);
    assert.equal(seen.length, n, 'a second open ask within a minute does not go to GitHub');
    assert.equal(env.DB.raw.prepare('SELECT COUNT(*) AS n FROM downloads').get().n, 1, 'an open download is not tied to a station');
    assert.equal((await call(env, '/api/v1/release?channel=rd')).status, 401, 'R&D: no key, no link');
    assert.equal((await call(env, '/api/v1/release?channel=test', { headers: { authorization: `Station ${s.station_id}:${'0'.repeat(64)}` } })).status, 401, 'a wrong key is refused');
    _resetOpenRelease();
  } finally { globalThis.fetch = before; }
  const env2 = setup();
  const s2 = await join(env2);
  assert.equal((await call(env2, '/api/v1/release', { headers: auth(s2) })).status, 503, 'not set up: says so');
});

test('2026.11.2: an admin form from our own page is accepted even when the browser sends Origin: null', async () => {
  const env = setup();
  const tok = await token();
  const mk = (headers) => call(env, '/admin/enroll', { method: 'POST', headers: { 'cf-access-jwt-assertion': tok,
    'content-type': 'application/x-www-form-urlencoded', ...headers }, body: 'label=QTH' });
  let r = await mk({ origin: 'null', 'sec-fetch-site': 'same-origin' });
  assert.equal(r.status, 200, 'own form with Origin null is accepted');
  assert.ok((await r.text()).includes('QTH'));
  r = await mk({ origin: 'null', 'sec-fetch-site': 'cross-site' });
  assert.equal(r.status, 403, 'another site is still refused');
  r = await mk({ origin: 'https://evil.example' });
  assert.equal(r.status, 403, 'a foreign Origin is refused');
  r = await mk({});
  assert.equal(r.status, 403, 'no Origin and no Sec-Fetch-Site: refused');
  const page = await call(env, '/admin', { headers: { 'cf-access-jwt-assertion': tok } });
  assert.equal(page.headers.get('referrer-policy'), 'same-origin');
});

test('2026.11.3: tamper "off" is kept as off; anything unknown stays unknown', async () => {
  const env = setup();
  const s = await join(env);
  await post(env, '/api/v1/checkin', { version: 'v', channel: 'test', health: {}, tamper: 'off', errors: [] }, auth(s));
  assert.equal(env.DB.raw.prepare('SELECT tamper FROM stations WHERE id = ?').get(s.station_id).tamper, 'off');
  const s2 = await join(env, 'Other');
  await post(env, '/api/v1/checkin', { version: 'v', channel: 'test', health: {}, tamper: 'weird', errors: [] }, auth(s2));
  assert.equal(env.DB.raw.prepare('SELECT tamper FROM stations WHERE id = ?').get(s2.station_id).tamper, 'unknown');
});

test('2026.11.4: /get-server.sh hands out the installer for the channel, token never leaves the hub', async () => {
  const env = setup({ GITHUB_TOKEN: 'ghp_test', GITHUB_REPO: 'owner/repo' });
  const before = globalThis.fetch; const seen = [];
  globalThis.fetch = async (url, init = {}) => {
    seen.push(String(url));
    if (String(url).includes('/contents/setup/get-server.sh?ref=dev')) return new Response('#!/usr/bin/env bash\necho dev installer\n');
    if (String(url).includes('/contents/setup/get-server.sh?ref=stable')) return new Response('#!/usr/bin/env bash\necho stable installer\n');
    return before(url, init);
  };
  try {
    let r = await call(env, '/get-server.sh?channel=test');
    assert.equal(r.status, 200);
    const body = await r.text();
    assert.ok(body.includes('dev installer') && !body.includes('ghp_test'));
    r = await call(env, '/get-server.sh');
    assert.ok((await r.text()).includes('stable installer'), 'stable by default');
  } finally { globalThis.fetch = before; }
  assert.equal((await call(setup(), '/get-server.sh')).status, 503, 'not set up: says so');
});

test('2026.11.8: /join is a short script that runs the test installer with --join, reading the keyboard', async () => {
  const r = await call(setup(), '/join');
  assert.equal(r.status, 200);
  const body = await r.text();
  assert.ok(body.includes('/get-server.sh?channel=test'), 'test channel by default');
  assert.ok(body.includes('exec bash get-server.sh --join <&2'), 'questions read the real terminal, not the pipe (tmux refuses /dev/tty)');
  assert.ok(/join_main\(\) \{[\s\S]*\}\njoin_main\n$/.test(body), 'runs only once fully received');
  assert.ok(!body.includes('ghp_'), 'no secrets');
  assert.ok((await (await call(setup(), '/join?channel=stable')).text()).includes('channel=stable'));
});

test('2026.11.9: station names ignore capitals: sorted that way, and two that differ only in capitals are marked', async () => {
  const env = setup();
  env.DB.raw.prepare("INSERT INTO stations (id, name, kind, key_hash, created_at) VALUES ('st_aaaaaaaaaaaaaaaa', 'Simi Eoc Pi', 'pi', 'x', '2026-11-06T00:00:00Z')").run();
  env.DB.raw.prepare("INSERT INTO stations (id, name, kind, key_hash, created_at) VALUES ('st_bbbbbbbbbbbbbbbb', 'Simi EOC Pi', 'pi', 'x', '2026-11-06T00:00:00Z')").run();
  env.DB.raw.prepare("INSERT INTO stations (id, name, kind, key_hash, created_at) VALUES ('st_cccccccccccccccc', 'apple', 'pi', 'x', '2026-11-06T00:00:00Z')").run();
  const html = await (await adminGet(env, '/admin')).text();
  assert.equal((html.match(/same name as another station/g) || []).length, 2);
  assert.ok(html.indexOf('apple') < html.indexOf('Simi Eoc Pi'), 'lower-case names sort with the rest');
});

test('2026.11.10: /card hands out the card file named vendor-data; rename; cancel an unused code; GET of a button address goes to /admin', async () => {
  const env = setup({ GITHUB_TOKEN: 'ghp_test', GITHUB_REPO: 'owner/repo' });
  const before = globalThis.fetch;
  globalThis.fetch = async (url, init = {}) => String(url).includes('/contents/setup/card/vendor-data?ref=dev') ? new Response('#!/bin/sh\necho card\n') : before(url, init);
  try {
    const r = await call(env, '/card');
    assert.equal(r.status, 200);
    assert.ok((r.headers.get('content-disposition') || '').includes('filename="vendor-data"'));
    const body = await r.text();
    assert.ok(body.includes('echo card') && !body.includes('ghp_test'));
  } finally { globalThis.fetch = before; }
  const s = await join(env);
  let html = await (await adminPost(env, '/admin/rename', { station_id: s.station_id, name: 'Simi EOC Pi' })).text();
  assert.ok(html.includes('Renamed to <b>Simi EOC Pi</b>'));
  assert.equal(env.DB.raw.prepare('SELECT name FROM stations WHERE id = ?').get(s.station_id).name, 'Simi EOC Pi');
  html = await (await adminPost(env, '/admin/enroll', { label: 'spare' })).text();
  const code = html.match(/class="code">([A-Z0-9-]+)</)[1];
  const hash = env.DB.raw.prepare("SELECT code_hash FROM enroll_codes WHERE label = 'spare'").get().code_hash;
  html = await (await adminPost(env, '/admin/code-cancel', { code: hash })).text();
  assert.ok(html.includes('join code is cancelled'));
  const reg = await post(env, '/api/v1/register', { code, name: 'x', kind: 'pi', version: 'v' });
  assert.equal(reg.status, 403, 'a cancelled code no longer joins');
  const g = await adminGet(env, '/admin/seen');
  assert.equal(g.status, 303); assert.equal(g.headers.get('location'), '/admin');
  const p = await adminGet(env, '/admin');
  assert.ok(p.headers.get('content-security-policy').includes('cloudflareaccess.com'));
});

// ---------- 2026.11.5: every install reports ----------
const instId = () => 'in_' + Buffer.from(crypto.getRandomValues(new Uint8Array(8))).toString('hex');
const instKey = () => Buffer.from(crypto.getRandomValues(new Uint8Array(32))).toString('hex');
const iauth = (id, key) => ({ authorization: `Install ${id}:${key}` });
const ageInstall = (env, id) => env.DB.raw.prepare("UPDATE installs SET last_seen_at = '2026-01-01T00:00:00Z' WHERE id = ?").run(id);
const EVENTS = { totals: { filed: 3, sent: 1, failed: 1, stuck: 1, waiting: 1, oldest_waiting_hours: 26.5 },
  events: [{ msg: '445', stage: 'filed', at: '2026-11-05T20:00:00Z', form: 'Quick Welfare', precedence: 'W' },
    { msg: '445', stage: 'post_failed', at: '2026-11-05T20:01:00Z', detail: 'Pat <b>not</b> answering' },
    { msg: '446', stage: 'filed', at: '2026-11-05T20:02:00Z' }, { msg: '446', stage: 'sent', at: '2026-11-05T21:00:00Z', winlink_id: 'ABC123DEF456' },
    { msg: 'x', stage: 'made-up', at: '2026-11-05T20:00:00Z' }] };

test('2026.11.5: any install reports with its own ID and key; the first report registers it; the key must match after', async () => {
  const env = setup();
  const id = instId(), key = instKey();
  const r = await post(env, '/api/v1/report', { version: '2026.11.1', tier: 'stable', kind: 'pi', install: { method: 'stick', installed_at: '2026-11-06' },
    health: { ok: 9, warn: 1, fail: 0 }, errors: [{ area: 'Pat', text: 'Pat stopped', context: 'line 1\nline 2' }], hardware: { model: 'Raspberry Pi 5', disk_free_gb: 40 },
    features: { library: true, translator: false }, messages: EVENTS }, iauth(id, key));
  assert.equal(r.status, 200);
  assert.equal((await r.json()).tier, 'stable');
  const row = env.DB.raw.prepare('SELECT * FROM installs WHERE id = ?').get(id);
  assert.equal(row.version, '2026.11.1');
  assert.equal(row.kind, 'pi');
  assert.equal(row.method, 'stick');
  assert.notEqual(row.key_hash, key);
  assert.ok(!JSON.stringify(env.DB.raw.prepare('SELECT * FROM installs').all()).includes(key), 'key never stored');
  assert.equal(JSON.parse(row.messages).stuck, 1);
  assert.equal(env.DB.raw.prepare('SELECT COUNT(*) AS n FROM message_events').get().n, 0, 'stable sends totals only, no message stages');
  assert.match(env.DB.raw.prepare('SELECT text FROM error_reports WHERE station_id = ?').get(id).text, /Pat stopped\nline 1/);
  assert.equal(env.DB.raw.prepare('SELECT filed FROM daily_totals WHERE install_id = ?').get(id).filed, 3);
  ageInstall(env, id);
  assert.equal((await post(env, '/api/v1/report', { tier: 'stable' }, iauth(id, instKey()))).status, 401, 'another key for the same ID is refused');
  assert.equal((await post(env, '/api/v1/report', { tier: 'stable' }, iauth(id, key))).status, 200);
  assert.equal((await post(env, '/api/v1/report', { tier: 'stable' }, iauth(id, key))).status, 429, 'too soon');
  assert.equal((await post(env, '/api/v1/report', { tier: 'stable' }, { authorization: 'Install nope' })).status, 401);
});

test('2026.11.5: a stable install never stores site, call signs or a log; a test install stores all, with message stages', async () => {
  const env = setup();
  const a = instId(), ka = instKey();
  await post(env, '/api/v1/report', { tier: 'stable', station: { site: 'Simi Shelter', call: 'kj6ttn' }, log: 'secret log' }, iauth(a, ka));
  const ra = env.DB.raw.prepare('SELECT * FROM installs WHERE id = ?').get(a);
  assert.equal(ra.site, '');
  assert.equal(ra.call_sign, '');
  assert.equal(env.DB.raw.prepare('SELECT COUNT(*) AS n FROM station_logs').get().n, 0);
  const b = instId(), kb = instKey();
  const r = await post(env, '/api/v1/report', { tier: 'test', version: '2026.11.1-test', station: { site: 'Simi Shelter', place: 'Simi Valley', call: 'kj6ttn', tactical: 'simish' },
    log: '# Test station log', messages: EVENTS }, iauth(b, kb));
  assert.equal((await r.json()).tier, 'test');
  const rb = env.DB.raw.prepare('SELECT * FROM installs WHERE id = ?').get(b);
  assert.equal(rb.call_sign, 'KJ6TTN');
  assert.equal(rb.tactical, 'SIMISH');
  assert.equal(env.DB.raw.prepare('SELECT COUNT(*) AS n FROM station_logs WHERE station_id = ?').get(b).n, 1);
  assert.equal(env.DB.raw.prepare('SELECT COUNT(*) AS n FROM message_events WHERE install_id = ?').get(b).n, 4, 'made-up stage dropped');
  ageInstall(env, b);
  await post(env, '/api/v1/report', { tier: 'test', messages: EVENTS }, iauth(b, kb));
  assert.equal(env.DB.raw.prepare('SELECT COUNT(*) AS n FROM message_events WHERE install_id = ?').get(b).n, 4, 'the same stage sent twice is kept once');
  assert.equal((await post(env, '/api/v1/report', { tier: 'test', log: 'x'.repeat(300 * 1024) }, iauth(instId(), instKey()))).status, 413);
});

test('2026.11.5: one address can register at most 10 new installs a day', async () => {
  const env = setup();
  for (let i = 0; i < 10; i++) {
    const r = await post(env, '/api/v1/report', { tier: 'stable' }, { ...iauth(instId(), instKey()), 'cf-connecting-ip': '203.0.113.9' });
    assert.equal(r.status, 200);
  }
  assert.equal((await post(env, '/api/v1/report', { tier: 'stable' }, { ...iauth(instId(), instKey()), 'cf-connecting-ip': '203.0.113.9' })).status, 429);
  assert.equal((await post(env, '/api/v1/report', { tier: 'stable' }, { ...iauth(instId(), instKey()), 'cf-connecting-ip': '198.51.100.1' })).status, 200, 'another address is fine');
  assert.ok(!JSON.stringify(env.DB.raw.prepare('SELECT * FROM new_install_ips').all()).includes('203.0.113.9'), 'addresses stored scrambled');
});

test('2026.11.5: a joined station\'s check-in carries its install, messages, hardware; admin shows counts, unnamed stations and messages', async () => {
  const env = setup();
  const s = await join(env);
  const id = instId();
  const r = await post(env, '/api/v1/checkin', { version: '2026.11.1-test', channel: 'test', health: { ok: 5, warn: 0, fail: 1 }, tamper: 'off',
    station: { site: 'Simi QTH' }, install: { id, method: 'setup', installed_at: '2026-10-21' }, hardware: { model: 'NUC' }, messages: EVENTS }, auth(s));
  assert.equal(r.status, 200);
  const row = env.DB.raw.prepare('SELECT * FROM installs WHERE id = ?').get(id);
  assert.equal(row.station_id, s.station_id);
  assert.equal(row.tier, 'code');
  assert.equal(row.key_hash, null);
  // The same install later reports without the code (left the hub): its own key is accepted the first time.
  ageInstall(env, id);
  assert.equal((await post(env, '/api/v1/report', { tier: 'test' }, iauth(id, instKey()))).status, 200);
  const other = instId();
  await post(env, '/api/v1/report', { tier: 'stable', version: '2026.11.1', messages: EVENTS }, iauth(other, instKey()));
  const html = await (await adminGet(env, '/admin')).text();
  assert.match(html, /Station counts/);
  assert.match(html, /Named \(with a code\): <b>1<\/b>/);
  assert.match(html, /Unnamed stations/);
  assert.ok(html.includes(other), 'the unnamed install is listed');
  assert.match(html, /1 stuck/);
  const msgs = await (await adminGet(env, '/admin/messages?install=' + id)).text();
  assert.match(msgs, /445/);
  assert.ok(msgs.includes('Pat &lt;b&gt;not&lt;/b&gt; answering'), 'escaped');
  assert.match(msgs, /ABC123DEF456/);
  assert.equal((await call(env, '/admin/messages?install=' + id)).status, 403, 'needs the admin login');
});

test('2026.11.5: a release with problems on 3 or more stations is flagged', async () => {
  const env = setup();
  for (let i = 0; i < 3; i++) await post(env, '/api/v1/report', { tier: 'stable', version: '2026.11.9', health: { ok: 1, warn: 0, fail: 2 } }, iauth(instId(), instKey()));
  const html = await (await adminGet(env, '/admin')).text();
  assert.match(html, /Problems on several stations in the last 2 days: 2026\.11\.9 on 3 stations/);
});

test('2026.11.5: keeping rules: detail 90 days, totals 2 years, unnamed installs go 90 days after last seen, named ones stay', async () => {
  const env = setup();
  const s = await join(env);
  const db = env.DB.raw;
  db.prepare("INSERT INTO installs (id, created_at, last_seen_at) VALUES ('in_00000000000000aa', '2020-01-01', '2020-01-01')").run();
  db.prepare("INSERT INTO installs (id, created_at, last_seen_at, station_id) VALUES ('in_00000000000000bb', '2020-01-01', '2020-01-01', ?)").run(s.station_id);
  db.prepare("INSERT INTO message_events (install_id, msg, stage, at, received_at) VALUES ('in_00000000000000bb', '1', 'filed', '2020-01-01T00:00:00Z', '2020-01-01T00:00:00Z')").run();
  db.prepare("INSERT INTO daily_totals (day, install_id) VALUES ('2020-01-01', 'in_00000000000000bb')").run();
  const recent = new Date(Date.now() - 400 * 86400 * 1000).toISOString().slice(0, 10);
  db.prepare("INSERT INTO daily_totals (day, install_id) VALUES (?, 'in_00000000000000bb')").run(recent);
  assert.equal(await tidy(env), true);
  assert.equal(await tidy(env), false, 'once a day');
  assert.equal(db.prepare("SELECT COUNT(*) AS n FROM installs WHERE id = 'in_00000000000000aa'").get().n, 0, 'old unnamed install removed');
  assert.equal(db.prepare("SELECT COUNT(*) AS n FROM installs WHERE id = 'in_00000000000000bb'").get().n, 1, 'named one kept');
  assert.equal(db.prepare('SELECT COUNT(*) AS n FROM message_events').get().n, 0);
  assert.deepEqual(db.prepare('SELECT day FROM daily_totals').all().map((r) => r.day), [recent], 'a 400-day-old total is kept, a 2020 one is not');
});

test('2026.11.6: the kind comes from the check-in; "other" never overwrites a known kind', async () => {
  const env = setup();
  const s = await join(env, 'Laptop station', 'other');
  await post(env, '/api/v1/checkin', { version: 'x', kind: 'gobox' }, auth(s));
  assert.equal(env.DB.raw.prepare('SELECT kind FROM stations WHERE id = ?').get(s.station_id).kind, 'gobox');
  age(env, s.station_id);
  await post(env, '/api/v1/checkin', { version: 'x', kind: 'other' }, auth(s));
  assert.equal(env.DB.raw.prepare('SELECT kind FROM stations WHERE id = ?').get(s.station_id).kind, 'gobox');
});

test('2026.11.7: a Batch unlock code works once, for its own station only; Lock batch locks it at the next check-in', async () => {
  const env = setup();
  const a = await join(env, 'Steve station', 'pi');
  const b = await join(env, 'Other station', 'qth');
  // before any code: locked, and a guess is refused
  let r = await post(env, '/api/v1/batch-unlock', { code: 'ABCD-EFGH-JKMN' }, auth(a));
  assert.equal(r.status, 403);
  let ci = await (await post(env, '/api/v1/checkin', { version: '2026.11.4-test' }, auth(a))).json();
  assert.equal(ci.batch, 'none');
  // the owner makes a code for station a
  const html = await (await adminPost(env, '/admin/batch-code', { station_id: a.station_id })).text();
  const m = html.match(/class="code">([A-Z0-9-]+)</);
  assert.ok(m, 'code shown once');
  const code = m[1];
  assert.ok(!JSON.stringify(env.DB.raw.prepare('SELECT * FROM batch_unlocks').all()).includes(code.replace(/-/g, '')), 'code stored hashed');
  // another station cannot use it
  r = await post(env, '/api/v1/batch-unlock', { code }, auth(b));
  assert.equal(r.status, 403, 'not for another station');
  // nobody without a key
  r = await post(env, '/api/v1/batch-unlock', { code }, {});
  assert.equal(r.status, 401);
  // station a: lower case and spaces are fine
  r = await post(env, '/api/v1/batch-unlock', { code: code.toLowerCase().replace(/-/g, ' ') }, auth(a));
  assert.equal(r.status, 200);
  assert.deepEqual(await r.json(), { ok: true, batch: 'unlocked' });
  await age(env, a.station_id);
  ci = await (await post(env, '/api/v1/checkin', { version: '2026.11.4-test' }, auth(a))).json();
  assert.equal(ci.batch, 'unlocked');
  let page = await (await call(env, '/admin', { headers: { 'cf-access-jwt-assertion': await token() } })).text();
  assert.match(page, /Batch: <span class="warn">unlocked<\/span>/);
  assert.match(page, /Lock batch/);
  // the owner locks it again: the next check-in says so
  await adminPost(env, '/admin/batch-lock', { station_id: a.station_id });
  await age(env, a.station_id);
  ci = await (await post(env, '/api/v1/checkin', { version: '2026.11.4-test' }, auth(a))).json();
  assert.equal(ci.batch, 'locked');
  // the old code no longer unlocks it
  r = await post(env, '/api/v1/batch-unlock', { code }, auth(a));
  assert.equal(r.status, 403);
  // an expired code is refused
  const html2 = await (await adminPost(env, '/admin/batch-code', { station_id: b.station_id })).text();
  const code2 = html2.match(/class="code">([A-Z0-9-]+)</)[1];
  env.DB.raw.prepare("UPDATE batch_unlocks SET expires_at = '2020-01-01T00:00:00Z' WHERE station_id = ?").run(b.station_id);
  r = await post(env, '/api/v1/batch-unlock', { code: code2 }, auth(b));
  assert.equal(r.status, 403, 'expired');
});

test('2026.11.11: latest tells a joined station the newest version and what is new', async () => {
  _resetLatestCache();
  const env = setup({ GITHUB_TOKEN: 'ghp_test', GITHUB_REPO: 'owner/repo' });
  const s = await join(env);
  let calls = 0;
  const before = globalThis.fetch;
  globalThis.fetch = async (url, init = {}) => {
    const u = String(url);
    if (u.startsWith('https://api.github.com/')) calls++;
    if (u.includes('/git/matching-refs/tags/test-')) return new Response(JSON.stringify([
      { ref: 'refs/tags/test-2026.11.5', object: { sha: 'old111', type: 'commit' } },
      { ref: 'refs/tags/test-2026.11.6', object: { sha: 'def456', type: 'commit' } }]));
    if (u.endsWith('/commits/dev')) return new Response(JSON.stringify({ sha: 'unsigned-head' }));
    if (u.includes('/contents/winlink_forms/VERSION?ref=def456')) return new Response('2026.11.6-test\n');
    if (u.includes('/contents/docs/WHATS-NEW.md?ref=def456')) return new Response('# What\'s new\n\n## 2026.11.6-test\n- Update pill\n- Fix A\n\n## 2026.11.5-test\n- Older\n');
    return before(url, init);
  };
  try {
    const r = await call(env, '/api/v1/latest?channel=test', { headers: auth(s) });
    assert.equal(r.status, 200);
    const b = await r.json();
    assert.deepEqual([b.version, b.commit, b.tag], ['2026.11.6-test', 'def456', 'test-2026.11.6'], 'the newest signed tag, not the branch head');
    assert.deepEqual(b.notes, [{ version: '2026.11.6-test', items: ['Update pill', 'Fix A'] }, { version: '2026.11.5-test', items: ['Older'] }]);
    const n = calls;
    await call(env, '/api/v1/latest?channel=test', { headers: auth(s) });
    assert.equal(calls, n, 'second ask within 10 minutes is answered from memory');
    assert.equal((await call(env, '/api/v1/latest?channel=test')).status, 200, 'no key: Field Test is open (26 Dec 2026)');
    assert.equal((await call(env, '/api/v1/latest?channel=rd')).status, 401, 'R&D needs a join code');
    assert.equal((await call(env, '/api/v1/latest?channel=test', { headers: { authorization: 'Bearer nope' } })).status, 401, 'a wrong key is refused');
  } finally { globalThis.fetch = before; _resetLatestCache(); }
  assert.deepEqual(parseWhatsNew('junk\n- not under a heading\n## 2026.11.1\n* star item'), [{ version: '2026.11.1', items: ['star item'] }]);
});

test('2026.11.11: the newest release tag wins by version number, not by name order', () => {
  const refs = [{ ref: 'refs/tags/test-2026.11.9', object: { sha: 'a' } }, { ref: 'refs/tags/test-2026.11.10', object: { sha: 'b' } },
    { ref: 'refs/tags/stable-2026.12.1', object: { sha: 'c' } }, { ref: 'refs/tags/test-2026.11.11-junk', object: { sha: 'd' } }];
  assert.equal(newestTag(refs, 'test').tag, 'test-2026.11.10');
  assert.equal(newestTag(refs, 'stable').sha, 'c');
  assert.equal(newestTag([], 'test'), null);
  // dated versions with a same-day number (.1, .2): the 4th number counts, missing = 0
  const dated = [{ ref: 'refs/tags/test-2026.11.09' }, { ref: 'refs/tags/test-2026.11.09.2' }, { ref: 'refs/tags/test-2026.11.09.1' },
                 { ref: 'refs/tags/test-2026.11.8' }];
  assert.equal(newestTag(dated, 'test').tag, 'test-2026.11.09.2');
  assert.equal(newestTag(dated.concat([{ ref: 'refs/tags/test-2026.11.10' }]), 'test').tag, 'test-2026.11.10');
  assert.deepEqual(parseWhatsNew('## 2026.11.09.1-test\n- A\n## 2026.11.09-test\n- B').map(x => x.version),
                   ['2026.11.09.1-test', '2026.11.09-test']);
});

// ---------- 2026.11.12: sign-up for a join code ----------
const GOOD = { name: 'Pat Tester', email: 'Pat@Example.org', call: 'kj6abc', affiliation: 'ARES', affiliation_other: '', group: 'Simi ARES',
  state: 'California', news: 'yes', channel: 'stable' };
const signupPost = (env, fields, headers = {}) => call(env, '/signup', { method: 'POST',
  headers: { 'content-type': 'application/x-www-form-urlencoded', 'cf-connecting-ip': '203.0.113.5', ...headers }, body: new URLSearchParams(fields).toString() });
const adminHtml = async (env) => (await call(env, '/admin', { headers: { 'cf-access-jwt-assertion': await token() } })).text();
const outbox = (env) => env.DB.raw.prepare('SELECT * FROM outbox ORDER BY id').all();
const codeIn = (text) => (String(text).match(/Your join code: ([A-Z2-9]{4}-[A-Z2-9]{4}-[A-Z2-9]{4})/) || [])[1];

test('2026.11.12: the sign-up page is public, mobile-friendly, has every affiliation and state, stable ticked', async () => {
  const env = setup();
  const r = await call(env, '/signup');
  assert.equal(r.status, 200);
  const h = await r.text();
  assert.match(h, /name="viewport"/);
  for (const a of ['ACS (Auxiliary Communications Service)', 'ARES', 'RACES', 'CERT', 'Amateur radio club', 'Individual ham radio operator',
    'Government agency or EOC', 'Relief organization (Red Cross, Salvation Army...)', 'Other']) assert.ok(h.includes(`<option>${esc(a)}</option>`), a);
  assert.ok(h.includes('<option>Outside the US</option>') && h.includes('<option>Wyoming</option>'));
  assert.match(h, /value="stable" checked/);
  assert.ok(!h.includes('turnstile'), 'no Turnstile widget when it is not set up');
});

test('2026.11.12: form validation, and the ham call sign rule', async () => {
  const f = (o) => checkSignup(new URLSearchParams({ ...GOOD, ...o }));
  assert.deepEqual(f({}).errors, []);
  assert.equal(f({}).v.email, 'pat@example.org');
  assert.equal(f({}).v.call, 'KJ6ABC');
  assert.ok(f({ name: '' }).errors.length);
  assert.ok(f({ email: 'not-an-email' }).errors.length);
  assert.ok(f({ affiliation: 'Pirates' }).errors.length);
  assert.ok(f({ state: 'Atlantis' }).errors.length);
  assert.ok(f({ affiliation: 'Other', call: '' }).errors.some((e) => /Other/.test(e)), 'Other needs its box');
  assert.deepEqual(f({ affiliation: 'Other', affiliation_other: 'Church shelter team', call: '' }).errors, []);
  for (const a of ['ACS (Auxiliary Communications Service)', 'ARES', 'RACES', 'Amateur radio club', 'Individual ham radio operator'])
    assert.ok(f({ affiliation: a, call: '' }).errors.some((e) => /call sign is needed/.test(e)), a + ' needs a call sign');
  for (const a of ['CERT', 'Government agency or EOC', 'Relief organization (Red Cross, Salvation Army...)'])
    assert.deepEqual(f({ affiliation: a, call: '' }).errors, [], a + ' does not');
  assert.ok(f({ call: 'HELLO' }).errors.length, 'a call sign has a digit');
  assert.ok(validCall('KJ6TTN') && validCall('W6AG') && validCall('VE3/KJ6TTN') && validCall('KJ6TTN/P') && !validCall('12345') && !validCall('K'));
  // the page shows the errors, keeps what was typed, escaped, and stores nothing
  const env = setup();
  const r = await signupPost(env, { ...GOOD, call: '', name: '<b>x</b>' });
  assert.equal(r.status, 400);
  const h = await r.text();
  assert.match(h, /A call sign is needed for ARES/);
  assert.ok(h.includes('value="&lt;b&gt;x&lt;/b&gt;"') && !h.includes('<b>x</b>'));
  assert.equal(env.DB.raw.prepare('SELECT COUNT(*) AS n FROM signups').get().n, 0);
});

test('2026.11.12: Turnstile is skipped when not set; when set, a failed check is refused', async () => {
  const env = setup({ TURNSTILE_SITE_KEY: 'site-key-1', TURNSTILE_SECRET: 'secret-1' });
  const h = await (await call(env, '/signup')).text();
  assert.ok(h.includes('data-sitekey="site-key-1"') && h.includes('challenges.cloudflare.com/turnstile'));
  const before = globalThis.fetch; const seen = [];
  globalThis.fetch = async (url, init = {}) => {
    if (String(url).includes('turnstile/v0/siteverify')) { const b = new URLSearchParams(String(init.body)); seen.push(b); return new Response(JSON.stringify({ success: b.get('response') === 'good' })); }
    return before(url, init);
  };
  try {
    assert.equal((await signupPost(env, GOOD)).status, 400, 'no token');
    assert.equal((await signupPost(env, { ...GOOD, 'cf-turnstile-response': 'bad' })).status, 400, 'bad token');
    assert.equal(env.DB.raw.prepare('SELECT COUNT(*) AS n FROM signups').get().n, 0);
    assert.equal((await signupPost(env, { ...GOOD, 'cf-turnstile-response': 'good' })).status, 200);
    assert.equal(seen.at(-1).get('secret'), 'secret-1');
    assert.equal(seen.at(-1).get('remoteip'), '203.0.113.5');
  } finally { globalThis.fetch = before; }
  const plain = setup();
  assert.equal((await signupPost(plain, GOOD)).status, 200, 'not set: skipped');
});

test('2026.11.12: limits: one waiting request per email, 5 requests a day per address', async () => {
  const env = setup();
  assert.equal((await signupPost(env, GOOD)).status, 200);
  const again = await signupPost(env, { ...GOOD, email: 'PAT@example.org' });
  assert.equal(again.status, 409, 'same email (any capitals) while one waits');
  for (let i = 2; i <= 5; i++) assert.equal((await signupPost(env, { ...GOOD, email: `p${i}@example.org` })).status, 200, 'request ' + i);
  assert.equal((await signupPost(env, { ...GOOD, email: 'p6@example.org' })).status, 429, 'sixth from one address');
  assert.equal((await signupPost(env, { ...GOOD, email: 'p6@example.org' }, { 'cf-connecting-ip': '198.51.100.7' })).status, 200, 'another address is fine');
  assert.ok(!JSON.stringify(env.DB.raw.prepare('SELECT * FROM signup_ips').all()).includes('203.0.113.5'), 'address stored scrambled');
});

test('2026.11.12: manual approval: waits, owner notice, Approve makes a one-use 24-hour code for that email, emailed', async () => {
  const env = setup({ MAIL_TO_OWNER: 'owner@example.org' });
  const r = await signupPost(env, GOOD);
  assert.match(await r.text(), /waiting for approval/);
  assert.equal(env.DB.raw.prepare('SELECT COUNT(*) AS n FROM enroll_codes').get().n, 0, 'no code yet');
  let ob = outbox(env);
  assert.equal(ob.length, 1);
  assert.equal(ob[0].to_addr, 'owner@example.org');
  assert.match(ob[0].body, /Pat Tester/);
  let h = await adminHtml(env);
  assert.match(h, /Waiting for approval/);
  assert.match(h, /1 sign-up waiting/);
  assert.ok(h.includes('pat@example.org') && h.includes('KJ6ABC') && h.includes('Simi ARES') && h.includes('California'));
  assert.match(h, /Outbox \(not sent: no mail service yet\)/);
  assert.match(h, /I approve each one<\/b>/);
  const id = env.DB.raw.prepare('SELECT id FROM signups').get().id;
  h = await (await adminPost(env, '/admin/signup-approve', { signup_id: String(id) })).text();
  assert.match(h, /Approved/);
  const c = env.DB.raw.prepare('SELECT * FROM enroll_codes').get();
  assert.equal(c.email, 'pat@example.org');
  assert.equal(c.channel, 'stable');
  const hours = (Date.parse(c.expires_at) - Date.now()) / 3600000;
  assert.ok(hours > 23.9 && hours <= 24, '24 hours');
  ob = outbox(env);
  const mail = ob.find((o) => o.kind === 'code');
  assert.equal(mail.to_addr, 'pat@example.org');
  const code = codeIn(mail.body);
  assert.ok(code, 'the code is in the email');
  assert.match(mail.body, /Type it where the install asks/);
  assert.ok(!/get-server|\/join|curl|\.sh\b/.test(mail.body), 'no install link');
  assert.match(mail.body, /Delete my details: https:\/\/hub\.hamradiocomms\.org\/signup\/delete\?t=d\./);
  assert.match(mail.body, /Stop news emails: /);
  assert.equal((await adminPost(env, '/admin/signup-approve', { signup_id: String(id) })).status, 200);
  assert.equal(env.DB.raw.prepare('SELECT COUNT(*) AS n FROM enroll_codes').get().n, 1, 'approving twice makes no second code');
  // decline another
  await signupPost(env, { ...GOOD, email: 'other@example.org' });
  const id2 = env.DB.raw.prepare("SELECT id FROM signups WHERE email = 'other@example.org'").get().id;
  assert.match(await (await adminPost(env, '/admin/signup-decline', { signup_id: String(id2) })).text(), /Declined/);
  assert.equal(env.DB.raw.prepare('SELECT status FROM signups WHERE id = ?').get(id2).status, 'declined');
  assert.equal(env.DB.raw.prepare('SELECT COUNT(*) AS n FROM enroll_codes').get().n, 1);
  // Sent by hand removes it from the outbox
  await adminPost(env, '/admin/outbox-remove', { id: String(mail.id) });
  assert.ok(!outbox(env).some((o) => o.id === mail.id));
});

test('2026.11.12: automatic approval: the code is emailed at once; the switch on the admin page beats the setting', async () => {
  const env = setup({ APPROVAL: 'auto' });
  const r = await signupPost(env, { ...GOOD, channel: 'test', news: '' });
  assert.match(await r.text(), /on its way/);
  const mail = outbox(env).find((o) => o.kind === 'code');
  assert.ok(codeIn(mail.body));
  assert.ok(!/Stop news/.test(mail.body), 'no stop-news link without the news tick');
  assert.equal(env.DB.raw.prepare('SELECT channel FROM enroll_codes').get().channel, 'test');
  assert.equal(env.DB.raw.prepare('SELECT status, decided_by FROM signups').get().decided_by, 'automatic');
  assert.equal((await signupPost(env, GOOD)).status, 409, 'an unused code in date counts as pending');
  await adminPost(env, '/admin/approval', { mode: 'manual' });
  await signupPost(env, { ...GOOD, email: 'b@example.org' });
  assert.equal(env.DB.raw.prepare("SELECT status FROM signups WHERE email = 'b@example.org'").get().status, 'waiting');
  const fresh = setup();
  await signupPost(fresh, GOOD);
  assert.equal(fresh.DB.raw.prepare('SELECT status FROM signups').get().status, 'waiting', 'manual by default');
});

test('2026.11.12: a sign-up code works once, runs out after 24 hours, is bound to its email, and gives the station its contact', async () => {
  const env = setup({ APPROVAL: 'auto' });
  await signupPost(env, GOOD);
  const code = codeIn(outbox(env).find((o) => o.kind === 'code').body);
  assert.equal((await post(env, '/api/v1/register', { code, name: 'Pat Pi', kind: 'pi', email: 'someone@example.org' })).status, 403, 'another email');
  const r = await post(env, '/api/v1/register', { code, name: 'Pat Pi', kind: 'pi' });
  assert.equal(r.status, 200);
  const s = await r.json();
  assert.equal(s.channel, 'stable');
  assert.equal((await post(env, '/api/v1/register', { code, name: 'again', kind: 'pi' })).status, 403, 'once only');
  const ct = env.DB.raw.prepare('SELECT * FROM station_contacts WHERE station_id = ?').get(s.station_id);
  assert.equal(ct.email, 'pat@example.org');
  assert.equal(ct.source, 'signup');
  assert.equal(env.DB.raw.prepare('SELECT station_id FROM signups').get().station_id, s.station_id);
  assert.match(await adminHtml(env), /Contact: Pat Tester/);
  // expiry
  await signupPost(env, { ...GOOD, email: 'late@example.org' });
  const late = codeIn(outbox(env).filter((o) => o.kind === 'code').at(-1).body);
  env.DB.raw.prepare("UPDATE enroll_codes SET expires_at = '2020-01-01T00:00:00Z' WHERE email = 'late@example.org'").run();
  assert.equal((await post(env, '/api/v1/register', { code: late, name: 'Late', kind: 'pi' })).status, 403, 'expired');
  assert.equal((await signupPost(env, { ...GOOD, email: 'late@example.org' })).status, 200, 'an expired code no longer counts as pending');
});

test('2026.11.12: with a mail key the email goes through Resend with Reply-To, and its text is not kept', async () => {
  const env = setup({ APPROVAL: 'auto', MAIL_API_KEY: 'key-1', MAIL_FROM: 'Hub <noreply@example.org>', MAIL_TO_OWNER: 'owner@example.org' });
  const before = globalThis.fetch; const sent = [];
  globalThis.fetch = async (url, init = {}) => {
    if (String(url) === 'https://api.resend.com/emails') { sent.push({ auth: init.headers.authorization, body: JSON.parse(init.body) }); return new Response('{"id":"x"}'); }
    return before(url, init);
  };
  try { await signupPost(env, GOOD); } finally { globalThis.fetch = before; }
  assert.equal(sent.length, 1);
  assert.equal(sent[0].auth, 'Bearer key-1');
  assert.deepEqual(sent[0].body.to, ['pat@example.org']);
  assert.equal(sent[0].body.reply_to, 'owner@example.org', 'reply-to falls back to the owner');
  assert.ok(codeIn(sent[0].body.text));
  const ob = outbox(env);
  assert.ok(ob[0].sent_at && ob[0].body === '', 'sent: the code is not kept');
  assert.ok(!(await adminHtml(env)).includes('Outbox ('), 'nothing waiting');
  // a failing service: kept for copying, with the reason
  const env2 = setup({ MAIL_API_KEY: 'k', MAIL_FROM: 'noreply@example.org', MAIL_REPLY_TO: 'reply@example.org' });
  globalThis.fetch = async (url, init = {}) => {
    if (String(url) === 'https://api.resend.com/emails') { sent.push(JSON.parse(init.body)); return new Response('{"message":"domain not verified"}', { status: 403 }); }
    return before(url, init);
  };
  try { assert.equal((await signupPost(env2, GOOD)).status, 200, 'a sign-up never fails because of email'); } finally { globalThis.fetch = before; }
  assert.equal(sent.at(-1).reply_to, 'reply@example.org');
  const h = await adminHtml(env2);
  assert.match(h, /Outbox \(not sent\)/);
  assert.match(h, /domain not verified/);
});

test('2026.11.12: delete my details and stop news: signed links; GET asks, POST does it; a changed link is refused', async () => {
  const env = setup({ APPROVAL: 'auto' });
  await signupPost(env, GOOD);
  const body = outbox(env).find((o) => o.kind === 'code').body;
  const code = codeIn(body);
  const s = await (await post(env, '/api/v1/register', { code, name: 'Pat Pi', kind: 'pi' })).json();
  const del = body.match(/signup\/delete\?t=(\S+)/)[1];
  const off = body.match(/signup\/news-off\?t=(\S+)/)[1];
  assert.equal((await call(env, '/signup/delete?t=' + del.slice(0, -1) + (del.endsWith('0') ? '1' : '0'))).status, 404, 'tampered link');
  assert.equal((await call(env, '/signup/delete?t=' + off)).status, 404, 'a stop-news link cannot delete');
  const ask = await call(env, '/signup/news-off?t=' + off);
  assert.match(await ask.text(), /<form method="post"/);
  assert.equal(env.DB.raw.prepare('SELECT news FROM signups').get().news, 1, 'GET changes nothing');
  const form = (path, t) => call(env, path, { method: 'POST', headers: { 'content-type': 'application/x-www-form-urlencoded' }, body: 't=' + encodeURIComponent(t) });
  await form('/signup/news-off', off);
  assert.equal(env.DB.raw.prepare('SELECT news FROM signups').get().news, 0);
  assert.equal(env.DB.raw.prepare('SELECT news FROM station_contacts').get().news, 0);
  await call(env, '/signup/delete?t=' + del);
  assert.equal(env.DB.raw.prepare('SELECT COUNT(*) AS n FROM signups').get().n, 1, 'GET asks only');
  assert.match(await (await form('/signup/delete', del)).text(), /deleted/);
  const all = JSON.stringify([env.DB.raw.prepare('SELECT * FROM signups').all(), env.DB.raw.prepare('SELECT * FROM outbox').all(),
    env.DB.raw.prepare('SELECT * FROM station_contacts').all(), env.DB.raw.prepare('SELECT * FROM enroll_codes').all()]);
  assert.ok(!all.includes('pat@example.org') && !all.includes('Pat Tester'), 'name and email gone everywhere');
  assert.equal((await post(env, '/api/v1/checkin', {}, auth(s))).status, 200, 'the station keeps working');
  assert.equal((await call(env, '/signup/delete?t=' + del)).status, 404, 'the link is spent');
});

test('2026.11.12: a joined station sends its contact with a check-in; it is cleaned and shown on the admin page', async () => {
  const env = setup();
  const s = await join(env);
  const r = await (await post(env, '/api/v1/checkin', { contact: { name: 'Jo <i>Ham</i>', email: 'JO@example.org', call: 'w6xyz', affiliation: 'ARES',
    group: 'Simi', state: 'California', news: true } }, auth(s))).json();
  assert.equal(r.contact, 'saved');
  const ct = env.DB.raw.prepare('SELECT * FROM station_contacts').get();
  assert.deepEqual([ct.email, ct.call_sign, ct.news, ct.source], ['jo@example.org', 'W6XYZ', 1, 'station']);
  const h = await adminHtml(env);
  assert.ok(h.includes('Jo &lt;i&gt;Ham&lt;/i&gt;') && !h.includes('<i>Ham</i>'), 'escaped');
  await age(env, s.station_id);
  const r2 = await (await post(env, '/api/v1/checkin', {}, auth(s))).json();
  assert.equal(r2.contact, undefined, 'no contact sent: nothing said');
});

// ---------- 2026.11.13 (8 Nov 2026): Get help and alerts ----------
const OWNER = { MAIL_TO_OWNER: 'owner@example.org' };
const alertMails = (env) => outbox(env).filter((o) => o.kind === 'alert');
const helpPost = (env, s, body) => post(env, '/api/v1/help', { ref: 'h-20261108-0001', written_at: '2026-11-08T10:00:00Z', version: '2026.11.8-test',
  install_id: 'in_00112233aabbccdd', role: 'operator', message: 'The Wi-Fi pop-up does not show on phones.', ...body }, auth(s));
const needCount = (html) => Number((html.match(/(\d+) needs? a look/) || [0, 0])[1]);

test('2026.11.13: Get help: a joined station sends a help request; the owner is emailed (Outbox without a key); admin lists it', async () => {
  const env = setup(OWNER);
  const s = await join(env, 'Simi Pi', 'pi');
  await post(env, '/api/v1/checkin', { version: '2026.11.8-test', contact: { name: 'Jo Ham', email: 'jo@example.org', call: 'W6XYZ', affiliation: 'ARES', group: 'Simi ARES', state: 'California' } }, auth(s));
  const before = alertMails(env).length;
  const r = await helpPost(env, s, { report: '# Station report\n<script>x</script>\nall fine' });
  assert.equal(r.status, 200);
  const out = await r.json();
  assert.equal(out.state, 'new');
  const again = await (await helpPost(env, s, {})).json();
  assert.equal(again.id, out.id, 'the same ref sent twice is kept once');
  assert.equal(env.DB.raw.prepare('SELECT COUNT(*) AS n FROM help_requests').get().n, 1);
  const mails = alertMails(env).slice(before);
  assert.equal(mails.length, 1, 'one email, not one per send');
  assert.equal(mails[0].to_addr, 'owner@example.org');
  assert.match(mails[0].subject, /Help request from Simi Pi/);
  assert.ok(mails[0].sent_at === null && mails[0].body.includes('The Wi-Fi pop-up does not show'), 'no mail key: waits in the Outbox with its text');
  assert.ok(mails[0].body.includes('jo@example.org') && mails[0].body.includes('ARES') && mails[0].body.includes('in_00112233aabbccdd'));
  assert.match(mails[0].body, /\/admin\/help\?id=\d+/);
  let h = await adminHtml(env);
  assert.match(h, /<h2>Help requests<\/h2>/);
  assert.ok(h.includes('Simi Pi') && h.includes('in_00112233aabbccdd') && h.includes('2026.11.8-test') && h.includes('jo@example.org') && h.includes('ARES · Simi ARES'));
  assert.ok(h.includes('The Wi-Fi pop-up does not show on phones.'));
  assert.match(h, /message and report/);
  assert.equal(needCount(h), 1, 'red count at the top');
  assert.match(h, /id="needCount"/);
  const view = await (await adminGet(env, '/admin/help?id=' + out.id)).text();
  assert.ok(view.includes('&lt;script&gt;x&lt;/script&gt;') && !view.includes('<script>x'), 'the report is escaped');
  const dl = await adminGet(env, `/admin/help?id=${out.id}&download=1`);
  assert.match(dl.headers.get('content-disposition'), /attachment; filename="help-request-\d+\.txt"/);
  assert.match(await dl.text(), /Contact: Jo Ham, jo@example\.org/);
  assert.equal((await call(env, '/admin/help?id=' + out.id)).status, 403, 'needs the admin login');
  // Seen, then Done; the station hears the state at its next check-in.
  await adminPost(env, '/admin/help-seen', { id: String(out.id) });
  assert.equal(env.DB.raw.prepare('SELECT state FROM help_requests').get().state, 'seen');
  assert.equal(needCount(await adminHtml(env)), 0, 'Seen takes it off the count');
  await age(env, s.station_id);
  const ci = await (await post(env, '/api/v1/checkin', { version: '2026.11.8-test' }, auth(s))).json();
  assert.deepEqual(ci.help, [{ ref: 'h-20261108-0001', state: 'seen' }]);
  h = await (await adminPost(env, '/admin/help-done', { id: String(out.id) })).text();
  assert.match(h, /marked <b>done<\/b>/);
  assert.equal(env.DB.raw.prepare('SELECT state FROM help_requests').get().state, 'done');
});

test('2026.11.13: help requests: station key needed, a message needed, at most 2 MB; a big report fits', async () => {
  const env = setup(OWNER);
  const s = await join(env);
  assert.equal((await post(env, '/api/v1/help', { ref: 'abcdef1', message: 'x' })).status, 401);
  assert.equal((await post(env, '/api/v1/help', { ref: 'abcdef1', message: 'x' }, { authorization: `Station ${s.station_id}:${'0'.repeat(64)}` })).status, 401);
  assert.equal((await helpPost(env, s, { message: '   ' })).status, 400, 'empty message');
  assert.equal((await helpPost(env, s, { ref: 'x' })).status, 400, 'no proper ref');
  assert.equal((await helpPost(env, s, { report: 'r'.repeat(2 * 1000 * 1000 + 10) })).status, 413, 'over 2 MB');
  const ok = await helpPost(env, s, { ref: 'big-report-1', report: 'r'.repeat(1500 * 1000), message: 'm'.repeat(9000) });
  assert.equal(ok.status, 200, '1.5 MB report is fine');
  const row = env.DB.raw.prepare('SELECT length(report) AS r, length(message) AS m FROM help_requests').get();
  assert.equal(row.r, 1500 * 1000);
  assert.equal(row.m, 5000, 'message cut to 5000 characters');
});

test('2026.11.13: with a mail key the owner alert goes through the mail service', async () => {
  const env = setup({ ...OWNER, MAIL_API_KEY: 'key-1', MAIL_FROM: 'noreply@example.org' });
  const s = await join(env);
  const before = globalThis.fetch; const sent = [];
  globalThis.fetch = async (url, init = {}) => {
    if (String(url) === 'https://api.resend.com/emails') { sent.push(JSON.parse(init.body)); return new Response('{"id":"x"}'); }
    return before(url, init);
  };
  try { assert.equal((await helpPost(env, s, {})).status, 200); } finally { globalThis.fetch = before; }
  const m = sent.find((x) => /Help request/.test(x.subject));
  assert.ok(m, 'sent');
  assert.deepEqual(m.to, ['owner@example.org']);
  assert.ok(alertMails(env).every((o) => o.sent_at && o.body === ''), 'sent: nothing waits in the Outbox');
});

test('2026.11.13: turned red and new errors: one email per problem; it clears, and a return is emailed again', async () => {
  const env = setup(OWNER);
  const s = await join(env, 'QTH', 'qth');
  const ci = async (body) => { await age(env, s.station_id); return post(env, '/api/v1/checkin', { version: '2026.11.8-test', ...body }, auth(s)); };
  await ci({ health: { ok: 9, warn: 1, fail: 0 }, errors: [{ area: 'disk', text: 'Disk 91% full', level: 'yellow' }] });
  assert.equal(alertMails(env).length, 0, 'a warning is never emailed by itself');
  await ci({ health: { ok: 8, warn: 0, fail: 2 }, errors: [{ area: 'pat', text: 'Pat not running', level: 'red' }, { area: 'web', text: 'page / not answering' }] });
  let m = alertMails(env);
  assert.equal(m.length, 1, 'turned red: one email covering both problems');
  assert.match(m[0].subject, /QTH turned red \(2 FAIL\)/);
  assert.ok(m[0].body.includes('Pat not running') && m[0].body.includes('page / not answering'));
  assert.equal(needCount(await adminHtml(env)), 3, 'red, and the two problems');
  await ci({ health: { ok: 8, warn: 0, fail: 2 }, errors: [{ area: 'pat', text: 'Pat not running', level: 'red' }, { area: 'web', text: 'page / not answering' }] });
  assert.equal(alertMails(env).length, 1, 'still red, same problems: no new email');
  // one problem clears, the other stays; Seen does not bring a new email while it lasts
  const errAlert = env.DB.raw.prepare("SELECT id FROM alerts WHERE kind = 'error' AND title LIKE '%Pat not running%'").get();
  await adminPost(env, '/admin/alert-seen', { id: String(errAlert.id) });
  await ci({ health: { ok: 9, warn: 0, fail: 1 }, errors: [{ area: 'pat', text: 'Pat not running', level: 'red' }] });
  assert.equal(alertMails(env).length, 1, 'Seen and still there: quiet');
  assert.ok(env.DB.raw.prepare("SELECT cleared_at FROM alerts WHERE title LIKE '%not answering%'").get().cleared_at, 'the page problem cleared by itself');
  await ci({ health: { ok: 10, warn: 0, fail: 0 }, errors: [] });
  assert.ok(env.DB.raw.prepare("SELECT cleared_at FROM alerts WHERE kind = 'red'").get().cleared_at, 'green again: red cleared');
  assert.equal(needCount(await adminHtml(env)), 0);
  await ci({ health: { ok: 9, warn: 0, fail: 1 }, errors: [{ area: 'pat', text: 'Pat not running', level: 'red' }] });
  m = alertMails(env);
  assert.equal(m.length, 2, 'it came back after clearing: a new email');
  assert.match(m[1].subject, /turned red \(1 FAIL\)/);
  // a new error on a station that was already red: its own email
  await ci({ health: { ok: 9, warn: 0, fail: 1 }, errors: [{ area: 'pat', text: 'Pat not running', level: 'red' }, { area: 'usb', text: 'stick 3 not mounted' }] });
  m = alertMails(env);
  assert.equal(m.length, 3);
  assert.match(m[2].subject, /New problem on QTH/);
  assert.ok(m[2].body.includes('stick 3 not mounted') && !m[2].body.includes('Pat not running'), 'only the new one');
  // the old Seen button on the station row also clears its error alerts from the count
  await adminPost(env, '/admin/seen', { station_id: s.station_id });
  assert.equal(needCount(await adminHtml(env)), 0);
});

test('2026.11.13: the error signature ignores numbers and capitals', () => {
  assert.equal(errorSig('Disk', 'Disk 91% full'), errorSig('disk', 'disk 93% FULL'));
  assert.notEqual(errorSig('disk', 'disk full'), errorSig('pat', 'disk full'));
  assert.equal(errorSig('x', 'container 3f9a8b7c6d5e crashed'), errorSig('x', 'container a1b2c3d4e5f6 crashed'));
});

test('2026.11.13: possible bad release: the same error on 3 stations within 24 hours of a new version, emailed once', async () => {
  const env = setup(OWNER);
  const err = { area: 'forms', text: 'Form page 500 error', level: 'red' };
  const a = await join(env, 'A', 'qth');
  const b = await join(env, 'B', 'pi');
  await post(env, '/api/v1/checkin', { version: '2026.11.20', health: { ok: 5, warn: 0, fail: 0 }, errors: [err] }, auth(a));
  await post(env, '/api/v1/checkin', { version: '2026.11.20', health: { ok: 5, warn: 0, fail: 0 }, errors: [err] }, auth(b));
  const bad = () => alertMails(env).filter((o) => /Possible bad release/.test(o.subject));
  assert.equal(bad().length, 0, 'two stations: not yet');
  await post(env, '/api/v1/checkin', { version: '2026.11.19', errors: [err] }, auth(await join(env, 'C', 'qth')));
  assert.equal(bad().length, 0, 'another version does not count');
  await post(env, '/api/v1/report', { tier: 'stable', version: '2026.11.20', errors: [{ ...err, text: 'Form page 502 error' }] }, iauth(instId(), instKey()));
  assert.equal(bad().length, 1, 'an unnamed install counts too (and the number in the text does not matter)');
  assert.match(bad()[0].subject, /2026\.11\.20/);
  assert.ok(bad()[0].body.includes('on 3 stations') && bad()[0].body.includes('A (st_'));
  await post(env, '/api/v1/checkin', { version: '2026.11.20', errors: [err] }, auth(await join(env, 'D', 'qth')));
  assert.equal(bad().length, 1, 'a fourth station: no second email');
  // a version the hub has known for a month is not a new release
  const old = setup(OWNER);
  old.DB.raw.prepare("INSERT INTO checkins (station_id, at, version) VALUES ('st_old', '2026-01-01T00:00:00Z', '2026.10.1')").run();
  for (let i = 0; i < 3; i++) await post(old, '/api/v1/checkin', { version: '2026.10.1', errors: [err] }, auth(await join(old, 'S' + i, 'qth')));
  assert.equal(alertMails(old).filter((o) => /bad release/.test(o.subject)).length, 0);
});

test('2026.11.13: the daily summary: check-ins, warnings, sign-ups, help, quiet stations; kits only when they had errors', async () => {
  const env = setup({ ...OWNER, APPROVAL: 'manual' });
  const qth = await join(env, 'Home QTH', 'qth');
  const kitOk = await join(env, 'Quiet Pi kit', 'pi');
  const kitBad = await join(env, 'Broken go box', 'gobox');
  const fixed = await join(env, 'Club station', 'qth');
  await post(env, '/api/v1/checkin', { version: '2026.11.8-test', health: { ok: 9, warn: 2, fail: 0 } }, auth(qth));
  for (const [s, h] of [[kitOk, { ok: 9, warn: 0, fail: 0 }], [kitBad, { ok: 3, warn: 1, fail: 1 }], [fixed, { ok: 9, warn: 0, fail: 0 }]]) {
    await post(env, '/api/v1/checkin', { version: '2026.11.8-test', health: h }, auth(s));
    env.DB.raw.prepare("UPDATE stations SET last_checkin_at = '2026-01-02T03:04:00Z' WHERE id = ?").run(s.station_id);
  }
  await signupPost(env, GOOD);
  await helpPost(env, qth, {});
  const { subject, text } = await dailySummary(env, HOST);
  assert.match(subject, /^Hub daily summary \d{4}-\d{2}-\d{2}: 4 check-ins, 1 with warnings, 2 quiet, \d+ need a look$/);
  assert.match(text, /Check-ins: 4 from 4 of 4 stations/);
  assert.match(text, /- Home QTH: 0 FAIL, 2 WARN/);
  assert.match(text, /- Club station \(qth\): last check-in 2026-01-02 03:04 UTC/);
  assert.match(text, /- Broken go box \(gobox\): last check-in .*it had 1 FAIL, 1 WARN/);
  assert.ok(!text.includes('Quiet Pi kit'), 'a quiet kit with no errors is not listed');
  assert.match(text, /\(1 kit quiet with no errors: normal when packed away\.\)/);
  assert.match(text, /New sign-ups \(1\):\n- Pat Tester KJ6ABC \(waiting\)/);
  assert.match(text, /Help requests \(1\):\n- Home QTH: https:\/\/hub\.hamradiocomms\.org\/admin\/help\?id=\d+/);
  assert.match(text, /Need a look/);
});

test('2026.11.14.1: the daily summary lists each install that has not joined, with what the hub knows', async () => {
  const env = setup(OWNER);
  const A = instId(), B = instId(), P = instId(), Old = instId();
  await post(env, '/api/v1/report', { tier: 'test', version: '2026.11.8-test', kind: 'pi', origin: { method: 'usb-stick', parent: P } }, iauth(A, instKey()));
  await post(env, '/api/v1/report', { tier: 'stable', version: '2026.11.7' }, iauth(B, instKey()));
  await post(env, '/api/v1/report', { tier: 'stable', version: '2026.11.1' }, iauth(Old, instKey()));
  env.DB.raw.prepare("UPDATE installs SET created_at = '2026-11-01T08:00:00Z' WHERE id = ?").run(A);
  env.DB.raw.prepare("UPDATE installs SET last_seen_at = '2026-01-01T00:00:00Z' WHERE id = ?").run(Old);
  const { text } = await dailySummary(env, HOST);
  assert.match(text, /Installs that have not joined, reported in the last 24 hours \(2\):/);
  assert.match(text, new RegExp(`- ${A} \\(test, pi, 2026\\.11\\.8-test\\): USB install stick, made from ${P}; first seen 2026-11-01 08:00 UTC, last seen \\d{4}-\\d{2}-\\d{2} \\d{2}:\\d{2} UTC`));
  assert.match(text, new RegExp(`- ${B} \\(stable, other, 2026\\.11\\.7\\): not known; first seen `));
  assert.ok(!text.includes(Old), 'only the last 24 hours');
  // made from a named station: its name goes with the serial
  const q = await join(env, 'QTH Main', 'qth');
  const Q = instId(), C = instId();
  await post(env, '/api/v1/checkin', { install: { id: Q, machine: MB } }, auth(q));
  await post(env, '/api/v1/report', { tier: 'stable', version: '2026.11.7', origin: { method: 'station', parent: Q } }, iauth(C, instKey()));
  const named = (await dailySummary(env, HOST)).text;
  assert.match(named, new RegExp(`- ${C} \\(stable, other, 2026\\.11\\.7\\): [^;]*, made from QTH Main ${Q}; first seen `));
  assert.ok(!named.includes(`- ${Q} `), 'a joined station is not listed');
  const h = await adminHtml(env);
  assert.ok(h.includes(A) && h.includes(B) && h.includes('first seen'), 'the admin page lists each one too');
  const empty = await dailySummary(setup(OWNER), HOST);
  assert.match(empty.text, /Installs that have not joined, reported in the last 24 hours \(0\):\n- none/);
});

test('2026.11.13: the daily summary goes once a day from the first check-in; the switch on the admin page turns it off', async () => {
  const env = setup(OWNER);
  const s = await join(env);
  const summaries = () => outbox(env).filter((o) => o.kind === 'summary');
  await post(env, '/api/v1/checkin', {}, auth(s));
  assert.equal(summaries().length, 1, 'the first check-in of the day sends it');
  assert.equal(summaries()[0].to_addr, 'owner@example.org');
  await age(env, s.station_id);
  await post(env, '/api/v1/checkin', {}, auth(s));
  assert.equal(summaries().length, 1, 'not twice in a day');
  assert.equal(await dailyWork(env, HOST), false, 'claimed already today');
  let h = await adminHtml(env);
  assert.match(h, /Daily summary: <b>on<\/b>/);
  h = await (await adminPost(env, '/admin/daily-summary', { mode: 'off' })).text();
  assert.match(h, /Daily summary: <b>off<\/b>/);
  await dailyWork(env, HOST, true);
  assert.equal(summaries().length, 1, 'off: none');
  await adminPost(env, '/admin/daily-summary', { mode: 'on' });
  await dailyWork(env, HOST, true);
  assert.equal(summaries().length, 2);
  // the Cron Trigger runs the same daily work (once a day)
  const env2 = setup(OWNER);
  const waits = [];
  await worker.scheduled({}, env2, { waitUntil: (p) => waits.push(p) });
  await Promise.all(waits);
  assert.equal(env2.DB.raw.prepare("SELECT COUNT(*) AS n FROM outbox WHERE kind = 'summary'").get().n, 1);
  const waits2 = [];
  await worker.scheduled({}, env2, { waitUntil: (p) => waits2.push(p) });
  await Promise.all(waits2);
  assert.equal(env2.DB.raw.prepare("SELECT COUNT(*) AS n FROM outbox WHERE kind = 'summary'").get().n, 1, 'once a day');
});

test('2026.11.13: GitHub token reminder 10 days before GITHUB_TOKEN_EXPIRES, once; shown on the admin page', async () => {
  const day = (n) => new Date(Date.now() + n * 86400 * 1000).toISOString().slice(0, 10);
  assert.equal(tokenDaysLeft({}), null);
  assert.equal(tokenDaysLeft({ GITHUB_TOKEN_EXPIRES: 'soon' }), null);
  const far = setup({ ...OWNER, GITHUB_TOKEN_EXPIRES: day(30) });
  await dailyWork(far, HOST, true);
  assert.equal(alertMails(far).length, 0, '30 days left: no reminder yet');
  assert.match(await adminHtml(far), /The GitHub token runs out on \d{4}-\d{2}-\d{2} \(\d+ days\)/);
  const env = setup({ ...OWNER, GITHUB_TOKEN_EXPIRES: day(8) });
  await dailyWork(env, HOST, true);
  await dailyWork(env, HOST, true);
  const m = alertMails(env);
  assert.equal(m.length, 1, 'one reminder');
  assert.match(m[0].subject, /GitHub token runs out on/);
  assert.match(m[0].body, /GITHUB_TOKEN_EXPIRES/);
  assert.match(await adminHtml(env), /The GitHub token runs out in \d+ days/);
  assert.equal(setup().GITHUB_TOKEN_EXPIRES, undefined);
  assert.match(await adminHtml(setup()), /GITHUB_TOKEN_EXPIRES is not set/);
});

// ---------- 2026.11.14 (8 Nov 2026): station serials and the family tree ----------
const MA = 'mf_' + 'a'.repeat(24);
const MB = 'mf_' + 'b'.repeat(24);

test('2026.11.14: a check-in carries the origin; saved per serial and answered once; older stations still counted', async () => {
  const env = setup();
  const s = await join(env, 'Simi Pi', 'pi');
  const me = instId(), mom = instId();
  const r = await (await post(env, '/api/v1/checkin', { install: { id: me, machine: MA }, origin: { method: 'station', parent: mom, at: '2026-11-08T10:00:00Z' } }, auth(s))).json();
  assert.equal(r.origin, 'saved');
  let o = env.DB.raw.prepare('SELECT * FROM install_origins WHERE install_id = ?').get(me);
  assert.deepEqual([o.method, o.parent_id, o.made_at, o.station_id], ['station', mom, '2026-11-08T10:00:00Z', s.station_id]);
  await age(env, s.station_id);
  const r2 = await (await post(env, '/api/v1/checkin', { install: { id: me, machine: MA } }, auth(s))).json();
  assert.equal(r2.origin, undefined, 'not sent: nothing said');
  assert.equal(env.DB.raw.prepare('SELECT method FROM install_origins WHERE install_id = ?').get(me).method, 'station', 'kept');
  // junk is cleaned: an unknown method, a bad parent, the station's own serial as parent
  await age(env, s.station_id);
  await post(env, '/api/v1/checkin', { install: { id: me }, origin: { method: 'magic', parent: me } }, auth(s));
  o = env.DB.raw.prepare('SELECT * FROM install_origins WHERE install_id = ?').get(me);
  assert.deepEqual([o.method, o.parent_id], ['unknown', '']);
  // a station from before 2026.11.14 sends only install:{method, parent}
  const s2 = await join(env, 'Old Pi', 'pi');
  const old = instId();
  await post(env, '/api/v1/checkin', { install: { id: old, method: 'pi-stick', parent: mom } }, auth(s2));
  o = env.DB.raw.prepare('SELECT * FROM install_origins WHERE install_id = ?').get(old);
  assert.deepEqual([o.method, o.parent_id], ['pi-stick', mom]);
});

test('2026.11.14: the family tree: any number of generations, serials and names only, never a place', async () => {
  const env = setup();
  const a = await join(env, 'KJ6TTN QTH', 'qth');
  const b = await join(env, 'Simi Pi', 'pi');
  const A = instId(), B = instId(), C = instId(), D = instId(), lost = instId(), X = instId();
  await post(env, '/api/v1/checkin', { install: { id: A }, origin: { method: 'hub' }, station: { site: 'Secret Shelter', place: 'Simi Valley' } }, auth(a));
  await post(env, '/api/v1/checkin', { install: { id: B }, origin: { method: 'pi-stick', parent: A, at: '2026-11-08' }, station: { site: 'Hidden Site' } }, auth(b));
  await post(env, '/api/v1/report', { tier: 'test', origin: { method: 'station', parent: B }, station: { site: 'Third Place' } }, iauth(C, instKey()));
  await post(env, '/api/v1/report', { tier: 'stable', origin: { method: 'usb-stick', parent: C } }, iauth(D, instKey()));
  await post(env, '/api/v1/report', { tier: 'stable', origin: { method: 'station', parent: lost } }, iauth(instId(), instKey()));
  await post(env, '/api/v1/report', { tier: 'stable', origin: { method: 'github' } }, iauth(X, instKey()));
  const h = await (await adminGet(env, '/admin/family')).text();
  assert.equal((await call(env, '/admin/family')).status, 403, 'needs the admin login');
  assert.match(h, /<h1>Family tree<\/h1>/);
  const iA = h.indexOf(A), iB = h.indexOf(B), iC = h.indexOf(C), iD = h.indexOf(D);
  assert.ok(iA > 0 && iA < iB && iB < iC && iC < iD, 'parent before child');
  assert.match(h, new RegExp(`${A}</code> <b>KJ6TTN QTH</b>.*<ul><li><code>${B}</code> <b>Simi Pi</b>.*Pi install stick.*<ul><li><code>${C}</code>.*<ul><li><code>${D}</code>`));
  assert.ok(h.includes(lost) && h.includes('not seen by the hub'), 'a parent that never reported is shown');
  assert.ok(!/Secret Shelter|Simi Valley|Hidden Site|Third Place/.test(h), 'no sites or places');
  assert.match(h, /4 stations made from another; 2 families/);
  assert.ok(h.includes('Stations on their own (1)') && h.includes(X));
  assert.match(await adminHtml(env), /href="\/admin\/family">Family tree</);
});

test('2026.11.14: a station with no contact is offered its parent\'s affiliation and group, up the tree', async () => {
  const env = setup();
  const a = await join(env, 'QTH', 'qth');
  const b = await join(env, 'Pi', 'pi');
  const A = instId(), B = instId(), C = instId();
  await post(env, '/api/v1/checkin', { install: { id: A }, contact: { name: 'Jo Ham', email: 'jo@example.org', call: 'W6XYZ', affiliation: 'ARES', group: 'Simi ARES', state: 'California' } }, auth(a));
  const rb = await (await post(env, '/api/v1/checkin', { install: { id: B }, origin: { method: 'station', parent: A } }, auth(b))).json();
  assert.deepEqual(rb.parent_contact, { affiliation: 'ARES', group: 'Simi ARES' }, 'only affiliation and group, never the name or email');
  const rc = await (await post(env, '/api/v1/report', { tier: 'stable', origin: { method: 'usb-stick', parent: B } }, iauth(C, instKey()))).json();
  assert.deepEqual(rc.parent_contact, { affiliation: 'ARES', group: 'Simi ARES' }, 'from the grandparent when the parent has none');
  await age(env, b.station_id);
  await post(env, '/api/v1/checkin', { install: { id: B }, contact: { name: 'Pat', email: 'pat@example.org', affiliation: 'CERT', group: 'Moorpark CERT' } }, auth(b));
  await age(env, b.station_id);
  const rb2 = await (await post(env, '/api/v1/checkin', { install: { id: B } }, auth(b))).json();
  assert.equal(rb2.parent_contact, undefined, 'a station with its own contact gets none');
  const a2 = await (await post(env, '/api/v1/checkin', { install: { id: instId() } }, auth(await join(env, 'Lone', 'qth')))).json();
  assert.equal(a2.parent_contact, undefined, 'no parent, nothing offered');
  // the sign-up page takes them as the starting choice
  const f = await (await call(env, '/signup?affiliation=CERT&group=' + encodeURIComponent('Moorpark <b>CERT</b>'))).text();
  assert.match(f, /<option selected>CERT<\/option>/);
  assert.ok(f.includes('value="Moorpark &lt;b&gt;CERT&lt;/b&gt;"'), 'escaped');
  const g = await (await call(env, '/signup?affiliation=' + encodeURIComponent('Other: Church shelter team'))).text();
  assert.match(g, /<option selected>Other<\/option>/);
  assert.ok(g.includes('value="Church shelter team"'));
  const j = await (await call(env, '/signup?affiliation=Nonsense')).text();
  assert.ok(!/<option selected>/.test(j.split('id="state"')[0]), 'an unknown affiliation is not chosen');
});

test('2026.11.14: copied card: the same serial from a second machine is flagged once, and the newer one is told to make its own', async () => {
  const env = setup(OWNER);
  const s = await join(env, 'Simi Pi', 'pi');
  const P = instId();
  const r1 = await (await post(env, '/api/v1/checkin', { install: { id: P, machine: MA } }, auth(s))).json();
  assert.equal(r1.install_renew, undefined, 'the first machine keeps it');
  await age(env, s.station_id);
  const r2 = await (await post(env, '/api/v1/checkin', { install: { id: P, machine: MB } }, auth(s))).json();
  assert.deepEqual(r2.install_renew, { old: P, reason: 'copied card' });
  const al = env.DB.raw.prepare("SELECT * FROM alerts WHERE kind = 'copied-card'").all();
  assert.equal(al.length, 1);
  assert.ok(al[0].title.includes(`Same serial, two machines: ${P} (Simi Pi)`));
  const copyMails = () => alertMails(env).filter((o) => /Same serial, two machines/.test(o.subject));
  assert.equal(copyMails().length, 1);
  assert.match(copyMails()[0].body, /both machines still use the same station key/);
  let h = await adminHtml(env);
  assert.match(h, /<h2>Same serial, two machines<\/h2>/);
  assert.ok(h.includes(P) && needCount(h) >= 1);
  await age(env, s.station_id);
  const r3 = await (await post(env, '/api/v1/checkin', { install: { id: P, machine: MB } }, auth(s))).json();
  assert.ok(r3.install_renew, 'told again while it still uses the old serial');
  assert.equal(copyMails().length, 1, 'one email per problem');
  await age(env, s.station_id);
  const r4 = await (await post(env, '/api/v1/checkin', { install: { id: P, machine: MA } }, auth(s))).json();
  assert.equal(r4.install_renew, undefined, 'the first machine is never told');
  // the copy makes its own serial and lists the old one as its parent
  const N = instId();
  await age(env, s.station_id);
  const r5 = await (await post(env, '/api/v1/checkin', { install: { id: N, machine: MB }, origin: { method: 'copied-card', parent: P } }, auth(s))).json();
  assert.equal(r5.install_renew, undefined);
  h = await (await adminGet(env, '/admin/family')).text();
  assert.match(h, new RegExp(`${P}</code>.*same serial, two machines.*<ul><li><code>${N}</code>.*copied card`));
  // a bad fingerprint is ignored; an unnamed install is checked the same way
  await age(env, s.station_id);
  assert.equal((await (await post(env, '/api/v1/checkin', { install: { id: P, machine: 'mf_nothex' } }, auth(s))).json()).install_renew, undefined);
  const U = instId(), k = instKey();
  assert.equal((await (await post(env, '/api/v1/report', { tier: 'stable', install: { machine: MA } }, iauth(U, k))).json()).install_renew, undefined);
  ageInstall(env, U);
  assert.deepEqual((await (await post(env, '/api/v1/report', { tier: 'stable', install: { machine: MB } }, iauth(U, k))).json()).install_renew, { old: U, reason: 'copied card' });
  assert.ok(!copyMails().find((o) => o.subject.includes(U)).body.includes('station key'), 'unnamed: no join-code advice');
});

// ---------- 2026.11.14 (8 Nov 2026): signed notices and "Stop offering this release" ----------
const fromB64 = (s) => Uint8Array.from(Buffer.from(s, 'base64'));
async function signedByNewsKey(pub, text, sig) {
  const k = await crypto.subtle.importKey('raw', fromB64(pub), { name: 'Ed25519' }, false, ['verify']);
  return crypto.subtle.verify({ name: 'Ed25519' }, k, fromB64(sig), new TextEncoder().encode(text));
}
async function adminUpload(env, files, origin = HOST) {
  const fd = new FormData();
  for (const [k, v] of Object.entries(files)) fd.append(k, new Blob([v], { type: 'text/plain' }), k === 'sig' ? 'notice.txt.minisig' : 'notice.txt');
  return call(env, '/admin/notice-security', { method: 'POST', headers: { origin, 'cf-access-jwt-assertion': await token() }, body: fd });
}
// A file shaped like a minisign signature (the hub checks the shape; each station checks the signature itself).
const fakeMinisig = () => ['untrusted comment: signature from minisign secret key',
  Buffer.concat([Buffer.from('ED'), Buffer.alloc(8, 7), Buffer.alloc(64, 9)]).toString('base64'),
  'trusted comment: timestamp:1794087706\tfile:notice.txt\thashed', Buffer.alloc(64, 3).toString('base64'), ''].join('\n');
const SECURITY = 'Notice: security\r\nID: s-2026-11-20-1\r\nChannel: all\r\nDate: 2026-11-20\r\nTitle: Update now: sign-in fix\r\n\r\nPlease press Install now today.\r\n';

test('2026.11.14: a news notice is signed with the hub\'s news key and handed to the stations on its channel', async () => {
  const env = setup();
  const t1 = await join(env, 'Test Pi', 'pi');
  const s1 = await join(env, 'Stable QTH', 'qth');
  let h = await (await adminPost(env, '/admin/notice-news', { title: 'Net on Sunday', text: 'Join the <b>net</b>\r\nat 9 am.', channel: 'test' })).text();
  assert.match(h, /News notice signed and saved/);
  assert.ok(h.includes('Net on Sunday') && h.includes('Join the &lt;b&gt;net&lt;/b&gt;'), 'listed on the admin page, escaped');
  const a = await (await post(env, '/api/v1/checkin', { channel: 'test' }, auth(t1))).json();
  assert.equal(a.signed_notices.length, 1);
  const n = a.signed_notices[0];
  assert.equal(n.kind, 'news');
  assert.match(n.text, /^Notice: news\nID: n-\d{8}-[0-9a-f]{6}\nChannel: test\nDate: \d{4}-\d{2}-\d{2}\nTitle: Net on Sunday\n\nJoin the <b>net<\/b>\nat 9 am.\n$/);
  assert.ok(await signedByNewsKey(a.news_key, n.text, n.sig), 'the signature checks out with the news key in the answer');
  assert.ok(!(await signedByNewsKey(a.news_key, n.text.replace('9 am', '10 am'), n.sig)), 'a changed notice does not');
  assert.ok(!JSON.stringify(a).includes('pkcs8'), 'the secret half never leaves the hub');
  const b = await (await post(env, '/api/v1/checkin', { channel: 'stable' }, auth(s1))).json();
  assert.deepEqual(b.signed_notices, [], 'a test-only notice is not for a stable station');
  assert.equal(b.news_key, a.news_key, 'one news key for every station');
  await adminPost(env, '/admin/notice-news', { title: 'For everyone', text: 'Hello.', channel: 'all' });
  await age(env, s1.station_id);
  const b2 = await (await post(env, '/api/v1/checkin', { channel: 'stable' }, auth(s1))).json();
  assert.deepEqual(b2.signed_notices.map((x) => x.kind), ['news']);
  assert.match(b2.signed_notices[0].text, /Title: For everyone/);
  const r = await (await post(env, '/api/v1/report', { tier: 'test' }, iauth(instId(), instKey()))).json();
  assert.equal(r.signed_notices.length, 2, 'an unnamed test install gets the test and the all notices');
  assert.equal(r.news_key, a.news_key);
  const code = await makeCode(env, 'new');
  const reg = await (await post(env, '/api/v1/register', { code, name: 'New', kind: 'pi' })).json();
  assert.equal(reg.news_key, a.news_key, 'the join answer carries the news key too');
  // withdraw
  const id = env.DB.raw.prepare("SELECT id FROM notices WHERE title = 'For everyone'").get().id;
  h = await (await adminPost(env, '/admin/notice-withdraw', { id: String(id) })).text();
  assert.match(h, /Withdrawn/);
  await age(env, s1.station_id);
  assert.deepEqual((await (await post(env, '/api/v1/checkin', { channel: 'stable' }, auth(s1))).json()).signed_notices, []);
  assert.match(await (await adminPost(env, '/admin/notice-news', { title: '', text: 'x' })).text(), /Give the notice a title and some text/);
});

test('2026.11.14: a security notice is uploaded with its .minisig, kept byte for byte; bad ones are refused', async () => {
  const env = setup();
  const s = await join(env);
  let h = await (await adminUpload(env, { notice: SECURITY, sig: fakeMinisig() })).text();
  assert.match(h, /Security notice uploaded/);
  const a = await (await post(env, '/api/v1/checkin', {}, auth(s))).json();
  assert.equal(a.signed_notices.length, 1);
  assert.equal(a.signed_notices[0].kind, 'security');
  assert.equal(a.signed_notices[0].text, SECURITY, 'exactly the bytes that were signed (Windows line ends kept)');
  assert.equal(a.signed_notices[0].sig, fakeMinisig());
  const n = () => env.DB.raw.prepare('SELECT COUNT(*) AS n FROM notices').get().n;
  h = await (await adminUpload(env, { notice: SECURITY, sig: fakeMinisig() })).text();
  assert.match(h, /is there already/, 'the same ID twice');
  h = await (await adminUpload(env, { notice: SECURITY.replace('security', 'news').replace('s-2026-11-20-1', 's-2'), sig: fakeMinisig() })).text();
  assert.match(h, /That is not a security notice/);
  h = await (await adminUpload(env, { notice: 'no header at all', sig: fakeMinisig() })).text();
  assert.match(h, /That is not a security notice/);
  h = await (await adminUpload(env, { notice: SECURITY.replace('s-2026-11-20-1', 's-3'), sig: 'just some text' })).text();
  assert.match(h, /does not look like a minisign signature/);
  h = await (await adminUpload(env, { notice: SECURITY.replace('s-2026-11-20-1', 's-4').replace('Title:', 'News-key: abc\r\nTitle:'), sig: fakeMinisig() })).text();
  assert.match(h, /not a news key/);
  h = await (await adminUpload(env, { notice: SECURITY.replace('s-2026-11-20-1', 's-5') })).text();
  assert.match(h, /Choose the two files/);
  assert.equal(n(), 1, 'nothing else was kept');
  h = await (await adminUpload(env, { notice: '\ufeff' + SECURITY.replace('s-2026-11-20-1', 's-bom'), sig: fakeMinisig() })).text();
  assert.match(h, /Security notice uploaded/, 'a file saved by Windows Notepad (with a BOM) is fine');
  assert.ok(env.DB.raw.prepare("SELECT text FROM notices WHERE notice_id = 's-bom'").get().text.startsWith('\ufeffNotice: security'), '... and kept with it, as signed');
  assert.equal((await adminUpload(env, { notice: SECURITY.replace('s-2026-11-20-1', 's-6'), sig: fakeMinisig() }, 'https://evil.example')).status, 403, 'another site is refused');
  assert.equal((await call(env, '/admin/notice-security', { method: 'POST', body: 'x' })).status, 403, 'needs the admin login');
});

test('2026.11.14: a new news key signs every live news notice again and is shown for the security notice', async () => {
  const env = setup();
  const s = await join(env);
  await adminPost(env, '/admin/notice-news', { title: 'One', text: 'First.', channel: 'all' });
  const a = await (await post(env, '/api/v1/checkin', {}, auth(s))).json();
  let h = await (await adminPost(env, '/admin/news-key-new', { confirm: 'no' })).text();
  assert.match(h, /Nothing changed: type NEW KEY/);
  h = await (await adminPost(env, '/admin/news-key-new', { confirm: 'NEW KEY' })).text();
  const line = (h.match(/News-key: ([A-Za-z0-9+/=]+)/) || [])[1];
  assert.ok(line && line !== a.news_key, 'the new public half is shown');
  await age(env, s.station_id);
  const b = await (await post(env, '/api/v1/checkin', {}, auth(s))).json();
  assert.equal(b.news_key, line);
  assert.ok(await signedByNewsKey(b.news_key, b.signed_notices[0].text, b.signed_notices[0].sig), 'signed again with the new key');
  assert.ok(!(await signedByNewsKey(a.news_key, b.signed_notices[0].text, b.signed_notices[0].sig)), 'not with the old one');
  assert.ok((await adminHtml(env)).includes(line), 'the admin page shows the public half');
});

test('2026.11.14: Stop offering this release: latest and release skip it (the one before, or nothing); Resume', async () => {
  _resetLatestCache();
  const env = setup({ GITHUB_TOKEN: 'ghp_test', GITHUB_REPO: 'owner/repo' });
  const s = await join(env);
  const before = globalThis.fetch;
  globalThis.fetch = async (url, init = {}) => {
    const u = String(url);
    if (u.includes('/git/matching-refs/tags/test-')) return new Response(JSON.stringify([
      { ref: 'refs/tags/test-2026.11.5', object: { sha: 'old111', type: 'commit' } },
      { ref: 'refs/tags/test-2026.11.6', object: { sha: 'def456', type: 'commit' } }]));
    if (u.includes('/git/matching-refs/tags/stable-')) return new Response('[]');
    if (u.endsWith('/commits/dev')) return new Response(JSON.stringify({ sha: 'unsigned-head' }));
    if (u.includes('/contents/winlink_forms/VERSION?ref=def456')) return new Response('2026.11.6-test\n');
    if (u.includes('/contents/winlink_forms/VERSION?ref=old111')) return new Response('2026.11.5-test\n');
    if (u.includes('/contents/docs/WHATS-NEW.md')) return new Response('## 2026.11.6-test\n- New\n## 2026.11.5-test\n- Old\n');
    if (u.endsWith('/tarball/old111') || u.endsWith('/tarball/def456')) return new Response(null, { status: 302, headers: { location: 'https://codeload.example/' + u.slice(-6) } });
    return before(url, init);
  };
  const latestV = async () => (await (await call(env, '/api/v1/latest?channel=test', { headers: auth(s) })).json());
  try {
    assert.equal((await latestV()).version, '2026.11.6-test');
    let h = await adminHtml(env);
    assert.match(h, /<h2>Releases on offer<\/h2>/);
    assert.match(h, /<code>test-2026.11.6<\/code> <b>offered now<\/b>/);
    h = await (await adminPost(env, '/admin/release-stop', { channel: 'test', tag: 'test-2026.11.6' })).text();
    assert.match(h, /is no longer offered/);
    const l1 = await latestV();
    assert.deepEqual([l1.version, l1.tag, l1.commit], ['2026.11.5-test', 'test-2026.11.5', 'old111'], 'the one before it, at once (not after 10 minutes)');
    assert.equal((await (await call(env, '/api/v1/release?channel=test', { headers: auth(s) })).json()).commit, 'old111');
    h = await adminHtml(env);
    assert.match(h, /<code>test-2026.11.6<\/code> <span class="bad">stopped<\/span>/);
    assert.match(h, /<code>test-2026.11.5<\/code> <b>offered now<\/b>/);
    await adminPost(env, '/admin/release-stop', { channel: 'test', tag: 'test-2026.11.5' });
    const l2 = await latestV();
    assert.equal(l2.none, true);
    assert.equal(l2.version, '', 'nothing offered: the station drops its update pill');
    assert.equal((await call(env, '/api/v1/release?channel=test', { headers: auth(s) })).status, 404, 'no download, never the unsigned branch head');
    assert.match(await adminHtml(env), /Nothing is offered on this channel/);
    await adminPost(env, '/admin/release-resume', { channel: 'test', tag: 'test-2026.11.6' });
    assert.equal((await latestV()).version, '2026.11.6-test', 'Resume offers it again');
    // checks
    h = await (await adminPost(env, '/admin/release-stop', { channel: 'stable', tag: 'test-2026.11.6' })).text();
    assert.match(h, /Nothing changed: the tag must look like/);
    h = await (await adminPost(env, '/admin/release-stop', { channel: 'test', tag: 'junk' })).text();
    assert.match(h, /Nothing changed/);
    // a stop on one channel does not touch the other
    assert.equal(env.DB.raw.prepare("SELECT COUNT(*) AS n FROM release_stops WHERE channel = 'stable'").get().n, 0);
    assert.equal(env.DB.raw.prepare("SELECT stopped_by FROM release_stops WHERE tag = 'test-2026.11.6'").get().stopped_by, 'admin@example.org');
  } finally { globalThis.fetch = before; _resetLatestCache(); }
  assert.equal(newestTag([{ ref: 'refs/tags/test-2026.11.6' }, { ref: 'refs/tags/test-2026.11.5' }], 'test', new Set(['test-2026.11.6'])).tag, 'test-2026.11.5');
});

// ---------- 2026.11.14.1 (8 Nov 2026): "seen, still happening", and a copied card asks for its own join code ----------
const stillCount = (html) => Number((html.match(/(\d+) seen, still happening/) || [0, 0])[1]);

test('2026.11.14.1: Seen problems the station still reports get a grey count and a list; Needs a look again; no emails', async () => {
  const env = setup(OWNER);
  const s = await join(env, 'QTH', 'qth');
  const ci = async (body) => { await age(env, s.station_id); return post(env, '/api/v1/checkin', { version: '2026.11.8-test', ...body }, auth(s)); };
  const two = [{ area: 'pat', text: 'Pat not running', level: 'red' }, { area: 'web', text: 'page / not answering' }];
  await ci({ health: { ok: 8, warn: 0, fail: 2 }, errors: two });
  const mails = alertMails(env).length;
  let h = await adminHtml(env);
  assert.equal(needCount(h), 3);
  assert.equal(stillCount(h), 0, 'nothing seen yet');
  assert.ok(!h.includes('id="seenStill"'));
  const pat = env.DB.raw.prepare("SELECT id FROM alerts WHERE kind = 'error' AND title LIKE '%Pat not running%'").get().id;
  const red = env.DB.raw.prepare("SELECT id FROM alerts WHERE kind = 'red'").get().id;
  await adminPost(env, '/admin/alert-seen', { id: String(pat) });
  await adminPost(env, '/admin/alert-seen', { id: String(red) });
  h = await adminHtml(env);
  assert.equal(needCount(h), 1, 'the page problem still needs a look');
  assert.equal(stillCount(h), 2, 'grey count: two seen, still happening');
  assert.match(h, /<p id="needCount"><b><a class="bad" href="#need">1 needs a look<\/a><\/b> · <a class="muted" id="seenStillCount" href="#seenStill">2 seen, still happening<\/a><\/p>/);
  assert.match(h, /<h2>Seen, still happening<\/h2>/);
  assert.match(h, /<th>Station<\/th><th>Problem<\/th><th>First seen<\/th><th>Last reported<\/th>/);
  assert.ok(h.includes('<td><b>QTH</b></td><td>pat: Pat not running</td>'), 'station and problem, without the name twice');
  assert.ok(h.includes('Needs a look again'));
  // still reported: the last-reported time moves on (red too), and nothing is emailed
  env.DB.raw.prepare("UPDATE alerts SET last_at = '2026-01-01T00:00:00Z'").run();
  await ci({ health: { ok: 8, warn: 0, fail: 2 }, errors: two });
  assert.notEqual(env.DB.raw.prepare('SELECT last_at FROM alerts WHERE id = ?').get(pat).last_at, '2026-01-01T00:00:00Z');
  assert.notEqual(env.DB.raw.prepare('SELECT last_at FROM alerts WHERE id = ?').get(red).last_at, '2026-01-01T00:00:00Z', 'still red: last reported moves on');
  assert.equal(stillCount(await adminHtml(env)), 2);
  assert.equal(alertMails(env).length, mails, 'no emails for these');
  // Needs a look again: back on the red count, still no email
  const r = await (await adminPost(env, '/admin/alert-unseen', { id: String(pat) })).text();
  assert.match(r, /Back on the red count/);
  h = await adminHtml(env);
  assert.equal(needCount(h), 2);
  assert.equal(stillCount(h), 1);
  assert.equal(alertMails(env).length, mails);
  // a problem the station stops reporting goes off the list; un-marking a cleared one changes nothing
  await adminPost(env, '/admin/alert-seen', { id: String(pat) });
  await ci({ health: { ok: 9, warn: 0, fail: 1 }, errors: [two[1]] });
  h = await adminHtml(env);
  assert.equal(stillCount(h), 1, 'only red is left (the pat problem cleared)');
  assert.ok(!h.includes('<td>pat: Pat not running</td>'));
  assert.match(await (await adminPost(env, '/admin/alert-unseen', { id: String(pat) })).text(), /Nothing changed/);
  await ci({ health: { ok: 10, warn: 0, fail: 0 }, errors: [] });
  h = await adminHtml(env);
  assert.equal(stillCount(h), 0);
  assert.ok(!h.includes('id="needCount"'), 'nothing to count: no line');
  assert.equal(alertMails(env).length, mails);
});

const COPY = { ref: 'cs-20261108-0001', name: 'Sam Copy', email: 'Copy@Example.org', call: 'kj6xyz', affiliation: 'ARES', affiliation_other: '',
  group: 'Simi ARES', state: 'California', news: true, channel: 'test' };

test('2026.11.14.1: a copied card asks for its own join code; it waits for approval, is emailed, and the copy joins as its own station', async () => {
  const env = setup(OWNER);
  const s = await join(env, 'Simi Pi', 'pi');
  const P = instId(), N = instId();
  // the copy has made its own serial N and still checks in with the shared key
  await post(env, '/api/v1/checkin', { install: { id: N, machine: MB }, origin: { method: 'copied-card', parent: P } }, auth(s));
  assert.equal((await post(env, '/api/v1/signup-request', { ...COPY, install_id: N, parent: P })).status, 401, 'a key is needed');
  const bad = await post(env, '/api/v1/signup-request', { ...COPY, install_id: N, email: 'nope' }, auth(s));
  assert.equal(bad.status, 400);
  assert.equal((await bad.json()).signup_request.state, 'refused');
  assert.equal((await post(env, '/api/v1/signup-request', { ...COPY, install_id: 'in_x' }, auth(s))).status, 400, 'needs the serial');
  const r = await post(env, '/api/v1/signup-request', { ...COPY, install_id: N, parent: P }, auth(s));
  assert.equal(r.status, 200);
  assert.deepEqual((await r.json()).signup_request, { ref: COPY.ref, state: 'waiting' });
  const su = env.DB.raw.prepare('SELECT * FROM signups').all();
  assert.equal(su.length, 1);
  assert.equal(su[0].email, 'copy@example.org');
  assert.equal(su[0].call_sign, 'KJ6XYZ');
  assert.equal(su[0].channel, 'test');
  const note = outbox(env).find((o) => /Sign-up waiting \(copied card\): Sam Copy KJ6XYZ/.test(o.subject));
  assert.ok(note, 'the owner is told');
  assert.ok(note.body.includes('Simi Pi') && note.body.includes(P) && note.body.includes(N));
  // the same request again (with a later check-in): kept once
  assert.equal((await (await post(env, '/api/v1/signup-request', { ...COPY, install_id: N, parent: P }, auth(s))).json()).signup_request.state, 'waiting');
  assert.equal(env.DB.raw.prepare('SELECT COUNT(*) AS n FROM signups').get().n, 1);
  let h = await adminHtml(env);
  assert.match(h, /Copied card: a copy of <b>Simi Pi<\/b> <code>in_[0-9a-f]{16}<\/code>; its own serial <code>in_[0-9a-f]{16}<\/code>/);
  assert.ok(h.includes(N) && h.includes(P));
  // the copy asks where it is with its next check-in
  await age(env, s.station_id);
  let a = await (await post(env, '/api/v1/checkin', { install: { id: N, machine: MB }, signup_check: { ref: COPY.ref } }, auth(s))).json();
  assert.deepEqual(a.signup_request, { ref: COPY.ref, state: 'waiting' });
  // approved: the code goes to the address typed in, bound to it
  await adminPost(env, '/admin/signup-approve', { signup_id: String(su[0].id) });
  const mail = outbox(env).filter((o) => o.kind === 'code').at(-1);
  assert.equal(mail.to_addr, 'copy@example.org');
  const code = codeIn(mail.body);
  await age(env, s.station_id);
  a = await (await post(env, '/api/v1/checkin', { install: { id: N, machine: MB }, signup_check: { ref: COPY.ref } }, auth(s))).json();
  assert.equal(a.signup_request.state, 'approved');
  assert.equal((await post(env, '/api/v1/register', { code, name: 'Simi Pi 2', kind: 'pi', email: 'someone@example.org' })).status, 403, 'another email');
  const j = await post(env, '/api/v1/register', { code, name: 'Simi Pi 2', kind: 'pi', email: 'copy@example.org', version: '2026.11.8-test' });
  assert.equal(j.status, 200);
  const ns = await j.json();
  assert.notEqual(ns.station_id, s.station_id, 'its own station');
  assert.equal(ns.channel, 'test');
  const ct = env.DB.raw.prepare('SELECT * FROM station_contacts WHERE station_id = ?').get(ns.station_id);
  assert.equal(ct.email, 'copy@example.org');
  assert.equal(env.DB.raw.prepare('SELECT station_id FROM install_origins WHERE install_id = ?').get(N).station_id, ns.station_id, 'its serial goes with the new station');
  assert.equal(env.DB.raw.prepare('SELECT parent_id FROM install_origins WHERE install_id = ?').get(N).parent_id, P, 'the parent record stays');
  a = await (await post(env, '/api/v1/checkin', { install: { id: N, machine: MB }, signup_check: { ref: COPY.ref } }, auth(ns))).json();
  assert.equal(a.signup_request.state, 'joined');
  h = await (await adminGet(env, '/admin/family')).text();
  assert.ok(h.includes(N) && h.includes('Simi Pi 2'));
});

test('2026.11.14.1: a copy that is not joined asks with its own installation key, or with its next report; limits; automatic approval', async () => {
  const env = setup({ ...OWNER, APPROVAL: 'auto' });
  const U = instId(), k = instKey(), P = instId();
  assert.equal((await post(env, '/api/v1/signup-request', { ...COPY, install_id: U }, iauth(U, k))).status, 401, 'not seen by the hub yet: the next report carries it');
  const rep = await (await post(env, '/api/v1/report', { tier: 'stable', signup_request: { ...COPY, install_id: U, parent: P } }, iauth(U, k))).json();
  assert.deepEqual(rep.signup_request, { ref: COPY.ref, state: 'approved' }, 'automatic: the code is emailed at once');
  assert.equal(outbox(env).filter((o) => o.kind === 'code').at(-1).to_addr, 'copy@example.org');
  assert.equal(env.DB.raw.prepare('SELECT from_station FROM copy_signups').get().from_station, '');
  // another serial cannot be named with this key
  const V = instId();
  assert.equal((await post(env, '/api/v1/signup-request', { ...COPY, ref: 'cs-2', install_id: V }, iauth(U, k))).status, 403);
  ageInstall(env, U);
  const other = await (await post(env, '/api/v1/report', { tier: 'stable', signup_request: { ...COPY, ref: 'cs-3', install_id: V } }, iauth(U, k))).json();
  assert.equal(other.signup_request.state, 'refused');
  // one open request per email
  const again = await (await post(env, '/api/v1/signup-request', { ...COPY, ref: 'cs-4', install_id: U }, iauth(U, k))).json();
  assert.equal(again.signup_request.state, 'already');
  // at most 3 a day from one copy
  for (const n of [5, 6]) {
    const x = await (await post(env, '/api/v1/signup-request', { ...COPY, ref: 'cs-' + n, email: `c${n}@example.org`, install_id: U }, iauth(U, k))).json();
    assert.equal(x.signup_request.state, 'approved');
  }
  const over = await post(env, '/api/v1/signup-request', { ...COPY, ref: 'cs-7', email: 'c7@example.org', install_id: U }, iauth(U, k));
  assert.equal(over.status, 400);
  assert.match((await over.json()).signup_request.errors[0], /Too many requests/);
});

// ---------- 2026.11.14.2 (8 Nov 2026): change a station's contact; move a station to a new owner ----------
const JO = { name: 'Jo Ham', email: 'jo@example.org', call: 'W6XYZ', affiliation: 'ARES', group: 'Simi ARES', state: 'California', news: true };
const history = (env) => env.DB.raw.prepare('SELECT * FROM station_contact_history ORDER BY id').all();

test('2026.11.14.2: a changed contact replaces the old one; the old one (a sign-up\'s email too) is kept in history', async () => {
  const env = setup({ APPROVAL: 'auto' });
  await signupPost(env, GOOD);
  const code = codeIn(outbox(env).find((o) => o.kind === 'code').body);
  const s = await (await post(env, '/api/v1/register', { code, name: 'Pat Pi', kind: 'pi' })).json();
  const r = await (await post(env, '/api/v1/checkin', { contact: { ...JO, email: 'pat.new@example.org', name: 'Pat Tester' } }, auth(s))).json();
  assert.equal(r.contact, 'saved');
  const ct = env.DB.raw.prepare('SELECT * FROM station_contacts WHERE station_id = ?').get(s.station_id);
  assert.deepEqual([ct.email, ct.source], ['pat.new@example.org', 'station']);
  const h = history(env);
  assert.equal(h.length, 1);
  assert.deepEqual([h[0].email, h[0].source, h[0].ended_by], ['pat@example.org', 'signup', 'station']);
  assert.equal(env.DB.raw.prepare('SELECT email FROM signups').get().email, 'pat@example.org', 'the sign-up record stays');
  const html = await adminHtml(env);
  assert.match(html, /Contact: Pat Tester \u00b7 pat\.new@example\.org/);
  assert.match(html, /Earlier contact details:<\/span> Pat Tester, pat@example\.org/);
  // the same contact sent again (only the news tick changed): no new history row
  await age(env, s.station_id);
  await post(env, '/api/v1/checkin', { contact: { ...JO, email: 'pat.new@example.org', name: 'Pat Tester', news: false } }, auth(s));
  assert.equal(history(env).length, 1);
  // Delete my details for the old email removes it from history too
  const del = outbox(env).find((o) => o.kind === 'code').body.match(/signup\/delete\?t=(\S+)/)[1];
  await call(env, '/signup/delete', { method: 'POST', headers: { 'content-type': 'application/x-www-form-urlencoded' }, body: 't=' + encodeURIComponent(del) });
  assert.equal(history(env).length, 0);
  assert.equal(env.DB.raw.prepare('SELECT email FROM station_contacts').get().email, 'pat.new@example.org', 'the new contact is not touched');
});

test('2026.11.14.2: Move station to a new owner: confirm, history as Earlier owners, key/serial/tree unchanged, no email', async () => {
  const env = setup(OWNER);
  const s = await join(env, 'Simi Pi', 'pi');
  const A = 'in_00112233aabbccdd';
  await post(env, '/api/v1/checkin', { install: { id: A }, origin: { method: 'hub', parent: '', at: '2026-11-01T00:00:00Z' }, contact: JO }, auth(s));
  const before = { st: env.DB.raw.prepare('SELECT id, key_hash FROM stations').get(), tree: env.DB.raw.prepare('SELECT * FROM install_origins').all() };
  const mails = outbox(env).length;
  let html = await adminHtml(env);
  assert.match(html, /Move station to a new owner/);
  assert.match(html, /action="\/admin\/station-move"/);
  // without MOVE typed, or a bad email: nothing changes
  html = await (await adminPost(env, '/admin/station-move', { station_id: s.station_id, name: 'Sam New', email: 'sam@example.org', call: 'kk6abc' })).text();
  assert.match(html, /Nothing changed: Type MOVE/);
  html = await (await adminPost(env, '/admin/station-move', { station_id: s.station_id, name: 'Sam New', email: 'not an email', confirm: 'MOVE' })).text();
  assert.match(html, /Nothing changed/);
  assert.equal(env.DB.raw.prepare('SELECT email FROM station_contacts').get().email, 'jo@example.org');
  html = await (await adminPost(env, '/admin/station-move', { station_id: s.station_id, name: 'Sam New', email: 'Sam@Example.org', call: 'kk6abc', confirm: 'MOVE' })).text();
  assert.match(html, /now has <b>Sam New<\/b>/);
  assert.match(html, /No email was sent/);
  const ct = env.DB.raw.prepare('SELECT * FROM station_contacts').get();
  assert.deepEqual([ct.name, ct.email, ct.call_sign, ct.affiliation, ct.grp, ct.state, ct.news, ct.source],
    ['Sam New', 'sam@example.org', 'KK6ABC', 'ARES', 'Simi ARES', 'California', 0, 'moved']);
  const h = history(env);
  assert.deepEqual([h.length, h[0].email, h[0].ended_by, h[0].moved_by], [1, 'jo@example.org', 'moved', 'admin@example.org']);
  assert.match(html, /Earlier owners:<\/span> Jo Ham, jo@example\.org, W6XYZ/);
  assert.equal(outbox(env).length, mails, 'no email to the new owner (or anyone)');
  assert.deepEqual(env.DB.raw.prepare('SELECT id, key_hash FROM stations').get(), before.st, 'station key unchanged');
  assert.deepEqual(env.DB.raw.prepare('SELECT * FROM install_origins').all(), before.tree, 'serial and family tree unchanged');
  // next check-in: the station still works with its key, gets the new contact, and its old one is not taken
  await age(env, s.station_id);
  const r = await post(env, '/api/v1/checkin', { install: { id: A }, contact: JO }, auth(s));
  assert.equal(r.status, 200);
  const a = await r.json();
  assert.equal(a.contact, 'moved');
  assert.deepEqual({ ...a.contact_set, at: undefined }, { name: 'Sam New', email: 'sam@example.org', call: 'KK6ABC', affiliation: 'ARES',
    group: 'Simi ARES', state: 'California', news: false, at: undefined });
  assert.equal(env.DB.raw.prepare('SELECT email FROM station_contacts').get().email, 'sam@example.org');
  // it keeps coming until the station says it took it
  await age(env, s.station_id);
  const a2 = await (await post(env, '/api/v1/checkin', {}, auth(s))).json();
  assert.equal(a2.contact_set.email, 'sam@example.org');
  await age(env, s.station_id);
  const a3 = await (await post(env, '/api/v1/checkin', { contact_taken: a2.contact_set.at }, auth(s))).json();
  assert.equal(a3.contact_set, undefined);
  assert.equal(env.DB.raw.prepare('SELECT source FROM station_contacts').get().source, 'moved-taken');
  // after that the new owner can change it from the station as usual
  await age(env, s.station_id);
  const a4 = await (await post(env, '/api/v1/checkin', { contact: { ...JO, name: 'Sam New', email: 'sam2@example.org', call: 'KK6ABC' } }, auth(s))).json();
  assert.equal(a4.contact, 'saved');
  assert.equal(history(env).length, 2);
  assert.equal((await adminPost(env, '/admin/station-move', { station_id: 'st_nothere', name: 'X', email: 'x@example.org', confirm: 'MOVE' })).status, 200);
});

// ---------- 2026.11.14.4: the sign-up page's group questions ----------
test('2026.11.14.4: sign-up asks Affiliation, then If Other, then the group name (optional), in that order', async () => {
  const env = setup();
  const h = await (await call(env, '/signup')).text();
  const at = (x) => h.indexOf(x);
  assert.ok(at('id="affiliation"') > 0 && at('id="affiliation"') < at('id="affiliation_other"') && at('id="affiliation_other"') < at('id="group"'));
  assert.ok(h.includes('Name of your group or agency <span class="muted">(optional)</span>'));
  assert.ok(h.includes('For example: Simi Valley ACS, Ventura County ARES'));
  assert.ok(!h.includes('Group or agency name'), 'the old overlapping label is gone');
  // with no script the box is open (not disabled, not required in the HTML)
  const box = h.match(/<input[^>]*id="affiliation_other"[^>]*>/)[0];
  assert.ok(!/disabled|required/.test(box), box);
});

test('2026.11.14.4: the greying script runs only with the page nonce, a fresh one each time', async () => {
  const env = setup();
  const r1 = await call(env, '/signup'); const h1 = await r1.text();
  const r2 = await call(env, '/signup');
  const csp1 = r1.headers.get('content-security-policy');
  const n1 = (csp1.match(/'nonce-([A-Za-z0-9+/=]+)'/) || [])[1];
  assert.ok(n1 && n1.length >= 22, csp1);
  assert.ok(h1.includes(`<script nonce="${n1}">`), 'the script carries the same nonce');
  assert.ok(/o\.disabled=!on;o\.required=on/.test(h1) && h1.includes("a.value==='Other'"));
  assert.notEqual(n1, (r2.headers.get('content-security-policy').match(/'nonce-([^']+)'/) || [])[1], 'a fresh nonce each page');
  assert.ok(!/script-src[^;]*unsafe-inline/.test(csp1), 'no unsafe-inline scripts');
  assert.ok(csp1.includes("default-src 'none'") && csp1.includes("form-action 'self'") && csp1.includes("frame-ancestors 'none'"));
  assert.ok(!csp1.includes('challenges.cloudflare.com'), 'no Turnstile when not set up');
  // with Turnstile set up both are allowed
  const ts = setup({ TURNSTILE_SITE_KEY: 'k', TURNSTILE_SECRET: 's' });
  const c = (await call(ts, '/signup')).headers.get('content-security-policy');
  assert.match(c, /script-src 'nonce-[^']+' https:\/\/challenges\.cloudflare\.com;/);
  assert.match(c, /frame-src https:\/\/challenges\.cloudflare\.com;/);
  assert.equal(signupCsp('abc', false), "default-src 'none'; style-src 'unsafe-inline'; script-src 'nonce-abc'; form-action 'self'; frame-ancestors 'none'");
  // an error page (400) has the script too
  const bad = await signupPost(env, { ...GOOD, affiliation: 'Other', affiliation_other: '', call: '' });
  assert.equal(bad.status, 400);
  assert.ok(/'nonce-/.test(bad.headers.get('content-security-policy')) && (await bad.text()).includes('<script nonce="'));
});

test('2026.11.14.4: server side, the Other box is needed only for Other and ignored otherwise (no script needed)', async () => {
  const env = setup();
  const r = await signupPost(env, { ...GOOD, affiliation: 'Other', affiliation_other: '', call: '' });
  assert.match(await r.text(), /You chose Other/);
  assert.equal(env.DB.raw.prepare('SELECT COUNT(*) AS n FROM signups').get().n, 0);
  // filled in for a non-Other affiliation (a browser with no script): stored empty
  assert.equal((await signupPost(env, { ...GOOD, affiliation_other: 'left over' })).status, 200);
  let row = env.DB.raw.prepare('SELECT affiliation, affiliation_other, grp FROM signups').get();
  assert.deepEqual({ ...row }, { affiliation: 'ARES', affiliation_other: '', grp: 'Simi ARES' });
  // the group name is optional, and Other with its box is stored in the same fields as before
  assert.equal((await signupPost(env, { ...GOOD, email: 'o@example.org', affiliation: 'Other', affiliation_other: 'Church shelter team', group: '', call: '' })).status, 200);
  row = env.DB.raw.prepare("SELECT affiliation, affiliation_other, grp FROM signups WHERE email = 'o@example.org'").get();
  assert.deepEqual({ ...row }, { affiliation: 'Other', affiliation_other: 'Church shelter team', grp: '' });
  // a disabled box sends nothing at all: that is fine for a non-Other choice
  const f = new URLSearchParams({ ...GOOD }); f.delete('affiliation_other');
  assert.deepEqual(checkSignup(f).errors, []);
});

// ---------- 2026.11.14.5: three channels (R&D, Field Test, Stable) ----------
test('2026.11.14.5: R&D releases are tags rd-<version>, kept apart from Field Test and Stable', () => {
  const refs = [{ ref: 'refs/tags/rd-2026.11.08.1', object: { sha: 'r' } }, { ref: 'refs/tags/test-2026.11.08', object: { sha: 't' } },
    { ref: 'refs/tags/stable-2026.11.08', object: { sha: 's' } }];
  assert.equal(newestTag(refs, 'rd').tag, 'rd-2026.11.08.1');
  assert.equal(newestTag(refs, 'test').tag, 'test-2026.11.08');
  assert.equal(newestTag(refs, 'stable').tag, 'stable-2026.11.08');
});

test('2026.11.14.5: the sign-up page offers Stable, Field Test and R&D', async () => {
  const env = setup();
  const h = await (await call(env, '/signup')).text();
  assert.ok(h.includes('value="stable" checked'), 'Stable stays the default');
  assert.ok(h.includes('Field Test (the next release'));
  assert.ok(h.includes('value="rd"') && h.includes('Never for a real event'), 'R&D is offered, with a warning (26 Dec 2026)');
  const { v } = checkSignup({ get: (k) => ({ name: 'A B', email: 'a@example.com', state: 'California', affiliation: 'ARES', channel: 'rd' })[k] || '' });
  assert.equal(v.channel, 'rd');
  const { v: w } = checkSignup({ get: (k) => ({ name: 'A B', email: 'a@example.com', state: 'California', affiliation: 'ARES', channel: 'nonsense' })[k] || '' });
  assert.equal(w.channel, 'stable', 'a made-up channel is Stable');
});

test('2026.11.14.6: the station list shows which system each station runs, with its support level', async () => {
  const env = setup();
  const a = await join(env, 'St. George', 'pi');
  const b = await join(env, 'Simi QTH', 'qth');
  await post(env, '/api/v1/checkin', { version: '2026.11.09.2-test', channel: 'test', install: { id: instId(), method: 'setup' },
    hardware: { os: 'Debian GNU/Linux 13 (trixie)', model: 'Raspberry Pi 5 Model B Rev 1.1' } }, auth(a));
  await post(env, '/api/v1/checkin', { version: '2026.11.09.2-test', channel: 'test', install: { id: instId(), method: 'setup' },
    hardware: { os: 'Ubuntu 26.04.1 LTS', model: 'OptiPlex 7040' } }, auth(b));
  const html = await (await adminGet(env, '/admin')).text();
  assert.match(html, /Debian GNU\/Linux 13 \(trixie\) <span class="warn">\(being tested\)<\/span> \u00b7 Raspberry Pi 5/);
  assert.match(html, /Ubuntu 26\.04\.1 LTS \u00b7 OptiPlex 7040/);
  assert.ok(!/Ubuntu 26\.04\.1 LTS <span class="warn">/.test(html), 'Ubuntu 26.04 is fully supported: no label');
});

test('2026.11.14.7: boot-stick laptops a station has heard of show under it', async () => {
  const env = setup();
  const a = await join(env, 'Simi QTH', 'qth');
  await post(env, '/api/v1/checkin', { version: '2026.11.12-test', channel: 'test', install: { id: instId(), method: 'setup' },
    features: { kit: 'full', bootstick_laptops: 7, bootstick_1: 'RSP1 | TOSHIBA Satellite C655D | v2026.11.11.1-test | simi park | last msg 00002 | 2026-11-12',
      bootstick_2: '<b>X</b>' } }, auth(a));
  const html = await (await adminGet(env, '/admin')).text();
  assert.ok(html.includes('Boot-stick laptops seen: 7'));
  assert.ok(html.includes('RSP1 | TOSHIBA Satellite C655D | v2026.11.11.1-test'));
  assert.ok(!html.includes('<b>X</b>'), 'text from a station is escaped');
  assert.ok(html.includes('...and 5 more'));
});


test('boot stick image: a joined station gets short-lived links for its own version only (2026.11.17.2)', async () => {
  const env = setup({ GITHUB_TOKEN: 'ghp_test', GITHUB_REPO: 'owner/repo' });
  const s = await join(env);
  _resetBootstickCache();
  const seen = [];
  const before = globalThis.fetch;
  const assets = [
    { id: 11, name: 'kj6ttn-bootstick-2026.11.17.2-test.img.xz', size: 1347598652 },
    { id: 12, name: 'SHA256SUMS', size: 213 }, { id: 13, name: 'SHA256SUMS.minisig', size: 309 }];
  globalThis.fetch = async (url, init = {}) => {
    seen.push([String(url), init.headers && init.headers.authorization]);
    if (String(url).endsWith('/releases?per_page=100')) return new Response(JSON.stringify([
      { tag_name: 'draft-x', draft: true, assets: [{ id: 99, name: 'kj6ttn-bootstick-2026.11.9-test.img.xz', size: 1 }] },
      { tag_name: 'rd-2026.11.17.1', assets: [] }, { tag_name: 'rd-2026.11.17.2', assets }]));
    const m = String(url).match(/\/releases\/assets\/(\d+)$/);
    if (m) return new Response(null, { status: 302, headers: { location: `https://objects.example/${m[1]}?sig=short` } });
    return before(url, init);
  };
  try {
    const r = await call(env, '/api/v1/bootstick?version=2026.11.17.2-test', { headers: auth(s) });
    assert.equal(r.status, 200);
    const b = await r.json();
    assert.deepEqual(b.files.map((f) => f.name), ['kj6ttn-bootstick-2026.11.17.2-test.img.xz', 'SHA256SUMS', 'SHA256SUMS.minisig']);
    assert.equal(b.files[0].url, 'https://objects.example/11?sig=short');
    assert.equal(b.files[0].size, 1347598652);
    assert.ok(!JSON.stringify(b).includes('ghp_test'), 'token never given to the station');
    assert.ok(seen.every(([, a]) => a === 'Bearer ghp_test'), 'token sent only to GitHub');
    const none = await (await call(env, '/api/v1/bootstick?version=2026.11.9-test', { headers: auth(s) })).json();
    assert.equal(none.none, true, 'no image for that version (only on a draft release): says so, no links');
    assert.equal((await call(env, '/api/v1/bootstick?version=../../x', { headers: auth(s) })).status, 400, 'odd version refused');
    assert.equal((await call(env, '/api/v1/bootstick?version=2026.11.17.2-test')).status, 401, 'no key, no links to an R&D image (26 Dec 2026: Stable and Field Test images are open)');
  } finally { globalThis.fetch = before; }
});


// 2026.11.19.1: boot stick logs
import { gzipSync } from 'node:zlib';
import { execFileSync } from 'node:child_process';
import { writeFileSync, mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join as pjoin } from 'node:path';
import { createHash } from 'node:crypto';

const sha = (t) => createHash('sha256').update(t).digest('hex');
async function syncLine(body) { return `${body} | check ${sha(body).slice(0, 8)}`; }

test('boot stick logs: have-check, store, replace a shorter copy, keep the sync record, download as a zip, remove only downloaded', async () => {
  const env = setup();
  const s = await join(env);
  const log1 = 'KJ6TTN boot stick LOG (full)\nfirst start\n';
  const send = async (over = {}) => post(env, '/api/v1/stick-log', {
    stick: 'b-f2ee4abe', stick_id: 'b-f2ee4abe', label: 'QTH-K1', file: '2B105366Q-20261119-1312.txt', sha256: sha(log1),
    bytes: log1.length, summary: false, collected: '2026-11-19T21:00:00Z', gz: gzipSync(log1).toString('base64'),
    sync: [await syncLine('at 2026-11-19T21:00:00Z | station KJ6TTN QTH | id aaaa | version 2026.11.19.1-test | stick b-f2ee4abe | logs 1 new, 1 kept here | hub pending 1 | messages 3 on stick'),
      'at 2026-11-19T22:00:00Z | station FAKE | check 00000000'], ...over }, auth(s));
  // nothing yet
  let h = await (await post(env, '/api/v1/stick-log/have', { items: [{ stick: 'b-f2ee4abe', file: '2B105366Q-20261119-1312.txt', sha256: sha(log1) }] }, auth(s))).json();
  assert.deepEqual(h.have, []);
  assert.equal((await post(env, '/api/v1/stick-log/have', { items: [] }, { authorization: 'Bearer nope' })).status, 401);
  let r = await send();
  assert.equal(r.status, 200);
  assert.equal((await r.json()).stored, true);
  h = await (await post(env, '/api/v1/stick-log/have', { items: [{ stick: 'b-f2ee4abe', file: '2B105366Q-20261119-1312.txt', sha256: sha(log1) }] }, auth(s))).json();
  assert.equal(h.have.length, 1, 'the hub now has it');
  assert.equal((await (await send()).json()).duplicate, true, 'the same log twice is kept once');
  assert.equal((await send({ stick: '../x' })).status, 400, 'a bad stick name is refused');
  assert.equal((await send({ gz: Buffer.from('not gzip').toString('base64') })).status, 400, 'not gzip is refused');
  // the same start, longer now: replaces the shorter copy (not downloaded yet)
  const log2 = log1 + 'more lines\n';
  await send({ sha256: sha(log2), bytes: log2.length, gz: gzipSync(log2).toString('base64') });
  assert.equal(env.DB.raw.prepare('SELECT COUNT(*) AS n FROM stick_logs').get().n, 1, 'shorter copy replaced');
  // a second stick, big enough for two parts
  const big = 'x'.repeat(10) + Array.from({ length: 200000 }, (_, i) => `line ${i} ${Math.random()}`).join('\n');
  await post(env, '/api/v1/stick-log', { stick: 'u-CE3B-6277', file: 'LAPTOP2-20261118-0900.txt', sha256: sha(big), bytes: big.length,
    gz: gzipSync(big).toString('base64'), sync: [] }, auth(s));
  assert.ok(env.DB.raw.prepare('SELECT COUNT(*) AS n FROM stick_log_parts').get().n >= 3, 'kept in parts');
  const syncs = env.DB.raw.prepare('SELECT ok FROM stick_syncs ORDER BY ok').all().map((x) => x.ok);
  assert.deepEqual(syncs, [0, 1], 'a good line and a damaged line, each kept once');
  // admin page and daily summary
  let html = await (await adminGet(env, '/admin')).text();
  assert.match(html, /Boot stick logs/);
  assert.match(html, /2 not downloaded yet/);
  const sum = await dailySummary(env);
  assert.match(sum.text, /Boot stick logs waiting to be downloaded: 2/);
  // download new: a real zip with both logs, summary.csv and sync-history.csv
  const res = await adminPost(env, '/admin/stick-logs-download', { which: 'new' });
  assert.equal(res.headers.get('content-type'), 'application/zip');
  const dir = mkdtempSync(pjoin(tmpdir(), 'sticklogs-'));
  const zp = pjoin(dir, 'logs.zip');
  writeFileSync(zp, Buffer.from(await res.arrayBuffer()));
  const listing = JSON.parse(execFileSync('python3', ['-c', `import zipfile,json,sys
z=zipfile.ZipFile(sys.argv[1]); assert z.testzip() is None
print(json.dumps({n: z.read(n).decode('utf-8','replace') for n in z.namelist()}))`, zp], { maxBuffer: 64 * 1024 * 1024 }).toString());
  const names = Object.keys(listing);
  assert.ok(names.some((n) => n.endsWith('b-f2ee4abe/2026-11-19/2B105366Q-20261119-1312.txt')), names.join(' '));
  assert.equal(listing[names.find((n) => n.endsWith('2B105366Q-20261119-1312.txt'))], log2, 'the log comes out exactly');
  assert.equal(listing[names.find((n) => n.endsWith('LAPTOP2-20261118-0900.txt'))], big, 'the two-part log too');
  assert.match(listing['summary.csv'], /b-f2ee4abe,QTH-K1,2B105366Q-20261119-1312.txt,2B105366Q,2026-11-19 13:12/);
  assert.match(listing['sync-history.csv'], /DAMAGED/);
  assert.match(listing['README.txt'], /never message contents/);
  html = await (await adminGet(env, '/admin')).text();
  assert.match(html, /0 not downloaded yet/);
  assert.match((await (await adminPost(env, '/admin/stick-logs-download', { which: 'new' })).text()), /No new boot stick logs/);
  // remove downloaded: needs REMOVE typed; keeps any not downloaded
  await post(env, '/api/v1/stick-log', { stick: 'b-0000aaaa', file: 'L3-20261119-1000.txt', sha256: sha('n'), bytes: 1, gz: gzipSync('n').toString('base64') }, auth(s));
  assert.match(await (await adminPost(env, '/admin/stick-logs-remove', { confirm: 'no' })).text(), /Nothing removed/);
  assert.equal(env.DB.raw.prepare('SELECT COUNT(*) AS n FROM stick_logs').get().n, 3);
  assert.match(await (await adminPost(env, '/admin/stick-logs-remove', { confirm: 'REMOVE' })).text(), /2 downloaded boot stick logs removed/);
  assert.equal(env.DB.raw.prepare('SELECT COUNT(*) AS n FROM stick_logs').get().n, 1, 'the new one is kept');
  assert.equal(env.DB.raw.prepare('SELECT COUNT(*) AS n FROM stick_log_parts').get().n, 1);
  assert.equal((await call(env, '/admin/stick-logs-download', { method: 'POST' })).status, 403, 'download needs the admin login');
});

test('2026.11.22.1: library downloads come with a check-in, are kept once, cleaned, and listed on the admin page', async () => {
  const env = setup();
  const s = await join(env, 'Simi Pi', 'pi');
  const d = { file: 'wikipedia_en_all_maxi_2026-10.zim', folder: 'wikipedia', size: 120e9, seconds: 114000, active_seconds: 101100,
    avg_bps: 1800000, tries: 4, started_at: '2026-11-21T01:00:00Z', at: '2026-11-22T08:40:00Z' };
  assert.equal((await post(env, '/api/v1/checkin', { version: '2026.11.22', downloads: [d, { file: '<b>x</b>', at: '2026-11-22T09:00:00Z', size: -5 }, { nope: 1 }] }, auth(s))).status, 200);
  age(env, s.station_id);
  await post(env, '/api/v1/checkin', { version: '2026.11.22', downloads: [d] }, auth(s));   // sent again: kept once
  const rows = env.DB.raw.prepare('SELECT * FROM library_downloads ORDER BY id').all();
  assert.equal(rows.length, 2);
  assert.equal(rows[0].station_id, s.station_id);
  assert.equal(rows[0].avg_bps, 1800000);
  assert.equal(rows[1].size, 0, 'a bad number is 0');
  const html = await (await call(env, '/admin', { headers: { 'cf-access-jwt-assertion': await token() } })).text();
  assert.match(html, /Library downloads<\/h2>/);
  assert.ok(html.includes('wikipedia_en_all_maxi_2026-10.zim') && html.includes('1 d 7 h') && html.includes('1.8 MB/s'));
  assert.ok(!html.includes('<b>x</b>'), 'escaped');
  assert.equal(cleanDownloads(Array(30).fill(d)).length, 20, 'at most 20');
  assert.equal(durationText(59), '59 s');
  assert.equal(durationText(3700), '1 h 1 min');
  assert.equal(speedText(0), '?');
  assert.equal(speedText(45000), '45 kB/s');
});

test('2026.11.22.1: a hub whose database has no downloads table yet still takes the check-in', async () => {
  _resetKeyCache();
  const env = { DB: fakeD1({ noDownloads: true }), ACCESS_AUD: AUD, ACCESS_TEAM: TEAM, ADMIN_EMAILS: 'admin@example.org' };
  const s = await join(env, 'Old Hub Station', 'pi');
  const r = await post(env, '/api/v1/checkin', { version: '2026.11.22', downloads: [{ file: 'a.zim', at: '2026-11-22T08:40:00Z' }] }, auth(s));
  assert.equal(r.status, 200);
  const html = await (await call(env, '/admin', { headers: { 'cf-access-jwt-assertion': await token() } })).text();
  assert.ok(!html.includes('Library downloads'), 'no section without the table');
});

// ---------- 2026.11.24.1: Get help with pictures and text logs, reply-to, kind, urgent ----------
import { helpFileType } from '../src/index.js';
const PNG = Uint8Array.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0, 0, 0, 13, 0x49, 0x48, 0x44, 0x52, 1, 2, 3]);
const b64 = (u8) => Buffer.from(u8).toString('base64');
const sha256hex = async (u8) => [...new Uint8Array(await crypto.subtle.digest('SHA-256', u8))].map((x) => x.toString(16).padStart(2, '0')).join('');
const filePost = async (env, s, idx, u8, type, name = 'shot.png', ref = 'h-20261108-0001') =>
  post(env, '/api/v1/help-file', { ref, idx, name, type, sha256: await sha256hex(u8), data: b64(u8) }, auth(s));

test('2026.11.24.1: help files: the bytes decide the type; PNG, JPEG and plain text only', () => {
  assert.equal(helpFileType(PNG), 'image/png');
  assert.equal(helpFileType(Uint8Array.from([0xff, 0xd8, 0xff, 0xe0, 1, 2])), 'image/jpeg');
  assert.equal(helpFileType(new TextEncoder().encode('2026-11-24 log line\nok\n')), 'text/plain');
  assert.equal(helpFileType(new TextEncoder().encode('<svg xmlns="http://www.w3.org/2000/svg"><script>x</script></svg>')), '', 'an SVG named .png is refused');
  assert.equal(helpFileType(new TextEncoder().encode('  <!DOCTYPE html><html>')), '', 'HTML is refused');
  assert.equal(helpFileType(Uint8Array.from([0x47, 0x49, 0x46, 0x38, 0x39, 0x61, 0, 1])), '', 'binary (a GIF, NUL bytes) is refused');
  assert.equal(helpFileType(Uint8Array.from([0xc3, 0x28])), '', 'not UTF-8: refused');
});

test('2026.11.24.1: Get help: reply-to, kind and urgent go in the email; files arrive one by one and show on the hub page', async () => {
  const env = setup(OWNER);
  const s = await join(env, 'Simi Pi', 'pi');
  const before = alertMails(env).length;
  const r = await helpPost(env, s, { reply_to: 'jo@example.org', kind: 'broke', urgent: true, files: 2 });
  const out = await r.json();
  const mail = alertMails(env).slice(before)[0];
  assert.match(mail.subject, /^URGENT: Help request from Simi Pi \(Something broke\)/);
  assert.ok(mail.body.includes('Reply to: jo@example.org') && mail.body.includes('Files: 2'));
  assert.equal((await filePost(env, s, 0, PNG, 'image/png')).status, 200);
  const log = new TextEncoder().encode('kj6ttn-usb: not opening /dev/sdc1\n');
  assert.equal((await filePost(env, s, 1, log, 'text/plain', 'usb.log')).status, 200);
  assert.equal((await filePost(env, s, 1, log, 'text/plain', 'usb.log')).status, 200, 'sent again: kept once');
  assert.equal(env.DB.raw.prepare('SELECT COUNT(*) AS n FROM help_files').get().n, 2);
  const view = await (await adminGet(env, '/admin/help?id=' + out.id)).text();
  assert.ok(view.includes('Reply to: jo@example.org') && view.includes('Kind of problem: Something broke') && view.includes('Urgent: yes'));
  assert.ok(view.includes(`<img src="/admin/help-file?id=${out.id}&amp;i=0"`) && view.includes('usb.txt'), 'a thumbnail and the log');
  const pic = await adminGet(env, `/admin/help-file?id=${out.id}&i=0`);
  assert.equal(pic.headers.get('content-type'), 'image/png');
  assert.equal(pic.headers.get('x-content-type-options'), 'nosniff');
  assert.match(pic.headers.get('content-security-policy'), /sandbox/);
  const txt = await adminGet(env, `/admin/help-file?id=${out.id}&i=1&download=1`);
  assert.equal(txt.headers.get('content-type'), 'text/plain; charset=utf-8');
  assert.match(txt.headers.get('content-disposition'), /^attachment; filename="usb\.txt"/);
  assert.equal((await call(env, `/admin/help-file?id=${out.id}&i=0`)).status, 403, 'needs the admin login');
});

test('2026.11.24.1: help files are refused when wrong: no request, wrong type, changed on the way, too big, too many, wrong station', async () => {
  const env = setup(OWNER);
  const s = await join(env, 'Simi Pi', 'pi');
  const other = await join(env, 'Other', 'qth');
  assert.equal((await filePost(env, s, 0, PNG, 'image/png')).status, 404, 'the request must come first');
  await helpPost(env, s, { files: 1 });
  const svg = new TextEncoder().encode('<svg><script>alert(1)</script></svg>');
  assert.equal((await filePost(env, s, 0, svg, 'image/png')).status, 400, 'an SVG called a PNG');
  assert.equal((await filePost(env, s, 0, svg, 'text/plain')).status, 400, 'markup is not plain text');
  const changed = await post(env, '/api/v1/help-file', { ref: 'h-20261108-0001', idx: 0, name: 'a.png', type: 'image/png', sha256: '00'.repeat(32), data: b64(PNG) }, auth(s));
  assert.equal(changed.status, 400, 'fingerprint must match');
  assert.equal((await filePost(env, s, 3, PNG, 'image/png')).status, 400, 'at most 3 files (idx 0-2)');
  const big = new Uint8Array(1500 * 1000 + 1); big.set(PNG);
  assert.equal((await filePost(env, s, 0, big, 'image/png')).status, 413);
  assert.equal((await filePost(env, other, 0, PNG, 'image/png')).status, 404, "another station can't add to it");
  assert.equal(env.DB.raw.prepare('SELECT COUNT(*) AS n FROM help_files').get().n, 0);
  assert.equal((await post(env, '/api/v1/help-file', { ref: 'h-20261108-0001', idx: 0 })).status, 401, 'station key needed');
});

test('2026.12.25: R&D can be picked on the sign-up form, and copied-card requests are limited per address', async () => {
  const env = setup();
  const src = await import('node:fs').then((fs) => fs.readFileSync(new URL('../src/index.js', import.meta.url), 'utf8'));
  assert.ok(!src.includes("if (v.channel === 'rd') v.channel = 'stable'"), 'R&D codes are given to anyone who asks (26 Dec 2026)');
  const card = { name: 'A B', email: '', affiliation: 'CERT', state: 'California', channel: 'stable' };
  const ask = (i, ip) => copySignup(env, 'in_' + String(i).padStart(16, '0'), { ...card, ref: 'ref-' + i, email: `p${i}@example.org` }, {}, new Date().toISOString().replace(/\.\d{3}Z$/, 'Z'), 'https://hub.example.org', ip);
  for (let i = 1; i <= 10; i++) assert.equal((await ask(i, '203.0.113.5')).state, 'waiting', 'request ' + i);
  assert.equal((await ask(11, '203.0.113.5')).state, 'refused', 'the 11th from one address, each with its own serial');
  assert.equal((await ask(12, '203.0.113.6')).state, 'waiting', 'another address still can');
  assert.equal((await ask(1, '203.0.113.5')).state, 'waiting', 'asking about an earlier request is never refused');
});
