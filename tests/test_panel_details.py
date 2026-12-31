"""Panel details, as redesigned 2026-12-28: one list of what the panel must
include, each object with what it rests on."""
import _isolated  # noqa: F401  (first: throwaway home, no shell API keys)

import shutil
import unittest

from test_breakdown_page import SHEET, run

PANEL = SHEET[SHEET.index("function openPanelDetails"):]


@unittest.skipUnless(shutil.which("node"), "node not installed")
class WhatMustBeIncluded(unittest.TestCase):
    def test_every_object_and_every_citation_appears_once(self):
        got = run("""const r = (object, source) => ({ row: { object, source }, from: 0 });
          return includedRows(["Lamp", "Stove"], [r("lamp", "a"), r("LAMP", "b"), r("Ghost", "c")])
            .map(m => [m.name, m.n, m.rows.map(x => x.row.source)]);""")
        self.assertEqual(got, [["Lamp", 0, ["a", "b"]], ["Stove", 1, []], ["Ghost", -1, ["c"]]])

    def test_only_the_scripts_words_are_set_as_script(self):
        got = run("""const c = (evidence_class, source, quote) => citationOf({ evidence_class, source, quote });
          return [c("SCRIPT_EXPLICIT", "EXT. PIER – DAY: “The gulls lift.”"),
                  c("SCRIPT_EXPLICIT", "“A rope hangs slack.”"),
                  c("SCRIPT_EXPLICIT", "The boat rocks.", "The boat rocks."),
                  c("SCRIPT_EXPLICIT", "Ana is by the rail, then: “the tide.”"),
                  c("STRONG_INFERENCE", "suggested by script"),
                  c("USER_DIRECTED", "User direction")].map(x => [x.where, x.quote, x.note]);""")
        self.assertEqual(got, [
            ["EXT. PIER – DAY", "“The gulls lift.”", ""],
            ["", "“A rope hangs slack.”", ""],
            ["", "“The boat rocks.”", ""],
            ["Ana is by the rail, then", "“the tide.”", ""],
            ["", "", "suggested by script"],
            ["", "", ""]])

    def test_the_field_lists_the_scene_then_searches_everything(self):
        got = run("""const b = sheet({ library: [{ name: "Boat" }], refs: [],
            subjects: [{ name: "Boat", kind: "VEHICLE" }, { name: "Stove", kind: "PROP" }] });
          const names = (q, has = () => false) => suggestObjects(b, q, has).map(x => [x.name, !!x.typed]);
          return [names(""), names("sto"), names("stove"), names("", () => true)];""")
        self.assertEqual(got, [[["Boat", False]], [["sto", True], ["Stove", False]],
                               [["Stove", False]], []])

    def test_a_suggestion_is_only_from_the_script_when_the_scene_was_found(self):
        self.assertIn('addObject(x.object, x.from === "screenplay" ? x.quote : "")', PANEL)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class NothingChangedMeansNothingToSave(unittest.TestCase):
    def test_order_and_empty_fields_are_not_a_change(self):
        got = run("""return [saysSame({ a: 1, b: { d: "", c: 2 } }) === saysSame({ b: { c: 2 }, a: 1 }),
                             saysSame({ a: 1 }) === saysSame({ a: 2 })];""")
        self.assertEqual(got, [True, False])


@unittest.skipUnless(shutil.which("node"), "node not installed")
class WhichTakeIsShown(unittest.TestCase):
    def test_the_newest_still_in_the_running(self):
        """The first take made was shown, even once it had been rejected."""
        got = run("""const t = (...s) => sheet({ takes: s.map((status, i) =>
            ({ candidate_id: "C" + i, panel_id: "P01", status })) });
          return [t("REJECTED", "CANDIDATE", "CANDIDATE", "REJECTED"), t("CANDIDATE", "APPROVED", "CANDIDATE"),
                  t("REJECTED", "REJECTED"), t()].map(b => takeOf(b, "P01")?.candidate_id ?? null);""")
        self.assertEqual(got, ["C2", "C1", "C1", None])


class ALockedPanel(unittest.TestCase):
    def test_it_offers_to_withdraw_and_never_to_unlock(self):
        self.assertIn("/unapprove`", PANEL)
        self.assertIn("for (const c of approved())", PANEL)
        self.assertNotIn("unlockSheet", PANEL)

    def test_the_old_words_are_gone(self):
        for gone in ("Purpose", "Required objects", "Forbidden objects", "— free —", "— light —",
                     "Cited evidence", "Add your direction", "Close without saving",
                     "Frozen by", "Also revise", "Open in 04 Panels", "Open in Panels", "Use the scene"):
            self.assertNotIn(gone, PANEL)


if __name__ == "__main__":
    unittest.main()
