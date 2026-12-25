-- emcomm-hub database, sixth step (2026-11-08, hub 2026.11.13).
-- Get help (a station's Manager sends a help request, maybe with its report) and alerts to the owner by email.
-- Only added to: nothing is dropped.  Still never evacuee names, messages or passwords: the station's report has no
-- passwords, and its phone numbers and email addresses are blanked on the station before it is sent.
-- The new tables come first and are safe to run twice.  The two lines at the end add columns to the error reports:
-- running them a second time says "duplicate column", which is harmless (the index after them is there already).

-- One row per help request.  state: new / seen / done.  ref = the station's own number for it (sent again: kept once).
CREATE TABLE IF NOT EXISTS help_requests (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  station_id   TEXT NOT NULL,
  ref          TEXT NOT NULL,
  received_at  TEXT NOT NULL,
  written_at   TEXT,                         -- when it was written on the station (it may wait for the internet)
  version      TEXT,
  install_id   TEXT,                         -- the station's installation ID (its serial)
  role         TEXT,                         -- admin / operator on the station (never a name)
  message      TEXT NOT NULL,                -- up to 5000 characters
  report       TEXT,                         -- the station's report, if ticked; the whole request is at most 2 MB
  state        TEXT NOT NULL DEFAULT 'new',
  seen_at      TEXT,
  done_at      TEXT,
  UNIQUE (station_id, ref)
);
CREATE INDEX IF NOT EXISTS help_requests_state ON help_requests (state, id);

-- Things the owner is told about by email.  One row per problem: while a row is open (cleared_at empty) the same
-- problem is not emailed again.  key: help:<id>, red:<station>, error:<station>:<signature>, bad:<version>:<signature>,
-- token:<date>.  Seen takes it off the "need a look" count; cleared means the problem went away by itself.
CREATE TABLE IF NOT EXISTS alerts (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  key         TEXT NOT NULL,
  kind        TEXT NOT NULL,                 -- help / red / error / bad-release / token
  station_id  TEXT,
  title       TEXT NOT NULL,
  detail      TEXT,
  opened_at   TEXT NOT NULL,
  last_at     TEXT NOT NULL,
  seen_at     TEXT,
  cleared_at  TEXT,
  emailed_at  TEXT
);
CREATE INDEX IF NOT EXISTS alerts_key ON alerts (key, cleared_at);
CREATE INDEX IF NOT EXISTS alerts_open ON alerts (cleared_at, seen_at);

-- Each error report's signature (the same problem on several stations) and the version that sent it.
ALTER TABLE error_reports ADD COLUMN sig TEXT;
ALTER TABLE error_reports ADD COLUMN version TEXT;
CREATE INDEX IF NOT EXISTS errors_sig ON error_reports (sig, version, received_at);
