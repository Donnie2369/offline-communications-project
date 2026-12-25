# Emcomm hub (hub.hamradiocomms.org)

The meeting point on the internet for the project's stations. Version 2026.11.14.4 (8 Nov 2026; earlier 2026.11.5, 6 Nov 2026; first build 2026.11.0, 28 Oct). 2026.11.2 fixes the admin forms; 2026.11.3 shows a switched-off tamper check as "off"; 2026.11.4 hands out the installer (/get-server.sh) so testers can install with a join code. 2026.11.5: every install reports, code or not (/api/v1/report: stable = basic, test = full, joined = most detail), message tracking by message number (stages and times only), "Unnamed stations", station counts and a release warning on /admin, /admin/messages, and keeping rules (detail 90 days, daily totals 2 years) applied once a day; needs `migrations/0003_installs_messages.sql`.

2026.12.25 (25 Dec 2026): the sign-up page offers Stable and Field Test (R&D is by a code from the project team), and a copied card's own request for a code is limited per internet address as well as per serial (10 a day, counted together with the sign-up page). No database change. Deploy: paste `src/index.js`.

2026.11.14.4 (8 Nov 2026): the sign-up page asks about the group in three clear steps: Affiliation, then "If Other: what kind of group?" (greyed out unless Affiliation is Other; then it opens and must be filled in), then "Name of your group or agency (optional)", for example Simi Valley ACS or Ventura County ARES. Without scripts the box stays open and is still only needed for Other. Same stored fields; no database change. Deploy: paste `src/index.js`.

2026.11.14.3 (8 Nov 2026): the sign-up thank-you pages also say to look in the junk or spam folder for the email. No database change. Deploy: paste `src/index.js`.

2026.11.11 (7 Nov 2026): `GET /api/v1/latest` tells a joined station the newest version on its channel (`winlink_forms/VERSION`) and its "What's new and fixed" list (`docs/WHATS-NEW.md`), so the station's Manager can show the update pill. No database change. Deploy: paste `src/index.js` as usual.
2026.11.12 (8 Nov 2026): **sign-up for a join code.**
- A public page, https://hub.hamradiocomms.org/signup: name, email, call sign (needed for ACS, ARES, RACES, radio clubs
  and ham operators), affiliation, group or agency, state, a news tick and Stable or Test updates. Turnstile (the
  "are you a person" check) and a limit: one waiting request per email, 5 a day from one address.
- Approval: **I approve each one** (the default) or **Automatic**, switched in the Sign-ups part of /admin. Waiting
  requests are listed there with **Approve** and **Decline**; each new one also sends you a short email.
- Approve makes a join code like **Make a code**, but it works once, within **24 hours**, and is recorded with the email
  it went to. It is emailed: plain text, the code and "type it where the install asks". Never an install link or a file.
- With no mail service yet, nothing fails: each email waits in **Outbox (not sent: no mail service yet)** on /admin.
  Copy it into your own email, send it, press **Sent by hand**.
- Every email has **Delete my details** (and **Stop news emails** when news was ticked). The link asks first, then does it.
- A joined station can send a contact (from its Hub card) with its check-in; it shows under the station on /admin.
- Deploy: run `migrations/0005_signup.sql` once (step 1 below), set the settings below, then paste `src/index.js`.
- Settings (Workers › emcomm-hub › Settings › Variables and Secrets). All can wait: without them the page still works.
  - `TURNSTILE_SITE_KEY` (plain) and `TURNSTILE_SECRET` (Secret): from Cloudflare › Turnstile › Add widget, for
    hub.hamradiocomms.org. Without them the check is skipped.
  - `MAIL_API_KEY` (Secret): the key from the mail service (Resend). Without it emails wait in the Outbox.
  - `MAIL_FROM` (plain): the sending address, a no-reply address on hamradiocomms.org once the domain is set up in Resend.
  - `MAIL_REPLY_TO` (plain): where replies go (your own address). Leave it out to use `MAIL_TO_OWNER`.
  - `MAIL_TO_OWNER` (plain): where the "sign-up waiting" emails go. Leave it out to use the first `ADMIN_EMAILS`.
  - `APPROVAL` (plain, optional): `manual` or `auto`. The switch on /admin wins once it has been used.

2026.11.13 (8 Nov 2026): **Get help, and alerts to you by email.**
- **Get help:** a station's Manager (System tab) sends a help request: what is wrong, and the station's report if
  ticked (no passwords; phone numbers and emails blanked on the station). At most 2 MB. A station that has not joined,
  or has no internet, keeps it and sends it at its next check-in.
