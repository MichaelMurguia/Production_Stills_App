"""Copy that names a wizard step names the right one.

Reported 2026-08-22: a gate line read "Draft it in step 5", and step 5 is
the Model Test. The Bible is step 4.

The cause was a renumbering. On 2026-08-16 the separate look interview was
dissolved into the anchor cards — "the anchor cards ARE that statement
now" — which removed a step and shifted every later one down by one. The
panels were renumbered. The prose that pointed at them was not, so every
reference past the removed step has been one too high ever since:

    Color Palette column   said step 2   actually step 1 (Anchors)
    Cast the film          said step 4   actually step 3
    Art Direction Bible    said step 5   actually step 4

Nothing failed. Every one of those sentences reads perfectly and sends the
user to the wrong panel — the exact failure mode a test suite exists to
catch and this one could not, because no test knew where a step was.

So the truth is DERIVED here, from the markup, rather than restated. The
rail's own labels and the panels' own `data-step` attributes are the
authority; copy is checked against them. Renumber again and this file
fails until the prose is brought along.
"""

import _isolated  # noqa: F401 — throwaway home, no real keys

import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
HTML = (ROOT / "app" / "static" / "index.html").read_text(encoding="utf-8")
JS = (ROOT / "app" / "static" / "app.js").read_text(encoding="utf-8")
WIZ = (ROOT / "app" / "wizard.py").read_text(encoding="utf-8")

# id -> the data-step panel that contains it, read off the markup.
_STEP_OPEN = re.compile(r'<div class="panel step" data-step="(\d+)"')


def step_of(needle: str) -> int:
    """Which numbered step panel contains this markup."""
    i = HTML.index(needle)
    opens = [(m.start(), int(m.group(1))) for m in _STEP_OPEN.finditer(HTML)
             if m.start() < i]
    assert opens, f"{needle!r} is not inside a numbered step"
    return opens[-1][1]


CSS = (ROOT / "app" / "static" / "styles.css").read_text(encoding="utf-8")


def tabs() -> dict:
    """Since R4 (2026-10-16) the TABS are what the user reads on screen; the
    CSS says which numbered panel each tab shows. {tab label: step}."""
    seg = JS[JS.index("const PD_TABS = ["):JS.index("const PD_LABEL")]
    labels = dict(re.findall(r'\["(\w+)", "([^"]+)"\]', seg))
    rule = r'body\[data-pd-tab="(\w+)"\] \.wiz-v3 > \.panel\.step\[data-step="(\d)"\]'
    out = {}
    for tab, n in re.findall(rule, CSS):
        out.setdefault(labels[tab].lower(), int(n))
    return out


class TheTabsAgreeWithThePanels(unittest.TestCase):
    """Two independent statements of where things live."""

    def test_the_bible_tab_shows_the_bible_panel(self):
        self.assertEqual(step_of('id="wiz-draft"'), tabs()["bible"])

    def test_the_world_tab_shows_the_design_plan_panel(self):
        self.assertEqual(step_of("<h2>Build Design Plan"), tabs()["world"])

    def test_the_anchors_tab_shows_the_anchor_panel(self):
        self.assertEqual(step_of('data-role="WORLD_TEXTURE"'), tabs()["style anchors"])

    def test_the_model_test_rides_with_the_anchors(self):
        """Not one of R4's six tabs; it tests the anchors and the Bible, so
        it sits at the foot of Style anchors."""
        self.assertIn('body[data-pd-tab="anchors"] .wiz-v3 > .panel.step[data-step="5"]', CSS)


class CopyPointsAtTheRightPlace(unittest.TestCase):
    """No step numbers are on screen any more, so copy names a TAB. A
    leftover "step N" points at nothing the user can see."""

    def test_no_copy_points_at_a_step_number(self):
        html = re.sub(r"<!--.*?-->", "", HTML, flags=re.S)
        for pat in (r"Production Design step \d", r"[Ss]tep \d built the design plan"):
            self.assertNotRegex(html, pat)
        self.assertNotRegex(WIZ, r"Bible first \(step \d\)")

    def test_the_server_refusal_names_the_bible_tab(self):
        self.assertIn("Draft and save the Bible first (Bible tab).", WIZ)

    def test_the_empty_bible_toast_points_nowhere(self):
        # RULED 2026-10-07 (user): an error keeps its reason, drops advice.
        self.assertIn('toast("The bible is empty", true)', JS)
        self.assertNotRegex(JS, r"The bible is empty — ")

    def test_the_swatch_result_names_where_they_landed(self):
        self.assertNotRegex(JS, r"LANDS IN STEP (\d+) / COLOUR")
        self.assertIn("PROPOSED IN COLOR PALETTE · ", JS)
        self.assertIn('data-f="sw-goto">REVIEW THEM</button>', JS)


if __name__ == "__main__":
    unittest.main()
