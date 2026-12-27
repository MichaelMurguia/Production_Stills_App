"""Five reports from one session (user, 2026-10-17).

1. Casting: "You are literally making everyone a white person. You should
   derive heritage and race from the screenplay ... from census data or
   other knowledge so race is represented realistically."
2. One look: a character first seen in a bathing suit and later in an
   Elizabethan costume was drawn as half of each on one body. "The
   rendered image either needs to pick one, or render two."
3. "Every page and modal needs a unique url" — reported as "went into the
   color swatch modal and could not go back".
4. "There is no way to see the description of the board rendering styles."
5. "Render board rendering styles for the current placeholder images -
   based on our 3 archetypes."
"""
from __future__ import annotations

import _isolated  # noqa: F401 — throwaway home, no real keys

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import autofill, bible, casting, generate, paths, store, world_build  # noqa: E402

JS = (ROOT / "app/static/app.js").read_text(encoding="utf-8")
CSS = (ROOT / "app/static/styles.css").read_text(encoding="utf-8")
NL = chr(10)
BIBLE = NL.join(["# Test — Bible", "", "## Rendering Language", "Production painting.", ""])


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

    def portrait_prompt(self, sid):
        seen = {}

        def fake(prompt, refs, size, aspect, out):
            seen["prompt"] = prompt
            from PIL import Image
            Image.new("RGB", (8, 8)).save(out)
            return ""
        with mock.patch.object(generate.mockflow, "render", side_effect=fake):
            generate.subject_portrait(sid, "mock")
        return seen["prompt"]


class EveryCharacterIsCast(_Home):
    def setUp(self):
        super().setUp()
        store._atomic_write_json(paths.DATA / "interview.json",
                                 {"period": "1978", "place": "Española, northern New Mexico"})
        store.save_wizard_analysis({"logline": "A garage in the valley."})
        self.asked = []

        def draft(provider, doc, mime, instructions):
            self.asked.append(instructions)
            return ({"population": "Mostly Hispanic and white, with Native communities.",
                     "characters": [
                         {"name": "Rosa", "heritage": "Hispanic, medium-brown skin",
                          "basis": "screenplay", "why": "speaks Spanish at home"},
                         {"name": "Dale", "heritage": "Diné (Navajo)",
                          "basis": "setting", "why": "the valley's Native community"}]}, "fake")
        p = mock.patch.object(autofill, "_draft", side_effect=draft)
        p.start()
        self.addCleanup(p.stop)
        self.rosa = store.add_subject("Rosa", "CHARACTER", "Mechanic", ["40s"])
        self.dale = store.add_subject("Dale", "CHARACTER", "Deputy", ["Tall"])

    def test_the_question_names_the_time_and_place_and_the_census(self):
        casting.cast("openai")
        q = self.asked[0]
        self.assertIn("Place: Española, northern New Mexico", q)
        self.assertIn("census figures and the historical record", q)
        self.assertIn("Never cast everyone as one group unless the place truly is", q)

    def test_each_character_gets_a_heritage_and_says_where_from(self):
        out = casting.cast("openai")
        self.assertEqual(out["cast"], 2)
        by = {s["name"]: s for s in store.list_subjects()}
        self.assertEqual(by["Rosa"]["read_heritage"], "Hispanic, medium-brown skin")
        self.assertEqual(by["Rosa"]["heritage_basis"], "screenplay")
        self.assertEqual(by["Dale"]["heritage_basis"], "setting")
        self.assertIn("Native", store.load_wizard_analysis()["cast_population"])

    def test_the_users_word_wins_and_is_never_recast(self):
        store.update_subject(self.rosa["id"], {"heritage": "Chilean-American"})
        casting.cast("openai")
        rosa = next(s for s in store.list_subjects() if s["name"] == "Rosa")
        self.assertEqual(casting.heritage(rosa), "Chilean-American")
        # Since 2026-10-21 she is still asked whether her body is altered
        # (rule 18), with her heritage given as already cast — never recast.
        self.assertIn('"already_cast": "Chilean-American"', self.asked[0])
        casting.cast("openai")
        self.assertEqual(len(self.asked), 1, "asked once, then never again")

    def test_the_portrait_casts_it(self):
        casting.cast("openai")
        self.assertIn("Heritage: Hispanic, medium-brown skin. Cast exactly this.",
                      self.portrait_prompt(self.rosa["id"]))

    def test_a_panel_names_it_with_the_character(self):
        casting.cast("openai")
        src = (ROOT / "app/generate.py").read_text(encoding="utf-8")
        i = src.index('lines += ["", "SUBJECT IDENTITIES')
        self.assertIn('[f"Heritage: {her}."] if her else []', src[i - 1600:i])

    def test_the_build_casts_before_it_draws_and_never_draws_the_uncast(self):
        src = (ROOT / "app/world_build.py").read_text(encoding="utf-8")
        i = src.index("def _step_cast(")
        seg = src[i:i + 4000]
        self.assertLess(seg.index("casting.cast()"), seg.index("_render_many("))
        self.assertIn('or casting.heritage(by_id[sid])]', seg)


