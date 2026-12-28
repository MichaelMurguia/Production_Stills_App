"""The script by page and scene, and the scenes a breakdown covers."""
import _isolated  # noqa: F401

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from app import autofill, insights, main, paths, scenes, store

DRAFT = """INT. SHACK - NIGHT

Charlie turns the coupling over in the lamplight.

                    CHARLIE
          It still turns the wrong way round.

EXT. MEADOW - DUSK

A drone holds still above the tall grass.

INT. SHACK - NIGHT

John loads the rifle by the cold stove.

                    JOHN (CONT'D)
          Go out the back.

CUT TO:

I/E. TRUCK - CONTINUOUS

The engine coughs black smoke.
"""


def sheet(sid, quotes=(), **more):
    return {"specification_id": sid, "subject": sid, "board_type": "SCENE",
            "mode": "CANON_EXTRACTION", "status": "DRAFT", "revision": 1,
            "panels": [{"id": "P01", "title": "t", "purpose": "p",
                        "required_objects": ["o"]}],
            "evidence_ledger": [
                {"object_id": f"OBJ-{n}", "panel_id": "P01", "object": "o",
                 "evidence_class": "SCRIPT_EXPLICIT", "source": "s",
                 "quote": q, "status": "PASS"}
                for n, q in enumerate(quotes)], **more}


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

    def write(self, text):
        store.set_screenplay("draft.txt", text.encode("utf-8"))

    def heads(self):
        return {(s["heading"], n): s for n, s in
                enumerate(scenes.script()["scenes"])}


class TheScriptByScene(Base):
    def test_every_heading_is_its_own_scene(self):
        self.write(DRAFT)
        d = self.api.get("/api/screenplay/scenes").json()
        self.assertEqual([s["heading"] for s in d["scenes"]],
                         ["INT. SHACK - NIGHT", "EXT. MEADOW - DUSK",
                          "INT. SHACK - NIGHT", "I/E. TRUCK - CONTINUOUS"])
        self.assertEqual([s["speakers"] for s in d["scenes"]],
                         [["CHARLIE"], [], ["JOHN"], []])
        self.assertEqual([s["time"] for s in d["scenes"]],
                         ["NIGHT", "DUSK", "NIGHT", "CONTINUOUS"])
        self.assertFalse(d["paged"], "a text file has no pages of its own")

    def test_the_line_is_the_one_the_draft_is_read_from(self):
        """Two scenes, one heading: each is drafted from its own text."""
        self.write(DRAFT)
        a, _, b, _ = scenes.script()["scenes"]
        one = insights.scene_anchor_at(a["line"], a["heading"])["text"]
        two = insights.scene_anchor_at(b["line"], b["heading"])["text"]
        self.assertIn("coupling", one)
        self.assertNotIn("rifle", one)
        self.assertIn("rifle", two)
        self.assertNotIn("coupling", two)

    def test_every_walk_of_the_scenes_agrees(self):
        self.write(DRAFT)
        want = [s["line"] for s in scenes.script()["scenes"]]
        self.assertEqual(sorted(x["line"] for g in insights.locations()["locations"]
                                for x in g["scene_list"]), want)
        self.assertEqual(len(insights.screenplay_digest()["scenes"]), len(want))

    def test_lines_know_what_they_are(self):
        self.write(DRAFT)
        got = {ln["text"]: ln["kind"] for p in scenes.script()["pages"]
               for ln in p["lines"]}
        self.assertEqual(got["INT. SHACK - NIGHT"], "heading")
        self.assertEqual(got["CHARLIE"], "cue")
        self.assertEqual(got["It still turns the wrong way round."], "dialogue")
        self.assertEqual(got["CUT TO:"], "transition")
        self.assertEqual(got["The engine coughs black smoke."], "action")

    def test_a_name_run_into_its_line_is_read_apart(self):
        """The Beltminers PDF: "JOHNHow bad?"."""
        self.write("INT. SHACK NIGHT\nJOHNHow bad is it?\nJohn sits.\n"
                   "CHARLIE(CONT’D)You know it is.\nCHARLIEIt’s fine.\n"
                   "SALT flats beyond the door.\nJOHN...they said no.\n"
                   "JOHNI know.\nSALYou would.\nSALThen go.\n")
        rows = [(x["kind"], x["text"])
                for x in scenes.script()["pages"][0]["lines"]]
        for pair in (("cue", "JOHN"), ("dialogue", "How bad is it?"),
                     ("cue", "CHARLIE (CONT’D)"), ("dialogue", "You know it is."),
                     ("dialogue", "It’s fine."), ("dialogue", "I know."),
                     ("action", "SALT flats beyond the door."),
                     ("action", "John sits.")):
            self.assertIn(pair, rows)
        self.assertEqual(scenes.script()["scenes"][0]["speakers"],
                         ["JOHN", "CHARLIE", "SAL"])

    def test_the_page_is_the_number_printed_on_it(self):
        """The file's first page is often the title page."""
        body = ["THE TITLE\n"] + [f"{n}.\nINT. ROOM {n} - DAY\nHe waits.\n"
                                  for n in range(1, 6)]
        self.write("".join(body))
        offs, at = [], 0
        for b in body:
            offs.append(at)
            at += len(b)
        with mock.patch.object(store, "page_offsets", lambda: offs):
            d = scenes.script()
        self.assertTrue(d["paged"])
        self.assertEqual([s["page"] for s in d["scenes"]], [1, 2, 3, 4, 5])
        self.assertEqual([p["n"] for p in d["pages"]], [1, 2, 3, 4, 5])

    def test_no_script_is_said_plainly(self):
        self.assertFalse(self.api.get("/api/screenplay/scenes").json()["available"])


