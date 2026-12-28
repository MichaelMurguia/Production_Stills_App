"""The read stops pretending to take a minute, and the logline leads.

Three user-directed changes, 2026-08-31, from watching a real read.

FIRST — the walk. The scene ticker spent sixty seconds replaying a parse
that had already finished, and gave every scene the identical interval.
That uniformity is what gave it away: "each scene is the exact same
length of time." Ten seconds now, and no two rows the same.

The parse being a replay is not a deception — every line in it was
genuinely parsed out of the screenplay, locally, before the first row
appeared. But the PACE was always a choice, and a minute made the surface
the slow part of a read whose real cost is the model call behind it.

SECOND — the finish panel. It spent seven seconds showing a count and a
route to Production Design, then removed itself. A primary action on a
timer is gone if you look away, with no way back. The route now lives on
the stage for as long as a read exists; the panel shows nothing and goes.

THIRD — the logline. It sat inside step 2's tally of what the read
produced. It is not a tally: it is what the read understood the film to
BE, and every numbered step answers to it. Its own unnumbered section,
above the whole stage.
"""
from __future__ import annotations

import _isolated  # noqa: F401 — throwaway home, no real keys

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

JS = (ROOT / "app/static/app.js").read_text(encoding="utf-8")
CSS = (ROOT / "app/static/styles.css").read_text(encoding="utf-8")
HTML = (ROOT / "app/static/index.html").read_text(encoding="utf-8")

READ = JS.split("const theRead")[1].split("async function startTheRead")[0]
NL = chr(10)


class TheWalkTakesTenSecondsAndDoesNotTick(unittest.TestCase):
    def test_the_budget_is_ten_seconds(self):
        self.assertIn("10000 / Math.max(1, this.scenes.length)", READ)
        self.assertNotIn("60000 / Math.max(1", READ)

    def test_a_row_is_never_too_quick_to_read_nor_slow_enough_to_stall(self):
        self.assertIn("Math.max(160, Math.min(700,", READ)

    def test_no_two_rows_are_the_same_length(self):
        """The uniform interval was the tell."""
        i = READ.index("const jitter =")
        self.assertIn("Math.random()", READ[i:i + 120])
        self.assertIn("this.walk = setTimeout(() => this.step(), Math.round(jitter));",
                      READ)

    def test_the_jitter_cannot_produce_a_zero_or_a_stall(self):
        """0.55-1.45 of the dwell, which is 160-700ms: 88ms at the very
        fastest, just over a second at the very slowest."""
        i = READ.index("const jitter =")
        self.assertIn("(0.55 + Math.random() * 0.9)", READ[i:i + 120])

    def test_the_walk_is_still_a_replay_of_a_real_local_parse(self):
        """Nothing here invents content. The pace is a choice; the scenes
        and observations are not."""
        self.assertIn('api("/api/screenplay/digest")', READ)
        self.assertIn("this.scenes = (d && d.scenes) || []", READ)

    def test_the_clock_is_still_wall_time(self):
        """The one number on the surface that must never be paced."""
        self.assertIn("Math.round((Date.now() - this.t0) / 1000)", READ)


