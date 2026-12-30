"""The Bible is written as markdown and read as a document.

PRODUCTION_DESIGN_UI_PLAN §3.5, revised 2026-08-29, which calls this
"the ruling that matters most in this section":

    Storage and display are two different things.

The file stays exactly what it is — `context/01_ART_DIRECTION_BIBLE.md`,
written by `draft_bible`, parsed by heading, read by `generate.py` and
`bible.infer_selection`. Nothing here moves it into a database, stores
rendered HTML, or touches the heading vocabulary. What changes is that a
document about how a film looks stops being shown as a monospace
textarea by default.

Three views over ONE file. READING renders it. MARKDOWN is the literal
bytes, because that view exists to verify what the model will actually be
given and a re-render would defeat its only purpose. Edit writes back
verbatim.
"""
from __future__ import annotations

import _isolated  # noqa: F401 — throwaway home, no real keys

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

CSS = (ROOT / "app/static/styles.css").read_text(encoding="utf-8")
JS = (ROOT / "app/static/app.js").read_text(encoding="utf-8")
HTML = (ROOT / "app/static/index.html").read_text(encoding="utf-8")


def block(sel):
    return CSS.split(chr(10) + sel)[1].split("}")[0]


def reader():
    """The reader, start to end: the section model, the body renderer and
    renderBibleDoc (2026-10-04 split it into three)."""
    i = JS.index("const BIBLE_LOOK =")
    return JS[i:JS.index("const slugify =", i)]


class ThePictureComesFromWhatTheProductionHas(unittest.TestCase):


    def test_the_language_rule_lives_in_one_place(self):
        """A JS twin of `store.reference_language` would be free to drift
        from the one the renders actually use, so the server decides and
        the client reads."""
        main = (ROOT / "app/main.py").read_text(encoding="utf-8")
        self.assertIn('r["language"] = store.reference_language(r)', main)
        self.assertNotIn("function refLanguage", JS)


class TheDocumentKeepsItsOwnVoice(unittest.TestCase):
    def test_headings_are_archivo_and_not_the_chrome_s_caps(self):
        """`.panel h2` uppercases and letterspaces every heading in the
        app — right for a step label, wrong for a section of a document
        the drafter titled itself."""
        b = block(".bible-doc .bd-h2 {")
        self.assertIn("var(--sans)", b)
        self.assertIn("text-transform: none", b)
        self.assertIn("letter-spacing: normal", b)

    def test_prose_has_a_measure(self):
        """15.5px across a full workbench is a line nobody finishes."""
        self.assertIn("max-width: 68ch", block(".bible-doc {"))

    def test_a_kicker_is_courier(self):
        """Rule 2 — `###` is the machine's own sub-label."""
        self.assertIn("var(--mono)", block(".bible-doc .bd-kick {"))


class OneSectionAtATime(unittest.TestCase):
    """User 2026-10-04: "For humans looking at the interface, it should be
    a well-formatted, sectioned document." Ruled: an index, one section at
    a time, and each section editable on its own. The file is unchanged."""


    def test_selection_is_ink_never_amber(self):
        b = block(".bd-nav-item.on {")
        self.assertIn("var(--ink)", b)
        self.assertNotIn("accent", b)


if __name__ == "__main__":
    unittest.main()
