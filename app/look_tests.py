"""Try the look (2026-12-29): one cast member or one location, drawn by the
image models the user picks, before any panel is paid for.

Never both. A cast member stands alone on a plain backdrop and a location is
empty, so the look is judged on one thing. The picture still goes through the
panel pipeline (generate.lookdev_inputs, generate.lookdev_render).

    data/look_tests/<id>/test.json     what was asked, and each picture's state
    data/look_tests/<id>/<n>.png

One picture for each model. One picture proves little, because the same model
draws the same thing differently each time: Render another adds a second one
beside the first, and the user decides whether to pay for it.
"""
from __future__ import annotations

import concurrent.futures as cf
import contextvars
import hashlib
import json
import re
import shutil
import threading
from pathlib import Path

from . import (bible, casting, cinematography, design, generate, imaging, locations,
               palette_plate, paths, scenes, store, world_build, worlds)
from .validation import norm_name

KINDS = ("cast", "location")
SCRIPT_SENT = 6000      # characters of the script, for a place nobody has described
_running: set[tuple] = set()        # (production, test, picture) being drawn now
_lock = threading.Lock()


# ------------------------------------------------------------------ the store

def _root() -> Path:
    return paths.DATA / "look_tests"


def _dir(tid: str) -> Path:
    if not re.fullmatch(r"LT-\d+", str(tid)):
        raise KeyError(tid)
    return _root() / tid


def _read(tid: str) -> dict:
    t = store._read_json(_dir(tid) / "test.json", None)
    if not t:
        raise KeyError(tid)
    return t


def _save(t: dict) -> None:
    d = _dir(t["id"])
    d.mkdir(parents=True, exist_ok=True)
    store._atomic_write_json(d / "test.json", t)


def _key(tid: str, n: int) -> tuple:
    return (str(paths.DATA), tid, n)


def _drawing(tid: str = "") -> str:
    """A test of this production being drawn now, or ''."""
    here = str(paths.DATA)
    with _lock:
        return next((t for d, t, _ in sorted(_running) if d == here and tid in ("", t)), "")


@store.writes
def _change(tid: str, n: int, **now) -> None:
    t = _read(tid)
    next(p for p in t["pictures"] if p["n"] == n).update(now)
    _save(t)


# -------------------------------------------------------- the look, as a mark

def fingerprint() -> str:
    """The look these pictures are drawn in. Changing any of it marks every
    earlier test; changing it back clears the mark."""
    said = store.interview_answers()
    # A cinematography's name in the Bible is a copy of the choice, and is
    # dropped when the choice changes. The choice itself is counted here.
    parts = bible.parse_sections(bible._drop_stated_bullet(bible.load_text(), "light"))
    camera = ((cinematography.active() or {}).get("key")
              or (bible.anchor_entry("light") or {}).get("key") or said["light"])
    look = [said["texture"], camera, said["medium"], said["never"], said["notes"],
            parts.get("Rendering Language", ""), parts.get("Lighting Language", "")]
    return hashlib.sha256(json.dumps(
        [" ".join(str(x).split()) for x in look]).encode("utf-8")).hexdigest()[:16]


# ----------------------------------------------------------------- the models

def _short(label: str) -> str:
    return re.sub(r"\s*\(OpenAI\)$", "", label)


def models() -> list[dict]:
    """Every image model that can be used now, and no other."""
    every, on = generate.all_providers(), generate.image_engine()
    ids = [p for p in generate.capability()["image"].get("engines") or [] if p in every]
    names = [_short(every[p]["label"]) for p in ids]
    return [{"id": p, "label": every[p]["label"] if names.count(n) > 1 else n,
             "pictures": generate.sends_plates(p), "default": p == on}
            for p, n in zip(ids, names)]


# ---------------------------------------------------------------- the subject

