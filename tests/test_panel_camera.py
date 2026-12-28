"""Classical Adventure asked for 28–35mm while the panel said 18mm, and the
prompt sent both (user, 2026-12-28)."""
import _isolated  # noqa: F401
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app import camera_recipes as rec
from app import composition, generate, paths, store, style_docs

ROOT = Path(__file__).resolve().parent.parent
JS = (ROOT / "app/static/app.js").read_text(encoding="utf-8")
SHEET = (ROOT / "app/static/breakdown.js").read_text(encoding="utf-8")
ADVENTURE = "cine-classical-adventure"


def sent(panel):
    return "\n".join(generate._camera_block(panel))


class OneCamera(unittest.TestCase):
    """rule 27"""

    def test_the_framing_sets_the_camera(self):
        p = {"cinematography": ADVENTURE, "camera_recipe": "low-angle-heroic"}
        self.assertEqual(rec.camera_for(p)["camera_angle"], "LOW")
        self.assertIn("LOW ANGLE", sent(p))
        self.assertIn("FRAMING — Low-angle heroic", sent(p))

    def test_override_sends_the_users_camera_and_no_framing(self):
        p = {"cinematography": ADVENTURE, "camera_recipe": "low-angle-heroic",
             "camera_override": True, "camera_lens": "18MM", "camera_angle": "HIGH"}
        self.assertIn("18mm", sent(p))
        self.assertIn("HIGH ANGLE", sent(p))
        self.assertNotIn("FRAMING", sent(p))
        self.assertNotIn("28–35mm", sent(p))

    def test_leaving_override_ignores_what_was_set(self):
        p = {"cinematography": ADVENTURE, "camera_override": False, "camera_lens": "18MM"}
        self.assertNotIn("18mm", sent(p))

    def test_a_panel_from_before_keeps_the_camera_someone_set(self):
        self.assertTrue(rec.overridden({"camera_lens": "18MM", "camera_recipe": "low-angle-heroic"}))
        self.assertTrue(rec.overridden({"camera_recipe": "NONE"}))
        self.assertFalse(rec.overridden({"scale": "WIDE"}))    # the draft's own, not a person's

    def test_every_framing_has_settings_its_own_lens_range_allows(self):
        table = style_docs.camera_settings()
        self.assertEqual(set(table), {r["key"] for r in rec.recipes()})
        for r in rec.recipes():
            got = table[r["key"]]
            lo, hi = map(int, re.findall(r"\d+", r["focal"])[:2])
            self.assertTrue(lo <= int(got["camera_lens"][:-2]) <= hi, r["key"])
            self.assertTrue(got["shots"], r["key"])
            self.assertIn(f'["{got["camera_lens"]}", ', JS)    # on the menu, not "Custom…"
            for f in rec.AXES_OF_OVERRIDE:
                self.assertTrue(not got[f] or store._camera_valid(f, got[f]), (r["key"], f))
            for s in got["shots"]:
                self.assertTrue(store._camera_valid("scale", s), (r["key"], s))

    def test_the_review_judges_the_camera_that_is_sent(self):
        p = {"cinematography": ADVENTURE, "camera_recipe": "low-angle-heroic"}
        self.assertEqual(composition._resolved_camera(p), rec.camera_for(p))


class TheSceneChooses(unittest.TestCase):
    def pick(self, **p):
        return rec.automatic({"cinematography": ADVENTURE, **p})["key"]

    def test_the_panels_words_choose(self):
        self.assertEqual(self.pick(purpose="The chase across the flats"), "fast-readable-action")
        self.assertEqual(self.pick(purpose="A vast empty horizon"), "epic-environmental-wide")
        self.assertEqual(self.pick(), "classic-cinematic-medium-wide")

    def test_a_shot_size_the_style_lacks_is_kept(self):
        """A gear lever in close-up is not a medium shot."""
        p = {"cinematography": ADVENTURE, "scale": "MACRO", "purpose": "The gear lever"}
        self.assertEqual(rec.camera_for(p)["scale"], "MACRO")

    def test_words_never_outvote_the_shot_size(self):
        p = {"cinematography": ADVENTURE, "scale": "CLOSE", "purpose": "The chase, the crash"}
        self.assertEqual(rec.camera_for(p)["scale"], "CLOSE")

    def test_no_cinematography_chooses_nothing(self):
        self.assertIsNone(rec.automatic({"purpose": "The chase", "scale": "WIDE"}))


