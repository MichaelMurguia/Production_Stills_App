"""The Panels page (built 2026-12-28 from the design bundle; rule 28).

Notes: what the user types under "What should change?" is kept before the
render starts, reaches every new take whichever prompt the panel uses, and
survives a failed render, an undo and a deleted take."""
from __future__ import annotations

import _isolated  # noqa: F401 — throwaway home, no real keys

import re
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PIL import Image  # noqa: E402

from app import bible, generate, paths, store  # noqa: E402
from test_saved_work_is_protected import Home, sheet  # noqa: E402

HEAD = "DIRECTOR'S CORRECTIONS — PRIMARY RULES"
TAIL = "The DIRECTOR'S CORRECTIONS above are binding"


class Panels(Home):
    def setUp(self):
        super().setUp()
        self.put(sheet(status="APPROVED"), locked=True)
        bible.save_document("# Bible\n\n## RENDERING LANGUAGE\n\nPainted.\n")
        self.sent = []
        p = mock.patch.object(generate, "render_to", side_effect=self.paint)
        p.start()
        self.addCleanup(p.stop)

    def paint(self, provider, prompt, refs, size, aspect, out, **kw):
        self.sent.append(prompt)
        out.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (32, 18), (90, 60, 30)).save(out)
        return ""

    def generate(self, status=200, **body):
        r = self.client.post("/api/specs/HANGAR/panels/P01/generate",
                             json={"provider": "gemini", **body})
        self.assertEqual(r.status_code, status, r.text)
        return r.json()

    def set_status(self, cid, status, reason=""):
        r = self.client.post(f"/api/specs/HANGAR/candidates/{cid}/status",
                             json={"status": status, "reason": reason})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def notes(self):
        return self.client.get("/api/specs/HANGAR/carried-feedback").json()["items"]


class NotesReachTheNextTake(Panels):
    def test_on_a_take_that_was_not_rejected(self):
        first = self.generate()
        take = self.generate(note="bigger rocket", from_candidate=first["candidate_id"])
        self.assertEqual(self.sent[-1].count("- bigger rocket"), 2, "head and tail")
        self.assertEqual(take["asked_for"], "bigger rocket")
        self.assertNotIn("asked_for", first)
        n = self.notes()[0]
        self.assertRegex(n["source"], r"^NOTE-\d{4}$")
        self.generate()
        self.assertIn("- bigger rocket", self.sent[-1], "every new take follows it")

    def test_the_page_can_read_what_was_really_sent(self):
        """Rule 28: whether the words are in it is read from the prompt."""
        said = lambda job: self.client.get(f"/api/takes/sent/{job}").json()
        self.assertEqual(said("j0"), {"prompt": ""})
        self.generate(note="bigger rocket", job="j1")
        got = said("j1")
        self.assertEqual((got["prompt"], got["said"], got["follows"]),
                         (self.sent[-1], True, []))
        self.generate(note="more\n dust", job="j2")
        self.assertEqual((said("j2")["said"], said("j2")["follows"]),
                         (True, ["bigger rocket"]))
        self.generate(job="j3")
        self.assertFalse(said("j3")["said"], "nothing was asked")
        self.assertEqual(len(said("j3")["follows"]), 2)
        generate.keep_sent("j4", "A car.", "bigger rocket", ["more dust"])
        self.assertEqual((said("j4")["said"], said("j4")["follows"]), (False, []))
        for i in range(80):
            generate.keep_sent(f"k{i}", "x", "", [])
        self.assertLessEqual(len(generate._SENT), 50)

    def test_the_prompt_never_says_a_kept_take_was_rejected(self):
        self.generate(note="bigger rocket")
        self.assertNotIn("were rejected", self.sent[-1])

    def test_on_a_rejected_take_it_becomes_the_reason(self):
        first = self.generate()["candidate_id"]
        self.set_status(first, "REJECTED")
        self.generate(note="less smoke", from_candidate=first)
        self.assertEqual(generate.get_candidate("HANGAR", first)["status_reason"],
                         "less smoke")
        self.assertEqual([n["source"] for n in self.notes()], [first])

    def test_a_second_note_on_it_does_not_replace_the_first(self):
        first = self.generate()["candidate_id"]
        self.set_status(first, "REJECTED", "less smoke")
        self.generate(note="more light", from_candidate=first)
        self.assertEqual({n["reason"] for n in self.notes()}, {"less smoke", "more light"})

    def test_through_the_panels_own_prompt(self):
        """A saved prompt is used in place of the automatic one, so a note
        typed after saving it did nothing."""
        self.client.post("/api/specs/HANGAR/panels/P01/prompt",
                         json={"prompt": "MY OWN WORDS " * 20})
        take = self.generate(note="bigger rocket")
        self.assertIn("MY OWN WORDS", self.sent[-1])
        self.assertEqual(self.sent[-1].count("- bigger rocket"), 2)
        self.assertEqual(take["render_prompt"], self.sent[-1])
        self.assertEqual(take["prompt_override_scope"], "panel")
        shown = self.client.get("/api/specs/HANGAR/panels/P01/prompt").json()
        self.assertEqual(shown["prompt"], self.sent[-1], "the page shows what is sent")

    def test_through_a_prompt_used_once(self):
        self.generate(render_prompt="JUST THIS ONCE", note="bigger rocket")
        self.assertEqual(self.sent[-1].count("- bigger rocket"), 2)
        self.generate(render_prompt="JUST THIS ONCE")
        self.assertEqual(self.sent[-1], "JUST THIS ONCE", "a test renders as written")

    def test_a_failed_render_keeps_it_once(self):
        with mock.patch.object(generate, "render_to", side_effect=RuntimeError("cut")):
            self.generate(502, note="bigger rocket")
            self.generate(502, note="bigger rocket")
        self.generate(422, note="more light", image_size="9K")
        self.assertEqual(sorted(n["reason"] for n in self.notes()),
                         ["bigger rocket", "more light"])

    def test_an_unknown_panel_keeps_nothing(self):
        r = self.client.post("/api/specs/HANGAR/panels/P99/generate", json={"note": "x"})
        self.assertEqual(r.status_code, 404)
        self.assertEqual(self.notes(), [])


