"""Panel details offered the whole library: a character from another film
half and a base the scene never visits (user, 2026-12-28)."""
import _isolated  # noqa: F401
import unittest
from pathlib import Path
from unittest import mock

from app import scenes, store

ROOT = Path(__file__).resolve().parent.parent
REFS = [{"role": r, "status": "APPROVED"} for r in (
    "CHARACTER_LIKENESS — SAL CRAFT", "CHARACTER_LIKENESS — MARK PAYNE",
    "VEHICLE_GEOMETRY — GT40", "VEHICLE_GEOMETRY — GRM HOVER JET",
    "VEHICLE_GEOMETRY — PROSPECTOR", "PROP_REFERENCE — SAL'S CRYO-CHAMBER",
    "SCENE_REFERENCE — RESISTANCE BASE",
    "SCENE_REFERENCE — P02 SHACK IN THE MEADOW",
    "LOCATION_GEOMETRY — REPAIR SHOP", "COLOR_PALETTE")]
REFS.append({"role": "CHARACTER_LIKENESS — JAKE", "status": "PROVISIONAL"})


class TheLibraryIsTheScenes(unittest.TestCase):
    """rule 26"""

    def names(self, text="", location="", headings=("INT. ROOM – DAY",), cast=(), **spec):
        heads = [{"line": n, "heading": h} for n, h in enumerate(headings)]
        spec = {"specification_id": "X", "setting": {"location": location}, **spec}
        with mock.patch.object(scenes, "of_spec", return_value=heads), \
                mock.patch.object(scenes, "scene_text", return_value=text), \
                mock.patch.object(store, "list_references", return_value=REFS), \
                mock.patch.object(store, "list_subjects", return_value=list(cast)):
            return {x["name"]: x["kind"] for x in scenes.library_for(spec)}

    def test_only_what_the_scene_names(self):
        got = self.names("JAKE drives the GT40. A hoverjet banks.", "GT40",
                         ["INT. GT40 – DAY"])
        self.assertEqual(set(got), {"GT40", "GRM HOVER JET"})

    def test_a_place_is_listed_where_the_breakdown_is_set(self):
        chase = ["INT. GT40 – DAY", "INT. RESISTANCE BASE – CONFERENCE ROOM"]
        self.assertNotIn("RESISTANCE BASE", self.names("x", "GT40", chase))
        self.assertEqual(self.names("x", "RESISTANCE BASE")["RESISTANCE BASE"],
                         "LOCATION")
        self.assertIn("RESISTANCE BASE", self.names("x", "", chase))
        self.assertIn("P02 SHACK IN THE MEADOW", self.names("x", "SHACK"))
        self.assertNotIn("REPAIR SHOP", self.names("x", "WORKSHOP"))

    def test_two_headings_do_not_make_one_place(self):
        got = self.names("x", "", ["EXT. GRM BASE", "INT. RESISTANCE CAMP"])
        self.assertNotIn("RESISTANCE BASE", got)

    def test_a_name_is_a_name_not_a_word(self):
        got = self.names("The craft leaves a mark on the salt.")
        self.assertEqual(got, {})
        self.assertIn("SAL CRAFT", self.names("SAL steps in."))
        self.assertIn("MARK PAYNE", self.names("Mark waits."))

    def test_the_way_the_script_writes_it(self):
        self.assertIn("SAL'S CRYO-CHAMBER", self.names("The cryochamber seals."))

    def test_a_panel_can_bring_one_in(self):
        got = self.names(panels=[{"title": "", "purpose": "The Prospector lands",
                                  "required_objects": ["GT40 shifter"]}])
        self.assertEqual(set(got), {"PROSPECTOR", "GT40"})

    def test_unapproved_pictures_are_not_offered(self):
        self.assertNotIn("JAKE", self.names("JAKE runs."))

    def test_cast_with_pictures_count(self):
        cast = [{"name": "Tom McGuire", "kind": "CHARACTER", "ref_ids": ["R"]},
                {"name": "Vann", "kind": "CHARACTER", "ref_ids": []}]
        self.assertEqual(set(self.names("TOM meets VANN.", cast=cast)),
                         {"TOM MCGUIRE"})

    def test_a_cutaway_does_not_bring_its_people(self):
        """One breakdown, two scenes: the script of both is not the panels'."""
        two = ["EXT. SALT PAN", "INT. RESISTANCE BASE"]
        self.assertEqual(self.names("MARK PAYNE paces.", "SALT PAN", two), {})
        self.assertIn("MARK PAYNE", self.names("MARK PAYNE paces.", "SALT PAN", two[:1]))
        self.assertIn("MARK PAYNE", self.names("", "SALT PAN", two, scene="MARK PAYNE paces."))

    def test_a_word_two_things_share_names_neither(self):
        trucks = [{"role": f"VEHICLE_GEOMETRY — {n}", "status": "APPROVED"}
                  for n in ("FARM LIGHT TRUCK", "FARM HEAVY TRUCK")]
        with mock.patch(__name__ + ".REFS", trucks):
            self.assertEqual(self.names("A truck idles."), {})
            self.assertEqual(set(self.names("The light truck idles.")), {"FARM LIGHT TRUCK"})
        with mock.patch(__name__ + ".REFS", trucks[:1]):
            self.assertEqual(set(self.names("A truck idles.")), {"FARM LIGHT TRUCK"})

    def test_it_knows_no_production(self):
        """Any film: the rule reads names, and holds none of its own."""
        src = (ROOT / "app/scenes.py").read_text(encoding="utf-8").lower()
        self.assertNotIn("beltminer", src)
        refs = [{"role": r, "status": "APPROVED"} for r in (
            "CHARACTER_LIKENESS — ELEANOR VANCE", "PROP_REFERENCE — BRASS TELESCOPE",
            "LOCATION_GEOMETRY — LIGHTHOUSE", "VEHICLE_GEOMETRY — ROWING BOAT")]
        with mock.patch(__name__ + ".REFS", refs):
            got = self.names("ELEANOR lifts the telescope.", "LIGHTHOUSE", ["INT. LIGHTHOUSE – NIGHT"])
        self.assertEqual(set(got), {"ELEANOR VANCE", "BRASS TELESCOPE", "LIGHTHOUSE"})

    def test_the_page_uses_this_list(self):
        js = (ROOT / "app/static/breakdown.js").read_text(encoding="utf-8")
        self.assertIn("library: got.library", js)
        self.assertIn("new Set(b.library.map(", js)
        self.assertNotIn("libraryOf", js)


if __name__ == "__main__":
    unittest.main()
