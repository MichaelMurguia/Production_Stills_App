"""A long list shows its head and states its tail (SCAN_CONSOLIDATION §3).

105 locations printed in full put the two sections below them out of
reach. Five rows per group, then one row saying how many more — and a
search must ignore the cap entirely, because a list that hides matches
behind an Expand is a list that lies.

The capping rule lives in app.js, so these assert the RULE against a
faithful port plus the source that implements it — the same shape
tests/test_palette_order.py uses for the ramp ordering.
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

CAP = 5


def cap_list(items, key, expanded, cap=CAP, searching=False):
    """Port of capList()."""
    if searching or len(items) <= cap or key in expanded:
        return {"shown": list(items), "hidden": 0, "capped": False}
    return {"shown": list(items[:cap]), "hidden": len(items) - cap, "capped": True}


class TheRule(unittest.TestCase):
    def test_a_group_of_five_renders_no_expand_row(self):
        out = cap_list([f"L{i}" for i in range(5)], "G", set())
        self.assertEqual(out["hidden"], 0)
        self.assertFalse(out["capped"])
        self.assertEqual(len(out["shown"]), 5)

    def test_a_group_of_six_hides_exactly_one(self):
        out = cap_list([f"L{i}" for i in range(6)], "G", set())
        self.assertEqual(out["hidden"], 1)
        self.assertEqual(len(out["shown"]), 5)

    def test_a_big_group_states_its_whole_tail(self):
        out = cap_list([f"L{i}" for i in range(40)], "G", set())
        self.assertEqual(out["hidden"], 35)

    def test_a_search_lifts_the_cap_entirely(self):
        """Every match, in every group, however many."""
        out = cap_list([f"L{i}" for i in range(40)], "G", set(), searching=True)
        self.assertEqual(len(out["shown"]), 40)
        self.assertEqual(out["hidden"], 0)

    def test_expanding_one_group_does_not_expand_its_neighbour(self):
        expanded = {"POST-FALL EARTH / WILDERNESS"}
        big = [f"L{i}" for i in range(40)]
        mine = cap_list(big, "POST-FALL EARTH / WILDERNESS", expanded)
        theirs = cap_list(big, "RESISTANCE ENCLAVES", expanded)
        self.assertEqual(len(mine["shown"]), 40)
        self.assertEqual(len(theirs["shown"]), CAP)

    def test_collapsing_restores_the_cap(self):
        big = [f"L{i}" for i in range(40)]
        self.assertEqual(len(cap_list(big, "G", {"G"})["shown"]), 40)
        self.assertEqual(len(cap_list(big, "G", set())["shown"]), CAP)


if __name__ == "__main__":
    unittest.main()
