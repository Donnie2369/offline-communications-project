# Batched RRI welfare traffic

> **Changed 2026-10-12.** Batch files are now grouped by **precedence**, never
> mixing two in one file; regions are mixed, and inside a file messages are
> sorted by region, then state (Steve, NTS, and his RRI Radiogram Batch
> Loader, which reads one precedence per file from line 2). The batch size
> (10, 25, 50, 75 or 100) and the precedence of public messages (TEST W by
> default) are set by an admin on the Manager's General tab. **There is no
> timer any more:** a full file is built at once, a part-filled one only when
> an operator presses Build. Waiting messages turn yellow at 15 minutes and
> red at 30 on Waiting to Send, the Batch console and the tab's badge.
> `RRI_BATCH_MAX_AGE_MIN` is no longer read. A batch placed in Pat's outbox
> travels as `QTC <count> 1 <precedence>` with the loader's body, and is
> matched to its pickup by the attached file's name. Where the text below
> says otherwise, this note wins.


One radiogram per Winlink Express message is the bottleneck. For every message
the radio operator opens a message pane, opens the Welfare Radiogram form,
imports a file, posts to the outbox, and starts again. At ten messages that is
tedious; at two hundred, which is what a real Seattle Hub intake looks like on
day two, it does not happen at all.

This is the batched path. The public files messages into a queue on the server,
and the queue is packed into BPQ batch files, one folder per destination region.
Nothing is retyped, and nobody has to be present at the moment a message is
filed. For now the files stay in that folder (phase 1, below); handing them on
automatically — to the radio laptop, or straight to a BPQ mail server — is the
next step.

## The thing worth knowing first

The batch file the RRI Batch File Creator produces is **not a Winlink
attachment**. Look at what it emits:

```
ST 98101@NTSWA < KJ7ABC
W SEATTLE 206 555
1 W KJ7ABC 5 SEATTLE WA 1830Z SEP 5
JOHN DOE
SEATTLE WA 98101
206 555 1234
BT
I AM SAFE AND WELL
BT
JANE DOE
/EX
```

`ST` is the FBB/BPQ BBS "send traffic" command and `/EX` ends message entry. The
file is a **script of BBS commands**. Feed it to a BPQ32 or LinBPQ node and the
node routes every message independently off its own `ST` line, using the NTS
digital network's own forwarding tables.

Two consequences follow, and they are the whole design:

1. **No liaison operator decides anything.** The email proposal has a human
   picking a region folder and sending it to the Region *n* liaison over
   Winlink. With BPQ, `98101@NTSWA` routes itself. The grouping of messages into
   files becomes a matter of file size and legibility, not routing.

2. **A batch file may safely mix destinations.** Each `ST` line stands alone. We
   still group by region, because a file labelled `RRI-Region7` is easier for a
   human to reason about and because it keeps the Winlink-liaison route open as
   a fallback — but nothing downstream depends on the grouping.

So the "Windows router that routes messages to different institutions" already
exists and is called **BPQ32** (Windows) / **LinBPQ** (Linux, Raspberry Pi —
same codebase, John Wiseman G8BPQ). It is a node, a BBS with NTS routing, and an
SMTP/POP3 gateway in one.

## Phase 1: files in a folder (`RRI_DELIVERY=folder`, the default)

The form files each message into the queue, and the queue is packed into BPQ
batch files that are written to the outbox folder and **left there**. Nothing is
sent anywhere: no pickup API, no SMTP, no agent. Getting the files to the radio
is, for now, a person's job — copy them off the server, or share the folder.

```
submissions/rri/outbox/            ← RRI_OUTBOX_DIR: nothing but batch files
├── RRI-Region1/
│   └── KJ7ABC_20260913-1502Z_3msg_276782.txt
├── RRI-Region7/
│   └── KJ7ABC_20260913-1545Z_1msg_9f03ab.txt
└── …
```

One folder per RRI region, as in the email proposal; up to `RRI_BATCH_MAX` (10)
radiograms per file; callsign and UTC time first in the name, as the RRI batch
creator names its files. The queue, the message counter and each batch's
bookkeeping live beside the folder, never in it, so the folder can be shared as
it stands. In the production stack `submissions/` is the host directory
`/home/kj6ttn/docker/auxcomm/data/forms/submissions`, so the outbox is
`…/submissions/rri/outbox` there.

Ten per file is RRI's own guidance — comfortable for an HF Winlink transmission
— but there is no significant limit: a hub operator reports processing a batch
of a hundred radiograms. `RRI_BATCH_MAX` can be raised for a busy event without
touching anything else.

