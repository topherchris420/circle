# Public demo: a newcomer can see why CIRCLE acted or refused

**Status:** approved in conversation, 2026-12-22.

**Why.** Someone opening the public demo should understand, uncoached, why the system acted or held.
Observed at 1366x768 and 390x844: every Design scenario silently replayed the clean session; the page
opened scrolled past its introduction; on a phone, tabs changed content below the screen; and nothing
in the demo showed a sensor failure.

## What changes

- The workbench opens at its introduction. Choosing a tab brings that view into sight.
- A second real recording, `poor_contact` seed 7, with a *Clear signal / Loose sensor* switch.
- In the demo, Design plays the two recordings. Other scenarios and settings are disabled and point to
  running locally.
- Evidence leads with plain words; exact codes and numbers stay underneath. Routine checks are grouped.
- Charts carry scale numbers, and missing measurements stay gaps in the line.
- The Phantom tab is absent from the online demo only.

## Constraints

- Simulation, controller rules, recorded evidence, safety wording and First Light do not change.
- Plain words never claim more than the recorded code. Unknown codes are shown as recorded.
- Outcome sentences are computed from the recording, never typed by hand.
- No network requests. Sound stays off until the visitor asks for it.
- The landing page does not load the second recording.
- The marketing film drives this page, so its shim pins the earlier presentation (`CIRCLE_PRESENTATION = "raw"`).

## Approaches

1. **Full version (chosen):** fixes plus the second recording and plain language. Costs about 110 KB,
   loaded by the workbench only. Refusal is the most distinctive part of CIRCLE.
2. **Fixes only:** smaller, but the demo still never shows a refusal.
