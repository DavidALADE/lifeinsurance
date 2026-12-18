// Storage on Cloudflare D1. All money-like limits are checked and counted here, in one place.

import { LIMITS } from "./config.js";

export const today = (now) => now.toISOString().slice(0, 10);

export async function setting(db, key) {
  const row = await db.prepare("SELECT value FROM settings WHERE key = ?").bind(key).first();
  return row ? row.value : null;
}

export async function usage(db, day) {
  return (await db.prepare("SELECT neurons, ai_calls FROM usage WHERE day = ?").bind(day).first()) || { neurons: 0, ai_calls: 0 };
}

// Reserve neurons before a call. Returns false, reserving nothing, if the reservation would pass the daily cap.
export async function reserveNeurons(db, day, amount) {
  await db.prepare("INSERT OR IGNORE INTO usage (day) VALUES (?)").bind(day).run();
  const r = await db.prepare("UPDATE usage SET neurons = neurons + ?1, ai_calls = ai_calls + 1 WHERE day = ?2 AND neurons + ?1 <= ?3")
    .bind(amount, day, LIMITS.dailyNeuronCap).run();
  return r.meta.changes === 1;
}

// After the call, replace the reservation with the estimate from the tokens actually used.
export async function settleNeurons(db, day, reserved, actual) {
  await db.prepare("UPDATE usage SET neurons = MAX(0, neurons - ? + ?) WHERE day = ?").bind(reserved, actual, day).run();
}

export async function startApplication(db, day, visitor, id, now) {
  await db.prepare("INSERT OR IGNORE INTO visitor_days (day, visitor) VALUES (?, ?)").bind(day, visitor).run();
  const r = await db.prepare("UPDATE visitor_days SET applications = applications + 1 WHERE day = ? AND visitor = ? AND applications < ?")
    .bind(day, visitor, LIMITS.applicationsPerVisitorPerDay).run();
  if (r.meta.changes !== 1) return false;
  await db.prepare("INSERT INTO applications (id, day, visitor, created) VALUES (?, ?, ?, ?)").bind(id, day, visitor, now.toISOString()).run();
  return true;
}

export async function useApplicationCall(db, id, day) {
  const r = await db.prepare("UPDATE applications SET ai_calls = ai_calls + 1 WHERE id = ? AND day = ? AND ai_calls < ?")
    .bind(id, day, LIMITS.aiCallsPerApplication).run();
  return r.meta.changes === 1;
}

export async function recording(db, key) {
  return db.prepare("SELECT output, models FROM recordings WHERE key = ?").bind(key).first();
}

export async function saveRecording(db, key, task, output, models, now) {
  await db.prepare("INSERT OR IGNORE INTO recordings (key, task, output, models, created) VALUES (?, ?, ?, ?, ?)")
    .bind(key, task, JSON.stringify(output), JSON.stringify(models), now.toISOString()).run();
}

export async function saveDecision(db, d) {
  await db.prepare(`INSERT INTO decisions (id, at, task, application_id, source, reason, models, input_hash, output, neurons)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`)
    .bind(d.id, d.at, d.task, d.application_id || null, d.source, d.reason, JSON.stringify(d.models), d.input_hash,
      JSON.stringify(d.output), d.neurons || 0).run();
}

export async function decisionCounts(db, day) {
  const { results } = await db.prepare("SELECT source, COUNT(*) AS n FROM decisions WHERE substr(at, 1, 10) = ? GROUP BY source")
    .bind(day).all();
  return Object.fromEntries((results || []).map((r) => [r.source, r.n]));
}
