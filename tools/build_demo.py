"""Build the static CIRCLE website and Resonance Workbench demo for GitHub Pages.

Runs one fixed simulated session, records its consent through the gate, builds
its timeline, and emits a fully offline ``demo/`` directory:

- ``index.html``: the research site (sources in ``site/``). Its session figure
  is drawn from the same recorded data the workbench replays.
- ``first-light.html``: the physical-sensor demonstration (sources in ``site/``),
  copied unchanged with its real-camera recordings and the optical phantom page.
- ``circle-3d-viewer.html``: self-contained Rev B hardware illustration from ``diagrams/``.
- ``workbench.html``: the same Resonance Workbench interface the local
  workbench serves, with a fetch shim serving the recorded data. A visitor can
  play the session back, hear the adaptive audio, watch the visual field, and
  inspect the evidence — with nothing installed and nothing sent anywhere.

Everything is clearly labeled simulation. The recorded session is clean /
seed 7 / active with audio consent executed, so the demo is reproducible:
running the same scenario and seed locally recreates the same evidence.

Usage: python tools/build_demo.py [--output demo]
"""

from __future__ import annotations

import argparse
from dataclasses import replace
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from models.physiology.experiment import run_session
from models.physiology.scenarios import SCENARIOS
from models.workbench import Workbench, validate_settings
from tools.run_physiology_twin import export_run

ASSETS = ROOT / "models" / "workbench_assets" / "resonance"
SOCIAL_CARD = ROOT / "diagrams" / "social-card.png"
SITE = ROOT / "site"
SITE_FILES = ("index.html", "site.css", "site.js")
# First Light: the physical-sensor demonstration. Static pages, copied unchanged; its recordings are
# real camera data from BUT PPG 2.0.0 (CC BY 4.0), built by tools/build_first_light_session.py.
FIRST_LIGHT_FILES = ("first-light.html", "first-light.css", "first-light.js", "first-light-core.js",
                     "first-light-phantom.html", "first-light-recording-149055-072.js",
                     "first-light-recording-137025-054.js")
HARDWARE_VIEWER = ROOT / "diagrams" / "circle-3d-viewer.html"
SITE_IMAGES = (ROOT / "diagrams" / "resonance-workbench-dashboard.png",)
WORKBENCH_PAGE = "workbench.html"
DEMO_SCENARIO = "clean"
# A deliberate sensor failure: the same simulated person and seed, with contact lost. The workbench page
# alone loads it, so the landing page stays light.
FAILURE_SCENARIO = "poor_contact"
FAILURE_FILE = "demo-recording-loose-sensor.js"
DEMO_SEED = 7
REPO_URL = "https://github.com/topherchris420/circle"
PAGES_URL = "https://topherchris420.github.io/circle/"

SHIM = """/* CIRCLE offline demo shim: serves the recorded session to the workbench UI.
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
      if (/\\/consent$/.test(path)) {
        return changeConsent(path, ["PENDING_SIGNATURE"], "EXECUTED", "This session has no pending audio proposal.");
      }
      if (/\\/revoke$/.test(path)) {
        return changeConsent(path, ["EXECUTED", "PENDING_SIGNATURE"], "REVOKED",
                             "Nothing to revoke: audio was not consented for this session.");
      }
    }
    if (suffix("/api/config")) { return Promise.resolve(json(data.config)); }
    if (suffix("/api/runs")) { return Promise.resolve(json(recordings.map((r) => withChanges(r).run))); }
    if (/\\/api\\/runs\\/[0-9a-f]{32}(\\/timeline)?$/.test(path)) {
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
  if (!/[?&]selftest\\b/.test(window.location.search)) { return; }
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
"""


GUIDE = """/* CIRCLE demo guide: no instructions required.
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
"""


DESCRIPTION = ("Replay a six-minute simulated physiology session in your browser: synchronized sensor charts, "
               "quality-gated decisions, adaptive audio, and the evidence behind every decision. "
               "Open source; nothing installed, nothing sent.")

