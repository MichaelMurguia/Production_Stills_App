"""What the code review of 2026-12-31 found: a build from an earlier draft, a
read nobody else could see, and work that ended without anyone being told."""
from __future__ import annotations

import _isolated  # noqa: F401 — throwaway home, no real keys

import asyncio
import io
import os
import re
import shutil
import threading
import time
import unittest
import urllib.error
from unittest import mock

from app import backup, connectors, design, generate, main, paths, store, the_read, world_build
from test_productions_page import ROOT, Two

READ = {"design_worlds": [{"name": "A", "description": "b"}], "subjects": []}


class ANewDraftIsReadFirst(Two):
    def setUp(self):
        super().setUp()
        store.set_screenplay("s.txt", b"INT. HALL - DAY\n")
        self.sha = store.load_app_state()["screenplay"]["sha256"]
        store.save_wizard_analysis({**READ, "screenplay": "s.txt", "screenplay_sha256": self.sha})
        p = mock.patch.object(world_build, "time_place_stated", return_value=True)
        p.start(), self.addCleanup(p.stop)
        r = mock.patch.object(world_build, "_run")
        self.ran = r.start()
        self.addCleanup(r.stop)

    def press(self, **body):
        return self.client.post("/api/world/build", json=body)

    def test_neither_button_builds_from_the_old_one(self):
        store.set_screenplay("s.txt", b"INT. HALL - NIGHT\n")
        for body in ({}, {"rerun": True}):
            r = self.press(**body)
            self.assertEqual(r.status_code, 409)
            self.assertIn("hasn’t been read yet", r.json()["detail"])
        self.ran.assert_not_called()
        self.assertTrue(design.page()["older_read"])
        self.assertTrue(the_read.about()["older"])

    def test_the_draft_that_was_read_builds(self):
        self.assertEqual(self.press().status_code, 200)
        self.assertTrue(self.ran.called)

    def test_an_old_read_that_names_only_its_file(self):
        store.save_wizard_analysis({**READ, "screenplay": "before.txt"})
        self.assertEqual(self.press().status_code, 409)
        store.save_wizard_analysis({**READ, "screenplay": "s.txt"})
        self.assertEqual(self.press().status_code, 200)

    def test_the_page_says_so_before_the_press(self):
        js = (ROOT / "app/static/production_design.js").read_text(encoding="utf-8")
        self.assertIn('pzT("rerun", "Re-run production design", { off: d.older_read })', js)
        self.assertIn("if (pz.d.has_read && !pz.d.older_read)", js)


class ARunningReadIsWork(Two):
    def reading(self, slug):
        done = threading.Event()
        t = threading.Thread(target=done.wait, daemon=True)
        t.start()
        the_read._running[slug] = t
        self.addCleanup(lambda: (done.set(), t.join(5), the_read._running.pop(slug, None)))
        return done, t

    def test_nothing_replaces_or_deletes_what_is_being_read(self):
        payload = self.backup("alpha")
        self.reading("beta")
        with self.assertRaises(backup.Busy) as e:
            backup.import_into("beta", payload)
        self.assertIn("is reading its screenplay", str(e.exception))
        self.assertEqual(backup.rendering("alpha"), "")

    def test_one_that_just_ended_did_not_fail(self):
        """It ended between the record being read and the thread being asked."""
        store._atomic_write_json(the_read._path(), {"state": "running", "sha": "", "started_at": store.utcnow()})

        def ends(slug=None):
            store._atomic_write_json(the_read._path(), {"state": "done", "sha": ""})
            return False
        with mock.patch.object(the_read, "running", ends):
            self.assertEqual(the_read.status()["state"], "done")

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_why_it_stopped_is_a_sentence(self):
        import json
        import subprocess
        js = (ROOT / "app/static/screenplay.js").read_text(encoding="utf-8")
        fn = re.search(r"^function syStopped.*?^}", js, re.S | re.M).group()
        out = subprocess.run(["node", "-e", fn + """
          console.log(JSON.stringify([syStopped({ kind: "credit", said: "raw 429" }), syStopped(null)]))"""],
                             capture_output=True, encoding="utf-8", check=True).stdout
        credit, none = json.loads(out)
        self.assertIn("no credit left", credit[0])
        self.assertEqual(credit[2], "raw 429")
        self.assertEqual(none[0], "The read stopped")
        self.assertNotIn('r.error || ""', js)


class ABackupAlwaysEnds(Two):
    def test_a_page_that_left_before_the_first_byte(self):
        class Gone:
            async def is_disconnected(self):
                return True
        r = main.api_backup_project(Gone(), "beta", "r9")

        async def receive():
            return {"type": "http.disconnect"}

        async def send(message):
            raise OSError("gone")
        with self.assertRaises(BaseException):
            asyncio.run(r({"type": "http", "asgi": {"spec_version": "2.4"}}, receive, send))
        self.assertEqual(backup.run_status("r9")["state"], "stopped")
        self.assertEqual(list((self.tmp / ".transfer").iterdir()), [])
        self.assertEqual(self.meta("beta")["last_backup_at"], "2026-10-01T00:00:00+00:00")

    def test_an_upload_nobody_came_back_for_is_cleared(self):
        old, new = (backup.hold(io.BytesIO(b"x")) for _ in range(2))
        then = time.time() - backup.HELD_FOR - 60
        os.utime(backup.held(old), (then, then))
        backup.hold(io.BytesIO(b"y"))
        with self.assertRaises(backup.BackupError):
            backup.held(old)
        self.assertTrue(backup.held(new).exists())


class SmallerThings(unittest.TestCase):
    def test_fal_refusing_a_key_is_the_keys_fault(self):
        for code in (401, 403):
            no = urllib.error.HTTPError("u", code, "no", {}, None)
            with mock.patch.object(connectors, "fal_probe", side_effect=no):
                with self.assertRaises(generate.KeyRefused) as e:
                    generate.test_connection("fal", key="k")
            self.assertEqual(main._key_failure("fal", e.exception).status_code, 400)

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_a_panel_save_tried_again_is_still_one_save(self):
        """`busy` was cleared between the tries, so a second press saved twice."""
        import json
        import subprocess
        js = (ROOT / "app/static/breakdown.js").read_text(encoding="utf-8")
        i = js.index("  const save = async then =>")
        body = js[i:js.index("\n  };\n", i) + 6]
        out = subprocess.run(["node", "-e", """
          let busy = false, stale = false, bad = "", puts = 0, b = { id: 1 }, d = {}, p = {}, pid = "P01";
          const box = { isConnected: true }, addExclusions = () => {}, read = () => {}, draw = () => {},
            withPanel = () => {}, markPanel = () => {}, rereadSheet = async () => {}, quit = () => {}, drawFoot = () => {}, $ = () => null;
          const joinNewer = async () => { save(); await 0; return true; };
          const putSheet = async () => { if (++puts < 3) throw Object.assign(new Error("newer"), { status: 409 }); };
          """ + body + "save().then(() => console.log(JSON.stringify([puts, busy, bad])));"],
                             capture_output=True, encoding="utf-8", check=True).stdout
        self.assertEqual(json.loads(out), [3, False, ""])


if __name__ == "__main__":
    unittest.main()
