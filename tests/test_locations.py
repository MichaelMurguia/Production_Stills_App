"""The places a production is set in: Production Design owns the place, a
breakdown owns what happens there. Enforces PRODUCT_RULES rule 34 to rule 38."""
import _isolated  # noqa: F401

import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient
from PIL import Image

from app import autofill, generate, insights, locations, main, paths, scene_images, scenes, store

DRAFT = """INT. SHACK - NIGHT

Charlie turns the coupling over in the lamplight.

EXT. MEADOW - DUSK

A drone holds still above the tall grass.

INT. SHACK - DAY

John loads the rifle by the cold stove.

EXT. BEHIND THE SHACK - DAY

Rain runs off the tin roof into a barrel.
"""


def png(colour=(90, 60, 30)):
    b = io.BytesIO()
    Image.new("RGB", (64, 36), colour).save(b, "PNG")
    return b.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        keep = {k: getattr(paths, k) for k in paths._PINNED}
        self.addCleanup(lambda: [setattr(paths, k, v) for k, v in keep.items()])
        with mock.patch.object(paths, "_project_base", lambda slug: self.tmp):
            for k, v in paths._project_paths("").items():
                setattr(paths, k, v)
        paths.ensure_dirs()
        insights._text_cache.clear()
        self.api = TestClient(main.app)
        store.set_screenplay("d.txt", DRAFT.encode("utf-8"))
        paths.BIBLE.write_text("# Bible\n\n## Rendering Language\n\nPainted.\n", encoding="utf-8")

    def sheet(self, sid="A", quotes=("Charlie turns the coupling over",), panels=1, **more):
        spec = {"specification_id": sid, "subject": sid, "board_type": "SCENE",
                "mode": "CANON_EXTRACTION", "status": "DRAFT", "revision": 1,
                "setting": {"int_ext": "INT", "location": "Old shack", "time_of_day": "NIGHT"},
                "panels": [{"id": f"P0{n + 1}", "title": "t", "purpose": "p",
                            "required_objects": [f"o{n}"]} for n in range(panels)],
                "evidence_ledger": [
                    {"object_id": f"OBJ-{n}", "panel_id": f"P0{min(n, panels - 1) + 1}",
                     "object": f"o{n}", "evidence_class": "SCRIPT_EXPLICIT", "source": "s",
                     "quote": q, "status": "PASS"} for n, q in enumerate(quotes)], **more}
        store._atomic_write_json(paths.SPECS_DIR / f"{sid}.json", spec)
        return spec

    def lock(self, sid="A"):
        store._atomic_write_json(paths.SPEC_LOCKS, {
            **store._load_locks(), sid: {"hash": store.spec_version(store.get_spec(sid))}})

    def loc(self, name):
        return next(x for x in locations.listing()["locations"] if x["name"] == name)

    def prompt(self, sid="A", panel=0, refs=()):
        spec = store.get_spec(sid)
        return generate.compile_panel_prompt(spec, spec["panels"][panel], list(refs))

    def ref(self, role, approve=True):
        r = store.add_reference("x.png", png(), role, [], [])
        if approve:
            store.set_reference_status(r["id"], "APPROVED")
        return r["id"]


