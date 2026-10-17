"""The product's rules ship with the product.

User, 2026-10-17: "Anything that has been put into claude MD and would not
ship with the app needs to be extracted from claude md and put in the
deployed version of the app." CLAUDE.md sits at the repo root and is not
in a release; `app/` is. So the rules live in app/PRODUCT_RULES.md, each
naming the code that enforces it, and this checks every name still exists.
"""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

RULES = ROOT / "app" / "PRODUCT_RULES.md"


class TheRulesShip(unittest.TestCase):
    def test_they_live_inside_app(self):
        self.assertTrue(RULES.exists())
        rel = (ROOT / "scripts" / "stage_release.py").read_text(encoding="utf-8")
        self.assertIn('INCLUDE = ["app",', rel, "app/ is what a release carries")

    def test_every_enforcer_named_still_exists(self):
        text = RULES.read_text(encoding="utf-8")
        refs = re.findall(r"`(app/[^`:]+)::([^`]+)`", text)
        self.assertGreater(len(refs), 20)
        for path, needle in refs:
            src = (ROOT / path).read_text(encoding="utf-8")
            self.assertIn(needle, src, f"{path} no longer contains {needle!r}")

    def test_every_rule_names_an_enforcer(self):
        text = RULES.read_text(encoding="utf-8")
        for block in re.split(r"\n## ", text)[1:]:
            self.assertIn("Enforced by:", block, block.splitlines()[0])

    def test_claude_md_points_at_them_rather_than_holding_them(self):
        md = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn("app/PRODUCT_RULES.md", md)
        self.assertNotIn("Strictly sequential: screenplay", md)
        self.assertNotIn("| Nav band stage locks |", md)


if __name__ == "__main__":
    unittest.main()
