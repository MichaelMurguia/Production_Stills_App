"""What the user did in Production Design survives a save, a re-read, a
re-run and a merge, and the right picture is the one that is sent."""
import _isolated  # noqa: F401

import unittest
from pathlib import Path
from unittest import mock

from app import (anchor_plates, bible, casting, design, generate, language_previews as lp,
                 locations, look_tests, paths, scene_images, scenes, store, style_docs,
                 wizard, world_build as wb, worlds)
from test_design_page import BIBLE, ON
from test_locations import DRAFT, Base as Place, png


class Base(Place):
    def setUp(self):
        super().setUp()
        for p in (mock.patch.object(generate, "capability", return_value=ON),
                  mock.patch.object(bible, "anchor_conflicts", return_value=[])):
            p.start()
            self.addCleanup(p.stop)
        paths.BIBLE.write_text(BIBLE, encoding="utf-8")

    def read(self, **more):
        store.save_wizard_analysis({
            "design_worlds": [{"name": "IRON FOLK", "description": "Riveted.", "keywords": []}],
            "environments": [{"name": "MOOR", "notes": "Low fog.", "locations": ["MEADOW"]}],
            "subjects": [], **more})

    def again(self, **fresh):
        a = wizard.merge_analysis(store.load_wizard_analysis(), fresh)
        store.save_wizard_analysis(a)
        return a

    def world(self, name="IRON FOLK"):
        return next(w for w in design.page()["worlds"] if w["name"] == name)

    def save(self, w, **change):
        """What the page sends: every box, changed or not."""
        r = self.api.put(f"/api/worlds/{w['id']}", json={
            **{k: w[k] for k in ("name", "description", "keywords", "build", "exclude")},
            "air": {}, **change})
        self.assertEqual(r.status_code, 200, r.text)

    def person(self, name="JOHN", **fields):
        s = store.add_subject(name, "CHARACTER", traits=["tall"])
        return store.update_subject(s["id"], {"description": "A miner.", "heritage": "h",
                                              "cast_v": "2", **fields})["id"]

    def cast_step(self):
        """(who was drawn) by a re-run."""
        run, drawn = wb._Run(paths.ACTIVE_PROJECT, wb._sha()), []
        run.rec["rerun"] = True

        def cast(*a, **k):
            for s in store.list_subjects():
                store.update_subject(s["id"], {"read_heritage": "h", "cast_v": "2"})
        with mock.patch.object(casting, "cast", side_effect=cast), \
                mock.patch.object(generate, "image_engine", return_value="openai"), \
                mock.patch.object(generate, "subject_portrait", side_effect=lambda sid, *a, **k:
                                  drawn.append(store.get_subject(sid)["name"])):
            wb._step_cast(run)
        return drawn


class SavingAWorld(Base):
    def test_other_boxes_leave_the_bibles_description_alone(self):
        self.read()
        bible.save_document(BIBLE.replace("Riveted and patched.", "Written by hand."))
        self.save(self.world(), name="The Riveters", keywords=["iron"])
        self.assertIn("**Design language:** Written by hand.", bible.load_text())
        self.save(self.world("The Riveters"), description="Welded.")
        self.assertIn("**Design language:** Welded.", bible.load_text())

    def test_several_environments_never_get_each_others_words(self):
        self.read(design_worlds=[], environments=[
            {"name": "MOOR", "notes": "Low fog."}, {"name": "BOG", "notes": "Black water."}])
        worlds.link("BOG", worlds.listing()[0]["id"])
        notes = lambda: [e["notes"] for e in store.load_wizard_analysis()["environments"]]
        self.save(self.world("MOOR"), name="Wetlands")
        self.assertEqual(notes(), ["Low fog.", "Black water."])
        self.save(self.world("Wetlands"), description="Wet ground.")
        self.assertEqual(notes(), ["Low fog.", "Black water."])
        self.assertEqual(self.world("Wetlands")["description"], "Wet ground.")

    def test_changing_a_suggested_world_keeps_it(self):
        self.read(design_worlds=[{"name": "NEW", "description": "x", "status": "PROPOSED"}])
        self.save(self.world("NEW"))
        self.assertTrue(self.world("NEW")["proposed"], "nothing was changed")
        self.save(self.world("NEW"), description="My words.")
        self.again(design_worlds=[{"name": "NEW", "description": "model"}])
        self.assertEqual(self.world("NEW")["description"], "My words.")


