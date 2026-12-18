-- Section 5: policy changes, customer contacts and complaints.
-- No names, contact details or message text here: those stay in the visitor's policy record, behind their passcode.
CREATE TABLE IF NOT EXISTS policy_changes (
  id TEXT PRIMARY KEY,
  at TEXT NOT NULL,
  policy_number TEXT NOT NULL,
  type TEXT NOT NULL,             -- contact | payment_day | trust | reduce_cover | shorten_term
  before TEXT,                    -- cover, term and premium figures only (null for contact and trust changes)
  after TEXT,
  servicing_version TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS policy_changes_policy ON policy_changes (policy_number);

CREATE TABLE IF NOT EXISTS contacts (
  id TEXT PRIMARY KEY,
  at TEXT NOT NULL,
  day TEXT NOT NULL,
  policy_number TEXT NOT NULL,
  decision_id TEXT,               -- the triage decision (decisions table): AI, recording or rules
  source TEXT NOT NULL,
  intent TEXT NOT NULL,
  vulnerable INTEGER NOT NULL,
  vulnerability_cues TEXT NOT NULL,
  complaint_category TEXT NOT NULL,
  uphold INTEGER NOT NULL,
  reasons TEXT NOT NULL,          -- hard-rule and safety reason codes
  gate TEXT,                      -- vulnerable_customer | complaint_rejection
  stage TEXT NOT NULL,            -- awaiting_sign_off | done
  complaint_id TEXT,
  respond_by TEXT,                -- complaints: eight weeks from receipt
  signed_by TEXT,
  signer_type TEXT,               -- simulated_human | visitor
  signed_at TEXT,
  sign_off_note TEXT,
  outcome TEXT                    -- support_offered | complaint_rejected | complaint_upheld
);
CREATE INDEX IF NOT EXISTS contacts_policy_day ON contacts (policy_number, day);
CREATE INDEX IF NOT EXISTS contacts_at ON contacts (at);