# Share metadata and demo-only styles, placed in <head>. Link previews use the committed social card.
HEAD_EXTRA = f"""  <meta name="description" content="{DESCRIPTION}">
  <link rel="canonical" href="{PAGES_URL}{WORKBENCH_PAGE}">
  <meta property="og:type" content="website">
  <meta property="og:site_name" content="CIRCLE">
  <meta property="og:title" content="CIRCLE · Resonance Workbench, live in your browser">
  <meta property="og:description" content="{DESCRIPTION}">
  <meta property="og:url" content="{PAGES_URL}{WORKBENCH_PAGE}">
  <meta property="og:image" content="{PAGES_URL}social-card.png">
  <meta property="og:image:width" content="1280">
  <meta property="og:image:height" content="640">
  <meta property="og:image:alt" content="CIRCLE: a human state is never one signal. The Resonance Workbench dashboard replaying a simulated session.">
  <meta name="twitter:card" content="summary_large_image">
  <style>
    .demo-intro {{ display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 16px 32px; align-items: end;
      margin-bottom: 18px; border-left: 3px solid var(--teal); }}
    .demo-intro .lead {{ max-width: 74ch; }}
    .demo-steps {{ margin: 8px 0 0; padding-left: 1.3em; color: var(--ink-dim); display: grid; gap: 4px; max-width: 84ch; }}
    .demo-steps b {{ color: var(--ink); }}
    .demo-cta {{ display: flex; flex-direction: column; gap: 8px; min-width: 210px; }}
    .demo-cta p {{ margin: 2px 0 0; max-width: 28ch; }}
    .demo-button {{ display: block; text-align: center; text-decoration: none; padding: 10px 18px; border-radius: var(--radius);
      border: 1px solid var(--line); background: var(--panel-2); color: var(--ink); font-weight: 600; white-space: nowrap; }}
    .demo-button:hover {{ border-color: var(--teal-dim); }}
    .recordings {{ display: flex; flex-wrap: wrap; gap: 8px; margin: 14px 0 6px; }}
    .recordings button {{ font: inherit; font-weight: 600; cursor: pointer; padding: 10px 16px; border-radius: var(--radius);
      border: 1px solid var(--line); background: var(--panel-2); color: var(--ink); }}
    .recordings button[aria-pressed="true"] {{ border-color: var(--teal); box-shadow: inset 0 0 0 1px var(--teal); }}
    .recordings button[aria-pressed="true"]::before {{ content: "✓ "; color: var(--teal); }}
    #recording-outcome {{ margin: 0 0 10px; font-weight: 600; min-height: 1.55em; }}
    .demo-button.primary {{ background: var(--teal); border-color: var(--teal); color: var(--bg); }}
    .demo-button:focus-visible {{ outline: 2px solid var(--teal); outline-offset: 2px; }}
    @media (max-width: 760px) {{
      .demo-intro {{ grid-template-columns: 1fr; }}
      .demo-more {{ display: none; }}
      .demo-cta {{ flex-direction: row; flex-wrap: wrap; }}
      .demo-cta .demo-button {{ flex: 1 1 140px; }}
    }}
  </style>"""