def _subject(kind: str, sid: str) -> dict:
    """What is being tested: {name, person, portrait, described}."""
    if kind == "cast":
        s = store.get_subject(sid)
        if s is None:
            raise KeyError(sid)
        words = any(str(x).strip() for x in [s.get("description", ""), s.get("subtitle", ""),
                                             *(s.get("traits") or [])])
        return {"name": locations.display_name(s["name"]), "portrait": s["kind"] == "CHARACTER",
                "described": words or bool(_accepted(s))}
    if kind == "location":
        l = locations.one(sid)
        return {"name": l["name"], "portrait": False,
                "described": bool(l["scene_list"] or l["set_up"] or l["picture"])}
    raise ValueError("Test a cast member or a location")


def _accepted(subj: dict) -> list[dict]:
    return design.pictures_of(subj, {r["id"]: r for r in store.list_references()})[0]


def _inputs(kind: str, sid: str, provider: str) -> tuple[str, list[dict], bool]:
    """(the prompt, the pictures sent, whether its own pictures could be seen)."""
    return (_cast_inputs if kind == "cast" else _place_inputs)(sid, provider)


def _cast_inputs(sid: str, provider: str) -> tuple[str, list[dict], bool]:
    s = store.get_subject(sid)
    if s is None:
        raise generate.GenerationError("They are not in the cast now.")
    person, langs = s["kind"] == "CHARACTER", generate.subject_languages(s)
    style = palette_plate.collapse(store.auto_style_references(langs))
    own = generate._own_pictures(s, provider, generate.MAX_REFERENCE_IMAGES - len(style))
    who = s["name"]
    says = str(s.get("description") or "").strip()
    shot = ("One figure from the thighs up, filling the frame, turned slightly from the "
            "camera, at eye level, all of it in focus." if person else
            "The whole of it in the frame, from a three-quarter view, all of it in focus.")
    prompt, refs = generate.lookdev_inputs(
        look_id="LOOK-TEST", subject=who, board_type="ASSET", camera=shot,
        purpose=(f"A test of the production's look on {who} alone, so the "
                 + ("face, the hair and the fabric" if person else "shape and the materials")
                 + " can be judged. A plain, neutral backdrop with nothing on it: no place, "
                 "no set, no story moment. The cinematography below decides the light and "
                 "the color, not a place."
                 + (f"\n{says}\nIf that describes more than one moment, costume or condition, "
                    "show only the first, complete." if says else "")),
        required=[who + (f" — {casting.heritage_line(s)}" if casting.heritage_line(s) else "")
                  + (f" — altered body: {casting.altered(s)}" if casting.altered(s) else "")],
        design_languages=langs, subject_refs=own,
        forbidden=["Any other person" if person else "People",
                   "Scenery, a room, a landscape or any other place"])
    return prompt, refs, bool(own) or not _accepted(s)


def _place_inputs(lid: str, provider: str) -> tuple[str, list[dict], bool]:
    l = locations.one(lid)
    place, heads = locations.place_of(lid)
    has = [r for r in map(store.get_reference, place["pictures"]) if r]
    own = has[:locations.PICTURES_SENT] if generate.sends_plates(provider) else []
    # A place nobody has described is drawn from its scenes, and only from
    # what they say about the place.
    said = "" if l["set_up"] else scenes.scene_text(l["scene_list"])[:SCRIPT_SENT].strip()
    langs, envs = worlds.look_of(place["world"], place["headings"])
    prompt, refs = generate.lookdev_inputs(
        look_id="LOOK-TEST", subject=l["name"], board_type="LOCATION",
        design_languages=langs, environments=envs,
        camera="One wide view, from eye level, showing the whole place and how it is laid out.",
        purpose=f"A test of the production's look on {l['name']}. It is empty: nobody is there.",
        location=l["name"], int_ext=max(set(heads), key=heads.count) if heads else "",
        scene=("The script below is where this place appears. Take only the place from it: "
               "what it is, how it is built and what stands there. Draw none of its people "
               f"or events.\n\n{said}" if said else ""),
        place=place, subject_refs=own,
        forbidden=["People", "Characters, figures, faces or silhouettes"])
    return prompt, refs, bool(own) or not has


# ----------------------------------------------------------------- drawing it

