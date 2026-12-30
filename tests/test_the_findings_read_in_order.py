"""The findings show what the read found, not just how much of it.

PRODUCTION_DESIGN_UI_PLAN_2026-08-28 §3.3, built 2026-08-31 — the other
half of the plan that was never built, alongside §3.4.

Three things it asks for that the findings did not do:

1. **Design languages as image-led cards**, not Courier chips. A design
   language is what a panel is ALLOWED to look like, and a row of words
   is the one presentation that shows none of it. The picture is real:
   references carry a language scope (`store.reference_language`), so a
   card leads with one actually scoped to it, and states its blank when
   there is none (B3).

2. **Environments as rows naming their locations in Courier**, not a grid
   of cards stating a COUNT of locations — the one fact about an
   environment you cannot act on.

3. **Subjects as chips with the act they lead to.** The SUBJECTS counter
   always pointed at step 03, but what it counted was never shown here,
   so the number was the whole of what the read said about the cast.

NOT built, and deliberately: the plan's 120px thumb on each environment
row. An environment has no picture anywhere in this app, and a slot that
can never fill is worse than no slot. Logged for the designer.

Also superseded: §3.3 puts the logline first at 20px. The user moved it
out of these findings entirely on 2026-08-31 — it rides above the whole
stage now. A pass that "finishes the plan" must not bring it back.
"""
from __future__ import annotations

import _isolated  # noqa: F401 — throwaway home, no real keys

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

JS = (ROOT / "app/static/app.js").read_text(encoding="utf-8")
CSS = (ROOT / "app/static/styles.css").read_text(encoding="utf-8")
NL = chr(10)


class DesignLanguagesLeadWithAPicture(unittest.TestCase):


    def test_that_sentence_is_prose_and_readable(self):
        """Rule 2 — Archivo carries prose; Courier is for machine data.
        It was 9px uppercase Courier, which reads as an error code on a
        broken image."""
        b = CSS.split(NL + ".lang-shot.none i {")[1].split("}")[0]
        self.assertIn("font-family: var(--sans)", b)
        self.assertIn("font-size: var(--t-body)", b)
        # The section sets uppercase + tracking on `.fgroup` and it
        # INHERITS all the way down, so a sentence rendered as a wide
        # caps label until both were reset here (measured from the DOM,
        # 2026-09-12 — the stylesheet alone looked correct).
        self.assertIn("text-transform: none", b)
        self.assertIn("letter-spacing: 0", b)


    def test_a_proposed_language_is_hold_and_dashed(self):
        b = CSS.split(NL + ".lang-card.proposed {")[1].split("}")[0]
        self.assertIn("dashed", b)
        self.assertIn("var(--hold)", b)
        self.assertNotIn("--accent", b)


if __name__ == "__main__":
    unittest.main()