# Orientation for a first visit: what this is, three things to do, and where the source lives.
INTRO = f"""<section class="panel demo-intro" aria-labelledby="demo-intro-title">
        <div>
          <p class="eyebrow">OFFLINE DEMO · NOTHING INSTALLED · NOTHING SENT</p>
          <h2 id="demo-intro-title">What you are looking at</h2>
          <p class="lead">A prerecorded simulated session: six minutes of a simulated person's pulse, skin
            conductance, and movement, and what the system decided to do about them. Play the same person twice,
            once with a clear signal and once with a loose sensor. No server, no sensors, no live data.</p>
          <div class="recordings" role="group" aria-label="Choose a recording">
            <button type="button" data-recording="{DEMO_SCENARIO}" aria-pressed="true" disabled>Clear signal</button>
            <button type="button" data-recording="{FAILURE_SCENARIO}" aria-pressed="false" disabled>Loose sensor</button>
          </div>
          <p id="recording-outcome" role="status"></p>
          <ol class="demo-steps">
            <li><b>Watch.</b> The session replays second by second<span class="demo-more">. The top charts are what
              the instrument measured; <b>Sensor confidence</b> shows when the evidence was good enough to act on</span>.</li>
            <li><b>Listen.</b> Press <b>Hear this session</b><span class="demo-more"> once (browsers need a click
              before sound). The sound follows the recorded signals and holds when the evidence is impaired</span>.</li>
            <li><b>Inspect.</b> <a href="#view-evidence" data-open-view="evidence">Open the evidence</a><span
              class="demo-more"> to see why the system acted or held, in plain words first and then the exact
              record</span>.</li>
          </ol>
        </div>
        <div class="demo-cta">
          <button class="demo-button primary" id="hear-session" type="button" disabled>Loading session…</button>
          <p id="demo-audio-status" role="status">Loading recorded replay…</p>
          <a class="demo-button" href="{REPO_URL}#quick-start">Run it locally</a>
          <a class="demo-button" href="index.html">About the research</a>
          <a class="demo-button" href="{REPO_URL}">Source on GitHub ↗</a>
          <p class="quiet small">MIT licensed. Python 3.11+; no account, device, or API key.</p>
        </div>
      </section>"""


DESIGNER_NOTE = f"""<p id="designer-note" class="notice" hidden>This demo plays two recordings, so the other choices here
            are shown but fixed. Sound still stays off until you press <b>Hear this session</b>. To run every scenario with
            your own settings, <a href="{REPO_URL}#quick-start">run CIRCLE locally</a>.</p>"""


def _record(scenario: str) -> tuple[dict, dict]:
    settings = validate_settings({"scenario": scenario, "seed": DEMO_SEED, "arm": "active", "compare": False,
                                 "feedback": {"modalities": ["audio", "visual"], "max_gain": 0.5, "breath_bpm": 6.0},
                                 "consent": {"audio": True}})
    with tempfile.TemporaryDirectory() as tmp:
        workbench = Workbench(Path(tmp))
        try:
            record = workbench.start(settings)
            workbench.worker.join()
            # Execute the recorded audio consent through the gate so the demo can sound.
            workbench.consent_audio(record["id"])
            run_record = workbench.get(record["id"])
            if run_record["status"] != "completed":
                raise RuntimeError("demo session did not complete: " + str(run_record.get("error")))
            return run_record, workbench.timeline(record["id"])
        finally:
            workbench.close()


