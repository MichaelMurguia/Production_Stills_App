"""A subject carries a profile, and two ways to get a picture.

User, 2026-08-31, on the cast screen built earlier the same day: "you need
to include the character profile description and the option to upload or
generate an image."

THE PROFILE. A subject had one text field, `subtitle`, and the mocks show
two different sentences: "Fugitive pilot" on the roster card, and on the
detail "Dark hair, mid-thirties, weather on the face. Reads the same at
wide as at close." One is the role, the other is who they are. The profile
had nowhere to live, so `description` is now its own field.

THE SECOND DOOR. Uploading a photograph existed. Generating one did not,
and §3.4's filmstrip ends in a dashed GENERATE ANOTHER slot. It renders
from the subject's OWN words under the Bible and the approved anchors —
the same conditions a panel renders under — and lands exactly where the
upload lands: an approved reference carrying the subject's role, linked
to its card. Nothing downstream can tell the two apart, and Reject in
Reference is the recourse for both.

It refuses rather than inventing. No Bible means no rendering language;
no description and no traits means a reference rendered from a name, which
would be the engine's invention rather than this production's.
"""
from __future__ import annotations

import _isolated  # noqa: F401 — throwaway home, no real keys

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import generate, paths, store  # noqa: E402

JS = (ROOT / "app/static/app.js").read_text(encoding="utf-8")
CSS = (ROOT / "app/static/styles.css").read_text(encoding="utf-8")
MAIN = (ROOT / "app/main.py").read_text(encoding="utf-8")
NL = chr(10)


