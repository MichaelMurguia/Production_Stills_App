"""A board's layout: where each picture goes, how much of it shows, and the
file that remembers it.

A layout is rows > columns > stacked pictures, every size a share of 1. The
board's own page is measured in units, 3840 x 2160 of them, whatever size is
exported. `static/boards.js` holds the same arithmetic for dragging; a test
runs both on the same boards and compares.
"""
from __future__ import annotations

import json
import math

from . import paths, revisions, store

PAGE_W, PAGE_H = 3840, 2160
X, Y = 180, 339                  # where the pictures start on the page
FIELD_W, FIELD_H = 3479, 1673    # and the room they have
LIST_W, BAND_H = 672, 190        # what a panel list and a row of swatches add
GUTTER = 36
MAX_GUTTER = 432
STYLES = ("dark", "paper", "tech")
SHOW = {"swatches": True, "panel_list": True, "materials": False}
STRIPS = ("MATERIALS", "PALETTE")


class SheetError(Exception):
    pass


# ---------------------------------------------------------------- the rows

def ids_of(rows: list[dict]) -> list[str]:
    return [k["id"] for r in rows for c in r["cols"] for k in c["cells"]]


def norm(rows: list[dict]) -> list[dict]:
    """The same rows without empty ones, and with sizes that add up to 1."""
    def shares(items, key):
        got = [max(0.0, float(i.get(key) or 0)) for i in items]
        total = sum(got)
        return [g / total for g in got] if total else [1 / len(got)] * len(got)
    out = []
    for r in rows:
        cols = [c for c in r.get("cols") or [] if c.get("cells")]
        if cols:
            out.append({"h": r.get("h"), "cols": [
                {"w": w, "cells": [{"id": str(k["id"]), "h": h} for k, h in
                                   zip(c["cells"], shares(c["cells"], "h"))]}
                for c, w in zip(cols, shares(cols, "w"))]})
    for r, h in zip(out, shares(out, "h")) if out else ():
        r["h"] = h
    return out


def only(rows: list[dict], known: set[str]) -> list[dict]:
    """The rows without the pictures not in `known`, the gaps closed."""
    return norm([{**r, "cols": [{**c, "cells": [
        k for k in c.get("cells") or [] if str(k.get("id")) in known]}
        for c in r.get("cols") or []]} for r in rows])


def rects(rows: list[dict]) -> dict[str, tuple[float, float, float, float]]:
    """Each picture's place, as shares of the room the pictures have."""
    out, y = {}, 0.0
    for r in rows:
        x = 0.0
        for c in r["cols"]:
            cy = y
            for k in c["cells"]:
                out[k["id"]] = (x, cy, c["w"], r["h"] * k["h"])
                cy += r["h"] * k["h"]
            x += c["w"]
        y += r["h"]
    return out


def arranged(ids: list[str], aspects: dict[str, float]) -> list[dict]:
    """Rows in panel order that crop the pictures least: the ones whose
    natural height is nearest the room there is."""
    n = len(ids)
    if not n:
        return []
    a = [max(0.1, min(10.0, aspects.get(i) or 16 / 9)) for i in ids]
    room = FIELD_H / FIELD_W

    def splits():
        if n <= 12:
            for bits in range(1 << (n - 1)):
                rows = [[0]]
                for i in range(1, n):
                    if bits >> (i - 1) & 1:
                        rows.append([i])
                    else:
                        rows[-1].append(i)
                yield rows
            return
        # Every split of a long list is too many to try. Rows of even width.
        for count in range(1, n + 1):
            width, rows, run = sum(a) / count, [[]], 0.0
            for i in range(n):
                if rows[-1] and len(rows) < count and run + a[i] / 2 > width:
                    rows.append([])
                    run = 0.0
                rows[-1].append(i)
                run += a[i]
            yield rows

    def cost(rows):
        tall = sum(1 / sum(a[i] for i in r) for r in rows)
        return abs(math.log(tall / room))
    best = min(splits(), key=cost)
    return norm([{"h": 1 / sum(a[i] for i in r), "cols": [
        {"w": a[i], "cells": [{"id": ids[i], "h": 1}]} for i in r]} for r in best])


# ------------------------------------------------------ what a frame shows

