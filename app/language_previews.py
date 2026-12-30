"""A picture on every design-language and environment card, before any
panel exists.

User, 2026-10-04, looking at seven cards that each said "Examples will
appear here from your panels": "This section needs to auto generate images
once an art direction bible is created. Before that, it should make
thumbnail renderings based on 'Best Guess'." Later the same day: "be
economical with image generation by rendering only small thumbnails at
first", and environments joined languages.

Each card has ONE thumbnail, rendered through the panel pipeline itself
(generate.lookdev_inputs) under the real Art Direction Bible, once the
Bible covers it (2026-10-16: the "best guess" renders before the Bible
were not the product's pipeline, so they told the director nothing).

What spends, and when, is decided HERE and nowhere else (one rule). A
thumbnail is DUE when it is missing, or when the Bible now covers it and
it is still a guess. A Bible edit makes it OUTDATED, which is stated and
offered, never spent on its own.

A thumbnail is not a reference. It is never approved, never attached to a
render, and lives in its own folder, so it can only ever be looked at.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import threading
import time
from pathlib import Path

from . import bible, generate, paths, store

ASPECT = "3:2"      # the cards are landscape and crop to cover
QUALITY = "medium"  # OpenAI only; a thumbnail does not need "high"

KINDS = {
    "language": {"field": "design_worlds", "words": "description",
                 "prefix": "", "label": "DESIGN LANGUAGE STUDY",
                 "brief": ("One establishing concept frame that shows what this "
                           "design language looks like: its architecture, "
                           "vehicles, objects, costume and materials, in its own "
                           "environment.")},
    "environment": {"field": "environments", "words": "notes",
                    "prefix": "env-", "label": "ENVIRONMENT STUDY",
                    "brief": ("One wide establishing concept frame of this "
                              "environment: its landscape or architecture, its "
                              "light and its atmosphere. No character in focus.")},
}

_busy: set[tuple[str, str]] = set()     # (production, card)
_busy_lock = threading.Lock()


class PreviewError(Exception):
    pass


def _dir() -> Path:
    return paths.DATA / "language_previews"


def _key(s: str) -> tuple[str, str]:
    """Two productions can hold a world of the same name."""
    return str(paths.DATA), s


def slug(name: str, kind: str = "language") -> str:
    s = re.sub(r"[^A-Za-z0-9]+", "-", str(name or "")).strip("-").lower()[:60]
    return (KINDS[kind]["prefix"] + s) if s else ""


def _items(kind: str) -> list[dict]:
    a = store.load_wizard_analysis() or {}
    out, seen = [], set()
    for w in a.get(KINDS[kind]["field"]) or []:
        name = str(w.get("name", "")).strip()
        s = slug(name, kind)
        if name and s and s not in seen:
            seen.add(s)
            out.append(w)
    return out


def _lookdev(item: dict, kind: str) -> tuple[str, list[dict]]:
    """The panel the pipeline would render for this card, as (prompt, refs).

    A design language is a look-development panel under its own Bible
    section; an environment is an establishing panel at one of its own
    locations under its Bible entry. Same compile, same references, same
    everything as a breakdown panel (2026-10-16)."""
    name = str(item.get("name", "")).strip()
    if kind == "language":
        return generate.lookdev_inputs(
            look_id=f"LOOKDEV-{slug(name, kind).upper()}", subject=f"{name} — design language",
            purpose=(f"Look development for the {name} design language: "
                     + KINDS[kind]["brief"][0].lower() + KINDS[kind]["brief"][1:]),
            design_languages=[name])
    locs = [str(x).strip() for x in (item.get("locations") or []) if str(x).strip()]
    return generate.lookdev_inputs(
        look_id=f"LOOKDEV-{slug(name, kind).upper()}", subject=f"{name} — environment",
        purpose=f"Establishing view of the {name} environment. " + KINDS[kind]["brief"],
        environments=[name], location=locs[0] if locs else "", board_type="LOCATION")


def _bible_covers(name: str, kind: str, text: str) -> bool:
    sections = bible.parse_sections(text)
    if kind == "language":
        key = next((k for k in sections if k.casefold() == name.casefold()), None)
        return bool(key and sections[key].strip())
    envs = bible.parse_sections(sections.get(bible.ENVIRONMENTS_SECTION, ""), level=3)
    key = next((k for k in envs if k.casefold() == name.casefold()), None)
    return bool(key and envs[key].strip())


def basis(item: dict, kind: str = "language") -> dict:
    """What this card's thumbnail is rendered FROM, right now.

    Only the real Bible (2026-10-16 — "best guess" renders before it are
    gone: they were not the pipeline). `kind` is "bible", or "" when the
    Bible does not cover this card yet. `key` is the compiled panel and
    its references: it changes exactly when the picture would."""
    name = str(item.get("name", "")).strip()
    text = bible.load_text()
    if not (name and text.strip() and _bible_covers(name, kind, text)):
        return {"kind": "", "key": "", "prompt": "", "refs": []}
    prompt, refs = _lookdev(item, kind)
    key = hashlib.sha256(json.dumps(
        {"prompt": prompt, "refs": [r.get("id", "palette-plate") for r in refs]},
        sort_keys=True).encode("utf-8")).hexdigest()
    return {"kind": "bible", "key": key, "prompt": prompt, "refs": refs}


def _record_path(s: str, base: Path | None = None) -> Path:
    return (base or _dir()) / f"{paths.safe_id(s)}.json"


def image_path(s: str, base: Path | None = None) -> Path:
    return (base or _dir()) / f"{paths.safe_id(s)}.png"


def _read_record(s: str) -> dict:
    try:
        return json.loads(_record_path(s).read_text(encoding="utf-8"))
    except (OSError, ValueError, KeyError):
        return {}


def state(item: dict, kind: str = "language", b: dict | None = None) -> dict:
    """One card's thumbnail, and whether it is DUE — the only place that
    decides a render should be spent without anyone asking."""
    name = str(item.get("name", "")).strip()
    s = slug(name, kind)
    b = b or basis(item, kind)
    rec = _read_record(s)
    have = bool(rec) and image_path(s).exists()
    if not have:
        st = "missing"
    elif rec.get("key") == b["key"]:
        st = "current"
    else:
        st = "outdated"
    chosen = bool(rec.get("chosen"))    # put back by the user: a run leaves it
    due = bool(b["kind"]) and (st == "missing"
                               or rec.get("basis") == "guess" and not chosen)
    with _busy_lock:
        busy = _key(s) in _busy
    return {
        "name": name, "slug": s, "kind": kind,
        "state": st, "due": due and not busy, "rendering": busy, "chosen": chosen,
        # Said on the card, never skipped in silence (2026-10-21): a card
        # the Bible does not cover cannot render, and says so with the fix.
        "covered": bool(b["kind"]),
        "same_as": str(item.get("same_as", "") or "").strip(),
        "previous": len(_history(s)),
        "basis": rec.get("basis", "") if have else "",
        "next_basis": b["kind"],
        "url": (f"/api/design-languages/previews/{s}.png?v={rec.get('key', '')[:12]}"
                if have else ""),
    }


def patiently(change):
    """Windows refuses to move or delete a file while anything reads it: a
    page being sent the picture, a virus scan. A paid picture must not be
    lost to that."""
    for tries in range(20):
        try:
            return change()
        except PermissionError:
            if tries == 19:
                raise
            time.sleep(.25)


def _move(a: Path, b: Path) -> None:
    patiently(lambda: os.replace(a, b))


# ------------------------------------------------------------- versions
# A redraw never destroys the picture it replaces (2026-10-21). A re-run
# redraws every thumbnail the director's changes left out of date, and it
# used to write over the old file, so a picture they liked was gone. The
# one it replaces moves to history/, and Previous puts it back.

def _history_dir(base: Path | None = None) -> Path:
    return (base or _dir()) / "history"


def _history(s: str, base: Path | None = None) -> list[Path]:
    d = _history_dir(base)
    if not d.is_dir():
        return []
    safe = paths.safe_id(s)
    # The whole name: "A--B" is another picture, not a version of "A".
    ours = re.compile(re.escape(safe) + r"--\d+-\d{3}")
    return sorted(p for p in d.glob(f"{safe}--*.png") if ours.fullmatch(p.stem))


def _keep_previous(s: str, base: Path | None = None) -> None:
    img, rec = image_path(s, base), _record_path(s, base)
    if not img.exists():
        return
    d = _history_dir(base)
    d.mkdir(parents=True, exist_ok=True)
    stamp = re.sub(r"[^0-9]", "", store.utcnow())[:14] or "0"
    n = len(_history(s, base))
    stem = f"{paths.safe_id(s)}--{stamp}-{n:03d}"
    _move(img, d / f"{stem}.png")
    if rec.exists():
        _move(rec, d / f"{stem}.json")


def swap_previous(s: str, base: Path) -> bool:
    """The newest kept picture comes back, and the current one is kept in
    its place. False when there is none."""
    hist = _history(s, base)
    if not hist:
        return False
    last = hist[-1]
    tmp = base / f".{s}-restore.png"
    _move(last, tmp)
    last_rec = last.with_suffix(".json")
    tmp_rec = base / f".{s}-restore.json"
    if last_rec.exists():
        _move(last_rec, tmp_rec)
    _keep_previous(s, base)
    _move(tmp, image_path(s, base))
    if tmp_rec.exists():
        _move(tmp_rec, _record_path(s, base))
    return True


def restore_previous(name: str, kind: str = "language") -> dict:
    """Put the picture this card had before its last redraw back. The
    current one moves to history in its place, so Previous again swaps
    them back: nothing is lost either way."""
    if kind not in KINDS:
        raise KeyError(kind)
    item = next((w for w in _items(kind)
                 if str(w.get("name", "")).strip().casefold()
                 == str(name or "").strip().casefold()), None)
    if item is None:
        raise KeyError(name)
    s = slug(item["name"], kind)
    base = _dir()
    if not _history(s, base):
        raise PreviewError(f"{item['name']} has no earlier picture.")
    with _busy_lock:
        if (key := _key(s)) in _busy:
            raise PreviewError(f"{item['name']} is rendering.")
        _busy.add(key)
    try:
        swap_previous(s, base)
        store._atomic_write_json(_record_path(s, base), {**_read_record(s), "chosen": True})
    finally:
        with _busy_lock:
            _busy.discard(key)
    return state(item, kind)


def uncovered(kind: str) -> list[str]:
    """The cards the Bible has no section for, minus any the read
    marked as the same culture as another card: those are offered a
    merge, and drafting them a section of their own would be paying to
    describe one culture twice."""
    text = bible.load_text()
    return [str(w["name"]).strip() for w in _items(kind)
            if not str(w.get("same_as", "") or "").strip()
            and not (text.strip() and _bible_covers(str(w["name"]), kind, text))]


def engine() -> str:
    return generate.image_engine()


def status() -> dict:
    eng = engine()
    return {"engine": eng,
            "size": generate.thumb_size(eng) if eng else "",
            "languages": [state(w, "language") for w in _items("language")],
            "environments": [state(e, "environment") for e in _items("environment")]}


def due(kind: str, outdated: bool = False) -> list[str]:
    """The cards to render now. `outdated` adds those whose basis moved —
    a re-run of Production Design after the director changed something. One
    they put back themselves is their choice, and is left."""
    out = []
    for st in (state(i, kind) for i in _items(kind)):
        if st["due"] or (outdated and st["state"] == "outdated" and not st.get("chosen")
                         and st["next_basis"] and not st["rendering"]):
            out.append(st["name"])
    return out


def render(name: str, kind: str = "language") -> dict:
    """Render one card's thumbnail now. Spends one small image call."""
    if kind not in KINDS:
        raise KeyError(kind)
    item = next((w for w in _items(kind)
                 if str(w.get("name", "")).strip().casefold()
                 == str(name or "").strip().casefold()), None)
    if item is None:
        raise KeyError(name)
    b = basis(item, kind)
    if not b["kind"]:
        raise PreviewError(
            f"The Art Direction Bible does not cover {item['name']} yet — "
            "every picture renders from the Bible.")
    provider = engine()
    if not provider:
        raise PreviewError("Connect an image model to render thumbnails — "
                           "Settings → AI & engines.")
    s = slug(item["name"], kind)
    with _busy_lock:
        if (key := _key(s)) in _busy:
            raise PreviewError(f"{item['name']} is already rendering.")
        _busy.add(key)
    # The folder is fixed NOW: a production switched mid-render must not
    # receive this production's picture.
    base = _dir()
    size = generate.thumb_size(provider)
    try:
        prompt, refs = b["prompt"], b["refs"]
        base.mkdir(parents=True, exist_ok=True)
        # A private temp file per render, moved into place only once the
        # picture exists: two renders can never share, or delete, one
        # another's output, and a failed render leaves the last good
        # thumbnail standing.
        fd, tmp = tempfile.mkstemp(prefix=f".{s}-", suffix=".png", dir=base)
        os.close(fd)
        tmp_p = Path(tmp)
        try:
            generate.lookdev_render(provider, prompt, refs, tmp_p, size, ASPECT, QUALITY)
            if not tmp_p.exists() or tmp_p.stat().st_size == 0:
                raise PreviewError(f"{provider} returned no image.")
            _keep_previous(s, base)
            _move(tmp_p, image_path(s, base))
        finally:
            tmp_p.unlink(missing_ok=True)
        store._atomic_write_json(_record_path(s, base), {
            "name": item["name"], "kind": kind, "basis": b["kind"], "key": b["key"],
            "provider": provider, "size": size, "aspect_ratio": ASPECT,
            "quality": QUALITY if generate.openai_image_model(provider) else "",
            "prompt": prompt,
            "references": [r.get("id", "palette-plate") for r in refs],
            "rendered_at": store.utcnow(),
        })
    finally:
        with _busy_lock:
            _busy.discard(key)
    return state(item, kind, b)
