"""Settings, Models (2026-12-30). It enforces rule 46: the two models in use
are the user's choice, and a key that doesn't work is never saved."""
import _isolated  # noqa: F401

import json
import os
import shutil
import subprocess
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from app import activity, connectors, generate, main, model_choice as mc, openai_models, paths

ROOT = Path(__file__).resolve().parent.parent
KEY = "sk-secret-value-4f2a"


def model(i, **more):
    return {"id": i, "connector": "openrouter" if i.startswith("or:") else "fal", "provider_model_id": i.split(":")[1],
            "label": i.split("/")[-1], "developer": "x", "refs": True, "max_refs": 4, "max_px": 2048,
            "price_per_image": None, "status": "active", "supported": True, **more}


FAL = [model("fal:x/one"), model("fal:x/two")]
ROUTER = [model(mc.OPENROUTER_IMAGE), model("or:x/other")]


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        home = Path(self.tmp.name)
        self.checked = []
        for p in (mock.patch.object(paths, "HOME", home), mock.patch.object(paths, "SETTINGS", home / "settings.json"),
                  mock.patch.object(generate, "test_connection", self.check),
                  mock.patch.object(generate, "refresh_openai_models", lambda: None),
                  mock.patch.object(connectors, "openrouter_sync", lambda key, http=None: (ROUTER, "")),
                  mock.patch.object(connectors, "fal_sync", self.fal)):
            p.start()
            self.addCleanup(p.stop)
        mc._proved.clear()
        self.api = TestClient(main.app)

    def check(self, provider, key="", *a, **k):
        self.checked.append(provider)
        self.turn_away(key)
        return {"ok": True, "model": "m"}

    def fal(self, key, http=None):
        self.turn_away(key)
        return FAL

    def turn_away(self, key):
        if "bad" in key:
            raise generate.KeyRefused("no") if "http" not in key else urllib.error.HTTPError("u", 401, "no", {}, None)
        if "down" in key:
            raise OSError("no network")

    def join(self, account, key=KEY):
        return self.api.post("/api/models/connect", json={"account": account, "key": key})

    def page(self):
        return self.api.get("/api/models").json()

    def using(self):
        p = self.page()
        return p["text"]["id"], p["image"]["id"]

    def pick(self, **fields):
        r = self.api.post("/api/settings", json=fields)
        self.assertEqual(r.status_code, 200, r.text)

    def refuse(self, account):
        generate.record_engine_test(account, False, "refused")


class Connecting(Base):
    def test_the_first_account_gives_both_and_the_next_changes_nothing(self):
        self.assertTrue(self.page()["first"])
        self.assertEqual(self.join("openai").json()["set"], ["text", "image"])
        self.assertEqual(self.using(), ("openai", "openai"))
        self.assertEqual(self.join("gemini").json()["set"], [])
        self.assertEqual(self.using(), ("openai", "openai"))

    def test_one_that_only_writes_leaves_images_unchosen(self):
        self.assertEqual(self.join("anthropic").json()["set"], ["text"])
        self.assertEqual((self.using(), self.page()["image"]["state"]), (("anthropic", ""), "none"))
        self.assertEqual(self.join("gemini").json()["set"], ["image"])
        self.assertEqual(self.using(), ("anthropic", "gemini"))

    def test_fal_leaves_the_first_model_to_the_user(self):
        self.assertEqual(self.join("fal").json()["set"], [])
        self.assertEqual(self.using(), ("", ""))

    def test_a_key_that_does_not_work_is_never_saved(self):
        self.assertEqual(self.join("openai", "bad-key").status_code, 400)
        self.assertEqual(self.join("openai", "down-key").status_code, 502)
        self.assertEqual(self.join("openai", "two words").status_code, 400)
        self.assertEqual(self.page()["accounts"]["openai"]["state"], "gone")
        # Nor does it take the place of one that does.
        self.join("openai")
        self.join("openai", "bad-key")
        self.assertEqual(self.page()["accounts"]["openai"]["ends"], "4f2a")

    def test_a_refused_fal_key_leaves_the_one_before(self):
        self.join("fal", "good-1111")
        with mock.patch.object(generate, "test_connection", lambda *a, **k: {}):
            self.assertEqual(self.join("fal", "bad-http-2222").status_code, 400)
        acc = self.page()["accounts"]["fal"]
        self.assertEqual((acc["state"], acc["ends"]), ("ok", "1111"))

    def test_a_key_already_checked_is_not_checked_twice(self):
        self.api.post("/api/settings/test", json={"provider": "openai", "key": KEY})
        self.assertEqual(self.page()["accounts"]["openai"]["state"], "gone", "checking saves nothing")
        self.join("openai")
        self.assertEqual(self.checked, ["openai"])


