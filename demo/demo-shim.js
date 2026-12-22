/* CIRCLE offline demo shim: serves the recorded session to the workbench UI.
 * No network: every fetch the interface makes resolves from this page's data.
 */
(function () {
  "use strict";
  const data = window.CIRCLE_DEMO;
  const json = (value, status) => new Response(JSON.stringify(value), {status: status || 200, headers: {"content-type": "application/json"}});
  const recordings = [{run: data.runs[0], timeline: data.timeline}, window.CIRCLE_DEMO_LOOSE_SENSOR];
  const byId = (path) => recordings.find((r) => path.includes(r.run.id));
  const missing = () => Promise.resolve(json({"error": "That session is not recorded in this demo. Run CIRCLE locally to create it."}, 404));
  // Consent changes made during this visit, by session. They are served back the way the workbench
  // server reports them, so a revoke shows as revoked when the page reloads the timeline. The
  // recorded data is never rewritten: reloading the page starts again from the recording.
  const consentChanges = {};
  const consentOf = (r) => consentChanges[r.run.id] || r.run.consent_record || {};
  const withChanges = (r) => {
    const record = consentChanges[r.run.id];
    if (!record) { return r; }
    const audio = Boolean(r.run.settings.consent && r.run.settings.consent.audio) && record.state === "EXECUTED";
    const feedbackConsent = Object.assign({}, r.timeline.session.feedback_consent, {"audio": audio, "state": record.state});
    const session = Object.assign({}, r.timeline.session, {"feedback_consent": feedbackConsent});
    return {run: Object.assign({}, r.run, {"consent_record": record}), timeline: Object.assign({}, r.timeline, {"session": session})};
  };
  const changeConsent = (path, allowedFrom, state, refusal) => {
    const found = byId(path);
    if (!found) { return missing(); }
    const record = consentOf(found);
    if (allowedFrom.indexOf(record.state) < 0) { return Promise.resolve(json({"error": refusal}, 400)); }
    consentChanges[found.run.id] = Object.assign({}, record, {"state": state});
    return Promise.resolve(json({"state": state}));
  };
  window.fetch = function (url, options) {
    const path = String(url);
    const suffix = (p) => path === p || path.endsWith(p) || path.split("?")[0] === p;
    if (options && options.method === "POST") {
      if (suffix("/api/runs")) {
        // Only what was recorded can be played; anything else is refused, never substituted.
        const scenario = JSON.parse(options.body).scenario;
        const found = recordings.find((r) => r.run.settings.scenario === scenario);
        return found ? Promise.resolve(json(found.run)) : missing();
      }
      if (/\/consent$/.test(path)) {
        return changeConsent(path, ["PENDING_SIGNATURE"], "EXECUTED", "This session has no pending audio proposal.");
      }
      if (/\/revoke$/.test(path)) {
        return changeConsent(path, ["EXECUTED", "PENDING_SIGNATURE"], "REVOKED",
                             "Nothing to revoke: audio was not consented for this session.");
      }
    }
    if (suffix("/api/config")) { return Promise.resolve(json(data.config)); }
    if (suffix("/api/runs")) { return Promise.resolve(json(recordings.map((r) => withChanges(r).run))); }
    if (/\/api\/runs\/[0-9a-f]{32}(\/timeline)?$/.test(path)) {
      const found = byId(path);
      if (!found) { return missing(); }
      const current = withChanges(found);
      return Promise.resolve(json(/timeline$/.test(path) ? current.timeline : current.run));
    }
    if (suffix("/api/phantom")) {
      return Promise.resolve(new Response(JSON.stringify({"error": "offline demo"}), {"status": 404}));
    }
    return Promise.reject(new Error("offline demo: unexpected request " + path));
  };
  // Self-test (only with ?selftest in the URL, so visitors keep a real tab title):
  // report how many API calls the interface made and whether any script failed.
  if (!/[?&]selftest\b/.test(window.location.search)) { return; }
  let served = 0;
  let uncaught = 0;
  window.addEventListener("error", function () { uncaught += 1; });
  window.addEventListener("unhandledrejection", function () { uncaught += 1; });
  const counting = window.fetch;
  window.fetch = function (url, options) {
    return counting(url, options).then(function (response) { served += 1; return response; });
  };
  window.addEventListener("load", function () {
    setTimeout(function () {
      const state = !window.CIRCLE_DEMO ? "BROKEN" : (uncaught ? uncaught + " UNCAUGHT ERRORS" : "READY");
      document.title = "DEMO " + served + " API CALLS · " + state;
    }, 3500);
  });
})();
