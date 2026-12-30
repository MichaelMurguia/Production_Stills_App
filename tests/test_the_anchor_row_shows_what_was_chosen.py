"""The anchor cards wear the look they were set to.

User, 2026-08-30: *"the anchors are not showing the correct preview
images, which makes me wonder if they are properly selected at all."*

They were properly selected. Three separate faults made the row lie about
it, and each one alone was enough:

1. **The row painted before the fields were filled.** `refreshRefs()` runs
   at the top of `renderWizard`; the interview that holds the anchors' own
   words loaded two thousand lines further down. Every load painted from
   three empty inputs, so a stored anchor showed the "nothing here"
   hatching and only corrected itself if some later act happened to redraw
   the row.

2. **The row painted before the catalogues arrived.** The style libraries
   are fetched from their markdown documents; nothing waited for them, so
   every lookup missed an empty array.

3. **The hero looked for photographs only.** Five of the ten board
   rendering styles have a drawn plate and no photographed frame — they
   could not have shown a picture even with the first two fixed.

And one rule that had drifted into two copies: which catalogue entry a
stored value IS. The picker had it; the hero grew its own, slightly
different. That is how a card ends up wearing a picture that belongs to
something else.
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
CSS = (ROOT / "app/static/styles.css").read_text(encoding="utf-8")
NL = chr(10)


def between(start: str, end: str) -> str:
    """A window bounded by two real landmarks, never by a line count — a
    fixed offset stops meaning what it meant the next time the file grows.
    """
    i = JS.index(start)
    return JS[i:JS.index(end, i)]


class OneMatcherNotTwo(unittest.TestCase):
    def test_the_resolver_exists_once(self):
        self.assertEqual(JS.count("function styleFor("), 1)


    def test_it_still_recognises_the_captured_house_card(self):
        """Its value is re-derived from the bible on every open, so a
        bible that gained a line would otherwise stop matching its own
        answer (user-caught 2026-08-16)."""
        seg = between("function styleFor(", "\nfunction styleArt(")
        self.assertIn('x.key === "house"', seg)
        self.assertIn("slice(0, 110)", seg)

    def test_nothing_matches_nothing(self):
        seg = between("function styleFor(", "\nfunction styleArt(")
        self.assertIn("if (!v) return null", seg)


class EveryStyleCanShowItself(unittest.TestCase):
    """The catalogues are read from markdown at runtime, so this asserts
    against the documents rather than against a list in a test."""

    def styles(self, lib):
        from app import style_docs
        return style_docs.styles(lib)

    def plate_keys(self):
        i = JS.index("const STYLE_PLATES = {")
        return set(re.findall(r'"([^"]+)":\s*"[^"]+"', JS[i:JS.index("}", i)]))

    def shot_keys(self):
        import json
        return set(json.loads(
            (ROOT / "app/static/style-plates/index.json").read_text(encoding="utf-8")))

    def test_every_style_has_either_a_photograph_or_a_drawn_plate(self):
        drawn, shot = self.plate_keys(), self.shot_keys()
        missing = [f"{lib}/{st['key']}"
                   for lib in ("texture", "cinematography", "rendering")
                   for st in self.styles(lib)
                   if st["key"] not in shot and st["name"] not in drawn]
        self.assertEqual(missing, [], f"no picture at all: {missing}")

    def test_no_rendering_rests_on_the_drawn_plate_any_more(self):
        """The reason the photograph-only hero showed nothing. Stated as a
        number so that shooting frames for them is visible here: five until
        2026-10-17, when the rest were rendered."""
        shot = self.shot_keys()
        only_drawn = [st["key"] for st in self.styles("rendering")
                      if st["key"] not in shot]
        self.assertEqual(len(only_drawn), 0, only_drawn)


class TheHeroTakesTheDrawnPlate(unittest.TestCase):
    def seg(self):
        return between("function styleArt(", "\nfunction plateShots(")

    def test_a_photograph_wins(self):
        self.assertIn("if (shots.length) return { src: shots[0], drawn: false }",
                      self.seg())

    def test_then_the_house_cards_own_panel(self):
        self.assertIn("if (st.shot) return { src: st.shot, drawn: false }", self.seg())

    def test_then_the_drawn_plate_as_a_picture(self):
        """The catalogue cell inlines the SVG; the hero paints a
        background-image and needs a URL, so the same markup goes over as
        a data URI rather than being drawn a second way."""
        s = self.seg()
        self.assertIn("PLATE[st.plate]", s)
        self.assertIn('"data:image/svg+xml," + encodeURIComponent(svg)', s)
        self.assertIn("drawn: true", s)


class TheRowWaitsForWhatItReads(unittest.TestCase):


    def test_that_wait_costs_one_fetch_a_session_not_one_a_refresh(self):
        """refreshRefs runs on every upload, approval and deletion."""
        self.assertIn("PLATE_SHOTS ??= fetch", JS)
        self.assertIn("if (!card || card._adopted) return;", JS)


class TheLabelsSurviveAPicture(unittest.TestCase):
    def test_the_top_pair_has_a_scrim_like_the_bottom_pair(self):
        """Only a problem once the pictures started arriving: the role
        label washed out over a bright sky."""
        b = CSS.split("\n.anchor-hero::before {")[1].split("}")[0]
        self.assertIn("linear-gradient(to bottom", b)
        self.assertIn("pointer-events: none", b)

    def test_it_sits_under_the_labels_and_over_the_picture(self):
        top = CSS.split("\n.anchor-hero::before {")[1].split("}")[0]
        lab = CSS.split("\n.ah-role, .ah-state {")[1].split("}")[0]
        self.assertIn("z-index: 1", top)
        self.assertIn("z-index: 2", lab)


class TheTakeoverLetsThePageThrough(unittest.TestCase):
    """User, 2026-08-30: *"needs to be translucent showing the panel
    behind — maybe .75 opacity — otherwise it is too disconcerting."*

    Opaque, it read as the app having gone away. Translucent, the lock
    reads as a pause."""

    def body(self):
        return CSS.split("\n.sp-takeover {")[1].split("}")[0]

    def test_it_is_translucent(self):
        b = self.body()
        self.assertIn("75%", b)
        self.assertIn("transparent", b)
        self.assertNotIn("background: var(--bg);", b)

    def test_it_still_covers_the_page_it_locks(self):
        b = self.body()
        self.assertIn("position: fixed", b)
        self.assertIn("inset: 0", b)


class AProposalShowsTheLookItProposes(unittest.TestCase):
    """User, 2026-08-30, on a freshly read screenplay: *"preview images
    are still not showing on the anchor cards."*

    They were the PROPOSED cards. A proposal named a style in words over
    an opaque panel, so the one card in the app whose whole job is "here
    is a look, do you want it" was the one card showing no look."""


    def test_the_proposal_speaks_in_hold_not_amber(self):
        """Amber would be the third colour on a card already carrying two,
        saying the word its own kicker says two lines below.

        Since LEGIBILITY_FLOOR (2026-09-12) the hold is on the overlay's
        own dashed border rather than on its words — `--hold` is not one
        of the floor's seven text colours. What this guards is unchanged:
        a proposal is a HOLD, and it is never amber."""
        self.assertIn(".ah-state.prop { color: var(--ink-faint); }", CSS)
        self.assertNotIn("var(--accent)",
                         CSS.split(".ah-state.prop {")[1].split("}")[0])
        prop = CSS.split(chr(10) + ".ah-prop {")[1].split("}")[0]
        self.assertIn("border: 1px dashed var(--hold)", prop)


