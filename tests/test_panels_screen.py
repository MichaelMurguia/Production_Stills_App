"""The Panels page, as redesigned 2026-12-28 (rule 28, rule 29): what each state offers, what a
new take is sent, and what is never done without asking.

These run app/static/panels.js itself in node, with the page stubbed out."""
import _isolated  # noqa: F401  (first: throwaway home, no shell API keys)

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PANELS = (ROOT / "app/static/panels.js").read_text(encoding="utf-8")
APP = (ROOT / "app/static/app.js").read_text(encoding="utf-8")
SHEET = (ROOT / "app/static/breakdown.js").read_text(encoding="utf-8")
VIEWER = (ROOT / "app/static/script_viewer.js").read_text(encoding="utf-8")
CSS = (ROOT / "app/static/sb.css").read_text(encoding="utf-8")


def _const(name):
    """One top-level statement, by name, out of whichever file has it."""
    src = next(s for s in (APP, SHEET, VIEWER) if re.search(rf"^(?:const|function) {name}\b", s, re.M))
    block = src[re.search(rf"^(?:const|function) {name}\b", src, re.M).start():]
    # It ends where the next line starts at the margin with something new.
    return re.match(r".+?\n(?=[^\s})\]])", block, re.S)[0]


STUBS = """
const document = { addEventListener() {}, body: {} }, _modals = [], MODAL_OPENERS = {};
const matchMedia = () => ({ matches: false, addEventListener() {} });
const NAME_STOPWORDS = new Set(["the", "and"]);
let memory = {}, sent = [], toasts = [], answer = () => ({}), activeView = "elsewhere", _bandState = null;
const uiGet = (k, d) => k in memory ? memory[k] : d, uiSet = (k, v) => { memory[k] = v; };
const $ = () => null, $$ = () => [], toast = t => toasts.push(t), updateBand = () => {};
const api = async (url, o = {}) => { sent.push([url, o]); return answer(url, o); };
const providerUsable = (s, v) => !!s.engines?.[v]?.ok;
const sendsPlates = (s, v) => s.engines?.[v]?.plates !== false;
const swatchNotes = n => JSON.parse(n || "{}");
"""
ROOM = """
const engines = { gpt: { ok: true, configured: true }, gem: { ok: true, configured: true } };
const room = (more = {}) => {
  panelRoom = { id: "S1", list: [], refs: [], older: [], slots: {}, notes: [], takes: [],
    library: [], cameras: {}, settings: { providers: { gpt: "GPT Image 2 (OpenAI)", gem: "Gemini" }, engines },
    spec: { panels: [{ id: "P01", title: "One", required_objects: ["GRM hover jet"] },
                     { id: "P02", title: "Two", required_objects: [] }] }, ...more };
  boardRoomSel.S1 = { panel: "P01", staged: {} };
};
const takes = (...s) => s.map((status, i) => ({ candidate_id: "C" + (i + 1), panel_id: "P01", spec_id: "S1", status }));
const box = (pid = "P01") => actionHtml(panelRoom.spec.panels.find(p => p.id === pid), shownTake(pid));
const ref = (id, role, more = {}) => ({ id, role, status: "APPROVED", ...more });
"""


def run(body):
    pulled = "".join(_const(n) for n in ("esc", "roleHead", "AUTO_ATTACH_HEADS", "ASPECT_FALLBACK", "sentence",
                                         "wordIn", "normName", "nameWords", "namesPhrase"))
    code = f"{STUBS}{pulled}{PANELS}{ROOM}\n(async () => {{{body}}})().then(x => console.log(JSON.stringify(x)));"
    got = subprocess.run(["node", "-"], input=code, capture_output=True, text=True, encoding="utf-8")
    assert got.returncode == 0, got.stderr[:1500]
    return json.loads(got.stdout.splitlines()[-1])


node = unittest.skipUnless(shutil.which("node"), "node not installed")


