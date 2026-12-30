"""A breakdown from its first save to its deletion: nothing is lost, nothing
is left for the next one, and no order of steps ends where the user cannot
go on. Each case went wrong before 2026-12-29."""
from __future__ import annotations

import _isolated  # noqa: F401 — throwaway home, no real keys

import copy
import json
import unittest
from unittest import mock

from test_saved_work_is_protected import Home

from app import (autofill, generate, insights, locations, main, paths, revisions,
                 scene_images, scenes, store)

DRAFT = ("INT. SHACK - NIGHT\n\nCharlie turns the coupling over in the lamplight.\n\n"
         "EXT. MEADOW - DUSK\n\nA drone holds still above the tall grass.\n")


def row(pid, obj, **more):
    return {"object_id": "OBJ-001", "panel_id": pid, "object": obj, "source": "s",
            "evidence_class": "USER_DIRECTED", "status": "PASS", **more}


def sheet(sid="HANGAR", objects=("truck", "lamp", "rope"), **more):
    ids = [f"P{n + 1:02d}" for n in range(len(objects))]
    return {"specification_id": sid, "project": "x", "subject": sid, "status": "DRAFT",
            "mode": "CANON_EXTRACTION", "board_type": "SCENE", "revision": 1, "scene": "first",
            "canon_sources": [{"id": "S"}], "forbidden_elements": [],
            "canon_budget": {"weak_inference_max": 2, "unsupported_max": 0},
            "panels": [{"id": p, "title": p, "purpose": "x", "required_objects": [o]}
                       for p, o in zip(ids, objects)],
            "layout": {"panels": [{"id": p, "allocation_percent": a}
                                  for p, a in zip(ids, (50, 25, 25))]},
            "evidence_ledger": [row(p, o) for p, o in zip(ids, objects)], **more}


class Life(Home):
    def approve(self, sid="HANGAR"):
        return self.client.post(f"/api/specs/{sid}/approve")

    def save(self, doc):
        return self.client.put(f"/api/specs/{doc['specification_id']}", json=doc)

    def sheet_now(self, sid="HANGAR"):
        return self.client.get(f"/api/specs/{sid}").json()


class ADeletedBreakdownIsGone(Life):
    def test_its_notes_and_board_do_not_reach_the_next_one(self):
        self.put(sheet(), locked=True)
        self.put(sheet("OTHER"), locked=True)
        generate.save_note("HANGAR", "P01", "bigger jet, more dust")
        generate.save_note("OTHER", "P01", "keep this")
        mine = self.client.post("/api/specs/HANGAR/arrange").json()["sheet_id"]
        other = self.client.post("/api/specs/OTHER/arrange").json()["sheet_id"]
        self.assertEqual(self.client.delete("/api/specs/HANGAR").status_code, 200)
        self.put(sheet(objects=("cat",)), locked=True)
        self.assertEqual(generate.rejection_feedback("HANGAR", "P01"), [])
        self.assertEqual(generate.rejection_feedback("OTHER", "P01"), ["keep this"])
        self.assertFalse((paths.SHEETS_DIR / f"{mine}.json").exists())
        self.assertTrue((paths.SHEETS_DIR / f"{other}.json").exists())

    def test_they_stay_while_another_revision_does(self):
        self.put(sheet(), locked=True)
        generate.save_note("HANGAR", "P01", "more dust")
        store.revise_spec("HANGAR")
        store.delete_spec("HANGAR_R2")
        self.assertEqual(generate.rejection_feedback("HANGAR", "P01"), ["more dust"])


class APaidDraftIsKept(Life):
    def draft(self, sid):
        """Another tab takes the name while the model is reading."""
        def reads(*a):
            self.put(sheet(sid))
            return copy.deepcopy(sheet("x")), "m"
        store.set_screenplay("d.txt", DRAFT.encode())
        with mock.patch.object(autofill, "_draft", reads), \
                mock.patch.object(main, "_require_production_design", lambda: None), \
                mock.patch.object(scene_images, "start", lambda sid: None):
            return self.client.post("/api/specs/autofill", json={
                "specification_id": sid, "prompt": "INT. SHACK - NIGHT", "board_type": "SCENE",
                "scene_line": 0, "scene_heading": "INT. SHACK - NIGHT"})

    def test_it_takes_the_next_free_number(self):
        self.put(sheet("SHACK_V002"))
        got = self.draft("SHACK_V001")
        self.assertEqual(got.status_code, 200, got.text)
        self.assertEqual(got.json()["specification_id"], "SHACK_V003")
        self.assertIsNotNone(store.get_spec("SHACK_V003"))
        self.assertEqual([x["line"] for x in scenes.links()["SHACK_V003"]], [0])

    def test_a_name_with_no_number_gets_one(self):
        self.assertEqual(self.draft("SHACK").json()["specification_id"], "SHACK_V002")


