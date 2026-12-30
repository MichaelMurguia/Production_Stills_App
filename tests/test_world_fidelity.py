"""The Beltminers re-run, 2026-10-21 — product rules 16 to 20.

User: "there are a number of things wrong with the Beltminer re-run of
the production. Many images not rendered, design languages, Environments.
The Genetics are human and not described that way in the screenplay. In
the World Texture, it seems like characters are separate from the world.
The characters do not receive the world texture treatment. So decayed
characters should have decayed clothing. Pristine characters should have
pristine clothing." Then: "Protect our product foundations and implement
those fixes."

- rule 16: a card the Bible did not cover was skipped in silence, and a
  Bible once written was never extended. Six of eight languages and all
  five environments sat blank; three of the languages were the same
  cultures under a second name.
- rule 17: one approved panel of GRM troops at a Resistance wall was the
  picture on both cards.
- rule 18: casting knew a heritage or "not human"; the Genetics are
  neither, and were drawn as everyday people.
- rule 19: the world texture reached walls and never clothes.
- rule 20: a re-run wrote over the thumbnails it redrew.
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

from app import (anchor_plates, autofill, bible, casting, generate,  # noqa: E402
                 language_previews as lp, paths, store, wizard, world_build)

JS = (ROOT / "app/static/app.js").read_text(encoding="utf-8")
PD = (ROOT / "app/static/production_design.js").read_text(encoding="utf-8")
MAIN = (ROOT / "app/main.py").read_text(encoding="utf-8")
NL = chr(10)
BIBLE = NL.join([
    "# Beltminers — Locked Art Direction Bible", "",
    "## Status", "Authoritative.", "",
    "## Overall Visual Identity", "- Used Future world texture — maintained, patched", "",
    "## Rendering Language", "Production painting.", "",
    "## Resistance", "Keywords: salvage, grease", "**Design language:** salvaged machinery.",
    "- hand-built", "",
    "## GRM", "Keywords: alloy, glass", "**Design language:** spotless authority.", "",
    "## Core Material Language", "### Resistance", "- rust", "",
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
        store.save_wizard_analysis({
            "logline": "Beltminers.",
            "design_worlds": [
                {"name": "Resistance", "description": "Salvage culture.", "keywords": ["salvage"]},
                {"name": "GRM", "description": "Spotless authority."},
                {"name": "Post-Fall Frontier", "description": "Hides and rust.",
                 "keywords": ["hides"]},
                {"name": "Genetics", "description": "An altered-human culture."}],
            "environments": [
                {"name": "GRM COMPLEXES", "notes": "Sterile white light.",
                 "locations": ["GRM BASE"]}]})

    def tearDown(self):
        generate.mock_enabled = self._mock
        paths.HOME = self._was["HOME"]
        paths.PROJECTS_DIR = self._was["PROJECTS_DIR"]
        paths.ACTIVE_PROJECT_FILE = self._was["ACTIVE"]
        paths.SETTINGS = self._was["SETTINGS"]
        paths.set_project(self._was["slug"])
        self._tmp.cleanup()


# ------------------------------------------------------------- rule 16

class AddingSectionsNeverTouchesWhatIsWritten(unittest.TestCase):
    """rule 16: the Bible is the director's document."""

    def test_existing_sections_are_byte_for_byte_the_same(self):
        out, added = bible.add_sections(BIBLE, {"Genetics": "Keywords: stone\n- roots"},
                                        {"GRM COMPLEXES": "- white light"})
        self.assertEqual(added, ["Genetics", "GRM COMPLEXES"])
        before, after = bible.parse_sections(BIBLE), bible.parse_sections(out)
        for name, body in before.items():
            self.assertEqual(after[name], body, name)
        self.assertEqual(after["Genetics"], "Keywords: stone\n- roots")
        self.assertIn("Genetics", bible.design_language_names(after))

    def test_a_language_goes_after_the_last_language(self):
        out, _ = bible.add_sections(BIBLE, {"Genetics": "- roots"})
        self.assertLess(out.index("## GRM"), out.index("## Genetics"))
        self.assertLess(out.index("## Genetics"), out.index("## Core Material Language"))

    def test_an_environment_makes_its_container_when_there_is_none(self):
        out, _ = bible.add_sections(BIBLE, environments={"GRM COMPLEXES": "- white"})
        envs = bible.parse_sections(bible.parse_sections(out)["Environments"], level=3)
        self.assertEqual(envs, {"GRM COMPLEXES": "- white"})
        self.assertLess(out.index("## Environments"), out.index("## Core Material Language"))

    def test_a_name_the_bible_has_is_never_written_again(self):
        out, added = bible.add_sections(BIBLE, {"resistance": "- other", "Status": "- x"})
        self.assertEqual(added, [])
        self.assertEqual(out.strip(), BIBLE.strip())


