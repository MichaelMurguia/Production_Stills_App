"""Stage 05: a board is always the scene's approved pictures as they are now,
arranged how the user left them, and an export is a file of exactly that.

Four faults of the page this replaced are pinned here: deleted panels stayed
on the board, panels with takes to choose from read as having none, "kept"
showed on pictures nobody kept, and the board printed its own file number and
ran off its page.
"""
from __future__ import annotations

import _isolated  # noqa: F401 — throwaway home, no real keys

import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient
from PIL import Image

from app import assemble, insights, language_previews, main, paths, revisions, sheet, sheet_render, store
from common import stable_hash

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "app/static/app.js").read_text(encoding="utf-8")
PAGE = (ROOT / "app/static/boards.js").read_text(encoding="utf-8")
A, B, C = (180, 40, 40), (40, 160, 60), (40, 70, 190)


def row(*ids):
    return {"h": 1, "cols": [{"w": 1, "cells": [{"id": i, "h": 1}]} for i in ids]}


class Home(unittest.TestCase):
    def setUp(self):
        keep = ("HOME", "PROJECTS_DIR", "ACTIVE_PROJECT_FILE", "SETTINGS")
        was, slug = {k: getattr(paths, k) for k in keep}, paths.ACTIVE_PROJECT
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)

        def restore():
            for k, v in was.items():
                setattr(paths, k, v)
            paths.set_project(slug)
            tmp.cleanup()
        self.addCleanup(restore)
        paths.HOME = Path(tmp.name)
        paths.PROJECTS_DIR = paths.HOME / "projects"
        paths.ACTIVE_PROJECT_FILE = paths.HOME / "active_project.json"
        paths.SETTINGS = paths.HOME / "settings.json"
        paths.set_project("")
        paths.ensure_dirs()
        self.api = TestClient(main.app)
        self.spec(["P01", "P02"])
        self.take(1, "P01", color=A)
        self.take(2, "P02", color=B)

    def spec(self, panels, subject="The Barn", locked=True):
        spec = {"specification_id": "S_V001", "subject": subject, "board_type": "LOCATION",
                "setting": {"int_ext": "INT", "location": "Barn", "time_of_day": "Night"},
                "panels": [{"id": p, "title": f"Shot {p}"} for p in panels],
                "layout": {"panels": []}}
        store._atomic_write_json(paths.SPECS_DIR / "S_V001.json", spec)
        store._atomic_write_json(paths.SPEC_LOCKS, {"S_V001": {
            "hash": stable_hash(spec)}} if locked else {})

    def take(self, n, panel, status="APPROVED", size=(1920, 1080), color=A):
        d = paths.BOARDS_DIR / "S_V001"
        d.mkdir(parents=True, exist_ok=True)
        cid = f"CAND-{n:04d}"
        store._atomic_write_json(d / f"{cid}.json", {
            "candidate_id": cid, "specification_id": "S_V001", "panel_id": panel,
            "status": status, "width": size[0], "height": size[1]})
        Image.new("RGB", size, color).save(d / f"{cid}.png")
        return cid

    def board(self):
        r = self.api.get("/api/boards")
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()[0]

    def save(self, code=200, **change):
        now = self.board()
        r = self.api.put("/api/boards/S_V001", json={
            **{k: now[k] for k in ("rev", "rows", "gutter", "style", "show", "crops")}, **change})
        self.assertEqual(r.status_code, code, r.text)
        return r.json()

    def export(self, code=200, **body):
        r = self.api.post("/api/specs/S_V001/assemble", json=body)
        self.assertEqual(r.status_code, code, r.text)
        return r.json()

    def file(self, made):
        return self.api.get(f"/api/boards/S_V001/exports/{made['candidate_id']}")


