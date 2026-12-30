"""The Screenplay page: the read, the approvals, and what each says.

The read used to live inside one browser request, so a reload lost it.
Now the server holds it (2026-12-30). Rule 1 also gained a step: the look
and the worlds are approved before the first breakdown.
"""
from __future__ import annotations

import _isolated  # noqa: F401 — throwaway home, no real keys

import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from fastapi.testclient import TestClient  # noqa: E402

from app import design, generate, insights, paths, store, the_read, wizard  # noqa: E402
import app.main as appmain  # noqa: E402
from test_app_api import _redirect_home, _restore_home, approve  # noqa: E402

STATIC = ROOT / "app/static"
PAGE = (STATIC / "screenplay.js").read_text(encoding="utf-8")
APP = (STATIC / "app.js").read_text(encoding="utf-8")
HTML = (STATIC / "index.html").read_text(encoding="utf-8")

SCRIPT = b"""INT. RELAY STATION - NIGHT

VERA works a panel loose.

VERA
Third one this week.

EXT. DUST FLATS - DAY

MARCUS
You slept out there again.
"""


class _Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        _redirect_home(Path(self._tmp.name))
        self.client = TestClient(appmain.app)
        usable = {**generate.capability(), "any_credential": True}
        usable["narrative"] = {**usable["narrative"], "usable": True}
        for p in (mock.patch.object(generate, "capability", lambda: usable),
                  mock.patch("app.world_build.start")):
            p.start()
            self.addCleanup(p.stop)

    def tearDown(self):
        self.wait()
        _restore_home()
        self._tmp.cleanup()

    def wait(self):
        for t in threading.enumerate():
            if t.name.startswith("read-"):
                t.join(20)

    def upload(self, body=SCRIPT, name="s.txt", **data):
        return self.client.post("/api/screenplay", data=data,
                                files={"file": (name, body, "text/plain")})

    def go(self):
        return self.client.post("/api/read", json={"provider": "mock"})

    def state(self):
        return self.client.get("/api/read").json()


class TheReadIsHeldHere(_Base):
    def test_it_goes_on_without_the_page_and_reads_once(self):
        self.upload()
        hold, calls = threading.Event(), []

        def slow(provider):
            calls.append(provider)
            hold.wait(20)
            return {"logline": "x"}
        with mock.patch.object(wizard, "analyze_screenplay", slow), \
                mock.patch.object(wizard, "faction_self_check", return_value=[]):
            self.assertEqual(self.go().json()["state"], "running")
            first = self.state()["elapsed"]
            self.assertEqual(self.go().json()["state"], "running")
            self.assertGreaterEqual(self.state()["elapsed"], first)
            hold.set()
            self.wait()
        self.assertEqual(calls, ["mock"])
        self.assertEqual(self.state()["state"], "done")
        a = store.load_wizard_analysis()
        self.assertEqual(a["screenplay_sha256"], store.load_app_state()["screenplay"]["sha256"])

    def test_no_script_is_refused_in_words(self):
        r = self.go()
        self.assertGreaterEqual(r.status_code, 400)
        self.assertIn("no screenplay", r.json()["detail"])

    def test_each_failure_is_told_apart(self):
        self.upload()
        for said, kind in ((generate.KeyRefused("no"), "key"),
                           (generate.OutOfCredits("no"), "credit"),
                           (RuntimeError("429 too many requests"), "busy"),
                           (RuntimeError("the model answered nonsense"), "other")):
            with self.subTest(kind), mock.patch("traceback.print_exc"), \
                    mock.patch.object(wizard, "analyze_screenplay", side_effect=said):
                self.go()
                self.wait()
                got = self.state()
                self.assertEqual((got["state"], got["error"]["kind"]), ("failed", kind))
        self.assertIsNone(store.load_wizard_analysis())

    def test_a_restart_says_so_and_a_new_draft_clears_it(self):
        self.upload()
        store._atomic_write_json(the_read._path(), {
            "state": "running", "sha": the_read._sha(), "provider": "mock",
            "started_at": "2026-12-30T10:00:00+00:00"})
        got = self.state()
        self.assertEqual(got["state"], "failed")
        self.assertIn("restarted", got["error"]["said"])
        self.upload(SCRIPT + b"\nMore.\n")
        self.assertEqual(self.state()["state"], "idle")

    def test_replacing_the_script_spends_nothing(self):
        with mock.patch.object(wizard, "analyze_screenplay") as reads:
            self.upload()
            self.upload(SCRIPT + b"\nMore.\n")
            self.wait()
        reads.assert_not_called()
        self.assertEqual(self.state()["state"], "idle")

    def test_a_file_with_no_scenes_leaves_the_old_script(self):
        self.upload()
        was = store.load_app_state()["screenplay"]["sha256"]
        with self.assertRaises(store.NoScenes):
            store.set_screenplay("n.txt", b"Just some notes.\n", need_scenes=True)
        self.assertEqual(store.load_app_state()["screenplay"]["sha256"], was)
        self.assertEqual((paths.SCREENPLAY_DIR / "s.txt").read_bytes(), SCRIPT)

    def test_the_page_never_claims_progress(self):
        self.assertNotIn("data-read-busy", PAGE + APP)
        self.assertNotIn("/api/wizard/analyze", PAGE + APP)


