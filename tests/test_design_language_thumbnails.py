"""Every design-language card gets a thumbnail — rendered by the pipeline.

User, 2026-10-04: thumbnails for every design language before any panel
exists. User, 2026-10-16, replacing the "best guess" half of that: "If
these images in this first pass do not represent the product's rendering
pipeline, they are useless. Redo this flow so that the images generated use
our final pipeline and real art bible."

What these tests hold:
- nothing renders before the real Bible covers the card;
- a thumbnail is the panel pipeline's own compile (compile_panel_prompt
  over a look-development panel), not a prompt of its own;
- a Bible edit is stated, never spent; a legacy guess is redone once;
- a failed render leaves the last good thumbnail standing;
- one language never renders twice at once;
- a thumbnail is never a reference, so it can never ride into a panel.
"""
from __future__ import annotations

import _isolated  # noqa: F401 — throwaway home, no real keys

import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from fastapi.testclient import TestClient  # noqa: E402

from app import bible, generate, language_previews as lp, paths, store  # noqa: E402
import app.main as appmain  # noqa: E402
from test_app_api import _redirect_home, _restore_home  # noqa: E402

PNG = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
       b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f\x00"
       b"\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82")

WORLDS = [
    {"name": "Terran Concord", "description": "Polished imperial stone and brass, "
     "tiered galleries, ceremonial order.", "keywords": ["concord", "imperial"]},
    {"name": "Northern Coast", "description": "Salt-bleached timber and iron, "
     "storm light.", "status": "PROPOSED"},
    {"name": "Nameless", "description": ""},
]

BIBLE = """# Production Bible

## Rendering Language
Production painting, readable form over surface.

## Terran Concord
Mirrored aisles, gold leaf, nine-hundred-seat tiers. Brass and white marble.
"""


