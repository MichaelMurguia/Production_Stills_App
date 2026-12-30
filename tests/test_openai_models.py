"""One OpenAI key offers every image model OpenAI lists for it (rule 32)."""
from __future__ import annotations

import _isolated  # noqa: F401  (first: throwaway home, no shell API keys)

import base64
import io
import os
import types
import unittest
from unittest import mock

from PIL import Image

from app import generate, openai_models, paths

KEY = "sk-test-openai-models"
LISTED = ["gpt-5.6", "gpt-image-2", "gpt-image-2-2026-04-21", "gpt-image-2.6-flare",
          "gpt-image-2.6-sunburst", "gpt-image-1.5", "whisper-1"]


def png():
    out = io.BytesIO()
    Image.new("RGB", (32, 18), (90, 60, 30)).save(out, "PNG")
    return out.getvalue()


class FakeOpenAI:
    """What the app asks of OpenAI, and nothing else."""
    def __init__(self, ids=None, error=None):
        self.ids, self.error, self.asked, self.sent = ids or [], error, 0, []
        self.models = types.SimpleNamespace(list=self.list)
        self.images = types.SimpleNamespace(generate=self.make, edit=self.make)

    def with_options(self, **_):
        return self

    def list(self):
        self.asked += 1
        if self.error:
            raise self.error
        return [types.SimpleNamespace(id=i) for i in self.ids]

    def make(self, **kw):
        self.sent.append(kw)
        return types.SimpleNamespace(data=[types.SimpleNamespace(
            b64_json=base64.b64encode(png()).decode(), revised_prompt="")])


class Base(unittest.TestCase):
    def setUp(self):
        self.settings = {"openai_api_key": KEY}
        for p in (mock.patch.object(generate, "load_settings", lambda: dict(self.settings)),
                  mock.patch.dict(os.environ)):
            p.start()
            self.addCleanup(p.stop)
        os.environ.pop("SCREENBOARD_OFFLINE", None)
        generate._no_answer.clear()
        self.addCleanup(lambda: openai_models._file().unlink(missing_ok=True))

    def openai(self, *ids, error=None):
        fake = FakeOpenAI(list(ids), error)
        p = mock.patch.object(generate, "_openai_client", lambda **_: fake)
        p.start()
        self.addCleanup(p.stop)
        return fake

    def offered(self):
        return [p for p in generate.all_providers() if p.startswith("openai")]


class WhatIsOffered(Base):
    def test_every_image_model_the_key_can_use(self):
        self.openai(*LISTED)
        generate.refresh_openai_models()
        self.assertEqual(self.offered(),
                         ["openai", "openai:gpt-image-2.6-sunburst", "openai:gpt-image-2.6-flare"])
        got = generate.all_providers()
        self.assertEqual(got["openai:gpt-image-2.6-sunburst"]["label"], "GPT Image 2.6 Sunburst (OpenAI)")
        self.assertIn("openai:gpt-image-2.6-flare", generate.capability()["image"]["engines"])

    def test_one_nobody_has_heard_of_appears_by_itself(self):
        self.openai("gpt-image-2", "gpt-image-4-nova")
        generate.refresh_openai_models()
        self.assertIn("openai:gpt-image-4-nova", self.offered())

    def test_before_openai_answers_nothing_changes(self):
        self.assertEqual(self.offered(), ["openai", "openai-chat"])

    def test_the_dead_chatgpt_pipeline_is_not_offered(self):
        """OpenAI shut its image model down on 2026-12-01; every press failed."""
        self.openai(*LISTED)
        generate.refresh_openai_models()
        self.assertNotIn("openai-chat", self.offered())

    def test_another_key_does_not_inherit_the_list(self):
        self.openai(*LISTED)
        generate.refresh_openai_models()
        self.settings["openai_api_key"] = "sk-another"
        self.assertEqual(self.offered(), ["openai", "openai-chat"])

    def test_the_key_is_not_written_down(self):
        openai_models.remember(KEY, LISTED)
        self.assertNotIn(KEY, openai_models._file().read_text(encoding="utf-8"))

    def test_every_shape_and_references_and_edits(self):
        self.openai(*LISTED)
        generate.refresh_openai_models()
        new = "openai:gpt-image-2.6-sunburst"
        self.assertTrue(all(new in a["engines"] for a in generate.aspect_catalog()))
        self.assertTrue(generate.sends_plates(new))
        self.assertTrue(generate.can_edit(new))
        self.assertFalse(generate.can_edit("openai:gpt-image-9"))


