"""One question per anchor (user 2026-08-16: "we now have duplicative
entries and we should consolidate").

The look interview and the style anchors were the same four questions
asked in two media. `Medium & finish` and Board Rendering's SETS line were
the same three words; `Palette & light` was one box answering two
different anchors. The fix is not a third list — it is folding the words
INTO the anchor card they duplicate, so each anchor has a picture half and
a words half, and the interview keeps only what no anchor can hold: the
touchstones, the never-list, and notes."""
from __future__ import annotations

import _isolated  # noqa: F401 — throwaway home, no real keys

import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

JS = (ROOT / "app/static/app.js").read_text(encoding="utf-8")
CSS = (ROOT / "app/static/styles.css").read_text(encoding="utf-8")
HTML = (ROOT / "app/static/index.html").read_text(encoding="utf-8")
WIZ = (ROOT / "app/wizard.py").read_text(encoding="utf-8")
MAIN = (ROOT / "app/main.py").read_text(encoding="utf-8")

ANCHORS = {
    "WORLD_TEXTURE": "wiz-texture",
    "COLOR_PALETTE": "wiz-palette",
    "CINEMATOGRAPHY_STYLE": "wiz-light",
    "BOARD_RENDERING_STYLE": "wiz-medium",
}


def block(sel: str) -> str:
    bodies = re.findall(re.escape(sel) + r"\s*{([^}]*)}", CSS)
    assert bodies, f"missing rule: {sel}"
    return chr(10).join(bodies)


def card(role: str) -> str:
    i = HTML.index(f'<div class="wiz-col" data-role="{role}">')
    return HTML[i:HTML.index('<div class="wiz-col"', i + 10)
                if f'<div class="wiz-col"' in HTML[i + 10:] else len(HTML)]


class TheValueStillReachesTheBible(unittest.TestCase):
    def test_the_server_persists_one_key_per_anchor(self):
        # One list since 2026-10-16, in store.py; main.py points at it.
        self.assertIn("_INTERVIEW_FIELDS = store.INTERVIEW_FIELDS", MAIN)
        STORE = (Path(__file__).resolve().parents[1] / "app/store.py").read_text(encoding="utf-8")
        i = STORE.index("INTERVIEW_FIELDS = (")
        seg = STORE[i:i + 200]
        for k in ("texture", "palette", "light", "medium", "never", "notes"):
            self.assertIn(f'"{k}"', seg)
        self.assertNotIn('"touchstones"', seg, "retired, and folded forward")

    def test_the_retired_answer_is_migrated_not_dropped(self):
        self.assertIn("def _fold_touchstones", MAIN)
        self.assertIn("_fold_touchstones_everywhere()", MAIN,
                      "a migration runs at boot; it is not offered")

    def test_the_two_new_answers_are_not_dropped_on_the_floor(self):
        """A key the drafting prompt never reads is a field that does
        nothing — which is worse than the duplication it replaced."""
        for probe in ("answers.get('texture')", "answers.get('light')",
                      "answers.get('palette')", "answers.get('medium')"):
            self.assertIn(probe, WIZ, probe)

    def test_each_answer_is_fenced_to_its_own_anchor(self):
        i = WIZ.index("WORLD_TEXTURE in words")
        seg = WIZ[i:i + 1400]
        self.assertIn("WORDS half of the anchor it names", seg)
        self.assertIn("feeds only its anchor's sections", seg)
        self.assertIn("the director's words win", seg,
                      "words and photos describe one thing; ties go to the "
                      "person who typed")


class OnePickerServesEveryKnownVocabulary(unittest.TestCase):

    def test_every_catalogue_states_what_it_is_not_and_shows_it(self):
        """Asserted against the DOCUMENTS now (2026-08-22). These two were
        arrays in app.js carrying a one-line desc and a ~60-character
        directive; they are libraries in docs/ with the depth
        cinematography has had since 2026-08-16. The properties this test
        has always checked are unchanged — a fence, a directive, real
        content — only where they are read from."""
        from app import style_docs
        for lib, least in (("rendering", 9), ("texture", 5),
                           ("cinematography", 8)):
            st = style_docs.styles(lib)
            self.assertGreaterEqual(len(st), least, f"{lib} is thin")
            for x in st:
                self.assertTrue(x["avoid"], f"{lib}/{x['name']} states no fence")
                self.assertTrue(x["value"], f"{lib}/{x['name']} writes no directive")
                self.assertGreater(len(x["prompt"]), 200,
                                   f"{lib}/{x['name']} has no in-depth prompt")

    def test_the_plates_survived_the_move_to_documents(self):
        """A plate is drawn artwork keyed by style name, so it cannot live
        in markdown — it stays in the client and is looked up. Every style
        that had one must still find one."""
        from app import style_docs
        i = JS.index("const STYLE_PLATES = ")
        plates = JS[i:JS.index(";", i)]
        for lib in ("rendering", "texture"):
            for x in style_docs.styles(lib):
                self.assertIn('"' + x["name"] + '"', plates,
                              f"{x['name']} lost its plate")


    def test_selection_is_ink_not_amber(self):
        """§1.3 — a chosen style is STATE; amber stays with the one
        primary action."""
        b = re.search(r"\.rs-card\.on \{([^}]*)\}", CSS)
        self.assertTrue(b)
        self.assertIn("var(--ink)", b.group(1))
        self.assertNotIn("accent", b.group(1))

    def test_the_trigger_reads_as_a_field_not_a_verb(self):
        b = re.search(r"\.pick-btn \{([^}]*)\}", CSS)
        self.assertTrue(b)
        self.assertIn("text-align: left", b.group(1))
        self.assertIn("var(--sans)", b.group(1),
                      "a style NAME is hierarchy, not machine data")


