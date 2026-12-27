"""Style anchor examples drawn from the story.

User, 2026-10-17: "I want the style anchors World Texture, Cinematography,
and Board Rendering to use story content - but it needs to populate all
the example images. Like the World Texture would need to choose an image
and then render various examples of that one image with all diff world
textures applied to the scene/subject."
"""
from __future__ import annotations

import _isolated  # noqa: F401 — throwaway home, no real keys

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import anchor_plates, autofill, bible, generate, paths, store, style_docs, wizard, world_build  # noqa: E402

JS = (ROOT / "app/static/app.js").read_text(encoding="utf-8")
NL = chr(10)
SHA = "c" * 64
MOMENT = {"moment": "Rosa welds a cracked axle in the garage at night.",
          "location": "INT. GARAGE - NIGHT", "characters": ["Rosa"]}


class _Home(unittest.TestCase):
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
        bible.save_text(NL.join(["# B", "", "## Rendering Language", "Production painting.", ""]))
        store.save_wizard_analysis({"key_locations": ["INT. GARAGE - NIGHT"]})

    def tearDown(self):
        paths.HOME = self._was["HOME"]
        paths.PROJECTS_DIR = self._was["PROJECTS_DIR"]
        paths.ACTIVE_PROJECT_FILE = self._was["ACTIVE"]
        paths.SETTINGS = self._was["SETTINGS"]
        paths.set_project(self._was["slug"])
        self._tmp.cleanup()

    def seed_moments(self, m=MOMENT):
        store._atomic_write_json(wizard._proposal_cache_path(), {
            "sha256": SHA, "stated": {"film_type": "", "tone": ""},
            "result": {"proposals": {}, "showcase": {"texture": m}}})


class TheReadPicksTheMoments(_Home):
    def setUp(self):
        super().setUp()
        self.asked = []

        def draft(provider, a, b, instructions):
            self.asked.append(instructions)
            return ({"showcase": {"texture": MOMENT, "rendering": {"moment": " "}}}, "fake")
        for target, attr, val in (
                (store, "screenplay_text_cached", lambda: "INT. GARAGE - NIGHT"),
                (store, "load_app_state", lambda: {"screenplay": {"sha256": SHA}}),
                (autofill, "_draft", draft)):
            p = mock.patch.object(target, attr, val)
            p.start()
            self.addCleanup(p.stop)

    def test_it_asks_for_one_moment_per_anchor(self):
        wizard.suggest_anchors("gemini")
        self.assertIn('"showcase": {', self.asked[0])
        self.assertIn("pick ONE moment from this screenplay", self.asked[0])

    def test_a_real_moment_is_kept_and_an_empty_one_dropped(self):
        wizard.suggest_anchors("gemini")
        self.assertEqual(anchor_plates.moments(), {"texture": MOMENT})

    def test_an_old_cache_without_moments_is_asked_once_more(self):
        store._atomic_write_json(wizard._proposal_cache_path(), {
            "sha256": SHA, "stated": {"film_type": "", "tone": ""},
            "result": {"proposals": {}}})
        wizard.suggest_anchors("gemini")
        wizard.suggest_anchors("gemini")
        self.assertEqual(len(self.asked), 1)


