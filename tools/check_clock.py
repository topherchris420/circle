"""Offline clock review for monotonic device-counter traces. Engineering review only."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from models.acquisition.clock_report import render
from models.acquisition.clock_review import MAX_BYTES, measure, sample_trace


def _dump(value: dict) -> bytes:
    return (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n").encode("utf-8")


def _digest(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--demo", choices=("steady", "drift"))
    source.add_argument("--input", type=Path, help="CSV with tick,receipt_us,probe_lower_us")
    parser.add_argument("--tick-us", type=int, help="nominal microseconds per tick, required for --input")
    parser.add_argument("--tolerance-ppm", type=int, default=5000, help="oscillator prior, not a pass threshold")
    parser.add_argument("--subject", required=True, help="non-sensitive build ID")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--out", type=Path, help="new private directory, including raw input")
    target.add_argument("--verify", type=Path, help="recompute and compare an existing directory without writing")
    parser.add_argument("--max-drift-ppm", type=int, help="return 1 if the worst bound exceeds this budget")
    parser.add_argument("--max-missing-ticks", type=int, help="return 1 if the gap count exceeds this budget")
    args = parser.parse_args(argv)
    try:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", args.subject):
            raise ValueError("invalid subject, use 1–64 letters, digits, dots, underscores or hyphens")
        if any(b is not None and b < 0 for b in (args.max_drift_ppm, args.max_missing_ticks)):
            raise ValueError("budgets cannot be negative")
        if args.demo:
            if args.tick_us is not None or args.tolerance_ppm != 5000:
                raise ValueError("demo uses its fixed 10000 us tick and 5000 ppm prior")
            raw, tick_us = sample_trace(args.demo), 10000
        else:
            if args.tick_us is None:
                raise ValueError("supply --tick-us from the device specification")
            if not args.input.is_file():
                raise ValueError("input must be a regular file")
            with args.input.open("rb") as stream:
                raw = stream.read(MAX_BYTES + 1)
            tick_us = args.tick_us
        result = measure(raw, tick_us=tick_us, tolerance_ppm=args.tolerance_ppm)
        details = _dump(result)
        metrics = result["metrics"]
        receipt = {
            "schema": "vers3dynamics.measurements/v1", "producer": "circle.clock/v1",
            "subject": args.subject, "origin": "synthetic" if args.demo else "provided",
            "input_sha256": _digest(raw), "details_sha256": _digest(details),
            "settings": result["settings"], "metrics": metrics,
        }
        report = render(raw, result["windows"], receipt)
        files = (("input.csv", raw), ("details.json", details), ("index.html", report),
                 ("receipt.json", _dump(receipt)))
        if args.verify is not None:
            for name, expected in files:
                path = args.verify / name
                if args.verify.is_symlink() or path.is_symlink() or not path.is_file():
                    raise ValueError(f"expected a regular {name}")
                with path.open("rb") as handle:
                    if handle.read(len(expected) + 1) != expected:
                        raise ValueError(f"{name} differs from recomputed evidence")
            print("Replay matched input, diagnostics, receipt and interactive report.")
        else:
            args.out.mkdir(mode=0o700, parents=True, exist_ok=False)
            for name, data in files:
                with (args.out / name).open("xb") as handle:
                    handle.write(data)
            print(f"Private timing explorer: {args.out / 'index.html'}")
        drift = metrics["worst_abs_drift_ppm"]
        print(f"{args.subject} ({receipt['origin']}) | {metrics['receipts']} receipts | "
              f"missing ticks: {metrics['missing_ticks']} | "
              f"worst absolute drift bound {str(drift) + ' ppm' if drift is not None else 'unknown'}")
        return int(drift is None or (args.max_drift_ppm is not None and drift > args.max_drift_ppm)
                   or (args.max_missing_ticks is not None and metrics["missing_ticks"] > args.max_missing_ticks))
    except (OSError, ValueError) as exc:
        print(f"clock review: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
