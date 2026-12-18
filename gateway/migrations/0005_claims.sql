-- Section 6: claims. One row per claim. The claimant's name, relationship and contact details are kept in
-- claimant (never shown in the professional record) and deleted with the claim after 90 days.
CREATE TABLE IF NOT EXISTS claims (
  id TEXT PRIMARY KEY,
  at TEXT NOT NULL,
  policy_number TEXT NOT NULL,
  passcode_hash TEXT NOT NULL,       -- the claimant chooses a passcode to follow the claim
  salt TEXT NOT NULL,
  claimant TEXT NOT NULL,            -- private: name, relationship, made-up email
  relationship TEXT NOT NULL,        -- executor | spouse_partner | child | parent | sibling | other (no names)
  date_of_death TEXT NOT NULL,
  evidence_needed TEXT NOT NULL,     -- death certificate, and the GP record when the policy is under two years old
  gp_scenario TEXT,                  -- what the visitor chose the simulated GP record to show
  evidence TEXT,                     -- conditions on the (simulated) GP record: codes and timing only
  declared TEXT NOT NULL,            -- condition codes declared at application
  policy TEXT NOT NULL,              -- the policy facts the rules used: dates, cover, premium, rating, premiums paid
  proposal TEXT,                     -- the Claims agent's decision: outcome, amount, refund, reason codes, gate
  explanation TEXT,                  -- undeclared conditions and the price that would have been charged
  gate TEXT,                         -- claim_decision when a Claims manager must sign
  stage TEXT NOT NULL,               -- gp_record | assessing | awaiting_sign_off | decided
  stage_at TEXT NOT NULL,            -- when the current stage began
  final TEXT,                        -- what was decided and paid
  signed_by TEXT,
  signer_type TEXT,                  -- simulated_human | visitor
  signed_at TEXT,
  sign_off_note TEXT,
  claims_version TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS claims_one_per_policy ON claims (policy_number);
CREATE INDEX IF NOT EXISTS claims_at ON claims (at);

CREATE TABLE IF NOT EXISTS claim_attempts (
  key TEXT NOT NULL,                 -- a policy number or a claim reference
  day TEXT NOT NULL,
  failures INTEGER NOT NULL,
  PRIMARY KEY (key, day)
);