def _aspect(provider: str, want: str) -> str:
    """The shape asked for, or the nearest one this model can draw."""
    can = (generate.GEMINI_RATIOS if provider == "gemini" else
           generate.CHAT_RATIOS if provider == "openai-chat" else
           (generate.all_providers().get(provider) or {}).get("aspect_enum"))
    can = [r for r in can or [] if re.fullmatch(r"[\d.]+:[\d.]+", str(r))]
    if not can or want in can:
        return want
    ratio = lambda r: float(r.split(":")[0]) / float(r.split(":")[1])      # noqa: E731
    return min(can, key=lambda r: abs(ratio(r) - ratio(want)))


def _maker(provider: str) -> str:
    return ("OpenAI" if provider.startswith("openai") else "Google" if provider == "gemini"
            else "OpenRouter" if provider.startswith("or:") else "fal" if provider.startswith("fal:")
            else (generate.all_providers().get(provider) or {}).get("label", "The model"))


def why(provider: str, e: Exception) -> str:
    """Why a picture failed, as a person would say it."""
    who, said = _maker(provider), " ".join(str(e).split())
    low = said.lower()
    if isinstance(e, generate.OutOfCredits):
        return f"{who} is out of credits. Add some to that account."
    if isinstance(e, generate.KeyRefused):
        return f"{who} refused its key. Update it in Settings."
    if any(m in low for m in generate._SAFETY_MARKS):
        return f"{who} declined to draw this under its content rules."
    if re.search(r"\b(429|502|503|529)\b|overloaded|too many requests|rate.?limit|unavailable", low):
        return f"{who} was too busy."
    if re.search(r"timed? ?out|timeout", low):
        return f"{who} took too long to answer."
    if re.search(r"connection|getaddrinfo|network", low):
        return f"{who} could not be reached."
    said = re.sub(r"^.{0,80}? generation failed: ", "", said) or "No picture came back."
    return said if len(said) <= 240 else said[:240].rsplit(" ", 1)[0] + "…"


def _start(tid: str, ns: list[int]) -> None:
    """Draw these pictures in the background. The caller holds the lock."""
    keys = [_key(tid, n) for n in ns]
    with _lock:
        _running.update(keys)
    try:
        with paths.pinned():
            ctx = contextvars.copy_context()
        threading.Thread(target=ctx.run, args=(_work, tid, ns, keys),
                         name=f"look-{tid}", daemon=True).start()
    except BaseException:
        with _lock:
            _running.difference_update(keys)
        raise


def _work(tid: str, ns: list[int], keys: list[tuple]) -> None:
    try:
        t = _read(tid)
        asked = {p["n"]: p["provider"] for p in t["pictures"] if p["n"] in ns}
        try:
            # Cast once, before the models start, not once in each of them.
            if t["kind"] == "cast" and set(asked.values()) != {"mock"}:
                casting.ensure(store.get_subject(t["subject"]) or {})
        except Exception as e:
            for n in ns:
                _change(tid, n, status="failed", reason=why("", e), error=str(e)[:600])
            return
        with cf.ThreadPoolExecutor(max_workers=world_build.WORKERS) as pool:
            for n in ns:
                pool.submit(contextvars.copy_context().run, _draw, t, n, asked[n])
    finally:
        with _lock:
            _running.difference_update(keys)


def _draw(t: dict, n: int, provider: str) -> None:
    out = _dir(t["id"]) / f"{n}.png"
    tmp = out.with_name(f".{n}.png")
    try:
        prompt, refs, saw = _inputs(t["kind"], t["subject"], provider)
        _change(t["id"], n, prompt=prompt, saw_references=saw)
        generate.lookdev_render(provider, prompt, refs, tmp, "1K",
                                _aspect(provider, "4:5" if t["portrait"] else "16:9"))
        if not tmp.exists() or not tmp.stat().st_size:
            raise generate.GenerationError("No picture came back.")
        tmp.replace(out)
        now = {"status": "ready", "reason": "", "created_at": store.utcnow()}
    except Exception as e:
        tmp.unlink(missing_ok=True)
        now = {"status": "failed", "reason": why(provider, e), "error": str(e)[:600]}
    _change(t["id"], n, **now)
    with _lock:
        _running.discard(_key(t["id"], n))


# ------------------------------------------------------------ what a page asks

