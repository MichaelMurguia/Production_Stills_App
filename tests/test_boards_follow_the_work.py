"""A board and the work under it say the same thing.

Found 2026-12-29 by walking takes, breakdowns and boards against each other:
a replaced picture showed on a board that was not made of it, a panel added
after arranging was left off without a word, "Assembled" blocked boards that
were different, and Back stayed on an opened board.
"""
from __future__ import annotations

import _isolated  # noqa: F401 — throwaway home, no real keys

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient
from PIL import Image

from app import assemble, insights, language_previews, main, paths, sheet, store
from common import stable_hash

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "app/static/app.js").read_text(encoding="utf-8")
ROWS = [{"h": 1, "cols": [{"w": 0.5, "cells": [{"id": "P1", "h": 1}]},
                          {"w": 0.5, "cells": [{"id": "P2", "h": 1}]}]}]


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
        self.spec(["P1", "P2"])
        self.take(1, "P1")
        self.take(2, "P2")

    def spec(self, panels, subject="THE BARN", locked=True):
        spec = {"specification_id": "S_V001", "subject": subject,
                "board_type": "LOCATION",
                "setting": {"int_ext": "INT", "location": "BARN"},
                "panels": [{"id": p, "title": p} for p in panels],
                "layout": {"panels": []}}
        store._atomic_write_json(paths.SPECS_DIR / "S_V001.json", spec)
        store._atomic_write_json(paths.SPEC_LOCKS, {"S_V001": {
            "hash": stable_hash(spec)}} if locked else {})

    def take(self, n, panel, status="APPROVED", pixels=None):
        d = paths.BOARDS_DIR / "S_V001"
        d.mkdir(parents=True, exist_ok=True)
        cid = f"CAND-{n:04d}"
        store._atomic_write_json(d / f"{cid}.json", {
            "candidate_id": cid, "specification_id": "S_V001",
            "panel_id": panel, "status": status, "width": 3840,
            "height": 2160, **({"pixels": pixels} if pixels else {})})
        if not (d / f"{cid}.png").exists():
            Image.new("RGB", (3840, 2160), (90, 60, 40)).save(d / f"{cid}.png")
        return cid

    def arrange(self, rows=ROWS, **more):
        sid = sheet.arrange_board("S_V001")["sheet_id"]
        sheet.set_arrangement(sid, {"rows": rows, **more})
        return sid

    def map(self, **q):
        r = self.api.get("/api/specs/S_V001/slot-map", params=q)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def assemble(self, code=200, **body):
        r = self.api.post("/api/specs/S_V001/assemble", json=body)
        self.assertEqual(r.status_code, code, r.text)
        return r.json()


class ArrangedBoards(Home):
    def test_a_panel_added_later_waits_on_the_bench(self):
        sid = self.arrange()
        self.assertEqual(self.map()["benched"], [])
        self.spec(["P1", "P2", "P3"])
        self.take(3, "P3")
        self.take(4, "PALETTE")
        self.assertEqual(self.map()["benched"], ["P3", "PALETTE"])
        room = self.api.get(f"/api/sheets/{sid}").json()
        self.assertEqual(room["arrangement"]["bench"], ["P3", "PALETTE"])
        rows = [*ROWS, {"h": 1, "cols": [{"w": 1, "cells": [{"id": "P3", "h": 1}]}]}]
        r = self.api.put(f"/api/sheets/{sid}/arrangement",
                         json={"rows": rows, "bench": ["PALETTE"]})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn("P3", {s["panel_id"] for s in self.map()["slots"]})

    def test_a_removed_panel_leaves_the_bench_so_the_room_can_save(self):
        self.spec(["P1", "P2", "P3"])
        sid = self.arrange(bench=["P3"])
        self.spec(["P1", "P2"])
        room = self.api.get(f"/api/sheets/{sid}").json()["arrangement"]
        r = self.api.put(f"/api/sheets/{sid}/arrangement", json=room)
        self.assertEqual(r.status_code, 200, r.text)

    def test_the_newest_approved_take_is_used_when_the_placed_one_is_not(self):
        self.arrange()
        self.take(1, "P1", "CANDIDATE")
        self.take(3, "P1")
        sm = self.map()
        self.assertTrue(sm["ready"])
        used = {s["panel_id"]: s["candidate_id"] for s in sm["slots"]}
        self.assertEqual(used, {"P1": "CAND-0003", "P2": "CAND-0002"})
        self.assertEqual(self.assemble()["panels_used"], used)

    def test_a_placed_take_that_is_still_approved_stays(self):
        self.arrange()
        self.take(3, "P1")
        self.assertIn("CAND-0001", [s["candidate_id"] for s in self.map()["slots"]])

    def test_the_title_follows_the_breakdown(self):
        sid = self.arrange()
        self.spec(["P1", "P2"], subject="THE MILL")
        seen = []
        real = assemble.sheet_render.render_sheet

        def look(view, *a, **k):
            seen.append(view["masthead"]["title"])
            return real(view, *a, **k)
        with mock.patch.object(assemble.sheet_render, "render_sheet", look):
            self.assemble()
        self.assertEqual(seen, ["THE MILL"])
        saved = sheet.set_arrangement(sid, {"rows": ROWS})
        self.assertEqual(saved["masthead"]["title"], "THE MILL")