class NeverSwapped(Base):
    def setUp(self):
        super().setUp()
        self.join("openai")
        self.join("gemini")

    def test_a_refused_key_stops_that_job_and_says_so(self):
        self.pick(preferred_provider="gemini")
        self.refuse("openai")
        self.assertEqual(self.using(), ("openai", "gemini"))
        self.assertEqual((mc.runs("text"), mc.why("text"), mc.light("text")), ("", "OpenAI refused its key", "bad"))
        self.assertEqual((mc.runs("image"), mc.light("image")), ("gemini", "ok"))
        cap = generate.capability()["narrative"]
        self.assertEqual((cap["usable"], cap["account"]), (False, "openai"))
        self.assertIn("gemini", cap["engines"], "another could be picked")

    def test_disconnecting_keeps_the_choice(self):
        self.pick(openai_api_key="")
        self.assertEqual(self.using(), ("openai", "openai"))
        self.assertEqual(self.page()["image"]["state"], "gone")
        with self.assertRaisesRegex(generate.GenerationError, "GPT Image 2 can’t be used because OpenAI isn’t connected"):
            generate.need_image_engine()
        self.join("openai")
        self.assertEqual((self.using(), mc.light("image")), (("openai", "openai"), "ok"))

    def test_a_new_key_forgets_what_the_last_one_said(self):
        self.refuse("openai")
        self.assertEqual(self.join("openai", "sk-other-7777").status_code, 200)
        self.assertEqual(self.page()["accounts"]["openai"]["state"], "ok")

    def test_a_model_no_longer_offered_stays_chosen(self):
        openai_models.remember(KEY, ["gpt-image-2", "gpt-image-3"])
        self.pick(preferred_provider="openai:gpt-image-3")
        openai_models.remember(KEY, ["gpt-image-2"])
        self.assertEqual((self.page()["image"]["state"], generate.image_engine()), ("unlisted", ""))

    def test_the_one_in_use_cannot_be_taken_off_the_list(self):
        self.join("fal")
        self.assertEqual(self.api.post("/api/connectors/enable", json={"id": "fal:x/one", "on": True}).status_code, 200)
        self.pick(preferred_provider="fal:x/one")
        r = self.api.post("/api/connectors/enable", json={"id": "fal:x/one", "on": False})
        self.assertEqual((r.status_code, r.json()["detail"]), (409, "This is your image model. Choose another first"))
        connectors.note_refused("fal")
        self.assertNotIn("fal:x/one", generate.capability()["image"]["engines"])


class SigningIn(Base):
    def back(self, finish):
        with mock.patch.object(connectors, "pkce_finish", finish):
            return self.api.get("/connectors/openrouter/callback?code=c", follow_redirects=False).headers["location"]

    def test_it_comes_back_to_the_page_with_what_it_set(self):
        def finish(code, http=None):
            connectors.save_state({"openrouter": {"key": "k-9999"}})
            connectors.sync("openrouter")
        self.assertEqual(self.back(finish), "/settings/models?connected=openrouter&set=text,image")
        self.assertEqual(self.using(), ("openrouter", mc.OPENROUTER_IMAGE))

    def test_or_says_it_did_not_finish(self):
        def finish(code, http=None):
            raise connectors.ConnectorError("start again")
        self.assertEqual(self.back(finish), "/settings/models?signin=failed")
        self.assertTrue(self.page()["first"])