class WhatIsOnIt(Home):
    """Product rule 43."""

    def test_every_approved_scene_has_one_and_reading_it_saves_nothing(self):
        def files():
            return {p: p.stat().st_mtime_ns for p in paths.HOME.rglob("*") if p.is_file()}
        self.board()                          # whatever a first request makes
        was = files()
        b = self.board()
        self.assertEqual(sorted(sheet.ids_of(b["rows"])), ["P01", "P02"])
        self.assertEqual(b["missing"], [])
        self.assertEqual({p: t for p, t in files().items() if "SH-" in p.name}, {})
        self.assertEqual(set(files()), set(was))
        self.assertFalse(list(paths.SHEETS_DIR.glob("*")))

    def test_a_deleted_panel_leaves_and_its_gap_closes(self):
        self.spec(["P01", "P02", "P03"])
        self.take(3, "P03", color=C)
        self.save(rows=[row("P01", "P02"), row("P03")])
        self.spec(["P01", "P03"])
        b = self.board()
        self.assertEqual(sheet.ids_of(b["rows"]), ["P01", "P03"])
        self.assertEqual(set(b["panels"]), {"P01", "P03"})
        self.assertEqual(sheet.rects(b["rows"])["P01"][2], 1)
        self.assertEqual(b["missing"], [])

    def test_a_panel_added_later_waits_off_an_arranged_board(self):
        self.save(rows=[row("P02", "P01")])
        self.spec(["P01", "P02", "P03"])
        b = self.board()
        self.assertEqual(sheet.ids_of(b["rows"]), ["P02", "P01"])
        self.assertEqual(b["panels"]["P03"]["state"], "none")

    def test_takes_to_choose_from_are_counted_not_missing(self):
        self.spec(["P01", "P02", "P03", "P04"])
        for n in (3, 4, 5):
            self.take(n, "P03", status="CANDIDATE", color=C)
        self.take(6, "P03", status="REJECTED")
        self.take(7, "P04", status="REJECTED")
        b = self.board()
        p3, p4 = b["panels"]["P03"], b["panels"]["P04"]
        self.assertEqual((p3["state"], p3["waiting"], p3["take"]["candidate_id"]),
                         ("pick", 3, "CAND-0005"))
        self.assertEqual((p4["state"], p4["take"]), ("none", None))
        self.assertEqual(b["missing"], ["P03", "P04"])

    def test_the_newest_approved_take_is_the_one_on_it(self):
        self.save(crops={"P01": {"x": .1, "y": .1, "w": .5, "h": .5}})
        self.take(9, "P01", color=C)
        b = self.board()
        self.assertEqual(b["panels"]["P01"]["take"]["candidate_id"], "CAND-0009")
        self.assertIn("P01", b["crops"])

    def test_kept_is_said_only_of_one_the_user_kept(self):
        self.assertFalse(any(p["kept"] for p in self.board()["panels"].values()))

    def test_the_header_counts_boards_ready_to_export(self):
        self.assertEqual(assemble.counts(), {"total": 1, "ready": 1, "exported": 0})
        self.spec(["P01", "P02", "P03"])
        self.assertEqual(assemble.counts()["ready"], 0)
        self.assertIn("`${bo.ready} of ${bo.total} ready`", APP)

    def test_an_open_breakdown_keeps_a_board_the_user_worked_on(self):
        self.spec(["P01", "P02"], locked=False)
        self.assertEqual(self.api.get("/api/boards").json(), [])
        self.spec(["P01", "P02"])
        self.save(style="paper")
        self.spec(["P01", "P02"], locked=False)
        self.assertFalse(self.board()["locked"])
        self.assertIn("not approved", self.export(422)["detail"])