What makes it safe to leave running:

* **A background pass every `RRI_TICK_SECONDS` (60).** A region's batch is built
  when it reaches `RRI_BATCH_MAX` messages, which is checked as messages arrive,
  or when its oldest message reaches `RRI_BATCH_MAX_AGE_MIN` (30), which needs a
  clock. Without the pass, the last message of a quiet evening would sit
  unbatched until the next one arrived.
* **One number per message and one batch per message, under load.** Gunicorn
  runs four processes with four threads each. Numbering and batch building are
  serialised with `flock()`, and the public form never waits on batching: if
  another worker holds the queue, the message is picked up by that worker or by
  the next pass.
* **A missing outbox folder is a fault, not a delivery.** The folder is created
  once, at startup. If it disappears — an unmounted disk — the console says so
  in red, messages keep arriving and wait in the queue, nothing is written off,
  and the first pass after it returns builds what waited.
* **A file taken out of the folder leaves the console.** It is recorded as
  having left the outbox, so the console shows what is really there. In this
  phase that is the only "collected" signal, and a good habit besides: take a
  file out once it has been imported. Duplicates are caught downstream — RRI
  confirmed that the importing hub assigns a BID when the `ST` line carries
  none, and that a BID cannot be invented, since it has to come from Winlink
  Express or BPQ32.

Routes A and B below are the steps after this one.

## The laptop always calls in. Both routes. Never the other way.

This is the constraint everything else is shaped around: the radio station is a
laptop that appears on the internal network now and then, on whatever address it
happens to get. So **nothing anywhere pushes to it**, and no part of this system
stores, resolves or depends on its address.

| | Who initiates | What identifies the station | Direction |
| --- | --- | --- | --- |
| Route A | the laptop's BPQ32 | its callsign, at the BBS login | laptop → server, TCP |
| Route B | `rri_agent.py` on the laptop | a bearer token | laptop → server, HTTPS |

The only thing the server pushes to is `127.0.0.1` — its own BPQ, on route A.
The laptop's address may change between every single check-in and nothing
notices, because in both cases the server is a listener answering a caller it
identifies by credential rather than by address.

What that buys, and what it costs: silence becomes ambiguous. A laptop that has
quietly stopped collecting looks exactly like a quiet night. So the console
answers "has it been in lately?" directly — see *Knowing the station is alive*
below.

## Two routes out, and why the first one is better

### Route A — hand it to BPQ over SMTP (`RRI_DELIVERY=smtp`, preferred)

BPQMail has an SMTP listener, and it gives NTS treatment to anything addressed
`<zip>@nts<st>` or `<zip>@nts<st>.nts`. It then routes the message itself by
longest-prefix match on the ZIP against its forwarding table, and forwards it on
its own schedule. So the server sends an email and BPQ does the rest:

```
   public              always-on server              radio station (intermittent)

  ┌────────┐  HTTPS  ┌──────────────────┐          ┌────────────────────────┐
  │ intake │ ──────▶ │ /rri/send        │          │  BPQ32 + BPQMail       │
  └────────┘         │      ↓           │  BBS     │        ↓               │
                     │ queue/pending    │ forward  │  TNC ── RF ── NTSD hub │
                     │      ↓  smtplib  │ ◀─────── │                        │
                     │ LinBPQ + BPQMail │  (laptop └────────────────────────┘
                     └──────────────────┘   polls)
```

Nothing custom carries the traffic. Batch files, the spool, the pickup API and
`rri_agent.py` are all unnecessary on this route: BPQ's own store-and-forward
handles the intermittent laptop, which is what a BBS was invented for.

The link between the two nodes is ordinary BPQ forwarding, and it is the laptop
that dials out. Its connect script makes an outbound TCP connection to the
server's Telnet port:

```
ATTACH 10
C <server host> <server telnet port> TELNET <user> <password>
```

`ATTACH p` takes the local TelnetServer port; the `C` line is the outbound
connect. Set *Enable Forwarding* with an interval (600 seconds is a common
choice) and *Request Reverse*, which is what makes it connect even with nothing
of its own to send. **The connecting side collects the messages the other side
is holding for it** — that is the whole mechanism, and it is why the server
never has to reach the laptop.

On the server, the laptop needs a BBS record with the NTS routes assigned to it,
but no connect script: you need "a BBS record for each station that you forward
from or to, whether or not you initiate the connection". If the laptop is off
for two days, its traffic sits in the server's BBS and goes on the next connect.