class OwnServer(Base):
    BODY = {"label": "Rack", "base_url": "https://rack.test/v1", "model": "flux", "api_key": "zz-1234"}

    def test_it_is_checked_before_it_is_kept(self):
        with mock.patch.object(generate, "test_server", side_effect=OSError("down")):
            self.assertEqual(self.api.post("/api/settings/engines", json=self.BODY).status_code, 502)
        self.assertEqual(self.page()["own"], [])
        with mock.patch.object(generate, "test_server", mock.Mock(return_value={})) as seen:
            self.assertEqual(self.api.post("/api/settings/engines", json={**self.BODY, "check": True}).json(), {"ok": True})
            self.assertEqual(self.page()["own"], [], "a check keeps nothing")
            r = self.api.post("/api/settings/engines", json=self.BODY)
            self.assertEqual(seen.call_count, 1, "and is not made twice")
        self.assertEqual((r.status_code, r.json()["set"]), (200, ["image"]))
        own = self.page()["own"][0]
        self.assertEqual((own["name"], own["address"]), ("Rack", "https://rack.test/v1"))
        self.assertEqual(self.api.delete(f"/api/settings/engines/{own['id']}").status_code, 200)
        self.assertEqual(self.page()["image"]["state"], "none")


class Keys(Base):
    def test_no_answer_holds_one(self):
        self.join("openai")
        self.join("fal", "fal-secret-value-8888")
        for path in ("/api/models", "/api/settings", "/api/connectors", "/api/state"):
            said = self.api.get(path).text
            self.assertNotIn(KEY, said, path)
            self.assertNotIn("fal-secret-value", said, path)

    def test_a_session_that_hides_them_does_not_wipe_them(self):
        self.join("openai")
        with mock.patch.dict(os.environ, {"SCREENBOARD_NO_KEYS": "1"}):
            self.assertEqual(self.page()["accounts"]["openai"]["state"], "off")
            self.pick(narrative_provider="gemini")
        page = self.page()
        self.assertEqual((page["accounts"]["openai"]["ends"], page["text"]["id"]), ("4f2a", "gemini"))


@unittest.skipUnless(shutil.which("node"), "node not installed")
class TheWindow(unittest.TestCase):
    """Connect: checked, then saved, unless it was closed meanwhile."""

    def run_js(self, body):
        js = (ROOT / "app/static/models.js").read_text(encoding="utf-8")
        code = """const MODAL_OPENERS = {}, sent = [], el = () => ({ classList: { toggle() {} }, focus() {}, value: "", textContent: "" });
          const parts = {}, box = { isConnected: true }, esc = x => String(x), updateBand = () => {}, $$ = () => [];
          const $ = (s, at) => at ? (parts[s] ||= el()) : null, tick = (n = 5) => new Promise(r => setTimeout(r, n));
          let answer = () => ({}), shut;
          const api = async (url, o = {}) => { sent.push(url); return answer(url, o); };
          const pzWindow = (u, l, h, mount) => new Promise(r => { shut = r; mount(box, r); });
          """ + js + """
          md.d = { accounts: { anthropic: { state: "gone" } }, own: [], text: { id: "" }, image: { id: "" } };
          const go = () => parts["[data-f=go]"], say = () => parts[".km"].textContent;
          (async () => { mdConnect("anthropic"); parts.input.value = "k"; """ + body + """ })().then(x => { console.log(JSON.stringify(x)); process.exit(0); });"""
        got = subprocess.run(["node", "-"], input=code, capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(got.returncode, 0, got.stderr[:1500])
        return json.loads(got.stdout.splitlines()[-1])

    def test_closing_it_during_the_check_saves_nothing(self):
        self.assertEqual(self.run_js("answer = () => tick(20); go().onclick(); shut(); await tick(60); return sent;"),
                         ["/api/settings/test"])

    def test_what_went_wrong_in_words(self):
        fail = "answer = () => { throw Object.assign(new Error('x'), { status: %s }); }; await go().onclick(); return [say(), sent.length];"
        self.assertEqual(self.run_js(fail % 400), ["Anthropic refused this key. Copy it again, all of it.", 1])
        self.assertEqual(self.run_js(fail % 502), ["Couldn’t reach Anthropic. Check your connection, then try again.", 1])
        self.assertEqual(self.run_js("parts.input.value = 'a b'; await go().onclick(); return [say(), sent.length];"),
                         ["That isn’t a key. A key has no spaces.", 0])


class TheLog(Base):
    def test_a_key_never_reaches_it(self):
        self.join("fal", "fal-secret-value-8888")
        said = str(activity._redact({"error": "refused fal-secret-value-8888", "key": "typed", "why": "no"}))
        self.assertNotIn("fal-secret-value", said)
        self.assertNotIn("typed", said)


if __name__ == "__main__":
    unittest.main()