class TheList(Base):
    def test_every_name_is_its_own_location_and_every_scene_counts_once(self):
        rows = locations.listing()["locations"]
        self.assertEqual([x["name"] for x in rows], ["Shack", "Meadow", "Behind the Shack"])
        self.assertEqual([x["scenes"] for x in rows], [2, 1, 1])

    def test_names_read_as_a_person_writes_them(self):
        for raw, said in (("GRM R&D FACILITY", "GRM R&D Facility"), ("GT40", "GT40"),
                          ("CHARLIE’S WORKSHOP", "Charlie’s Workshop"),
                          ("SKY OVER RESISTANCE BASE", "Sky over Resistance Base")):
            self.assertEqual(locations.display_name(raw), said)

    def test_the_first_run_takes_pictures_of_exactly_that_name(self):
        yes = self.ref("LOCATION_GEOMETRY — SHACK")
        self.ref("LOCATION_GEOMETRY — BEHIND THE SHACKS")
        self.ref("LOCATION_GEOMETRY — MEADOW", approve=False)
        store.save_wizard_analysis({"environments": []})
        rows = {x["name"]: x for x in locations.listing()["locations"]}
        self.assertTrue(paths.LOCATIONS.exists())
        self.assertEqual(rows["Shack"]["picture"], yes)
        self.assertEqual([rows["Meadow"]["picture"], rows["Behind the Shack"]["picture"]], ["", ""])
        self.assertFalse(rows["Shack"]["set_up"], "a picture alone is not enough")

    def test_nothing_is_saved_until_something_is_set(self):
        a = self.loc("Shack")["id"]
        self.assertFalse(paths.LOCATIONS.exists())
        self.assertEqual(self.loc("Shack")["id"], a)
        locations.save(a, {"description": "Tin and hides."})
        self.assertEqual(self.loc("Shack")["id"], a)

    def test_joining_and_removing_keeps_every_scene_counted_once(self):
        shack = self.loc("Shack")["id"]
        row = locations.add_name(shack, "BEHIND THE SHACK")
        self.assertEqual(row["scenes"], 3)
        self.assertEqual(sum(x["scenes"] for x in locations.listing()["locations"]), 4)
        locations.remove_name(shack, "SHACK")
        rows = locations.listing()["locations"]
        self.assertEqual(sum(x["scenes"] for x in rows), 4)
        self.assertEqual(len({x["id"] for x in rows}), len(rows))
        with self.assertRaises(ValueError):
            locations.remove_name(shack, "BEHIND THE SHACK")

    def test_joining_one_that_is_set_up_asks_first_and_can_be_undone(self):
        shack, back = self.loc("Shack")["id"], self.loc("Behind the Shack")["id"]
        locations.save(back, {"description": "A yard of barrels."})
        r = self.api.post(f"/api/locations/{shack}/names", json={"add": "BEHIND THE SHACK"})
        self.assertEqual(r.status_code, 409)
        self.assertIn("already set up", r.json()["detail"]["ask"])
        r = self.api.post(f"/api/locations/{shack}/names",
                          json={"add": "BEHIND THE SHACK", "confirm": True})
        self.assertEqual((r.status_code, r.json()["description"]), (200, ""))
        locations.remove_name(shack, "BEHIND THE SHACK")
        self.assertEqual(self.loc("Behind the Shack")["description"], "A yard of barrels.")

    def test_a_new_draft_loses_nothing_the_user_wrote(self):
        shack = self.loc("Shack")["id"]
        locations.save(shack, {"description": "Tin and hides."})
        store.set_screenplay("e.txt", DRAFT.replace("SHACK", "CABIN").encode("utf-8"))
        rows = {x["name"]: x for x in locations.listing()["locations"]}
        self.assertEqual((rows["Shack"]["description"], rows["Shack"]["scenes"]),
                         ("Tin and hides.", 0))
        self.assertEqual(rows["Cabin"]["scenes"], 2)

    def test_a_save_over_a_newer_one_is_refused(self):
        shack = self.loc("Shack")
        locations.save(shack["id"], {"description": "one"})
        r = self.api.put(f"/api/locations/{shack['id']}?base={shack['version']}",
                         json={"description": "two"})
        self.assertEqual(r.status_code, 409)
        self.assertEqual(self.loc("Shack")["description"], "one")

    def test_name_and_world_do_not_make_a_new_version(self):
        a = self.loc("Shack")
        b = locations.save(a["id"], {"name": "The Shack", "world": ""})
        self.assertEqual((b["name"], b["version"]), ("The Shack", a["version"]))
        r = self.api.put(f"/api/locations/{a['id']}", json={"world": "nowhere"})
        self.assertEqual(r.status_code, 422)


