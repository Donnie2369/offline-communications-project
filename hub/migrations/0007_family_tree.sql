-- emcomm-hub database, seventh step (2026-11-08, hub 2026.11.14).
-- Station serials and the family tree: how each install was made and which station it was made from, and the
-- "same serial, two machines" check (a copied SD card or disk).
-- Only added to: nothing is dropped, and every line is safe to run twice.  Holds serials (installation IDs), the way
-- each was installed and a scrambled machine fingerprint (a hash: the machine's own serial number never leaves it).
-- Never locations, names of people, messages or passwords.

-- One row per installation ID: how it was installed and its parent's installation ID (the station it was made from).
-- method: hub / station / usb-stick / pi-stick / copied-card / github / file / unknown.  Kept while the hub runs, so the
-- tree keeps every generation even after an unnamed install is removed 90 days after it was last seen.
CREATE TABLE IF NOT EXISTS install_origins (
  install_id   TEXT PRIMARY KEY,
  method       TEXT NOT NULL,
  parent_id    TEXT,                         -- the parent's installation ID, or empty
  made_at      TEXT,                         -- when the station says it was installed
  received_at  TEXT NOT NULL,                -- when the hub first heard it (it may come weeks later)
  updated_at   TEXT NOT NULL,
  station_id   TEXT                          -- the named station using it, when joined
);
CREATE INDEX IF NOT EXISTS install_origins_parent ON install_origins (parent_id);

-- The machines seen using one installation ID (a hash of the board's or computer's own serial number, made on the
-- station).  Two rows for one installation ID = the same serial on two machines: the newer one is told to make its own.
CREATE TABLE IF NOT EXISTS install_machines (
  install_id   TEXT NOT NULL,
  machine      TEXT NOT NULL,
  first_seen   TEXT NOT NULL,
  last_seen    TEXT NOT NULL,
  station_id   TEXT,
  told_at      TEXT,                         -- when this machine was told to make a new installation ID
  PRIMARY KEY (install_id, machine)
);
