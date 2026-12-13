import json
import unittest
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).parents[1]

class DiagramTests(unittest.TestCase):
    def test_mermaid_system_contains_required_terms(self):
        text = (ROOT / "diagrams/system-architecture.mmd").read_text(encoding="utf-8")
        for term in ("Human", "Sense", "Preserve", "Infer", "Decide", "Intervene", "Verify"):
            self.assertIn(term, text)

    def test_mermaid_safety_contains_required_terms(self):
        text = (ROOT / "diagrams/safety-boundaries.mmd").read_text(encoding="utf-8")
        for term in ("BAT_HUMAN", "LAB_ISO", "USB_PRESENT", "DEBUG_ATTACHED", "EXTERNAL_EXPANSION_ATTACHED"):
            self.assertIn(term, text)

    def test_mermaid_resonance_contains_required_terms(self):
        arch_text = (ROOT / "diagrams/resonance-architecture.mmd").read_text(encoding="utf-8")
        for term in ("CIRCLE Rev B", "Resonance Experimental System", "ISOW7742", "PowerSensors"):
            self.assertIn(term, arch_text)

        safety_text = (ROOT / "diagrams/resonance-safety-boundary.mmd").read_text(encoding="utf-8")
        for term in ("BAT_HUMAN", "ISOW7742", "LAB_ISO", "NO CONDUCTIVE PATH"):
            self.assertIn(term, safety_text)

    def test_mermaid_emergence_contains_required_terms(self):
        emergence_text = (ROOT / "diagrams/emergence-architecture.mmd").read_text(encoding="utf-8")
        for term in ("CIRCLE Rev B Platform", "ATOM Emergence Sandbox", "CircleTelemetryBridge", "Moderators", "Targets", "Operators", "Analyses"):
            self.assertIn(term, emergence_text)

    def test_mermaid_quantum_pnt_contains_required_terms(self):
        pnt_text = (ROOT / "diagrams/quantum-pnt-architecture.mmd").read_text(encoding="utf-8")
        for term in ("MULTIMODAL SENSING DOMAIN", "CirclePNTBridge", "15-STATE ESTIMATION ENGINE", "Cold-Atom Interferometer", "Gravity Gradiometer"):
            self.assertIn(term, pnt_text)

    def test_rendered_svgs_exist_and_warn(self):
        for name in (
            "system-architecture.svg",
            "safety-boundaries.svg",
            "resonance-architecture.svg",
            "resonance-safety-boundary.svg",
            "resonance-geometry.svg",
            "emergence-architecture.svg",
            "quantum-pnt-architecture.svg",
        ):
            path = ROOT / "diagrams" / name
            self.assertTrue(path.exists(), f"Missing rendered diagram: {name}")
            self.assertIn("ENGINEERING REVIEW ONLY", path.read_text(encoding="utf-8"))
            ET.parse(path)

    def test_3d_animation_and_viewer_exist(self):
        gif_path = ROOT / "diagrams" / "circle-3d-animation.gif"
        html_path = ROOT / "diagrams" / "circle-3d-viewer.html"
        self.assertTrue(gif_path.exists())
        self.assertGreater(gif_path.stat().st_size, 10000)
        self.assertTrue(html_path.exists())
        self.assertIn("ENGINEERING REVIEW ONLY", html_path.read_text(encoding="utf-8"))

    def test_offline_viewer_matches_rev_b_footprints(self):
        from tools.render_3d_animation import placements

        html = (ROOT / "diagrams/circle-3d-viewer.html").read_text(encoding="utf-8")
        self.assertNotRegex(html, r'(?:src|href)="https?://')
        data = html.split('<script id="placements" type="application/json">')[1].split("</script>")[0]
        self.assertEqual(json.loads(data), placements(), "Run tools/render_3d_animation.py")

    def test_hardware_animation_exists_and_warns(self):
        text = (ROOT / "diagrams" / "circle-hardware-animation.html").read_text(encoding="utf-8")
        for term in ("ENGINEERING REVIEW ONLY", "Designed, not built.", "BAT_HUMAN", "LAB_ISO", "ISOW7742", "no chamber exists"):
            self.assertIn(term, text)

if __name__ == "__main__":
    unittest.main()
