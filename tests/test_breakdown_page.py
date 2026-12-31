"""One open breakdown: what each save sends, and what is refused.

These run app/static/breakdown.js itself in node, with the page around it
stubbed out."""
import _isolated  # noqa: F401
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHEET = (ROOT / "app/static/breakdown.js").read_text(encoding="utf-8")
APP = (ROOT / "app/static/app.js").read_text(encoding="utf-8")

STUBS = """
const addEventListener = () => {}, tabProduction = "p", boardRoomSel = {}, takesUnderway = {};
let ticks = {}, confirmAnswer = true;
const uiGet = (k, d) => ticks[k] || d, uiSet = (k, v) => { ticks[k] = v; };
const askConfirm = async () => confirmAnswer;
const wizACache = () => null, esc = s => String(s ?? "");
"""
SPEC = {
    "specification_id": "S1", "status": "DRAFT", "subject": "Shack", "mode": "CANON_EXTRACTION",
    "board_type": "SCENE", "scene": "A shack.", "render_intent": "quiet",
    "setting": {"location": "SHACK"}, "canon_budget": {"weak_inference_max": 1},
    "layout": {"canvas": "16:9", "panels": [{"id": "P01", "allocation_percent": 60},
                                           {"id": "P02", "allocation_percent": 40}]},
    "panels": [{"id": "P01", "title": "One", "required_objects": ["lamp"]},
               {"id": "P02", "title": "Two", "required_objects": []}],
    "evidence_ledger": [
        {"object_id": "OBJ-001", "panel_id": "P01", "object": "lamp", "source": "x",
         "evidence_class": "SCRIPT_EXPLICIT", "status": "PASS"},
        {"object_id": "OBJ-007", "panel_id": "P02", "object": "door", "source": "y",
         "evidence_class": "SCRIPT_EXPLICIT", "status": "PASS"}],
}
SHEET_OBJ = """
const sheet = (more = {}) => ({ id: "S1", key: "p/S1", version: "v1", locked: false, settled: false,
  spec: JSON.parse(JSON.stringify(SPEC)), takes: [], usedIds: [], frozen: new Set(),
  carried: new Set(), bible: { exists: false }, ...more });
const draftOf = (b, pid) => ({ panel: copyOf(panelsOf(b).find(p => p.id === pid)),
  share: shareOf(b, pid), rows: rowsFor(b.spec, pid).map((row, from) => ({ row: copyOf(row), from })) });
"""


def run(body, stubs=""):
    """What `body` (an async function's body) returns, as JSON."""
    code = (STUBS + stubs + SHEET + f"\nconst SPEC = {json.dumps(SPEC)};" + SHEET_OBJ
            + "\n(async () => {" + body + "})().then(x => console.log(JSON.stringify(x)));")
    got = subprocess.run(["node", "-"], input=code, capture_output=True, text=True,
                         encoding="utf-8")
    assert got.returncode == 0, got.stderr[:900]
    return json.loads(got.stdout)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class APanelIsSavedAlone(unittest.TestCase):
    def test_only_that_panel_its_share_and_its_evidence_change(self):
        out = run("""
          const b = sheet(), d = draftOf(b, "P01");
          d.panel.title = "New"; d.share = "55"; d.rows[0].row.source = "page 4";
          d.rows.push({ from: -1, row: { panel_id: "P01", object: "rope" } });
          return withPanel(b, d);""")
        self.assertEqual(out["panels"][0]["title"], "New")
        self.assertEqual(out["panels"][1], SPEC["panels"][1])
        self.assertEqual([p["allocation_percent"] for p in out["layout"]["panels"]], [55, 40])
        self.assertEqual([(r["object_id"], r["source"] if "source" in r else None)
                          for r in out["evidence_ledger"]],
                         [("OBJ-001", "page 4"), ("OBJ-007", "y"), ("OBJ-008", None)])
        for same in ("scene", "setting", "render_intent", "subject", "canon_budget"):
            self.assertEqual(out[same], SPEC[same])

    def test_unsaved_scene_details_do_not_ride_along(self):
        out = run("""const b = sheet(); editField(b, "scene", "Typed, not saved.");
          return [withPanel(b, draftOf(b, "P01")).scene, withSceneFields(b).scene];""")
        self.assertEqual(out, ["A shack.", "Typed, not saved."])

    def test_shares_are_left_alone_once_a_take_is_approved(self):
        out = run("""const b = sheet({ settled: true }), d = draftOf(b, "P02"); d.share = "9";
          return withPanel(b, d).layout;""")
        self.assertEqual(out, SPEC["layout"])

    def test_deleting_takes_its_evidence_and_share_with_it(self):
        out = run('return withoutPanel(sheet(), "P01");')
        self.assertEqual([p["id"] for p in out["panels"]], ["P02"])
        self.assertEqual([r["object_id"] for r in out["evidence_ledger"]], ["OBJ-007"])
        self.assertEqual([p["id"] for p in out["layout"]["panels"]], ["P02"])

    def test_a_number_that_still_has_takes_is_not_reused(self):
        """The new panel would open wearing the old one's pictures."""
        self.assertEqual(run('return nextPanelId(sheet({ usedIds: ["P03"] }));'), "P04")


