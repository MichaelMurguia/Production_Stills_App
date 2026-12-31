"""Settings, Workflow and FAQ, and the fixes that came with them (2026-12-31):
lines a new draft lost stay listed until the user settles them, a closed
production is read again only when its files change, no page lights a stage
it is not, and Scene Breakdowns speaks in words. PRODUCT_RULES.md rule 49."""

import _isolated  # noqa: F401 — throwaway home, no real keys

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from app import insights, main, paths, productions, store
from test_productions_page import Two, take

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "static"
read = lambda n: (STATIC / n).read_text(encoding="utf-8")
HELP, APP, PD, SY, BK = (read(f"{n}.js") for n in (
    "help", "app", "production_design", "screenplay", "breakdown"))
INDEX = read("index.html")
node = unittest.skipUnless(shutil.which("node"), "node not installed")


def run(body: str, *sources: str):
    """`body` returns; the sources are the app's own files, or parts of them."""
    code = ("const esc = s => String(s ?? '');\n" + "\n".join(sources)
            + "\nconsole.log(JSON.stringify((() => {" + body + "})()));")
    got = subprocess.run(["node", "-"], input=code, capture_output=True, text=True, encoding="utf-8")
    if got.returncode:
        raise AssertionError(got.stderr[-900:])
    return json.loads(got.stdout)


def part(js: str, start: str, end: str = "\n}\n") -> str:
    i = js.index(start)
    return js[i:js.index(end, i) + len(end)]


class LinesThatAreGone(Two):
    def setUp(self):
        super().setUp()
        self.spec = {"specification_id": "S1", "subject": "The yard", "panels": [{"id": "P01"}, {"id": "P02"}],
                     "evidence_ledger": [{"panel_id": "P01", "source": "He runs."}, {"panel_id": "P02", "source": "She waits."}]}
        lines = [{"spec_id": "S1", "panel_id": p, "quote": q} for p, q in (("P01", "He runs."), ("P02", "She waits."))]
        for m in (mock.patch.object(insights, "load_citation_report", lambda: {"missing": lines}),
                  mock.patch.object(store, "get_spec", lambda sid: self.spec if sid == "S1" else None)):
            m.start()
            self.addCleanup(m.stop)
        self.url = "/api/screenplay/citation-report"

    def left(self, **more):
        if more:
            return [m["panel_id"] for m in self.client.post(self.url, json=more).json()["missing"]]
        return [m["panel_id"] for m in self.client.get(self.url).json()["missing"]]

    def test_opening_the_list_settles_nothing(self):
        self.assertEqual(self.left(), ["P01", "P02"])
        self.assertEqual(self.left(), ["P01", "P02"])
        self.assertEqual(insights.stage_summary()["gone_lines"], 2)

    def test_keeping_one_settles_it_and_undo_brings_it_back(self):
        before, one = json.dumps(self.spec), {"spec_id": "S1", "panel_id": "P01", "quote": "He runs."}
        self.assertEqual(self.left(lines=[one]), ["P02"])
        self.assertEqual(insights.stage_summary()["gone_lines"], 1)
        self.assertEqual(self.left(lines=[one], keep=False), ["P01", "P02"])
        self.assertEqual(json.dumps(self.spec), before, "the breakdown is not touched")

    def test_keeping_them_all_clears_the_stage(self):
        self.left(lines=self.client.get(self.url).json()["missing"])
        self.assertFalse([b for b in insights.blocking() if b["kind"] == "CITE"])

    def test_a_bad_request_is_refused(self):
        self.assertEqual(self.client.post(self.url, json={"lines": "all"}).status_code, 422)

    def test_the_page_keeps_a_way_back_to_the_list(self):
        self.assertIn('data-f="gone">${r ? "" : syGoneLink()}', SY)
        for words in ("Keep it as it is", "Keep them all", "undo: () => send(lines, false)"):
            self.assertIn(words, SY)


class TheShelf(Two):
    def test_the_open_one_comes_first_and_the_others_by_name(self):
        rows = self.client.get("/api/projects/summary?open_only=true").json()["projects"]
        self.assertEqual([(r["name"], bool(r.get("reading"))) for r in rows if r["slug"]],
                         [("Alpha", False), ("Beta", True)])

    def test_a_closed_one_is_read_again_only_when_its_files_change(self):
        productions.shelf()
        with mock.patch.object(productions, "row", wraps=productions.row) as row:
            productions.shelf()
            self.assertEqual({c.args[0]["slug"] for c in row.call_args_list} & {"alpha", "beta"}, {"alpha"})
            take("beta", "S1", 1, "APPROVED")
            row.reset_mock()
            got = productions.shelf()
            self.assertIn("beta", {c.args[0]["slug"] for c in row.call_args_list})
        self.assertEqual(next(r for r in got if r["slug"] == "beta")["pictures"], 1)