class EveryStyleDrawsTheSameMoment(_Home):
    def setUp(self):
        super().setUp()
        self.seed_moments()
        self.calls = []

        def fake(provider, prompt, refs, size, aspect, out, verbatim=False, quality=""):
            self.calls.append({"prompt": prompt, "refs": [Path(r).name for r in refs],
                               "out": Path(out).name, "quality": quality})
            Path(out).write_bytes(b"png")
            return ""
        p = mock.patch.object(generate, "render_to", side_effect=fake)
        p.start()
        self.addCleanup(p.stop)

    def test_all_five_textures_are_drawn_from_a_plain_realism_base(self):
        r = anchor_plates.render("texture", "mock")
        styles = style_docs.styles("texture")
        self.assertEqual(r["rendered"], len(styles))
        self.assertEqual(len(self.calls), len(styles) + 1, "the base, then every style")
        first = self.calls[0]
        self.assertEqual(first["out"], "_base.png")
        self.assertEqual(first["refs"], [], "the base holds to nothing")
        self.assertNotIn("APPLY THIS", first["prompt"], "the base applies no style")
        for c in self.calls[1:]:
            self.assertIn("_base.png", c["refs"], "every style holds to the base")
            self.assertIn("Change ONLY the world texture", c["prompt"])
        self.assertNotIn("tex-base", anchor_plates.manifest())

    def test_no_style_anchor_reaches_an_example(self):
        """User 2026-10-17: "Double check to see if any style anchors are
        applied before the style anchor options. There should not be."
        The Bible here states a rendering language; no example carries it."""
        anchor_plates.render("texture", "mock")
        for c in self.calls:
            p = c["prompt"]
            self.assertIn("BASELINE — PLAIN REALISM", p)
            self.assertIn("STYLE ANCHOR COMPARISON — WORLD TEXTURE", p)
            self.assertIn("Rosa welds a cracked axle", p)
            self.assertIn("INT. GARAGE - NIGHT", p)
            for anchor in ("RENDERING LANGUAGE", "Production painting", "Non-negotiable",
                           "CINEMATOGRAPHY GRAMMAR", "OVERALL VISUAL IDENTITY",
                           "LIGHTING LANGUAGE"):
                self.assertNotIn(anchor, p)

    def test_cinematography_gets_no_frame_to_copy(self):
        """First Asteroid City runs: a held frame and the production's own
        grammar made eight grammars one picture."""
        store._atomic_write_json(wizard._proposal_cache_path(), {
            "sha256": SHA, "stated": {"film_type": "", "tone": ""},
            "result": {"proposals": {}, "showcase": {"cinematography": MOMENT}}})
        anchor_plates.render("cinematography", "mock")
        self.assertEqual(len(self.calls), len(style_docs.styles("cinematography")), "no base")
        for c in self.calls:
            self.assertEqual(c["refs"], [])
            self.assertNotIn("LOCKED REFERENCE", c["prompt"])
            self.assertIn("APPLY THIS CINEMATOGRAPHY — AND ONLY THIS", c["prompt"])

    def test_the_manifest_and_due(self):
        self.assertEqual(anchor_plates.due(), ["texture"])
        anchor_plates.render("texture", "mock")
        self.assertEqual(anchor_plates.due(), [])
        m = anchor_plates.manifest()
        self.assertTrue(m["tex-pristine"].startswith("/api/anchor-plates/texture/tex-pristine.png"))
        self.seed_moments({**MOMENT, "moment": "A different scene."})
        self.assertEqual(anchor_plates.due(), ["texture"], "a new moment draws again")

    def test_a_production_without_moments_asks_the_read_for_them(self):
        store._atomic_write_json(wizard._proposal_cache_path(), {})

        def read(provider, force=False):
            self.seed_moments()
            return {}
        with mock.patch.object(wizard, "suggest_anchors", side_effect=read) as s:
            anchor_plates.render("texture", "mock")
        s.assert_called_once()
        self.assertTrue(self.calls)

    def test_no_moment_is_a_stated_refusal(self):
        with self.assertRaises(generate.GenerationError):
            anchor_plates.render("rendering", "mock")


class TheMatchAndTheCreatures(_Home):
    def test_the_screenplay_name_finds_the_cast_card(self):
        store.add_subject("AUGIE STEENBECK", "CHARACTER", "Photographer", ["40s"])
        store._atomic_write_json(wizard._proposal_cache_path(), {
            "sha256": SHA, "stated": {"film_type": "", "tone": ""},
            "result": {"showcase": {"texture": {**MOMENT, "characters": ["Augie"]}}}})
        from app import casting
        with mock.patch.object(casting, "ensure", side_effect=lambda s: s):
            head, _ = anchor_plates._inputs("texture", anchor_plates.moments()["texture"])
        self.assertIn("- AUGIE STEENBECK", head)

    def test_a_creature_is_cast_but_has_no_heritage_in_a_prompt(self):
        from app import casting
        s = store.add_subject("ALIEN", "CHARACTER", "Visitor", ["Nine toes"])
        s = store.update_subject(s["id"], {"read_heritage": "not human"})
        self.assertEqual(casting.heritage(s), "not human")
        self.assertEqual(casting.heritage_line(s), "")
        q = (ROOT / "app/casting.py").read_text(encoding="utf-8")
        self.assertIn('has no heritage: heritage = "not human"', q)


