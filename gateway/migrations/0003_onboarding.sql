-- Section 4: onboarding. One row per attempt to turn an offer into a policy.
-- This table holds no names, contact or bank details: those live only in the visitor's policy record
-- (the policies table), behind their passcode, and are deleted after 90 days.
CREATE TABLE IF NOT EXISTS onboarding (
  id TEXT PRIMARY KEY,
  at TEXT NOT NULL,
  underwriting_id TEXT NOT NULL,
  issued INTEGER NOT NULL,           -- 1 if a policy was issued
  policy_number TEXT,                -- set when issued
  checks TEXT NOT NULL,              -- reason codes from the identity and sanctions check
  policy TEXT,                       -- dates, cover, premium, payment day, needs and whether a trust was set up
  documents TEXT,                    -- each document's title and SHA-256 fingerprint
  onboarding_version TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS onboarding_issued ON onboarding (underwriting_id) WHERE issued = 1;
CREATE INDEX IF NOT EXISTS onboarding_at ON onboarding (at);
