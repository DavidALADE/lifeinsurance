// Larkfield Life policy documents (build plan section 4): the policy schedule, key facts, the demands-and-needs
// statement and the cancellation notice. Every figure comes from the policy record, so the documents always match
// the decision record. Shared by the website and the gateway (which keeps a fingerprint of each document).
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory(require("./onboarding.js"));
  else root.LarkfieldDocuments = factory(root.LarkfieldOnboarding);
})(typeof self !== "undefined" ? self : this, function (O) {
  "use strict";

  var MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
  function longDate(s) { var p = s.split("-").map(Number); return p[2] + " " + MONTHS[p[1] - 1] + " " + p[0]; }
  function gbp(n) { return "£" + n.toLocaleString("en-GB", { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }
  function whole(n) { return "£" + n.toLocaleString("en-GB"); }
  function ordinal(n) { var s = ["th", "st", "nd", "rd"], v = n % 100; return n + (s[(v - 20) % 10] || s[v] || s[0]); }
  function esc(s) {
    return String(s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; });
  }

  var DEMO = "Demonstration only. Larkfield Life is a fictional company, not an authorised insurer. This document gives no real cover.";

  function schedule(r) {
    var h = r.holder, rows = [
      ["Policy number", r.policy_number], ["Policyholder and life insured", h.first_name + " " + h.last_name],
      ["Date of birth", longDate(h.date_of_birth)], ["Address", (h.address_line ? h.address_line + ", " : "") + h.postcode],
      ["Product", r.product], ["Amount of cover", whole(r.sum_assured) + ", level (it stays the same throughout)"],
      ["Start date", longDate(r.start_date)], ["End date", longDate(r.end_date) + " (cover ends at midnight)"],
      ["Policy term", r.term_years + " years"], ["Smoker status", r.smoker ? "Smoker" : "Non-smoker"],
      ["Monthly premium", gbp(r.monthly_premium) + ", fixed for the whole term"],
      ["Payment", "Monthly by Direct Debit from " + r.direct_debit.bank + " account ending " + r.direct_debit.account_ending +
        ", on the " + ordinal(r.direct_debit.payment_day) + " of each month. " + (r.direct_debit.next_collection ? "Next payment " + longDate(r.direct_debit.next_collection) : "First payment " + longDate(r.direct_debit.first_collection)) + "."],
      ["Cancellation period", "You can cancel for a full refund until " + longDate(r.cancellation_window_ends) + "."],
      ["Held in trust", r.trust ? "Yes, see below" : "No"],
    ];
    if (r.history && r.history.length) rows.push(["Last changed", longDate(r.history[r.history.length - 1].date)]);
    var sections = [{ rows: rows }];
    if (r.underwriting_outcome === "rate_up") {
      sections.push({ heading: "Your premium", paras: ["Your premium is higher than our standard premium of " + gbp(r.standard_monthly) +
        " a month because of the health and lifestyle answers in your application. Your application reference is " + r.underwriting_id + "."] });
    }
    sections.push({ heading: "What we pay", paras: ["If the life insured dies before the end date, we pay " + whole(r.sum_assured) +
      (r.trust ? " to the trustees." : " to the policyholder's estate.") + " We pay nothing if the life insured is alive at the end date. The policy has no cash value at any time."] });
    if (r.trust) {
      sections.push({ heading: "Trust", paras: ["This policy is held in a discretionary trust. The trustees are " + h.first_name + " " + h.last_name +
        " and " + r.trust.trustees.join(", ") + ". The beneficiaries you named, as a guide to the trustees, are:"],
        rows: r.trust.beneficiaries.map(function (b) { return [b.name + " (" + b.relationship + ")", b.share + "%"]; }) });
    }
    sections.push({ heading: "Your application", paras: ["This policy is based on the answers you gave in your application. If any were not true and complete, a claim may not be paid in full, or at all. Please tell us if you think anything you told us was wrong."] });
    return { key: "schedule", title: "Policy schedule", sections: sections };
  }

  function keyFacts(r) {
    return { key: "key_facts", title: "Key facts: level term life insurance", sections: [
      { heading: "Its aims", paras: ["To pay a fixed lump sum of " + whole(r.sum_assured) + " if you die during the " + r.term_years + "-year term."] },
      { heading: "Your commitment", paras: ["To pay " + gbp(r.monthly_premium) + " every month by Direct Debit until the end date, " + longDate(r.end_date) + ", or until a claim is paid.",
        "To have told us everything we asked about truthfully and completely."] },
      { heading: "Risks", paras: [
        "If you miss two monthly payments in a row, your cover stops and you get nothing back.",
        "The policy has no cash value. If you are alive at the end date, we pay nothing.",
        "The amount of cover does not rise with inflation, so it will buy less in future.",
        "If you did not answer our questions truthfully and completely, a claim may not be paid in full, or at all."] },
      { heading: "Questions and answers", rows: [
        ["Can I change my cover?", "You can reduce the amount of cover or shorten the term at any time. Your premium is worked out again. To increase it, you would need to apply again."],
        ["Is the premium guaranteed?", "Yes. It stays at " + gbp(r.monthly_premium) + " a month for the whole term."],
        ["What about tax?", "Life cover paid out may count towards the value of your estate for Inheritance Tax. Putting the policy in trust can mean it does not, and can make the payment faster. You may want to take advice."],
        ["Can I cancel?", "Yes. You can cancel for a full refund within 30 days, until " + longDate(r.cancellation_window_ends) + ". After that you can stop at any time, but you will not get any money back."],
        ["How do I claim?", "Whoever deals with the estate, or the trustees, can claim online or by phone. We will need a death certificate."]] },
      { heading: "If you have a complaint", paras: ["Tell us and we'll try to put things right. If you're not happy with our response, a real insurer's customers could go to the Financial Ombudsman Service. Larkfield Life is fictional and is not covered by the Ombudsman or the Financial Services Compensation Scheme."] }]};
  }

  function needs(r) {
    var d = O.demandsNeeds(r.needs, r.sum_assured, r.term_years);
    return { key: "demands_needs", title: "Statement of your demands and needs", sections: [
      { paras: ["We have not given you advice or a personal recommendation. This statement records what you told us and whether this policy meets it."] },
      { heading: "What you told us", paras: d.lines },
      { heading: "Our conclusion", paras: [d.conclusion].concat(d.notes) },
      { heading: "What you are buying", paras: [whole(r.sum_assured) + " of level term life cover for " + r.term_years + " years, for " + gbp(r.monthly_premium) + " a month."] }]};
  }

  function cancellation(r) {
    return { key: "cancellation", title: "Your right to cancel", sections: [
      { paras: ["You can cancel this policy for any reason within 30 days of the start date, which means until " + longDate(r.cancellation_window_ends) +
        ". If you do, we refund every premium you have paid and the policy ends as if it had never started."] },
      { heading: "How to cancel", paras: ["Sign in to your policy online with your policy number, " + r.policy_number + ", and your passcode, or write to us. In this demonstration, cancelling online is not open yet."] },
      { heading: "After 30 days", paras: ["You can stop your policy at any time, but you will not get any premiums back and your cover ends."] },
      { heading: "Direct Debit Guarantee", paras: ["Your Direct Debit is protected by the Direct Debit Guarantee. We will tell you at least 10 working days before we change the amount, date or frequency of a payment. If a payment is taken in error, you're entitled to a full and immediate refund from your bank. You can cancel a Direct Debit at any time by contacting your bank. (In this demonstration no payments are ever taken.)"] }]};
  }

  function all(record) {
    var docs = [schedule(record), keyFacts(record), needs(record), cancellation(record)];
    (record.complaints || []).forEach(function (c) { if (c.final_response) docs.push(finalResponse(record, c)); });
    return docs.concat(noticeLetters(record), claimLetters(record));
  }

  // Section 7: letters about payments and endings, from record.notices (written by site/js/closure.js).
  function noticeLetters(r) {
    return (r.notices || []).map(function (n, i) {
      var key = "notice_" + n.type + "_" + n.date + (i ? "_" + i : ""), paras, title;
      if (n.type === "missed_payment") {
        title = "We couldn't collect your premium";
        var stopped = n.code === "1" || n.code === "B";
        paras = ["We tried to collect your premium of " + gbp(n.amount) + " on " + longDate(n.date) + ", but the Direct Debit wasn't paid. " +
            ({ "1": "Your bank told us the Direct Debit instruction has been cancelled.", B: "Your bank told us the account has been closed." }[n.code] ||
              "Your bank asked us to contact you about it."),
          stopped
            ? "Your cover carries on for now, but we can't collect again until there's a new Direct Debit. Please send us a message from My account before " + longDate(n.grace_until) + " and we'll help you set one up. If the next premium isn't paid, your cover will stop and we won't be able to pay a claim."
            : "Your cover carries on. We'll collect your premium again on " + longDate(n.grace_until) + ". If that payment is missed too, your cover will stop and we won't be able to pay a claim.",
          "If paying is difficult at the moment, please talk to us: you can lower your premium by reducing your cover or shortening your term under \"Make a change\". MoneyHelper (moneyhelper.org.uk) offers free, impartial help with money worries."];
      } else if (n.type === "lapsed") {
        title = "Your cover has ended";
        paras = ["We wrote to you when a premium was missed. The next premium, due on " + longDate(n.date) + ", wasn't paid either, so your cover ended on that date.",
          "The policy had no cash value, so there is nothing to pay back, and we can't pay a claim from now on. If you'd like cover again, you're welcome to apply at any time.",
          "If you think a payment was taken and this is a mistake, please tell us straight away."];
      } else if (n.type === "expired") {
        title = "Your policy has come to an end";
        paras = ["Your policy ended on " + longDate(n.date) + ", at the end of its " + r.term_years + "-year term. Thank you for choosing Larkfield Life.",
          "There is nothing more to pay, and nothing is paid out: level term cover pays only if the life insured dies during the term. Your Direct Debit has been cancelled."];
      } else {
        title = "Your policy has been cancelled";
        paras = n.within_cancellation_window
          ? ["As you asked, we've cancelled your policy from the start. You cancelled within 30 days, so " + (n.refund_gbp
              ? "we're refunding every premium you paid: " + gbp(n.refund_gbp) + "." : "you get back everything you paid. No premiums had been collected yet, so there's nothing to refund."),
            "You were not covered at any time, and your Direct Debit has been cancelled."]
          : ["As you asked, we've cancelled your policy. Your cover ended on " + longDate(n.date) + " and your Direct Debit has been cancelled.",
            "The policy had no cash value, so there is no refund."];
        paras.push("If you'd like cover again later, you're welcome to apply at any time. Prices depend on your age and health when you apply.");
      }
      return { key: key, title: title, issued: n.date, sections: [{ paras: paras }, { rows: [["Policy number", r.policy_number], ["Date", longDate(n.date)]] }] };
    });
  }

  // Section 6: the claim decision letter and, when money is paid, the payment confirmation. Written for someone
  // who has just been bereaved: plain, kind, and clear about what happens next. Every figure comes from record.claim.
  function list(names) { return names.length < 2 ? names.join("") : names.slice(0, -1).join(", ") + " and " + names[names.length - 1]; }

  function claimLetters(r) {
    var c = r.claim;
    if (!c || c.stage !== "decided") return [];
    var name = r.holder.first_name + " " + r.holder.last_name, first = r.holder.first_name;
    var payee = r.trust ? "the trustees" : "the personal representatives of " + first + "'s estate";
    var conds = list(c.undeclared_names || []);
    var open = "We're very sorry for your loss. Thank you for letting us know about " + first + "'s death and for sending us what we needed.";
    var paras;
    if (c.decision === "pay_full") {
      paras = [open, c.overruled
        ? "Our claims manager has reviewed the claim on " + name + "'s policy and decided to pay it in full: " + whole(c.amount_gbp) + "."
        : "We have accepted the claim on " + name + "'s policy and we are paying the full amount of cover, " + whole(c.amount_gbp) + "."];
      if (c.undeclared_names && c.undeclared_names.length && !c.overruled) {
        paras.push("The medical record mentions " + conds + ", which wasn't in the application. It would not have changed the price " + first + " paid, so it makes no difference to this claim.");
      }
      paras.push("The money goes to " + payee + ". The payment confirmation is with this letter. The policy has now ended.");
    } else if (c.decision === "pay_proportionate") {
      paras = [open,
        "When we checked " + first + "'s medical record, as we do for every claim in the first two years, it showed " + conds + ", which wasn't in the application. We think this was an honest mistake.",
        "If we had known, we would have charged " + gbp(c.correct_monthly) + " a month instead of " + gbp(c.charged_monthly) + ". In this situation the law allows us to pay the same share of the cover as the share of the right premium that was paid, so we are paying " + c.percent + "% of the cover: " + gbp(c.amount_gbp) + ".",
        "The money goes to " + payee + ". The payment confirmation is with this letter. The policy has now ended."];
    } else if (c.decision === "avoid_refund_premiums") {
      paras = [open,
        "When we checked " + first + "'s medical record, as we do for every claim in the first two years, it showed " + conds + ", which wasn't in the application. We think this was an honest mistake.",
        "Unfortunately, if we had known, we would not have been able to offer cover. This means we can't pay the claim. We are treating the policy as if it had never started and refunding every premium that was paid, " + gbp(c.premium_refund_gbp) + ".",
        "We know this is very hard to read, and we're sorry. The refund goes to " + payee + "; the payment confirmation is with this letter."];
    } else if (c.decision === "avoid_keep_premiums") {
      paras = [open,
        "When we checked " + first + "'s medical record, as we do for every claim in the first two years, it showed " + conds + ". The record shows this had been discussed with " + first + " before the application, but the application said there was no such condition.",
        "Where something important is left out of an application knowingly, the law allows an insurer to treat the policy as if it never existed and to keep the premiums. With great regret, that is the decision we have reached, so we can't pay the claim.",
        "We're sorry to give you this news. If you think we've got any of the facts wrong, please tell us: we will look at the claim again."];
    } else {
      paras = [open, c.reason === "DEATH_OUTSIDE_COVER_PERIOD"
        ? "The policy covered " + first + " from " + longDate(r.start_date) + " to " + longDate(r.end_date) + ". The date of death you gave, " + longDate(c.date_of_death) + ", falls outside that period, so we can't pay the claim."
        : "The policy had already ended before " + longDate(c.date_of_death) + ", so we can't pay the claim.",
        "If you think the date is wrong, please tell us and we'll look again."];
    }
    var rows = [["Claim reference", c.id], ["Policy number", r.policy_number], ["Claim received", longDate(c.opened)],
      ["Date of death", longDate(c.date_of_death)], ["Decision date", longDate(c.decided_on)]];
    if (c.signed_by) rows.push(["Reviewed and signed by", c.signed_by]);
    var docs = [{ key: "claim_decision_" + c.id, title: "Our decision on your claim (" + c.id + ")", issued: c.decided_on, sections: [
      { paras: paras },
      { heading: "If you disagree", paras: ["Tell us in your own words and we'll look at the claim again with someone who wasn't involved. A real UK insurer's customers can also ask the Financial Ombudsman Service to look at it, free of charge. Larkfield Life is a fictional company, so the Ombudsman cannot look at claims on its policies."] },
      { rows: rows }]}];
    var amount = c.amount_gbp + c.premium_refund_gbp;
    if (amount > 0) {
      docs.push({ key: "claim_payment_" + c.id, title: "Payment confirmation (" + c.id + ")", issued: c.decided_on, sections: [
        { paras: ["We have paid " + gbp(amount) + " to " + payee + " by bank transfer. It should arrive within two working days.",
          "In this demonstration no money moves: the payment is simulated."] },
        { rows: [["Claim reference", c.id], ["Amount", gbp(amount)], ["Paid to", payee.charAt(0).toUpperCase() + payee.slice(1)], ["Date", longDate(c.decided_on)],
          ["What it is", c.amount_gbp > 0 ? (c.decision === "pay_full" ? "The amount of cover" : "Part of the amount of cover") : "A refund of the premiums paid"]] }]});
    }
    return docs;
  }

  // Section 5: the written final response to a complaint (FCA DISP 1.6), within eight weeks.
  function finalResponse(r, c) {
    var f = c.final_response;
    var paras = f.upheld
      ? ["We've looked into your complaint of " + longDate(c.opened) + " and we agree we got this wrong. We're sorry. We will put things right, and if this cost you money we will make sure you are no worse off."]
      : ["We've looked carefully into your complaint of " + longDate(c.opened) + ". Having checked your policy records, we don't think we have made a mistake, so we're not upholding your complaint. We're sorry this isn't the answer you hoped for."];
    if (f.note) paras.push("Our reviewer's note: " + f.note);
    return { key: "final_response_" + c.id, title: "Final response to your complaint (" + c.id + ")", sections: [
      { paras: paras },
      { heading: "If you're not happy with our response", paras: [
        "A customer of a real UK insurer could refer the complaint to the Financial Ombudsman Service, free of charge, within six months of the date of this letter. Larkfield Life is a fictional company, so the Ombudsman cannot look at complaints about it."] },
      { rows: [["Complaint received", longDate(c.opened)], ["We had to respond by", longDate(c.respond_by)], ["Response date", longDate(f.date)],
        ["Signed by", f.signed_by]] }]};
  }

  // A whole, printable web page for one document, with nothing loaded from elsewhere.
  function toHtml(doc, r) {
    var out = ["<!DOCTYPE html><html lang=\"en-GB\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">",
      "<title>" + esc(doc.title + " | " + r.policy_number + " | Larkfield Life") + "</title>",
      "<style>body{font:16px/1.5 system-ui,sans-serif;color:#1d2b27;max-width:46rem;margin:2rem auto;padding:0 1rem}h1{color:#2f5d50}",
      ".demo{background:#fff4d6;border:1px solid #e8b04a;padding:.6rem .8rem;font-size:.9rem}table{border-collapse:collapse;width:100%}",
      "th,td{text-align:left;vertical-align:top;padding:.4rem .5rem;border-bottom:1px solid #d9e1dd}th{width:38%;font-weight:600}",
      ".foot{color:#5b6b66;font-size:.85rem;margin-top:2rem}</style></head><body>",
      "<p class=\"demo\">" + esc(DEMO) + "</p>", "<p><strong>Larkfield Life</strong></p>", "<h1>" + esc(doc.title) + "</h1>",
      "<p>Policy number " + esc(r.policy_number) + " &middot; " + esc(r.holder.first_name + " " + r.holder.last_name) + "</p>"];
    doc.sections.forEach(function (s) {
      if (s.heading) out.push("<h2>" + esc(s.heading) + "</h2>");
      (s.paras || []).forEach(function (p) { out.push("<p>" + esc(p) + "</p>"); });
      if (s.rows) {
        out.push("<table>");
        s.rows.forEach(function (row) { out.push("<tr><th scope=\"row\">" + esc(row[0]) + "</th><td>" + esc(row[1]) + "</td></tr>"); });
        out.push("</table>");
      }
    });
    out.push("<p class=\"foot\">Issued " + esc(longDate(doc.issued || r.start_date)) + ". Generated from the policy record (onboarding version " + esc(r.onboarding_version) + ").</p></body></html>");
    return out.join("\n");
  }

  return { all: all, toHtml: toHtml, claimLetters: claimLetters, noticeLetters: noticeLetters, longDate: longDate, gbp: gbp };
});
