-- emcomm-hub database, ninth step (2026-11-08, hub 2026.11.14.1).
-- A copied SD card or disk asks for its own join code from its own Manager.  The request is an ordinary sign-up (it
-- waits for the owner's approval; the code goes by email to the address typed in), tied to the copy's own serial.
-- Only added to: nothing is dropped, and every line is safe to run twice.  Holds serials and the station that sent the
-- request; the person's details stay in the sign-ups table as before ("Delete my details" still removes them).

-- One row per request from a copied station.  signup_id is the row in signups.  ref = the station's own number for the
-- request (sent again with a later check-in: kept once).
CREATE TABLE IF NOT EXISTS copy_signups (
  signup_id     INTEGER PRIMARY KEY,
  ref           TEXT NOT NULL,
  install_id    TEXT NOT NULL,                -- the copy's own serial (made when the hub told it it was a copy)
  parent_id     TEXT,                         -- the serial it was copied from
  from_station  TEXT,                         -- the station key it asked with (the one it still shares), or empty
  created_at    TEXT NOT NULL,
  UNIQUE (install_id, ref)
);
CREATE INDEX IF NOT EXISTS copy_signups_install ON copy_signups (install_id, created_at);
