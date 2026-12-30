"""Locations in a breakdown, on a panel and in Take settings. Enforces
PRODUCT_RULES rule 39. Runs the pages' own code in node."""
import _isolated  # noqa: F401  (first: throwaway home, no shell API keys)

import unittest

from test_panels_screen import SHEET, _const, node, run

PLACE = """
const shack = (more = {}) => ({ id: "L1", name: "Shack", set_up: true, only: "", changed: false,
  pictures: ["R1", "R2", "R3", "R4"], from: "L1", scenes: 2, panels: 0, ...more });
const refs = ["R1", "R2", "R3", "R4"].map(id => ref(id, "LOCATION_GEOMETRY — SHACK"))
  .concat(ref("J1", "PROP_REFERENCE — GRM HOVER JET"));
const placed = (l, more = {}) => { room({ refs, places: { locations: [], panels: { P01: { now: l, same: l } } }, ...more });
  return panelRoom.spec.panels[0]; };
"""


@node
class TakeSettings(unittest.TestCase):
    def go(self, body):
        return run(PLACE + body)

    def test_the_places_pictures_come_by_themselves(self):
        got = self.go("""const p = placed(shack());
          return [cardsOf(p).map(g => [g.name, g.ids.length, !!g.place, groupOn(p, g)]), refsFor(p), settingsLine(p).text]""")
        self.assertEqual(got[0], [["Shack", 3, True, True], ["SHACK", 1, False, False],
                                  ["GRM HOVER JET", 1, False, True]])
        self.assertEqual(got[1], ["J1"])                 # the server adds the place's own
        self.assertIn("2 references", got[2])

    def test_one_not_set_up_changes_nothing(self):
        got = self.go("""const p = placed(shack({ set_up: false }));
          return cardsOf(p).map(g => [g.name, g.ids.length, !!g.place])""")
        self.assertEqual(got, [["SHACK", 4, False], ["GRM HOVER JET", 1, False]])

    def test_one_turned_off_is_sent_as_off(self):
        got = self.go("""const p = placed(shack()); p.ref_ids = ["J1", "-R2"];
          const g = placeGroup(p);
          const some = [groupOn(p, g), picturesOf(p, g), refsFor(p)];
          p.ref_ids = ["J1", "-R1", "-R2", "-R3"];
          return [...some, groupOn(p, g)]""")
        self.assertEqual(got, [True, ["R1", "R3"], ["J1", "-R2"], False])

    def test_they_do_not_follow_a_panel_that_moves(self):
        """What rode for the place is not the user's own choice."""
        got = self.go("""const last = { ...takes("CANDIDATE")[0], references: [{ id: "R1", role: "", location: true }, { id: "R4", role: "" }] };
          const p = placed({ ...shack(), id: "L2", name: "Village", pictures: [], set_up: false }, { takes: [last] });
          const only = refs.filter(r => r.id !== "R4"); const mine = refsFor(p);
          last.references.pop(); return [mine, refsFor(p)]""")
        self.assertIn("R4", got[0])
        self.assertEqual(got[1], ["J1"])

    def test_an_approved_take_says_where_it_was_made(self):
        got = self.go("""const t = { ...takes("APPROVED")[0], location: { id: "L9", name: "Old Mill", version: 1, only: "" } };
          const text = h => h.replace(/<[^>]+>/g, " ").replace(/\\s+/g, " ").trim();
          const p = placed(shack(), { takes: [t] });
          return [text(placeHtml(p)), text(placeHtml(placed(shack({ only: "Roof gone" })))), text(placeHtml(placed(shack()))), placeHtml(placed(null))]""")
        self.assertEqual(got, ["Location Old Mill The approved take was made here",
                               "Location Shack Changed for this breakdown: Roof gone",
                               "Location Shack From Production Design", ""])


@node
class TheStrip(unittest.TestCase):
    def strip(self, locations, more=""):
        return run(PLACE + _const("placesHtml") + f"""
          const html = placesHtml({{ places: {{ locations: {locations} }} {more} }});
          return [html.replace(/<[^>]+>/g, "|").replace(/\\s+/g, " ").split("|").map(x => x.trim()).filter(Boolean),
                  (html.match(/data-lid/g) || []).length]""")

    def test_what_each_state_offers(self):
        for state, want, never in (
                ("shack()", ["2 scenes here", "Open location", "Change it here only", "Use another"], ["Location changed"]),
                ("shack({ set_up: false })", ["2 scenes here, not set up yet", "Set up this location", "Use another"],
                 ["Change it here only", "Open location"]),
                ("shack({ only: 'Roof gone' })", ["Roof gone", "Edit this change"], ["Change it here only"]),
                ("shack({ changed: true })", ["Location changed", "Use the changes"], []),
                ("shack({ from: '', scenes: 0, panels: 1 })", ["1 panel here"], ["Use another"])):
            words, _ = self.strip(f"[{state}]")
            with self.subTest(state):
                self.assertEqual(words[0], "LOCATION")
                self.assertEqual([w for w in want if w not in words], [])
                self.assertEqual([w for w in never if w in words], [])

    def test_more_than_four_shows_three_and_a_study_shows_none(self):
        five = "Array.from({ length: 5 }, () => shack())"
        words, cards = self.strip(five)
        self.assertEqual((cards, "Show all 5" in words), (3, True))
        words, cards = self.strip(five, ", allShown: true")
        self.assertEqual((cards, "Show fewer" in words), (5, True))
        self.assertEqual(self.strip("[]"), [[], 0])

    def test_every_window_has_an_address(self):
        for key in ("change-${l.id}", "replace-${l.id}"):
            self.assertGreaterEqual(SHEET.count(f"MODAL_OPENERS[`{key}`]"), 1)


if __name__ == "__main__":
    unittest.main()
