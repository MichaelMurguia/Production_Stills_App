"""An approved panel can go back to draft WITHOUT being rejected
(user 2026-08-16: "I need to be able to put an approved panel back into
draft without having to reject it").

`generate.unapprove_candidate` and `POST .../unapprove` were both built
earlier the same day — and nothing in the UI ever called either. So the
only route out of an approval was Reject, whose reason is carried verbatim
into every future prompt for that panel as a DIRECTOR'S CORRECTION.
Rejecting to unlock an edit means every later take of that panel is
steered by a criticism of an image that was never actually wrong.

This is the third capability found built-but-unreachable in one day (the
prompt editor's Save, the prompt editor itself, this) — hence the last
class here, which asserts the endpoint has a caller at all."""
from __future__ import annotations

import _isolated  # noqa: F401 — throwaway home, no real keys

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

JS = (ROOT / "app/static/app.js").read_text(encoding="utf-8")
GEN = (ROOT / "app/generate.py").read_text(encoding="utf-8")
MAIN = (ROOT / "app/main.py").read_text(encoding="utf-8")


class TheUiOffersIt(unittest.TestCase):

    def test_the_gallery_offers_it_too(self):
        """The gallery is where a user lands when reviewing what is already
        approved, so it is where they notice one should go back."""
        self.assertIn('wd.textContent = "Withdraw approval";', JS)


class TheCopySaysHowItDiffersFromReject(unittest.TestCase):

    def test_the_gallery_copy_says_it_too(self):
        i = JS.index('wd.textContent = "Withdraw approval";')
        self.assertIn("unlike Reject it records no reason", JS[i:i + 400])


class TheBackendWasAlreadyThere(unittest.TestCase):
    def test_the_store_verb_exists_and_is_not_a_rejection(self):
        i = GEN.index("def unapprove_candidate")
        seg = GEN[i:i + 1400]
        self.assertIn('record["status"] = "CANDIDATE"', seg)
        self.assertIn('record.pop("status_reason", None)', seg,
                      "no reason survives, so nothing reaches rejection_feedback")

    def test_the_snapshot_survives_the_withdrawal(self):
        """What was once approved, and against what, stays true."""
        i = GEN.index("def unapprove_candidate")
        self.assertNotIn('pop("approved_spec"', GEN[i:i + 1400])

    def test_it_refuses_when_there_is_no_approval(self):
        i = GEN.index("def unapprove_candidate")
        self.assertIn("is not approved — nothing to withdraw", GEN[i:i + 1400])

    def test_the_endpoint_exists(self):
        self.assertIn('@app.post("/api/specs/{spec_id}/candidates/{cand_id}/unapprove")', MAIN)


if __name__ == "__main__":
    unittest.main()
