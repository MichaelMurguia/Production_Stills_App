"""References: supporting documents beside the screenplay.

User, 2026-10-17: "it should just be a 'references' slot with multi upload
because we never know what the 'references' will be. Yes screenplay wins."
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

from app import autofill, paths, store, story_refs, wizard  # noqa: E402

JS = (ROOT / "app/static/app.js").read_text(encoding="utf-8")
HTML = (ROOT / "app/static/index.html").read_text(encoding="utf-8")
SCRIPT = "\n".join([
    "INT. KOWALSKI CUSTOM & REPAIR — NIGHT",
    "A 1979 International grain truck on the lift, chest height.",
    "WYATT",
    "We're closed and the lift is staying up tonight.",
])
WORLD = "\n".join([
    "Tumbleweed, Hanlon County, Iowa. Population about nine hundred.",
    "The Ag-Lodge Motel has eight rooms and a sign with two dead bulbs.",
])
COLLECTION = WORLD + "\n" + SCRIPT + "\nMarva owns the café and was the school secretary."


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
        store.set_screenplay("tumbleweed.txt", SCRIPT.encode())

    def tearDown(self):
        paths.HOME = self._was["HOME"]
        paths.PROJECTS_DIR = self._was["PROJECTS_DIR"]
        paths.ACTIVE_PROJECT_FILE = self._was["ACTIVE"]
        paths.SETTINGS = self._was["SETTINGS"]
        paths.set_project(self._was["slug"])
        self._tmp.cleanup()


class TheSlotTakesAnything(_Home):
    def test_several_files_are_kept_with_their_text(self):
        story_refs.add("world.txt", WORLD.encode())
        story_refs.add("notes.md", b"# Notes\nThe fairgrounds oval closed in 2004.")
        self.assertEqual([r["name"] for r in story_refs.items()], ["world.txt", "notes.md"])

    def test_the_same_file_twice_is_refused(self):
        story_refs.add("world.txt", WORLD.encode())
        with self.assertRaises(story_refs.RefError):
            story_refs.add("copy.txt", WORLD.encode())

    def test_an_unreadable_file_is_refused_with_the_fix(self):
        with self.assertRaises(story_refs.RefError) as e:
            story_refs.add("blank.txt", b"   ")
        self.assertIn("selectable text", str(e.exception))
        with self.assertRaises(story_refs.RefError):
            story_refs.add("photo.png", b"\x89PNG")

    def test_removing_one(self):
        r = story_refs.add("world.txt", WORLD.encode())
        story_refs.remove(r["id"])
        self.assertEqual(story_refs.items(), [])


class NothingIsReadTwice(_Home):
    def test_a_collection_that_repeats_the_screenplay_brings_only_what_is_new(self):
        story_refs.add("collection.txt", COLLECTION.encode())
        text, tally = story_refs.combined()
        self.assertIn("eight rooms", text)
        self.assertIn("school secretary", text)
        self.assertNotIn("grain truck on the lift", text, "the screenplay is not repeated")
        self.assertNotIn("WYATT", text, "nor its cues")
        self.assertLess(tally[0]["new_chars"], tally[0]["chars"])

    def test_a_later_reference_does_not_repeat_an_earlier_one(self):
        story_refs.add("world.txt", WORLD.encode())
        story_refs.add("collection.txt", COLLECTION.encode())
        text, _ = story_refs.combined()
        self.assertEqual(text.count("eight rooms"), 1)


class TheScreenplayWins(_Home):
    def test_every_read_gets_them_beneath_the_screenplay(self):
        story_refs.add("world.txt", WORLD.encode())
        doc, mime = autofill._screenplay_bytes()
        text = doc.decode()
        self.assertTrue(text.startswith(SCRIPT))
        i = text.index("=== REFERENCES")
        self.assertIn("The SCREENPLAY above is authoritative", text[i:])
        self.assertIn("follow the screenplay", text[i:])
        self.assertIn("eight rooms", text[i:])

    def test_no_references_no_block(self):
        doc, _ = autofill._screenplay_bytes()
        self.assertEqual(doc.decode(), SCRIPT)

    def test_adding_one_asks_the_look_read_again(self):
        asked = []

        def draft(provider, a, b, instructions):
            asked.append(instructions)
            return ({"showcase": {}}, "fake")
        with mock.patch.object(autofill, "_draft", side_effect=draft):
            wizard.suggest_anchors("gemini")
            wizard.suggest_anchors("gemini")
            self.assertEqual(len(asked), 1)
            story_refs.add("world.txt", WORLD.encode())
            wizard.suggest_anchors("gemini")
        self.assertEqual(len(asked), 2)
        self.assertIn("eight rooms", asked[1])

    def test_casting_reads_them_too(self):
        src = (ROOT / "app/casting.py").read_text(encoding="utf-8")
        self.assertIn("refs = story_refs.block(limit=40_000)", src)


class TheApi(_Home):
    def test_upload_many_at_once(self):
        from fastapi.testclient import TestClient
        import app.main as appmain
        c = TestClient(appmain.app)
        r = c.post("/api/story-refs", files=[
            ("files", ("world.txt", WORLD.encode(), "text/plain")),
            ("files", ("pic.png", b"\x89PNG", "image/png"))])
        out = r.json()
        self.assertEqual(len(out["added"]), 1)
        self.assertEqual(len(out["refused"]), 1)
        rid = out["added"][0]["id"]
        self.assertEqual(c.delete(f"/api/story-refs/{rid}").json(), {"items": []})


class ThePage(unittest.TestCase):
    def test_the_slot_is_on_the_screenplay_page(self):
        self.assertIn('<input type="file" id="story-refs-file" multiple hidden', HTML)
        self.assertIn("USED ON THE NEXT READ", HTML)
        i = JS.index("async function renderScreenplay() {")
        j = JS.index('useTemplate("tpl-screenplay");', i)
        self.assertIn("paintStoryRefs();", JS[j:j + 80])

    def test_a_file_that_only_repeats_the_screenplay_says_so(self):
        self.assertIn('"ALREADY IN THE SCREENPLAY"', JS)


if __name__ == "__main__":
    unittest.main()
