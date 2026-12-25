-- emcomm-hub database, twelfth step (22 Nov 2026, hub 2026.11.22.1).
-- Library downloads: for each library book a station finished downloading, how long it took and how fast it came, so
-- the project can see how long installs take on real connections.  Only the book's public name and numbers: no
-- messages, no names of people.  Kept 2 years.  Only added to; every line is safe to run twice.
CREATE TABLE IF NOT EXISTS library_downloads (
  id              INTEGER PRIMARY KEY AUTOINCREMENT,
  install_id      TEXT,                        -- the install that downloaded it (in_ and 16 hex), if sent
  station_id      TEXT,                        -- the joined station, if it is one
  file            TEXT NOT NULL,               -- the book's file name (a public Kiwix name)
  folder          TEXT,                        -- the shelf it went on
  size            INTEGER NOT NULL DEFAULT 0,  -- bytes
  seconds         INTEGER NOT NULL DEFAULT 0,  -- start to finish, waits and pauses included
  active_seconds  INTEGER NOT NULL DEFAULT 0,  -- time spent downloading
  avg_bps         INTEGER NOT NULL DEFAULT 0,  -- average bytes per second while downloading
  tries           INTEGER NOT NULL DEFAULT 0,  -- times the connection failed and it tried again
  started_at      TEXT,
  finished_at     TEXT NOT NULL,
  received_at     TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS library_downloads_one ON library_downloads (install_id, station_id, file, finished_at);
CREATE INDEX IF NOT EXISTS library_downloads_when ON library_downloads (finished_at);
