"""The world build generates all imagery, right, and all of it can be changed.

User, 2026-10-16: "Fix build problems and dont approve the pallete. Let it
generate all imagery. We will provide the ability for a user to change
EVERYTHING. That has to be a foundational principle."

The build problems, found reading what each picture was rendered from:

1. Portraits rendered under the FIRST design language, whoever the
   character was: subject_portrait asked the Bible for context with an
   empty string, and keyword inference falls back to the first language.
2. The palette is never approved by the build, so its pictures render
   without one — and approving it later changed nothing a thumbnail could
   see. Now what rides a render as images is part of its key: approving
   the palette marks the thumbnail outdated (stated and offered, never
   spent on its own).
3. A Bible contradicting a style anchor had every portrait refused one at
   a time and every thumbnail drawn under the contradiction. Now it is
   asked once, before any picture, and said once.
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

from app import bible, generate, language_previews, paths, store, world_build  # noqa: E402

JS = (ROOT / "app/static/app.js").read_text(encoding="utf-8")
NL = chr(10)

BIBLE = NL.join([
    "# Test — Locked Art Direction Bible", "",
    "## Overall Visual Identity", "- Lived-In world texture — wear where hands go", "",
    "## Rendering Language", "Production painting; value groups carry form.", "",
    "## The Descent Team", "Keywords: lattice, matte, descent",
    "**Design language:** untouched, matte, lit from within.", "",
    "## Fenn Harrow Compact", "Keywords: timber, patched, compact",
    "**Design language:** repaired, never rebuilt.", "",
])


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
        bible.save_text(BIBLE)

    def tearDown(self):
        generate.mock_enabled = self._mock
        paths.HOME = self._was["HOME"]
        paths.PROJECTS_DIR = self._was["PROJECTS_DIR"]
        paths.ACTIVE_PROJECT_FILE = self._was["ACTIVE"]
        paths.SETTINGS = self._was["SETTINGS"]
        paths.set_project(self._was["slug"])
        self._tmp.cleanup()


class APortraitRendersUnderItsOwnDesignLanguage(_Home):
    def test_its_words_choose_the_language(self):
        s = store.add_subject("Avrel", "CHARACTER", "Warden",
                              ["Matte lattice under her jacket"])
        self.assertEqual(generate.subject_languages(s), ["The Descent Team"])

    def test_no_match_is_no_language_never_the_first_one(self):
        s = store.add_subject("Kettle", "CHARACTER", "Cook", ["Old apron"])
        self.assertEqual(generate.subject_languages(s), [])

    def test_a_tie_is_the_global_look_not_a_mix(self):
        s = store.add_subject("Avrel", "CHARACTER", "Warden", ["Matte timber"])
        self.assertEqual(generate.subject_languages(s), [])

    def test_the_users_choice_wins(self):
        s = store.add_subject("Avrel", "CHARACTER", "Warden", ["Matte lattice"])
        s = store.update_subject(s["id"], {"design_language": "Fenn Harrow Compact"})
        self.assertEqual(s["design_language"], "Fenn Harrow Compact")
        self.assertEqual(generate.subject_languages(s), ["Fenn Harrow Compact"])

    def test_the_prompt_carries_that_language_and_not_the_others(self):
        s = store.add_subject("Avrel", "CHARACTER", "Warden", ["Matte lattice"])
        seen = {}

        def fake(prompt, refs, size, aspect, out):
            seen["prompt"] = prompt
            from PIL import Image
            Image.new("RGB", (8, 8)).save(out)
            return ""
        with mock.patch.object(generate.mockflow, "render", side_effect=fake):
            out = generate.subject_portrait(s["id"], "mock")
        self.assertEqual(out["design_languages"], ["The Descent Team"])
        self.assertIn("THE DESCENT TEAM — DESIGN LANGUAGE", seen["prompt"])
        self.assertNotIn("FENN HARROW COMPACT — DESIGN LANGUAGE", seen["prompt"])


class APaletteApprovedLaterMarksThumbnailsOutdated(_Home):
    def test_what_rides_as_images_is_in_the_key(self):
        item = {"name": "The Descent Team", "description": "Matte."}
        with mock.patch.object(store, "auto_style_references", return_value=[]):
            before = language_previews.basis(item, "language")["key"]
        with mock.patch.object(store, "auto_style_references",
                               return_value=[{"id": "REF-PAL-1"}]):
            after = language_previews.basis(item, "language")["key"]
        self.assertNotEqual(before, after)

    def test_the_build_never_approves_a_palette(self):
        src = (ROOT / "app/world_build.py").read_text(encoding="utf-8")
        i = src.index("def _step_colour(")
        seg = src[i:src.index("\ndef ", i + 10)]
        self.assertNotIn("set_reference_status", seg)
        self.assertNotIn("APPROVED", seg)


class AContradictionIsAskedOnceBeforeAnyPicture(_Home):
    def test_the_gate_stops_every_image_step_with_one_reason(self):
        run = mock.Mock()
        run.rec = {}
        run.mutex = mock.MagicMock()
        with mock.patch.object(bible, "anchor_conflicts", return_value=["X says A, and B is C"]) as ac:
            for _ in range(3):
                with self.assertRaises(RuntimeError) as e:
                    world_build._render_gate(run)
                self.assertIn("Re-draft the Bible or change the anchor", str(e.exception))
        self.assertEqual(ac.call_count, 1, "asked once per build, not per picture")

    def test_no_contradiction_lets_it_through(self):
        run = mock.Mock(); run.rec = {}; run.mutex = mock.MagicMock()
        with mock.patch.object(bible, "anchor_conflicts", return_value=[]):
            world_build._render_gate(run)
        self.assertEqual(run.rec["gate"], "")

    def test_every_image_step_passes_the_gate(self):
        src = (ROOT / "app/world_build.py").read_text(encoding="utf-8")
        i = src.index("def _render_many(")
        self.assertIn("_render_gate(run)", src[i:i + 400])


class EveryPictureCanBeChanged(unittest.TestCase):
    """The foundation (user 2026-10-16): the user can change everything."""

    def test_a_subjects_world_is_chosen_on_its_page(self):
        pd = (ROOT / "app/static/production_design.js").read_text(encoding="utf-8")
        self.assertIn('data-i="p-world"', pd)
        self.assertIn("json: { design_language: v }", pd)

    def test_a_worlds_picture_can_be_redone(self):
        pd = (ROOT / "app/static/production_design.js").read_text(encoding="utf-8")
        self.assertIn('"Render another picture"', pd)
        self.assertIn("api(`/api/worlds/${x.id}/picture`", pd)

    def test_the_foundation_is_written_down(self):
        ds = (ROOT / "app/static/DESIGN_SYSTEM.md").read_text(encoding="utf-8")
        self.assertIn("The user can change everything", ds)
        # And in the rules that ship with the app (2026-10-17), not only in
        # CLAUDE.md, which a release does not carry.
        rules = (ROOT / "app/PRODUCT_RULES.md").read_text(encoding="utf-8")
        self.assertIn("The user can change everything", rules)


class TheKeyGuardClosesTheEnvironmentToo(unittest.TestCase):
    """Found running this build: SCREENBOARD_NO_KEYS blanked stored keys
    only, so a shell's OPENAI_API_KEY still reached OpenAI."""

    def test_env_keys_are_hidden_under_the_guard(self):
        import os
        with mock.patch.dict(os.environ, {"SCREENBOARD_NO_KEYS": "1",
                                          "OPENAI_API_KEY": "sk-sentinel-not-a-key"}):
            self.assertEqual(generate.env_key("OPENAI_API_KEY"), "")
            self.assertFalse(generate.engine_credentials()["openai"]["configured"])
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": "sk-sentinel-not-a-key"}):
            os.environ.pop("SCREENBOARD_NO_KEYS", None)
            self.assertEqual(generate.env_key("OPENAI_API_KEY"), "sk-sentinel-not-a-key")

    def test_no_credential_is_read_from_the_environment_any_other_way(self):
        import re
        for f in ("app/generate.py", "app/main.py"):
            src = (ROOT / f).read_text(encoding="utf-8")
            self.assertEqual(re.findall(r'os\.environ\.get\("(?:OPENAI|GEMINI|GOOGLE)_API_KEY"', src), [], f)


if __name__ == "__main__":
    unittest.main()
