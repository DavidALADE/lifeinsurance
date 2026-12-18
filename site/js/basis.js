// Loads the published rating basis once for every page.
window.loadRatingBasis = function () {
  if (!window._rbPromise) {
    window._rbPromise = fetch("data/rating-basis.json").then(function (r) {
      if (!r.ok) throw new Error("rating basis unavailable");
      return r.json();
    });
  }
  return window._rbPromise;
};
window.formatGBP = function (n) {
  return "£" + n.toLocaleString("en-GB", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
};