@node
class WhatTheListSays(unittest.TestCase):
    def test_the_states_in_their_order(self):
        got = run("""const say = (more) => { room(more); return panelState("P01")[1]; };
          const held = { spec: { panels: [{ id: "P01" }], revision_scope: { carried: ["P01"] } } };
          const all = [say(), say({ takes: takes("REJECTED") }), say({ takes: takes("CANDIDATE", "REJECTED") }),
            say(held), say({ ...held, takes: takes("CANDIDATE") }), say({ ...held, takes: takes("APPROVED") })];
          room({ takes: takes("APPROVED") }); takesUnderway["S1/P01"] = {};
          return [...all, panelState("P01")[1]];""")
        self.assertEqual(got, ["No take yet", "Rejected", "To review", "Not in revision",
                               "Not in revision", "Approved", "Generating"])

    def test_a_panel_left_alone_shows_its_earlier_picture(self):
        got = run("""room({ older: [{ candidate_id: "A", panel_id: "P01", status: "APPROVED" },
            { candidate_id: "B", panel_id: "P01", status: "CANDIDATE" }] });
          return olderTake("P01").candidate_id;""")
        self.assertEqual(got, "A")

    def test_only_an_approved_take_can_be_too_small(self):
        got = run("""room({ slots: { P01: "TOO_SMALL" }, takes: takes("CANDIDATE") }); const a = tooSmall("P01");
          room({ slots: { P01: "TOO_SMALL" }, takes: takes("APPROVED") }); return [a, tooSmall("P01")];""")
        self.assertEqual(got, [False, True])


@node
class WhatEachStateOffers(unittest.TestCase):
    def acts(self, more):
        return run(f"room({more}); return [...box().matchAll(/data-act=\"([a-z-]+)\"/g)].map(m => m[1]);")

    def test_a_take_to_review(self):
        self.assertEqual(self.acts('{ takes: takes("CANDIDATE") }'),
                         ["reject", "approve", "fix", "generate", "settings"])

    def test_a_rejected_take_can_be_undone(self):
        self.assertEqual(self.acts('{ takes: takes("REJECTED") }'),
                         ["undo", "fix", "generate", "settings"])

    def test_an_approved_take_offers_no_new_one(self):
        self.assertEqual(self.acts('{ takes: takes("APPROVED") }'), ["next", "withdraw", "fix"])

    def test_the_first_take(self):
        self.assertEqual(self.acts("{}"), ["generate", "settings"])

    def test_a_panel_outside_the_revision(self):
        self.assertEqual(self.acts('{ spec: { panels: [{ id: "P01" }], revision_scope: { carried: ["P01"] } } }'),
                         ["revise"])

    def test_no_model_says_why_and_leads_to_settings(self):
        got = run("""const none = { providers: { gpt: "GPT Image 2 (OpenAI)" }, engines: {} };
          room({ settings: none }); const a = box();
          room({ settings: { ...none, keys_suppressed: true } }); const b = box();
          room({ settings: { ...none, engines: { gpt: { configured: true, last_test: { ok: false, detail: "Expired <key>" } } } } });
          const c = box(); room({ settings: none, takes: takes("CANDIDATE") });
          return [a, b, c, box()];""")
        self.assertIn("Connect one to generate takes.", got[0])
        self.assertIn("this session is hiding it", got[1])
        self.assertIn("The GPT Image 2 key failed its test", got[2])
        self.assertIn("Expired &lt;key&gt;", got[2])
        # Approving needs no model; a new take does.
        self.assertIn('data-act="approve"', got[3])
        self.assertRegex(got[3], r'data-act="generate"[^>]*disabled')

    def test_a_failed_render_says_so_above_the_box_and_keeps_the_note(self):
        got = run("""room({ takes: takes("CANDIDATE") }); keepDraft("S1/P01", "more dust");
          answer = () => { throw Object.assign(new Error("The image service is busy."), { status: 502 }); };
          newTake(); await new Promise(r => setTimeout(r, 20)); return box();""")
        self.assertIn("The image service is busy.", got)
        self.assertIn("Try again", got)
        self.assertIn(">more dust</textarea>", got)

    def test_next_skips_what_needs_nothing(self):
        got = run("""room({ takes: takes("APPROVED"), spec: { revision_scope: { carried: ["P02"] },
            panels: ["P01", "P02", "P03"].map(id => ({ id })) } });
          return nextPanel(panelRoom.spec.panels[0]).id;""")
        self.assertEqual(got, "P03")

    def test_what_came_from_the_user_is_escaped(self):
        got = run("""room({ takes: takes("CANDIDATE"), notes: [{ panel_id: "P01", source: "C1", reason: "<img src=x>" }] });
          keepDraft("S1/P01", "</textarea><b>");
          return box() + notesHtml(panelRoom.spec.panels[0])
            + askedHtml({ panel_id: "P01", asked_for: '"><script>' });""")
        for raw in ("<img src=x>", "</textarea><b>", "<script>"):
            self.assertNotIn(raw, got)