class ItsSceneIsFoundAgain(Life):
    def setUp(self):
        super().setUp()
        self.write(DRAFT)
        self.put(sheet(evidence_ledger=[row("P01", "truck",
                 evidence_class="SCRIPT_EXPLICIT",
                 quote="A drone holds still above the tall grass.")]))
        self.assertEqual(self.where(), ["EXT. MEADOW - DUSK"])

    def write(self, text):
        store.set_screenplay("d.txt", text.encode())
        insights._text_cache.clear()

    def where(self):
        return [x["heading"] for x in scenes.links()["HANGAR"]]

    def test_when_only_its_heading_changed(self):
        self.write(DRAFT.replace("MEADOW - DUSK", "MEADOW - DAWN"))
        self.assertEqual(self.where(), ["EXT. MEADOW - DAWN"])

    def test_when_it_was_cut_and_put_back(self):
        self.write(DRAFT[:DRAFT.index("EXT.")])
        self.assertEqual(self.where(), [])
        self.write(DRAFT)
        self.assertEqual(self.where(), ["EXT. MEADOW - DUSK"])


class ADeletedPanelLeavesNoShare(Life):
    def test_the_sheet_can_be_approved_again(self):
        self.put(sheet(), locked=True)
        self.take("HANGAR", "CAND-0001", status="APPROVED")
        doc = store.get_spec("HANGAR")
        doc["panels"].pop()
        doc["evidence_ledger"].pop()
        self.assertEqual(self.save(doc).status_code, 200)
        self.assertEqual(len(store.get_spec("HANGAR")["layout"]["panels"]), 3,
                         "a take holds the layout")
        generate.unapprove_candidate("HANGAR", "CAND-0001")
        store.unlock_spec("HANGAR")
        doc = store.get_spec("HANGAR")
        doc["layout"]["panels"][0]["allocation_percent"] = 75
        self.assertEqual(self.save(doc).status_code, 200)
        got = self.approve()
        self.assertEqual(got.status_code, 200, got.text)


class AnApprovalHoldsItsOwnPanel(Life):
    def setUp(self):
        super().setUp()
        self.put(sheet(objects=("truck", "truck", "rope")), locked=True)
        self.take("HANGAR", "CAND-0001", status="APPROVED")
        self.doc = store.get_spec("HANGAR")

    def test_another_panel_with_the_same_object_is_free(self):
        self.doc["panels"].pop(1)
        self.doc["evidence_ledger"].pop(1)
        self.assertEqual(self.save(self.doc).status_code, 200)
        self.doc["panels"][1]["required_objects"].append("truck")
        self.doc["evidence_ledger"].append(row("P03", "truck"))
        self.assertEqual(self.save(self.doc).status_code, 200)

    def test_a_row_with_no_panel_still_counts_for_its_object(self):
        self.doc["evidence_ledger"].append(row("", "Truck"))
        self.assertEqual(self.save(self.doc).status_code, 423)

    def test_a_draft_holds_it_as_well(self):
        store._atomic_write_json(paths.SPEC_LOCKS, {})
        self.doc["status"] = "DRAFT"
        self.doc["panels"][0]["purpose"] = "changed under the take"
        self.assertEqual(self.save(self.doc).status_code, 423)
        self.doc["panels"][0]["purpose"] = "x"
        self.doc["panels"][1]["purpose"] = "free"
        self.assertEqual(self.save(self.doc).status_code, 200)