class TheCardIsItsButton(unittest.TestCase):
    """User 2026-08-16: "Only have the button on the main page. Click it
    and you get the words with an associated example image of the style.
    In that panel will be Add your own and a plus button for adding an
    image and text." """


    def test_what_is_hidden_stays_in_the_dom(self):
        """It is hidden, not deleted — the panel borrows these nodes with
        their bindings intact rather than re-creating and re-binding."""
        b = re.search(r"\.wiz-offpage \{([^}]*)\}", CSS)
        self.assertTrue(b and "display: none" in b.group(1))
        self.assertIn(".rs-extra > .wiz-offpage", CSS)


    def test_the_picture_leads_at_both_scales(self):
        j = JS.index("function styleCard(st,")
        body = JS[j:JS.index(chr(10) + "}" + chr(10), j)]
        i_pic = body.index("${picture}")
        self.assertLess(i_pic, body.index("rs-name"))
        self.assertLess(body.index("rs-name"), body.index("rs-desc"))

    def test_a_plate_is_a_diagram_and_says_so(self):
        """We cannot ship stock imagery and a generated sample would be
        one engine's opinion of the style rather than the style."""
        self.assertIn("These are DIAGRAMS, not photographs", JS)
        i = JS.index("const PLATE = {")
        seg = JS[i:JS.index(chr(10) + "};", i)]
        self.assertNotIn("Gradient", seg)
        self.assertNotIn("gradient", seg, "canon forbids gradients")
        self.assertGreaterEqual(seg.count("light"), 7)
        self.assertGreaterEqual(seg.count("mark"), 9)


class TheProductionsOwnStyleIsCaptured(unittest.TestCase):
    """User 2026-08-16: "with my existing rendering style, is it still
    authoritative? We should capture my style and make it the Production
    Painting style." A production that has been rendering for weeks
    already HAS a rendering style, and it is not a phrase we wrote."""

    def test_the_authority_is_the_saved_bible_not_a_hardcoded_phrase(self):
        BIB = (ROOT / "app/bible.py").read_text(encoding="utf-8")
        self.assertIn("def house_style", BIB)
        i = BIB.index("def house_style")
        seg = BIB[i:]
        self.assertIn('sections.get("Rendering Language"', seg)
        self.assertIn('"Required"', seg,
                      "the Avoid list is not how the panels are drawn")

    def test_the_plate_is_a_panel_the_production_actually_made(self):
        BIB = (ROOT / "app/bible.py").read_text(encoding="utf-8")
        # bounded by the function, not a character count — this window has
        # walked off its assertion once already as house_style() grew
        i = BIB.index("def house_style")
        seg = BIB[i:]
        self.assertIn('c.get("status") == "APPROVED"', seg)
        self.assertIn("size=thumb", seg, "a card is not a full 4K render")


    def test_a_card_can_carry_a_real_image_over_its_diagram(self):
        i = JS.index("function stylePlate(")
        seg = JS[i:JS.index(chr(10) + "}" + chr(10), i)]
        self.assertIn("shot || (file ?", seg,
                      "a captured plate outranks the manifest")
        self.assertIn("rs-shot", seg)

    def test_feeding_the_bible_back_is_deliberate(self):
        BIB = (ROOT / "app/bible.py").read_text(encoding="utf-8")
        i = BIB.index("def house_style")
        self.assertIn("instead of drifting off it", BIB[i:])


class TheChoiceIsVisibleWithoutReopening(unittest.TestCase):
    """User 2026-08-16: "once a Rendering style or Cinematography style is
    selected — show the card on the main tab in the correct area (under
    the selection button)." A choice you cannot see is a choice you reopen
    the panel to check."""

    def test_the_picture_sits_above_the_words(self):
        """User 2026-08-16: "This needs to have picture on top and text
        underneath" — the same reading order as the catalogue card it is
        a copy of."""
        b = re.search(r"\.rs-chosen \{([^}]*)\}", CSS)
        self.assertTrue(b)
        self.assertIn("flex-direction: column", b.group(1))
        f = re.search(r"\.rs-chosen \.rs-frame \{([^}]*)\}", CSS)
        self.assertIn("width: 100%", f.group(1), "the plate is not a stamp")

    def chosen(self):
        # bindPicker's sync(), not the first sync() in the file
        b = JS.index("const bindPicker =")
        i = JS.index("const sync = () => {", b)
        return JS[i:JS.index(chr(10) + "    };", i)]


    def test_its_prose_speaks_archivo_inside_a_courier_label(self):
        """It sits inside the anchor's label, whose voice is Courier caps
        for a FIELD NAME. A style description is prose (§1.1)."""
        b = re.search(r"\.rs-chosen \{([^}]*)\}", CSS)
        self.assertTrue(b)
        self.assertIn("var(--sans)", b.group(1))
        self.assertIn("text-transform: none", b.group(1))
        c = re.search(r"\.rs-src \{([^}]*)\}", CSS)
        self.assertIn("var(--mono)", c.group(1), "the provenance stays machine")


