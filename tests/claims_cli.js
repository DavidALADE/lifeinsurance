// Reads [{policy, date_of_death, declared, evidence}, ...] on stdin; prints the website's claim decision for each.
const path = require("path");
const fs = require("fs");
const C = require(path.join(__dirname, "..", "site", "js", "claims.js"));
const RB = JSON.parse(fs.readFileSync(path.join(__dirname, "..", "site", "data", "rating-basis.json"), "utf8"));
const cases = JSON.parse(fs.readFileSync(0, "utf8"));
console.log(JSON.stringify({ version: C.VERSION, auto_pay_max: C.CLAIM_AUTO_PAY_MAX,
  results: cases.map((c) => C.decide(RB, c.policy, c.date_of_death, c.declared, c.evidence)) }));
