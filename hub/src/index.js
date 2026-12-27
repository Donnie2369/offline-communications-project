// emcomm-hub: the check-in hub for the project's stations (Cloudflare Worker + D1). Version 2026.11.22.1 (22 Nov 2026).
// 2026.11.22.1: library downloads.  A check-in or report may carry downloads:[{file, folder, size, seconds,
//             active_seconds, avg_bps, tries, started_at, at}] (books finished since the last one); kept 2 years.
//             Admin page "Library downloads": the last 30 (station, book, size, time taken, average speed, retries).
//             Needs migrations/0012_library_downloads.sql; without it the downloads are not kept and nothing else changes.
// 2026.11.19.1: boot stick logs.  A station sends the logs it collected from boot sticks (POST /api/v1/stick-log/have
//             asks which the hub already has; POST /api/v1/stick-log sends one, gzip as base64, with the stick's sync
//             record).  Kept until downloaded; admin page "Boot stick logs": Download new logs / all (one zip: folders
//             by station, stick and day, summary.csv, sync-history.csv), Remove downloaded logs (type REMOVE).  Daily
//             summary: how many wait to be downloaded.  Needs migrations/0011_stick_logs.sql.
// 2026.11.14.4: the sign-up page's group questions no longer overlap: Affiliation, then "If Other: what kind of group?"
//             (greyed out unless Affiliation is Other; then it opens and must be filled in), then "Name of your group
//             or agency (optional)" with examples.  A small script (allowed by a fresh nonce in the page's CSP) does the
//             greying; with no script the box stays open and the hub still needs it only for Other.  Same stored fields
//             (affiliation_other, grp); no database change.
// 2026.11.14.3: the sign-up thank-you pages say to look in junk or spam for the email.
// 2026.11.14.2: a station's contact can be changed after it was first sent (its Hub card sends the new one with the
//             next check-in); the old contact is kept in history (station_contact_history), not lost.  Admin page:
//             "Move station to a new owner" (name, email, call sign, type MOVE): replaces the station's contact, keeps
//             the old one (listed under the station as "Earlier owners"), leaves the station key, serial and family
//             tree alone, and sends no email.  The station's next check-in answer carries contact_set:{name, email,
//             call, affiliation, group, state, news, at} until the station sends contact_taken:<at>; until then a
//             contact sent by the station is not taken (answer contact:'moved').  "Delete my details" removes the
//             person's earlier-contact rows too.  Needs migrations/0010_contact_history.sql.
// 2026.11.14.1: "seen, still happening": a grey count beside the red "N need a look" on /admin, with a list (station,
//             problem, first seen, last reported) of problems marked Seen that the station still reports at its latest
//             check-in; "Needs a look again" (POST /admin/alert-unseen) puts one back on the red count.  Never emailed.
// 2026.11.14.1: a copied card asks for its own join code from its own Manager (POST /api/v1/signup-request, or
//             signup_request:{...} with a check-in or report when it had no internet).  An ordinary sign-up (approval,
//             the code emailed to the address typed in, bound to it), tied to the copy's own serial; listed under
//             "Waiting for approval" as a copied card.  When the copy joins with it, its serial goes with the new
//             station.  Needs migrations/0009_copy_signup.sql.
// 2026.11.14: station serials and the family tree.  A station sends how it was installed and the serial (installation
//             ID) of the station it was made from (origin:{method, parent, at}: hub, station, usb-stick, pi-stick,
//             copied-card...), once and after each change; the hub keeps it per installation ID and answers
//             origin:'saved'.  /admin/family shows the tree, any number of generations (serials and station names only).
//             A station with no contact of its own is offered its parent's affiliation and group (parent_contact).
//             Copied card: a station sends a scrambled machine fingerprint (install.machine); the same installation ID
//             from a second machine is flagged ("same serial, two machines", an alert) and that newer machine is told
//             to make its own installation ID (install_renew).  /signup takes ?affiliation=&group= to fill them in.
//             Needs migrations/0007_family_tree.sql.
// 2026.11.14: signed notices to the stations, shown inside each Manager.  News is written on the admin page and signed
//             with the hub's own Ed25519 news key (made once, kept in hub_meta; its public key goes with every answer as
//             news_key, and the station keeps the first one it hears).  Security notices are signed offline by the owner
//             with the release key (minisign, like a release) and uploaded with their .minisig; the station checks them
//             with the keys it already trusts.  A check-in, report or join answer carries signed_notices:[{kind, text,
//             sig}] for the station's channel.  "Stop offering this release" per channel: /api/v1/latest and
//             /api/v1/release skip a stopped tag (the one before it, or nothing), with Resume.
//             Needs migrations/0008_notices.sql.
// 2026.11.13: Get help and alerts.  A joined station's Manager sends a help request (POST /api/v1/help: the message,
//             and the station's report if ticked; at most 2 MB); the admin page lists them under "Help requests"
//             with Seen and Done.  The owner is emailed at once (MAIL_TO_OWNER, through the 2026.11.12 sender, so the
//             Outbox when there is no mail key) for: a help request; a station turning red (a FAIL in its check-in,
//             none in the one before); a new error report from a joined station; 3 or more stations with the same
//             error on a version first seen in the last 7 days, within 24 hours ("possible bad release").  One email
//             per problem: it is not emailed again while it lasts, Seen or not; once it clears, a return is new.
//             A daily summary email (switch on the admin page, on by default), a red "N need a look" count at the top
//             of the admin page, and a reminder 10 days before GITHUB_TOKEN_EXPIRES.  Daily work runs from the Cron
//             Trigger and from the first check-in of the day.  Needs migrations/0006_help_alerts.sql.
// 2026.11.12: sign-up for a join code.  Public page /signup (name, email, call sign, affiliation, group, state, news,
//             channel), with Cloudflare Turnstile and a limit (one waiting request per email, 5 a day per address).
//             Approval "I approve each one" (the default) or automatic, switched on the admin page.  An approved
//             request gets a join code by email: one use, 24 hours, recorded with the email it went to.  Emails go
//             through a mail service (Resend) when MAIL_API_KEY is set; otherwise they wait in the admin page's
//             Outbox.  Every email has a delete-my-details link (and stop-news when ticked).  A joined station can
//             send its contact details with a check-in (contact:{...}).  Needs migrations/0005_signup.sql.
// 2026.11.11: releases are signed tags (test-<version>, stable-<version>); /api/v1/release and /latest use the newest.
// 2026.11.11: GET /api/v1/latest tells a joined station the newest version on its channel (winlink_forms/VERSION) and
//             the "What's new and fixed" list for it (docs/WHATS-NEW.md), so the Manager can show the update pill.
//             Read from GitHub at most every 10 minutes per channel (kept in the Worker's memory).
// 2026.11.10: GET /card hands out the Raspberry Pi card file (setup/card/vendor-data from the repository), named
//             vendor-data, for the card's system-boot drive.  Admin page: rename a station; cancel an unused join
//             code; a GET of an admin address that only takes a button (e.g. a refreshed /admin/seen) goes back to
//             /admin; when the Cloudflare sign-in has run out, a button now goes to the sign-in page instead of
//             doing nothing (the page allows forms to go to cloudflareaccess.com).
// 2026.11.9: the file is plain ASCII (dots and arrows written as \u escapes): pasted copies showed a stray A-hat before each dot.
// 2026.11.9: station names are compared without regard to capitals: the admin page sorts them that way and marks
//            two stations whose names differ only in capitals ("Simi Eoc Pi" / "Simi EOC Pi").
// 2026.11.9: /join hands the installer the real terminal (stderr's), not the plain /dev/tty: tmux refused
//            "/dev/tty" ("open terminal failed: can't use /dev/tty"), so setup didn't open (first Pi test, 6 Nov).
// 2026.11.8: GET /join, a short line for testers to type:  curl -fsSL https://hub.hamradiocomms.org/join | bash
//            (anything typed by hand is kept as short as possible). It fetches the installer and runs --join.
// 2026.11.7: Batch unlock codes. Batch sending is locked on every station; the owner makes a code for one joined
//            station (admin page, its row), the station checks it once (POST /api/v1/batch-unlock) and stays
//            unlocked; "Lock batch" takes it back at the station's next check-in (answer batch: 'locked').
//            Needs migrations/0004_batch_unlock.sql.
// 2026.11.6: a station's kind (qth, gobox, pi, laptop, other) comes from its check-ins: the station works it out, nobody picks it.
// 2026.11.5: every install reports, code or not (POST /api/v1/report, its own installation ID and key); three tiers
//            (stable = basic, test = full, code = most detail); message tracking by the station's own message
//            number (stages and times only); "Unnamed stations", station counts and a release warning on /admin;
//            /admin/messages; keeping rules (detail 90 days, daily totals 2 years) applied once a day.
//            Needs migrations/0003_installs_messages.sql.
// 2026.11.4: GET /get-server.sh?channel=test|stable hands out the installer script (from the repository).
// 2026.11.3: a station can report its tamper check as 'off' (switched off on purpose) instead of 'unknown'.
// 2026.11.2: admin forms refused by mistake ("That form came from another site"): fixed the same-site check.
// 2026.11.1: stations send who they are (site, call sign, tactical call, Pat's call); TEST stations send a daily log;
//            joined stations can download the software for their channel (the repo stays private).
//
// What it does now (build order step 2 of project note hub-cloudflare-plan-20261027.md):
//   * A station joins with a one-time code the owner makes on the admin page, and gets its own station key.
//   * A station checks in: version, test/stable channel, health counts, tamper status, error reports.
//   * the owner's admin page (/admin, behind Cloudflare Access): stations, last check-in, errors, make a code,
//     cancel a key.
// What it never holds: evacuee names, messages, passwords, or any files.
//
// Station API (JSON, https only):
//   POST /api/v1/register   {code, name, kind, version}            -> {station_id, key}   (key shown once)
//   POST /api/v1/checkin    Authorization: Station <id>:<key>
//                           {version, channel, health:{ok,warn,fail}, tamper, errors:[{at,area,text,count}]}
//                           -> {ok, next_checkin_hours, notices:[]}
//                           2026.11.1: also station:{site, place, call, tactical, pat_call}
//   POST /api/v1/log        Authorization: Station ...   {kind:'daily', text}   (TEST stations; up to 200 KB; kept 30 days)
//   GET  /api/v1/release?channel=test|stable   Authorization: Station ...
//                           -> {ok, channel, branch, commit, url}  url = a short-lived download link for that branch
//                           (needs the Worker secret GITHUB_TOKEN, read-only, and the variable GITHUB_REPO = owner/name)
//   GET  /get-server.sh?channel=test|stable   the installer script, for a new station (2026.11.4)
//   GET  /card              the Raspberry Pi card file (vendor-data) for system-boot (2026.11.10)
//   GET  /join              a tiny script that gets the test installer and runs it with --join (2026.11.8)
//   POST /api/v1/report     Authorization: Install <in_id>:<key>   (2026.11.5: any install, no code needed; the first
//                           report registers the install; flood limit per address per day)
//                           {version, tier: stable|test, kind, install:{method, installed_at, parent}, health, errors,
//                            hardware, features, messages:{totals, events}, station (test only), log (test only)}
//                           Joined stations send the same extra fields in their check-in, plus install:{id}.
//   POST /api/v1/batch-unlock  Authorization: Station ...  {code}  -> {ok, batch:'unlocked'} or 403 (2026.11.7)
//   GET  /api/v1/latest?channel=test|stable   Authorization: Station ...  (2026.11.11)
//   GET  /api/v1/bootstick?version=<v>        Authorization: Station ...  (2026.11.17.2: boot stick image links)
//                           -> {ok, channel, branch, commit, version, notes:[{version, items:[...]}]}
//   GET  /api/v1/ping       -> {ok, hub, version}
//   GET  /signup, POST /signup       the public sign-up page for a join code (2026.11.12)
//   GET|POST /signup/delete?t=...    delete my details (signed link from an email; GET asks, POST does it)
//   GET|POST /signup/news-off?t=...  stop news emails (signed link)
//   check-in 2026.11.12: also contact:{name, email, call, affiliation, group, state, news} -> answer contact:'saved'
//   POST /api/v1/help       Authorization: Station ...  (2026.11.13)
//                           {ref, written_at, version, install_id, role, message, report}  at most 2 MB
//                           -> {ok, id, state}   (the same ref sent again is kept once)
//   check-in 2026.11.13: errors may carry level:'red'|'yellow'; the answer has help:[{ref, state}] (new/seen/done)
// Admin (needs a valid Cloudflare Access login; refuses if ACCESS_AUD is not set):
//   GET  /admin             the page
//   POST /admin/enroll      label           -> page showing the new code once
//   POST /admin/cancel      station_id, confirm=CANCEL
//   POST /admin/seen        station_id      (marks that station's errors as seen)
//   POST /admin/batch-code  station_id      -> page showing that station's Batch unlock code once (2026.11.7)
//   POST /admin/batch-lock  station_id      (locks Batch again at its next check-in)
//   GET  /admin/log?station=<id>            that station's (or install's) newest logs
//   GET  /admin/messages?install=<id>       that install's messages, stage by stage
//   POST /admin/approval    mode=manual|auto (2026.11.12)
//   POST /admin/signup-approve, /admin/signup-decline   signup_id
//   POST /admin/outbox-remove  id         (an email copied by hand)
//   GET  /admin/help?id=<n>                 one help request, with the station's report (2026.11.13)
//   GET  /admin/help-file?id=<n>&i=<0-2>    one picture or text log sent with it (2026.11.24.1; PNG, JPEG or text only)
//   POST /api/v1/help-file                  station key; {ref, idx, name, type, sha256, data (base64)}: one file, 1.5 MB at most
//   POST /api/v1/help also takes reply_to, kind (broke/howto/idea/other), urgent and files (how many follow)
//   POST /admin/help-seen, /admin/help-done  id
//   POST /admin/alert-seen  id              (takes one alert off the "need a look" count)
//   POST /admin/daily-summary  mode=on|off
//   GET  /admin/family                      the family tree: which station each one was made from (2026.11.14)
//   POST /admin/notice-news     title, text, channel=test|stable|all   (signed here with the news key)
//   POST /admin/notice-security multipart: notice (the .txt), sig (its .minisig)
//   POST /admin/notice-withdraw id;  POST /admin/news-key-new confirm=NEW KEY (a new news key; news signed again)
//   POST /admin/release-stop, /admin/release-resume   channel, tag      (2026.11.14)
//   answers 2026.11.14: check-in, report and register carry news_key and signed_notices:[{kind, text, sig}]
//   check-in and report 2026.11.14: origin:{method, parent, at} -> answer origin:'saved'; install.machine (a hash);
//                           the answer may carry install_renew:{old, reason} and parent_contact:{affiliation, group}
//   POST /admin/alert-unseen  id            ("Needs a look again": back on the red count, no email) (2026.11.14.1)
//   POST /api/v1/signup-request  Authorization: Station ... or Install ...  (2026.11.14.1, a copied card)
//                           {ref, install_id, parent, name, email, call, affiliation, affiliation_other, group, state,
//                            news, channel} -> {ok, signup_request:{ref, state}}
//   check-in and report 2026.11.14.1: signup_request:{same} or signup_check:{ref} -> answer signup_request:{ref, state}
//   POST /admin/station-move  station_id, name, email, call, confirm=MOVE   (2026.11.14.2)
//   check-in 2026.11.14.2: the answer may carry contact_set:{name, email, call, affiliation, group, state, news, at}
//                           (after a move); the station sends contact_taken:<at> once its Manager shows it

export const HUB_VERSION = '2026.12.26.1';
const MAX_BODY = 64 * 1024;
const MAX_LOG = 200 * 1024;
const LOG_DAYS = 90;              // 2026.11.5: detail kept 90 days (was 30)
const DETAIL_DAYS = 90;
const TOTAL_DAYS = 730;           // daily totals: 2 years
const MAX_REPORT = 64 * 1024;     // a report or check-in without its log
const MAX_EVENTS = 2000;          // message stages in one report
const NEW_INSTALLS_PER_IP = 10;   // new installs one address may register in a day
const TIERS = ['stable', 'test', 'code'];
const STAGES = ['filed', 'queued', 'held', 'batched', 'posted', 'post_failed', 'usb_copied', 'collected', 'downloaded',
  'sent', 'confirmed', 'edited', 'dropped', 'deleted', 'withdrawn', 'failed'];
const BRANCH_FOR = { rd: 'dev', test: 'dev', stable: 'stable' };
const MAX_ERRORS = 50;
const MIN_CHECKIN_SECONDS = 60;
const CODE_DAYS = 7;
const KINDS = ['qth', 'gobox', 'pi', 'laptop', 'other'];
const CHANNELS = ['test', 'stable', 'rd'];
// 2026.11.14.5: three channels.  R&D (rd-*: ideas being built, may be broken), Field Test (test-*: testers' stations,
// holds until the owner decides) and Stable (stable-*: everyone).  The names people see:
export const CHANNEL_NAME = { rd: 'R&D', test: 'Field Test', stable: 'Stable' };
const chanName = (c) => CHANNEL_NAME[c] || 'Stable';
const TAMPER = ['ok', 'changed', 'unknown', 'off'];   // 'off' (2026.11.3): the station's tamper check is switched off
// 2026.11.13: Get help and alerts.
const MAX_HELP = 2 * 1000 * 1000;          // a whole help request (D1 keeps at most 2,000,000 bytes in one row)
const MAX_HELP_REPORT = 1900 * 1000;      // the report inside it, in bytes
const MAX_HELP_MESSAGE = 5000;
// 2026.11.24.1: pictures and text logs with a help request (help_files).  The station shrinks and re-saves them
// first; the hub checks again: at most 3, 1.5 MB each, only PNG, JPEG or plain text, judged by the bytes themselves.
const MAX_HELP_FILES = 3;
const MAX_HELP_FILE = 1500 * 1000;
const HELP_FILE_TYPES = ['image/png', 'image/jpeg', 'text/plain'];
const HELP_KINDS = { broke: 'Something broke', howto: 'How do I...?', idea: 'Idea or request', other: 'Other' };
const HELP_FILE_DAYS = 365;
const BAD_RELEASE_STATIONS = 3;           // the same error on this many stations within 24 hours...
const NEW_RELEASE_DAYS = 7;               // ...on a version first seen this recently: "possible bad release"
const TOKEN_WARN_DAYS = 10;               // reminder this many days before GITHUB_TOKEN_EXPIRES
const QUIET_DAYS = 2;                     // "late" / quiet: no check-in for this long
const KIT_KINDS = ['gobox', 'pi', 'laptop'];   // packed away between events: quiet is normal unless it had errors
const HUB_ORIGIN = 'https://hub.hamradiocomms.org';   // for links in emails sent by the daily work (no request then)

// ---------- small helpers ----------
const now = () => new Date().toISOString().replace(/\.\d{3}Z$/, 'Z');
const json = (data, status = 200, extra = {}) =>
  new Response(JSON.stringify(data), { status, headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store', ...extra } });
const problem = (status, error, extra) => json({ ok: false, error }, status, extra);

export function esc(s) {
  return String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

function cleanText(v, max) {
  if (v === undefined || v === null) return '';
  // printable text only, one line, cut to length
  return String(v).replace(/[\u0000-\u001f\u007f]+/g, ' ').trim().slice(0, max);
}

async function sha256hex(text) {
  const d = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text));
  return [...new Uint8Array(d)].map((b) => b.toString(16).padStart(2, '0')).join('');
}

function randomToken(bytes) {
  const a = crypto.getRandomValues(new Uint8Array(bytes));
  return [...a].map((b) => b.toString(16).padStart(2, '0')).join('');
}

// Codes are easy to read aloud and type: no 0/O, 1/I/L.
const CODE_LETTERS = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789';
function newCode() {
  const a = crypto.getRandomValues(new Uint8Array(12));
  const s = [...a].map((b) => CODE_LETTERS[b % CODE_LETTERS.length]).join('');
  return `${s.slice(0, 4)}-${s.slice(4, 8)}-${s.slice(8, 12)}`;
}
const normCode = (c) => cleanText(c, 40).toUpperCase().replace(/[^A-Z0-9]/g, '');

function sameText(a, b) {
  if (typeof a !== 'string' || typeof b !== 'string' || a.length !== b.length) return false;
  let d = 0;
  for (let i = 0; i < a.length; i++) d |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return d === 0;
}

async function readJson(request, max = MAX_BODY) {
  const len = Number(request.headers.get('content-length') || 0);
  if (len > max) return { tooBig: true };
  const text = await request.text();
  if (text.length > max) return { tooBig: true };
  try {
    const v = JSON.parse(text);
    return v && typeof v === 'object' && !Array.isArray(v) ? { body: v } : { bad: true };
  } catch {
    return { bad: true };
  }
}

// ---------- station side ----------
async function register(request, env) {
  const r = await readJson(request);
  if (r.tooBig) return problem(413, 'too big');
  if (r.bad) return problem(400, 'send JSON');
  const b = r.body;
  const code = normCode(b.code);
  const name = cleanText(b.name, 60);
  const kind = KINDS.includes(b.kind) ? b.kind : 'other';
  if (code.length !== 12 || !name) return problem(400, 'need code and name');
  const codeHash = await sha256hex(code);
  const row = await env.DB.prepare('SELECT * FROM enroll_codes WHERE code_hash = ?').bind(codeHash).first();
  const t = now();
  if (!row || row.used_at || row.expires_at < t) return problem(403, 'code not valid (used, expired or mistyped)');
  // 2026.11.12: a code from a sign-up is for that email only.  A station that sends an email must match it.
  const given = cleanText(b.email, 120).toLowerCase();
  if (row.email && given && given !== row.email) return problem(403, 'code not valid (used, expired or mistyped)');
  const id = 'st_' + randomToken(8);
  const key = randomToken(32);
  // Mark the code used only if still unused (two stations racing with one code: one wins).
  const used = await env.DB.prepare('UPDATE enroll_codes SET used_at = ?, station_id = ? WHERE code_hash = ? AND used_at IS NULL')
    .bind(t, id, codeHash).run();
  if (!used.meta || used.meta.changes !== 1) return problem(403, 'code not valid (used, expired or mistyped)');
  await env.DB.prepare('INSERT INTO stations (id, name, kind, key_hash, created_at, version) VALUES (?, ?, ?, ?, ?, ?)')
    .bind(id, name, kind, await sha256hex(key), t, cleanText(b.version, 40)).run();
  // 2026.11.12: a code from a sign-up: the station gets that person as its contact.
  if (row.signup_id) {
    const su = await env.DB.prepare('SELECT * FROM signups WHERE id = ?').bind(row.signup_id).first().catch(() => null);
    if (su) {
      await env.DB.batch([
        env.DB.prepare('UPDATE signups SET station_id = ? WHERE id = ?').bind(id, su.id),
        contactStatement(env, id, { name: su.name, email: su.email, call: su.call_sign, affiliation: affiliationText(su), group: su.grp, state: su.state, news: !!su.news }, 'signup', t),
      ]).catch((e) => console.error('could not link the sign-up', e));
    }
    // 2026.11.14.1: a copied station's own code: its serial (and its family-tree record) now belongs to the new station.
    const cs = await env.DB.prepare('SELECT install_id FROM copy_signups WHERE signup_id = ?').bind(row.signup_id).first().catch(() => null);
    if (cs && INST_RE.test(cs.install_id || '')) {
      await env.DB.batch([
        env.DB.prepare('UPDATE install_origins SET station_id = ?, updated_at = ? WHERE install_id = ?').bind(id, t, cs.install_id),
        env.DB.prepare('UPDATE install_machines SET station_id = ? WHERE install_id = ?').bind(id, cs.install_id),
      ]).catch((e) => console.error('could not link the copy\'s serial', e));
    }
  }
  const extra = row.channel && CHANNELS.includes(row.channel) ? { channel: row.channel } : {};
  const na = await noticeAnswer(env, extra.channel || 'stable').catch(() => ({}));
  return json({ ok: true, station_id: id, key, ...extra, ...na, note: 'Keep this key on the station. The hub never shows it again.' });
}

async function stationFrom(request, env) {
  const h = request.headers.get('authorization') || '';
  const m = h.match(/^Station (st_[0-9a-f]{16}):([0-9a-f]{64})$/);
  if (!m) return null;
  const row = await env.DB.prepare('SELECT * FROM stations WHERE id = ?').bind(m[1]).first();
  if (!row || row.cancelled_at) return null;
  return sameText(await sha256hex(m[2]), row.key_hash) ? row : null;
}

function cleanHealth(h) {
  const n = (v) => (Number.isInteger(v) && v >= 0 && v < 100000 ? v : 0);
  h = h && typeof h === 'object' ? h : {};
  return { ok: n(h.ok), warn: n(h.warn), fail: n(h.fail) };
}

async function checkin(request, env) {
  const st = await stationFrom(request, env);
  if (!st) return problem(401, 'station key not valid');
  const r = await readJson(request, MAX_REPORT * 4);
  if (r.tooBig) return problem(413, 'too big');
  if (r.bad) return problem(400, 'send JSON');
  const b = r.body;
  const t = now();
  if (st.last_checkin_at) {
    const since = (Date.parse(t) - Date.parse(st.last_checkin_at)) / 1000;
    if (since < MIN_CHECKIN_SECONDS) {
      const wait = Math.ceil(MIN_CHECKIN_SECONDS - since);
      return problem(429, 'too soon', { 'retry-after': String(wait) });
    }
  }
  const version = cleanText(b.version, 40);
  const channel = CHANNELS.includes(b.channel) ? b.channel : 'stable';
  const health = JSON.stringify(cleanHealth(b.health));
  const tamper = TAMPER.includes(b.tamper) ? b.tamper : 'unknown';
  const errors = Array.isArray(b.errors) ? b.errors.slice(0, MAX_ERRORS) : [];
  const who = b.station && typeof b.station === 'object' ? b.station : {};
  const kind = KINDS.includes(b.kind) && b.kind !== 'other' ? b.kind : st.kind;   // 2026.11.6
  st.kind = kind;
  const stmts = [
    env.DB.prepare('UPDATE stations SET last_checkin_at = ?, version = ?, channel = ?, health = ?, tamper = ?, kind = ?, site = ?, place = ?, call_sign = ?, tactical = ?, pat_call = ? WHERE id = ?')
      .bind(t, version, channel, health, tamper, kind, cleanText(who.site, 80), cleanText(who.place, 80), cleanText(who.call, 20).toUpperCase(),
        cleanText(who.tactical, 20).toUpperCase(), cleanText(who.pat_call, 20).toUpperCase(), st.id),
    env.DB.prepare('INSERT INTO checkins (station_id, at, version, channel, health, tamper) VALUES (?, ?, ?, ?, ?, ?)')
      .bind(st.id, t, version, channel, health, tamper),
  ];
  const errList = cleanErrors(errors);
  const errStmts = errorStatements(env, st.id, errList, t, version);
  stmts.push(...errStmts);
  // 2026.11.5: the install behind this station (its installation ID), with messages, hardware and features.
  const inst = b.install && typeof b.install === 'object' ? b.install : {};
  if (/^in_[0-9a-f]{16}$/.test(inst.id || '')) {
    const { stmts: more, totals } = extraStatements(env, inst.id, 'code', b, t);
    stmts.push(env.DB.prepare(`INSERT INTO installs (id, created_at, last_seen_at, tier, version, kind, method, installed_at, parent_id, station_id,
        site, place, call_sign, tactical, health, hardware, features, messages, reports)
        VALUES (?, ?, ?, 'code', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
        ON CONFLICT (id) DO UPDATE SET last_seen_at = excluded.last_seen_at, tier = 'code', version = excluded.version, kind = excluded.kind,
          method = excluded.method, installed_at = excluded.installed_at, parent_id = excluded.parent_id, station_id = excluded.station_id,
          site = excluded.site, place = excluded.place, call_sign = excluded.call_sign, tactical = excluded.tactical, health = excluded.health,
          hardware = excluded.hardware, features = excluded.features, messages = excluded.messages, reports = installs.reports + 1`)
      .bind(inst.id, t, t, version, st.kind, cleanText(inst.method, 30), cleanText(inst.installed_at, 30),
        /^in_[0-9a-f]{16}$/.test(inst.parent || '') ? inst.parent : null, st.id, cleanText(who.site, 80), cleanText(who.place, 80),
        cleanText(who.call, 20).toUpperCase(), cleanText(who.tactical, 20).toUpperCase(), health, JSON.stringify(smallObject(b.hardware)),
        JSON.stringify(smallObject(b.features)), JSON.stringify(totals)));
    stmts.push(...more);
  }
  await env.DB.batch(stmts);
  await saveDownloads(env, /^in_[0-9a-f]{16}$/.test(inst.id || '') ? inst.id : '', st.id, b, t)
    .catch((e) => console.error('library downloads not saved', e));
  // 2026.11.13: alerts (turned red, new errors, possible bad release), then the daily work on the first request of the day.
  const origin = new URL(request.url).origin;
  await checkinAlerts(env, st, JSON.parse(health), errList, version, t, origin).catch((e) => console.error('alerts failed', e));
  await everyDay(env, origin);
  const bu = await env.DB.prepare('SELECT state FROM batch_unlocks WHERE station_id = ?').bind(st.id).first().catch(() => null);
  // 2026.11.12: the station's contact (typed on its Hub card by an admin there), sent once after each change.
  const extra = {};
  // 2026.11.14.2: after "Move station to a new owner" the new contact goes to the station until it says it shows it;
  // until then a contact sent by the station (the old owner's, typed before the move) is not taken.
  let mine = await contactOfStation(env, st.id);
  if (mine && mine.source === 'moved' && cleanText(b.contact_taken, 40) === mine.updated_at) {
    await env.DB.prepare("UPDATE station_contacts SET source = 'moved-taken' WHERE station_id = ? AND source = 'moved'").bind(st.id).run();
    mine = { ...mine, source: 'moved-taken' };
  }
  const moving = mine && mine.source === 'moved';
  if (b.contact && typeof b.contact === 'object' && !Array.isArray(b.contact)) {
    const c = cleanContact(b.contact);
    if (moving) extra.contact = 'moved';
    else if (c.name || c.email) {
      extra.contact = await saveContact(env, st.id, c, 'station', t, 'station', '').then(() => 'saved').catch((e) => { console.error('contact not saved', e); return 'not saved'; });
    } else extra.contact = 'empty';
  }
  if (moving) {
    extra.contact_set = { name: mine.name || '', email: mine.email || '', call: mine.call_sign || '', affiliation: mine.affiliation || '',
      group: mine.grp || '', state: mine.state || '', news: !!mine.news, at: mine.updated_at };
  }
  // 2026.11.14: the serial's origin (family tree), the copied-card check, the parent's affiliation for a station with none.
  if (INST_RE.test(inst.id || '')) {
    const own = await contactOfStation(env, st.id);
    Object.assign(extra, await familyAnswer(env, inst.id, b, { station_id: st.id, name: st.name }, t, origin, !!(own && (own.email || own.affiliation)))
      .catch((e) => { console.error('family tree not saved', e); return {}; }));
    // 2026.11.14.1: a copy asking for its own join code (sent with the check-in when it had no internet at the time).
    Object.assign(extra, await copySignupAnswer(env, inst.id, b, { station_id: st.id, name: st.name }, t, origin, request.headers.get('cf-connecting-ip'))
      .catch((e) => { console.error('copy sign-up not saved', e); return {}; }));
  }
  // 2026.11.13: where this station's help requests are on the hub (new / seen / done), for its own card.
  const helps = (await env.DB.prepare('SELECT ref, state FROM help_requests WHERE station_id = ? ORDER BY id DESC LIMIT 20').bind(st.id).all()
    .catch(() => ({ results: [] }))).results || [];
  if (helps.length) extra.help = helps.map((h) => ({ ref: h.ref, state: h.state }));
  // 2026.11.14: signed notices for this station's channel, and the hub's news key.
  Object.assign(extra, await noticeAnswer(env, channel).catch((e) => { console.error('notices not added', e); return {}; }));
  return json({ ok: true, next_checkin_hours: 24, errors_received: errStmts.length, notices: [],
    batch: bu && bu.state === 'unlocked' ? 'unlocked' : bu && bu.state === 'locked' ? 'locked' : 'none', ...extra });
}

// 2026.11.7: a joined station unlocks Batch with the code made for it.  The code works once, for that station only,
// for CODE_DAYS days.  It is stored hashed.
async function batchUnlock(request, env) {
  const st = await stationFrom(request, env);
  if (!st) return problem(401, 'station key not valid');
  const r = await readJson(request);
  if (r.tooBig) return problem(413, 'too big');
  if (r.bad) return problem(400, 'send JSON');
  const row = await env.DB.prepare('SELECT * FROM batch_unlocks WHERE station_id = ?').bind(st.id).first();
  const t = now();
  const given = await sha256hex('batch:' + normCode(r.body.code));
  if (row && row.state === 'unlocked' && row.code_hash && sameText(given, row.code_hash)) return json({ ok: true, batch: 'unlocked' });
  if (!row || row.state !== 'code' || !row.code_hash || row.expires_at < t || !sameText(given, row.code_hash)) {
    await log(env, st.id, 'batch-unlock refused', '');
    return problem(403, 'code not valid for this station');
  }
  await env.DB.prepare("UPDATE batch_unlocks SET state = 'unlocked', used_at = ? WHERE station_id = ?").bind(t, st.id).run();
  await log(env, st.id, 'batch-unlock', '');
  return json({ ok: true, batch: 'unlocked' });
}

async function stationLog(request, env) {
  const st = await stationFrom(request, env);
  if (!st) return problem(401, 'station key not valid');
  const r = await readJson(request, MAX_LOG + 4096);
  if (r.tooBig) return problem(413, 'too big');
  if (r.bad) return problem(400, 'send JSON');
  const text = String(r.body.text || '').slice(0, MAX_LOG);
  if (!text.trim()) return problem(400, 'empty log');
  const t = now();
  const cutoff = new Date(Date.now() - LOG_DAYS * 86400 * 1000).toISOString();
  await env.DB.batch([
    env.DB.prepare('INSERT INTO station_logs (station_id, received_at, kind, text) VALUES (?, ?, ?, ?)')
      .bind(st.id, t, cleanText(r.body.kind, 20) || 'daily', text),
    env.DB.prepare('DELETE FROM station_logs WHERE received_at < ?').bind(cutoff),
  ]);
  return json({ ok: true, kept_days: LOG_DAYS });
}

// ---------- boot stick logs (2026.11.19.1) ----------
// A boot stick keeps its laptop's log; a station it is plugged into collects the logs and sends them here at its
// check-in, after asking which the hub already has (another station may have sent the same log).  Kept, compressed,
// until the owner downloads them (never removed by age); "Remove downloaded logs" removes only downloaded ones.  The
// stick's sync record (one line per station that collected from it) comes along and shows where the stick has been.
// No message contents in any of it.  Needs migrations/0011_stick_logs.sql.
const STICK_RE = /^(b-[0-9a-f]{8}|u-[A-Za-z0-9-]{1,64})$/;
const STICK_FILE_RE = /^[A-Za-z0-9_-]{1,40}-\d{8}-\d{4}\.txt$/;
const SHA_RE = /^[0-9a-f]{64}$/;
const MAX_STICK_LOG = 40 * 1024 * 1024;        // one request: the log, gzip-compressed, as base64
const STICK_PART = 900 * 1024;                 // base64 characters per database row
const STICK_LOGS_WARN_BYTES = 300 * 1000 * 1000; // the daily summary warns when the kept logs pass this
const STICK_ZIP_MAX = 80 * 1000 * 1000;        // one download at most this much (download again for the rest)

function b64ToBytes(b64) {
  const bin = atob(b64);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i += 1) out[i] = bin.charCodeAt(i);
  return out;
}

