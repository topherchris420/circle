/* CIRCLE demo guide: no instructions required.
 * Arrives on the dashboard with silent playback running (unless the visitor
 * prefers reduced motion), offers one click to hear the recorded adaptive
 * audio, and makes "inspect a decision" one click: it opens the Evidence view
 * on the first recorded decision.
 */
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  function ready(fn) { if (document.readyState !== "loading") fn(); else document.addEventListener("DOMContentLoaded", fn); }
  function openView(name) {
    const tab = document.querySelector('.view-tab[data-view="' + name + '"]');
    if (tab) { tab.click(); }
  }
  function revealView(name) {
    const view = $("view-" + name);
    if (!view) { return; }
    const masthead = document.querySelector(".masthead");
    const sticky = masthead && getComputedStyle(masthead).position === "sticky" ? masthead.offsetHeight : 0;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    window.scrollTo({ top: Math.max(0, view.getBoundingClientRect().top + window.scrollY - sticky - 12),
      behavior: reduced ? "instant" : "smooth" });
  }
  ready(function () {
    // "Open the evidence": switch views and select the first recorded decision.
    document.querySelectorAll("[data-open-view]").forEach(function (link) {
      link.addEventListener("click", function (event) {
        event.preventDefault();
        const name = link.dataset.openView;
        openView(name);
        if (name === "evidence") {
          $("evidence-title").focus({ preventScroll: true });
          $("view-evidence").dispatchEvent(new Event("circle:inspect-decision"));
        }
        revealView(name);
      });
    });

  });
})();
