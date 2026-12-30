"""The screenplay proposes the look, and colour leaves step 01.

Two user-directed changes, 2026-08-29.

FIRST — an LLM reads the screenplay and proposes one world texture, one
cinematography grammar and one board rendering style. That does not
overturn the ruling that the anchors LEAD this stage (2026-08-07, the
director states the look before the machine reads anything); it adds a
second door for the director who would rather be shown three candidates
than face three empty cards. Everything it returns is a PROPOSAL with a
reason, and nothing is written until the director accepts it.

SECOND — colour is no longer one of them. Its palette is proposed FROM
the Bible by `generate_swatches`, so asking a director to choose a colour
language in step 01 asked for the answer ahead of the question. It is the
one anchor with no catalogue, for exactly that reason. It sits with the
Bible now.

What did NOT change: `AUTO_ATTACH_HEADS` is still four. A palette
reference still rides every render. Moving a card cannot change what
reaches a prompt.
"""
from __future__ import annotations

import _isolated  # noqa: F401 — throwaway home, no real keys

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import wizard  # noqa: E402

CSS = (ROOT / "app/static/styles.css").read_text(encoding="utf-8")
JS = (ROOT / "app/static/app.js").read_text(encoding="utf-8")
HTML = (ROOT / "app/static/index.html").read_text(encoding="utf-8")


class ItAsksForOneFromEachCatalogue(unittest.TestCase):
    def instr(self):
        return wizard._suggest_instructions("INT. HANGAR - NIGHT")

    def test_three_menus_and_no_fourth(self):
        """Colour is not a catalogue — its palette comes from the Bible."""
        t = self.instr()
        self.assertEqual(t.count("choose exactly one `key`"), 3)
        self.assertNotIn("COLOR PALETTE", t)

    def test_every_option_the_documents_define_is_offered(self):
        from app import style_docs
        t = self.instr()
        for lib in wizard.SUGGEST_LIBS:
            for st in style_docs.styles(lib):
                self.assertIn(st["key"], t, st["key"])

    def test_it_may_not_invent_an_option(self):
        self.assertIn("may not invent an option that is not listed", self.instr())

    def test_the_three_are_stated_to_be_independent(self):
        """Letting one drag the other two is how three decisions become
        one. The rendering style is chosen from the Tone and Type
        (2026-10-17), not from the other two anchors."""
        t = self.instr()
        self.assertIn("The three are independent", t)
        self.assertIn("Do not let one\ndrag the other two", t)
        self.assertIn("Choose the rendering style from the TYPE and\nTONE", t)

    def test_a_reason_must_name_this_screenplay(self):
        """A reason that fits any film is not a reason — it is the thing
        the director is meant to argue with."""
        self.assertIn("A reason that would fit any\nfilm is not a reason", self.instr())

    def test_the_screenplay_rides_as_text(self):
        """Never the upload. A PDF bills per page on every run."""
        src = (ROOT / "app/wizard.py").read_text(encoding="utf-8")
        i = src.index("def suggest_anchors(")
        seg = src[i:i + 2600]
        self.assertIn("store.screenplay_text_cached()", seg)
        self.assertIn("autofill._draft(\n        provider, None, None,", seg)


class NothingUnverifiableSurvives(unittest.TestCase):
    def suggest(self, payload):
        from app import autofill, store
        was_draft, was_text = autofill._draft, store.screenplay_text_cached
        try:
            store.screenplay_text_cached = lambda: "INT. HANGAR - NIGHT"
            autofill._draft = lambda *a, **k: (payload, "fake")
            return wizard.suggest_anchors("gemini", force=True)["proposals"]
        finally:
            autofill._draft, store.screenplay_text_cached = was_draft, was_text

    def real_key(self, lib):
        from app import style_docs
        return style_docs.styles(lib)[0]["key"]

    def test_a_real_key_with_a_reason_survives(self):
        out = self.suggest({"texture": {"key": self.real_key("texture"),
                                        "why": "the salt eats everything"}})
        self.assertIn("texture", out)
        self.assertTrue(out["texture"]["value"])

    def test_an_invented_style_is_dropped(self):
        """An option nobody can open is worse than a shorter answer — no
        picker could ever show it."""
        self.assertEqual(self.suggest({"texture": {"key": "tex-invented",
                                                   "why": "x"}}), {})

    def test_a_style_with_no_reason_is_dropped(self):
        """A look nobody chose. The reason is the whole of what makes
        this a proposal rather than an assignment."""
        self.assertEqual(self.suggest({"texture": {"key": self.real_key("texture"),
                                                   "why": "  "}}), {})

    def test_junk_does_not_crash_it(self):
        self.assertEqual(self.suggest({"texture": "a string", "rendering": None}), {})

    def test_it_is_read_once_per_script_and_then_cached(self):
        """This runs on arrival at Production Design, so without a cache
        every visit to the tab would spend — a bill that grows by
        navigation rather than by work."""
        from app import autofill, store
        import tempfile
        from pathlib import Path as _P
        sys.path.insert(0, str(ROOT / "tests"))
        from test_app_api import _redirect_home, _restore_home
        # Its own home, with a screenplay: the cache is keyed on the
        # script's hash, and without one this passed only when an earlier
        # test happened to leave a screenplay behind (found 2026-10-04 —
        # it failed alone and passed in the full run).
        _redirect_home(_P(tempfile.mkdtemp(prefix="sb-sugg-")))
        self.addCleanup(_restore_home)
        store.set_screenplay("s.txt", b"INT. HANGAR - NIGHT\n")
        calls = []
        was_draft, was_text = autofill._draft, store.screenplay_text_cached
        try:
            store.screenplay_text_cached = lambda: "INT. HANGAR - NIGHT"
            autofill._draft = lambda *a, **k: (
                calls.append(1) or ({"texture": {"key": self.real_key("texture"),
                                                 "why": "the salt eats everything"}}, "fake"))
            first = wizard.suggest_anchors("gemini", force=True)
            second = wizard.suggest_anchors("gemini")
        finally:
            autofill._draft, store.screenplay_text_cached = was_draft, was_text
        self.assertEqual(len(calls), 1, "the second visit must not spend")
        self.assertFalse(first["cached"])
        self.assertTrue(second["cached"])
        self.assertEqual(first["proposals"], second["proposals"])

    def test_no_screenplay_text_refuses_and_says_why(self):
        from app import store
        was = store.screenplay_text_cached
        try:
            store.screenplay_text_cached = lambda: ""
            with self.assertRaises(Exception) as e:
                wizard.suggest_anchors("gemini")
            self.assertIn("never sent to a model", str(e.exception))
        finally:
            store.screenplay_text_cached = was


