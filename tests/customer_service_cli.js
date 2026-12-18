// Reads [{message, facts}, ...] as JSON on stdin; prints the website's customer service rules for each.
const path = require("path");
const fs = require("fs");
const CS = require(path.join(__dirname, "..", "site", "js", "customer-service.js"));
const cases = JSON.parse(fs.readFileSync(0, "utf8"));
console.log(JSON.stringify({ version: CS.VERSION, deadline: CS.COMPLAINT_DEADLINE_DAYS,
  results: cases.map((c) => { const r = CS.rules(c.message, c.facts || {}); return { ...r, gate: CS.gateFor(r) }; }) }));