def _held(tids: list[str] | None = None) -> tuple[list[dict], set[tuple]]:
    """The tests, and what is being drawn, as they were at one moment. What
    is being drawn is read first: a picture leaves that list only after its
    test says how it ended."""
    with paths.SWITCH_LOCK:
        with _lock:
            going = {(i, n) for d, i, n in _running if d == str(paths.DATA)}
        if tids is None:
            tids = [f.parent.name for f in _root().glob("LT-*/test.json")]
        return [_read(t) for t in tids], going


def _shape(t: dict, going: set, look: str, live: dict, there: dict) -> dict:
    """A test as the page shows it. A picture whose work died with the server
    is a failed one, never one still being drawn."""
    here, rows = there[t["kind"]], []
    for p in t["pictures"]:
        lost = p["status"] == "rendering" and (t["id"], p["n"]) not in going
        rows.append({
            "n": p["n"], "provider": p["provider"], "saw_references": p["saw_references"],
            "label": live.get(p["provider"]) or p["label"], "live": p["provider"] in live,
            "status": "failed" if lost else p["status"],
            "reason": locations.RESTARTED if lost else p["reason"],
            "url": f"/api/look-tests/{t['id']}/pictures/{p['n']}"
                   f"?t={re.sub(r'[^0-9]', '', p['created_at'])}"})
    return {**{k: t[k] for k in ("id", "kind", "subject", "name", "created_at", "portrait")},
            "earlier_look": t["look"] != look, "there": t["subject"] in here, "pictures": rows}


def _context() -> tuple[str, dict, dict]:
    return (fingerprint(), {m["id"]: m["label"] for m in models()},
            {"cast": {s["id"] for s in store.list_subjects()},
             "location": {r["id"] for r in locations.names()}})


def listing() -> dict:
    """Every test, newest first, and the models that can draw one."""
    bring_in_samples()
    found, going = _held()
    found.sort(key=lambda t: (t["created_at"], t["id"]), reverse=True)
    ctx = _context() if found else None
    return {"models": models(), "tests": [_shape(t, going, *ctx) for t in found]}


def one(tid: str) -> dict:
    (t,), going = _held([tid])
    return _shape(t, going, *_context())


def _ready_for(provider_ids: list[str]) -> dict:
    """{id: label} of the models asked for. Refuses before anything is spent."""
    live = {m["id"]: m["label"] for m in models()}
    if not provider_ids:
        raise generate.GenerationError("Choose at least one image model.")
    gone = [p for p in provider_ids if p not in live]
    if gone:
        raise generate.GenerationError(
            f"{_short((generate.PROVIDERS.get(gone[0]) or {}).get('label', gone[0]))} is not connected now.")
    if not bible.load_text().strip():
        raise generate.GenerationError("The Art Bible comes first. Every picture is drawn from it.")
    clash = bible.anchor_conflicts()
    if clash:
        raise generate.GenerationError("; ".join(clash))
    return {p: live[p] for p in live if p in provider_ids}


def _picture(n: int, provider: str, label: str) -> dict:
    return {"n": n, "provider": provider, "label": label, "status": "rendering", "reason": "",
            "saw_references": True, "prompt": "", "created_at": store.utcnow()}


@store.writes
def start(kind: str, subject: str, providers: list[str]) -> dict:
    """One picture from each model. Pressed again while one is being made, it
    changes nothing, so nothing is paid for twice."""
    busy = _drawing()
    if busy:
        return one(busy)
    about = _subject(kind, subject)
    asked = _ready_for(providers)
    if not about["described"]:
        raise generate.GenerationError(f"Nothing describes {about['name']} yet.")
    t = {"id": store.next_counter("look_test_counter", "LT"), "kind": kind, "subject": subject,
         "name": about["name"], "created_at": store.utcnow(), "look": fingerprint(),
         "portrait": about["portrait"],
         "pictures": [_picture(n, p, label) for n, (p, label) in enumerate(asked.items(), 1)]}
    _save(t)
    _start(t["id"], [p["n"] for p in t["pictures"]])
    return one(t["id"])


