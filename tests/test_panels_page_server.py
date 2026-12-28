"""What the Panels page asks the server for since 2026-12-28: a count that
answers when there are too many, a crop that says what to copy, and
failures that name their own fix."""
import _isolated  # noqa: F401  (first: throwaway home, no shell API keys)

import io
import json
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient
from PIL import Image

import app.main as appmain
from app import generate, paths, store


def picture(color=(90, 60, 40)):
    buf = io.BytesIO()
    Image.new("RGB", (400, 225), color).save(buf, "PNG")
    return buf.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        self.was = {k: getattr(paths, k) for k in
                    ("HOME", "PROJECTS_DIR", "ACTIVE_PROJECT_FILE", "SETTINGS")}
        slug = paths.ACTIVE_PROJECT
        tmp = Path(tempfile.mkdtemp(prefix="sb-pps-"))
        paths.HOME, paths.PROJECTS_DIR = tmp, tmp / "projects"
        paths.ACTIVE_PROJECT_FILE, paths.SETTINGS = tmp / "active_project.json", tmp / "settings.json"
        paths.set_project("")
        paths.ensure_dirs()

        def back():
            for k, v in self.was.items():
                setattr(paths, k, v)
            paths.set_project(slug)
        self.addCleanup(back)
        store.create_spec_from_dict({
            "specification_id": "ROOM_V001", "status": "DRAFT", "mode": "CANON_EXTRACTION",
            "subject": "ROOM", "setting": {"int_ext": "INT", "location": "ROOM"},
            "panels": [{"id": "P01", "title": "ONE", "purpose": "a lamp", "required_objects": ["lamp"]}],
            "layout": {"panels": [{"id": "P01", "allocation_percent": 100}]},
            "evidence_ledger": [{"panel_id": "P01", "object": "lamp", "status": "PASS"}]})
        store.approve_spec("ROOM_V001", lambda s: [])
        self.client = TestClient(appmain.app)

    def ref(self, role):
        r = store.add_reference("a.png", picture(), role, [], [])
        return store.set_reference_status(r["id"], "APPROVED")["id"]


class TheCount(Base):
    def test_too_many_is_an_answer_not_a_refusal(self):
        """The count came from the code that refuses a take over the limit, so
        the page could never be told there were too many."""
        ids = ",".join(self.ref(f"PROP_REFERENCE — LAMP {i}") for i in range(16))
        got = self.client.get(f"/api/specs/ROOM_V001/panels/P01/attachments?refs={ids}")
        self.assertEqual(got.status_code, 200, got.text)
        self.assertEqual((got.json()["count"], got.json()["max"], got.json()["over"]), (16, 14, True))
        with self.assertRaises(generate.GenerationError):
            generate._resolve_generation_inputs("ROOM_V001", "P01", ids.split(","))


class TheCrop(Base):
    def test_it_keeps_what_to_copy(self):
        rid = self.ref("SCENE_REFERENCE — ROOM")
        got = self.client.post("/api/references/crop", json={
            "source": {"type": "reference", "id": rid}, "rect": {"x": .1, "y": .1, "w": .4, "h": .4},
            "role": "VEHICLE_GEOMETRY — CAR", "controls": "proportions, panels"})
        self.assertEqual(got.status_code, 200, got.text)
        self.assertEqual(store.get_reference(got.json()["id"])["controls"], ["proportions", "panels"])


class ThePalette(Base):
    def test_its_colors_are_kept_as_words(self):
        d = paths.BOARDS_DIR / "ROOM_V001"
        d.mkdir(parents=True, exist_ok=True)
        (d / "CAND-0001.png").write_bytes(picture())
        (d / "CAND-0001.json").write_text(json.dumps({
            "candidate_id": "CAND-0001", "specification_id": "ROOM_V001", "panel_id": "P01",
            "status": "APPROVED", "created_at": store.utcnow()}), encoding="utf-8")
        self.assertRegex(generate.derive_palette("ROOM_V001")["swatches"][0], r"^#[0-9A-F]{6}$")


class NamedFailures(Base):
    """Product rule 30: a failure names its own fix."""
    def fail(self, error):
        with mock.patch.object(generate, "_render_to", side_effect=error), \
                self.assertRaises(Exception) as got:
            generate.render_to("gemini", "x", [], "1K", "16:9", Path("x.png"))
        return got.exception

    def test_a_refused_key_is_remembered(self):
        e = self.fail(RuntimeError("400 API key not valid. Please pass a valid API key."))
        self.assertIsInstance(e, generate.KeyRefused)
        self.assertIs(generate.load_settings()["engine_tests"]["gemini"]["ok"], False)

    def test_a_refusal_and_an_empty_account_say_so(self):
        self.assertTrue(str(self.fail(RuntimeError("blocked by responsible ai"))).startswith("ENGINE REFUSED"))
        self.assertIsInstance(self.fail(RuntimeError("You exceeded your current quota")), generate.OutOfCredits)

    def test_anything_else_is_left_as_it_was(self):
        self.assertEqual(str(self.fail(RuntimeError("503"))), "503")

    def test_geminis_silent_refusal_is_named(self):
        why = types.SimpleNamespace(name="PROHIBITED_CONTENT")
        blocked = types.SimpleNamespace(prompt_feedback=types.SimpleNamespace(block_reason=why), candidates=None)
        said = str(generate._gemini_sent_nothing(blocked, []))
        self.assertIn("ENGINE REFUSED", said)
        self.assertIn("Provider said: blocked by its prohibited content filter", said)
        plain = types.SimpleNamespace(prompt_feedback=None, candidates=[
            types.SimpleNamespace(finish_reason=types.SimpleNamespace(name="STOP"))])
        self.assertIn("returned no image", str(generate._gemini_sent_nothing(plain, ["no"])))


if __name__ == "__main__":
    unittest.main()
