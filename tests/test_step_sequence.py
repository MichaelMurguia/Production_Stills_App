"""The step sequence — STEP_SEQUENCE_SPEC_2026-08-14, mock hier-4a.

Stage 04 is the reference implementation of the vocabulary: three type
sizes, fill classifies, verbs on one right edge, a numbered spine, two
states per step, and — outranking all of it — the image is the hero.

The aspect regression is the reason the spec exists: the Aspect select
hardcoded 16:9 while the panel head reported the LAST TAKE's ratio, so
Generate silently re-shaped a 21:9 hero panel and spent a 4K render on
the wrong slot shape."""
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


def block(sel: str) -> str:
    bodies = re.findall(re.escape(sel) + r"\s*{([^}]*)}", CSS)
    assert bodies, f"missing rule: {sel}"
    return "\n".join(bodies)


class TheImageIsTheHero(unittest.TestCase):
    """§1.0 — this app makes movies. On any surface that has a picture the
    picture is the largest element on it, at the subject's own ratio."""

    def test_the_roll_carries_no_stock_branding(self):
        """The edge marking was retired 2026-08-15 (it cost two lines of
        height on a strip whose job is the pictures), but the rule that
        put OUR data there rather than a film-stock name still stands: a
        real stock name would be set dressing claiming something untrue
        about how these frames were made."""
        for brand in ("KODAK", "FUJI", "VISION3"):
            self.assertNotIn(brand, JS)
            self.assertNotIn(brand, CSS)

    def test_the_lightbox_ends_at_full_size_without_waiting(self):
        """User 2026-08-15: "I do not get the full sized image." It opened
        at the md tier and only fetched the raw file if you zoomed — which
        was the 2026-08-09 ruling against stalling on open. Both hold now:
        md paints immediately, the full image loads behind it and swaps in
        when decoded."""
        i = JS.index("function lbShow")
        seg = JS[i:JS.index("function lbStep")]
        self.assertIn('img.src = lbSize(item.src, "md")', seg,
                      "the fast tier still paints first")
        self.assertIn("new Image()", seg)
        self.assertIn("lb.full !== full", seg,
                      "a swap must not land on a take you stepped away from")
        self.assertIn("lb.atFull = true", seg)

    def test_a_tool_in_a_toolbar_is_a_button(self):
        """User ruling 2026-08-14. §1.4's ink+underline is right for a verb
        inline beside the fact it acts on; a BAR OF TOOLS at 11.5px/400
        read as footnotes and the tools were reported missing."""
        b = block(".seq .act-bar .text-act")
        self.assertIn("border: 1px solid var(--line)", b)
        self.assertIn("text-decoration: none", b)
        self.assertIn("font-size: var(--t-body)", b)
        self.assertIn("font-weight: 600", b)