class TheHouseSlotKeepsItsPhotographs(unittest.TestCase):
    """Rendering slot 0 is the HOUSE slot: the client renames that style's
    key to "house" and keeps the document's own key on `docKey`. The plate
    manifest is written against the documents, so it files that style's
    photographs under the original key — and asking for them by `key`
    returned nothing.

    The first rendering style in the catalogue was therefore the one style
    that could never show its photograph, in the picker cell as much as on
    the anchor card. It is also the style the screenplay read proposed."""

    def test_the_manifest_is_asked_by_the_documents_key(self):
        self.assertIn("const plateKey = st => st.docKey || st.key;", JS)


    def test_the_slot_still_carries_the_documents_key(self):
        seg = between("const loadRenderStyles = async ()", "\n// UNCANONIZED")
        self.assertIn("out[0].docKey = out[0].key;", seg)
        self.assertIn('out[0].key = "house";', seg)

    def test_the_style_it_stands_on_has_photographs_to_lose(self):
        """If this ever stops being true the bug above stops being one,
        and this test should be deleted rather than adjusted."""
        import json
        m = json.loads(
            (ROOT / "app/static/style-plates/index.json").read_text(encoding="utf-8"))
        from app import style_docs
        first = style_docs.styles("rendering")[0]
        self.assertIn(first["key"], m, first["key"])


class ThePeriodSaysWhatTheReadFound(unittest.TestCase):
    """User, 2026-09-11: "This is dumb: you can put text into the app based
    on specific screenplays. That's a development note, not an app
    message. Get rid of it. For period, auto fill from screenplay and
    allow author to edit it."

    The line named a failure from ONE production's screenplay. The read
    already asks for the period and already yields to a hand-set one; what
    was missing was the card saying so when the read came back empty."""

    def seg(self):
        i = JS.index('<span class="read-log-kicker">TIME AND PLACE</span>')
        return JS[i:JS.index("read-tiles", i)]

    def test_the_development_note_is_gone(self):
        for gone in ("WW2 aircraft", "far-future salt pan"):
            self.assertNotIn(gone, JS, gone)


    def test_the_read_still_asks_the_screenplay_for_it(self):
        w = (ROOT / "app/wizard.py").read_text(encoding="utf-8")
        self.assertIn('"period": "WHEN the story' + "'" + 's main action takes place', w)
        self.assertIn('"place": "WHERE the main action takes place', w)
        self.assertIn("Say UNSTATED if the screenplay genuinely does not fix a period", w)

    def test_a_hand_set_period_survives_a_re_read(self):
        """Auto-fill must never overrule the author — a scan that fails to
        find one would otherwise erase what they typed."""
        w = (ROOT / "app/wizard.py").read_text(encoding="utf-8")
        self.assertIn('if _no_period(out.get("period")) and not _no_period(prior.get("period")):',
                      w)


if __name__ == "__main__":
    unittest.main()
