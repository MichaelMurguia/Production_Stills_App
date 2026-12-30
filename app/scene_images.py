"""The picture on a breakdown's scene card (2026-12-28).

One per breakdown, made from the scene's own details through the panel
pipeline (generate.lookdev_inputs). It is only ever looked at: it is never
a take, never approved, counted, put on a board or attached to a render,
and it lives in its own folder so nothing can mistake it for one.

It starts by itself once, when a breakdown is created. After that only a
click makes another. Editing the scene marks it stale and spends nothing.

The user can also show an approved panel here instead (choose). That is a
copy: the take is only read, and changing it later changes nothing here.
"""
from __future__ import annotations

import contextvars
import os
import shutil
import tempfile
import threading
from pathlib import Path

from . import bible, design, generate, imaging, locations, paths, scenes, store, worlds
from . import language_previews as kept     # the versions helpers live there

RATIOS = ("21:9", "16:9", "3:2")            # the first one the engine has
SIZE = "2K"
RESTARTED = "The app restarted while the image was being made."

_running: dict[tuple[str, str], object] = {}
_lock = threading.RLock()      # start() asks for the status while holding it


def _key(spec_id: str) -> tuple[str, str]:
    return str(paths.SCENE_IMAGES_DIR), paths.safe_id(spec_id)


def _image(spec_id: str) -> Path:
    return kept.image_path(spec_id, paths.SCENE_IMAGES_DIR)


def _record(spec_id: str) -> dict:
    return store._read_json(kept._record_path(spec_id, paths.SCENE_IMAGES_DIR), {}) or {}


def _last_run(spec_id: str) -> Path:
    """{"reason": why the last one failed}, or {} while one is being made."""
    return paths.SCENE_IMAGES_DIR / "runs" / f"{paths.safe_id(spec_id)}.json"


def _small(spec_id: str) -> list[Path]:
    """The small copies the page is shown."""
    return [paths.SCENE_IMAGES_DIR / s / f"{paths.safe_id(spec_id)}.webp"
            for s in imaging.VARIANTS]


def _drop(*files: Path) -> None:
    for p in files:
        kept.patiently(lambda: p.unlink(missing_ok=True))


def _spec(spec_id: str) -> dict:
    spec = store.get_spec(paths.safe_id(spec_id))
    if spec is None:
        raise KeyError(spec_id)
    return spec


# ------------------------------------------------------ what it is made from

def inferred(spec: dict) -> dict:
    """The Bible sections a sheet that names none of its own falls to: its
    location's world, else the ones its words name."""
    langs, envs = (None, []) if locations._own_look(spec) else locations.look(spec, {})
    got = bible.infer_selection(" ".join(str(x) for x in
        [spec.get("subject", ""), spec.get("render_intent", "")]
        + [f"{p.get('title', '')} {p.get('purpose', '')} "
           f"{' '.join(p.get('required_objects', []))}"
           for p in spec.get("panels", [])]))
    return {**got, **({"design_languages": langs} if langs else {}),
            **({"environments": envs} if envs else {})}


def _environment(location: str, place: dict | None = None) -> list[str]:
    """The environment Production Design gave this location: its world's,
    else a guess from the name."""
    if place:
        mine = worlds.look_of(place["world"], [*place["headings"], location])[1]
        if mine:
            return mine
    loc = location.strip().lower()
    envs = [(str(e.get("name", "")), [str(x).lower() for x in e.get("locations") or []])
            for e in (store.load_wizard_analysis() or {}).get("environments") or []]
    if not loc:
        return []
    return ([n for n, at in envs if n and loc in at]
            or [n for n, at in envs if n and any(x and (x in loc or loc in x) for x in at)])[:1]


def details(spec: dict) -> dict:
    """Everything about the scene that the picture shows. Panels are not in
    it, so editing one never makes the picture out of date."""
    s = spec.get("setting") or {}
    place = _place(spec)
    said = spec.get("question_answers") or {}
    return {
        **{k: str(spec.get(k) or "").strip() for k in ("subject", "scene", "render_intent")},
        **{k: str(s.get(k) or "").strip()
           for k in ("int_ext", "location", "time_of_day", "atmosphere")},
        "forbidden_elements": [str(x) for x in spec.get("forbidden_elements") or []],
        "question_answers": {str(q): str(a).strip() for q, a in said.items() if str(a).strip()},
        "design_languages": spec.get("design_languages"),
        "environments": spec.get("environments"),
        # Only once there is something to say, or every picture made before
        # locations could be set up would call itself out of date.
        **({"place": locations.stamp(place)} if place else {}),
    }


def _place(spec: dict) -> dict | None:
    p = locations.for_panel(spec, {})
    return p if p and (p["set_up"] or p["only"] or p["named"]) else None


