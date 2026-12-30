"""Try the look: one cast member or one location, never both, one picture for
each model chosen, and nothing paid for twice. Enforces PRODUCT_RULES rule 7."""
import _isolated  # noqa: F401

import json
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from app import cinematography, generate, look_tests, paths, store
from test_locations import Base as _Base, png

ROOT = Path(__file__).resolve().parent.parent
PD = (ROOT / "app/static/production_design.js").read_text(encoding="utf-8")
MODELS = {"one": {"model": "1", "label": "Model One (OpenAI)", "plates": True},
          "two": {"model": "2", "label": "Model Two", "plates": True},
          "blind": {"model": "3", "label": "Blind", "plates": False}}


class Base(_Base):
    def setUp(self):
        super().setUp()
        self.sent, self.broke, self.gate = [], {}, None
        self.on = ["one", "two", "blind"]
        for name, fake in {
                "all_providers": lambda: {k: MODELS[k] for k in self.on},
                "capability": lambda: {"narrative": {"usable": True, "engines": ["x"]}, "any_credential": True,
                                       "keys_suppressed": False,
                                       "image": {"usable": bool(self.on), "engines": list(self.on)}},
                "preferred_provider": lambda: "one", "render_to": self.draw}.items():
            p = mock.patch.object(generate, name, fake)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(look_tests.casting, "ensure", side_effect=lambda s: s)
        self.ensure = p.start()
        self.addCleanup(p.stop)
        self.sid = store.add_subject("AVREL", "CHARACTER", "Warden", ["Grey coat"])["id"]
        store.update_subject(self.sid, {"description": "A warden who lives in the harbor."})

    def draw(self, provider, prompt, refs, size, aspect, out, **_):
        if self.gate:
            self.gate.wait(10)
        self.sent.append((provider, prompt, [Path(r).name for r in refs], size, aspect))
        if provider in self.broke:
            raise self.broke[provider]
        Path(out).write_bytes(png())
        return ""

    def go(self, kind="cast", subject="", providers=("one",)):
        r = self.api.post("/api/look-tests", json={
            "kind": kind, "subject": subject or self.sid, "providers": list(providers)})
        self.assertEqual(r.status_code, 202, r.text)
        return r.json()

    def done(self):
        for _ in range(400):
            if not look_tests._running:
                return self.api.get("/api/look-tests").json()["tests"]
            time.sleep(.02)
        self.fail("still drawing")

    def picture(self, kind="CHARACTER_LIKENESS — AVREL"):
        r = store.add_reference("a.png", png(), kind, [], [])
        store.set_reference_status(r["id"], "APPROVED")
        return r["id"]


class NeverBoth(Base):
    """rule 7"""

    def test_a_cast_member_is_alone_with_no_place(self):
        store.link_subject_ref(self.sid, self.picture())
        self.go()
        t = self.done()[0]
        provider, prompt, refs, size, aspect = self.sent[0]
        self.assertEqual((size, aspect, t["portrait"]), ("1K", "4:5", True))
        self.assertTrue(refs, "their own picture goes with it")
        self.assertIn("from the thighs up", prompt)
        self.assertIn("lives in the harbor", prompt, "their description is sent")
        for x in ("- Any other person", "- Scenery, a room, a landscape or any other place"):
            self.assertIn(x, prompt.split("FORBIDDEN CONTENT")[1])
        for x in ("LOCATION:", "SHACK", "MEADOW", "— ENVIRONMENT", "THE SCENE"):
            self.assertNotIn(x, prompt)

    def test_a_location_has_nobody_in_it(self):
        self.go("location", self.loc("Shack")["id"])
        self.assertFalse(self.done()[0]["portrait"])
        _, prompt, _, _, aspect = self.sent[0]
        self.assertEqual(aspect, "16:9")
        self.assertIn("nobody is there", prompt)
        self.assertIn("- People", prompt.split("FORBIDDEN CONTENT")[1])
        self.assertNotIn("SUBJECT IDENTITIES", prompt)

    def test_an_undescribed_location_is_drawn_from_its_scenes(self):
        """What the page says the models have is what they are sent."""
        l = self.loc("Shack")
        self.go("location", l["id"])
        self.done()
        self.assertIn("the cold stove", self.sent[0][1])
        self.api.put(f"/api/locations/{l['id']}", json={"description": "One room of split pine."})
        self.go("location", l["id"])
        self.done()
        self.assertIn("One room of split pine.", self.sent[1][1])
        self.assertNotIn("the cold stove", self.sent[1][1])

    def test_the_camera_is_the_tests_own(self):
        """The production's wide framing asked for surroundings a plain
        backdrop does not have."""
        with mock.patch("app.camera_recipes.lines", return_value=["- FRAMING — Wide with context."]), \
                mock.patch("app.camera_recipes.camera_for", return_value={"scale": "WIDE"}):
            self.go()
            self.done()
            self.assertNotIn("WIDE SHOT", self.sent[0][1])
            self.assertNotIn("Wide with context", self.sent[0][1])
            self.assertIn("WIDE SHOT", "\n".join(generate._camera_block({})), "a panel keeps its own")

    def test_a_kind_of_its_own_is_refused(self):
        r = self.api.post("/api/look-tests", json={"kind": "both", "subject": self.sid, "providers": ["one"]})
        self.assertEqual(r.status_code, 422)