class TheCapturedCardShowsTheStyle(unittest.TestCase):
    """User-caught 2026-08-16: "the production painting card does not
    contain the description of the rendering style. It needs to." The
    bible's own words ARE the description; where they came from is a
    footnote, not the copy."""

    def test_the_description_is_the_bibles_text(self):
        i = JS.index("async function adoptHouseStyle")
        seg = JS[i:i + 1200]
        self.assertIn('card.desc = (h.lines || []).join(" · ") || h.words', seg)
        self.assertNotIn("Captured from this production", seg,
                         "that sentence described the capture, not the style")

    def test_the_provenance_leads_and_is_separated(self):
        """B6 (RULE_PASS 2026-08-16): a generated entry and an authored one
        must not look identical. Provenance is the FIRST line with a
        hairline under it — position alone does not disclose."""
        i = JS.index("async function adoptHouseStyle")
        seg = JS[i:i + 1200]
        self.assertIn("FROM THIS PRODUCTION", seg)
        self.assertIn("card.source", seg)
        j = JS.index("function styleCard(st,")
        body = JS[j:JS.index(chr(10) + "}" + chr(10), j)]
        k = body.index("st.source ?")
        self.assertLess(k, body.index("rs-name"), "first, not buried")
        self.assertIn("rs-seam", body, "and a hairline after it")

    def test_a_prose_bible_is_still_read(self):
        """An earlier pass took bullets only and returned nothing at all
        for a bible written as paragraphs."""
        BIB = (ROOT / "app/bible.py").read_text(encoding="utf-8")
        i = BIB.index("def house_style")
        seg = BIB[i:]
        self.assertIn("if not required.strip():", seg)
        self.assertIn('for cut in ("### Avoid", "Avoid")', seg,
                      "and the Avoid list still never gets in")


class TheAnswerIsStillRecognisedTomorrow(unittest.TestCase):
    """User-caught 2026-08-16: a saved house-style answer came back as
    "In your own words" with an empty plate. Its value is re-derived from
    the bible on every open, so a bible that gained a line stopped
    matching what the field held — and the card lost its own answer."""


    def test_the_capture_never_cuts_a_word_in_half(self):
        """The user saw a directive end "Board layo"."""
        BIB = (ROOT / "app/bible.py").read_text(encoding="utf-8")
        i = BIB.index("def house_style")
        seg = BIB[i:]
        self.assertNotIn('joined[:400]', seg)
        self.assertIn("Cap on a boundary, never mid-word", seg)
        self.assertIn("for ln in lines:", seg)


class TheGrammarsComeFromTheDocument(unittest.TestCase):
    """User 2026-08-16: "Find CINEMATOGRAPHY_STYLES.md in docs. We should
    replace our cinematography styles with this." Read, not copied — the
    document is the source of truth the user maintains, so editing it
    updates the picker and there is never a second list to keep in step."""

    def setUp(self):
        sys.path.insert(0, str(ROOT))
        from app import cinematography
        self.cine = cinematography

    def test_all_eight_parse_with_every_field_the_card_shows(self):
        got = self.cine.styles()
        self.assertEqual(len(got), 8)
        for st in got:
            for f in ("name", "subtitle", "question", "description",
                      "principle", "prompt", "value"):
                self.assertTrue(st[f].strip(), f"{st['name']} has no {f}")
            self.assertEqual(len(st["films"]), 5,
                             f"{st['name']}: the section rule is not a film")
            self.assertTrue(st["avoid"], f"{st['name']} states no fence")

    def test_the_directive_carries_mechanics_not_film_titles(self):
        """The document's own Usage Note: reference films stay human-facing
        context; generation relies on mechanics and operating principle."""
        for st in self.cine.styles():
            for film in st["films"]:
                self.assertNotIn(film, st["value"], st["name"])
            self.assertIn(st["principle"].rstrip(".")[:40], st["value"])

    def test_nothing_is_hardcoded_in_the_front_end(self):
        self.assertIn("const CINEMA_STYLES = [];", JS)
        self.assertIn("async function loadStyleLibrary", JS)
        self.assertIn("loadCinemaStyles = () => loadStyleLibrary", JS)
        self.assertIn("/api/styles/${library}", JS)
        self.assertIn('loadStyleLibrary("cinematography", CINEMA_STYLES)', JS)
        for gone in ("Hard & Directional", "Overcast Flat", "Practical-Lit"):
            self.assertNotIn(gone, JS, f"{gone} outlived the replacement")

    def test_the_card_shows_what_the_user_asked_for(self):
        """B4 cut it from seven roles to four; the key question and the
        operating principle moved behind `Read the grammar`, and the card
        keeps the picture, the name, the words and the films."""
        i = JS.index("function styleCard(st,")
        seg = JS[i:JS.index(chr(10) + "}" + chr(10), i)]
        for probe in ("rs-frames", "rs-name", "rs-desc", "rs-films",
                      "rs-prompt-link"):
            self.assertIn(probe, seg, f"the card is missing {probe}")
        r = JS.index("function openGrammarReader(st) {")
        rd = JS[r:JS.index(chr(10) + "}" + chr(10), r)]
        for probe in ("rs-sub", "rs-q", "rs-principle"):
            self.assertIn(probe, rd, f"the reading view is missing {probe}")


    def test_the_subtitle_is_a_label_not_a_signal(self):
        """Eight amber subtitles on one surface is eight of nothing."""
        b = re.search(r"\.rs-sub \{([^}]*)\}", CSS)
        self.assertTrue(b)
        self.assertNotIn("--accent", b.group(1))

    def test_the_endpoint_serves_it(self):
        self.assertIn('@app.get("/api/styles/{library}")', MAIN)


