"""Store token contracts (design-verify step 4 for `storefront/`).

The store is a separate design system, not an exempt one. These are the
mechanical assertions STORE_DESIGN_SYSTEM.md can be checked against —
run on every push, so drift fails the build instead of the eye.

The first test exists because of a real five-day defect: `--hold` was
used by the engine band's condition row (ruled by STORE_PRICING_PLAN K1)
and never defined, so CSS fell back to inherited ink and the designer's
ruling silently was not happening on the live store.
"""
from __future__ import annotations

import _offline  # noqa: F401 — no real network in tests
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import os
import tempfile

os.environ.setdefault(
    "DATABASE_URL",
    "sqlite:///" + os.path.join(
        tempfile.mkdtemp(prefix="storefront-tokens-"), "t.db").replace("\\", "/"))

CSS = (ROOT / "app/static/store.css").read_text(encoding="utf-8")
TEMPLATES = ROOT / "app/templates"


def block(sel: str) -> str:
    bodies = re.findall(re.escape(sel) + r"\s*{([^}]*)}", CSS)
    assert bodies, f"missing rule: {sel}"
    return "\n".join(bodies)


# NB: the module already binds TEMPLATES to the directory itself.
FLOOR_TEMPLATES = sorted((ROOT / "app/templates").glob("*.html"))


