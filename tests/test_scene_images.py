"""The scene card's picture: when it is made, what it is made from, and
what can never happen to it (rule 24, rule 25)."""
import _isolated  # noqa: F401

import json
import shutil
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient
from PIL import Image

from app import autofill, bible, generate, main, paths, scene_images, scenes, store

ENGINE = {"mock": {"label": "Mock", "model": "m1"}}
SPEC = {"specification_id": "S1", "subject": "The shack", "board_type": "SCENE",
        "mode": "CANON_EXTRACTION", "status": "DRAFT", "revision": 1,
        "scene": "John loads a rifle.", "render_intent": "Cold and quiet",
        "setting": {"int_ext": "INT", "location": "SHACK", "time_of_day": "NIGHT",
                    "atmosphere": "lamplight"},
        "forbidden_elements": ["electric light"], "question_answers": {"How cold?": "Frost"},
        "panels": [{"id": "P01", "title": "t", "purpose": "p", "required_objects": []}],
        "evidence_ledger": []}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        keep = {k: getattr(paths, k) for k in paths._PINNED}
        self.addCleanup(lambda: [setattr(paths, k, v) for k, v in keep.items()])
        with mock.patch.object(paths, "_project_base", lambda slug: self.tmp):
            for k, v in paths._project_paths("").items():
                if isinstance(v, Path):
                    setattr(paths, k, v)
        paths.ensure_dirs()
        bible.save_text("# B\n\n## Rendering Language\nGouache on board.\n")
        self.write(SPEC)
        self.colour, self.fail, self.sent = 10, None, []
        self.go = threading.Event()
        self.go.set()
        for target, name, new in (
                (generate, "image_engine", lambda: "mock"),
                (generate, "all_providers", lambda: ENGINE),
                (generate, "lookdev_inputs", self._inputs),
                (generate, "lookdev_render", self._render)):
            p = mock.patch.object(target, name, new)
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.settle)

    def write(self, spec):
        store._atomic_write_json(paths.SPECS_DIR / f"{spec['specification_id']}.json", spec)

    def _inputs(self, **kw):
        self.sent.append(kw)
        return "the prompt", [{"id": "REF-1"}]

    def _render(self, engine, prompt, refs, out, size, ratio):
        self.assertTrue(self.go.wait(10))
        if self.fail:
            raise self.fail
        Image.new("RGB", (84, 36), (self.colour, 0, 0)).save(out)

    def settle(self):
        self.go.set()
        for t in threading.enumerate():
            if t.name.startswith("scene-image-"):
                t.join(10)

    def make(self, colour=10, fail=None):
        self.colour, self.fail = colour, fail
        scene_images.start("S1")
        self.settle()
        return scene_images.status("S1")

    def kept(self):
        """How many replaced pictures are still on disk."""
        return len(list((paths.SCENE_IMAGES_DIR / "history").glob("*.png")))

    def shown(self, size="full"):
        with Image.open(scene_images.file("S1", size)) as im:
            return round(im.convert("RGB").getpixel((5, 5))[0], -1)


class Making(Base):
    def test_it_answers_at_once_and_one_at_a_time(self):
        self.go.clear()
        self.assertEqual(scene_images.start("S1")["status"], "generating")
        self.assertEqual(scene_images.start("S1")["status"], "generating")
        self.settle()
        self.assertEqual(scene_images.status("S1")["status"], "ready")
        self.assertEqual(len(self.sent), 1, "two clicks, one bill")

    def test_it_is_made_from_everything_known_about_the_scene(self):
        self.make()
        got = self.sent[0]
        for k, v in {"subject": "The shack", "scene": "John loads a rifle.",
                     "location": "SHACK", "int_ext": "INT", "time_of_day": "NIGHT",
                     "atmosphere": "lamplight", "render_intent": "Cold and quiet",
                     "forbidden": ["electric light"], "answers": {"How cold?": "Frost"}}.items():
            self.assertEqual(got[k], v, k)
        self.assertNotEqual(got["look_id"], "S1",
                            "under the breakdown's name it inherits P01's rejection notes")

    def test_the_record_says_what_made_it(self):
        self.make()
        rec = json.loads((paths.SCENE_IMAGES_DIR / "S1.json").read_text("utf-8"))
        self.assertEqual((rec["prompt"], rec["model"], rec["size"]), ("the prompt", "m1", "2K"))
        self.assertTrue(rec["made_at"])

    def test_the_widest_frame_the_engine_has(self):
        rows = [{"id": "21:9", "engines": ["a"]}, {"id": "16:9", "engines": ["a", "b"]},
                {"id": "3:2", "engines": ["a", "b", "c"]}]
        with mock.patch.object(generate, "aspect_catalog", lambda: rows):
            self.assertEqual([scene_images._ratio(e) for e in "abc"], ["21:9", "16:9", "3:2"])

    def test_no_model_spends_nothing_and_says_so(self):
        with mock.patch.object(generate, "image_engine", lambda: ""), mock.patch("app.model_choice.why", lambda job: f"No {job} model is connected"):
            r = TestClient(main.app).post("/api/specs/S1/scene-image")
            self.assertEqual((r.status_code, r.json()["detail"]), (422, "No image model is connected. Open Settings, Models."))
        self.assertEqual(self.sent, [])

    def test_one_picture_for_each_person_who_speaks(self):
        cast = [{"id": "a", "kind": "CHARACTER", "name": "JOHN STANNER", "ref_ids": ["R1", "R2"]},
                {"id": "b", "kind": "CHARACTER", "name": "KYRA McGUIRE", "ref_ids": ["R3"]},
                {"id": "c", "kind": "CHARACTER", "name": "TOM McGUIRE", "ref_ids": ["R4"]},
                {"id": "d", "kind": "VEHICLE", "name": "GT40", "ref_ids": ["R5"]}]
        said = [{"speakers": ["JOHN", "McGUIRE"]}, {"speakers": ["JOHN", "KYRA", "GT40"]}]
        with mock.patch.object(store, "list_subjects", lambda: cast), \
                mock.patch.object(store, "list_references", lambda: [
                    {"id": f"R{n}", "status": "APPROVED"} for n in range(1, 6)]), \
                mock.patch.object(scenes, "of_spec", lambda sid: said):
            self.assertEqual([r["id"] for r in scene_images._speakers("S1")], ["R1", "R3"],
                             "the key image of each")


