"""Stage 03 in the step vocabulary — STEP_SEQUENCE_SPEC Part 3, mock
hier-5a. The spec calls this "a transfer that should cost nothing"; these
assert it transferred rather than being redrawn, and pin the two rulings
that are the user's rather than the designer's."""
from __future__ import annotations

import _isolated  # noqa: F401 — throwaway home, no real keys

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

JS = (ROOT / "app/static/app.js").read_text(encoding="utf-8")
SHEET = (ROOT / "app/static/breakdown.js").read_text(encoding="utf-8")
CSS = (ROOT / "app/static/styles.css").read_text(encoding="utf-8")


def block(sel: str) -> str:
    bodies = re.findall(re.escape(sel) + r"\s*{([^}]*)}", CSS)
    assert bodies, f"missing rule: {sel}"
    return "\n".join(bodies)


class TheTransfer(unittest.TestCase):
    def test_one_step_renderer_serves_both_surfaces(self):
        """A second drawing of the same vocabulary is how two surfaces
        start disagreeing — stage 03 binds the same seqStep()."""
        self.assertIn("function seqStep({", JS)
        self.assertEqual(JS.count("function seqStep({"), 1)
        self.assertIn("seqStep({", SHEET)
        self.assertNotIn("function seqStep", SHEET)

    def test_the_vocabulary_class_is_not_the_workbenchs(self):
        self.assertIn('panel.className = "panel spec-editor seq"', SHEET)
        self.assertIn(".seq .verb, .seq .text-act", CSS)


class TheGateAndTheQuestions(unittest.TestCase):

    def test_questions_are_a_step_with_their_consequence(self):
        seg = SHEET
        self.assertIn('step("03", "questions", "OPEN QUESTIONS"', seg)
        # RULED 2026-10-07 (user): no on-page explanations or instructions. The consequence
        # lives in the answer modal (modals are kept), not on the step.
        self.assertNotIn("ANSWER ONE AND IT BECOMES CANON", seg)
        self.assertIn("An answer becomes canon for this", SHEET)
        self.assertIn("render is told not to invent one", SHEET)

    def test_the_mode_aware_copy_survives(self):
        # RULED 2026-10-07 (user): no on-page explanations or instructions. It survives in the
        # answer modal, mode-aware as before.
        self.assertNotIn("EXPLORING IS HOW YOU DECIDE THEM", JS)
        self.assertIn("A design exploration is where these get decided", SHEET)


class ConfirmationsAreAdvisoryHereToo(unittest.TestCase):
    def test_nothing_in_the_sequence_gates_the_act(self):
        i = SHEET.index("function lockReasons(")
        self.assertNotIn("ticksOf", SHEET[i:SHEET.index("\n}\n", i)])
        self.assertIn("lock.disabled = !!lockReasons(b).length", SHEET)


if __name__ == "__main__":
    unittest.main()