class TheAppCastsBeforeItDraws(_Home):
    """The rule lives in the app, not in a document (user 2026-10-17:
    "EVERYTHING needs to be embedded as part of the app"). Every path
    that draws a character casts it first, or refuses."""

    def test_a_portrait_casts_an_uncast_character_first(self):
        s = store.add_subject("Rosa", "CHARACTER", "Mechanic", ["40s"])

        def fake_cast(provider="", only_missing=True):
            store.update_subject(s["id"], {"read_heritage": "Hispanic", "heritage_basis": "setting"})
            return {"cast": 1}
        with mock.patch.object(casting, "cast", side_effect=fake_cast) as c:
            got = casting.ensure(store.get_subject(s["id"]))
        c.assert_called_once()
        self.assertEqual(casting.heritage(got), "Hispanic")

    def test_it_refuses_rather_than_draw_the_default(self):
        s = store.add_subject("Rosa", "CHARACTER", "Mechanic", ["40s"])
        with mock.patch.object(casting, "cast", side_effect=RuntimeError("no model")):
            with self.assertRaises(generate.GenerationError) as e:
                casting.ensure(store.get_subject(s["id"]))
        self.assertIn("Set it on the character page", str(e.exception))

    def test_a_vehicle_needs_no_casting(self):
        s = store.add_subject("Kestrel", "VEHICLE", "Jet", ["Twin engine"])
        with mock.patch.object(casting, "cast") as c:
            casting.ensure(s)
        c.assert_not_called()

    def test_every_drawing_path_goes_through_it(self):
        src = (ROOT / "app/generate.py").read_text(encoding="utf-8")
        i = src.index("def subject_portrait(")
        self.assertIn("subj = casting.ensure(subj)", src[i:i + 2500])
        i = src.index("def sample_probe(")
        self.assertIn("subj = casting.ensure(subj)", src[i:i + 2500])

    def test_the_rule_is_not_a_claude_instruction(self):
        self.assertNotIn("Casting reflects", (ROOT / "CLAUDE.md").read_text(encoding="utf-8"))


class OneLookPerPortrait(_Home):
    def test_two_looks_are_never_one_body(self):
        s = store.add_subject("June", "CHARACTER", "Actress", ["Dark-eyed brunette"])
        store.update_subject(s["id"], {"description":
            "First seen in a bathing-suit photograph. Backstage she wears "
            "Elizabethan costume with a starched ruff collar."})
        p = self.portrait_prompt(s["id"])
        self.assertIn("ONE LOOK", p)
        self.assertIn("show ONLY the first one described, complete and", p)
        self.assertIn("Never put parts of two costumes on one body", p)


