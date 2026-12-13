"""Refresh the Rev B viewer's placement snapshot and render the README loop.

Run with Python, Pillow and Node with Playwright + Chromium installed.
Set CHROMIUM_PATH to use a system Chromium. --placements-only needs only Python.
The interactive viewer itself is one offline HTML file.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
VIEWER = ROOT / "diagrams/circle-3d-viewer.html"
OUT_GIF = ROOT / "diagrams/circle-3d-animation.gif"


def placements():
    """Extract [reference, value, x, y, pads] from build_clean_pcb.py's emitted format."""
    boards = {}
    for name in ("main", "ppg"):
        board = f"circle-{name}"
        source = (ROOT / "hardware" / board / f"{board}.kicad_pcb").read_text(encoding="utf-8")
        rows = []
        for footprint in source.split("(footprint ")[1:]:
            ref = re.search(r'\(property "Reference" "([^"]+)"', footprint)
            value = re.search(r'\(property "Value" "([^"]+)"', footprint)
            at = re.search(r"\(at ([\d.]+) ([\d.]+)(?: (90|180))?\)", footprint)
            pads = []
            if not ref or not value or not at:
                raise ValueError(f"Unsupported {board} footprint: {footprint[:80]}")
            for line in footprint.splitlines():
                if "(pad " not in line:
                    continue
                shape = re.search(
                    r'\(pad "[^"]+" \S+ (rect|roundrect|circle) '
                    r'\(at ([-.0-9]+) ([-.0-9]+)\) \(size ([.0-9]+) ([.0-9]+)\)', line)
                if not shape:
                    raise ValueError(f"Unsupported pad: {line}")
                x, y, w, h = map(float, shape.groups()[1:])
                if at[3] == "90":
                    x, y, w, h = y, -x, h, w
                elif at[3] == "180":
                    x, y = -x, -y
                drill = re.search(r'\(drill ([.0-9]+)\)', line)
                pad = [x, y, w, h]
                if drill:
                    pad.extend((float(drill[1]), int(shape[1] == "circle")))
                pads.append(pad)
            if not pads:
                raise ValueError(f"Missing pads for {board} {ref[1]}")
            rows.append([ref[1], value[1], float(at[1]), float(at[2]), pads])
        if not rows or len(rows) != len({row[0] for row in rows}):
            raise ValueError(f"Missing or duplicate references in {board}")
        boards[name] = rows
    return boards


def refresh_viewer():
    text = VIEWER.read_text(encoding="utf-8")
    data = json.dumps(placements(), separators=(",", ":")).replace(']]],["', ']]],\n    ["')
    data = data.replace("<", r"\u003c")
    start = '<script id="placements" type="application/json">\n'
    before, body = text.split(start)
    _, after = body.split("</script>", 1)
    VIEWER.write_text(before + start + data + "\n</script>" + after, encoding="utf-8")


# Drive the actual viewer at fixed angles rather than sampling real-time playback.
# No renderer, placement data or chamber geometry is duplicated in the GIF.
CAPTURE = r"""
const {chromium} = require("playwright");
const [url, output, frames] = process.argv.slice(1);
(async () => {
  const browser = await chromium.launch({executablePath:process.env.CHROMIUM_PATH || undefined});
  try {
    const page = await browser.newPage({viewport:{width:940,height:508}, reducedMotion:"reduce"});
    const errors=[];
    page.on("pageerror", err=>errors.push(err.message));
    await page.goto(url);
    await page.addStyleTag({content:`
      .row, .foot, nav { display:none }
      body { min-height:0 }
      main { background:#0c171d }
      header { min-height:50px }
      .warning span, .desktop { display:inline; margin-left:8px }
      .warning span { font-size:12px }
      .warning, .rev { font-size:13px }
      .marker { font-size:16px }
      .marker small { font-size:13px }
    `});
    await page.evaluate(()=>{
      document.querySelector(".warning span").textContent="Unbuilt · Chamber at separate scale";
      resize();
    });
    for (let i=0; i<frames; i++) {
      await page.evaluate(t=>{
        yaw = 23+14*Math.sin(t);
        pitch = 48+6*Math.sin(2*t);
        const lift = Math.min(1,Math.max(0,.52-.74*Math.cos(t)));
        split = lift*lift*(3-2*lift);
        draw();
      }, i*2*Math.PI/frames);
      if(errors.length) throw new Error(errors.join("\n"));
      await page.screenshot({path:output+"/"+i+".png"});
    }
  } finally {
    await browser.close();
  }
})().catch(error=>{console.error(error);process.exitCode=1;});
"""


def render():
    from PIL import Image

    count = 54
    with tempfile.TemporaryDirectory() as output:
        subprocess.run(["node", "-e", CAPTURE, VIEWER.as_uri(), output, str(count)],
                       cwd=ROOT, check=True)
        # Keep static typography and fine lines stable with one palette across the loop.
        with Image.open(Path(output) / "0.png") as img:
            palette = img.convert("RGB").quantize(colors=128)
        frames = []
        for i in range(count):
            with Image.open(Path(output) / f"{i}.png") as image:
                frames.append(image.convert("RGB").quantize(palette=palette, dither=Image.Dither.NONE))
        frames[0].save(OUT_GIF, save_all=True, append_images=frames[1:],
                       loop=0, duration=100, optimize=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--placements-only", action="store_true")
    args = parser.parse_args()
    refresh_viewer()
    if not args.placements_only:
        render()