class TheApprovals(_Base):
    """rule 1"""

    def test_look_then_worlds_then_a_breakdown(self):
        post = lambda: self.client.post("/api/specs", json={"specification_id": "A_V001"})
        self.assertEqual(design.gate()["waits_for"], "bible")
        r = self.client.post("/api/design/approve", json={"what": "look"})
        self.assertGreaterEqual(r.status_code, 400)      # nothing to approve yet
        self.client.put("/api/style-bible", json={"text": "## Cinematography\nx"})
        self.assertEqual(design.gate()["waits_for"], "both")
        self.assertEqual(post().status_code, 423)
        self.client.post("/api/design/approve", json={"what": "look"})
        self.assertEqual(design.gate()["waits_for"], "worlds")
        self.assertEqual(post().status_code, 423)
        approve(self.client)
        self.assertTrue(design.gate()["can_break_down"])
        self.assertEqual(post().status_code, 200)

    def test_a_production_already_at_work_is_not_asked(self):
        with mock.patch.object(store, "list_specs", return_value=[{"specification_id": "A"}]):
            self.assertEqual(set(design.approved()), {"look", "worlds"})


class ThePage(_Base):
    def test_it_lists_the_scenes_and_who_has_no_picture(self):
        self.upload()
        store.add_subject("VERA", "CHARACTER", "")
        self.assertEqual(self.client.get("/api/screenplay").status_code, 200)
        rows = the_read.page()["scenes"]
        self.assertEqual([s["speakers"] for s in rows], [["VERA"], ["MARCUS"]])
        self.assertEqual([[f["name"].upper() for f in s["faceless"]] for s in rows],
                         [["VERA"], []])

    def test_lines_that_left_the_script_are_counted_until_settled(self):
        spec = {"subject": "Bay", "evidence_ledger": [{"quote": "Third one this week."}]}
        report = {"missing": [{"spec_id": "A", "panel_id": "P01", "quote": "Third one this week."}]}
        with mock.patch.object(insights, "load_citation_report", return_value=report), \
                mock.patch.object(store, "get_spec", return_value=spec):
            self.assertEqual(len(insights.gone_quotes()), 1)
            spec["evidence_ledger"][0]["quote"] = "Changed."
            self.assertEqual(insights.gone_quotes(), [])


class StatusIsGone(_Base):
    """Removed 2026-12-30. Each fact it held is on the page it is about."""

    def test_its_address_opens_screenplay_and_nothing_else_remains(self):
        self.assertIn('segs[0] === "status" ? "screenplay"', APP)
        self.assertNotIn("tpl-status", HTML)
        self.assertNotIn('data-view="status"', HTML)
        state = self.client.get("/api/state").json()
        for gone in ("next", "prohibited_inventions", "missing_dependencies"):
            self.assertNotIn(gone, state)

    def test_the_prohibited_list_keeps_the_rest_of_its_file(self):
        paths.PROJECT_STATE.parent.mkdir(parents=True, exist_ok=True)
        paths.PROJECT_STATE.write_text(json.dumps({"phase": "kept"}), encoding="utf-8")
        r = self.client.put("/api/design/prohibited", json={"items": ["  No  capes ", ""]})
        self.assertEqual(r.json(), {"prohibited": ["No capes"]})
        kept = json.loads(paths.PROJECT_STATE.read_text(encoding="utf-8"))
        self.assertEqual(kept, {"phase": "kept", "prohibited_inventions": ["No capes"]})
        self.assertEqual(generate.project_negatives(), ["No capes"])


class KeptFromTheOldPage(unittest.TestCase):
    def test_the_read_is_shown_moving_and_never_measured(self):
        """The model's read is one call that reports nothing from inside."""
        css = (STATIC / "styles.css").read_text(encoding="utf-8")
        bar = css.split(".busy .busy-bar {")[1].split("}")[0]
        self.assertIn("animation: busy-sweep", bar)
        self.assertNotIn("width:", bar)

    def test_the_owner_preview_calls_no_model(self):
        self.assertLess(HTML.index('data-subview="debug"'), HTML.index('id="dbg-read-preview"'))
        body = PAGE[PAGE.index("async function previewRead()"):]
        self.assertNotIn("api(", body[:body.index("\n}")])

    def test_the_key_test_does_not_claim_more_than_it_measured(self):
        """The test spends nothing, so it passes on an account with no credit."""
        j = APP.index("say(", APP.index('api("/api/settings/test"'))
        line = APP[j:APP.index('"ok");', j)]
        self.assertNotIn("the key works", line)
        self.assertIn("does not", line)
        self.assertIn("credit", line)

    def test_a_second_read_says_how_it_ended(self):
        pd = (STATIC / "production_design.js").read_text(encoding="utf-8")
        i = pd.index("reread: async () =>")
        self.assertIn("if (!(await askRerun())) return;", pd[i:i + 500])


if __name__ == "__main__":
    unittest.main()
