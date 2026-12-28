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
        with mock.patch.object(generate, "image_engine", lambda: ""):
            r = TestClient(main.app).post("/api/specs/S1/scene-image")
            self.assertEqual((r.status_code, r.json()["detail"]), (422, "No AI model connected"))
        self.assertEqual(self.sent, [])

    def test_one_picture_for_each_person_who_speaks(self):
        cast = [{"id": "a", "kind": "CHARACTER", "name": "JOHN STANNER", "ref_ids": ["R1", "R2"]},
                {"id": "b", "kind": "CHARACTER", "name": "KYRA McGUIRE", "ref_ids": ["R3"]},
                {"id": "c", "kind": "CHARACTER", "name": "TOM McGUIRE", "ref_ids": ["R4"]},
                {"id": "d", "kind": "VEHICLE", "name": "GT40", "ref_ids": ["R5"]}]
        said = [{"speakers": ["JOHN", "McGUIRE"]}, {"speakers": ["JOHN", "KYRA", "GT40"]}]
        with mock.patch.object(store, "list_subjects", lambda: cast), \
                mock.patch.object(store, "get_reference",
                                  lambda r: {"id": r, "status": "APPROVED"}), \
                mock.patch.object(scenes, "of_spec", lambda sid: said):
            self.assertEqual([r["id"] for r in scene_images._speakers("S1")], ["R2", "R3"])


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
        self.assertEqual((self.shown(), st["has_previous"]), (50, False))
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
    def test_previous_swaps_and_swaps_back(self):
        self.make(50)
        self.make(200)
        self.assertEqual((self.shown(), self.shown("md")), (200, 200))
        got = []
        for _ in range(2):
            scene_images.previous("S1")
            got.append((self.shown(), self.shown("md")))
        self.assertEqual(got, [(50, 50), (200, 200)],
                         "the small copy must follow the picture")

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