async function syncLineOk(line) {
  const i = line.lastIndexOf(' | check ');
  if (i < 0) return false;
  return (await sha256hex(line.slice(0, i))).slice(0, 8) === line.slice(i + 9).trim();
}

async function stickLogHave(request, env) {
  const st = await stationFrom(request, env);
  if (!st) return problem(401, 'station key not valid');
  const r = await readJson(request, 256 * 1024);
  if (r.tooBig) return problem(413, 'too big');
  if (r.bad) return problem(400, 'send JSON');
  const items = Array.isArray(r.body.items) ? r.body.items.slice(0, 200) : [];
  const have = [];
  for (const it of items) {
    if (!it || !STICK_RE.test(String(it.stick)) || !STICK_FILE_RE.test(String(it.file)) || !SHA_RE.test(String(it.sha256))) continue;
    const row = await env.DB.prepare('SELECT id FROM stick_logs WHERE stick = ? AND file = ? AND sha256 = ?')
      .bind(it.stick, it.file, it.sha256).first();
    if (row) have.push({ stick: it.stick, file: it.file, sha256: it.sha256 });
  }
  return json({ ok: true, have });
}

async function keepSyncLines(env, stick, lines, stationId) {
  const t = now();
  for (const raw of (Array.isArray(lines) ? lines : []).slice(-50)) {
    const line = String(raw || '').replace(/[\x00-\x1f]/g, '').slice(0, 400).trim();
    if (!line || line.startsWith('#')) continue;
    const ok = await syncLineOk(line) ? 1 : 0;
    const m = line.match(/^at (\S+)/);
    await env.DB.prepare('INSERT OR IGNORE INTO stick_syncs (stick, line, ok, at, station_id, received_at) VALUES (?, ?, ?, ?, ?, ?)')
      .bind(stick, line, ok, m ? m[1].slice(0, 25) : null, stationId, t).run();
  }
}

async function stickLog(request, env) {
  const st = await stationFrom(request, env);
  if (!st) return problem(401, 'station key not valid');
  const r = await readJson(request, MAX_STICK_LOG);
  if (r.tooBig) return problem(413, 'too big');
  if (r.bad) return problem(400, 'send JSON');
  const b = r.body;
  const stick = String(b.stick || '');
  const file = String(b.file || '');
  const sha = String(b.sha256 || '');
  const gz = String(b.gz || '');
  if (!STICK_RE.test(stick) || !STICK_FILE_RE.test(file) || !SHA_RE.test(sha)) return problem(400, 'need stick, file and sha256');
  if (!gz || gz.length > MAX_STICK_LOG || !/^[A-Za-z0-9+/]+={0,2}$/.test(gz)) return problem(400, 'need the log (gz, base64)');
  const head = b64ToBytes(gz.slice(0, 8));
  if (head[0] !== 0x1f || head[1] !== 0x8b) return problem(400, 'the log must be gzip-compressed');
  await keepSyncLines(env, stick, b.sync, st.id);
  const same = await env.DB.prepare('SELECT id FROM stick_logs WHERE stick = ? AND file = ? AND sha256 = ?').bind(stick, file, sha).first();
  if (same) return json({ ok: true, duplicate: true });
  // The same start's log, sent earlier while it was shorter and not yet downloaded: this fuller one replaces it.
  const older = (await env.DB.prepare('SELECT id FROM stick_logs WHERE stick = ? AND file = ? AND downloaded_at IS NULL AND bytes <= ?')
    .bind(stick, file, Number(b.bytes) || 0).all()).results || [];
  for (const o of older) {
    await env.DB.batch([env.DB.prepare('DELETE FROM stick_log_parts WHERE log_id = ?').bind(o.id),
      env.DB.prepare('DELETE FROM stick_logs WHERE id = ?').bind(o.id)]);
  }
  const gzBytes = Math.floor(gz.length * 3 / 4) - (gz.endsWith('==') ? 2 : gz.endsWith('=') ? 1 : 0);
  const row = await env.DB.prepare(`INSERT INTO stick_logs (stick, stick_id, label, file, sha256, bytes, gz_bytes, summary, station_id,
      collected_at, received_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING id`)
    .bind(stick, /^b-[0-9a-f]{8}$/.test(String(b.stick_id || '')) ? b.stick_id : null, cleanText(b.label, 40) || null, file, sha,
      Math.max(0, Math.min(Number(b.bytes) || 0, 2 ** 40)), gzBytes, b.summary ? 1 : 0, st.id, cleanText(b.collected, 25) || null, now()).first();
  const parts = [];
  for (let i = 0, n = 0; i < gz.length; i += STICK_PART, n += 1) {
    parts.push(env.DB.prepare('INSERT INTO stick_log_parts (log_id, n, data) VALUES (?, ?, ?)').bind(row.id, n, gz.slice(i, i + STICK_PART)));
  }
  await env.DB.batch(parts);
  await log(env, st.id, 'stick log', `${stick} ${file}${older.length ? ' (replaced a shorter copy)' : ''}`);
  return json({ ok: true, stored: true });
}

// A zip file built by hand (no library): each log's gzip data is already "deflate", so it goes in as it is, with the
// checksum and size from the gzip's own ending.  The summary files go in uncompressed.
const CRC_TABLE = (() => {
  const t = new Uint32Array(256);
  for (let n = 0; n < 256; n += 1) {
    let c = n;
    for (let k = 0; k < 8; k += 1) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    t[n] = c >>> 0;
  }
  return t;
})();
function crc32(bytes) {
  let c = 0xffffffff;
  for (let i = 0; i < bytes.length; i += 1) c = CRC_TABLE[(c ^ bytes[i]) & 0xff] ^ (c >>> 8);
  return (c ^ 0xffffffff) >>> 0;
}

export function zipEntryFromGzip(name, gzBytes) {
  const g = gzBytes;
  const n = g.length;
  if (n >= 18 && g[0] === 0x1f && g[1] === 0x8b && g[2] === 8 && g[3] === 0) {
    const dv = new DataView(g.buffer, g.byteOffset, g.byteLength);
    return { name, method: 8, data: g.subarray(10, n - 8), crc: dv.getUint32(n - 8, true), usize: dv.getUint32(n - 4, true) };
  }
  return { name: name + '.gz', method: 0, data: g, crc: crc32(g), usize: n };
}

export function makeZip(entries, when = new Date()) {
  const enc = new TextEncoder();
  const dosTime = ((when.getUTCHours() << 11) | (when.getUTCMinutes() << 5) | (when.getUTCSeconds() >> 1)) & 0xffff;
  const dosDate = (((when.getUTCFullYear() - 1980) << 9) | ((when.getUTCMonth() + 1) << 5) | when.getUTCDate()) & 0xffff;
  const chunks = [];
  const central = [];
  let offset = 0;
  for (const e of entries) {
    const name = enc.encode(e.name);
    const h = new DataView(new ArrayBuffer(30));
    h.setUint32(0, 0x04034b50, true); h.setUint16(4, 20, true); h.setUint16(6, 0x0800, true); h.setUint16(8, e.method, true);
    h.setUint16(10, dosTime, true); h.setUint16(12, dosDate, true); h.setUint32(14, e.crc, true);
    h.setUint32(18, e.data.length, true); h.setUint32(22, e.usize, true); h.setUint16(26, name.length, true); h.setUint16(28, 0, true);
    chunks.push(new Uint8Array(h.buffer), name, e.data);
    const c = new DataView(new ArrayBuffer(46));
    c.setUint32(0, 0x02014b50, true); c.setUint16(4, 20, true); c.setUint16(6, 20, true); c.setUint16(8, 0x0800, true);
    c.setUint16(10, e.method, true); c.setUint16(12, dosTime, true); c.setUint16(14, dosDate, true); c.setUint32(16, e.crc, true);
    c.setUint32(20, e.data.length, true); c.setUint32(24, e.usize, true); c.setUint16(28, name.length, true);
    c.setUint32(42, offset, true);
    central.push(new Uint8Array(c.buffer), name);
    offset += 30 + name.length + e.data.length;
  }
  const cdSize = central.reduce((a, x) => a + x.length, 0);
  const end = new DataView(new ArrayBuffer(22));
  end.setUint32(0, 0x06054b50, true); end.setUint16(8, entries.length, true); end.setUint16(10, entries.length, true);
  end.setUint32(12, cdSize, true); end.setUint32(16, offset, true);
  const all = [...chunks, ...central, new Uint8Array(end.buffer)];
  const out = new Uint8Array(all.reduce((a, x) => a + x.length, 0));
  let p = 0;
  for (const x of all) { out.set(x, p); p += x.length; }
  return out;
}

const csvCell = (v) => { const s = String(v ?? ''); return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; };
const pathPart = (v) => String(v || 'unknown').replace(/[^A-Za-z0-9 ._-]/g, '_').replace(/^[ .]+|[ .]+$/g, '').slice(0, 60) || 'unknown';

async function stickLogsDownload(env, who, f) {
  const which = f.get('which') === 'all' ? 'all' : 'new';
  const stick = cleanText(f.get('stick'), 80);
  const where = [];
  const args = [];
  if (which === 'new') where.push('l.downloaded_at IS NULL');
  if (stick) { where.push('l.stick = ?'); args.push(stick); }
  const rows = (await env.DB.prepare(`SELECT l.*, s.name AS sname FROM stick_logs l LEFT JOIN stations s ON s.id = l.station_id
      ${where.length ? 'WHERE ' + where.join(' AND ') : ''} ORDER BY l.received_at, l.id LIMIT 500`).bind(...args).all()).results || [];
  if (!rows.length) return adminPage(env, who, `<section>No ${which === 'new' ? 'new ' : ''}boot stick logs to download.</section>`);
  const entries = [];
  const taken = [];
  let total = 0;
  const csv = [['station', 'stick', 'stick name', 'file', 'laptop', 'started', 'bytes on stick', 'kind', 'collected', 'received', 'downloaded before'].join(',')];
  for (const l of rows) {
    if (total >= STICK_ZIP_MAX) break;
    const parts = (await env.DB.prepare('SELECT data FROM stick_log_parts WHERE log_id = ? ORDER BY n').bind(l.id).all()).results || [];
    const gz = b64ToBytes(parts.map((x) => x.data).join(''));
    total += gz.length;
    const m = l.file.match(/^(.*)-(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})\.txt$/);
    const day = m ? `${m[2]}-${m[3]}-${m[4]}` : 'undated';
    entries.push(zipEntryFromGzip(`${pathPart(l.sname || l.station_id)}/${pathPart(l.stick)}/${day}/${l.file}`, gz));
    taken.push(l);
    csv.push([l.sname || l.station_id, l.stick, l.label || '', l.file, m ? m[1] : '', m ? `${day} ${m[5]}:${m[6]}` : '', l.bytes,
      l.summary ? 'summary only' : 'log', l.collected_at || '', l.received_at, l.downloaded_at || ''].map(csvCell).join(','));
  }
  const sticks = [...new Set(taken.map((l) => l.stick))];
  const sync = ['stick,line ok,at,sent by station,line'];
  for (const sk of sticks) {
    const lines = (await env.DB.prepare('SELECT y.*, s.name AS sname FROM stick_syncs y LEFT JOIN stations s ON s.id = y.station_id WHERE y.stick = ? ORDER BY y.at, y.received_at')
      .bind(sk).all()).results || [];
    for (const y of lines) sync.push([y.stick, y.ok ? 'yes' : 'DAMAGED', y.at || '', y.sname || y.station_id || '', y.line].map(csvCell).join(','));
  }
  const enc = new TextEncoder();
  const plain = (name, text) => { const d = enc.encode(text); return { name, method: 0, data: d, crc: crc32(d), usize: d.length }; };
  const left = rows.length - taken.length;
  entries.push(plain('summary.csv', csv.join('\r\n') + '\r\n'));
  entries.push(plain('sync-history.csv', sync.join('\r\n') + '\r\n'));
  entries.push(plain('README.txt', [`KJ6TTN boot stick logs, downloaded ${now()} (${which === 'new' ? 'new since the last download' : 'all kept'}${stick ? ', stick ' + stick : ''}).`,
    'Folders: station that sent them / stick / day the laptop started / log file.',
    'summary.csv: one line per log.  sync-history.csv: where each stick has been (its sync record); DAMAGED = a line changed after it was written.',
    'Logs hold what the programs did, never message contents.',
    left > 0 ? `${left} more log(s) were left out to keep this file small: download again for them.` : 'Nothing was left out.', ''].join('\r\n')));
  const ids = taken.filter((l) => !l.downloaded_at).map((l) => l.id);
  for (let i = 0; i < ids.length; i += 50) {
    const chunk = ids.slice(i, i + 50);
    await env.DB.prepare(`UPDATE stick_logs SET downloaded_at = ? WHERE id IN (${chunk.map(() => '?').join(',')}) AND downloaded_at IS NULL`).bind(now(), ...chunk).run();
  }
  await log(env, who, 'stick logs downloaded', `${taken.length} (${which})`);
  const stamp = now().slice(0, 16).replace(/[-:]/g, '').replace('T', '-');
  return new Response(makeZip(entries), { headers: { 'content-type': 'application/zip', 'cache-control': 'no-store',
    'content-disposition': `attachment; filename="kj6ttn-stick-logs-${stamp}.zip"` } });
}

async function stickLogsRemove(env, who, f) {
  if (String(f.get('confirm') || '').trim().toUpperCase() !== 'REMOVE') {
    return adminPage(env, who, '<section class="warn">Nothing removed: type REMOVE in the box to remove the downloaded logs.</section>');
  }
  const ids = ((await env.DB.prepare('SELECT id FROM stick_logs WHERE downloaded_at IS NOT NULL').all()).results || []).map((r) => r.id);
  for (const id of ids) {
    await env.DB.batch([env.DB.prepare('DELETE FROM stick_log_parts WHERE log_id = ?').bind(id),
      env.DB.prepare('DELETE FROM stick_logs WHERE id = ?').bind(id)]);
  }
  await log(env, who, 'stick logs removed', String(ids.length));
  return adminPage(env, who, `<section>${ids.length} downloaded boot stick log${ids.length === 1 ? '' : 's'} removed. Logs not yet downloaded were kept.</section>`);
}

async function stickLogsSection(env) {
  const none = { results: [] };
  const c = await env.DB.prepare(`SELECT COUNT(*) AS n, SUM(CASE WHEN downloaded_at IS NULL THEN 1 ELSE 0 END) AS waiting,
      MIN(CASE WHEN downloaded_at IS NULL THEN received_at END) AS oldest, SUM(gz_bytes) AS kept,
      SUM(CASE WHEN downloaded_at IS NOT NULL THEN 1 ELSE 0 END) AS done FROM stick_logs`).first().catch(() => null);
  if (!c) return '';
  const recent = (await env.DB.prepare(`SELECT l.stick, l.file, l.bytes, l.summary, l.received_at, l.downloaded_at, s.name AS sname
      FROM stick_logs l LEFT JOIN stations s ON s.id = l.station_id ORDER BY l.id DESC LIMIT 20`).all().catch(() => none)).results || [];
  const sticks = (await env.DB.prepare(`SELECT y.stick, y.line, y.ok, y.at FROM stick_syncs y JOIN (SELECT stick, MAX(at) AS m FROM stick_syncs GROUP BY stick) z
      ON z.stick = y.stick AND z.m = y.at ORDER BY y.at DESC LIMIT 20`).all().catch(() => none)).results || [];
  const mb = (n) => ((n || 0) / 1e6).toFixed(1) + ' MB';
  const rows = recent.map((l) => `<tr><td>${esc(l.sname || '?')}</td><td>${esc(l.stick)}</td><td>${esc(l.file)}${l.summary ? ' <span class="muted">(summary)</span>' : ''}</td><td>${esc((l.received_at || '').slice(0, 16).replace('T', ' '))}</td><td>${l.downloaded_at ? esc(l.downloaded_at.slice(0, 10)) : '<b>new</b>'}</td></tr>`).join('');
  const syncRows = sticks.map((y) => `<tr><td>${esc(y.stick)}</td><td>${y.ok ? '' : '<span class="bad">damaged</span> '}${esc(y.line)}</td></tr>`).join('');
  return `<section id="sticklogs"><h2>Boot stick logs</h2>
<p>${c.n || 0} kept (${mb(c.kept)} stored), <b>${c.waiting || 0} not downloaded yet</b>${c.oldest ? ` (oldest received ${esc(c.oldest.slice(0, 10))})` : ''}. Kept until you download them; nothing is removed by age.</p>
<form class="inline" method="post" action="/admin/stick-logs-download"><input type="hidden" name="which" value="new"><button>Download new logs (zip)</button></form>
<form class="inline" method="post" action="/admin/stick-logs-download"><input type="hidden" name="which" value="all"><label>Stick (optional) <input name="stick" maxlength="80" placeholder="b-f2ee4abe"></label> <button>Download all kept</button></form>
<p class="muted">The zip has folders by station, stick and day, plus summary.csv and sync-history.csv: save it in your Server Project logs folder. Downloading marks the logs downloaded.</p>
${rows ? `<table><tr><th>From station</th><th>Stick</th><th>Log</th><th>Received</th><th>Downloaded</th></tr>${rows}</table>` : '<p class="muted">None yet. Stations send them after a boot stick with logging on is plugged in.</p>'}
${syncRows ? `<h3>Where each stick was last</h3><table><tr><th>Stick</th><th>Last sync line</th></tr>${syncRows}</table>` : ''}
${c.done ? `<form method="post" action="/admin/stick-logs-remove"><label>Remove the ${c.done} downloaded log${c.done === 1 ? '' : 's'} from the hub: type REMOVE <input name="confirm" maxlength="10" required></label> <button>Remove downloaded logs</button></form>` : ''}</section>`;
}

async function stickLogsDigest(env) {
  const c = await env.DB.prepare(`SELECT SUM(CASE WHEN downloaded_at IS NULL THEN 1 ELSE 0 END) AS waiting,
      MIN(CASE WHEN downloaded_at IS NULL THEN received_at END) AS oldest, SUM(gz_bytes) AS kept FROM stick_logs`).first().catch(() => null);
  if (!c) return [];
  const out = [`Boot stick logs waiting to be downloaded: ${c.waiting || 0}${c.waiting ? ` (oldest: ${String(c.oldest || '').slice(0, 10)})` : ''}`];
  if ((c.kept || 0) > STICK_LOGS_WARN_BYTES) out.push(`- WARNING: boot stick logs take ${((c.kept || 0) / 1e6).toFixed(0)} MB on the hub: download them, then Remove downloaded logs.`);
  return out;
}

// ---------- station serials and the family tree (2026.11.14) ----------
// A station's serial is its installation ID (in_ and 16 hex digits).  It says how it was installed and which station
// it was made from; the hub keeps that per serial, for the family tree on /admin/family.
export const METHODS = ['hub', 'station', 'usb-stick', 'pi-stick', 'copied-card', 'github', 'file', 'unknown'];
export const METHOD_LABELS = { hub: 'downloaded from the hub (join code)', station: 'copied from a station (Share with a new server)',
  'usb-stick': 'USB install stick', 'pi-stick': 'Pi install stick', 'copied-card': 'copied card (same serial on two machines)',
  github: 'downloaded from GitHub', file: 'from a server file', unknown: 'not known' };
const INST_RE = /^in_[0-9a-f]{16}$/;
const MACHINE_RE = /^mf_[0-9a-f]{24}$/;
const MAX_GENERATIONS = 50;      // a family tree deeper than this is cut (it also stops a loop)

export function cleanOrigin(o) {
  if (!o || typeof o !== 'object' || Array.isArray(o)) return null;
  return { method: METHODS.includes(o.method) ? o.method : 'unknown', parent: INST_RE.test(o.parent || '') ? o.parent : '', at: cleanText(o.at, 30) };
}

function originStatement(env, installId, o, stationId, t) {
  return env.DB.prepare(`INSERT INTO install_origins (install_id, method, parent_id, made_at, received_at, updated_at, station_id) VALUES (?, ?, ?, ?, ?, ?, ?)
      ON CONFLICT (install_id) DO UPDATE SET method = excluded.method, parent_id = excluded.parent_id, made_at = excluded.made_at,
        updated_at = excluded.updated_at, station_id = COALESCE(excluded.station_id, install_origins.station_id)`)
    .bind(installId, o.method, o.parent === installId ? '' : o.parent, o.at, t, t, stationId || null);
}

// Stations from before 2026.11.14 send only install:{method, parent}: kept when nothing better is known yet.
function legacyOriginStatement(env, installId, inst, stationId, t) {
  if (!INST_RE.test(inst.parent || '') || inst.parent === installId) return null;
  return env.DB.prepare('INSERT OR IGNORE INTO install_origins (install_id, method, parent_id, made_at, received_at, updated_at, station_id) VALUES (?, ?, ?, ?, ?, ?, ?)')
    .bind(installId, METHODS.includes(inst.method) ? inst.method : 'unknown', inst.parent, cleanText(inst.installed_at, 30), t, t, stationId || null);
}

// Copied card: the same installation ID from a second machine.  The first machine seen keeps it; any other is told to
// make its own (true).  One alert (and one email) per installation ID while it is open.
export async function machineCheck(env, installId, machine, who, t, origin) {
  if (!INST_RE.test(installId || '') || !MACHINE_RE.test(machine || '')) return false;
  const rows = (await env.DB.prepare('SELECT * FROM install_machines WHERE install_id = ? ORDER BY first_seen, rowid').bind(installId).all()).results || [];
  const mine = rows.find((r) => r.machine === machine);
  if (!rows.length || (mine && mine.machine === rows[0].machine)) {
    await env.DB.prepare(`INSERT INTO install_machines (install_id, machine, first_seen, last_seen, station_id) VALUES (?, ?, ?, ?, ?)
        ON CONFLICT (install_id, machine) DO UPDATE SET last_seen = excluded.last_seen, station_id = COALESCE(excluded.station_id, install_machines.station_id)`)
      .bind(installId, machine, t, t, who.station_id || null).run();
    return false;
  }
  await env.DB.prepare(`INSERT INTO install_machines (install_id, machine, first_seen, last_seen, station_id, told_at) VALUES (?, ?, ?, ?, ?, ?)
      ON CONFLICT (install_id, machine) DO UPDATE SET last_seen = excluded.last_seen, told_at = excluded.told_at`)
    .bind(installId, machine, t, t, who.station_id || null, t).run();
  const name = who.name ? ` (${who.name})` : '';
  const id = await raiseAlert(env, { key: 'copy:' + installId, kind: 'copied-card', station_id: who.station_id || null,
    title: `Same serial, two machines: ${installId}${name}`,
    detail: `${rows.length + (mine ? 0 : 1)} machines use this installation ID. The first one keeps it; the newer one was told to make its own and list this one as its parent ("copied card").` }, t);
  await alertEmail(env, id ? [id] : [], `Same serial, two machines: ${installId}${name}`, [
    `Two different machines are using the same installation ID (serial) ${installId}${name}.`,
    'Most likely an SD card or disk was copied. The one the hub saw first keeps the serial. The newer one has been told to',
    'make its own serial and list this one as its parent ("copied card"); it does that at its next check-in or report.',
    ...(who.station_id ? ['', 'It is a joined station: both machines still use the same station key. Give the copy its own join code',
      '(it leaves the hub and joins again) so the two show as two stations.'] : []), '',
    'Family tree: ' + origin + '/admin/family', 'Admin page: ' + origin + '/admin']);
  return true;
}

