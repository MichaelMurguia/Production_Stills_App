"""Every test file isolates itself before it can import the app.

See _isolated.py for what happened without this."""
from __future__ import annotations

import _isolated  # noqa: F401 — throwaway home, no real keys

import ast
import os
import unittest
from pathlib import Path

from app import paths

TESTS = Path(__file__).resolve().parent


class EveryFileIsIsolated(unittest.TestCase):
    def test_isolated_is_the_first_import(self):
        for f in sorted(TESTS.glob("test_*.py")):
            tree = ast.parse(f.read_text(encoding="utf-8"))
            imports = [n for n in tree.body
                       if isinstance(n, (ast.Import, ast.ImportFrom))
                       and getattr(n, "module", "") != "__future__"]
            with self.subTest(file=f.name):
                self.assertTrue(
                    imports and isinstance(imports[0], ast.Import)
                    and imports[0].names[0].name == "_isolated",
                    f"{f.name} must `import _isolated` before any other import")

    def test_the_app_started_in_the_throwaway_home(self):
        self.assertEqual(os.environ["SCREENBOARD_HOME"], _isolated.HOME)
        self.assertEqual(paths._START_HOME, Path(_isolated.HOME))
        self.assertNotEqual(paths._START_HOME, paths.ROOT)


if __name__ == "__main__":
    unittest.main()