class SavingAChange(Home):
    def test_a_whole_change_comes_back(self):
        crop = {"x": .1, "y": .2, "w": .5, "h": .6, "rotate": 3}
        self.save(rows=[row("P02"), row("P01")], gutter=90, style="tech", crops={"P02": crop},
                  show={"swatches": False, "panel_list": True, "materials": True})
        b = self.board()
        self.assertEqual((sheet.ids_of(b["rows"]), b["gutter"], b["style"], b["rev"]),
                         (["P02", "P01"], 90, "tech", 1))
        self.assertEqual(b["crops"], {"P02": crop})
        self.assertFalse(b["show"]["swatches"])

    def test_another_windows_change_is_not_written_over(self):
        self.save(gutter=60)
        r = self.save(409, rev=0, gutter=10)
        self.assertIn("another window", r["detail"])
        self.assertEqual(self.board()["gutter"], 60)

    def test_what_cannot_be_a_board_is_refused(self):
        for bad in ({"rows": []}, {"rows": [row("P01", "P01")]}, {"style": "neon"},
                    {"rows": "x"}, {"crops": {"P01": {"x": 2, "y": 0, "w": 1, "h": 1}}},
                    {"crops": {"P01": {"x": .1}}}):
            self.save(422, **bad)
        self.assertEqual(self.board()["rev"], 0)

    def test_a_kept_picture_can_be_let_go_again(self):
        self.assertIn('method: "PUT", json: { candidate_id: cid }', PAGE)
        self.assertIn('await api(keep(id), { method: "DELETE" })', PAGE)

    def test_arrange_for_me_crops_least_and_saves_nothing(self):
        wide = sheet.arranged(["P01", "P02", "P03", "P04"], dict.fromkeys(
            ("P01", "P02", "P03", "P04"), sheet.FIELD_W / sheet.FIELD_H))
        self.assertEqual([len(r["cols"]) for r in wide], [2, 2])
        self.assertEqual(len(sheet.ids_of(sheet.arranged([f"P{i:02d}" for i in range(40)], {}))), 40)
        r = self.api.post("/api/boards/S_V001/arrange", json={"ids": ["P01"]})
        self.assertEqual(sheet.ids_of(r.json()["rows"]), ["P01"])
        self.assertEqual(self.board()["rev"], 0)

    def test_a_board_from_before_opens_as_it_was(self):
        slot = lambda pid, x, crop=None: {"panel_id": pid, "crop": crop,  # noqa: E731
                                          "frac": {"x": x, "y": 0, "w": .5, "h": 1}}
        crop = {"x": .2, "y": .2, "w": .5, "h": .5, "rotate": 0}
        old = {"sheet_id": "SH-0001", "archetype": "BOARD", "spec_id": "S_V001", "rev": 4,
               "size": [1920, 1080], "look": {"key": "ART_BOARD", "options": {"palette_strip": False}},
               "blocks": [{"id": "b1", "frac": {"x": 0, "y": 0, "w": 1, "h": 1},
                           "slots": [slot("P02", 0, crop), slot("P01", .5)]}],
               "arrangement": {"gutter": 30, "rows": [row("P02", "P01")]}}
        store._atomic_write_json(paths.SHEETS_DIR / "SH-0001.json", old)
        b = self.board()
        self.assertEqual((sheet.ids_of(b["rows"]), b["gutter"], b["style"], b["rev"]),
                         (["P02", "P01"], 60, "paper", 4))
        self.assertEqual((list(b["crops"]), b["show"]["swatches"]), (["P02"], False))
        old["arrangement"] = None
        store._atomic_write_json(paths.SHEETS_DIR / "SH-0001.json", old)
        self.assertEqual(sheet.ids_of(self.board()["rows"]), ["P02", "P01"])
        self.save(gutter=12)
        self.assertEqual([p.name for p in paths.SHEETS_DIR.glob("*")], ["SH-0001.json"])
        self.assertEqual(self.board()["gutter"], 12)


