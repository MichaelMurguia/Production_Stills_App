"""Stop 1 of the first-user-test plan: nothing is lost, nothing refuses silently.

Ada's session, 2026-08-23 (FEEDBACK_PLAN_2026-08-23.md, items B1/B2/B3.2).
Three of these are things a user hit in the first forty minutes of the first
real test, and all three share a shape: the app knew something and did not
say it.

  B1  An answer rendered as saved that was never saved.
  B2  Two controls refused with no statement of what they wanted.
  B3.2 A launcher that reinstalled its dependencies on every start and
       introduced itself by the wrong product name.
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
CSS = (ROOT / "app/static/styles.css").read_text(encoding="utf-8")
BAT = (ROOT / "run.bat").read_text(encoding="utf-8")
INSTALL = (ROOT / "INSTALL.md").read_text(encoding="utf-8")


def block(start: str, end: str) -> str:
    """Source between two markers — bounded by the next real landmark rather
    than a character count, which drifts into the following function as the
    file grows."""
    i = JS.index(start)
    return JS[i:JS.index(end, i)]


class AnAnswerIsNeverShownAsSavedUnlessItWas(unittest.TestCase):
    """B1.1 — 'if I reload the page I can tell you that stuff's going away.
    I don't know where.'"""


    def test_no_write_path_swallows_its_failure(self):
        """B1.2 swept the file. The remaining `catch(() => {})` calls are all
        READS — health polls and status badges, where a toast on every failed
        poll would be noise. A write that appears here again is a regression."""
        for m in re.finditer(r"catch\(\(\) => \{\}\)", JS):
            seg = JS[max(0, m.start() - 320):m.start()]
            self.assertNotRegex(
                seg, r'method:\s*"(PUT|POST|DELETE)"',
                f"a write at offset {m.start()} swallows its own failure")


class ARefusalSaysWhatItWants(unittest.TestCase):
    """B2.1 — 'why isn't it allowing you to repair region. I don't know why
    that's a bug.' The author could not diagnose his own disabled button on a
    call; a customer has no chance."""

    def test_the_repair_dialog_has_a_gate_line(self):
        self.assertIn('data-f="gate"', JS)


class TheLauncherIntroducesTheRightProduct(unittest.TestCase):
    """B3.2 — reported repeated Windows security warnings."""

    def test_it_no_longer_names_the_proof_project(self):
        """Customers downloading Screenboard Studio were greeted by
        'Beltminer Production Stills' — the proof production's name, leaked
        into the shipped launcher."""
        self.assertNotIn("Beltminer", BAT)
        self.assertIn("Screenboard Studio", BAT)

    def test_dependencies_do_not_reinstall_on_every_launch(self):
        """A network fetch from a batch script at every start: slow,
        offline-hostile, and a behaviour heuristic scanners score against an
        unsigned script."""
        self.assertIn("python -c \"import fastapi", BAT)
        self.assertIn("if errorlevel 1 (", BAT)
        i = BAT.index("python -m pip install")
        self.assertLess(BAT.index("if errorlevel 1 ("), i,
                        "pip must run only behind the probe")

    def test_the_probe_covers_every_declared_dependency(self):
        """A dependency added to requirements.txt but missing from the probe
        would never trigger the install, and the app would fail to boot after
        an upgrade with no explanation."""
        probe = BAT[BAT.index('python -c "import') : BAT.index('" >nul')]
        for module in ("fastapi", "uvicorn", "multipart", "PIL",
                       "google.genai", "openai", "pypdf", "cryptography"):
            self.assertIn(module, probe, module)
        # What we ask for, not what those packages pull in; a package pinned
        # per Python version is still one dependency.
        ours = (ROOT / "requirements.txt").read_text(encoding="utf-8").split(
            "# Pulled in by the packages above.")[0]
        declared = {ln.split("=")[0].split("[")[0].strip()
                    for ln in ours.splitlines()
                    if ln.strip() and not ln.startswith("#")}
        self.assertEqual(len(declared), 8,
                         "a dependency changed — update the probe in run.bat")

    def test_a_failed_install_says_why_instead_of_vanishing(self):
        self.assertIn("Dependency install failed", BAT)
        self.assertIn("exit /b 1", BAT)

    def test_the_antivirus_case_is_documented_separately(self):
        """The existing section covers 'unknown publisher', which is a
        different dialog from a different subsystem — following it would not
        have helped him, and the docs implied it would."""
        self.assertIn("If your antivirus warns about a trojan or virus", INSTALL)
        i = INSTALL.index("If your antivirus warns")
        seg = INSTALL[i:i + 1500]
        self.assertIn("different", seg.lower())
        self.assertIn("exclusion", seg.lower())
        self.assertIn("detection name", seg.lower(),
                      "an unnamed false positive cannot be submitted to a vendor")


class StageFourIsCompleteWhenAPanelIsApproved(unittest.TestCase):
    """The deadlock behind 'Approved a panel, 5 did not unlock'.

    The VIEW named "boards" is stage 04, Panels; the view named "assembly"
    is stage 05, Boards. Stage 04's completion read `bo.assembled` — the
    count of assembled BOARDS, which is stage 05's own output. So 04 could
    never complete, the frontier never advanced past it, and 05 rendered
    LOCKED however many panels were approved. Clicking the locked cell let
    you through, which is why it survived: it looked like a cosmetic lie
    rather than a stuck gate."""

    def test_stage_four_reads_the_panels_summary(self):
        b = block("const complete = {", "const BLOCK_STAGE")
        self.assertIn("boards: (pn.approved || 0) > 0", b)

    def test_it_no_longer_reads_the_boards_summary(self):
        b = block("const complete = {", "const BLOCK_STAGE")
        self.assertNotIn("boards: (bo.assembled", b,
                         "stage 04 cannot be gated on stage 05's output")

    def test_stage_five_still_reads_boards(self):
        b = block("const complete = {", "const BLOCK_STAGE")
        self.assertIn("assembly: (bo.approved || 0) > 0", b)

    def test_an_approved_panel_completes_stage_04(self):
        """Not an assembled board, which is stage 05's own output."""
        comp = block("const complete = {", "const BLOCK_STAGE")
        self.assertIn("boards: (pn.approved || 0) > 0", comp)


