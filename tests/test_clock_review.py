"""Engineering fixtures only. No sensor, actuator or person is involved."""

import base64
import contextlib
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from models.acquisition.clock_review import measure, sample_trace
from tools.check_clock import main


class ClockReviewTest(unittest.TestCase):
    def test_bounds_contain_the_planted_oscillator_and_capture_one_missing_tick(self):
        for mode, ppm, gaps in [("steady", 100, 0), ("drift", 1200, 1)]:
            result = measure(sample_trace(mode))
            metrics = result["metrics"]
            self.assertEqual(metrics["missing_ticks"], gaps)
            self.assertEqual(sum(w["missing_ticks"] for w in result["windows"]), gaps)
            self.assertEqual(metrics["unbounded_windows"], 0)
            self.assertEqual(metrics["inconsistent_windows"], 0)
            self.assertGreaterEqual(metrics["worst_abs_drift_ppm"], ppm)
            self.assertLess(metrics["worst_abs_drift_ppm"], ppm + 250)
            self.assertEqual(sum(w["receipts"] for w in result["windows"]), metrics["receipts"])
            for window in result["windows"]:
                self.assertLessEqual(window["min_drift_ppm"], ppm)
                self.assertGreaterEqual(window["max_drift_ppm"], ppm)

    def test_unobserved_lower_bound_stays_unknown_for_the_whole_trace(self):
        rows = sample_trace("steady").decode().splitlines()
        for i in range(1, 65):
            rows[i] = rows[i].rsplit(",", 1)[0] + ","
        result = measure("\n".join(rows).encode())
        self.assertEqual(result["metrics"]["unbounded_windows"], 1)
        self.assertIsNone(result["metrics"]["worst_abs_drift_ppm"])
        self.assertIsNone(result["metrics"]["max_end_uncertainty_us"])
        self.assertEqual(result["windows"][0]["status"], "unbounded")

    def test_impossible_probes_are_evidence_not_zero_drift(self):
        rows = sample_trace("steady").decode().splitlines()
        tick, receipt, _ = rows[1].split(",")
        rows[1] = f"{tick},{receipt},{int(receipt) + 1}"
        result = measure("\n".join(rows).encode())
        self.assertEqual(result["metrics"]["inconsistent_windows"], 1)
        self.assertIsNone(result["metrics"]["worst_abs_drift_ppm"])

    def test_gaps_and_clock_resets_at_window_edges_are_not_hidden(self):
        rows = sample_trace("steady").decode().splitlines()
        del rows[65]
        result = measure("\n".join(rows).encode())
        self.assertEqual(result["metrics"]["missing_ticks"], 1)
        rows[65] = rows[64]
        with self.assertRaisesRegex(ValueError, "tick"):
            measure("\n".join(rows).encode())

    def test_rejects_bad_inputs_instead_of_repairing_them(self):
        raw = sample_trace("steady")
        for malformed in (b"", b"\xff", raw.replace(b"tick", b"time"), raw + b"1,2,nan\n",
                          raw + b"500,1,\n", raw + b"500,9,1,5\n", raw + b"\n"):
            with self.subTest(malformed=malformed[-20:]), self.assertRaises(ValueError):
                measure(malformed)
        for kwargs in ({"tick_us": 0}, {"tolerance_ppm": -1}, {"tick_us": True}):
            with self.assertRaises(ValueError):
                measure(raw, **kwargs)

    def test_exact_input_and_diagnostics_travel_with_receipt_without_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            trace = Path(tmp) / "private.csv"
            trace.write_bytes(sample_trace("steady").replace(b"\n", b"\r\n"))
            out = Path(tmp) / "receipt"
            args = ["--input", str(trace), "--tick-us", "10000", "--subject", "bench-1", "--out", str(out)]
            self.assertEqual(main(args), 0)
            receipt = json.loads((out / "receipt.json").read_bytes())
            self.assertEqual(receipt["origin"], "provided")
            self.assertEqual(receipt["producer"], "circle.clock/v1")
            self.assertEqual((out / "input.csv").read_bytes(), trace.read_bytes())
            for name, field in [("input.csv", "input_sha256"), ("details.json", "details_sha256")]:
                self.assertEqual(receipt[field], "sha256:" + hashlib.sha256((out / name).read_bytes()).hexdigest())
            self.assertEqual(main(args), 2)
            self.assertEqual(main(["--demo", "steady", "--out", str(out / "other"), "--subject", "../bad"]), 2)
            self.assertFalse((out / "other").exists())

    def test_equal_budget_passes_and_failed_measurements_survive(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            bound = measure(sample_trace("drift"))["metrics"]["worst_abs_drift_ppm"]
            args = ["--demo", "drift", "--subject", "test"]
            for i, (limit, gaps, expected) in enumerate([(bound, 1, 0), (bound - 1, 1, 1), (bound, 0, 1)]):
                out = Path(tmp) / str(i)
                status = main([*args, "--max-drift-ppm", str(limit), "--max-missing-ticks", str(gaps),
                               "--out", str(out)])
                self.assertEqual(status, expected)
                self.assertTrue((out / "receipt.json").exists())

    def test_replay_recomputes_and_keeps_budget_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            directory = Path(tmp) / "run"
            args = ["--demo", "drift", "--subject", "build-1"]
            self.assertEqual(main([*args, "--out", str(directory)]), 0)
            replay = [*args, "--verify", str(directory)]
            self.assertEqual(main(replay), 0)
            self.assertEqual(main([*replay, "--max-missing-ticks", "0"]), 1)
            self.assertEqual(main(["--demo", "steady", *replay[2:]]), 2)
            for name in ("input.csv", "details.json", "receipt.json", "index.html"):
                path = directory / name
                old = path.read_bytes()
                path.write_bytes(old + b" ")
                self.assertEqual(main(replay), 2)
                self.assertEqual(path.read_bytes(), old + b" ")
                path.write_bytes(old)

    def test_explorer_displays_relative_times_and_preserves_gap_at_window_start(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            out = Path(tmp) / "run"
            self.assertEqual(main(["--demo", "drift", "--subject", "build-1", "--out", str(out)]), 0)
            page = (out / "index.html").read_text(encoding="utf-8")
            self.assertIn("default-src 'none'", page)
            self.assertIn("connect-src 'none'", page)
            for name in ("style", "script"):
                block = page.split(f"<{name}>", 1)[1].split(f"</{name}>", 1)[0]
                digest = base64.b64encode(hashlib.sha256(block.encode()).digest()).decode()
                self.assertIn(f"{name}-src 'sha256-{digest}'", page)
            payload = page.split("const { receipt, windows, traces } = ", 1)[1].split(";", 1)[0]
            data = json.loads(payload)
            self.assertEqual(data["receipt"], json.loads((out / "receipt.json").read_bytes()))
            self.assertEqual(data["windows"], json.loads((out / "details.json").read_bytes())["windows"])
            self.assertEqual([row[0][0] for row in data["traces"]], [0, 0, 0])
            self.assertEqual(sum(len(row) for row in data["traces"]), 192)
            self.assertEqual(sum(row[0][2] for row in data["traces"]), 1)
            self.assertIn('id="flagged"', page)
            self.assertIn('id="csv"', page)