def build_demo(output: Path) -> dict:
    run_record, timeline = _record(DEMO_SCENARIO)
    failure_run, failure_timeline = _record(FAILURE_SCENARIO)
    scenarios = [{"id": key, "title": label[0], "category": label[1], "description": label[2],
                  "question": scenario.tests}
                 for key, (label, scenario) in _labeled_scenarios().items()]
    demo_data = {
        "config": {"token": "offline-demo", "scenarios": scenarios, "output": "inside this page (offline demo)",
                   "recorded_scenarios": [DEMO_SCENARIO, FAILURE_SCENARIO]},
        "runs": [run_record],
        "timeline": timeline,
    }

    output.mkdir(parents=True, exist_ok=True)
    for name in ("resonance.css", "resonance.js", "audio-engine.js", "synth.js", "visual.js", "phantom.js", "plain-language.js"):
        shutil.copyfile(ASSETS / name, output / name)

    # Index: the resonance shell with relative asset paths, demo data, and the shim first.
    html = (ASSETS / "resonance.html").read_text(encoding="utf-8")
    html = html.replace('href="/resonance.css"', 'href="resonance.css"')
    html = html.replace('src="/resonance.js"', 'src="resonance.js"')
    # The brand mark returns to the research site at the root.
    html = html.replace('href="/resonance"', 'href="index.html"')
    html = html.replace('href="/"', 'href="index.html"')
    html = re.sub(r'src="/resonance/([a-z.-]+\.js)"', r'src="\1"', html)
    # Data and fetch shim run before every other script, so no module can reach the network first.
    html = html.replace('<script src="audio-engine.js" defer></script>',
                       '<script src="demo-data.js" defer></script>\n'
                       f'  <script src="{FAILURE_FILE}" defer></script>\n'
                       '  <script src="demo-shim.js" defer></script>\n'
                       '  <script src="audio-engine.js" defer></script>', 1)
    html = html.replace("<title>CIRCLE · Resonance Workbench</title>",
                       "<title>CIRCLE · Resonance Workbench — offline demo</title>\n" + HEAD_EXTRA)
    html = html.replace('<span class="badge" id="arm-badge">SIMULATION ONLY</span>',
                       '<span class="badge" id="arm-badge">SIMULATION ONLY · OFFLINE DEMO</span>')
    # The local workbench links its classic view; the demo has none, so link the source instead.
    html = html.replace('<a class="quiet-link" href="index.html">Classic view ↗</a>',
                        f'<a class="quiet-link" href="{REPO_URL}">Source on GitHub ↗</a>')
    # Orientation lives in the page body, not the sticky masthead, so small screens keep their charts.
    html = html.replace('<div id="connection" class="notice" role="status" hidden></div>',
                        INTRO + '\n      <div id="connection" class="notice" role="status" hidden></div>', 1)
    html = html.replace('<script src="resonance.js" defer></script>',
                       '<script src="demo-guide.js" defer></script>\n  <script src="resonance.js" defer></script>')
    # No instrument can be attached here, so the Phantom tab would only lead to a terminal command.
    html = html.replace('        <button class="view-tab" type="button" data-view="phantom">Phantom</button>\n', "")
    html = html.replace('<p id="designer-note" class="notice" hidden></p>', DESIGNER_NOTE)
    if 'data-view="phantom"' in html:
        raise RuntimeError("demo shell changed: could not remove the Phantom tab")
    for marker in ("social-card.png", "demo-intro", DESIGNER_NOTE, 'quiet-link" href="' + REPO_URL):
        if marker not in html:
            raise RuntimeError(f"demo shell changed: could not place {marker!r}")
    (output / WORKBENCH_PAGE).write_text(html, encoding="utf-8")
    # The research site: static sources, plus the workbench capture it shows.
    for name in SITE_FILES + FIRST_LIGHT_FILES:
        shutil.copyfile(SITE / name, output / name)
    site_html = (output / "index.html").read_text(encoding="utf-8")
    for marker in ('href="' + WORKBENCH_PAGE + '"', 'src="demo-data.js"', 'href="site.css"', 'src="site.js"',
                   'href="first-light.html"', 'href="circle-3d-viewer.html"'):
        if marker not in site_html:
            raise RuntimeError(f"site entrypoint changed: missing {marker!r}")
    shutil.copyfile(HARDWARE_VIEWER, output / HARDWARE_VIEWER.name)
    for image in SITE_IMAGES:
        shutil.copyfile(image, output / image.name)
    shutil.copyfile(SOCIAL_CARD, output / "social-card.png")
    (output / "demo-data.js").write_text(
        "window.CIRCLE_DEMO = " + json.dumps(demo_data, allow_nan=False) + ";\n", encoding="utf-8")
    (output / FAILURE_FILE).write_text(
        "window.CIRCLE_DEMO_LOOSE_SENSOR = " + json.dumps({"run": failure_run, "timeline": failure_timeline}, allow_nan=False)
        + ";\n", encoding="utf-8")
    (output / "demo-shim.js").write_text(SHIM, encoding="utf-8")
    (output / "demo-guide.js").write_text(GUIDE, encoding="utf-8")
    return {"output": str(output), "run_id": run_record["id"],
            "feedback_digest": timeline["feedback"]["digest"],
            "bytes": sum(path.stat().st_size for path in output.rglob("*") if path.is_file())}


def _labeled_scenarios() -> dict:
    from models.workbench import LABELS
    return {key: (LABELS[key], SCENARIOS[key]) for key in SCENARIOS}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "demo")
    args = parser.parse_args(argv)
    summary = build_demo(args.output)
    print(f"demo built: {summary['run_id']} · {summary['bytes']} bytes · {summary['output']}")
    print(f"feedback digest: {summary['feedback_digest']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
