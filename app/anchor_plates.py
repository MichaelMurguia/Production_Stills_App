"""Style anchor examples drawn from the story.

User, 2026-10-17: "During the production design first draft of all the
images, I want the style anchors World Texture, Cinematography, and Board
Rendering to use story content - but it needs to populate all the example
images. Like the World Texture would need to choose an image and then
render various examples of that one image with all different world
textures applied to the scene/subject. Similar to what it is now, but
generated from story content."

So, per anchor library:

1. The second read (`wizard.suggest_anchors`) picks ONE moment from the
   screenplay that shows that axis well: a place, who is there, what is
   happening.
2. That moment is rendered under the style the production has chosen
   (or the first style), through the real panel pipeline.
3. Every other style in the library renders the SAME moment with that
   first frame attached as the reference, told to change only its axis.
   Without the reference, five renders draw five different scenes and the
   picker compares nothing.

The pictures belong to the production (`data/anchor_plates/`). The
picker shows them before the app's template plates, which stay as the
fallback. A library can be rendered again from its picker page.
"""
from __future__ import annotations

import concurrent.futures as cf
import hashlib
import json
import threading
from pathlib import Path

from . import bible, generate, paths, store, style_docs

# library -> (anchor field in the interview, the axis in words, Bible
# section that states the production's own choice)
LIBS = {
    "texture": ("texture", "WORLD TEXTURE", "the world's surface condition"),
    "cinematography": ("light", "CINEMATOGRAPHY", "how the camera tells the moment"),
    "rendering": ("medium", "BOARD RENDERING STYLE", "the medium the board is painted in"),
}
SIZE_QUALITY = "medium"
WORKERS = 3
ASPECT = "16:9"


def _dir(lib: str) -> Path:
    return paths.DATA / "anchor_plates" / lib


def _record_path() -> Path:
    return paths.DATA / "anchor_plates" / "plates.json"