class ReadingAgain(Base):
    def test_an_answer_still_counts_when_the_question_is_reworded(self):
        self.read(unresolved=["Who built it?", "Which year?"],
                  question_answers={"Who built it?": {"answer": "The monks"},
                                    "Which year?": {"deferred": True}})
        a = self.again(unresolved=["Who was the builder?"])
        self.assertEqual(a["unresolved"], ["Who was the builder?", "Who built it?"])
        self.assertIn("The monks", wb._bible_answers()["notes"])
        self.assertIn("The monks", generate.lookdev_inputs(
            look_id="x", subject="s", purpose="p")[0])

    def test_a_new_place_joins_the_environment_the_user_has(self):
        self.read(environments=[{"name": "MOOR", "notes": "mine", "locations": ["MEADOW"]},
                                {"name": "HUTS", "notes": "n", "locations": ["SHACK"]}])
        store.set_screenplay("e.txt", (DRAFT + "\n\nINT. CAVE - DAY\n\nDrip.\n").encode())
        a = self.again(environments=[
            {"name": "Moor", "notes": "model", "locations": ["SHACK", "CAVE"]}])
        self.assertEqual([(e["notes"], e["locations"]) for e in a["environments"]],
                         [("mine", ["MEADOW", "CAVE"]), ("n", ["SHACK"])])
        self.assertTrue(self.loc("Cave")["world"])

    def test_a_script_uploaded_meanwhile_is_not_the_one_that_was_read(self):
        old = wb._sha()

        def read(provider):
            store.set_screenplay("new.txt", DRAFT.replace("SHACK", "CABIN").encode())
            return {"design_worlds": [{"name": "OLD"}], "environments": [], "subjects": []}
        with mock.patch.object(wizard, "analyze_screenplay", side_effect=read), \
                mock.patch.object(wizard, "faction_self_check", return_value=[]), \
                mock.patch.object(wb, "start") as start:
            r = self.api.post("/api/wizard/analyze", json={}).json()
        self.assertEqual((r["screenplay_sha256"], r["screenplay"]), (old, "d.txt"))
        self.assertTrue(design.page()["older_read"])
        start.assert_not_called()


class RunningAgain(Base):
    def test_someone_taken_out_stays_out_until_added_by_hand(self):
        self.read(subjects=[{"name": "John", "kind": "CHARACTER", "description": "d"},
                            {"name": "MARY", "kind": "CHARACTER", "description": "d"}])
        self.api.delete(f"/api/subjects/{self.person()}")
        self.assertEqual(self.cast_step(), ["MARY"])
        self.assertEqual([s["name"] for s in store.list_subjects()], ["MARY"])
        self.api.post("/api/subjects", json={"name": "JOHN", "description": "d"})
        self.assertIn("JOHN", self.cast_step())

    def test_merged_worlds_stay_one(self):
        two = [{"name": "IRON FOLK"}, {"name": "IRON CLAN"}]
        self.read(design_worlds=two, subjects=[
            {"name": "JOHN", "kind": "CHARACTER", "description": "d",
             "design_language": "IRON CLAN"}])
        sid = self.person(read_language="IRON CLAN")
        wizard.merge_language("language", "IRON CLAN", "IRON FOLK")
        self.cast_step()
        self.assertEqual(store.get_subject(sid)["read_language"], "IRON FOLK")
        a = self.again(design_worlds=two, subjects=[
            {"name": "JOHN", "kind": "CHARACTER", "design_language": "Iron Clan"}])
        self.assertEqual([w["name"] for w in a["design_worlds"]], ["IRON FOLK"])
        self.assertEqual(a["subjects"][0]["design_language"], "IRON FOLK")
        with mock.patch("app.autofill._draft",
                        return_value=({"missing": [{"name": "Iron Clan"}]}, "m")):
            self.assertEqual(wizard.faction_self_check(a, "openai"), [])
        design.add_world("IRON CLAN")       # the user's own word wins
        self.assertEqual(len(self.again(design_worlds=two)["design_worlds"]), 2)

    def test_a_merged_environment_brings_its_new_places(self):
        self.read(environments=[{"name": "MOOR", "locations": ["MEADOW"]},
                                {"name": "HEATH", "locations": []}])
        wizard.merge_language("environment", "HEATH", "MOOR")
        a = self.again(environments=[{"name": "HEATH", "locations": ["SHACK"]}])
        self.assertEqual([(e["name"], e["locations"]) for e in a["environments"]],
                         [("MOOR", ["MEADOW", "SHACK"])])

    def test_a_picture_put_back_is_left(self):
        self.read(design_worlds=[{"name": "Iron Folk"}])
        with mock.patch.object(generate, "image_engine", return_value="openai"), \
                mock.patch.object(generate, "lookdev_render",
                                  side_effect=lambda p, q, r, out, *a: out.write_bytes(png())):
            lp.render("Iron Folk")
            bible.save_document(bible.load_text().replace("rope", "chain"))
            self.assertEqual(lp.due("language", True), ["Iron Folk"])
            lp.render("Iron Folk")
            lp.restore_previous("Iron Folk")
            self.assertEqual(lp.due("language", True), [])
            lp.render("Iron Folk")
        bible.save_document(bible.load_text().replace("chain", "wire"))
        self.assertEqual(lp.due("language", True), ["Iron Folk"], "a new one is not chosen")

    def test_a_suggested_world_waits(self):
        self.read(design_worlds=[{"name": "NEW", "status": "PROPOSED"}])
        run = wb._Run(paths.ACTIVE_PROJECT, wb._sha())
        run.rec["rerun"] = True
        wb._step_confirm(run)
        self.assertTrue(self.world("NEW")["proposed"])
        run.rec["rerun"] = False
        wb._step_confirm(run)
        self.assertFalse(self.world("NEW")["proposed"], "a first build confirms them")