class WhatIsAlreadyAssembled(Home):
    def test_a_packed_board(self):
        self.assertIsNone(self.map()["assembled_as"])
        made = self.assemble()["candidate_id"]
        self.assertEqual(self.map()["assembled_as"], made)
        self.assertIsNone(self.map(width=4096, height=2304)["assembled_as"])
        self.take(1, "P1", pixels=1)
        self.assertIsNone(self.map()["assembled_as"], "another picture")

    def test_an_arranged_board(self):
        sid = self.arrange()
        made = self.assemble()["candidate_id"]
        self.assertEqual(self.map()["assembled_as"], made)
        with self.subTest("frames resized"):
            wide = json.loads(json.dumps(ROWS))
            wide[0]["cols"][0]["w"] = 0.7
            sheet.set_arrangement(sid, {"rows": wide})
            self.assertIsNone(self.map()["assembled_as"])
            sheet.set_arrangement(sid, {"rows": ROWS})
            self.assertEqual(self.map()["assembled_as"], made)
        with self.subTest("crop"):
            slot = sheet.get_sheet(sid)["blocks"][0]
            sheet.set_slot(sid, slot["block_id"], "S1",
                           {"crop": {"x": .2, "y": .2, "w": .5, "h": .5, "rotate": 0}})
            self.assertIsNone(self.map()["assembled_as"])
            sheet.set_slot(sid, slot["block_id"], "S1",
                           {"crop": {"x": 0, "y": 0, "w": 1, "h": 1, "rotate": 0}})
        with self.subTest("style"):
            self.api.put(f"/api/sheets/{sid}/look", json={"key": "ART_BOARD"})
            self.assertIsNone(self.map()["assembled_as"])

    def test_a_board_from_before_prints_compares_by_takes(self):
        made = self.assemble()["candidate_id"]
        p = paths.BOARDS_DIR / "S_V001" / f"{made}.json"
        old = {k: v for k, v in json.loads(p.read_text(encoding="utf-8")).items()
               if k not in ("fingerprint", "takes")}
        store._atomic_write_json(p, old)
        self.assertEqual(self.map()["assembled_as"], made)
        self.take(1, "P1", pixels=1)
        [b] = self.api.get("/api/specs/S_V001/boards").json()
        self.assertEqual(b["changed"], [])

    def test_a_board_names_the_takes_that_changed_or_went(self):
        self.arrange()
        self.assemble()
        boards = lambda: self.api.get("/api/specs/S_V001/boards").json()[0]["changed"]  # noqa: E731
        self.assertEqual(boards(), [])
        self.take(1, "P1", "CANDIDATE", pixels=1)
        self.assertEqual(boards(), ["P1"])
        (paths.BOARDS_DIR / "S_V001" / "CAND-0002.json").unlink()
        self.assertEqual(sorted(boards()), ["P1", "P2"])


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


class TheNextStep(unittest.TestCase):
    def test_assembling_the_first_board_opens_boards(self):
        got = insights.next_verb({
            "screenplay": {"name": "x"}, "production_design": {"bible_saved": True},
            "breakdowns": {"locked": 1, "drafts": 0}, "panels": {"approved": 2},
            "boards": {"assembled": 0}}, [])
        self.assertEqual(got["action"], "assembly")


def fn(name: str) -> str:
    m = re.search(rf"^(?:async )?function {name}\(.*?^\}}", JS, re.S | re.M)
    return m[0]


