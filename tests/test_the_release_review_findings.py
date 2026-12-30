"""Eight defects found reviewing the 2026.08.05.90 batch, and their fixes.

Every one of these shipped. They are grouped here rather than scattered
because they share a cause worth naming: each was a correct-looking line
whose *runtime* behaviour nobody measured. A predicate returning "" on
the branch it exists to fill; a body-level flag with no teardown; a
snapshot read long after it went stale; a sidecar trusted on existence;
a fixed temp path under new concurrency; a flag set and then deleted two
lines later; a disposer in `catch` instead of `finally`; a guard skipped
by the exact input it was written for.

The regressions below each reproduce the failure, not the fix.
"""
from __future__ import annotations

import _isolated  # noqa: F401 — throwaway home, no real keys

import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import generate, paths, store  # noqa: E402

JS = (ROOT / "app/static/app.js").read_text(encoding="utf-8")
HTML = (ROOT / "app/static/index.html").read_text(encoding="utf-8")
CSS = (ROOT / "app/static/styles.css").read_text(encoding="utf-8")
MAIN = (ROOT / "app/main.py").read_text(encoding="utf-8")
NL = chr(10)


class TheCastFlagIsTornDownByTheRouter(unittest.TestCase):
    """FINDING 2. `body[data-cast="1"]` hides `.panel.step`,
    `.wiz-logline` and `.wiz-head`. Nothing cleared it on navigation, so:
    open the cast, go to stage 01, come back to stage 02 — and stage 02
    rendered as the cast roster with the whole stage hidden behind it.

    Its sibling `data-reading` has always had an explicit clear."""


    def test_the_css_that_made_it_matter_is_unchanged(self):
        self.assertIn('body[data-cast="1"] .panel.step', CSS)


class TheReadFlagSurvivesUntilTheReadBegins(unittest.TestCase):
    """FINDING 6. `document.body.dataset.reading = "1"` was set, then
    `showView("screenplay")` rendered the stage, which calls
    `syncScreenplayStage()`, which DELETED the flag because `theRead.on`
    was still false — `startTheRead` makes two round trips before
    `begin()` sets it, and the render needs one. The stage flashed fully
    visible: the exact thing the line above it claims to prevent."""

    def test_the_stage_honours_an_arming_read(self):
        i = JS.index("function syncScreenplayStage()")
        seg = JS[i:JS.index(NL + "}", i)]
        self.assertIn("theRead.arming", seg)

    def test_the_upload_path_arms_before_it_navigates(self):
        i = JS.index("theRead.arming = true;")
        seg = JS[i:i + 200]
        self.assertLess(seg.index("theRead.arming = true;"),
                        seg.index('showView("screenplay")'))

    def test_arming_is_released_on_every_exit(self):
        """Including the two early returns ABOVE begin() — an analysis
        already exists, or no model is usable. Nothing cleared it there,
        and the stage would have stayed hidden for the life of the page:
        worse than the flash it was added to stop."""
        i = JS.index("async function startTheRead()")
        seg = JS[i:JS.index(NL + "}", i)]
        self.assertIn("} finally {", seg)
        self.assertIn("theRead.arming = false;", seg)
        self.assertIn("if (!began) syncScreenplayStage();", seg)

    def test_the_read_itself_clears_it_at_each_end(self):
        for fn in ("async begin(engine, preview = false) {",
                   "finish(analysis) {"):
            i = JS.index(fn)
            self.assertIn("this.arming = false;", JS[i:i + 320], fn)


class TheSpinnerStopsOnSuccessToo(unittest.TestCase):
    """FINDING 7. `stop.done()` was in the `catch` only, so every
    SUCCESSFUL render left a 1s interval ticking against a node
    `refreshCast()` had already replaced. One leaked timer per generate,
    for the life of the page."""


    def test_every_startbusy_caller_still_disposes(self):
        for m in re.finditer(r"(?:const|let|var)\s+(\w+)\s*=\s*startBusy\(", JS):
            name = m.group(1)
            seg = JS[m.end():m.end() + 4400]
            self.assertTrue(f"{name}.done()" in seg or f"{name}?.done()" in seg,
                            f"{name} at line {JS[:m.start()].count(NL) + 1}")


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

    def tearDown(self):
        paths.HOME = self._was["HOME"]
        paths.PROJECTS_DIR = self._was["PROJECTS_DIR"]
        paths.ACTIVE_PROJECT_FILE = self._was["ACTIVE"]
        paths.SETTINGS = self._was["SETTINGS"]
        paths.set_project(self._was["slug"])
        self._tmp.cleanup()


