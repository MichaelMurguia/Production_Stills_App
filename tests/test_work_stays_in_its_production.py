"""A request or a build stays in the production it started in.

Found 2026-12-27: opening the Productions shelf pointed the whole app at each
production in turn. A paid render asking for its folder at that moment was
given another production's, and a running world build stopped with "the
production was switched". A real switch mid-render misfiled it the same way.
"""
from __future__ import annotations

import _isolated  # noqa: F401 — throwaway home, no real keys

import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from app import anchor_plates, generate, insights, main, paths, store, world_build


class TwoProductions(unittest.TestCase):
    def setUp(self):
        keep = ("HOME", "PROJECTS_DIR", "ACTIVE_PROJECT_FILE", "SETTINGS")
        was, slug = {k: getattr(paths, k) for k in keep}, paths.ACTIVE_PROJECT
        tmp = tempfile.TemporaryDirectory()

        def restore():
            for k, v in was.items():
                setattr(paths, k, v)
            paths.set_project(slug)
            tmp.cleanup()
        self.addCleanup(restore)
        self.home = Path(tmp.name)
        paths.HOME = self.home
        paths.PROJECTS_DIR = self.home / "projects"
        paths.ACTIVE_PROJECT_FILE = self.home / "active_project.json"
        paths.SETTINGS = self.home / "settings.json"
        paths.set_project("")
        self.client = TestClient(main.app)
        for name in ("Alpha", "Beta"):
            self.client.post("/api/projects", json={"name": name})
        self.switch("alpha")

    def switch(self, slug):
        r = self.client.post("/api/projects/activate", json={"slug": slug})
        self.assertEqual(r.json()["active"], slug)

    def during_the_sweep(self, act):
        """Run `act` on another thread while the shelf is reading Beta."""
        real, seen, out = main._production_row, [], []

        def row(p):
            if p["slug"] == "beta":
                seen.append(paths.ACTIVE_PROJECT)
                t = threading.Thread(target=lambda: out.append(act()))
                t.start()
                t.join(10)
            return real(p)
        with mock.patch.object(main, "_production_row", row):
            r = self.client.get("/api/projects/summary")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(seen, ["beta"], "the sweep itself must read Beta")
        self.assertEqual(len(out), 1)
        return out[0]

    # ------------------------------------------------------------ the shelf
    def test_the_shelf_does_not_move_a_render(self):
        d = self.during_the_sweep(lambda: generate._spec_board_dir("SPEC-0001"))
        self.assertEqual(d.relative_to(paths.PROJECTS_DIR).parts[0], "alpha")

    def test_the_shelf_does_not_stop_a_build(self):
        run = world_build._Run("alpha", "x")
        self.during_the_sweep(run.guard)   # raised Stopped before the fix

    def test_each_row_reads_its_own_production(self):
        for slug, text in (("alpha", "INT. BARN - DAY\n\nHay.\n"),
                           ("beta", "INT. SHIP - DAY\n\nx\n\nEXT. SEA - DAY\n\ny\n")):
            with paths.pinned(slug):
                paths.ensure_dirs()
                (paths.SCREENPLAY_DIR / "_extracted.txt").write_text(text, encoding="utf-8")
                # the same filename and no hash: the cache key must tell them apart
                store.save_app_state({"screenplay": {
                    "file": "script.txt", "text_file": "_extracted.txt"}})
                self.assertEqual(insights.screenplay_text(), text)
        rows = {p["slug"]: p["counts"] for p in
                self.client.get("/api/projects/summary").json()["projects"]}
        self.assertTrue(rows["alpha"].startswith("1 SCENE "), rows)
        self.assertTrue(rows["beta"].startswith("2 SCENES "), rows)

    # ------------------------------------------------------- a real switch
    def test_a_switch_mid_request_does_not_move_its_work(self):
        started, go = threading.Event(), threading.Event()

        def render(*_a, **_k):
            started.set()
            go.wait(10)
            store.append_approval_log("LANDED")
            return {"dir": str(generate._spec_board_dir("S1"))}
        out = []
        with mock.patch.object(generate, "generate_panel", render):
            t = threading.Thread(target=lambda: out.append(TestClient(main.app).post(
                "/api/specs/S1/panels/P1/generate", json={"provider": "x"})))
            t.start()
            self.assertTrue(started.wait(10))
            self.switch("beta")
            go.set()
            t.join(10)
        alpha, beta = (paths.PROJECTS_DIR / s for s in ("alpha", "beta"))
        self.assertTrue(Path(out[0].json()["dir"]).is_relative_to(alpha))
        self.assertIn("LANDED", (alpha / "project_state/approval_log.md").read_text("utf-8"))
        # and the flight recorder files it with the work
        def renders(p):
            f = p / "data/activity_log.jsonl"
            return [e for e in map(json.loads, f.read_text("utf-8").splitlines())
                    if e["path"].endswith("/generate")] if f.exists() else []
        self.assertEqual((len(renders(alpha)), len(renders(beta))), (1, 0))
        self.assertEqual(paths.ACTIVE_PROJECT, "beta", "the switch still holds")

    def test_a_real_switch_still_stops_a_build(self):
        with paths.pinned():
            run = world_build._Run("alpha", "x")
            self.switch("beta")
            self.assertEqual(paths.ACTIVE_PROJECT, "alpha", "still pinned at home")
            with self.assertRaises(world_build.Stopped):
                run.guard()

    def test_a_build_and_its_workers_are_pinned(self):
        seen = []

        def step(run):
            paths.set_project_from_elsewhere()
            return world_build._render_many(run, "confirm", ["a", "b"],
                                            lambda n: seen.append(paths.ACTIVE_PROJECT))

        def elsewhere():
            t = threading.Thread(target=paths.set_project, args=("beta",))
            t.start()
            t.join()
        paths.set_project_from_elsewhere = elsewhere
        self.addCleanup(delattr, paths, "set_project_from_elsewhere")
        with mock.patch.object(world_build, "STEPS", (("confirm", "x"),)), \
             mock.patch.object(world_build, "_step_confirm", step), \
             mock.patch.object(world_build, "_render_gate", lambda r: None), \
             mock.patch.object(world_build, "_credit_gate", lambda r: None), \
             mock.patch.object(world_build._Run, "guard", lambda s: None), \
             mock.patch.object(generate, "image_engine", lambda: "x"):
            world_build._run("alpha", "sha")
        self.assertEqual(seen, ["alpha", "alpha"])
        self.assertFalse((paths.PROJECTS_DIR / "beta/data/world_build.json").exists())

    def test_every_pool_and_thread_that_works_carries_the_pin(self):
        for mod in (anchor_plates, world_build):
            src = Path(mod.__file__).read_text(encoding="utf-8")
            self.assertEqual(src.count("pool.submit("),
                             src.count("pool.submit(contextvars.copy_context().run"))


if __name__ == "__main__":
    unittest.main()