@unittest.skipUnless(shutil.which("node"), "node not installed")
class SavesAreRefusedNotMerged(unittest.TestCase):
    API = """
      let sent = [];
      const api = async (url, o) => { sent.push(url);
        o.onHeaders(new Map([["X-Sheet-Version", "v" + (sent.length + 1)]])); return o.json; };
    """

    def test_each_save_names_the_version_it_was_made_from(self):
        got = run("""const b = sheet();
          await Promise.all([putSheet(b, () => b.spec), putSheet(b, () => b.spec)]);
          return sent;""", self.API)
        self.assertEqual(got, ["/api/specs/S1?base=v1", "/api/specs/S1?base=v2"])

    def test_a_refused_save_keeps_what_was_typed(self):
        got = run("""const b = sheet(); editField(b, "scene", "Mine");
          let why = ""; try { await saveScene(b); } catch (e) { why = e.message; }
          return [why, fieldNow(b, "scene")];""",
                  "const api = async () => { throw new Error('409'); };")
        self.assertEqual(got, ["409", "Mine"])

    def test_a_field_changed_elsewhere_since_shows_both(self):
        got = run("""const b = sheet(); editField(b, "scene", "Mine");
          b.spec.scene = "Theirs";
          return [await saveScene(b), sent.length, fieldNow(b, "scene"), shown[0][0].mine, shown[0][0].theirs];""",
                  self.API + "let shown = []; const askWhich = async rows => { shown.push(rows); return null; };")
        self.assertEqual(got, [False, 0, "Mine", "Mine", "Theirs"])

    def test_the_one_chosen_is_the_one_saved(self):
        for pick, want in (("mine", "Mine"), ("theirs", "Theirs")):
            got = run("""const b = sheet(); editField(b, "scene", "Mine");
              b.spec.scene = "Theirs"; await saveScene(b); return b.spec.scene;""",
                      self.API + "const askWhich = async rows => Object.fromEntries(rows.map(r => [r.name, %s]));" % json.dumps(pick))
            self.assertEqual(got, want)

    def test_typing_it_back_is_not_an_edit(self):
        self.assertEqual(run("""const b = sheet(); editField(b, "scene", "x");
          editField(b, "scene", "A shack."); return Object.keys(sceneEdits);"""), [])


