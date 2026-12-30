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
2. That moment is drawn once in plain realism, with no style anchor at
   all: the story half of the Bible only (Time and Place, the design
   languages, the environment) and the cast's likeness and heritage. The
   production's own anchors are left out, because an example drawn under
   them is not an example of another style.
3. Every style in the library draws the SAME moment from that baseline,
   told to change only its own axis. Texture and rendering hold to the
   baseline frame; cinematography gets no frame to copy, because the
   camera is what it changes.

The pictures belong to the production (`data/anchor_plates/`). The
picker shows them before the app's template plates, which stay as the
fallback. A library can be rendered again from its picker page.
"""
from __future__ import annotations

import concurrent.futures as cf
import hashlib
import json
import re
import contextvars
import threading
from pathlib import Path

from . import bible, generate, language_previews, paths, store, style_docs

# library -> (anchor field in the interview, the axis in words, Bible
# section that states the production's own choice)
LIBS = {
    # The people are part of the world (2026-10-21: the texture reached
    # walls and ground and never clothes, so the characters stood clean
    # in a decayed world).
    "texture": ("texture", "WORLD TEXTURE",
                "the world's condition: its surfaces AND its people — the wear, "
                "dirt, repair, damage or polish of their clothing, gear, skin and hair"),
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


BASE = "_base"   # the plain-realism frame every style is drawn from

BASELINE = ("BASELINE — PLAIN REALISM\n"
            "Nothing about the look has been decided here. Everything not under test "
            "is plain and real: a photographic image, natural available light, an "
            "eye-level camera on a normal lens, surfaces as they would really be in "
            "this time and place. No stylisation, no grade, no added mood.")


def _style_block(lib: str, st: dict) -> str:
    axis, what = LIBS[lib][1], LIBS[lib][2]
    mech = "\n".join(f"- {m}" for m in st.get("mechanics") or [])
    avoid = ", ".join(st.get("avoid") or [])
    return "\n".join(x for x in [
        f"APPLY THIS {axis} — AND ONLY THIS",
        f"It decides {what}, and it overrides the baseline for that and nothing else.",
        "",
        f"{st['name'].upper()} — {str(st.get('subtitle', '')).upper()}",
        str(st.get("description", "")),
        f"Operating principle: {st['principle']}" if st.get("principle") else "",
        ("Visual mechanics:\n" + mech) if mech else "",
        str(st.get("prompt", "")).strip(),
        f"Avoid: {avoid}" if avoid else "",
    ] if x)


HOLD = ("LOCKED REFERENCE\n"
        "The attached frame is this set's baseline. Reproduce the same place, the "
        "same people, the same moment and the same framing. Change ONLY the {axis}.")

HOLD_PEOPLE = ("\nThe world texture reaches the people too: the condition of their "
               "clothes, gear, skin and hair changes with the world's.")

# Cinematography IS the framing, the lens, the staging and the light, so a
# held frame made eight grammars draw one picture (first Asteroid City run,
# 2026-10-17). Its examples get no frame to copy: the moment, the place and
# the people's likeness hold the story, and the camera is free.


def _story_context(langs: list[str], env: str) -> str:
    """The story half of the Bible ONLY: Time and Place, the design
    languages of who is in frame, the environment. Never Overall Visual
    Identity, Lighting Language, Rendering Language or Character
    Presentation — those are the style anchors, and an example drawn
    under the production's anchors is not an example of another one
    (user 2026-10-17: "Double check to see if any style anchors are
    applied before the style anchor options. There should not be.")."""
    text = bible.load_text()
    if not text:
        return ""
    sec = bible.parse_sections(text)
    parts = []
    if sec.get(bible.TIME_PLACE_SECTION):
        parts.append(bible._block(bible.TIME_PLACE_SECTION, sec[bible.TIME_PLACE_SECTION]))
    for name in langs:
        if sec.get(name):
            parts.append(bible._block(f"{name} — design language", sec[name]))
    envs = bible.parse_sections(sec.get(bible.ENVIRONMENTS_SECTION, ""), level=3)
    body = next((b for t, b in envs.items() if env and t.lower() == env.lower()), "")
    if body:
        parts.append(bible._block(f"{env} — environment", body))
    return "\n\n".join(p for p in parts if p)


def _likeness_line(lib: str) -> str:
    """What the attached portraits hold. Under WORLD TEXTURE the
    portrait's clothes are the garments only: their condition is the
    texture being shown, like every other surface (2026-10-21)."""
    if lib == "texture":
        return ("The attached portraits give each person's face, build, hair and the "
                "garments they wear ONLY. The CONDITION of those garments, their gear, "
                "skin and hair follows the world texture below, exactly as every other "
                "surface does. Never their medium, light or framing.")
    return ("The attached portraits give each person's face, build, hair and costume "
            "ONLY — never their medium, light or framing.")


def _inputs(lib: str, m: dict) -> tuple[str, list[dict]]:
    """The moment as a prompt with no style anchor in it, and the cast's
    likeness pictures. Returns (prompt head, likeness refs)."""
    from . import casting, design
    names = [str(n).strip() for n in m.get("characters") or [] if str(n).strip()]
    every = store.list_subjects()
    people, refs, langs, seen = [], [], [], set()
    for n in names:
        # The screenplay's way of naming them ("Augie" for AUGIE
        # STEENBECK), through the same matcher a panel uses.
        hits = [x for x in generate.subjects_for_object(n, every) if x["id"] not in seen]
        s = hits[0] if hits else None
        if not s:
            people.append(f"- {n}")
            continue
        seen.add(s["id"])
        if s.get("kind") == "CHARACTER":
            s = casting.ensure(s)
        her = casting.heritage_line(s) if s.get("kind") == "CHARACTER" else ""
        words = " ".join(x for x in [s.get("description", ""), *(s.get("traits") or [])] if x)
        people.append(f"- {s['name']}" + (f" — {her}" if her else "") + (f". {words}" if words else ""))
        refs += [x for x in [design.picture_for(s)] if x]
        langs += [x for x in generate.subject_languages(s) if x not in langs]
    location = str(m.get("location", "")).strip()
    a = store.load_wizard_analysis() or {}
    env = next((str(e.get("name", "")) for e in a.get("environments") or []
                if location and location in (e.get("locations") or [])), "")
    places = generate._scene_places()
    where = next((p for p in places.values() if p.get("location") == location), {})
    setting = ", ".join(x for x in [location, where.get("int_ext", ""),
                                     where.get("time_of_day", "")] if x)
    axis = LIBS[lib][1]
    head = "\n".join([
        "ONE IMAGE — 16:9, filling the canvas. No text, labels, captions, borders, "
        "panels, insets or split screen.",
        "",
        f"STYLE ANCHOR COMPARISON — {axis}",
        f"One of a set that draws the same story moment under every {axis.lower()}, "
        "so they can be compared.",
        "",
        "THE MOMENT, FROM THE SCREENPLAY",
        str(m["moment"]),
        f"Setting: {setting}" if setting else "",
        "",
        ("PEOPLE IN FRAME\n" + "\n".join(people)) if people else "",
        _likeness_line(lib) if refs else "",
        "",
        _story_context(langs, env),
        "",
        BASELINE,
    ])
    return re.sub(r"\n{3,}", "\n\n", head).strip(), refs[:3]


def render(lib: str, provider: str = "", only_missing: bool = True) -> dict:
    """Render one library's examples from its story moment."""
    if lib not in LIBS:
        raise KeyError(lib)
    m = moments().get(lib)
    if not m:
        # A production built before the moments existed has none: the
        # door asks the read for them rather than refusing (2026-10-17).
        from . import wizard
        try:
            wizard.suggest_anchors(generate.narrative_default())
        except Exception as e:  # noqa: BLE001 — stated below
            raise generate.GenerationError(
                f"Could not pick a story moment for this anchor: {e}") from e
        m = moments().get(lib)
    if not m:
        raise generate.GenerationError(
            "The screenplay read did not pick a story moment for this anchor. "
            "Draw these again to ask once more.")
    provider = provider or generate.image_engine()
    if not provider:
        raise generate.GenerationError("Connect an image model first.")
    # No anchor-conflict guard: these examples carry no anchor (2026-10-17).
    generate._require_room("these examples")
    styles = style_docs.styles(lib)
    prompt, refs = _inputs(lib, m)
    size = generate.thumb_size(provider)
    rec = _record()
    lr = rec.get(lib) or {}
    key = _moment_key(m)
    _dir(lib).mkdir(parents=True, exist_ok=True)
    if lr.get("moment_key") != key or lr.get("baseline") != "realism":
        # A new moment, or frames drawn under the production's anchors
        # (before 2026-10-17's baseline): each stays until its new one lands.
        lr = {"moment_key": key, "moment": m, "baseline": "realism", "old_base": True,
              "plates": {k: {**p, "old": True} for k, p in (lr.get("plates") or {}).items()}}
    axis = LIBS[lib][1].lower()
    lock = threading.Lock()
    likeness = generate._reference_image_paths(refs)

    def landed(st_key: str, out: Path) -> None:
        # Recorded the moment it lands, so the page shows each picture as
        # it arrives.
        with lock:
            if st_key == BASE:
                lr.pop("old_base", None)
            else:
                lr["plates"][st_key] = {"file": out.name}
            rec[lib] = lr
            _save(rec)

    def draw(st_key: str, text: str, extra: list[Path]) -> None:
        out = _dir(lib) / f"{st_key}.png"
        old = (lr.get("old_base") if st_key == BASE
               else (lr["plates"].get(st_key) or {}).get("old"))
        if only_missing and out.exists() and not old:
            landed(st_key, out)
            return
        generate._require_prompt_fits(provider, text)
        new = _dir(lib) / "_new" / out.name
        new.parent.mkdir(exist_ok=True)
        try:
            generate.render_to(provider, text, likeness + extra, size, ASPECT, new,
                               quality=SIZE_QUALITY)
            language_previews._move(new, out)
        finally:
            new.unlink(missing_ok=True)
        landed(st_key, out)

    def one(st: dict) -> None:
        text = prompt + "\n\n" + _style_block(lib, st)
        extra = []
        base_png = _dir(lib) / f"{BASE}.png"
        if lib != "cinematography" and base_png.exists():
            text = HOLD.format(axis=axis) + (HOLD_PEOPLE if lib == "texture" else "") + "\n\n" + text
            extra = [base_png]
        draw(st["key"], text, extra)

    failed = []
    out_of_credits = []
    if lib != "cinematography":
        draw(BASE, prompt + "\n\nThis is the baseline frame of the set: draw it exactly "
                            "as the baseline above says.", [])
    with cf.ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futs = {pool.submit(contextvars.copy_context().run, one, st): st for st in styles}
        for f in cf.as_completed(futs):
            try:
                f.result()
            except generate.OutOfCredits as e:
                # Nothing else will draw: stop asking, say it once.
                for other in futs:
                    other.cancel()
                out_of_credits.append(e)
            except Exception as e:  # noqa: BLE001 — recorded, the rest go on
                failed.append(f"{futs[f]['name']}: {e}"[:200])
    if out_of_credits:
        raise out_of_credits[0]
    return {"library": lib, "rendered": _drawn(lr), "failed": failed}


def _drawn(lr: dict) -> int:
    """How many show the moment of now."""
    return sum(not p.get("old") for p in (lr.get("plates") or {}).values())


def due() -> list[str]:
    """Libraries whose story moment has examples missing or out of date."""
    rec, out = _record(), []
    for lib, m in moments().items():
        lr = rec.get(lib) or {}
        if (lr.get("moment_key") != _moment_key(m) or lr.get("baseline") != "realism"
                or _drawn(lr) < len(style_docs.styles(lib))):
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