class EveryCardSaysWhereItStands(_Home):
    """rule 16: covered, not covered, or the same as another card."""

    def test_the_uncovered_are_named_and_the_covered_are_not(self):
        self.assertEqual(lp.uncovered("language"), ["Post-Fall Frontier", "Genetics"])
        self.assertEqual(lp.uncovered("environment"), ["GRM COMPLEXES"])

    def test_the_state_says_covered_and_same_as(self):
        a = store.load_wizard_analysis()
        a["design_worlds"][2]["same_as"] = "Resistance"
        store.save_wizard_analysis(a)
        st = {x["name"]: x for x in lp.status()["languages"]}
        self.assertTrue(st["Resistance"]["covered"])
        self.assertFalse(st["Genetics"]["covered"])
        self.assertEqual(st["Post-Fall Frontier"]["same_as"], "Resistance")
        self.assertEqual(lp.uncovered("language"), ["Genetics"],
                         "a likely duplicate is offered a merge, never paid for twice")

    def test_the_world_page_states_it_and_offers_the_fix(self):
        self.assertIn("Looks like ${esc(w.same_as)}", PD)
        self.assertIn("`Merge into ${w.same_as}`", PD)
        self.assertIn('"Add to the Art Bible"', PD)
        self.assertIn('"Write it from the script"', PD)
        self.assertIn('"/api/bible/cover"', PD)


class TheMissingSectionsAreWritten(_Home):
    """rule 16: one call writes what is missing, and only that."""

    def setUp(self):
        super().setUp()
        self.asked = []

        def draft(provider, doc, mime, instructions):
            self.asked.append(instructions)
            return ({"languages": [
                        {"name": "Genetics", "markdown": "Keywords: stone\n**Condition on people:** scarred"},
                        {"name": "Post-Fall Frontier", "markdown": "", "same_as": "resistance"},
                        {"name": "Invented", "markdown": "- not asked for"}],
                     "environments": [{"name": "GRM COMPLEXES", "markdown": "- white light"}]},
                    "fake-model")
        for target, value in ((autofill, "_draft"), (autofill, "_screenplay_bytes")):
            p = mock.patch.object(target, value, side_effect=draft if value == "_draft"
                                  else lambda: (b"SCRIPT", "text/plain"))
            p.start()
            self.addCleanup(p.stop)

    def test_cover_writes_the_missing_and_marks_the_duplicate(self):
        got = wizard.cover_bible(provider="openai")
        self.assertEqual(got["added"], ["Genetics", "GRM COMPLEXES"])
        self.assertEqual(got["same_as"], {"Post-Fall Frontier": "Resistance"})
        text = bible.load_text()
        self.assertIn("## Genetics", text)
        self.assertNotIn("Invented", text, "only the cards asked for")
        self.assertNotIn("## Post-Fall Frontier", text)
        worlds = {w["name"]: w for w in store.load_wizard_analysis()["design_worlds"]}
        self.assertEqual(worlds["Post-Fall Frontier"]["same_as"], "Resistance")
        self.assertEqual(lp.uncovered("language"), [])

    def test_the_question_carries_the_bible_and_the_house_shape(self):
        wizard.cover_bible(provider="openai")
        q = self.asked[0]
        self.assertIn("Never restate or change an existing section", q)
        self.assertIn("**Condition on people:**", q)
        self.assertIn("## Resistance", q, "the Bible as it stands rides along")
        self.assertIn("- Post-Fall Frontier: Hides and rust.", q)

    def test_the_directors_own_add_writes_it_even_if_it_looks_like_another(self):
        def draft(provider, doc, mime, instructions):
            self.assertNotIn("SAME CULTURE, OTHER NAME", instructions)
            return ({"languages": [{"name": "Post-Fall Frontier", "markdown": "- hides",
                                    "same_as": "Resistance"}]}, "m")
        with mock.patch.object(autofill, "_draft", side_effect=draft):
            got = wizard.cover_bible({"languages": ["Post-Fall Frontier"]}, "openai", force=True)
        self.assertEqual(got["added"], ["Post-Fall Frontier"])

    def test_a_same_as_naming_no_real_section_is_not_believed(self):
        def draft(provider, doc, mime, instructions):
            return ({"languages": [{"name": "Genetics", "markdown": "- roots",
                                    "same_as": "Elves"}]}, "m")
        with mock.patch.object(autofill, "_draft", side_effect=draft):
            got = wizard.cover_bible({"languages": ["Genetics"]}, "openai")
        self.assertEqual(got["added"], ["Genetics"])

    def test_nothing_missing_spends_nothing(self):
        bible.save_text(bible.add_sections(BIBLE, {"Post-Fall Frontier": "- a", "Genetics": "- b"},
                                           {"GRM COMPLEXES": "- c"})[0])
        self.assertEqual(wizard.cover_bible(provider="openai")["added"], [])
        self.assertEqual(self.asked, [])

    def test_a_production_switch_mid_call_stops_the_write(self):
        def guard():
            raise world_build.Stopped("switched")
        with self.assertRaises(world_build.Stopped):
            wizard.cover_bible(provider="openai", guard=guard)
        self.assertNotIn("## Genetics", bible.load_text())


