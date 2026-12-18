// Test doubles: D1 on Node's built-in SQLite, and a scripted Workers AI.
import { readdirSync, readFileSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";

class Statement {
  constructor(db, sql, args = []) { this.db = db; this.sql = sql; this.args = args; }
  bind(...args) { return new Statement(this.db, this.sql, args); }
  async first() { return this.db.prepare(this.sql).get(...this.args) ?? null; }
  async all() { return { results: this.db.prepare(this.sql).all(...this.args) }; }
  async run() { const r = this.db.prepare(this.sql).run(...this.args); return { meta: { changes: Number(r.changes) } }; }
}

export function fakeD1() {
  const db = new DatabaseSync(":memory:");
  for (const f of readdirSync(new URL("../migrations/", import.meta.url)).filter((n) => n.endsWith(".sql")).sort()) {
    db.exec(readFileSync(new URL(`../migrations/${f}`, import.meta.url), "utf8"));
  }
  return { prepare: (sql) => new Statement(db, sql), raw: db };
}

// answers: { staff: obj|string|Error|fn, checker: ... }; records every call.
export function fakeAI(answers) {
  const calls = [];
  return {
    calls,
    async run(model, body) {
      const role = model.includes("gemma") ? "staff" : "checker";
      calls.push({ model, role, body });
      let a = answers[role];
      if (typeof a === "function") a = a(body);
      if (a instanceof Error) throw a;
      const content = typeof a === "string" ? a : JSON.stringify(a);
      return { choices: [{ message: { content } }], usage: { prompt_tokens: 600, completion_tokens: 80 } };
    },
  };
}

export const env = (answers) => ({ DB: fakeD1(), AI: fakeAI(answers) });

export const req = (path, { method = "GET", body, ip = "203.0.113.7", origin } = {}) =>
  new Request(`https://gateway.test${path}`, {
    method,
    headers: { "content-type": "application/json", "cf-connecting-ip": ip, ...(origin ? { origin } : {}) },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
