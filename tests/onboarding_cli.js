// Reads [{start, term, first_name, last_name}, ...] as JSON on stdin; prints the website's onboarding result for each.
const path = require("path");
const fs = require("fs");
const O = require(path.join(__dirname, "..", "site", "js", "onboarding.js"));
const cases = JSON.parse(fs.readFileSync(0, "utf8"));
console.log(JSON.stringify({
  sanctions: O.FAKE_SANCTIONS_LIST,
  version: O.VERSION,
  results: cases.map((c) => {
    const dates = O.policyDates(c.start, c.term);
    // Date of birth chosen to match the quoted age, so only the sanctions part of the check can fail.
    const check = O.idCheck({ first_name: c.first_name, last_name: c.last_name, date_of_birth: "1990-01-01" },
      O.ageNextBirthday("1990-01-01", c.start), c.start);
    return { ...dates, issued: check.passed, reasons: check.reasons };
  }),
}));
