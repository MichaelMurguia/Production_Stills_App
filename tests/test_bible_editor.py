"""The Art Direction Bible panel: one button, at the top, four verbs.

User, 2026-08-22:

    "I should not have to detail out how creating, editing, and saving
    should work. Make it all one button." — and then: "It should be at the
    top of the Art Direction Bible section. Have a regenerate button only
    once created."

The panel had a gold DRAFT that wrote into an editor and stopped, and a
grey SAVE underneath that was the only thing which actually opened
Breakdowns — so the step's one primary action produced a result that
changed nothing, and deciding how those decomposed was left to the user.

Now the primary control is a single button whose verb is always the next
true thing, and Regenerate joins it only once a bible exists.

    no bible, editor empty   Create Art Direction Bible
    no bible, text pasted    Save Art Direction Bible
    saved                    Edit          + Regenerate
    editing                  Save          (Regenerate hidden)
"""

import _isolated  # noqa: F401 — throwaway home, no real keys

import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
JS = (ROOT / "app" / "static" / "app.js").read_text(encoding="utf-8")
HTML = (ROOT / "app" / "static" / "index.html").read_text(encoding="utf-8")
CSS = (ROOT / "app" / "static" / "styles.css").read_text(encoding="utf-8")


def panel() -> str:
    i = HTML.index('<div class="panel step" data-step="4">')
    return HTML[i:HTML.index('<div class="panel step" data-step="5">', i)]


class ThereIsOneButton(unittest.TestCase):


    def test_the_old_second_button_is_gone(self):
        for gone in ('id="style-save"', "style-save-gate",
                     "NOTHING TO EDIT UNTIL A BIBLE EXISTS"):
            self.assertNotIn(gone, HTML, f"{gone} outlived the one-button pass")


if __name__ == "__main__":
    unittest.main()
