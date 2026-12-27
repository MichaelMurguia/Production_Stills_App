"""The location list reads in acts, chronologically (user 2026-08-16:
"LOCATION list should be divided into 3 acts if they can be derived from
the screenplay, title it. If not, just call it Act I, Act II, Act III
without the title", then "chronological order and show 5 per act with an
expand button").

A screenplay that MARKS its acts gets its own divisions and its own
titles — that is the author's structure. Most features do not mark them,
so the fallback is the standard three-act split by scene position,
unnamed: `ACT I` with no title is honest, while a title we invented is a
claim about the script we cannot support."""
from __future__ import annotations

import _isolated  # noqa: F401 — throwaway home, no real keys

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import insights  # noqa: E402

JS = (ROOT / "app/static/app.js").read_text(encoding="utf-8")
SRC = (ROOT / "app/insights.py").read_text(encoding="utf-8")


def scenes(text: str):
    lines = text.splitlines()
    return lines, [{"line": i} for i, l in enumerate(lines)
                   if l.strip().startswith(("INT.", "EXT."))]


MARKED = "\n".join([
    "ACT ONE - THE FALL", "",
    "INT. SHACK - DAY", "action", "",
    "EXT. RIDGE - DAY", "action", "",
    "ACT TWO - THE LONG ROAD", "",
    "INT. TRUCK - NIGHT", "action", "",
    "EXT. CANYON - DUSK", "action", "",
    "ACT THREE - TERRA NOVA", "",
    "EXT. LAUNCH SITE - DAWN", "action", "",
])

PLAIN = "\n".join(
    f"INT. PLACE {i} - DAY\naction\n" for i in range(20))


class TheAuthorsStructureWins(unittest.TestCase):
    def test_marked_acts_keep_their_own_titles(self):
        r = insights._acts(*scenes(MARKED))
        self.assertTrue(r["derived"])
        self.assertEqual([a["roman"] for a in r["acts"]], ["I", "II", "III"])
        self.assertEqual([a["title"] for a in r["acts"]],
                         ["THE FALL", "THE LONG ROAD", "TERRA NOVA"])

    def test_each_act_owns_a_scene_range(self):
        r = insights._acts(*scenes(MARKED))
        spans = [(a["start"], a["end"]) for a in r["acts"]]
        self.assertEqual(spans, [(0, 2), (2, 4), (4, 5)])
        for a, b in zip(spans, spans[1:]):
            self.assertEqual(a[1], b[0], "no gap, no overlap")

    def test_roman_numerals_and_digits_are_read_too(self):
        for head in ("ACT I", "ACT 1", "ACT ONE"):
            body = f"{head}\n\nINT. A - DAY\nx\n\nACT II\n\nINT. B - DAY\nx\n"
            self.assertTrue(insights._acts(*scenes(body))["derived"], head)


class WithoutMarkersItSaysSoRatherThanInventing(unittest.TestCase):
    def test_the_standard_split_unnamed(self):
        r = insights._acts(*scenes(PLAIN))
        self.assertFalse(r["derived"])
        self.assertEqual([a["roman"] for a in r["acts"]], ["I", "II", "III"])
        self.assertEqual([a["title"] for a in r["acts"]], ["", "", ""])

    def test_it_is_the_conventional_quarter_half_quarter(self):
        r = insights._acts(*scenes(PLAIN))
        self.assertEqual([(a["start"], a["end"]) for a in r["acts"]],
                         [(0, 5), (5, 15), (15, 20)])

    def test_a_marker_inside_prose_is_not_a_division(self):
        body = "INT. A - DAY\nHe said ACT ONE was fine.\nx\n"
        self.assertFalse(insights._acts(*scenes(body))["derived"])

    def test_a_word_starting_with_act_is_not_a_marker(self):
        body = "ACTION MOVIE\n\nINT. A - DAY\nx\n"
        self.assertFalse(insights._acts(*scenes(body))["derived"])

    def test_an_empty_screenplay_still_returns_three_acts(self):
        r = insights._acts([], [])
        self.assertEqual(len(r["acts"]), 3)
        self.assertFalse(r["derived"])


class TheListIsChronological(unittest.TestCase):
    def test_ordered_by_first_appearance_not_by_size(self):
        """Scene COUNT answered "which location is biggest" — a different
        question from the one a location list is asked, which is where the
        story goes."""
        self.assertIn('key=lambda x: x["first_line"]', SRC)
        self.assertNotIn('key=lambda x: -x["scenes"]', SRC)

    def test_a_location_belongs_to_the_act_it_enters_the_story_in(self):
        self.assertIn('"act": act_of(g["first_line"])', SRC)
        i = SRC.index("def act_of(")
        self.assertIn('a["start"] <= i < a["end"]', SRC[i:i + 300])

    def test_the_payload_carries_the_acts_and_their_provenance(self):
        self.assertIn('"acts": act_info["acts"]', SRC)
        self.assertIn('"acts_derived": act_info["derived"]', SRC)


