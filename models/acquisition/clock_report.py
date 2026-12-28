"""Self-contained window explorer. Only relative timestamp differences enter the plot."""

from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path

from .clock_review import _parse


def render(raw: bytes, windows: list[dict], receipt: dict) -> bytes:
    rows = _parse(raw)
    period = receipt["settings"]["tick_us"]
    traces = []
    for window in windows:
        start = window["first_sample"]
        tick0, receipt0, _ = rows[start]
        points = []
        for i in range(start, start + window["receipts"]):
            tick, when, lower = rows[i]
            nominal = receipt0 + (tick - tick0) * period
            gap = tick - rows[i - 1][0] - 1 if i else 0
            points.append([when - nominal, lower - nominal if lower is not None else None, gap])
        traces.append(points)

    data = {"receipt": receipt, "windows": windows, "traces": traces}
    raw_data = json.dumps(data, separators=(",", ":"), sort_keys=True, allow_nan=False)
    template = Path(__file__).with_name("clock_report.html").read_text(encoding="utf-8")
    placeholder = "/*DATA*/ null"
    if template.count(placeholder) != 1:
        raise ValueError("expected one trace placeholder in the report")
    page = template.replace(placeholder, raw_data.replace("<", r"\u003c"))
    for name in ("style", "script"):
        content = page.split("<" + name + ">", 1)[1].split("</" + name + ">", 1)[0]
        digest = base64.b64encode(hashlib.sha256(content.encode("utf-8")).digest()).decode("ascii")
        page = page.replace(name.upper() + "_HASH", "sha256-" + digest, 1)
    return page.encode("utf-8")