// The affiliation and group of the nearest station up the family tree that has a contact (for a station with none).
export async function parentContact(env, installId, hint) {
  const parentOf = async (id) => {
    const r = await env.DB.prepare('SELECT parent_id FROM install_origins WHERE install_id = ?').bind(id).first().catch(() => null);
    return r ? r.parent_id || '' : '';
  };
  let cur = INST_RE.test(hint || '') ? hint : await parentOf(installId);
  const seen = new Set([installId]);
  for (let i = 0; i < MAX_GENERATIONS && INST_RE.test(cur || '') && !seen.has(cur); i++) {
    seen.add(cur);
    const a = await env.DB.prepare('SELECT station_id FROM installs WHERE id = ?').bind(cur).first().catch(() => null);
    const b = a && a.station_id ? null : await env.DB.prepare('SELECT station_id FROM install_origins WHERE install_id = ?').bind(cur).first().catch(() => null);
    const sid = (a && a.station_id) || (b && b.station_id);
    if (sid) {
      const ct = await contactOfStation(env, sid);
      if (ct && (ct.affiliation || ct.grp)) return { affiliation: ct.affiliation || '', group: ct.grp || '' };
    }
    cur = await parentOf(cur);
  }
  return null;
}

// What a check-in or report adds to its answer for the serial and family tree.
async function familyAnswer(env, installId, b, who, t, origin, hasContact) {
  const out = {};
  const og = cleanOrigin(b.origin);
  if (og) {
    await originStatement(env, installId, og, who.station_id, t).run();
    out.origin = 'saved';
  } else {
    const legacy = legacyOriginStatement(env, installId, b.install && typeof b.install === 'object' ? b.install : {}, who.station_id, t);
    if (legacy) await legacy.run();
  }
  const machine = b.install && typeof b.install === 'object' ? b.install.machine : '';
  if (await machineCheck(env, installId, machine, who, t, origin)) out.install_renew = { old: installId, reason: 'copied card' };
  if (!hasContact) {
    const pc = await parentContact(env, installId, og ? og.parent : '');
    if (pc) out.parent_contact = pc;
  }
  return out;
}

// ---------- every install reports (2026.11.5) ----------
const dayOf = (iso) => String(iso || now()).slice(0, 10);
const smallInt = (v, max = 1000000) => (Number.isInteger(v) && v >= 0 ? Math.min(v, max) : 0);

// A small JSON object of plain values only (no nesting deeper than one level), each value cut to length.
function smallObject(o, maxKeys = 40) {
  if (!o || typeof o !== 'object' || Array.isArray(o)) return {};
  const out = {};
  for (const [k, v] of Object.entries(o).slice(0, maxKeys)) {
    const key = cleanText(k, 40);
    if (!key) continue;
    if (typeof v === 'number' && Number.isFinite(v)) out[key] = v;
    else if (typeof v === 'boolean') out[key] = v;
    else if (typeof v === 'string') out[key] = cleanText(v, 120);
  }
  return out;
}

function messageTotals(m) {
  const t = m && typeof m === 'object' && m.totals && typeof m.totals === 'object' ? m.totals : {};
  const hours = typeof t.oldest_waiting_hours === 'number' && t.oldest_waiting_hours >= 0 ? Math.round(t.oldest_waiting_hours * 10) / 10 : 0;
  return { filed: smallInt(t.filed), sent: smallInt(t.sent), failed: smallInt(t.failed), stuck: smallInt(t.stuck), waiting: smallInt(t.waiting), oldest_waiting_hours: hours };
}

function messageEvents(m) {
  const list = m && typeof m === 'object' && Array.isArray(m.events) ? m.events.slice(0, MAX_EVENTS) : [];
  const out = [];
  for (const e of list) {
    if (!e || typeof e !== 'object') continue;
    const msg = cleanText(e.msg, 40);
    const stage = STAGES.includes(e.stage) ? e.stage : '';
    const at = cleanText(e.at, 30);
    if (!msg || !stage || !/^\d{4}-\d{2}-\d{2}T/.test(at)) continue;
    out.push({ msg, stage, at, form: cleanText(e.form, 60), precedence: cleanText(e.precedence, 20), winlink_id: cleanText(e.winlink_id, 20), detail: cleanText(e.detail, 200) });
  }
  return out;
}

// What both a report and a joined station's check-in may carry beyond the basics: saved against the install.
// 2026.11.22.1: library books a station finished downloading, with how long and how fast.  Kept apart from the main
// batch, so a hub whose database does not have the table yet still takes the check-in.
const MAX_DOWNLOADS = 20;
export function cleanDownloads(list) {
  const out = [];
  const num = (v) => (Number.isFinite(Number(v)) && Number(v) > 0 ? Math.min(Math.floor(Number(v)), 1e15) : 0);
  for (const d of (Array.isArray(list) ? list.slice(0, MAX_DOWNLOADS) : [])) {
    if (!d || typeof d !== 'object') continue;
    const file = cleanText(d.file, 120);
    const at = cleanText(d.at, 30);
    if (!file || !at) continue;
    out.push({ file, folder: cleanText(d.folder, 40), size: num(d.size), seconds: num(d.seconds), active_seconds: num(d.active_seconds),
      avg_bps: num(d.avg_bps), tries: num(d.tries), started_at: cleanText(d.started_at, 30), at });
  }
  return out;
}

async function saveDownloads(env, installId, stationId, b, t) {
  const list = cleanDownloads(b.downloads);
  if (!list.length) return 0;
  await env.DB.batch(list.map((d) => env.DB.prepare(`INSERT OR IGNORE INTO library_downloads (install_id, station_id, file, folder, size,
      seconds, active_seconds, avg_bps, tries, started_at, finished_at, received_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`)
    .bind(installId || '', stationId || '', d.file, d.folder, d.size, d.seconds, d.active_seconds, d.avg_bps, d.tries, d.started_at, d.at, t)));
  return list.length;
}

export function durationText(sec) {
  sec = Math.max(0, Math.floor(sec || 0));
  const d = Math.floor(sec / 86400), h = Math.floor((sec % 86400) / 3600), m = Math.floor((sec % 3600) / 60);
  if (d) return `${d} d ${h} h`;
  if (h) return `${h} h ${m} min`;
  if (m) return `${m} min`;
  return `${sec} s`;
}

export function speedText(bps) {
  if (!bps) return '?';
  if (bps >= 1e6) return (bps / 1e6).toFixed(1) + ' MB/s';
  if (bps >= 1e3) return Math.round(bps / 1e3) + ' kB/s';
  return bps + ' B/s';
}

async function libraryDownloadsSection(env) {
  const rows = (await env.DB.prepare(`SELECT d.*, s.name AS sname, i.site AS isite FROM library_downloads d
      LEFT JOIN stations s ON s.id = d.station_id LEFT JOIN installs i ON i.id = d.install_id
      ORDER BY d.finished_at DESC LIMIT 30`).all().catch(() => null));
  if (!rows) return '';
  const list = rows.results || [];
  const mb = (n) => (n >= 1e9 ? (n / 1e9).toFixed(1) + ' GB' : ((n || 0) / 1e6).toFixed(0) + ' MB');
  const body = list.map((d) => `<tr><td>${esc(d.sname || d.isite || d.install_id || '?')}</td><td>${esc(d.file)}</td><td>${esc(d.folder || '')}</td>`
    + `<td>${mb(d.size)}</td><td>${durationText(d.seconds)}${d.active_seconds && d.active_seconds < d.seconds ? ` <span class="muted">(downloading ${durationText(d.active_seconds)})</span>` : ''}</td>`
    + `<td>${speedText(d.avg_bps)}</td><td>${d.tries || 0}</td><td>${esc((d.finished_at || '').slice(0, 16).replace('T', ' '))}</td></tr>`).join('');
  return `<section id="downloads"><h2>Library downloads</h2>
<p class="muted">How long each library book took to download at the stations, and how fast it came. The last 30.</p>
${body ? `<table><tr><th>Station</th><th>Book</th><th>Shelf</th><th>Size</th><th>Took</th><th>Average speed</th><th>Retries</th><th>Finished</th></tr>${body}</table>` : '<p class="muted">None yet. Stations send them with their next check-in after a book finishes.</p>'}</section>`;
}

function extraStatements(env, installId, tier, b, t) {
  const stmts = [];
  const totals = messageTotals(b.messages);
  if (tier !== 'stable') {
    for (const e of messageEvents(b.messages)) {
      stmts.push(env.DB.prepare('INSERT OR IGNORE INTO message_events (install_id, msg, stage, at, form, precedence, winlink_id, detail, received_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)')
        .bind(installId, e.msg, e.stage, e.at, e.form, e.precedence, e.winlink_id, e.detail, t));
    }
  }
  const h = cleanHealth(b.health);
  const nErr = Array.isArray(b.errors) ? Math.min(b.errors.length, MAX_ERRORS) : 0;
  stmts.push(env.DB.prepare(`INSERT INTO daily_totals (day, install_id, tier, version, ok, warn, fail, errors, filed, sent, failed, stuck)
      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
      ON CONFLICT (day, install_id) DO UPDATE SET tier = excluded.tier, version = excluded.version, ok = excluded.ok, warn = excluded.warn,
        fail = excluded.fail, errors = errors + excluded.errors, filed = excluded.filed, sent = excluded.sent, failed = excluded.failed, stuck = excluded.stuck`)
    .bind(dayOf(t), installId, tier, cleanText(b.version, 40), h.ok, h.warn, h.fail, nErr, totals.filed, totals.sent, totals.failed, totals.stuck));
  return { stmts, totals };
}

// 2026.11.13: an error's signature: the same problem on another station, or on another day, reads the same.
// Numbers, long hex runs and capitals are left out ("disk 91% full" and "disk 93% full" are one problem).
export function errorSig(area, text) {
  const norm = (s) => String(s || '').toLowerCase().replace(/[0-9a-f]{8,}/g, 'x').replace(/\d+([.,:]\d+)*/g, '#').replace(/\s+/g, ' ').trim();
  return (norm(area).slice(0, 40) + '|' + norm(text).slice(0, 160)).slice(0, 200);
}

// Error reports as sent, cleaned: [{at, area, text (with context), count, level, sig}].  level: red (the default) or
// yellow (a warning: in the daily summary, never an email by itself).
function cleanErrors(errors) {
  const out = [];
  for (const e of (Array.isArray(errors) ? errors.slice(0, MAX_ERRORS) : [])) {
    if (!e || typeof e !== 'object') continue;
    const text = cleanText(e.text, 300);
    if (!text) continue;
    const context = typeof e.context === 'string' ? '\n' + String(e.context).slice(0, 2000) : '';
    const count = Number.isInteger(e.count) && e.count > 0 ? Math.min(e.count, 1000000) : 1;
    const area = cleanText(e.area, 40);
    out.push({ at: cleanText(e.at, 30), area, text: text + context, short: text, count, level: e.level === 'yellow' ? 'yellow' : 'red', sig: errorSig(area, text) });
  }
  return out;
}

function errorStatements(env, ownerId, list, t, version) {
  return list.map((e) => env.DB.prepare('INSERT INTO error_reports (station_id, received_at, happened_at, area, text, count, sig, version) VALUES (?, ?, ?, ?, ?, ?, ?, ?)')
    .bind(ownerId, t, e.at, e.area, e.text, e.count, e.sig, cleanText(version, 40)));
}

async function report(request, env) {
  const h = request.headers.get('authorization') || '';
  const m = h.match(/^Install (in_[0-9a-f]{16}):([0-9a-f]{64})$/);
  if (!m) return problem(401, 'installation ID or key missing');
  const r = await readJson(request, MAX_REPORT + MAX_LOG);
  if (r.tooBig) return problem(413, 'too big');
  if (r.bad) return problem(400, 'send JSON');
  const b = r.body;
  const t = now();
  const keyHash = await sha256hex(m[2]);
  let row = await env.DB.prepare('SELECT * FROM installs WHERE id = ?').bind(m[1]).first();
  if (!row) {
    // A new install: limit how many one address can register in a day.
    const ipHash = await sha256hex('ip:' + (request.headers.get('cf-connecting-ip') || 'unknown') + ':' + dayOf(t));
    const seen = await env.DB.prepare('SELECT n FROM new_install_ips WHERE day = ? AND ip_hash = ?').bind(dayOf(t), ipHash).first();
    if (seen && seen.n >= NEW_INSTALLS_PER_IP) return problem(429, 'too many new installs from this address today', { 'retry-after': '86400' });
    await env.DB.batch([
      env.DB.prepare('INSERT INTO new_install_ips (day, ip_hash, n) VALUES (?, ?, 1) ON CONFLICT (day, ip_hash) DO UPDATE SET n = n + 1').bind(dayOf(t), ipHash),
      env.DB.prepare('INSERT INTO installs (id, key_hash, created_at) VALUES (?, ?, ?)').bind(m[1], keyHash, t),
    ]);
    row = { id: m[1], key_hash: keyHash };
  } else if (row.key_hash && !sameText(keyHash, row.key_hash)) {
    return problem(401, 'installation key not valid');
  } else if (row.last_seen_at && (Date.parse(t) - Date.parse(row.last_seen_at)) / 1000 < MIN_CHECKIN_SECONDS) {
    return problem(429, 'too soon', { 'retry-after': String(MIN_CHECKIN_SECONDS) });
  }
  // A joined station reports through its check-in; an install that reports here is stable or test.
  const tier = b.tier === 'test' ? 'test' : 'stable';
  const who = tier === 'test' && b.station && typeof b.station === 'object' ? b.station : {};
  const inst = b.install && typeof b.install === 'object' ? b.install : {};
  const { stmts, totals } = extraStatements(env, row.id, tier, b, t);
  stmts.unshift(env.DB.prepare(`UPDATE installs SET key_hash = ?, last_seen_at = ?, tier = ?, version = ?, kind = ?, method = ?, installed_at = ?, parent_id = ?,
      site = ?, place = ?, call_sign = ?, tactical = ?, health = ?, hardware = ?, features = ?, messages = ?, reports = reports + 1 WHERE id = ?`)
    .bind(keyHash, t, tier, cleanText(b.version, 40), KINDS.includes(b.kind) ? b.kind : 'other', cleanText(inst.method, 30),
      cleanText(inst.installed_at, 30), /^in_[0-9a-f]{16}$/.test(inst.parent || '') ? inst.parent : null,
      cleanText(who.site, 80), cleanText(who.place, 80), cleanText(who.call, 20).toUpperCase(), cleanText(who.tactical, 20).toUpperCase(),
      JSON.stringify(cleanHealth(b.health)), JSON.stringify(smallObject(b.hardware)), JSON.stringify(smallObject(b.features)), JSON.stringify(totals), row.id));
  const errList = cleanErrors(b.errors);
  stmts.push(...errorStatements(env, row.id, errList, t, b.version));
  if (tier === 'test' && typeof b.log === 'string' && b.log.trim()) {
    stmts.push(env.DB.prepare('INSERT INTO station_logs (station_id, received_at, kind, text) VALUES (?, ?, ?, ?)').bind(row.id, t, 'daily', b.log.slice(0, MAX_LOG)));
  }
  await env.DB.batch(stmts);
  await saveDownloads(env, row.id, '', b, t).catch((e) => console.error('library downloads not saved', e));
  // 2026.11.13: an unnamed install never emails the owner by itself (anyone can make one), but it counts towards
  // "possible bad release".
  const origin = new URL(request.url).origin;
  await badReleaseCheck(env, errList, cleanText(b.version, 40), t, origin).catch((e) => console.error('bad-release check failed', e));
  await everyDay(env, origin);
  // 2026.11.14: the serial's origin, the copied-card check, and the parent's affiliation (an unnamed install has no contact).
  const fam = await familyAnswer(env, row.id, b, { station_id: null, name: '' }, t, origin, false)
    .catch((e) => { console.error('family tree not saved', e); return {}; });
  const na = await noticeAnswer(env, tier === 'test' ? 'test' : 'stable').catch((e) => { console.error('notices not added', e); return {}; });
  const cs = await copySignupAnswer(env, row.id, b, { station_id: '', name: '' }, t, origin, request.headers.get('cf-connecting-ip'))
    .catch((e) => { console.error('copy sign-up not saved', e); return {}; });
  return json({ ok: true, tier, next_checkin_hours: 24, notices: [], ...fam, ...na, ...cs });
}

// Keeping rules, once a day (from the first request of the day, and from the Cron Trigger if one is set).
export async function tidy(env, force = false) {
  const today = dayOf(now());
  if (!force) {
    const last = await env.DB.prepare("SELECT v FROM hub_meta WHERE k = 'tidied'").first();
    if (last && last.v === today) return false;
  }
  const ago = (days) => new Date(Date.now() - days * 86400 * 1000).toISOString();
  const detail = ago(DETAIL_DAYS);
  const gone = (await env.DB.prepare('SELECT id FROM installs WHERE station_id IS NULL AND COALESCE(last_seen_at, created_at) < ?').bind(detail).all()).results || [];
  const stmts = [
    env.DB.prepare('DELETE FROM message_events WHERE received_at < ?').bind(detail),
    env.DB.prepare('DELETE FROM station_logs WHERE received_at < ?').bind(detail),
    env.DB.prepare('DELETE FROM error_reports WHERE received_at < ?').bind(detail),
    env.DB.prepare('DELETE FROM daily_totals WHERE day < ?').bind(ago(TOTAL_DAYS).slice(0, 10)),
    env.DB.prepare('DELETE FROM checkins WHERE at < ?').bind(ago(TOTAL_DAYS)),
    env.DB.prepare('DELETE FROM new_install_ips WHERE day < ?').bind(ago(2).slice(0, 10)),
    env.DB.prepare("INSERT INTO hub_meta (k, v) VALUES ('tidied', ?) ON CONFLICT (k) DO UPDATE SET v = excluded.v").bind(today),
  ];
  for (const g of gone) {
    stmts.push(env.DB.prepare('DELETE FROM message_events WHERE install_id = ?').bind(g.id));
    stmts.push(env.DB.prepare('DELETE FROM installs WHERE id = ?').bind(g.id));
  }
  await env.DB.batch(stmts);
  // 2026.11.22.1: library downloads, 2 years (apart: the table may not be made yet).
  await env.DB.prepare('DELETE FROM library_downloads WHERE received_at < ?').bind(ago(TOTAL_DAYS)).run().catch(() => null);
  await env.DB.prepare('DELETE FROM help_files WHERE received_at < ?').bind(ago(HELP_FILE_DAYS)).run().catch(() => null);   // 2026.11.24.1
  return true;
}

// The installer script itself (2026.11.4), so a new station can start with one line:
//   curl -fsSL https://hub.hamradiocomms.org/get-server.sh?channel=test -o get-server.sh && bash get-server.sh --join
// It holds no secrets (the same file is in the repository); the join code is what lets a station download the rest.
async function installer(env, url) {
  if (!env.GITHUB_TOKEN || !env.GITHUB_REPO) return new Response('Not set up on the hub yet.\n', { status: 503 });
  const channel = CHANNELS.includes(url.searchParams.get('channel')) ? url.searchParams.get('channel') : 'stable';
  const r = await fetch(`https://api.github.com/repos/${env.GITHUB_REPO}/contents/setup/get-server.sh?ref=${BRANCH_FOR[channel]}`, {
    headers: { authorization: `Bearer ${env.GITHUB_TOKEN}`, accept: 'application/vnd.github.raw', 'user-agent': 'emcomm-hub' } });
  if (!r.ok) return new Response(`Could not get the installer (${r.status}). Try again later.\n`, { status: 502 });
  return new Response(await r.text(), { headers: { 'content-type': 'text/x-shellscript; charset=utf-8', 'cache-control': 'no-store' } });
}

// 2026.11.10: the Raspberry Pi card file, straight from the repository (no secrets in it), as a download named
// vendor-data (no .txt), for the card's system-boot drive right after Raspberry Pi Imager writes it.
async function cardFile(env, url) {
  if (!env.GITHUB_TOKEN || !env.GITHUB_REPO) return new Response('Not set up on the hub yet.\n', { status: 503 });
  const channel = CHANNELS.includes(url.searchParams.get('channel')) ? url.searchParams.get('channel') : 'test';
  const r = await fetch(`https://api.github.com/repos/${env.GITHUB_REPO}/contents/setup/card/vendor-data?ref=${BRANCH_FOR[channel]}`, {
    headers: { authorization: `Bearer ${env.GITHUB_TOKEN}`, accept: 'application/vnd.github.raw', 'user-agent': 'emcomm-hub' } });
  if (!r.ok) return new Response(`Could not get the card file (${r.status}). Try again later.\n`, { status: 502 });
  return new Response(await r.text(), { headers: { 'content-type': 'application/octet-stream', 'cache-control': 'no-store',
    'content-disposition': 'attachment; filename="vendor-data"' } });
}

// 2026.11.8: the short line.  Typed by hand:  curl -fsSL https://hub.hamradiocomms.org/join | bash
// The script is read by bash from the pipe, so the installer's own questions must read the keyboard (</dev/tty).
// Wrapped in a function so nothing runs unless the whole script arrived.
function joinScript(url) {
  const channel = CHANNELS.includes(url.searchParams.get('channel')) ? url.searchParams.get('channel') : 'test';
  const src = `${url.origin}/get-server.sh?channel=${channel}`;
  return new Response(`#!/usr/bin/env bash
# Join the project hub and install the server (${channel} channel).
# The same as:  curl -fsSL "${src}" -o get-server.sh && bash get-server.sh --join
join_main() {
  set -e
  cd "$HOME"
  echo "Getting the installer from the project hub..."
  curl -fsSL "${src}" -o get-server.sh
  # The keyboard for the installer's questions: the real terminal (stderr is still it when piped from curl).
  # Plain /dev/tty is refused by tmux, which runs the setup.
  if [ -t 2 ]; then exec bash get-server.sh --join <&2; fi
  exec bash get-server.sh --join </dev/tty
}
join_main
`, { headers: { 'content-type': 'text/x-shellscript; charset=utf-8', 'cache-control': 'no-store' } });
}

// A short-lived download link for the software on this station's channel. GitHub answers the tarball request with a
// redirect to a link that works for a few minutes without any token; the station downloads straight from there.
// 2026.11.11: a release is a tag "<channel>-<version>" (test-2026.11.6, stable-2026.11.6) on a commit that carries
// the owner's signature (release/MANIFEST.txt.minisig).  Stations get the newest such tag, so work in progress on a
// branch is never offered.  No tag yet on a channel: the branch head, as before.
export function newestTag(refs, channel, skip = null) {
  let best = null;
  for (const r of refs || []) {
    const m = String(r.ref || '').match(new RegExp('^refs/tags/' + channel + '-(\\d{4})\\.(\\d{1,2})\\.(\\d{1,4})(?:\\.(\\d{1,3}))?$'));
    if (!m) continue;
    if (skip && skip.has(r.ref.slice('refs/tags/'.length))) continue;     // 2026.11.14: stopped by the owner
    const key = [Number(m[1]), Number(m[2]), Number(m[3]), Number(m[4] || 0)];   // 4th: same-day release (.1, .2)
    let newer = !best;
    for (let i = 0; !newer && i < 4; i++) { if (key[i] !== best.key[i]) { newer = key[i] > best.key[i]; break; } }
    if (newer)
      best = { key, tag: r.ref.slice('refs/tags/'.length), sha: r.object && r.object.sha, type: r.object && r.object.type };
  }
  return best;
}

async function releaseCommit(gh, channel, stopped = null) {
  const t = await gh(`/git/matching-refs/tags/${channel}-`);
  if (t.ok) {
    const refs = await t.json();
    const best = newestTag(refs, channel, stopped);
    if (best && best.sha) {
      if (best.type !== 'tag') return { sha: best.sha, tag: best.tag };
      const a = await gh(`/git/tags/${best.sha}`);
      if (a.ok) { const o = await a.json(); if (o.object && o.object.sha) return { sha: o.object.sha, tag: best.tag }; }
    }
    // 2026.11.14: every release on this channel is stopped: offer nothing (never the unsigned branch head).
    if (!best && newestTag(refs, channel)) return { none: true, sha: '', tag: '' };
  }
  const c = await gh(`/commits/${BRANCH_FOR[channel]}`);
  if (!c.ok) return { error: `could not read the ${BRANCH_FOR[channel]} branch (${c.status})` };
  return { sha: (await c.json()).sha || '', tag: '' };
}

// 26 Dec 2026: Stable and Field Test are open: a station that has not joined may ask for them with no key.  R&D needs a
// station that joined with a code.  A key that is sent but wrong is still refused.
export const OPEN_CHANNELS = ['stable', 'test'];
async function stationOrOpen(request, env, channel) {
  const st = await stationFrom(request, env);
  if (st) return st;
  return !request.headers.get('authorization') && OPEN_CHANNELS.includes(channel) ? { id: '', open: true, channel } : null;
}
const askedChannel = (url) => (CHANNELS.includes(url.searchParams.get('channel')) ? url.searchParams.get('channel') : '');
// The open answer is kept for a minute, so a crowd of stations can't use up the hub's GitHub allowance.
let openRelease = {};
export function _resetOpenRelease() { openRelease = {}; }

async function release(request, env, url) {
  const st = await stationOrOpen(request, env, askedChannel(url) || 'stable');
  if (!st) return problem(401, askedChannel(url) === 'rd' && !request.headers.get('authorization') ? 'R&D needs a join code' : 'station key not valid');
  if (!env.GITHUB_TOKEN || !env.GITHUB_REPO) return problem(503, 'downloads are not set up on the hub yet');
  const channel = CHANNELS.includes(url.searchParams.get('channel')) ? url.searchParams.get('channel') : (st.channel || 'stable');
  const branch = BRANCH_FOR[channel];
  if (st.open && openRelease[channel] && Date.now() - openRelease[channel].at < 60 * 1000) return json(openRelease[channel].body);
  const gh = (p, redirect = 'follow') => fetch(`https://api.github.com/repos/${env.GITHUB_REPO}${p}`, {
    redirect, headers: { authorization: `Bearer ${env.GITHUB_TOKEN}`, accept: 'application/vnd.github+json', 'user-agent': 'emcomm-hub' } });
  const rc = await releaseCommit(gh, channel, await stoppedTags(env, channel));
  if (rc.error) return problem(502, rc.error);
  if (rc.none) return problem(404, 'no release is offered on this channel right now');
  const sha = rc.sha;
  const t = await gh(`/tarball/${sha}`, 'manual');
  const link = t.headers.get('location');
  if (t.status < 300 || t.status >= 400 || !link) return problem(502, `could not make a download link (${t.status})`);
  const body = { ok: true, channel, branch, tag: rc.tag, commit: sha, url: link, note: 'The link works for a few minutes.' };
  if (st.open) { openRelease[channel] = { at: Date.now(), body }; return json(body); }
  await env.DB.prepare('INSERT INTO downloads (station_id, at, channel, commit_sha) VALUES (?, ?, ?, ?)').bind(st.id, now(), channel, sha).run();
  return json(body);
}

// 2026.11.17.2: the boot stick image for a station's own version, so every station keeps one ready offline
// (the image is attached to a GitHub release by the project owner: kj6ttn-bootstick-<version>.img.xz, with
// SHA256SUMS and SHA256SUMS.minisig from the same release).  The station gets short-lived links only; the
// GitHub token never leaves the hub.  The station checks the owner's signature itself before using anything.
//   GET /api/v1/bootstick?version=2026.11.17.2-test   Authorization: Station ...
const BOOTSTICK_VERSION_RE = /^\d{4}\.\d{1,2}\.\d{1,4}(?:\.\d{1,3})?(?:-test)?$/;
let bootstickCache = { at: 0, releases: null };
export function _resetBootstickCache() { bootstickCache = { at: 0, releases: null }; }

async function bootstickImage(request, env, url) {
  const st = await stationOrOpen(request, env, 'stable');
  if (!st) return problem(401, 'station key not valid');
  if (!env.GITHUB_TOKEN || !env.GITHUB_REPO) return problem(503, 'downloads are not set up on the hub yet');
  const version = String(url.searchParams.get('version') || '');
  if (!BOOTSTICK_VERSION_RE.test(version)) return problem(400, 'version not understood');
  const gh = (p, accept, redirect = 'follow') => fetch(`https://api.github.com/repos/${env.GITHUB_REPO}${p}`, {
    redirect, headers: { authorization: `Bearer ${env.GITHUB_TOKEN}`, accept: accept || 'application/vnd.github+json',
      'user-agent': 'emcomm-hub' } });
  const image = `kj6ttn-bootstick-${version}.img.xz`;
  // Published releases only (never a draft), newest 100.  On a miss the list is read again if it is over a minute
  // old, so an image attached just now is offered at once, not after the 10-minute keep.
  const find = () => (bootstickCache.releases || []).find((x) => !x.draft && Array.isArray(x.assets)
    && x.assets.some((a) => a.name === image));
  const age = Date.now() - bootstickCache.at;
  if (!bootstickCache.releases || age > 10 * 60 * 1000 || (!find() && age > 60 * 1000)) {
    const r = await gh('/releases?per_page=100');
    if (!r.ok) return problem(502, `could not read the releases (${r.status})`);
    bootstickCache = { at: Date.now(), releases: await r.json() };
  }
  const rel = find();
  if (!rel) return json({ ok: true, version, none: true, note: 'No boot stick image for this version has been published yet.' });
  if (st.open && !OPEN_CHANNELS.some((c) => String(rel.tag_name || '').startsWith(c + '-'))) return problem(401, 'R&D needs a join code');
  const want = [image, 'SHA256SUMS', 'SHA256SUMS.minisig'];
  const files = [];
  for (const name of want) {
    const a = rel.assets.find((x) => x.name === name);
    if (!a) return json({ ok: true, version, none: true, note: `The release for this version is missing ${name}.` });
    const r = await gh(`/releases/assets/${a.id}`, 'application/octet-stream', 'manual');
    const link = r.headers.get('location');
    if (r.status < 300 || r.status >= 400 || !link) return problem(502, `could not make a download link (${r.status})`);
    files.push({ name, size: a.size, url: link });
  }
  return json({ ok: true, version, files, note: 'The links work for a few minutes; ask again to resume.' });
}

