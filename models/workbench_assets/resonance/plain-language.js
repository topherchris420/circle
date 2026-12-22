/* CIRCLE plain language: words for recorded controller codes. Pure functions; no DOM.
 * The words restate what the code records and nothing more. A code with no wording is shown as recorded.
 */
(function (global) {
  "use strict";
  const GATES = {
    DATA_STALE: "a sensor stopped sending fresh data",
    SATURATION: "a sensor reading was off its scale",
    EDA_CONTACT_LOST: "the skin sensor lost contact",
    PPG_COUPLING_CHANGED: "the pulse sensor's light changed too much, as when it shifts",
    BEAT_COVERAGE_LOW: "too few clear heartbeats were found",
    MOTION_EXCESSIVE: "there was too much movement",
    MOTION_AT_CUTOFF: "there was movement in the newest data",
    FEATURE_MISSING: "a needed measurement was missing"
  };
  const ACTIONS = {
    START_PACED_BREATHING: ["Started breathing guidance", "The signals were good enough, and pulse and skin conductance both showed a sustained rise."],
    STOP_RELEASED: ["Stopped: arousal settled", "The arousal index fell back below its release level, so guidance ended."],
    STOP_QUALITY_LOST: ["Stopped: signal lost", "The signals were too poor to see what guidance was doing, so it ended."],
    STOP_MAX_DURATION: ["Stopped: time limit", "Guidance reached its maximum length, so it ended."],
    HOLD_QUALITY: ["Held: signal not good enough", "The system did not act on evidence it could not trust."],
    HOLD_EVIDENCE_GAP: ["Held: not enough clean evidence", "Arousal looked raised, but part of the evidence window was impaired."],
    HOLD_SIGNALS_DISAGREE: ["Held: the signals disagreed", "Arousal looked raised, but pulse and skin conductance did not both show it."]
  };
  const STAGES = { PHYSICALLY_OBSERVED: "vibration detected (simulated)" };
  const has = (table, key) => Object.prototype.hasOwnProperty.call(table, key);
  const clock = (us) => {
    const s = Math.floor(us / 1e6);
    return String(Math.floor(s / 60)).padStart(2, "0") + ":" + String(s % 60).padStart(2, "0");
  };
  const gate = (code) => has(GATES, code) ? GATES[code] : code;
  const stage = (code) => has(STAGES, code) ? STAGES[code] : code;

  function decision(d) {
    return has(ACTIONS, d.action) ? { title: ACTIONS[d.action][0], text: ACTIONS[d.action][1] } : { title: d.action, text: "" };
  }
  function evaluation(e) {
    const failed = (e.gate || []).filter((code) => code !== "PASS");
    const reasons = failed.length ? "Why: " + failed.map(gate).join("; ") + "." : "";
    let said;
    if (e.action) { said = decision(e); }
    else if (e.state_after === "PROGRAM") { said = { title: "Guidance running", text: "Breathing guidance was already under way." }; }
    else if (e.state_after === "REFRACTORY") { said = { title: "Pausing after guidance", text: "A rest period follows guidance before it can start again." }; }
    else if (e.state_after !== "IDLE") { said = { title: e.state_after, text: "" }; }
    else if (e.features && e.features.armed) { said = { title: "Checked: no action", text: "The evidence was usable, but it did not yet meet the rule for starting guidance." }; }
    else { said = { title: "Watching only", text: "Guidance is not allowed in this part of the session." }; }
    if (failed.length && !e.action) { said.text += " The signals were not good enough at this check."; }
    return { title: said.title, text: [said.text, reasons].filter(Boolean).join(" ") };
  }
  function outcome(timeline) {
    const start = timeline.decisions.find((d) => d.action === "START_PACED_BREATHING");
    if (start) {
      const stop = timeline.decisions.find((d) => /^STOP_/.test(d.action) && d.decision_time_us > start.decision_time_us);
      return "Guidance started at " + clock(start.decision_time_us) +
        (stop ? " and stopped at " + clock(stop.decision_time_us) + "." : " and was still running when the recording ended.");
    }
    const held = timeline.evaluations.filter((e) => /^HOLD_/.test(e.action || "")).length;
    return "Guidance never started. " + held + " of " + timeline.evaluations.length + " checks ended in a recorded hold.";
  }
  global.CirclePlain = { gate, stage, decision, evaluation, outcome };
})(typeof window !== "undefined" ? window : globalThis);
