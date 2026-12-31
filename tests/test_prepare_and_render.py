"""Scene Breakdowns and Panels as two sides of one panel (rule 31): the bar
they share, the way from one to the other, and what a draft is offered.

These run app/static/breakdown.js itself in node, with the page stubbed out."""
import _isolated  # noqa: F401  (first: throwaway home, no shell API keys)

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHEET = (ROOT / "app/static/breakdown.js").read_text(encoding="utf-8")
PANELS = (ROOT / "app/static/panels.js").read_text(encoding="utf-8")
APP = (ROOT / "app/static/app.js").read_text(encoding="utf-8")

STUBS = """
const addEventListener = () => {}, tabProduction = "p", boardRoomSel = {}, takesUnderway = {}, _modals = [];
let _modalBacking = 0, activeView = "specs", panelRoom = null, drafting = null, memory = {}, went = [], html = "", served = [];
const uiGet = (k, d) => memory[k] ?? d, uiSet = (k, v) => { memory[k] = v; }, persistRoomSel = () => {};
const esc = s => String(s ?? ""), revOf = s => s.revision || 1, showView = v => { went.push(v); };
const bar = { hidden: true, style: {} }, $ = q => q === "#scene-bar" ? bar : null, $$ = () => [];
const drawOver = (el, h) => { html = h; }, getComputedStyle = () => ({}), api = async () => served;
"""
SCENE = """
barScenes = [{ specification_id: "S1", subject: "Hangar", locked: true },
             { specification_id: "S2", subject: "Shack", locked: false }];
const spec = { subject: "Hangar", panels: [{ id: "P01" }, { id: "P02" }, { id: "P03" }] };
const take = (panel_id, status) => ({ panel_id, status, candidate_id: panel_id + status });
const sheet = (more = {}) => ({ id: "S1", locked: true, spec, slots: {}, frozen: new Set(), carried: new Set(),
  takes: [take("P01", "APPROVED"), take("P02", "CANDIDATE")], ...more });
const draw = () => { drawBar(); return html.replace(/<svg.*?<\/svg>/g, "").replace(/\s+/g, " "); };
"""


def run(body):
    code = f"{STUBS}{SHEET}{SCENE}\n(async () => {{{body}}})().then(x => console.log(JSON.stringify(x)));"
    got = subprocess.run(["node", "-"], input=code, capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert got.returncode == 0, got.stderr[:1500]
    return json.loads(got.stdout)


node = unittest.skipUnless(shutil.which("node"), "node not installed")


@node
class TheBar(unittest.TestCase):
    def test_both_pages_show_the_same_scene_and_count(self):
        got = run("""memory.openSpec = "S1"; openSheetNow = sheet(); const a = draw();
          activeView = "boards"; panelRoom = sheet(); openSheetNow = null; return [a, draw()];""")
        for side in got:
            self.assertIn('value="S1" selected', side)
            self.assertIn("1 of 3 approved", side)
            self.assertIn("Add panel", side)
        self.assertIn("Shack, draft", got[0])
        self.assertNotIn("Shack", got[1], "a draft has nothing to render")

    def test_a_draft_says_why_before_it_is_pressed(self):
        got = run("""memory.openSpec = "S2"; openSheetNow = sheet({ id: "S2", locked: false }); return draw();""")
        self.assertRegex(got, r'data-bar="render"[^>]*aria-disabled="true"')
        self.assertIn("Approve the breakdown first", got)
        self.assertIn(">Approve breakdown</button>", got)
        self.assertNotIn("approved</span>", got)

    def test_with_no_scene_open_render_still_works(self):
        got = run("return draw();")
        self.assertIn("Choose a scene", got)
        self.assertIn("or pick one in the script below", got)
        self.assertNotIn("aria-disabled", got)
        self.assertNotIn("Add panel", got)

    def test_with_no_breakdown_there_is_no_picker(self):
        self.assertNotIn("<select", run("barScenes = []; return draw();"))

    def test_it_is_only_on_the_two_pages(self):
        self.assertEqual(run("""const out = []; for (const v of ["specs", "boards", "assembly", "settings"]) {
            activeView = v; drawBar(); out.push(bar.hidden); } return out;"""), [False, False, True, True])


@node
class TheWayBetween(unittest.TestCase):
    def test_what_it_is_called(self):
        got = run("""const b = sheet({ frozen: new Set(["P01"]) }), held = sheet({ takes: [], carried: new Set(["P03"]) });
          return [roadWord(b, "P01"), roadWord(b, "P02"), roadWord(b, "P03"), roadWord(held, "P03"),
            roadWord(sheet({ locked: false }), "P01")];""")
        self.assertEqual(got, ["Go to Renders", "Go to Renders", "Render this panel", "Open in Render panels", None])

    def test_render_opens_on_that_panel_of_that_scene(self):
        got = run("""await toRender("S1", "P02");
          return [went, memory.boardSpec, memory.openSpec, boardRoomSel.S1.panel, markOf("S1")];""")
        self.assertEqual(got, [["boards"], "S1", "S1", "P02", "P02"])

    def test_it_waits_until_the_window_has_closed(self):
        got = run("""_modals.push(1); const p = toRender("S1", "P02"); await new Promise(r => setTimeout(r, 30));
          const early = went.length; _modals.pop(); await p; return [early, went.length];""")
        self.assertEqual(got, [0, 1])

    def test_palette_and_materials_mark_no_card(self):
        self.assertEqual(run("""markPanel("S1", "P02"); markPanel("S1", ""); return [markOf("S1"), boardRoomSel.S1.panel];"""),
                         ["", "P02"])

    def test_a_take_finished_meanwhile_reaches_its_card(self):
        got = run("""let drawn = 0; drawSheet = () => { drawn++; }; served = [take("P03", "CANDIDATE")];
          openSheetNow = sheet(); await refreshTakes("S1"); await refreshTakes("S9");
          return [drawn, openSheetNow.takes.length, roadWord(openSheetNow, "P03")];""")
        self.assertEqual(got, [1, 1, "Go to Renders"])


class SaveAndRender(unittest.TestCase):
    def test_it_goes_only_after_the_save_landed(self):
        save = SHEET[SHEET.index("const save = async then => {"):]
        # The first catch is the retry of a save somebody else beat.
        done, failed = save[:save.index("finally")].rsplit("catch (err)", 1)
        self.assertLess(done.index("await putSheet"), done.index("then?.()"))
        self.assertNotIn("quit();\n      then", failed)

    def test_the_panels_page_says_render(self):
        """Scene images are generated; panels are rendered."""
        shown = re.sub(r"(?m)^\s*//.*$|/\*.*?\*/", "", PANELS, flags=re.S)
        self.assertEqual(re.findall(r"[>`\"][^<`\"\n]*\b(?:G|g)enerat(?:e|ing) (?!d)[^<`\"\n]*", shown), [])

    def test_the_panels_do_not_wait_for_the_script(self):
        body = APP[APP.index("async function renderSpecs"):]
        self.assertLess(body.index("openSpecEditor(want"), body.index("api(\"/api/screenplay/scenes\")"))
