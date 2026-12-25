-- emcomm-hub database, tenth step (2026-11-08, hub 2026.11.14.2).
-- Earlier contacts of a station.  When a station's contact is changed (on its own Hub card, or "Move station to a new
-- owner" on the admin page), the old one is kept here instead of being lost.  "Delete my details" removes that
-- person's rows here too.
-- Only added to: nothing is dropped, and every line is safe to run twice.

-- One row per earlier contact.  ended_by: station (changed on the station's Hub card) / moved (admin page).
-- After a move the station's own contact row has source 'moved' until its Manager says it shows the new contact
-- (then 'moved-taken'); until then the hub keeps sending the new contact and does not take an older one from it.
CREATE TABLE IF NOT EXISTS station_contact_history (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  station_id    TEXT NOT NULL,
  name          TEXT,
  email         TEXT,
  call_sign     TEXT,
  affiliation   TEXT,
  grp           TEXT,
  state         TEXT,
  news          INTEGER NOT NULL DEFAULT 0,
  source        TEXT,                         -- where the old contact came from: signup / station / moved
  started_at    TEXT,                         -- when the old contact was saved on the hub
  ended_at      TEXT NOT NULL,
  ended_by      TEXT NOT NULL,                -- station / moved
  moved_by      TEXT                          -- for a move: the admin's email
);
CREATE INDEX IF NOT EXISTS station_contact_history_station ON station_contact_history (station_id, id);
CREATE INDEX IF NOT EXISTS station_contact_history_email ON station_contact_history (email);
