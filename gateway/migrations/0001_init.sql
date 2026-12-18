-- Larkfield Life gateway storage (Cloudflare D1). Only fictional visitor data is stored.
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
INSERT OR IGNORE INTO settings (key, value) VALUES ('live_ai', 'on');

-- Estimated Workers AI usage per UTC day (the free allowance resets at 00:00 UTC).
CREATE TABLE IF NOT EXISTS usage (day TEXT PRIMARY KEY, neurons REAL NOT NULL DEFAULT 0, ai_calls INTEGER NOT NULL DEFAULT 0);

-- Live applications started per visitor per day. visitor is a salted hash, never an IP address.
CREATE TABLE IF NOT EXISTS visitor_days (day TEXT NOT NULL, visitor TEXT NOT NULL, applications INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (day, visitor));

CREATE TABLE IF NOT EXISTS applications (id TEXT PRIMARY KEY, day TEXT NOT NULL, visitor TEXT NOT NULL,
  ai_calls INTEGER NOT NULL DEFAULT 0, created TEXT NOT NULL);

-- Identical cases are answered from here at no cost.
CREATE TABLE IF NOT EXISTS recordings (key TEXT PRIMARY KEY, task TEXT NOT NULL, output TEXT NOT NULL,
  models TEXT NOT NULL, created TEXT NOT NULL);

-- Every decision, however it was served: source is 'ai', 'recording' or 'rules'.
CREATE TABLE IF NOT EXISTS decisions (id TEXT PRIMARY KEY, at TEXT NOT NULL, task TEXT NOT NULL,
  application_id TEXT, source TEXT NOT NULL, reason TEXT NOT NULL, models TEXT NOT NULL,
  input_hash TEXT NOT NULL, output TEXT NOT NULL, neurons REAL NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS decisions_at ON decisions (at);

-- Visitors' fictional policies, opened with a policy number and a passcode the visitor chooses.
CREATE TABLE IF NOT EXISTS policies (policy_number TEXT PRIMARY KEY, passcode_hash TEXT NOT NULL, salt TEXT NOT NULL,
  record TEXT NOT NULL, created TEXT NOT NULL, expires TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sign_in_attempts (policy_number TEXT NOT NULL, day TEXT NOT NULL, failures INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (policy_number, day));