class ItIsNeverATake(Base):
    def test_no_take_no_reference_and_the_sheet_is_untouched(self):
        """rule 25"""
        before = store.spec_version(store.get_spec("S1"))
        self.make()
        self.assertEqual(store.spec_version(store.get_spec("S1")), before)
        self.assertEqual(generate.list_candidates("S1"), [])
        self.assertEqual(store.list_references(), [])


class Failing(Base):
    def test_a_failure_leaves_the_picture_that_was_there(self):
        self.make(50)
        st = self.make(fail=generate.OutOfCredits("Mock is out of credits."))
        self.assertEqual((st["status"], st["reason"]), ("failed", "Mock is out of credits."))
        self.assertEqual((self.shown(), self.kept()), (50, 0))
        self.assertTrue(st["url"])
        self.assertEqual(self.make(90)["status"], "ready")
        self.assertFalse(list(paths.SCENE_IMAGES_DIR.glob(".*")), "no half-made files")

    def test_a_file_held_for_a_moment_is_waited_for(self):
        """Seen on Windows 2026-12-28: a finished picture read as failed."""
        real, held = Path.unlink, []

        def unlink(p, *a, **k):
            if p.parent.name == "runs" and len(held) < 2:
                held.append(p)
                raise PermissionError(32, "in use")
            return real(p, *a, **k)
        with mock.patch.object(Path, "unlink", unlink):
            self.assertEqual(self.make()["status"], "ready")
        self.assertEqual(len(held), 2)

    def test_a_restart_during_a_render_reads_as_failed(self):
        self.go.clear()
        scene_images.start("S1")
        with mock.patch.object(scene_images, "_running", {}):
            st = scene_images.status("S1")
        self.assertEqual((st["status"], st["reason"]), ("failed", scene_images.RESTARTED))


