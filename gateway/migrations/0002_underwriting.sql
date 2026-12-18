-- Section 3: underwriting decisions on visitors' (fictional) applications.
-- Only structured health answers are kept; names and contact details never reach this table.
CREATE TABLE IF NOT EXISTS underwriting (
  id TEXT PRIMARY KEY,
  at TEXT NOT NULL,
  application_id TEXT,
  quote TEXT NOT NULL,          -- cover, term, smoker, age next birthday, standard monthly price, basis id
  answers TEXT NOT NULL,        -- structured health and lifestyle answers
  reading_decision_id TEXT,     -- the AI reading of a free-text answer, if there was one
  rating TEXT NOT NULL,         -- the manual's outcome, multiplier and reason codes
  manual_version TEXT NOT NULL,
  gate TEXT,                    -- the sign-off this decision needs, if any
  stage TEXT NOT NULL,          -- gp_report | awaiting_sign_off | decided
  final TEXT,                   -- outcome, multiplier and monthly price the customer is told
  signed_by TEXT,
  signer_type TEXT,             -- simulated_human | visitor
  signed_at TEXT,
  sign_off_note TEXT
);
CREATE INDEX IF NOT EXISTS underwriting_at ON underwriting (at);