class TheFramesAreReal(unittest.TestCase):
    """User 2026-08-16: "Add the thumbnails in the /docs folder to the
    adventure cine style." Masters live in docs/Cinematography/; the app
    serves web-sized derivatives listed in the plate manifest."""

    def test_the_manifest_names_three_frames_for_classical_adventure(self):
        mf = json.loads((ROOT / "app/static/style-plates/index.json")
                        .read_text(encoding="utf-8"))
        got = mf.get("cine-classical-adventure")
        self.assertIsInstance(got, list, "three frames, not one plate")
        self.assertEqual(len(got), 3)
        for f in got:
            p = ROOT / "app/static/style-plates" / f
            self.assertTrue(p.exists(), f)
            self.assertLess(p.stat().st_size, 250_000,
                            f"{f} is a master, not a web derivative")
            self.assertTrue(f.endswith(".webp"), f"{f} is not WebP")

    def test_the_key_matches_what_the_document_slugs_to(self):
        from app import cinematography
        keys = {s["key"] for s in cinematography.styles()}
        mf = json.loads((ROOT / "app/static/style-plates/index.json")
                        .read_text(encoding="utf-8"))
        for k in mf:
            if k.startswith("cine-"):
                self.assertIn(k, keys, f"{k} matches no grammar in the doc")

    def test_a_style_with_no_frames_states_it_and_shows_no_cells(self):
        i = JS.index("function styleCard(st,")
        seg = JS[i:JS.index(chr(10) + "}" + chr(10), i)]
        self.assertIn("REFERENCE FRAMES — NOT YET IN THE LIBRARY", seg)
        self.assertNotIn("rs-cell-empty", seg)


class ACardHoldsButtonsSoItIsNotOne(unittest.TestCase):
    """Caught 2026-08-16 the moment real frames landed: the card was a
    <button> containing the prompt link's <button>, which is invalid — the
    parser hoists the inner one OUT and the card comes apart on screen.
    The frames made it visible; it was wrong from the day the rich card
    shipped."""


    def test_its_own_buttons_are_still_buttons(self):
        i = JS.index("function styleCard(st,")
        seg = JS[i:JS.index(chr(10) + "}" + chr(10), i)]
        self.assertIn('<button type="button" class="text-act rs-prompt-link"', seg)

    def test_a_div_gets_back_what_a_button_gave_for_free(self):
        b = re.search(r"\.rs-card \{([^}]*)\}", CSS)
        self.assertIn("font: inherit", b.group(1))
        self.assertIn(".rs-card:focus-visible", CSS)


class NoMastersInTheRepo(unittest.TestCase):
    """User 2026-08-16: "Nah webp these. make them small." Three 2.5 MB
    PNGs cost 8 MB for pictures nothing displays above 1280px — and they
    ship inside the release zip."""

    # The rule is about IMAGE masters, which is what cost 8 MB. The folder
    # also holds the camera-recipe documents now (2026-08-25) — prose that
    # belongs in the repo and is read live by the app.
    _IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff",
                       ".bmp", ".gif", ".psd"}

    def test_the_reference_folder_holds_no_masters(self):
        d = ROOT / "docs" / "Cinematography"
        if not d.exists():
            return
        for f in d.iterdir():
            if f.is_file() and f.suffix.lower() in self._IMAGE_SUFFIXES:
                self.assertEqual(f.suffix.lower(), ".webp", f.name)
                self.assertLess(f.stat().st_size, 250_000, f.name)

    def test_a_document_there_is_not_treated_as_a_master(self):
        """The camera recipes live beside the plates. A rule written about
        2.5 MB PNGs must not start refusing prose."""
        d = ROOT / "docs" / "Cinematography"
        if not d.exists():
            self.skipTest("no cinematography folder")
        docs = [f for f in d.iterdir()
                if f.is_file() and f.suffix.lower() == ".md"]
        self.assertTrue(docs, "the recipe documents belong here")

    def test_the_recipe_states_the_size(self):
        r = (ROOT / "app/static/style-plates/README.md").read_text(encoding="utf-8")
        self.assertIn("1280px on the long edge", r)
        self.assertIn("Masters do not belong in the repo", r)


class TheStripReadsOnThePage(unittest.TestCase):
    """User 2026-08-16: "In the main Production Design page, under
    Cinematography, it should show a 3 panel strip." A grammar has three
    reference frames; one plate cannot stand for three."""

    def chosen(self):
        # bindPicker's sync(), not the first sync() in the file
        b = JS.index("const bindPicker =")
        i = JS.index("const sync = () => {", b)
        return JS[i:JS.index(chr(10) + "    };", i)]

    def test_a_grammar_never_pads_to_three(self):
        """B3 REFUSED the dashed cells. Canon forbids reserving the shape
        of the missing thing; the one exception earns it by stating the
        blocker, and a dashed cell states nothing."""
        j = JS.index("function styleCard(st,")
        body = JS[j:JS.index(chr(10) + "}" + chr(10), j)]
        self.assertNotIn("rs-cell-empty", body)
        self.assertNotIn("length: 3", body, "no padding")
        self.assertIn("shots.length", body, "only the frames that exist")
        self.assertIn("REFERENCE FRAMES — NOT YET IN THE LIBRARY", body)
        self.assertNotIn("rs-cell-empty", CSS)


    def test_the_strip_is_three_across(self):
        b = re.search(r"\.rs-chosen \.rs-frames \{([^}]*)\}", CSS)
        self.assertTrue(b)
        self.assertIn("repeat(3, 1fr)", b.group(1))


