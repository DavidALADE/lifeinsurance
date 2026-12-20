-- Section 16: the monthly management commentary on the Company data page. No visitor data: only company-level figures.
CREATE TABLE IF NOT EXISTS analytics_commentary (
  date TEXT PRIMARY KEY,       -- the night written (UTC date)
  at TEXT NOT NULL,            -- when it was written
  month TEXT,                  -- the simulated month it is about
  source TEXT NOT NULL,        -- 'ai' (Gemma wrote it and it passed both checks) or 'rules' (the published fallback)
  text TEXT NOT NULL,          -- the commentary shown
  number_check TEXT NOT NULL,  -- JSON: the rule that every number must be in the dataset
  checker TEXT NOT NULL,       -- JSON: the independent checker model's verdict, or why it didn't run
  rejected TEXT                -- the AI draft, when it was rejected, so anyone can see what was stopped
);