- **Help requests** on /admin: station name, station ID and installation ID, version, the contact's affiliation and
  email (from the sign-up or the station's Hub card), the message and a link to the report. **Seen** and **Done**; the
  station's card shows them after its next check-in.
- **Emails to you at once** (to `MAIL_TO_OWNER`; in the Outbox while there is no mail service):
  - a help request;
  - a station turning red (a FAIL in its check-in, none in the one before);
  - a new error report from a joined station (warnings are left for the daily summary);
  - a possible bad release: the same error on 3 or more stations within 24 hours, on a version first seen in the last 7 days.
- **One email per problem:** it is not emailed again while it lasts, Seen or not. When it clears (the station stops
  reporting it), it goes off the list; if it comes back, that is a new email.
- **N need a look** in red at the top of /admin, with the list under it: **Seen** takes one off.
- **Daily summary** email: check-ins, warnings, new sign-ups, help requests, quiet stations (a go box, Pi kit or laptop
  only if its last check-in had warnings or failures: kits are packed away between events). On by default; switch it
  in **Emails to you** on /admin.
- **GitHub token reminder** 10 days before the date in `GITHUB_TOKEN_EXPIRES`, with the steps to renew it.
- The daily work runs from the Cron Trigger (step 1 below) and from the first check-in of the day, once a day either way.
- Deploy: export the database, run `migrations/0006_help_alerts.sql` once (step 1 below), add the setting below, then
  paste `src/index.js`.
- New setting (plain variable): `GITHUB_TOKEN_EXPIRES` = the day the GitHub token runs out, year-month-day
  (e.g. `2027-02-03`). Without it there is no reminder. Change it each time you make a new token.

2026.11.14 (8 Nov 2026): **station serials and the family tree.**
- A station's **serial** is its installation ID (in_ and 16 letters and numbers). Its Manager shows it on the System tab.
- Each station says how it was installed (from the hub with a join code, copied from another station with Share with a
  new server, from a USB or Pi install stick, a copied card, from GitHub or a file) and the serial of the station it was
  made from. It is sent once with a check-in or report (and again if it changes), so a station installed with no
  internet says so weeks later. The hub keeps it for every serial, also after an unnamed install is removed.
- **Family tree** (link at the top of /admin, or /admin/family): every station under the one it was made from, any
  number of generations. Serials and station names only, never a site, place or call sign. A parent that never
  reported is shown as "not seen by the hub".
- A station with no contact of its own is offered the **affiliation and group** of the nearest station above it in the
  tree that has a contact (never its name or email). Its Hub card fills them into its contact form, or into the
  sign-up page: /signup now takes `?affiliation=...&group=...` as the starting choice.
- **Same serial, two machines** (a copied SD card or disk): each station sends a scrambled fingerprint of its own board
  or computer (a hash; its serial number never leaves it). When a second machine uses a serial, it is listed under
  **Same serial, two machines** on /admin, one alert and one email go to you (like the other alerts), and that newer
  machine is told to make its own serial. It then lists the old serial as its parent, method "copied card". A joined
  copy still uses the first station's key: give it its own join code.
- **Notices to stations** (also 2026.11.14), shown inside each station's Manager: a line at the top of its pages for
  its admins (until dismissed) and a Notices list on its Hub card. A station shows a notice only when the signature
  checks out; anything else is not shown, and is logged on the station.
  - **News:** type a title and a short text in **Notices to stations** on /admin, choose all, test or stable stations,
    press **Send the news notice**. The hub signs it with its own news key (made the first time, kept in the database;
    only its public half leaves the hub). Each station keeps the first news key it hears and refuses a different one.
  - **Security notices:** written and signed offline with the release key, exactly like a release, then uploaded as two
    files (the notice and its .minisig). The steps are in `docs/RELEASING.md` ("Security notices"). Each station checks
    them with the release keys it already trusts (`setup/release-keys.pub`).
  - **Withdraw** stops handing a notice out (stations drop it at their next check-in). **Make a new news key** (only if
    the old one may have leaked; type NEW KEY): every news notice is signed again with it, and stations take it once a
    security notice carries the `News-key: ...` line the page shows.
  - Every check-in, report and join answer carries `news_key` and `signed_notices` for the station's channel (newest
    20).