class SplittingAPlace(Base):
    def test_it_takes_back_what_the_join_brought_and_nothing_else(self):
        self.read()
        shack, yard = self.loc("Shack")["id"], self.loc("Behind the Shack")["id"]
        locations.save(shack, {"description": "Tin."})
        locations.save(yard, {"description": "Barrels."})
        own, pic = self.ref("LOCATION_GEOMETRY — A"), self.ref("LOCATION_GEOMETRY — B")
        locations.add_picture(yard, pic)
        self.sheet("A", quotes=("Rain runs off the tin roof",))
        scenes.links()
        locations.set_here("A", yard, {"only": "One barrel burns"})
        before = locations._links()
        locations.add_name(shack, "BEHIND THE SHACK", True)
        locations.add_picture(shack, own)
        self.assertEqual(locations.of_spec("A")[0]["only"], "One barrel burns")
        locations.remove_name(shack, "BEHIND THE SHACK")
        self.assertEqual([p["id"] for p in self.loc("Shack")["pictures"]], [own])
        self.assertEqual([p["id"] for p in self.loc("Behind the Shack")["pictures"]], [pic])
        self.assertEqual(locations._links()["A"]["only"], before["A"]["only"])
        self.assertEqual(locations.of_spec("A")[0]["only"], "One barrel burns")

    def test_a_join_from_before_still_splits(self):
        shack, yard = self.loc("Shack")["id"], self.loc("Behind the Shack")["id"]
        locations.save(yard, {"description": "Barrels."})
        locations.add_name(shack, "BEHIND THE SHACK", True)
        d = locations._file()
        d["joined"] = [{k: j[k] for k in ("into", "was")} for j in d["joined"]]
        locations._write(d)
        locations.remove_name(shack, "BEHIND THE SHACK")
        self.assertEqual(self.loc("Behind the Shack")["description"], "Barrels.")


