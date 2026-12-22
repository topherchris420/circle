/* Checks the workbench's plain-language layer against the controller's codes (passed as JSON in argv[2]). */
"use strict";
const assert = require("node:assert/strict");
const path = require("path");
require(path.resolve(__dirname, "..", "..", "models", "workbench_assets", "resonance", "plain-language.js"));
const plain = globalThis.CirclePlain;
const codes = JSON.parse(process.argv[2]);

for (const code of codes.gates) { assert.notEqual(plain.gate(code), code, `no wording for ${code}`); }
for (const action of codes.actions) {
  const said = plain.evaluation({ action, gate: ["PASS"], features: {}, state_after: "IDLE" });
  assert.ok(said.title && !said.title.includes("_"), `no wording for ${action}`);
}
assert.equal(plain.gate("NEW_CODE"), "NEW_CODE");
assert.equal(plain.stage("NEW_STAGE"), "NEW_STAGE");
assert.equal(plain.evaluation({ action: "NEW_ACTION", gate: ["PASS"], features: {}, state_after: "IDLE" }).title, "NEW_ACTION");
assert.equal(plain.evaluation({ action: null, gate: ["PASS"], features: {}, state_after: "NEW_STATE" }).title, "NEW_STATE");

const hold = plain.evaluation({ action: "HOLD_QUALITY", gate: ["EDA_CONTACT_LOST"], features: { armed: 1 }, state_after: "IDLE" });
assert.match(hold.text, /skin sensor lost contact/);
const evaluations = [{ action: null, gate: ["PASS"] }, { action: "HOLD_QUALITY", gate: ["EDA_CONTACT_LOST"] }];
assert.equal(plain.outcome({ decisions: [], evaluations }),
  "Guidance never started. 1 of 2 checks ended in a recorded hold.");
assert.equal(plain.outcome({ evaluations: [], decisions: [
  { action: "START_PACED_BREATHING", decision_time_us: 247316031 }, { action: "STOP_RELEASED", decision_time_us: 317316031 }] }),
  "Guidance started at 04:07 and stopped at 05:17.");
assert.equal(plain.outcome({ evaluations: [], decisions: [{ action: "START_PACED_BREATHING", decision_time_us: 247316031 }] }),
  "Guidance started at 04:07 and was still running when the recording ended.");
console.log(JSON.stringify({ ok: true }));
