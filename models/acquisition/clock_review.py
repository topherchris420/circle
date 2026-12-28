"""Review one counter stream without acquiring samples or starting a controller.

A receipt bounds a sample time from above. An optional probe is a *lower*
bound in the same host clock, after the caller has subtracted device slack.
No arrival-only fit is silently promoted to a two-sided measurement.
"""

from __future__ import annotations

import csv
import io
import math
import re

from .clock import bound_mapping

HEADER = ("tick", "receipt_us", "probe_lower_us")
MAX_BYTES = 512 * 1024
MAX_ROWS = 8192
WINDOW = 64  # The hull solver enumerates intersections. Bound its working set.
Row = tuple[int, int, int | None]


def sample_trace(mode: str) -> bytes:
    """Two synthetic, reproducible counter traces, with no physiological data."""
    if mode not in {"steady", "drift"}:
        raise ValueError("expected steady or drift")
    period = 10001 if mode == "steady" else 10012
    lines = [",".join(HEADER)]
    for index in range(192):
        tick = index + int(mode == "drift" and index >= 64)
        when = 1000000 + tick * period
        receipt = when + 60 + index % 7
        lower = str(when - 40) if index % 8 in (0, 7) else ""
        lines.append(f"{tick},{receipt},{lower}")
    return ("\n".join(lines) + "\n").encode("ascii")


def _parse(raw: bytes) -> list[Row]:
    if len(raw) > MAX_BYTES:
        raise ValueError(f"trace exceeds {MAX_BYTES} bytes")
    rows: list[Row] = []
    try:
        reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
        if tuple(next(reader, [])) != HEADER:
            raise ValueError("expected CSV header " + ",".join(HEADER))
        for index, row in enumerate(reader, 2):
            if len(rows) == MAX_ROWS:
                raise ValueError(f"trace exceeds {MAX_ROWS} rows")
            if len(row) != 3 or not row[0] or not row[1] or any(
                v and not re.fullmatch(r"[0-9]{1,16}", v) for v in row
            ):
                raise ValueError(f"row {index} needs integer tick, receipt_us and optional probe_lower_us")
            tick, receipt = map(int, row[:2])
            probe = int(row[2]) if row[2] else None
            if rows and (tick <= rows[-1][0] or receipt < rows[-1][1]):
                raise ValueError(f"row {index} needs an increasing tick and a nondecreasing receipt")
            rows.append((tick, receipt, probe))
    except (UnicodeError, csv.Error) as exc:
        raise ValueError("expected a UTF-8 CSV trace") from exc
    if len(rows) < 8:
        raise ValueError("at least eight receipts are required")
    # Work on differences, so Unix-scale times never lose microseconds in float64.
    tick0, host0, _ = rows[0]
    result = [(k - tick0, y - host0, p - host0 if p is not None else None) for k, y, p in rows]
    if any(k > 10**9 or y > 10**12 or (p is not None and abs(p) > 10**12) for k, y, p in result):
        raise ValueError("split traces that span over 1 billion ticks or 10^12 microseconds")
    return result


def _window(rows: list[Row], start: int, tick_us: int, tolerance_ppm: int) -> dict:
    tick0, host0, _ = rows[0]
    ticks = [k - tick0 for k, _, _ in rows]
    receipts = [y - host0 for _, y, _ in rows]
    probes = [(k - tick0, p - host0) for k, _, p in rows if p is not None]
    delta = tick_us * tolerance_ppm / 1_000_000
    bounds = bound_mapping(ticks, receipts, [k for k, _ in probes], [p for _, p in probes],
                           (tick_us - delta, tick_us + delta), tick=ticks[-1])
    entry = {
        "first_sample": start, "receipts": len(rows), "probes": len(probes),
        "missing_ticks": ticks[-1] + 1 - len(ticks),
        "status": "inconsistent" if not bounds.consistent else "unbounded" if not probes else "bounded",
        "min_drift_ppm": None, "max_drift_ppm": None, "end_uncertainty_us": None,
    }
    if bounds.consistent and bounds.slope_min_us is not None and bounds.slope_max_us is not None:
        # Round bounds outwards. A displayed integer interval must retain the truth.
        entry["min_drift_ppm"] = math.floor((bounds.slope_min_us / tick_us - 1) * 1_000_000)
        entry["max_drift_ppm"] = math.ceil((bounds.slope_max_us / tick_us - 1) * 1_000_000)
        entry["end_uncertainty_us"] = math.ceil(max(0., bounds.width_us))
    return entry


def measure(raw: bytes, *, tick_us: int = 10_000, tolerance_ppm: int = 5_000) -> dict:
    """Compute a conservative clock envelope over all rows, including the tail."""
    if type(tick_us) is not int or not 1 <= tick_us <= 1_000_000:
        raise ValueError("tick_us must be an integer from 1 to 1000000")
    if type(tolerance_ppm) is not int or not 0 <= tolerance_ppm <= 100_000:
        raise ValueError("tolerance_ppm must be an integer from 0 to 100000")
    rows = _parse(raw)
    if rows[-1][0] * tick_us > 10**12:
        raise ValueError("nominal trace duration exceeds 10^12 microseconds")
    # Balance the blocks rather than losing a short final partial window.
    count = math.ceil(len(rows) / WINDOW)
    edges = [i * len(rows) // count for i in range(count + 1)]
    windows = [_window(rows[a:b], a, tick_us, tolerance_ppm) for a, b in zip(edges, edges[1:])]
    for window in windows[1:]:
        start = window["first_sample"]
        window["missing_ticks"] += rows[start][0] - rows[start - 1][0] - 1
    bounded = all(w["status"] == "bounded" for w in windows)
    metrics = {
        "receipts": len(rows),
        "probes": sum(w["probes"] for w in windows),
        "missing_ticks": rows[-1][0] + 1 - len(rows),
        "windows": count,
        "unbounded_windows": sum(w["status"] == "unbounded" for w in windows),
        "inconsistent_windows": sum(w["status"] == "inconsistent" for w in windows),
        "worst_abs_drift_ppm": max(max(abs(w["min_drift_ppm"]), abs(w["max_drift_ppm"]))
                                   for w in windows) if bounded else None,
        "max_end_uncertainty_us": max(w["end_uncertainty_us"] for w in windows) if bounded else None,
    }
    return {"settings": {"tick_us": tick_us, "tolerance_ppm": tolerance_ppm, "window_limit": WINDOW},
            "metrics": metrics, "windows": windows}