class TheBuildKeepsTheBibleCovering(_Home):
    """rule 16: the run adds sections to a Bible that already exists."""

    def test_an_existing_bible_is_extended_not_skipped(self):
        class Run:
            def guard(self):
                pass
        with mock.patch.object(wizard, "cover_bible",
                               return_value={"added": ["Genetics"], "same_as": {"X": "GRM"},
                                             "model": "m"}) as c, \
                mock.patch.object(wizard, "draft_bible") as d:
            said = world_build._step_bible(Run())
        d.assert_not_called()
        c.assert_called_once()
        self.assertIn("already written", said)
        self.assertIn("1 section added", said)
        self.assertIn("merge offered", said)


class MergingTwoCardsThatAreOne(_Home):
    """rule 16: the director folds a duplicate into the card it repeats."""

    def test_the_kept_card_takes_the_keywords_and_the_subjects_move(self):
        s = store.add_subject("SOD", "CHARACTER", "Fighter", ["Massive"])
        store.update_subject(s["id"], {"read_language": "Post-Fall Frontier"})
        out = wizard.merge_language("language", "Post-Fall Frontier", "Resistance")
        self.assertEqual(out["kept"], "Resistance")
        self.assertEqual(out["subjects_moved"], 1)
        worlds = {w["name"]: w for w in store.load_wizard_analysis()["design_worlds"]}
        self.assertNotIn("Post-Fall Frontier", worlds)
        self.assertEqual(worlds["Resistance"]["keywords"], ["salvage", "hides"])
        self.assertEqual(store.get_subject(s["id"])["read_language"], "Resistance")

    def test_merging_into_a_section_only_the_bible_has_renames_the_card(self):
        bible.save_text(bible.add_sections(BIBLE, {"Frontier": "- hides"})[0])
        wizard.merge_language("language", "Post-Fall Frontier", "frontier")
        names = [w["name"] for w in store.load_wizard_analysis()["design_worlds"]]
        self.assertIn("Frontier", names)
        self.assertNotIn("Post-Fall Frontier", names)

    def test_an_unknown_card_is_refused(self):
        with self.assertRaises(KeyError):
            wizard.merge_language("language", "Nobody", "GRM")
        with self.assertRaises(KeyError):
            wizard.merge_language("language", "GRM", "Nowhere")

    def test_the_routes_exist(self):
        for route in ('@app.post("/api/design-languages/merge")',
                      '@app.post("/api/bible/cover")',
                      '@app.post("/api/design-languages/previews/restore")'):
            self.assertIn(route, MAIN)


# ------------------------------------------------------------- rule 17

