"""A LOCK is not a FREEZE.

User 2026-08-16: "If I have not generated a panel, and I edit a breakdown,
I need to be able to edit that panel in the breakdown. If it has an
approved panel rendered - then I should be blocked and informed why, but
NOT if there is no approved panel. It should be allowed."

The server has always worked this way. `save_spec` on a locked sheet calls
`_refuse_frozen_edits`, which refuses a panel's own fields only when THAT
panel has an approved take, and the board-level fields only when some
panel does. The UI disabled every input the moment the sheet locked, so a
locked breakdown with nothing rendered was read-only for a reason the
server would never have enforced — and the only way forward was Unlock &
edit, which VOIDS the approval, or a whole revision.

What is pinned here is the server's half; tests/test_breakdown_page.py runs
the page's."""
from __future__ import annotations

import _isolated  # noqa: F401 — throwaway home, no real keys

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

JS = (ROOT / "app/static/breakdown.js").read_text(encoding="utf-8")
STORE = (ROOT / "app/store.py").read_text(encoding="utf-8")


class TheServerRuleIsPerPanel(unittest.TestCase):
    def test_a_locked_save_is_filtered_not_refused(self):
        i = STORE.index("def save_spec")
        seg = STORE[i:STORE.index("def approve_spec", i)]
        self.assertIn("_refuse_frozen_edits(spec_id, current, spec)", seg)
        self.assertNotIn("is already approved and locked", seg,
                         "a locked sheet is amendable, not sealed")

    def test_only_an_approved_panel_freezes_its_own_fields(self):
        i = STORE.index("def _refuse_frozen_edits")
        seg = STORE[i:i + 1400]
        self.assertIn("approved = approved_takes_by_panel(spec_id)", seg)
        self.assertIn("if not approved:\n        return", seg,
                      "nothing approved means nothing frozen")
        self.assertIn("refuse_if_panel_approved(spec_id, pid,", seg)

    def test_board_fields_freeze_only_once_something_is_approved(self):
        i = STORE.index("def _refuse_frozen_edits")
        self.assertIn("refuse_if_any_panel_approved(spec_id, changed_board)",
                      STORE[i:i + 1400])


class TheStripStatesWhichCase(unittest.TestCase):
    def test_it_distinguishes_all_three(self):
        """"LOCKED — read-only" was simply false in two of the three
        states, and a gate that lies is worse than no gate."""
        # RULED 2026-10-07 (user): no on-page explanations or instructions. Still three cases,
        # still never a lie — each a label now.
        e = JS
        self.assertIn("Nothing is approved yet, so you can unlock it", e)
        self.assertIn("To change the scene, first withdraw", e)
        self.assertIn("Every panel is approved", e)

    def test_it_never_claims_read_only_outright(self):
        self.assertNotIn("Approved and read-only — objects, panels, and the ledger cannot change here",
                         JS)


if __name__ == "__main__":
    unittest.main()