class TheDefault(Base):
    def test_a_newer_model_does_not_take_over(self):
        self.openai(*LISTED)
        generate.refresh_openai_models()
        self.assertEqual(generate.preferred_provider(), "openai")
        self.assertEqual(generate.image_engine(), "openai")

    def test_the_users_choice_holds(self):
        self.openai(*LISTED)
        generate.refresh_openai_models()
        self.settings["preferred_provider"] = "openai:gpt-image-2.6-flare"
        self.assertEqual(generate.preferred_provider(), "openai:gpt-image-2.6-flare")

    def test_when_openai_retires_it_the_choice_stays_and_says_so(self):
        """GPT Image 2 goes on 2027-02-10. Nothing takes its place by itself
        (rule 46); a studio that never chose starts with the newest one."""
        self.openai("gpt-image-2.5-sunburst", "gpt-image-2.6-flare", "gpt-image-2.6-sunburst")
        generate.refresh_openai_models()
        self.assertEqual(generate.preferred_provider(), "openai:gpt-image-2.6-sunburst")
        self.settings["preferred_provider"] = "openai"
        self.assertEqual((generate.preferred_provider(), generate.image_engine()), ("openai", ""))
        cap = generate.capability()
        self.assertEqual(cap["image"]["why"], "GPT Image 2 is no longer offered")
        self.assertIn("openai", cap["narrative"]["engines"], "the key still writes")
        self.assertNotIn("openai", cap["image"]["engines"])


class Asking(Base):
    def test_once_until_it_is_old(self):
        fake = self.openai(*LISTED)
        generate.refresh_openai_models()
        generate.refresh_openai_models()
        self.assertEqual(fake.asked, 1)

    def test_no_answer_changes_nothing_and_is_not_asked_again_at_once(self):
        fake = self.openai(error=OSError("no network"))
        generate.refresh_openai_models()
        generate.refresh_openai_models()
        self.assertEqual((fake.asked, self.offered()), (1, ["openai", "openai-chat"]))

    def test_never_without_a_key(self):
        fake = self.openai(*LISTED)
        self.settings.clear()
        generate.refresh_openai_models()
        self.assertEqual(fake.asked, 0)

    def test_testing_a_key_not_saved_keeps_nothing(self):
        self.openai(*LISTED)
        self.assertTrue(generate.test_connection("openai", "sk-typed")["ok"])
        self.assertFalse(openai_models._file().exists())
        generate.test_connection("openai")
        self.assertIn("openai:gpt-image-2.6-sunburst", self.offered())


class WhatIsSent(Base):
    def test_a_render_goes_to_the_model_that_was_chosen(self):
        fake = self.openai(*LISTED)
        generate.refresh_openai_models()
        out = paths.HOME / "sent.png"
        self.addCleanup(lambda: out.unlink(missing_ok=True))
        for provider in ("openai", "openai:gpt-image-2.6-sunburst"):
            generate.render_to(provider, "A jet.", [], "2K", "2.39:1", out)
        generate.render_to("openai:gpt-image-2.6-flare", "A jet.", [out], "4K", "16:9", out)
        self.assertEqual([(s["model"], s["quality"]) for s in fake.sent],
                         [("gpt-image-2", "high"), ("gpt-image-2.6-sunburst", "high"),
                          ("gpt-image-2.6-flare", "high")])
        self.assertIn("image", fake.sent[-1], "its references go with it")
        self.assertEqual(fake.sent[-1]["size"], "3840x2160")


from test_panels_page import Panels  # noqa: E402


class EditingWithIt(Panels):
    def test_an_edit_and_a_full_size_version(self):
        s = generate.load_settings()
        generate.save_settings({**s, "openai_api_key": KEY})
        self.addCleanup(generate.save_settings, s)
        openai_models.remember(KEY, LISTED)
        self.addCleanup(lambda: openai_models._file().unlink(missing_ok=True))
        fake, take = FakeOpenAI(), self.generate()["candidate_id"]
        new = "openai:gpt-image-2.6-sunburst"
        mask = io.BytesIO()
        Image.new("RGBA", (32, 18), (0, 0, 0, 0)).save(mask, "PNG")
        with mock.patch.object(generate, "_openai_client", lambda **_: fake):
            a = generate.repair_region("HANGAR", take, mask.getvalue(), "a red stripe", provider=new)
            b = generate.rerender_full("HANGAR", take, "2K", provider=new)
            with self.assertRaises(generate.GenerationError):
                generate.rerender_full("HANGAR", take, "2K", provider="openai-chat")
        self.assertEqual({x["model"] for x in fake.sent}, {"gpt-image-2.6-sunburst"})
        for rec in (a, b):
            self.assertEqual((rec["provider"], rec["model"]), (new, "gpt-image-2.6-sunburst"))


del Panels      # its own file runs it


class Names(unittest.TestCase):
    def test_said_the_way_openai_says_them(self):
        for model, says in (("gpt-image-2.6-sunburst", "GPT Image 2.6 Sunburst"),
                            ("gpt-image-3", "GPT Image 3")):
            self.assertEqual(openai_models.label(model), says)

    def test_a_dated_copy_shows_only_when_it_is_the_only_one(self):
        openai_models.remember(KEY, ["gpt-image-3-2027-01-05"])
        self.addCleanup(lambda: openai_models._file().unlink(missing_ok=True))
        self.assertEqual(openai_models.usable(KEY), ["gpt-image-3-2027-01-05"])


if __name__ == "__main__":
    unittest.main()