class InAPrompt(Base):
    """rule 34: nothing is blocked, and a place not set up changes nothing."""

    def test_not_set_up_is_byte_for_byte_what_it_was(self):
        self.sheet()
        with mock.patch.object(locations, "for_panel", return_value=None):
            was = self.prompt()
        store.save_wizard_analysis({"environments": []})
        self.ref("LOCATION_GEOMETRY — SHACK")
        locations.listing()
        self.assertEqual(self.prompt(), was)

    def test_set_up_reaches_every_breakdown_there(self):
        self.sheet("A")
        self.sheet("B", ("John loads the rifle by the cold stove",))
        self.sheet("C", ("A drone holds still above the tall grass",))
        locations.save(self.loc("Shack")["id"], {
            "description": "Tin and hides.", "include": ["Iron stove"], "exclude": ["Neon"]})
        for sid in "AB":
            p = self.prompt(sid)
            self.assertIn("LOCATION: Shack\nTin and hides.\nAlways present, where the frame "
                          "shows it: Iron stove\nNever present: Neon\n", p)
            self.assertLess(p.index("SETTING"), p.index("LOCATION: Shack"))
        self.assertNotIn("LOCATION:", self.prompt("C"))

    def test_the_panel_wins_over_the_place(self):
        spec = self.sheet()
        spec["panels"][0].update(forbidden_objects=["stove"], required_objects=["Neon sign"])
        store._atomic_write_json(paths.SPECS_DIR / "A.json", spec)
        locations.save(self.loc("Shack")["id"], {
            "include": ["Iron stove", "Hides"], "exclude": ["Neon sign", "Glass"]})
        p = self.prompt()
        self.assertIn("shows it: Hides\n", p)
        self.assertIn("Never present: Glass\n", p)

    def test_asset_boards_get_none_of_it(self):
        self.sheet(board_type="ASSET")
        locations.save(self.loc("Shack")["id"], {"description": "Tin."})
        self.assertNotIn("LOCATION:", self.prompt())

    def test_a_saved_prompt_gets_the_place_as_it_is_now(self):
        spec = self.sheet()
        panel = {**spec["panels"][0], "prompt_override": "SETTING\nINT. SHACK\n\nMine\nmore"}
        self.assertEqual(generate.refresh_location(panel["prompt_override"], spec, panel),
                         panel["prompt_override"])
        shack = self.loc("Shack")["id"]
        locations.save(shack, {"description": "Tin."})
        now = generate.refresh_location(panel["prompt_override"], spec, panel)
        self.assertEqual(now, "SETTING\nINT. SHACK\n\nLOCATION: Shack\nTin.\n\nMine\nmore")
        self.assertEqual(generate.refresh_location(now, spec, panel), now)

    def test_two_panels_can_be_in_two_places(self):
        spec = self.sheet(quotes=("Charlie turns the coupling over",
                                  "A drone holds still above the tall grass"), panels=2)
        for n in ("Shack", "Meadow"):
            locations.save(self.loc(n)["id"], {"description": f"The {n}."})
        self.assertIn("LOCATION: Shack", self.prompt(panel=0))
        self.assertIn("LOCATION: Meadow", self.prompt(panel=1))
        spec["panels"][0]["location_id"] = self.loc("Behind the Shack")["id"]
        store._atomic_write_json(paths.SPECS_DIR / "A.json", spec)
        self.assertIn("INT. BEHIND THE SHACK", self.prompt(panel=0))
        self.assertNotIn("LOCATION:", self.prompt(panel=0))


