/* Larkfield Life: see your policy again with its number and passcode (build plan section 4). */
(function () {
  "use strict";
  var GW = window.LarkfieldGateway, V = window.LarkfieldPolicyView, el = V.el;
  var $ = function (id) { return document.getElementById(id); };

  function errors(msg) {
    var box = $("errors");
    box.innerHTML = "";
    if (!msg) { box.classList.remove("show"); return; }
    box.appendChild(el("p", {}, msg));
    box.classList.add("show");
    box.focus();
  }

  function sha(text) {
    return crypto.subtle.digest("SHA-256", new TextEncoder().encode(text)).then(function (b) {
      return [].map.call(new Uint8Array(b), function (x) { return x.toString(16).padStart(2, "0"); }).join("");
    });
  }

  // Policies set up while the online service couldn't be reached live in this browser only.
  function openLocally(number, passcode) {
    var all = {};
    try { all = JSON.parse(localStorage.getItem("larkfield_local_policies") || "{}"); } catch (e) { /* ignore */ }
    var p = all[number];
    if (!p) return Promise.resolve(null);
    return sha(number + "|" + passcode).then(function (h) { return h === p.hash ? { record: p.record, local: true } : null; });
  }

  function render(r) {
    var out = $("result"), rec = r.record;
    out.innerHTML = "";
    out.hidden = false;
    $("open-form").hidden = true;
    out.appendChild(el("h2", {}, rec.holder.first_name + " " + rec.holder.last_name));
    out.appendChild(V.summary(rec));
    out.appendChild(el("h3", {}, "Your documents"));
    out.appendChild(V.documentsList(rec));
    if (r.local) out.appendChild(el("p", { "class": "note" }, "This policy is saved in this browser only."));
    out.appendChild(el("p", { "class": "muted" }, "Changing your policy, making a claim and cancelling online will open here in this demonstration later."));
  }

  $("open-form").addEventListener("submit", function (e) {
    e.preventDefault();
    var number = $("policy-number").value.trim().toUpperCase(), passcode = $("passcode").value;
    if (!/^LL-\d{8}$/.test(number)) { errors("Enter your policy number, for example LL-12345674."); return; }
    if (!passcode) { errors("Enter your passcode."); return; }
    errors("");
    GW.openPolicy(number, passcode).then(function (r) {
      if (r && r.httpStatus === 200) return r;
      return openLocally(number, passcode).then(function (l) {
        if (l) return l;
        errors(r && r.httpStatus === 429 ? r.error : "That policy number and passcode don't match.");
        return null;
      });
    }).then(function (r) { if (r) render(r); });
  });
})();