class TheFinishPanelKeepsNothing(unittest.TestCase):
    def test_it_shows_no_summary_and_no_buttons(self):
        i = READ.index('const tick = $("#rd-ticker", host);')
        seg = READ[i:READ.index('if (this.phase === "previewed")', i)]
        self.assertNotIn("rd-found", seg)
        self.assertNotIn("rd-go", seg)
        self.assertNotIn("DESIGN LANGUAGE(S)", seg)

    def test_it_leaves_at_once_with_no_hold(self):
        """The seven-second pause went too (user-directed 2026-08-31: "it
        still has a 7 second display before final state transition. That
        needs to go away"). Once the summary and the route had both moved
        somewhere permanent, the pause had nothing in it."""
        i = READ.index("finish(analysis) {")
        seg = READ[i:READ.index(NL + "  fail(msg) {", i)]
        self.assertNotIn("setTimeout", seg)
        self.assertIn("this.on = false;", seg)
        self.assertIn('$("#read-live")?.remove();', seg)

    def test_it_does_not_repaint_a_stage_the_user_has_left(self):
        """renderScreenplay replaces #main, and a read can finish while
        the user is on another stage. Unguarded it painted the screenplay
        template over whatever they had navigated to."""
        i = READ.index("finish(analysis) {")
        seg = READ[i:READ.index(NL + "  fail(msg) {", i)]
        self.assertIn('if (activeView === "screenplay") {', seg)
        self.assertLess(seg.index('if (activeView === "screenplay")'),
                        seg.index("renderScreenplay()"))

    def test_the_result_still_survives_the_panel(self):
        """The toast carries the counts durably — the finding must outlive
        the surface that announced it."""
        i = READ.index("finish(analysis) {")
        seg = READ[i:READ.index(NL + "  fail(msg) {", i)]
        # RULED 2026-10-07 (user): no on-page explanations or instructions. The toast carries the
        # counts; the advice after them went.
        self.assertIn("toast(`Read: ${langs} design language(s), ${subj} subject(s)`);", seg)
        self.assertNotIn("review them on Prod. Design", seg)

    def test_a_failed_read_keeps_its_own_buttons(self):
        """A failure is not a receipt — it states a condition and links to
        where it is resolved, and that must not be on a timer either."""
        i = READ.index('if (this.phase === "failed") {')
        seg = READ[i:i + 900]
        self.assertIn("rd-dismiss", seg)
        self.assertIn("Connect a working key", seg)


class TheRouteIsTheBandNotASecondButton(unittest.TestCase):
    """The read's route used to be a button on the read panel that
    REMOVED ITSELF after seven seconds — a primary action on a timer, gone
    if you looked away. That was the fault, and it is still fixed: nothing
    here is on a clock.

    The repair was a permanent `Review the read on Prod. Design` button
    under the downstream counts (2026-08-31). The user removed it
    2026-09-14. The numbered pipeline band is the navigation and is on
    every view; a second route to stage 02, sitting under a block of
    counts, competes with the band that already does it."""

    def seg(self):
        i = JS.index('$("#scr-downstream").innerHTML')
        return JS[i:JS.index("if (sp) renderLocations(state, langs", i)]

    def test_the_second_route_is_gone(self):
        """Assert the BUTTON, not the words: the comment that records the
        removal names it, and a test that forbids the string would stop
        the code explaining its own history."""
        import re
        code = re.sub(r"/\*.*?\*/", "", JS, flags=re.S)
        self.assertNotIn('data-f="go-wizard"', code)
        self.assertNotIn('class="ghost ds-go"', code)
        self.assertNotIn("goWiz", code)
        self.assertNotIn("ds-go", CSS)

    def test_the_counts_it_sat_under_are_untouched(self):
        """Removing the button must not remove the facts it followed."""
        seg = self.seg()
        for row in ("Design languages", "Breakdowns", "Cited evidence rows",
                    "Approved panels"):
            self.assertIn(row, seg, row)

    def test_the_band_still_carries_the_route(self):
        """It is the navigation, so it has to be there and it has to be
        reachable while stage 02 is open."""
        self.assertIn('<nav id="nav" class="sb">', HTML)
        self.assertIn('<button data-view="wizard"', HTML)
        self.assertIn('<span class="stage-l">Prod. Design</span>', HTML)


class TheLoglineLeads(unittest.TestCase):
    def test_it_has_its_own_section_above_step_one(self):
        i = HTML.index('id="tpl-wizard"')
        seg = HTML[i:HTML.index("</template>", i)]
        self.assertLess(seg.index('id="wiz-logline"'), seg.index('data-step="1"'))

    def test_that_section_is_unnumbered_and_has_no_heading(self):
        """A numbered step promises something is done to it here. Nothing
        is."""
        i = HTML.index('id="wiz-logline"')
        seg = HTML[HTML.rindex("<div", 0, i):HTML.index("</div>", i) + 6]
        self.assertNotIn("data-step", seg)
        self.assertNotIn("<h2", seg)

    def test_it_left_the_read_strip(self):
        i = JS.index('host.innerHTML = `' + NL + '      <div class="read-strip">')
        seg = JS[i:JS.index("read-tiles", i)]
        self.assertNotIn("read-logline", seg)

    def test_it_arrives_intact(self):
        """Transliterated, not reinterpreted: the same markup, the same
        classes, the same words."""
        i = JS.index('const logHost = $("#wiz-logline");')
        seg = JS[i:JS.index("host.innerHTML = `", i)]
        self.assertIn('<div class="read-logline">', seg)
        self.assertIn('<span class="read-log-kicker">LOGLINE</span>', seg)
        self.assertIn("esc(analysis.logline)", seg)

    def test_it_keeps_its_amber_rule_and_its_measure(self):
        b = CSS.split(NL + ".read-logline {")[1].split("}")[0]
        self.assertIn("border-left: 2px solid var(--accent)", b)
        self.assertIn("max-width: 720px",
                      CSS.split(NL + ".read-logline p {")[1].split("}")[0])

    def test_a_read_with_no_logline_shows_no_empty_box(self):
        i = JS.index('const logHost = $("#wiz-logline");')
        seg = JS[i:JS.index("host.innerHTML = `", i)]
        self.assertIn('logHost.classList.toggle("hidden", !analysis.logline)', seg)

    def test_the_section_adds_no_second_frame_around_it(self):
        """`.read-logline` already carries the rule, the kicker and the
        padding it had in step 2."""
        b = CSS.split(NL + ".wiz-logline {")[1].split("}")[0]
        self.assertIn("padding: 0", b)
        self.assertIn("border: 0", b)