def window(crop: dict | None, aspect: float, w: int, h: int) -> dict:
    """The part of a picture its frame shows, as shares of the picture: the
    smallest frame-shaped part that holds the crop. The crop says what the
    user wants seen, so it grows back out when the frame changes shape."""
    c = crop or {}
    fx, fy = float(c.get("x") or 0), float(c.get("y") or 0)
    fw, fh = float(c.get("w") or 1), float(c.get("h") or 1)
    a = fw
    b = a * w / (aspect * h)
    if b < fh:
        b = fh
        a = aspect * h * b / w
    if a > 1:
        a, b = 1.0, w / (aspect * h)
    if b > 1:
        a, b = aspect * h / w, 1.0
    a, b = min(1.0, a), min(1.0, b)
    return {"x": min(1 - a, max(0.0, fx + fw / 2 - a / 2)),
            "y": min(1 - b, max(0.0, fy + fh / 2 - b / 2)), "w": a, "h": b}


def turned(crop: dict | None, aspect: float) -> float:
    """How far a straightened picture is zoomed so its corners stay filled."""
    r = abs(math.radians(float((crop or {}).get("rotate") or 0)))
    return math.cos(r) + max(aspect, 1 / aspect) * math.sin(r)


def frame(r: tuple, gutter: float) -> tuple[float, float]:
    return max(40, r[2] * FIELD_W - gutter), max(40, r[3] * FIELD_H - gutter)


def sharp(rows: list[dict], gutter: float, crops: dict, sizes: dict,
          scale: float = 1.0) -> float:
    """How far the whole layout shrinks so that no picture is enlarged at
    this export scale. 1 is not at all. Worked out each time, never stored."""
    k = 1.0
    for pid, r in rects(rows).items():
        if pid not in sizes:
            continue
        w, h = sizes[pid]
        fw, fh = frame(r, gutter)
        seen = window(crops.get(pid), fw / fh, w, h)["w"] * w
        k = min(k, seen / turned(crops.get(pid), fw / fh) / (fw * scale))
    return k


def page(size: tuple[int, int], panel_list: bool, bands: int) -> dict:
    """The page an export of this size is drawn on. Extras add to the page,
    so the pictures keep their size; a wider page gets wider margins, so the
    layout and the crops are the same at every size."""
    scale = min(size[0] / PAGE_W, size[1] / PAGE_H)
    pad = (size[0] / scale - PAGE_W) / 2
    return {"scale": scale, "x": X + pad, "pad": pad,
            "w": size[0] / scale + (LIST_W if panel_list else 0),
            "h": PAGE_H + BAND_H * bands}


def frames(rows: list[dict], gutter: float, k: float, x0: float = X) -> dict:
    """Each picture's frame on the page, in units, with the layout shrunk
    around its centre."""
    ox, oy = x0 + (1 - k) * FIELD_W / 2, Y + (1 - k) * FIELD_H / 2
    out = {}
    for pid, r in rects(rows).items():
        w, h = frame(r, gutter)
        out[pid] = (ox + (r[0] * FIELD_W + gutter / 2) * k,
                    oy + (r[1] * FIELD_H + gutter / 2) * k, w * k, h * k)
    return out


# ---------------------------------------------------------------- the file

def _record(base: str) -> dict | None:
    """The scene's saved board. Two were possible once; the newest counts."""
    hit = None
    for p in sorted(paths.SHEETS_DIR.glob("SH-*.json")):
        s = store._read_json(p, None)
        if (s and s.get("archetype") == "BOARD"
                and revisions.base_of(s.get("spec_id") or "") == base):
            hit = s
    return hit


def _from_blocks(old: dict) -> dict:
    """A board saved before 2026-12-30: its crops lived in its frames, and
    its spacing was in the pixels of whatever size the sheet had."""
    slots = [(b["frac"], s) for b in old.get("blocks") or []
             for s in b.get("slots") or [] if s.get("panel_id")]
    arr = old.get("arrangement") or {"rows": _sliced(slots)}
    look = old.get("look") or {}
    opts = look.get("options") or {}
    gutter = arr.get("gutter")
    return {
        "sheet_id": old["sheet_id"], "archetype": "BOARD",
        "spec_id": old["spec_id"], "rev": int(old.get("rev") or 0),
        "created_at": old.get("created_at"),
        "rows": arr.get("rows") or [],
        "gutter": GUTTER if gutter is None else
        round(gutter * PAGE_W / float((old.get("size") or [PAGE_W])[0])),
        "crops": {s["panel_id"]: s["crop"] for _f, s in slots
                  if _cropped(s.get("crop"))},
        "style": {"ART_BOARD": "paper", "TECH_DESIGN": "tech"}.get(
            look.get("key"), "dark"),
        "show": {**SHOW, **{new: bool(opts[was]) for was, new in (
            ("palette_strip", "swatches"), ("palette", "swatches"),
            ("spec_table", "panel_list"), ("materials", "materials"))
            if was in opts}},
    }