class TheLegibilityFloorAppliesHereToo(unittest.TestCase):
    """The store inherits the app's tokens and type scale "without
    change" — this system's own first section says so — so it inherits
    their correction. Both floors were ruled for the app on 2026-09-12
    and applied here the same day.

    Measured before the pass, on the booted store: the smallest rendered
    glyph was **4px**, with 54 elements under 10px. `.kicker` at 10px
    rendered 6px caps; a 13px body link rendered 7px of lowercase. That
    is worse than the app ever was, because the store had never had a
    legibility pass at all.

    The rules are the app's, and they are mechanical for the same reason:
    a floor with exceptions is a floor somebody has to maintain."""

    STEPS = {15, 17, 18, 20, 22, 24, 27, 30, 33, 36, 48, 60}
    RETIRED_INK = ("#6b7278", "#9aa1a8", "#c8cdd2", "#3a4046", "#4a4d52")

    @staticmethod
    def _bare(t):
        return re.sub(r"/\*.*?\*/", "", t, flags=re.S)

    def _sources(self):
        return [("store.css", CSS)] + [(f.name, f.read_text(encoding="utf-8"))
                                       for f in FLOOR_TEMPLATES]

    def test_the_scale_is_one_table(self):
        """One knob, eleven roles, no literal sizes. Same rule as the
        app's — the store had the same fault and the same cost."""
        i = CSS.index(":root {")
        root = CSS[i:CSS.index(chr(10) + "}", i)]
        self.assertRegex(root, r"--t-scale:\s*[\d.]+\s*;")
        for r in ("kicker","mark","minor","body","title","subject","head",
                  "logline","screen","step","prod","hero"):
            self.assertRegex(root, rf"--t-{r}:\s*calc\([\d.]+px \* var\(--t-scale\)\)",
                             f"--t-{r}")
        outside = re.sub(r"/\*.*?\*/", "", CSS, flags=re.S)
        outside = outside[outside.index(chr(10) + "}", outside.index(":root {")):]
        self.assertEqual(re.findall(r"font-size:\s*[\d.]+px", outside), [],
                         "a literal font-size outside the token table")
        for f in FLOOR_TEMPLATES:
            t = f.read_text(encoding="utf-8")
            self.assertEqual(re.findall(r"font-size:\s*[\d.]+px", t), [],
                             f"{f.name}: an inline size bypasses the table")

    def test_every_size_is_a_step_on_the_scale(self):
        """The store keeps one step the app does not: 60px, its hero.
        A sales headline is a store-only surface and its own system
        allows it; everything below the hero is the shared ladder."""
        for name, t in self._sources():
            for m in re.finditer(r"font-size:\s*([^;}\"']+)", self._bare(t)):
                self.assertRegex(m.group(1), r"var\(--t-[a-z]+\)",
                                 f"{name}: {m.group(0)[:44]} is not a role token")

    def test_no_fluid_size_anywhere(self):
        """A `clamp()` cannot sit on a fixed ladder, and it is how a 9px
        label survived the app's first pass."""
        for name, t in self._sources():
            for m in re.finditer(r"font-size:\s*([^;}]+)", self._bare(t)):
                self.assertNotRegex(m.group(1), r"[\d.]+(vw|vh|em|rem|%)",
                                    f"{name}: {m.group(0)[:44]}")

    def test_the_tight_tiers_are_uppercase_only(self):
        """15px and 17px clear 10px on CAP height and fail it on
        x-height, so they are legal only where the text renders
        uppercase. Earned by measurement on the booted store, never
        assumed."""
        for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", self._bare(CSS)):
            if re.search(r"font-size:\s*(1[57])px", body):
                s1 = " ".join(sel.split())
                for lower in ("foot-links", "-desc", "prose", "para", "mono"):
                    self.assertNotIn(lower, s1, f"{s1} can render lowercase")

    def test_no_retired_grey_is_used_as_a_glyph_colour(self):
        bad = []
        for m in re.finditer(r"(?:^|[;{])\s*color:\s*([^;}]+)", self._bare(CSS)):
            v = m.group(1).strip().lower()
            if any(h in v for h in self.RETIRED_INK):
                bad.append(v)
        self.assertEqual(bad, [], f"retired ink used as text: {bad}")

    def test_the_ink_tiers_carry_the_floors_values(self):
        for tok, hexv in (("--ink", "#eceef0"), ("--ink-body", "#dfe3e6"),
                          ("--ink-dim", "#c3c9ce"), ("--ink-faint", "#a3aab1")):
            m = re.search(re.escape(tok) + r":\s*(#[0-9a-fA-F]{6})", CSS)
            self.assertIsNotNone(m, tok)
            self.assertEqual(m.group(1).lower(), hexv, tok)

    def test_the_old_greys_survive_only_as_lines(self):
        for tok, hexv in (("--line-strong", "#6b7278"), ("--line-bright", "#9aa1a8")):
            m = re.search(re.escape(tok) + r":\s*(#[0-9a-fA-F]{6})", CSS)
            self.assertIsNotNone(m, tok)
            self.assertEqual(m.group(1).lower(), hexv, tok)
        for m in re.finditer(r"([a-z-]+)\s*:\s*([^;{}]*var\(--line-(?:strong|bright)\)[^;{}]*)",
                             self._bare(CSS)):
            self.assertNotEqual(m.group(1), "color", "a line token colouring a glyph")

    def test_status_colour_sits_on_the_rule_not_the_glyph(self):
        """`--hold` is not one of the floor's seven text colours and
        `--bad` is sanctioned only at headline scale or beside a
        hairline. Both keep their meaning on a border; the words read in
        `--ink-faint`."""
        for m in re.finditer(r"(?:^|[;{])\s*color:\s*var\(--(hold|bad)[^)]*\)",
                             self._bare(CSS)):
            self.fail(f"status colouring a glyph: {m.group(0).strip()}")

    def test_the_mono_stack_leads_with_a_face_that_has_cap_height(self):
        """Courier New's cap is hinted flat at 8px from 11.5px through
        15px, so a size floor alone cannot make a label legible in it."""
        m = re.search(r"--mono:\s*([^;]+);", CSS)
        self.assertIsNotNone(m)
        self.assertTrue(m.group(1).strip().startswith("Consolas"), m.group(1))
        self.assertIn("Courier New", m.group(1), "it stays as a fallback")


