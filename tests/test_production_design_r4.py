"""Production Design, round 4: an Overview with primary tabs and item pages.

PRODUCTION_DESIGN_R4_BENTO_2026-10-16 (folded into DESIGN_SYSTEM.md). The
page opens on Overview — every picture in the project grouped by category,
each group a named panel. Two ways into any group, always: the tabs, and the
pictures. A tab SHOWS the parts of the stage that belong to it, so every
control keeps its one implementation.
"""
from __future__ import annotations

import _isolated  # noqa: F401 — throwaway home, no real keys

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "app/static/app.js").read_text(encoding="utf-8")
CSS = (ROOT / "app/static/styles.css").read_text(encoding="utf-8")
HTML = (ROOT / "app/static/index.html").read_text(encoding="utf-8")


def r4():
    i = JS.index("PRODUCTION_DESIGN_R4_BENTO (2026-10-16). The page opens on Overview")
    return JS[i:JS.index("let pdOpen = () => {};", i)]


class TheHeaderIsATitleAndTabs(unittest.TestCase):
    def test_the_markup(self):
        for needle in ('id="pd-tabs"', 'role="tablist"', 'id="pd-overview"',
                       'id="pd-item"', 'data-help="pd"'):
            self.assertIn(needle, HTML)

    def test_the_step_rail_is_gone(self):
        self.assertNotIn("wiz-rail", HTML + JS)
        self.assertNotIn("const RAIL = [", JS)

    def test_six_tabs_in_the_plans_order(self):
        m = re.search(r"const PD_TABS = \[(.*?)\];", JS, re.S)
        labels = re.findall(r'"\w+", "([^"]+)"', m.group(1))
        self.assertEqual(labels, ["Overview", "Style anchors", "World", "Cast",
                                  "Bible", "Locations"])

    def test_counts_on_every_tab_but_overview(self):
        self.assertIn('k === "overview" ? ""', r4())
        self.assertIn('<span class="pd-tab-n mono">${c[k]}</span>', r4())

    def test_the_current_tab_is_the_one_amber_on_the_bar(self):
        b = CSS.split("\n.pd-tab.on {")[1].split("}")[0]
        self.assertIn("border-bottom-color: var(--accent)", b)
        b = CSS.split("\n.pd-tab {")[1].split("}")[0]
        self.assertNotIn("--accent", b)

    def test_tabs_are_the_largest_navigation_on_the_page(self):
        b = CSS.split("\n.pd-tab {")[1].split("}")[0]
        self.assertIn("font-size: var(--t-body)", b)
        self.assertIn("font-weight: 600", b)
        self.assertIn("padding: 14px 20px", b)


class EachTabShowsItsPartOfTheStage(unittest.TestCase):
    def test_which_panel_each_tab_shows(self):
        for tab, step in (("anchors", 1), ("anchors", 5), ("world", 2),
                          ("locations", 2), ("bible", 4)):
            self.assertIn(f'body[data-pd-tab="{tab}"] .wiz-v3 > .panel.step[data-step="{step}"]', CSS)

    def test_world_and_locations_split_the_design_plan(self):
        self.assertIn('body[data-pd-tab="world"] #wiz-locs-sec', CSS)
        self.assertIn('body[data-pd-tab="locations"] #wiz-analysis > :not(#wiz-locs-sec)', CSS)

    def test_cast_is_the_cast_screen_under_the_same_bar(self):
        self.assertIn('body[data-pd-tab][data-cast="1"] .wiz-head.pd-head { display: block; }', CSS)
        s = r4()
        self.assertIn('document.body.dataset.cast = "1";', s)
        self.assertIn('castOpen = item?.kind === "char" ? item.id : null;', s)

    def test_leaving_the_stage_drops_the_flags(self):
        i = JS.index("function showView(") if "function showView(" in JS else JS.index("showView = ")
        seg = JS[i:i + 4000]
        self.assertIn("delete document.body.dataset.pdTab;", seg)
        self.assertIn("delete document.body.dataset.pdItem;", seg)

    def test_the_tab_is_remembered(self):
        self.assertIn('uiSet("pdTab", pd.tab);', r4())