class FivePerActWithAnExpand(unittest.TestCase):
    def body(self):
        i = JS.index("// Grouped by ACT")
        return JS[i:JS.index("// Flat (plan P4)", i)]   # the whole act-grouped branch

    def test_it_groups_on_the_acts_the_server_derived(self):
        b = self.body()
        self.assertIn("wizCov?.acts", b)
        self.assertIn("g.act === a.n", b)

    def test_the_heading_carries_the_title_only_when_there_is_one(self):
        b = self.body()
        self.assertIn("a.title ?", b, "no title, no dash")

    def test_a_tab_shows_its_whole_act_and_a_search_keeps_the_cap(self):
        """2026-10-04: the acts are tabs, so a tab has the room for every
        location in its act. A search reads across acts and keeps the
        app's one capping rule."""
        b = self.body()
        self.assertIn("capList(locs, g.key, { searching: true })", b)
        self.assertIn("{ shown: locs, hidden: 0, capped: false }", b)
        self.assertIn("capRow(g.key", b)
        self.assertIn("const LOC_CAP = 5;", JS)

    def test_the_head_keeps_only_what_is_true_of_the_whole_strip(self):
        """D1 (RULE_PASS_2 D, 2026-08-18): the provenance was one string in
        the head covering all three acts, while each heading read the same
        whether the screenplay printed the title or a model proposed it.
        Position alone does not disclose, and a head three groups above the
        thing it describes discloses less than position."""
        b = self.body()
        self.assertNotIn("FIVE SHOWN PER ACT", b, "a tab shows its whole act")
        self.assertNotIn("NAMES FROM THE SCENE SCAN", b)

    def test_a_location_with_no_scene_is_a_register_not_an_act(self):
        """D4: it has no act because it has no scene — but as a fourth
        group under a head reading EACH BECOMES ONE BREAKDOWN, the count
        and the claim disagreed. It sits below the acts, labelled."""
        b = self.body()
        self.assertIn("NOT IN ANY SCENE HEADING", b)
        self.assertIn("register: true", b)

    def test_the_environment_is_still_reachable_per_row(self):
        """Grouping moved to acts; inheritance is still a per-row fact."""
        b = self.body()
        self.assertIn("loc-reassign", b)
        self.assertIn("saveAnalysis(a)", b)


class NamesComeFromTheReadingWhenTheScriptPrintsNone(unittest.TestCase):
    """User 2026-08-16: "my screenplay is very traditionally formatted, I
    would expect you to be able to come up with Act Names." Their draft
    prints no ACT headings at all — checked — so a name cannot be parsed.
    Naming an act is a READING of the story, which is the scene scan's
    job; the parse keeps the DIVISIONS, because those are arithmetic and
    must not drift between runs."""

    def test_the_scan_is_asked_for_them(self):
        wiz = (ROOT / "app/wizard.py").read_text(encoding="utf-8")
        self.assertIn('"acts": [', wiz)
        self.assertIn("Name the three acts", wiz)
        self.assertIn("whether or not it prints ACT headings", wiz)
        self.assertIn('"turn"', wiz, "the beat, so the reading can be checked")

    def test_the_name_is_a_reading_not_a_list_of_places(self):
        wiz = (ROOT / "app/wizard.py").read_text(encoding="utf-8")
        i = wiz.index("Name the three acts")
        self.assertIn("not a summary of its locations", wiz[i:i + 600])

    def test_the_list_takes_names_from_the_scan_only_where_none_were_parsed(self):
        i = JS.index("const scanned = getAnalysis()?.acts")
        seg = JS[i:i + 600]
        self.assertIn("!a.title && named?.title", seg,
                      "a printed heading always wins over an inferred name")
        self.assertIn('titleFrom: "scan"', seg)

    def test_a_read_name_discloses_itself_on_its_own_heading(self):
        """D1: a generated entry and an authored one must not look
        identical — so the marker rides the heading it qualifies."""
        self.assertIn('loc-read mono">READ', JS)
        self.assertIn('g.titleFrom === "scan"', JS)


class TheActsAreAWorkbook(unittest.TestCase):
    """User 2026-10-04: "a tabbed workbook section. Tabs are acts. The
    acts contain the locations." """

    def body(self):
        i = JS.index("// Grouped by ACT")
        return JS[i:JS.index("// Flat (plan P4)", i)]

    def test_one_tab_per_act_and_the_register_last(self):
        b = self.body()
        self.assertIn("tabs: needle => {", b)
        self.assertIn('g.register ? "NOT IN A SCENE HEADING" : g.label', b)
        self.assertIn('role="tab"', b)

    def test_only_the_chosen_act_is_listed(self):
        self.assertIn("grouped.filter(g => needle || g.key === locActKey())", self.body())

    def test_the_chosen_tab_is_remembered_per_production(self):
        b = self.body()
        self.assertIn('uiGet("locAct", "")', b)
        self.assertIn('uiSet("locAct", t.dataset.tab)', b)

    def test_a_search_reads_every_act(self):
        """A search must never hide a match in another tab."""
        b = self.body()
        self.assertIn("needle ? g.locs.filter(x => x.toUpperCase().includes(needle)).length", b)

    def test_the_finder_places_tabs_above_the_table(self):
        i = JS.index("function buildLocFinder(host, cfg)")
        seg = JS[i:i + 900]
        self.assertLess(seg.index('data-f="loc-tabs"'), seg.index("${cfg.headRow"))

    def test_selection_is_ink_never_amber(self):
        css = (ROOT / "app/static/styles.css").read_text(encoding="utf-8")
        b = css.split("\n.loc-tab.on {")[1].split("}")[0]
        self.assertIn("var(--ink)", b)
        self.assertNotIn("accent", b)


if __name__ == "__main__":
    unittest.main()