class AProposalIsNotAnAnswer(unittest.TestCase):


    def test_a_proposal_is_hold_and_never_amber(self):
        """It is the thing needing attention and says so in `--hold`, the
        same vocabulary a PROPOSED design language already uses. Amber on
        a card that already carries an overlay is two claims on one eye."""
        b = CSS.split("\n.ah-prop {")[1].split("}")[0]
        self.assertIn("var(--hold)", b)
        self.assertNotIn("--accent", b)
        self.assertIn("dashed", b)

    def test_the_overlay_shows_the_look_it_is_proposing(self):
        """It was flat `--bg`, so the card showed a blank rectangle above
        the reason — the one card in the app whose whole job is "here is a
        look, do you want it" was the one card showing no look (user,
        2026-08-30: "preview images are still not showing").

        Opaque had been the right call for the wrong cause: at 90% the
        CARD's own scrim read through this one and the two collided. The
        collision was two scrims, not translucency — so the card's own is
        hidden while a proposal stands, and this is the only one."""
        b = CSS.split(chr(10) + ".ah-prop {")[1].split("}")[0]
        self.assertIn("linear-gradient(to top", b)
        self.assertNotIn("background: var(--bg)", b)
        self.assertIn(".anchor-hero.proposed .ah-scrim { display: none; }", CSS)


class ColourLeftStepOne(unittest.TestCase):
    def step_of(self, needle):
        i = HTML.index(needle)
        return int(HTML.rfind('data-step="', 0, i) and
                   HTML[HTML.rfind('data-step="', 0, i) + 11])


    def test_the_render_shelf_is_still_four(self):
        """A palette reference still rides every render. Moving a card
        cannot change what reaches a prompt."""
        self.assertIn('const AUTO_ATTACH_HEADS = ["WORLD_TEXTURE", "COLOR_PALETTE"', JS)
        from app import insights
        self.assertIn("COLOR_PALETTE", insights.STYLE_ANCHOR_ROLES)


class AcceptingOneDoesNotDiscardTheRest(unittest.TestCase):
    """User, 2026-09-11: "Why did cinematography and Board Rendering get
    unset?"

    They were never set. The activity log holds exactly ONE interview
    write, and it wrote texture alone.

    Accepting the texture proposal made `anySet` true, so the next render
    skipped the suggestion entirely — and the other two proposals, already
    paid for and sitting in the server's cache, stopped being offered.
    Their cards fell back to "Not set", which reads as something having
    been taken away.

    "An anchor the director set is never overwritten by a guess" was the
    right rule applied at the wrong grain: ANY, where it needed to be
    EACH."""


    def test_re_offering_does_not_spend(self):
        """It is the same cached call — one read per draft, keyed on the
        screenplay's sha."""
        src = (ROOT / "app/wizard.py").read_text(encoding="utf-8")
        i = src.index("def suggest_anchors(")
        seg = src[i:i + 2600]
        self.assertIn('if (not force and sha and cache.get("sha256") == sha', seg)
        self.assertIn('and (cache.get("stated") or {}) == stated', seg)
        self.assertIn('and "showcase" in (cache.get("result") or {})):', seg)
        self.assertIn('return {**cache["result"], "cached": True}', seg)


class EitherDoorEndsTheProposal(unittest.TestCase):
    """User, 2026-09-11: "selected cinematography style and said 'use
    this' and nothing changed."

    Two doors answer an anchor: accepting the proposal, and picking from
    the catalogue. Only the first ended the proposal. So a catalogue pick
    saved correctly and then stayed INVISIBLE — `.ah-prop` sits at
    z-index 3 and went on covering the card, still offering "Use this" for
    a different style than the one just chosen.

    (The picker's own confirm button is also labelled "Use this", which is
    what makes the report read as the proposal's button failing.)"""


    def test_the_overlay_is_what_made_it_invisible(self):
        """It is the reason a saved pick looked like nothing happening."""
        b = CSS.split(chr(10) + ".ah-prop {")[1].split("}")[0]
        self.assertIn("z-index: 3", b)
        self.assertIn("position: absolute", b)


if __name__ == "__main__":
    unittest.main()
