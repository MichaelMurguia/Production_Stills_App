"""One act, one name.

2026-08-07, user: the link that creates a breakdown from a location read
"Create Breakdown" on the Screenplay tab and "Make sheet" on Production
Design — the same act, two names, for the same object. Stage 03 is called
Breakdowns everywhere else, so that is the word.

Buttons are sentence case in this app ("Add images", "Read the
screenplay", "Upload a new draft"), so it is "Create breakdown".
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
PAGE = (ROOT / "app/static/screenplay.js").read_text(encoding="utf-8")


class OneActOneName(unittest.TestCase):
    def test_screenplay_says_create_or_open_breakdown(self):
        self.assertIn('const syVerb = s => (s.spec_id ? "Open" : "Create");', PAGE)
        self.assertIn("${syVerb(s)} breakdown</button>", PAGE)

    def test_the_old_sheet_wordings_are_gone(self):
        for dead in ("Make sheet", "Open sheet", "Create Sheet", "Create Breakdown"):
            self.assertNotIn(f">{dead}<", JS + PAGE, f"{dead} should be 'Create/Open breakdown'")


if __name__ == "__main__":
    unittest.main()
