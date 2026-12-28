"""sb.css: the styles of the redrawn screens (2026-12-27).

The letter floor and the contrast floor are still firm. The old screens
keep styles.css until they are redrawn, so these measure sb.css alone."""

import _isolated  # noqa: F401

import re
import unittest

from app import paths

CSS = re.sub(r"/\*.*?\*/", "", (paths.STATIC / "sb.css")
             .read_text(encoding="utf-8"), flags=re.S)
HTML = (paths.STATIC / "index.html").read_text(encoding="utf-8")


def _rules(css=CSS):
    """Every (selector, declarations), inside @media or not."""
    css = re.sub(r"@keyframes[^{]*\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}", "", css)
    css = re.sub(r"@media[^{]*\{", "", css)
    return [(" ".join(s.split()), d)
            for s, d in re.findall(r"([^{}]+)\{([^{}]*)\}", css)]


def _token(name: str) -> str:
    return re.search(rf"\.sb \{{[^}}]*?\s{re.escape(name)}: ?([^;]+);",
                     CSS, re.S)[1].strip()


def _lum(h: str) -> float:
    v = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    v = [c / 12.92 if c <= .03928 else ((c + .055) / 1.055) ** 2.4 for c in v]
    return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]


def _contrast(a: str, b: str) -> float:
    a, b = sorted((_lum(a), _lum(b)), reverse=True)
    return (a + .05) / (b + .05)


class TheRedrawnScreens(unittest.TestCase):

    def test_nothing_reaches_a_screen_that_was_not_redrawn(self):
        ok = re.compile(r"\.sb\b|\.modal-scrim\.sb\b|header\.sb\b|nav#nav\.sb\b|main\.sb\b|"
                        r"body\[data-view=(specs|boards)\]")
        for sel, _ in _rules():
            if sel == "@font-face":
                continue
            for one in re.split(r",(?![^(]*\))", sel):
                self.assertRegex(one.strip(), ok, "unscoped rule")

    def test_a_state_still_looks_like_one(self):
        """sb.css loads last, so its plain rule for a control beats the old
        rule for that control's state. The Derive menu had no button and a
        chosen chip looked unchosen. Each state is said again in sb.css."""
        for sel, prop in {
                ".sb .derive-collapsed .act-more": "display",
                ".sb .ids-open .ref-ids": "display",
                ".sb nav.tools button.active": "border-bottom-color",
                ".sb .vchip.on": "background",
                ".sb .vchip.set": "background",
                ".sb .chip.open": "background",
                ".sb .chips:empty": "display",
                ".sb .act-zone:empty": "display"}.items():
            with self.subTest(sel):
                said = [d for s, d in _rules()
                        if sel in [x.strip() for x in s.split(",")]]
                self.assertTrue(any(prop in d for d in said), sel)

    def test_no_letter_is_under_the_floor(self):
        """15px is where a capital in Archivo stands 10px tall."""
        sizes = re.findall(r"(?:font-size|--t-[a-z]+):\s*([\d.]+)px", CSS)
        sizes += re.findall(r"font:[^;]*?([\d.]+)px", CSS)
        self.assertGreater(len(sizes), 50)
        self.assertEqual([s for s in sizes if float(s) < 15], [])

    def test_words_reach_the_contrast_floor_on_every_ground(self):
        """4.5:1 for words, on each surface they sit on."""
        for ink in ("--ink", "--ink-body", "--ink-dim", "--ink-faint",
                    "--ok", "--bad", "--hold", "--accent"):
            for ground in ("--field", "--bg", "--panel", "--panel2"):
                with self.subTest(ink=ink, ground=ground):
                    self.assertGreaterEqual(
                        _contrast(_token(ink), _token(ground)), 4.5)

    def test_big_letters_and_control_edges_reach_three(self):
        for ground in ("--field", "--panel", "--panel2"):
            self.assertGreaterEqual(
                _contrast(_token("--line-strong"), _token(ground)), 3)

    def test_the_fonts_ship_with_the_app(self):
        self.assertNotRegex(HTML + CSS, r"https?://fonts\.|@import")
        faces = re.findall(r'url\("(/fonts/[^"]+)"\)', CSS)
        self.assertEqual(len(faces), 3)
        for f in faces:
            self.assertTrue((paths.STATIC / f.lstrip("/")).is_file(), f)
        for lic in ("OFL-Archivo.txt", "OFL-Courier-Prime.txt"):
            self.assertTrue((paths.STATIC / "fonts" / lic).is_file(), lic)

    def test_the_header_is_shared_and_the_page_is_versioned(self):
        self.assertIn('<header class="sb">', HTML)
        self.assertIn('<nav id="nav" class="sb">', HTML)
        from app import main
        self.assertRegex(main._stamped_index().body.decode(),
                         r'href="/sb\.css\?v=[^"]+"')


if __name__ == "__main__":
    unittest.main()