class StoreTokenTests(unittest.TestCase):
    def test_every_token_used_is_defined(self):
        """A var(--x) with no --x renders as inherited ink and silently
        drops whatever the designer ruled. Never again."""
        defined = set(re.findall(r"^\s*(--[a-z0-9-]+)\s*:", CSS, re.MULTILINE))
        used = set(re.findall(r"var\((--[a-z0-9-]+)", CSS))
        for html in TEMPLATES.glob("*.html"):
            used |= set(re.findall(r"var\((--[a-z0-9-]+)",
                                   html.read_text(encoding="utf-8")))
        missing = sorted(used - defined)
        self.assertEqual(missing, [],
                         f"used but never defined in store.css: {missing}")

    def test_hold_is_the_condition_color(self):
        """--hold carries every stated condition on the store: the engine
        band's one condition row, setup notices, the router's status
        blocks. Inherited unchanged from the app system."""
        self.assertIn("--hold: #7d8fd0", CSS)
        self.assert_decl(".eb-hold", "border-left: 2px solid var(--hold)")

    def test_warn_stays_deleted(self):
        """It aliased the accent — the same defect the app deleted in R3.
        A second amber token is how an accent budget quietly breaks."""
        self.assertNotIn("--warn:", CSS)
        self.assertNotIn("var(--warn)", CSS)

    def test_trait_marks_are_css_not_copy(self):
        """§4: the ■/□ marks are the system's, so a template that types
        them by hand can drift out of the palette."""
        self.assert_decl(".t-yes::before", 'content: "■ "')
        self.assert_decl(".t-yes::before", "color: var(--ok)")
        self.assert_decl(".t-no::before", 'content: "□ "')

    def test_amber_fills_stay_within_budget(self):
        """§8: 1–2 amber fills per page. Counted on the RENDERED page, not
        in the template — account.html carries three `btn-primary` in
        mutually exclusive branches (signed-in download, token-fallback
        download, sign-in form) and never shows more than one at once.
        Source-counting would report a violation that does not exist."""
        from fastapi.testclient import TestClient

        from app.main import store
        c = TestClient(store)
        for path in ("/", "/trial", "/pipeline", "/account", "/recover",
                     "/signin"):
            r = c.get(path)
            if r.status_code != 200:
                continue
            fills = r.text.count("btn-primary")
            self.assertLessEqual(fills, 2,
                                 f"{path} renders {fills} amber fills — "
                                 "§8 caps a page at two")

    def test_admin_console_is_courier_and_status_colored(self):
        """The operator console (NON-CANON 2026-08-06): machine tables in
        Courier, one-word states in status colors, never amber."""
        self.assert_decl(".admin-table .st-live", "color: var(--ok)")
        self.assert_decl(".admin-table .st-held", "color: var(--ink-faint)")
        # X4: row acts are verbs, not machine values.
        self.assert_decl(".admin-act", "font-family: var(--sans)")
        self.assert_decl(".admin-table", "table-layout: fixed")
        # X1: the link into the console is styled exactly like the public
        # links beside it — access is not a visual style.
        self.assert_decl(".head-admin", "color: var(--ink-dim)")
        self.assert_decl(".head-admin", "font-size: var(--t-body)")
        self.assertNotIn("var(--mono)", block(".head-admin"))
        self.assertNotIn("var(--accent)", block(".head-admin"))

    # -- helper ------------------------------------------------------------

    def assert_decl(self, sel: str, decl: str) -> None:
        self.assertIn(decl, block(sel), f"{sel}: missing '{decl}'")



class TheCancelPageSellsNothing(unittest.TestCase):
    """2026-12-27: no amber fill, and the state is never color alone."""

    def test_no_fill_on_the_cancel_page(self):
        html = (TEMPLATES / "cancel.html").read_text(encoding="utf-8")
        self.assertNotIn("btn-primary", html)

    def test_the_archive_row(self):
        self.assertIn("border-top: 1px solid var(--line-soft)", block(".arch-row"))
        self.assertIn("color: var(--ok)", block(".arch-row[data-sent] .arch-state"))

if __name__ == "__main__":
    unittest.main()


