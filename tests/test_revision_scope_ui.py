"""One board across revisions — client wiring pins (2026-08-13).

Text pins over app.js in the tests/test_camera.py style: the revise
modal posts the scope, carried rows are read-only with their stated chip
and Add to revision act, and stage 05 speaks the unit's provenance grammar.
"""
from __future__ import annotations

import _isolated  # noqa: F401 — throwaway home, no real keys

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

JS = "".join((ROOT / "app/static" / f).read_text(encoding="utf-8")
             for f in ("breakdown.js", "app.js"))


class CreateRevisionIsRetired(unittest.TestCase):
    def test_no_page_offers_it(self):
        """2026-12-27: an open draft revision replaced the locked sheet at
        the next start, so nothing makes one any more."""
        for gone in ("Create revision", "/revise`", "sp-revise", "lock-revise"):
            self.assertNotIn(gone, JS)


class CarriedRowPins(unittest.TestCase):

    def test_the_header_states_the_scope(self):
        self.assertRegex(JS, r"REVISES \$\{\s*spec\.revision_scope\.revised\.length\} OF")
        self.assertIn("This panel is not part of the current revision.", JS)
        self.assertIn('data-f="revise">Add to revision', JS)
        self.assertIn("/revision-scope", JS)


class StageFivePins(unittest.TestCase):
    def test_the_picker_lists_bases_with_revision_counts(self):
        self.assertIn("` · ${u.family} REVISIONS`", JS)
        self.assertIn('uiGet("asmSpec", "")', JS)
        self.assertIn('baseOf(uiGet("asmSpec", ""))', JS)

    def test_the_stale_slot_states_the_choice(self):
        self.assertIn("STALE_APPROVAL", JS)
        self.assertIn("RE-RENDER ON THE WORKBENCH OR KEEP", JS)
        self.assertIn("data-keep=", JS)
        self.assertIn("/board-keeps/", JS)

    def test_provenance_chips(self):
        self.assertIn("` · FROM R${s.from_revision}`", JS)
        self.assertIn('" · KEPT"', JS)
        self.assertIn("BUILT ON R", JS)

    def test_the_arrange_room_reads_the_unit_pool(self):
        self.assertIn("candidates?scope=base", JS)
        self.assertIn("data-gate-keep", JS)

    def test_stage_four_labels_revisions(self):
        self.assertIn("· R${revOf(s)}", JS)


if __name__ == "__main__":
    unittest.main()