class Pictures(Base):
    def setUp(self):
        super().setUp()
        self.sheet(quotes=("Charlie turns the coupling over",))
        self.lock()
        self.shack = self.loc("Shack")["id"]
        self.pics = [self.ref("LOCATION_GEOMETRY — SHACK") for _ in range(4)]
        for p in self.pics:
            locations.add_picture(self.shack, p)

    def sent(self, ids=()):
        return [r["id"] for r in generate._resolve_generation_inputs("A", "P01", list(ids))[2]]

    def test_only_a_place_that_is_set_up_sends_its_pictures(self):
        self.assertEqual(self.sent(), [])
        locations.save(self.shack, {"description": "Tin."})
        self.assertEqual(self.sent(), self.pics[:3])

    def test_they_come_after_the_chosen_ones_and_before_the_look(self):
        look, mine = self.ref("WORLD_TEXTURE"), self.ref("PROP_DESIGN — STOVE")
        locations.save(self.shack, {"description": "Tin."})
        self.assertEqual(self.sent([mine]), [mine, *self.pics[:3], look])

    def test_none_is_sent_twice_and_the_page_is_told_the_same(self):
        locations.save(self.shack, {"description": "Tin."})
        self.assertEqual(sorted(self.sent([self.pics[1]])), sorted(self.pics[:3]))
        said = generate.resolved_attachments("A", "P01", [self.pics[1]])
        self.assertEqual(said["count"], 3)
        self.assertTrue(all(a["location"] for a in said["attachments"]))

    def test_one_turned_off_stays_off(self):
        locations.save(self.shack, {"description": "Tin."})
        off = f"-{self.pics[0]}"
        self.assertEqual(self.sent([off]), self.pics[1:3])
        store.amend_panel_refs("A", "P01", [off])
        self.assertEqual(store.panel_refs("A", "P01"), [off])

    def test_they_never_push_out_one_the_user_chose(self):
        locations.save(self.shack, {"description": "Tin."})
        mine = [self.ref(f"PROP_DESIGN — P{n}") for n in range(generate.MAX_REFERENCE_IMAGES - 1)]
        self.assertEqual(self.sent(mine), mine + self.pics[:1])

    def test_a_rendered_picture_waits_for_a_yes(self):
        new = self.ref("LOCATION_GEOMETRY — SHACK", approve=False)
        locations.save(self.shack, {"description": "Tin."})
        locations.add_picture(self.shack, new)
        locations.picture(self.shack, self.pics[0], "reject")
        self.assertNotIn(new, self.sent())
        with self.assertRaises(ValueError):
            locations.picture(self.shack, new, "main")
        locations.picture(self.shack, new, "accept")
        locations.picture(self.shack, new, "main")
        self.assertEqual(locations.one(self.shack)["picture"], new)

    def take(self, refs):
        with mock.patch.object(generate, "render_to",
                               lambda *a, **k: a[5].write_bytes(png()) and ""), \
                mock.patch.object(generate, "all_providers",
                                  return_value={"gemini": {"model": "m", "label": "g"}}):
            return generate.generate_panel("A", "P01", refs, provider="gemini")

    def test_a_take_says_which_pictures_rode_for_the_place(self):
        """The page must not take them for the user's own choice: they would
        stay on after the panel moved somewhere else."""
        locations.save(self.shack, {"description": "Tin."})
        own = self.ref("PROP_REFERENCE — STOVE")
        take = self.take([own, self.pics[1]])
        rode = {r["id"]: r.get("location", False) for r in take["references"]}
        self.assertEqual(rode, {own: False, self.pics[1]: False,
                                self.pics[0]: True, self.pics[2]: True})

    def test_a_take_remembers_where_it_was(self):
        locations.save(self.shack, {"description": "Tin."})
        locations.set_here("A", self.shack, {"only": "Roof gone"})
        take = self.take([])
        self.assertEqual(take["location"], {"id": self.shack, "version": 2,
                                            "only": "Roof gone", "name": "Shack"})
        self.assertIn("overrides the lines above and the location's pictures: Roof gone",
                      take["prompt"])

    def test_rendering_one_asks_the_model_once_and_lands_unapproved(self):
        with mock.patch.object(generate, "image_engine", return_value="gemini"), \
                mock.patch.object(generate, "lookdev_inputs", return_value=("p", [])) as asked, \
                mock.patch.object(generate, "lookdev_render",
                                  lambda e, p, r, out, *a: out.write_bytes(png()) and ""):
            r = self.api.post(f"/api/locations/{self.shack}/picture")
            self.assertEqual(r.status_code, 202)
            import threading
            for t in threading.enumerate():
                if t.name.startswith("location-"):
                    t.join(10)
        self.assertEqual(asked.call_count, 1)
        row = locations.one(self.shack)
        self.assertEqual((row["making"]["status"], row["pictures"][-1]["status"]),
                         ("none", "PROVISIONAL"))

    def test_a_failed_one_says_why(self):
        with mock.patch.object(generate, "image_engine", return_value="gemini"), \
                mock.patch.object(locations, "_render", side_effect=RuntimeError("No credit")):
            locations.render_picture(self.shack)
            import threading
            for t in threading.enumerate():
                if t.name.startswith("location-"):
                    t.join(10)
        self.assertEqual(locations.one(self.shack)["making"],
                         {"status": "failed", "reason": "No credit"})


