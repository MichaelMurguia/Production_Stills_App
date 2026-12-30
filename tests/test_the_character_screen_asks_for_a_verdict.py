"""A character's own screen, and the verdict it asks for.

CAST_CHARACTER_SCREEN_2026-09-12, §1 and §2.

WHAT CHANGED. Generating a subject reference used to approve it on
arrival — the 2026-08-18 reading that asking for a picture IS the review.
That was true of a supplied plate, where the user had already seen the
picture, and false of a render, which nobody has seen when the call
returns. The plan puts **Accept / Reject** under the frame, so a render
lands PROVISIONAL and the screen asks.

THE EMPTY SCREEN is the one the user meets first and the plan specifies
hardest: a dashed 9:16 frame with `FULL BODY` on it, **Generate** (the
single amber primary) over **Attach**, and on the right the description
with a LARGE edit button — large because editing the words is the only
way to change a result; there is no adjust field — then the verbatim
lines the screenplay described this subject in, each with its page.

"Nothing else. No traits list, no scene table, no design-language row, no
'where this lives' line." Those were words the picture and the quotes
already carry.

WHAT IT COSTS. Nothing. The scenes tally and the quotes are derived from
the stored extraction and the page sidecar — one local walk, no model
call — so opening a card is free and the roster's counts come from a
single pass rather than one per card.
"""
from __future__ import annotations

import _isolated  # noqa: F401 — throwaway home, no real keys

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import generate, insights, paths, store  # noqa: E402

CSS = (ROOT / "app/static/styles.css").read_text(encoding="utf-8")
JS = (ROOT / "app/static/app.js").read_text(encoding="utf-8")
MAIN = (ROOT / "app/main.py").read_text(encoding="utf-8")
NL = chr(10)


def block(sel):
    return CSS.split(NL + sel)[1].split("}")[0]


def empty_screen():
    i = JS.index("const renderCastEmpty = (s, pending, refs, ev) => {")
    return JS[i:JS.index(NL + "  const renderCastAccepted", i)]


# --------------------------------------------------------------- §2 markup

class TheEmptyScreenIsTheFrameAndTheWords(unittest.TestCase):

    def test_the_name_is_the_screen_title_size(self):
        """24px in the plan; 33px since TYPE_SCALE_R2 was scaled x1.5 to
        put its floor at 10px of ink (2026-09-12). The ROLE is what the
        plan fixed — a screen title — and that has not changed."""
        self.assertIn("font-size: var(--t-screen)", block(".cd-name {"))


    def test_the_columns_are_280_and_the_rest(self):
        self.assertIn("grid-template-columns: 280px minmax(0, 1fr)",
                      block('.cast-detail[data-state="empty"] {'))


    def test_the_description_is_16px_over_1_6(self):
        b = block(".cd-desc {")
        self.assertIn("font-size: var(--t-body)", b)
        self.assertIn("line-height: 1.6", b)


# -------------------------------------------------------------- the verdict


