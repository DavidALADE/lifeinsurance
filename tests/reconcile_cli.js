// Reads [{statement, cash_book, plant?: [kinds], seed?}] as JSON on stdin; prints each reconciliation (after planting).
const fs = require("fs");
const path = require("path");
const R = require(path.join(__dirname, "..", "site", "js", "reconcile.js"));
const cases = JSON.parse(fs.readFileSync(0, "utf8"));
console.log(JSON.stringify(cases.map((c) => {
  const inp = c.plant ? R.plant(c, c.plant, c.seed) : c;
  return { inputs: { statement: inp.statement, cash_book: inp.cash_book }, result: R.reconcile(inp.statement, inp.cash_book) };
})));
