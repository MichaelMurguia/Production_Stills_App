"""Production Design, round 4: an Overview with primary tabs and item pages.

PRODUCTION_DESIGN_R4_BENTO_2026-10-16 (folded into DESIGN_SYSTEM.md). The
page opens on Overview — every picture in the project grouped by category,
each group a named panel. Two ways into any group, always: the tabs, and the
pictures. A tab SHOWS the parts of the stage that belong to it, so every
control keeps its one implementation.
"""
from __future__ import annotations

import _isolated  # noqa: F401 — throwaway home, no real keys

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "app/static/app.js").read_text(encoding="utf-8")
CSS = (ROOT / "app/static/styles.css").read_text(encoding="utf-8")
HTML = (ROOT / "app/static/index.html").read_text(encoding="utf-8")


def r4():
    i = JS.index("PRODUCTION_DESIGN_R4_BENTO (2026-10-16). The page opens on Overview")
    return JS[i:JS.index("let pdOpen = () => {};", i)]


class TheHeaderIsATitleAndTabs(unittest.TestCase):

    def test_the_step_rail_is_gone(self):
        self.assertNotIn("wiz-rail", HTML + JS)
        self.assertNotIn("const RAIL = [", JS)


    def test_the_current_tab_is_the_one_amber_on_the_bar(self):
        b = CSS.split("\n.pd-tab.on {")[1].split("}")[0]
        self.assertIn("border-bottom-color: var(--accent)", b)
        b = CSS.split("\n.pd-tab {")[1].split("}")[0]
        self.assertNotIn("--accent", b)

    def test_tabs_are_the_largest_navigation_on_the_page(self):
        b = CSS.split("\n.pd-tab {")[1].split("}")[0]
        self.assertIn("font-size: var(--t-body)", b)
        self.assertIn("font-weight: 600", b)
        self.assertIn("padding: 14px 20px", b)


class EachTabShowsItsPartOfTheStage(unittest.TestCase):
    def test_which_panel_each_tab_shows(self):
        for tab, step in (("anchors", 1), ("anchors", 5), ("world", 2),
                          ("locations", 2), ("bible", 4)):
            self.assertIn(f'body[data-pd-tab="{tab}"] .wiz-v3 > .panel.step[data-step="{step}"]', CSS)

    def test_world_and_locations_split_the_design_plan(self):
        self.assertIn('body[data-pd-tab="world"] #wiz-locs-sec', CSS)
        self.assertIn('body[data-pd-tab="locations"] #wiz-analysis > :not(#wiz-locs-sec)', CSS)


class Overview(unittest.TestCase):


    def test_the_grid(self):
        self.assertIn(".pd-bento { display: grid; grid-template-columns: repeat(12, minmax(0, 1fr)); gap: 14px; }", CSS)
        for span in (12, 8, 6, 4):
            self.assertIn(f".pd-span-{span} {{ grid-column: span {span}; }}", CSS)

    def test_a_panel_is_bg_on_a_line_border(self):
        b = CSS.split("\n.pd-panel {")[1].split("}")[0]
        self.assertIn("background: var(--bg)", b)
        self.assertIn("border: 1px solid var(--line)", b)


if __name__ == "__main__":
    unittest.main()
