"""Saved work is never quietly replaced (app/PRODUCT_RULES.md, rule 21).

Each case lost or changed approved work before 2026-12-27: two takes with
one id, a draft taking a locked sheet's place, a tab saving into another
production, a stale editor undoing a newer sheet, a junk upload replacing
the screenplay. See docs/AUDIT_2026-12-27.md, section 2."""
from __future__ import annotations

import _isolated  # noqa: F401 — throwaway home, no real keys

import json
import shutil
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from app import (backup, bible, generate, insights, paths, revisions,  # noqa: E402
                 store, world_build)
from app import main as appmain  # noqa: E402

SCRIPT = b"INT. HANGAR - DAY\n\nA rocket stands in the light.\n"


def sheet(sid="HANGAR", **more):
    return {"specification_id": sid, "subject": "A hangar", "status": "DRAFT",
            "mode": "CANON_EXTRACTION", "revision": 1, "scene": "first",
            "panels": [{"id": "P01", "title": "Hero", "purpose": "old brief",
                        "required_objects": []}],
            "layout": {"panels": [{"id": "P01", "allocation_percent": 100}]},
            "evidence_ledger": [], **more}


class Home(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="sb-protect-"))
        saved = (paths.HOME, paths.PROJECTS_DIR, paths.ACTIVE_PROJECT_FILE,
                 paths.SETTINGS, paths.ACTIVE_PROJECT)

        def restore():
            (paths.HOME, paths.PROJECTS_DIR, paths.ACTIVE_PROJECT_FILE,
             paths.SETTINGS, slug) = saved
            paths.set_project(slug)
            shutil.rmtree(self.tmp, ignore_errors=True)
        self.addCleanup(restore)
        paths.HOME = self.tmp
        paths.PROJECTS_DIR = self.tmp / "projects"
        paths.ACTIVE_PROJECT_FILE = self.tmp / "active_project.json"
        paths.SETTINGS = self.tmp / "settings.json"
        paths.set_project("")
        paths.ensure_dirs()
        insights._text_cache.clear()
        self.client = TestClient(appmain.app)

    def put(self, doc, locked=False):
        sid = doc["specification_id"]
        store._atomic_write_json(paths.SPECS_DIR / f"{sid}.json", doc)
        if locked:
            locks = store._load_locks()
            locks[sid] = {"hash": store.spec_version(doc)}
            store._atomic_write_json(paths.SPEC_LOCKS, locks)

    def take(self, sid, cid, **more):
        store._atomic_write_json(paths.BOARDS_DIR / sid / f"{cid}.json", {
            "candidate_id": cid, "specification_id": sid, "panel_id": "P01",
            "status": "CANDIDATE", "spec_hash": "0" * 64, **more})


def together(jobs):
    errors = []

    def run(fn):
        try:
            fn()
        except Exception as e:  # noqa: BLE001
            errors.append(e)
    ts = [threading.Thread(target=run, args=(j,)) for j in jobs]
    [t.start() for t in ts]
    [t.join() for t in ts]
    return errors


class OneWriterAtATime(Home):
    def slow_reads(self, name):
        real = getattr(store, name)

        def slow():
            out = real()
            time.sleep(0.005)
            return out
        p = mock.patch.object(store, name, side_effect=slow)
        p.start()
        self.addCleanup(p.stop)

    def test_a_bible_save_never_hands_a_take_id_out_twice(self):
        self.slow_reads("load_app_state")
        ids = []
        errors = together(
            [lambda: ids.append(store.next_counter("cand_counter", "CAND"))] * 12
            + [lambda: bible.save_document("# Bible\n\nwords")] * 12)
        self.assertEqual(errors, [])
        self.assertEqual(len(set(ids)), 12, sorted(ids))
        self.assertEqual(store.load_app_state()["bible_rev"], 12)

    def test_subjects_added_together_are_all_kept(self):
        self.slow_reads("list_subjects")
        errors = together([lambda n=n: store.add_subject(f"Name {n}", "PROP")
                           for n in range(12)])
        self.assertEqual(errors, [])
        self.assertEqual(len({s["id"] for s in store.list_subjects()}), 12)

    def test_references_added_together_are_all_kept(self):
        import io

        from PIL import Image
        self.slow_reads("_load_refs")
        buf = io.BytesIO()
        Image.new("RGB", (40, 40), (90, 60, 30)).save(buf, "PNG")
        errors = together([lambda: store.add_reference(
            "a.png", buf.getvalue(), "WORLD_TEXTURE", [], [])] * 8)
        self.assertEqual(errors, [])
        self.assertEqual(len(store.list_references()), 8)


