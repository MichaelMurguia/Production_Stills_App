"""A cut connection must not read as a failed render (user 2026-08-09).

A long render outlives the request: a gateway cuts the connection at ~1 min but
the engine finishes and the take lands on disk (the raw 4K image, then the
record). The client used to show a 502 "Generation failed" for a render that was
actually completing. Now a gateway cut keeps the pending tile up and polls for
the take. These assert the wiring stays in place (frontend-only behavior).
"""
from __future__ import annotations

import _isolated  # noqa: F401 — throwaway home, no real keys

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

JS = (ROOT / "app/static/app.js").read_text(encoding="utf-8")


class RenderResilienceWiring(unittest.TestCase):
    def test_api_tags_gateway_errors(self):
        i = JS.index("async function api(")
        block = JS[i:JS.index("\n}\n", i)]
        self.assertIn("err.gateway = !(data && data.detail)", block,
                      "api() must mark errors with no app JSON detail as gateway cuts")
        self.assertIn("err.status = res.status", block)


class TheRecordSurvivesAnOddReference(unittest.TestCase):
    """A paid render must never be thrown away by bookkeeping.

    2026-08-15, production: generation returned {"detail": "'sha256'"} —
    a KeyError from the take-record write, which happens AFTER the image
    has come back from the engine. The reference list was built with
    r["sha256"], so one reference missing one field destroyed a render
    the user had already paid for."""

    def test_the_record_reads_references_defensively(self):
        src = (ROOT / "app/generate.py").read_text(encoding="utf-8")
        i = src.index('"references": [{"id": r.get("id"')
        row = src[i:i + 260]
        for f in ('r.get("id"', 'r.get("role"', 'r.get("sha256"'):
            self.assertIn(f, row)
        self.assertNotIn('r["sha256"]', row,
                         "a missing field must not raise after the spend")

if __name__ == "__main__":
    unittest.main()