class Thumbnails(unittest.TestCase):
    def setUp(self):
        _redirect_home(Path(tempfile.mkdtemp(prefix="sb-langprev-")))
        self.addCleanup(_restore_home)
        paths.ensure_dirs()
        store.save_wizard_analysis({"design_worlds": WORLDS})
        (paths.DATA / "interview.json").write_text(json.dumps(
            {"medium": "Production Painting rendering style"}), encoding="utf-8")
        self.calls = []

        def fake_render(provider, prompt, ref_paths, size, aspect, out, **kw):
            self.calls.append({"provider": provider, "prompt": prompt,
                               "size": size, "aspect": aspect,
                               "quality": kw.get("quality", "")})
            Path(out).write_bytes(PNG)
        p1 = mock.patch.object(generate, "render_to", side_effect=fake_render)
        p2 = mock.patch.object(lp, "engine", return_value="openai")
        self.render_to = p1.start()
        p2.start()
        self.addCleanup(mock.patch.stopall)

    def by_name(self):
        return {l["name"]: l for l in lp.status()["languages"]}

    # -- before the Bible: nothing ------------------------------------------

    def test_before_the_bible_nothing_is_due_or_renderable(self):
        s = self.by_name()
        self.assertFalse(s["Terran Concord"]["due"])
        self.assertEqual(s["Terran Concord"]["next_basis"], "")
        with self.assertRaises(lp.PreviewError):
            lp.render("Terran Concord")
        self.assertEqual(self.calls, [])

    def test_a_name_alone_is_never_rendered(self):
        bible.save_text(BIBLE)
        self.assertFalse(self.by_name()["Nameless"]["due"])
        with self.assertRaises(lp.PreviewError):
            lp.render("Nameless")
        self.assertEqual(self.calls, [])

    # -- once the Bible covers it: the pipeline ------------------------------

    def test_it_is_the_panel_pipelines_own_compile(self):
        bible.save_text(BIBLE)
        self.assertTrue(self.by_name()["Terran Concord"]["due"])
        st = lp.render("Terran Concord")
        self.assertEqual((st["state"], st["basis"], st["due"]), ("current", "bible", False))
        call = self.calls[-1]
        self.assertEqual((call["size"], call["aspect"], call["quality"]), ("1K", "3:2", "medium"))
        p = call["prompt"]
        # compile_panel_prompt's own heads — not a look-alike prompt
        for head in ("PRODUCTION RENDER — SINGLE PANEL", "MODE: LOOK DEVELOPMENT",
                     "NON-NEGOTIABLE SOURCE RULES", "PANEL PURPOSE", "VISUAL STYLE",
                     "FORBIDDEN CONTENT", "FINAL INSTRUCTION"):
            self.assertIn(head, p, head)
        self.assertIn("Mirrored aisles, gold leaf", p, "its own Bible section rides")
        self.assertTrue(lp.image_path(st["slug"]).exists())

    def test_a_legacy_guess_is_redone_once(self):
        bible.save_text(BIBLE)
        lp.render("Terran Concord")
        rec_p = lp._record_path("terran-concord")
        rec = json.loads(rec_p.read_text(encoding="utf-8"))
        rec["basis"] = "guess"
        rec_p.write_text(json.dumps(rec), encoding="utf-8")
        self.assertTrue(self.by_name()["Terran Concord"]["due"])

    def test_a_bible_edit_is_stated_never_spent(self):
        bible.save_text(BIBLE)
        lp.render("Terran Concord")
        n = len(self.calls)
        bible.save_text(BIBLE.replace("gold leaf", "silver leaf"))
        s = self.by_name()["Terran Concord"]
        self.assertEqual(s["state"], "outdated")
        self.assertFalse(s["due"], "editing the Bible must not bill a render by itself")
        self.assertEqual(len(self.calls), n)

    def test_a_language_the_bible_does_not_cover_waits(self):
        bible.save_text(BIBLE)
        s = self.by_name()["Northern Coast"]
        self.assertEqual((s["next_basis"], s["due"]), ("", False))
        with self.assertRaises(lp.PreviewError):
            lp.render("Northern Coast")

    # -- failure, concurrency, isolation ------------------------------------

    def test_a_failed_render_keeps_the_last_good_thumbnail(self):
        bible.save_text(BIBLE)
        lp.render("Terran Concord")
        img = lp.image_path("terran-concord")
        before = img.read_bytes()
        self.render_to.side_effect = generate.GenerationError("engine refused")
        with self.assertRaises(generate.GenerationError):
            lp.render("Terran Concord")
        self.assertEqual(img.read_bytes(), before)
        leftovers = [p for p in img.parent.iterdir() if p.name.startswith(".")]
        self.assertEqual(leftovers, [], "the private temp file is cleaned up")

    def test_one_language_never_renders_twice_at_once(self):
        gate, release = threading.Event(), threading.Event()

        def slow(provider, prompt, refs, size, aspect, out, **kw):
            gate.set()
            release.wait(5)
            Path(out).write_bytes(PNG)
        self.render_to.side_effect = slow
        bible.save_text(BIBLE)
        t = threading.Thread(target=lp.render, args=("Terran Concord",))
        t.start()
        gate.wait(5)
        self.assertTrue(self.by_name()["Terran Concord"]["rendering"])
        self.assertFalse(self.by_name()["Terran Concord"]["due"])
        with self.assertRaises(lp.PreviewError):
            lp.render("Terran Concord")
        release.set()
        t.join(5)

    def test_without_an_image_engine_nothing_renders(self):
        with mock.patch.object(lp, "engine", return_value=""):
            with self.assertRaises(lp.PreviewError):
                lp.render("Terran Concord")
        self.assertEqual(self.calls, [])

    def test_a_thumbnail_is_never_a_reference(self):
        bible.save_text(BIBLE)
        lp.render("Terran Concord")
        self.assertEqual(store.list_references(), [],
                         "a reference could ride into a panel; a thumbnail must not")


