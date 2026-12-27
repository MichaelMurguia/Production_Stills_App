"""The take action bar — one verdict, two lists, no wrap (mock 17a,
2026-08-08; supersedes the 14a comparison contract in this file's own
history).

The plan's rule, canonized: the code is not the authority on hierarchy —
the decision is. Seven verbs were not peers; one is the verdict the whole
screen exists to collect. A shared constructor (`mk(…, "ghost")`) is an
implementation fact, never a design argument.
"""
from __future__ import annotations

import _isolated  # noqa: F401 — throwaway home, no real keys

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

JS = (ROOT / "app/static/app.js").read_text(encoding="utf-8")


def staged_block() -> str:
    i = JS.index('<div class="act-bar">')
    j = JS.index('if (c.status === "REJECTED") actDanger.append(mk("Delete forever"', i)
    return JS[i:j + 300]


class OneVerdict(unittest.TestCase):
    def test_approve_is_the_only_primary(self):
        body = staged_block()
        self.assertIn('mk("Approve panel", "primary act-approve-btn"', body)
        # count VERBS, not the slice — the Full-size dialog's own modal
        # buttons live inside this range and are not bar chrome
        import re
        prim = [m for m in re.findall(r'mk\("[^"]+", "([^"]+)"', body)
                if m.startswith("primary")]
        self.assertEqual(len(prim), 1,
                         "exactly one boxed amber verdict in the bar")

    def test_the_six_verbs_are_text_acts(self):
        body = staged_block()
        for verb in ('mk("Full-size take", "text-act"',
                     'mk("Repair region", "text-act"',
                     'mk("Reference", "text-act act-dim"',
                     'mk("Crop to reference", "text-act act-dim"',
                     'mk("Light study", "text-act act-dim"',
                     'mk("Reject", "text-act act-reject"'):
            self.assertIn(verb, body, verb)
        self.assertNotIn('mk("→', body, "arrows came off every label")
        import re
        ghosts = [m for m in re.findall(r'mk\("[^"]+", "([^"]+)"', body)
                  if "ghost" in m]
        self.assertEqual(ghosts, [], "no ghost verbs remain in the bar")

    def test_the_groups_carry_their_kickers(self):
        i = JS.index('<div class="act-bar">')
        markup = JS[i:i + 1400]
        self.assertIn('class="act-kicker">USE<', markup)
        self.assertIn('class="act-kicker">DERIVE<', markup)
        self.assertIn('class="act-spacer"', markup)

    def test_derive_holds_three(self):
        body = staged_block()
        self.assertEqual(body.count('actDerive.append('), 3)

    def test_the_gates_are_unchanged(self):
        """Reference stays disabled until approval, title as explanation;
        Delete forever appears only on a REJECTED take and keeps danger."""
        body = staged_block()
        self.assertIn('c.status !== "APPROVED"', body)
        self.assertIn("Approve this take first", body)
        self.assertIn('mk("Delete forever", "danger"', body)


class TheFold(unittest.TestCase):
    def test_derive_collapses_before_the_row_wraps(self):
        """Wrapped content is not overflow — flex-wrap absorbs the row and
        scrollWidth never exceeds clientWidth (the first live check found
        the fold never firing). The real test is whether any zone left the
        first line."""
        # Bounded by the block's own end, not a guessed character count —
        # a fixed slice stops covering the code the moment a comment grows
        # (it did, 2026-08-14).
        i = JS.index("// 17a — a group folds before the row breaks")
        block = JS[i:JS.index("new ResizeObserver(fit).observe(bar);", i) + 60]
        self.assertIn("new ResizeObserver(fit).observe(bar)", block)
        self.assertIn('bar.classList.add("derive-collapsed")', block)
        # Same-line items of different heights have different offsetTops
        # under align-items:center — the tops version folded DERIVE with a
        # bar's worth of room. Only equal CENTERS prove one line.
        self.assertIn("z.offsetTop + z.offsetHeight / 2", block,
                      "fold on wrap means comparing centers, not tops")
        self.assertIn("requestAnimationFrame", block,
                      "mutation leaves the observer's frame")

    def test_the_menu_reuses_the_card_menu_and_returns_its_buttons(self):
        i = JS.index("// 17a — a group folds before the row breaks")
        block = JS[i:i + 1800]
        self.assertIn('menu.className = "card-menu act-derive-menu"', block)
        self.assertIn("deriveItems.append(...menu.querySelectorAll", block,
                      "closing the menu must give the zone its buttons back")

    def test_an_empty_group_hides_kicker_and_all(self):
        i = JS.index("// 17a — a group folds before the row breaks")
        self.assertIn('zone.classList.add("hidden")', JS[i:i + 1800])


