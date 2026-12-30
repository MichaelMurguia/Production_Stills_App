"""Tabs never lock; an empty one is only empty (rule 22).

User, 2026-12-27: "Never lock tabs. Just keep them empty." The band used
to refuse every stage past the frontier, and every stage but the first
when no model was connected, so finished work could not even be looked at.
"""
from __future__ import annotations

import _isolated  # noqa: F401 — throwaway home, no real keys

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "app/static/app.js").read_text(encoding="utf-8")
CSS = (ROOT / "app/static/styles.css").read_text(encoding="utf-8")
HTML = (ROOT / "app/static/index.html").read_text(encoding="utf-8")


def fn(name: str) -> str:
    i = JS.index(f"async function {name}(")
    return JS[i:JS.index("\n}\n", i)]


class TabsNeverLock(unittest.TestCase):
    """rule 22"""

    def test_a_band_click_always_navigates(self):
        i = JS.index('for (const navSel of ["#nav", "#tools-nav"])')
        body = JS[i:JS.index("\n}\n", i)]
        self.assertIn("showView(view);", body)
        self.assertEqual(body.count("return"), 1, "only the not-a-button exit")

    def test_nothing_of_the_lock_is_left(self):
        for word in ("lockedStages", "lockPopover", '"s-locked"', "button.s-locked", "lock-chip",
                     "band-pop", "stage-check", "ARE LOCKED"):
            for name, src in (("js", JS), ("css", CSS), ("html", HTML)):
                self.assertNotIn(word, src, f"{word} in {name}")

    def test_each_empty_stage_says_so_and_links_back(self):
        self.assertIn("None yet", JS[JS.index("function listSpecs("):])
        self.assertIn('stageEmpty("NO SCREENPLAY YET", "script")', fn("renderSpecs"))
        panels = (ROOT / "app/static/panels.js").read_text(encoding="utf-8")
        self.assertIn("No panels yet", panels)
        self.assertIn('showView("specs")', panels)
        boards = (ROOT / "app/static/boards.js").read_text(encoding="utf-8")
        self.assertIn("No boards yet", boards)
        self.assertIn('data-a="breakdowns"', boards)

    def test_opening_production_design_starts_nothing(self):
        """Opening the page never spends, model or no model."""
        pd = (ROOT / "app/static/production_design.js").read_text(encoding="utf-8")
        i = pd.index("async function renderWizard() {")
        body = pd[i:pd.index("/* ---- drawing ---- */", i)]
        for spend in ('method: "POST"', "pzMake(", "world/build", "analyze", "suggest-anchors"):
            self.assertNotIn(spend, body, spend)

    def test_leaving_settings_while_storage_is_measured(self):
        body = fn("renderStorage")
        self.assertLess(body.index("host.isConnected"), body.index('$("#storage-cond")'))

    def test_the_tour_does_not_say_stages_lock(self):
        t = json.loads((ROOT / "app/content/tutorials/first-board.json")
                       .read_text(encoding="utf-8"))
        self.assertNotRegex(json.dumps(t), re.compile(r"stages? (are|is) locked", re.I))


if __name__ == "__main__":
    unittest.main()