def _settled(spec: dict) -> dict:
    d = details(spec)
    if d["design_languages"] is None:
        d["design_languages"] = inferred(spec)["design_languages"]
    if d["environments"] is None:
        d["environments"] = _environment(d["location"], locations.for_panel(spec, {}))
    return d


def _stale(spec: dict, made_from: dict) -> bool:
    # A field the sheet leaves to be inferred is not a change to it.
    now = details(spec)
    return (any(v is not None and v != made_from.get(k) for k, v in now.items())
            or bool(made_from.get("place")) and "place" not in now)


def _speakers(spec_id: str) -> list[dict]:
    """One reference for each character who speaks in the linked scenes. A
    name that fits two of the cast is nobody: the wrong face is worse."""
    cast = [(c, set(bible._name_tokens(c["name"])) or {c["name"].lower()})
            for c in store.list_subjects() if c.get("kind") == "CHARACTER"]
    out, seen = [], set()
    for scene in scenes.of_spec(spec_id):
        for who in scene["speakers"]:
            words = set(bible._name_tokens(who)) or {who.lower()}
            fits = [c for c, names in cast if words <= names]
            if len(fits) != 1 or fits[0]["id"] in seen:
                continue
            seen.add(fits[0]["id"])
            out += [r for r in [design.picture_for(fits[0])] if r]
    return out


def _ratio(engine: str) -> str:
    can = {a["id"] for a in generate.aspect_catalog() if engine in a["engines"]}
    return next((r for r in RATIOS if r in can), "16:9")


# ------------------------------------------------------------- making one

def start(spec_id: str) -> dict:
    """Make one in the background. Asked again while one is being made, it
    changes nothing, so two tabs cannot pay twice."""
    _spec(spec_id)
    engine = generate.image_engine()
    if not engine:
        raise generate.GenerationError("No AI model connected")
    key, mine = _key(spec_id), object()
    with _lock:
        if key in _running:
            return status(spec_id)
        _running[key] = mine
    try:
        _last_run(spec_id).parent.mkdir(parents=True, exist_ok=True)
        store._atomic_write_json(_last_run(spec_id), {"started": store.utcnow()})
        with paths.pinned():        # a plain thread does not inherit the production
            ctx = contextvars.copy_context()
        threading.Thread(target=ctx.run, args=(_make, spec_id, engine, key, mine),
                         name=f"scene-image-{spec_id}", daemon=True).start()
    except BaseException:
        _finish(key, mine)
        raise
    return status(spec_id)


def _finish(key, mine) -> None:
    with _lock:
        if _running.get(key) is mine:
            del _running[key]


def _make(spec_id: str, engine: str, key, mine) -> None:
    try:
        reason = ""
        try:
            _render(spec_id, engine, key, mine)
        except Exception as e:
            reason = str(e).strip() or "The AI service stopped responding"
        with _lock:
            if _running.get(key) is not mine:
                return              # the breakdown was deleted meanwhile
            if reason:
                store._atomic_write_json(_last_run(spec_id), {"reason": reason})
            else:
                _drop(_last_run(spec_id))
    finally:
        _finish(key, mine)


def _render(spec_id: str, engine: str, key, mine) -> None:
    spec = _spec(spec_id)
    d, base = _settled(spec), paths.SCENE_IMAGES_DIR
    place = _place(spec)
    there = [store.get_reference(x) for x in
             (place["pictures"] if place and place["set_up"] else [])[:locations.PICTURES_SENT]]
    prompt, refs = generate.lookdev_inputs(
        # Its own name: under the breakdown's, it would inherit P01's rejections.
        look_id=f"SCENE-{spec_id}", subject=d["subject"],
        purpose="One wide establishing frame of this whole scene: the place, its "
                "light and what is happening in it.",
        design_languages=d["design_languages"], environments=d["environments"],
        location=d["location"], int_ext=d["int_ext"], time_of_day=d["time_of_day"],
        atmosphere=d["atmosphere"], scene=d["scene"], render_intent=d["render_intent"],
        forbidden=d["forbidden_elements"], answers=d["question_answers"],
        board_type=str(spec.get("board_type") or "SCENE"), place=place,
        subject_refs=_speakers(spec_id) + there)
    ratio = _ratio(engine)
    fd, name = tempfile.mkstemp(prefix=f".{spec_id}-", suffix=".png", dir=base)
    os.close(fd)
    tmp = Path(name)
    try:
        generate.lookdev_render(engine, prompt, refs, tmp, SIZE, ratio)
        if not tmp.stat().st_size:
            raise generate.GenerationError("The AI service returned no image")
        with _lock:
            if _running.get(key) is not mine or store.get_spec(spec_id) is None:
                return
            kept._keep_previous(spec_id, base)
            kept._move(tmp, _image(spec_id))
            _drop(*_small(spec_id))
            store._atomic_write_json(kept._record_path(spec_id, base), {
                "prompt": prompt, "engine": engine,
                "model": generate.all_providers()[engine]["model"],
                "made_at": store.utcnow(), "size": SIZE, "aspect_ratio": ratio,
                "references": [r.get("id", "palette-plate") for r in refs],
                "made_from": d})
    finally:
        _drop(tmp)


