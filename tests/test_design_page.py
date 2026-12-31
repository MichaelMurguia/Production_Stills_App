"""The Production Design page: what is left to do is one rule everywhere, a
user's words reach the read and the Art Bible together, and nothing on the
page spends until it is asked. Rule 4 and rule 40 live here too."""
import _isolated  # noqa: F401

import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from app import bible, design, generate, insights, language_previews, main, paths, store, worlds
from test_locations import DRAFT, png

ROOT = Path(__file__).resolve().parent.parent
PD = (ROOT / "app/static/production_design.js").read_text(encoding="utf-8")
ON = {"narrative": {"usable": True, "engines": ["x"]}, "image": {"usable": True, "engines": ["x"]},
      "any_credential": True, "keys_suppressed": False}
BIBLE = """# Bible

## Rendering Language

Painted.

## Iron Folk

**Design language:** Riveted and patched.

- riveted plate
- rope

**Must exclude:** chrome

## Environments

### Moor

**Light and air:** Low fog.
"""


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
        p = mock.patch.object(generate, "capability", return_value=ON)
        p.start()
        self.addCleanup(p.stop)

    def made(self):
        store.set_screenplay("d.txt", DRAFT.encode("utf-8"))
        store.save_wizard_analysis({
            "logline": "A test.", "unresolved": ["Who built it?", "Which year?"],
            "design_worlds": [{"name": "IRON FOLK", "description": "Riveted.", "keywords": []}],
            "environments": [{"name": "MOOR", "notes": "Low fog.", "keywords": [], "locations": []}],
            "subjects": [{"name": "JOHN", "kind": "CHARACTER"}, {"name": "DRONE", "kind": "PROP"}]})
        paths.BIBLE.write_text(BIBLE, encoding="utf-8")
        store.update_app_state(lambda s: s.update(approved={"look": "now", "worlds": "now"}))
        self.sid = store.add_subject("JOHN", "CHARACTER", "Father", [], "")["id"]

    def ref(self, status="PROVISIONAL"):
        r = store.add_reference("x.png", png(), "CHARACTER_IDENTITY:JOHN", [], [])
        store.link_subject_ref(self.sid, r["id"])
        if status != "PROVISIONAL":
            store.set_reference_status(r["id"], status)
        return r["id"]

    def kinds(self):
        return [t["k"] for t in design.todo()["items"]]

    def world(self, name="Iron Folk"):
        return next(w for w in design.page()["worlds"] if w["name"].casefold() == name.casefold())


class WhatIsLeft(Base):
    def test_before_there_is_a_world(self):
        self.assertEqual(design.todo(), {"phase": "noscript", "left": 0, "items": []})
        store.set_screenplay("d.txt", DRAFT.encode("utf-8"))
        self.assertEqual(design.todo()["phase"], "first")

    def test_questions_are_optional_and_never_counted(self):
        self.made()
        t = design.todo()
        self.assertEqual(self.kinds(), ["cast", "time", "questions"])
        self.assertEqual(t["left"], 2)

    def test_a_picture_waiting_is_a_choice_and_not_a_missing_picture(self):
        self.made()
        self.ref()
        self.assertEqual(self.kinds()[0], "choose")
        self.assertNotIn(self.sid, [m["id"] for m in design.page()["missing"]])

    def test_an_approved_picture_and_a_time_leave_nothing_required(self):
        self.made()
        self.ref("APPROVED")
        self.api.put("/api/wizard/interview", json={"period": "2120", "place": "Earth"})
        self.assertEqual((design.todo()["left"], self.kinds()), (0, ["questions"]))

    def test_the_stage_tab_and_the_page_give_one_answer(self):
        self.made()
        tab = self.api.get("/api/state").json()["stage_summary"]["production_design"]
        page = self.api.get("/api/design").json()
        self.assertEqual((tab["phase"], tab["left"]), (page["phase"], page["left"]))

    def test_no_model_is_said_first_and_hidden_keys_are_not_missing_keys(self):
        self.made()
        off = {**ON, "image": {"usable": False, "engines": []}, "keys_suppressed": True}
        first = design.todo(off)["items"][0]
        self.assertEqual((first["k"], first["needs"], first["off"]), ("model", "image", True))

    def test_opening_the_page_calls_no_model(self):
        self.made()
        with mock.patch.object(generate, "_dispatch", side_effect=AssertionError("spent"), create=True), \
                mock.patch.object(language_previews, "render", side_effect=AssertionError("spent")):
            self.assertEqual(self.api.get("/api/design").status_code, 200)