class WhatHoldsItIsSaidFirst(Life):
    def test_an_approved_board_is_named_and_can_be_withdrawn(self):
        self.put(sheet(), locked=True)
        self.take("HANGAR", "BOARD-0001", status="APPROVED", panel_id="BOARD",
                  kind="assembled_board")
        held = [{"candidate_id": "BOARD-0001", "panel_id": "BOARD"}]
        self.assertEqual(self.sheet_now()["approved"], held)
        self.assertEqual(self.client.get("/api/specs").json()[0]["approved"], held)
        self.assertEqual(self.client.post("/api/specs/HANGAR/unlock").status_code, 423)
        self.assertEqual(self.client.post(
            "/api/specs/HANGAR/candidates/BOARD-0001/unapprove").status_code, 200)
        self.assertEqual(self.sheet_now()["approved"], [])
        self.assertEqual(self.client.post("/api/specs/HANGAR/unlock").status_code, 200)

    def test_every_refusal_of_an_approval_comes_with_the_sheet(self):
        def bare(d):
            d["panels"][0].update(purpose="", required_objects=[])

        def included(cls):
            return lambda d: d["evidence_ledger"][1].update(evidence_class=cls)
        for change, panels in ((bare, ["P01"]), (included("UNSUPPORTED"), ["P02"]),
                               (included("PROPOSED_NOT_CANON"), ["P02"])):
            doc = sheet()
            change(doc)
            self.put(doc)
            self.assertEqual([x["panels"] for x in self.sheet_now()["blocked"]], [panels])
            self.assertEqual(self.approve().status_code, 422)
        self.put({**doc, "mode": "DESIGN_EXPLORATION"})
        self.assertEqual(self.sheet_now()["blocked"], [])
        self.assertEqual(self.approve().status_code, 200)

    def test_capitals_do_not_make_it_another_object(self):
        doc = sheet()
        doc["evidence_ledger"][0]["object"] = "Truck"
        self.put(doc)
        self.assertEqual(insights.evidence_gaps(doc), [])
        self.assertEqual(self.approve().status_code, 200)


class RevisionsBecomeOne(Life):
    def test_what_the_newest_said_and_showed_comes_along(self):
        store.set_screenplay("d.txt", DRAFT.encode())
        self.put(sheet(setting={"location": "SHACK"}), locked=True)
        lid = next(x["id"] for x in locations.names() if x["name"] == "Shack")
        locations.set_here("HANGAR", lid, {"only": "whole"})
        store.revise_spec("HANGAR")
        self.assertEqual(locations.of_spec("HANGAR_R2")[0]["only"], "whole",
                         "a revision starts with what the one before it said")
        locations.set_here("HANGAR_R2", lid, {"only": "roof gone"})
        saved = json.loads(paths.SCENE_LINKS.read_text("utf-8"))
        saved["HANGAR_R2"] = [{"line": 4, "heading": "EXT. MEADOW - DUSK"}]
        store._atomic_write_json(paths.SCENE_LINKS, saved)
        old = paths.SCENE_IMAGES_DIR
        (old / "history").mkdir(parents=True)
        for sid in ("HANGAR", "HANGAR_R2"):
            scene_images._image(sid).write_bytes(sid.encode())
            store._atomic_write_json(old / f"{sid}.json", {"prompt": sid})
        (old / "history" / "HANGAR_R2--20261201000000-000.png").write_bytes(b"older")
        doc = store.get_spec("HANGAR_R2")
        self.put(doc, locked=True)

        revisions.consolidate("HANGAR")
        links = json.loads(paths.LOCATION_LINKS.read_text("utf-8"))
        self.assertEqual(list(links), ["HANGAR"])
        self.assertEqual(links["HANGAR"]["only"], {lid: "roof gone"})
        self.assertEqual([x["line"] for x in scenes.links()["HANGAR"]], [4])
        self.assertEqual(scene_images._image("HANGAR").read_bytes(), b"HANGAR_R2")
        self.assertEqual(scene_images._record("HANGAR"), {"prompt": "HANGAR_R2"})
        kept = scene_images.kept._history("HANGAR", old)
        self.assertEqual({p.read_bytes() for p in kept}, {b"HANGAR", b"older"})
        self.assertEqual([p for p in old.rglob("HANGAR_R2*")], [])


class TheListSaysWhoseBoardItIs(Life):
    def test_a_name_that_ends_like_a_revision_is_its_own(self):
        self.put(sheet("DECK_R2"))
        self.put(sheet("HANGAR"), locked=True)
        store.revise_spec("HANGAR")
        got = {s["specification_id"]: s["base_id"] for s in self.client.get("/api/specs").json()}
        self.assertEqual(got, {"DECK_R2": "DECK_R2", "HANGAR": "HANGAR", "HANGAR_R2": "HANGAR"})


del Home        # imported for its setUp, not to run here


if __name__ == "__main__":
    unittest.main()
