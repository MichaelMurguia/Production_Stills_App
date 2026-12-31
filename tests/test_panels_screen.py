"""The Panels page, as redesigned 2026-12-28 (rule 28, rule 29, rule 33): what each state offers, what a
new take is sent, and what is never done without asking.

These run app/static/panels.js itself in node, with the page stubbed out."""
import _isolated  # noqa: F401  (first: throwaway home, no shell API keys)

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from app.reference_page import key_of

ROOT = Path(__file__).resolve().parent.parent
PANELS = (ROOT / "app/static/panels.js").read_text(encoding="utf-8")
APP = (ROOT / "app/static/app.js").read_text(encoding="utf-8")
SHEET = (ROOT / "app/static/breakdown.js").read_text(encoding="utf-8")
VIEWER = (ROOT / "app/static/script_viewer.js").read_text(encoding="utf-8")
CSS = (ROOT / "app/static/sb.css").read_text(encoding="utf-8")


POPUPS = (ROOT / "app/static/popups.js").read_text(encoding="utf-8")
FIX = re.search(r"^(?:const|function) poFix\b.*?\n(?=\S)(?:\}\n)?", POPUPS, re.S | re.M)[0]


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
const $ = () => null, $$ = () => [], updateBand = () => {};
const say = t => toasts.push(t), problem = t => toasts.push(t), oops = e => { toasts.push(e.message); }, whenBack = () => {};
const working = () => ({ title() {}, done() {} }), askConfirm = async () => true;
const api = async (url, o = {}) => { sent.push([url, o]); return answer(url, o); };
const providerUsable = (s, v) => !!s.engines?.[v]?.ok;
const sendsPlates = (s, v) => s.engines?.[v]?.plates !== false;
const drawBar = () => {}, refreshTakes = async () => {}, markPanel = () => {};
const swatchNotes = n => JSON.parse(n || "{}");
"""
ROOM = """
const engines = { gpt: { ok: true, configured: true }, gem: { ok: true, configured: true } };
const room = (more = {}) => {
  panelRoom = { id: "S1", list: [], refs: [], older: [], slots: {}, notes: [], takes: [],
    library: [], cameras: {}, settings: { providers: { gpt: "GPT Image 2 (OpenAI)", gem: "Gemini" }, engines, preferred_provider: "gpt", capability: { image: { usable: true, why: "", engines: ["gpt", "gem"] } } },
    spec: { panels: [{ id: "P01", title: "One", required_objects: ["GRM hover jet"] },
                     { id: "P02", title: "Two", required_objects: [] }] }, ...more };
  boardRoomSel.S1 = { panel: "P01", staged: {} };
};
const takes = (...s) => s.map((status, i) => ({ candidate_id: "C" + (i + 1), panel_id: "P01", spec_id: "S1", status }));
const box = (pid = "P01") => actionHtml(panelRoom.spec.panels.find(p => p.id === pid), shownTake(pid));
const ref = (id, role, more = {}) => ({ id, role, status: "APPROVED", ...more });
"""


def run(body):
    pulled = "".join(_const(n) for n in ("esc", "ROLE_HEADS", "roleHead", "AUTO_ATTACH_HEADS", "ASPECT_FALLBACK", "sentence",
                                         "wordIn", "normName", "nameWords", "namesPhrase", "stateOfPanel", "ROAD_ARROW", "pictureQuery", "placePicture", "manyScenes"))
    code = f"{STUBS}{pulled}{FIX}{PANELS}{ROOM}\n(async () => {{{body}}})().then(x => {{ require('fs').writeSync(1, JSON.stringify(x)); process.exit(0); }});"
    got = subprocess.run(["node", "-"], input=code, capture_output=True, text=True, encoding="utf-8", timeout=30)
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
          room({ takes: takes("APPROVED") }); takesUnderway["S1/P01"] = [{ id: "new-1" }];
          return [...all, panelState("P01")[1]];""")
        self.assertEqual(got, ["No take yet", "Rejected", "To review", "Not in revision",
                               "Not in revision", "Approved", "Rendering"])

    def test_a_panel_left_alone_shows_its_earlier_picture(self):
        got = run("""room({ older: [{ candidate_id: "A", panel_id: "P01", status: "APPROVED" },
            { candidate_id: "B", panel_id: "P01", status: "CANDIDATE" }] });
          return olderTake("P01").candidate_id;""")
        self.assertEqual(got, "A")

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

    def test_a_panel_with_no_take_asks_if_it_was_prepared(self):
        got = run("""stripHtml = () => ""; const held = { spec: { panels: [{ id: "P01" }], revision_scope: { carried: ["P01"] } } };
          const say = more => { room(more); return panelHtml(panelRoom.spec.panels[0]); };
          const all = [say({}), say({ takes: takes("CANDIDATE") }), say(held)];
          room({}); takesUnderway["S1/P01"] = [{ id: "new-1" }];
          return [...all, panelHtml(panelRoom.spec.panels[0])];""")
        self.assertIn("Did you prep this panel?", got[0])
        self.assertRegex(got[0], r'data-act="panel" data-k="panel-mid">Prepare Panel<')
        for other in got[1:]:
            self.assertNotIn("Did you prep", other)

    def test_a_panel_outside_the_revision(self):
        self.assertEqual(self.acts('{ spec: { panels: [{ id: "P01" }], revision_scope: { carried: ["P01"] } } }'),
                         ["revise"])

    def test_no_model_says_why_and_leads_to_settings(self):
        got = run("""const none = { providers: { gpt: "GPT Image 2 (OpenAI)" }, engines: {}, preferred_provider: "gpt",
            capability: { image: { usable: false, engines: [], why: "No image model is connected" } } };
          const refused = { image: { ...none.capability.image, why: "OpenAI refused its key" } }, gone = { image: { ...none.capability.image, why: "GPT Image 2 is no longer offered" } };
          room({ settings: none }); const a = box();
          room({ settings: { ...none, keys_suppressed: true } }); const b = box();
          room({ settings: { ...none, capability: refused } });
          const c = box(); room({ settings: none, takes: takes("CANDIDATE") });
          const d = box(); room({ settings: { ...none, capability: gone } }); return [a, b, c, d, box()];""")
        self.assertIn("Connect one to render takes.", got[0])
        self.assertIn("this session is hiding it", got[1])
        self.assertIn("Your model needs a new key", got[2])
        self.assertIn("GPT Image 2 is no longer offered. Fix it in Settings", got[4])
        # Approving needs no model; a new take does.
        self.assertIn('data-act="approve"', got[3])
        self.assertRegex(got[3], r'data-act="generate"[^>]*disabled')

    def test_a_model_picked_here_yields_when_the_main_one_changes(self):
        """Rule 46: neither is swapped for another that happens to run."""
        got = run("""room(); const p = panelRoom.spec.panels[0], on = () => takeSettings(p).model, s = panelRoom.settings, out = [on()];
          useModel("gem"); out.push(on()); s.preferred_provider = "gem"; out.push(on()); s.preferred_provider = "gpt"; out.push(on());
          s.engines = { ...engines, gem: { configured: true } }; out.push(on(), noModel().other);
          memory = { gen: { model: "gem" } }; out.push(on()); s.preferred_provider = "new"; out.push(on()); return out;""")
        self.assertEqual(got, ["gpt", "gem", "gem", "gem", "gem", "gpt", "gem", "new"])

    def test_a_failed_render_says_so_above_the_box_and_keeps_the_note(self):
        got = run("""room({ takes: takes("CANDIDATE") }); keepDraft("S1/P01", "more dust");
          answer = () => { throw Object.assign(new Error("Pick another shape."), { status: 422 }); };
          newTake(); await new Promise(r => setTimeout(r, 20)); return box();""")
        self.assertIn("Pick another shape.", got)
        self.assertIn("Try again", got)
        self.assertIn(">more dust</textarea>", got)

    def test_next_skips_what_needs_nothing(self):
        got = run("""room({ takes: takes("APPROVED"), spec: { revision_scope: { carried: ["P02"] },
            panels: ["P01", "P02", "P03"].map(id => ({ id })) } });
          return nextPanel(panelRoom.spec.panels[0]).id;""")
        self.assertEqual(got, "P03")

    def test_a_take_being_made_says_what_it_was_asked(self):
        """Rule 28: the words, and whether they are in what was sent."""
        got = run("""room(); const p = panelRoom.spec.panels[0], say = j => sentHtml({ purpose: "A jet" }, { engine: "gpt", ...j });
          return [say({ said: "more dust<b>", sent: null }), say({ said: "more dust", sent: { said: true, prompt: "x", follows: ["lower <i>"] } }),
            say({ said: "more dust", sent: { said: false, prompt: "x", follows: [] } }), say({ said: "", sent: null }), say({ said: null })];""")
        self.assertIn("more dust&lt;b&gt;", got[0])
        self.assertIn(">Sending<", got[0])
        self.assertNotIn("Your words are", got[0])
        self.assertIn("Your words are in the prompt", got[1])
        self.assertIn("lower &lt;i&gt;", got[1])
        self.assertIn("See the full prompt", got[1])
        self.assertIn("Your words are not in the prompt", got[2])
        self.assertIn("A jet", got[3])
        self.assertEqual(got[4], "")

    def test_a_replaced_picture_has_a_new_address(self):
        got = run("""room({ takes: takes("CANDIDATE", "APPROVED") }); const c = panelRoom.takes[0], a = [takeUrl(c), takeUrl(c, "md")];
          c.pixels = 2; c.has_previous = true; const more = moreHtml(c), done = moreHtml({ ...c, status: "APPROVED" });
          return [...a.map(x => x.split("/").pop()), takeUrl(c).split("/").pop(), takeUrl(c, "md").split("/").pop(),
            more.includes("Previous picture"), done.includes("Previous picture"), askedHtml({ uploaded: "a<b>.png" })];""")
        self.assertEqual(got[:6], ["image", "image?size=md", "image?v=2", "image?v=2&size=md", True, False])
        self.assertIn("a&lt;b&gt;.png", got[6])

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
          answer = () => ({ candidate_id: "C2" });""" + self.SEND + "return [url, o.json, keep];")
        self.assertEqual(got[0], "/api/specs/S1/panels/P01/generate")
        self.assertEqual((got[1]["note"], got[1]["from_candidate"]), ("more dust", "C1"))
        self.assertEqual(got[2], "")

    def test_any_note_is_read_for_suggestions_once(self):
        """Only a rejected take's note was read before."""
        got = run("""const out = [];
          for (const intake of [null, { deltas: [] }]) {
            room({ takes: takes("CANDIDATE") }); keepDraft("S1/P01", "more dust"); sent = [];
            answer = u => u.endsWith("carried-feedback")
              ? { items: [{ panel_id: "P01", source: "NOTE-0001", reason: "More dust", spec_id: "", intake }] } : { candidate_id: "C2" };
            newTake(); await new Promise(r => setTimeout(r, 20)); out.push(sent.at(-1)[0]); }
          return out;""")
        self.assertEqual(got, ["/api/specs/S1/candidates/NOTE-0001/correction-intake",
                               "/api/specs/S1/carried-feedback"])

    def test_trying_again_sends_the_same_note(self):
        got = run("""room({ takes: takes("REJECTED") }); keepDraft("S1/P01", "more dust");
          answer = u => { if (u.endsWith("carried-feedback")) return { items: [{ panel_id: "P01", source: "C1", reason: "more dust", intake: {} }] };
            throw Object.assign(new Error("Pick another shape."), { status: 422 }); };
          const wait = () => new Promise(r => setTimeout(r, 20)), bodies = () => sent.filter(s => s[1].json?.note).map(s => [s[1].json.note, s[1].json.from_candidate]);
          newTake(); await wait(); const draft = noteDraft("S1/P01"), says = takeTrouble["S1/P01"].text;
          takeTrouble["S1/P01"].again(); await wait(); return [draft, says, bodies()];""")
        self.assertEqual(got, ["", "Pick another shape. Your note is saved.", [["more dust", "C1"]] * 2])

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
          room({ refs: [jet, car], takes: t }); P().required_objects = []; return refsFor(P());""")
        self.assertEqual(got, ["R3"])

    def test_an_object_added_after_a_take_brings_its_picture(self):
        """2026-12-29: the jet was added after take 1, which had no pictures.
        Take 2 asked for it in words only, and the model made one up."""
        got = run(self.REFS + """const t = takes("CANDIDATE"); t[0].references = [];
          room({ refs: [jet, car], takes: t }); const a = [refsFor(P()), settingsLine(P()).text];
          t[0].references = [{ id: "R3", role: car.role }]; return [...a, refsFor(P())];""")
        self.assertEqual(got, [["R1"], "GPT Image 2, 2K, 1 reference", ["R1", "R3"]])

    def test_a_required_picture_the_user_turned_off_is_said(self):
        got = run(self.REFS + """room({ refs: [jet, car] }); P().ref_ids = ["R3"];
          const a = settingsLine(P()); P().required_objects.push("GT40 on the road"); P().ref_ids = [];
          return [a, settingsLine(P()), refsFor(P())];""")
        self.assertEqual(got, [{"warn": True, "text": "GRM HOVER JET picture is off"},
                               {"warn": True, "text": "2 required objects’ pictures are off"}, []])

    def test_a_word_two_references_share_names_neither(self):
        """Seen in a real scene: one truck brought both trucks and the jet."""
        got = run("""room({ refs: [ref("J", "VEHICLE_GEOMETRY — GRM HOVER JET"), ref("L", "VEHICLE_GEOMETRY — GRM LIGHT TRUCK"),
              ref("H", "VEHICLE_GEOMETRY — GRM HEAVY TRUCK"), ref("S", "CHARACTER_LIKENESS — SAL CRAFT"),
              ref("C", "PROP — SAL'S CRYO-CHAMBER"), ref("O", "CHARACTER_LIKENESS — ONYX UNIT"), ref("X", "PROP — X-1")] });
          return ["GRM LIGHT TRUCK", "Hover Jet", "the jet, burning", "GRM soldiers", "blue light entering the cockpit",
            "Sal's eyes", "Sal inside the cryochamber", "four Onyx Units", "the X-1"].map(o => groupsNamed(o));""")
        self.assertEqual(got, [["GRM LIGHT TRUCK"], ["GRM HOVER JET"], ["GRM HOVER JET"], [], [], ["SAL CRAFT"],
                               ["SAL CRAFT", "SAL'S CRYO-CHAMBER"], ["ONYX UNIT"], ["X-1"]])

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
        self.assertEqual(got, [{"text": "GPT Image 2, can’t use references", "warn": True}, False])


@node
class WhileATakeIsBeingMade(unittest.TestCase):
    """Product rule 30."""
    HOLD = """let done; answer = u => u.endsWith("/generate") ? new Promise(r => { done = r; }) : { items: [] };
      activeView = "boards"; const wait = () => new Promise(r => setTimeout(r, 10));
      const P = () => panelRoom.spec.panels[0];"""

    def test_it_is_a_tile_and_the_others_still_work(self):
        got = run(self.HOLD + """room({ takes: takes("CANDIDATE", "CANDIDATE") }); newTake(); await wait();
          const a = box(), strip = stripHtml("P01"); showTake("S1", "P01", "C1");
          const b = box(); done({ candidate_id: "C3" }); return [a, strip, b, shownTake("P01").candidate_id];""")
        self.assertIn("Rendering take 3", got[0])
        self.assertNotIn("Stop waiting", got[0])
        self.assertRegex(got[1], r'data-id="new-[a-z0-9]+"[^>]*aria-current="true"')
        self.assertRegex(got[2], r'data-act="approve" data-k="approve" >')
        self.assertRegex(got[2], r'data-act="fix" data-k="fix" >')
        self.assertRegex(got[2], r'data-act="generate"[^>]*disabled><b>New take</b><span>One is on its way')

    def test_it_never_pulls_the_user_back(self):
        got = run(self.HOLD + """const out = [];
          for (const move of [() => {}, () => showTake("S1", "P01", "C1"), () => { roomPick().panel = "P02"; }]) {
            room({ takes: takes("CANDIDATE") }); toasts = []; newTake(); await wait(); move();
            done({ candidate_id: "C2" }); await wait(); await wait();
            out.push([roomPick().panel, boardRoomSel.S1.staged.P01, toasts[0] || ""]); }
          return out;""")
        self.assertEqual(got, [["P01", "C2", ""], ["P01", "C1", "Take 2 of One is ready"],
                               ["P02", "C2", "Take 2 of One is ready"]])

    def test_stopping_is_offered_only_when_it_is_slow(self):
        got = run(self.HOLD + """room({ takes: takes("CANDIDATE") }); newTake(); await wait();
          jobsOf("P01")[0].slow = true; const a = box(); roomActs.stop();
          return a;""")
        self.assertIn("Still rendering take 2", got)
        self.assertIn("Stop waiting", got)

    def test_a_failed_take_gives_the_place_back(self):
        got = run("""room({ takes: takes("CANDIDATE", "CANDIDATE") }); showTake("S1", "P01", "C1");
          answer = () => { throw Object.assign(new Error("no"), { status: 422 }); };
          newTake(); await new Promise(r => setTimeout(r, 20)); return boardRoomSel.S1.staged.P01;""")
        self.assertEqual(got, "C1")


@node
class WhatWentWrong(unittest.TestCase):
    def card(self, message, more='engine: "gem", n: 5'):
        return run(f"room(); return troubleFrom(new Error({json.dumps(message)}), {{ {more} }});")

    def test_each_kind_has_its_own_words(self):
        refused = self.card("ENGINE REFUSED — CONTENT POLICY: Gemini declined. Provider said: blocked by its safety filter")
        self.assertEqual(refused["title"], "Take 5 wasn’t made")
        self.assertTrue(refused["panel"] and refused["model"])
        self.assertEqual(refused["raw"], "Reason given: “blocked by its safety filter”")
        self.assertEqual(self.card("Gemini is out of credits. Add credits to that account, then run it again.")["text"],
                         "Your Gemini account is out of credit. Nothing was charged, and your 4 other takes are fine.")
        full = self.card("Not enough disk space for this take: 3.2 MB free, and a take needs room for about 40 MB. Nothing was generated.")
        self.assertEqual((full["title"], full["text"]),
                         ("Take 5 wasn’t made", "There’s no room for it. 3.2 MB free, and a take needs room for about 40 MB."))

    def test_the_rest_is_plain_with_the_original_beside_it(self):
        got = self.card("generation failed: 503 UNAVAILABLE. {'error': {'code': 503}}")
        self.assertEqual((got["title"], got["text"]), ("Take 5 wasn’t made", "The model is too busy right now."))
        self.assertIn("503 UNAVAILABLE", got["raw"])

    def test_a_failed_edit_always_says_it_was_the_edit(self):
        for m in ("ENGINE REFUSED — x Provider said: y", "Gemini is out of credits. Add", "boom"):
            self.assertEqual(self.card(m, 'engine: "gem", n: 5, edit: true')["title"], "Your edit wasn’t made")

    def test_a_chosen_model_with_a_bad_key_is_not_swapped_in_silence(self):
        got = run("""room({ takes: takes("CANDIDATE") }); memory.gen = { model: "gem" };
          panelRoom.settings.engines = { gpt: engines.gpt, gem: { configured: true, last_test: { ok: false, detail: "Gemini refused its key." } } };
          const a = box(), b = actionHtml(panelRoom.spec.panels[1], null); roomActs.other(); return [a, b, memory.gen.model, noModel()];""")
        self.assertIn("Your model’s key was refused", got[0])
        self.assertIn("Use GPT Image 2 instead", got[1])
        self.assertEqual(got[2:], ["gpt", None])


@node
class WhatTheAIOffers(unittest.TestCase):
    NOTE = """const note = (source, more = {}) => ({ panel_id: "P01", source, reason: "stripe " + source, spec_id: "", ...more,
        intake: { deltas: [{ kind: "require", value: "red stripe" }, { kind: "camera", field: "scale", value: "CLOSE" }], rest: "", ...more.intake } });
      const P = () => panelRoom.spec.panels[0], axisWord = (f, v) => v;"""

    def test_the_newest_and_only_while_it_can_be_used(self):
        got = run(self.NOTE + """const notes = [note("NOTE-2"), note("NOTE-1")]; room({ notes }); const a = offerFor(P()).source;
          notes[0].intake.dismissed = true; const b = offerFor(P()).source;
          room({ notes, takes: takes("APPROVED") }); return [a, b, offerFor(P()), offerFor({ id: "P02" })];""")
        self.assertEqual(got, ["NOTE-2", "NOTE-1", None, None])

    def test_only_what_is_ticked_is_added(self):
        got = run(self.NOTE + """room({ notes: [note("NOTE-1")] }); sugOff.add("NOTE-1:1");
          roomActs["sug-apply"]({ id: "NOTE-1" }); await 0; return [sent[0][0], sent[0][1].json];""")
        self.assertEqual(got, ["/api/specs/S1/candidates/NOTE-1/correction-intake/apply", {"indices": [0]}])

    def test_one_button_says_what_it_will_do(self):
        got = run(self.NOTE + """globalThis.axisWord = (f, v) => v; room({ notes: [note("NOTE-1", { intake: { rest: "hopeless" } })] }); const a = suggestionsHtml(P());
          sugOff.add("NOTE-1:0"); sugOff.add("NOTE-1:1"); const b = suggestionsHtml(P());
          roomActs["sug-apply"]({ id: "NOTE-1" }); await 0; return [a, b, sent[0][1].json];""")
        self.assertIn("Add to panel", got[0])
        self.assertIn("This stays as your note: “hopeless”", got[0])
        self.assertIn("Leave these out", got[1])
        self.assertNotIn("disabled", got[1])
        self.assertNotIn("No thanks", got[0] + got[1])
        self.assertEqual(got[2], {"indices": []})

    def test_one_read_before_this_is_not_offered(self):
        got = run(self.NOTE + """const n = note("NOTE-1"); delete n.intake.rest; room({ notes: [n] }); return offerFor(P());""")
        self.assertIsNone(got)


@node
class HowManyPictures(unittest.TestCase):
    def test_the_servers_count_stops_a_take(self):
        got = run("""room({ takes: takes("CANDIDATE") }); answer = () => ({ count: 16, max: 14, over: true });
          const P = panelRoom.spec.panels[0]; await askCount(P); const a = box(); sent = []; await newTake(); return [a, sent.length];""")
        self.assertIn("2 too many pictures", got[0])
        self.assertRegex(got[0], r'data-act="generate"[^>]*disabled')
        self.assertEqual(got[1], 0)


class SavingAReference(unittest.TestCase):
    def test_the_choices_are_kinds_the_reference_page_files(self):
        block = PANELS[PANELS.index("const REF_KINDS"):PANELS.index("const MIN_BOX")]
        heads = re.findall(r'\["([A-Z_]+)"', block)
        self.assertEqual(len(heads), 5)
        for head in heads:
            self.assertIn(key_of(f"{head} — X").split(":")[0], ("cast", "thing", "place"), head)


class NothingGoesWithoutAQuestion(unittest.TestCase):
    def act(self, name):
        i = re.search(rf'^  "?{name}"?: ', PANELS, re.M).start()
        return PANELS[i:re.search(r"^  \},?$|\)\),?$", PANELS[i:], re.M).end() + i]

    def test_deleting_and_joining_a_revision_ask_first(self):
        for name in ("delete", "purge", "revise", "note-delete"):
            body = self.act(name)
            self.assertLess(body.index("askConfirm("), body.index("act("), name)

    def test_clearing_rejected_takes_stays_on_this_panel(self):
        body = self.act("purge")
        self.assertIn("canGo(pid)", body)
        self.assertNotIn("purge-rejected", PANELS)

    def test_a_question_starts_on_the_button_that_changes_nothing(self):
        ask = POPUPS[POPUPS.index("function askConfirm("):]
        ask = ask[:ask.index("\n}\n")]
        self.assertRegex(ask, r"poB\(no, [^)]*data-first")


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