class AWorldsWords(Base):
    def test_they_are_saved_to_the_read_and_the_bible(self):
        self.made()
        w = self.world()
        r = self.api.put(f"/api/worlds/{w['id']}", json={
            "description": "Salt and rope.", "build": ["rope walls"], "exclude": ["chrome", "glass"]})
        self.assertTrue(r.json()["in_bible"], r.text)
        now, text = self.world(), bible.load_text()
        self.assertEqual((now["description"], now["build"], now["exclude"]),
                         ("Salt and rope.", ["rope walls"], ["chrome", "glass"]))
        self.assertIn("Salt and rope.", text)
        self.assertNotIn("riveted plate", text)
        self.assertIn("## Rendering Language\n\nPainted.", text)

    def test_a_new_name_is_for_show_and_the_bible_keeps_its_section(self):
        self.made()
        w = self.world()
        design.save_world(w["id"], {"name": "The Riveters"})
        now = self.world("The Riveters")
        self.assertEqual((now["id"], now["language"].upper()), (w["id"], "IRON FOLK"))
        self.assertIn("## Iron Folk", bible.load_text())

    def test_light_and_air_reaches_the_environments_own_entry(self):
        self.made()
        w = next(w for w in design.page()["worlds"] if w["air"])
        design.save_world(w["id"], {"air": {w["air"][0]["name"]: "Hard noon sun."}})
        self.assertIn("**Light and air:** Hard noon sun.", bible.load_text())
        self.assertNotIn("Low fog.", bible.load_text())

    def test_one_can_be_added_given_air_and_deleted(self):
        self.made()
        r = self.api.post("/api/worlds", json={"name": "Glass", "description": "All glass."}).json()
        design.save_world(r["id"], {"air": {"": "White haze."}})
        self.assertEqual([e["text"] for e in self.world("Glass")["air"]], ["White haze."])
        design.save_world(r["id"], {"air": {"Glass caves": "Green dark."}})
        self.assertEqual(len(self.world("Glass")["air"]), 2)
        self.assertEqual(self.api.delete(f"/api/worlds/{r['id']}").status_code, 200)
        self.assertNotIn("Glass", [w["name"] for w in design.page()["worlds"]])

    def test_a_world_that_is_gone_is_refused(self):
        self.made()
        self.assertEqual(self.api.put("/api/worlds/world_nope", json={"name": "x"}).status_code, 404)