class TheModelPhaseIsMeasuredNotPaced(unittest.TestCase):
    """User, 2026-08-31: "Is the time real time it actually takes? No
    manufactured 'process' time?"

    For this half, yes — and these are the facts that make it so."""

    def test_nothing_in_the_read_schedules_the_model_phase(self):
        """Two timers exist and neither touches it: the wall clock, and
        the parse walk, which returns unless the phase is "parse"."""
        import re
        # Two, since the finish hold was removed: the wall clock and the
        # parse walk. Neither can extend the model phase.
        timers = [m.group(0) for m in
                  re.finditer(r"set(?:Timeout|Interval)\([^;]{0,90}", READ)]
        self.assertEqual(len(timers), 2, timers)
        self.assertIn('if (!this.on || this.phase !== "parse") return;', READ)

    def test_the_phase_ends_when_the_answer_lands_and_not_before(self):
        i = JS.index("async function startTheRead() {")
        seg = JS[i:JS.index("theRead.fail(err.message)", i)]
        self.assertIn('const a = await api("/api/wizard/analyze"', seg)
        self.assertIn("theRead.finish(a);", seg)

    def test_the_bar_measures_nothing_and_says_so_by_sweeping(self):
        """An indeterminate CSS sweep, never a width. A percentage here
        would be a picture of a number nobody has."""
        b = CSS.split(NL + ".busy .busy-bar {")[1].split("}")[0]
        self.assertIn("animation: busy-sweep", b)
        self.assertIn("infinite", b)
        self.assertNotIn("width:", b)
        # Nothing anywhere writes to it — no width, no style, no dataset.
        import re
        for m in re.finditer(r"busy-bar", JS):
            line = JS[JS.rindex(chr(10), 0, m.start()) + 1:
                      JS.index(chr(10), m.start())]
            self.assertNotIn("style", line, line.strip())
            self.assertNotIn("width", line, line.strip())

    def test_the_clock_is_never_paced(self):
        self.assertIn("this.clock = setInterval(() => this.tickClock(), 1000)", READ)
        self.assertIn("Math.round((Date.now() - this.t0) / 1000)", READ)

    def test_it_does_not_claim_one_call_when_the_server_makes_two(self):
        """`/api/wizard/analyze` runs the read AND a cheaper faction
        self-check. A surface whose job is being exact about spend may not
        undercount it."""
        main = (ROOT / "app/main.py").read_text(encoding="utf-8")
        i = main.index("async def api_wizard_analyze(")
        seg = main[i:main.index("return analysis", i)]
        self.assertIn("wizard.analyze_screenplay", seg)
        self.assertIn("wizard.faction_self_check", seg)
        i = READ.index('else if (this.phase === "model")')
        note = READ[i:READ.index('else if (this.phase === "previewed")', i)]
        said = note[note.index("note.textContent ="):]
        self.assertNotIn("ONE CALL", said)
        # RULED 2026-10-07 (user): no on-page explanations or instructions. It claims no number
        # of calls at all now — only the state.
        self.assertIn('" IS READING"', said)
        self.assertNotIn("CALL", said)


if __name__ == "__main__":
    unittest.main()