class TheBreakdownCards(Two):
    def test_a_panel_with_two_approved_takes_counts_once(self):
        spec = {"specification_id": "S1", "subject": "The yard", "panels": [{"id": "P01"}, {"id": "P02"}]}
        paths.SPECS_DIR.mkdir(parents=True, exist_ok=True)
        (paths.SPECS_DIR / "S1.json").write_text(json.dumps(spec), encoding="utf-8")
        take("alpha", "S1", 1, "APPROVED")
        take("alpha", "S1", 2, "APPROVED")
        got = self.client.get("/api/specs").json()[0]
        self.assertEqual((got["approved_panels"], got["panel_count"]), (1, 2))
        self.assertIn("/candidates/CAND-0002/image", got["picture"], "no scene image, so its newest approved take")

    @node
    def test_a_card_says_how_far_it_is_and_no_codes(self):
        got = run("""const at = m => specCard({ specification_id: "YARD_V001", subject: "The yard", status: "APPROVED",
              mode: "CANON_EXTRACTION", panel_count: 7, approved_panels: 6, locked: true, ...m }).replace(/<[^>]*>/g, "|");
            return [at({}), at({ approved_panels: 0 }), at({ locked: false })];""", part(APP, "function specCard("))
        for text, say in zip(got, ("7 panels, 6 approved", "7 panels, none approved", "|Draft|")):
            self.assertIn(say, text)
            self.assertIn("The yard", text)
            self.assertNotRegex(text, r"YARD_V001|APPROVED|CANON")

    def test_the_two_choices_start_as_they_are_in_settings(self):
        self.assertIn('value="CANON_EXTRACTION" checked', INDEX)
        self.assertNotIn("specMode", APP)
        self.assertIn('id="spec-options" hidden', INDEX)

    def test_no_code_words_on_an_open_breakdown(self):
        for gone in ("PANELS FROZEN", "NOTHING APPROVED", "QUESTIONS ANSWERED", "NO TAKE YET", "CANNOT LOCK", "SHOT NOT SET"):
            self.assertNotIn(gone, BK)


class TheStageBar(unittest.TestCase):
    def test_only_the_open_page_is_lit(self):
        self.assertIn('btn.classList.toggle("s-cur", isHere)', APP)
        self.assertNotIn("frontier", APP)

    @node
    def test_lines_to_review_take_the_file_names_place(self):
        got = run("""return [29, 1, 0].map(n => stageSubs({ screenplay: { file: "a.fdx" }, gone_lines: n }).screenplay);""",
                  part(APP, "function stageSubs("))
        self.assertEqual(got, ["29 lines to review", "1 line to review", "a.fdx"])


class Choosing(unittest.TestCase):
    SRC = (part(PD, "const pzWaits =", "\n"), part(PD, "const pzWalk =", "\n"), part(PD, "function pzWalkOn("))

    @node
    def test_it_goes_to_the_next_one_waiting_and_then_back(self):
        got = run("""
          const C = Object.fromEntries("ABC".split("").map(id => [id, { id, waiting: [1], pictures: [] }]));
          const went = [], pzCast = id => C[id], pzQueued = () => -1, activeView = "wizard";
          const pz = { tab: "cast", id: "B", walk: { ids: ["A", "B", "C"], back: "overview" } };
          const pdOpen = (tab, id = "") => { went.push([tab, id]); pz.id = id; };
          """ + "\n".join(self.SRC) + """
          for (const id of ["B", "C", "A"]) { C[id].pictures = [1]; pzWalkOn(id); }
          return went;""")
        self.assertEqual(got, [["cast", "C"], ["cast", "A"], ["overview", ""]])

    def test_one_opened_on_its_own_stays_where_it_is(self):
        self.assertIn("Object.assign(pz, { tab, id: id || \"\", ed: \"\", from, walk });", PD)
        self.assertIn('pz.tab === "cast" && !pz.id && pz.filt === "wait" ? pzWalkFrom(', PD)

    def test_the_two_filters_and_the_first_step(self):
        self.assertIn('["wait", "Waiting for you", wait], ["none", "No picture", none]', PD)
        self.assertIn("!c.pictures.length && !c.waiting.length", PD)
        self.assertIn("p.length > 3 ? `${p.length} of your cast`", PD)
        self.assertIn('class="pz-b${d.left ? "" : " main"}" data-a="scenes"', PD)


