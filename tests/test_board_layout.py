"""The board's layout is worked out twice: app/sheet.py draws the file and
app/static/boards.js answers a drag. This runs both on the same boards, so an
export is what the page shows (product rule 44)."""
from __future__ import annotations

import _isolated  # noqa: F401 — throwaway home, no real keys

import json
import random
import shutil
import subprocess
import unittest
from pathlib import Path

from app import sheet

JS = (Path(__file__).resolve().parents[1] / "app/static/boards.js").read_text(encoding="utf-8")
LAYOUT = JS[JS.index("const boLay"):JS.index("/* end layout */")]


def js(body: str, data=None):
    code = f"{LAYOUT}\nconst data = {json.dumps(data)};\nconsole.log(JSON.stringify((() => {{{body}}})()));"
    got = subprocess.run(["node", "-"], input=code, capture_output=True, text=True,
                         encoding="utf-8", timeout=30)
    assert got.returncode == 0, got.stderr[:1500]
    return json.loads(got.stdout)


def boards(n=40):
    """Boards of every kind of shape, the same ones on every run."""
    r = random.Random(7)
    for _ in range(n):
        ids, rows = 0, []
        for _r in range(r.randint(1, 4)):
            cols = []
            for _c in range(r.randint(1, 4)):
                cells = []
                for _k in range(r.randint(1, 3)):
                    ids += 1
                    cells.append({"id": f"P{ids:02d}", "h": r.uniform(.2, 2)})
                cols.append({"w": r.uniform(.2, 2), "cells": cells})
            rows.append({"h": r.uniform(.2, 2), "cols": cols})
        rows = sheet.norm(rows)
        yield {
            "rows": rows, "gutter": r.choice([0, 24, 36, 120, 432]),
            "scale": r.choice([1, 1.0667, 1.1111]),
            "sizes": {i: [r.randint(300, 5000), r.randint(300, 5000)]
                      for i in sheet.ids_of(rows) if r.random() < .9},
            "crops": {i: {"x": .1, "y": .2, "w": r.uniform(.2, .9), "h": r.uniform(.2, .8),
                          "rotate": r.choice([0, 0, 4.5, -10])}
                      for i in sheet.ids_of(rows) if r.random() < .5}}


@unittest.skipUnless(shutil.which("node"), "node not installed")
class TheTwoAgree(unittest.TestCase):
    def test_places_windows_and_sharpness(self):
        every = list(boards())
        got = js("""return data.map(b => {
          const R = boLay.rects(b.rows);
          return { k: boLay.sharp(b.rows, b.gutter, b.crops, b.sizes, b.scale), at: Object.fromEntries(Object.entries(R).map(([id, r]) => {
            const f = boLay.frame(r, b.gutter), t = b.sizes[id] || [100, 100], v = boLay.window(b.crops[id], f.w / f.h, t[0], t[1]);
            return [id, [r.x, r.y, r.w, r.h, f.w, f.h, v.x, v.y, v.w, v.h, boLay.turned(b.crops[id]?.rotate, f.w / f.h)]];
          })) };
        });""".replace("b.crops, b.sizes, b.scale", "b.crops, Object.fromEntries(Object.entries(b.sizes).map(([i, [w, h]]) => [i, { w, h }])), b.scale"), every)
        for b, g in zip(every, got):
            self.assertAlmostEqual(g["k"], sheet.sharp(
                b["rows"], b["gutter"], b["crops"], b["sizes"], b["scale"]), 9)
            for pid, r in sheet.rects(b["rows"]).items():
                w, h = sheet.frame(r, b["gutter"])
                c = b["crops"].get(pid)
                v = sheet.window(c, w / h, *b["sizes"].get(pid, [100, 100]))
                want = [*r, w, h, v["x"], v["y"], v["w"], v["h"], sheet.turned(c, w / h)]
                for a, e in zip(g["at"][pid], want):
                    self.assertAlmostEqual(a, e, 9)

    def test_the_page_is_the_same_page(self):
        got = js("return [boLay.W, boLay.H, boLay.X, boLay.Y, boLay.FW, boLay.FH, boLay.LIST, boLay.BAND]")
        self.assertEqual(got, [sheet.PAGE_W, sheet.PAGE_H, sheet.X, sheet.Y, sheet.FIELD_W,
                               sheet.FIELD_H, sheet.LIST_W, sheet.BAND_H])

    def test_taking_a_picture_off_closes_the_gap_the_same_way(self):
        every = list(boards(20))
        got = js("return data.map(b => boLay.drop(b.rows, 'P02'))", every)
        for b, rows in zip(every, got):
            want = sheet.only(b["rows"], set(sheet.ids_of(b["rows"])) - {"P02"})
            for (i, a), (j, e) in zip(sheet.rects(rows).items(), sheet.rects(want).items()):
                self.assertEqual(i, j)
                for x, y in zip(a, e):
                    self.assertAlmostEqual(x, y, 9)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class ChangingALayout(unittest.TestCase):
    def test_no_change_loses_a_picture_or_leaves_a_gap(self):
        bad = js("""const out = [], sum = l => l.reduce((a, b) => a + b, 0);
          const whole = (was, rows, what) => {
            if (JSON.stringify(boLay.ids(was).sort()) !== JSON.stringify(boLay.ids(rows).sort())) out.push(what + " lost one");
            const area = sum(Object.values(boLay.rects(rows)).map(r => r.w * r.h));
            if (Math.abs(area - 1) > 1e-9 || Object.values(boLay.rects(rows)).some(r => !(r.w > 0 && r.h > 0))) out.push(what + " left a gap");
          };
          for (const { rows } of data) for (const id of boLay.ids(rows)) {
            whole(rows, boLay.size(rows, id, 1.14), "larger");
            whole(rows, boLay.size(rows, id, .88), "smaller");
            for (const d of "lrud") { const o = boLay.beside(rows, id, d); if (o) whole(rows, boLay.swap(rows, id, o), "move"); }
            for (const [x, y] of [[.02, .5], [.5, 0], [.4, .4], [.9, .97]]) whole(rows, boLay.put(rows, id, boLay.landing(x, y, boLay.drop(rows, id))), "drag");
          }
          for (const { rows } of data) { if (rows.length > 1) whole(rows, boLay.bar(rows, "r:0:0:0", 0, 5), "bar"); if (rows[0].cols.length > 1) whole(rows, boLay.bar(rows, "c:0:0:0", -5, 0), "bar"); }
          return [...new Set(out)];""", list(boards(15)))
        self.assertEqual(bad, [])

    def test_a_picture_lands_on_the_side_it_was_let_go(self):
        rows = [{"h": 1, "cols": [{"w": .5, "cells": [{"id": "A", "h": 1}]},
                                  {"w": .5, "cells": [{"id": "B", "h": 1}]}]}]
        got = js("""return [[.03, .5], [.47, .5], [.25, .9], [.25, .01]].map(([x, y]) =>
          boLay.ids(boLay.put(data, "C", boLay.landing(x, y, data))).join(""))""", rows)
        self.assertEqual(got, ["CAB", "ACB", "ACB", "CAB"])


if __name__ == "__main__":
    unittest.main()