class TheBandActuallyUnlocksFive(unittest.TestCase):
    """Behaviour, not source strings — this runs the real band logic out of
    app.js under node against two states.

    Needed because the string assertions above would have passed against the
    broken code too: `boards: (bo.assembled || 0) > 0` is a perfectly
    plausible line. Only executing it shows that stage 05 never opens.
    Skips where node is unavailable; the source assertions still stand."""

    HARNESS = """
%(order)s
function bandFor(ss) {
  const pd = ss.production_design || {}, bd = ss.breakdowns || {},
        pn = ss.panels || {}, bo = ss.boards || {};
%(complete)s
  const frontier = STAGE_ORDER.find(s => !complete[s]) || "assembly";
  const i = STAGE_ORDER.indexOf(frontier);
  return { frontier, locked: STAGE_ORDER.filter((s, n) => n > i) };
}
const base = { screenplay: "x.pdf", production_design: { bible_saved: true },
               breakdowns: { locked: 1, drafts: 1 } };
const out = {
  none: bandFor({ ...base, panels: { approved: 0, candidates: 3 },
                  boards: { assembled: 0, approved: 0 } }),
  one:  bandFor({ ...base, panels: { approved: 1, candidates: 3 },
                  boards: { assembled: 0, approved: 0 } }),
};
console.log(JSON.stringify(out));
"""

    def band(self) -> dict:
        import json as _json
        import shutil
        import subprocess
        import tempfile
        if not shutil.which("node"):
            self.skipTest("node not available")
        i = JS.index("const STAGE_ORDER = [")
        order = JS[i:JS.index(chr(10), i) + 1]
        a = JS.index("const complete = {")
        complete = JS[a:JS.index("const BLOCK_STAGE", a)]
        src = self.HARNESS % {"order": order, "complete": complete}
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "band.js"
            f.write_text(src, encoding="utf-8")
            r = subprocess.run(["node", str(f)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return _json.loads(r.stdout)

    def test_five_is_locked_until_a_panel_is_approved(self):
        self.assertIn("assembly", self.band()["none"]["locked"])

    def test_five_opens_the_moment_one_panel_is_approved(self):
        """The reported failure: 'Approved a panel, 5 did not unlock.'"""
        b = self.band()["one"]
        self.assertNotIn("assembly", b["locked"])
        self.assertEqual(b["frontier"], "assembly")

    def test_an_assembled_board_is_not_what_opens_stage_five(self):
        """Stage 05 is where boards are MADE. Gating it on a board existing
        is the deadlock, and it reads as plausible in review — which is why
        this test executes the logic instead of reading it."""
        b = self.band()["one"]
        self.assertEqual(b["locked"], [],
                         "nothing should be locked with zero boards assembled")


if __name__ == "__main__":
    unittest.main()
