"""The first pass is the product's pipeline, under the real Bible.

User, 2026-10-16: "The foundation of this app and the images it produces is
that it all is derived from the script, and then becomes canon if approved.
If our rendering pipeline is not good - the product is not good. If these
images in this first pass do not represent the product's rendering pipeline,
they are useless. Redo this flow so that the images generated use our final
pipeline and real art bible. The test image render should be a scene with a
character, and the character should be derived from the Cast that is
generated."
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

from app import bible, generate, paths, store  # noqa: E402

NL = chr(10)
BIBLE = NL.join([
    "# Test — Bible", "",
    "## Rendering Language", "Production painting.", "",
    "## The Descent Team", "Keywords: lattice, matte",
    "Matte hulls, fine reactive lattice.", "",
    "## Environments", "",
    "### SALT PANS", "White crust, hard stars.", "",
])
PNG = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
       b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f\x00"
       b"\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82")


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


class LookDevIsThePanelCompile(_Home):
    def test_no_bible_no_picture(self):
        with self.assertRaises(generate.GenerationError):
            generate.lookdev_inputs(look_id="X", subject="x", purpose="p")

    def test_it_is_compile_panel_prompt(self):
        bible.save_text(BIBLE)
        with mock.patch.object(generate, "compile_panel_prompt",
                               wraps=generate.compile_panel_prompt) as cp:
            prompt, refs = generate.lookdev_inputs(
                look_id="LOOKDEV-X", subject="The Descent Team — design language",
                purpose="Look development.", design_languages=["The Descent Team"])
        cp.assert_called_once()
        spec, panel, _ = cp.call_args.args
        self.assertEqual(spec["design_languages"], ["The Descent Team"])
        self.assertEqual(panel["design_languages"], ["The Descent Team"])
        self.assertIn("THE DESCENT TEAM — DESIGN LANGUAGE", prompt)

    def test_answered_design_questions_bind_as_they_do_on_a_panel(self):
        bible.save_text(BIBLE)
        store.save_wizard_analysis({"unresolved": ["What colour is the hull?"],
                                    "question_answers": {"What colour is the hull?":
                                                         {"answer": "Matte grey"}}})
        prompt, _ = generate.lookdev_inputs(look_id="X", subject="x", purpose="p")
        self.assertIn("What colour is the hull? → Matte grey", prompt)


class TheModelTestIsASceneWithTheCast(_Home):
    def setUp(self):
        super().setUp()
        bible.save_text(BIBLE)
        store.save_wizard_analysis({
            "key_locations": ["SALT PANS SOUTH OF FENN HARROW"],
            "environments": [{"name": "SALT PANS",
                              "locations": ["SALT PANS SOUTH OF FENN HARROW"]}]})
        self.seen = []

        def fake(prompt, refs, size, aspect, out):
            self.seen.append({"prompt": prompt, "refs": [Path(p).name for p in refs]})
            Path(out).write_bytes(PNG)
            return ""
        p = mock.patch.object(generate.mockflow, "render", side_effect=fake)
        p.start()
        self.addCleanup(p.stop)

    def test_no_cast_is_a_stated_refusal(self):
        with self.assertRaises(generate.GenerationError) as e:
            generate.sample_probe("mock", "SALT PANS SOUTH OF FENN HARROW")
        self.assertIn("Cast the film first", str(e.exception))

    def test_the_character_is_in_the_scene_with_its_language_and_place(self):
        s = store.add_subject("Avrel", "CHARACTER", "Warden", ["Matte lattice under her jacket"])
        meta = generate.sample_probe("mock", "SALT PANS SOUTH OF FENN HARROW", s["id"])
        self.assertEqual(meta["character"]["name"], "Avrel")
        p = self.seen[0]["prompt"]
        self.assertIn("MODE: LOOK DEVELOPMENT", p)
        self.assertIn("SALT PANS SOUTH OF FENN HARROW", p)
        self.assertIn("- Avrel", p, "the character is required content")
        self.assertIn("THE DESCENT TEAM — DESIGN LANGUAGE", p, "its own design language")
        self.assertIn("SALT PANS — ENVIRONMENT", p, "the location's environment")
        self.assertEqual(len(self.seen), 2, "two runs, so variance shows (C6)")

    def test_the_characters_picture_rides_as_its_likeness(self):
        s = store.add_subject("Avrel", "CHARACTER", "Warden", ["Matte lattice"])
        ref = store.add_reference("avrel.png", PNG, "CHARACTER_LIKENESS — AVREL", [], [])
        store.link_subject_ref(s["id"], ref["id"])
        generate.sample_probe("mock", "", s["id"])
        self.assertIn("CHARACTER_LIKENESS — AVREL", self.seen[0]["prompt"])
        self.assertTrue(self.seen[0]["refs"], "the likeness image is attached")

    def test_without_a_choice_the_first_cast_with_a_picture_is_used(self):
        store.add_subject("Kettle", "CHARACTER", "Cook", ["Apron"])
        s = store.add_subject("Avrel", "CHARACTER", "Warden", ["Matte lattice"])
        ref = store.add_reference("avrel.png", PNG, "CHARACTER_LIKENESS — AVREL", [], [])
        store.link_subject_ref(s["id"], ref["id"])
        self.assertEqual(generate.sample_probe("mock")["character"]["name"], "Avrel")


class TheReadSaysWhichFactionACharacterIs(_Home):
    """A colonel whose scenes talk about the enemy is not the enemy: the
    screenplay read names each subject's design language, and keyword
    matching is only the fallback (2026-10-17)."""
    BIB = BIBLE + NL.join(["## Coalition Air Wing", "Keywords: rivets, olive",
                           "Olive drab, riveted panels.", ""])

    def test_the_reads_assignment_beats_keywords(self):
        bible.save_text(self.BIB)
        s = store.add_subject("Okoro", "CHARACTER", "Colonel", ["Lattice burns on her hands"])
        self.assertEqual(generate.subject_languages(s), ["The Descent Team"])
        s = store.update_subject(s["id"], {"read_language": "coalition air wing"})
        self.assertEqual(generate.subject_languages(s), ["Coalition Air Wing"])

    def test_the_users_choice_beats_the_read(self):
        bible.save_text(self.BIB)
        s = store.add_subject("Okoro", "CHARACTER", "Colonel", [])
        s = store.update_subject(s["id"], {"read_language": "Coalition Air Wing",
                                           "design_language": "The Descent Team"})
        self.assertEqual(generate.subject_languages(s), ["The Descent Team"])

    def test_a_name_the_bible_lacks_falls_back(self):
        bible.save_text(self.BIB)
        s = store.add_subject("Okoro", "CHARACTER", "Colonel", ["olive flight suit"])
        s = store.update_subject(s["id"], {"read_language": "Nobody"})
        self.assertEqual(generate.subject_languages(s), ["Coalition Air Wing"])

    def test_the_read_is_asked_for_it(self):
        from app import wizard
        self.assertIn('"design_language": "the ONE design language this subject belongs to',
                      wizard.ANALYZE_SCHEMA_NOTE)


class TimeAndPlaceAreABibleSection(_Home):
    def test_answers_are_transcribed_into_the_bible_and_kept_in_step(self):
        bible.save_text(BIBLE)
        store._atomic_write_json(paths.DATA / "interview.json",
                                 {"period": "1970s", "place": "An invented lowland"})
        bible.sync_from_anchors()
        s = bible.parse_sections(bible.load_text())["Time and Place"]
        self.assertIn("**Time:** 1970s", s)
        self.assertIn("**Place:** An invented lowland", s)
        store._atomic_write_json(paths.DATA / "interview.json",
                                 {"period": "1950s", "place": "An invented lowland"})
        bible.sync_from_anchors()
        self.assertIn("**Time:** 1950s", bible.parse_sections(bible.load_text())["Time and Place"])

    def test_it_rides_every_render(self):
        bible.save_text(BIBLE)
        store._atomic_write_json(paths.DATA / "interview.json",
                                 {"period": "1970s", "place": "An invented lowland"})
        bible.sync_from_anchors()
        ctx = bible.render_context("", design_languages=[], scene_lessons=[])
        self.assertIn("TIME AND PLACE", ctx)
        self.assertIn("An invented lowland", ctx)

    def test_nothing_is_invented_when_unstated(self):
        self.assertEqual(bible.time_place_section({"period": "", "place": ""}), "")


class ThePageAsksForTheCharacter(unittest.TestCase):
    JS = (ROOT / "app/static/app.js").read_text(encoding="utf-8")
    HTML = (ROOT / "app/static/index.html").read_text(encoding="utf-8")

    def test_the_model_test_has_a_character_picker(self):
        self.assertIn('<select id="wiz-sample-cast"></select>', self.HTML)
        self.assertIn('json: { subject, character } }', self.JS)

    def test_the_bible_shows_time_and_place_first(self):
        self.assertIn('const BIBLE_LOOK = ["Time and Place",', self.JS)


if __name__ == "__main__":
    unittest.main()