class EveryPageAndModalHasAnAddress(unittest.TestCase):
    def test_every_modal_scrim_is_watched(self):
        self.assertIn('if (n.classList?.contains("modal-scrim")) modalOpened(n);', JS)
        self.assertIn('if (n.classList?.contains("modal-scrim")) modalClosed(n);', JS)

    def test_back_closes_the_top_modal_first(self):
        i = JS.index('window.addEventListener("popstate", () => {')
        self.assertIn("if (modalsFollowUrl()) return;", JS[i:i + 200])

    def test_the_lightbox_has_one_too(self):
        self.assertIn('modalOpened($("#lightbox"), "image",', JS)
        self.assertIn('modalClosed($("#lightbox"));', JS)

    def test_production_design_tabs_and_items_are_paths(self):
        self.assertIn('if (view === "wizard") _pdRoute = pdRouteFrom(segs.slice(1));', JS)
        self.assertIn('if (activeView === "wizard") path += pdPathNow();', JS)
        i = JS.index("const pdGo = (tab, item = null, { push = true } = {}) => {")
        self.assertIn("syncUrl(push);", JS[i:i + 2400])

    def test_settings_tabs_are_paths(self):
        self.assertIn('if (view === "settings" && sel) uiSet("settingsTab", sel);', JS)

    def test_the_palette_reopens_from_a_link_and_has_a_close(self):
        self.assertIn('MODAL_OPENERS["color-palette"] = openPaletteModal;', JS)
        i = JS.index('<div class="modal rs-modal" role="dialog" aria-modal="true">')
        self.assertIn('<button class="sv-x" data-f="x" title="Close">&times;</button>', JS[i:i + 300])

    def test_a_modals_verbs_stay_in_view(self):
        self.assertIn(".modal > .modal-actions:last-child { position: sticky;", CSS)


class TheRenderingStylesSayWhatTheyAre(unittest.TestCase):
    def test_each_tile_carries_its_description(self):
        i = JS.index('if (it.kind === "anchor") {')
        seg = JS[i:i + 2400]
        self.assertIn('<p class="pd-pick-desc">${esc(desc)}</p>', seg)
        self.assertIn('<p class="pd-pick-sub mono">${esc(st.subtitle)}</p>', seg)


class TheRenderingPlatesAreTheThreeScenes(unittest.TestCase):
    def test_every_style_has_object_figure_environment(self):
        from app import style_docs
        m = json.loads((ROOT / "app/static/style-plates/index.json").read_text(encoding="utf-8"))
        for st in style_docs.styles("rendering"):
            self.assertEqual(len(m.get(st["key"], [])), 3, st["name"])

    def test_the_users_spaceport_frames_lead_their_five_styles(self):
        """The five the user rendered themselves stay first; the
        calibration set fills the slots that were empty."""
        import hashlib
        from scripts import import_style_plates as imp
        base = ROOT / "app/static/style-plates"
        want = {"production-painting": "98f90334b048b73b", "photo-real": "04255ae641423ad1",
                "ink-wash": "e998c8406575ddc9", "hand-drawn-cartoon": "1fb82800486de3ce",
                "3d-rendered-cartoon": "9bfc0d60bb1abdc2"}
        m = json.loads((base / "index.json").read_text(encoding="utf-8"))
        for k, h in want.items():
            name = f"rend-{k}-1.webp"
            self.assertEqual(m[f"rend-{k}"][0], name)
            self.assertEqual(hashlib.sha256((base / name).read_bytes()).hexdigest()[:16], h, k)
            self.assertIn(name, imp.KEEP, "an import must never replace it")

    def test_the_renderer_names_files_the_importer_maps(self):
        from scripts import import_style_plates as imp, render_style_plates as rsp
        from app import style_docs
        styles = style_docs.styles("rendering")
        for st in styles:
            name = rsp.filename("Object", st)
            token = Path(name).stem.split("_", 1)[1]
            self.assertIs(imp.match_style(token, styles, {}), st, name)

    def test_the_anchor_scenes_render_first_and_hold_the_rest(self):
        from scripts import render_style_plates as rsp
        first, rest = rsp.jobs(Path("x"))
        self.assertEqual({st["key"] for st, _, _ in first}, {rsp.ANCHOR})
        self.assertTrue(all(ref is not None for _, _, ref in rest))
        self.assertIn("Change ONLY the rendering medium", rsp.HOLD)


class TheCharacterPageShowsHeritage(unittest.TestCase):
    def test_the_row_states_value_basis_and_a_change_door(self):
        i = JS.index("const castHeritage = s => {")
        seg = JS[i:i + 1200]
        self.assertIn('"FROM THE SCREENPLAY"', seg)
        self.assertIn('"CAST FOR THE SETTING"', seg)
        self.assertIn('"YOUR CHOICE"', seg)
        self.assertIn('data-f="heritage"', seg)
        self.assertIn('const json = { heritage: v.heritage };', JS)


if __name__ == "__main__":
    unittest.main()
