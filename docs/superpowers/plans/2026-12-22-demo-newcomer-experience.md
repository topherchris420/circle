# Demo newcomer experience: implementation plan

**Goal:** implement the [design](../specs/2026-12-22-demo-newcomer-experience-design.md).
**Architecture:** shared UI in `models/workbench_assets/resonance/`; demo-only parts in
`tools/build_demo.py`; `demo/` is generated. No new dependencies.

## Review focus

- Switching recordings while playing or audible: the old sound stops and the new session is shown.
- A code with no plain wording: show the code, never a guess.
- Deep links (`#view-evidence`) still open that view.
- Phone: all tabs reachable, no sideways page scroll, evidence detail comes into view on selection.
- Film frames are unchanged.

## Tasks

- [x] **1. Plain language.** `plain-language.js` exports `CirclePlain.{gate, evaluation, decision, stage, outcome}`.
  `tests/js/plain_language_harness.js` checks every controller code, unknown codes and both outcomes.
- [x] **2. Second recording.** `demo-recording-loose-sensor.js`; the shim answers by run id and scenario and
  refuses unrecorded ones. Tests in `tests/test_demo_build.py`.
- [x] **3. Interface.** Opening position, tabs, switch, Design lock, grouped evidence, scales and gaps.
  Browser flow in `tests/js/site_phone_layout.js`, phone and laptop.
- [x] **4. Film, docs, rebuild.** Pin the film, compare frames, update docs, rebuild `demo/`, run all CI checks.