class ADraftNeverReplacesALockedSheet(Home):
    def revised(self):
        self.put(sheet(), locked=True)
        self.put(sheet("HANGAR_R2", revision=2, scene="unchecked draft",
                       revised_from={"specification_id": "HANGAR"}))

    def test_a_restart_leaves_both_alone(self):
        self.revised()
        self.assertEqual(revisions.migrate_all_projects(), [])
        self.assertEqual(store.get_spec("HANGAR")["scene"], "first")
        self.assertEqual(store.get_spec("HANGAR_R2")["scene"], "unchecked draft")
        self.assertEqual(revisions.skipped_migrations(), [])

    def test_asking_for_it_is_refused_too(self):
        self.revised()
        with self.assertRaises(ValueError):
            revisions.consolidate("HANGAR")

    def test_nothing_makes_a_new_revision(self):
        self.put(sheet(), locked=True)
        r = self.client.post("/api/specs/HANGAR/revise", json={})
        self.assertIn(r.status_code, (404, 405))

    def test_a_breakdown_merely_named_R2_is_its_own(self):
        self.put(sheet(), locked=True)
        self.put(sheet("HANGAR_R2", scene="another hangar"), locked=True)
        self.assertEqual(revisions.migrate_all_projects(), [])
        self.assertEqual(store.get_spec("HANGAR")["scene"], "first")
        self.assertEqual(revisions.base_of("HANGAR_R2"), "HANGAR_R2")
        self.assertEqual(revisions.revisions_of("HANGAR"), ["HANGAR"])


