"""Tone and Type choose the board rendering style; Production Design re-runs.

User, 2026-10-17: "The rendering style based on tone feeds into the Board
rendering style. That is it. The board rendering style can be changed
later." And: "At the top of the production design keep the button to run
Production design, and then it should be "re-run" production design once
it has been run ... the user may change things on the production design
page and re-run it until they are happy."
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

from app import autofill, language_previews, paths, store, wizard, world_build  # noqa: E402

JS = (ROOT / "app/static/app.js").read_text(encoding="utf-8")
HTML = (ROOT / "app/static/index.html").read_text(encoding="utf-8")
SHA = "a" * 64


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

    def tearDown(self):
        paths.HOME = self._was["HOME"]
        paths.PROJECTS_DIR = self._was["PROJECTS_DIR"]
        paths.ACTIVE_PROJECT_FILE = self._was["ACTIVE"]
        paths.SETTINGS = self._was["SETTINGS"]
        paths.set_project(self._was["slug"])
        self._tmp.cleanup()


class TheSecondReadStatesToneAndType(_Home):
    def setUp(self):
        super().setUp()
        store.save_wizard_analysis({"design_worlds": [{"name": "A"}]})
        self.asked = []

        def draft(provider, a, b, instructions):
            self.asked.append(instructions)
            return ({"film_type": "Live-action feature. War drama.",
                     "tone": "Bleak, intimate"}, "fake")
        for target, attr, val in (
                (store, "screenplay_text_cached", lambda: "INT. HANGAR - NIGHT"),
                (store, "load_app_state", lambda: {"screenplay": {"sha256": SHA}}),
                (autofill, "_draft", draft)):
            p = mock.patch.object(target, attr, val)
            p.start()
            self.addCleanup(p.stop)

    def test_they_are_kept_on_the_read(self):
        wizard.suggest_anchors("gemini")
        a = store.load_wizard_analysis()
        self.assertEqual(a["film_type"], "Live-action feature. War drama.")
        self.assertEqual(a["tone"], "Bleak, intimate")

    def test_the_rendering_style_is_chosen_from_them(self):
        wizard.suggest_anchors("gemini")
        self.assertIn("Choose the rendering style from the TYPE and\nTONE", self.asked[0])
        self.assertIn('"film_type":', self.asked[0])

    def test_the_directors_words_are_given_and_asked_again(self):
        wizard.suggest_anchors("gemini")
        wizard.suggest_anchors("gemini")
        self.assertEqual(len(self.asked), 1, "cached for the same draft")
        store._atomic_write_json(paths.DATA / "interview.json",
                                 {"film_type": "Animated family feature"})
        wizard.suggest_anchors("gemini")
        self.assertEqual(len(self.asked), 2, "a changed Type is a new question")
        self.assertIn("TYPE: Animated family feature", self.asked[1])

    def test_they_are_interview_fields_the_card_can_save(self):
        self.assertIn("film_type", store.INTERVIEW_FIELDS)
        self.assertIn("tone", store.INTERVIEW_FIELDS)

    def test_a_rerun_of_the_first_read_keeps_them(self):
        out = wizard.merge_analysis({"film_type": "X", "tone": "Y"}, {"logline": "z"})
        self.assertEqual((out["film_type"], out["tone"]), ("X", "Y"))


class ProductionDesignReRuns(_Home):
    def setUp(self):
        super().setUp()
        store.save_wizard_analysis({"design_worlds": [{"name": "A"}]})
        store._atomic_write_json(paths.DATA / "interview.json",
                                 {"period": "1950s", "place": "Invented"})
        store._atomic_write_json(paths.DATA / "world_build.json",
                                 {"state": "done", "built_for": SHA, "runs": 1,
                                  "finished_at": "2026-10-17T00:00:00+00:00"})
        p = mock.patch.object(world_build, "_sha", return_value=SHA)
        p.start()
        self.addCleanup(p.stop)
        # Other tests leave a mocked thread registered for this slug, and
        # a mock is always "alive".
        p = mock.patch.dict(world_build._running, clear=True)
        p.start()
        self.addCleanup(p.stop)

    def test_arriving_does_not_build_again(self):
        with mock.patch.object(world_build, "threading") as th:
            world_build.start()
            th.Thread.assert_not_called()

    def test_rerun_builds_again_on_purpose(self):
        with mock.patch.object(world_build, "threading") as th:
            world_build.start(rerun=True)
            th.Thread.assert_called_once()
        rec = world_build._read()
        self.assertTrue(rec["rerun"])
        self.assertEqual(rec["runs"], 1, "the count carries into the new record")

    def test_status_says_it_has_run(self):
        st = world_build.status()
        self.assertTrue(st["ran"])
        self.assertTrue(st["has_read"])

    def test_a_rerun_redraws_out_of_date_thumbnails(self):
        rows = [{"name": "Fresh", "state": "current", "due": False,
                 "rendering": False, "next_basis": "bible"},
                {"name": "Stale", "state": "outdated", "due": False,
                 "rendering": False, "next_basis": "bible"}]
        with mock.patch.object(language_previews, "_items", return_value=rows), \
             mock.patch.object(language_previews, "state", side_effect=lambda i, k: i):
            self.assertEqual(language_previews.due("language"), [])
            self.assertEqual(language_previews.due("language", outdated=True), ["Stale"])

    def test_the_api_passes_the_rerun(self):
        from fastapi.testclient import TestClient
        import app.main as appmain
        with mock.patch.object(world_build, "start", return_value={}) as s:
            TestClient(appmain.app).post("/api/world/build", json={"rerun": True})
            s.assert_called_once_with(rerun=True)


class ThePage(unittest.TestCase):
    def test_the_button_is_in_the_title_row(self):
        i = HTML.index('<h1 class="wiz-stage-title">Production design</h1>')
        self.assertIn('<div class="pd-run" id="pd-run"></div>', HTML[i:i + 200])

    def test_it_reads_run_then_re_run(self):
        self.assertIn('ran ? "Re-run production design" : "Run production design"', JS)
        self.assertIn('json: { rerun: ran }', JS)

    def test_tone_and_type_can_be_changed(self):
        self.assertIn('<span class="read-log-kicker">TONE AND TYPE</span>', JS)
        i = JS.index('const toneBtn = $("[data-f=edit-tone]", host);')
        self.assertIn("json: { film_type: v.film_type, tone: v.tone }", JS[i:i + 900])

    def test_they_are_not_asked_for_at_generate(self):
        i = JS.index("async function askTimePlace() {")
        self.assertNotIn("film_type", JS[i:i + 1800])


if __name__ == "__main__":
    unittest.main()