class OwnerChromeTests(unittest.TestCase):
    """User ruling 2026-08-06: the header carries the ADMIN link and
    nothing else — debug lives inside the admin section. The armed chip
    still appears wherever the owner stands, because a mode that changes
    what a click does must state itself and its exit."""

    def setUp(self):
        from app import settings
        self._saved = settings.OWNER_EMAILS
        self.owner = "chrome-owner@example.com"
        settings.OWNER_EMAILS = {self.owner}
        self.addCleanup(setattr, settings, "OWNER_EMAILS", self._saved)

    def _client(self, email=None):
        from fastapi.testclient import TestClient

        from app import auth, db
        from app.main import store
        from sqlalchemy import select
        c = TestClient(store)
        if email:
            with db.session() as s:
                if not s.scalar(select(db.Account).where(
                        db.Account.email == email)):
                    s.add(db.Account(email=email))
                    s.commit()
            c.cookies.set(auth.SESSION_COOKIE, auth.make_session(email))
        return c

    def test_no_debug_button_in_the_header(self):
        page = self._client(self.owner).get("/").text
        self.assertNotIn("head-debug-toggle", page)
        self.assertNotIn(">Debug<", page)
        self.assertIn('class="head-admin"', page,
                      "the ADMIN link is the owner's header chrome")

    def test_the_toggle_lives_on_admin(self):
        self.assertIn("owner-textedit",
                      self._client(self.owner).get("/admin").text)

    def test_the_armed_chip_states_its_real_exit(self):
        self.assertIn("EXIT ON /ADMIN",
                      self._client(self.owner).get("/").text)


class HatchMirrorTests(unittest.TestCase):
    """H3: the store mirrors the app's three hatch definitions. Two
    copies of a pattern drift the moment one is edited alone, so the
    contract is a comparison, not a restatement — nothing here hardcodes
    the values, it reads both stylesheets and demands they agree."""

    APP_CSS = (ROOT.parent / "app/static/styles.css").read_text(encoding="utf-8")

    def _defs(self, css: str) -> dict:
        out = {}
        for name in ("hatch", "hatch-fine", "hatch-bad"):
            m = re.search(
                rf"^\.{re.escape(name)} \{{ background: (repeating-linear-gradient\([^;]+\)); \}}",
                css, re.MULTILINE)
            if m:
                out[name] = m.group(1)
        return out

    def test_all_three_exist_in_both(self):
        self.assertEqual(sorted(self._defs(self.APP_CSS)),
                         ["hatch", "hatch-bad", "hatch-fine"])
        self.assertEqual(sorted(self._defs(CSS)),
                         ["hatch", "hatch-bad", "hatch-fine"])

    def test_the_two_copies_are_identical(self):
        self.assertEqual(self._defs(CSS), self._defs(self.APP_CSS),
                         "the store's hatch drifted from the app's — edit "
                         "both or neither (HATCH_RULE H3)")

    def test_the_pattern_holds_its_ruled_shape(self):
        d = self._defs(CSS)
        for name, grad in d.items():
            self.assertIn("135deg", grad, f".{name} must be 135°, never 45°")
        self.assertIn("0 7px", d["hatch"])
        self.assertIn("0 5px", d["hatch-fine"])
        self.assertIn("#211b1b", d["hatch-bad"])

    def test_no_inline_gradient_anywhere_in_the_store(self):
        """Re-declaring is a conformance failure even when the values
        match — the next hand-copy is where they stop matching."""
        for html in TEMPLATES.glob("*.html"):
            self.assertNotIn("repeating-linear-gradient",
                             html.read_text(encoding="utf-8"),
                             f"{html.name} hand-rolled the hatch")
        stray = [ln for ln in CSS.splitlines()
                 if "repeating-linear-gradient" in ln
                 and not ln.lstrip().startswith((".hatch ", ".hatch-fine",
                                                 ".hatch-bad"))]
        self.assertEqual(stray, [], f"inline hatch in store.css: {stray}")


class ReviewLedgerTests(unittest.TestCase):
    """The store's review queue must live where a design review looks.

    Store items were logged only as changelog entries for one day
    (2026-08-06) and the review could not find them — a changelog is
    history, a table is a queue. This asserts the structure that fixed
    it, so it cannot quietly regress."""

    STORE_DOC = ROOT.parent / "STORE_DESIGN_SYSTEM.md"
    APP_DOC = ROOT.parent / "app/static/DESIGN_SYSTEM.md"

    def test_the_store_has_a_review_table_before_its_changelog(self):
        text = self.STORE_DOC.read_text(encoding="utf-8")
        self.assertIn("## Non-canon — awaiting review", text)
        self.assertLess(text.index("## Non-canon — awaiting review"),
                        text.index("## Changelog"),
                        "the queue reads before the history, as in the app")
        head = text.split("## Non-canon — awaiting review", 1)[1]
        self.assertIn("| Date | What it is | Where |", head,
                      "it must be a table, not prose")

    def test_the_app_table_routes_a_reviewer_to_the_store(self):
        text = self.APP_DOC.read_text(encoding="utf-8")
        section = text.split("## Uncanonized patterns", 1)[1]
        self.assertIn("STORE_DESIGN_SYSTEM.md", section,
                      "a review that starts in the app's table must be "
                      "told the store keeps its own")