class NobodyIsSurprised(Base):
    """rule 35, rule 36 and rule 37: the breakdown keeps what it had until
    the user accepts, its own changes stay its own, and a locked sheet is
    never written to."""

    def setUp(self):
        super().setUp()
        self.sheet("A")
        self.sheet("B", ("John loads the rifle by the cold stove",))
        self.lock("A")
        self.versions = [store.spec_version(store.get_spec(x)) for x in "AB"]
        self.shack = self.loc("Shack")["id"]
        self.addCleanup(lambda: self.assertEqual(
            [store.spec_version(store.get_spec(x)) for x in "AB"], self.versions))

    def test_setting_up_is_not_a_change_and_editing_is(self):
        locations.save(self.shack, {"description": "Tin."})
        self.assertFalse(locations.of_spec("A")[0]["changed"])
        before = self.prompt("A")
        locations.save(self.shack, {"description": "Brick."})
        self.assertEqual(self.prompt("A"), before)
        self.assertTrue(locations.of_spec("A")[0]["changed"])
        locations.set_here("A", self.shack, {"accept": True})
        self.assertIn("Brick.", self.prompt("A"))
        self.assertIn("Tin.", self.prompt("B"))

    def test_a_change_here_never_reaches_another(self):
        locations.save(self.shack, {"description": "Tin."})
        locations.set_here("A", self.shack, {"only": "Roof gone"})
        self.assertIn("In this scene only, and it overrides the lines above: Roof gone",
                      self.prompt("A"))
        self.assertNotIn("Roof gone", self.prompt("B"))
        locations.set_here("A", self.shack, {"only": ""})
        self.assertNotIn("Roof gone", self.prompt("A"))

    def test_save_to_location_moves_it_and_tells_the_others(self):
        locations.save(self.shack, {"description": "Tin."})
        locations.set_here("A", self.shack, {"only": "Roof gone"})
        a = locations.set_here("A", self.shack, {"to_location": "Roof gone"})[0]
        self.assertEqual((a["only"], a["changed"], a["description"]),
                         ("", False, "Tin. Roof gone"))
        b = locations.of_spec("B")[0]
        self.assertEqual((b["changed"], b["description"]), (True, "Tin."))

    def test_using_another_is_for_this_breakdown_only(self):
        meadow = self.loc("Meadow")["id"]
        r = self.api.put("/api/specs/A/locations", json={"location": self.shack, "swap": meadow})
        self.assertEqual([x["name"] for x in r.json()["locations"]], ["Meadow"])
        self.assertIn("INT. MEADOW", self.prompt("A"))
        self.assertEqual(locations.of_spec("B")[0]["name"], "Shack")
        locations.set_here("A", meadow, {"swap": self.shack})
        self.assertEqual(locations.of_spec("A")[0]["name"], "Shack")

    def test_a_scene_image_is_out_of_date_only_once_the_place_is_set_up(self):
        spec = store.get_spec("A")
        made = scene_images._settled(spec)
        self.assertFalse(scene_images._stale(spec, made))
        locations.save(self.shack, {"description": "Tin."})
        self.assertTrue(scene_images._stale(spec, made))

    def test_a_deleted_breakdown_takes_its_links_with_it(self):
        locations.save(self.shack, {"description": "Tin."})
        locations.set_here("A", self.shack, {"only": "x"})
        locations.forget("A")
        self.assertNotIn("A", json.loads(paths.LOCATION_LINKS.read_text("utf-8")))