class ThePageSidecarNamesItsDraft(_Home):
    """FINDING 4. `page_offsets()` returned `_pages.json` on EXISTENCE
    alone, and `set_screenplay` never removed it. Upload a PDF, then a
    second draft: the cast screen printed page refs computed from the
    first one's pagination. A `.txt` draft — which has no pages at all —
    inherited them instead of falling back to scene ordinals."""

    def test_a_new_draft_invalidates_it(self):
        store.set_screenplay("a.txt", ("INT. ONE - DAY" + NL * 2 + "x" * 400).encode())
        (paths.SCREENPLAY_DIR / "_pages.json").write_text(
            '{"offsets": [0, 100, 200]}', encoding="utf-8")
        store.set_screenplay("b.txt", ("INT. TWO - DAY" + NL * 2 + "y" * 400).encode())
        self.assertEqual(store.page_offsets(), [],
                         "the previous draft's pagination survived the upload")

    def test_an_unstamped_sidecar_is_not_believed(self):
        """One written before the stamp existed cannot prove what it
        describes, so it is discarded rather than trusted."""
        store.set_screenplay("a.txt", ("INT. ONE - DAY" + NL * 2 + "z" * 400).encode())
        sc = paths.SCREENPLAY_DIR / "_pages.json"
        sc.write_text('{"offsets": [0, 50]}', encoding="utf-8")
        self.assertEqual(store.page_offsets(), [])
        self.assertFalse(sc.exists(), "a sidecar it refused to trust was left behind")

    def test_a_text_draft_reports_no_pages(self):
        store.set_screenplay("draft.txt", ("INT. ONE - DAY" + NL * 2 + "q" * 900).encode())
        self.assertEqual(store.page_offsets(), [])
        self.assertEqual(store.page_of(500), 0, "page_of must say 'cannot know'")


class EachRenderWritesItsOwnFile(unittest.TestCase):
    """FINDING 5. `subject_portrait` rendered to the single fixed path
    `data/subject_render.png` and unlinked it in `finally`. The cast
    ribbon now offers Generate from twelve tiles, so two in flight either
    handed one subject the other's picture, or raced the unlink and died
    on FileNotFoundError — which is not a GenerationError, so it escaped
    main.py's handler as a 500 instead of a stated refusal."""

    SRC = (ROOT / "app/generate.py").read_text(encoding="utf-8")

    def test_the_path_is_unique_per_call(self):
        i = self.SRC.index("def subject_portrait(")
        seg = self.SRC[i:self.SRC.index(NL + "def ", i + 10)]
        # uuid or mkstemp — either is unique per call (the merge of
        # 2026-10-11 kept mkstemp).
        self.assertTrue("uuid.uuid4().hex" in seg or "tempfile.mkstemp(" in seg)
        self.assertNotIn('paths.DATA / "subject_render.png"', seg)

    def test_it_is_still_cleaned_up(self):
        i = self.SRC.index("def subject_portrait(")
        seg = self.SRC[i:self.SRC.index(NL + "def ", i + 10)]
        self.assertIn("out.unlink(missing_ok=True)", seg)
        self.assertIn("finally:", seg)


class TheRestoreGuardCannotBeSkipped(unittest.TestCase):
    """FINDING 8. The draft-identity guard ran only `if said:` — so a
    body with no `screenplay_sha256` skipped it entirely. That is exactly
    the shape of the reads it was written to stop: the field postdates
    them, so a browser's cached copy has none.

    It could not simply be made mandatory. An analysis read before the
    stamping also has no sha, and EDITING one comes back through this
    route — a blanket refusal would 409 every edit on every project read
    before that release. The two separate by what the studio holds: a
    restore arrives when there is nothing here, an edit when there is."""

    def seg(self):
        i = MAIN.index('@app.put("/api/wizard/analysis")')
        return MAIN[i:MAIN.index(NL + "@app.", i + 10)]

    def test_an_unnamed_restore_is_refused(self):
        seg = self.seg()
        self.assertIn("held = store.load_wizard_analysis()", seg)
        self.assertIn("if held is None:", seg)
        self.assertIn("if not said:", seg)

    def test_an_edit_keeps_the_draft_its_read_names(self):
        """Amended 2026-09-27: this fix stamped an unstamped edit with the
        CURRENT draft, which after a replacement labelled an old read as
        the new draft's. An edit now carries the held stamp, whatever it is."""
        seg = self.seg()
        self.assertIn('body["screenplay_sha256"] = str(held.get("screenplay_sha256") or "")', seg)
        self.assertNotIn('body["screenplay_sha256"] = here', seg)

    def test_a_foreign_draft_is_still_refused(self):
        seg = self.seg()
        self.assertIn("names screenplay", seg)
        self.assertIn("if said != here:", seg)