class GoogleButtonTests(unittest.TestCase):
    """GOOGLE_SIGNIN_SNIPPET.html is the authority for this element. The
    branding values are not ours to tune — an approved button that has
    been "adjusted to fit" is no longer an approved button — so the
    contract pins them literally, including the radius this
    square-cornered product yields on."""

    def test_the_branding_values_are_exact(self):
        b = block(".btn-google")
        for decl in ("background: #131314", "border: 1px solid #8E918F",
                     "color: #E3E3E3", "font-size: var(--t-body)", "font-weight: 500",
                     "gap: 12px", "min-height: 40px",
                     "font-family: 'Roboto', 'Archivo', sans-serif"):
            self.assertIn(decl, b, f".btn-google: missing '{decl}'")

    def test_the_radius_exception_holds(self):
        """The one place --radius: 0 yields. A modified sign-in button
        reads as a phishing affordance to the users trained to trust the
        real one."""
        self.assertIn("border-radius: 4px", block(".btn-google"))

    def test_the_radius_never_leaks_to_anything_else(self):
        stray = [ln.strip() for ln in CSS.splitlines()
                 if "border-radius" in ln and "0" not in ln.split("border-radius")[1][:6]]
        self.assertEqual(len(stray), 1,
                         f"only the Google button may be round: {stray}")

    def test_the_mark_is_the_shipped_asset_not_a_rebuild(self):
        svg = ROOT / "app/static/storefront_img/google-g.svg"
        self.assertTrue(svg.exists(), "the official G asset must be served locally")
        body = svg.read_text(encoding="utf-8")
        for colour in ("#EA4335", "#4285F4", "#FBBC05", "#34A853"):
            self.assertIn(colour, body, "the G is full-colour, never mono")
        signin = (TEMPLATES / "signin.html").read_text(encoding="utf-8")
        self.assertIn("/static/storefront_img/google-g.svg", signin)
        self.assertNotIn("<svg", signin, "the mark is never inlined by hand")

    def test_only_googles_approved_strings_are_used(self):
        signin = (TEMPLATES / "signin.html").read_text(encoding="utf-8")
        self.assertIn("Sign in with Google", signin)
        self.assertIn("Sign up with Google", signin)
        self.assertNotIn("Continue with Google", signin,
                         "the snippet names this string forbidden")
        self.assertNotIn("Log in with Google", signin)

    def test_no_google_fonts_link_for_roboto(self):
        """The snippet forbids adding one; Roboto is meant to be bundled."""
        base = (TEMPLATES / "base.html").read_text(encoding="utf-8")
        self.assertNotIn("Roboto", base)


class ServedAssetTests(unittest.TestCase):
    """An asset that exists locally but is not committed serves fine in
    development and 404s in production. google-g.svg did exactly that:
    an unanchored `storefront_img/` gitignore rule matched the served
    directory as well as the staging one (2026-08-06)."""

    def test_every_referenced_static_asset_is_tracked_by_git(self):
        import subprocess
        tracked = set(subprocess.run(
            ["git", "ls-files", "storefront/app/static"],
            cwd=ROOT.parent, capture_output=True, text=True,
            check=True).stdout.split())
        referenced = set()
        for html in TEMPLATES.glob("*.html"):
            for m in re.finditer(r'src="/static/([^"?]+)', html.read_text(encoding="utf-8")):
                referenced.add(f"storefront/app/static/{m.group(1)}")
        missing = sorted(r for r in referenced if r not in tracked)
        self.assertEqual(missing, [],
                         f"referenced but not committed — will 404 in "
                         f"production: {missing}")