class SavedPromptBlocks(unittest.TestCase):
    def test_old_notes_are_swapped_for_the_ones_in_force(self):
        old = "\n".join(["TITLE", "", HEAD + ". Earlier takes were rejected:",
                         "- old one", "", "PANEL PURPOSE", "a brief", "",
                         TAIL + " and override:", "- old one"])
        out = generate.refresh_notes(old, ["new\n\none", "second"])
        self.assertNotIn("old one", out)
        self.assertEqual(out.count("- new one\n- second"), 2)
        self.assertLess(out.index(HEAD), out.index("PANEL PURPOSE"))
        self.assertEqual(generate.refresh_notes(out, ["new one", "second"]), out)

    def test_a_stopped_note_leaves_the_prompt(self):
        with_notes = generate.refresh_notes("A\nB", ["one"])
        out = generate.refresh_notes(with_notes, [])
        self.assertNotIn("one", out)
        self.assertEqual(out.strip(), "A\nB")

    def test_what_the_compiler_writes_is_what_is_found(self):
        lines = generate._notes_head(["a"]) + ["BODY"] + generate._notes_tail(["a"])
        self.assertEqual(generate.refresh_notes("\n".join(lines), []), "BODY")


class NotesStayTheUsers(Panels):
    def test_saying_a_stopped_note_again_turns_it_back_on(self):
        self.generate(note="bigger rocket")
        nid = self.notes()[0]["source"]
        self.client.post(f"/api/specs/HANGAR/candidates/{nid}/feedback-retire",
                         json={"retired": True})
        self.generate()
        self.assertNotIn("bigger rocket", self.sent[-1])
        self.generate(note="Bigger rocket")
        self.assertIn("- bigger rocket", self.sent[-1])
        self.assertEqual([(n["source"], n["retired"]) for n in self.notes()], [(nid, False)])

    def test_edit_and_delete_work_on_a_note_with_no_take(self):
        self.generate(note="bigger rocket")
        nid = self.notes()[0]["source"]
        url = f"/api/specs/HANGAR/candidates/{nid}/"
        self.client.post(url + "feedback-edit", json={"reason": "smaller rocket"})
        self.assertEqual(self.notes()[0]["reason"], "smaller rocket")
        self.client.post(url + "feedback-delete")
        self.assertEqual(self.notes(), [])

    def test_undo_keeps_the_note_and_the_next_rejection_gets_its_own(self):
        first = self.generate()["candidate_id"]
        self.set_status(first, "REJECTED", "less smoke")
        back = self.set_status(first, "CANDIDATE")
        self.assertNotIn("status_reason", back)
        self.generate()
        self.assertIn("- less smoke", self.sent[-1])
        self.set_status(first, "REJECTED", "more light")
        got = self.notes()
        self.assertEqual({n["reason"] for n in got}, {"less smoke", "more light"})
        self.assertEqual(len({n["source"] for n in got}), 2,
                         "one id each, or editing one would edit the other")

    def test_the_newest_note_leads_whatever_its_id(self):
        self.put(sheet(status="APPROVED"), locked=True)
        self.take("HANGAR", "CAND-0009", status="REJECTED", status_reason="older",
                  created_at="2026-01-01T00:00:00+00:00")
        generate.archive_feedback("HANGAR", "P01", "newest", "CAND-0001",
                                  noted_at="2026-03-01T00:00:00+00:00")
        generate.archive_feedback("HANGAR", "P01", "middle", "NOTE-0001",
                                  noted_at="2026-02-01T00:00:00+00:00")
        want = ["newest", "middle", "older"]
        self.assertEqual(generate.rejection_feedback("HANGAR", "P01"), want)
        self.assertEqual([n["reason"] for n in self.notes()], want)

    def test_deleting_an_old_take_does_not_make_its_note_the_newest(self):
        self.take("HANGAR", "CAND-0001", status="REJECTED", status_reason="old",
                  created_at="2026-01-01T00:00:00+00:00")
        self.take("HANGAR", "CAND-0002", status="REJECTED", status_reason="new",
                  created_at="2026-02-01T00:00:00+00:00")
        generate.delete_candidate("HANGAR", "CAND-0001")
        self.assertEqual(generate.rejection_feedback("HANGAR", "P01"), ["new", "old"])

    def test_a_note_on_an_older_revision_says_where_its_take_is(self):
        """Edit, stop and delete look in one revision's folder. Without this
        a note from revision 1 could not be changed from revision 2."""
        self.take("HANGAR", "CAND-0001", status="REJECTED", status_reason="old")
        items = generate.carried_feedback("HANGAR_R2")
        self.assertEqual(items[0]["spec_id"], "HANGAR")