class TheRightPictureIsSent(Base):
    def test_colours_never_push_out_the_person(self):
        self.read()
        sid = self.person(design_language="IRON FOLK")
        key = self.ref("CHARACTER_LIKENESS — JOHN")
        design.link_picture(sid, key)
        for role in ("WORLD_TEXTURE", "CINEMATOGRAPHY_STYLE", "BOARD_RENDERING_STYLE"):
            self.ref(role), self.ref(role)
        for i in range(14):
            r = store.add_reference("s.png", png((i, 2, 3)), "COLOR_PALETTE", [], [],
                                    notes=f"IRON FOLK · C{i} · #8A4B{i:02d}")
            store.set_reference_status(r["id"], "APPROVED")
        sent = []

        def draw(provider, prompt, refs, size, aspect, out, **kw):
            sent.extend(Path(r).stem.split(".")[0] for r in refs)
            Path(out).write_bytes(png())
        with mock.patch.object(generate, "render_to", side_effect=draw), \
                mock.patch.object(generate, "sends_plates", return_value=True):
            generate.subject_portrait(sid, "openai")
        self.assertEqual(sent[0], key)
        self.assertEqual(len(sent), 8, "the person, six for the look, one plate of colours")

    def test_a_locations_picture_is_drawn_in_its_world(self):
        self.read(environments=[{"name": "HUTS", "notes": "n", "locations": []},
                                {"name": "MOOR", "notes": "Low fog.", "locations": ["SHACK"]}])
        w, shack = self.world()["id"], self.loc("Shack")["id"]
        worlds.link("HUTS", w)
        worlds.link("MOOR", w)
        locations.save(shack, {"world": w, "description": "Tin."})
        got = []
        with mock.patch.object(generate, "lookdev_render", side_effect=lambda e, prompt, r, out, *a:
                               (got.append(prompt), out.write_bytes(png()))):
            locations._render(shack, "openai")
        got.append(look_tests._place_inputs(shack, "openai")[0])
        for prompt in got:
            self.assertIn("riveted plate", prompt)
            self.assertIn("Low fog", prompt)
        locations.save(shack, {"world": ""})
        self.assertNotIn("riveted plate", look_tests._place_inputs(shack, "openai")[0])

    def test_a_scene_image_uses_the_environment_that_lists_the_place(self):
        self.read(environments=[{"name": "MOOR", "locations": ["MEADOW"]},
                                {"name": "HUTS", "locations": ["SHACK"]}])
        w = self.world()["id"]
        worlds.link("MOOR", w)
        worlds.link("HUTS", w)
        locations.save(self.loc("Shack")["id"], {"world": w})
        spec = self.sheet("A")
        scenes.links()
        self.assertEqual(scene_images._settled(spec)["environments"], ["HUTS"])
        a = store.load_wizard_analysis()
        a["environments"][1]["locations"] = []
        store.save_wizard_analysis(a)
        self.assertEqual(scene_images._settled(spec)["environments"], ["MOOR"])

    def test_a_style_example_is_sent_the_key_image(self):
        self.read()
        sid, role = self.person(), "CHARACTER_LIKENESS — JOHN"
        sent = lambda: [r["id"] for r in anchor_plates._inputs(
            "texture", {"moment": "m", "characters": ["JOHN"]})[1]]
        first, last = self.ref(role, False), self.ref(role, False)
        for r in (first, last):
            store.link_subject_ref(sid, r)
        self.assertEqual(sent(), [last], "nobody chose one yet")
        store.set_reference_status(first, "APPROVED")
        self.assertEqual(sent(), [first])


class TheBiblesModel(Base):
    def test_it_is_the_one_the_studio_has(self):
        with mock.patch.object(generate, "narrative_default", return_value="openai"), \
                mock.patch.object(wizard, "draft_bible", return_value={"markdown": "x"}) as d:
            self.api.post("/api/wizard/draft-bible", json={"answers": {}})
        self.assertEqual(d.call_args.args[1], "openai")

    def test_and_so_is_a_breakdowns(self):
        with mock.patch.object(generate, "narrative_default", return_value="openai"), \
                mock.patch("app.main._require_production_design"), \
                mock.patch.object(scene_images, "start"), \
                mock.patch("app.autofill.autofill_spec",
                           return_value={"specification_id": "A"}) as d:
            self.api.post("/api/specs/autofill", json={"specification_id": "A"})
        self.assertEqual(d.call_args.args[3], "openai")


class ANewStoryMoment(Base):
    def test_each_example_stays_until_its_new_one_lands(self):
        def moment(words):
            store._atomic_write_json(wizard._proposal_cache_path(), {
                "result": {"showcase": {"texture": {"moment": words}}}})
        keys = [s["key"] for s in style_docs.styles("texture")]
        shown, left = lambda k: (anchor_plates._dir("texture") / f"{k}.png").read_text(), [99]

        def draw(provider, prompt, refs, size, aspect, out, **kw):
            if not left[0]:
                raise generate.OutOfCredits("empty")
            left[0] -= 1
            Path(out).write_text("two" if "MOMENT TWO" in prompt else "one")
        with mock.patch.object(generate, "render_to", side_effect=draw), \
                mock.patch.object(anchor_plates, "WORKERS", 1):
            moment("MOMENT ONE")
            anchor_plates.render("texture", "mock")
            self.assertEqual(anchor_plates.due(), [])
            moment("MOMENT TWO")
            left[0] = 2                 # the base and one style, then no credits
            with self.assertRaises(generate.OutOfCredits):
                anchor_plates.render("texture", "mock")
            self.assertEqual(sorted(map(shown, keys)), ["one"] * (len(keys) - 1) + ["two"])
            self.assertEqual(len(anchor_plates.manifest()), len(keys))
            self.assertEqual(anchor_plates.due(), ["texture"])
            left[0] = 99
            anchor_plates.render("texture", "mock")
        self.assertEqual(set(map(shown, keys)), {"two"})
        self.assertEqual(anchor_plates.due(), [])
        self.assertEqual(left[0], 99 - (len(keys) - 1), "only what was missing was paid for")


del Place

if __name__ == "__main__":
    unittest.main()