- **Stop offering this release** (also 2026.11.14), in **Releases on offer** on /admin: the newest releases on each
  channel, with **Stop offering this release** beside the one offered now (or type a tag). `/api/v1/latest` and
  `/api/v1/release` then skip it: stations are offered the release before it on that channel, or nothing (never the
  unsigned branch head); a station showing the Update button drops it at its next check. **Resume** offers it again.
- Deploy: export the database, run `migrations/0007_family_tree.sql` and `migrations/0008_notices.sql` once each
  (step 1 below; both safe to run twice), then paste `src/index.js`. No new settings.

2026.11.14.1 (8 Nov 2026): **seen, still happening; a copied card's own join code; the not-joined installs listed.**
- **N seen, still happening** in grey beside the red **N need a look** on /admin: problems you marked **Seen** that
  the station still reports at its latest check-in. The list under it shows the station, the problem, when it was first
  seen and last reported. They are never emailed again; **Needs a look again** puts one back on the red count (no
  email). When the station stops reporting it, it goes off the list.
- **A copied card asks for its own join code** from its own Manager (its Hub card): name, email, call sign, affiliation,
  group, state, news. It arrives as an ordinary sign-up under **Waiting for approval**, marked "Copied card: a copy of
  ... ; its own serial ...", and you get the usual "Sign-up waiting" email. Approve emails the code to the address typed
  in (one use, 24 hours, for that email). When the copy joins with it, it becomes its own station and its serial goes
  with it in the family tree. With no internet at the time, the request comes with the copy's next check-in or report.
- **The daily summary lists each install that has not joined** (reported in the last 24 hours): serial, test or stable,
  kind, version, how it was installed, the station it was made from, first and last seen. The admin page's Unnamed
  stations shows the first-seen time too.
- Deploy: export the database, run `migrations/0009_copy_signup.sql` once (step 1 below; safe to run twice), then paste
  `src/index.js`. No new settings.