@node
class WhatANewTakeIsSent(unittest.TestCase):
    SEND = """newTake(); await new Promise(r => setTimeout(r, 20));
      const [url, o] = sent[0], keep = noteDraft("S1/P01");"""

    def test_the_note_goes_with_it_and_is_cleared_once_it_lands(self):
        got = run("""room({ takes: takes("CANDIDATE") }); keepDraft("S1/P01", " more dust ");
          answer = () => ({ candidate_id: "C2" });""" + self.SEND + "return [url, o.json, keep, sent.length];")
        self.assertEqual(got[0], "/api/specs/S1/panels/P01/generate")
        self.assertEqual((got[1]["note"], got[1]["from_candidate"]), ("more dust", "C1"))
        self.assertEqual(got[2], "")
        self.assertEqual(got[3], 1, "a take that was not rejected asks for no suggestions")

    def test_a_note_on_a_rejected_take_asks_for_suggestions(self):
        got = run("""room({ takes: takes("REJECTED") }); keepDraft("S1/P01", "more dust");
          answer = () => ({ candidate_id: "C2" });""" + self.SEND + "return sent.map(s => s[0]);")
        self.assertEqual(got[1:], ["/api/specs/S1/candidates/C1/correction-intake"])

    def test_two_clicks_make_one_take(self):
        got = run("""room(); answer = () => new Promise(r => setTimeout(() => r({ candidate_id: "C1" }), 10));
          newTake(); newTake(); await new Promise(r => setTimeout(r, 40)); return sent.length;""")
        self.assertEqual(got, 1)

    def test_a_connection_cut_is_not_a_failed_take(self):
        got = run("""const real = setTimeout; globalThis.setTimeout = f => real(f, 0); room();
          let asks = 0;
          answer = url => { if (url.endsWith("/generate")) throw Object.assign(new Error("cut"), { gateway: true, status: 504 });
            return ++asks < 3 ? [] : [{ candidate_id: "C9", panel_id: "P01" }]; };
          newTake(); await new Promise(r => real(r, 80));
          return [boardRoomSel.S1.staged.P01, takeTrouble["S1/P01"] || null];""")
        self.assertEqual(got, ["C9", None])

    def test_the_shape_belongs_to_the_panel(self):
        """One made in Scope came back at 16:9."""
        got = run("""const t = takes("CANDIDATE"); t[0].aspect_ratio = "21:9"; memory.gen = { aspect: "16:9" };
          room({ takes: t }); return takeSettings(panelRoom.spec.panels[0]).shape;""")
        self.assertEqual(got, "21:9")

    def test_a_shape_the_model_cannot_make_becomes_the_nearest(self):
        got = run("""room(); panelRoom.settings.aspects = [{ id: "16:9", value: 1.78 }, { id: "4:3", value: 1.33 },
            { id: "2.39:1", value: 2.39, engines: ["gem"] }];
          memory.gen = { aspect: "2.39:1", model: "gpt" }; const a = takeSettings({ id: "P01" }).shape;
          memory.gen = { aspect: "2.39:1", model: "gem" }; return [a, takeSettings({ id: "P01" }).shape];""")
        self.assertEqual(got, ["16:9", "2.39:1"])


