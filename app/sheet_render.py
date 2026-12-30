"""Draws a board as a picture: what `static/boards.js` shows, at full size.

Every number is in the page's own units (sheet.PAGE_W across) and is scaled
once, here. A picture is only ever made smaller.
"""
from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from . import sheet, store

INK = {
    "dark": {"bg": "#131418", "ink": "#e8e5dd", "dim": "#a9a69e", "line": "#d8a24a"},
    "paper": {"bg": "#ece4d2", "ink": "#28221a", "dim": "#5f5545", "line": "#a6763a"},
    "tech": {"bg": "#101216", "ink": "#e2e6eb", "dim": "#a2abb6", "line": "#5ea0d0",
             "grid": "#1a1e24"},
}
_FONT = Path(__file__).resolve().parent / "static" / "fonts" / "Archivo.woff2"


def _font(px: float, weight: int = 400) -> ImageFont.FreeTypeFont:
    f = ImageFont.truetype(str(_FONT), max(6, round(px)))
    f.set_variation_by_axes([weight])
    return f


def title_size(title: str) -> float:
    """Long names are set smaller, so they stay on the page."""
    n = len(title)
    return 104 if n <= 46 else max(60.0, min(92.0, 92 * 58 / n))


def list_step(n: int) -> float:
    """The room each line of the panel list gets."""
    return min(172.0, (sheet.FIELD_H - 6) / max(n, 1))


def _shorten(text: str, font, width: float) -> str:
    if font.getlength(text) <= width:
        return text
    while text and font.getlength(text.rstrip() + "…") > width:
        text = text[:-1]
    return text.rstrip() + "…"


def _lines(text: str, font, width: float, most: int) -> list[str]:
    out: list[str] = []
    for word in text.split():
        if out and font.getlength(f"{out[-1]} {word}") <= width:
            out[-1] += " " + word
        elif len(out) < most:
            out.append(word)
        else:
            out[-1] += " " + word
    return [_shorten(ln, font, width) for ln in out]


def _picture(path: Path, crop: dict | None, w: int, h: int) -> Image.Image:
    """The part of the picture this frame shows, straightened, at the
    frame's size or smaller."""
    with Image.open(path) as im:
        im = im.convert("RGB")
    aspect = w / h
    seen = sheet.window(crop, aspect, im.width, im.height)
    turn = float((crop or {}).get("rotate") or 0)
    if not turn:
        x, y = seen["x"] * im.width, seen["y"] * im.height
        pw, ph = seen["w"] * im.width, seen["h"] * im.height
        w, h = min(w, max(1, round(pw))), min(h, max(1, round(ph)))
        return im.resize((w, h), Image.LANCZOS, box=(
            x, y, min(im.width, x + pw), min(im.height, y + ph)))
    # Brought to the frame's scale first, then turned around the middle of
    # what shows, so the turn itself neither enlarges nor aliases.
    f = min(1.0, w * sheet.turned(crop, aspect) / (seen["w"] * im.width))
    cx = (seen["x"] + seen["w"] / 2) * im.width * f
    cy = (seen["y"] + seen["h"] / 2) * im.height * f
    small = im.resize((max(1, round(im.width * f)), max(1, round(im.height * f))),
                      Image.LANCZOS)
    r = math.radians(turn)
    c, s = math.cos(r), math.sin(r)
    return small.transform((w, h), Image.AFFINE, (
        c, s, cx - c * w / 2 - s * h / 2,
        -s, c, cy + s * w / 2 - c * h / 2), Image.BICUBIC)


