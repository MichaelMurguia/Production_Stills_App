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
    def test_the_read_locks_the_stage_rather_than_narrating_itself(self):
        """The button, its cost line and its ladder all left the page
        2026-08-30. None of it was a decision the director makes — the
        read either has an answer or it is still running — so the stage
        is LOCKED while it works and says nothing when it is done.

        Every anchor card here is about to change; a director who picks
        one mid-read has made a decision the returning proposal argues
        with."""
        self.assertNotIn('id="wiz-suggest"', HTML)
        self.assertNotIn("wiz-suggest-busy", JS)
        i = JS.index("const showTakeover =")
        seg = JS[i:i + 700]
        self.assertIn("Processing screenplay", seg)
        self.assertIn("spinner", seg)

    def test_the_takeover_shows_no_progress_bar(self):
        """One model call, nothing to see inside it. A bar would be a
        picture of a number nobody measured."""
        i = JS.index("const showTakeover =")
        seg = JS[i:i + 700]
        for gone in ("style.width", "busy-bar", "%"):
            self.assertNotIn(gone, seg, gone)

    def test_it_never_flashes_on_a_cached_answer(self):
        """One read per draft, so most arrivals resolve in milliseconds."""
        i = JS.index("const runSuggest =")
        self.assertIn("setTimeout(showTakeover, 400)", JS[i:i + 400])

    def test_it_runs_on_arrival_while_any_anchor_is_unanswered(self):
        """User-directed 2026-08-29: "it did not auto-populate the anchors
        and it should".

        It ran only when ALL THREE were empty, which meant accepting one
        proposal discarded the other two (amended 2026-09-11). The rule it
        was protecting — never overwrite an anchor the director set — now
        lives in showProposals, per card."""
        i = JS.index("An anchor the director set is never overwritten")
        seg = JS[i:JS.index("const bindPicker", i)]
        self.assertIn("state.screenplay", seg)
        self.assertIn(".some(id => !$(id)?.value.trim())", seg)
        self.assertIn("runSuggest(false)", seg)
        self.assertIn("if ($(ANCHOR_FIELD[field])?.value.trim()) continue;", JS)

    def test_the_automatic_pass_does_not_shout_a_gate(self):
        """Arriving at a tab is not asking for a model call. Pressing the
        button is, and that failure is loud."""
        i = JS.index("if (force) toast(err.message, true)")
        self.assertGreater(i, 0)

    def test_accepting_takes_the_same_path_a_manual_pick_takes(self):
        """One path into an anchor, not two: it writes the style's own
        value and fires the same change every reader already listens for."""
        i = JS.index("const showProposals =")
        seg = JS[i:i + 2200]
        self.assertIn("fld.value = p.value", seg)
        self.assertIn('new Event("change", { bubbles: true })', seg)

    def test_the_verbs_are_use_this_and_change(self):
        """User 2026-10-04: the links are "Use this" and "Change", not
        "Dismiss". Change opens the card's own picker — the one the card
        itself opens — rather than dropping the proposal."""
        i = JS.index("const showProposals =")
        seg = JS[i:JS.index("const showTakeover =", i)]
        self.assertIn('data-f="use">Use this</button>', seg)
        self.assertIn('data-f="change">Change</button>', seg)
        self.assertNotIn("Dismiss</button>", seg)
        j = seg.index('$("[data-f=change]", box).onclick')
        self.assertIn('$(".pick-btn", col)', seg[j:j + 300])
        # Only accepting ends the proposal here. Change leaves it standing
        # until the catalogue pick ends it (that caller is outside this
        # block, 2026-09-11), so backing out of the picker loses nothing.
        self.assertEqual(seg.count("anchorAnswered(ANCHOR_ROLE[field]);"), 1)

    def test_a_click_on_the_box_never_reaches_the_card(self):
        """The box sits inside the card's button, so a click on "Use this"
        also ran the card's own click and opened the picker on top."""
        i = JS.index("const showProposals =")
        seg = JS[i:JS.index("const showTakeover =", i)]
        self.assertIn('box.addEventListener("click", e => e.stopPropagation());', seg)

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

    def test_step_one_holds_three_anchors(self):
        i = HTML.index('data-step="1"')
        j = HTML.index('data-step="2"')
        self.assertEqual(HTML[i:j].count("data-role="), 3)
        self.assertNotIn('data-role="COLOR_PALETTE"', HTML[i:j])

    def test_the_palette_sits_with_the_bible_that_proposes_it(self):
        i = HTML.index('data-step="4"')
        j = HTML.index('data-step="5"')
        self.assertIn('data-role="COLOR_PALETTE"', HTML[i:j])

    def test_it_is_named_and_not_explained(self):
        """The legend was "COLOUR — PROPOSED FROM THE BIBLE, NOT CHOSEN
        BEFORE IT". The first word names the set; the rest argued for the
        ordering, which is a rule about behaviour and belongs in the
        documentation (COPY_DISCIPLINE test 3, 2026-09-13). The ordering
        itself is unchanged and asserted by the gate tests."""
        self.assertIn('<p class="wiz-group-label">COLOUR</p>', HTML)
        self.assertNotIn("NOT CHOSEN BEFORE IT", HTML)

    def test_the_swatch_result_no_longer_points_away(self):
        """The act and its result are one step apart no more."""
        # RULED 2026-10-07 (user): no on-page explanations or instructions. The standing line
        # went; the result line names where they landed.
        self.assertNotIn("LANDS IN STEP 4 / COLOUR, BESIDE THIS", JS)
        self.assertIn("PROPOSED IN COLOR PALETTE · ", JS)

    def test_the_render_shelf_is_still_four(self):
        """A palette reference still rides every render. Moving a card
        cannot change what reaches a prompt."""
        self.assertIn('const AUTO_ATTACH_HEADS = ["WORLD_TEXTURE", "COLOR_PALETTE"', JS)
        from app import insights
        self.assertIn("COLOR_PALETTE", insights.STYLE_ANCHOR_ROLES)

    def test_the_step_badge_counts_what_the_step_shows(self):
        i = JS.index("const roles = AUTO_ATTACH_HEADS")
        self.assertIn('filter(r => r !== "COLOR_PALETTE")', JS[i:i + 200])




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

    def test_it_proposes_while_any_anchor_is_still_empty(self):
        i = JS.index("An anchor the director set is never overwritten")
        seg = JS[i:JS.index("const bindPicker", i)]
        self.assertIn('.some(id => !$(id)?.value.trim())', seg)
        self.assertNotIn("const anySet =", seg)

    def test_a_set_anchor_is_still_never_proposed_over(self):
        """The rule the old guard was reaching for, applied to the card it
        is actually about."""
        i = JS.index("const showProposals =")
        seg = JS[i:i + 1400]
        self.assertIn("if ($(ANCHOR_FIELD[field])?.value.trim()) continue;", seg)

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

    def test_the_reason_is_recorded_where_the_guard_was(self):
        i = JS.index("An anchor the director set is never overwritten")
        seg = JS[i:i + 1200]
        self.assertIn("ANY was the bug", seg)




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

    def test_one_function_ends_a_proposal(self):
        self.assertEqual(JS.count("const anchorAnswered = (role) => {"), 1)
        i = JS.index("const anchorAnswered = (role) => {")
        seg = JS[i:i + 400]
        self.assertIn("delete wizProposals[role];", seg)
        self.assertIn(".ah-prop`)?.remove();", seg)
        self.assertIn("refreshRefs();", seg)

    def test_accepting_uses_it(self):
        i = JS.index('$("[data-f=use]", box).onclick')
        self.assertIn("anchorAnswered(ANCHOR_ROLE[field]);", JS[i:i + 600])


    def test_the_catalogue_pick_uses_it_too(self):
        """The door that did not, and the whole of this bug."""
        i = JS.index("    const apply = v => {")
        seg = JS[i:i + 600]
        self.assertIn("if (opts.uploadRole) anchorAnswered(opts.uploadRole);", seg)

    def test_a_pick_still_saves_and_repaints_as_it_did(self):
        i = JS.index("    const apply = v => {")
        seg = JS[i:i + 600]
        for kept in ("field.value = v; sync();", "saveInterview()",
                     "wizardStepBadges()", "syncAnchorBadges()"):
            self.assertIn(kept, seg, kept)

    def test_the_overlay_is_what_made_it_invisible(self):
        """It is the reason a saved pick looked like nothing happening."""
        b = CSS.split(chr(10) + ".ah-prop {")[1].split("}")[0]
        self.assertIn("z-index: 3", b)
        self.assertIn("position: absolute", b)


if __name__ == "__main__":
    unittest.main()