class TheVocabulary(unittest.TestCase):
    def test_three_type_sizes_and_the_largest_anchors_them(self):
        """§1.2 — three sizes, the largest anchoring them. The measured
        fault was nine sizes inside five and a half pixels, which reads
        as one size with noise.

        The smallest of the three is 15px Courier since 2026-09-12.
        LEGIBILITY_FLOOR set it to 13; measured by pixel scan, Courier at
        13px renders the same 8px cap height it did at 11.5 — the
        floor's own stated fault. 15px on the current mono stack renders
        10px caps, which is what Archivo gives at the 14px prose floor.

        The RULE is unchanged: three sizes, not a continuum. Two of them
        now coincide in NUMBER while differing in face, which this system
        already sanctions — at the smallest size the family carries the
        meaning."""
        self.assertIn("font-size: var(--t-screen)", block(".seq .seq-subject"))
        for sel in (".step-label", ".step-meta"):
            self.assertIn("font-size: var(--t-body)", block(sel))

    def test_the_subject_beats_the_panel_h2_label(self):
        """.panel h2 sets 11px uppercase Courier; without the extra
        specificity the 24px anchor silently lost and the whole scale
        collapsed to a continuum again."""
        self.assertIn(".seq .seq-subject", CSS)
        b = block(".seq .seq-subject")
        self.assertIn("text-transform: none", b)
        self.assertIn("font-family: var(--sans)", b)

    def test_fill_classifies_and_a_tile_sits_above_its_ground(self):
        """§1.3 — a border cannot classify, because a tag and a button both
        carry one. --tile is one value above --bg2, so a set member never
        falls back to its border."""
        for tok in ("--band:", "--tile:", "--hairline:"):
            self.assertIn(tok, CSS, f"{tok} must be a token, not a loose hex")
        self.assertIn("background: var(--band)", block(".step-band"))
        def hexval(name):
            m = re.search(rf"--{name}:\s*#([0-9a-fA-F]{{6}})", CSS)
            return int(m.group(1), 16)
        ladder = [hexval(n) for n in ("field", "bg", "band", "bg2", "tile", "panel")]
        self.assertEqual(ladder, sorted(ladder),
                         "--band sits below the ground and --tile one step above")

    def test_a_verb_is_ink_underlined_and_never_wraps(self):
        """§1.4 — at label size, colour alone fails: an --ink-dim verb
        sits at the same value as the fact beside it, so "Change camera"
        read as part of the camera string.

        The underline is `--line-bright` since LEGIBILITY_FLOOR
        (2026-09-12): that is the old `#9aa1a8`, which the floor retires
        as a GLYPH colour and explicitly keeps for underlines. The verb
        itself is `--ink`, which is the half that carries the meaning."""
        b = block(".seq .verb, .seq .text-act")
        for decl in ("color: var(--ink)", "text-decoration: underline",
                     "text-decoration-color: var(--line-bright)",
                     "text-underline-offset: 3px", "white-space: nowrap",
                     "font-family: var(--sans)"):
            self.assertIn(decl, b)

    def test_every_verb_aligns_to_one_right_edge(self):
        self.assertIn("margin-left: auto", block(".step-acts"))

    def test_the_step_number_is_the_spine(self):
        """§1.6 — a label gutter says what KIND of row this is; a number
        says where you are in the work. User 2026-08-16: the spine carries
        the LARGEST size in the scale, a deliberate second use of 24px
        beside the subject."""
        b = block(".step-num")
        self.assertIn("flex: 0 0 58px", b)
        self.assertIn("font-size: var(--t-step)", b)
        self.assertIn("font-family: var(--mono)", b,
                      "a step number is a machine fact")
        self.assertIn("color: var(--ok)", block(".step-done .step-num"))

    def test_hairline_and_band_share_extents(self):
        """§1.5 — a rule that stops short of a visible band reads as a bug."""
        b = block(".step")
        self.assertIn("border-top: 1px solid var(--hairline)", b)
        self.assertIn("padding: 18px 22px", b)
        self.assertNotIn("margin", block(".step-band"))

    def test_prose_measures_are_capped(self):
        """§1.9 — extra width goes to rails and grid columns, never to
        line length."""
        self.assertIn("max-width: 900px", block(".step-note"))


class TwoStatesPerStep(unittest.TestCase):
    def test_only_two_states_and_both_reversible(self):
        """§1.7 — needs you, or confirmed. A confirmed step dims and stays
        fully legible: it is evidence you already ruled."""
        self.assertIn('data-confirm="${esc(id)}"', JS)
        self.assertIn('data-unconfirm="${esc(id)}"', JS)
        self.assertIn("✓ CONFIRMED", JS)
        self.assertNotIn("✓ REVIEWED", JS, "one word for one state")
        self.assertIn("color: var(--ink-dim)", block(".step-done .step-label"))


class ReferencesStateTheirReason(unittest.TestCase):
    """§2.3 — references are not a free choice: the app has already ticked
    them and can say why. An unticked row without a reason makes an
    override a guess; with one it is an informed act."""

    def test_the_marker_is_a_pair_and_affords_the_click(self):
        """§2.3 ruled the off marker ○ rather than a bare dot, because a
        dot reads as ABSENCE instead of as the off state of a pair. An
        empty bordered box keeps that — it is still the off half of a pair
        — and adds what ○ lacked: it looks like something you can click.
        The user could not find the way to attach a reference until it did
        (2026-08-14: "nothing there lets me ADD a ref")."""
        b = block('.ref-row input[type="checkbox"]')
        self.assertIn("border: 1px solid var(--line)", b)
        self.assertIn("cursor: pointer", b)
        self.assertNotIn("border: none", b)
        on = block('.ref-row input[type="checkbox"]:checked::before')
        self.assertIn('content: "\\2713"', on)
        self.assertIn("color: var(--ok)", on)
        self.assertIn("background: var(--tile)", block(".ref-row:hover"),
                      "the whole row is the hit target and says so")


