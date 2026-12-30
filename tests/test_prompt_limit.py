"""C9: a prompt an engine cannot take is refused before the spend.

Nothing checked a prompt's length against what an engine will
accept. No limit has ever been hit — 132 takes from 289 to 21,179
characters all succeeded, which is the measurement that ended the "the
prompt is too long" theory — so the built-in engines state no limit. A
custom engine is a user-supplied endpoint with unknown limits, and a
refusal there arrives from the middle of a paid render.
"""
from __future__ import annotations

import _isolated  # noqa: F401 — throwaway home, no real keys

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import generate  # noqa: E402

GEN = (ROOT / "app/generate.py").read_text(encoding="utf-8")
JS = (ROOT / "app/static/app.js").read_text(encoding="utf-8")
MAIN = (ROOT / "app/main.py").read_text(encoding="utf-8")


class NoEngineIsGivenALimitNobodyStated(unittest.TestCase):
    """C9. Inventing a limit for the built-ins would be inventing the
    very constraint the measurement disproved."""

    def test_the_built_ins_state_none(self):
        for p in ("gemini", "openai", "openai-chat"):
            self.assertEqual(generate.prompt_limit(p), 0, p)

    def test_an_unknown_engine_states_none(self):
        self.assertEqual(generate.prompt_limit("nope"), 0)
        self.assertEqual(generate.prompt_limit(""), 0)

    def test_junk_in_the_settings_file_states_none(self):
        was = dict(generate.PROVIDERS)
        try:
            generate.PROVIDERS["j"] = {"label": "J", "prompt_limit": "lots"}
            self.assertEqual(generate.prompt_limit("j"), 0)
            generate.PROVIDERS["j"]["prompt_limit"] = -5
            self.assertEqual(generate.prompt_limit("j"), 0)
        finally:
            generate.PROVIDERS.clear()
            generate.PROVIDERS.update(was)

    def test_a_custom_engine_carries_what_its_owner_stated(self):
        self.assertIn('"prompt_limit": e.get("prompt_limit") or 0,', GEN)
        self.assertIn('int(body.get("prompt_limit") or 0)', MAIN)


class TheLimitIsAGateNotAnApiError(unittest.TestCase):
    def setUp(self):
        self.was = dict(generate.PROVIDERS)
        generate.PROVIDERS["fake"] = {"label": "My Endpoint", "model": "m",
                                      "prompt_limit": 100}

    def tearDown(self):
        generate.PROVIDERS.clear()
        generate.PROVIDERS.update(self.was)

    def test_under_the_limit_passes(self):
        generate._require_prompt_fits("fake", "x" * 100)

    def test_over_it_refuses_with_both_numbers(self):
        with self.assertRaises(generate.GenerationError) as e:
            generate._require_prompt_fits("fake", "x" * 101)
        msg = str(e.exception)
        self.assertIn("101", msg)
        self.assertIn("100", msg)
        self.assertIn("My Endpoint", msg)

    def test_it_says_nothing_was_spent(self):
        """The whole point is that the refusal arrives before the money."""
        with self.assertRaises(generate.GenerationError) as e:
            generate._require_prompt_fits("fake", "x" * 999)
        self.assertIn("Nothing has been spent", str(e.exception))

    def test_it_says_the_limit_may_be_the_wrong_number(self):
        """A limit that only says "too long" leaves the user cutting a
        prompt when the honest answer is usually to raise a figure they
        guessed at."""
        with self.assertRaises(generate.GenerationError) as e:
            generate._require_prompt_fits("fake", "x" * 999)
        self.assertIn("raise the engine's stated limit", str(e.exception))

    def test_no_stated_limit_never_refuses(self):
        generate._require_prompt_fits("gemini", "x" * 100_000)

    def test_it_guards_the_path_that_spends(self):
        i = GEN.index('_require_room("this take")')
        self.assertIn("_require_prompt_fits(provider, override or prompt)",
                      GEN[i:i + 500])

    def test_the_engine_card_states_it_either_way(self):
        """"No stated limit" is a fact, not a blank."""
        self.assertIn("NO STATED PROMPT LIMIT", JS)
        self.assertIn("PROMPTS UP TO ", JS)


if __name__ == "__main__":
    unittest.main()
