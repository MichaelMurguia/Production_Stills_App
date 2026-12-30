"""Step 03 is a row on the stage, and the cast is a screen.

PRODUCTION_DESIGN_UI_PLAN_2026-08-28 §3.4, built 2026-08-31 after the
user said the step "was not the latest design from the latest handoff".

What it was: the whole roster rendered inline in the step, 1,546px tall,
with the uncast list appearing TWICE — once at the top of the step under
its own manual-add row, once at the bottom of the roster under a second
one. Two doors to one action, on one screen.

What §3.4 asks for: on the stage, step 03 is a ROW — cast thumbnails, a
rule, uncast chips, and Open the cast. The roster and ONE uncast list
live on the cast screen, which is "a screen, not a modal".

Nothing was dropped to get there. The retired block held bulk casting
("Cast these 8"), which the surviving list did not, so it moved across —
and it still casts by the same single-cast call, so nothing is created by
a route the single button does not also take.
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
HTML = (ROOT / "app/static/index.html").read_text(encoding="utf-8")
NL = chr(10)


def step(n: str) -> str:
    """One step's own markup — bounded at the next panel, not at the next
    step, because the cast screen is a panel that sits BETWEEN two steps
    and a step-to-step slice would swallow it."""
    i = HTML.index('id="tpl-wizard"')
    seg = HTML[i:HTML.index("</template>", i)]
    a = seg.index(f'data-step="{n}"')
    nxt = seg.find('<div class="panel', a)
    return seg[a:nxt if nxt > 0 else len(seg)]


class TheStepIsAnInteractiveRibbon(unittest.TestCase):
    """Corrected by the user 2026-09-01: "each thumb is clickable, and
    brings up the casting modal — you don't have to open the full cast.
    Opening the full cast should be optional. That ribbon of characters
    should be mouse draggable. 'Open the cast' should be a button, like
    the attached, not a text link."

    The first build made the row a PREVIEW — three photographed thumbs, a
    rule, three dashed chips, a text link. Nothing in it did anything, so
    every act still meant opening the roster. It is a working surface
    now."""


    def test_the_twelve_fill_the_width(self):
        b = CSS.split(NL + ".cast-ribbon {")[1].split("}")[0]
        self.assertIn("grid-template-columns: repeat(12, minmax(0, 1fr))", b)
        self.assertNotIn("overflow-x", b)
        self.assertNotIn("touch-action", b)


    def test_an_uncast_tile_is_dashed_because_it_is_not_a_card_yet(self):
        self.assertIn(".cast-tile.uncast .cast-tile-shot { border-style: dashed; }", CSS)


class TheCastIsAScreen(unittest.TestCase):

    def test_it_replaces_the_stage_rather_than_floating_over_it(self):
        """§3.4: "a screen, not a modal" — every card on it is a card on
        Reference / Subjects, and looking at one is not a dialog."""
        self.assertIn('body[data-cast="1"] #cast-screen { display: block; }', CSS)
        self.assertIn('body[data-cast="1"] .panel.step', CSS)
        self.assertIn("#cast-screen { display: none; }", CSS)


class NoWayOfCastingWasLost(unittest.TestCase):
    def test_the_duplicate_door_is_gone(self):
        for dead in ("renderSubjectTags", "wiz-subj-tags", "wiz-subj-add",
                     "wiz-subj-name", "wiz-subj-kind"):
            self.assertNotIn(dead, JS, dead)
            self.assertNotIn(dead, HTML, dead)


if __name__ == "__main__":
    unittest.main()
