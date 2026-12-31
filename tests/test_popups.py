"""The shared pop-ups (rule 48): questions, messages, the color windows and
the bar that shows when the app stops answering."""
import _isolated  # noqa: F401

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from app import main, paths, store, wizard

STATIC = Path(__file__).resolve().parent.parent / "app/static"
POP = (STATIC / "popups.js").read_text(encoding="utf-8")
PAGES = {f.name: f.read_text(encoding="utf-8") for f in STATIC.glob("*.js")}


class Colors(unittest.TestCase):
    def setUp(self):
        tmp = Path(tempfile.mkdtemp(prefix="popups-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        for name in ("DATA", "REFERENCES_DIR", "REFERENCES_INDEX", "REJECTED_DIR", "THUMBS_DIR"):
            if hasattr(paths, name):
                p = mock.patch.object(paths, name, tmp / Path(getattr(paths, name)).name)
                p.start()
                self.addCleanup(p.stop)
        if hasattr(paths, "ensure_dirs"):
            paths.ensure_dirs()
        self.api = TestClient(main.app)

    def add(self, name, hexv, language="GRM", approve=False):
        r = self.api.post("/api/references/swatch", json={"name": name, "hex": hexv, "language": language, "approve": approve})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["id"]

    def now(self):
        return {r["id"]: (r["status"], wizard.parse_swatch_notes(r["notes"])) for r in store.list_references()}

    def test_a_color_added_from_a_world_stays_in_it(self):
        """It used to join every world."""
        i = self.add("Oxide rust", "#8A4B2E", "RESISTANCE", True)
        status, note = self.now()[i]
        self.assertEqual((status, note["language"], note["name"], note["hex"]), ("APPROVED", "RESISTANCE", "OXIDE RUST", "#8A4B2E"))
        loose = self.add("", "#112233", "")
        self.assertEqual(self.now()[loose][1]["language"], "")

    def test_a_review_is_saved_in_one_go_and_undone_in_one(self):
        a, b, c = self.add("A", "#111111"), self.add("B", "#222222"), self.add("C", "#333333")
        wizard.set_hero(a)
        before = self.now()
        r = self.api.post("/api/references/swatches/settle", json={
            "change": {b: {"hex": "#445566", "pair_hex": "", "name": "BLUE"}},
            "approve": [a, b], "leave_out": [c], "main": [b], "not_main": []})
        self.assertEqual(r.status_code, 200, r.text)
        got = self.now()
        self.assertEqual([got[i][0] for i in (a, b, c)], ["APPROVED", "APPROVED", "REJECTED"])
        self.assertEqual([got[i][1]["hero"] for i in (a, b)], [False, True])
        self.assertEqual((got[b][1]["name"], got[b][1]["hex"]), ("BLUE", "#445566"))
        self.assertEqual(self.api.post("/api/references/swatches/settle", json=r.json()["undo"]).status_code, 200)
        self.assertEqual(self.now(), before)

    def test_one_bad_color_saves_none_of_them(self):
        a = self.add("A", "#111111")
        before = self.now()
        bad = self.api.post("/api/references/swatches/settle", json={"approve": [a], "change": {a: {"hex": "rust"}}})
        gone = self.api.post("/api/references/swatches/settle", json={"approve": [a, "REF-9999"]})
        self.assertEqual((bad.status_code, gone.status_code), (422, 404))
        self.assertIn("#8A4B2E", bad.json()["detail"])
        self.assertEqual(self.now(), before)


class Questions(unittest.TestCase):
    def test_the_buttons_answer_the_question(self):
        bad = [f"{n}: {m[0]}" for n, t in PAGES.items()
               for m in re.finditer(r'\b(?:yes|no|confirmLabel): "(?:Confirm|OK|Ok|Cancel|Yes|No)"', t)]
        self.assertEqual(bad, [])

    def test_the_old_ways_are_gone(self):
        """One set of windows and messages, so there is never a mix."""
        for name, t in PAGES.items():
            code = re.sub(r"/\*.*?\*/|(?m:^\s*//.*$)", "", t, flags=re.S)
            for old in (r"\btoast\(", r"(?<![.\w])(?:window\.)?(?:alert|confirm|prompt)\(", r"\baskSure\("):
                self.assertNotRegex(code, old, name)

    def test_every_question_has_both_answers(self):
        n = 0
        for name, t in PAGES.items():
            for m in re.finditer(r"(?<!function )askConfirm\(\{", t):
                n += 1
                part = t[m.start():m.start() + 900]
                self.assertRegex(part, r"\byes:", name)
                self.assertRegex(part, r"\bno:", name)
        self.assertGreater(n, 20)

    def test_a_question_has_no_address(self):
        self.assertIn('popUp({ url: "", label: title, bare: "pzw", question: true', POP)


class Messages(unittest.TestCase):
    def test_a_problem_never_leaves_by_itself(self):
        seg = POP[POP.index("function problem("):]
        self.assertNotIn("setTimeout", seg[:seg.index("\n}\n")])

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_color_codes(self):
        pd = PAGES["production_design.js"]
        fn = pd[pd.index("const pzHex = "):]
        fn = fn[:fn.index("\n};\n") + 4]
        out = subprocess.run(["node", "-e", fn + 'console.log(JSON.stringify(["8a4b2e", "#8A4", " #8A4B2E ", "rust", "#12", ""].map(pzHex)))'],
                             capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(json.loads(out.stdout), ["#8A4B2E", "#88AA44", "#8A4B2E", "", "", ""])


class NotAnswering(unittest.TestCase):
    def test_one_dropped_call_is_checked_before_it_is_said(self):
        seg = POP[POP.index("function offlineCheck("):]
        self.assertIn("poAnswers()", seg[:seg.index("\n}\n")])

    def test_what_was_typed_is_sent_once_when_it_returns(self):
        seg = POP[POP.index("function offlineShow("):]
        seg = seg[:seg.index("\n}\n")]
        self.assertLess(seg.index("offline.back.clear()"), seg.index("await fn()"))
        self.assertIn('say("Connected again")', seg)
        self.assertIn("whenBack(", PAGES["breakdown.js"])
        self.assertIn("whenBack(", PAGES["boards.js"])

    def test_the_bar_is_never_behind_a_window(self):
        css = (STATIC / "popups.css").read_text(encoding="utf-8")
        bar = int(re.search(r"\.po-off\{[^}]*z-index:(\d+)", css)[1])
        ask = int(re.search(r"\.po-ask\{[^}]*z-index:(\d+)", css)[1])
        self.assertGreater(bar, ask)


class Words(unittest.TestCase):
    def test_no_window_uses_the_words_behind_the_scenes(self):
        """In a title, a line or a button of any pop-up or message."""
        bad = re.compile(r"\b(canon|hash|spec|journaled|hero|value-key|provenance|swatch(es)?|colour\w*)\b", re.I)
        found = []
        for name, t in PAGES.items():
            for m in re.finditer(r'\b(?:say|problem|oops)\((?:err, )?["`]([^"`]*)|\b(?:title|text|yes|no|extra|lead|note|label): ["`]([^"`]*)', t):
                words = re.sub(r"\$\{[^}]*\}", "", m[1] or m[2] or "")
                if bad.search(words):
                    found.append(f"{name}: {words[:80]}")
        self.assertEqual(found, [])


if __name__ == "__main__":
    unittest.main()