# ------------------------------------------------------------ reading it

def status(spec_id: str) -> dict:
    spec, rec, img = _spec(spec_id), _record(spec_id), _image(spec_id)
    run = store._read_json(_last_run(spec_id), {}) or {}
    with _lock:
        busy = _key(spec_id) in _running
    have = img.exists()
    reason = "" if busy or not run else run.get("reason") or RESTARTED
    return {
        "status": "generating" if busy else "failed" if reason
                  else "ready" if have else "none",
        "reason": reason,
        "stale": have and "made_from" in rec and _stale(spec, rec["made_from"]),
        "from_take": rec.get("from_take", "") if have else "",
        "engine": bool(generate.image_engine()),
        "url": url(spec_id),
    }


def url(spec_id: str) -> str:
    img = _image(spec_id)
    return (f"/api/specs/{spec_id}/scene-image/file?v={img.stat().st_mtime_ns}"
            if img.exists() else "")


def file(spec_id: str, size: str = "full") -> Path:
    _spec(spec_id)
    img = _image(spec_id)
    if not img.exists():
        raise KeyError(spec_id)
    if size not in imaging.VARIANTS:
        return img
    edge, quality = imaging.VARIANTS[size]
    return imaging.variant_path(img, img.parent / size / f"{img.stem}.webp", edge, quality)


def choose(spec_id: str, cand_id: str) -> dict:
    """Show an approved panel's picture. The one it replaces stays on disk
    (history/), with no button for it (2026-12-29). Choosing the one already
    shown changes nothing."""
    spec = _spec(spec_id)
    take = generate.get_candidate(spec_id, cand_id)
    src = generate.candidate_image_path(spec_id, cand_id)
    if take is None or src is None:
        raise KeyError(cand_id)
    if (take.get("status") != "APPROVED"
            or take.get("panel_id") not in [p["id"] for p in spec.get("panels", [])]):
        raise ValueError("Only an approved panel can be the scene image")
    base = paths.SCENE_IMAGES_DIR
    made = {"from_take": take["candidate_id"], "panel_id": take["panel_id"],
            "pixels": take.get("pixels", 0)}
    fd, name = tempfile.mkstemp(prefix=f".{spec_id}-", suffix=".png", dir=base)
    os.close(fd)
    tmp = Path(name)
    try:
        shutil.copyfile(src, tmp)
        with _lock:
            if _key(spec_id) in _running:
                raise ValueError("A new scene image is being made")
            now = _record(spec_id)
            if not (_image(spec_id).exists() and all(now.get(k) == v for k, v in made.items())):
                kept._keep_previous(spec_id, base)
                kept._move(tmp, _image(spec_id))
                store._atomic_write_json(kept._record_path(spec_id, base),
                                         {**made, "made_at": store.utcnow()})
            _drop(*_small(spec_id), _last_run(spec_id))
    finally:
        _drop(tmp)
    return status(spec_id)


def follow(old: str, new: str) -> None:
    """A revision became part of `new`. Its picture is the newer one, so it
    takes the place of the one there, which is kept."""
    base = paths.SCENE_IMAGES_DIR
    with _lock:
        _running.pop(_key(old), None)
        for p in kept._history(old, base):
            stamp, n = p.stem.rsplit("-", 2)[-2:]
            to = p
            while to.exists():
                to = p.with_name(f"{paths.safe_id(new)}--{stamp}-{int(n):03d}.png")
                n = int(n) + 1
            kept._move(p, to)
            if p.with_suffix(".json").exists():
                kept._move(p.with_suffix(".json"), to.with_suffix(".json"))
        if _image(old).exists():
            kept._keep_previous(new, base)
            kept._move(_image(old), _image(new))
            rec = kept._record_path(old, base)
            if rec.exists():
                kept._move(rec, kept._record_path(new, base))
            _drop(*_small(new), _last_run(new))
        _drop(_last_run(old), *_small(old))


def delete(spec_id: str) -> None:
    """The breakdown is gone, and its pictures with it. One still being
    made is dropped when it arrives."""
    base = paths.SCENE_IMAGES_DIR
    with _lock:
        _running.pop(_key(spec_id), None)
        old = kept._history(spec_id, base)
        _drop(*old, *(p.with_suffix(".json") for p in old), _image(spec_id),
              kept._record_path(spec_id, base), _last_run(spec_id), *_small(spec_id))
