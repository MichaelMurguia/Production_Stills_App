"""What Panels shows, what is sent, what is paid for and what is kept agree
(review of 2026-12-29)."""
from __future__ import annotations

import _isolated  # noqa: F401 — throwaway home, no real keys

import base64
import io
import json
import sys
import threading

import types
import unittest
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PIL import Image  # noqa: E402

from app import autofill, connectors, generate, locations, paths, store  # noqa: E402
import test_locations as _loc  # noqa: E402
import test_panels_screen as _js  # noqa: E402
from test_panels_page import Panels as _Panels  # noqa: E402


def png(size=(32, 18), color=(200, 0, 0), mode="RGB") -> bytes:
    buf = io.BytesIO()
    Image.new(mode, size, color).save(buf, "PNG")
    return buf.getvalue()


def paint(size, whole=True) -> bytes:
    """An edit's mask: clear where the user painted."""
    im = Image.new("RGBA", size, (0, 0, 0, 0 if whole else 255))
    if not whole:
        im.paste((0, 0, 0, 0), (0, 0, size[0] // 2, size[1] // 2))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


class Gemini:
    """Answers one picture of `size` and remembers what it was asked."""
    def __init__(self, size, during=lambda: None):
        self.size, self.during, self.asked = size, during, []
        self.models = types.SimpleNamespace(generate_content=self.make)

    def make(self, config, **_):
        self.asked.append(config.image_config)
        self.during()
        im = Image.new("RGB", self.size, (200, 0, 0))
        return types.SimpleNamespace(parts=[types.SimpleNamespace(text=None, as_image=lambda: im)])


class Room(_Panels):
    def setUp(self):
        super().setUp()
        self.cid = self.generate()["candidate_id"]
        self.at = f"/api/specs/HANGAR/candidates/{self.cid}"

    def ref(self, role):
        n = len(store.list_references()) + 1
        r = store.add_reference(f"{n}.png", png(color=(n, 3, 3)), role, [], [])
        return store.set_reference_status(r["id"], "APPROVED")["id"]

    def resize(self, size):
        """The take, as if it had been made at this size."""
        r = self.client.post(f"{self.at}/replace", files={"file": ("a.png", png(size), "image/png")})
        self.assertEqual(r.status_code, 200, r.text)

    def edit(self, engine, size=(32, 18), whole=True, status=200, refs=(), provider="gemini"):
        with mock.patch.object(generate, "_client", return_value=engine):
            r = self.client.post(f"{self.at}/repair?provider={provider}&job=j1",
                                 files={"mask": ("m.png", paint(size, whole), "image/png")},
                                 data={"instruction": "red", "ref_ids": json.dumps(list(refs))})
        self.assertEqual(r.status_code, status, r.text)
        return r.json()

    def making(self):
        return self.client.get("/api/specs/HANGAR/carried-feedback").json()["making"]


class WhileOneIsMade(Room):
    def test_a_take_being_edited_cannot_be_deleted(self):
        """The paid edit came back to a picture that was gone, and was lost."""
        self.set_status(self.cid, "REJECTED", "too dark")
        got = []
        made = self.edit(Gemini((32, 18), lambda: got.append(self.client.delete(self.at))))
        self.assertEqual(got[0].status_code, 422)
        self.assertIn("being edited", got[0].json()["detail"])
        self.assertEqual([n["source"] for n in self.notes()], [self.cid], "nothing was archived")
        self.assertTrue(generate.candidate_image_path("HANGAR", made["candidate_id"]))
        self.assertEqual(self.client.delete(self.at).status_code, 200)

    def test_the_server_lists_it_until_it_ends(self):
        seen = []
        self.edit(Gemini((32, 18), lambda: seen.extend(self.making())))
        m = seen[0]
        self.assertEqual((m["panel"], m["job"], m["kind"], m["of"], m["engine"], m["asked"]),
                         ("P01", "j1", "edit", self.cid, "gemini", "red"))
        self.assertTrue(m["started"])
        self.assertEqual(self.making(), [])

    def test_a_new_take_is_listed_and_a_failure_ends_it(self):
        seen = []

        def fail(*_, **__):
            seen.extend(self.making())
            raise RuntimeError("cut")
        with mock.patch.object(generate, "render_to", side_effect=fail):
            self.generate(502, note="more dust", job="j2")
        self.assertEqual((seen[0]["kind"], seen[0]["asked"], seen[0]["job"]), ("take", "more dust", "j2"))
        self.assertEqual(self.making(), [])

    def test_another_production_does_not_see_it(self):
        with mock.patch.dict(generate._MAKING, {"x": {"production": "other", "spec_id": "HANGAR"}}):
            self.assertEqual(self.making(), [])


class OneClickIsOneRequest(unittest.TestCase):
    def test_a_slow_picture_is_not_asked_for_again(self):
        """The OpenAI client asks three times by itself, and each is paid."""
        hits = []

        class Slow(BaseHTTPRequestHandler):
            def do_POST(self):
                hits.append(self.path)
                self.rfile.read(int(self.headers.get("content-length", 0)))
                self.send_response(500)
                self.end_headers()

            def log_message(self, *_):
                pass
        server = ThreadingHTTPServer(("127.0.0.1", 0), Slow)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        url = f"http://127.0.0.1:{server.server_port}/v1"
        out = paths.HOME / "never.png"
        real = generate._openai_client
        with mock.patch.object(generate, "_openai_client",
                               lambda **k: real(key="sk-none", **k).with_options(base_url=url)):
            for make in (generate._render_openai, generate._render_openai_chat):
                hits.clear()
                with self.assertRaises(generate.GenerationError):
                    make("p", [], "1K", "1:1", out)
                self.assertEqual(len(hits), 1, make.__name__)
        hits.clear()
        eng = {"id": "e", "api_key": "k", "base_url": url, "model": "m"}
        with mock.patch.object(generate, "_custom_engine", return_value=eng), \
                self.assertRaises(generate.GenerationError):
            generate._render_custom("custom:e", "p", [], "1K", "1:1", out)
        self.assertEqual(len(hits), 1, "custom")

    def test_edits_and_full_size_versions_ask_the_same_way(self):
        src = Path(generate.__file__).read_text(encoding="utf-8")
        for fn in ("def repair_region", "def rerender_full"):
            body = src[src.index(fn):]
            self.assertIn("_openai_client(timeout_s=600.0, retries=0)", body[:body.index("\ndef ")], fn)


class AnEditedPromptNamesItsPictures(Room):
    def setUp(self):
        super().setUp()
        self.a, self.b = self.ref("PROP_REFERENCE — KETTLE"), self.ref("VEHICLE_GEOMETRY — TRUCK")
        self.text = self.client.get(
            f"/api/specs/HANGAR/panels/P01/prompt?refs={self.a}").json()["prompt"] + "\nMY OWN LAST LINE."

    def roles(self, ids, **body):
        self.generate(ref_ids=ids, **body)
        self.assertIn("MY OWN LAST LINE.", self.sent[-1])
        return [x for x in self.sent[-1].splitlines() if x.startswith("- Attached image")]

    def follows(self, **body):
        got = self.roles([self.b], **body)
        self.assertEqual(len(got), 1)
        self.assertIn(self.b, got[0])
        self.assertEqual(self.roles([], **body), [])
        self.assertNotIn("APPROVED REFERENCE ROLES", self.sent[-1])
        self.assertEqual(len(self.roles([self.b, self.a], **body)), 2)

    def test_one_saved_on_the_panel(self):
        r = self.client.post("/api/specs/HANGAR/panels/P01/prompt", json={"prompt": self.text})
        self.assertEqual(r.status_code, 200, r.text)
        self.follows()
        shown = self.client.get(f"/api/specs/HANGAR/panels/P01/prompt?refs={self.b}").json()["prompt"]
        self.generate(ref_ids=[self.b])
        self.assertEqual(shown, self.sent[-1])

    def test_one_used_once(self):
        self.follows(render_prompt=self.text)
        self.generate(ref_ids=[self.a], render_prompt=self.text)
        self.assertEqual(self.sent[-1], self.text, "the rest is as typed")

    def test_a_block_comes_back_when_a_picture_does(self):
        bare = generate.refresh_references(self.text, [])
        self.assertEqual(generate.refresh_references(
            bare, [store.get_reference(self.a)]), self.text)

    def test_the_check_and_the_rewrite_read_what_would_be_sent(self):
        asked = []

        def answer(provider, doc, mime, text):
            asked.append(text)
            return {"findings": []}, "m"
        with mock.patch("app.composition._draft", side_effect=answer):
            r = self.client.post("/api/specs/HANGAR/panels/P01/composition-check",
                                 json={"provider": "gemini", "render_prompt": self.text})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn("MY OWN LAST LINE.", asked[0])
        fake = mock.Mock()
        fake.responses.create.return_value = types.SimpleNamespace(output_text="prose")
        with mock.patch.object(generate, "_openai_client", return_value=fake):
            self.client.post("/api/specs/HANGAR/panels/P01/draft-prose", json={"render_prompt": self.text})
        self.assertIn("MY OWN LAST LINE.", fake.responses.create.call_args.kwargs["input"])


class NothingIsStretched(Room):
    WIDE = (3840, 1608)

    def test_gemini_is_asked_for_a_size_that_covers_the_take(self):
        self.resize(self.WIDE)
        g = Gemini((6336, 2688))
        got = self.edit(g, self.WIDE, whole=False)
        self.assertEqual((g.asked[0].aspect_ratio, g.asked[0].image_size), ("21:9", "4K"))
        self.assertEqual((got["width"], got["height"], got["warnings"]), (*self.WIDE, []))

    def test_the_whole_picture_keeps_its_own_size(self):
        self.resize(self.WIDE)
        got = self.edit(Gemini((1376, 768)), self.WIDE)
        self.assertEqual((got["width"], got["height"]), (1376, 768))
        self.assertIn("smaller", got["warnings"][0])

    def test_a_painted_part_that_comes_back_small_is_kept_and_said(self):
        self.resize(self.WIDE)
        got = self.edit(Gemini((1376, 768)), self.WIDE, whole=False)
        self.assertEqual((got["width"], got["height"]), self.WIDE)
        self.assertIn("soft", got["warnings"][0])

    def test_one_the_model_cannot_match_is_refused_before_it_is_paid_for(self):
        self.resize((5504, 3072))
        fake = mock.Mock()
        with mock.patch.object(generate, "_openai_client", return_value=fake):
            said = self.edit(None, (5504, 3072), whole=False, status=422, provider="openai")["detail"]
        self.assertIn("5504 × 3072", said)
        fake.images.edit.assert_not_called()

    def test_the_smallest_size_that_covers(self):
        for engine, size, want in (("gemini", (1376, 768), "1K"), ("gemini", (1920, 1080), "2K"),
                                   ("openai", (3840, 2160), "3840x2160"), ("openai", (1000, 500), "1008x512")):
            _, ask, w, h = generate._edit_size(engine, *size)
            self.assertEqual(ask, want)
            self.assertTrue(w >= size[0] and h >= size[1])

    def test_a_full_size_version_names_its_shape(self):
        self.resize(self.WIDE)
        g = Gemini((6336, 2688))
        with mock.patch.object(generate, "_client", return_value=g):
            r = self.client.post(f"{self.at}/rerender", json={"provider": "gemini"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual((g.asked[0].aspect_ratio, g.asked[0].image_size), ("21:9", "4K"))


class WhatReallyWent(Room):
    def test_an_edit_leaves_out_what_the_user_turned_off(self):
        a, b = self.ref("PROP_REFERENCE — KETTLE"), self.ref("LOCATION_GEOMETRY — SHACK")
        got = self.edit(Gemini((32, 18)), refs=("-COLOR_PALETTE", f"-{b}", a))
        self.assertEqual([r["id"] for r in got["references"]], [a])

    def through(self, connector, http, **body):
        rec = {"id": "or:m" if connector == "openrouter" else "fal:m", "connector": connector,
               "provider_model_id": "m", "label": "M", "refs": True}
        with mock.patch.object(connectors, "enabled_records", return_value=[rec]), \
                mock.patch.object(connectors, "load_state", return_value={connector: {"key": "k"}}), \
                mock.patch.object(connectors, "_http_json", http), \
                mock.patch.object(generate, "render_to", side_effect=generate._render_to):
            return self.generate(provider=rec["id"], **body)

    def test_fal_sending_one_picture_says_so(self):
        ids = [self.ref(f"PROP_REFERENCE — P{n}") for n in range(3)]
        data = "data:image/png;base64," + base64.b64encode(png()).decode()

        def http(url, method="GET", body=None, **_):
            if method == "POST":
                if "image_urls" in body:
                    raise urllib.error.HTTPError(url, 422, "no", {}, None)
                return {"request_id": "1"}
            return {"status": "COMPLETED"} if url.endswith("status") else {"images": [{"url": data}]}
        got = self.through("fal", http, ref_ids=ids)
        self.assertEqual([r["id"] for r in got["references"]], ids[:1])
        self.assertIn("first of 3", got["warnings"][0])

    def test_openrouter_records_what_came_back(self):
        data = "data:image/png;base64," + base64.b64encode(png((1024, 1024))).decode()
        got = self.through("openrouter", lambda *a, **k: {"choices": [{"message": {"images": [
            {"image_url": {"url": data}}]}}]}, image_size="4K", aspect_ratio="2.39:1")
        self.assertEqual((got["width"], got["height"], got["aspect_ratio"], got["image_size"]),
                         (1024, 1024, "1:1", "-"))
        self.assertIn("chose the size and shape", got["warnings"][0])

    def test_notes_are_read_by_the_writing_model_there_is(self):
        s = generate.load_settings()
        generate.save_settings({**s, "gemini_api_key": "AIza" + "x" * 35})
        self.addCleanup(generate.save_settings, s)
        self.generate(note="bigger rocket")
        with mock.patch.object(autofill, "_draft_gemini", return_value=({}, "g")) as asked:
            for url in (f"candidates/{self.notes()[0]['source']}/correction-intake",
                        "panels/P01/composition-check", "panels/P01/scan"):
                store.amend_panel_purpose("HANGAR", "P01", "p")
                r = self.client.post(f"/api/specs/HANGAR/{url}", json={"ask": "x"})
                if r.status_code == 422:
                    self.assertNotIn("OpenAI", r.text, url)
        self.assertGreaterEqual(asked.call_count, 2)


class NearTheLimit(_loc.Base):
    def test_location_pictures_that_do_not_fit_are_said(self):
        self.sheet()
        self.lock()
        shack = self.loc("Shack")["id"]
        pics = [self.ref("LOCATION_GEOMETRY — SHACK") for _ in range(3)]
        for p in pics:
            locations.add_picture(shack, p)
        locations.save(shack, {"description": "Tin."})
        mine = [self.ref(f"PROP_REFERENCE — P{n}") for n in range(12)]
        said = lambda ids: generate.resolved_attachments("A", "P01", ids)["location_note"]
        self.assertEqual(said(mine[:11]), "")
        self.assertIn("Only 2 of 3", said(mine))
        self.assertEqual(said([*mine, f"-{pics[0]}"]), "", "one turned off is not missing")


@_js.node
class ThePage(unittest.TestCase):
    def test_a_reload_shows_what_is_being_made_and_picks_it_up(self):
        got = _js.run("""const real = setTimeout; globalThis.setTimeout = f => real(f, 0); room({ takes: takes("CANDIDATE") });
          let on = true;
          answer = u => u.endsWith("carried-feedback") ? { items: [], making: on ? [m] : [] }
            : u.includes("/sent/") ? {} : [{ candidate_id: "C9", panel_id: "P01", created_at: "2026-02" }];
          const m = { panel: "P01", job: "abc", kind: "take", of: "", engine: "gpt", asked: "more dust", started: "2026-01" };
          roomPick().staged.P01 = "new-abc"; pickUp("S1", [m]); pickUp("S1", [m]);
          const n = jobsOf("P01").length, said = waitingFor("P01")?.said, a = box();
          on = false; await new Promise(r => real(r, 60));
          return [n, said, a, boardRoomSel.S1.staged.P01, jobsOf("P01").length, takeTrouble["S1/P01"] || null];""")
        self.assertEqual(got[:2], [1, "more dust"])
        self.assertIn("Rendering take 2", got[2])
        self.assertEqual(got[3:], ["C9", 0, None])

    def test_one_that_failed_meanwhile_says_so(self):
        got = _js.run("""const real = setTimeout; globalThis.setTimeout = f => real(f, 0); room();
          answer = u => u.endsWith("carried-feedback") ? { items: [], making: [] } : u.includes("/sent/") ? {} : [];
          pickUp("S1", [{ panel: "P01", job: "abc", kind: "take", of: "", engine: "gpt", asked: "", started: "2026" }]);
          await new Promise(r => real(r, 60)); return [takeTrouble["S1/P01"].title, jobsOf("P01").length];""")
        self.assertEqual(got, ["Take 1 didn’t render", 0])

    def test_one_the_user_stopped_waiting_for_stays_stopped(self):
        got = _js.run("""room({ takes: takes("CANDIDATE") }); answer = () => new Promise(() => {}); newTake();
          const job = sent.find(s => s[0].endsWith("/generate"))[1].json.job; takesUnderway["S1/P01"] = [];
          pickUp("S1", [{ panel: "P01", job, kind: "take" }]); return jobsOf("P01").length;""")
        self.assertEqual(got, 0)

    def test_what_has_to_wait_says_so(self):
        got = _js.run("""room({ takes: takes("REJECTED") }); const c = panelRoom.takes[0], bad = { title: "t", text: "x", again() {} };
          const say = () => [moreHtml(c), failHtml(bad), failHtml({ ...bad, edit: true })];
          const free = say(); takesUnderway["S1/P01"] = [{ id: "new-1", of: "C1" }]; return [free, say(), canGo("P01").length];""")
        free, held, gone = got
        for act, html in (("bigger", 0), ("delete", 0), ("again", 1)):
            self.assertNotRegex(free[html], rf'data-act="{act}"[^>]*disabled')
            self.assertRegex(held[html], rf'data-act="{act}"[^>]*disabled')
        self.assertIn("One is on its way", held[0])
        self.assertIn("Being edited", held[0])
        self.assertIn("One is on its way", held[1])
        self.assertNotIn("disabled", held[2], "an edit starts beside another")
        self.assertEqual(gone, 0)

    def test_the_newest_approval_is_the_shot(self):
        self.assertEqual(_js.run("""room({ takes: takes("APPROVED", "APPROVED") }); return approvedOf("P01").candidate_id;"""), "C2")

    def test_pictures_chosen_in_another_browser(self):
        got = _js.run("""const refs = [ref("J1", "PROP — LAMP"), ref("J2", "PROP — LAMP")];
          room({ refs }); const p = panelRoom.spec.panels[0], g = refGroups()[0]; p.ref_ids = ["J2"];
          const first = picturesOf(p, g);
          panelRoom.takes = [{ ...takes("CANDIDATE")[0], created_at: "2026", references: [{ id: "J1" }, { id: "J2" }] }];
          return [first, picturesOf(p, g)];""")
        self.assertEqual(got, [["J2"], ["J2"]])

    def test_a_replaced_picture_loses_its_paint_not_its_words(self):
        got = _js.run("""room({ takes: takes("CANDIDATE") }); editDrafts.C1 = { text: "red", paint: {} };
          roomActs.previous(); await new Promise(r => setTimeout(r, 20)); return editDrafts.C1;""")
        self.assertEqual(got, {"text": "red", "paint": None})
        self.assertIn("unpaint(c); toast(`Take", _js.PANELS)

    def test_a_shape_openrouter_chose_is_not_the_users(self):
        got = _js.run("""const [a, b] = takes("CANDIDATE", "CANDIDATE");
          room({ takes: [{ ...a, aspect_ratio: "3:2" }, { ...b, provider: "or:x", aspect_ratio: "1:1" }] });
          return takeSettings(panelRoom.spec.panels[0]).shape;""")
        self.assertEqual(got, "3:2")


del _Panels

if __name__ == "__main__":
    unittest.main()
