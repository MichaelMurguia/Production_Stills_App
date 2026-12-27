"""The Postgres driver is named, never left to SQLAlchemy's default.

2026-10-12 to 2026-10-18: the store answered 502 for a week. Railway
installed SQLAlchemy 2.1, whose default driver for postgresql:// is
psycopg 3; only psycopg2-binary is installed, so `app.db` died at import
with "No module named 'psycopg'".
"""
import _offline  # noqa: F401 — no real network in tests
import pathlib
import unittest

from app import settings

HERE = pathlib.Path(__file__).resolve().parent


class TheDriverIsNamed(unittest.TestCase):
    def test_railway_schemes_get_psycopg2(self):
        for url in ("postgres://u:p@h:5432/railway", "postgresql://u:p@h:5432/railway"):
            self.assertEqual(settings._db_url(url),
                             "postgresql+psycopg2://u:p@h:5432/railway", url)

    def test_an_explicit_driver_and_sqlite_are_left_alone(self):
        for url in ("postgresql+psycopg2://u:p@h/db", "sqlite:///x.db"):
            self.assertEqual(settings._db_url(url), url)

    def test_the_named_driver_is_the_installed_one(self):
        reqs = (HERE.parent / "requirements.txt").read_text(encoding="utf-8")
        self.assertIn("psycopg2-binary", reqs)

    def test_every_dependency_is_pinned_exactly(self):
        # An unpinned SQLAlchemy upgrade took the store down in October 2026.
        reqs = (HERE.parent / "requirements.txt").read_text(encoding="utf-8")
        lines = [l for l in reqs.splitlines() if l.strip() and l[0] != "#"]
        self.assertGreater(len(lines), 8)
        for line in lines:
            self.assertRegex(line, r"^[A-Za-z0-9_.\-]+(\[\w+\])?==[0-9][0-9A-Za-z.]*"
                                   r"(; .+)?$")

    def test_nothing_the_packages_need_is_left_unpinned(self):
        # Only what the pinned packages themselves ask for, so a machine
        # with other versions installed still checks the right list.
        import re
        from importlib import metadata
        reqs = (HERE.parent / "requirements.txt").read_text(encoding="utf-8")
        norm = lambda n: re.sub(r"[-_.]+", "-", n).lower()
        pinned = {norm(re.split(r"[\[=]", l)[0]): l.split("==")[1].split(";")[0]
                  for l in reqs.splitlines() if "==" in l and l[0] != "#"}
        for name, version in pinned.items():
            try:
                if metadata.version(name) != version:
                    self.skipTest("not the pinned environment; CI is")
            except metadata.PackageNotFoundError:
                if name != "uvloop":  # not built for Windows
                    self.skipTest("not the pinned environment; CI is")
        for name in pinned:
            if name == "uvloop":
                continue
            for need in metadata.requires(name) or []:
                if ";" in need:
                    continue  # extras and platform-only needs
                dep = norm(re.match(r"[A-Za-z0-9_.\-]+", need).group())
                self.assertIn(dep, pinned, f"{name} needs {dep}")

    def test_sqlalchemy_resolves_the_psycopg2_dialect(self):
        # Resolves the dialect without importing the driver, so it holds on
        # a machine with no Postgres driver installed, and on any SQLAlchemy.
        from sqlalchemy.engine import make_url
        d = make_url(settings._db_url("postgresql://u:p@h/db")).get_dialect()
        self.assertEqual(d.driver, "psycopg2")


if __name__ == "__main__":
    unittest.main()
