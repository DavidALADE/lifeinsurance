// Reads [[age, term, sum, smoker], ...] as JSON on stdin; prints monthly premiums.
const fs = require("fs");
const path = require("path");
const rating = require(path.join(__dirname, "..", "site", "js", "rating.js"));
const rb = JSON.parse(fs.readFileSync(path.join(__dirname, "..", "site", "data", "rating-basis.json")));
const cases = JSON.parse(fs.readFileSync(0, "utf8"));
console.log(JSON.stringify(cases.map(([a, t, s, sm]) => rating.monthlyPremium(rb, a, t, s, sm))));
