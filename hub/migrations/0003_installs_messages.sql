-- emcomm-hub database, third step (2026-11-06, hub 2026.11.5).
-- Every install reports, code or not (the owner, 5 Nov 2026): each install has its own installation ID.
-- Three tiers: stable (basic), test (full), code (a joined station: the most detail).
-- Message tracking by the station's own message number: stages and times only, never the message itself.
-- Kept: detail 90 days, daily totals 2 years, unnamed installs 90 days after they were last seen.

CREATE TABLE IF NOT EXISTS installs (
  id            TEXT PRIMARY KEY,            -- in_ + 16 hex, made on the station at install time
  key_hash      TEXT,                        -- sha256 of the install's own key (set on its first report)
  created_at    TEXT NOT NULL,
  last_seen_at  TEXT,
  tier          TEXT,                        -- stable / test / code
  version       TEXT,
  kind          TEXT,                        -- qth / gobox / pi / laptop / other, as the station knows it
  method        TEXT,                        -- how it was installed: setup / get-server / stick / copy ...
  installed_at  TEXT,
  parent_id     TEXT,                        -- the install it was copied from, if any
  station_id    TEXT,                        -- the joined (named) station it belongs to, if any
  site          TEXT, place TEXT, call_sign TEXT, tactical TEXT,   -- test and code tiers only
  health        TEXT,                        -- {"ok":n,"warn":n,"fail":n}
  hardware      TEXT,                        -- JSON: model, OS, disk, memory, temperature
  features      TEXT,                        -- JSON: what is switched on, small counts
  messages      TEXT,                        -- JSON: today's totals (filed, sent, failed, stuck, oldest waiting)
  reports       INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS installs_station ON installs (station_id);
CREATE INDEX IF NOT EXISTS installs_seen ON installs (last_seen_at);

-- One line per stage a message passed through (test and code tiers). msg = the station's own message number.
CREATE TABLE IF NOT EXISTS message_events (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  install_id   TEXT NOT NULL,
  msg          TEXT NOT NULL,
  stage        TEXT NOT NULL,
  at           TEXT NOT NULL,
  form         TEXT, precedence TEXT, winlink_id TEXT, detail TEXT,
  received_at  TEXT NOT NULL,
  UNIQUE (install_id, msg, stage, at)
);
CREATE INDEX IF NOT EXISTS message_events_install ON message_events (install_id, msg);

-- A day's totals per install, kept 2 years for trends between releases.
CREATE TABLE IF NOT EXISTS daily_totals (
  day         TEXT NOT NULL,
  install_id  TEXT NOT NULL,
  tier        TEXT, version TEXT,
  ok INTEGER, warn INTEGER, fail INTEGER, errors INTEGER,
  filed INTEGER, sent INTEGER, failed INTEGER, stuck INTEGER,
  PRIMARY KEY (day, install_id)
);

-- New installs per address per day (scrambled address), against fake stations flooding the hub.
CREATE TABLE IF NOT EXISTS new_install_ips (
  day      TEXT NOT NULL,
  ip_hash  TEXT NOT NULL,
  n        INTEGER NOT NULL,
  PRIMARY KEY (day, ip_hash)
);

CREATE TABLE IF NOT EXISTS hub_meta (k TEXT PRIMARY KEY, v TEXT);
