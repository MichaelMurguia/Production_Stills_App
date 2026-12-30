"""A world is a design language and its environments, linked and never merged.
Enforces PRODUCT_RULES rule 40."""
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


class TheWorldReachesPanels(Place):
    """rule 34: only where the breakdown says nothing; rule 36: never by surprise."""

    def setUp(self):
        super().setUp()
        read = json.loads(json.dumps(READ))
        for e, w in (("WILDS", "Frontier"), ("TOWERS", "Order")):
            next(x for x in read["environments"] if x["name"] == e)["notes"] = " ".join(
                next(x for x in read["design_worlds"] if x["name"] == w)["keywords"])
        read["design_worlds"].pop()         # no tie: TOWERS belongs to Order
        store.save_wizard_analysis(read)
        paths.BIBLE.write_text("""# Bible

## Rendering Language

Painted.

## Order

White glass everywhere.

## Frontier

Rust everywhere.

## Environments

### WILDS

Wet pines.

### TOWERS

Thin air.
""", encoding="utf-8")
        self.shack = self.loc("Shack")["id"]
        self.order = next(w for w in worlds.listing() if w["name"] == "Order")["id"]

    def set_up(self):
        locations.save(self.shack, {"description": "Tin."})

    def test_it_gives_a_breakdown_with_no_look_both(self):
        self.sheet()
        self.assertNotIn("Wet pines.", self.prompt(), "not set up changes nothing")
        self.set_up()
        p = self.prompt()
        self.assertIn("Rust everywhere.", p)
        self.assertIn("Wet pines.", p)
        self.assertNotIn("White glass", p)

    def test_a_look_of_its_own_is_never_added_to(self):
        for more in ({"design_languages": ["Order"]}, {"environments": []},
                     {"design_languages": [], "environments": []}):
            self.sheet(**more)
            before = locations.look(store.get_spec("A"), {})
            self.set_up()
            self.assertEqual(locations.look(store.get_spec("A"), {}), before)
            self.assertNotIn("Wet pines.", self.prompt())

    def test_the_panel_still_wins(self):
        spec = self.sheet()
        self.set_up()
        spec["panels"][0].update(design_languages=["Order"], environment="TOWERS")
        store._atomic_write_json(paths.SPECS_DIR / "A.json", spec)
        p = self.prompt()
        self.assertIn("White glass", p)
        self.assertIn("Thin air.", p)
        self.assertNotIn("Rust everywhere.", p)

    def test_the_page_offers_what_the_render_uses(self):
        """The first save writes these in, so a guess here would replace it."""
        self.sheet()
        self.set_up()
        got = self.api.get("/api/specs/A").json()["bible_inferred"]
        self.assertEqual((got["design_languages"], got["environments"]), (["Frontier"], ["WILDS"]))

    def test_another_world_waits_for_a_yes(self):
        self.sheet()
        self.sheet("B", design_languages=["Frontier"], environments=[])
        self.set_up()
        locations.save(self.shack, {"world": self.order})
        self.assertIn("Rust everywhere.", self.prompt())
        self.assertTrue(locations.of_spec("A")[0]["changed"])
        self.assertFalse(locations.of_spec("B")[0]["changed"], "it never used the world")
        locations.set_here("A", self.shack, {"accept": True})
        self.assertIn("White glass", self.prompt())

    def test_a_version_kept_before_worlds_were_in_it_keeps_its_world(self):
        self.sheet()
        self.set_up()
        locations.save(self.shack, {"description": "Brick."})
        d = json.loads(paths.LOCATIONS.read_text("utf-8"))
        for r in d["locations"]:
            for h in r["history"]:
                h.pop("world", None)
        store._atomic_write_json(paths.LOCATIONS, d)
        locations.save(self.shack, {"world": self.order})
        p = self.prompt()
        self.assertIn("Rust everywhere.", p)
        self.assertIn("Tin.", p)


del Place

if __name__ == "__main__":
    unittest.main()