class TheLightboxIsTheTopmostSurface(unittest.TestCase):
    """User-caught 2026-08-16: "when you click the thumbs to full sized
    shows behind the modal". The lightbox was z-index 100 and every modal
    is 400 — it had ALWAYS opened behind them; the reference viewer has
    the same bug, and real frames were just the first time anyone looked."""

    def test_it_outranks_a_modal(self):
        lb = re.search(r"\.lightbox \{([^}]*)\}", CSS).group(1)
        sc = re.search(r"\.modal-scrim \{([^}]*)\}", CSS, re.S).group(1)
        z = lambda b: int(re.search(r"z-index:\s*(\d+)", b).group(1))
        self.assertGreater(z(lb), z(sc))

    def test_the_cropper_does_too(self):
        cr = re.search(r"\.cropper \{([^}]*)\}", CSS).group(1)
        sc = re.search(r"\.modal-scrim \{([^}]*)\}", CSS, re.S).group(1)
        z = lambda b: int(re.search(r"z-index:\s*(\d+)", b).group(1))
        self.assertGreater(z(cr), z(sc))

    def test_the_order_is_written_down(self):
        self.assertIn("STACKING ORDER, stated once so it stops drifting", CSS)


class TheLabelsAnswerWhatTheyDoToARender(unittest.TestCase):
    """User 2026-08-16: "'Each becomes a bible section' — who cares.
    Rather: what does it affect in panel generation?" Both labels named
    their filing destination instead of their effect."""

    def test_the_old_filing_labels_are_gone(self):
        self.assertNotIn("EACH BECOMES A BIBLE SECTION", JS)
        self.assertNotIn("THE VISUAL RULES A PLACE INHERITS", JS)


