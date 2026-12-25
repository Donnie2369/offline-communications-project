-- emcomm-hub database, fifth step (2026-11-08, hub 2026.11.12).
-- Sign-up for a join code (public page /signup), the outbox for emails, and a contact for each station.
-- Only added to: nothing is dropped.  Holds the contact details people type in themselves (name, email, call sign,
-- affiliation, group, state); still never evacuee names, messages or passwords.
-- The new tables come first and are safe to run twice.  The three lines at the end add columns to the join codes:
-- running them a second time says "duplicate column", which is harmless.

-- One row per sign-up request.  status: waiting / approved / declined.  "Delete my details" removes the row.
CREATE TABLE IF NOT EXISTS signups (
  id                 INTEGER PRIMARY KEY AUTOINCREMENT,
  created_at         TEXT NOT NULL,
  name               TEXT NOT NULL,
  email              TEXT NOT NULL,          -- lower case
  call_sign          TEXT,
  affiliation        TEXT NOT NULL,
  affiliation_other  TEXT,                   -- when affiliation is "Other"
  grp                TEXT,                   -- group or agency name
  state              TEXT NOT NULL,          -- a US state, or "Outside the US"
  news               INTEGER NOT NULL DEFAULT 0,
  channel            TEXT NOT NULL DEFAULT 'stable',
  ip_hash            TEXT,                   -- scrambled address, for the daily limit
  status             TEXT NOT NULL DEFAULT 'waiting',
  decided_at         TEXT,
  decided_by         TEXT,                   -- the admin's email, or "automatic"
  code_hash          TEXT,                   -- the join code made for it (hashed, like every join code)
  station_id         TEXT,                   -- the station that joined with that code
  unsubscribed_at    TEXT
);
CREATE INDEX IF NOT EXISTS signups_email ON signups (email);
CREATE INDEX IF NOT EXISTS signups_status ON signups (status);

-- Sign-up requests per address per day (scrambled address): at most 5.
CREATE TABLE IF NOT EXISTS signup_ips (
  day      TEXT NOT NULL,
  ip_hash  TEXT NOT NULL,
  n        INTEGER NOT NULL,
  PRIMARY KEY (day, ip_hash)
);

-- Every email the hub makes.  Without a mail service it waits here (sent_at empty) for the owner to copy by hand.
-- Once an email has gone out, its text is not kept (it may hold a join code).
CREATE TABLE IF NOT EXISTS outbox (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  created_at  TEXT NOT NULL,
  to_addr     TEXT NOT NULL,
  subject     TEXT NOT NULL,
  body        TEXT,
  kind        TEXT,                          -- code / owner-notice
  sent_at     TEXT,
  error       TEXT
);

-- Who to contact about a station (security fixes, news if ticked): from a sign-up, or typed on the station's Hub card.
CREATE TABLE IF NOT EXISTS station_contacts (
  station_id   TEXT PRIMARY KEY,
  name         TEXT,
  email        TEXT,
  call_sign    TEXT,
  affiliation  TEXT,
  grp          TEXT,
  state        TEXT,
  news         INTEGER NOT NULL DEFAULT 0,
  source       TEXT,                         -- signup / station
  updated_at   TEXT NOT NULL
);

-- Join codes made from a sign-up: who it was issued to, which channel, which request.
ALTER TABLE enroll_codes ADD COLUMN email TEXT;
ALTER TABLE enroll_codes ADD COLUMN channel TEXT;
ALTER TABLE enroll_codes ADD COLUMN signup_id INTEGER;