// 2026.11.11: the newest version on a channel, and its "What's new and fixed" list.  The station compares the version
// with its own and shows the update pill; nothing is downloaded here (that is /api/v1/release, after an admin's OK).
let latestCache = {};
export function _resetLatestCache() { latestCache = {}; }

// docs/WHATS-NEW.md:  "## 2026.11.6-test" headings, each followed by "- " lines.  Newest first; up to 10 versions.
export function parseWhatsNew(text) {
  const out = [];
  let cur = null;
  for (const raw of String(text || '').split('\n')) {
    const line = raw.trim();
    const h = line.match(/^##\s+(\d{4}\.\d{1,2}\.\d{1,4}(?:\.\d{1,3})?(?:-test)?)\b/);
    if (h) { if (out.length >= 10) break; cur = { version: h[1], items: [] }; out.push(cur); continue; }
    if (cur && /^[-*]\s+/.test(line) && cur.items.length < 40) cur.items.push(line.replace(/^[-*]\s+/, '').slice(0, 300));
  }
  return out;
}

async function latest(request, env, url) {
  const st = await stationOrOpen(request, env, askedChannel(url) || 'stable');
  if (!st) return problem(401, askedChannel(url) === 'rd' && !request.headers.get('authorization') ? 'R&D needs a join code' : 'station key not valid');
  if (!env.GITHUB_TOKEN || !env.GITHUB_REPO) return problem(503, 'updates are not set up on the hub yet');
  const channel = CHANNELS.includes(url.searchParams.get('channel')) ? url.searchParams.get('channel') : (st.channel || 'stable');
  // 2026.11.14: a stopped release changes the answer at once (the remembered answer is for the same stops only).
  const stopped = await stoppedTags(env, channel);
  const stopKey = [...stopped].sort().join(',');
  const hit = latestCache[channel];
  if (hit && hit.stopKey === stopKey && Date.now() - hit.at < 10 * 60 * 1000) return json(hit.body);
  const branch = BRANCH_FOR[channel];
  const gh = (p, raw) => fetch(`https://api.github.com/repos/${env.GITHUB_REPO}${p}`, {
    headers: { authorization: `Bearer ${env.GITHUB_TOKEN}`, accept: raw ? 'application/vnd.github.raw' : 'application/vnd.github+json', 'user-agent': 'emcomm-hub' } });
  const rc = await releaseCommit(gh, channel, stopped);
  if (rc.error) return problem(502, rc.error);
  if (rc.none) {
    const body = { ok: true, channel, branch, tag: '', commit: '', version: '', notes: [], none: true, note: 'No release is offered on this channel right now.' };
    latestCache[channel] = { at: Date.now(), body, stopKey };
    return json(body);
  }
  const sha = rc.sha;
  const v = await gh(`/contents/winlink_forms/VERSION?ref=${sha}`, true);
  if (!v.ok) return problem(502, `could not read the version (${v.status})`);
  const version = (await v.text()).trim().slice(0, 40);
  const w = await gh(`/contents/docs/WHATS-NEW.md?ref=${sha}`, true);
  const notes = w.ok ? parseWhatsNew(await w.text()) : [];
  const body = { ok: true, channel, branch, tag: rc.tag, commit: sha, version, notes };
  latestCache[channel] = { at: Date.now(), body, stopKey };
  return json(body);
}

// ---------- signed notices and "Stop offering this release" (2026.11.14) ----------
// A notice is plain text: header lines, an empty line, then the text.  Each station shows it only when the signature
// checks out: news with the hub's news key (the station keeps the first one it hears), security with the owner's
// release key (signed offline with minisign, exactly like a release; see docs/RELEASING.md).
//   Notice: news | security
//   ID: n-20261108-3f9a1c         letters, numbers, dot, dash, underscore; up to 40
//   Channel: test | stable | all
//   Date: 2026-11-08
//   Title: one line
//   News-key: <base64>            security notices only: the stations' new news key (after "Make a new news key")
//
//   The text.
export const NOTICE_KINDS = ['news', 'security'];
export const NOTICE_CHANNELS = ['test', 'stable', 'rd', 'all'];
const MAX_NOTICE = 8 * 1024;          // the whole notice, as signed
const MAX_NOTICE_TEXT = 2000;         // the text of a news notice typed on the admin page
const NOTICES_SENT = 20;              // newest first, in each answer
const TAG_RE = /^(test|stable|rd)-\d{4}\.\d{1,2}\.\d{1,4}(?:\.\d{1,3})?$/;

export function parseNotice(text) {
  const s = String(text || '').replace(/^\ufeff/, '');      // a BOM (Windows Notepad) is part of what was signed, not of the header
  const gap = s.match(/\r?\n\r?\n/);
  if (!gap) return null;
  const h = {};
  for (const line of s.slice(0, gap.index).split('\n')) {
    const m = line.replace(/\r$/, '').match(/^([A-Za-z-]+):\s*(.*?)\s*$/);
    if (!m) return null;
    h[m[1].toLowerCase()] = m[2];
  }
  if (!NOTICE_KINDS.includes(h.notice) || !/^[A-Za-z0-9._-]{1,40}$/.test(h.id || '') || !NOTICE_CHANNELS.includes(h.channel) || !h.title) return null;
  return { kind: h.notice, id: h.id, channel: h.channel, title: h.title.slice(0, 200), date: h.date || '', newsKey: h['news-key'] || '',
    body: s.slice(gap.index + gap[0].length).trim() };
}

const toB64 = (buf) => btoa(String.fromCharCode(...new Uint8Array(buf)));
const fromB64 = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));

async function makeNewsKey() {
  const pair = await crypto.subtle.generateKey({ name: 'Ed25519' }, true, ['sign', 'verify']);
  return { pkcs8: toB64(await crypto.subtle.exportKey('pkcs8', pair.privateKey)), pub: toB64(await crypto.subtle.exportKey('raw', pair.publicKey)), made_at: now() };
}

// The hub's news key: made once, kept in hub_meta (never shown; only its public half leaves the hub).
export async function newsKey(env) {
  let v = await hubSetting(env, 'news_key');
  if (!v) {
    await env.DB.prepare("INSERT OR IGNORE INTO hub_meta (k, v) VALUES ('news_key', ?)").bind(JSON.stringify(await makeNewsKey())).run();
    v = await hubSetting(env, 'news_key');
  }
  return JSON.parse(v);
}

async function newsSign(key, text) {
  const k = await crypto.subtle.importKey('pkcs8', fromB64(key.pkcs8), { name: 'Ed25519' }, false, ['sign']);
  return toB64(await crypto.subtle.sign({ name: 'Ed25519' }, k, new TextEncoder().encode(text)));
}

// What every check-in, report and join answer carries: the notices for that channel, and the news key.
export async function noticeAnswer(env, channel) {
  // An R&D station also gets the Field Test notices (it runs newer code than Field Test).
  const ch = CHANNELS.includes(channel) ? channel : 'stable';
  const rows = (await env.DB.prepare("SELECT kind, text, sig FROM notices WHERE withdrawn_at IS NULL AND (channel = 'all' OR channel = ? OR channel = ?) ORDER BY id DESC LIMIT ?")
    .bind(ch, ch === 'rd' ? 'test' : ch, NOTICES_SENT).all().catch(() => ({ results: [] }))).results || [];
  return { news_key: (await newsKey(env)).pub, signed_notices: rows.map((r) => ({ kind: r.kind, text: r.text, sig: r.sig })) };
}

// A news notice typed on the admin page.  Returns '' or what is wrong.
async function makeNewsNotice(env, f, who) {
  const title = cleanText(f.get('title'), 120);
  const body = String(f.get('text') || '').replace(/\r\n?/g, '\n').replace(/[\u0000-\u0008\u000b-\u001f\u007f]/g, '').trim().slice(0, MAX_NOTICE_TEXT);
  const channel = NOTICE_CHANNELS.includes(f.get('channel')) ? f.get('channel') : 'all';
  if (!title || !body) return 'Give the notice a title and some text.';
  const t = now();
  const id = 'n-' + t.slice(0, 10).replace(/-/g, '') + '-' + randomToken(3);
  const text = ['Notice: news', `ID: ${id}`, `Channel: ${channel}`, `Date: ${t.slice(0, 10)}`, `Title: ${title}`, '', body, ''].join('\n');
  const sig = await newsSign(await newsKey(env), text);
  await env.DB.prepare('INSERT INTO notices (notice_id, kind, channel, title, text, sig, created_at, created_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?)')
    .bind(id, 'news', channel, title, text, sig, t, who).run();
  await log(env, who, 'notice-news', id);
  return '';
}

// A security notice and its .minisig, uploaded as two files (exactly the bytes that were signed).  The hub checks
// their form; each station checks the signature with the keys it trusts and shows nothing that fails.
async function uploadSecurityNotice(request, env, who) {
  if (Number(request.headers.get('content-length') || 0) > 4 * MAX_NOTICE) return 'Too big: a notice is at most 8 KB.';
  let fd;
  try { fd = await request.formData(); } catch { return 'Choose the two files: the notice and its .minisig.'; }
  const read = async (v) => {
    if (v && typeof v === 'object' && typeof v.arrayBuffer === 'function') return new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(await v.arrayBuffer());
    return typeof v === 'string' ? v : '';
  };
  let text, sig;
  try { text = await read(fd.get('notice')); sig = await read(fd.get('sig')); } catch { return 'The notice must be plain text (UTF-8).'; }
  if (!text || !sig) return 'Choose the two files: the notice and its .minisig.';
  if (text.length > MAX_NOTICE || sig.length > 2048) return 'Too big: a notice is at most 8 KB.';
  const n = parseNotice(text);
  if (!n || n.kind !== 'security') return 'That is not a security notice. Its first lines must be Notice: security, ID:, Channel:, Title: (and Date:), then an empty line and the text.';
  const lines = sig.split(/\r?\n/).filter((l) => l.trim());
  let raw = '';
  try { raw = atob(lines[1] || ''); } catch { raw = ''; }
  if (lines.length < 4 || !/^untrusted comment:/.test(lines[0]) || !/^trusted comment: /.test(lines[2]) || raw.length !== 74 || !/^E[Dd]/.test(raw)) {
    return 'That .minisig file does not look like a minisign signature (sign the notice with: minisign -S -s main.key -m notice.txt).';
  }
  if (n.newsKey) {
    let k = '';
    try { k = atob(n.newsKey); } catch { k = ''; }
    if (k.length !== 32) return 'The News-key line is not a news key (copy it from the admin page).';
  }
  const dup = await env.DB.prepare('SELECT id FROM notices WHERE notice_id = ?').bind(n.id).first();
  if (dup) return `A notice with the ID ${n.id} is there already: give the new one its own ID, and sign it again.`;
  await env.DB.prepare('INSERT INTO notices (notice_id, kind, channel, title, text, sig, created_at, created_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?)')
    .bind(n.id, 'security', n.channel, n.title, text, sig, now(), who).run();
  await log(env, who, 'notice-security', n.id);
  return '';
}

// A new news key (if the old one may have leaked).  Every news notice still handed out is signed again with it.
// Stations refuse it until a security notice carries its "News-key:" line.
async function newNewsKey(env, who) {
  const key = await makeNewsKey();
  await setHubSetting(env, 'news_key', JSON.stringify(key));
  const rows = (await env.DB.prepare("SELECT id, text FROM notices WHERE kind = 'news' AND withdrawn_at IS NULL").all()).results || [];
  for (const r of rows) await env.DB.prepare('UPDATE notices SET sig = ? WHERE id = ?').bind(await newsSign(key, r.text), r.id).run();
  await log(env, who, 'news-key-new', '');
  return key;
}

// Releases the owner stopped offering on a channel.
export async function stoppedTags(env, channel) {
  const rows = (await env.DB.prepare('SELECT tag FROM release_stops WHERE channel = ? AND resumed_at IS NULL').bind(channel).all()
    .catch(() => ({ results: [] }))).results || [];
  return new Set(rows.map((r) => r.tag));
}

// The release tags on a channel, newest first (for the admin page), or null when GitHub can't be asked.
async function channelTags(env, channel) {
  if (!env.GITHUB_TOKEN || !env.GITHUB_REPO) return null;
  try {
    const r = await fetch(`https://api.github.com/repos/${env.GITHUB_REPO}/git/matching-refs/tags/${channel}-`, {
      headers: { authorization: `Bearer ${env.GITHUB_TOKEN}`, accept: 'application/vnd.github+json', 'user-agent': 'emcomm-hub' } });
    if (!r.ok) return null;
    const refs = await r.json();
    const out = [];
    const skip = new Set();
    for (let i = 0; i < 8; i++) {
      const b = newestTag(refs, channel, skip);
      if (!b) break;
      out.push(b.tag);
      skip.add(b.tag);
    }
    return out;
  } catch { return null; }
}

// ---------- sign-up for a join code (2026.11.12) ----------
// A public page.  Someone asks for a join code; the owner approves it on the admin page (or the hub does at once,
// when approval is automatic); the code goes to them by email: one use, 24 hours, recorded with that email.
// Emails are plain text and short, and never carry an install link or a file: only the code.
export const AFFILIATIONS = ['ACS (Auxiliary Communications Service)', 'ARES', 'RACES', 'CERT', 'Amateur radio club',
  'Individual ham radio operator', 'Government agency or EOC', 'Relief organization (Red Cross, Salvation Army...)', 'Other'];
export const HAM_AFFILIATIONS = ['ACS (Auxiliary Communications Service)', 'ARES', 'RACES', 'Amateur radio club', 'Individual ham radio operator'];
export const US_STATES = ['Alabama', 'Alaska', 'Arizona', 'Arkansas', 'California', 'Colorado', 'Connecticut', 'Delaware',
  'District of Columbia', 'Florida', 'Georgia', 'Hawaii', 'Idaho', 'Illinois', 'Indiana', 'Iowa', 'Kansas', 'Kentucky',
  'Louisiana', 'Maine', 'Maryland', 'Massachusetts', 'Michigan', 'Minnesota', 'Mississippi', 'Missouri', 'Montana',
  'Nebraska', 'Nevada', 'New Hampshire', 'New Jersey', 'New Mexico', 'New York', 'North Carolina', 'North Dakota', 'Ohio',
  'Oklahoma', 'Oregon', 'Pennsylvania', 'Rhode Island', 'South Carolina', 'South Dakota', 'Tennessee', 'Texas', 'Utah',
  'Vermont', 'Virginia', 'Washington', 'West Virginia', 'Wisconsin', 'Wyoming', 'Puerto Rico', 'Guam',
  'US Virgin Islands', 'American Samoa', 'Northern Mariana Islands', 'Outside the US'];
