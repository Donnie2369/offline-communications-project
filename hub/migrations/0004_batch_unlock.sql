-- emcomm-hub database, fourth step (2026-11-06, hub 2026.11.7).
-- Batch sending is for testing only: locked on every station unless the owner makes an unlock code for one
-- joined station here, and that station types it into its Manager.  One row per station.
CREATE TABLE IF NOT EXISTS batch_unlocks (station_id TEXT PRIMARY KEY, code_hash TEXT, made_at TEXT, expires_at TEXT, used_at TEXT, state TEXT NOT NULL DEFAULT 'code');