def _sample(canvas: Image.Image, ref: str, box: tuple, line: str) -> None:
    """A strip of a material sample. One smaller than its strip sits in the
    middle of it at its own size."""
    ImageDraw.Draw(canvas).rectangle((*box[:2], box[2] - 1, box[3] - 1), outline=line)
    path = store.reference_image_path(ref, "md")
    if not path:
        return
    try:
        with Image.open(path) as im:
            im = im.convert("RGB")
    except OSError:
        return
    w, h = box[2] - box[0], box[3] - box[1]
    f = min(1.0, max(w / im.width, h / im.height))
    im = im.resize((max(1, round(im.width * f)), max(1, round(im.height * f))),
                   Image.LANCZOS)
    left, top = max(0, (im.width - w) // 2), max(0, (im.height - h) // 2)
    im = im.crop((left, top, min(im.width, left + w), min(im.height, top + h)))
    canvas.paste(im, (box[0] + (w - im.width) // 2, box[1] + (h - im.height) // 2))


def draw(b: dict, size: tuple[int, int]) -> Image.Image:
    """`b` is assemble.face(): what is on the board and where its files are."""
    pg = sheet.page(size, b["panel_list"], len(b["bands"]))
    s, x0 = pg["scale"], pg["x"]
    W, H = round(pg["w"] * s), round(pg["h"] * s)
    ink = INK[b["style"]]
    canvas = Image.new("RGB", (W, H), ink["bg"])
    d = ImageDraw.Draw(canvas)

    def px(v):
        return round(v * s)

    def text(x, y, words, unit, fill, *, weight=400, width=None, line=1.15,
             right=False):
        """Text as CSS sets it: centred in a line `line` times its size."""
        f = _font(unit * s, weight)
        if width:
            words = _shorten(words, f, width * s)
        up, down = f.getmetrics()
        base = y * s + (line * unit * s - up - down) / 2 + up
        d.text((x * s, base), words, font=f, fill=fill,
               anchor="rs" if right else "ls")

    if ink.get("grid"):
        step, wide = pg["w"] * 0.025 * s, max(1, round(s * 2))
        for i in range(math.ceil(W / step)):
            d.rectangle((round(i * step), 0, round(i * step) + wide - 1, H), fill=ink["grid"])
        for i in range(math.ceil(H / step)):
            d.rectangle((0, round(i * step), W, round(i * step) + wide - 1), fill=ink["grid"])

    title = b["title"].upper()
    right = pg["w"] - x0
    text(x0, 72, title, title_size(title), ink["ink"], width=right - x0)
    room = right - x0
    text(x0, 228, b["production"].upper(), 56, ink["dim"], width=room * .36)
    if b["heading"]:
        text(right, 228, b["heading"], 56, ink["dim"], width=room * .6, right=True)
    d.rectangle((px(x0), px(312), px(right), px(312 + pg["w"] * .0016)), fill=ink["line"])

    k = sheet.sharp(b["rows"], b["gutter"], b["crops"], b["sizes"], s)
    for pid, (x, y, w, h) in sheet.frames(b["rows"], b["gutter"], k, x0).items():
        at = (px(x), px(y))
        canvas.paste(_picture(b["files"][pid], b["crops"].get(pid),
                              max(1, px(x + w) - at[0]), max(1, px(y + h) - at[1])), at)
        if b["style"] == "tech":
            unit = pg["w"] * .0135
            f, em = _font(unit * s), pg["w"] * .005
            tag = f.getlength(pid) / s + 2 * em
            tall = unit * 1.2 + pg["w"] * .004
            d.rectangle((px(x + w - tag), px(y), px(x + w) - 1, px(y + tall)), fill="#101216")
            text(x + w - tag + em, y + pg["w"] * .002, pid, unit, "#e2e6eb", line=1.2)

    cell = sheet.FIELD_W / 6
    for row, band in enumerate(b["bands"]):
        for i, item in enumerate(band):
            x, y = x0 + i * cell, 2062 + row * sheet.BAND_H
            box = (px(x), px(y), px(x + cell - 12), px(y + pg["w"] * .021))
            if "hex" not in item:
                _sample(canvas, item["id"], box, ink["dim"])
            else:
                d.rectangle((*box[:2], box[2] - 1, box[3] - 1), fill=item["hex"])
            text(x, y + pg["w"] * .025, item["name"], 50, ink["ink"],
                 width=cell - 12, line=1.2)

    if b["panel_list"]:
        ids = sorted(sheet.ids_of(b["rows"]))
        step, x = list_step(len(ids)), x0 + sheet.FIELD_W + 56
        unit = min(50.0, step * .62)
        f = _font(unit * s)
        for i, pid in enumerate(ids):
            y = 345 + i * step
            text(x, y, pid, unit, ink["ink"], weight=600, line=1.2)
            said = _lines(b["names"].get(pid, ""), f, 560 * .82 * s, 2 if step > 150 else 1)
            for n, ln in enumerate(said):
                text(x + 560 * .18, y + n * unit * 1.2, ln, unit, ink["ink"], line=1.2)
            low = y + max(1, len(said)) * unit * 1.2 + min(pg["w"] * .006, step * .12)
            d.rectangle((px(x), px(low), px(x + 560), px(low) + max(1, round(2 * s)) - 1),
                        fill=ink["dim"])
    return canvas
