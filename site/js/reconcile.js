// Larkfield Life: the month-end bank reconciliation (build plan sections 13 and 15), the same rules as the Finance
// agent's reconcile task (engine/insurer/agents/finance.py, FinanceAgent._reconcile). Every bank statement line is
// matched one for one with the cash book by type, reference and amount. A line the rules can explain (money in by
// transfer, a Direct Debit Guarantee claim, bank charges) is explained; anything else is a difference, and the
// month-end close stops until the Chief Finance Officer signs. tests/test_reconcile_matches_engine.py checks this
// file gives the engine's answer.
//
// The How it's run page uses it to let a visitor rerun last month's reconciliation with problems of their own
// planted, on the real published statement and cash book.
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.LarkfieldReconcile = factory();
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";
  var EXPLAIN = { direct_credit: "allocate", dd_indemnity: "reverse_premium", bank_charge: "post_expense" };

  var BOOKED = { dd_unpaid: 1, direct_credit: 1, receipt: 1, payment_out: 1 };  // single entries a person could mis-key

  function round2(x) { return Math.round(x * 100) / 100; }
  function key(e) { return e.type + "|" + e.reference + "|" + round2(e.amount).toFixed(2); }

  function reconcile(statement, cashBook) {
    var book = {}, order = [];
    cashBook.forEach(function (e) {
      if (e.reversed) return;
      var k = key(e);
      if (!book[k]) { book[k] = []; order.push(k); }
      book[k].push(e);
    });
    var matched = 0, toExplain = [], unexplained = [];
    statement.forEach(function (ln) {
      var hits = book[key(ln)];
      if (hits && hits.length) { hits.pop(); matched += 1; }
      else if (EXPLAIN[ln.type]) toExplain.push(Object.assign({}, ln, { action: EXPLAIN[ln.type] }));
      else unexplained.push(Object.assign({}, ln, { side: "bank", why: "on the bank statement but not in the cash book" }));
    });
    order.forEach(function (k) {
      book[k].forEach(function (e) {
        unexplained.push(Object.assign({}, e, { side: "books", why: "in the cash book but not on the bank statement" }));
      });
    });
    return { lines: statement.length, matched: matched, to_explain: toExplain, unexplained: unexplained };
  }

  // Problems a visitor can plant. Each returns new copies; the published data is never changed.
  var PLANTS = {
    book_twice: { label: "An entry posted twice in the cash book", apply: function (s, b, rnd) {
      var pick = b.filter(function (e) { return BOOKED[e.type] && !e.reversed; });
      if (!pick.length) return null;
      var e = pick[Math.floor(rnd() * pick.length)];
      return { statement: s, cash_book: b.concat([Object.assign({}, e, { planted: true })]),
        note: "Posted " + e.reference + " (£" + Math.abs(e.amount).toFixed(2) + ") a second time in the books." };
    } },
    bank_missing: { label: "A bank payment never recorded in the books", apply: function (s, b, rnd) {
      var pick = s.filter(function (ln) { return ln.type === "payment_out"; });
      if (!pick.length) return null;
      var ln = pick[Math.floor(rnd() * pick.length)], gone = false;
      var book = b.filter(function (e) {
        if (!gone && !e.reversed && key(e) === key(ln)) { gone = true; return false; }
        return true;
      });
      return { statement: s, cash_book: book, note: "Left " + ln.reference + " (£" + Math.abs(ln.amount).toFixed(2) + ") out of the books." };
    } },
    wrong_amount: { label: "An entry keyed with the wrong amount", apply: function (s, b, rnd) {
      var idx = [];
      b.forEach(function (e, i) { if (BOOKED[e.type] && !e.reversed) idx.push(i); });
      if (!idx.length) return null;
      var i = idx[Math.floor(rnd() * idx.length)], e = b[i], wrong = round2(e.amount * 10);
      var book = b.slice(); book[i] = Object.assign({}, e, { amount: wrong, planted: true });
      return { statement: s, cash_book: book, note: e.reference + " entered as £" + Math.abs(wrong).toFixed(2) + " instead of £" + Math.abs(e.amount).toFixed(2) + "." };
    } },
    unknown_line: { label: "A bank line nobody can account for", apply: function (s, b, rnd) {
      var n = s.reduce(function (m, ln) { return Math.max(m, ln.line); }, 0) + 1;
      var amt = round2(10 + rnd() * 90);
      var ln = { line: n, date: s.length ? s[s.length - 1].date : "", type: "payment_out", reference: "UNKNOWN-" + n, amount: -amt, planted: true };
      return { statement: s.concat([ln]), cash_book: b, note: "Added a £" + amt.toFixed(2) + " payment out that nobody booked." };
    } }
  };

  function plant(inputs, kinds, seed) {
    var s = inputs.statement.slice(), b = inputs.cash_book.slice(), notes = [], x = seed || 1;
    function rnd() { x = (x * 16807) % 2147483647; return (x - 1) / 2147483646; }
    kinds.forEach(function (k) {
      var r = PLANTS[k] && PLANTS[k].apply(s, b, rnd);
      if (r) { s = r.statement; b = r.cash_book; notes.push(r.note); }
    });
    return { statement: s, cash_book: b, notes: notes };
  }

  return { reconcile: reconcile, plant: plant, PLANTS: PLANTS, EXPLAIN: EXPLAIN };
});
