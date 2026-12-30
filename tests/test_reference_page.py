"""The Reference page (2026-12-30): one thing is all its pictures, what shots
match is one setting for them, and what the page says is what a take gets.
It enforces rule 45."""
import _isolated  # noqa: F401

import io
import unittest
from pathlib import Path

from PIL import Image

from app import generate, main, reference_page, store
from test_design_page import Base

ROOT = Path(__file__).resolve().parent.parent
CAR, CAST_JOHN = "thing:GT40", "cast:JOHN"


def pic(shade: int = 0) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (60, 40), (shade, 90, 40)).save(out, "PNG")
    return out.getvalue()


class Page(Base):
    def setUp(self):
        super().setUp()
        self.made()
        self.n = 0

    def add(self, **how):
        self.n += 1
        r = self.api.post("/api/references", files={"file": (f"p{self.n}.png", pic(self.n), "image/png")}, data=how)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["id"]

    def post(self, path, **json):
        return self.api.post(f"/api/references/{path}", json=json)

    def page(self):
        return self.api.get("/api/references/page").json()

    def thing(self, key):
        return next((t for t in self.page()["things"] if t["key"] == key), None)

    def ids(self, key):
        return [p["id"] for p in self.thing(key)["pictures"]]

    def says(self, rid):
        r = store.get_reference(rid)
        return "\n".join(generate._reference_role_lines([r]))


class Adding(Page):
    def test_what_it_shows_files_it(self):
        a = self.add(name="GT40", kind="thing")
        b = self.add(thing=CAR)
        c = self.add(thing=CAST_JOHN)
        self.assertEqual(sorted(self.ids(CAR)), sorted([a, b]))
        self.assertIn(c, store.get_subject(self.sid)["ref_ids"], "his cast card has it")
        self.assertEqual({store.get_reference(i)["status"] for i in (a, b, c)}, {"APPROVED"})

    def test_an_unsorted_picture_is_never_used(self):
        a = self.add()
        row = next(d for d in self.page()["decide"] if d["id"] == a)
        self.assertEqual(row["why"], "unsorted")
        self.assertNotEqual(self.post(f"{a}/status", status="APPROVED").status_code, 200)
        self.assertNotEqual(store.get_reference(a)["status"], "APPROVED")
        self.post(f"{a}/move", thing=CAST_JOHN)
        self.assertEqual(store.get_reference(a)["status"], "APPROVED")
        self.post(f"{a}/move", back=True)
        self.assertEqual(store.role_head(store.get_reference(a)["role"]), "UNSORTED")

    def test_a_file_that_is_no_picture_is_refused(self):
        r = self.api.post("/api/references", files={"file": ("a.heic", b"nope", "image/heic")}, data={})
        self.assertEqual(r.status_code, 422)
        self.assertEqual(store.list_references(), [])

    def test_a_new_name_needs_a_name(self):
        r = self.api.post("/api/references", files={"file": ("a.png", pic(), "image/png")}, data={"name": "x"})
        self.assertEqual(r.status_code, 422)
        self.assertEqual(store.list_references(), [])


class WhatShotsMatch(Page):
    def test_one_setting_for_all_and_the_next_one_added(self):
        a, b = self.add(name="GT40", kind="thing"), self.add(thing=CAR)
        self.assertEqual(self.post("match", thing=CAR, on=["Shape"]).status_code, 200)
        c = self.add(thing=CAR)
        self.assertEqual(self.thing(CAR)["match"]["on"], ["Shape"])
        for i in (a, b, c):
            self.assertEqual(store.get_reference(i)["controls"], ["Shape"])
            self.assertIn("Match its shape", self.says(i))

    def test_back_at_the_start_the_prompt_reads_as_before(self):
        a = self.add(name="GT40", kind="thing")
        before, start = self.says(a), self.thing(CAR)["match"]["on"]
        self.post("match", thing=CAR, on=["Color"])
        self.assertNotEqual(self.says(a), before)
        self.post("match", thing=CAR, on=start)
        self.assertEqual(self.says(a), before)

    def test_the_last_one_stays_on(self):
        self.add(name="GT40", kind="thing")
        self.assertEqual(self.post("match", thing=CAR, on=[]).status_code, 422)