class TheVocabularyStaysInsideItsSurface(unittest.TestCase):
    """User-caught 2026-08-16: "the formatting of the Script Scene Scan
    section of production-design has been messed up". The wizard has owned
    `.panel.step` since long before this vocabulary — a numbered PANEL with
    its number in a ::before gutter. An unscoped `.step { display: flex }`
    turned every wizard panel into a flex row and scattered its contents
    into columns. A shared class name is not a shared component."""

    def test_the_step_row_is_scoped_to_the_sequence_container(self):
        self.assertIn(".steps .step { display: flex", CSS)
        self.assertNotIn(chr(10) + ".step { display: flex", CSS,
                         "unscoped, it captures the wizard's panels")

    def test_the_band_is_scoped_with_it(self):
        self.assertIn(".steps .step-band {", CSS)
        self.assertNotIn(chr(10) + ".step-band {", CSS)

    def test_the_wizard_keeps_its_own_numbered_panel(self):
        self.assertIn(".panel.step { position: relative; padding-left: 46px; }",
                      CSS)
        self.assertIn(".panel.step::before", CSS)


class GreenMeansApproved(unittest.TestCase):
    """User-caught 2026-08-16: "selecting the new take made it green border
    without it being approved. Green should be for approved."

    Two orthogonal facts were sharing one encoding — status and selection
    — so a take you had merely clicked read as canon. Status owns COLOUR;
    selection owns an ink OUTLINE, drawn outside the frame so it composes
    with any status instead of replacing it."""

    def test_selection_is_never_the_approval_colour(self):
        for sel in (".take.shown", ".take.shown .take-frame"):
            b = block(sel)
            self.assertNotIn("--ok", b, f"{sel} still borrows approval green")
            self.assertIn("outline", b)
            self.assertIn("var(--ink)", b)

    def test_the_selection_stroke_is_one_hairline(self):
        """User 2026-08-16: "this highlight state is aweful ... on outer
        strok 1 px". At 2px outside an already-bordered tile it read as a
        double frame — three concentric lines for one bit of state."""
        for sel in (".take.shown", ".take.shown .take-frame"):
            self.assertIn("outline: 1px solid var(--ink)", block(sel), sel)
            self.assertNotIn("outline: 2px", block(sel), sel)

    def test_approval_keeps_it(self):
        self.assertIn("var(--ok)", block(".take.approved"))
        self.assertIn("var(--ok)", block(".take.approved .take-frame"))

    def test_the_two_can_be_true_at_once(self):
        """An approved take you are looking at must read as BOTH — which
        is exactly what a shared encoding made impossible."""
        self.assertNotIn(".take.shown.approved", CSS,
                         "no special case is needed once they differ")

    def test_the_caption_colour_follows_the_same_split(self):
        self.assertIn(".take.shown .take-cap { color: var(--ink); }", CSS)
        self.assertIn(".take.approved .take-cap { color: var(--ok); }", CSS)
        self.assertIn(".filmstrip .take.shown .take-cap { color: var(--ink); }", CSS)


class SettledIsNotConfirmed(unittest.TestCase):
    """RULE_PASS_2026-08-16 A8. `✓ CONFIRMED` is the user's word and offers
    Unconfirm; a frozen step is the WORK's word. Rendering both the same
    claims an action the user did not take, and the head's count is what
    makes it matter."""

    def test_a_frozen_step_reads_settled(self):
        i = JS.index("function seqStep({")
        seg = JS[i:JS.index(chr(10) + "}" + chr(10), i)]
        self.assertIn("✓ SETTLED", seg)
        j = seg.index("frozen && id")
        self.assertNotIn("✓ CONFIRMED", seg[j:seg.index("</span>", j)])

    def test_the_users_own_tick_still_says_confirmed_and_offers_the_way_back(self):
        i = JS.index("function seqStep({")
        seg = JS[i:JS.index(chr(10) + "}" + chr(10), i)]
        j = seg.index("done && id && !frozen")
        self.assertIn("✓ CONFIRMED", seg[j:j + 400])
        self.assertIn("data-unconfirm", seg[j:j + 400])

    def test_settled_carries_no_verb(self):
        i = JS.index("function seqStep({")
        seg = JS[i:JS.index(chr(10) + "}" + chr(10), i)]
        j = seg.index("frozen && id")
        self.assertIn("<span", seg[j:j + 200], "a span, never a button")

    def test_settled_offers_its_explanation(self):
        self.assertIn("cursor: help", block(".step-settled"))


if __name__ == "__main__":
    unittest.main()