class TheFile(Home):
    """Product rule 44."""

    def test_it_is_the_size_asked_for_and_reads_back(self):
        made = self.export(width=4096, height=2304)
        r = self.file(made)
        self.assertEqual(Image.open(io.BytesIO(r.content)).size, (4096, 2304))
        self.assertIn("The%20Barn.png", r.headers["content-disposition"].replace('"The Barn.png"', "The%20Barn.png"))
        b = self.board()
        self.assertEqual((len(b["exports"]), b["changed"]), (1, False))
        self.save(gutter=100)
        self.assertTrue(self.board()["changed"])
        self.save(gutter=b["gutter"])
        self.assertFalse(self.board()["changed"])

    def test_a_pdf_is_a_pdf(self):
        made = self.export(format="pdf")
        self.assertEqual(self.file(made).content[:4], b"%PDF")
        self.assertEqual(self.board()["exports"][0]["format"], "pdf")
        self.export(422, format="exe")

    def test_a_replaced_take_changes_the_board_since_its_export(self):
        self.export()
        self.take(8, "P02", color=C)
        self.assertTrue(self.board()["changed"])

    def test_it_can_be_deleted(self):
        made = self.export(format="pdf")
        url = f"/api/boards/S_V001/exports/{made['candidate_id']}"
        self.assertEqual(self.api.delete(url).status_code, 200)
        self.assertEqual(self.board()["exports"], [])
        self.assertFalse(list(paths.BOARDS_DIR.rglob("BOARD-*")))
        self.assertEqual(self.api.get(url).status_code, 404)
        self.assertEqual(self.api.delete("/api/boards/S_V001/exports/CAND-0001").status_code, 404)

    def test_an_export_never_holds_its_breakdown(self):
        made = self.export()
        p = paths.BOARDS_DIR / "S_V001" / f"{made['candidate_id']}.json"
        store._atomic_write_json(p, {**json.loads(p.read_text(encoding="utf-8")),
                                     "status": "APPROVED"})      # as they once were
        held = [c["candidate_id"] for c in store.approved_outputs("S_V001")]
        self.assertEqual(held, ["CAND-0001", "CAND-0002"])

    def test_it_says_what_is_missing(self):
        self.spec(["P01", "P02", "P03"])
        self.assertIn("P03", self.export(422)["detail"])
        self.assertEqual(self.api.post("/api/specs/NOPE/assemble", json={}).status_code, 404)
        self.assertEqual(self.api.post("/api/specs/S_V001/assemble",
                                       json={"width": "wide"}).status_code, 422)

    def test_a_canvas_out_of_range_is_refused(self):
        self.export(422, width=60000, height=60000)

    def test_a_full_disk_leaves_nothing_half_made(self):
        full = OSError(28, "No space left on device")
        with mock.patch.object(assemble.store, "_atomic_write_json", side_effect=full):
            self.assertEqual(self.export(422)["detail"], "The disk is full.")
        self.assertFalse(list(paths.BOARDS_DIR.rglob("BOARD-*")))

    def test_the_first_export_is_the_next_step(self):
        got = insights.next_verb({
            "screenplay": {"name": "x"}, "production_design": {"bible_saved": True},
            "breakdowns": {"locked": 1, "drafts": 0}, "panels": {"approved": 2},
            "boards": {"total": 1, "ready": 1, "exported": 0}}, [])
        self.assertEqual(got["action"], "assembly")