class TheLook(Page):
    LOOK = "look:CINEMATOGRAPHY_STYLE"

    def test_the_ones_chosen_are_the_ones_sent(self):
        a, b, c = (self.add(thing=self.LOOK) for _ in range(3))
        sent = lambda: [r["id"] for r in store.auto_style_references([])]      # noqa: E731
        was = sent()
        self.assertEqual(len(was), store.STYLE_ATTACH_CAP)
        out = next(i for i in (a, b, c) if i not in was)
        got = self.post(f"{out}/main").json()
        self.assertTrue(got["instead_of"])
        self.assertEqual(sent()[0], out)
        self.assertEqual({p["id"] for p in self.thing(self.LOOK)["pictures"] if p["sent"]}, set(sent()))
        self.post("sent", ids=got["was"])
        self.assertEqual(sent(), was)


class MovingAndChoosing(Page):
    def test_a_move_and_its_undo(self):
        a, b, c = (self.add(thing=CAST_JOHN) for _ in range(3))
        before = store.get_subject(self.sid)["ref_ids"]
        self.add(name="GT40", kind="thing")
        self.post(f"{b}/move", thing=CAR)
        self.assertNotIn(b, store.get_subject(self.sid)["ref_ids"])
        self.assertIn(b, self.ids(CAR))
        self.post(f"{b}/move", back=True)
        self.assertEqual(store.get_subject(self.sid)["ref_ids"], before, "in the same place")

    def test_the_main_picture_is_the_cast_cards_too(self):
        a, b = self.add(thing=CAST_JOHN), self.add(thing=CAST_JOHN)
        self.post(f"{b}/main")
        self.assertEqual(self.ids(CAST_JOHN)[0], b)
        self.assertEqual(store.get_subject(self.sid)["ref_ids"][0], b)

    def test_the_same_picture_twice_asks_once(self):
        a = self.add(name="GT40", kind="thing")
        self.n -= 1
        b = self.add(thing=CAR)
        row = next(d for d in self.page()["decide"] if d["why"] == "twice")
        self.assertEqual((row["id"], row["other"]), (b, a))
        self.post("keep-both", a=a, b=b)
        self.assertEqual(self.page()["decide"], [])

    def test_something_with_only_pictures_joins_the_cast(self):
        a = self.add(name="GT40", kind="thing")
        self.assertEqual(self.thing(CAR)["subject"], "")
        self.post("cast", thing=CAR)
        self.assertEqual(store.get_subject(self.thing(CAR)["subject"])["ref_ids"], [a])

    def test_a_removed_one_comes_back_where_it_was(self):
        a = self.add(thing=CAST_JOHN)
        self.post(f"{a}/status", status="REJECTED")
        self.assertEqual([r["id"] for r in self.page()["removed"]], [a])
        self.post(f"{a}/use")
        self.assertEqual(self.ids(CAST_JOHN), [a])


class BeforeTheScriptIsRead(Page):
    def setUp(self):
        super().setUp()
        store.save_wizard_analysis({})

    def early(self, name):
        i = self.add(name=name, kind="cast")
        self.assertTrue(store.get_reference(i).get("early"))
        return i

    def test_a_first_name_joins_the_only_one_it_can_be(self):
        a = self.early("Mark")
        subj = store.add_subject("MARK PAYNE", "CHARACTER", "", [], "")
        self.assertEqual(reference_page.meet(subj, ["MARK PAYNE", "SAL CRAFT"])["ref_ids"], [a])

    def test_a_first_name_two_people_share_is_left_alone(self):
        self.early("Mark")
        subj = store.add_subject("MARK PAYNE", "CHARACTER", "", [], "")
        self.assertFalse(reference_page.meet(subj, ["MARK PAYNE", "MARK TWO"]).get("ref_ids"))


class TheRolesAgree(unittest.TestCase):
    def test_the_page_and_the_server_know_the_same_roles(self):
        import re
        js = (ROOT / "app/static/app.js").read_text(encoding="utf-8")
        mine = re.findall(r'"([A-Z_]+)"', re.search(r"const ROLE_HEADS = \[(.*?)\]", js, re.S)[1])
        self.assertEqual(sorted(mine), sorted(store.ROLE_FAMILY_HEADS))

    def test_a_location_is_not_a_cast_card(self):
        """Its pictures go with a scene, never with who is in the shot."""
        self.assertEqual(store.SUBJECT_KINDS, {"CHARACTER", "VEHICLE", "PROP"})


if __name__ == "__main__":
    unittest.main()