class SavingBetweenTakes(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        p = mock.patch.object(paths, "SPECS_DIR", Path(d.name))
        p.start()
        self.addCleanup(p.stop)
        store._atomic_write_json(store._spec_path("S"), {"specification_id": "S", "panels": [
            {"id": "P01", "cinematography": ADVENTURE, "camera_recipe": "low-angle-heroic"}]})

    def panel(self):
        return store.get_spec("S")["panels"][0]

    def test_one_correction_keeps_the_rest_of_the_camera(self):
        store.amend_panel_camera("S", "P01", {"camera_lens": "50MM"})
        got = self.panel()
        self.assertEqual((got["camera_lens"], got["camera_angle"]), ("50MM", "LOW"))
        self.assertTrue(got["camera_override"])

    def test_leaving_override_clears_it(self):
        store.amend_panel_camera("S", "P01", {"camera_override": True, "camera_lens": "18MM"})
        store.amend_panel_camera("S", "P01", {"camera_override": False, "camera_lens": ""})
        self.assertIs(self.panel()["camera_override"], False)
        self.assertNotIn("camera_lens", self.panel())
        self.assertEqual(rec.resolve(self.panel())["key"], "low-angle-heroic")


class TheScreen(unittest.TestCase):
    def test_both_screens_show_the_servers_answer(self):
        self.assertIn('cameraRow("pcam", p, cam, ro)', SHEET)
        self.assertIn('cameraRow("cam", p, cam)', JS)
        self.assertIn('"/api/panel-camera"', JS)

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_only_one_half_is_live(self):
        a = JS.index("const CAMERA_ANGLES"); b = JS.index("/* What the note under")
        code = ("const esc = s => String(s ?? ''); const CINEMA_STYLES = [], CAMERA_RECIPES = [];"
                "const recipeByKey = k => null; const framingNote = () => '';" + JS[a:b]
                + "const n = o => cameraRow('x', {}, {override: o, camera: {}});"
                  "const off = (h, f) => new RegExp(`data-f=\"x-${f}\" disabled`).test(h);"
                  "console.log(JSON.stringify([false, true].map(o => ['grammar', 'framing', 'angle',"
                  "'lens', 'scale'].map(f => off(n(o), f)))))")
        got = json.loads(subprocess.run(["node", "-"], input=code, capture_output=True,
                                        text=True, encoding="utf-8", check=True).stdout)
        self.assertEqual(got, [[False, False, True, True, True], [True, True, False, False, False]])


class TheObjectTags(unittest.TestCase):
    def test_a_tag_opens_its_reference_and_the_bin_removes_it(self):
        self.assertIn("data-ref-of=", SHEET)
        self.assertIn("leave(() => openReference(ref.name))", SHEET)
        self.assertNotIn('">×</button>', SHEET)
        # The click must not wipe the "not saved" question it just raised.
        self.assertIn("if (ask && t.dataset.refOf === undefined &&", SHEET)

    def test_one_way_to_add(self):
        self.assertIn('data-f="add-object">Add object</button>', SHEET)
        for gone in ("add-typed", 'data-f="cast"', "data-f=suggest", "INHERITS BOARD"):
            self.assertNotIn(gone, SHEET)

    def test_a_new_picture_reaches_the_next_render(self):
        """Deleting a picture and supplying another left the object with none."""
        self.assertIn("isChecked = g => replaced(g) ||", JS)
        self.assertIn("lastTake.created_at", JS)


if __name__ == "__main__":
    unittest.main()
