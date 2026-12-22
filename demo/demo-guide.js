/* CIRCLE demo guide: no instructions required.
 * Opens at the introduction, with silent playback running on the dashboard below
 * (unless the visitor prefers reduced motion), offers one click to hear the recorded
 * adaptive audio, and makes "inspect a decision" one click: it opens the Evidence view
 * on the first recorded decision, or on the first hold when nothing was decided.
 */
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  function ready(fn) { if (document.readyState !== "loading") fn(); else document.addEventListener("DOMContentLoaded", fn); }
  function openView(name) {
    const tab = document.querySelector('.view-tab[data-view="' + name + '"]');
    if (tab) { tab.click(); }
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
      });
    });
  });
})();
