/* Larkfield Life: talking to the live AI gateway (build plan section 2).
 * The address comes from data/gateway.json, written at deploy time. When there is no gateway,
 * or it cannot be reached, every call resolves to null and the page uses the published rules.
 * No key is ever needed here: the gateway reaches the AI models on its own. */
(function (root) {
  "use strict";
  var base;

  function gatewayUrl() {
    if (base !== undefined) return Promise.resolve(base);
    return fetch("data/gateway.json", { cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : { url: null }; })
      .catch(function () { return { url: null }; })
      .then(function (cfg) { base = cfg.url || null; return base; });
  }

  function call(path, body) {
    return gatewayUrl().then(function (url) {
      if (!url) return null;
      var opts = body === undefined ? {} : { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) };
      return fetch(url + path, opts)
        .then(function (r) { return r.json().then(function (j) { j.httpStatus = r.status; return j; }); })
        .catch(function () { return null; });
    });
  }

  root.LarkfieldGateway = {
    health: function () { return call("/api/health"); },
    startApplication: function () { return call("/api/applications", {}); },
    runTask: function (task, input, applicationId) {
      return call("/api/tasks/" + task, { application_id: applicationId || null, input: input });
    },
    underwrite: function (body) { return call("/api/underwrite", body); },
    underwritingStatus: function (id) { return call("/api/underwriting/" + id); },
    reviewCase: function (id) { return call("/api/underwriting/" + id + "/review"); },
    review: function (id, agree, note) { return call("/api/underwriting/" + id + "/review", { agree: agree, note: note || "" }); },
    onboard: function (body) { return call("/api/onboard", body); },
    change: function (auth, change, expectedMonthly) {
      return call("/api/account/change", { policy_number: auth.number, passcode: auth.passcode, change: change, expected_monthly: expectedMonthly });
    },
    message: function (auth, text) { return call("/api/account/message", { policy_number: auth.number, passcode: auth.passcode, message: text }); },
    reviewContact: function (auth, id, agree, note) {
      return call("/api/account/review", { policy_number: auth.number, passcode: auth.passcode, contact_id: id, agree: agree, note: note || "" });
    },
    cancel: function (auth, reason, confirm) {
      return call("/api/account/cancel", { policy_number: auth.number, passcode: auth.passcode, reason: reason, confirm: !!confirm });
    },
    demoTime: function (auth, step, plan) {
      return call("/api/account/demo-time", { policy_number: auth.number, passcode: auth.passcode, step: step,
        miss_next: !!plan.miss_next, stop_paying: !!plan.stop_paying, fail_reason: plan.fail_reason || "0" });
    },
    // Section 14: support with missed premiums, or restarting a lapsed policy.
    arrears: function (auth, body) {
      return call("/api/account/arrears", Object.assign({ policy_number: auth.number, passcode: auth.passcode }, body));
    },
    claim: function (body) { return call("/api/claims", body); },
    openClaim: function (auth) { return call("/api/claims/open", { claim_id: auth.id, passcode: auth.passcode }); },
    claimCase: function (auth) { return call("/api/claims/review-case", { claim_id: auth.id, passcode: auth.passcode }); },
    reviewClaim: function (auth, agree, note, finding) {
      return call("/api/claims/review", { claim_id: auth.id, passcode: auth.passcode, agree: agree, note: note || "", finding: finding || "" });
    },
    openPolicy: function (policyNumber, passcode) {
      return call("/api/policies/open", { policy_number: policyNumber, passcode: passcode });
    },
  };
})(typeof window !== "undefined" ? window : globalThis);