class WhatIsPaidFor(Base):
    def test_one_picture_for_each_model_chosen(self):
        t = self.go(providers=["two", "one", "one"])
        self.assertEqual([p["provider"] for p in t["pictures"]], ["one", "two"])
        self.done()
        self.assertEqual(len(self.sent), 2)
        self.assertEqual(self.ensure.call_count, 1, "cast once, not once in each model")

    def test_opening_the_page_spends_nothing(self):
        self.assertEqual(self.api.get("/api/look-tests").json()["tests"], [])
        self.assertEqual(self.sent, [])

    def test_a_second_press_changes_nothing(self):
        self.gate = threading.Event()
        a = self.go()
        b = self.go(providers=["two"])
        self.assertEqual(a["id"], b["id"])
        self.api.post(f"/api/look-tests/{a['id']}/pictures", json={"provider": "one"})
        self.assertEqual(self.api.delete(f"/api/look-tests/{a['id']}").status_code, 422, "not while it renders")
        self.gate.set()
        self.assertEqual(len(self.done()), 1)
        self.assertEqual(len(self.sent), 1)

    def test_refused_before_anything_is_spent(self):
        def refused(**more):
            body = {"kind": "cast", "subject": self.sid, "providers": ["one"], **more}
            return self.api.post("/api/look-tests", json=body).status_code
        self.assertEqual(refused(providers=[]), 422)
        self.assertEqual(refused(providers=["gone"]), 422)
        self.assertEqual(refused(subject="SUBJ-9999"), 404)
        self.assertEqual(refused(subject=store.add_subject("NOBODY", "CHARACTER", "", [])["id"]), 422)
        paths.BIBLE.unlink()
        self.assertEqual(refused(), 422)
        self.assertEqual(self.api.get("/api/look-tests").json()["tests"], [])

    def test_render_another_sits_beside_the_first(self):
        t = self.go(providers=["one", "two"])
        self.done()
        self.api.post(f"/api/look-tests/{t['id']}/pictures", json={"provider": "one"})
        t = self.done()[0]
        self.assertEqual([(p["n"], p["provider"]) for p in t["pictures"]], [(1, "one"), (3, "one"), (2, "two")])


class OneFailure(Base):
    def test_it_leaves_the_others_alone_and_only_it_is_tried_again(self):
        self.broke = {"one": generate.GenerationError("OpenAI generation failed: Error code: 503 - x")}
        t = self.go(providers=["one", "two"])
        a, b = self.done()[0]["pictures"]
        self.assertEqual((a["status"], b["status"]), ("failed", "ready"))
        self.assertIn("too busy", a["reason"])
        self.broke = {}
        self.api.post(f"/api/look-tests/{t['id']}/pictures", json={"retry": a["n"]})
        self.assertEqual({p["status"] for p in self.done()[0]["pictures"]}, {"ready"})
        self.assertEqual([s[0] for s in self.sent].count("two"), 1)
        # A picture that is there is never paid for again.
        self.api.post(f"/api/look-tests/{t['id']}/pictures", json={"retry": a["n"]})
        self.done()
        self.assertEqual(len(self.sent), 3)

    def test_the_reason_is_in_plain_words(self):
        why = lambda e: look_tests.why(e)      # noqa: E731
        self.assertEqual(why(generate.OutOfCredits("x")), "Your account is out of credits.")
        self.assertEqual(why(TimeoutError("Request timed out")), "It took too long.")
        self.assertIn("refused", why(RuntimeError("rejected by the safety system")))
        self.assertEqual(why(generate.GenerationError("X generation failed: odd thing")), "odd thing")

    def test_work_lost_in_a_restart_reads_as_failed(self):
        self.go()
        t = look_tests._read(self.done()[0]["id"])
        t["pictures"][0]["status"] = "rendering"
        look_tests._save(t)
        p = self.api.get("/api/look-tests").json()["tests"][0]["pictures"][0]
        self.assertEqual(p["status"], "failed")
        self.assertIn("restarted", p["reason"])

    def test_a_model_that_sees_no_pictures_says_so(self):
        store.link_subject_ref(self.sid, self.picture())
        self.go(providers=["one", "blind"])
        self.assertEqual([p["saw_references"] for p in self.done()[0]["pictures"]], [True, False])


