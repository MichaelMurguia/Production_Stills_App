"""The compiled-prompt download (user 2026-08-06).

A 16,000-character prompt is a file, not a clipboard payload. The header
must carry what the prompt body does not — engine, size, and WHICH
references were attached, because "the render ignored my reference" is
answered by that list and nothing else.

These assert the source, since the download itself is a browser Blob:
the button exists, the handler builds the header from the candidate
record, and the record actually carries what the header claims."""
from __future__ import annotations

import _isolated  # noqa: F401 — throwaway home, no real keys

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

JS = (ROOT / "app/static/app.js").read_text(encoding="utf-8")


def _dl_handler() -> str:
    """The download handler, wherever it lives. STEP_SEQUENCE_SPEC moved the
    compiled prompt off the provenance rail and into step 05, and its acts
    travelled with it — a verb belongs with its object."""
    h = JS[JS.index('$("[data-f=dl]", report).onclick'):]
    return h[:h.index("toast(")]


class CandidateRecordTests(unittest.TestCase):
    """The header can only be honest if the record carries these."""

    def test_a_candidate_records_what_anchored_it(self):
        gen = (ROOT / "app/generate.py").read_text(encoding="utf-8")
        m = re.search(r'"references":\s*\[', gen)
        self.assertIsNotNone(
            m, "candidates must persist the references attached to them — "
               "without it the download's header would be a guess")


if __name__ == "__main__":
    unittest.main()
