-- emcomm-hub database, eleventh step (19 Nov 2026, hub 2026.11.19.1).
-- Boot stick logs: a boot stick keeps its laptop's log; a station it is plugged into collects the logs and sends them
-- here at its check-in.  Kept until the owner downloads them (never removed by age), and removed only when the owner
-- presses "Remove downloaded logs".  Logs never hold message contents.  Only added to; every line is safe to run twice.

-- One row per log (a stick's log file, as one version of its content).  The text is kept gzip-compressed, in parts.
CREATE TABLE IF NOT EXISTS stick_logs (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  stick         TEXT NOT NULL,               -- the stick's ID (b- and 8 hex) or u-<volume id> for a stick with no record
  stick_id      TEXT,
  label         TEXT,                        -- the stick's name on the station that sent it
  file          TEXT NOT NULL,               -- <laptop>-<yyyymmdd>-<hhmm>.txt
  sha256        TEXT NOT NULL,               -- of the log as it was on the stick
  bytes         INTEGER NOT NULL,            -- size on the stick
  gz_bytes      INTEGER NOT NULL,            -- size kept here (compressed)
  summary       INTEGER NOT NULL DEFAULT 0,  -- 1: a Stable station sent only a summary
  station_id    TEXT NOT NULL,               -- the station that sent it
  collected_at  TEXT,                        -- when that station took it off the stick
  received_at   TEXT NOT NULL,
  downloaded_at TEXT                         -- when the owner first downloaded it
);
CREATE UNIQUE INDEX IF NOT EXISTS stick_logs_one ON stick_logs (stick, file, sha256);
CREATE INDEX IF NOT EXISTS stick_logs_waiting ON stick_logs (downloaded_at, received_at);

CREATE TABLE IF NOT EXISTS stick_log_parts (
  log_id  INTEGER NOT NULL,
  n       INTEGER NOT NULL,
  data    TEXT NOT NULL,                     -- base64 of part of the gzip file
  PRIMARY KEY (log_id, n)
);

-- Each stick's sync record (the lines of KJ6TTN-boot-stick/sync.txt the stations send along): where it has been.
CREATE TABLE IF NOT EXISTS stick_syncs (
  stick       TEXT NOT NULL,
  line        TEXT NOT NULL,
  ok          INTEGER NOT NULL DEFAULT 0,    -- 1: the line's check value is right
  at          TEXT,                          -- the time written in the line
  station_id  TEXT,                          -- the station that sent it here
  received_at TEXT NOT NULL,
  PRIMARY KEY (stick, line)
);