What is still ours, because it is genuinely domain logic and not transport:
the public intake form, the radiogram text rules (period to X, decimal to R,
group count, five groups to a line), the ZIP/state resolution with the
capital-city fallback, the review queue for addresses that cannot be placed —
and about thirty lines of `smtplib` in `rri_bpq.py`.

A message BPQ will not accept stays in the pending queue and is retried on the
next intake; **Send pending to BPQ now** in the console pushes it by hand after
a restart. Nothing is ever marked as handed off that was not accepted.

### Route B — batch files (`RRI_DELIVERY=batch`)

Build BPQ batch files grouped by region and let the radio station collect them
over HTTP with `tools/rri_agent.py`. Use this when there is no BPQ on the
server, when the files travel on a thumb drive, or when the digitizers are
working offline with the standalone HTML form.

The batch file is not a custom format on this route either — BPQMail reads it
directly with its own `IMPORT <filename>` command (`IMPORT <filename> DELETE`
to consume it), and the documentation is explicit that one file may hold many
messages, each ending in `/EX`. So even the fallback route ends in stock BPQ.

On this route the agent polls, and the server never initiates:

* A batch leaves the outbox only when the station **acknowledges** it, in a
  separate call from the fetch. Lose the link mid-download and the batch is
  still there on the next poll.
* A batch delivered but not acknowledged is delivered again on the next poll.
  That is harmless in the agent's folder mode, which rewrites the same file; in
  telnet mode it feeds every message a second time, and the importing hub's own
  BID assignment is what catches the repeat.
* The agent holds no state worth keeping. Wipe the laptop and the traffic is
  still on the server.
* Batching runs on every poll, so a station that comes online after a quiet
  night finds the night's traffic already packed. A batch is built at
  `RRI_BATCH_MAX` messages or `RRI_BATCH_MAX_AGE_MIN`, whichever comes first —
  no scheduler, one fewer thing to fail quietly at 3 a.m.

## Knowing the station is alive

Because the station pulls, the server only learns it exists when it calls. On
route B the console turns that into something readable: how long since the last
check-in, how many batches it has collected, and a warning when traffic is
waiting and nobody has been in for `RRI_CHECKIN_STALE_MIN` minutes (default 60).
Staleness only counts when there is something waiting — an idle night is not a
fault.

That visibility is route B's one real advantage over route A. On route A the
handover happens inside BPQ, so the equivalent question is answered by BPQ's own
forwarding log rather than by this console.

## What this does and does not remove

It removes the **forms operator** — the person clicking through Winlink Express
once per message, and the person deciding which region liaison gets which file.
That is the entire manual step in the current flow, and it is gone.

It does **not** by itself remove the licensed control operator for the RF link.
An unattended station transmitting on HF is automatic control under FCC
§97.221, which restricts it to specific sub-bands or requires the remote station
to initiate the contact. That is a decision about the station's licence and
operating conditions, not about this software, which is ready either way.

## Configuration

See `.env.example`. The ones that matter on either route:

```
RRI_STATION_CALL=KJ7ABC          # station of origin; without it, intake refuses
RRI_ORIGIN_PLACE=SEATTLE WA      # place of origin; without it, intake refuses
RRI_DELIVERY=folder              # folder (phase 1), smtp (route A) or batch (route B)
RRI_OUTBOX_DIR=                  # where batch files go; default <RRI_DATA_ROOT>/outbox
RRI_CHECKIN_STALE_MIN=60         # warn if the station has not called in (route B)
```

Route A adds `RRI_BPQ_SMTP_HOST` / `_PORT` (default `127.0.0.1:25`). Route B
adds `RRI_BATCH_MAX`, `RRI_BATCH_MAX_AGE_MIN` and `RRI_AGENT_TOKEN`; generate
the token with:

```bash
python3 -c 'import secrets; print(secrets.token_urlsafe(32))'
```

## Setting up BPQ (route A)

**On the server**, LinBPQ with `LINMAIL` in `bpq32.cfg`, and a *SMTP Port* set
in BPQMail's BBS Params (normally 25). BPQMail restricts that listener to the
local machine unless *Enable Remote Access* is ticked — leave it restricted and
point `RRI_BPQ_SMTP_HOST` at `127.0.0.1`.

**On the Windows laptop**, BPQ32 with BPQMail. Add the server as a forwarding
partner: a user record with the *BBS* flag, its hierarchical address in *BBS
HA*, *Enable Forwarding* with an interval, *Request Reverse* so it collects even
with nothing to send, and this connect script:

```
ATTACH 10
C <server host> <server telnet port> TELNET <user> <password>
```