class TheDrawing(Home):
    SIZES = ((3840, 2160), (4096, 2304), (4500, 2400))

    def face(self, **change):
        if change:
            self.save(**change)
        return assemble.face(assemble.board("S_V001"))

    def test_no_picture_is_enlarged_at_any_size(self):
        self.take(3, "P01", size=(640, 360))
        self.save(rows=[row("P01"), row("P02")])
        b = self.face()
        for size in self.SIZES:
            s = sheet.page(size, False, 0)["scale"]
            k = sheet.sharp(b["rows"], b["gutter"], b["crops"], b["sizes"], s)
            for pid, (_x, _y, w, h) in sheet.frames(b["rows"], b["gutter"], k).items():
                seen = sheet.window(None, w / h, *b["sizes"][pid])
                self.assertLessEqual(w * s, seen["w"] * b["sizes"][pid][0] + 1, (pid, size))

    def test_the_layout_and_the_crops_are_the_same_at_every_size(self):
        self.take(1, "P01", size=(6000, 3375))
        self.take(2, "P02", size=(6000, 3375))
        b = self.face(rows=[row("P01", "P02")])
        shapes = []
        for size in self.SIZES:
            pg = sheet.page(size, False, 0)
            k = sheet.sharp(b["rows"], b["gutter"], b["crops"], b["sizes"], pg["scale"])
            shapes.append({p: tuple(round(v, 6) for v in (x - pg["pad"], y, w, h)) for p, (x, y, w, h)
                           in sheet.frames(b["rows"], b["gutter"], k, pg["x"]).items()})
        self.assertEqual(shapes[0], shapes[1])
        self.assertEqual(shapes[0], shapes[2])

    def test_each_picture_is_drawn_where_the_layout_says(self):
        b = self.face(rows=[row("P02", "P01")])
        img = sheet_render.draw(b, (3840, 2160))
        k = sheet.sharp(b["rows"], b["gutter"], b["crops"], b["sizes"], 1)
        for pid, color in (("P01", A), ("P02", B)):
            x, y, w, h = sheet.frames(b["rows"], b["gutter"], k)[pid]
            self.assertEqual(img.getpixel((round(x + w / 2), round(y + h / 2))), color)

    def test_a_crop_shows_that_part(self):
        im = Image.new("RGB", (2000, 1000), A)
        im.paste(B, (1000, 0, 2000, 1000))
        im.save(paths.BOARDS_DIR / "S_V001" / "CAND-0001.png")
        got = sheet_render._picture(paths.BOARDS_DIR / "S_V001" / "CAND-0001.png",
                                    {"x": .6, "y": .2, "w": .3, "h": .6, "rotate": 6}, 200, 200)
        self.assertEqual({got.getpixel(p) for p in ((2, 2), (100, 100), (197, 197))}, {B})

    def test_nothing_runs_off_the_page(self):
        """Long words, every extra and every style: the margins stay empty."""
        self.spec(["P01", "P02"], subject="A Very Long Scene Name That Goes On " * 6)
        with mock.patch.object(store, "project_name", return_value="PRODUCTION " * 20), \
                mock.patch.object(assemble.looks, "swatches", return_value=[
                    {"name": "A colour with a very long name " * 3, "hex": "#aa3311"}] * 6):
            for style in sheet.STYLES:
                b = self.face(style=style)
                b["names"] = dict.fromkeys(b["names"], "Unbreakable" * 20)
                img = sheet_render.draw(b, (1920, 1080))
                edge = (img.width - 20, 0, img.width, img.height)
                grid = {sheet_render.INK[style]["bg"], sheet_render.INK[style].get("grid")}
                colors = {"#%02x%02x%02x" % c for _n, c in img.crop(edge).getcolors(1000)}
                self.assertLessEqual(colors, grid, style)

    def test_only_its_own_words_are_on_it(self):
        b = self.face()
        self.assertEqual((b["title"], b["heading"]), ("The Barn", "INT. BARN – NIGHT"))
        self.assertNotIn("S_V001", json.dumps(b, default=str).replace(str(paths.HOME).replace("\\", "\\\\"), "")
                         .split('"files"')[0])
        for key in ("sheet_id", "id", "mode", "spec_id"):
            self.assertNotIn(key, b)

    def test_paper_shows_swatches_and_dark_does_not(self):
        with mock.patch.object(assemble.looks, "swatches",
                               return_value=[{"name": "Rust", "hex": "#aa3311"}]):
            self.assertEqual(sheet_render.draw(self.face(style="dark"), (1920, 1080)).size, (1920, 1080))
            img = sheet_render.draw(self.face(style="paper"), (3840, 2160))
        self.assertEqual(img.size, (3840, 2160 + sheet.BAND_H))
        self.assertEqual(img.getpixel((200, 2080)), (0xaa, 0x33, 0x11))

    def test_it_is_set_in_the_apps_own_type(self):
        """A machine without the font must fail here, not draw other type."""
        self.assertEqual(sheet_render._font(50).getname()[0].split()[0], "Archivo")
        thin, bold = (sheet_render._font(80, w).getlength("BOARD") for w in (400, 700))
        self.assertNotEqual(thin, bold)

    def test_names_in_capitals_are_said_normally(self):
        from app import looks
        self.assertEqual([looks._said(x) for x in ("BLACKENED ALLOY", "Cold white", "GRM blue", None)],
                         ["Blackened alloy", "Cold white", "GRM blue", ""])


