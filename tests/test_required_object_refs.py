"""A required object names a subject the way the SCRIPT does (user-caught
2026-08-16: "the script specifically mentions Sal — why would the required
objects not pick up Sal Craft? I had to add manually").

The matcher asked whether the phrase contained the cast card's WHOLE name.
`Sal inside the cryochamber` contains "Sal" and not "Sal Craft", so it
failed — and so did every other multi-word character in the production:
Kyra McGuire, Tom McGuire, Charlie Stanner, John Stanner. Only a card
named with a single token, like GT40, ever matched.

On the user's own breakdown the score was 0 of 24. The failure was silent:
no REF marker on the tile, and nothing anywhere saying why."""
from __future__ import annotations

import _isolated  # noqa: F401 — throwaway home, no real keys

import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

JS = (ROOT / "app/static/app.js").read_text(encoding="utf-8")

# The user's real cast, and their real breakdown's objects.
CAST = [
    {"name": "SAL CRAFT", "ref_ids": [1, 2]},
    {"name": "KYRA McGUIRE", "ref_ids": [1]},
    {"name": "TOM McGUIRE", "ref_ids": []},          # cast, but no photos
    {"name": "GT40", "ref_ids": [3]},
    {"name": "CHARLIE STANNER", "ref_ids": [1]},
    {"name": "JOHN STANNER", "ref_ids": [1]},
]


def subject_for(o, cast=CAST):
    """breakdown.js's own referenceFor, run in node."""
    sheet = (ROOT / "app/static/breakdown.js").read_text(encoding="utf-8")

    def cut(text, a, b):
        i = text.index(a)
        return text[i:text.index(b, i) + len(b)]
    refs = [{"id": i, "status": "APPROVED", "role": ""} for s in cast for i in s.get("ref_ids") or []]
    code = (cut(JS, "const wordIn =", ";\n") + cut(JS, "let NAME_STOPWORDS", "]);\n")
            + cut(JS, "const normName", "chamber\n") + cut(JS, "const nameWords", ";\n")
            + cut(sheet, "const keyPicture", ";\n") + cut(sheet, "function referenceFor(", "\n}\n")
            + f"console.log(referenceFor({json.dumps({'subjects': cast, 'refs': refs})},"
              f"{json.dumps(o)})?.name || '')")
    got = subprocess.run(["node", "-"], input=code, capture_output=True, text=True,
                         encoding="utf-8", check=True).stdout.strip()
    return got or None


@unittest.skipUnless(shutil.which("node"), "node not installed")
class TheScriptsWordingFindsTheCard(unittest.TestCase):
    def test_a_first_name_in_a_phrase_finds_the_card(self):
        for o in ("sal inside the cryochamber",
                  "restraints across sal's chest, arms, and legs",
                  "sal's fogging breath",
                  "airlock hatch behind sal",
                  "frost-covered sal"):
            self.assertEqual(subject_for(o), "SAL CRAFT", o)

    def test_a_possessive_is_still_the_name(self):
        """The apostrophe is a word boundary, so "Sal's" contains "sal"."""
        self.assertEqual(subject_for("rime covering sal's eyes"), "SAL CRAFT")

    def test_a_single_token_card_still_works(self):
        self.assertEqual(subject_for("gt40 cockpit controls"), "GT40")

    def test_a_shared_surname_is_ambiguous(self):
        self.assertEqual(subject_for("stanner drive housing"), None,
                         "two Stanners — ambiguous, so it refuses")
        self.assertEqual(subject_for("charlie in the shotgun seat"),
                         "CHARLIE STANNER")

    def test_ambiguity_refuses_rather_than_guessing(self):
        """"McGuire" belongs to two characters. Picking one would attach
        the wrong face to a panel, which is worse than no marker — and it
        is ambiguous whether or not both have been photographed, so the
        whole cast is what decides it, not the photographed part of it."""
        self.assertIsNone(subject_for("mcguire steps forward"))
        self.assertEqual(subject_for("kyra, late 20s"), "KYRA McGUIRE",
                         "the given name is still unambiguous")

    def test_a_cast_card_with_no_photos_is_not_a_reference(self):
        """Tom is cast but has no images — there is nothing to offer, and
        claiming otherwise would be a marker that leads nowhere."""
        self.assertIsNone(subject_for("tom stepping from shadow"))

    def test_an_unrelated_object_matches_nothing(self):
        for o in ("whole cryochamber", "curved glass door",
                  "vapor leaking from the seals", "freezing gas"):
            self.assertIsNone(subject_for(o), o)

    def test_the_old_rule_would_have_found_none_of_them(self):
        """The regression this pins: 0 of 24 on the user's own breakdown."""
        def old(o):
            return next((s["name"] for s in CAST if s["ref_ids"]
                         and (s["name"].lower() in o or o in s["name"].lower())), None)
        sal = ["sal inside the cryochamber", "sal's eyes", "frost-covered sal",
               "sweat beads on sal's face"]
        self.assertEqual([old(o) for o in sal], [None] * 4)
        self.assertEqual([subject_for(o) for o in sal], ["SAL CRAFT"] * 4)


class TheSourceKeepsOneMatcher(unittest.TestCase):
    def test_word_in_is_defined_once(self):
        """It was copied — the locations table had one and the required-
        object matcher grew another. Two copies of a matching rule is how
        two surfaces start disagreeing about what counts as a match."""
        self.assertEqual(JS.count("const wordIn = (needle, hay)"), 1)
        self.assertIn("\nconst wordIn = (needle, hay)", JS,
                      "at module scope, so both callers see it")

    def test_short_words_are_not_matched_on(self):
        i = JS.index("const nameWords = n =>")
        self.assertIn("w.length >= 3", JS[i:i + 200])


if __name__ == "__main__":
    unittest.main()
