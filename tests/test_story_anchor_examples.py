"""Style anchor examples drawn from the story.

User, 2026-10-17: "I want the style anchors World Texture, Cinematography,
and Board Rendering to use story content - but it needs to populate all
the example images. Like the World Texture would need to choose an image
and then render various examples of that one image with all diff world
textures applied to the scene/subject."
"""
from __future__ import annotations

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

    def test_all_five_textures_are_drawn_base_first(self):
        r = anchor_plates.render("texture", "mock")
        styles = style_docs.styles("texture")
        self.assertEqual(r["rendered"], len(styles))
        self.assertEqual(len(self.calls), len(styles))
        first = self.calls[0]
        self.assertEqual(first["refs"], [], "the base frame holds to nothing")
        for c in self.calls[1:]:
            self.assertIn(first["out"], c["refs"], "every other style holds to the base")
            self.assertIn("Change ONLY the world texture", c["prompt"])

    def test_it_is_the_panel_pipeline_with_the_style_in_place(self):
        anchor_plates.render("texture", "mock")
        p = self.calls[0]["prompt"]
        self.assertIn("MODE: LOOK DEVELOPMENT", p)
        self.assertIn("INT. GARAGE - NIGHT", p)
        self.assertIn("COMPARISON PLATE — WORLD TEXTURE", p)
        self.assertIn("Rosa welds a cracked axle", p)

    def test_the_manifest_and_due(self):
        self.assertEqual(anchor_plates.due(), ["texture"])
        anchor_plates.render("texture", "mock")
        self.assertEqual(anchor_plates.due(), [])
        m = anchor_plates.manifest()
        self.assertTrue(m["tex-pristine"].startswith("/api/anchor-plates/texture/tex-pristine.png"))
        self.seed_moments({**MOMENT, "moment": "A different scene."})
        self.assertEqual(anchor_plates.due(), ["texture"], "a new moment draws again")

    def test_cinematography_holds_the_story_but_frees_the_camera(self):
        """First Asteroid City run: holding the framing made six of eight
        grammars one picture."""
        store._atomic_write_json(wizard._proposal_cache_path(), {
            "sha256": SHA, "stated": {"film_type": "", "tone": ""},
            "result": {"proposals": {}, "showcase": {"cinematography": MOMENT}}})
        anchor_plates.render("cinematography", "mock")
        held = [c["prompt"] for c in self.calls[1:]]
        self.assertTrue(held)
        for p in held:
            self.assertIn("Do NOT copy the reference's framing or composition", p)
            self.assertNotIn("the same framing and the same light", p)

    def test_no_moment_is_a_stated_refusal(self):
        with self.assertRaises(generate.GenerationError):
            anchor_plates.render("rendering", "mock")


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

    def test_each_picker_page_names_its_moment_and_can_draw_again(self):
        self.assertIn('"DRAWN FROM THE STORY"', JS)
        self.assertIn('api("/api/anchor-plates/render", { method: "POST", json: { library: lib } })', JS)


if __name__ == "__main__":
    unittest.main()
