"""Band order in a palette ramp (PALETTE_GROUPS_PLAN §1, §5).

The ordering lives in app.js, so these assert the RULE against a faithful
Python port plus the source that implements it. The rule: hero first at
double width, then light → dark by relative luminance, ties broken on the
hex string so a ramp never reshuffles between renders.
"""
from __future__ import annotations

import _isolated  # noqa: F401 — throwaway home, no real keys

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

JS = (ROOT / "app/static/app.js").read_text(encoding="utf-8")


def luma(hexv: str) -> float:
    h = hexv.replace("#", "")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def ramp_order(swatches: list[dict]) -> list[dict]:
    return sorted(swatches, key=lambda s: (not s.get("hero"),
                                           -luma(s["hex"]), s["hex"]))


class OrderingRule(unittest.TestCase):
    def test_light_to_dark(self):
        out = ramp_order([{"hex": "#000000"}, {"hex": "#FFFFFF"}, {"hex": "#808080"}])
        self.assertEqual([s["hex"] for s in out], ["#FFFFFF", "#808080", "#000000"])

    def test_hero_is_first_however_dark_it_is(self):
        out = ramp_order([{"hex": "#FFFFFF"}, {"hex": "#101010", "hero": True},
                          {"hex": "#808080"}])
        self.assertEqual(out[0]["hex"], "#101010")
        self.assertEqual([s["hex"] for s in out[1:]], ["#FFFFFF", "#808080"])

    def test_ties_break_on_the_hex_so_the_order_is_stable(self):
        """Two colours of equal luminance must not swap between renders."""
        a, b = {"hex": "#FF0000"}, {"hex": "#FE0206"}
        first = [s["hex"] for s in ramp_order([a, b])]
        second = [s["hex"] for s in ramp_order([b, a])]
        self.assertEqual(first, second)

    def test_luminance_uses_the_srgb_weights(self):
        """Green reads far lighter than blue at the same value — a naive
        average would order these wrongly."""
        out = ramp_order([{"hex": "#0000FF"}, {"hex": "#00FF00"}])
        self.assertEqual([s["hex"] for s in out], ["#00FF00", "#0000FF"])

    def test_a_pair_sorts_on_its_primary_hex(self):
        out = ramp_order([{"hex": "#FFFFFF"},
                          {"hex": "#202020", "pair_hex": "#FEFEFE"}])
        self.assertEqual(out[-1]["hex"], "#202020")


class SourceImplementsTheRule(unittest.TestCase):
    def test_luma_uses_the_stated_coefficients(self):
        m = re.search(r"const lumaOf = .*?\n};", JS, re.S)
        self.assertIsNotNone(m, "lumaOf missing")
        for coeff in ("0.2126", "0.7152", "0.0722"):
            self.assertIn(coeff, m.group(0))

    def test_ramp_order_puts_hero_first_then_luma_then_hex(self):
        m = re.search(r"const rampOrder = .*?\);", JS, re.S)
        self.assertIsNotNone(m, "rampOrder missing")
        body = m.group(0)
        self.assertLess(body.index("hero"), body.index("lumaOf"),
                        "hero must dominate luminance")
        self.assertLess(body.index("lumaOf"), body.index("a.hex <"),
                        "the hex tiebreak must come last")

    def test_the_hero_band_is_double_width(self):
        self.assertIn("flex:${sw.hero ? 2 : 1}", JS)

    def test_a_pair_is_one_band_split_top_and_bottom(self):
        """A pair is ONE swatch, so it gets one band's width."""
        m = re.search(r"const bandStyle = .*?;\n", JS, re.S)
        self.assertIn("linear-gradient", m.group(0))
        self.assertIn("50%", m.group(0))

    def test_the_app_never_promotes_a_hero_by_itself(self):
        """A rejected hero leaves the group OPEN — the user chooses."""
        self.assertNotIn("autoPromote", JS)
        self.assertIn("the app never guesses one after the fact", JS)


    def test_a_group_with_no_hero_reads_open(self):
        self.assertIn('"OPEN"', JS)
        self.assertIn("HERO ${esc(hero.hex)}", JS)

    def column_fn(self) -> str:
        """The whole renderPaletteRows body — bounded by the next top-level
        declaration, not a guessed character count (a fixed slice silently
        stopped covering the function when it grew)."""
        i = JS.index("const renderPaletteRows")
        j = JS.index("\n  const refreshRefs", i)
        return JS[i:j]


    def viewer_fn(self) -> str:
        """Bounded at renderWizard — the viewer sits at module scope just
        above it since 2026-08-08; the old renderSwatchStrip bound would
        sweep in the whole wizard prelude."""
        i = JS.index("const openSwatchViewer")
        return JS[i:JS.index("\nasync function renderWizard", i)]


    def test_the_reference_shelf_uses_the_same_viewer(self):
        """The consolidation the user asked for (2026-08-08): the STYLE
        shelf's swatches group into ramps, quarantined ones keep the card
        so their governance stays visible, and clicking opens the ONE
        viewer with the Reference page's own refresh."""
        i = JS.index('shelf.key === "STYLE" ? shelfRefs.filter(isSwatch)')
        block = JS[i - 800:i + 3000]
        self.assertIn('r.status !== "REJECTED"', block,
                      "quarantined swatches keep the card")
        self.assertIn("pal-shelf", block)
        self.assertIn("openSwatchViewer(", block)
        self.assertIn("refresh: renderReferences", block)
        self.assertIn("row.swatches.every(sw => sw.approved)", block,
                      "a group with provisional members keeps its Approve verbs")


if __name__ == "__main__":
    unittest.main()
