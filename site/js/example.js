(function () {
  "use strict";
  var R = window.LarkfieldRating;
  window.loadRatingBasis().then(function (rb) {
    // Age next birthday 31 = a 30-year-old.
    var el = document.getElementById("example-price");
    if (el) el.innerHTML = formatGBP(R.monthlyPremium(rb, 31, 25, 250000, false)) + "<small> a month</small>";
    var tbody = document.querySelector("#examples tbody");
    if (tbody) {
      [[25, 30], [30, 25], [40, 20], [50, 15], [60, 10]].forEach(function (r) {
        var tr = document.createElement("tr");
        [r[0], r[1] + " years",
         formatGBP(R.monthlyPremium(rb, r[0] + 1, r[1], 250000, false)),
         formatGBP(R.monthlyPremium(rb, r[0] + 1, r[1], 250000, true))].forEach(function (v) {
          var td = document.createElement("td"); td.textContent = v; tr.appendChild(td);
        });
        tbody.appendChild(tr);
      });
    }
  });
})();
