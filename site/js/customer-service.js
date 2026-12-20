// Larkfield Life customer service and complaints rules (build plan section 5), shared by the website and the
// gateway. A port of the engine's Customer Service and Complaints agent rules (engine/insurer/agents/
// customer_service.py, version 1.0.0); tests/test_customer_service_matches_engine.py checks they agree.
//
// Hard rules, whatever a model says: a model can add a vulnerability flag, never remove one the rules found;
// a possibly vulnerable customer goes to the Customer care lead; a final response that rejects a complaint is
// signed by a Complaints handler. Nothing said in a chat changes a policy: changes go through the change form, which
// can only reduce cover; asking for more cover gets MORE_COVER_REPLY (a new application), whatever a model drafted.
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.LarkfieldCustomerService = factory();
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  var VERSION = "1.0.0";
  var INTENTS = ["servicing", "cancellation", "complaint", "bereavement", "question"];
  var VULNERABILITY_CUES = {
    bereavement: /\b(passed away|died|bereave|funeral|lost my (wife|husband|partner|mum|dad|mother|father))\b/,
    health: /\b(diagnos|hospital|terminal|cancer|chemo|mental health|struggling to cope)\b/,
    financial: /\b(lost my job|redundan|can'?t afford|debt|arrears|universal credit)\b/,
    capability: /\b(don'?t understand|confus|my carer|learning disab|can'?t read)\b/,
  };
  var CUE_NAMES = Object.keys(VULNERABILITY_CUES);
  var COMPLAINT_WORDS = /\b(complain|complaint|unacceptable|disgusted|ombudsman|not happy|unhappy|furious)\b/;
  var CATEGORIES = ["double_charge", "price", "service_delay", "claim_handling", "other"];
  var COMPLAINT_DEADLINE_DAYS = 56; // FCA DISP 1.6: a final response within eight weeks
  var SIGNERS = { vulnerable_customer: "Customer care lead", complaint_rejection: "Complaints handler",
    // Section 14 (credit control): a flagged customer's lapse, support beyond the rules, a restart where health changed.
    lapse_flagged_customer: "Customer care lead", credit_control_exception: "Credit control manager",
    health_based_adverse_decision: "Underwriter" };

  function category(text) {
    var t = text.toLowerCase();
    if (/\b(twice|double|charged two|taken two)\b/.test(t)) return "double_charge";
    if (/\b(price|premium|expensive|cost)\b/.test(t)) return "price";
    if (/\b(claim)\b/.test(t)) return "claim_handling";
    if (/\b(wait|waiting|slow|no reply|weeks)\b/.test(t)) return "service_delay";
    return "other";
  }

  function uphold(cat, facts) {
    if (cat === "double_charge") return !!facts.duplicate_collection;
    if (cat === "service_delay") return (facts.days_to_first_response || 0) > 5;
    if (cat === "claim_handling") return (facts.claim_days_open || 0) > 30;
    return false; // price was disclosed and accepted; other: no fault shown in the record
  }

  var REPLIES = {
    complaint_upheld: "Thank you for telling us. We're sorry you've had to get in touch about this. We've looked at your account and we agree we got this wrong. We'll put it right.",
    complaint: "Thank you for telling us. We're sorry you've had to get in touch about this. We've looked into this carefully; a colleague will send you our final response and explain your right to refer it to the Financial Ombudsman.",
    cancellation: "We can help with that. If you're within 30 days of starting, you'll get a full refund.",
    bereavement: "We're very sorry for your loss. We'll guide you through the claim one step at a time.",
    servicing: "Thanks, we've noted the change you asked for.",
    question: "Thanks for your question. Here's how your level term cover works.",
  };

  // The engine's rules, unchanged.
  function rules(message, facts) {
    var t = message.toLowerCase();
    var cues = CUE_NAMES.filter(function (k) { return VULNERABILITY_CUES[k].test(t); });
    var complaint = COMPLAINT_WORDS.test(t), intent;
    if (complaint) intent = "complaint";
    else if (/\b(cancel|stop my policy|end my cover)\b/.test(t)) intent = "cancellation";
    else if (cues.indexOf("bereavement") >= 0 && /\b(claim|policy)\b/.test(t)) intent = "bereavement";
    else if (/\b(address|bank details|direct debit|change my|update my|beneficiar)\b/.test(t)) intent = "servicing";
    else intent = "question";
    var cat = complaint ? category(message) : "none";
    var up = complaint ? uphold(cat, facts || {}) : false;
    var reply = intent === "complaint" ? (up ? REPLIES.complaint_upheld : REPLIES.complaint) : REPLIES[intent];
    return { intent: intent, vulnerable: cues.length > 0, vulnerability_cues: cues, complaint_category: cat, uphold: up, reply: reply };
  }

  // A model's answer must match this shape exactly, or the rules are used.
  function validTriage(out) {
    if (!out || typeof out !== "object") return null;
    if (INTENTS.indexOf(out.intent) < 0 || typeof out.vulnerable !== "boolean" || typeof out.uphold !== "boolean") return null;
    if (!Array.isArray(out.vulnerability_cues) || out.vulnerability_cues.some(function (c) { return CUE_NAMES.indexOf(c) < 0; })) return null;
    if (CATEGORIES.indexOf(out.complaint_category) < 0 && out.complaint_category !== "none") return null;
    if (typeof out.reply !== "string" || !out.reply.trim() || out.reply.length > 800) return null;
    return { intent: out.intent, vulnerable: out.vulnerable, vulnerability_cues: out.vulnerability_cues.slice(),
      complaint_category: out.intent === "complaint" ? out.complaint_category : "none", uphold: out.intent === "complaint" && out.uphold,
      reply: out.reply.trim() };
  }

  // Replies a customer sees must not promise or report a change, refund or payout, or quote a figure that isn't
  // in the account facts: those only happen through the normal checks. Returns a reason, or null if the reply is safe.
  var UNSAFE = /\b(i|we)('ve| have| has| will| shall|'ll)? ?(now )?(changed|updated|cancelled|canceled|increased|reduced|refunded|waived|removed|added|approved|paid|upheld|credited)\b|\brefund (has|have) been\b|\b(guarantee|promise)\b/i;
  // "Make a change" can only lower cover, shorten the term or change details and the payment day. More cover (a
  // bigger amount, a longer term, inflation-linked cover) means a new application with new health questions.
  var MORE_COVER = /\b(increas\w*|rais(e|ing)|top(ping)? up|extend\w*|more cover|higher cover|bigger|inflation|index[- ]link\w*|add(ing)? (more )?cover|longer term)\b/i;
  var CHANGE_ROUTE = /\b(change form|make a change|change request|"make a change"|amend(ment)? form|request (a|the) change)\b/i;
  function asksForMoreCover(message) {
    return MORE_COVER.test(message) && /\b(cover|policy|sum|amount|value|payout|term|insurance|protection)\b/i.test(message);
  }
  var MORE_COVER_REPLY = "Your cover can't be increased through \"Make a change\": that form can only reduce your cover, " +
    "shorten your term or update your details and payment day. To get more cover, you can apply for a second policy from " +
    "the Get a quote page. A new application asks the health questions again and is priced on its own.";

  function unsafeReply(reply, facts) {
    if (UNSAFE.test(reply)) return "reply says something was done or promised";
    if (MORE_COVER.test(reply) && CHANGE_ROUTE.test(reply) && !(/\b(can'?t|cannot|can ?not)\b/i.test(reply) && /\b(new application|apply again|second policy|new policy|get a quote)\b/i.test(reply))) {
      return "reply sends an increase to the change form, which can only reduce cover";
    }
    var known = JSON.stringify(facts || {});
    var nums = reply.match(/\d[\d,.]*/g) || [];
    for (var i = 0; i < nums.length; i++) {
      var n = nums[i].replace(/[,.]+$/, "");
      if (n && known.indexOf(n.replace(/,/g, "")) < 0 && known.indexOf(n) < 0) return "reply quotes a figure not in the account";
    }
    return null;
  }

  // Combine a model's triage with the rules: the model may add a vulnerability flag, never remove one; whether a
  // complaint is upheld follows the account facts (the rules), not the model's opinion.
  function combine(model, ruleOut) {
    var out = {}; Object.keys(model).forEach(function (k) { out[k] = model[k]; });
    var reasons = [];
    if (ruleOut.vulnerable && !out.vulnerable) {
      out.vulnerable = true;
      out.vulnerability_cues = Array.from(new Set(out.vulnerability_cues.concat(ruleOut.vulnerability_cues))).sort();
      reasons.push("RULES_ADDED_VULNERABILITY_FLAG");
    }
    if (out.intent === "complaint") {
      if (out.uphold !== ruleOut.uphold) reasons.push("UPHOLD_SET_BY_ACCOUNT_FACTS");
      out.uphold = ruleOut.intent === "complaint" ? ruleOut.uphold : false;
    }
    return { out: out, reasons: reasons };
  }

  function addDays(iso, n) { var t = new Date(iso + "T00:00:00Z"); t.setUTCDate(t.getUTCDate() + n); return t.toISOString().slice(0, 10); }

  // Which person must see this contact, if any (same order as the engine).
  function gateFor(out) {
    if (out.vulnerable) return "vulnerable_customer";
    if (out.intent === "complaint" && !out.uphold) return "complaint_rejection";
    return null;
  }

  // Where a chat points the customer instead of acting on what they asked.
  var NEXT_STEP = {
    servicing: "You can make this change yourself under \"Make a change\" on this page.",
    cancellation: "You can see your cancellation rights in your documents. Cancelling online opens in a later update of this demonstration.",
    bereavement: "You can start a claim from the Claims page.",
    question: "Your key facts document explains how your cover works.",
    complaint: null,
  };

  return { VERSION: VERSION, INTENTS: INTENTS, CUE_NAMES: CUE_NAMES, CATEGORIES: CATEGORIES, COMPLAINT_DEADLINE_DAYS: COMPLAINT_DEADLINE_DAYS,
    SIGNERS: SIGNERS, NEXT_STEP: NEXT_STEP, MORE_COVER_REPLY: MORE_COVER_REPLY, asksForMoreCover: asksForMoreCover, rules: rules, validTriage: validTriage, unsafeReply: unsafeReply, combine: combine,
    gateFor: gateFor, addDays: addDays };
});