class AnApprovedTakeKeepsItsTools(unittest.TestCase):
    """Regression, user-reported 2026-08-14: "there is no reject button on
    approved panels". Approve panel correctly steps aside once a take is
    approved — but the empty-zone check tested only the FIRST .act-items
    in the zone, and after the step-sequence rebuild that span was
    act-approve. So approving a take hid the whole USE group: Full-size
    take, Repair region and Reject went with it. Rejecting an approved
    take is exactly when Reject matters most."""

    def test_the_zone_counts_every_button_it_holds(self):
        i = JS.index("for (const zn of [\".act-use\", \".act-derive\"])")
        seg = JS[i:i + 700]
        self.assertIn('$$(".act-items button", zone).length', seg)
        self.assertNotIn('$(".act-items", zone).children.length', seg)

    def test_use_holds_three_item_spans(self):
        """The reason the first-span test stopped being equivalent."""
        i = JS.index('<span class="act-zone act-use">')
        seg = JS[i:i + 400]
        for f in ("act-approve", "act-use", "act-danger"):
            self.assertIn(f'data-f="{f}"', seg)

    def test_reject_is_withheld_only_from_an_already_rejected_take(self):
        i = JS.index('mk("Reject"')
        self.assertIn('c.status !== "REJECTED"', JS[i - 90:i])


class TheSelectionIsRemembered(unittest.TestCase):
    """Reference selection carries generation to generation (user
    2026-08-08). Two memories now, in order of authority.

    A SAVED pick (2026-08-23) is what the user chose and has not rendered
    yet. Below it, the take record — every take stores which references it
    attached — remains the memory for a panel that has never chosen.

    The take-derived layer alone was the bug: it can only remember what has
    already been RENDERED, so the moment between ticking a reference and
    generating with it had no memory at all. A tester ticked a ship,
    rejected the take, and the redraw re-read the newest take — the one he
    had just rejected, which never carried the ship."""

    def block(self) -> str:
        i = JS.index("const lastTake = panelCands[0]")
        return JS[i:JS.index("const approvedN", i)]

    def test_the_newest_take_is_the_memory(self):
        b = self.block()
        self.assertIn("const lastTake = panelCands[0]", b)
        self.assertIn("(lastTake?.references || []).map(r => r.id)", b)
        self.assertIn("g.ids.some(id => lastRefIds.has(id))", b)

    def test_a_saved_pick_outranks_the_take(self):
        b = self.block()
        self.assertIn("const savedRefIds = Array.isArray(p.ref_ids)", b)
        self.assertLess(b.index("savedRefIds"), b.index(": lastTake"),
                        "the saved pick must be consulted first")

    def test_never_chosen_and_chose_nothing_are_different(self):
        """`null` falls back to the take; `[]` is a deliberate empty and
        must not silently revert to whatever the last render used."""
        b = self.block()
        self.assertIn("? new Set(p.ref_ids) : null", b)

    def test_the_row_says_the_pick_is_the_users_own(self):
        b = self.block()
        self.assertIn('"YOU PICKED THIS"', b)
        self.assertIn('"YOU LEFT THIS OFF"', b)

    def test_a_tick_is_written_down(self):
        i = JS.index("p.ref_ids = checkedRefs();")
        self.assertIn("/panels/${p.id}/refs`", JS[i:i + 400])
        self.assertIn('method: "POST"', JS[i:i + 400])

    def test_a_failed_save_is_stated(self):
        """Silence here is how the pick was lost in the first place."""
        i = JS.index("p.ref_ids = checkedRefs();")
        self.assertIn("Reference pick not saved", JS[i:i + 600])

    def test_the_matcher_is_only_the_first_take_default(self):
        b = self.block()
        self.assertIn("lastTake", b)
        self.assertIn("reqObjs.some(o => matches(o, g.name))", b)

    def test_the_hint_says_which_rule_is_in_force(self):
        """STEP_SEQUENCE_SPEC §2.3 moved this off a group hint and onto the
        rows themselves — every row states its reason, and the OFF rows
        state theirs too. The two rules never appear in one state: the
        matcher is the first-take default, so a panel WITH takes never
        claims a group is off because nothing names its subject."""
        self.assertIn('"RODE THE PREVIOUS TAKE"', JS)
        self.assertIn('"MATCHES A REQUIRED OBJECT"', JS)
        self.assertIn('"DID NOT RIDE THE PREVIOUS TAKE"', JS)
        self.assertIn('"NOTHING ON THIS PANEL NAMES THEIR SUBJECT"', JS)
        i = JS.index("const refWhy =")
        self.assertIn("lastTake ?", JS[i:i + 320],
                      "which reason is in force follows the rule, not the row")

    def test_no_match_warning_never_second_guesses_a_remembered_choice(self):
        i = JS.index("P5: unchecked boxes read as a choice not yet made")
        self.assertIn("panelCands.length", JS[i:i + 700],
                      "an empty remembered selection is a decision, not a gap")


if __name__ == "__main__":
    unittest.main()