class APanelShowsOnItsMainLanguageOnly(unittest.TestCase):
    """rule 17: one panel, one card."""

    def test_only_the_first_language_takes_the_panel(self):
        from app import design
        spec = {"design_languages": ["Order"], "panels": [
            {"id": "P01", "title": "The wall", "design_languages": ["Rebels", "Order"]}, {"id": "P02"}]}
        takes = [{"candidate_id": f"C{n}", "panel_id": p, "status": s, "created_at": str(n)}
                 for n, (p, s) in enumerate([("P01", "APPROVED"), ("P02", "APPROVED"), ("P02", "REJECTED")])]
        with mock.patch.object(store, "list_specs", return_value=[{"specification_id": "A"}]), \
                mock.patch.object(store, "get_spec", return_value=spec), \
                mock.patch.object(generate, "list_candidates", return_value=takes):
            got = design._panels_by_language()
        self.assertEqual({k: [x["key"] for x in v] for k, v in got.items()},
                         {"rebels": ["panel:A/C0"], "order": ["panel:A/C1"]})


# ------------------------------------------------------------- rule 18

class AlteredHumansAreCastAndDrawnAltered(_Home):
    """rule 18: the Genetics are not an everyday person in costume."""

    def setUp(self):
        super().setUp()
        store._atomic_write_json(paths.DATA / "interview.json",
                                 {"period": "a century after the Fall", "place": "Earth"})
        self.asked = []

        def draft(provider, doc, mime, instructions):
            self.asked.append(instructions)
            return ({"characters": [
                {"name": "SOD", "heritage": "Black, dark skin", "basis": "setting",
                 "why": "x", "altered": "Towering, massive build; bullets spark off his skin"},
                {"name": "CHARLIE", "heritage": "white", "basis": "setting", "why": "y",
                 "altered": ""}]}, "fake")
        p = mock.patch.object(autofill, "_draft", side_effect=draft)
        p.start()
        self.addCleanup(p.stop)
        self.sod = store.add_subject("SOD", "CHARACTER", "Genetic warrior", ["Massive"])
        self.charlie = store.add_subject("CHARLIE", "CHARACTER", "Builder", ["Lean"])

    def test_the_question_asks_what_the_screenplay_changes(self):
        casting.cast("openai")
        self.assertIn("ALTERED HUMANS", self.asked[0])
        self.assertIn('"altered": "what the screenplay changes about the body', self.asked[0])

    def test_casting_records_it_and_an_ordinary_person_gets_nothing(self):
        casting.cast("openai")
        self.assertIn("bullets spark", casting.altered(store.get_subject(self.sod["id"])))
        self.assertEqual(casting.altered(store.get_subject(self.charlie["id"])), "")

    def test_a_cast_from_before_is_asked_only_the_new_question(self):
        store.update_subject(self.sod["id"], {"read_heritage": "Haitian", "heritage_basis": "screenplay"})
        self.assertIn(self.sod["id"], [s["id"] for s in casting._uncast()])
        casting.cast("openai")
        sod = store.get_subject(self.sod["id"])
        self.assertEqual(casting.heritage(sod), "Haitian", "the heritage given is kept")
        self.assertIn("Towering", casting.altered(sod))
        self.assertIn('"already_cast": "Haitian"', self.asked[0])
        self.assertEqual(casting._uncast(), [])

    def test_the_users_word_wins_even_when_it_clears_it(self):
        casting.cast("openai")
        store.update_subject(self.sod["id"], {"altered": ""})
        self.assertEqual(casting.altered(store.get_subject(self.sod["id"])), "")

    def test_the_portrait_draws_it(self):
        casting.cast("openai")
        p = _portrait_prompt(self.sod["id"])
        self.assertIn("ALTERED BODY: Towering, massive build", p)
        self.assertIn("It is not an ordinary person.", p)
        self.assertNotIn("ALTERED BODY", _portrait_prompt(self.charlie["id"]))

    def test_a_cast_that_cannot_be_asked_is_still_drawn_as_cast(self):
        store.update_subject(self.charlie["id"], {"read_heritage": "white"})
        with mock.patch.object(casting, "cast", side_effect=RuntimeError("no model")):
            got = casting.ensure(store.get_subject(self.charlie["id"]))
        self.assertEqual(casting.heritage(got), "white")

    def test_panels_and_the_model_test_carry_it(self):
        src = (ROOT / "app/generate.py").read_text(encoding="utf-8")
        self.assertIn('[f"Altered body: {alt}."] if alt else []', src)
        self.assertIn('f" — altered body: {casting.altered(s)}"',
                      (ROOT / "app/look_tests.py").read_text(encoding="utf-8"))

    def test_the_build_asks_a_cast_drawn_before_this_existed(self):
        src = (ROOT / "app/world_build.py").read_text(encoding="utf-8")
        self.assertIn("if todo or casting._uncast():", src)

    def test_the_character_page_shows_it_and_can_change_it(self):
        self.assertIn("<dt>Altered body</dt>", PD)
        self.assertIn('name: "altered", label: "Altered body"', PD)
        self.assertIn("altered: x.altered", PD)