class Changing(Base):
    def test_a_new_one_shows_and_the_old_file_is_kept(self):
        self.make(50)
        self.shown("md")
        self.make(200)
        self.assertEqual((self.shown(), self.shown("md")), (200, 200),
                         "the small copy must follow the picture")
        self.assertEqual(self.kept(), 1)

    def test_the_card_has_no_previous_image_button(self):
        """Removed 2026-12-29 at the user's request."""
        js = (Path(main.__file__).parent / "static" / "breakdown.js").read_text(encoding="utf-8")
        self.assertNotIn("Previous image", js)

    def take(self, cid, colour, status="APPROVED", panel="P01"):
        d = paths.BOARDS_DIR / "S1"
        d.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (96, 54), (colour, 0, 0)).save(d / f"{cid}.png")
        rec = {"candidate_id": cid, "spec_id": "S1", "panel_id": panel, "status": status}
        (d / f"{cid}.json").write_text(json.dumps(rec), encoding="utf-8")
        return d

    def test_an_approved_panel_can_be_shown_instead(self):
        """rule 25: a copy, so the take is only read, and the old one is kept."""
        self.make(50)
        d = self.take("CAND-0001", 200)
        before = {p.name: p.read_bytes() for p in d.iterdir()}
        self.shown("md")
        page = TestClient(main.app)
        st = page.post("/api/specs/S1/scene-image/take/CAND-0001").json()
        self.assertEqual((st["status"], st["from_take"], st["stale"], self.kept()),
                         ("ready", "CAND-0001", False, 1))
        self.assertEqual((self.shown(), self.shown("md")), (200, 200))
        self.assertEqual({p.name: p.read_bytes() for p in d.iterdir()}, before)
        self.assertEqual(self.sent[1:], [], "choosing never spends")
        page.post("/api/specs/S1/scene-image/take/CAND-0001")
        self.assertEqual(self.kept(), 1,
                         "the same one again is not a new version")
        shutil.rmtree(d)
        self.assertEqual(self.shown(), 200, "it does not depend on the take")
        self.assertFalse(list(paths.SCENE_IMAGES_DIR.glob(".*")), "no half-made files")

    def test_only_an_approved_panel_can_be_chosen(self):
        self.make(50)
        self.take("CAND-0001", 200, "CANDIDATE")
        self.take("CAND-0002", 200, panel="PALETTE")
        page = TestClient(main.app)
        codes = [page.post(f"/api/specs/S1/scene-image/take/{c}").status_code
                 for c in ("CAND-0001", "CAND-0002", "CAND-0009")]
        self.assertTrue(all(400 <= c < 500 for c in codes), codes)
        self.assertEqual((self.shown(), self.kept()), (50, 0))

    def test_none_is_chosen_while_one_is_being_made(self):
        self.take("CAND-0001", 200)
        self.go.clear()
        scene_images.start("S1")
        with self.assertRaises(ValueError):
            scene_images.choose("S1", "CAND-0001")
        self.settle()
        self.assertEqual(self.shown(), 10)

    def test_choosing_clears_a_failure(self):
        self.make(fail=generate.OutOfCredits("Mock is out of credits."))
        self.take("CAND-0001", 200)
        self.assertEqual(scene_images.choose("S1", "CAND-0001")["status"], "ready")

    def test_only_scene_details_make_it_stale(self):
        self.make()
        spec = json.loads(json.dumps(SPEC))
        spec["panels"][0]["title"] = "Another"
        self.write(spec)
        self.assertFalse(scene_images.status("S1")["stale"])
        # Saving writes down what was only inferred. That is not a change.
        spec["design_languages"] = scene_images.inferred(SPEC)["design_languages"]
        spec["environments"] = []
        self.write(spec)
        self.assertFalse(scene_images.status("S1")["stale"])
        spec["setting"]["time_of_day"] = "DAY"
        self.write(spec)
        self.assertTrue(scene_images.status("S1")["stale"])

    def test_deleting_the_breakdown_deletes_every_picture(self):
        self.write({**SPEC, "specification_id": "S1--B"})
        self.make()
        self.make()
        scene_images.file("S1", "md")
        scene_images.start("S1--B")
        self.settle()
        store.delete_spec("S1")
        left = [p.name for p in paths.SCENE_IMAGES_DIR.rglob("*") if p.is_file()]
        self.assertEqual(sorted(left), ["S1--B.json", "S1--B.png"])

    def test_deleted_while_being_made_it_does_not_come_back(self):
        self.go.clear()
        scene_images.start("S1")
        store.delete_spec("S1")
        self.settle()
        self.assertEqual([p for p in paths.SCENE_IMAGES_DIR.rglob("*") if p.is_file()], [])


class WhenItSpends(Base):
    def test_a_new_breakdown_starts_one_and_opening_never_does(self):
        """rule 24"""
        client = TestClient(main.app)
        with mock.patch.object(autofill, "autofill_spec", lambda *a, **k: SPEC), \
                mock.patch.object(main, "_require_production_design", lambda: None):
            self.assertEqual(client.post("/api/specs/autofill", json={}).status_code, 200)
        self.settle()
        self.assertEqual(len(self.sent), 1)
        for url in ("", "/scene-image", "/scene-image/file?size=md", "/candidates"):
            self.assertEqual(client.get("/api/specs/S1" + url).status_code, 200, url)
        time.sleep(.05)
        self.assertEqual(len(self.sent), 1)

    def test_a_breakdown_stands_when_its_picture_cannot_start(self):
        with mock.patch.object(autofill, "autofill_spec", lambda *a, **k: SPEC), \
                mock.patch.object(main, "_require_production_design", lambda: None), \
                mock.patch.object(generate, "image_engine", lambda: ""):
            r = TestClient(main.app).post("/api/specs/autofill", json={})
        self.assertEqual(r.json()["specification_id"], "S1")

    def test_the_page_only_makes_one_on_a_click(self):
        js = (paths.STATIC / "breakdown.js").read_text(encoding="utf-8")
        self.assertEqual(js.count("scene-image`, { method: \"POST\" }"), 1)
        self.assertEqual(js.count("makeImage("), 2)
        self.assertIn('act === "make") makeImage(b)', js)


if __name__ == "__main__":
    unittest.main()