class WhichScenesABreakdownCovers(Base):
    def lines(self, sid):
        return [x["line"] for x in scenes.links().get(sid, [])]

    def test_an_older_breakdown_is_found_by_its_own_quotes(self):
        self.write(DRAFT)
        store.create_spec_from_dict(sheet("A", [
            "A drone holds still above the tall grass.",
            "John loads the rifle by the cold stove."]))
        s = scenes.script()["scenes"]
        self.assertEqual(self.lines("A"), [s[1]["line"], s[2]["line"]])
        self.assertEqual([x["spec_id"] for x in scenes.script()["scenes"]],
                         [None, "A", "A", None])

    def test_a_quote_in_two_places_proves_nothing(self):
        self.write(DRAFT.replace("A drone holds still above the tall grass.",
                                 "John loads the rifle by the cold stove."))
        store.create_spec_from_dict(
            sheet("A", ["John loads the rifle by the cold stove."]))
        self.assertEqual(self.lines("A"), [])

    def test_a_subject_study_belongs_to_no_scene(self):
        self.write(DRAFT)
        store.create_spec_from_dict(
            {**sheet("K", ["A drone holds still above the tall grass."]),
             "board_type": "ASSET"})
        self.assertEqual(self.lines("K"), [])

    def test_the_sheet_is_never_touched(self):
        """An approval records the sheet its picture came from."""
        self.write(DRAFT)
        store.create_spec_from_dict(
            sheet("A", ["A drone holds still above the tall grass."]))
        store.approve_spec("A", lambda s: [])
        before = store.spec_version(store.get_spec("A"))
        raw = (paths.SPECS_DIR / "A.json").read_bytes()
        self.assertTrue(self.lines("A"))
        self.assertEqual(store.spec_version(store.get_spec("A")), before)
        self.assertEqual((paths.SPECS_DIR / "A.json").read_bytes(), raw)

    def test_drafting_from_a_scene_links_it(self):
        self.write(DRAFT)
        b = scenes.script()["scenes"][2]
        with mock.patch.object(autofill, "_draft", lambda *a: (
                sheet("x", ["John loads the rifle by the cold stove."]), "m")):
            autofill.autofill_spec("NEW_V001", b["heading"],
                                   "CANON_EXTRACTION", "gemini", "SCENE",
                                   scene_line=b["line"],
                                   scene_heading=b["heading"])
        self.assertEqual(self.lines("NEW_V001"), [b["line"]])

    def test_deleting_a_breakdown_removes_its_link(self):
        self.write(DRAFT)
        store.create_spec_from_dict(
            sheet("A", ["A drone holds still above the tall grass."]))
        self.assertTrue(self.lines("A"))
        store.delete_spec("A")
        self.assertNotIn("A", json.loads(paths.SCENE_LINKS.read_text("utf-8")))

    def test_a_new_draft_is_matched_by_heading_and_order(self):
        self.write(DRAFT)
        store.create_spec_from_dict(sheet("SECOND", [
            "John loads the rifle by the cold stove."]))
        store.create_spec_from_dict(sheet("GONE", [
            "A drone holds still above the tall grass."]))
        self.assertTrue(self.lines("SECOND") and self.lines("GONE"))
        self.write("EXT. ROAD - DAY\n\nDust.\n\n" + DRAFT.replace(
            "EXT. MEADOW - DUSK\n\nA drone holds still above the tall grass.\n\n",
            "").replace("loads the rifle", "sits"))
        s = scenes.script()["scenes"]
        self.assertEqual([x["heading"] for x in s],
                         ["EXT. ROAD - DAY", "INT. SHACK - NIGHT",
                          "INT. SHACK - NIGHT", "I/E. TRUCK - CONTINUOUS"])
        self.assertEqual(self.lines("SECOND"), [s[2]["line"]])
        self.assertEqual(self.lines("GONE"), [])
        self.assertIsNotNone(store.get_spec("GONE"), "the breakdown stays")


if __name__ == "__main__":
    unittest.main()