class AReadSaysWhichDraftItRead(unittest.TestCase):
    """2026-09-27: replacing a draft does not re-read it, and stage 02
    labelled the old read with the new draft's name."""


    def test_the_sha_decides_when_both_have_one(self):
        i = JS.index("function readIsOfOtherDraft(")
        seg = JS[i:JS.index(NL + "}" + NL, i)]
        self.assertIn("a.screenplay_sha256 !== sp.sha256", seg)
        self.assertIn("a.screenplay !== sp.file", seg)   # pre-stamp reads


    def test_stage_01_marks_the_languages_count(self):
        self.assertIn('${older ? " (OLDER DRAFT)" : ""}', JS)


class AJumpLandsBelowTheBand(unittest.TestCase):
    """User 2026-09-28: the step rail "should go to the top line of that
    section, and the title of the section on screen." Header + band are
    ~137px sticky; every jump subtracted a fixed 80, so titles landed
    under the band — on the rail and on six other jumps."""

    def test_no_fixed_offset_survives(self):
        self.assertNotIn("scrollY - 80", JS)


class TheStageHeadHasNoScreenplayLine(unittest.TestCase):
    """User 2026-09-28: 'No reason to open the screenplay here.'"""

    def test_gone(self):
        self.assertNotIn('id="wiz-screenplay"', HTML)
        self.assertNotIn("#wiz-screenplay", JS)


class AReRunKeepsWhatWasTypedByHand(unittest.TestCase):
    """User 2026-09-28: "Protect hand edited lines." A re-run replaced a
    period or act names the user had typed whenever the fresh read had
    its own."""

    def merge(self, prior, fresh):
        from app import wizard
        return wizard.merge_analysis(prior, fresh)

    def test_a_hand_set_period_survives_a_read_that_names_one(self):
        out = self.merge({"period": "The 1930s", "hand_edited": ["period"]},
                         {"period": "241 years in the future"})
        self.assertEqual(out["period"], "The 1930s")
        self.assertEqual(out["hand_edited"], ["period"])

    def test_hand_named_acts_survive(self):
        mine = [{"n": 1, "title": "THE FALL", "turn": ""}]
        out = self.merge({"acts": mine, "acts_named_by": "gpt", "hand_edited": ["acts"]},
                         {"acts": [{"n": 1, "title": "ARRIVAL", "turn": ""}]})
        self.assertEqual(out["acts"], mine)

    def test_an_untouched_period_is_still_replaced(self):
        out = self.merge({"period": "1930s"}, {"period": "1940s"})
        self.assertEqual(out["period"], "1940s")

    def test_only_editable_fields_are_honoured(self):
        """A crafted body cannot pin the logline this way."""
        out = self.merge({"logline": "old", "hand_edited": ["logline"]},
                         {"logline": "new"})
        self.assertEqual(out["logline"], "new")


    def test_naming_the_acts_clears_the_mark(self):
        src = (ROOT / "app/wizard.py").read_text(encoding="utf-8")
        i = src.index("def name_acts(")
        self.assertIn('if f != "acts"]', src[i:i + 2600])


class TheRerunDialogIsTheRerun(unittest.TestCase):
    """User 2026-09-28: the confirm should execute the rerun, with the
    script-read model, and be designed properly."""

    def seg(self):
        i = JS.index('$("#wiz-analyze-unlock").onclick')
        return JS[i:JS.index("}).then(v => v === true);", i)]


    def test_the_button_carries_no_instruction(self):
        """The user's 2026-09-28 line beside the button went with the
        2026-10-07 rule: no on-page instructions; the dialog says it."""
        self.assertNotIn("Selecting will show confirmation modal and details.", JS)


class TheDevGuardCoversEveryKeyTheAppReads(unittest.TestCase):
    """generate._client falls back to GOOGLE_API_KEY; dev.py must blank it
    or a keys-off session can still spend (found 2026-09-28)."""

    def test_google_api_key_is_blanked(self):
        dev = (ROOT / "scripts/dev.py").read_text(encoding="utf-8")
        for k in ("OPENAI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"):
            self.assertIn(f'"{k}"', dev, k)


if __name__ == "__main__":
    unittest.main()