# Enough of a page for the boards screen: every selector is one element.
PAGE = """
const store = {}, els = {}, hist = [], said = [];
const el = k => els[k] ||= { innerHTML: "", value: "", style: {}, dataset: {},
  classList: { add() {}, remove() {}, toggle() {} }, append() {}, insertAdjacentHTML() {},
  addEventListener() {}, closest() { return el("closest"); } };
const $ = s => el(s), $$ = () => [];
const document = { createElement: () => ({ ...el("made"), dataset: {}, style: {}, append() {} }) };
let at = -1;
const location = { search: "", get pathname() { return hist[at]; } };
const history = { pushState(a, b, p) { hist.length = ++at; hist[at] = p; },
                  replaceState(a, b, p) { hist[at] = p; } };
const uiGet = (k, d) => store[k] || d, uiSet = (k, v) => { store[k] = v; };
const esc = String, enc = encodeURIComponent, revOf = () => 1;
const useTemplate = () => {}, stageEmpty = () => "EMPTY", bindStageEmpty = () => {};
const _pdRoute = null, pdRouteFrom = () => null;
let _routePanel = "", _routedPath = "", activeView = "assembly";
const baseOf = id => id, openLightbox = () => {};
let screen = "";
async function renderAssemblyFor(id) { screen = "bench " + id; }
const SPECS = [{ specification_id: "A_V001", locked: true, subject: "A" },
               { specification_id: "B_V001", locked: false, subject: "B" },
               { specification_id: "C_V001", locked: false, subject: "C" }];
const BOARDS = { A_V001: ["BOARD-0001"], B_V001: ["BOARD-0002"], C_V001: [] };
const api = async p => p === "/api/specs" ? SPECS : BOARDS[p.split("/")[3]].map(id => ({
  candidate_id: id, status: "CANDIDATE", width: 10, height: 5, rects: { P1: [0, 0, 1, 1] },
  panels_used: { P1: "CAND-0001" }, changed: globalThis.CHANGED || [] }));
const seen = () => {
  if (screen) return screen;
  return store.drilledBoard ? "board " + store.drilledBoard : "grid";
};
const show = async () => { screen = ""; syncUrl(false); _routedPath = location.pathname;
                           await renderAssembly(); _routedPath = location.pathname; };
const showView = show;
const visit = async p => { history.pushState(null, "", p); applyRoute(p); await show(); };
const back = async () => { at--; if (location.pathname === _routedPath) return;
                           applyRoute(location.pathname); await show(); };
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class TheBoardsScreen(unittest.TestCase):
    def run_js(self, body: str):
        tables = re.search(r"^const VIEW_PATH = .*?^const PATH_VIEW = .*?;\n", JS, re.S | re.M)[0]
        code = (PAGE + tables + "\n".join(map(fn, (
            "applyRoute", "currentPath", "syncUrl", "renderAssembly")))
            + "\n(async () => {" + body + "})().catch(e => { console.error(e); process.exit(1); });")
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "t.js"
            f.write_text(code, encoding="utf-8")
            r = subprocess.run(["node", str(f)], capture_output=True, text=True,
                               encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_a_link_opens_what_it_names(self):
        got = self.run_js("""const out = [];
          for (const p of ["/boards", "/boards/A_V001", "/boards/A_V001/arrange", "/boards/A_V001/BOARD-0001"]) {
            await visit(p); out.push([seen(), location.pathname]); }
          console.log(JSON.stringify(out));""")
        self.assertEqual(got, [
            ["grid", "/boards"], ["bench A_V001", "/boards/A_V001"],
            ["bench A_V001", "/boards/A_V001/arrange"],
            ["board BOARD-0001", "/boards/A_V001/BOARD-0001"]])

    def test_back_leaves_an_opened_board(self):
        got = self.run_js("""
          await visit("/status"); await visit("/boards");
          await visit("/boards/A_V001/BOARD-0001");
          const n = hist.length, opened = seen(); await back();
          console.log(JSON.stringify([n, opened, seen(), location.pathname]));""")
        self.assertEqual(got, [3, "board BOARD-0001", "grid", "/boards"])

    def test_a_board_that_is_gone_drops_out_of_the_address(self):
        got = self.run_js("""await visit("/boards/A_V001/BOARD-0099");
          console.log(JSON.stringify([seen(), location.pathname]));""")
        self.assertEqual(got, ["bench A_V001", "/boards/A_V001"])

    def test_an_unlocked_breakdown_with_boards_is_listed(self):
        picker = self.run_js("""await visit("/boards");
          console.log(JSON.stringify(els["#asm-spec"].innerHTML));""")
        self.assertIn('value="A_V001"', picker)
        self.assertIn('value="B_V001"', picker)
        self.assertNotIn('value="C_V001"', picker, "unlocked, and no board")

    def test_a_changed_take_shows_the_boards_own_picture(self):
        shown = """await visit("/boards/A_V001/BOARD-0001");
          console.log(JSON.stringify(els["[data-f=board-host]"].innerHTML));"""
        self.assertIn("/candidates/CAND-0001/image", self.run_js(shown))
        now = self.run_js('globalThis.CHANGED = ["P1"];' + shown)
        self.assertNotIn("CAND-0001", now)
        self.assertIn("/candidates/BOARD-0001/image?size=md", now)
        self.assertIn("P1 changed since this board was made", now)

    def test_a_change_made_during_a_save_is_saved_after_it(self):
        room = re.search(r"  let committing = false.*?(?=\n  /\* -+ claim arrows)", JS, re.S)[0]
        got = self.run_js("""
          const sent = [], root = { childElementCount: 1 }, boardEl = { isConnected: true };
          const sheetId = "SH-1", drag = null, clone = o => JSON.parse(JSON.stringify(o));
          const paint = () => {}, toast = () => {}, onClose = () => {};
          const gutIn = {}, gutVal = {};
          let sh, ready, gutter = 36, arr = { rows: [], bench: [] }, free;
          const label = () => els[".lb-saved"]?.textContent;
          { const api = (p, o) => o ? new Promise(r => { sent.push(o.json.gutter);
              free = () => r({ arrangement: { rows: [], bench: [], gutter: o.json.gutter } }); })
              : Promise.resolve({ ready: true });
          """ + room + """
          const turn = () => new Promise(r => setTimeout(r, 5));
          gutter = 72; commit(); gutter = 120; commit();
          free(); await turn(); const during = label(); free(); await turn();
          console.log(JSON.stringify([sent, during, label()])); }""")
        self.assertEqual(got, [[72, 120], "SAVING…", "EVERY CHANGE SAVED"])


if __name__ == "__main__":
    unittest.main()
