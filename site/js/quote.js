(function () {
  "use strict";
  var R = window.LarkfieldRating;
  var $ = function (id) { return document.getElementById(id); };
  var termSel = $("term");
  for (var t = 5; t <= 40; t++) {
    var o = document.createElement("option");
    o.value = t; o.textContent = t + " years"; if (t === 25) o.selected = true;
    termSel.appendChild(o);
  }

  function showErrors(list) {
    var box = $("errors");
    box.innerHTML = "";
    if (!list.length) { box.classList.remove("show"); return; }
    var ul = document.createElement("ul");
    list.forEach(function (m) { var li = document.createElement("li"); li.textContent = m; ul.appendChild(li); });
    box.appendChild(ul); box.classList.add("show");
  }

  function readDob() {
    var d = parseInt($("dob-d").value, 10), m = parseInt($("dob-m").value, 10), y = parseInt($("dob-y").value, 10);
    if (!d || !m || !y || y < 1900) return null;
    var dob = new Date(y, m - 1, d);
    if (dob.getFullYear() !== y || dob.getMonth() !== m - 1 || dob.getDate() !== d) return null;
    if (dob > new Date()) return null;
    return dob;
  }

  function reference() {
    var c = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789", s = "LQ-";
    var a = new Uint8Array(8); crypto.getRandomValues(a);
    for (var i = 0; i < 8; i++) s += c[a[i] % c.length];
    return s;
  }

  $("quote-form").addEventListener("submit", function (e) {
    e.preventDefault();
    window.loadRatingBasis().then(function (rb) {
      var errors = [];
      var dob = readDob();
      if (!dob) errors.push("Enter a real date of birth, for example 27 3 1990.");
      var sum = Math.round(Number($("sum").value));
      if (!isFinite(sum) || sum <= 0) errors.push("Enter how much cover you need, in pounds.");
      var term = parseInt(termSel.value, 10);
      var smoker = document.querySelector("input[name=smoker]:checked").value === "yes";
      var age = dob ? R.ageLastBirthday(dob, new Date()) : null;
      if (!errors.length) errors = R.eligibility(rb, age, term, sum);
      showErrors(errors);
      if (errors.length) { $("price-area").hidden = true; $("placeholder").hidden = false; return; }

      var monthly = R.monthlyPremium(rb, age + 1, term, sum, smoker);
      var ref = reference();
      $("price").innerHTML = formatGBP(monthly) + "<small> a month</small>";
      var rows = [["Cover", "£" + sum.toLocaleString("en-GB")], ["Term", term + " years"],
                  ["Cover ends", "Age " + (age + term)], ["Smoker", smoker ? "Yes" : "No"],
                  ["Total over the term", "£" + Math.round(monthly * 12 * term).toLocaleString("en-GB")]];
      var ul = $("summary"); ul.innerHTML = "";
      rows.forEach(function (r) {
        var li = document.createElement("li"), a = document.createElement("span"), b = document.createElement("strong");
        a.textContent = r[0]; b.textContent = r[1]; li.appendChild(a); li.appendChild(b); ul.appendChild(li);
      });
      $("large-note").hidden = sum <= rb.limits.auto_accept_max_sum_assured;
      $("ref").textContent = ref;
      $("placeholder").hidden = true; $("price-area").hidden = false;
      try {
        sessionStorage.setItem("larkfield_quote", JSON.stringify({
          ref: ref, monthly: monthly, sum: sum, term: term, smoker: smoker,
          age_next_birthday: age + 1, basis: rb.basis.id, quoted_at: new Date().toISOString(),
          date_of_birth: dob.getFullYear() + "-" + String(dob.getMonth() + 1).padStart(2, "0") + "-" + String(dob.getDate()).padStart(2, "0")
        }));
      } catch (err) { /* storage blocked: the quote still shows */ }
      if (window.matchMedia("(max-width: 820px)").matches) $("result").scrollIntoView({ behavior: "smooth" });
    }).catch(function () {
      showErrors(["Sorry, we can't show prices right now. Please try again in a moment."]);
    });
  });
})();
