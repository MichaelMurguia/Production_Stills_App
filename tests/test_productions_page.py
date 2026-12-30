"""Settings, Productions (2026-12-30): what a backup costs and when it counts,
putting a replaced production back, clearing storage, covers and names, and a
page that never changes which production is open. PRODUCT_RULES.md rule 47."""

import _isolated  # noqa: F401 — throwaway home, no real keys

import json
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from app import backup, generate, main, paths, productions, storage, store

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "app/static/productions.js").read_text(encoding="utf-8")


def take(slug: str, spec: str, n: int, status: str, **more) -> Path:
    """A take on disk, as a render leaves it."""
    d = paths.PROJECTS_DIR / slug / "data" / "boards" / spec
    d.mkdir(parents=True, exist_ok=True)
    cid = f"CAND-{n:04d}"
    (d / f"{cid}.png").write_bytes(b"p" * 1000)
    (d / f"{cid}.json").write_text(json.dumps({
        "candidate_id": cid, "panel_id": "P01", "status": status, "file": f"{cid}.png",
        "specification_id": spec, "created_at": f"2026-12-{n:02d}T00:00:00+00:00", **more}),
        encoding="utf-8")
    return d / f"{cid}.png"


class Two(unittest.TestCase):
    """Two productions, Alpha open."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self._home, self._projects = paths.HOME, paths.PROJECTS_DIR
        self._active = paths.ACTIVE_PROJECT
        paths.HOME, paths.PROJECTS_DIR = self.tmp, self.tmp / "projects"
        for slug, name in (("alpha", "Alpha"), ("beta", "Beta")):
            base = paths.PROJECTS_DIR / slug
            for top in backup.BACKUP_DIRS:
                (base / top).mkdir(parents=True)
            (base / "data" / "note.txt").write_text(name, encoding="utf-8")
            (base / "project.json").write_text(json.dumps(
                {"name": name, "created_at": "2026-01-01T00:00:00+00:00",
                 "last_backup_at": "2026-10-01T00:00:00+00:00"}), encoding="utf-8")
        paths.set_project("alpha")
        paths.ensure_dirs()
        self.client = TestClient(main.app)

    def tearDown(self):
        paths.HOME, paths.PROJECTS_DIR = self._home, self._projects
        paths.set_project(self._active)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def files(self, slug):
        base = paths.PROJECTS_DIR / slug
        return {p.relative_to(base).as_posix(): p.read_bytes()
                for p in base.rglob("*") if p.is_file()}

    def meta(self, slug):
        return json.loads((paths.PROJECTS_DIR / slug / "project.json").read_text(encoding="utf-8"))

    def backup(self, slug="beta") -> bytes:
        r = self.client.get(f"/api/projects/backup?slug={slug}&run=r1")
        self.assertEqual(r.status_code, 200, r.text[:200])
        return r.content


class MakingABackup(Two):
    def test_it_counts_once_all_of_it_was_sent(self):
        r = self.client.get("/api/projects/backup?slug=beta&run=r1")
        self.assertEqual(int(r.headers["content-length"]), len(r.content),
                         "the store checks this before it deletes a studio")
        self.assertNotEqual(self.meta("beta")["last_backup_at"], "2026-10-01T00:00:00+00:00")
        self.assertEqual(self.client.get("/api/projects/backup/status?run=r1").json()["state"], "done")
        self.assertEqual(list((self.tmp / ".transfer").iterdir()), [])

    def test_one_that_stopped_part_way_does_not(self):
        at, _name = backup.make_backup("beta", "r2")
        backup.sent("beta", at, False, "r2")
        self.assertEqual(self.meta("beta")["last_backup_at"], "2026-10-01T00:00:00+00:00")
        self.assertEqual(backup.run_status("r2")["state"], "stopped")
        self.assertFalse(at.exists())

    def test_a_disk_that_fills_leaves_nothing_behind(self):
        with mock.patch.object(zipfile.ZipFile, "write", side_effect=OSError(28, "full")):
            with self.assertRaises(OSError):
                backup.make_backup("beta", "r3")
        self.assertEqual(list((self.tmp / ".transfer").iterdir()), [])
        self.assertEqual(backup.run_status("r3")["state"], "stopped")

    def test_it_says_when_it_was_made_not_the_one_before(self):
        import io
        got = self.client.post("/api/projects/import/inspect",
                               files={"file": ("b.zip", io.BytesIO(self.backup()))}).json()
        self.assertEqual(got["backed_up_at"][:10], store.utcnow()[:10])

    def test_nothing_reads_a_whole_one_into_memory(self):
        src = (ROOT / "app/backup.py").read_text(encoding="utf-8")
        self.assertNotIn("read_bytes", src)
        self.assertIn("shutil.copyfileobj(file", src)
        self.assertNotIn(".blob()", JS, "the browser collects the download itself")


class PuttingItBack(Two):
    def test_every_file_is_as_it_was(self):
        (paths.PROJECTS_DIR / "beta" / "data" / "only-here.txt").write_text("x", encoding="utf-8")
        before = self.files("beta")
        backup.import_into("beta", self.backup("alpha"))
        self.assertNotIn("data/only-here.txt", self.files("beta"))
        row = next(p for p in productions.shelf() if p["slug"] == "beta")
        self.assertTrue(row["replaced_at"])
        r = self.client.post("/api/projects/put-back", json={"slug": "beta"})
        self.assertEqual(r.status_code, 200, r.text)
        now = self.files("beta")
        self.assertEqual(json.loads(now.pop("project.json")), json.loads(before.pop("project.json")))
        self.assertEqual(now, before)

    def test_it_is_offered_only_when_there_is_something(self):
        self.assertEqual(productions.shelf()[0]["replaced_at"], "")
        r = self.client.post("/api/projects/put-back", json={"slug": "beta"})
        self.assertEqual(r.status_code, 422)

    def test_it_asks_first(self):
        """Work done since the replace goes, so one press is not enough."""
        ask = JS[JS.index("function prPut("):JS.index("async function prPutNow")]
        self.assertIn("since then is deleted", ask)
        self.assertNotIn("/put-back\"", ask)

    def test_a_failure_keeps_both(self):
        backup.import_into("beta", self.backup("alpha"))
        now = self.files("beta")
        with mock.patch.object(backup, "_swap", side_effect=backup.BackupError("no")):
            with self.assertRaises(backup.BackupError):
                backup.put_back("beta")
        self.assertEqual(self.files("beta"), now, "the kept copy goes only once it is in place")

    def test_an_app_that_died_half_way_undoes_it_at_the_next_start(self):
        base = paths.PROJECTS_DIR / "beta"
        before = self.files("beta")
        (base / backup.OLD).mkdir()
        (base / backup.RUNNING).touch()
        (base / "data").rename(base / backup.OLD / "data")
        (base / "data").mkdir()
        (base / "data" / "half.txt").write_text("half", encoding="utf-8")
        backup.sweep()
        self.assertEqual(self.files("beta"), before)

    def test_a_finished_one_is_not_undone(self):
        """The leftovers of a swap that worked are only leftovers."""
        base = paths.PROJECTS_DIR / "beta"
        before = self.files("beta")
        (base / backup.OLD / "data").mkdir(parents=True)
        (base / backup.OLD / "data" / "note.txt").write_text("older", encoding="utf-8")
        backup.sweep()
        self.assertEqual(self.files("beta"), before)


class MakingACopy(Two):
    def test_one_that_does_not_fit_is_refused_first(self):
        with mock.patch.object(storage, "free_bytes", return_value=1000):
            r = self.client.post("/api/projects/duplicate", json={"slug": "beta"})
        self.assertEqual(r.status_code, 507)
        self.assertIn("isn’t enough room", r.json()["detail"])

    def test_one_that_runs_out_part_way_leaves_nothing(self):
        with mock.patch.object(backup.shutil, "copy2", side_effect=OSError(28, "full")):
            r = self.client.post("/api/projects/duplicate", json={"slug": "beta"})
        self.assertEqual(r.status_code, 507)
        self.assertEqual(sorted(p.name for p in paths.PROJECTS_DIR.iterdir()), ["alpha", "beta"])

    def test_it_carries_no_keys(self):
        (paths.PROJECTS_DIR / "beta" / "data" / "settings.json").write_text("{}", encoding="utf-8")
        new = backup.duplicate("beta")["slug"]
        self.assertFalse((paths.PROJECTS_DIR / new / "data" / "settings.json").exists())


class ClearingStorage(Two):
    def setUp(self):
        super().setUp()
        self.used = [take("beta", "S1", 1, "REJECTED"), take("beta", "S1", 2, "REJECTED")]
        self.gone = take("beta", "S1", 3, "REJECTED", status_reason="The car is too short")
        self.stay = [take("beta", "S1", 4, "APPROVED", repaired_from="CAND-0001"),
                     take("beta", "S1", 5, "CANDIDATE", rerendered_from="CAND-0002")]

    def test_only_a_rejected_take_nothing_uses(self):
        self.assertEqual(self.client.get("/api/storage").json()["rejected"], 1)
        r = self.client.post("/api/storage/clear", json={"what": "rejected"})
        self.assertEqual(r.json()["count"], 1, r.text)
        self.assertGreaterEqual(r.json()["freed"], 1000)
        self.assertFalse(self.gone.exists())
        for p in self.used + self.stay:
            self.assertTrue(p.exists(), p.name)
        self.assertEqual(paths.ACTIVE_PROJECT, "alpha")

    def test_the_note_still_reaches_the_next_prompt(self):
        with paths.pinned("beta"):
            before = generate.rejection_feedback("S1", "P01")
        self.assertIn("too short", json.dumps(before))
        storage.clear("rejected")
        with paths.pinned("beta"):
            self.assertEqual(generate.rejection_feedback("S1", "P01"), before)

    def test_what_was_kept(self):
        backup.import_into("beta", self.backup("alpha"))
        self.assertGreater(storage.usage()["kinds"]["kept"], 0)
        self.assertEqual(self.client.post("/api/storage/clear", json={"what": "kept"}).json()["count"], 1)
        self.assertEqual(backup.replaced_at("beta"), "")

    def test_nothing_else_can_be_asked_for(self):
        self.assertEqual(self.client.post("/api/storage/clear", json={"what": "boards"}).status_code, 422)


class TheShelf(Two):
    def test_a_broken_one_does_not_hide_the_others(self):
        real = productions.row

        def row(p):
            if p["slug"] == "beta":
                raise ValueError("damaged")
            return real(p)
        with mock.patch.object(productions, "row", row):
            rows = self.client.get("/api/projects/summary").json()["projects"]
        self.assertEqual({r["slug"]: bool(r.get("error")) for r in rows},
                         {"alpha": False, "beta": True})

    def test_looking_never_changes_which_is_open(self):
        take("beta", "S1", 4, "APPROVED")
        for path in ("/api/projects/summary", "/api/projects/covers?slug=beta", "/api/storage"):
            self.assertEqual(self.client.get(path).status_code, 200, path)
            self.assertEqual(paths.ACTIVE_PROJECT, "alpha", path)

    def test_the_cover_is_the_newest_until_one_is_chosen(self):
        take("beta", "S1", 4, "APPROVED")
        take("beta", "S1", 6, "APPROVED")
        take("beta", "S1", 9, "REJECTED")
        cover = lambda: next(p for p in productions.shelf() if p["slug"] == "beta")["cover"]  # noqa: E731
        self.assertEqual(cover()["cand_id"], "CAND-0006")
        r = self.client.post("/api/projects/cover",
                             json={"slug": "beta", "spec_id": "S1", "cand_id": "CAND-0004"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(cover()["cand_id"], "CAND-0004")
        (paths.PROJECTS_DIR / "beta/data/boards/S1/CAND-0004.png").unlink()
        self.assertEqual(cover()["cand_id"], "CAND-0006", "the picture went, so the newest again")
        r = self.client.post("/api/projects/cover",
                             json={"slug": "beta", "spec_id": "S1", "cand_id": "CAND-0009"})
        self.assertEqual((r.status_code, r.json()["detail"]), (404, "That picture isn’t there any more."))

    def test_the_title_page_is_drawn_from_the_name_only(self):
        """A script's own title page can hold a home address."""
        body = JS[JS.index("function prPicture"):JS.index("const prName")]
        self.assertIn("p.name.toUpperCase()", body)
        self.assertNotIn("title_page", JS)

    def test_a_name_is_used_once(self):
        for path, body in (("/api/projects", {"name": "BETA"}),
                           ("/api/projects/rename", {"slug": "alpha", "name": "beta"})):
            r = self.client.post(path, json=body)
            self.assertEqual((r.status_code, r.json()["detail"]), (409, productions.TAKEN))
        r = self.client.post("/api/projects/rename", json={"slug": "beta", "name": "BETA"})
        self.assertEqual(r.status_code, 200, "its own name, in capitals")

    def test_deleting(self):
        go = lambda **b: self.client.post("/api/projects/delete", json=b).status_code  # noqa: E731
        self.assertEqual(go(slug="alpha", confirm_name="Alpha"), 409)
        self.assertEqual(go(slug="beta", confirm_name="bet"), 422)
        with mock.patch.object(backup, "rendering", return_value=True):
            self.assertEqual(go(slug="beta", confirm_name="Beta"), 409)
        self.assertEqual(go(slug="beta", confirm_name="beta"), 200)
        self.assertFalse((paths.PROJECTS_DIR / "beta").exists())


if __name__ == "__main__":
    unittest.main()