@unittest.skipUnless(shutil.which("node"), "node not installed")
class ALockIsNotAFreeze(unittest.TestCase):
    """The server's half is in test_lock_is_not_freeze.py."""

    def test_a_locked_sheet_with_nothing_approved_is_editable(self):
        got = run("""const b = sheet({ locked: true }); editField(b, "scene", "New");
          return [withSceneFields(b).scene, isFrozen(b, "P01")];""")
        self.assertEqual(got, ["New", False])

    def test_an_approved_take_settles_the_scene_and_its_own_panel_only(self):
        got = run("""const b = sheet({ settled: true, frozen: new Set(["P01"]) });
          editField(b, "scene", "New");
          return [withSceneFields(b).scene, isFrozen(b, "p01"), isFrozen(b, "P02")];""")
        self.assertEqual(got, ["A shack.", True, False])

    def test_a_frozen_or_carried_panel_has_no_save_and_no_delete(self):
        self.assertIn("ro = fixed || held", SHEET)
        self.assertIn('${ro ? "" : `<button type="button" class="pn-btn" data-f="save">Save</button>`}', SHEET)
        self.assertIn('${isNew || ro ? "" : `<button type="button" class="pn-txt pn-red" data-f="delete"', SHEET)

    def test_a_frozen_panels_trash_says_why_instead_of_offering(self):
        got = run("""const draw = more => panelCardHtml(sheet({ asking: "P01", ...more }),
            SPEC.panels[0]);
          return [draw({ frozen: new Set(["P01"]) }), draw({ carried: new Set(["P01"]) }), draw({})]
            .map(h => /data-trash=[^>]*aria-disabled="true"|aria-disabled="true"[^>]*data-trash=/.test(h));""")
        self.assertEqual(got, [True, True, False])


@unittest.skipUnless(shutil.which("node"), "node not installed")
class WhatStopsALock(unittest.TestCase):
    def test_the_reasons_name_the_panels(self):
        got = run("""const b = sheet();
          const none = lockReasons(b);
          b.spec.panels[1].required_objects = ["ladder"];
          b.spec.layout.panels[0].allocation_percent = 10;
          b.spec.evidence_ledger[0].source = " ";
          return [none, lockReasons(b)];""")
        self.assertEqual(got[0], [])
        self.assertEqual([(r["text"], r["panels"]) for r in got[1]], [
            ("1 required object not confirmed yet", ["P02"]),
            ("Panel sizes add up to 50%, not 100%", []),
            ("1 object with no source given", ["P01"])])


@unittest.skipUnless(shutil.which("node"), "node not installed")
class WhatHoldsABreakdown(unittest.TestCase):
    DRAW = """
      let html = "";
      b.image = { status: "none" }; b.places = { locations: [], panels: {} };
      openSheetNow = b;
      globalThis.document = { createElement: () => ({ set innerHTML(x) { html = x; } }) };
      globalThis.$ = () => ({ replaceChildren() {} });
      drawBar = () => {}; sceneCardHtml = () => "";
      drawSheet(b);
      return [html.match(/gate-text[^>]*>([^<]*)/)[1],
              html.includes('data-f="lock-unlock" disabled')];"""

    def strip(self, more):
        return run(f"const b = sheet({{ locked: true, ...{more} }});" + self.DRAW)

    def test_the_strip_says_what_to_withdraw_before_the_press(self):
        self.assertEqual(self.strip("""{ frozen: new Set(["P01"]), settled: true,
            approved: [{ candidate_id: "CAND-1", panel_id: "P01" }] }"""),
            ["Locked. To change the scene, first withdraw the approval on P01", True])

    def test_an_approved_board_alone_holds_it_too(self):
        self.assertEqual(self.strip("""{ settled: true,
            approved: [{ candidate_id: "BOARD-1", panel_id: "BOARD" }] }"""),
            ["Locked. To change the scene, first withdraw the approval on the board", True])

    def test_nothing_approved_can_be_unlocked(self):
        self.assertEqual(self.strip("{ approved: [] }"), ["Locked. Nothing is approved yet, so you can unlock it", False])

    def test_every_panel_approved_says_so(self):
        self.assertEqual(self.strip("""{ frozen: new Set(["P01", "P02"]), settled: true,
            approved: [{ panel_id: "P01" }, { panel_id: "P02" }] }"""),
            ["Locked. Every panel is approved", True])

    def test_two_are_named_and_more_are_counted(self):
        """Panels are counted, not takes: one with two approved takes is one."""
        got = run("""const at = (...p) => withdrawFirst(p.map(panel_id => ({ panel_id })), "unlock");
          return [at(), at("P01", "P02"), at("P01", "P01"), at("P01", "P01", "P02", "P03", "BOARD")];""")
        self.assertEqual(got, ["", "Withdraw the approvals on P01 and P02 to unlock",
                               "Withdraw the approvals on P01 to unlock",
                               "Withdraw the approvals on 3 panels and the board to unlock"])

    def test_the_pop_up_the_list_and_the_board_too(self):
        self.assertIn('data-f="unlock"${b.approved?.length ? " disabled" : ""}', SHEET)
        self.assertNotIn("READ-ONLY", SHEET)
        self.assertIn('withdrawFirst(s.approved, "delete")', APP)

    def test_the_page_takes_it_from_the_server(self):
        got = run("""const b = await readSheet("S1"); return [b.settled, b.approved.length];""", """
          const loadCinemaStyles = () => {}, loadCameraRecipes = () => {};
          const api = async u => u.endsWith("/S1") ? { spec: SPEC, locked: true,
              approved: [{ candidate_id: "BOARD-1", panel_id: "BOARD" }] }
            : u.endsWith("/candidates") ? [] : {};
          """)
        self.assertEqual(got, [True, 1])


