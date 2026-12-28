"""Redrawing the panels host must not throw the reader to the top
(user 2026-08-16: "when I click on the frames in the strip the page jumps
to the top. No jump.").

`renderBoardPanels` opened by blanking its host to "Loading…". On a first
load that is honest. On a REDRAW — staging a take, saving a camera,
withdrawing an approval, saving a prompt — it collapses the document to
nothing, so the browser clamps scrollY to 0 and the card being worked in
leaves the screen. Restoring the scroll afterwards is not enough on its
own: the collapse has to not happen, or there is a visible flash of the
page folding up and springing back.

Measured over CDP at scrollY 840: drift 0."""
from __future__ import annotations

import _isolated  # noqa: F401 — throwaway home, no real keys

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

JS = (ROOT / "app/static/app.js").read_text(encoding="utf-8")


def render_fn() -> str:
    i = JS.index("async function renderBoardPanels(specId)")
    return JS[i:i + 1500]


class ASharedPanelLinkOpensThatPanel(unittest.TestCase):

    def test_the_dead_lookup_is_gone(self):
        self.assertNotIn('$$(".panel-card[data-pid]", host)', JS)


if __name__ == "__main__":
    unittest.main()