class _Home(unittest.TestCase):
    """Never the real install."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._was = dict(HOME=paths.HOME, PROJECTS_DIR=paths.PROJECTS_DIR,
                         ACTIVE=paths.ACTIVE_PROJECT_FILE,
                         SETTINGS=paths.SETTINGS, slug=paths.ACTIVE_PROJECT)
        t = Path(self._tmp.name)
        paths.HOME = t
        paths.PROJECTS_DIR = t / "projects"
        paths.ACTIVE_PROJECT_FILE = t / "active_project.json"
        paths.SETTINGS = t / "settings.json"
        paths.set_project("")
        paths.ensure_dirs()
        self._mock = generate.mock_enabled
        generate.mock_enabled = lambda: True

    def tearDown(self):
        generate.mock_enabled = self._mock
        paths.HOME = self._was["HOME"]
        paths.PROJECTS_DIR = self._was["PROJECTS_DIR"]
        paths.ACTIVE_PROJECT_FILE = self._was["ACTIVE"]
        paths.SETTINGS = self._was["SETTINGS"]
        paths.set_project(self._was["slug"])
        self._tmp.cleanup()

    def subject(self, **kw):
        s = store.add_subject(kw.pop("name", "Ryna Sokol"), kw.pop("kind", "CHARACTER"),
                              kw.pop("subtitle", "Fugitive pilot"),
                              kw.pop("traits", ["Flight jacket, valley-repaired"]))
        if kw:
            s = store.update_subject(s["id"], kw)
        return s

    def bible(self):
        generate.save_style_bible(
            "## Rendering Language" + NL + "Production painting; value groups carry form.")


class TheProfileIsItsOwnField(_Home):
    def test_a_new_subject_has_one(self):
        self.assertIn("description", self.subject())

    def test_it_is_not_the_role_line(self):
        s = self.subject(description="Dark hair, mid-thirties.")
        self.assertEqual(s["subtitle"], "Fugitive pilot")
        self.assertEqual(s["description"], "Dark hair, mid-thirties.")

    def test_it_can_be_edited(self):
        s = self.subject()
        self.assertEqual(
            store.update_subject(s["id"], {"description": "Weather on the face."})
            ["description"], "Weather on the face.")

    def test_the_add_endpoint_accepts_one(self):
        i = MAIN.index("async def api_add_subject(")
        seg = MAIN[i:MAIN.index("@app.put", i)]
        self.assertIn('body.get("description", "")', seg)


class GeneratingLandsWhereUploadingLands(_Home):
    def test_it_makes_a_pending_reference_with_the_subjects_role(self):
        """It lands where the upload lands EXCEPT for the verdict.

        Until 2026-09-12 it was approved on arrival, on the 2026-08-18
        reading that asking for it IS the review. That was true of a
        supplied plate — the user had already seen the picture — and
        false of a render, which nobody has seen when the call returns.
        CAST_CHARACTER_SCREEN §2 puts Accept / Reject under the frame, so
        it arrives PROVISIONAL and the screen asks."""
        self.bible()
        s = self.subject(description="Dark hair, mid-thirties.")
        out = generate.subject_portrait(s["id"], "mock")
        ref = next(r for r in store.list_references() if r["id"] == out["reference"])
        self.assertEqual(ref["role"], "CHARACTER_LIKENESS — RYNA SOKOL")
        self.assertEqual(ref["status"], "PROVISIONAL")
        self.assertEqual(out["status"], "PROVISIONAL")

    def test_it_links_the_reference_to_the_card(self):
        self.bible()
        s = self.subject(description="Dark hair, mid-thirties.")
        out = generate.subject_portrait(s["id"], "mock")
        self.assertIn(out["reference"], store.get_subject(s["id"])["ref_ids"])

    def test_it_renders_in_the_shape_the_frame_draws(self):
        """CAST_CHARACTER_SCREEN §2's generation contract: "Full body,
        head to foot, neutral stance, flat grey ground, 9:16." The card
        thumbnail and the face crop are derived from that body shot, so
        there is ONE picture of a character rather than a portrait and a
        body shot that disagree. A vehicle or a prop keeps 1.85:1 —
        rendering 16:9 into a 1:1.25 frame is letterboxing by another
        route."""
        self.bible()
        c = self.subject(name="A", description="x")
        v = self.subject(name="B", kind="VEHICLE", description="x")
        self.assertEqual(generate.subject_portrait(c["id"], "mock")["aspect_ratio"], "9:16")
        self.assertEqual(generate.subject_portrait(v["id"], "mock")["aspect_ratio"], "16:9")

    def test_the_prompt_asks_for_the_whole_body(self):
        """An aspect ratio alone gets a tall crop of a face."""
        self.bible()
        s = self.subject(description="Dark hair.")
        seen = {}
        was = generate.mockflow.render
        try:
            generate.mockflow.render = lambda p, r, sz, a, o: (
                seen.setdefault("p", p), was(p, r, sz, a, o))[1]
            generate.subject_portrait(s["id"], "mock")
        finally:
            generate.mockflow.render = was
        self.assertIn("Full body, head to foot", seen["p"])

    def test_the_ratios_match_what_the_screen_draws(self):
        self.assertEqual(generate.SUBJECT_ASPECT["CHARACTER"], "9:16")
        # 9:16 is 0.5625 as a CSS aspect-ratio, and the frame is the slot
        # the render lands in — a mismatch here letterboxes on arrival.
        b = CSS.split(NL + ".cd-frame {")[1].split("}")[0]
        self.assertIn("aspect-ratio: .5625", b)


class ItRefusesRatherThanInventing(_Home):
    def test_no_bible_means_no_rendering_language(self):
        s = self.subject(description="x")
        with self.assertRaises(generate.GenerationError) as e:
            generate.subject_portrait(s["id"], "mock")
        self.assertIn("Art Direction Bible", str(e.exception))

    def test_a_name_alone_is_not_a_reference(self):
        """The engine would be inventing the production, not rendering
        it."""
        self.bible()
        s = self.subject(name="Nobody", subtitle="", traits=[])
        with self.assertRaises(generate.GenerationError) as e:
            generate.subject_portrait(s["id"], "mock")
        self.assertIn("write who this is first", str(e.exception))

    def test_an_unknown_subject_is_named(self):
        self.bible()
        with self.assertRaises(generate.GenerationError) as e:
            generate.subject_portrait("SUBJ-9999", "mock")
        self.assertIn("SUBJ-9999", str(e.exception))

    def test_the_prompt_carries_the_traits_as_requirements(self):
        """Assert the PROMPT, not the source that builds it — a source
        search passes on a line that never reaches an engine, and fails on
        a sentence merely wrapped across two literals."""
        self.bible()
        s = self.subject(description="Dark hair, mid-thirties.",
                         traits=["Burn scar, left forearm"])
        seen = {}
        was = generate.mockflow.render
        try:
            def spy(prompt, refs, size, aspect, out):
                seen["prompt"], seen["aspect"] = prompt, aspect
                return was(prompt, refs, size, aspect, out)
            generate.mockflow.render = spy
            generate.subject_portrait(s["id"], "mock")
        finally:
            generate.mockflow.render = was
        p = seen["prompt"]
        self.assertIn("EVERY ONE OF THESE MUST BE TRUE AND VISIBLE:", p)
        self.assertIn("- Burn scar, left forearm", p)
        self.assertIn("Dark hair, mid-thirties.", p)
        # "garment" since 2026-10-21: wear is the world's condition, not a
        # thing the words must state (rule 19).
        self.assertIn("Invent no garment, marking, era or equipment they do "
                      "not state.", p)
        self.assertEqual(seen["aspect"], "9:16")

    def test_the_prompt_renders_under_the_bible_not_beside_it(self):
        """A portrait made outside the art direction is a picture of a
        person, not a reference for this production."""
        generate.save_style_bible(
            "## Rendering Language" + NL + "PRODUCTION PAINTING, values carry form.")
        s = self.subject(description="Dark hair.")
        seen = {}
        was = generate.mockflow.render
        try:
            generate.mockflow.render = lambda p, r, sz, a, o: (
                seen.setdefault("p", p), was(p, r, sz, a, o))[1]
            generate.subject_portrait(s["id"], "mock")
        finally:
            generate.mockflow.render = was
        self.assertIn("PRODUCTION PAINTING", seen["p"])


class BothDoorsAreOnTheScreen(unittest.TestCase):

    def test_that_slot_is_dashed_because_it_holds_no_picture(self):
        b = CSS.split(NL + ".cd-more {")[1].split("}")[0]
        self.assertIn("dashed", b)


    def test_every_startBusy_caller_disposes_of_it(self):
        """The same mistake anywhere else leaves a stopwatch running on a
        finished request."""
        import re
        for m in re.finditer(r"(?:const|let|var)\s+(\w+)\s*=\s*startBusy\(", JS):
            name = m.group(1)
            seg = JS[m.end():m.end() + 4400]
            self.assertTrue(f"{name}.done()" in seg or f"{name}?.done()" in seg,
                            f"{name} at line {JS[:m.start()].count(NL) + 1}")


class TheModalsTypeLessonSurvivedIt(unittest.TestCase):
    """User, same sitting: "the font is 7 pixels high — a person can't
    read that — is that a design decision?"

    It was not a decision, it was drift. The modal is gone and its
    scoped type block with it; the drift it was a patch over is not, and
    this keeps saying so."""

    def test_the_orphaned_modal_type_block_went_with_the_modal(self):
        for gone in (".cast-modal", ".cast-kind {", ".read-mark {", ".cast-gen {"):
            self.assertNotIn(gone, CSS, gone)

    def test_the_app_wide_drift_was_finally_taken_out(self):
        """It was named here for two days as a thing a patch could not
        fix. LEGIBILITY_FLOOR (2026-09-12) fixed it at the source:
        `.f-label` was 10.5px and `.hint` 12.5px, and both now clear the
        floor at their own definitions."""
        import re
        # Since the type table landed (2026-09-13) a rule names a ROLE,
        # not a number, and the floor is a property of the table. Both of
        # these carry a role that clears it.
        for sel, roles in ((".f-label", ("kicker", "mark", "body")),
                           (".hint", ("minor", "body"))):
            b = CSS.split(NL + sel + " {")[1].split("}")[0]
            m = re.search(r"font-size:\s*var\(--t-([a-z]+)\)", b)
            self.assertIsNotNone(m, sel)
            self.assertIn(m.group(1), roles, sel)

    def test_the_character_screens_scoped_patch_went_with_it(self):
        """A patch left behind after its fault is fixed pins a number
        nothing else uses, and the next reader cannot tell which is the
        rule."""
        self.assertNotIn("#cast-screen .wiz-group-label", CSS)


class TheGenerateGateReadsBeforeItIsHit(unittest.TestCase):
    """User, 2026-09-10: "Im trying to render a character and its taking
    over 3 minutes?" then, having found it in the activity log himself:
    "it should not just spin forever. Need a meaningful warning prompt."

    The server had refused in milliseconds — no saved Art Direction Bible,
    so there is no rendering language and a reference would invent one.
    Canon: a gate reads as state BEFORE it is hit, never as an error
    after. Both conditions the server refuses on are knowable on the card,
    so refusing after a press was the app declining to say what it already
    knew."""

    def seg(self):
        i = JS.index("const castGenBlock = (s) => {")
        return JS[i:JS.index(NL + "  };", i)]


    def test_the_gate_is_hold_not_bad(self):
        b = CSS.split(NL + ".cd-blocked {")[1].split("}")[0]
        self.assertIn("var(--hold)", b)
        self.assertNotIn("--bad", b)

    def test_the_server_still_refuses_on_its_own(self):
        """The client gate is a courtesy; the server is the rule. A third
        condition — a Bible contradicting the rendering anchor — needs the
        server and stays a refusal."""
        gen = (ROOT / "app/generate.py").read_text(encoding="utf-8")
        i = gen.index("def subject_portrait(")
        seg = gen[i:i + 3000]
        self.assertIn("no rendering language", seg)
        self.assertIn("write who this is first", seg)
        self.assertIn("bible.anchor_conflicts()", seg)


class CastingCarriesWhatTheReadFound(unittest.TestCase):
    """User, 2026-09-11: "for Cast the film, the screenplay read should
    get all these character profiles — why is the character information
    not populated?"

    It had them. We dropped them. The read returns a subtitle and a page
    of traits for every subject — for this draft, 24 subjects, and HARLOW
    DECKER alone carries "WARRANTY. STRIKE LEAD. RULE-BREAKER." and six
    observed details. Both casting doors rebuilt a bare {name, kind} from
    the tile's data attributes, so the modal opened blank and the card was
    cast with nothing on it.

    Introduced 2026-08-31 and 2026-09-10 when the uncast list and then the
    ribbon were rewritten: the retired block had passed the recommendation
    object itself."""


    def test_neither_rebuilds_a_blank_subject(self):
        self.assertNotIn('castModal({ name: b.dataset.uncast', JS)


    def test_the_read_is_asked_for_the_look_as_well_as_the_traits(self):
        """The traits are fragments; `description` is the sentence an art
        department hands an illustrator, and it is what a generated
        reference renders from. A read from before 2026-09-11 has none —
        the field simply stays empty for the author to write."""
        w = (ROOT / "app/wizard.py").read_text(encoding="utf-8")
        i = w.index('"subjects": [')
        seg = w[i:i + 900]
        self.assertIn('"description"', seg)
        self.assertIn("Physical, not biographical", seg)
        self.assertIn("Say nothing the draft does not support", seg)


if __name__ == "__main__":
    unittest.main()