@node
class WhichReferencesGo(unittest.TestCase):
    REFS = """const jet = ref("R1", "VEHICLE_GEOMETRY — GRM HOVER JET"), jet2 = ref("R2", "VEHICLE_GEOMETRY — GRM HOVER JET"),
      car = ref("R3", "VEHICLE_GEOMETRY — GT40"); const P = () => panelRoom.spec.panels[0];"""

    def test_a_first_take_uses_what_the_panel_names(self):
        got = run(self.REFS + "room({ refs: [jet, jet2, car] }); return refsFor(P());")
        self.assertEqual(got, ["R1", "R2"])

    def test_the_users_choice_wins_even_when_it_is_none(self):
        got = run(self.REFS + """room({ refs: [jet, car] }); P().ref_ids = []; const a = refsFor(P());
          P().ref_ids = ["R3"]; return [a, refsFor(P())];""")
        self.assertEqual(got, [[], ["R3"]])

    def test_then_what_the_last_take_used(self):
        got = run(self.REFS + """const t = takes("CANDIDATE"); t[0].references = [{ id: "R3", role: car.role }];
          room({ refs: [jet, car], takes: t }); return refsFor(P());""")
        self.assertEqual(got, ["R3"])

    def test_a_replaced_picture_keeps_its_object_on(self):
        got = run(self.REFS + """const t = takes("CANDIDATE"); t[0].references = [{ id: "GONE", role: jet.role }];
          room({ refs: [jet, car], takes: t }); return refsFor(P());""")
        self.assertEqual(got, ["R1"])

    def test_an_overruled_match_stays_off(self):
        got = run(self.REFS + """room({ refs: [jet] });
          P().ref_exclusions = { "GRM hover jet": ["GRM HOVER JET"] }; return refsFor(P());""")
        self.assertEqual(got, [])

    def test_a_palette_goes_whole_or_not_at_all(self):
        got = run(self.REFS + """const sw = id => ref(id, "COLOR_PALETTE", { notes: JSON.stringify({ hex: "#111", language: "GRM" }) });
          room({ refs: [sw("W1"), sw("W2")] }); P().ref_ids = ["W1"]; const a = refsFor(P());
          P().ref_ids = ["-COLOR_PALETTE"]; return [a, refsFor(P())];""")
        self.assertEqual(got, [["W1", "W2"], ["-COLOR_PALETTE"]])

    def test_the_line_warns_before_the_spend(self):
        got = run(self.REFS + """room({ refs: [jet] }); panelRoom.settings.engines = { gpt: { ok: true, plates: false } };
          const a = settingsLine(P()); P().ref_ids = []; return [a, settingsLine(P()).warn];""")
        self.assertEqual(got, [{"text": "GPT Image 2 can’t use references", "warn": True}, False])


class NothingGoesWithoutAQuestion(unittest.TestCase):
    def act(self, name):
        i = re.search(rf'^  "?{name}"?: ', PANELS, re.M).start()
        return PANELS[i:re.search(r"^  \},?$|\)\),?$", PANELS[i:], re.M).end() + i]

    def test_deleting_and_joining_a_revision_ask_first(self):
        for name in ("delete", "purge", "revise", "note-delete"):
            body = self.act(name)
            self.assertLess(body.index("askSure("), body.index("act("), name)

    def test_clearing_rejected_takes_stays_on_this_panel(self):
        body = self.act("purge")
        self.assertIn("takesOf(pid).filter", body)
        self.assertNotIn("purge-rejected", PANELS)

    def test_a_question_starts_on_cancel(self):
        i = PANELS.index("async function askSure")
        self.assertIn("focus", PANELS[i:i + 1400])


class TheEditWindow(unittest.TestCase):
    BODY = PANELS[PANELS.index("async function openEdit"):]

    def test_it_waits_for_paint_and_words(self):
        self.assertIn('el("go").disabled = !(engine && painted && said);', self.BODY)

    def test_erased_paint_does_not_count(self):
        self.assertIn("getImageData", self.BODY)
        self.assertIn('"destination-out"', self.BODY)

    def test_closing_keeps_the_work(self):
        self.assertIn("editDrafts[id] = {", self.BODY)


class TheFrame(unittest.TestCase):
    def test_a_hidden_label_cannot_widen_the_page(self):
        """The takes strip's screen-reader words made a phone scroll sideways."""
        self.assertRegex(CSS, r"\.pp-strip, \.sb\.pp \.pp-list \{ position:relative; \}")

    def test_hidden_means_hidden(self):
        self.assertIn(".sb.pp [hidden] { display:none !important; }", CSS)


if __name__ == "__main__":
    unittest.main()