class WhatWasAsked(Panels):
    def test_an_edit_remembers_the_words_and_the_take(self):
        import io
        store._atomic_write_json(paths.SETTINGS, {"debug_tools": True, "debug_mock": True})
        first = self.generate()["candidate_id"]
        src = (paths.BOARDS_DIR / "HANGAR" / f"{first}.png")
        before = src.read_bytes()
        m = Image.new("RGBA", (32, 18), (0, 0, 0, 255))
        for x in range(8):
            for y in range(8):
                m.putpixel((x, y), (0, 0, 0, 0))
        buf = io.BytesIO()
        m.save(buf, "PNG")
        with mock.patch.object(generate, "mock_enabled", return_value=True):
            r = self.client.post(
                f"/api/specs/HANGAR/candidates/{first}/repair?provider=mock&job=e1",
                files={"mask": ("m.png", buf.getvalue(), "image/png")},
                data={"instruction": "a red stripe"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual((r.json()["asked_for"], r.json()["repaired_from"]),
                         ("a red stripe", first))
        self.assertTrue(self.client.get("/api/takes/sent/e1").json()["said"])
        self.assertEqual(src.read_bytes(), before, "the original is untouched")
        out = Image.open(paths.BOARDS_DIR / "HANGAR" / f"{r.json()['candidate_id']}.png")
        self.assertEqual(out.convert("RGB").getpixel((31, 17)), (90, 60, 30))


if __name__ == "__main__":
    unittest.main()
