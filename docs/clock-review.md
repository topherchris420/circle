# Review device timing before a firmware change

**ENGINEERING REVIEW ONLY.** This offline tool reads counters and host timestamps.
It collects no biosignals, contacts no device and cannot authorize use on a person.

A device team can compare two builds against the same timing budget. The
failure conditions in this example are a missing counter, a window without
two-sided bounds or a possible absolute oscillator error above 500 ppm.
Choose a budget from the product specification **before** examining a new build.

## Run a control and a fault

From the project root, with Python 3.11+ and NumPy installed, run the following.
The full project environment in [Quick start](../README.md#quick-start) also works.

```sh
python tools/check_clock.py --demo steady --subject bench-02 --out outputs/steady \
  --max-drift-ppm 500 --max-missing-ticks 0
python tools/check_clock.py --demo drift --subject bench-01 --out outputs/drift \
  --max-drift-ppm 500 --max-missing-ticks 0
```

The second command deliberately returns 1. The fixtures generate a 10,000 µs
nominal period. The first adds 1 µs per tick. The second adds 12 µs and drops
one row across a window boundary. Inspect the range in each window of
`details.json` to see whether it contains the planted 100 or 1,200 ppm.

Open `outputs/drift/index.html` in a browser. Select a window to see
the timing of receipts and probes relative to the first receipt and
nominal tick period. Gap markers include ticks lost between windows.
Try a drift limit of 1,400 ppm and allow one missing tick to see which
constraint held the build. **Save windows CSV** exports every window,
including ones hidden by the filter.

The demo starts at 500 ppm and zero missing ticks. For your own input,
the explorer starts with blank limits. These controls explore possible
budgets independently of the command line. They never rewrite the
receipt or change the original exit code. Keep the HTML and exports
private because they contain information derived from the capture.

## Check your own trace

Export one **monotonic, unwrapped** counter stream covering one nominal period
and one host timebase. Each row is one expected tick. Split at resets or mode
changes. Remove identifiers and unrelated channels. The header is exact.

```csv
tick,receipt_us,probe_lower_us
203,2100000,2099900
204,2110001,
205,2120003,
206,2130005,
207,2140004,
208,2150006,
209,2160007,
210,2170007,2169907
```

- `receipt_us` is the time the host received the sample. It bounds sampling time from above.
- `probe_lower_us` is optional. Supply the host probe send time **minus**
  documented device slack only for the tick containing its marker. It must
  actually precede the sample. A receipt copied into this column invents precision.
- Use nonnegative integers. Supply 8 to 8,192 rows, up to 512 KiB. The
  maximum span is 10⁹ ticks and 10¹² µs. The tool rejects decreasing receipt
  times and repeated or decreasing ticks. It never sorts or fills gaps.

```sh
python tools/check_clock.py --input capture.csv --tick-us 10000 --tolerance-ppm 5000 \
  --subject build-17 --out outputs/build-17 --max-drift-ppm 500 --max-missing-ticks 0
```

Use a documented oscillator tolerance as the prior. A prior at or below the
acceptance budget would assume the drift limit you want to test. For this
pilot keep the prior wider than the gate. The tool balances contiguous
windows of at most 64 samples, retains every row and counts gaps between
windows. Each window assumes an affine mapping from device ticks to host time.
It independently fits the feasible region using [CIRCLE's clock solver](../models/acquisition/clock.py).
It cannot detect an offset jump exactly between windows. Missing ticks count
counter increments between received endpoints. They do not identify the
cause of loss or detect missing prefixes or suffixes.

- **Bounded** means receipt, probe and oscillator constraints overlap.
  `worst_abs_drift_ppm` uses the most extreme feasible signed slope across
  all windows, rounded outwards. `max_end_uncertainty_us` is the widest
  mapping interval at a window's last tick. Neither measures absolute network latency.
- **Unbounded** means at least one window has receipts alone.
  **Inconsistent** means no mapping fits a window. Either condition sets
  both aggregate bounds to JSON `null` and returns 1. Check the clock source,
  probe slack and counter resets before collecting another trace.

## Use in a test pipeline

Exit 0 means bounded results and all supplied budgets met. Exit 1 preserves the
failed measurements. Exit 2 indicates invalid input or an output error. Always
use a fresh output directory and check the process status. A failed write can
leave an incomplete directory. The receipt is written last.

The private output contains the exact `input.csv`, per-window `details.json`,
offline `index.html` and a compact `receipt.json` for R.A.I.N. ATLAS. The
receipt identifies the build, settings, origin and SHA-256 digests of the
input and diagnostics. A caller-supplied trace is labeled `provided`, with no assumption of
physical provenance. Keep the input private. Hashes alone cannot authenticate
the device or the operator.

For a read-only replay, repeat the command on a trusted independent copy of
the trace with the same build ID and settings. Replace `--out` with `--verify`.

```sh
python tools/check_clock.py --input capture.csv --tick-us 10000 --tolerance-ppm 5000 \
  --subject build-17 --verify outputs/build-17 --max-drift-ppm 500 --max-missing-ticks 0
```

Replay recomputes every window and compares all four files byte for byte.
Any difference returns 2. Matching data still returns 1 if the bounds are
unresolved or over budget. Keep the acceptance limits separately with your
test plan. They do not change the measurements or appear in the receipt.

For a local integration call `models.acquisition.clock_review.measure(raw_bytes,
tick_us=10000, tolerance_ppm=5000)`. Run
`python -m unittest discover -s tests -p test_clock_review.py` to check the
fixture, refusal and round-trip paths.
