/* Larkfield Life: show a policy and its documents (onboarding and "Your policy" pages). */
(function (root) {
  "use strict";
  var D = root.LarkfieldDocuments;

  function el(tag, attrs, text) {
    var e = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) { e.setAttribute(k, attrs[k]); });
    if (text !== undefined) e.textContent = text;
    return e;
  }

  function blobUrl(doc, record) {
    return URL.createObjectURL(new Blob([D.toHtml(doc, record)], { type: "text/html" }));
  }

  // Opens one document in a new tab (for reading before accepting).
  function openDocument(record, key) {
    var doc = D.all(record).filter(function (d) { return d.key === key; })[0];
    window.open(blobUrl(doc, record), "_blank", "noopener");
  }

  function documentsList(record) {
    var ul = el("ul", { "class": "doc-list" });
    D.all(record).forEach(function (doc) {
      var li = el("li");
      var a = el("a", { href: blobUrl(doc, record), download: "Larkfield-" + record.policy_number + "-" + doc.key.replace(/_/g, "-") + ".html" }, "Download " + doc.title.charAt(0).toLowerCase() + doc.title.slice(1));
      a.setAttribute("data-doc", doc.key);
      li.appendChild(a);
      ul.appendChild(li);
    });
    return ul;
  }

  function summary(record) {
    var dl = el("dl", { "class": "review" });
    [["Policy number", record.policy_number], ["Cover", "£" + record.sum_assured.toLocaleString("en-GB") + " level term life"],
      ["Monthly premium", D.gbp(record.monthly_premium)], ["Cover starts", D.longDate(record.start_date)],
      ["Cover ends", D.longDate(record.end_date)], record.status && record.status !== "in_force" ? null : record.direct_debit.next_collection ? ["Next payment", D.longDate(record.direct_debit.next_collection)] : ["First payment", D.longDate(record.direct_debit.first_collection)],
      ["Cancel for a full refund until", D.longDate(record.cancellation_window_ends)], ["In trust", record.trust ? "Yes" : "No"]]
      .filter(Boolean).forEach(function (r) { dl.appendChild(el("dt", {}, r[0])); dl.appendChild(el("dd", {}, r[1])); });
    return dl;
  }

  root.LarkfieldPolicyView = { el: el, openDocument: openDocument, documentsList: documentsList, summary: summary };
})(window);