class TheCast(Base):
    def test_the_main_picture_is_the_one_chosen(self):
        self.made()
        a, b = self.ref("APPROVED"), self.ref("APPROVED")
        self.assertEqual(self.api.post(f"/api/subjects/{self.sid}/main", json={"ref_id": b}).status_code, 200)
        self.assertEqual([p["id"] for p in design.page()["cast"][0]["pictures"]], [b, a])

    def pictures(self):
        return [p["id"] for p in design.page()["cast"][0]["pictures"]]

    def key(self):
        return [r["id"] for r in self.api.get("/api/references").json() if r["key"]]

    def test_an_added_picture_never_takes_the_key_image(self):
        """rule 41"""
        self.made()
        self.ref()          # one is waiting, and is first in the list
        up = lambda: self.api.post(f"/api/subjects/{self.sid}/reference",
                                   files={"file": ("a.png", png(), "image/png")}).json()
        first = up()["ref_ids"][0]
        self.assertEqual((self.pictures(), self.key()), ([first], [first]))
        up()
        self.assertEqual((self.pictures()[0], len(self.pictures()), self.key()), (first, 2, [first]))

    def test_a_picture_taken_out_is_kept_and_can_be_put_back(self):
        """rule 41"""
        self.made()
        a, b = self.ref("APPROVED"), self.ref("APPROVED")
        do = lambda r, what: self.api.post(f"/api/subjects/{self.sid}/pictures/{r}", json={"do": what}).status_code
        self.assertEqual(do(a, "out"), 200)
        self.assertEqual((self.pictures(), self.key()), ([b], [b]))
        renders = f"/api/subjects/{self.sid}/renders"
        self.assertEqual([x["id"] for x in self.api.get(renders).json()["removed"]], [a])
        self.assertIsNotNone(store.reference_image_path(a))
        self.assertEqual(do(a, "back"), 200)
        self.assertEqual(self.pictures(), [b, a])
        self.assertEqual(do("REF-9999", "out"), 404)
        self.assertEqual(do(a, "burn"), 422)

    def test_a_picture_someone_else_uses_only_leaves_this_card(self):
        self.made()
        a = self.ref("APPROVED")
        other = store.add_subject("DRONE", "PROP", "", [], "")["id"]
        store.link_subject_ref(other, a)
        design.take_out(self.sid, a)
        self.assertEqual(store.get_reference(a)["status"], "APPROVED")
        self.assertEqual(store.get_subject(other)["ref_ids"], [a])
        self.assertEqual(self.pictures(), [])

    def test_a_render_or_a_part_of_it_becomes_a_picture(self):
        import io

        from PIL import Image
        self.made()
        buf = io.BytesIO()
        Image.new("RGB", (200, 100), "red").save(buf, "PNG")
        spec = {"panels": [{"id": "P01", "title": "Yard", "required_objects": ["John"]},
                           {"id": "P02", "required_objects": ["a moor"]}]}
        takes = [{"candidate_id": "CAND-0001", "panel_id": "P01", "status": "PROVISIONAL", "created_at": "2"},
                 {"candidate_id": "CAND-0002", "panel_id": "P01", "status": "APPROVED", "created_at": "1"},
                 {"candidate_id": "CAND-0003", "panel_id": "P01", "status": "REJECTED", "created_at": "3"},
                 {"candidate_id": "CAND-0004", "panel_id": "P02", "status": "APPROVED", "created_at": "4"}]
        f = self.tmp / "take.png"
        f.write_bytes(buf.getvalue())
        with mock.patch.object(store, "list_specs", return_value=[{"specification_id": "S1"}]), \
                mock.patch.object(store, "get_spec", return_value=spec), \
                mock.patch.object(generate, "list_candidates", return_value=takes), \
                mock.patch.object(generate, "candidate_image_path", side_effect=lambda s, c: f if c == "CAND-0002" else None):
            url = f"/api/subjects/{self.sid}/renders"
            self.assertEqual([t["id"] for t in self.api.get(url).json()["takes"]], ["CAND-0002", "CAND-0001"])
            part = {"spec_id": "S1", "candidate_id": "CAND-0002", "rect": {"x": .5, "y": 0, "w": .25, "h": 1}}
            self.assertEqual(self.api.post(url, json=part).status_code, 200)
            self.assertEqual(self.api.post(url, json={**part, "rect": {"x": 0, "y": 0, "w": 0, "h": 0}}).status_code, 422)
            self.assertEqual(self.api.post(url, json={**part, "candidate_id": "CAND-0009"}).status_code, 404)
        [made] = self.pictures()
        with Image.open(store.reference_image_path(made)) as im:
            self.assertEqual(im.size, (50, 100))
        self.assertEqual(store.get_reference(made)["role"], "CHARACTER_LIKENESS — JOHN")

    def rendered(self, provider="gemini"):
        """(the prompt, the pictures sent) for one new picture."""
        got = {}

        def render(p, prompt, refs, size, aspect, out, **kw):
            got.update(prompt=prompt, refs=[Path(r).stem for r in refs])
            out.write_bytes(png())
        with mock.patch.object(generate, "render_to", side_effect=render), \
                mock.patch("app.casting.ensure", side_effect=lambda s: s):
            generate.subject_portrait(self.sid, provider)
        return got["prompt"], got["refs"]

    def test_a_new_picture_is_matched_to_the_ones_they_have(self):
        """rule 42"""
        self.made()
        prompt, refs = self.rendered()
        self.assertNotIn("THE SAME SUBJECT", prompt)
        self.assertEqual(refs, [])                  # nothing accepted, nothing to match
        a, b = self.ref("APPROVED"), self.ref("APPROVED")
        design.main_portrait(self.sid, b)
        prompt, refs = self.rendered()
        self.assertEqual([r.split(".")[0] for r in refs], [b, a])   # not the one still waiting
        self.assertIn("Images 1–2 are approved pictures of JOHN", prompt)
        self.assertIn("follow image 1", prompt)
        self.assertIn("who this is: the face", prompt)
        with mock.patch.object(generate, "sends_plates", return_value=False):
            self.assertNotIn("THE SAME SUBJECT", self.rendered()[0])
            self.assertFalse(design.page()["matches_pictures"])

    def test_a_picture_that_is_not_theirs_is_refused(self):
        self.made()
        other = store.add_reference("y.png", png(), "PROP_IDENTITY:CUP", [], [])["id"]
        self.assertGreaterEqual(
            self.api.post(f"/api/subjects/{self.sid}/main", json={"ref_id": other}).status_code, 400)

    def test_someone_in_the_script_and_not_cast_is_offered(self):
        self.made()
        self.assertEqual([u["show"] for u in design.page()["uncast"]], ["Drone"])