class TheRoutes(unittest.TestCase):
    def setUp(self):
        _redirect_home(Path(tempfile.mkdtemp(prefix="sb-langprev-api-")))
        self.addCleanup(_restore_home)
        paths.ensure_dirs()
        store.save_wizard_analysis({"design_worlds": WORLDS[:1]})
        bible.save_text(BIBLE)
        self.client = TestClient(appmain.app)

    def test_status_render_and_image(self):
        def fake(provider, prompt, refs, size, aspect, out, **kw):
            Path(out).write_bytes(PNG)
        with mock.patch.object(generate, "render_to", side_effect=fake), \
                mock.patch.object(lp, "engine", return_value="openai"):
            s = self.client.get("/api/design-languages/previews").json()
            self.assertEqual(s["engine"], "openai")
            self.assertTrue(s["languages"][0]["due"])
            r = self.client.post("/api/design-languages/previews/render",
                                 json={"name": "Terran Concord"})
            self.assertEqual(r.status_code, 200, r.text)
            url = r.json()["url"]
        img = self.client.get(url)
        self.assertEqual(img.status_code, 200)
        self.assertEqual(img.headers["content-type"], "image/png")

    def test_unknown_language_and_traversal_are_404(self):
        r = self.client.post("/api/design-languages/previews/render", json={"name": "Nobody"})
        self.assertEqual(r.status_code, 404)
        for bad in ("..%2Fsettings", ".hidden", "missing"):
            self.assertEqual(self.client.get(
                f"/api/design-languages/previews/{bad}.png").status_code, 404, bad)

    def test_no_engine_is_a_stated_422(self):
        with mock.patch.object(lp, "engine", return_value=""):
            r = self.client.post("/api/design-languages/previews/render",
                                 json={"name": "Terran Concord"})
        self.assertEqual(r.status_code, 422)
        self.assertIn("Connect an image model", r.json()["detail"])


class TheCards(unittest.TestCase):
    JS = (ROOT / "app/static/app.js").read_text(encoding="utf-8")

    def test_one_queue_one_render_at_a_time(self):
        i = self.JS.index("async function runLangPreviewQueue(")
        body = self.JS[i:self.JS.index("async function renderWizard()", i)]
        self.assertIn("if (langPreviews.running || !list?.engine) return;", body)
        self.assertIn("!langPreviews.failed[l.slug]", body,
                      "a failed render is not retried by itself")
        self.assertIn("if (rendered) langPreviews.repaint?.(true);", body,
                      "the closing re-read must not restart an idle queue")

    def test_a_real_panel_wins_over_a_thumbnail(self):
        i = self.JS.index("const pic = shot || prev?.url")
        self.assertGreater(i, 0)

    def test_what_it_spends_is_stated_where_it_spends(self):
        """RULED 2026-10-07 (user): no on-page explanations or instructions. Rule 2: cost
        statements on the page are removed — this line is named in the
        ruling. The thumbnails still render through the one queue."""
        self.assertNotIn('id="wiz-lang-cost"', self.JS)
        self.assertNotIn("SMALL THUMBNAILS ON", self.JS)
        self.assertNotIn("1 PER DESIGN LANGUAGE AND ENVIRONMENT", self.JS)
        self.assertIn("runLangPreviewQueue(", self.JS)

    def test_the_card_says_what_it_was_rendered_from(self):
        self.assertIn('prev.basis === "bible" ? "FROM THE BIBLE" : "BEST GUESS"', self.JS)


class OneDispatch(unittest.TestCase):
    def test_panels_and_thumbnails_share_the_engine_dispatch(self):
        src = (ROOT / "app/generate.py").read_text(encoding="utf-8")
        i = src.index("def generate_panel(")
        self.assertIn("notes = render_to(provider,", src[i:])
        lp_src = (ROOT / "app/language_previews.py").read_text(encoding="utf-8")
        self.assertIn("generate.lookdev_render(provider,", lp_src)
        i = src.index("def lookdev_render(")
        self.assertIn("return render_to(provider, prompt,", src[i:i + 900])


if __name__ == "__main__":
    unittest.main()