@store.writes
def another(tid: str, provider: str) -> dict:
    """One more from the same model, beside the first."""
    t = _read(tid)
    if _drawing():
        return one(tid)
    if t["look"] != fingerprint():
        raise generate.GenerationError("The look has changed since this test. Set it up again instead.")
    _subject(t["kind"], t["subject"])
    label = _ready_for([provider])[provider]
    at = max((i for i, p in enumerate(t["pictures"]) if p["provider"] == provider),
             default=len(t["pictures"]) - 1)
    new = _picture(max(p["n"] for p in t["pictures"]) + 1, provider, label)
    t["pictures"].insert(at + 1, new)
    _save(t)
    _start(tid, [new["n"]])
    return one(tid)


@store.writes
def retry(tid: str, n: int) -> dict:
    """Only the picture that failed."""
    t = _read(tid)
    p = next((p for p in t["pictures"] if p["n"] == n), None)
    if p is None:
        raise KeyError(f"{tid} has no picture {n}")
    with _lock:
        going = _key(tid, n) in _running
    if going or p["status"] == "ready":
        return one(tid)
    if t["look"] != fingerprint():
        raise generate.GenerationError("The look has changed since this test. Set it up again instead.")
    _subject(t["kind"], t["subject"])
    _ready_for([p["provider"]])
    p.update(status="rendering", reason="", error="")
    _save(t)
    _start(tid, [n])
    return one(tid)


def file(tid: str, n: int, size: str = "full") -> Path:
    img = _dir(tid) / f"{int(n)}.png"
    if not img.exists():
        raise KeyError(f"{tid} has no picture {n}")
    if size not in imaging.VARIANTS:
        return img
    edge, quality = imaging.VARIANTS[size]
    return imaging.variant_path(img, img.parent / size / f"{img.stem}.webp", edge, quality)


@store.writes
def delete(tid: str) -> None:
    _read(tid)
    if _drawing(tid):
        raise ValueError("It is still rendering. Delete it when the pictures are finished.")
    shutil.rmtree(_dir(tid))


# ----------------------------------------------------- the samples before this

@store.writes
def bring_in_samples() -> None:
    """The old samples, one for each model, become one test for each thing
    they showed. They were made in a look nobody recorded, so an earlier one."""
    old = paths.DATA / "samples"
    if not old.is_dir():
        return
    groups: dict[str, list] = {}
    for f in sorted(old.glob("*.json")):
        m = store._read_json(f, None) or {}
        pics = [p for p in (old / f"{f.stem}.png", old / f"{f.stem}-b.png") if p.exists()]
        if pics:
            name = str(m.get("subject") or (m.get("character") or {}).get("name") or "An earlier test")
            groups.setdefault(name, []).append((m, f.stem, pics))
    spots = {norm_name(r["name"]): r["id"] for r in locations.names()} if groups else {}
    for name, rows in groups.items():
        rows.sort(key=lambda r: str(r[0].get("created_at") or ""))
        tid = store.next_counter("look_test_counter", "LT")
        t = {"id": tid, "kind": "location", "subject": spots.get(norm_name(name), ""),
             "name": name if name != name.upper() else locations.display_name(name),
             "created_at": str(rows[0][0].get("created_at") or store.utcnow()),
             "look": "", "portrait": False, "pictures": []}
        _dir(tid).mkdir(parents=True, exist_ok=True)
        for m, provider, pics in rows:
            label = (generate.PROVIDERS.get(provider) or {}).get("label") or m.get("label") or provider
            for src in pics:
                p = {**_picture(len(t["pictures"]) + 1, provider, _short(label)), "status": "ready",
                     "prompt": str(m.get("prompt") or ""),
                     "created_at": str(m.get("created_at") or t["created_at"])}
                shutil.copy2(src, _dir(tid) / f"{p['n']}.png")
                t["pictures"].append(p)
        _save(t)
        # Each one leaves its old place only once the test that holds it is saved.
        for _, stem, pics in rows:
            for src in [*pics, old / f"{stem}.json"]:
                src.unlink(missing_ok=True)
    if not any(old.iterdir()):
        old.rmdir()
