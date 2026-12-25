-- Get help, 24 Nov 2026: pictures and text logs sent with a help request, and the request's extra details
-- (reply-to email, kind of problem, urgent).  Each file is its own row (D1 holds at most about 2 MB in one row),
-- at most 3 per request and 1.5 MB each.  Kept one year, then deleted (the request itself stays).
-- Safe to run more than once.
CREATE TABLE IF NOT EXISTS help_files (
  help_request_id INTEGER NOT NULL,
  idx             INTEGER NOT NULL,          -- 0, 1, 2
  name            TEXT NOT NULL,             -- a safe file name the station made (e.g. picture-1.jpg)
  type            TEXT NOT NULL,             -- image/png, image/jpeg or text/plain only
  size            INTEGER NOT NULL,
  sha256          TEXT NOT NULL,
  data            BLOB NOT NULL,
  received_at     TEXT NOT NULL,
  PRIMARY KEY (help_request_id, idx)
);
CREATE TABLE IF NOT EXISTS help_details (
  help_request_id INTEGER PRIMARY KEY,
  reply_to        TEXT,                      -- an email to reply to, if the sender gave one
  kind            TEXT,                      -- broke / howto / idea / other
  urgent          INTEGER NOT NULL DEFAULT 0,
  files_expected  INTEGER NOT NULL DEFAULT 0
);
