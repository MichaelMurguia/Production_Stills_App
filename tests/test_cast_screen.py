"""The cast screen — a roster, and a detail that is a screen.

PRODUCTION_DESIGN_UI_PLAN §3.4, revised 2026-08-29.

The subject card led with its name and a row of chrome and put the
photograph in a strip below three controls. But the photograph IS the
reference — the thing every prompt of that subject is held to — and it
was the smallest element on its own card.

The detail is a screen and not a modal for the same reason: a modal
would put a scrim between a director and that one image.

This screen owns no data. Every card on it is a card on Reference /
Subjects, and it says so on the roster.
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


class ThePictureIsTheCard(unittest.TestCase):
    def test_a_character_and_a_vehicle_keep_their_own_ratios(self):
        """1:1.25 for a character, 1.85:1 for a vehicle or a prop, and
        never letterboxed into the other shape."""
        self.assertIn("aspect-ratio: .8", block(".cast-shot {"))
        self.assertIn("aspect-ratio: 1.85",
                      CSS.split('.cast-card[data-kind="VEHICLE"] .cast-shot,')[1].split("}")[0])

    def test_the_card_carries_no_chrome_of_its_own(self):
        b = block(".cast-card {")
        self.assertIn("background: none", b)
        self.assertIn("border: 0", b)

    def test_a_card_with_no_photograph_hatches_rather_than_reserving(self):
        self.assertIn("repeating-linear-gradient", block(".cast-shot.none {"))


class TheDetailIsAScreen(unittest.TestCase):

    def test_the_picture_is_the_largest_thing_on_it(self):
        """§3.4: "The subject's picture is the largest thing on it, at the
        subject's own ratio." The rule is that it LEADS its own column and
        keeps its ratio — not a particular pixel width. It was 560px,
        which was a number of my own choosing rather than the mock's: a
        1:1.25 portrait at 560 is 700px tall, and the specification beside
        it ended a third of the way down, which makes the page a picture
        with a caption. 380 is the mock's proportion."""
        b = block(".cast-detail {")
        self.assertIn("grid-template-columns: minmax(0, 380px)", b)
        hero = block(".cd-hero {")
        self.assertIn("aspect-ratio: .8", hero)
        self.assertIn('.cast-detail[data-kind="VEHICLE"] .cd-hero', CSS)


if __name__ == "__main__":
    unittest.main()