class AnEarlierLook(Base):
    def marked(self):
        return self.api.get("/api/look-tests").json()["tests"][0]["earlier_look"]

    def test_changing_the_look_marks_it_and_changing_it_back_clears_it(self):
        self.go()
        tid = self.done()[0]["id"]
        self.assertFalse(self.marked())
        for field in ("texture", "never", "notes", "medium"):
            was = store.interview_answers()[field]
            self.api.put("/api/wizard/interview", json={field: "something else"})
            self.assertTrue(self.marked(), field)
            self.api.put("/api/wizard/interview", json={field: was})
            self.assertFalse(self.marked(), field)
        key = cinematography.styles()[0]["key"]
        cinematography.save_setting(key)
        self.assertTrue(self.marked())
        r = self.api.post(f"/api/look-tests/{tid}/pictures", json={"provider": "one"})
        self.assertEqual(r.status_code, 422, "it would mix two looks")
        cinematography.save_setting("")
        self.assertFalse(self.marked())

    def test_nothing_else_marks_it(self):
        self.go()
        self.done()
        self.api.put("/api/wizard/interview", json={"tone": "Grim"})
        paths.BIBLE.write_text(paths.BIBLE.read_text(encoding="utf-8") + "\n## Iron Folk\n\nRiveted.\n", encoding="utf-8")
        self.assertFalse(self.marked())
        paths.BIBLE.write_text("# Bible\n\n## Rendering Language\n\nInk.\n", encoding="utf-8")
        self.assertTrue(self.marked())


class WhatIsKept(Base):
    def test_the_name_outlives_the_subject(self):
        self.go()
        self.done()
        store.delete_subject(self.sid)
        t = self.api.get("/api/look-tests").json()["tests"][0]
        self.assertEqual((t["name"], t["there"]), ("Avrel", False))

    def test_a_model_that_is_gone_stays_on_its_picture(self):
        self.go()
        self.done()
        self.on = ["two"]
        p = self.api.get("/api/look-tests").json()["tests"][0]["pictures"][0]
        self.assertEqual((p["label"], p["live"]), ("Model One", False))
        self.assertEqual(self.api.get(p["url"]).status_code, 200)

    def test_delete_takes_the_test_and_its_pictures(self):
        t = self.go()
        self.done()
        self.assertEqual(self.api.delete(f"/api/look-tests/{t['id']}").status_code, 200)
        self.assertEqual(self.api.get("/api/look-tests").json()["tests"], [])
        self.assertFalse((paths.DATA / "look_tests" / t["id"]).exists())
        self.assertEqual(self.api.delete("/api/look-tests/samples").status_code, 404)

    def test_every_usable_model_and_no_other(self):
        self.assertEqual([m["label"] for m in look_tests.models()], ["Model One", "Model Two", "Blind"])
        with mock.patch.object(generate, "image_engine", lambda: "one"):
            self.assertEqual([m["default"] for m in look_tests.models()], [True, False, False])
        with mock.patch.dict(MODELS, {"two": {"model": "2", "label": "Model One (OpenAI)"}}):
            self.assertEqual(look_tests.models()[1]["label"], "Model One (OpenAI)", "two with one name")


class TheOldSamples(Base):
    def test_they_become_one_earlier_test_once(self):
        old = paths.DATA / "samples"
        old.mkdir()
        for p, pair in (("gemini", False), ("openai", True)):
            (old / f"{p}.png").write_bytes(png())
            if pair:
                (old / f"{p}-b.png").write_bytes(png())
            (old / f"{p}.json").write_text(json.dumps({
                "provider": p, "label": p, "subject": "John’s workshop",
                "created_at": "2026-07-30T02:12:07+00:00"}), encoding="utf-8")
        for _ in range(2):
            (t,) = self.api.get("/api/look-tests").json()["tests"]
        self.assertEqual((t["name"], t["earlier_look"], t["there"]), ("John’s workshop", True, False))
        self.assertEqual([p["label"] for p in t["pictures"]], ["Gemini (Nano Banana Pro)", "GPT Image 2", "GPT Image 2"])
        self.assertTrue(all(self.api.get(p["url"]).status_code == 200 for p in t["pictures"]))
        self.assertFalse(old.exists())
        self.assertEqual(self.api.get("/api/wizard/samples").status_code, 404)


class ThePage(Base):
    def test_the_button_says_how_many_are_paid_for(self):
        self.assertIn('n ? `Render ${pzPlural(n, "picture")}`', PD)
        self.assertIn("providers: c.on.map(m => m.id)", PD)

    def test_the_windows_have_addresses(self):
        self.assertIn('"try-cast": tlCastWindow, "try-location": tlPlaceWindow', PD)


del _Base       # its own tests run in test_locations

if __name__ == "__main__":
    unittest.main()
