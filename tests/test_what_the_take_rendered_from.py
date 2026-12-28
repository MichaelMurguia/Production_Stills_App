"""C4 — a take can say what it was actually rendered from.

The record keeps two prompts and they are not the same thing. `prompt` is
the steps 01-04 compile at render time, kept as the governance record.
`render_prompt` is the text the image model received, present only when an
override rode — a saved panel prompt, or a one-take edit.

No screen showed either. "Preview prompt" reads the panel's CURRENT
compile, which for any take older than the last edit describes a render
that never happened.

Two days of the 2026-08-25 cinematography investigation were spent reading
`prompt` and reasoning about renders it had never described. Four
conclusions drawn from it were wrong, and the tests below exist so nobody
repeats that from the UI.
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
GEN = (ROOT / "app/generate.py").read_text(encoding="utf-8")


def handler() -> str:
    i = JS.index('const readSent = $("[data-f=read-sent]", card);')
    return JS[i:JS.index('const readCine = $(', i)]


class TheTakeSaysWhatItRenderedFrom(unittest.TestCase):

    def test_the_record_still_keeps_both(self):
        """The UI change must not tempt anyone into storing only one."""
        self.assertIn('"prompt": prompt,', GEN)
        self.assertIn('record["render_prompt"] = override', GEN)
        self.assertIn('"prompt_source": "edited" if override else "spec"', GEN)


if __name__ == "__main__":
    unittest.main()
