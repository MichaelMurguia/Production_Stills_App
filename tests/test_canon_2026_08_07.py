"""NON_CANON_REVIEW_2026-08-07 — the seven rulings, held.

The principle behind R3–R5, in the reviewer's words:

    A verb sits with the thing it acts on, and never in the row of verbs
    that judge it. Making, reading and judging are three different acts;
    a bar that mixes them makes the user read every button before
    pressing any.
"""
from __future__ import annotations

import _isolated  # noqa: F401 — throwaway home, no real keys

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

JS = (ROOT / "app/static/app.js").read_text(encoding="utf-8")
SHEET = (ROOT / "app/static/breakdown.js").read_text(encoding="utf-8")
CSS = (ROOT / "app/static/styles.css").read_text(encoding="utf-8")
# The design system is hard-wrapped prose, so a canon phrase can straddle
# a line break. Assertions read the flattened text.


def between(text: str, start: str, end: str) -> str:
    i = text.index(start)
    return text[i:text.index(end, i)]


class R1_TwoFactsTwoVoices(unittest.TestCase):
    def test_the_strip_has_a_separate_progress_line(self):
        self.assertIn('<span class="busy-prog mono"></span>', JS)
        self.assertIn("progress(msg)", JS)

    def test_the_phase_is_a_sentence_and_the_measure_is_courier(self):
        i = JS.index('startBusy($("[data-busy]", card)')
        body = JS[i:i + 1400]
        self.assertIn('"Packing the production…"', body)
        self.assertIn('busy.label("Downloading the backup…")', body)
        self.assertIn("busy.progress(", body)
        self.assertNotIn("Downloading — ${mbs", body,
                         "one sentence must not carry both facts")

    def test_the_progress_line_is_faint_courier(self):
        b = between(CSS, ".busy .busy-prog", "}")
        self.assertIn("var(--ink-faint)", b)
        self.assertIn("letter-spacing", b)


class R2_AReportHasNoAmber(unittest.TestCase):
    def test_the_questions_verb_never_spends_amber(self):
        """R2 stands; §1.4 (2026-08-14) changed WHICH non-amber treatment a
        verb wears — ink + underlined, on the step's shared right edge."""
        i = SHEET.index('data-f="answer-qs"')
        self.assertIn('class="verb"', SHEET[i - 60:i])
        self.assertNotIn("accent", SHEET[i - 120:i + 60])

    def test_the_count_reads_as_a_fact(self):
        """The answered count is the step's meta line — Courier, faint, and
        never coloured: a report has no amber."""
        i = SHEET.index("OF ${q.all.length} ANSWERED")
        window = SHEET[i - 220:i + 90]
        self.assertIn("meta:", window)
        self.assertNotIn("accent", window)
        self.assertNotIn("--bad", window)


class R3_GenerationLeavesTheVerdictBar(unittest.TestCase):
    def viewer(self) -> str:
        return between(JS, "const openSwatchViewer", "\n    renderSwatchStrip = r =>")


    def test_a_recalled_brief_fills_the_field(self):
        self.assertIn("[data-mfr]", JS)
        self.assertIn("mf-recall", CSS)


class R4_DestructionWhereItsObjectReads(unittest.TestCase):


    def test_it_confirms_with_the_count(self):
        self.assertIn("Remove ${ids.length} reference", JS)

    def test_it_is_offered_only_where_the_group_is_readable(self):
        """approved && !many — one language, fully on screen."""
        self.assertIn("${approved && !many ?", JS)


class R5_ABulkVerdictIsWithheld(unittest.TestCase):


    def test_the_condition_stays_a_fact(self):
        b = between(CSS, ".sw-bar-note", "}")
        self.assertIn("var(--ink-faint)", b)
        self.assertNotIn("--accent", b)
        self.assertNotIn("--bad", b)


class R6_TheColourSwatchIsSquare(unittest.TestCase):
    def test_square_at_the_fields_height(self):
        b = between(CSS, ".mf-color input[type=color] {", "}")
        self.assertIn("aspect-ratio: 1", b)
        self.assertNotIn("width: 46px", b)

    def test_the_hex_is_still_the_value_of_record(self):
        self.assertIn('fields.map((f, i) => [f.name, $(`[data-mf="${i}"]`, ov).value.trim()])', JS)


class R7_AMenuReadsIntoConsequence(unittest.TestCase):
    def test_import_sits_above_delete(self):
        menu = between(JS, 'data-act="dup"', 'data-act="del"')
        self.assertIn('data-act="imp"', menu)

    def test_delete_is_separated_by_the_menus_rule(self):
        self.assertIn("border-top: 1px solid var(--line-soft)",
                      between(CSS, ".card-menu .danger-act {", "}"))


if __name__ == "__main__":
    unittest.main()
