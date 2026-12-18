-- Section 7: how policies end. One row per ending, for the professional view (why and when each policy closed,
-- refunds, lapse rates). No names or contact details.
CREATE TABLE IF NOT EXISTS closures (
  id TEXT PRIMARY KEY,
  at TEXT NOT NULL,                 -- when it was recorded (real time)
  policy_number TEXT NOT NULL UNIQUE,
  type TEXT NOT NULL,               -- cancelled_cooling_off | cancelled | lapsed | expired | claim_paid | avoided | claim_declined
  effective_date TEXT NOT NULL,     -- the policy's date when it ended (may be a demonstration date)
  demonstration INTEGER NOT NULL,   -- 1 if reached by moving the policy forward in time
  months_in_force INTEGER NOT NULL,
  premiums_paid_gbp REAL NOT NULL,
  refund_gbp REAL NOT NULL,
  reason TEXT,                      -- the customer's reason for cancelling, from a fixed list
  closure_version TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS closures_type ON closures (type);