class _Home(unittest.TestCase):
    """Never the real install."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._was = dict(HOME=paths.HOME, PROJECTS_DIR=paths.PROJECTS_DIR,
                         ACTIVE=paths.ACTIVE_PROJECT_FILE,
                         SETTINGS=paths.SETTINGS, slug=paths.ACTIVE_PROJECT)
        t = Path(self._tmp.name)
        paths.HOME = t
        paths.PROJECTS_DIR = t / "projects"
        paths.ACTIVE_PROJECT_FILE = t / "active_project.json"
        paths.SETTINGS = t / "settings.json"
        paths.set_project("")
        paths.ensure_dirs()
        self._mock = generate.mock_enabled
        generate.mock_enabled = lambda: True

    def tearDown(self):
        generate.mock_enabled = self._mock
        paths.HOME = self._was["HOME"]
        paths.PROJECTS_DIR = self._was["PROJECTS_DIR"]
        paths.ACTIVE_PROJECT_FILE = self._was["ACTIVE"]
        paths.SETTINGS = self._was["SETTINGS"]
        paths.set_project(self._was["slug"])
        self._tmp.cleanup()


class TheRenderWaitsForTheVerdict(_Home):
    def _subject(self):
        generate.save_style_bible(
            "## Rendering Language" + NL + "Production painting.")
        return store.add_subject("Ryna Sokol", "CHARACTER", "Fugitive pilot",
                                 ["Flight jacket"])

    def test_it_arrives_provisional(self):
        out = generate.subject_portrait(self._subject()["id"], "mock")
        ref = next(r for r in store.list_references() if r["id"] == out["reference"])
        self.assertEqual(ref["status"], "PROVISIONAL")

    def test_accepting_it_approves_it(self):
        out = generate.subject_portrait(self._subject()["id"], "mock")
        self.assertEqual(
            store.set_reference_status(out["reference"], "APPROVED",
                                       "RULED ON THE CAST SCREEN")["status"],
            "APPROVED")

    def test_rejecting_it_quarantines_it(self):
        """A rejected picture must be unreachable by any later stage, not
        merely hidden on this screen."""
        out = generate.subject_portrait(self._subject()["id"], "mock")
        ref = store.set_reference_status(out["reference"], "REJECTED", "no")
        self.assertEqual(ref["status"], "REJECTED")
        self.assertFalse((paths.REF_ORIGINALS / ref["file"]).exists())
        self.assertTrue((paths.REF_QUARANTINE / ref["file"]).exists())

    def test_a_pending_render_is_not_a_style_reference_yet(self):
        """Only approved references ride into other prompts — which is
        the whole point of withholding the approval."""
        out = generate.subject_portrait(self._subject()["id"], "mock")
        self.assertNotIn(out["reference"],
                         [r["id"] for r in store.auto_style_references()])


# ------------------------------------------------------- what the read knows

class TheScreenplayIsTheSource(_Home):
    DRAFT = NL.join([
        "INT. VALLEY CLINIC - DAY",
        "",
        "DR. ADAEZE OYELARAN, fifties, in a Descent field coat that was white",
        "once. She does not look up from the wound.",
        "",
        "EXT. RIDGE - NIGHT",
        "",
        "OYELARAN",
        "Hold still.",
        "",
        "INT. CORRIDOR - LATER",
        "",
        "Reading glasses she does not need, pushed up into grey hair. OYELARAN",
        "has the steadiest hands in the corridor.",
    ])

    def setUp(self):
        super().setUp()
        self._draft(self.DRAFT)

    def _draft(self, text):
        """The stored extraction IS what every reader sees — the raw file
        never reaches one (see `screenplay_two_copies`)."""
        store.set_screenplay("draft.txt", text.encode("utf-8"))
        insights._text_cache.clear()

    def test_it_quotes_the_action_lines_not_the_dialogue_cue(self):
        """A cue is the character about to speak. It is not a description
        of anything, so it counts for the scene and is never quoted."""
        ev = insights.subject_evidence("Dr. Adaeze Oyelaran")
        self.assertTrue(ev["quotes"])
        for q in ev["quotes"]:
            self.assertNotEqual(q["line"].strip(), "OYELARAN")

    def test_the_introduction_leads(self):
        """A screenplay introduces a character in CAPS, and the
        introduction is the description."""
        ev = insights.subject_evidence("Dr. Adaeze Oyelaran")
        self.assertIn("Descent field coat", ev["quotes"][0]["line"])

    def test_every_quote_carries_a_page(self):
        for q in insights.subject_evidence("Dr. Adaeze Oyelaran")["quotes"]:
            self.assertIn("page", q)

    def test_the_roster_walk_and_the_detail_walk_agree(self):
        """The roster prints `n SCENES` from one bulk pass and the header
        prints it from the single-subject call. Two numbers for one fact
        is how a screen loses its credibility."""
        name = "Dr. Adaeze Oyelaran"
        self.assertEqual(insights.subject_scene_counts([name])[name],
                         insights.subject_evidence(name)["scenes"])

    def test_it_finds_them_by_surname_too(self):
        """A draft writes the full name once and the surname thereafter."""
        self.assertGreater(insights.subject_evidence("Dr. Adaeze Oyelaran")["scenes"], 1)

    def test_an_unread_project_answers_zero_rather_than_failing(self):
        store.update_app_state(lambda s: s.update(screenplay=None))
        self._draft("   ")
        self.assertEqual(insights.subject_evidence("Anybody")["scenes"], 0)
        self.assertEqual(insights.subject_scene_counts(["Anybody"]), {"Anybody": 0})


class TheseCostNothing(unittest.TestCase):
    def test_neither_route_calls_a_model(self):
        i = MAIN.index('@app.get("/api/subjects/{sid}/evidence")')
        seg = MAIN[i:MAIN.index('@app.post("/api/subjects/{sid}/generate")', i)]
        for spend in ("generate.", "await ", "provider"):
            self.assertNotIn(spend, seg, spend)


class ThePicturesActuallyReachTheMarkup(unittest.TestCase):
    """No picture had EVER rendered on the cast row, the roster or the
    detail — found 2026-09-12 by reading `getComputedStyle(...)
    .backgroundImage` off the running page, which answered `url("")`.

    `castShot()` returned `background-image:url("...")` and every caller
    interpolated it into `style="${...}"`. The attribute ends at the
    first inner double quote, so the browser parsed
    `style="background-image:url("` and discarded the URL as stray
    markup. It failed everywhere at once and looked like "the pictures
    do not work" rather than like one wrong character."""


    def test_no_inline_style_anywhere_nests_double_quotes(self):
        """The two survivors assign `.style.backgroundImage` directly —
        a property, not an attribute, where quoting is free."""
        import re
        # Comments talk ABOUT the bug; strip them, keeping the line
        # count so a failure still names a real line.
        code = re.sub(r"/\*.*?\*/", lambda m: NL * m.group(0).count(NL),
                      JS, flags=re.S)
        lines = code.split(NL)
        for n, line in enumerate(lines, 1):
            if 'url("' not in line or line.lstrip().startswith("//"):
                continue
            # An assignment may wrap, so read the statement, not the line.
            stmt = NL.join(lines[max(0, n - 2):n])
            self.assertIn("style.backgroundImage", stmt, "line " + str(n))