`TIMES` bands restrict forwarding to particular hours if the RF path is only
good then. Note the laptop needs no fixed address of its own: it dials out, and
the server identifies it by the callsign it logs in with.

Then send yourself a test message from the intake form and watch it appear in
the BBS message list as type `T`.

## Running the agent on the radio laptop (route B only)

Copy `tools/rri_agent.py` to the laptop. Alongside it, `rri_agent.ini`:

```ini
[agent]
server = https://hub.example.org
token = <RRI_AGENT_TOKEN from the server>
mode = folder
folder = C:\BPQ\import
poll = 120
```

Then:

```bash
python rri_agent.py --config rri_agent.ini
```

For `telnet` mode, add:

```ini
mode = telnet
bpq_host = 127.0.0.1
bpq_port = 8010
bpq_user = KJ7ABC
bpq_password = <BBS password>
```

On Windows, run it from Task Scheduler at logon with "restart if it fails". The
poll loop handles everything else — a server that is down, a network that is
gone, and a laptop that was closed for two days are all the same case to it.

## Surfaces

| URL | Who | What | Route |
| --- | --- | --- | --- |
| `/send` | the public | File one welfare message. No login. The one public form; see below. | both |
| `/rri/send` | the public | Old address. Forwards to `/send`. | both |
| `/rri/console` | duty operator | Queue, unroutable messages, what has gone out. | both |
| `/rri/console/deliver` | duty operator | Push the pending queue to BPQ now. | A |
| `/rri/batch/<id>.txt` | duty operator | Download a batch by hand. | B |
| `/rri/api/outbox` | radio station | What is waiting. Token auth. | B |
| `/rri/api/outbox/<id>` | radio station | Fetch a batch. Idempotent. | B |
| `/rri/api/outbox/<id>/ack` | radio station | Confirm receipt; batch leaves the outbox. | B |

## Routing, and what happens when it cannot be worked out

`rri_routing.py` turns a state and postal code into an NTS target
(`98101` + `WA` → `98101@NTSWA`) and an RRI region.

A welfare message is filed by someone who has just been through a disaster,
usually from memory. The postal code is the field they are least likely to know,
so a missing one falls back to the state capital — the message reaches the right
state, where a delivering station finishes the job from the name, city and phone
number. The console marks these as `(assumed)`.

Canada works the same way, confirmed by RRI: a six-character postal code with no
space and the two-letter province code, `S4P3Y2@NTSSK`. A province with no RRI
liaison region — Yukon, Newfoundland, Northwest Territories, Nunavut, PEI —
routes just as well. It only lacks a region to name its batch file's folder, so
the NTS target names it instead.

What is **not** guessed at is a destination we cannot place: an unrecognised
state or province code. That goes to a review queue where an operator sets the
destination by hand. The sender is told
their message is held, not that it was sent.

## The offline creator

**17 Nov 2026: the server's batch files are checked against this form.**
`tests/test_batch_matches_form_20261117.py` runs the form's own batch code (with node,
through `tests/form_batch_harness.js`) and the server's builder on the same 33 messages and
fails on any difference. Two differences are allowed while the form's author decides: the
form keeps a period at the very end of the message text, and writes "R" on line 2 for
Routine (the server drops both; public messages are never Routine). The form's own v3.1
changes were extended the same day: email in capitals, QC on a Quebec address line, and
names, street, city and signature in radiogram letters only.

`offline/RRI Welfare Radiogram Batch File Creator v3.1.html` is KB1TCE's v3.0
with its batch section rewritten. It is still a single self-contained file that
runs from a thumb drive with no server, for a digitizer working somewhere the
server cannot be reached. Fixed in v3.1:

* **Canadian postal codes work.** v3.0 ran `replace(/\D/g,'')` over every postal
  code, so `S4P3Y2` became `432`, failed the five-digit check, and the form
  refused to build the batch — including for the Canadian codes its *own*
  capital-city lookup inserts. Every Canadian addressee was unroutable.
* **The batch survives a reload.** v3.0 kept it in a plain JavaScript variable.
  A stray refresh at message 25 of 30 lost all 25.
* **Message numbers no longer repeat.** v3.0 wrote the counter to
  `localStorage` only at page load, so every session after the first reissued
  numbers that were already on the air.
* **State, place of origin and date are checked.** v3.0 would silently emit
  `ST 98101@NTS < KJ7ABC` with an empty state, or a preamble with no place.
* **Email and OP NOTE are spelled for the air at build time**, not only on blur.
  A pasted address that never lost focus used to go out as `bob@mail.com`.
* **Entries can be listed and removed** before the batch is saved. A typo in
  message 3 of 30 no longer means starting over.