@unittest.skipUnless(shutil.which("node"), "node not installed")
class ThePageAndTheServerAgree(unittest.TestCase):
    def test_the_servers_reasons_stop_an_approval(self):
        got = run("""return lockReasons(sheet({ blocked: [{ text: "X", panels: ["P02"] }] }));""")
        self.assertEqual(got, [{"text": "X", "panels": ["P02"]}])

    def test_the_newest_of_two_approved_takes_is_shown(self):
        got = run("""return takeOf(sheet({ takes: ["CAND-1", "CAND-2", "CAND-3"].map((candidate_id, n) =>
          ({ candidate_id, panel_id: "P01", status: n < 2 ? "APPROVED" : "CANDIDATE" })) }), "P01").candidate_id;""")
        self.assertEqual(got, "CAND-2")

    def test_a_name_that_ends_like_a_revision_is_its_own(self):
        base = APP[APP.index("const baseOf ="):APP.index("const revOf")]
        got = run(base + """barScenes = [{ specification_id: "DECK_R2", base_id: "DECK_R2" }];
          return [baseOf("DECK_R2"), baseOf("OLD_R3")];""")
        self.assertEqual(got, ["DECK_R2", "OLD"])

    def test_a_deleted_breakdown_leaves_nothing_for_the_next(self):
        got = run("""const b = sheet();
          tickStep(b, "scope", true); editField(b, "scene", "typed");
          boardRoomSel.S1 = { panel: "P02" }; uiSet("roomSel", { S1: 1, S2: 2 });
          forgetSheet("S1");
          return [ticksOf(b), fieldNow(b, "scene"), boardRoomSel, uiGet("roomSel", {})];""")
        self.assertEqual(got, [{}, "A shack.", {}, {"S2": 2}])
        self.assertIn("forgetSheet(id)", APP)


class ClosingAsksFirst(unittest.TestCase):
    def test_every_way_of_closing_asks(self):
        """Close, Escape, a click outside and the browser's Back."""
        pop = (ROOT / "app/static/popups.js").read_text(encoding="utf-8")
        self.assertIn("if (!mayClose || mayClose(how)) done(null)", pop)
        for how in ('_quit("key")', '_quit("outside")'):
            self.assertIn(how, pop)
        follow = APP[APP.index("function modalsFollowUrl"):]
        self.assertIn("_mayClose", follow[:follow.index("\n}\n")])
        self.assertIn("Save your changes?", SHEET)
        self.assertIn("Don’t save", SHEET)

    def test_leaving_the_page_with_unsaved_scene_details_asks(self):
        self.assertIn('addEventListener("beforeunload"', SHEET)

    def test_evidence_and_panel_fields_are_not_in_scene_details(self):
        i = SHEET.index("function openSceneDetails")
        seg = SHEET[i:SHEET.index("\n}\n", i)]
        for gone in ("evidence_class", "required_objects", "cameraRow"):
            self.assertNotIn(gone, seg)


if __name__ == "__main__":
    unittest.main()