EMPTY = ("Error code: 429 - {'error': {'message': 'You have no credits remaining.', "
         "'type': 'insufficient_quota', 'code': 'credit_balance_exhausted'}}")


class AnEmptyAccountStopsTheAsking(_Home):
    """2026-10-17 on New Screenplay 2: the OpenAI account ran dry after
    three pictures; the build sent eleven more and said "World
    visualized", and the page said nothing."""

    def test_the_engines_error_becomes_one_plain_sentence(self):
        with mock.patch.object(generate, "_render_to", side_effect=RuntimeError(EMPTY)):
            with self.assertRaises(generate.OutOfCredits) as e:
                generate.render_to("openai", "p", [], "1K", "16:9", Path(self._tmp.name) / "x.png")
        self.assertIn("is out of credits", str(e.exception))
        self.assertTrue(generate.out_of_credits(EMPTY))
        self.assertFalse(generate.out_of_credits("Error code: 500 - server error"))

    def test_the_examples_stop_at_the_first_empty_answer(self):
        self.seed_moments()
        calls = []

        def empty(*a, **k):
            calls.append(1)
            raise generate.OutOfCredits("OpenAI is out of credits.")
        with mock.patch.object(generate, "render_to", side_effect=empty):
            with self.assertRaises(generate.OutOfCredits):
                anchor_plates.render("texture", "mock")
        self.assertEqual(len(calls), 1, "the base failed; no style was asked for")

    def test_the_build_stops_and_says_why(self):
        src = (ROOT / "app/world_build.py").read_text(encoding="utf-8")
        self.assertIn("except generate.OutOfCredits as e:", src)
        self.assertIn("_credit_gate(run)", src)
        run = mock.Mock(rec={}, mutex=mock.MagicMock())
        with self.assertRaises(RuntimeError) as e:
            world_build._out_of_credits(run, generate.OutOfCredits("OpenAI is out of credits."))
        self.assertEqual(run.rec["credits"], "OpenAI is out of credits.")
        with self.assertRaises(RuntimeError):
            world_build._credit_gate(run)


class TheBuildDrawsThemLast(unittest.TestCase):
    def test_after_the_cast(self):
        keys = [k for k, _ in world_build.STEPS]
        self.assertEqual(keys[-2:], ["cast", "examples"])


class TheApi(_Home):
    def client(self):
        from fastapi.testclient import TestClient
        import app.main as appmain
        return TestClient(appmain.app)

    def test_it_lists_and_serves_and_refuses_odd_names(self):
        c = self.client()
        self.assertEqual(c.get("/api/anchor-plates").json(), {"plates": {}, "moments": {}})
        self.assertEqual(c.get("/api/anchor-plates/texture/..%2Fsettings.json").status_code, 404)
        self.assertEqual(c.get("/api/anchor-plates/nope/x.png").status_code, 404)


class ThePage(unittest.TestCase):
    def test_the_story_frame_leads(self):
        i = JS.index("function plateShots(key) {")
        self.assertIn("return own ? [own, ...shots] : shots;", JS[i:i + 600])

    def test_the_picture_opens_full_screen_and_choosing_is_a_button(self):
        i = JS.index("const shown = p.styles.map(st => ({ st, art: styleArt(st) }))")
        seg = JS[i:i + 900]
        self.assertIn("openLightbox(shown.map(", seg)
        self.assertIn('$$("[data-use]", host).forEach(b => b.onclick = () => {', seg)
        self.assertIn('data-use="${k}">Use this</button>', JS)

    def test_each_picker_page_names_its_moment_and_can_draw_again(self):
        self.assertIn('"DRAWN FROM THE STORY"', JS)
        self.assertIn('api("/api/anchor-plates/render", { method: "POST", json: { library: lib } })', JS)


if __name__ == "__main__":
    unittest.main()