* Cosmetic: duplicated Region 12 button removed, Quebec spelled `QC` throughout
  (the region list said `PQ`, the postal lookup said `QC`).

## One public form, two ways out

The public files every welfare message through one form, `/send`
(`public_intake.py`). What happens next is chosen on the manager page
(`/manager`, login required) and stored in `submissions/manager/settings.json`,
so it survives a rebuild and needs no restart:

| Setting | What happens to a filed message |
| --- | --- |
| Single message | Posted to PAT's outbox and on to Winlink, one at a time (`direct_rri_welfare.py`). |
| Batch | Queued and packed into BPQ batch files, as described in this document. |
| Off | The form is closed and the public sees a notice. |

Both routes use the same checks, the same radiogram rules (`rri_radiogram.py`)
and the same message counter, so switching in the middle of an event changes
nothing the public sees and never reissues a number. Messages already in the
batch queue when the switch is made still go out as batches.

The two older addresses, `/direct/rri-welfare/<slug>` and `/rri/send`, forward
to `/send`, so links to them keep working.

## The message log, the ICS-309, and who collected what

Every step a public message takes is written to an append-only log in the data
folder, `submissions/manager/message_log.jsonl` (`message_log.py`): filed,
queued or placed in PAT's outbox, packed into a batch file, collected. Each
line has the time in UTC and who did it. `/manager/ics309` lays the log out as
an ICS-309 for a chosen period, to print or to save as a spreadsheet
(`ics309.py`).

Batch files can travel the same way single messages do (`pat_pickup.py`). With
"Also place each batch file in the Winlink outbox" ticked on the manager page,
each batch file is posted to PAT's outbox as a Winlink message with the file
attached, addressed to `PAT_DEFAULT_TO`. An operator's own Winlink program
collects it over a Telnet P2P session, exactly as it collects a single
message. The file is still written to the outbox folder as well; once a batch
has been collected it leaves that folder.

PAT records each session in its own `eventlog.json`: the time, the call sign
that connected, and the messages handed over. With PAT's data folder mounted
read-only into this container (`PAT_DATA_DIR`), that record is read once a
minute and "collected by <call sign>" is written into the message log against
the message or batch. A single message is matched by the first line of its
text, the radiogram preamble; a batch by its subject, which carries the file
name. Without the mount everything else works and pickups are simply not
logged.

A batch file can also be downloaded by hand from the batch console. That asks
for a call sign and is logged too.

## Tests

```bash
python3 tests/test_public_intake.py # the public form in each mode, and the manager switch
python3 tests/test_rri_folder.py    # phase 1: the files, the clock, outages, concurrency
python3 tests/test_rri_batch.py     # queue, routing, batching, pickup API, console
python3 tests/test_rri_smtp.py      # the BPQ SMTP route, against a stand-in BPQMail
node    tests/test_offline_creator.js
```

## Sources

BPQ behaviour above is from John Wiseman G8BPQ's documentation, not from memory:

- [BPQMail NTS facilities](https://www.cantab.net/users/john.wiseman/Documents/NTSFacilities.html) — the `zipcode@NTS(State)` and `nnnnn@ntsxx.nts` forms, longest-prefix ZIP routing, and NTS submission over SMTP
- [BPQ Mail Server](https://www.cantab.net/users/john.wiseman/Documents/MailServer.html) — SMTP/POP3/NNTP listeners, import and export
- [Import and Export](https://www.cantab.net/users/john.wiseman/Documents/ImportExport.html) — `IMPORT <file>` / `IMPORT <file> DELETE`, many messages per file, `/EX` terminator
- [Forwarding](https://www.cantab.net/users/john.wiseman/Documents/Forwarding.html) — forwarding partners, connect scripts, intervals, `TIMES` bands, *Request Reverse*
- [JNOS and BPQ — forwarding mail over Telnet](https://eindhoven.space/radio-experiments/packet-radio/bpq-technicals/bpq-mail/jnos-and-bpq-forwarding-mail-over-telnet/) — a worked outbound-Telnet connect script, and confirmation that the connecting side collects what the other side holds for it
- [BPQ32 telnet port connect scripts](https://groups.io/g/bpq32/message/23070) — the `ATTACH p C host port TELNET user password` form
- [Mail forwarding and routing for BPQ](https://themodernham.com/packet-radio-mail-forwarding-and-routing-for-bpq/) — a worked configuration
- [BPQ The BBS](https://www.nts-digital.net/mw/index.php/BPQ_The_BBS) — the NTS Digital Traffic Network's own guidance