class ATabSavesOnlyIntoItsOwnProduction(Home):
    def setUp(self):
        super().setUp()
        for name in ("One", "Two"):
            self.assertEqual(self.client.post(
                "/api/projects", json={"name": name}).status_code, 200)
        self.client.post("/api/projects/activate", json={"slug": "one"})
        self.tab = {"X-Production": self.client.get(
            "/api/subjects").headers["x-production"]}
        self.client.post("/api/projects/activate", json={"slug": "two"})

    def add(self, headers):
        return self.client.post("/api/subjects", headers=headers,
                                json={"name": "Rae", "kind": "PROP"})

    def test_a_save_from_the_other_tab_is_refused(self):
        r = self.add(self.tab)
        self.assertEqual(r.status_code, 409)
        self.assertIn("One", r.json()["detail"])
        self.assertIn("Two", r.json()["detail"])
        self.assertEqual(self.client.get("/api/subjects").json(), [])

    def test_opening_its_production_again_lets_it_carry_on(self):
        r = self.client.post("/api/projects/activate", headers=self.tab,
                             json={"slug": "one"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.add(self.tab).status_code, 200)

    def test_the_shelf_still_opens_and_a_caller_with_no_tab_still_works(self):
        self.assertEqual(self.client.get(
            "/api/projects", headers=self.tab).status_code, 200)
        self.assertEqual(self.add({}).status_code, 200)

    def test_a_nonsense_production_is_refused_plainly(self):
        self.assertEqual(self.add({"X-Production": "..%2F.."}).status_code, 409)


class AnOldCopyNeverOverwritesANewerOne(Home):
    def test_a_stale_save_is_refused_and_a_fresh_one_lands(self):
        self.put(sheet())
        opened = self.client.get("/api/specs/HANGAR").json()
        url = "/api/specs/HANGAR?base=" + opened["version"]
        first = self.client.put(url, json={**opened["spec"], "scene": "newer"})
        self.assertEqual(first.status_code, 200)
        stale = self.client.put(url, json={**opened["spec"], "scene": "older"})
        self.assertEqual(stale.status_code, 409)
        self.assertEqual(store.get_spec("HANGAR")["scene"], "newer")
        again = self.client.put(
            "/api/specs/HANGAR?base=" + first.headers["x-sheet-version"],
            json={**first.json(), "scene": "newest"})
        self.assertEqual(again.status_code, 200)

    def test_a_locked_sheet_saves_its_unapproved_panels_only(self):
        two = sheet(status="APPROVED")
        two["panels"].append({**two["panels"][0], "id": "P02"})
        self.put(two, locked=True)
        self.take("HANGAR", "CAND-0001", status="APPROVED")
        for pid, code in ((1, 200), (0, 423)):
            doc = store.get_spec("HANGAR")
            doc["panels"][pid]["purpose"] = "edited"
            r = self.client.put("/api/specs/HANGAR", json=doc)
            self.assertEqual(r.status_code, code, r.text)
        self.assertTrue(store.spec_locked("HANGAR"))
        self.assertEqual([p["purpose"] for p in store.get_spec("HANGAR")["panels"]],
                         ["old brief", "edited"])

    def test_a_new_panel_never_takes_an_id_that_still_has_takes(self):
        self.put(sheet())
        self.take("HANGAR", "CAND-0001", panel_id="P02", status="APPROVED")
        self.assertEqual(store.add_panel("HANGAR", "New", "a brief")["id"], "P03")
        self.assertEqual(self.client.get(
            "/api/specs/HANGAR").json()["used_panel_ids"], ["P02"])


class AnApprovalRecordsWhatWasRendered(Home):
    def approve(self, **rec):
        self.put(sheet())
        self.take("HANGAR", "CAND-0001", **rec)
        doc = store.get_spec("HANGAR")
        doc["panels"][0]["purpose"] = "new brief"
        store.save_spec("HANGAR", doc)
        return generate.set_candidate_status(
            "HANGAR", "CAND-0001", "APPROVED")["approved_spec"]

    def test_an_edit_after_the_render_does_not_reach_the_record(self):
        kept = self.approve(rendered_spec=generate.approval_snapshot(sheet(), "P01"))
        self.assertEqual(kept["panel"]["purpose"], "old brief")

    def test_an_older_take_says_the_sheet_has_changed(self):
        self.assertTrue(self.approve()["sheet_changed_since_render"])

    def test_a_render_keeps_its_sheet_and_the_list_stays_small(self):
        self.put(sheet(), locked=True)

        def paint(provider, prompt, refs, size, aspect, out, **kw):
            from PIL import Image
            Image.new("RGB", (64, 36)).save(out)
            return ""
        with mock.patch.object(generate, "render_to", side_effect=paint), \
                mock.patch.object(generate, "_resolve_generation_inputs",
                                  return_value=(sheet(), sheet()["panels"][0], [])), \
                mock.patch.object(generate, "compile_panel_prompt", return_value="p"):
            rec = generate.generate_panel("HANGAR", "P01", [], "1K", "16:9", "openai")
        self.assertEqual(rec["rendered_spec"]["panel"]["purpose"], "old brief")
        row = self.client.get("/api/specs/HANGAR/candidates").json()[0]
        self.assertNotIn("rendered_spec", row)


class ADamagedTakeHidesOnlyItself(Home):
    def test_the_rest_of_the_panel_opens_and_the_page_names_it(self):
        self.put(sheet())
        self.take("HANGAR", "CAND-0001")
        (paths.BOARDS_DIR / "HANGAR" / "CAND-0002.json").write_bytes(b'{"candi')
        r = self.client.get("/api/specs/HANGAR/candidates")
        self.assertEqual([c["candidate_id"] for c in r.json()], ["CAND-0001"])
        # Cut off before its panel, then after it.
        got = lambda: self.client.get("/api/specs/HANGAR").json()["damaged"]
        self.assertEqual(got(), [{"candidate_id": "CAND-0002", "panel_id": "", "picture": False}])
        (paths.BOARDS_DIR / "HANGAR" / "CAND-0002.json").write_bytes(
            b'{"candidate_id": "CAND-0002", "panel_id": "P01", "st')
        (paths.BOARDS_DIR / "HANGAR" / "CAND-0002.png").write_bytes(b"x")
        self.assertEqual(got(), [{"candidate_id": "CAND-0002", "panel_id": "P01", "picture": True}])
        panels = (paths.ROOT / "app/static/panels.js").read_text(encoding="utf-8")
        self.assertIn("is damaged and was left out.", panels)

    def test_a_breakdown_says_when_an_older_revision_stayed_apart(self):
        self.put(sheet())
        for project, said in (("another-show", ""), (paths.ACTIVE_PROJECT, "take id collision")):
            revisions._SKIPPED[:] = [{"project": project, "base": "HANGAR",
                                      "reason": "take id collision"}]
            try:
                self.assertEqual(self.client.get("/api/specs/HANGAR").json()["separate"], said)
            finally:
                revisions._SKIPPED.clear()

    def test_every_record_is_written_whole_or_not_at_all(self):
        self.put(sheet())
        self.take("HANGAR", "CAND-0001")
        with mock.patch.object(store.os, "replace", side_effect=OSError("disk")):
            with self.assertRaises(OSError):
                generate.set_candidate_status("HANGAR", "CAND-0001", "REJECTED", "no")
        self.assertEqual(generate.get_candidate("HANGAR", "CAND-0001")["status"],
                         "CANDIDATE")


class TheScreenplayIsReadBeforeItIsReplaced(Home):
    def test_a_file_that_is_not_a_screenplay_leaves_the_draft_alone(self):
        store.set_screenplay("draft.txt", SCRIPT)
        before = store.load_app_state()["screenplay"]
        for name, body in (("holiday.png", b"\x89PNG\r\n"),
                           ("draft.txt", b"MZ\x00\x00\x00binary"),
                           ("draft.pdf", b"just words"),
                           ("scan.pdf", b"%PDF-1.4\nno text layer\n"),
                           ("draft.txt", b"   \n")):
            with self.assertRaises(ValueError, msg=name):
                store.set_screenplay(name, body)
            self.assertEqual(store.load_app_state()["screenplay"], before)
            self.assertIn("rocket", store.screenplay_text_cached())
        self.assertEqual((paths.SCREENPLAY_DIR / "draft.txt").read_bytes(), SCRIPT)
        self.assertEqual(sorted(p.name for p in paths.SCREENPLAY_DIR.iterdir()),
                         ["_extracted.txt", "draft.txt"])

    def test_a_better_draft_replaces_it(self):
        store.set_screenplay("draft.txt", SCRIPT)
        store.set_screenplay("draft two.txt", SCRIPT.replace(b"rocket", b"glider"))
        self.assertIn("glider", store.screenplay_text_cached())


class AFailedImportKeepsTheEarlierSafetyCopy(Home):
    def test_it(self):
        self.put(sheet())
        payload = backup.make_backup("", record=False)[0]
        first = backup.import_into("", payload)["safety_zip"]
        with mock.patch.object(backup, "_extract_members", side_effect=OSError("x")):
            with self.assertRaises(OSError):
                backup.import_into("", payload)
        self.assertTrue((self.tmp / first).exists())
        backup.import_into("", payload)
        self.assertEqual(len(list(self.tmp.glob("pre-import-*.zip"))), 1)


class TheWorldBuildKeepsWhatWasTypedMeanwhile(Home):
    def setUp(self):
        super().setUp()
        store.set_screenplay("draft.txt", SCRIPT)
        self.run_ = world_build._Run("", world_build._sha())

    def test_an_answer_given_while_the_model_thinks_wins(self):
        def think(_provider):
            self.client.put("/api/wizard/interview",
                            json={"texture": "mine", "notes": "keep me"})
            return {"proposals": {"texture": {"value": "theirs", "name": "T"},
                                  "cinematography": {"value": "low sun", "name": "L"}}}
        with mock.patch.object(world_build.wizard, "suggest_anchors", side_effect=think):
            world_build._step_anchors(self.run_)
        got = store.interview_answers()
        self.assertEqual((got["texture"], got["notes"], got["light"]),
                         ("mine", "keep me", "low sun"))

    def test_a_finished_bible_is_saved_even_when_the_production_was_switched(self):
        def draft(*_a, **_k):
            with paths.pinned():   # the switch happens in another request
                paths.set_project("elsewhere")
            return {"markdown": "# Paid for"}
        with mock.patch.object(world_build.wizard, "draft_bible", side_effect=draft):
            with paths.pinned(""):
                with self.assertRaises(world_build.Stopped):
                    world_build._step_bible(self.run_)
                self.assertIn("Paid for", bible.load_text())

    def test_a_bible_written_by_hand_meanwhile_stays(self):
        def draft(*_a, **_k):
            bible.save_document("# By hand")
            return {"markdown": "# By the model"}
        with mock.patch.object(world_build.wizard, "draft_bible", side_effect=draft), \
                mock.patch.object(world_build.wizard, "cover_bible",
                                  return_value={"added": [], "same_as": {}}):
            world_build._step_bible(self.run_)
        self.assertIn("By hand", bible.load_text())


if __name__ == "__main__":
    unittest.main()