class TheLocalLoopExists(unittest.TestCase):
    """User 2026-08-16: "we should iterate locally for a bunch of these
    polish items so its fast"."""

    def test_nothing_in_it_can_delete_the_users_work(self):
        """The Beltminers in .devhome is the master copy (2026-12-30), and
        --fresh used to delete that whole folder."""
        src = (ROOT / "scripts" / "dev.py").read_text(encoding="utf-8")
        for gone in ("rmtree", '"--fresh"', "unlink("):
            self.assertNotIn(gone, src)

    def test_the_script_is_there_and_guards_the_obvious_ways_to_lose_time(self):
        p = ROOT / "scripts" / "dev.py"
        self.assertTrue(p.exists())
        src = p.read_text(encoding="utf-8")
        self.assertIn('HOME = ROOT / ".devhome"', src)
        self.assertIn("def port_is_taken", src)
        self.assertIn("def free_port", src)
        self.assertIn("def find_install", src)
        self.assertIn("webbrowser.open(url)", src)
        self.assertIn("def newest_download", src)
        self.assertIn("from app import backup", src)
        self.assertIn("backup.restore_backup", src,
                      "the app's own validated restore, not a bare "
                      "extractall — traversal guard, real project name, "
                      "no slug collision, staged rename")
        self.assertIn("sys.path.insert(0, str(ROOT))", src,
                      "scripts/ cannot import app without it")
        self.assertIn("def clone_install", src)
        for k in ("OPENAI_API_KEY", "GEMINI_API_KEY"):
            self.assertIn(k, src)


    def test_no_arguments_is_the_whole_interface(self):
        """User 2026-08-16: "make the local loop EASY — batch file and we
        are in local mode." Finding an install, choosing a port and
        opening a browser are the program's job, not the user's."""
        src = (ROOT / "scripts" / "dev.py").read_text(encoding="utf-8")
        i = src.index("def main() -> int:")
        seg = src[i:]
        self.assertIn("if not a.from_install and not a.restore", seg,
                      "a bare run still finds real content")
        self.assertIn("free_port(a.port)", seg,
                      "a busy port moves aside instead of refusing")
        bat = (ROOT / "dev.bat").read_text(encoding="utf-8")
        self.assertIn(r".\dev.bat", bat,
                      "PowerShell needs the prefix, and the file that "
                      "documents itself should say so")
        self.assertIn('cd /d "%~dp0"', bat, "double-clickable from anywhere")

    def test_a_second_launch_opens_the_running_server_instead_of_a_new_one(self):
        """User 2026-11-24: "I don't need to start multiple dev servers."
        free_port used to walk to 8081 … 8084, leaving one server per
        launch. A running Screenboard on the port is reused."""
        import importlib.util
        import threading
        from http.server import BaseHTTPRequestHandler, HTTPServer

        spec = importlib.util.spec_from_file_location(
            "devscript", ROOT / "scripts" / "dev.py")
        dev = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(dev)

        class Ours(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"ok":true,"version":"dev"}')

            def log_message(self, *a):
                pass

        srv = HTTPServer(("127.0.0.1", 0), Ours)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            self.assertTrue(dev.running_screenboard(srv.server_port))
        finally:
            srv.shutdown()
            srv.server_close()
        self.assertFalse(dev.running_screenboard(srv.server_port),
                         "a closed port is not a running server")

        src = (ROOT / "scripts" / "dev.py").read_text(encoding="utf-8")
        seg = src[src.index("def main() -> int:"):]
        self.assertLess(seg.index("if running_screenboard(a.port):"),
                        seg.index("free_port(a.port)"),
                        "reuse is checked before a new port is chosen")

    def test_the_dev_home_never_enters_git(self):
        ig = (ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn(".devhome/", ig)

    def test_it_does_not_ship(self):
        rel = (ROOT / "scripts" / "stage_release.py").read_text(encoding="utf-8")
        i = rel.index("INCLUDE = [")
        self.assertNotIn("scripts", rel[i:rel.index("]", i)])


class TheModeIsOnDiskNotInMemory(unittest.TestCase):
    """User 2026-08-16: "understand the diff mode between local and online
    iteration — also collect changes and push when stated". Context gets
    compacted; a file does not."""

    SKILL = ROOT / ".claude/skills/iterate/SKILL.md"

    def test_the_skill_exists_and_is_invocable(self):
        self.assertTrue(self.SKILL.exists())
        head = self.SKILL.read_text(encoding="utf-8")[:400]
        self.assertIn("name: iterate", head)
        self.assertIn("description:", head)

    def test_absent_state_means_online(self):
        """A fresh clone, a cron run or another agent must behave exactly
        as before this skill existed."""
        src = self.SKILL.read_text(encoding="utf-8")
        self.assertIn("Absent file ⇒ **online**", src)

    def test_the_two_things_that_never_bend_are_named(self):
        src = self.SKILL.read_text(encoding="utf-8")
        self.assertIn("Tests stay green every commit", src)
        self.assertIn("logs its row", src)
        self.assertIn("batching is about deploys", src.lower())

    def test_the_ship_chain_keeps_its_order(self):
        """stage_release archives HEAD — running it before the commit
        ships stale content, which has happened twice."""
        src = self.SKILL.read_text(encoding="utf-8")
        i = src.index("## `/iterate ship`")
        seg = src[i:src.index("## `/iterate online`")]
        for step in ("Both suites green", "Bump VERSION", "Commit the bump",
                     "stage_release.py", "Commit the zips", "Poll"):
            self.assertIn(step, seg)
        self.assertLess(seg.index("Commit the bump"), seg.index("stage_release.py"))
        self.assertIn("A push is not a deploy", seg)

    def test_what_must_ship_anyway_is_listed(self):
        src = self.SKILL.read_text(encoding="utf-8")
        for must in ("live tenant", "boot migration", "storefront",
                     "security fix"):
            self.assertIn(must, src)

    def test_the_state_file_never_enters_git(self):
        ig = (ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn(".claude/iteration.json", ig)

    def test_claude_md_points_at_it(self):
        md = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn(".claude/iteration.json", md)
        self.assertIn("Read it before any change to code", md)


class TheKeyModalSaysWhatItIsDoing(unittest.TestCase):
    """User-caught 2026-08-16: "the test and save process on the settings
    page in the small modal is not good. You click the button, long
    delay, no feedback." It made two network calls — a save, then a LIVE
    provider test — and changed nothing on screen for either, while
    staying clickable so a second press fired the pair again."""

    def body(self):
        i = JS.index("function authModal(key)")
        return JS[i:JS.index(chr(10) + "}" + chr(10), i)]

    def test_the_button_states_which_half_is_running(self):
        b = self.body()
        self.assertIn('setBusy(true, "Saving…")', b)
        self.assertIn('setBusy(true, "Testing…", testBtn)', b)
        self.assertIn("ok.disabled = on", b, "and cannot be pressed twice")

    def test_the_busy_label_lands_on_the_button_doing_the_work(self):
        """Found in use 2026-08-20: a Test relabelled SAVE to `Testing…`,
        which is the wrong button entirely."""
        b = self.body()
        self.assertIn("const setBusy = (on, label, which = null)", b)
        self.assertIn("const btn = which || ok", b)

    def test_the_modal_does_not_change_shape_while_it_tests(self):
        """User 2026-08-20: the progress element is right; the modal
        growing under it is not. The box is laid out whether it has
        something to say or not."""
        css = (ROOT / "app/static/styles.css").read_text(encoding="utf-8")
        self.assertIn(".auth-modal .busy.busy-inline:empty { display: flex; }", css)
        self.assertIn(".auth-modal .busy.busy-inline { min-height:", css)

    def test_the_slow_half_says_it_is_a_live_call(self):
        b = self.body()
        self.assertIn("live", b)
        self.assertIn("few seconds", b)

    def test_elapsed_seconds_separate_slow_from_hung(self):
        """A3 ruled the threshold: elapsed appears only AFTER three
        seconds — before that it is noise, and its whole job is telling a
        slow call from a hung one."""
        b = self.body()
        self.assertIn('$(".elapsed", stateEl)', b)
        self.assertIn("Date.now() - t0", b)
        self.assertIn('secs >= 3 ? `${secs}s` : ""', b)

    def test_cancel_stays_live_so_the_modal_cannot_lock(self):
        """Disabling it was worse than the silence it replaced: a slow
        provider left no way out. Since 2026-08-20 Test stores nothing, so
        leaving mid-test costs nothing at all — and says so."""
        b = self.body()
        self.assertNotIn("cancel.disabled = on", b)
        self.assertIn("Stopped waiting — nothing was saved.", b)

    def test_testing_stores_nothing(self):
        """User 2026-08-20: Test saved the key first, so a credential
        EXISTED before the user agreed to keep it — the first-run
        walkthrough advanced on Test, and Cancel left the key behind.
        Only Save may write."""
        b = self.body()
        i = b.index("if (testBtn) testBtn.onclick")
        test_half = b[i:b.index('$("[data-mf=ok]", ov).onclick', i)]
        self.assertIn('json: { provider: P.test, key: k }', test_half,
                      "the unsaved key is proved by being sent, not stored")
        self.assertNotIn('"/api/settings"', test_half,
                         "Test must not write the key")

    def test_a_pass_is_only_recorded_for_a_key_the_studio_holds(self):
        """A green row for a credential that was never saved would be a
        lie on the settings page."""
        main = (ROOT / "app/main.py").read_text(encoding="utf-8")
        i = main.index('@app.post("/api/settings/test")')
        seg = main[i:main.index("\n\n\n", i)]  # the whole handler
        self.assertIn("record = not key", seg)
        self.assertIn("if record:", seg)

    def test_the_scrim_still_holds_mid_flight(self):
        b = self.body()
        self.assertIn("if (e.target === ov && !busy) done(null)", b)

    def test_a_failure_lands_in_the_modal_not_only_a_toast(self):
        """EVERY failure path, not just one — the modal gained a second
        act on 2026-08-20 when `Test & save` was split, and a toast can be
        missed while the user is looking here."""
        b = self.body()
        catches = [i for i in range(len(b)) if b.startswith("} catch (err) {", i)]
        self.assertGreaterEqual(len(catches), 2, "Test and Save each report")
        for i in catches:
            seg = b[i:i + 260]
            self.assertIn("setBusy(false", seg)
            self.assertIn('"bad"', seg)
            self.assertIn("err.message", seg)

    def test_test_and_save_are_two_acts(self):
        """User 2026-08-20: one button doing two things read as a single
        confusing act. Test answers and stays open; Save closes."""
        b = self.body()
        self.assertIn('data-mf="test"', b)
        self.assertIn('data-mf="ok"', b)
        # Save is a local write and nothing else — no live call rides it
        i = b.index('$("[data-mf=ok]", ov).onclick')
        save = b[i:]
        self.assertNotIn("/api/settings/test", save,
                         "Save must not smuggle the provider call back in")

    def test_an_empty_key_states_it_in_place(self):
        self.assertIn('say("Paste the key first.", "bad")', self.body())

    def test_it_adopts_the_one_busy_vocabulary(self):
        """A3: NOT a second vocabulary. `.busy` gained an inline life and
        the bespoke `.auth-state` markup is retired — a new class name for
        the same two facts is how a system grows a second way to say one
        thing."""
        b = self.body()
        self.assertIn('class="busy busy-inline"', b)
        self.assertIn('class="spinner"', b)
        self.assertIn('class="busy-label"', b)
        for gone in ("auth-state", "auth-spin", "auth-elapsed"):
            self.assertNotIn(gone, JS, gone)
            self.assertNotIn(gone, CSS, gone)
        self.assertIn(".busy.busy-inline {", CSS)


class ProductionsIsASettingsTab(unittest.TestCase):
    """User 2026-08-16: "Move Productions into settings. Make it the first
    tab. Adjust the FTUE if needed to still go to AI Models on first visit
    even though we are making that the second tab." Both are "this
    install" — one was a header tool and the other a page."""

    def test_it_left_the_header(self):
        self.assertNotIn('data-view="projects"', HTML)
        self.assertIn('data-view="settings"', HTML)

    def test_it_is_the_first_tab(self):
        i = HTML.index('id="settings-subnav"')
        seg = HTML[i:HTML.index("</nav>", i)]
        subs = re.findall(r'data-sub="(\w+)"', seg)
        self.assertEqual(subs[0], "productions")
        self.assertEqual(subs[1], "api")

    def test_but_a_first_visit_still_lands_on_ai_and_engines(self):
        """Order and default are two different decisions. With no key,
        nothing else in the app can run."""
        i = HTML.index('id="settings-subnav"')
        seg = HTML[i:HTML.index("</nav>", i)]
        j = seg.index('data-sub="api"')
        self.assertIn('class="active"', seg[j:j + 60])
        self.assertNotIn('class="active"', seg[:j],
                         "Productions is first, not default")

    def test_the_tab_carries_the_whole_library(self):
        i = HTML.index('data-subview="productions"')
        seg = HTML[i:HTML.index('data-subview="api"')]
        for probe in ('id="prod-cards"', 'id="proj-new"', 'id="proj-restore"',
                      'id="prod-count"'):
            self.assertIn(probe, seg, probe)

    def test_its_own_template_is_gone_rather_than_orphaned(self):
        self.assertNotIn("tpl-projects", HTML)
        self.assertNotIn('useTemplate("tpl-projects")', JS)

    def test_settings_fills_the_tab(self):
        i = JS.index("async function renderSettings(")
        self.assertIn("renderProjectsView()", JS[i:i + 400])

    def test_the_old_path_still_opens_the_tab(self):
        """/productions is a link people have. It opens Settings on
        Productions rather than 404ing or landing on engines."""
        self.assertIn('projects: "productions"', JS)
        self.assertIn('projects: () => renderSettings("productions")', JS)
        i = JS.index("async function renderSettings(")
        self.assertIn("openTab || uiGet(", JS[i:i + 900])


class CastingIsOneGestureIntoTheSubjectsScreen(unittest.TestCase):
    """User 2026-08-16: "When you click a character to cast, currently it
    pops open a file explorer. Too jarring... instead of adding that to
    the list, it should open in a modal. Once you save it, the card goes
    where it is now."

    Two abrupt things happened: the button wrote the card with no chance
    to look at what the read proposed, and the card's `+` tile was a bare
    file input, so the OS picker arrived over the app with nothing having
    been confirmed. A modal answered both.

    THE MODAL IS RETIRED (user, 2026-09-12: "character cards still open
    this prior to generation. What you just implemented is a
    replacement"). CAST_CHARACTER_SCREEN answers the same need better —
    the subject's own SCREEN holds what the read proposed, editable, with
    the picture beside it — so the modal had become a form standing in
    front of a screen built for the same job. Neither abrupt thing came
    back: no file explorer opens (Attach is a deliberate button on that
    screen), and nothing is rendered until Generate is pressed."""

    def test_no_door_opens_a_modal_any_more(self):
        self.assertNotIn("castModal", JS)

    def test_the_shelfs_cast_button_casts_and_opens_the_screen(self):
        self.assertIn('$("[data-f=cast]", card).onclick = () => castSubject(rec)', JS)
        i = JS.index("async function castSubject(rec) {")
        seg = JS[i:JS.index(chr(10) + "}" + chr(10), i)]
        self.assertIn('api("/api/subjects", { method: "POST"', seg)
        self.assertIn("castArriving = made.id", seg)
        self.assertIn('showView("wizard")', seg)


class OneTrayForBothWaysIn(unittest.TestCase):
    """"Finish casting modal" (user 2026-08-16). The card they
    photographed was already CAST — its `+` tile was still a bare file
    input, so the OS picker arrived over the app the instant it was
    touched. Casting and an existing card now share one tray."""

    def test_the_plus_on_a_cast_card_is_a_button_not_a_file_input(self):
        i = JS.index('data-f="add-photos"')
        seg = JS[i - 200:i + 200]
        self.assertIn('<button type="button" class="subj-slot"', seg)
        self.assertNotIn('<input type="file"', seg)
        self.assertIn('photoTrayModal(s, onChange)', JS)

    def test_the_tray_is_one_function_not_two_copies(self):
        """One caller since the casting modal retired (2026-09-12) — the
        rule it guards is that nobody writes a second picker, and one
        definition is still the whole of that."""
        self.assertEqual(JS.count("function photoTray(host,"), 1)
        self.assertIn('const tray = photoTray($("[data-f=thumbs]", ov),', JS)

    def test_nothing_uploads_until_the_act(self):
        i = JS.index("function photoTray(host,")
        seg = JS[i:JS.index(chr(10) + "}" + chr(10), i)]
        self.assertNotIn("api(", seg, "the tray only picks and shows")
        self.assertIn("URL.createObjectURL", seg, "and shows what was picked")

    def test_attach_is_dead_until_something_is_chosen(self):
        i = JS.index("async function photoTrayModal")
        seg = JS[i:JS.index(chr(10) + "}" + chr(10), i)]
        self.assertIn('data-f="ok" disabled', seg)
        self.assertIn("ok.disabled = !fs.length", seg)
        self.assertIn("Attach ${fs.length} photo", seg, "and counts them")

    def test_it_names_the_role_the_photos_will_take(self):
        i = JS.index("async function photoTrayModal")
        seg = JS[i:JS.index(chr(10) + "}" + chr(10), i)]
        self.assertIn("SUBJECT_ROLE_OF[s.kind]", seg)
        self.assertIn("grouped under this exact name", seg)

    def test_a_partial_failure_is_stated(self):
        """The casting modal wrote a card and then N photos and then
        maybe a render, so it had to say which half got through. The
        tray is the only multi-step write left."""
        i = JS.index("async function photoTrayModal")
        seg = JS[i:JS.index(chr(10) + "}" + chr(10), i)]
        j = seg.index("} catch (err) {")
        self.assertIn('say(err.message, "bad")', seg[j:j + 300])


class EveryDoorIntoCastingIsOneGesture(unittest.TestCase):
    """Finishing the casting modal. Three doors existed — the proposal
    card's `Cast`, a cast card's `+`, and the manual `+ Cast` row — and
    the manual one still wrote the card on click and then fired a file
    picker whose selector had already gone stale, so it silently did
    nothing at all.

    CAST_CHARACTER_SCREEN (2026-09-12) changed which component the ROSTER
    doors reach. The rule they were consolidated onto was "one way to
    cast, whichever door you came in by"; the plan keeps that and moves
    the way: a chip or the manual field CASTS and lands on the empty
    detail screen, one gesture, because the modal asked for a name, a
    role line and a profile that the read already supplied and that §2's
    screen now edits in place.

    The ribbon's tiles still open the modal. That is where the user put
    them on 2026-09-10 — "you don't have to open the full cast" — and
    this plan does not cover the ribbon."""


    def test_the_stale_picker_selector_is_gone(self):
        self.assertNotIn("[data-f=up]", JS,
                         "the input it reached for no longer exists")


if __name__ == "__main__":
    unittest.main()