# ------------------------------------------------------------- rule 19

class PeopleWearTheirWorldsCondition(_Home):
    """rule 19: a decayed world's people wear decay."""

    def test_the_portrait_takes_condition_from_the_world(self):
        s = store.add_subject("KYRA", "CHARACTER", "Pilot", ["Late 20s"])
        store.update_subject(s["id"], {"read_heritage": "Irish", "cast_v": "2"})
        p = _portrait_prompt(s["id"])
        self.assertIn("CONDITION", p)
        self.assertIn("A subject from a decayed world wears decay", p)
        self.assertIn("Apply it even where the words above do not mention it.", p)
        self.assertIn("Invent no garment, marking, era or equipment", p)
        self.assertIn("Used Future world texture", p, "the texture is in the art direction")

    def test_new_bibles_state_each_languages_condition_on_people(self):
        q = wizard._bible_instructions({})
        self.assertIn("**Condition on people:**", q)
        self.assertIn("People belong to their world", q)

    def test_the_texture_examples_reach_the_people(self):
        self.assertIn("its surfaces AND its people", anchor_plates.LIBS["texture"][2])
        self.assertIn("The CONDITION of those garments", anchor_plates._likeness_line("texture"))
        self.assertIn("costume ONLY", anchor_plates._likeness_line("rendering"))
        src = (ROOT / "app/anchor_plates.py").read_text(encoding="utf-8")
        self.assertIn('(HOLD_PEOPLE if lib == "texture" else "")', src)


# ------------------------------------------------------------- rule 20

class ARedrawKeepsWhatItReplaced(_Home):
    """rule 20: nothing a re-run redraws is lost."""

    def setUp(self):
        super().setUp()
        self.n = 0

        def render(provider, prompt, refs, out, size, aspect, quality):
            from PIL import Image
            self.n += 1
            Image.new("RGB", (4, 4), (self.n * 40, 0, 0)).save(out)
        for target, name, kw in ((generate, "lookdev_render", {"side_effect": render}),
                                 (lp, "engine", {"return_value": "mock"}),
                                 (generate, "thumb_size", {"return_value": "1K"}),
                                 (lp, "_lookdev", {"return_value": ("prompt", [])})):
            p = mock.patch.object(target, name, **kw)
            p.start()
            self.addCleanup(p.stop)

    def colour(self):
        from PIL import Image
        with Image.open(lp.image_path(lp.slug("GRM"))) as im:
            return im.getpixel((0, 0))[0]

    def test_the_old_picture_survives_and_comes_back(self):
        lp.render("GRM")
        self.assertEqual(self.colour(), 40)
        lp.render("GRM")
        self.assertEqual(self.colour(), 80)
        self.assertEqual(lp.state({"name": "GRM"})["previous"], 1)
        lp.restore_previous("GRM")
        self.assertEqual(self.colour(), 40, "Previous puts the old one back")
        lp.restore_previous("GRM")
        self.assertEqual(self.colour(), 80, "and swapping back loses nothing")

    def test_a_first_picture_has_nothing_to_restore(self):
        lp.render("GRM")
        with self.assertRaises(lp.PreviewError):
            lp.restore_previous("GRM")

    def test_the_world_page_offers_it(self):
        self.assertIn('"Previous picture"', PD)
        self.assertIn('"/api/design-languages/previews/restore"', PD)


def _portrait_prompt(sid):
    seen = {}

    def fake(prompt, refs, size, aspect, out):
        seen["prompt"] = prompt
        from PIL import Image
        Image.new("RGB", (8, 8)).save(out)
        return ""
    with mock.patch.object(generate.mockflow, "render", side_effect=fake):
        generate.subject_portrait(sid, "mock")
    return seen["prompt"]


if __name__ == "__main__":
    unittest.main()