def _sliced(slots: list) -> list[dict]:
    """Rows for a board from before rows were stored, cut where a straight
    line crosses no picture."""
    boxes = [{"id": s["panel_id"], "x": f["x"] + s["frac"]["x"] * f["w"],
              "y": f["y"] + s["frac"]["y"] * f["h"],
              "w": s["frac"]["w"] * f["w"], "h": s["frac"]["h"] * f["h"]}
             for f, s in slots]

    def groups(items, at, size):
        items = sorted(items, key=lambda b: b[at])
        out, end = [], -1.0
        for b in items:
            if b[at] >= end - 1e-3:
                out.append([])
            out[-1].append(b)
            end = max(end, b[at] + b[size])
        return out

    def span(items, at, size):
        return (max(b[at] + b[size] for b in items)
                - min(b[at] for b in items))
    return [{"h": span(row, "y", "h"), "cols": [
        {"w": span(col, "x", "w"), "cells": [
            {"id": b["id"], "h": b["h"]}
            for b in sorted(col, key=lambda b: b["y"])]}
        for col in groups(row, "x", "w")]} for row in groups(boxes, "y", "h")]


def _cropped(c: dict | None) -> bool:
    return bool(c) and (any(abs(float(c.get(k) or 0)) > 1e-6
                            for k in ("x", "y", "rotate"))
                        or any(float(c.get(k) or 1) < 1 - 1e-6 for k in "wh"))


def load(base: str) -> dict | None:
    """The scene's saved layout, or None when the user has changed nothing."""
    s = _record(base)
    if s is None:
        return None
    return _from_blocks(s) if "blocks" in s else s


def _crop(c: dict) -> dict:
    try:
        out = {k: round(float(c[k]), 6) for k in ("x", "y", "w", "h")}
        out["rotate"] = round(float(c.get("rotate") or 0), 2)
    except (KeyError, TypeError, ValueError):
        raise SheetError("that crop could not be read")
    if not (0 <= out["x"] <= 1 and 0 <= out["y"] <= 1 and 0 < out["w"] <= 1
            and 0 < out["h"] <= 1 and -45 <= out["rotate"] <= 45):
        raise SheetError("that crop is outside the picture")
    return out


@store.writes
def save(base: str, known: set[str], change: dict) -> dict:
    """Save a whole change at once: the layout, spacing, crops and style go
    back together when the user undoes it."""
    was = load(base)
    if int(change.get("rev") or 0) != int((was or {}).get("rev") or 0):
        raise SheetConflict("This board was changed in another window.")
    try:
        rows = only(change.get("rows") or [], known)
        gutter = max(0, min(MAX_GUTTER, int(change.get("gutter", GUTTER))))
    except (KeyError, TypeError, ValueError, AttributeError):
        raise SheetError("that layout could not be read")
    ids = ids_of(rows)
    if not ids:
        raise SheetError("A board needs at least one picture.")
    if len(set(ids)) != len(ids):
        raise SheetError("A picture can be on the board only once.")
    style = change.get("style") or "dark"
    if style not in STYLES:
        raise SheetError(f"unknown style: {style}")
    show = change.get("show") or {}
    rec = {
        "sheet_id": (was or {}).get("sheet_id")
        or store.next_counter("sheet_counter", "SH"),
        "archetype": "BOARD", "spec_id": base,
        "rev": int((was or {}).get("rev") or 0) + 1,
        "created_at": (was or {}).get("created_at") or store.utcnow(),
        "updated_at": store.utcnow(),
        "rows": rows, "gutter": gutter, "style": style,
        "show": {k: bool(show.get(k, v)) for k, v in SHOW.items()},
        "crops": {pid: _crop(c) for pid, c in (change.get("crops") or {}).items()
                  if pid in known and _cropped(c)},
    }
    store._atomic_write_json(paths.SHEETS_DIR / f"{rec['sheet_id']}.json", rec)
    return rec


class SheetConflict(SheetError):
    pass


def forget_board(base: str) -> None:
    """The breakdown is gone, and its board layout with it."""
    for p in list(paths.SHEETS_DIR.glob("SH-*.json")):
        s = json.loads(p.read_text(encoding="utf-8"))
        if (s.get("archetype") == "BOARD"
                and revisions.base_of(s.get("spec_id") or "") == base):
            p.unlink()