const SIGNUP_CODE_HOURS = 24;
const SIGNUPS_PER_IP = 5;
const EMAIL_RE = /^[^\s@<>"'(),;:\\]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}$/;
// A call sign: letters and digits with at least one of each, 3 to 7 long, maybe with a /P or a country prefix.
const CALL_RE = /^([A-Z0-9]{1,4}\/)?(?=[A-Z0-9]*[0-9])(?=[A-Z0-9]*[A-Z])[A-Z0-9]{3,7}(\/[A-Z0-9]{1,4})?$/;
export const validEmail = (e) => typeof e === 'string' && e.length <= 120 && EMAIL_RE.test(e);
export const validCall = (c) => typeof c === 'string' && CALL_RE.test(c);

// The sign-up form, read and checked.  Returns {v: cleaned values, errors: [plain sentences]}.
export function checkSignup(f) {
  const get = (k, max) => cleanText(f.get(k), max);
  const v = {
    name: get('name', 80), email: get('email', 120).toLowerCase(), call: get('call', 20).toUpperCase().replace(/\s+/g, ''),
    affiliation: get('affiliation', 80), other: get('affiliation_other', 80), group: get('group', 100), state: get('state', 40),
    news: f.get('news') === 'yes', channel: CHANNELS.includes(f.get('channel')) ? f.get('channel') : 'stable',
  };
  const errors = [];
  if (!v.name) errors.push('Type your name.');
  if (!validEmail(v.email)) errors.push('Type an email address that works (the code is sent there).');
  if (!AFFILIATIONS.includes(v.affiliation)) errors.push('Choose an affiliation.');
  if (v.affiliation === 'Other' && !v.other) errors.push('You chose Other: say what kind of group in the box under it.');
  if (v.affiliation !== 'Other') v.other = '';
  if (HAM_AFFILIATIONS.includes(v.affiliation) && !v.call) errors.push('A call sign is needed for ' + v.affiliation + '.');
  if (v.call && !validCall(v.call)) errors.push('That call sign does not look right (letters and numbers, e.g. KJ6TTN).');
  if (!US_STATES.includes(v.state)) errors.push('Choose your state (or Outside the US).');
  return { v, errors };
}

// 2026.11.14.2: under a station on the admin page: "Earlier owners" (moved here) and "Earlier contact details" (changed
// on the station's own Hub card).
function earlierLines(rows) {
  const one = (e) => esc([e.name, e.email, e.call_sign].filter(Boolean).join(', ')) + ` <span class="muted">(until ${esc(String(e.ended_at || '').slice(0, 10))})</span>`;
  const owners = rows.filter((e) => e.ended_by === 'moved');
  const changed = rows.filter((e) => e.ended_by !== 'moved');
  return (owners.length ? `<br><span class="muted">Earlier owners:</span> ${owners.slice(0, 10).map(one).join('; ')}` : '')
    + (changed.length ? `<br><span class="muted">Earlier contact details:</span> ${changed.slice(0, 10).map(one).join('; ')}` : '');
}

function affiliationText(s) {
  return s.affiliation === 'Other' && s.affiliation_other ? 'Other: ' + s.affiliation_other : s.affiliation || '';
}

// A contact sent by a station (typed on its Hub card): the same fields, cleaned; nothing refused, bad parts left out.
function cleanContact(c) {
  const call = cleanText(c.call, 20).toUpperCase().replace(/\s+/g, '');
  const email = cleanText(c.email, 120).toLowerCase();
  return { name: cleanText(c.name, 80), email: validEmail(email) ? email : '', call: validCall(call) ? call : '',
    affiliation: cleanText(c.affiliation, 120), group: cleanText(c.group, 100), state: cleanText(c.state, 40), news: c.news === true };
}

function contactStatement(env, stationId, c, source, t) {
  return env.DB.prepare(`INSERT INTO station_contacts (station_id, name, email, call_sign, affiliation, grp, state, news, source, updated_at)
      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
      ON CONFLICT (station_id) DO UPDATE SET name = excluded.name, email = excluded.email, call_sign = excluded.call_sign,
        affiliation = excluded.affiliation, grp = excluded.grp, state = excluded.state, news = excluded.news, source = excluded.source,
        updated_at = excluded.updated_at`)
    .bind(stationId, c.name || '', c.email || '', c.call || '', c.affiliation || '', c.group || '', c.state || '', c.news ? 1 : 0, source, t);
}

// 2026.11.14.2: before a station's contact is replaced, the old one goes to station_contact_history (when the name,
// email or call sign differs, or always for a move).  The old email stays there, so a sign-up's record is not lost.
function keepOldContact(env, stationId, c, t, endedBy, movedBy) {
  return env.DB.prepare(`INSERT INTO station_contact_history (station_id, name, email, call_sign, affiliation, grp, state, news, source,
      started_at, ended_at, ended_by, moved_by)
    SELECT station_id, name, email, call_sign, affiliation, grp, state, news, source, updated_at, ?, ?, ? FROM station_contacts
    WHERE station_id = ? AND (name <> '' OR email <> '' OR call_sign <> '')
      AND (? = 'moved' OR IFNULL(name, '') <> ? OR IFNULL(email, '') <> ? OR IFNULL(call_sign, '') <> ?)`)
    .bind(t, endedBy, movedBy || null, stationId, endedBy, c.name || '', c.email || '', c.call || '');
}

// Replaces a station's contact, keeping the old one.  Without migrations/0010 (no history table) it still saves it.
async function saveContact(env, stationId, c, source, t, endedBy, movedBy) {
  try {
    await env.DB.batch([keepOldContact(env, stationId, c, t, endedBy, movedBy), contactStatement(env, stationId, c, source, t)]);
  } catch (e) {
    if (!/station_contact_history/.test(String(e && e.message))) throw e;
    console.error('contact history not kept (run migrations/0010_contact_history.sql)', e);
    await contactStatement(env, stationId, c, source, t).run();
  }
}

async function hubSetting(env, k) {
  const r = await env.DB.prepare('SELECT v FROM hub_meta WHERE k = ?').bind(k).first().catch(() => null);
  return r ? r.v : null;
}
const setHubSetting = (env, k, v) => env.DB.prepare('INSERT INTO hub_meta (k, v) VALUES (?, ?) ON CONFLICT (k) DO UPDATE SET v = excluded.v').bind(k, v).run();

// "manual" (the owner approves each one) unless the admin page or the APPROVAL setting says "auto".
export async function approvalMode(env) {
  const set = await hubSetting(env, 'approval');
  const v = set || String(env.APPROVAL || '').trim().toLowerCase();
  return v === 'auto' || v === 'automatic' ? 'auto' : 'manual';
}

// Signed links (delete my details, stop news).  The secret is made once and kept in the hub's own table.
async function linkSecret(env) {
  let s = await hubSetting(env, 'link_secret');
  if (!s) {
    await env.DB.prepare("INSERT OR IGNORE INTO hub_meta (k, v) VALUES ('link_secret', ?)").bind(randomToken(32)).run();
    s = await hubSetting(env, 'link_secret');
  }
  return s;
}
async function hmacHex(secret, text) {
  const key = await crypto.subtle.importKey('raw', new TextEncoder().encode(secret), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']);
  const sig = await crypto.subtle.sign('HMAC', key, new TextEncoder().encode(text));
  return [...new Uint8Array(sig)].map((b) => b.toString(16).padStart(2, '0')).join('').slice(0, 32);
}
export async function linkToken(env, kind, id, email) {
  return `${kind}.${id}.${await hmacHex(await linkSecret(env), `${kind}:${id}:${email}`)}`;
}
// Returns the sign-up row the token is for, or null.
async function fromToken(env, kind, token) {
  const m = String(token || '').match(/^([a-z])\.(\d{1,12})\.([0-9a-f]{32})$/);
  if (!m || m[1] !== kind) return null;
  const row = await env.DB.prepare('SELECT * FROM signups WHERE id = ?').bind(Number(m[2])).first();
  if (!row) return null;
  return sameText(await hmacHex(await linkSecret(env), `${kind}:${row.id}:${row.email}`), m[3]) ? row : null;
}

// ---- email ----
// Settings: MAIL_API_KEY (secret), MAIL_FROM (the sending address), MAIL_REPLY_TO (where replies go; falls back to
// MAIL_TO_OWNER), MAIL_TO_OWNER (the owner's notices).  No address is written here: only these setting names.
// One small function per mail service; MAIL_SERVICE picks one (default resend).  Each returns {ok, error}.
const replyTo = (env) => cleanText(env.MAIL_REPLY_TO, 120) || cleanText(env.MAIL_TO_OWNER, 120);
const MAILERS = {
  async resend(env, m) {
    const r = await fetch('https://api.resend.com/emails', { method: 'POST',
      headers: { authorization: `Bearer ${env.MAIL_API_KEY}`, 'content-type': 'application/json' },
      body: JSON.stringify({ from: env.MAIL_FROM, to: [m.to], subject: m.subject, text: m.text, ...(replyTo(env) ? { reply_to: replyTo(env) } : {}) }) });
    if (r.ok) return { ok: true };
    let why = '';
    try { why = cleanText((await r.json()).message, 200); } catch { /* no reason given */ }
    return { ok: false, error: `mail service said ${r.status}${why ? ': ' + why : ''}` };
  },
};

// Sends an email, or (no mail service yet, or it failed) keeps it in the Outbox for the owner to copy.
// Never throws: a sign-up must not fail because of email.  Returns true when it went out.
export async function sendMail(env, m) {
  const t = now();
  const mailer = MAILERS[String(env.MAIL_SERVICE || 'resend').toLowerCase()];
  let res = { ok: false, error: '' };
  if (env.MAIL_API_KEY && env.MAIL_FROM && mailer && m.to) {
    try { res = await mailer(env, m); } catch { res = { ok: false, error: 'mail service did not answer' }; }
  }
  try {
    await env.DB.prepare('INSERT INTO outbox (created_at, to_addr, subject, body, kind, sent_at, error) VALUES (?, ?, ?, ?, ?, ?, ?)')
      .bind(t, m.to || '(no address set)', m.subject, res.ok ? '' : m.text, m.kind || '', res.ok ? t : null, res.error || '').run();
  } catch (e) { console.error('outbox not saved', e); }
  return res.ok;
}

const ownerAddress = (env) => cleanText(env.MAIL_TO_OWNER, 120) || String(env.ADMIN_EMAILS || '').split(',')[0].trim();

async function linksFooter(env, origin, su) {
  const lines = ['', 'Delete my details: ' + origin + '/signup/delete?t=' + await linkToken(env, 'd', su.id, su.email)];
  if (su.news) lines.push('Stop news emails: ' + origin + '/signup/news-off?t=' + await linkToken(env, 'u', su.id, su.email));
  lines.push('Security notices go to everyone who runs a station.', '', '-- the project team');
  return lines.join('\n');
}

// Approve one waiting request: a join code like the admin's "Make a code" (same table), but one use, 24 hours,
// recorded with the email, and sent to that email.  Returns the code, or '' when the request was not waiting.
async function approveSignup(env, id, who, origin) {
  const su = await env.DB.prepare("SELECT * FROM signups WHERE id = ? AND status = 'waiting'").bind(id).first();
  if (!su) return '';
  const code = newCode();
  const hash = await sha256hex(normCode(code));
  const t = now();
  const exp = new Date(Date.now() + SIGNUP_CODE_HOURS * 3600 * 1000).toISOString().replace(/\.\d{3}Z$/, 'Z');
  const r = await env.DB.prepare("UPDATE signups SET status = 'approved', decided_at = ?, decided_by = ?, code_hash = ? WHERE id = ? AND status = 'waiting'")
    .bind(t, who, hash, id).run();
  if (!r.meta || r.meta.changes !== 1) return '';
  await env.DB.prepare('INSERT INTO enroll_codes (code_hash, label, created_at, expires_at, email, channel, signup_id) VALUES (?, ?, ?, ?, ?, ?, ?)')
    .bind(hash, cleanText('sign-up: ' + su.name + (su.call_sign ? ' ' + su.call_sign : ''), 60), t, exp, su.email, su.channel || 'stable', su.id).run();
  await log(env, who, 'signup-approve', String(id));
  const text = [`Hello ${su.name},`, '', `Your join code: ${code}`, '',
    'Type it where the install asks for a join code.', `It works once, within ${SIGNUP_CODE_HOURS} hours (${chanName(su.channel)} updates).`,
    '', 'If you did not ask for this, you can ignore this email.', await linksFooter(env, origin, su)].join('\n');
  await sendMail(env, { to: su.email, subject: 'Your join code', text, kind: 'code' });
  return code;
}

async function turnstileOk(env, request, token) {
  if (!env.TURNSTILE_SECRET) return true;                       // not set up yet: skipped (tests, first deploys)
  if (!token) return false;
  try {
    const body = new URLSearchParams({ secret: env.TURNSTILE_SECRET, response: String(token).slice(0, 2048) });
    const ip = request.headers.get('cf-connecting-ip');
    if (ip) body.set('remoteip', ip);
    const r = await fetch('https://challenges.cloudflare.com/turnstile/v0/siteverify', { method: 'POST', body });
    const d = await r.json();
    return !!(d && d.success);
  } catch { return false; }
}

// 2026.11.14.4: the sign-up page's one small script (greys out "If Other" unless Other is chosen).  It runs only with the
// page's nonce, a fresh one for every page; without it (or with scripts off) the box simply stays open.
const OTHER_SCRIPT = "(function(){var a=document.getElementById('affiliation'),o=document.getElementById('affiliation_other');"
  + "if(!a||!o)return;function s(){var on=a.value==='Other';o.disabled=!on;o.required=on;}a.addEventListener('change',s);s();})();";
export function signupCsp(nonce, turnstile) {
  const scripts = "script-src 'nonce-" + nonce + "'" + (turnstile ? ' https://challenges.cloudflare.com' : '');
  return "default-src 'none'; style-src 'unsafe-inline'; " + scripts + '; '
    + (turnstile ? 'frame-src https://challenges.cloudflare.com; ' : '') + "form-action 'self'; frame-ancestors 'none'";
}
const newNonce = () => btoa(String.fromCharCode(...crypto.getRandomValues(new Uint8Array(16))));

function signupForm(env, v = {}, errors = []) {
  const sel = (list, cur, empty) => `<option value="">${esc(empty)}</option>` + list.map((x) => `<option${x === cur ? ' selected' : ''}>${esc(x)}</option>`).join('');
  const ts = !!(env.TURNSTILE_SITE_KEY && env.TURNSTILE_SECRET);
  const nonce = newNonce();
  const errs = errors.length ? `<section class="bad"><b>Please fix:</b><ul>${errors.map((e) => `<li>${esc(e)}</li>`).join('')}</ul></section>` : '';
  return page('Ask for a join code', `<h1>Ask for a join code</h1>
<p class="muted"><b>You don't need a code to install or update Stable or Field Test.</b> Ask for one if you want R&amp;D, or if you want the project team to know your station by name so it can help you. Fill this in and the code comes to you by email.</p>
${errs}
<section><form method="post" action="/signup" class="form">
<label for="name">Your name</label><input type="text" id="name" name="name" maxlength="80" required autocomplete="name" value="${esc(v.name)}">
<label for="email">Email</label><input type="email" id="email" name="email" maxlength="120" required autocomplete="email" value="${esc(v.email)}">
<label for="affiliation">Affiliation</label><select id="affiliation" name="affiliation" required>${sel(AFFILIATIONS, v.affiliation, 'Choose one')}</select>
<label for="affiliation_other">If Other: what kind of group? <span class="muted">(only when Affiliation is Other)</span></label><input type="text" id="affiliation_other" name="affiliation_other" maxlength="80" value="${esc(v.other)}">
<label for="group">Name of your group or agency <span class="muted">(optional)</span></label><input type="text" id="group" name="group" maxlength="100" aria-describedby="group_hint" value="${esc(v.group)}">
<span class="muted hint" id="group_hint">For example: Simi Valley ACS, Ventura County ARES</span>
<label for="call">Call sign <span class="muted">(needed for ACS, ARES, RACES, radio clubs and ham operators)</span></label><input type="text" id="call" name="call" maxlength="20" autocapitalize="characters" value="${esc(v.call)}">
<label for="state">State</label><select id="state" name="state" required>${sel(US_STATES, v.state, 'Choose one')}</select>
<label>Updates</label>
<span class="pick"><input type="radio" id="chs" name="channel" value="stable"${v.channel === 'test' || v.channel === 'rd' ? '' : ' checked'}> <label for="chs" class="plain">Stable (recommended)</label></span>
<span class="pick"><input type="radio" id="cht" name="channel" value="test"${v.channel === 'test' ? ' checked' : ''}> <label for="cht" class="plain">Field Test (the next release, before Stable: to help test it in real use)</label></span>
<span class="pick"><input type="radio" id="chr" name="channel" value="rd"${v.channel === 'rd' ? ' checked' : ''}> <label for="chr" class="plain">R&amp;D (new ideas, for testing only: parts may be broken or removed. <b>Never for a real event</b>)</label></span>
<span class="pick"><input type="checkbox" id="news" name="news" value="yes"${v.news ? ' checked' : ''}> <label for="news" class="plain">Send me project news</label></span>
<p class="muted">Security notices go to everyone who runs a station. We never share your details. Every email has a link to delete them.</p>
${ts ? `<div class="cf-turnstile" data-sitekey="${esc(env.TURNSTILE_SITE_KEY)}"></div><script src="https://challenges.cloudflare.com/turnstile/v0/api.js" async defer></script>` : ''}
<p><button>Ask for a code</button></p>
</form></section>
<script nonce="${nonce}">${OTHER_SCRIPT}</script>`, signupCsp(nonce, ts), errors.length ? 400 : 200);
}

const signupDone = (title, text, status = 200) => page(title, `<h1>${esc(title)}</h1><section><p>${text}</p></section>`, undefined, status);

async function signup(request, env, url) {
  if (request.method === 'GET') {
    // 2026.11.14: a station made from another links here with its parent's affiliation and group as the starting choice.
    const q = url.searchParams;
    const aff = cleanText(q.get('affiliation'), 120);
    const v = { group: cleanText(q.get('group'), 100) };
    if (AFFILIATIONS.includes(aff)) v.affiliation = aff;
    else if (/^Other: /.test(aff)) { v.affiliation = 'Other'; v.other = aff.slice(7, 87); }
    return signupForm(env, v);
  }
  const f = await formData(request);
  if (!f) return signupDone('Too big', 'That was too much to send.', 413);
  const { v, errors } = checkSignup(f);
  if (errors.length) return signupForm(env, v, errors);
  if (!(await turnstileOk(env, request, f.get('cf-turnstile-response')))) {
    return signupForm(env, v, ['The check that you are a person did not pass. Please try again.']);
  }
  const t = now();
  const ipHash = await sha256hex('signup:' + (request.headers.get('cf-connecting-ip') || 'unknown') + ':' + dayOf(t));
  const seen = await env.DB.prepare('SELECT n FROM signup_ips WHERE day = ? AND ip_hash = ?').bind(dayOf(t), ipHash).first();
  if (seen && seen.n >= SIGNUPS_PER_IP) return signupDone('Too many requests', 'Too many requests from this address today. Please try again tomorrow.', 429);
  // One request at a time per email: one waiting, or a code sent that is still unused and in date.
  const pending = await env.DB.prepare(`SELECT s.id FROM signups s LEFT JOIN enroll_codes c ON c.code_hash = s.code_hash
      WHERE s.email = ? AND (s.status = 'waiting' OR (s.status = 'approved' AND c.used_at IS NULL AND c.expires_at > ?)) LIMIT 1`).bind(v.email, t).first();
  if (pending) return signupDone('Already asked', `We already have a request from ${esc(v.email)}. Its code comes by email; please wait for it.`, 409);
  const ins = await env.DB.prepare(`INSERT INTO signups (created_at, name, email, call_sign, affiliation, affiliation_other, grp, state, news, channel, ip_hash, status)
      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'waiting') RETURNING id`)
    .bind(t, v.name, v.email, v.call, v.affiliation, v.other, v.group, v.state, v.news ? 1 : 0, v.channel, ipHash).first();
  await env.DB.prepare('INSERT INTO signup_ips (day, ip_hash, n) VALUES (?, ?, 1) ON CONFLICT (day, ip_hash) DO UPDATE SET n = n + 1').bind(dayOf(t), ipHash).run();
  if (await approvalMode(env) === 'auto') {
    await approveSignup(env, ins.id, 'automatic', url.origin);
    return signupDone('Check your email', `Your join code is on its way to ${esc(v.email)}. It works once, within ${SIGNUP_CODE_HOURS} hours: type it where the install asks for a join code. If it is not in your inbox, look in your junk or spam folder (the email comes from noreply@mail.hamradiocomms.org).`);
  }
  const s = { ...v, affiliation_other: v.other };
  await sendMail(env, { to: ownerAddress(env), subject: 'Sign-up waiting: ' + v.name + (v.call ? ' ' + v.call : ''), kind: 'owner-notice',
    text: ['A new sign-up is waiting for you on the project hub.', '', `Name: ${v.name}`, `Email: ${v.email}`, `Call sign: ${v.call || '-'}`,
      `Affiliation: ${affiliationText(s)}`, `Group: ${v.group || '-'}`, `State: ${v.state}`, `News: ${v.news ? 'yes' : 'no'}; updates: ${v.channel}`,
      '', 'Approve or decline it on the admin page: ' + url.origin + '/admin'].join('\n') });
  return signupDone('Thank you', `Your request is waiting for approval. When it is approved, the join code is emailed to ${esc(v.email)}. If it is not in your inbox, look in your junk or spam folder (the email comes from noreply@mail.hamradiocomms.org).`);
}

// ---------- a copied card asks for its own join code (2026.11.14.1) ----------
// A station the hub told it is a copy (install_renew: it made its own serial, "copied card") asks from its own Manager.
// It is an ordinary sign-up (waits for approval, or automatic; the code is emailed to the address typed in, one use,
// 24 hours, bound to that email), tied to the copy's own serial.  Sent at once (POST /api/v1/signup-request) or, with no
// internet then, with the next check-in or report (signup_request:{...}).  The answer says where it is:
// signup_request:{ref, state}: waiting / approved (code emailed) / joined / declined / already (another request for
// that email is open) / refused (errors:[...]) / gone (details deleted).  A check-in may send signup_check:{ref} to ask.
const COPY_SIGNUPS_PER_DAY = 3;          // requests one copy's serial may make in 24 hours
// 25 Dec 2026: and one internet address, over every serial (serials are free to make), counted with the sign-up page's own.
const COPY_SIGNUPS_PER_IP = 10;
const REF_RE = /^[A-Za-z0-9_-]{4,40}$/;

async function copySignupState(env, installId, ref) {
  const row = await env.DB.prepare(`SELECT c.signup_id, s.status, s.station_id FROM copy_signups c LEFT JOIN signups s ON s.id = c.signup_id
      WHERE c.install_id = ? AND c.ref = ?`).bind(installId, ref).first().catch(() => null);
  if (!row) return null;
  if (!row.status) return { ref, state: 'gone' };
  if (row.status === 'approved') return { ref, state: row.station_id ? 'joined' : 'approved' };
  return { ref, state: row.status === 'declined' ? 'declined' : 'waiting' };
}

export async function copySignup(env, installId, b, who, t, origin, ip = '') {
  if (!INST_RE.test(installId || '') || !b || typeof b !== 'object' || Array.isArray(b)) return { state: 'refused', errors: ['No serial.'] };
  const ref = cleanText(b.ref, 40);
  if (!REF_RE.test(ref)) return { state: 'refused', errors: ['No request number.'] };
  const known = await copySignupState(env, installId, ref);
  if (known) return known;
  const recent = await env.DB.prepare('SELECT COUNT(*) AS n FROM copy_signups WHERE install_id = ? AND created_at >= ?').bind(installId, isoAgo(DAY_MS)).first();
  if (recent && recent.n >= COPY_SIGNUPS_PER_DAY) return { ref, state: 'refused', errors: ['Too many requests from this station today. Please try again tomorrow.'] };
  const fields = { name: b.name, email: b.email, call: b.call, affiliation: b.affiliation, affiliation_other: b.affiliation_other,
    group: b.group, state: b.state, news: b.news === true ? 'yes' : '', channel: b.channel };
  const { v, errors } = checkSignup({ get: (k) => (typeof fields[k] === 'string' ? fields[k] : '') });
  if (errors.length) return { ref, state: 'refused', errors };
  const pending = await env.DB.prepare(`SELECT s.id FROM signups s LEFT JOIN enroll_codes c ON c.code_hash = s.code_hash
      WHERE s.email = ? AND (s.status = 'waiting' OR (s.status = 'approved' AND c.used_at IS NULL AND c.expires_at > ?)) LIMIT 1`).bind(v.email, t).first();
  if (pending) return { ref, state: 'already' };
  const day = dayOf(t);
  const ipHash = await sha256hex('signup:' + (ip || 'unknown') + ':' + day);
  const seen = await env.DB.prepare('SELECT n FROM signup_ips WHERE day = ? AND ip_hash = ?').bind(day, ipHash).first();
  if (seen && seen.n >= COPY_SIGNUPS_PER_IP) return { ref, state: 'refused', errors: ['Too many requests from this address today. Please try again tomorrow.'] };
  await env.DB.prepare('INSERT INTO signup_ips (day, ip_hash, n) VALUES (?, ?, 1) ON CONFLICT (day, ip_hash) DO UPDATE SET n = n + 1').bind(day, ipHash).run();
  const parent = INST_RE.test(b.parent || '') && b.parent !== installId ? b.parent : '';
  const ins = await env.DB.prepare(`INSERT INTO signups (created_at, name, email, call_sign, affiliation, affiliation_other, grp, state, news, channel, ip_hash, status)
      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'waiting') RETURNING id`)
    .bind(t, v.name, v.email, v.call, v.affiliation, v.other, v.group, v.state, v.news ? 1 : 0, v.channel, 'copy:' + installId).first();
  await env.DB.prepare('INSERT INTO copy_signups (signup_id, ref, install_id, parent_id, from_station, created_at) VALUES (?, ?, ?, ?, ?, ?)')
    .bind(ins.id, ref, installId, parent, who.station_id || '', t).run();
  if (await approvalMode(env) === 'auto') {
    await approveSignup(env, ins.id, 'automatic', origin);
    return { ref, state: 'approved' };
  }
  const s = { ...v, affiliation_other: v.other };
  const was = who.name ? `${who.name} (${parent || 'serial not known'})` : parent || 'a station (serial not known)';
  await sendMail(env, { to: ownerAddress(env), subject: 'Sign-up waiting (copied card): ' + v.name + (v.call ? ' ' + v.call : ''), kind: 'owner-notice',
    text: ['A copied station asked for its own join code from its Manager. It is waiting for you on the project hub.', '',
      `It is a copy of: ${was}`, `Its own serial: ${installId}`, '', `Name: ${v.name}`, `Email: ${v.email}`, `Call sign: ${v.call || '-'}`,
      `Affiliation: ${affiliationText(s)}`, `Group: ${v.group || '-'}`, `State: ${v.state}`, `News: ${v.news ? 'yes' : 'no'}; updates: ${v.channel}`,
      '', 'Approve or decline it on the admin page: ' + origin + '/admin'].join('\n') });
  return { ref, state: 'waiting' };
}

// What a check-in or report adds to its answer for a copy's sign-up request.
async function copySignupAnswer(env, installId, b, who, t, origin, ip) {
  if (b.signup_request && typeof b.signup_request === 'object') {
    const sr = b.signup_request;
    if (sr.install_id && sr.install_id !== installId) return { signup_request: { ref: cleanText(sr.ref, 40), state: 'refused', errors: ['That is not this station\'s serial.'] } };
    return { signup_request: await copySignup(env, installId, sr, who, t, origin, ip) };
  }
  if (b.signup_check && typeof b.signup_check === 'object') {
    const ref = cleanText(b.signup_check.ref, 40);
    const st = REF_RE.test(ref) ? await copySignupState(env, installId, ref) : null;
    return st ? { signup_request: st } : {};
  }
  return {};
}

// POST /api/v1/signup-request: a station key (the copy still shares its parent's) or the copy's own installation key.
async function signupRequest(request, env, url) {
  const r = await readJson(request);
  if (r.tooBig) return problem(413, 'too big');
  if (r.bad) return problem(400, 'send JSON');
  const b = r.body;
  const t = now();
  const h = request.headers.get('authorization') || '';
  let who = null;
  let installId = cleanText(b.install_id, 20);
  const im = h.match(/^Install (in_[0-9a-f]{16}):([0-9a-f]{64})$/);
  if (im) {
    const row = await env.DB.prepare('SELECT key_hash FROM installs WHERE id = ?').bind(im[1]).first();
    if (!row || !row.key_hash || !sameText(await sha256hex(im[2]), row.key_hash)) return problem(401, 'installation key not valid');
    if (installId && installId !== im[1]) return problem(403, 'that is not this station\'s serial');
    installId = im[1];
    who = { station_id: '', name: '' };
  } else {
    const st = await stationFrom(request, env);
    if (!st) return problem(401, 'station key not valid');
    who = { station_id: st.id, name: st.name };
  }
  if (!INST_RE.test(installId)) return problem(400, 'need the station serial (install_id)');
  const ans = await copySignup(env, installId, b, who, t, url.origin, request.headers.get('cf-connecting-ip'));
  if (ans.state === 'refused') return json({ ok: false, error: (ans.errors || []).join(' ') || 'not taken', signup_request: ans }, 400);
  return json({ ok: true, signup_request: ans });
}

// Delete my details / stop news: the link from an email.  GET asks (mail programs open links by themselves), POST does it.
async function signupLink(request, env, url, kind) {
  const tok = request.method === 'POST' ? ((await formData(request)) || new URLSearchParams()).get('t') : url.searchParams.get('t');
  const su = await fromToken(env, kind === 'delete' ? 'd' : 'u', tok);
  const what = kind === 'delete' ? 'Delete my details' : 'Stop news emails';
  if (!su) return signupDone(what, 'That link is not valid any more (the details may already be deleted).', 404);
  if (request.method !== 'POST') {
    const say = kind === 'delete'
      ? 'This removes your name, email, call sign, affiliation, group and state from the project hub. A station that already joined keeps working.'
      : 'You will get no more project news. Security notices still go to everyone who runs a station.';
    return page(what, `<h1>${esc(what)}</h1><section><p>${esc(say)}</p><form method="post" action="/signup/${kind === 'delete' ? 'delete' : 'news-off'}"><input type="hidden" name="t" value="${esc(tok)}"><button>${esc(what)}</button></form></section>`);
  }
  if (kind === 'delete') {
    await env.DB.batch([
      env.DB.prepare('DELETE FROM outbox WHERE to_addr = ? OR instr(body, ?) > 0').bind(su.email, su.email),
      env.DB.prepare('DELETE FROM station_contacts WHERE email = ?').bind(su.email),
      env.DB.prepare('UPDATE enroll_codes SET email = NULL, label = ? WHERE email = ?').bind('sign-up (details deleted)', su.email),
      env.DB.prepare('DELETE FROM signups WHERE email = ?').bind(su.email),
    ]);
    await env.DB.prepare('DELETE FROM station_contact_history WHERE email = ?').bind(su.email).run()   // 2026.11.14.2
      .catch((e) => console.error('earlier contacts not cleared (run migrations/0010_contact_history.sql)', e));
    await log(env, 'signup', 'details deleted', String(su.id));
    return signupDone('Deleted', 'Your details are deleted from the project hub.');
  }
  await env.DB.batch([
    env.DB.prepare('UPDATE signups SET news = 0, unsubscribed_at = ? WHERE email = ?').bind(now(), su.email),
    env.DB.prepare('UPDATE station_contacts SET news = 0 WHERE email = ?').bind(su.email),
  ]);
  return signupDone('Done', 'No more news emails. Security notices still come.');
}

// ---------- alerts to the owner, Get help, daily work (2026.11.13) ----------
const isoAgo = (ms) => new Date(Date.now() - ms).toISOString().replace(/\.\d{3}Z$/, 'Z');
const DAY_MS = 86400 * 1000;
const shortHash = async (s) => (await sha256hex(String(s))).slice(0, 16);

// Opens an alert unless the same problem (key) is already open.  Returns the new alert's id, or 0 when it was open
// already (then only its last time is moved on): that is what keeps it to one email per problem.
export async function raiseAlert(env, a, t = now()) {
  const open = await env.DB.prepare('SELECT id FROM alerts WHERE key = ? AND cleared_at IS NULL ORDER BY id DESC LIMIT 1').bind(a.key).first();
  if (open) {
    await env.DB.prepare('UPDATE alerts SET last_at = ? WHERE id = ?').bind(t, open.id).run();
    return 0;
  }
  const r = await env.DB.prepare('INSERT INTO alerts (key, kind, station_id, title, detail, opened_at, last_at) VALUES (?, ?, ?, ?, ?, ?, ?) RETURNING id')
    .bind(a.key, a.kind, a.station_id || null, cleanText(a.title, 200), String(a.detail || '').slice(0, 4000), t, t).first();
  return r ? r.id : 0;
}

// One email to the owner about the alerts just opened.  Through sendMail: without a mail key it waits in the Outbox.
async function alertEmail(env, ids, subject, lines) {
  if (!ids.length) return;
  await sendMail(env, { to: ownerAddress(env), subject: cleanText(subject, 200), kind: 'alert', text: lines.join('\n') });
  const t = now();
  await env.DB.batch(ids.map((id) => env.DB.prepare('UPDATE alerts SET emailed_at = ? WHERE id = ?').bind(t, id)));
}

async function contactOfStation(env, id) {
  return env.DB.prepare('SELECT * FROM station_contacts WHERE station_id = ?').bind(id).first().catch(() => null);
}

function stationLines(st, ct) {
  const where = [st.site, st.place].filter(Boolean).join(', ');
  return [`Station: ${st.name} (${st.id})`, `Kind: ${st.kind || '-'}; version ${st.version || '-'} (${st.channel || 'stable'})`,
    ...(where ? [`Site: ${where}`] : []), ...(st.call_sign ? [`Call sign: ${st.call_sign}`] : []),
    ct && (ct.name || ct.email) ? `Contact: ${[ct.name, ct.email, ct.call_sign].filter(Boolean).join(', ')}` : 'Contact: none yet',
    ...(ct && ct.affiliation ? [`Affiliation: ${[ct.affiliation, ct.grp, ct.state].filter(Boolean).join(', ')}`] : [])];
}

// After a joined station's check-in: turned red (a FAIL now, none in the check-in before), and new errors.
// A problem that is still open is not emailed again; one that is no longer reported is cleared.
export async function checkinAlerts(env, st, health, errList, version, t, origin) {
  let prev = {};
  try { prev = JSON.parse(st.health || '{}') || {}; } catch { /* first one */ }
  const reds = errList.filter((e) => e.level !== 'yellow');
  const opened = [];
  const fresh = { ...st, version: version || st.version };
  let turnedRed = false;
  if (health.fail > 0) {
    if (!(prev.fail > 0)) {
      const id = await raiseAlert(env, { key: 'red:' + st.id, kind: 'red', station_id: st.id, title: `${st.name} turned red (${health.fail} FAIL)`,
        detail: reds.map((e) => `${e.area}: ${e.short}`).join('\n') }, t);
      if (id) { opened.push(id); turnedRed = true; }
    } else {
      // 2026.11.14.1: still red: its "last reported" time moves on (shown under "seen, still happening").
      await env.DB.prepare('UPDATE alerts SET last_at = ? WHERE key = ? AND cleared_at IS NULL').bind(t, 'red:' + st.id).run();
    }
  } else {
    await env.DB.prepare('UPDATE alerts SET cleared_at = ? WHERE key = ? AND cleared_at IS NULL').bind(t, 'red:' + st.id).run();
  }
  const keys = new Map();
  for (const e of reds) keys.set('error:' + st.id + ':' + await shortHash(e.sig), e);
  const open = (await env.DB.prepare("SELECT id, key FROM alerts WHERE station_id = ? AND kind = 'error' AND cleared_at IS NULL").bind(st.id).all()).results || [];
  const gone = open.filter((a) => !keys.has(a.key));
  if (gone.length) await env.DB.batch(gone.map((a) => env.DB.prepare('UPDATE alerts SET cleared_at = ? WHERE id = ?').bind(t, a.id)));
  const newErrors = [];
  for (const [key, e] of keys) {
    const id = await raiseAlert(env, { key, kind: 'error', station_id: st.id, title: `${st.name}: ${e.area ? e.area + ': ' : ''}${e.short}`, detail: e.text }, t);
    if (id) { opened.push(id); newErrors.push(e); }
  }
  if (opened.length) {
    const subject = turnedRed ? `${st.name} turned red (${health.fail} FAIL)`
      : newErrors.length === 1 ? `New problem on ${st.name}` : `${newErrors.length} new problems on ${st.name}`;
    const ct = await contactOfStation(env, st.id);
    const list = (turnedRed ? reds : newErrors).map((e) => `- ${e.area ? e.area + ': ' : ''}${e.text}`);
    await alertEmail(env, opened, subject, [turnedRed ? `${st.name} has turned red: ${health.fail} FAIL, ${health.warn} WARN in its check-in (none failing in the one before).`
      : 'A station reported a new problem.', '', ...stationLines(fresh, ct), '', 'Problems:', ...(list.length ? list : ['- (no details sent)']), '',
    'You will not get another email about these while they last. Open the admin page: ' + origin + '/admin']);
  }
  await badReleaseCheck(env, errList, version, t, origin);
}

// The first time the hub saw a version (check-ins, daily totals, error reports).  '' when never.
async function firstSeen(env, version) {
  const q = (sql) => env.DB.prepare(sql).bind(version).first().then((r) => (r && r.m) || '').catch(() => '');
  const all = [await q('SELECT MIN(at) AS m FROM checkins WHERE version = ?'), await q('SELECT MIN(day) AS m FROM daily_totals WHERE version = ?'),
    await q('SELECT MIN(received_at) AS m FROM error_reports WHERE version = ?')].filter(Boolean);
  return all.length ? all.sort()[0] : '';
}

// "Possible bad release": the same error on BAD_RELEASE_STATIONS or more stations (named or not) within 24 hours,
// on a version the hub first saw in the last NEW_RELEASE_DAYS days.  One email per version and error.
export async function badReleaseCheck(env, errList, version, t, origin) {
  const reds = errList.filter((e) => e.level !== 'yellow');
  if (!version || !reds.length) return;
  const first = await firstSeen(env, version);
  if (!first || first < isoAgo(NEW_RELEASE_DAYS * DAY_MS).slice(0, first.length)) return;
  const since = isoAgo(DAY_MS);
  const opened = [];
  const found = [];
  const done = new Set();
  for (const e of reds) {
    if (done.has(e.sig)) continue;
    done.add(e.sig);
    const who = (await env.DB.prepare('SELECT DISTINCT station_id FROM error_reports WHERE sig = ? AND version = ? AND received_at >= ?').bind(e.sig, version, since).all()).results || [];
    if (who.length < BAD_RELEASE_STATIONS) continue;
    const names = [];
    for (const w of who.slice(0, 20)) {
      const s = await env.DB.prepare('SELECT name FROM stations WHERE id = ?').bind(w.station_id).first();
      names.push(s ? `${s.name} (${w.station_id})` : `unnamed install ${w.station_id}`);
    }
    const id = await raiseAlert(env, { key: 'bad:' + version + ':' + await shortHash(e.sig), kind: 'bad-release',
      title: `Possible bad release ${version}: ${e.area ? e.area + ': ' : ''}${e.short} on ${who.length} stations`, detail: names.join('\n') }, t);
    if (id) { opened.push(id); found.push({ e, n: who.length, names }); }
  }
  if (opened.length) {
    await alertEmail(env, opened, `Possible bad release: ${version}`, [`Version ${version} (first seen ${first.slice(0, 10)}) has the same problem on several stations in the last 24 hours.`, '',
      ...found.flatMap((f) => [`- ${f.e.area ? f.e.area + ': ' : ''}${f.e.short}`, `  on ${f.n} stations: ${f.names.join(', ')}`]), '',
      'Think about holding the release back. Open the admin page: ' + origin + '/admin']);
  }
}

// The whole of a string, or as much as fits in max bytes.
function cutBytes(s, max) {
  const enc = new TextEncoder();
  if (enc.encode(s).length <= max) return s;
  s = s.slice(0, max);
  while (enc.encode(s).length > max) s = s.slice(0, Math.floor(s.length * 0.95));
  return s;
}

// POST /api/v1/help: a joined station asks the project team for help.  Saved, then the owner is emailed at once.
async function helpRequest(request, env, url) {
  const st = await stationFrom(request, env);
  if (!st) return problem(401, 'station key not valid');
  const r = await readJson(request, MAX_HELP);
  if (r.tooBig) return problem(413, 'too big (at most 2 MB)');
  if (r.bad) return problem(400, 'send JSON');
  const b = r.body;
  const ref = cleanText(b.ref, 40);
  if (!/^[A-Za-z0-9_-]{6,40}$/.test(ref)) return problem(400, 'need ref');
  const message = String(b.message || '').replace(/\r\n?/g, '\n').replace(/[\u0000-\u0008\u000b-\u001f\u007f]/g, '').trim().slice(0, MAX_HELP_MESSAGE);
  if (!message) return problem(400, 'empty message');
  const report = cutBytes(typeof b.report === 'string' ? b.report.replace(/\u0000/g, '') : '', MAX_HELP_REPORT);
  const old = await env.DB.prepare('SELECT id, state FROM help_requests WHERE station_id = ? AND ref = ?').bind(st.id, ref).first();
  if (old) return json({ ok: true, id: old.id, state: old.state, again: true });
  const t = now();
  const inst = /^in_[0-9a-f]{16}$/.test(b.install_id || '') ? b.install_id : '';
  const version = cleanText(b.version, 40) || st.version || '';
  const role = ['admin', 'operator'].includes(b.role) ? b.role : '';
  const ins = await env.DB.prepare(`INSERT INTO help_requests (station_id, ref, received_at, written_at, version, install_id, role, message, report, state)
      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'new') ON CONFLICT (station_id, ref) DO NOTHING RETURNING id`)
    .bind(st.id, ref, t, cleanText(b.written_at, 30), version, inst, role, message, report).first();
  if (!ins) {
    const again = await env.DB.prepare('SELECT id, state FROM help_requests WHERE station_id = ? AND ref = ?').bind(st.id, ref).first();
    return json({ ok: true, id: again ? again.id : 0, state: again ? again.state : 'new', again: true });
  }
  await log(env, st.id, 'help', String(ins.id));
  // 2026.11.24.1: reply-to email, kind of problem, urgent, and how many files follow (kept beside the request).
  const replyTo = /^[^\s@<>"']{1,64}@[^\s@<>"']{1,190}\.[A-Za-z]{2,}$/.test(String(b.reply_to || '')) ? String(b.reply_to).slice(0, 254) : '';
  const kind = Object.prototype.hasOwnProperty.call(HELP_KINDS, b.kind) ? b.kind : '';
  const urgent = b.urgent === true || b.urgent === 'yes' ? 1 : 0;
  const filesExpected = Math.max(0, Math.min(MAX_HELP_FILES, Number(b.files) || 0));
  await env.DB.prepare('INSERT INTO help_details (help_request_id, reply_to, kind, urgent, files_expected) VALUES (?, ?, ?, ?, ?) ON CONFLICT (help_request_id) DO NOTHING')
    .bind(ins.id, replyTo, kind, urgent, filesExpected).run().catch(() => null);
  const subject = `${urgent ? 'URGENT: ' : ''}Help request from ${st.name}${kind ? ' (' + HELP_KINDS[kind] + ')' : ''}`;
  try {
    const ct = await contactOfStation(env, st.id);
    const id = await raiseAlert(env, { key: 'help:' + ins.id, kind: 'help', station_id: st.id, title: subject, detail: message.slice(0, 500) }, t);
    await alertEmail(env, id ? [id] : [], subject, ['A station asked the project team for help.', '',
      ...stationLines({ ...st, version }, ct), `Installation ID: ${inst || '-'}`,
      `Sent by: ${role ? 'an ' + role + ' on the station' : 'the station'}${b.written_at ? ', written ' + cleanText(b.written_at, 30) : ''}`,
      ...(kind ? [`Kind of problem: ${HELP_KINDS[kind]}`] : []), `Stopping them right now: ${urgent ? 'yes, urgent' : 'no'}`,
      ...(replyTo ? [`Reply to: ${replyTo}`] : []),
      ...(filesExpected ? [`Files: ${filesExpected} (pictures or text logs, on the hub page)`] : []), '',
      'Message:', message.slice(0, 3000), '',
      report ? `The station's report is on the hub (${Math.ceil(new TextEncoder().encode(report).length / 1024)} KB): ${url.origin}/admin/help?id=${ins.id}` : 'No report was included.',
      '', `Mark it Seen or Done on the admin page: ${url.origin}/admin`]);
  } catch (e) { console.error('help alert failed', e); }
  return json({ ok: true, id: ins.id, state: 'new' });
}

// 2026.11.24.1: one picture or text log for a help request already received.  Station key; the hub checks the
// file again by its bytes (PNG and JPEG signatures, or plain UTF-8 text with no NUL), the size and the fingerprint.
export function helpFileType(bytes) {
  if (bytes.length >= 8 && bytes[0] === 0x89 && bytes[1] === 0x50 && bytes[2] === 0x4e && bytes[3] === 0x47
      && bytes[4] === 0x0d && bytes[5] === 0x0a && bytes[6] === 0x1a && bytes[7] === 0x0a) return 'image/png';
  if (bytes.length >= 3 && bytes[0] === 0xff && bytes[1] === 0xd8 && bytes[2] === 0xff) return 'image/jpeg';
  if (bytes.includes(0)) return '';
  let text;
  try { text = new TextDecoder('utf-8', { fatal: true }).decode(bytes); } catch { return ''; }
  if (/^\s*<(?:!doctype|html|svg|\?xml|script)/i.test(text)) return '';   // markup is never served as text either
  return 'text/plain';
}

async function helpFile(request, env) {
  const st = await stationFrom(request, env);
  if (!st) return problem(401, 'station key not valid');
  const r = await readJson(request, Math.ceil(MAX_HELP_FILE * 4 / 3) + 4096);
  if (r.tooBig) return problem(413, 'too big (at most 1.5 MB a file)');
  if (r.bad) return problem(400, 'send JSON');
  const b = r.body;
  const ref = cleanText(b.ref, 40);
  const idx = Number(b.idx);
  if (!/^[A-Za-z0-9_-]{6,40}$/.test(ref) || !Number.isInteger(idx) || idx < 0 || idx >= MAX_HELP_FILES) return problem(400, 'need ref and idx');
  const h = await env.DB.prepare('SELECT id FROM help_requests WHERE station_id = ? AND ref = ?').bind(st.id, ref).first();
  if (!h) return problem(404, 'send the help request first');
  let bytes;
  try { bytes = Uint8Array.from(atob(String(b.data || '')), (c) => c.charCodeAt(0)); } catch { return problem(400, 'data is not base64'); }
  if (!bytes.length || bytes.length > MAX_HELP_FILE) return problem(413, 'too big (at most 1.5 MB a file)');
  const type = helpFileType(bytes);
  if (!type || type !== b.type) return problem(400, 'only PNG or JPEG pictures, or plain text');
  const sum = [...new Uint8Array(await crypto.subtle.digest('SHA-256', bytes))].map((x) => x.toString(16).padStart(2, '0')).join('');
  if (sum !== String(b.sha256 || '').toLowerCase()) return problem(400, 'the file arrived changed (fingerprint)');
  const ext = type === 'image/png' ? 'png' : type === 'image/jpeg' ? 'jpg' : 'txt';
  const name = `${(cleanText(b.name, 60).replace(/\.[A-Za-z0-9]{1,5}$/, '').replace(/[^A-Za-z0-9._-]+/g, '-').replace(/^[-.]+/, '') || 'file-' + (idx + 1)).slice(0, 50)}.${ext}`;
  await env.DB.prepare(`INSERT INTO help_files (help_request_id, idx, name, type, size, sha256, data, received_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
      ON CONFLICT (help_request_id, idx) DO NOTHING`).bind(h.id, idx, name, type, bytes.length, sum, bytes, now()).run();
  return json({ ok: true });
}

async function helpFileServe(env, q) {
  const f = await env.DB.prepare('SELECT name, type, data FROM help_files WHERE help_request_id = ? AND idx = ?')
    .bind(Number(q.get('id')) || 0, Number(q.get('i')) || 0).first().catch(() => null);
  if (!f || !HELP_FILE_TYPES.includes(f.type)) return new Response('No such file.', { status: 404 });
  const body = f.data instanceof Uint8Array ? f.data : new Uint8Array(f.data);
  return new Response(body, { headers: {
    'content-type': f.type === 'text/plain' ? 'text/plain; charset=utf-8' : f.type,
    'content-disposition': `${q.get('download') === '1' ? 'attachment' : 'inline'}; filename="${f.name.replace(/[^A-Za-z0-9._-]/g, '_')}"`,
    'x-content-type-options': 'nosniff', 'cache-control': 'no-store',
    'content-security-policy': "default-src 'none'; sandbox", 'x-frame-options': 'DENY', 'referrer-policy': 'no-referrer' } });
}

export function tokenDaysLeft(env, at = Date.now()) {
  const d = cleanText(env.GITHUB_TOKEN_EXPIRES, 10);
  if (!/^\d{4}-\d{2}-\d{2}$/.test(d) || Number.isNaN(Date.parse(d + 'T00:00:00Z'))) return null;
  return Math.ceil((Date.parse(d + 'T00:00:00Z') - at) / DAY_MS);
}

async function tokenReminder(env, origin, t) {
  const d = cleanText(env.GITHUB_TOKEN_EXPIRES, 10);
  await env.DB.prepare("UPDATE alerts SET cleared_at = ? WHERE kind = 'token' AND cleared_at IS NULL AND key <> ?").bind(t, 'token:' + d).run();
  const left = tokenDaysLeft(env);
  if (left === null || left > TOKEN_WARN_DAYS) return;
  const id = await raiseAlert(env, { key: 'token:' + d, kind: 'token', title: `The hub's GitHub token runs out on ${d}` }, t);
  await alertEmail(env, id ? [id] : [], `The hub's GitHub token runs out on ${d}`, [
    `The hub's GitHub token runs out on ${d} (${left > 0 ? 'in ' + left + ' days' : 'today or already'}). After that, stations cannot download updates.`, '',
    'To renew it (about 5 minutes):',
    '1. GitHub > Settings > Developer settings > Fine-grained tokens: make a new one for the one repository, Contents: Read-only.',
    '2. Cloudflare > Workers > emcomm-hub > Settings > Variables and Secrets: replace GITHUB_TOKEN (a Secret) with it.',
    '3. In the same place, change GITHUB_TOKEN_EXPIRES to the new date (year-month-day).', '',
    'Admin page: ' + origin + '/admin']);
}

async function dailySummaryOn(env) {
  return (await hubSetting(env, 'daily_summary')) !== 'off';
}

const UNJOINED_LISTED = 100;      // installs that have not joined, listed one by one in the daily summary
const healthOf = (s) => { try { return JSON.parse(s || '{}') || {}; } catch { return {}; } };

// The daily summary: the last 24 hours, and the stations that have gone quiet.  A kit (go box, Pi kit, laptop) that is
// quiet is only listed when its last check-in had warnings or failures: kits are packed away between events.
export async function dailySummary(env, origin = HUB_ORIGIN) {
  const day = dayOf(now());
  const since = isoAgo(DAY_MS);
  const quietBefore = isoAgo(QUIET_DAYS * DAY_MS);
  const none = { results: [] };
  const stations = (await env.DB.prepare('SELECT * FROM stations WHERE cancelled_at IS NULL ORDER BY name COLLATE NOCASE').all()).results || [];
  const ci = await env.DB.prepare('SELECT COUNT(*) AS n, COUNT(DISTINCT station_id) AS s FROM checkins WHERE at >= ?').bind(since).first();
  const reports = await env.DB.prepare('SELECT COUNT(*) AS n FROM installs WHERE station_id IS NULL AND last_seen_at >= ?').bind(since).first();
  // 2026.11.14.1: each install that has not joined and reported in the last 24 hours, one line each.
  const unjoined = (await env.DB.prepare(`SELECT i.id, i.tier, i.version, i.kind, i.method, i.parent_id, i.created_at, i.last_seen_at,
      o.method AS o_method, o.parent_id AS o_parent FROM installs i LEFT JOIN install_origins o ON o.install_id = i.id
      WHERE i.station_id IS NULL AND i.last_seen_at >= ? ORDER BY i.last_seen_at DESC LIMIT ${UNJOINED_LISTED}`).bind(since).all().catch(() => none)).results || [];
  // the name of the station each was made from, when that serial belongs to a named station
  const parentNames = {};
  for (const pid of [...new Set(unjoined.map((i) => i.o_parent || i.parent_id || '').filter((x) => INST_RE.test(x)))]) {
    const pr = await env.DB.prepare(`SELECT s.name FROM stations s WHERE s.id = COALESCE((SELECT station_id FROM installs WHERE id = ?),
        (SELECT station_id FROM install_origins WHERE install_id = ?))`).bind(pid, pid).first().catch(() => null);
    if (pr && pr.name) parentNames[pid] = pr.name;
  }
  const utc = (iso) => (iso ? String(iso).slice(0, 16).replace('T', ' ') + ' UTC' : 'not known');
  const unjoinedLines = unjoined.map((i) => {
    const how = i.o_method || i.method || 'unknown';
    const parent = i.o_parent || i.parent_id || '';
    const pname = parent ? parentNames[parent] : '';
    return `- ${i.id} (${i.tier || '?'}${i.kind ? ', ' + i.kind : ''}, ${i.version || 'version not known'}): ${METHOD_LABELS[how] || how}` +
      `${parent ? ', made from ' + (pname ? pname + ' ' : '') + parent : ''}; first seen ${utc(i.created_at)}, last seen ${utc(i.last_seen_at)}`;
  });
  if (reports.n > unjoined.length) unjoinedLines.push(`- and ${reports.n - unjoined.length} more (see Unnamed stations on the admin page)`);
  const signups = (await env.DB.prepare('SELECT name, call_sign, status FROM signups WHERE created_at >= ? ORDER BY id').bind(since).all().catch(() => none)).results || [];
  const helps = (await env.DB.prepare('SELECT h.id, s.name FROM help_requests h LEFT JOIN stations s ON s.id = h.station_id WHERE h.received_at >= ? ORDER BY h.id').bind(since).all().catch(() => none)).results || [];
  const need = (await env.DB.prepare('SELECT title FROM alerts WHERE cleared_at IS NULL AND seen_at IS NULL ORDER BY id').all().catch(() => none)).results || [];
  const warn = [];
  const quiet = [];
  let quietKits = 0;
  for (const s of stations) {
    const h = healthOf(s.health);
    const bad = (h.warn || 0) + (h.fail || 0) > 0;
    const when = s.last_checkin_at || '';
    if (when >= since && bad) warn.push(`- ${s.name}: ${h.fail || 0} FAIL, ${h.warn || 0} WARN`);
    if ((when || s.created_at) < quietBefore) {
      if (KIT_KINDS.includes(s.kind) && !bad) { quietKits += 1; continue; }
      quiet.push(`- ${s.name} (${s.kind}): ${when ? 'last check-in ' + when.slice(0, 16).replace('T', ' ') + ' UTC' : 'never checked in'}${bad ? `, it had ${h.fail || 0} FAIL, ${h.warn || 0} WARN` : ''}`);
    }
  }
  const subject = `Hub daily summary ${day}: ${ci.n} check-ins, ${warn.length} with warnings, ${quiet.length} quiet${need.length ? `, ${need.length} need a look` : ''}`;
  const text = [`The project hub, the last 24 hours (to ${now().slice(0, 16).replace('T', ' ')} UTC).`, '',
    `Check-ins: ${ci.n} from ${ci.s} of ${stations.length} stations; reports from unnamed installs: ${reports.n}.`, '',
    `Installs that have not joined, reported in the last 24 hours (${reports.n}):`, ...(unjoinedLines.length ? unjoinedLines : ['- none']), '',
    `Warnings (${warn.length}):`, ...(warn.length ? warn : ['- none']), '',
    `Quiet stations, no check-in for ${QUIET_DAYS} days (${quiet.length}):`, ...(quiet.length ? quiet : ['- none']),
    ...(quietKits ? [`(${quietKits} kit${quietKits > 1 ? 's' : ''} quiet with no errors: normal when packed away.)`] : []), '',
    `New sign-ups (${signups.length}):`, ...(signups.length ? signups.map((s) => `- ${s.name}${s.call_sign ? ' ' + s.call_sign : ''} (${s.status})`) : ['- none']), '',
    `Help requests (${helps.length}):`, ...(helps.length ? helps.map((h) => `- ${h.name || 'a station'}: ${origin}/admin/help?id=${h.id}`) : ['- none']), '',
    `Need a look (${need.length}):`, ...(need.length ? need.slice(0, 30).map((a) => '- ' + a.title) : ['- nothing']), '',
    ...(await stickLogsDigest(env)), '',
    'Admin page: ' + origin + '/admin', 'Turn this daily email off in the Emails to you part of the admin page.'].join('\n');
  return { subject, text };
}

// Once a day: the token reminder, old "bad release" alerts cleared, the daily summary.  From the Cron Trigger, and
// from the first check-in or report of the day; whichever comes first does it (claimed in hub_meta).
export async function dailyWork(env, origin = HUB_ORIGIN, force = false) {
  const today = dayOf(now());
  if (!force) {
    const r = await env.DB.prepare("INSERT INTO hub_meta (k, v) VALUES ('daily_done', ?) ON CONFLICT (k) DO UPDATE SET v = excluded.v WHERE hub_meta.v <> excluded.v").bind(today).run();
    if (!r.meta || r.meta.changes !== 1) return false;
  }
  const t = now();
  await tokenReminder(env, origin, t);
  await env.DB.prepare("UPDATE alerts SET cleared_at = ? WHERE kind = 'bad-release' AND cleared_at IS NULL AND last_at < ?").bind(t, isoAgo(DAY_MS)).run();
  if (await dailySummaryOn(env)) {
    const s = await dailySummary(env, origin);
    await sendMail(env, { to: ownerAddress(env), subject: s.subject, text: s.text, kind: 'summary' });
  }
  return true;
}

async function everyDay(env, origin) {
  await tidy(env).catch((e) => console.error('tidy failed', e));
  await dailyWork(env, origin).catch((e) => console.error('daily work failed', e));
}

// ---------- admin side ----------
let jwksCache = { at: 0, keys: null, url: '' };

function b64urlBytes(s) {
  s = s.replace(/-/g, '+').replace(/_/g, '/');
  while (s.length % 4) s += '=';
  return Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
}

async function accessKeys(env) {
  const url = `https://${env.ACCESS_TEAM || 'emcomm-hub'}.cloudflareaccess.com/cdn-cgi/access/certs`;
  if (jwksCache.keys && jwksCache.url === url && Date.now() - jwksCache.at < 3600 * 1000) return jwksCache.keys;
  const r = await fetch(url);
  if (!r.ok) throw new Error('could not fetch Access keys');
  const data = await r.json();
  jwksCache = { at: Date.now(), keys: data.keys || [], url };
  return jwksCache.keys;
}
export function _resetKeyCache() { jwksCache = { at: 0, keys: null, url: '' }; }

// Checks the login token Cloudflare Access adds to every request it lets through. Returns the email, or null.
export async function accessUser(request, env) {
  if (!env.ACCESS_AUD) return null;                         // not set up: admin stays shut
  const token = request.headers.get('cf-access-jwt-assertion');
  if (!token) return null;
  const parts = token.split('.');
  if (parts.length !== 3) return null;
  let header, payload;
  try {
    header = JSON.parse(new TextDecoder().decode(b64urlBytes(parts[0])));
    payload = JSON.parse(new TextDecoder().decode(b64urlBytes(parts[1])));
  } catch { return null; }
  if (header.alg !== 'RS256') return null;
  const jwk = (await accessKeys(env)).find((k) => k.kid === header.kid);
  if (!jwk) return null;
  const key = await crypto.subtle.importKey('jwk', jwk, { name: 'RSASSA-PKCS1-v1_5', hash: 'SHA-256' }, false, ['verify']);
  const ok = await crypto.subtle.verify('RSASSA-PKCS1-v1_5', key, b64urlBytes(parts[2]), new TextEncoder().encode(parts[0] + '.' + parts[1]));
  if (!ok) return null;
  const t = Date.now() / 1000;
  const aud = Array.isArray(payload.aud) ? payload.aud : [payload.aud];
  if (!aud.includes(env.ACCESS_AUD)) return null;
  if (typeof payload.exp !== 'number' || payload.exp < t) return null;
  if (typeof payload.nbf === 'number' && payload.nbf > t + 60) return null;
  const issuer = `https://${env.ACCESS_TEAM || 'emcomm-hub'}.cloudflareaccess.com`;
  if (payload.iss !== issuer) return null;
  const email = String(payload.email || '').toLowerCase();
  if (!email) return null;
  const allowed = String(env.ADMIN_EMAILS || '').toLowerCase().split(',').map((s) => s.trim()).filter(Boolean);
  if (allowed.length && !allowed.includes(email)) return null;
  return email;
}

async function formData(request) {
  const len = Number(request.headers.get('content-length') || 0);
  if (len > MAX_BODY) return null;
  const text = await request.text();
  if (text.length > MAX_BODY) return null;
  return new URLSearchParams(text);
}

async function log(env, who, action, detail) {
  await env.DB.prepare('INSERT INTO admin_log (at, who, action, detail) VALUES (?, ?, ?, ?)').bind(now(), who, action, detail || '').run();
}

function ago(iso) {
  if (!iso) return 'never';
  const s = Math.max(0, (Date.now() - Date.parse(iso)) / 1000);
  if (s < 90) return 'just now';
  if (s < 5400) return Math.round(s / 60) + ' min ago';
  if (s < 129600) return Math.round(s / 3600) + ' h ago';
  return Math.round(s / 86400) + ' days ago';
}

const PAGE_CSS = `:root{--bg:#f6f8f8;--card:#fff;--fg:#2f383e;--muted:#5d6b70;--line:#d6dfe1;--accent:#1d5c66;--warn:#8a5a00;--bad:#9b2c2c}
@media (prefers-color-scheme:dark){:root{--bg:#121819;--card:#1a2224;--fg:#e4ecee;--muted:#9fb0b4;--line:#2c3a3d;--accent:#74bcc7;--warn:#e0b25c;--bad:#f08a8a}}
body{background:var(--bg);color:var(--fg);font:16px/1.5 system-ui,sans-serif;margin:0;padding:16px}
main{max-width:960px;margin:0 auto;display:grid;gap:14px}section{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px;overflow-x:auto}
h1{font-size:1.4rem;margin:0}h2{font-size:1.1rem;margin:0 0 8px}table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:6px 8px;border-top:1px solid var(--line);vertical-align:top}
.muted{color:var(--muted)}.warn{color:var(--warn)}.bad{color:var(--bad)}button{font:600 .9rem system-ui;background:var(--accent);color:var(--bg);border:0;border-radius:6px;padding:6px 12px;cursor:pointer}
input{font:inherit;padding:5px 8px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--fg)}.code{font:700 1.6rem ui-monospace,monospace;letter-spacing:.1em}
form.inline{display:inline}select{font:inherit;padding:5px 8px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--fg)}
.form label{display:block;margin:12px 0 3px;font-weight:600}.form label.plain{display:inline;font-weight:400;margin:0}.form .pick{display:block;margin:6px 0}
.form input[type=text],.form input[type=email],.form select{width:100%;max-width:30rem;box-sizing:border-box}.form input:disabled{opacity:.5;cursor:not-allowed}.form .hint{display:block;font-size:.9rem;margin-top:2px}.form button{font-size:1rem;padding:10px 18px}
pre.mail{white-space:pre-wrap;margin:4px 0;font-size:.85rem}`;

function page(title, inner, csp, status = 200) {
  return new Response(`<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>${esc(title)}</title><style>${PAGE_CSS}</style></head><body><main>${inner}</main></body></html>`,
    { status, headers: { 'content-type': 'text/html; charset=utf-8', 'cache-control': 'no-store', 'x-frame-options': 'DENY', 'content-security-policy': csp || "default-src 'none'; style-src 'unsafe-inline'; form-action 'self' https://*.cloudflareaccess.com; frame-ancestors 'none'", 'referrer-policy': 'same-origin' } });
}

// 2026.11.14.6: which system a station runs (from its check-in's hardware section), with the support level:
// Ubuntu 26.04 fully supported; Raspberry Pi OS and Debian 13 being tested; anything else not tested.
function osLine(inst) {
  let hw = {};
  try { hw = JSON.parse((inst && inst.hardware) || '{}'); } catch { /* keep empty */ }
  const os = String(hw.os || '');
  if (!os) return '';
  const level = /^Ubuntu 26\.04/.test(os) ? '' : /Debian GNU\/Linux 13|Raspbian|Raspberry Pi OS/.test(os) ? ' (being tested)' : ' (not tested)';
  return '<br>' + esc(os) + (level ? ' <span class="warn">' + level.trim() + '</span>' : '') + (hw.model ? ' \u00b7 ' + esc(hw.model) : '');
}

// 2026.11.14.7: boot-stick laptops this station has heard of (records riding on USB sticks plugged into it):
// a count and up to five short lines, from the check-in's features section.
function laptopsLine(inst) {
  let f = {};
  try { f = JSON.parse((inst && inst.features) || '{}'); } catch { /* keep empty */ }
  const n = Number(f.bootstick_laptops || 0);
  if (!n) return '';
  const lines = [1, 2, 3, 4, 5].map((i) => f['bootstick_' + i]).filter((x) => typeof x === 'string' && x);
  return '<br><details><summary>Boot-stick laptops seen: ' + n + '</summary><span class="muted">' +
    lines.map((x) => esc(x)).join('<br>') + (n > lines.length ? '<br>...and ' + (n - lines.length) + ' more' : '') +
    '</span></details>';
}

async function adminPage(env, who, notice = '') {
  const stations = (await env.DB.prepare('SELECT * FROM stations ORDER BY cancelled_at IS NOT NULL, name COLLATE NOCASE').all()).results || [];
  const open = (await env.DB.prepare('SELECT station_id, COUNT(*) AS n FROM error_reports WHERE seen_at IS NULL GROUP BY station_id').all()).results || [];
  const openBy = Object.fromEntries(open.map((r) => [r.station_id, r.n]));
  const errors = (await env.DB.prepare('SELECT e.*, s.name AS sname FROM error_reports e LEFT JOIN stations s ON s.id = e.station_id WHERE e.seen_at IS NULL ORDER BY e.id DESC LIMIT 100').all()).results || [];
  const codes = (await env.DB.prepare('SELECT * FROM enroll_codes ORDER BY created_at DESC LIMIT 20').all()).results || [];
  const installs = (await env.DB.prepare('SELECT * FROM installs ORDER BY last_seen_at DESC LIMIT 500').all()).results || [];
  const batchRows = (await env.DB.prepare('SELECT * FROM batch_unlocks').all().catch(() => ({ results: [] }))).results || [];
  const batchOf = Object.fromEntries(batchRows.map((b) => [b.station_id, b]));
  // 2026.11.12: sign-ups, the outbox, station contacts (empty until migrations/0005_signup.sql has run).
  const none = { results: [] };
  const waiting = (await env.DB.prepare("SELECT * FROM signups WHERE status = 'waiting' ORDER BY id").all().catch(() => none)).results || [];
  const outbox = (await env.DB.prepare('SELECT * FROM outbox WHERE sent_at IS NULL ORDER BY id DESC LIMIT 50').all().catch(() => none)).results || [];
  const contacts = (await env.DB.prepare('SELECT * FROM station_contacts').all().catch(() => none)).results || [];
  const contactOf = Object.fromEntries(contacts.map((c) => [c.station_id, c]));
  // 2026.11.14.2: earlier contacts (changed on the station, or moved to a new owner here), newest first.
  const earlierOf = {};
  for (const e of (await env.DB.prepare('SELECT * FROM station_contact_history ORDER BY id DESC LIMIT 2000').all().catch(() => none)).results || []) {
    (earlierOf[e.station_id] = earlierOf[e.station_id] || []).push(e);
  }
  const mode = await approvalMode(env);
  // 2026.11.13: alerts that need a look, help requests, the daily summary switch, the token date.
  const need = (await env.DB.prepare('SELECT * FROM alerts WHERE cleared_at IS NULL AND seen_at IS NULL ORDER BY id DESC LIMIT 100').all().catch(() => none)).results || [];
  const needN = (await env.DB.prepare('SELECT COUNT(*) AS n FROM alerts WHERE cleared_at IS NULL AND seen_at IS NULL').first().catch(() => null)) || { n: 0 };
  // 2026.11.14.1: problems marked Seen that the station still reports at its latest check-in (a station's problem stays
  // open only while its newest check-in still has it).  A grey count beside the red one; never emailed again.
  const seenStill = (await env.DB.prepare(`SELECT a.*, s.name AS sname FROM alerts a JOIN stations s ON s.id = a.station_id
      WHERE a.cleared_at IS NULL AND a.seen_at IS NOT NULL AND a.kind IN ('error', 'red') AND s.cancelled_at IS NULL
      ORDER BY a.last_at DESC, a.id DESC LIMIT 200`).all().catch(() => none)).results || [];
  const helps = (await env.DB.prepare(`SELECT h.id, h.station_id, h.ref, h.received_at, h.written_at, h.version, h.install_id, h.role, h.message, h.state,
      length(h.report) AS report_len, s.name AS sname FROM help_requests h LEFT JOIN stations s ON s.id = h.station_id
      WHERE h.state <> 'done' OR h.done_at >= ? ORDER BY h.id DESC LIMIT 60`).bind(new Date(Date.now() - 7 * 86400 * 1000).toISOString()).all().catch(() => none)).results || [];
  const summaryOn = await dailySummaryOn(env);
  // 2026.11.14: notices to the stations, and the releases on offer (stop / resume).
  const noticeRows = (await env.DB.prepare('SELECT * FROM notices ORDER BY id DESC LIMIT 40').all().catch(() => none)).results || [];
  const stops = (await env.DB.prepare('SELECT * FROM release_stops ORDER BY stopped_at DESC LIMIT 40').all().catch(() => none)).results || [];
  const nk = await newsKey(env).catch(() => null);
  const offered = {};
  for (const c of CHANNELS) offered[c] = await channelTags(env, c);
  // 2026.11.14: the same serial on two machines (a copied card): listed until the copy has made its own.
  const twins = (await env.DB.prepare(`SELECT m.install_id, COUNT(*) AS n, MAX(m.told_at) AS told, MAX(m.last_seen) AS last, MAX(m.station_id) AS sid
      FROM install_machines m GROUP BY m.install_id HAVING n > 1 ORDER BY last DESC LIMIT 50`).all().catch(() => none)).results || [];
  const tokenLeft = tokenDaysLeft(env);
  const t = now();
  const instOf = Object.fromEntries(installs.filter((i) => i.station_id).map((i) => [i.station_id, i]));
  const unnamed = installs.filter((i) => !i.station_id);
  const week = new Date(Date.now() - 7 * 86400 * 1000).toISOString();
  const active = (list, f) => list.filter((x) => (f(x) || '') >= week).length;
  const named = stations.filter((s) => !s.cancelled_at);
  const byTier = (tier) => unnamed.filter((i) => i.tier === tier);
  const versions = {};
  for (const i of installs) if (i.last_seen_at >= week) versions[i.version || '?'] = (versions[i.version || '?'] || 0) + 1;
  // A release with problems on several stations (2 days): warn.
  const twoDays = new Date(Date.now() - 2 * 86400 * 1000).toISOString().slice(0, 10);
  const bad = (await env.DB.prepare('SELECT version, COUNT(DISTINCT install_id) AS n FROM daily_totals WHERE day >= ? AND (fail > 0 OR errors > 0) GROUP BY version HAVING n >= 3').bind(twoDays).all()).results || [];
  const msgCell = (i) => {
    if (!i) return '';
    let m = {};
    try { m = JSON.parse(i.messages || '{}'); } catch { /* keep empty */ }
    const stuck = m.stuck ? ` \u00b7 <span class="warn">${m.stuck} stuck</span>` : '';
    const failed = m.failed ? ` \u00b7 <span class="bad">${m.failed} failed</span>` : '';
    const oldest = m.waiting ? `<br><span class="muted">${m.waiting} waiting, oldest ${m.oldest_waiting_hours} h</span>` : '';
    const link = i.tier !== 'stable' ? ` \u00b7 <a href="/admin/messages?install=${encodeURIComponent(i.id)}">messages</a>` : '';
    return `${m.filed || 0} filed \u00b7 ${m.sent || 0} sent${stuck}${failed}${oldest}${link}`;
  };
  const nameCount = {};
  for (const s of stations) if (!s.cancelled_at) { const k = String(s.name || '').trim().toLowerCase(); nameCount[k] = (nameCount[k] || 0) + 1; }
  const rows = stations.map((s) => {
    let h = {};
    try { h = JSON.parse(s.health || '{}'); } catch { /* keep empty */ }
    const late = s.last_checkin_at && Date.now() - Date.parse(s.last_checkin_at) > 2 * 86400 * 1000;
    const state = s.cancelled_at ? '<span class="muted">key cancelled</span>'
      : !s.last_checkin_at ? '<span class="muted">not checked in yet</span>'
      : `${esc(ago(s.last_checkin_at))}${late ? ' <span class="warn">(late)</span>' : ''}`;
    const health = s.last_checkin_at ? `${h.ok || 0} OK \u00b7 <span class="${h.warn ? 'warn' : ''}">${h.warn || 0} WARN</span> \u00b7 <span class="${h.fail ? 'bad' : ''}">${h.fail || 0} FAIL</span>` : '';
    const tamper = s.tamper === 'changed' ? '<span class="bad">changed</span>' : esc(s.tamper || '');
    const errs = openBy[s.id] ? `<span class="warn">${openBy[s.id]}</span> <form class="inline" method="post" action="/admin/seen"><input type="hidden" name="station_id" value="${esc(s.id)}"><button>Seen</button></form>` : '0';
    const bu = batchOf[s.id];
    const bstate = !bu ? '<span class="muted">locked</span>' : bu.state === 'unlocked' ? '<span class="warn">unlocked</span> ' + esc((bu.used_at || '').slice(0, 10))
      : bu.state === 'code' ? (bu.expires_at < t ? '<span class="muted">code expired</span>' : 'code waiting (until ' + esc((bu.expires_at || '').slice(0, 10)) + ')') : '<span class="muted">locked again</span>';
    const bform = (action, label) => `<form class="inline" method="post" action="/admin/${action}"><input type="hidden" name="station_id" value="${esc(s.id)}"><button>${label}</button></form>`;
    const batch = s.cancelled_at ? '' : `Batch: ${bstate}<br>${bu && bu.state === 'unlocked' ? bform('batch-lock', 'Lock batch') : bform('batch-code', 'Batch unlock code')}`;
    const rename = s.cancelled_at ? '' : `<form class="inline" method="post" action="/admin/rename"><input type="hidden" name="station_id" value="${esc(s.id)}"><input name="name" placeholder="new name" size="12" maxlength="60" aria-label="New name for this station"> <button>Rename</button></form><br>`;
    const cancel = s.cancelled_at ? '' : `<form class="inline" method="post" action="/admin/cancel"><input type="hidden" name="station_id" value="${esc(s.id)}"><input name="confirm" placeholder="type CANCEL" size="10" aria-label="Type CANCEL to confirm"> <button>Cancel key</button></form>`;
    // 2026.11.14.2: Move station to a new owner (the contact only; key, serial and family tree stay; no email sent).
    const move = s.cancelled_at ? '' : `<details><summary>Move station to a new owner</summary><form method="post" action="/admin/station-move"><input type="hidden" name="station_id" value="${esc(s.id)}">
<input name="name" placeholder="new owner's name" size="16" maxlength="80" aria-label="New owner's name" required><br><input name="email" type="email" placeholder="email" size="16" maxlength="120" aria-label="New owner's email" required><br><input name="call" placeholder="call sign (hams)" size="10" maxlength="20" aria-label="New owner's call sign"><br><input name="confirm" placeholder="type MOVE" size="10" aria-label="Type MOVE to confirm"> <button>Move</button></form>
<span class="muted">Keeps the station key, serial and family tree. The old contact is kept as an earlier owner. No email is sent: contact the new owner yourself. The station shows the new contact after its next check-in.</span></details>`;
    const calls = [s.call_sign, s.tactical && s.tactical !== s.call_sign ? 'tactical ' + s.tactical : '', s.pat_call && s.pat_call !== s.call_sign ? 'Pat ' + s.pat_call : ''].filter(Boolean).map(esc).join(' \u00b7 ');
    const where = [s.site, s.place].filter(Boolean).map(esc).join(', ');
    const logLink = s.channel === 'test' || s.channel === 'rd' ? ` \u00b7 <a href="/admin/log?station=${encodeURIComponent(s.id)}">log</a>` : '';
    const ct = contactOf[s.id];
    const contact = (ct && (ct.name || ct.email) ? `<br>Contact: ${[ct.name, ct.email, ct.call_sign, ct.affiliation, ct.grp, ct.state].filter(Boolean).map(esc).join(' \u00b7 ')}${ct.news ? ' \u00b7 news' : ''}${ct.source === 'moved' ? ' <span class="muted">(moved here; the station shows it after its next check-in)</span>' : ''}` : (s.cancelled_at ? '' : '<br><span class="muted">no contact yet</span>'))
      + earlierLines(earlierOf[s.id] || []);
    const twin = !s.cancelled_at && nameCount[String(s.name || '').trim().toLowerCase()] > 1 ? ' <span class="warn">(same name as another station)</span>' : '';
    return `<tr><td><b>${esc(s.name)}</b>${twin}${s.channel === 'test' ? ' <span class="warn">FIELD TEST</span>' : s.channel === 'rd' ? ' <span class="bad">R&amp;D</span>' : ''}<br>${where ? where + '<br>' : ''}${calls ? calls + '<br>' : ''}<span class="muted">${esc(s.kind)} \u00b7 ${esc(s.id)}${osLine(instOf[s.id])}</span>${laptopsLine(instOf[s.id])}${logLink}${contact}</td><td>${state}</td><td>${esc(s.version || '')}<br><span class="muted">${esc(s.channel ? chanName(s.channel) : '')}</span></td><td>${health}</td><td>${msgCell(instOf[s.id])}</td><td>${tamper}</td><td>${errs}</td><td>${batch}</td><td>${rename}${cancel}${move}</td></tr>`;
  }).join('');
  const unnamedRows = unnamed.map((i) => {
    let h = {};
    try { h = JSON.parse(i.health || '{}'); } catch { /* keep empty */ }
    const who = [i.site, i.place, i.call_sign].filter(Boolean).map(esc).join(' \u00b7 ');
    const errs = openBy[i.id] ? `<span class="warn">${openBy[i.id]}</span> <form class="inline" method="post" action="/admin/seen"><input type="hidden" name="station_id" value="${esc(i.id)}"><button>Seen</button></form>` : '0';
    const logLink = i.tier === 'test' ? ` \u00b7 <a href="/admin/log?station=${encodeURIComponent(i.id)}">log</a>` : '';
    const how = [i.kind, i.method ? METHOD_LABELS[i.method] || i.method : '', i.parent_id ? 'made from ' + i.parent_id : ''].filter(Boolean).map(esc).join(' \u00b7 ');
    return `<tr><td><span class="${i.tier === 'test' ? 'warn' : 'muted'}">${esc((i.tier || '').toUpperCase())}</span> ${esc(i.id)}${logLink}<br>${who ? who + '<br>' : ''}<span class="muted">${how}</span></td><td>${esc(ago(i.last_seen_at))}<br><span class="muted">first seen ${esc(ago(i.created_at))}</span></td><td>${esc(i.version || '')}</td><td>${h.ok || 0} OK \u00b7 <span class="${h.warn ? 'warn' : ''}">${h.warn || 0} WARN</span> \u00b7 <span class="${h.fail ? 'bad' : ''}">${h.fail || 0} FAIL</span></td><td>${msgCell(i)}</td><td>${errs}</td></tr>`;
  }).join('');
  const counts = `<section><h2>Station counts</h2><p>Named (with a code): <b>${named.length}</b> (${active(named, (s) => s.last_checkin_at)} checked in this week) \u00b7 Unnamed: <b>${unnamed.length}</b> \u2014 test ${byTier('test').length}, stable ${byTier('stable').length} (${active(unnamed, (i) => i.last_seen_at)} this week)</p>
<p class="muted">Versions seen this week: ${Object.entries(versions).sort().map(([v, n]) => `${esc(v)} (${n})`).join(' \u00b7 ') || 'none'}</p>
${bad.length ? `<p class="bad">Problems on several stations in the last 2 days: ${bad.map((b) => `${esc(b.version)} on ${b.n} stations`).join(' \u00b7 ')}</p>` : ''}</section>`;
  const errRows = errors.map((e) => `<tr><td>${esc(e.sname || e.station_id)}</td><td>${esc(e.area)}</td><td style="white-space:pre-wrap">${esc(e.text)}${e.count > 1 ? ` <span class="muted">(\u00d7${e.count})</span>` : ''}</td><td class="muted">${esc(e.happened_at || e.received_at)}</td></tr>`).join('');
  const codeRows = codes.map((c) => `<tr><td>${esc(c.label)}${c.email ? `<br><span class="muted">for ${esc(c.email)}</span>` : ''}</td><td class="muted">${esc(c.created_at)}</td><td>${c.used_at ? 'used by ' + esc(c.station_id) : c.expires_at < t ? '<span class="muted">expired</span>' : 'waiting (until ' + esc(c.expires_at.slice(0, 10)) + `) <form class="inline" method="post" action="/admin/code-cancel"><input type="hidden" name="code" value="${esc(c.code_hash)}"><button>Cancel</button></form>`}</td></tr>`).join('');
  const sbtn = (action, id, label) => `<form class="inline" method="post" action="/admin/${action}"><input type="hidden" name="signup_id" value="${esc(id)}"><button>${label}</button></form>`;
  // 2026.11.14.1: a request from a copied station says so (the station it was copied from, and its own serial).
  const copies = (await env.DB.prepare("SELECT c.* FROM copy_signups c JOIN signups s ON s.id = c.signup_id WHERE s.status = 'waiting'").all().catch(() => none)).results || [];
  const copyOf = Object.fromEntries(copies.map((c) => [c.signup_id, c]));
  const copyNote = (w) => {
    const c = copyOf[w.id];
    if (!c) return '';
    const from = c.from_station ? (stations.find((s) => s.id === c.from_station) || {}).name : '';
    return `<br><span class="warn">Copied card: a copy of ${from ? '<b>' + esc(from) + '</b> ' : ''}${c.parent_id ? '<code>' + esc(c.parent_id) + '</code>' : '(serial not known)'}; its own serial <code>${esc(c.install_id)}</code></span>`;
  };
  const waitRows = waiting.map((w) => `<tr><td><b>${esc(w.name)}</b><br>${esc(w.email)}${copyNote(w)}</td><td>${esc(w.call_sign || '-')}</td><td>${esc(affiliationText(w))}</td><td>${esc(w.grp || '-')}</td><td>${esc(w.state)}</td><td class="muted">${esc(ago(w.created_at))}<br>${esc(w.channel)}${w.news ? ' \u00b7 news' : ''}</td><td>${sbtn('signup-approve', w.id, 'Approve')} ${sbtn('signup-decline', w.id, 'Decline')}</td></tr>`).join('');
  const signupSection = `<section><h2>Sign-ups</h2><p>People ask for a join code at <a href="/signup">/signup</a>. Approval: <b>${mode === 'auto' ? 'automatic' : 'I approve each one'}</b>.
<form class="inline" method="post" action="/admin/approval"><select name="mode" aria-label="Approval"><option value="manual"${mode === 'manual' ? ' selected' : ''}>I approve each one</option><option value="auto"${mode === 'auto' ? ' selected' : ''}>Automatic</option></select> <button>Save</button></form></p>
<h2>Waiting for approval</h2>${waiting.length ? `<table><tr><th>Name, email</th><th>Call sign</th><th>Affiliation</th><th>Group</th><th>State</th><th>When</th><th></th></tr>${waitRows}</table>` : '<p class="muted">None waiting.</p>'}
<p class="muted">Approve makes a join code (one use, 24 hours, for that email) and emails it.</p></section>`;
  const outRows = outbox.map((o) => `<tr><td>${esc(o.to_addr)}<br><span class="muted">${esc(ago(o.created_at))}</span>${o.error ? `<br><span class="bad">${esc(o.error)}</span>` : ''}</td><td><b>${esc(o.subject)}</b><pre class="mail">${esc(o.body)}</pre></td><td><form class="inline" method="post" action="/admin/outbox-remove"><input type="hidden" name="id" value="${esc(o.id)}"><button>Sent by hand</button></form></td></tr>`).join('');
  const outboxSection = outbox.length ? `<section><h2>${env.MAIL_API_KEY ? 'Outbox (not sent)' : 'Outbox (not sent: no mail service yet)'}</h2><p class="muted">Copy each one into your own email, send it, then press <b>Sent by hand</b> (it is removed: it may hold a join code).</p><table><tr><th>To</th><th>Email</th><th></th></tr>${outRows}</table></section>` : '';
  const abtn = (action, id, label) => `<form class="inline" method="post" action="/admin/${action}"><input type="hidden" name="id" value="${esc(id)}"><button>${label}</button></form>`;
  const needRows = need.map((a) => `<tr><td><b>${esc(a.title)}</b>${a.detail ? `<br><span class="muted" style="white-space:pre-wrap">${esc(String(a.detail).slice(0, 400))}</span>` : ''}</td><td class="muted">${esc(ago(a.opened_at))}${a.emailed_at ? '<br>emailed' : ''}</td><td>${a.kind === 'help' ? `<a href="/admin/help?id=${esc(String(a.key).slice(5))}">open</a> ` : ''}${abtn('alert-seen', a.id, 'Seen')}</td></tr>`).join('');
  const needSection = need.length ? `<section id="need"><h2>Need a look</h2><p class="muted">Each was emailed to you once. Seen takes it off the count, and so does a problem that clears by itself. A problem that comes back after it cleared is emailed again.</p><table><tr><th>What</th><th>When</th><th></th></tr>${needRows}</table></section>` : '';
  const when = (iso) => (iso ? `${esc(ago(iso))}<br><span class="muted">${esc(String(iso).slice(0, 16).replace('T', ' '))}</span>` : '-');
  const problemOf = (a) => {
    const p = String(a.title || '');
    return a.sname && p.startsWith(a.sname + ': ') ? p.slice(a.sname.length + 2) : p;
  };
  const stillRows = seenStill.map((a) => `<tr><td><b>${esc(a.sname || a.station_id)}</b></td><td>${esc(problemOf(a))}</td><td>${when(a.opened_at)}</td><td>${when(a.last_at)}</td><td>${abtn('alert-unseen', a.id, 'Needs a look again')}</td></tr>`).join('');
  const stillSection = seenStill.length ? `<section id="seenStill"><h2>Seen, still happening</h2><p class="muted">You marked these Seen, and the station still reports them at its latest check-in. They are not emailed again. When the station stops reporting one, it goes off this list. <b>Needs a look again</b> puts it back on the red count (no email).</p><table><tr><th>Station</th><th>Problem</th><th>First seen</th><th>Last reported</th><th></th></tr>${stillRows}</table></section>` : '';
  const countLine = needN.n || seenStill.length ? `<p id="needCount">${needN.n ? `<b><a class="bad" href="#need">${needN.n} need${needN.n > 1 ? '' : 's'} a look</a></b>` : ''}${needN.n && seenStill.length ? ' \u00b7 ' : ''}${seenStill.length ? `<a class="muted" id="seenStillCount" href="#seenStill">${seenStill.length} seen, still happening</a>` : ''}</p>` : '';
  const contactLine = (id) => {
    const ct = contactOf[id];
    if (!ct || !(ct.name || ct.email)) return '<span class="muted">no contact yet</span>';
    return [ct.name, ct.email, ct.affiliation, ct.grp].filter(Boolean).map(esc).join(' \u00b7 ');
  };
  const instOfId = Object.fromEntries(installs.map((i) => [i.id, i]));
  const helpRows = helps.map((h) => `<tr><td><b>${esc(h.sname || h.station_id)}</b><br><span class="muted">${esc(h.station_id)}${h.install_id ? ' \u00b7 ' + esc(h.install_id) : ''}</span><br>${esc(h.version || '')}${instOfId[h.install_id] && instOfId[h.install_id].kind ? ' \u00b7 ' + esc(instOfId[h.install_id].kind) : ''}</td>
<td>${contactLine(h.station_id)}</td><td style="white-space:pre-wrap">${esc(String(h.message).slice(0, 600))}${String(h.message).length > 600 ? '\u2026' : ''}</td>
<td class="muted">${esc(ago(h.received_at))}${h.role ? '<br>by an ' + esc(h.role) : ''}</td><td><a href="/admin/help?id=${esc(h.id)}">${h.report_len ? 'message and report' : 'message (no report)'}</a></td>
<td>${h.state === 'new' ? '<span class="bad">new</span> ' + abtn('help-seen', h.id, 'Seen') : esc(h.state)} ${h.state !== 'done' ? abtn('help-done', h.id, 'Done') : ''}</td></tr>`).join('');
  const helpSection = `<section id="help"><h2>Help requests</h2>${helps.length ? `<table><tr><th>Station</th><th>Contact</th><th>Message</th><th>When</th><th>Report</th><th>State</th></tr>${helpRows}</table>` : '<p class="muted">None. Stations send them from Get help on their Manager (System tab).</p>'}
<p class="muted">Done ones stay listed for 7 days. Reply to the contact's email; the station's card shows Seen or Done after its next check-in.</p></section>`;
  const tokenText = tokenLeft === null ? '<span class="muted">GITHUB_TOKEN_EXPIRES is not set, so there is no reminder.</span>'
    : tokenLeft <= TOKEN_WARN_DAYS ? `<span class="bad"><b>The GitHub token runs out ${tokenLeft > 0 ? 'in ' + tokenLeft + ' days' : 'now'}</b> (${esc(env.GITHUB_TOKEN_EXPIRES)}): make a new one and change GITHUB_TOKEN and GITHUB_TOKEN_EXPIRES.</span>`
    : `The GitHub token runs out on ${esc(env.GITHUB_TOKEN_EXPIRES)} (${tokenLeft} days); you get a reminder ${TOKEN_WARN_DAYS} days before.`;
  const twinRows = twins.map((w) => {
    const nm = w.sid ? (stations.find((s) => s.id === w.sid) || {}).name : '';
    return `<tr><td><code>${esc(w.install_id)}</code>${nm ? ' <b>' + esc(nm) + '</b>' : ''}</td><td>${esc(w.n)} machines</td><td class="muted">${w.told ? 'newer one told ' + esc(ago(w.told)) : ''}<br>last seen ${esc(ago(w.last))}</td></tr>`;
  }).join('');
  const twinSection = twins.length ? `<section id="twins"><h2>Same serial, two machines</h2><p class="muted">A copied SD card or disk. The machine seen first keeps the serial; the newer one is told to make its own and list this one as its parent ("copied card"). See the <a href="/admin/family">Family tree</a>.</p><table><tr><th>Serial</th><th></th><th>When</th></tr>${twinRows}</table></section>` : '';
  const nbtn = (action, id, label) => `<form class="inline" method="post" action="/admin/${action}"><input type="hidden" name="id" value="${esc(id)}"><button>${label}</button></form>`;
  const nRows = noticeRows.map((n) => `<tr><td><span class="${n.kind === 'security' ? 'bad' : ''}">${esc(n.kind)}</span><br><span class="muted">${esc(n.channel)}</span></td>
<td><b>${esc(n.title)}</b><br><span class="muted">${esc(n.notice_id)}</span><pre class="mail">${esc(String(n.text).slice(0, 600))}</pre></td>
<td class="muted">${esc(ago(n.created_at))}${n.withdrawn_at ? '<br>withdrawn ' + esc(ago(n.withdrawn_at)) : ''}</td><td>${n.withdrawn_at ? '' : nbtn('notice-withdraw', n.id, 'Withdraw')}</td></tr>`).join('');
  const noticeSection = `<section id="notices"><h2>Notices to stations</h2>
<p class="muted">Shown inside each station's Manager: a line at the top for its admins, and the Notices list on its Hub card. A station shows a notice only when its signature checks out. Each goes at the station's next check-in or report.</p>
<p><b>News</b> (signed here with the hub's news key)</p>
<form method="post" action="/admin/notice-news" class="form"><label for="ntitle">Title</label><input type="text" id="ntitle" name="title" maxlength="120" required>
<label for="ntext">Short text</label><textarea id="ntext" name="text" maxlength="${MAX_NOTICE_TEXT}" rows="4" style="width:100%;max-width:30rem" required></textarea>
<label for="nchan">Stations</label><select id="nchan" name="channel"><option value="all">All stations</option><option value="test">Field Test stations (and R&amp;D)</option><option value="rd">R&amp;D stations</option><option value="stable">Stable stations</option></select>
<p><button>Send the news notice</button></p></form>
<p><b>Security notice</b> (signed offline with the release key, like a release: <code>minisign -S -s main.key -m notice.txt</code>; see docs/RELEASING.md)</p>
<form method="post" action="/admin/notice-security" enctype="multipart/form-data" class="form"><label for="nfile">The notice (notice.txt)</label><input type="file" id="nfile" name="notice" accept=".txt,text/plain" required>
<label for="nsig">Its signature (notice.txt.minisig)</label><input type="file" id="nsig" name="sig" accept=".minisig" required><p><button>Upload the security notice</button></p></form>
${noticeRows.length ? `<table><tr><th>Kind</th><th>Notice</th><th>When</th><th></th></tr>${nRows}</table>` : '<p class="muted">No notices yet.</p>'}
<details><summary>The hub's news key</summary><p>Stations keep the first news key they hear and refuse a different one. Public half: <code>${esc(nk ? nk.pub : '?')}</code></p>
<p class="muted">Make a new one only if the old one may have leaked. Every news notice is then signed again, and stations refuse news until a security notice carries the line <code>News-key: </code> followed by the new public half.</p>
<form method="post" action="/admin/news-key-new"><input name="confirm" placeholder="type NEW KEY" size="10" aria-label="Type NEW KEY to confirm"> <button>Make a new news key</button></form></details></section>`;
  const stopOf = (c, tag) => stops.find((x) => x.channel === c && x.tag === tag && !x.resumed_at);
  const rbtn = (action, c, tag, label) => `<form class="inline" method="post" action="/admin/${action}"><input type="hidden" name="channel" value="${esc(c)}"><input type="hidden" name="tag" value="${esc(tag)}"><button>${label}</button></form>`;
  const relRows = CHANNELS.map((c) => {
    const tags = offered[c];
    let first = true;
    const list = tags === null ? '<span class="muted">Could not ask GitHub for the release list (or downloads are not set up); type the tag below.</span>'
      : !tags.length ? '<span class="muted">No release tags yet: stations get the branch head.</span>'
      : tags.slice(0, 5).map((tag) => {
        if (stopOf(c, tag)) return `<code>${esc(tag)}</code> <span class="bad">stopped</span> ${rbtn('release-resume', c, tag, 'Resume')}`;
        if (first) { first = false; return `<code>${esc(tag)}</code> <b>offered now</b> ${rbtn('release-stop', c, tag, 'Stop offering this release')}`; }
        return `<code>${esc(tag)}</code> <span class="muted">older</span>`;
      }).join('<br>') + (first ? '<br><span class="bad"><b>Nothing is offered on this channel</b> (every release is stopped).</span>' : '');
    const listed = new Set(tags || []);
    const other = stops.filter((x) => x.channel === c && !x.resumed_at && !listed.has(x.tag)).map((x) => `<br><code>${esc(x.tag)}</code> <span class="bad">stopped</span> ${rbtn('release-resume', c, x.tag, 'Resume')}`).join('');
    return `<tr><td><b>${esc(c)}</b></td><td>${list}${other}</td></tr>`;
  }).join('');
  const releaseSection = `<section id="releases"><h2>Releases on offer</h2><p class="muted"><b>Stop offering this release</b> takes a bad release off at once: stations are offered the release before it on that channel (or nothing), and one that shows the Update button drops it at its next check. <b>Resume</b> offers it again.</p>
<table><tr><th>Channel</th><th>Releases (newest first)</th></tr>${relRows}</table>
<form method="post" action="/admin/release-stop"><label>Stop a release by its tag <input name="tag" placeholder="test-2026.11.9" size="16" maxlength="40"></label> <select name="channel" aria-label="Channel"><option value="test">Field Test</option><option value="stable">Stable</option><option value="rd">R&amp;D</option></select> <button>Stop offering this release</button></form></section>`;
  const emailSection = `<section id="emails"><h2>Emails to you</h2><p>Sent at once: a help request, a station turning red, a new error report, a possible bad release. One email per problem.${ownerAddress(env) ? '' : ' <span class="bad">No address: set MAIL_TO_OWNER.</span>'}${env.MAIL_API_KEY ? '' : ' <span class="warn">No mail service yet: they wait in the Outbox.</span>'}</p>
<p>Daily summary: <b>${summaryOn ? 'on' : 'off'}</b>. <form class="inline" method="post" action="/admin/daily-summary"><input type="hidden" name="mode" value="${summaryOn ? 'off' : 'on'}"><button>${summaryOn ? 'Turn it off' : 'Turn it on'}</button></form>
<span class="muted">Check-ins, warnings, new sign-ups, quiet stations (kits only when their last check-in had errors).</span></p><p>${tokenText}</p></section>`;
  return page('Emcomm hub', `
<h1>Emcomm hub</h1><p class="muted">Signed in as ${esc(who)} \u00b7 hub ${HUB_VERSION}. Stations check in once a day; "late" means no check-in for 2 days. \u00b7 <a href="/admin/family">Family tree</a></p>
${countLine}
${notice}
${needSection}
${stillSection}
${twinSection}
${waiting.length ? `<p class="warn"><b>${waiting.length} sign-up${waiting.length > 1 ? 's' : ''} waiting for approval</b> (below).</p>` : ''}
${counts}
<section><h2>Stations</h2>${stations.length ? `<table><tr><th>Station</th><th>Last check-in</th><th>Version</th><th>Health</th><th>Messages today</th><th>Tamper</th><th>New errors</th><th>Batch</th><th></th></tr>${rows}</table>` : '<p class="muted">No stations yet. Make a code below and type it into the station\'s Manager (System \u203a Hub).</p>'}</section>
<section><h2>Unnamed stations</h2><p class="muted">Installs that report without a code (stable: basic; test: full). Removed 90 days after they were last seen.</p>${unnamed.length ? `<table><tr><th>Install</th><th>Last report</th><th>Version</th><th>Health</th><th>Messages today</th><th>New errors</th></tr>${unnamedRows}</table>` : '<p class="muted">None yet.</p>'}</section>
<section><h2>New error reports</h2>${errors.length ? `<table><tr><th>Station</th><th>Where</th><th>What</th><th>When</th></tr>${errRows}</table>` : '<p class="muted">None.</p>'}</section>
${helpSection}
${await stickLogsSection(env)}
${await libraryDownloadsSection(env)}
${releaseSection}
${noticeSection}
${signupSection}
${emailSection}
${outboxSection}
<section><h2>Add a station</h2><p>Makes a one-time <b>join code</b> for a <b>new</b> station, good for ${CODE_DAYS} days. The new station types it when it installs (the join line), or an existing station on its Manager (System \u203a Hub). For Batch on a station that has already joined, use the <b>Batch unlock code</b> button on its row instead.</p>
<form method="post" action="/admin/enroll"><label>Note for yourself <input name="label" maxlength="60" placeholder="e.g. gobox" required></label> <button>Make a code</button></form>
${codes.length ? `<table><tr><th>Note</th><th>Made</th><th>State</th></tr>${codeRows}</table>` : ''}</section>`);
}

async function logPage(env, id) {
  let st = await env.DB.prepare('SELECT * FROM stations WHERE id = ?').bind(cleanText(id, 40)).first();
  if (!st) {
    const i = await env.DB.prepare('SELECT * FROM installs WHERE id = ?').bind(cleanText(id, 40)).first();
    if (i) st = { id: i.id, name: `unnamed ${i.tier || ''} install ${i.id}` };
  }
  if (!st) return page('No such station', '<section><p>No such station. <a href="/admin">Back</a></p></section>');
  const logs = (await env.DB.prepare('SELECT received_at, kind, text FROM station_logs WHERE station_id = ? ORDER BY id DESC LIMIT 7').bind(st.id).all()).results || [];
  const body = logs.map((l) => `<section><h2>${esc(l.kind)} log, received ${esc(l.received_at)}</h2><pre style="white-space:pre-wrap">${esc(l.text)}</pre></section>`).join('');
  return page(`Log: ${st.name}`, `<h1>Log: ${esc(st.name)}</h1><p><a href="/admin">Back to the hub</a> \u00b7 newest first, last ${LOG_DAYS} days kept</p>${body || '<section><p class="muted">No logs yet. Only TEST stations send one, once a day.</p></section>'}`);
}

async function messagesPage(env, id) {
  const i = await env.DB.prepare('SELECT * FROM installs WHERE id = ?').bind(cleanText(id, 40)).first();
  if (!i) return page('No such install', '<section><p>No such install. <a href="/admin">Back</a></p></section>');
  const st = i.station_id ? await env.DB.prepare('SELECT name FROM stations WHERE id = ?').bind(i.station_id).first() : null;
  const ev = (await env.DB.prepare('SELECT * FROM message_events WHERE install_id = ? ORDER BY at DESC, id DESC LIMIT 2000').bind(i.id).all()).results || [];
  const byMsg = new Map();
  for (const e of ev) { if (!byMsg.has(e.msg)) byMsg.set(e.msg, []); byMsg.get(e.msg).push(e); }
  const rows = [...byMsg.entries()].map(([msg, list]) => {
    list.sort((a, b) => (a.at < b.at ? -1 : 1));
    const last = list[list.length - 1];
    const trouble = list.some((e) => /fail/.test(e.stage));
    const first = list[0];
    const steps = list.map((e) => `${esc(e.stage)} <span class="muted">${esc(e.at.slice(5, 16).replace('T', ' '))}</span>${e.detail ? ` <span class="${/fail/.test(e.stage) ? 'bad' : 'muted'}">(${esc(e.detail)})</span>` : ''}`).join(' \u2192 ');
    return `<tr><td><b>${esc(msg)}</b><br><span class="muted">${esc([first.form, first.precedence, last.winlink_id].filter(Boolean).join(' \u00b7 '))}</span></td><td>${trouble ? '<span class="bad">' + esc(last.stage) + '</span>' : esc(last.stage)}</td><td>${steps}</td></tr>`;
  }).join('');
  const name = st ? st.name : `unnamed ${i.tier || ''} install ${i.id}`;
  return page(`Messages: ${name}`, `<h1>Messages: ${esc(name)}</h1><p><a href="/admin">Back to the hub</a> \u00b7 by the station's own message number, newest first \u00b7 stages and times only, never the message \u00b7 kept ${DETAIL_DAYS} days</p>
<section>${rows ? `<table><tr><th>Message</th><th>Now</th><th>Stages</th></tr>${rows}</table>` : '<p class="muted">No messages reported yet.</p>'}</section>`);
}

// 2026.11.14: the family tree.  Every serial (installation ID) under the one it was made from, any number of
// generations.  Serials, station names and how each was installed only: never a site, place or call sign.
export async function familyPage(env) {
  const none = { results: [] };
  const origins = (await env.DB.prepare('SELECT * FROM install_origins').all().catch(() => none)).results || [];
  const installs = (await env.DB.prepare('SELECT id, station_id, created_at FROM installs').all().catch(() => none)).results || [];
  const stations = (await env.DB.prepare('SELECT id, name, cancelled_at FROM stations').all().catch(() => none)).results || [];
  const twins = (await env.DB.prepare('SELECT install_id, COUNT(*) AS n FROM install_machines GROUP BY install_id HAVING n > 1').all().catch(() => none)).results || [];
  const nameOf = Object.fromEntries(stations.map((s) => [s.id, s.cancelled_at ? s.name + ' (key cancelled)' : s.name]));
  const twinOf = Object.fromEntries(twins.map((r) => [r.install_id, r.n]));
  const nodes = new Map();
  const node = (id) => { if (!nodes.has(id)) nodes.set(id, { id, parent: '', method: '', station: '', seen: false, kids: [] }); return nodes.get(id); };
  for (const i of installs) { const n = node(i.id); n.seen = true; if (i.station_id) n.station = i.station_id; }
  for (const o of origins) {
    const n = node(o.install_id);
    n.seen = true; n.method = o.method; n.made = o.made_at;
    if (o.station_id && !n.station) n.station = o.station_id;
    if (o.parent_id && o.parent_id !== o.install_id) { n.parent = o.parent_id; node(o.parent_id); }
  }
  for (const n of nodes.values()) if (n.parent) nodes.get(n.parent).kids.push(n.id);
  const sortKey = (id) => { const n = nodes.get(id); return (n.made || '') + id; };
  for (const n of nodes.values()) n.kids.sort((a, b) => (sortKey(a) < sortKey(b) ? -1 : 1));
  const done = new Set();
  const line = (n) => {
    const name = n.station && nameOf[n.station] ? ` <b>${esc(nameOf[n.station])}</b>` : '';
    const how = n.method ? ` <span class="muted">\u00b7 ${esc(METHOD_LABELS[n.method] || n.method)}${n.made ? ' \u00b7 ' + esc(String(n.made).slice(0, 10)) : ''}</span>` : '';
    const unseen = n.seen ? '' : ' <span class="muted">(not seen by the hub: it never reported)</span>';
    const twin = twinOf[n.id] ? ` <span class="bad">same serial, two machines (${twinOf[n.id]})</span>` : '';
    return `<code>${esc(n.id)}</code>${name}${how}${unseen}${twin}`;
  };
  const draw = (id, depth) => {
    if (done.has(id) || depth > MAX_GENERATIONS) return '';
    done.add(id);
    const n = nodes.get(id);
    const kids = n.kids.map((k) => draw(k, depth + 1)).filter(Boolean).join('');
    return `<li>${line(n)}${kids ? `<ul>${kids}</ul>` : ''}</li>`;
  };
  const roots = [...nodes.values()].filter((n) => !n.parent).map((n) => n.id).sort((a, b) => (sortKey(a) < sortKey(b) ? -1 : 1));
  const families = roots.filter((id) => nodes.get(id).kids.length);
  const alone = roots.filter((id) => !nodes.get(id).kids.length);
  const trees = families.map((id) => draw(id, 0)).join('');
  const loops = [...nodes.keys()].filter((id) => !done.has(id) && !alone.includes(id)).map((id) => draw(id, 0)).join('');
  const made = [...nodes.values()].filter((n) => n.parent).length;
  return page('Family tree', `<h1>Family tree</h1><p><a href="/admin">Back to the hub</a> \u00b7 each station under the one it was made from (Share with a new server, a USB or Pi install stick, a copied card). Serials and station names only.</p>
<section><h2>Families</h2><p class="muted">${made} station${made === 1 ? '' : 's'} made from another; ${families.length} famil${families.length === 1 ? 'y' : 'ies'}.</p>${trees ? `<ul>${trees}</ul>` : '<p class="muted">None yet. A station made from another says so at its first check-in or report, even weeks later.</p>'}
${loops ? `<h2>Loops</h2><p class="warn">These name each other as parent (a mistake somewhere); shown once each.</p><ul>${loops}</ul>` : ''}</section>
<section><details><summary>Stations on their own (${alone.length}): not made from another, nothing made from them yet</summary><ul>${alone.map((id) => `<li>${line(nodes.get(id))}</li>`).join('')}</ul></details></section>`);
}

// 2026.11.13: one help request, with the station's report (escaped), Seen / Done; &download=1 gives it as a text file.
async function helpPage(env, idText, download) {
  const h = await env.DB.prepare('SELECT h.*, s.name AS sname, s.kind AS skind FROM help_requests h LEFT JOIN stations s ON s.id = h.station_id WHERE h.id = ?')
    .bind(Number(idText) || 0).first().catch(() => null);
  if (!h) return page('No such help request', '<section><p>No such help request. <a href="/admin">Back</a></p></section>');
  const ct = await contactOfStation(env, h.station_id);
  const d = await env.DB.prepare('SELECT * FROM help_details WHERE help_request_id = ?').bind(h.id).first().catch(() => null) || {};
  const files = (await env.DB.prepare('SELECT idx, name, type, size FROM help_files WHERE help_request_id = ? ORDER BY idx').bind(h.id).all()
    .catch(() => ({ results: [] }))).results || [];
  const head = [`Help request ${h.id} from ${h.sname || h.station_id}`, `Station ID: ${h.station_id}`, `Installation ID: ${h.install_id || '-'}`,
    `Version: ${h.version || '-'}`, `Received: ${h.received_at}${h.written_at ? ' (written ' + h.written_at + ')' : ''}`, `Sent by: ${h.role || '-'}`,
    `Contact: ${ct && (ct.name || ct.email) ? [ct.name, ct.email, ct.call_sign, ct.affiliation, ct.grp, ct.state].filter(Boolean).join(', ') : 'none yet'}`,
    ...(d.reply_to ? [`Reply to: ${d.reply_to}`] : []), ...(d.kind ? [`Kind of problem: ${HELP_KINDS[d.kind] || d.kind}`] : []),
    `Urgent: ${d.urgent ? 'yes' : 'no'}`, `Files: ${files.length}${d.files_expected > files.length ? ' (of ' + d.files_expected + '; the rest not arrived yet)' : ''}`, `State: ${h.state}`];
  if (download) {
    const text = [...head, '', 'Message:', h.message, '', h.report ? "The station's report:\n\n" + h.report : 'No report was included.', ''].join('\n');
    return new Response(text, { headers: { 'content-type': 'text/plain; charset=utf-8', 'cache-control': 'no-store',
      'content-disposition': `attachment; filename="help-request-${h.id}.txt"` } });
  }
  const btn = (action, label) => `<form class="inline" method="post" action="/admin/${action}"><input type="hidden" name="id" value="${esc(h.id)}"><button>${label}</button></form>`;
  return page(`Help request ${h.id}`, `<h1>Help request ${esc(h.id)}: ${esc(h.sname || h.station_id)}</h1><p><a href="/admin#help">Back to the hub</a> \u00b7 <a href="/admin/help?id=${esc(h.id)}&amp;download=1">Download as a text file</a></p>
<section><pre style="white-space:pre-wrap">${esc(head.join('\n'))}</pre>${h.state === 'new' ? btn('help-seen', 'Seen') + ' ' : ''}${h.state !== 'done' ? btn('help-done', 'Done') : ''}</section>
<section><h2>Message</h2><pre style="white-space:pre-wrap">${esc(h.message)}</pre></section>
${files.length ? `<section id="files"><h2>Files</h2>${files.map((f) => {
    const href = `/admin/help-file?id=${esc(h.id)}&amp;i=${esc(f.idx)}`;
    return `<div style="margin:0 0 1em">${f.type.startsWith('image/') ? `<a href="${href}"><img src="${href}" alt="${esc(f.name)}" style="max-width:320px;max-height:240px;border:1px solid #ccc"></a><br>` : ''}<a href="${href}">${esc(f.name)}</a> <span class="muted">(${Math.ceil(f.size / 1024)} KB)</span> · <a href="${href}&amp;download=1">download</a></div>`;
  }).join('')}</section>` : ''}
<section id="report"><h2>The station's report</h2>${h.report ? `<pre style="white-space:pre-wrap">${esc(h.report)}</pre>` : '<p class="muted">No report was included.</p>'}</section>`,
  "default-src 'none'; style-src 'unsafe-inline'; img-src 'self'; form-action 'self' https://*.cloudflareaccess.com; frame-ancestors 'none'");
}

// A form post must come from our own pages. 2026.11.2: with "no-referrer" browsers send "Origin: null" even for our
// own forms, so the pages now use "same-origin", and the browser's Sec-Fetch-Site header is accepted as well.
function sameOrigin(request) {
  const o = request.headers.get('origin');
  if (o && o !== 'null') return o === new URL(request.url).origin;
  return request.headers.get('sec-fetch-site') === 'same-origin';
}

async function admin(request, env, path) {
  if (!env.ACCESS_AUD) return new Response('Admin page is not set up yet (ACCESS_AUD missing).', { status: 503 });
  const who = await accessUser(request, env).catch(() => null);
  if (!who) return new Response('Sign in through Cloudflare Access first.', { status: 403 });
  if (request.method === 'GET' && path === '/admin') return adminPage(env, who);
  if (request.method === 'GET' && path === '/admin/log') return logPage(env, new URL(request.url).searchParams.get('station') || '');
  if (request.method === 'GET' && path === '/admin/family') return familyPage(env);
  if (request.method === 'GET' && path === '/admin/messages') return messagesPage(env, new URL(request.url).searchParams.get('install') || '');
  if (request.method === 'GET' && path === '/admin/help-file') return helpFileServe(env, new URL(request.url).searchParams);
  if (request.method === 'GET' && path === '/admin/help') {
    const q = new URL(request.url).searchParams;
    return helpPage(env, q.get('id') || '', q.get('download') === '1');
  }
  if (request.method !== 'POST') return new Response(null, { status: 303, headers: { location: '/admin' } });   // 2026.11.10
  if (!sameOrigin(request)) return new Response('That form came from another site; nothing changed.', { status: 403 });
  if (path === '/admin/notice-security') {      // 2026.11.14: two files, so it is read as multipart
    const why = await uploadSecurityNotice(request, env, who);
    return adminPage(env, who, why ? `<section class="warn">Not uploaded: ${esc(why)}</section>` : '<section>Security notice uploaded. Stations show it after their next check-in or report, once its signature checks out.</section>');
  }
  const f = await formData(request);
  if (!f) return new Response('Too big.', { status: 413 });
  if (path === '/admin/stick-logs-download') return stickLogsDownload(env, who, f);   // 2026.11.19.1
  if (path === '/admin/stick-logs-remove') return stickLogsRemove(env, who, f);
  if (path === '/admin/enroll') {
    const label = cleanText(f.get('label'), 60);
    if (!label) return adminPage(env, who, '<section class="warn">Give the code a note first.</section>');
    const code = newCode();
    const t = new Date();
    const exp = new Date(t.getTime() + CODE_DAYS * 86400 * 1000).toISOString().replace(/\.\d{3}Z$/, 'Z');
    await env.DB.prepare('INSERT INTO enroll_codes (code_hash, label, created_at, expires_at) VALUES (?, ?, ?, ?)')
      .bind(await sha256hex(normCode(code)), label, now(), exp).run();
    await log(env, who, 'enroll', label);
    return adminPage(env, who, `<section><h2>Code for ${esc(label)}</h2><p class="code">${esc(code)}</p><p>Write it down now: it is shown only this once. Good for ${CODE_DAYS} days, one station.</p></section>`);
  }
  if (path === '/admin/cancel') {
    const id = cleanText(f.get('station_id'), 40);
    if (f.get('confirm') !== 'CANCEL') return adminPage(env, who, '<section class="warn">Nothing changed: type CANCEL in the box to cancel a key.</section>');
    const r = await env.DB.prepare('UPDATE stations SET cancelled_at = ? WHERE id = ? AND cancelled_at IS NULL').bind(now(), id).run();
    await log(env, who, 'cancel', id);
    return adminPage(env, who, r.meta && r.meta.changes ? `<section>Key for ${esc(id)} cancelled. That station can no longer check in.</section>` : '<section class="warn">No such station (or already cancelled).</section>');
  }
  if (path === '/admin/batch-code') {
    const id = cleanText(f.get('station_id'), 40);
    const st = await env.DB.prepare('SELECT * FROM stations WHERE id = ? AND cancelled_at IS NULL').bind(id).first();
    if (!st) return adminPage(env, who, '<section class="warn">No such station.</section>');
    const code = newCode();
    const exp = new Date(Date.now() + CODE_DAYS * 86400 * 1000).toISOString().replace(/\.\d{3}Z$/, 'Z');
    await env.DB.prepare(`INSERT INTO batch_unlocks (station_id, code_hash, made_at, expires_at, used_at, state) VALUES (?, ?, ?, ?, NULL, 'code')
        ON CONFLICT (station_id) DO UPDATE SET code_hash = excluded.code_hash, made_at = excluded.made_at, expires_at = excluded.expires_at, used_at = NULL, state = 'code'`)
      .bind(id, await sha256hex('batch:' + normCode(code)), now(), exp).run();
    await log(env, who, 'batch-code', id);
    return adminPage(env, who, `<section><h2>Batch unlock code for ${esc(st.name)}</h2><p class="code">${esc(code)}</p><p>Shown only this once. It unlocks Batch on that station only, once, within ${CODE_DAYS} days: on its Manager, Public Messages, Batch, "I have an unlock code".</p></section>`);
  }
  if (path === '/admin/batch-lock') {
    const id = cleanText(f.get('station_id'), 40);
    await env.DB.prepare("UPDATE batch_unlocks SET state = 'locked' WHERE station_id = ?").bind(id).run();
    await log(env, who, 'batch-lock', id);
    return adminPage(env, who, `<section>Batch will be locked again on ${esc(id)} at its next check-in (once a day, or "Check in now" on its Hub card).</section>`);
  }
  if (path === '/admin/rename') {
    const id = cleanText(f.get('station_id'), 40);
    const name = cleanText(f.get('name'), 60);
    if (!name) return adminPage(env, who, '<section class="warn">Type the new name in the box first.</section>');
    const r = await env.DB.prepare('UPDATE stations SET name = ? WHERE id = ? AND cancelled_at IS NULL').bind(name, id).run();
    await log(env, who, 'rename', `${id} -> ${name}`);
    return adminPage(env, who, r.meta && r.meta.changes ? `<section>Renamed to <b>${esc(name)}</b>.</section>` : '<section class="warn">No such station.</section>');
  }
  if (path === '/admin/station-move') {      // 2026.11.14.2
    const id = cleanText(f.get('station_id'), 40);
    const st = await env.DB.prepare('SELECT * FROM stations WHERE id = ? AND cancelled_at IS NULL').bind(id).first();
    if (!st) return adminPage(env, who, '<section class="warn">No such station.</section>');
    const name = cleanText(f.get('name'), 80);
    const email = cleanText(f.get('email'), 120).toLowerCase();
    const call = cleanText(f.get('call'), 20).toUpperCase().replace(/\s+/g, '');
    const bad = [];
    if (!name) bad.push('Type the new owner\'s name.');
    if (!validEmail(email)) bad.push('Type an email address that works.');
    if (call && !validCall(call)) bad.push('That call sign does not look right.');
    if (f.get('confirm') !== 'MOVE') bad.push('Type MOVE in the box to move the station.');
    if (bad.length) return adminPage(env, who, `<section class="warn">Nothing changed: ${esc(bad.join(' '))}</section>`);
    const old = await contactOfStation(env, id);
    // Affiliation, group and state stay as they were; news is off until the new owner ticks it on the station.
    const c = { name, email, call, affiliation: old ? old.affiliation : '', group: old ? old.grp : '', state: old ? old.state : '', news: false };
    await saveContact(env, id, c, 'moved', now(), 'moved', who);
    await log(env, who, 'station-move', id);
    return adminPage(env, who, `<section>${esc(st.name)} now has <b>${esc(name)}</b> (${esc(email)}) as its owner. The old contact is kept under the station as an earlier owner. The station shows the new contact after its next check-in. No email was sent.</section>`);
  }
  if (path === '/admin/code-cancel') {
    const h = cleanText(f.get('code'), 80);
    const r = await env.DB.prepare('UPDATE enroll_codes SET expires_at = ? WHERE code_hash = ? AND used_at IS NULL').bind('2000-01-01T00:00:00Z', h).run();
    await log(env, who, 'code-cancel', '');
    return adminPage(env, who, r.meta && r.meta.changes ? '<section>That join code is cancelled: it can no longer be used.</section>' : '<section class="warn">That code was already used or gone.</section>');
  }
  if (path === '/admin/approval') {
    const m = f.get('mode') === 'auto' ? 'auto' : 'manual';
    await setHubSetting(env, 'approval', m);
    await log(env, who, 'approval', m);
    return adminPage(env, who, `<section>Approval is now <b>${m === 'auto' ? 'automatic' : 'I approve each one'}</b>.</section>`);
  }
  if (path === '/admin/signup-approve') {
    const id = Number(f.get('signup_id')) || 0;
    const code = await approveSignup(env, id, who, new URL(request.url).origin);
    return adminPage(env, who, code ? '<section>Approved. The join code was made and emailed (or is in the Outbox below if there is no mail service yet).</section>' : '<section class="warn">That request was not waiting any more.</section>');
  }
  if (path === '/admin/signup-decline') {
    const id = Number(f.get('signup_id')) || 0;
    const r = await env.DB.prepare("UPDATE signups SET status = 'declined', decided_at = ?, decided_by = ? WHERE id = ? AND status = 'waiting'").bind(now(), who, id).run();
    await log(env, who, 'signup-decline', String(id));
    return adminPage(env, who, r.meta && r.meta.changes ? '<section>Declined. No code was made and no email sent.</section>' : '<section class="warn">That request was not waiting any more.</section>');
  }
  if (path === '/admin/outbox-remove') {
    await env.DB.prepare('DELETE FROM outbox WHERE id = ? AND sent_at IS NULL').bind(Number(f.get('id')) || 0).run();
    await log(env, who, 'outbox-remove', '');
    return adminPage(env, who);
  }
  if (path === '/admin/help-seen' || path === '/admin/help-done') {
    const id = Number(f.get('id')) || 0;
    const t = now();
    const done = path === '/admin/help-done';
    const r = done
      ? await env.DB.prepare("UPDATE help_requests SET state = 'done', done_at = ?, seen_at = COALESCE(seen_at, ?) WHERE id = ? AND state <> 'done'").bind(t, t, id).run()
      : await env.DB.prepare("UPDATE help_requests SET state = 'seen', seen_at = ? WHERE id = ? AND state = 'new'").bind(t, id).run();
    await env.DB.prepare(`UPDATE alerts SET seen_at = COALESCE(seen_at, ?)${done ? ', cleared_at = COALESCE(cleared_at, ?)' : ''} WHERE key = ?`)
      .bind(...(done ? [t, t] : [t]), 'help:' + id).run();
    await log(env, who, done ? 'help-done' : 'help-seen', String(id));
    return adminPage(env, who, r.meta && r.meta.changes ? `<section>Help request ${esc(id)} marked <b>${done ? 'done' : 'seen'}</b>. The station sees it after its next check-in.</section>` : '<section class="warn">Nothing changed (already marked).</section>');
  }
  if (path === '/admin/alert-seen') {
    const id = Number(f.get('id')) || 0;
    const t = now();
    const a = await env.DB.prepare('SELECT * FROM alerts WHERE id = ?').bind(id).first();
    await env.DB.prepare('UPDATE alerts SET seen_at = ? WHERE id = ? AND seen_at IS NULL').bind(t, id).run();
    if (a && a.kind === 'help') await env.DB.prepare("UPDATE help_requests SET state = 'seen', seen_at = ? WHERE id = ? AND state = 'new'").bind(t, Number(String(a.key).slice(5)) || 0).run();
    if (a && a.kind === 'error' && a.station_id) await env.DB.prepare('UPDATE error_reports SET seen_at = ? WHERE station_id = ? AND seen_at IS NULL').bind(t, a.station_id).run();
    await log(env, who, 'alert-seen', String(id));
    return adminPage(env, who);
  }
  if (path === '/admin/alert-unseen') {
    // 2026.11.14.1: "Needs a look again": back on the red count.  Only while the problem is still open; no email.
    const id = Number(f.get('id')) || 0;
    const r = await env.DB.prepare('UPDATE alerts SET seen_at = NULL WHERE id = ? AND seen_at IS NOT NULL AND cleared_at IS NULL').bind(id).run();
    await log(env, who, 'alert-unseen', String(id));
    return adminPage(env, who, r.meta && r.meta.changes ? '<section>Back on the red count. No email is sent.</section>' : '<section class="warn">Nothing changed (it has cleared, or it is already on the count).</section>');
  }
  if (path === '/admin/notice-news') {
    const why = await makeNewsNotice(env, f, who);
    return adminPage(env, who, why ? `<section class="warn">${esc(why)}</section>` : '<section>News notice signed and saved. Stations show it after their next check-in or report.</section>');
  }
  if (path === '/admin/notice-withdraw') {
    const r = await env.DB.prepare('UPDATE notices SET withdrawn_at = ? WHERE id = ? AND withdrawn_at IS NULL').bind(now(), Number(f.get('id')) || 0).run();
    await log(env, who, 'notice-withdraw', String(f.get('id') || ''));
    return adminPage(env, who, r.meta && r.meta.changes ? '<section>Withdrawn: stations drop it at their next check-in or report.</section>' : '<section class="warn">Nothing changed.</section>');
  }
  if (path === '/admin/news-key-new') {
    if (f.get('confirm') !== 'NEW KEY') return adminPage(env, who, '<section class="warn">Nothing changed: type NEW KEY in the box to make a new news key.</section>');
    const key = await newNewsKey(env, who);
    return adminPage(env, who, `<section><h2>New news key</h2><p>Stations refuse news until they get a security notice with this line in its header (sign it offline, as in docs/RELEASING.md):</p><pre class="mail">News-key: ${esc(key.pub)}</pre></section>`);
  }
  if (path === '/admin/release-stop' || path === '/admin/release-resume') {
    const channel = CHANNELS.includes(f.get('channel')) ? f.get('channel') : '';
    const tag = cleanText(f.get('tag'), 40);
    if (!channel || !TAG_RE.test(tag) || !tag.startsWith(channel + '-')) {
      return adminPage(env, who, '<section class="warn">Nothing changed: the tag must look like test-2026.11.9 (or stable-..., rd-...), on its own channel.</section>');
    }
    const stop = path === '/admin/release-stop';
    if (stop) {
      await env.DB.prepare(`INSERT INTO release_stops (channel, tag, stopped_at, stopped_by, resumed_at) VALUES (?, ?, ?, ?, NULL)
          ON CONFLICT (channel, tag) DO UPDATE SET stopped_at = excluded.stopped_at, stopped_by = excluded.stopped_by, resumed_at = NULL`).bind(channel, tag, now(), who).run();
    } else {
      await env.DB.prepare('UPDATE release_stops SET resumed_at = ? WHERE channel = ? AND tag = ? AND resumed_at IS NULL').bind(now(), channel, tag).run();
    }
    _resetLatestCache();
    await log(env, who, stop ? 'release-stop' : 'release-resume', tag);
    return adminPage(env, who, stop ? `<section><b>${esc(tag)}</b> is no longer offered. Stations are offered the release before it on ${esc(channel)} (or nothing); one that shows the Update button drops it at its next check.</section>`
      : `<section><b>${esc(tag)}</b> is offered again on ${esc(channel)}.</section>`);
  }
  if (path === '/admin/daily-summary') {
    const m = f.get('mode') === 'off' ? 'off' : 'on';
    await setHubSetting(env, 'daily_summary', m);
    await log(env, who, 'daily-summary', m);
    return adminPage(env, who, `<section>The daily summary email is now <b>${m}</b>.</section>`);
  }
  if (path === '/admin/seen') {
    const id = cleanText(f.get('station_id'), 40);
    await env.DB.prepare('UPDATE error_reports SET seen_at = ? WHERE station_id = ? AND seen_at IS NULL').bind(now(), id).run();
    await env.DB.prepare("UPDATE alerts SET seen_at = ? WHERE station_id = ? AND kind IN ('error', 'red') AND seen_at IS NULL").bind(now(), id).run().catch(() => null);
    await log(env, who, 'seen', id);
    return adminPage(env, who);
  }
  return new Response('Not here.', { status: 404 });
}

// ---------- router ----------
export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const path = url.pathname.replace(/\/+$/, '') || '/';
    try {
      if (path === '/admin' || path.startsWith('/admin/')) return await admin(request, env, path);
      if (path === '/signup' && (request.method === 'GET' || request.method === 'POST')) return await signup(request, env, url);
      if (path === '/signup/delete' && (request.method === 'GET' || request.method === 'POST')) return await signupLink(request, env, url, 'delete');
      if (path === '/signup/news-off' && (request.method === 'GET' || request.method === 'POST')) return await signupLink(request, env, url, 'news');
      if (path === '/api/v1/ping' && request.method === 'GET') return json({ ok: true, hub: 'emcomm-hub', version: HUB_VERSION });
      if (path === '/api/v1/register' && request.method === 'POST') return await register(request, env);
      if (path === '/api/v1/checkin' && request.method === 'POST') return await checkin(request, env);
      if (path === '/api/v1/log' && request.method === 'POST') return await stationLog(request, env);
      if (path === '/api/v1/stick-log/have' && request.method === 'POST') return await stickLogHave(request, env);
      if (path === '/api/v1/stick-log' && request.method === 'POST') return await stickLog(request, env);
      if (path === '/api/v1/batch-unlock' && request.method === 'POST') return await batchUnlock(request, env);
      if (path === '/api/v1/report' && request.method === 'POST') return await report(request, env);
      if (path === '/api/v1/help' && request.method === 'POST') return await helpRequest(request, env, url);
      if (path === '/api/v1/help-file' && request.method === 'POST') return await helpFile(request, env);
      if (path === '/api/v1/signup-request' && request.method === 'POST') return await signupRequest(request, env, url);
      if (path === '/api/v1/release' && request.method === 'GET') return await release(request, env, url);
      if (path === '/api/v1/latest' && request.method === 'GET') return await latest(request, env, url);
      if (path === '/api/v1/bootstick' && request.method === 'GET') return await bootstickImage(request, env, url);
      if (path === '/get-server.sh' && request.method === 'GET') return await installer(env, url);
      if (path === '/join' && request.method === 'GET') return joinScript(url);
      if (path === '/card' && request.method === 'GET') return await cardFile(env, url);
      if (path === '/') return new Response('Emcomm hub. Stations check in here; nothing to see.\n', { headers: { 'content-type': 'text/plain; charset=utf-8' } });
      return path.startsWith('/api/') ? problem(404, 'no such address') : new Response('Not here.\n', { status: 404 });
    } catch (e) {
      console.error('hub error', e && e.stack ? e.stack : e);
      return path.startsWith('/api/') ? problem(500, 'hub problem; try again later') : new Response('Hub problem; try again later.', { status: 500 });
    }
  },
  // Optional Cron Trigger (Worker > Settings > Trigger events): the keeping rules and (2026.11.13) the daily work
  // (token reminder, daily summary) run once a day even with no traffic.  The daily work still runs once a day only.
  async scheduled(event, env, ctx) {
    ctx.waitUntil(tidy(env, true).catch((e) => console.error('tidy failed', e))
      .then(() => dailyWork(env, HUB_ORIGIN)).catch((e) => console.error('daily work failed', e)));
  },
};
