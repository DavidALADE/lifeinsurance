(function () {
  "use strict";
  try {
    var q = JSON.parse(sessionStorage.getItem("larkfield_quote") || "null");
    if (!q) return;
    var p = document.getElementById("saved-quote");
    p.textContent = "We've kept your quote " + q.ref + ": £" + q.sum.toLocaleString("en-GB") + " of cover for " +
      q.term + " years at " + window.formatGBP(q.monthly) + " a month.";
    p.hidden = false;
  } catch (e) { /* nothing saved */ }
})();
