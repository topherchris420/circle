/* Checks that the offline demo's fetch shim keeps a consent change for the session it was made on.
 * argv[2] is a built demo directory (tools/build_demo.py). A revoke must show as revoked when the
 * workbench reloads the timeline, as the real workbench server reports it. */
"use strict";
const assert = require("node:assert/strict");
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const directory = process.argv[2];
const window = { location: { search: "" }, addEventListener() {} };
const context = vm.createContext({ window, Response, JSON, Promise, String, Error });
for (const name of ["demo-data.js", "demo-recording-loose-sensor.js", "demo-shim.js"]) {
  vm.runInContext(fs.readFileSync(path.join(directory, name), "utf8"), context, { filename: name });
}

const get = async (url) => (await window.fetch(url)).json();
const post = async (url) => {
  const response = await window.fetch(url, { method: "POST", body: "{}" });
  return { status: response.status, body: await response.json() };
};

(async () => {
  const clean = window.CIRCLE_DEMO.runs[0].id;
  const loose = window.CIRCLE_DEMO_LOOSE_SENSOR.run.id;
  const recorded = JSON.stringify(window.CIRCLE_DEMO.timeline);

  let timeline = await get(`/api/runs/${clean}/timeline`);
  assert.equal(timeline.session.feedback_consent.state, "EXECUTED");
  assert.equal(timeline.session.feedback_consent.audio, true);

  const revoked = await post(`/api/runs/${clean}/revoke`);
  assert.equal(revoked.status, 200);
  assert.equal(revoked.body.state, "REVOKED");

  timeline = await get(`/api/runs/${clean}/timeline`);
  assert.equal(timeline.session.feedback_consent.state, "REVOKED", "a revoke must show as revoked on reload");
  assert.equal(timeline.session.feedback_consent.audio, false, "a revoked session must not allow audio");
  const run = await get(`/api/runs/${clean}`);
  assert.equal(run.consent_record.state, "REVOKED");
  const listed = (await get("/api/runs")).find((r) => r.id === clean);
  assert.equal(listed.consent_record.state, "REVOKED");

  // Like the server, a second revoke is refused rather than reported as a fresh revoke.
  const again = await post(`/api/runs/${clean}/revoke`);
  assert.equal(again.status, 400);
  assert.match(again.body.error, /Nothing to revoke/);
  // And an executed-then-revoked session cannot be consented again from the demo.
  const consentAgain = await post(`/api/runs/${clean}/consent`);
  assert.equal(consentAgain.status, 400);
  timeline = await get(`/api/runs/${clean}/timeline`);
  assert.equal(timeline.session.feedback_consent.state, "REVOKED");

  // The other recording is untouched, and the recorded data itself is never rewritten.
  timeline = await get(`/api/runs/${loose}/timeline`);
  assert.equal(timeline.session.feedback_consent.state, "EXECUTED");
  assert.equal(JSON.stringify(window.CIRCLE_DEMO.timeline), recorded);

  console.log(JSON.stringify({ ok: true }));
})().catch((exc) => { console.error(exc && exc.stack || exc); process.exit(1); });