def _record() -> dict:
    try:
        return json.loads(_record_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(rec: dict) -> None:
    _record_path().parent.mkdir(parents=True, exist_ok=True)
    store._atomic_write_json(_record_path(), rec)


def moments() -> dict:
    """The story moment for each library, from the second read's cache.
    {} when the read has not run or did not pick one."""
    from . import wizard
    cache = store._read_json(wizard._proposal_cache_path(), {}) or {}
    show = ((cache.get("result") or {}).get("showcase")) or {}
    return {lib: show[lib] for lib in LIBS if isinstance(show.get(lib), dict)
            and str(show[lib].get("moment", "")).strip()}


def _moment_key(m: dict) -> str:
    return hashlib.sha256(json.dumps(m, sort_keys=True).encode()).hexdigest()[:16]


def _base_style(lib: str, styles: list[dict]) -> dict:
    field = LIBS[lib][0]
    chosen = bible.anchor_entry(field) if field in bible.ANCHORS else {}
    if chosen:
        hit = next((s for s in styles if s.get("key") == chosen.get("key")), None)
        if hit:
            return hit
    return styles[0]


def _style_block(lib: str, st: dict) -> str:
    axis, what = LIBS[lib][1], LIBS[lib][2]
    mech = "\n".join(f"- {m}" for m in st.get("mechanics") or [])
    avoid = ", ".join(st.get("avoid") or [])
    return "\n".join(x for x in [
        f"COMPARISON PLATE — {axis}",
        f"This frame shows {what}. Render it under the {axis.lower()} below, IN PLACE "
        f"of the {axis.lower()} the Bible states. Every other rule above stands: the "
        "time and place, the design languages, the cast, the palette.",
        "",
        f"{st['name'].upper()} — {str(st.get('subtitle', '')).upper()}",
        str(st.get("description", "")),
        f"Operating principle: {st['principle']}" if st.get("principle") else "",
        ("Visual mechanics:\n" + mech) if mech else "",
        f"Avoid: {avoid}" if avoid else "",
    ] if x is not None)


HOLD = ("LOCKED REFERENCE\n"
        "The attached frame is this comparison's locked frame. Reproduce the same "
        "place, the same people, the same moment, the same framing and the same light "
        "where the style allows. Change ONLY the {axis}.")

# Cinematography IS the framing, the lens, the staging and the light, so
# holding those made eight grammars draw one picture (the first Asteroid
# City run, 2026-10-17: six of eight near-identical). The story stays; the
# camera is free.
HOLD_CAMERA = ("LOCKED REFERENCE\n"
               "The attached frame shows this comparison's place, people and moment. "
               "Keep exactly those: the same location, the same people in the same "
               "costumes, the same event. Everything the camera decides is yours to "
               "change, as the cinematography below directs: where the camera stands, "
               "the lens, the framing, the staging, the depth and the light. Do NOT "
               "copy the reference's framing or composition.")


def _inputs(lib: str, m: dict) -> tuple[str, list[dict]]:
    from . import casting
    names = [str(n).strip() for n in m.get("characters") or [] if str(n).strip()]
    subjects = {s["name"].casefold(): s for s in store.list_subjects()}
    cast, refs = [], []
    for n in names:
        s = subjects.get(n.casefold())
        if not s:
            cast.append(n)
            continue
        if s.get("kind") == "CHARACTER":
            s = casting.ensure(s)
        her = casting.heritage(s) if s.get("kind") == "CHARACTER" else ""
        cast.append(s["name"] + (f" — {her}" if her else ""))
        r = [store.get_reference(x) for x in s.get("ref_ids") or []]
        refs += [x for x in r if x and x.get("status") != "REJECTED"][-1:]
    location = str(m.get("location", "")).strip()
    a = store.load_wizard_analysis() or {}
    env = next((str(e.get("name", "")) for e in a.get("environments") or []
                if location and location in (e.get("locations") or [])), "")
    places = generate._scene_places()
    where = next((p for p in places.values() if p.get("location") == location), {})
    return generate.lookdev_inputs(
        look_id=f"ANCHOR-{lib.upper()}", subject=str(m["moment"])[:120],
        purpose=str(m["moment"]), required=cast or None,
        environments=[env] if env else [], location=location,
        int_ext=where.get("int_ext", ""), time_of_day=where.get("time_of_day", ""),
        scene=str(m["moment"]), subject_refs=refs[:3])


def render(lib: str, provider: str = "", only_missing: bool = True) -> dict:
    """Render one library's examples from its story moment."""
    if lib not in LIBS:
        raise KeyError(lib)
    m = moments().get(lib)
    if not m:
        raise generate.GenerationError(
            "The screenplay read has not picked a story moment for this anchor yet. "
            "Run production design.")
    provider = provider or generate.image_engine()
    if not provider:
        raise generate.GenerationError("Connect an image model first.")
    # The same guards as lookdev_render; the held reference is a file of
    # this module's own, so render_to is called directly below.
    clash = bible.anchor_conflicts()
    if clash:
        raise generate.GenerationError("; ".join(clash) + ". Re-draft the Bible, or set "
                                       "the anchor back — every picture renders FROM the Bible.")
    generate._require_room("these examples")
    styles = style_docs.styles(lib)
    base = _base_style(lib, styles)
    prompt, refs = _inputs(lib, m)
    size = generate.thumb_size(provider)
    rec = _record()
    lr = rec.get(lib) or {}
    key = _moment_key(m)
    _dir(lib).mkdir(parents=True, exist_ok=True)
    if lr.get("moment_key") != key:
        # A new moment: the old frames show another scene, so they go.
        for f in _dir(lib).glob("*.png"):
            f.unlink(missing_ok=True)
        lr = {"moment_key": key, "moment": m, "plates": {}}
    lr["base"] = base["key"]
    axis = LIBS[lib][1].lower()
    lock = threading.Lock()

    def landed(st: dict, out: Path) -> None:
        # Recorded the moment it lands, so the page shows each picture as
        # it arrives (user 2026-10-17: the examples did not appear — they
        # were recorded only once the whole library had finished).
        with lock:
            lr["plates"][st["key"]] = {"file": out.name, "base": st is base}
            rec[lib] = lr
            _save(rec)

    def one(st: dict, held: Path | None) -> None:
        out = _dir(lib) / f"{st['key']}.png"
        if only_missing and out.exists():
            # A frame already drawn for this moment — including one an
            # interrupted build drew but never recorded.
            landed(st, out)
            return
        text = prompt + "\n\n" + _style_block(lib, st)
        extra = []
        if held and held.exists():
            hold = HOLD_CAMERA if lib == "cinematography" else HOLD.format(axis=axis)
            text = hold + "\n\n" + text
            extra = [held]
        generate._require_prompt_fits(provider, text)
        generate.render_to(provider, text, generate._reference_image_paths(refs) + extra,
                           size, ASPECT, out, quality=SIZE_QUALITY)
        landed(st, out)

    failed = []
    one(base, None)
    base_png = _dir(lib) / f"{base['key']}.png"
    rest = [st for st in styles if st is not base]
    # Three at once once the base exists: each holds only to the base.
    with cf.ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futs = {pool.submit(one, st, base_png): st for st in rest}
        for f in cf.as_completed(futs):
            try:
                f.result()
            except Exception as e:  # noqa: BLE001 — recorded, the rest go on
                failed.append(f"{futs[f]['name']}: {e}"[:200])
    return {"library": lib, "rendered": len(lr["plates"]), "failed": failed}


def due() -> list[str]:
    """Libraries whose story moment has examples missing or out of date."""
    rec, out = _record(), []
    for lib, m in moments().items():
        lr = rec.get(lib) or {}
        if lr.get("moment_key") != _moment_key(m) or len(lr.get("plates") or {}) < len(
                style_docs.styles(lib)):
            out.append(lib)
    return out


def manifest() -> dict:
    """{style key: url} for every story example this production has."""
    out = {}
    for lib, lr in _record().items():
        for k, p in (lr.get("plates") or {}).items():
            f = _dir(lib) / p["file"]
            if f.exists():
                v = hashlib.sha1(str(f.stat().st_mtime_ns).encode()).hexdigest()[:8]
                out[k] = f"/api/anchor-plates/{lib}/{p['file']}?v={v}"
    return out


def moment_words() -> dict:
    return {lib: m.get("moment", "") for lib, m in moments().items()}
