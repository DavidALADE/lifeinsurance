-- Section 12: the automated change reviewer's record. Public pull requests only, no visitor data, kept indefinitely.
CREATE TABLE IF NOT EXISTS change_reviews (
  id TEXT PRIMARY KEY,         -- CR-...
  at TEXT NOT NULL,
  day TEXT NOT NULL,
  pr INTEGER NOT NULL,         -- pull request number in DavidALADE/lifeinsurance
  title TEXT NOT NULL,
  head_sha TEXT NOT NULL,      -- the exact version reviewed
  author TEXT,
  verdict TEXT NOT NULL,       -- approve | to_owner
  reason TEXT NOT NULL,
  rules TEXT NOT NULL,         -- JSON list of {check, passed, detail}
  staff TEXT,                  -- JSON: the reviewer model's review, or null
  checker TEXT,                -- JSON: the checker model's verdict, or null
  ai TEXT NOT NULL,            -- "run" or why the models were not run
  ai_run INTEGER NOT NULL,     -- 1 if the reviewer model was called (counts towards the daily limit)
  neurons REAL NOT NULL,
  dry_run INTEGER NOT NULL,    -- 1 for a replay or dry run (never merged)
  version TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS change_reviews_at ON change_reviews (at);
