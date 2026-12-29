"""A world is a design language and its environments, linked and never merged.
Enforces PRODUCT_RULES rule 39."""
import _isolated  # noqa: F401

import json
import unittest

from app import locations, paths, store, wizard, worlds
from test_locations import Base as Place

READ = {
    "design_worlds": [
        {"name": "Frontier", "keywords": ["rust", "salvage"], "description": "Rusty."},
        {"name": "Order", "keywords": ["glass", "alloy"]},
        {"name": "Guild", "keywords": ["glass", "alloy"]}],
    "environments": [
        {"name": "WILDS", "notes": "rust and salvage", "locations": ["SHACK"]},
        {"name": "TOWERS", "notes": "glass and alloy", "locations": ["MEADOW"]}]}


class Worlds(Place):
    def setUp(self):
        super().setUp()
        store.save_wizard_analysis(json.loads(json.dumps(READ)))

    def by(self, name):
        return next(w for w in worlds.listing() if w["name"] == name)

    def test_only_a_clear_winner_is_joined(self):
        self.assertEqual(self.by("Frontier")["environments"], ["WILDS"])
        self.assertEqual((self.by("TOWERS")["language"], self.by("Order")["environments"]),
                         ("", []), "a tie is its own world")

    def test_the_read_itself_is_not_touched(self):
        worlds.listing()
        self.assertEqual(store.load_wizard_analysis(), READ)

    def test_a_new_read_changes_no_saved_link(self):
        was = worlds.listing()
        a = json.loads(json.dumps(READ))
        a["environments"][0].update(notes="glass and alloy")
        a["design_worlds"].append({"name": "Orbit", "keywords": []})
        store.save_wizard_analysis(a)
        now = worlds.listing()
        self.assertEqual(now[:len(was)], was)
        self.assertEqual([w["name"] for w in now[len(was):]], ["Orbit"])

    def test_a_location_takes_the_world_that_names_it_and_keeps_it(self):
        self.assertEqual(self.loc("Shack")["world"], self.by("Frontier")["id"])
        self.assertEqual(self.loc("Behind the Shack")["world"], "")
        a = json.loads(json.dumps(READ))
        a["environments"][0]["locations"], a["environments"][1]["locations"] = [], ["SHACK"]
        store.save_wizard_analysis(a)
        self.assertEqual(self.loc("Shack")["world"], self.by("Frontier")["id"])

    def test_a_world_the_user_cleared_stays_cleared(self):
        locations.save(self.loc("Shack")["id"], {"world": ""})
        self.assertEqual(self.loc("Shack")["world"], "")

    def test_merging_carries_the_links(self):
        gone = self.by("Frontier")["id"]
        self.loc("Shack")
        wizard.merge_language("language", "Frontier", "Order")
        kept = self.by("Order")
        self.assertEqual(kept["environments"], ["WILDS"])
        self.assertEqual(worlds.get(gone)["id"], kept["id"])
        self.assertEqual(self.loc("Shack")["world"], kept["id"])

    def test_the_user_can_move_an_environment(self):
        r = self.api.put("/api/worlds/link", json={"environment": "TOWERS",
                                                   "world": self.by("Order")["id"]})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.by("Order")["environments"], ["TOWERS"])
        self.assertNotIn("TOWERS", [w["name"] for w in worlds.listing()])


del Place

if __name__ == "__main__":
    unittest.main()