class ThePageItself(unittest.TestCase):
    def test_pictures_are_made_one_at_a_time_and_stop_keeps_them(self):
        body = PD[PD.index("async function pzMake("):PD.index("/* ---- windows ---- */")]
        self.assertIn("if (going) return;", body)
        self.assertIn("if (pz.stop) pz.q = [];", body)
        self.assertNotIn("Promise.all", body)

    def test_typed_words_survive_leaving_and_redrawing(self):
        self.assertIn("(pz.kept[pzHere()] ||= { ed: pz.ed, vals: {} }).vals[i] = e.target.value;", PD)
        self.assertIn("if (kept) for (const [i, v] of Object.entries(kept.vals))", PD)

    def test_a_check_never_outlives_the_text_it_read(self):
        body = PD[PD.index("async function pzSaveBible("):]
        self.assertIn("pz.conflicts = null;", body[:300])

    def test_writing_the_bible_again_says_the_old_text_is_gone(self):
        self.assertIn("The text you have now is replaced, and you can’t get it back.", PD)

    def test_every_window_has_an_address_a_link_can_open(self):
        import re
        opened = set(re.findall(r'pzWindow\("([a-z-]+)"', PD))
        linked = PD[PD.index("Object.assign(MODAL_OPENERS"):]
        linked = linked[:linked.index("syncUrl(false)")]
        for name in ("missing-pictures", "questions", "time-and-place", "color"):
            self.assertIn(name, opened)
            self.assertIn(name, linked)

    def test_every_tip_points_at_a_button_that_exists(self):
        import re
        read = lambda f: (ROOT / "app/static" / f).read_text(encoding="utf-8")
        tips = read("tips.js")
        src = "".join(read(f) for f in ("production_design.js", "breakdown.js", "panels.js", "index.html"))
        rows = re.findall(r'data-(a|act|f|bar|x|i)=([a-z0-9-]+)\]', tips)
        self.assertGreater(len(rows), 50)
        for kind, name in rows:
            self.assertRegex(src, rf'"{name}"|data-{kind}="{name}"', name)
        self.assertIn("This will render a concept image of this", tips)

    def test_the_new_files_are_versioned_with_the_app(self):
        html = main._stamped_index().body.decode("utf-8")
        self.assertIn('src="/production_design.js?v=', html)
        self.assertIn('href="/pd.css?v=', html)
        self.assertIn('src="/tips.js?v=', html)


if __name__ == "__main__":
    unittest.main()