class Overview(unittest.TestCase):
    def test_every_category_is_a_named_panel_whose_header_opens_its_tab(self):
        s = r4()
        for tab, title in (("anchors", "Style anchors"), ("world", "Design languages"),
                           ("world", "Environments"), ("cast", "Cast"),
                           ("bible", "Art Direction Bible"), ("locations", "Locations")):
            self.assertIn(f'pdPanel("{tab}", "{title}"', s)
        self.assertIn('<button type="button" class="pd-panel-head" data-pd-go="${tab}">', s)

    def test_style_anchors_are_one_group(self):
        s = r4()
        self.assertIn('["WORLD_TEXTURE", "CINEMATOGRAPHY_STYLE", "BOARD_RENDERING_STYLE"].map(pdAnchor)', s)
        self.assertIn("grid-template-columns: 2fr 1fr 1fr;", CSS)
        # The palette is part of the Art Direction Bible since 2026-10-17
        # (user: "I dont need palette in style anchors"): it no longer
        # travels into the anchors' row, and the Overview shows it on the
        # Bible panel.
        self.assertNotIn("anchorRow.append(palCol)", s)
        i = s.index('pdPanel("bible", "Art Direction Bible"')
        self.assertIn('class="pd-pal pd-pal-row" data-pd-anchor="COLOR_PALETTE"', s[i:i + 400])
        i = s.index('pdPanel("anchors", "Style anchors"')
        self.assertNotIn("COLOR_PALETTE", s[i:i + 300])

    def test_the_grid(self):
        self.assertIn(".pd-bento { display: grid; grid-template-columns: repeat(12, minmax(0, 1fr)); gap: 14px; }", CSS)
        for span in (12, 8, 6, 4):
            self.assertIn(f".pd-span-{span} {{ grid-column: span {span}; }}", CSS)

    def test_a_panel_is_bg_on_a_line_border(self):
        b = CSS.split("\n.pd-panel {")[1].split("}")[0]
        self.assertIn("background: var(--bg)", b)
        self.assertIn("border: 1px solid var(--line)", b)

    def test_the_anchor_picture_is_read_off_its_card_and_quoted_safely(self):
        """The url("…") a card paints would end a style="…" attribute —
        the castShot fault of 2026-09-12. Found again here in the browser."""
        s = r4()
        self.assertIn('$("[data-f=hero-shot]", hero)?.style.backgroundImage', s)
        self.assertIn('bg.replace(/"/g, "\'")', s)

    def test_cast_is_one_row(self):
        self.assertIn("const PD_CAST_ROW = 8;", r4())
        self.assertIn("cast.slice(0, PD_CAST_ROW)", r4())

    def test_it_follows_the_stage_rather_than_guessing_when(self):
        self.assertIn("new MutationObserver(pdRefresh)", r4())


class EveryPictureOpensItsPage(unittest.TestCase):
    def test_overview_pictures(self):
        s = r4()
        for attr in ("pdAnchor", "pdLang", "pdEnv", "pdChar"):
            self.assertIn(f"t.dataset.{attr}", s)

    def test_stage_pictures(self):
        self.assertIn('card.onclick = () => pdOpen("world", { kind: "env", i, name: env.name || "" });', JS)
        self.assertIn('if (!open) return pdOpen("world", { kind: "lang", i, name: w.name || "" });', JS)
        self.assertIn("if (anchorPickers[role]) return pdAnchorOpen(role);", JS)

    def test_an_item_page_keeps_the_bar_has_a_breadcrumb_and_a_filmstrip(self):
        s = r4()
        i = s.index("const pdItemPaint = async () => {")
        seg = s[i:s.index("const pdGo = ", i)]
        self.assertIn('class="pd-crumb"', seg)
        self.assertIn("&larr; ${esc(PD_LABEL[pd.tab])}", seg)
        self.assertIn('class="pd-strip"', seg)
        self.assertIn('data-f="edit">Edit</button>', seg)
        self.assertIn("openLightbox([{ src: o.pic, caption: o.name }], 0)", seg)

    def test_edit_is_the_old_door(self):
        s = r4()
        self.assertIn("if (it.kind === \"env\") return pdEnvEdit?.(o.i);", s)
        self.assertIn("pdEnvEdit = i => openEnvModal(envs[i], i, patchEnvs,", JS)

    def test_the_anchor_page_picks_through_the_one_path(self):
        s = r4()
        self.assertIn("const p = anchorPickers[it.role];", s)
        self.assertIn('<span class="pd-inuse mono">IN USE</span>', s)
        self.assertIn("p.apply(st.value);", s)
        self.assertIn('toast("Anchor changed");', s)
        # the old modal goes through the same `apply`
        self.assertIn("openStylePicker({ ...opts, styles, current: field.value.trim(), onPick: apply });", JS)


if __name__ == "__main__":
    unittest.main()
