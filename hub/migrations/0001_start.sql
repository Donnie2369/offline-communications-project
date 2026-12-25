-- emcomm-hub database, first version (2026-10-28).
-- Holds only facts about stations (version, health, error reports). Never evacuee names, messages or passwords.

CREATE TABLE IF NOT EXISTS stations (
  id              TEXT PRIMARY KEY,          -- e.g. st_k3m9q2...
  name            TEXT NOT NULL,             -- what the station calls itself ("KJ6TTN QTH")
  kind            TEXT NOT NULL,             -- qth / gobox / pi / other
  key_hash        TEXT NOT NULL,             -- SHA-256 of the station key (the key itself is never stored)
  created_at      TEXT NOT NULL,
  cancelled_at    TEXT,                      -- set when the owner cancels the key (lost or stolen server)
  last_checkin_at TEXT,
  version         TEXT,
  channel         TEXT,                      -- test / stable
  health          TEXT,                      -- JSON {"ok":n,"warn":n,"fail":n}
  tamper          TEXT                       -- ok / changed / unknown
);

CREATE TABLE IF NOT EXISTS enroll_codes (
  code_hash   TEXT PRIMARY KEY,              -- SHA-256 of the one-time code
  label       TEXT NOT NULL,                 -- the owner's note ("gobox", "Simi club Pi")
  created_at  TEXT NOT NULL,
  expires_at  TEXT NOT NULL,
  used_at     TEXT,
  station_id  TEXT
);

CREATE TABLE IF NOT EXISTS checkins (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  station_id  TEXT NOT NULL,
  at          TEXT NOT NULL,
  version     TEXT,
  channel     TEXT,
  health      TEXT,
  tamper      TEXT
);
CREATE INDEX IF NOT EXISTS checkins_station ON checkins (station_id, at);

CREATE TABLE IF NOT EXISTS error_reports (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  station_id  TEXT NOT NULL,
  received_at TEXT NOT NULL,
  happened_at TEXT,
  area        TEXT,                          -- e.g. "usb helper", "forms"
  text        TEXT,
  count       INTEGER NOT NULL DEFAULT 1,
  seen_at     TEXT                           -- The owner pressed "Seen"
);
CREATE INDEX IF NOT EXISTS errors_station ON error_reports (station_id, received_at);

CREATE TABLE IF NOT EXISTS admin_log (
  id      INTEGER PRIMARY KEY AUTOINCREMENT,
  at      TEXT NOT NULL,
  who     TEXT NOT NULL,
  action  TEXT NOT NULL,
  detail  TEXT
);
