-- Section 8: overnight checks of the back office's nightly results. No visitor data: only company-level figures.
CREATE TABLE IF NOT EXISTS ops_checks (
  date TEXT PRIMARY KEY,       -- the night checked (UTC date)
  at TEXT NOT NULL,            -- when the check ran
  night INTEGER,               -- nights since launch, from the report
  ok INTEGER NOT NULL,         -- 1 if the night ran and every rule check passed
  rules TEXT NOT NULL,         -- JSON list of {check, passed, detail}
  checker TEXT NOT NULL,       -- JSON: the independent checker model's review, or why it didn't run
  figures TEXT NOT NULL        -- JSON: the headline figures checked
);