class Dates(unittest.TestCase):
    def test_the_month_comes_first(self):
        for f in STATIC.glob("*.js"):
            self.assertNotIn('"en-GB"', f.read_text(encoding="utf-8"), f.name)


class Workflow(Two):
    def test_a_new_install_shows_only_examples(self):
        got = self.client.get("/api/help/workflow").json()
        self.assertEqual((got["look"], got["world"], got["cast"], got["takes"], got["pages"]), ("", "", "", [], []))
        self.assertEqual(got["next"]["stage"], "screenplay")
        plates = re.findall(r'"(cine-[a-z-]+-\d)"', HELP)
        self.assertEqual(len(plates), 4)
        for p in plates:
            self.assertTrue((STATIC / "style-plates" / f"{p}.webp").exists(), p)
        self.assertNotRegex(HELP + read("help.css"), r"(?i)beltminer|kyra|charlie|_blob")

    @node
    def test_the_status_is_the_stage_bars(self):
        got = run("""const ss = { screenplay: { file: "a.fdx" }, production_design: { left: 2 }, breakdowns: { locked: 6, drafts: 1 },
              panels: { candidates: 55, approved: 17 }, boards: { total: 6, ready: 2 } };
            return [hlStatus(ss), hlStatus({ ...ss, gone_lines: 3 }).screenplay];""",
                  part(APP, "function stageSubs("), part(APP, "const STAGE_ORDER", "\n"), part(HELP, "function hlStatus("))
        self.assertEqual([got[0][k]["t"] for k in ("screenplay", "wizard", "specs", "boards", "assembly")],
                         ["Done", "2 left to do", "6 locked, 1 draft", "17 approved of 55", "2 of 6 ready"])
        self.assertEqual(got[1], {"t": "3 lines to review", "ok": False})

    def test_a_replay_does_not_wait_for_a_script_already_there(self):
        doc = json.loads((ROOT / "app/content/tutorials/first-board.json").read_text(encoding="utf-8"))
        step = next(s for s in doc["steps"] if s["id"] == "upload")
        self.assertEqual(step["skip_if"], {"state": "stage_summary.screenplay"})


@node
class Faq(unittest.TestCase):
    SRC = (part(HELP, "const HL_QA = [", "]]]]];\n"), part(HELP, "const hlSlug =", "\n"), part(HELP, "function hlFind("))

    def test_every_word_typed_is_needed(self):
        got = run("""const n = q => hlFind(q).reduce((a, s) => a + s[1].length, 0);
          return [n("reject"), n("reject take"), n("REJECT  zebra"), n("invoice"), n("can't")];""", *self.SRC)
        self.assertGreater(got[0], got[1])
        self.assertGreater(got[1], 0)
        self.assertEqual(got[2:4], [0, 0])
        self.assertGreater(got[4], 0, "a straight apostrophe finds a curly one")

    def test_each_question_has_its_own_address(self):
        got = run("return HL_QA.flatMap(s => s[1]).map(x => hlSlug(x[0]));", *self.SRC)
        self.assertEqual(len(got), len(set(got)))
        self.assertIn("why-cant-i-make-a-take", got)

    def test_no_answer_uses_the_apps_own_words(self):
        text = json.dumps(run("return HL_QA;", *self.SRC), ensure_ascii=False)
        self.assertNotRegex(text, r"(?i)evidence row|quarantin|pipeline|anchor|canon|jurisdiction|\bAI\b")
        self.assertNotRegex(text, r"\b(HOLD|PASS)\b")

    def test_what_the_answers_name_is_there(self):
        """A button an answer tells the user to press has to exist."""
        js = "".join(f.read_text(encoding="utf-8") for f in STATIC.glob("*.js") if f.name != "help.js") + INDEX
        for label in ("Save as a reference", "Edit this take", "Delete this take", "Make a full-size version",
                      "Back up", "From the script", "Design exploration"):
            self.assertIn(label, HELP)
            self.assertIn(label, js, label)


if __name__ == "__main__":
    unittest.main()