class APanelsOwnPlace(Base):
    """A panel may be somewhere else than its scene."""

    def setUp(self):
        super().setUp()
        self.sheet(panels=2, quotes=("Charlie turns the coupling over",
                                     "John loads the rifle by the cold stove"))
        self.lock()
        self.meadow = self.loc("Meadow")["id"]

    def choose(self, lid, panel=0):
        doc = store.get_spec("A")
        doc["panels"][panel]["location_id"] = lid
        return self.api.put("/api/specs/A", json=doc)

    def test_it_is_saved_with_the_place_and_shown_with_the_others(self):
        self.assertEqual(self.choose(self.meadow).status_code, 200)
        self.assertIn(self.meadow, paths.LOCATIONS.read_text("utf-8"))
        got = self.api.get("/api/specs/A/locations").json()
        self.assertEqual([(x["name"], x["scenes"], x["panels"], bool(x["from"]))
                          for x in got["locations"]],
                         [("Shack", 2, 0, True), ("Meadow", 0, 1, False)])
        self.assertEqual([got["panels"]["P01"][k]["name"] for k in ("same", "now")],
                         ["Shack", "Meadow"])
        self.assertEqual([u["spec_id"] for u in self.loc("Meadow")["used_in"]], ["A"])

    def test_same_as_scene_leaves_nothing_behind(self):
        self.choose(self.meadow)
        self.assertEqual(self.choose("").status_code, 200)
        self.assertNotIn("location_id", store.get_spec("A")["panels"][0])

    def test_one_that_does_not_exist_is_refused(self):
        got = self.choose("loc_nowhere")
        self.assertEqual(got.status_code, 422)
        self.assertIn("no longer in this production", got.json()["detail"])

    def test_an_approved_panel_does_not_move(self):
        with mock.patch.object(store, "approved_takes_by_panel",
                               return_value={"P01": ["CAND-1"]}):
            self.assertGreaterEqual(self.choose(self.meadow).status_code, 400)
            self.assertEqual(self.choose(self.meadow, panel=1).status_code, 200)

    def test_its_changes_can_be_accepted_here(self):
        self.choose(self.meadow)
        locations.save(self.meadow, {"description": "Grass."})
        locations.save(self.meadow, {"description": "Tall grass."})
        changed = lambda: {x["name"]: x["changed"] for x in locations.of_spec("A")}["Meadow"]
        self.assertTrue(changed())
        locations.set_here("A", self.meadow, {"accept": True})
        self.assertFalse(changed())

    def test_the_script_is_read_once_however_many_panels(self):
        """Eleven panels took two seconds."""
        with mock.patch.object(insights, "screenplay_text",
                               wraps=insights.screenplay_text) as read:
            locations.on_panels("A")
            two = read.call_count
            self.sheet(panels=9, quotes=("Charlie turns the coupling over",) * 9)
            read.reset_mock()
            locations.on_panels("A")
        self.assertEqual(read.call_count, two)


class ADraft(Base):
    def test_it_reads_only_the_scenes_there_and_fills_only_what_is_empty(self):
        shack = self.loc("Shack")["id"]
        locations.save(shack, {"include": ["My stove"]})
        said = {"description": "A tin shack.", "include": ["Lamp"], "exclude": []}
        with mock.patch.object(autofill, "_draft", return_value=(said, "m")) as asked:
            row = locations.draft(shack, "gemini")
        doc = asked.call_args[0][1].decode("utf-8")
        self.assertIn("lamplight", doc)
        self.assertNotIn("drone", doc)
        self.assertEqual((row["description"], row["include"]), ("A tin shack.", ["My stove"]))


if __name__ == "__main__":
    unittest.main()