2026.11.14.2 (8 Nov 2026): **change a station's contact; move a station to a new owner.**
- **A station's contact can be changed** on its own Hub card (Contact for this station, Change contact) after it was
  first sent. The new one comes with the station's next check-in and replaces the contact under the station. The old
  one is kept, listed under the station as **Earlier contact details** (a sign-up's old email is kept there, not lost).
- **Move station to a new owner** (under each station on /admin, last column): the new owner's name, email and call
  sign, type MOVE, press **Move**. It replaces the station's contact and keeps the old one, listed under the station as
  **Earlier owners**. The station key, serial and family tree do not change. Affiliation, group and state stay as they
  were; news is off until the new owner ticks it. **No email is sent**: contact the new owner yourself. The station's
  Manager shows the new contact after its next check-in (until then the hub does not take a contact sent by the
  station, so an old one typed before the move cannot undo it).
- **Delete my details** also removes that person from the earlier contacts.
- Deploy: export the database, run `migrations/0010_contact_history.sql` once (step 1 below; safe to run twice), then
  paste `src/index.js`. No new settings.

## 2026.11.19.1: boot stick logs

- A boot stick keeps its laptop's log; a station it is plugged into collects the logs and sends them at its next
  check-in (it first asks which the hub already has, so the same log is never sent twice). Each stick's sync record
  (one line per station that collected from it) comes along and shows where the stick has been.
- Admin page, **Boot stick logs**: how many are kept and how many are not downloaded yet. **Download new logs** gives one
  zip: folders by station, stick and day, plus `summary.csv` (one line per log) and `sync-history.csv` (where each stick
  has been; DAMAGED marks a line changed after it was written). Save it in the Server Project logs folder. Downloading
  marks the logs downloaded. **Download all kept** (optionally one stick) gives everything again. **Remove downloaded
  logs** (type REMOVE) frees the space; logs not yet downloaded are never removed, and nothing is removed by age.
- The daily summary says how many logs wait to be downloaded, and warns when they take more than 300 MB.
- Deploy: export the database, run `migrations/0011_stick_logs.sql` once (step 1 below; safe to run twice), then paste
  `src/index.js`. No new settings. A station on an older hub keeps its logs and says the hub does not take them yet.

## 2026.11.22.1: library downloads

- A station's check-in (or report) carries, for each library book finished since the last one: the book's file name,
  shelf, size, how long it took start to finish, time spent downloading, average speed and retries. Each is sent once.
- Admin page, **Library downloads**: the last 30, with station, book, size, time taken, average speed and retries.
  Kept 2 years. No messages or names of people.
- Deploy: export the database, run `migrations/0012_library_downloads.sql` once (step 1 below; safe to run twice), then
  paste `src/index.js`. No new settings. Until the migration is run, check-ins still work; the downloads just are not kept.

Plan: project note `hub-cloudflare-plan-20261027.md`. Set-up so far: `hub-cloudflare-setup-20261027.md`.

## What it does now
- A station joins with a **one-time code** that the owner makes on the admin page. The station gets its own key.
- Each station **checks in** once a day. It sends its version, test/stable, health counts, tamper status and error reports,
  and (2026.11.1) who it is: shelter (site) name and place, call sign, tactical call sign, the call sign Pat uses.
- **TEST stations** also send a daily log (the system monitor's health report, phone numbers and emails blanked). Kept 30 days;
  a **log** link beside each test station on the admin page.
- **Downloads** (2026.11.1): a joined station asks for the software on its channel (test = branch dev, stable = branch
  stable) and gets a link that works for a few minutes. The repo stays private: the hub holds a read-only GitHub token.
- **the owner's page** at https://hub.hamradiocomms.org/admin (Cloudflare Access login) shows:
  - every station and its last check-in ("late" after 2 days);
  - new error reports, with a **Seen** button;
  - **Make a code**;
  - **Cancel key**, for a lost or stolen server (type CANCEL).
- It never holds evacuee names, messages, passwords or files. (A help request's report is text the station makes, with no passwords, and phone numbers and emails blanked.)

## Not built yet
- Updating from the hub (update-server). Installing with a join code works since 2026.11.4 (get-server.sh --join).
- The catalog.
The station side is in the Manager: `winlink_forms/hub_client.py`, the System › Hub card (5 Nov 2026).

## Putting it on Cloudflare (the owner does the clicks; about 15 minutes)
1. **Make the tables.** Storage & databases › D1 › emcomm-hub-db › Console. Paste all of `migrations/0001_start.sql` and press Execute. Nothing shows until it is done (a few seconds). Then the same with `migrations/0002_station_details_logs.sql` (once only: running it twice says "duplicate column", which is harmless), then `migrations/0003_installs_messages.sql` (safe to run twice), `migrations/0004_batch_unlock.sql`, and (2026.11.12) `migrations/0005_signup.sql` (once only: its last three lines say "duplicate column" if run again, which is harmless; export the database first), then (2026.11.13) `migrations/0006_help_alerts.sql` (once only: its two ALTER lines say "duplicate column" if run again, which is harmless; export the database first), then (2026.11.14) `migrations/0007_family_tree.sql` and `migrations/0008_notices.sql` (both safe to run twice; export the database first), then (2026.11.14.1) `migrations/0009_copy_signup.sql` (safe to run twice; export the database first), then (2026.11.14.2) `migrations/0010_contact_history.sql` (safe to run twice; export the database first), then (2026.11.19.1) `migrations/0011_stick_logs.sql` (safe to run twice; export the database first), then (2026.11.22.1) `migrations/0012_library_downloads.sql` (safe to run twice; export the database first). Optional: Worker › Settings › Trigger events › Cron `17 9 * * *` so the keeping rules, the token reminder and the daily summary run daily even with no traffic.
2. **Connect the database.** Workers › emcomm-hub › Settings › Bindings › Add › D1 database. Variable name `DB`, database `emcomm-hub-db`.
3. **Two settings.** In the same Settings page, under Variables and Secrets:
   - `ACCESS_TEAM` = `emcomm-hub`.
   - `ACCESS_AUD` = the "Application Audience (AUD) Tag". It is under Zero Trust › Access › Applications › hub › Overview.
   - `ADMIN_EMAILS` = your email. More than one? Separate them with commas.
   - Without ACCESS_AUD, the admin page stays shut.
   - For downloads (2026.11.1): `GITHUB_REPO` = `Donnie2369/Offline-Communications-Project` (a plain variable), and
     `GITHUB_TOKEN` = a fine-grained GitHub token for that one repository, **Contents: Read-only**, as a **Secret** (Type:
     Secret, so nobody can read it back). Never paste the token anywhere else. Without them, stations are told
     "downloads are not set up on the hub yet"; check-ins still work.
4. **The program.** Workers › emcomm-hub › Edit code. Replace everything with `src/index.js`, then Deploy.
5. **Check:**
   - https://hub.hamradiocomms.org/api/v1/ping shows `"ok":true` with no login.
   - /admin asks you to sign in, then shows "No stations yet".

## Tests (on any computer with Node 22 or newer; no internet, about 2 seconds)
    cd hub && node --test test/*.test.mjs
They use Node's own SQLite in place of D1 and a made-up Access key.