class NothingOnEitherScreenIsUnderTwelvePixels(unittest.TestCase):
    """The plan's floor, and it was the user's complaint before the plan
    existed: "the font is 7 pixels high - a person cant read that"."""

    SELECTORS = [".cast-name {", ".cast-sub {", ".cast-scenes {",
                 ".cast-kick b {", ".cast-kick span {", ".cast-unrow > b {",
                 ".cast-chip {", ".cd-name {", ".cd-meta {", ".cd-mark {",
                 ".cd-kick {", ".cd-desc {", ".cd-nodesc {", ".cd-edit {",
                 ".cd-quote > .cd-page {", ".cd-quote > i {", ".cd-trait {",
                 ".cd-more {", ".cd-spend {", ".cd-none {",
                 ".cd-fact > b {", ".cd-fact > span {"]

    def test_every_size_on_the_cast_screens(self):
        """Every one of them names a role token. The floor is a property
        of the table now (2026-09-13), not of each rule — which is the
        whole reason the table exists."""
        import re
        for sel in self.SELECTORS:
            m = re.search(r"font-size:\s*var\(--t-[a-z]+\)", block(sel))
            self.assertIsNotNone(m, f"{sel} does not name a role token")

    def test_the_shared_courier_labels_clear_the_floor_everywhere(self):
        """These three were 9.5-10.5px app-wide and this screen patched
        them for itself, because raising them everywhere was not this
        plan's to authorize. LEGIBILITY_FLOOR authorized it on the same
        day, so the patch is gone and the rule is at the source.

        `.text-act` is why the floor is measured from the DOM and not
        from the markup: `<-- Cast` and the gate's link both render
        through it, and neither screen's own CSS mentions it."""
        import re
        self.assertNotIn("#cast-screen .wiz-group-label", CSS)
        for sel in (".wiz-group-label", ".cost", ".text-act"):
            b = CSS.split(NL + sel + " {")[1].split("}")[0]
            m = re.search(r"font-size:\s*var\(--t-[a-z]+\)", b)
            self.assertIsNotNone(m, f"{sel} does not name a role token")


if __name__ == "__main__":
    unittest.main()
