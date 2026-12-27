"""A studio installs the packages the suite passed with, never whatever was
released that morning."""
from __future__ import annotations

import _isolated  # noqa: F401 — a throwaway home, before anything else
import re
import sys
import unittest
from importlib import metadata
from pathlib import Path

LINES = [ln for ln in (Path(__file__).resolve().parent.parent
                       / "requirements.txt").read_text(encoding="utf-8").splitlines()
         if ln.strip() and not ln.startswith("#")]


def norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


class EveryDependencyIsPinned(unittest.TestCase):
    def test_every_line_names_one_exact_version(self):
        self.assertGreater(len(LINES), 8)
        for line in LINES:
            self.assertRegex(
                line, r"^[A-Za-z0-9_.\-]+(\[\w+\])?==[0-9][0-9A-Za-z.]*(; .+)?$")

    def test_nothing_the_packages_need_is_left_unpinned(self):
        here = {"python_version": "%d.%d" % sys.version_info[:2],
                "sys_platform": sys.platform}
        pinned: dict[str, str] = {}
        for line in LINES:
            spec, _, marker = line.partition(";")
            if marker and not eval(marker, {}, here):  # our own file
                continue
            name, version = spec.split("==")
            self.assertNotIn(norm(name), pinned, "two versions for one Python")
            pinned[norm(name.split("[")[0])] = version.strip()
        for name, version in pinned.items():
            try:
                have = metadata.version(name)
            except metadata.PackageNotFoundError:
                have = ""
            if have != version:
                self.skipTest("not the pinned environment; CI is")
        for name in pinned:
            for need in metadata.requires(name) or []:
                if ";" in need:
                    continue  # extras and platform-only needs
                dep = norm(re.match(r"[A-Za-z0-9_.\-]+", need).group())
                self.assertIn(dep, pinned, f"{name} needs {dep}")


if __name__ == "__main__":
    unittest.main()