class AcrossRevisions(Home):
    def test_a_revised_panel_offers_its_old_take_until_it_is_kept(self):
        store.revise_spec("S_V001", ["P02"])
        store.approve_spec("S_V001_R2", lambda s: [])
        b = self.board()
        self.assertEqual((b["id"], b["spec_id"]), ("S_V001", "S_V001_R2"))
        self.assertEqual((b["panels"]["P01"]["state"], b["panels"]["P02"]["state"]), ("ok", "old"))
        self.assertIn("P02", self.export(422)["detail"])
        revisions.set_keep("S_V001", "P02", "CAND-0002")
        b = self.board()
        self.assertEqual({p: x["kept"] for p, x in b["panels"].items()}, {"P01": False, "P02": True})
        made = self.export()
        self.assertEqual((made["base_id"], made["specification_id"]), ("S_V001", "S_V001_R2"))
        self.assertTrue(made["provenance"]["P02"]["kept"])


class TwoProductionsOneName(Home):
    def test_a_world_drawn_in_one_is_not_busy_in_the_other(self):
        busy = []
        store.save_wizard_analysis({"design_worlds": [{"name": "Belters"}]})
        item = language_previews._items("language")[0]

        def draw(*a, **k):
            busy.append(language_previews.state(item, "language")["rendering"])
            with paths.pinned("other"):
                busy.append(language_previews.state(item, "language")["rendering"])
            raise language_previews.PreviewError("stop")
        b = {"kind": "bible", "prompt": "p", "refs": [], "key": "k"}
        with mock.patch.object(language_previews, "basis", return_value=b), \
                mock.patch.object(language_previews, "engine", return_value="mock"), \
                mock.patch.object(language_previews.generate, "lookdev_render", draw), \
                self.assertRaises(language_previews.PreviewError):
            language_previews.render("Belters")
        self.assertEqual(busy, [True, False])


class ThePage(unittest.TestCase):
    def test_the_old_screens_are_gone(self):
        html = (ROOT / "app/static/index.html").read_text(encoding="utf-8")
        for was in ("slot-map", "/api/sheets", "renderArrangeRoom", "tpl-assembly", "TOO_SMALL"):
            self.assertNotIn(was, APP + PAGE + html, was)
        self.assertEqual((APP + PAGE).count("async function renderAssembly("), 1)

    def test_the_lookbook_is_still_gone(self):
        html = (ROOT / "app/static/index.html").read_text(encoding="utf-8")
        self.assertNotIn('data-view="lookbook"', html)
        self.assertNotIn("renderLookbook", APP)
        self.assertNotIn("breakdown sheet", (APP + PAGE + html).lower())

    def test_its_files_are_stamped_with_the_version(self):
        with TestClient(main.app) as c:
            html = c.get("/").text
        self.assertIn('src="/boards.js?v=', html)
        self.assertIn('href="/boards.css?v=', html)

    def test_the_header_counts_an_export_at_once(self):
        made = PAGE.split("/assemble`, { method")[1].split("} catch")[0]
        self.assertIn("updateBand()", made)

    def test_a_crop_is_not_called_saved_before_it_is(self):
        self.assertIn('Promise.resolve(bo.saving).then(() => bo.bad || toast("Crop saved"))', PAGE)


if __name__ == "__main__":
    unittest.main()
