-- emcomm-hub database, eighth step (2026-11-08, hub 2026.11.14).
-- Signed notices to the stations (shown inside each station's Manager) and "Stop offering this release".
-- Only added to: nothing is dropped, and every line is safe to run twice.  A notice is text the owner writes for every
-- station; never anyone's details.

-- One row per notice.  kind: news (signed here, with the hub's own news key) or security (signed offline by the owner
-- with the release key, uploaded with its .minisig).  text is the whole notice exactly as signed; each station checks the
-- signature itself and shows nothing that fails.  Withdrawn ones are no longer handed out.
CREATE TABLE IF NOT EXISTS notices (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  notice_id     TEXT NOT NULL UNIQUE,         -- the ID line inside the notice
  kind          TEXT NOT NULL,                -- news / security
  channel       TEXT NOT NULL,                -- test / stable / all
  title         TEXT NOT NULL,
  text          TEXT NOT NULL,
  sig           TEXT NOT NULL,                -- news: the Ed25519 signature (base64); security: the .minisig file
  created_at    TEXT NOT NULL,
  created_by    TEXT,
  withdrawn_at  TEXT
);
CREATE INDEX IF NOT EXISTS notices_live ON notices (withdrawn_at, channel);

-- Releases the owner has stopped offering, per channel (test-2026.11.9 ...).  Resume sets resumed_at.
CREATE TABLE IF NOT EXISTS release_stops (
  channel     TEXT NOT NULL,
  tag         TEXT NOT NULL,
  stopped_at  TEXT NOT NULL,
  stopped_by  TEXT,
  resumed_at  TEXT,
  PRIMARY KEY (channel, tag)
);
