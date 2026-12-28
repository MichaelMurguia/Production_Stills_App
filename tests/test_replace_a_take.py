"""A take's picture replaced by the user's own (2026-12-28, rule 20): the take
keeps its place, the picture it had is kept, and swapping loses neither."""
from __future__ import annotations

import _isolated  # noqa: F401 — throwaway home, no real keys

import io
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PIL import Image  # noqa: E402

from app import generate, paths  # noqa: E402
from test_panels_page import Panels as _Panels  # noqa: E402


def picture(color=(10, 200, 30), size=(50, 20), fmt="PNG", **kw) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, fmt, **kw)
    return buf.getvalue()


class ReplaceATake(_Panels):
    def setUp(self):
        super().setUp()
        self.cid = self.generate(note="bigger rocket")["candidate_id"]
        self.at = f"/api/specs/HANGAR/candidates/{self.cid}"
        self.png = paths.BOARDS_DIR / "HANGAR" / f"{self.cid}.png"
        self.first = self.png.read_bytes()

    def upload(self, content, status=200, q=""):
        r = self.client.post(f"{self.at}/replace{q}",
                             files={"file": ("mine.png", content, "image/png")})
        self.assertEqual(r.status_code, status, r.text)
        return r.json()

    def swap(self, status=200):
        r = self.client.post(f"{self.at}/previous-picture")
        self.assertEqual(r.status_code, status, r.text)
        return r.json()

    def rec(self):
        rows = self.client.get("/api/specs/HANGAR/candidates").json()
        self.assertEqual(len(rows), 1, "no take was added")
        return rows[0]

    def test_the_upload_takes_the_place_and_nothing_old_is_said_of_it(self):
        mine = picture()
        self.upload(mine)
        r = self.rec()
        self.assertEqual(self.png.read_bytes(), mine, "a PNG is kept as it is")
        self.assertEqual((r["candidate_id"], r["status"], r["width"], r["height"],
                          r["uploaded"], r["panel_id"]),
                         (self.cid, "CANDIDATE", 50, 20, "mine.png", "P01"))
        self.assertEqual((r["prompt"], r["references"]), ("", []))
        self.assertNotIn("asked_for", r)

    def test_swapping_back_and_forth_loses_neither(self):
        mine, second = picture(), picture((200, 0, 0))
        self.swap(422)
        self.upload(mine)
        self.upload(second)
        seen = {self.rec()["pixels"]}
        self.swap()
        self.assertEqual(self.png.read_bytes(), mine)
        seen.add(self.rec()["pixels"])
        self.swap()
        self.assertEqual(self.png.read_bytes(), second)
        seen.add(self.rec()["pixels"])
        self.assertEqual(len(seen), 3, "each has its own address")
        kept = {p.read_bytes() for p in (self.png.parent / "replaced").glob("*.png")}
        self.assertEqual(kept, {self.first, mine})

    def test_the_first_picture_comes_back_with_how_it_was_made(self):
        before = self.rec()
        self.upload(picture())
        self.swap()
        after = self.rec()
        self.assertEqual(self.png.read_bytes(), self.first)
        for k in ("prompt", "asked_for", "model", "width", "created_at"):
            self.assertEqual(after[k], before[k])

    def test_an_approved_take_is_refused_until_the_user_says_so(self):
        self.set_status(self.cid, "APPROVED")
        self.assertIn("approved", self.upload(picture(), 422)["detail"])
        self.assertEqual(self.png.read_bytes(), self.first)
        self.upload(b"not a picture", 422, "?withdraw=true")
        self.assertEqual(self.rec()["status"], "APPROVED", "a bad file costs nothing")
        self.upload(picture(), q="?withdraw=true")
        self.assertEqual(self.rec()["status"], "CANDIDATE")
        self.set_status(self.cid, "APPROVED")
        self.swap(422)

    def test_a_rejected_take_goes_back_to_review_and_its_note_stays(self):
        self.set_status(self.cid, "REJECTED", "too dark")
        self.upload(picture())
        self.assertEqual(self.rec()["status"], "CANDIDATE")
        self.assertIn("too dark", [n["reason"] for n in self.notes()])

    def test_a_photo_is_turned_upright_and_kept_as_png(self):
        exif = Image.Exif()
        exif[0x0112] = 6
        self.upload(picture(fmt="JPEG", exif=exif))
        with Image.open(self.png) as im:
            self.assertEqual((im.format, im.size), ("PNG", (20, 50)))
        self.assertEqual(self.rec()["width"], 20)

    def test_not_while_it_is_being_edited(self):
        with generate.reading_take(self.cid):
            self.assertIn("being edited", self.upload(picture(), 422)["detail"])
        self.upload(picture())

    def test_no_page_is_shown_the_old_picture(self):
        for size in ("full", "md"):
            a = self.client.get(f"{self.at}/image?size={size}")
            self.assertEqual(a.headers["cache-control"], "no-cache")
            same = {"If-None-Match": a.headers["etag"]}
            self.assertEqual(self.client.get(f"{self.at}/image?size={size}", headers=same).status_code, 304)
            self.upload(picture((1, 2, len(size))))
            b = self.client.get(f"{self.at}/image?size={size}", headers=same)
            self.assertEqual(b.status_code, 200)
            self.assertNotEqual(a.content, b.content)

    def test_deleting_the_take_deletes_what_it_had(self):
        self.upload(picture())
        self.set_status(self.cid, "REJECTED")
        self.assertEqual(self.client.delete(self.at).status_code, 200)
        self.assertEqual(list((self.png.parent / "replaced").iterdir()), [])


del _Panels

if __name__ == "__main__":
    unittest.main()
