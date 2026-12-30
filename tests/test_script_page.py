"""The Scene Breakdowns page: the script on top, one thing below it."""
import _isolated  # noqa: F401
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JS = (ROOT / "app/static/app.js").read_text(encoding="utf-8")
VIEWER = (ROOT / "app/static/script_viewer.js").read_text(encoding="utf-8")
HTML = (ROOT / "app/static/index.html").read_text(encoding="utf-8")


def fn(name):
    m = re.search(r"^(?:async )?function " + name + r"\(.*?^}$", JS, re.M | re.S)
    return m.group(0)


class TheScriptIsTheDoor(unittest.TestCase):
    def test_the_two_forms_are_gone(self):
        for old in ("spec-new-form", "spec-auto-", "spec-new-"):
            self.assertNotIn(old, HTML)
            self.assertNotIn(old, JS)

    def test_the_viewer_loads_before_the_app(self):
        from app import main
        page = main._stamped_index().body.decode()
        at = [page.index(f"/{f}.js?v=") for f in ("script_viewer", "breakdown", "app")]
        self.assertEqual(at, sorted(at))

    def test_a_new_breakdown_is_always_one_scene(self):
        """rule 23"""
        body = fn("draftScene")
        self.assertIn('board_type: "SCENE"', body)
        self.assertIn("scene_line: scene.line", body)
        self.assertIn('"/api/specs/autofill"', body)

    def test_a_missing_bible_or_model_only_stops_creating(self):
        """The script is still there to read and the list to open."""
        body = fn("renderSpecs")
        self.assertIn("canCreate: !noModel", body)
        self.assertIn('$("#spec-gate").innerHTML = script.available ? gateBar(script.gate) : "";', body)
        self.assertIn("gate.can_break_down", VIEWER)
        self.assertIn("listSpecs(specs, script.gate);", body)
        self.assertNotIn("return;", body[body.index("const noModel"):body.index("if (openSheetNow)")])
        self.assertIn("!s.spec_id && (busy || !opts.canCreate)", VIEWER)

    def test_leaving_during_a_draft_does_not_lose_it(self):
        self.assertRegex(JS, r"(?m)^let drafting = null;")
        self.assertIn("if (drafting) { showDrafting(); return; }", fn("renderSpecs"))

    def test_a_failed_draft_says_why_and_frees_the_buttons(self):
        body = fn("draftScene")
        body = body[body.index("catch (err)"):]
        self.assertIn("scriptView?.busy(false)", body)
        self.assertIn("err.message", body)
        self.assertIn('id="spec-failed" role="alert"', HTML)

    def test_list_and_breakdown_never_show_together(self):
        self.assertIn('toggle("hidden", what !== "list")', fn("underScript"))
        self.assertIn('if (what !== "sheet") $("#spec-editor")?.replaceChildren()',
                      fn("underScript"))
        self.assertIn('underScript("sheet")',
                      (ROOT / "app/static/breakdown.js").read_text(encoding="utf-8"))

    def test_the_address_decides_what_is_open(self):
        """Back to /breakdowns is the list, not the last one opened."""
        self.assertIn('if (view === "specs") uiSet("openSpec", sel);', JS)

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_spec_ids_come_from_the_place_and_never_repeat(self):
        got = subprocess.run(["node", "-e", fn("newSpecId") + """
          console.log(JSON.stringify([
            newSpecId("RESISTANCE BASE", []),
            newSpecId("Charlie’s Shack", ["CHARLIES_SHACK_V001", "charlies_shack_v002"]),
            newSpecId("—", []),
            newSpecId("A".repeat(90), []).length]))"""],
            capture_output=True, text=True, encoding="utf-8", check=True).stdout
        self.assertEqual(json.loads(got), ["RESISTANCE_BASE_V001", "CHARLIES_SHACK_V003",
                                           "SCENE_V001", 45])


if __name__ == "__main__":
    unittest.main()
