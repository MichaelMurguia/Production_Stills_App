"""Opening one breakdown read the same three style documents about 900
times, and the Screenplay page opened every breakdown to add up one number
(found 2026-12-29: the page stood blank for five seconds)."""
import _isolated  # noqa: F401

import os
import pathlib
import shutil
import tempfile
import unittest
from unittest import mock

from app import paths, store, style_docs

APP_JS = (paths.ROOT / "app/static/app.js").read_text(encoding="utf-8")


class StyleDocuments(unittest.TestCase):
    def setUp(self):
        d = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, True)
        shutil.copytree(paths.ROOT / "docs", d / "docs")
        p = mock.patch.object(paths, "ROOT", d)
        p.start()
        self.addCleanup(p.stop)
        self.doc = d / "docs" / style_docs.CAMERA_DOC

    def test_a_document_is_read_once(self):
        style_docs.styles("cinematography")
        real, reads = pathlib.Path.read_text, []

        def counted(path, *a, **k):
            reads.append(path.name)
            return real(path, *a, **k)
        with mock.patch.object(pathlib.Path, "read_text", counted):
            for _ in range(5):
                style_docs.styles("cinematography")
                style_docs.camera_recipes()
        self.assertEqual(reads, [])

    def test_an_edit_to_it_shows_at_once(self):
        key = style_docs.camera_recipes()[0]["key"]
        lines = self.doc.read_text(encoding="utf-8").splitlines(True)
        self.doc.write_text("".join(x for x in lines if f"`{key}`" not in x),
                            encoding="utf-8")
        os.utime(self.doc, (1, 1))
        self.assertNotIn(key, [r["key"] for r in style_docs.camera_recipes()])
        for s in style_docs.styles("cinematography"):
            self.assertNotIn(key, s["recipes"])

    def test_one_caller_cannot_change_what_the_next_is_given(self):
        style_docs.camera_recipes()[0]["name"] = "changed"
        self.assertNotEqual(style_docs.camera_recipes()[0]["name"], "changed")


class Screenplay(unittest.TestCase):
    def test_the_list_carries_the_count(self):
        paths.ensure_dirs()
        store.create_spec_from_dict({"specification_id": "QUICK_V001", "panels": [],
                                     "evidence_ledger": [{"object": "a"}, {"object": "b"}]})
        self.addCleanup(lambda: store._spec_path("QUICK_V001").unlink())
        row = next(s for s in store.list_specs() if s["specification_id"] == "QUICK_V001")
        self.assertEqual(row["evidence_count"], 2)

    def test_the_page_opens_no_breakdown(self):
        page = APP_JS.split("async function renderScreenplay()")[1].split("\nfunction ")[0]
        self.assertNotIn("/api/specs/", page)


class OnAPhone(unittest.TestCase):
    """At 390px a scene had no name, a board's name was one letter wide, and
    Settings slid sideways (found 2026-12-29)."""

    def test_the_old_screens_make_room(self):
        css = (paths.ROOT / "app/static/styles.css").read_text(encoding="utf-8")
        phone = "".join(b.split("\n}\n")[0] for b in
                        css.split("@media (max-width: 760px) {")[1:])
        for rule in ("#dash-locations .loc-row .loc-slug", "#assembly-host .asm-head",
                     ".subnav { overflow-x: auto", "#settings-firstrun .role-card"):
            self.assertIn(rule, phone)

    def test_the_bar_counts_a_new_board_at_once(self):
        made = APP_JS.split("/assemble`, { method")[1].split("} catch")[0]
        self.assertIn("updateBand()", made)


if __name__ == "__main__":
    unittest.main()
