"""Time and Place are stated before anything is rendered.

User, 2026-10-16: "We got the US Airplane problem again. Need to enter
General Time and Place as soon as you hit the generate button to avoid
that." The read had set the period to the era the visitors come FROM ("241
years in the future") and named no place, so a build of a generations-long
analogue war rendered modern American jets.
"""
from __future__ import annotations

import _isolated  # noqa: F401 — throwaway home, no real keys

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import generate, paths, store, wizard, world_build  # noqa: E402

JS = (ROOT / "app/static/app.js").read_text(encoding="utf-8")


class _Home(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._was = dict(HOME=paths.HOME, PROJECTS_DIR=paths.PROJECTS_DIR,
                         ACTIVE=paths.ACTIVE_PROJECT_FILE,
                         SETTINGS=paths.SETTINGS, slug=paths.ACTIVE_PROJECT)
        t = Path(self._tmp.name)
        paths.HOME = t
        paths.PROJECTS_DIR = t / "projects"
        paths.ACTIVE_PROJECT_FILE = t / "active_project.json"
        paths.SETTINGS = t / "settings.json"
        paths.set_project("")
        paths.ensure_dirs()

    def tearDown(self):
        paths.HOME = self._was["HOME"]
        paths.PROJECTS_DIR = self._was["PROJECTS_DIR"]
        paths.ACTIVE_PROJECT_FILE = self._was["ACTIVE"]
        paths.SETTINGS = self._was["SETTINGS"]
        paths.set_project(self._was["slug"])
        self._tmp.cleanup()

    def client(self):
        from fastapi.testclient import TestClient
        import app.main as appmain
        return TestClient(appmain.app)


class TheDirectorsWordWins(_Home):
    def test_stated_beats_the_reads_guess(self):
        store.save_wizard_analysis({"period": "241 years in the future", "place": "UNSTATED"})
        self.assertEqual(generate.production_period(), "241 years in the future")
        self.assertEqual(generate.production_place(), "")
        self.client().put("/api/wizard/interview",
                          json={"period": "An analogue war, 1950s technology",
                                "place": "An invented coastline, no real flags"})
        self.assertEqual(generate.production_period(), "An analogue war, 1950s technology")
        self.assertEqual(generate.production_place(), "An invented coastline, no real flags")

    def test_an_anchor_save_never_wipes_them(self):
        c = self.client()
        c.put("/api/wizard/interview", json={"period": "1950s", "place": "Invented"})
        c.put("/api/wizard/interview", json={"texture": "Lived-In"})   # the anchors' own save
        got = c.get("/api/wizard/interview").json()
        self.assertEqual((got["period"], got["place"], got["texture"]),
                         ("1950s", "Invented", "Lived-In"))


class TheBuildWaitsForThem(_Home):
    def test_it_does_not_start_without_both(self):
        store.save_wizard_analysis({"design_worlds": [{"name": "A"}]})
        with mock.patch.object(world_build, "_sha", return_value="x" * 64), \
             mock.patch.object(world_build, "threading") as th:
            world_build.start()
            th.Thread.assert_not_called()
            store._atomic_write_json(paths.DATA / "interview.json",
                                     {"period": "1950s", "place": "Invented"})
            self.assertTrue(world_build.time_place_stated())
            world_build.start()
            th.Thread.assert_called_once()

    def test_status_says_whether_they_are_stated(self):
        self.assertFalse(world_build.status()["time_place"])

    def test_the_bible_draft_is_told(self):
        text = wizard._bible_instructions({"period": "1950s", "place": "Invented coastline"})
        self.assertIn("TIME (when the main action happens): 1950s", text)
        self.assertIn("PLACE (where it happens; real or invented): Invented coastline", text)


class EveryPromptCarriesThePlace(unittest.TestCase):
    def test_it_reaches_every_render_through_the_bible(self):
        """2026-10-16: one source. The Bible's TIME AND PLACE section is a
        global section, so render_context carries it into panels,
        portraits and thumbnails; no code adds a second copy."""
        from app import bible
        self.assertEqual(bible.GLOBAL_SECTIONS[0], "Time and Place")
        gen = (ROOT / "app/generate.py").read_text(encoding="utf-8")
        self.assertNotIn("place = production_place()", gen)
        self.assertNotIn('"PERIOD",', gen)

    def test_the_read_is_asked_when_the_main_action_is(self):
        w = (ROOT / "app/wizard.py").read_text(encoding="utf-8")
        self.assertIn("not the era a visitor or a flashback comes from", w)


class TheDialogComesFirst(unittest.TestCase):
    def test_every_door_that_starts_the_build_asks(self):
        i = JS.index('form.addEventListener("submit", async e => {')
        self.assertIn("if (!(await askTimePlace())) return;", JS[i:i + 600])
        pd = (ROOT / "app/static/production_design.js").read_text(encoding="utf-8")
        self.assertIn("finish: () => !pz.d.story.stated ? pzTimeWindow()", pd)
        i = pd.index("rerun: async () =>")
        self.assertIn("if (!pz.d.story.stated) return pzTimeWindow();", pd[i:i + 400])
        self.assertIn("off: !!stop || pz.busy.build || !(s.period && s.place)", pd)

    def test_both_are_required_and_prefilled(self):
        i = JS.index("async function askTimePlace() {")
        seg = JS[i:i + 1800]
        self.assertIn('title: "Time and place"', seg)
        self.assertIn("if (period && place) break;", seg)
        self.assertIn('const said = String(iv[k] || "").trim();', seg)

    def test_the_unstated_check_is_reachable_from_the_dialog(self):
        """It lived inside renderWizard; the dialog is module-level and
        threw ReferenceError on its first real click (2026-10-16)."""
        i = JS.index("const wizNoPeriod = v =>")
        self.assertLess(i, JS.index("async function askTimePlace() {"))
        self.assertEqual(JS[JS.rfind(chr(10), 0, i) + 1:i], "", "module scope, not indented")

    def test_it_can_be_changed_on_the_overview(self):
        pd = (ROOT / "app/static/production_design.js").read_text(encoding="utf-8")
        self.assertIn('row("Time and place"', pd)
        i = pd.index("function pzTimeWindow()")
        self.assertIn("save.disabled = !(v.period && v.place)", pd[i:i + 1600])


if __name__ == "__main__":
    unittest.main()
