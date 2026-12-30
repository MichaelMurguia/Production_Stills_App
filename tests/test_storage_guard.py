"""Disk space is a gate, not a 502 (user 2026-08-07).

Region repair on a live studio returned:

    POST …/candidates/CAND-0066/repair failed (502) —
    {"detail":"region repair failed: [Errno 28] No space left on device"}

A cloud studio is one Railway service with one volume mounted at
SCREENBOARD_HOME. Takes are never upscaled, so a 4K PNG is 20–40 MB and
every one is kept until it is rejected AND deleted — and nothing measured
the volume, warned about it, or refused a write that could not fit. The
first sign of a full disk was a paid render dying half-written.
"""
from __future__ import annotations

import _isolated  # noqa: F401 — throwaway home, no real keys

import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import generate, paths, storage  # noqa: E402



class TheGuard(unittest.TestCase):
    def test_it_refuses_before_the_spend(self):
        with mock.patch.object(storage, "free_bytes", return_value=10 * 1024 * 1024):
            with self.assertRaises(storage.OutOfSpace) as cm:
                storage.require_room(what="this take")
        msg = str(cm.exception)
        self.assertIn("Not enough disk space for this take", msg)
        self.assertIn("nothing was charged", msg)
        self.assertIn("rejected takes", msg, "it must say how to reclaim")

    def test_it_allows_a_healthy_disk(self):
        with mock.patch.object(storage, "free_bytes", return_value=50 << 30):
            storage.require_room()          # must not raise

    def test_an_unmeasurable_disk_never_blocks(self):
        """A guess must not stop the app from working."""
        with mock.patch.object(storage, "free_bytes", return_value=0):
            storage.require_room()

    def test_the_headroom_covers_a_4k_take(self):
        self.assertGreaterEqual(storage.RENDER_HEADROOM, 100 * 1024 * 1024)

    def test_every_render_path_is_guarded(self):
        """Repair was the one that failed; the others write the same kind
        of file and would have failed the same way."""
        import re
        src = (ROOT / "app/generate.py").read_text(encoding="utf-8")
        for fn, what in (("def repair_region", "this repair"),
                         ("def rerender_full", "this re-render"),
                         ("def generate_panel", "this take"),
                         ("def derive_materials", "this study")):
            i = src.index(fn)
            # bound the function properly — a fixed slice silently stops
            # covering it as it grows
            m = re.search(r"\n(?=def |@app)", src[i + 1:])
            body = src[i:i + 1 + m.start()] if m else src[i:]
            self.assertIn(f'_require_room("{what}")', body, fn)

    def test_the_refusal_reaches_the_user_as_a_stated_error(self):
        """OutOfSpace is not a GenerationError, so it would have bypassed
        every stated-error handler and become a 500."""
        with mock.patch.object(storage, "free_bytes", return_value=1):
            with self.assertRaises(generate.GenerationError):
                generate._require_room("this take")


class TheReadout(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="sb-stor-"))
        self._home, self._projects = paths.HOME, paths.PROJECTS_DIR
        paths.HOME = self.tmp
        paths.PROJECTS_DIR = self.tmp / "projects"

    def tearDown(self):
        paths.HOME, paths.PROJECTS_DIR = self._home, self._projects
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_it_reports_the_volume(self):
        u = storage.usage()
        self.assertGreater(u["total"], 0)
        self.assertEqual(u["used"], 0)

    def test_it_names_what_is_using_the_space(self):
        base = paths.PROJECTS_DIR / "show"
        for rel, n in (("data/boards/SPEC/CAND-0001.png", 5000),
                       ("data/references/originals/r.png", 1000),
                       ("pre-import-20260807-120000.zip", 3000)):
            (base / rel).parent.mkdir(parents=True, exist_ok=True)
            (base / rel).write_bytes(b"x" * n)
        u = storage.breakdown()
        self.assertEqual(u["kinds"], {"boards": 5000, "rejected": 0, "kept": 3000, "rest": 1000})
        self.assertEqual((u["productions"], u["used"]), ({"show": 6000}, 9000))

    def test_human_reads_as_a_size(self):
        self.assertEqual(storage.human(2 << 30), "2.0 GB")
        self.assertEqual(storage.human(5 << 20), "5.0 MB")


if __name__ == "__main__":
    unittest.main()
