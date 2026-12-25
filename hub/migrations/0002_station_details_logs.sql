-- emcomm-hub database, second step (2026-11-05, hub 2026.11.1).
-- Who each station is on the air (the owner, 5 Nov 2026), and the fuller daily log that TEST stations send.
-- Still never evacuee names, messages or passwords: stations blank phone numbers and emails out of the log first.

ALTER TABLE stations ADD COLUMN site      TEXT;   -- shelter / site name set on the station ("This site")
ALTER TABLE stations ADD COLUMN place     TEXT;   -- place of origin (city)
ALTER TABLE stations ADD COLUMN call_sign TEXT;   -- the station's call sign
ALTER TABLE stations ADD COLUMN tactical  TEXT;   -- its tactical call sign
ALTER TABLE stations ADD COLUMN pat_call  TEXT;   -- the call sign Pat (Winlink) actually uses

CREATE TABLE IF NOT EXISTS station_logs (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  station_id  TEXT NOT NULL,
  received_at TEXT NOT NULL,
  kind        TEXT NOT NULL,                 -- "daily"
  text        TEXT NOT NULL                  -- up to 200 KB; kept 30 days
);
CREATE INDEX IF NOT EXISTS station_logs_station ON station_logs (station_id, received_at);

CREATE TABLE IF NOT EXISTS downloads (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  station_id  TEXT NOT NULL,
  at          TEXT NOT NULL,
  channel     TEXT NOT NULL,
  commit_sha  TEXT
);
