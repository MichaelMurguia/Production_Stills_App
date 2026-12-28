"""A hand-edited prompt can be SAVED onto the panel (user 2026-08-16: "I
need to be able to Save the prompt once I edit it — explicit button").

An edit that rides one take is a test; a correction the compile cannot
express is a standing fact about the panel. But a saved prompt is the
sharpest override in the app: while one exists, steps 01–04 no longer write
that panel's render text, so editing the camera or the required objects
changes nothing visible. That is precisely the silent gate the product
rules forbid, so most of what is pinned here is the STATE being readable
before it is hit, not the storage."""
from __future__ import annotations

import _isolated  # noqa: F401 — throwaway home, no real keys

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

JS = (ROOT / "app/static/app.js").read_text(encoding="utf-8")
CSS = (ROOT / "app/static/styles.css").read_text(encoding="utf-8")
GEN = (ROOT / "app/generate.py").read_text(encoding="utf-8")
MAIN = (ROOT / "app/main.py").read_text(encoding="utf-8")


def preview_block() -> str:
    """The whole preview handler, bounded by the next handler rather than by
    a character count — a fixed window silently stops covering the code it
    was written to pin as the block grows."""
    i = JS.index('$("[data-f=preview]", card).onclick')
    j = JS.index("// Composition check (2026-08-13)", i)
    return JS[i:j]


class TheEditorCanSave(unittest.TestCase):

    def test_the_editor_loads_what_a_render_would_send(self):
        self.assertIn('return {"prompt": saved or compiled,', MAIN)
        self.assertIn('"compiled": compiled,', MAIN)
        self.assertIn('"saved": bool(saved),', MAIN)


class TheOverrideIsReadableAsState(unittest.TestCase):

    def test_the_alert_is_amber(self):
        self.assertIn(".step-meta-alert { color: var(--accent); }", CSS)


class TheStoreHoldsIt(unittest.TestCase):
    def setUp(self):
        import tempfile
        from app import paths
        self.tmp = tempfile.TemporaryDirectory()
        home = Path(self.tmp.name)
        for n in ("SPECS_DIR", "DATA", "PROJECT_STATE_DIR"):
            pass
        self._old = {k: getattr(paths, k) for k in ("SPECS_DIR", "SPEC_LOCKS", "APPROVAL_LOG")}
        (home / "specs").mkdir(parents=True)
        (home / "state").mkdir(parents=True)
        paths.SPECS_DIR = home / "specs"
        paths.SPEC_LOCKS = home / "specs" / "locks.json"
        paths.APPROVAL_LOG = home / "state" / "approval_log.md"
        self.spec = {
            "specification_id": "TEST_V001", "subject": "t", "mode": "CANON_EXTRACTION",
            "board_type": "SCENE", "panels": [
                {"id": "P01", "title": "t", "purpose": "p", "required_objects": ["x"]}],
            "evidence_ledger": [],
        }
        (paths.SPECS_DIR / "TEST_V001.json").write_text(
            json.dumps(self.spec), encoding="utf-8")

    def tearDown(self):
        from app import paths
        for k, v in self._old.items():
            setattr(paths, k, v)
        self.tmp.cleanup()

    def test_a_long_prompt_saves_and_clears(self):
        from app import store
        body = "X" * 400
        r = store.amend_panel_prompt("TEST_V001", "P01", body)
        self.assertTrue(r["saved"])
        self.assertEqual(store.panel_prompt_override("TEST_V001", "P01"), body)
        r2 = store.amend_panel_prompt("TEST_V001", "P01", "")
        self.assertFalse(r2["saved"])
        self.assertTrue(r2["was_saved"])
        self.assertEqual(store.panel_prompt_override("TEST_V001", "P01"), "")

    def test_a_prompt_too_short_to_be_one_is_refused(self):
        """A saved prompt REPLACES the compile — canon rules, camera,
        reference scopes and all. A stray one-line paste would silently
        strip the panel of everything that governs it."""
        from app import store
        with self.assertRaises(ValueError) as cm:
            store.amend_panel_prompt("TEST_V001", "P01", "make it cooler")
        self.assertIn("too short", str(cm.exception))

    def test_saving_is_journaled(self):
        from app import store, paths
        store.amend_panel_prompt("TEST_V001", "P01", "Y" * 400)
        log = paths.APPROVAL_LOG.read_text(encoding="utf-8")
        self.assertIn("prompt SAVED by hand", log)
        self.assertIn("steps 01–04 no longer compile", log)


class TheRenderUsesIt(unittest.TestCase):
    def test_a_saved_prompt_rides_every_take(self):
        self.assertIn(
            'override = asked or str(panel.get("prompt_override", "")).strip()',
            GEN)

    def test_but_it_does_not_freeze_the_art_direction(self):
        """User-hit 2026-08-22. The editor opens on the COMPILED prompt,
        so saving after any edit froze the VISUAL STYLE block too and the
        panel could never see a Bible change. The panel's own words stay;
        the production's art direction is re-applied at render time."""
        i = GEN.index('asked = (render_prompt or "").strip()')
        self.assertIn("saved_prompt_now(spec, panel)",
                      GEN[i:i + 700])

    def test_a_per_call_override_still_wins(self):
        """The one-take test path has to be able to try something OTHER
        than what is saved, or a saved prompt could never be experimented
        against."""
        i = GEN.index('asked = (render_prompt or "").strip()')
        self.assertIn("render_prompt or", GEN[i:i + 120])
        self.assertLess(GEN[i:i + 200].index("render_prompt"),
                        GEN[i:i + 200].index("prompt_override"))

    def test_the_take_records_which_kind_of_override_it_was(self):
        self.assertIn('record["prompt_override_scope"]', GEN)
        self.assertIn('"panel" if saved and', GEN)


if __name__ == "__main__":
    unittest.main()
