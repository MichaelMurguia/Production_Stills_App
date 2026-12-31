"""What the install is holding, and whether there is room for the next render.

A cloud studio is one Railway service with one volume mounted at
SCREENBOARD_HOME. Takes are never upscaled, so a 4K PNG is 20–40 MB and a
production accumulates them until each is rejected AND deleted. Nothing
measured the volume, so the first sign of a full one was a 502 from the
middle of a paid render (user 2026-08-07: region repair on
HIDDEN_REPAIR_SHOP_V001 returned "[Errno 28] No space left on device").

Two jobs here: report what is used, and refuse a write that will not fit —
before the spend, not after it. The product rule is that a gate is
readable as state before it is hit.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from . import paths

# A native 4K PNG runs 20–40 MB; a render also writes a thumbnail and a
# JSON record, and the encoder needs room to work. This is the floor a
# write is allowed to start from — deliberately generous, because the
# failure it prevents costs a paid generation.
RENDER_HEADROOM = 350 * 1024 * 1024

# Below this the studio says so everywhere, not only when a render is
# attempted.
LOW_WATER = 1024 * 1024 * 1024


def usage() -> dict:
    """The disk, and what the productions on it hold."""
    total = free = 0
    try:
        du = shutil.disk_usage(paths.HOME)
        total, free = du.total, du.free
    except OSError:
        pass
    return {"total": total, "free": free,
            "low": bool(total) and free < LOW_WATER, **breakdown()}


def _tree_bytes(root: Path) -> int:
    if not root.exists():
        return 0
    n = 0
    for p in root.rglob("*"):
        try:
            if p.is_file():
                n += p.stat().st_size
        except OSError:
            continue
    return n


def _held(base: Path) -> int:
    return sum(_tree_bytes(base / top) for top in ("data", "project_state", "context"))


def each() -> dict[str, int]:
    """Bytes each production holds, by slug."""
    return {slug: _held(base) for slug, base in _productions()}


def breakdown() -> dict:
    """What fills the disk, by kind, across every production. Rejected takes
    are counted only when `clear` would really delete them."""
    kinds = dict.fromkeys(("boards", "rejected", "kept", "rest"), 0)
    each, takes = {}, 0
    for slug, base in _productions():
        boards = _tree_bytes(base / "data" / "boards")
        mine = _held(base)
        with paths.pinned(slug):
            gone = rejected()
        size = sum(n for *_, n in gone)
        takes += len(gone)
        kinds["rejected"] += size
        kinds["boards"] += boards - size
        kinds["rest"] += mine - boards
        kinds["kept"] += sum(_size(z) for z in base.glob("pre-import-*.zip"))
        each[slug] = mine
    return {"kinds": kinds, "rejected": takes, "productions": each,
            "used": sum(kinds.values())}


def _size(p: Path) -> int:
    try:
        return p.stat().st_size
    except OSError:
        return 0


def _productions() -> list[tuple[str, Path]]:
    out = [("", paths.HOME)] if (paths.HOME / "data").exists() else []
    if paths.PROJECTS_DIR.exists():
        out += [(p.name, p) for p in sorted(paths.PROJECTS_DIR.iterdir())
                if p.is_dir() and not p.name.startswith(".")]
    return out


def rejected() -> list[tuple[str, str, int]]:
    """This production's rejected takes that nothing else uses: (breakdown,
    take, bytes). One is left alone when a take that was kept was made from
    it, when a board or the scene's own image points at it, or while it is
    being edited."""
    from . import generate, revisions
    if not paths.BOARDS_DIR.exists():
        return []
    out, used = [], set(generate._READING)
    for d in sorted(p for p in paths.BOARDS_DIR.iterdir() if p.is_dir()):
        try:
            paths.safe_id(d.name)
        except KeyError:
            continue
        for r in generate.list_candidates(d.name):
            if r.get("status") != "REJECTED":
                used.update((r.get("repaired_from"), r.get("rerendered_from")))
            elif str(r.get("candidate_id", "")).startswith("CAND-"):
                cid = r["candidate_id"]
                files = [*d.glob(f"{cid}.*"), *(d / "replaced").glob(f"{cid}-*")]
                out.append((d.name, cid, sum(_size(p) for p in files)))
        used.update(k.get("candidate_id")
                    for k in revisions.load_keeps(d.name).values())
    if paths.SCENE_IMAGES_DIR.exists():
        for p in paths.SCENE_IMAGES_DIR.rglob("*.json"):
            try:
                used.add(json.loads(p.read_text(encoding="utf-8")).get("from_take"))
            except (OSError, ValueError, AttributeError):
                continue
    return [t for t in out if t[1] not in used]


def clear(what: str) -> dict:
    """Delete the rejected takes nothing uses (`rejected`), or the copies
    kept from before a replace (`kept`), in every production. A note given
    with a rejection stays: it still goes into the next prompt."""
    from . import generate
    freed = count = 0
    for slug, base in _productions():
        if what == "kept":
            for z in base.glob("pre-import-*.zip"):
                n = _size(z)
                z.unlink(missing_ok=True)
                freed, count = freed + n, count + 1
            continue
        with paths.pinned(slug):
            for spec_id, cand_id, n in rejected():
                try:
                    generate.delete_candidate(spec_id, cand_id)
                except (KeyError, generate.GenerationError, OSError):
                    continue   # approved, edited or gone since it was listed
                freed, count = freed + n, count + 1
    return {"freed": freed, "count": count}


def free_bytes() -> int:
    try:
        return shutil.disk_usage(paths.HOME).free
    except OSError:
        return 0            # unmeasurable: never block on a guess


def human(n: int) -> str:
    for unit, size in (("GB", 1 << 30), ("MB", 1 << 20), ("KB", 1 << 10)):
        if n >= size:
            return f"{n / size:.1f} {unit}"
    return f"{n} B"


class OutOfSpace(Exception):
    """Raised BEFORE a write that cannot fit, so the caller can state the
    condition instead of failing mid-render."""


def require_room(need: int = RENDER_HEADROOM, what: str = "this render") -> None:
    """Refuse a write that will not fit. Silent when the volume cannot be
    measured — an unmeasurable disk must not block the app."""
    free = free_bytes()
    if not free:
        return
    if free < need:
        raise OutOfSpace(
            f"Not enough disk space for {what}: {human(free)} free, and a "
            f"take needs room for about {human(need)}. Nothing was "
            "generated and nothing was charged. Delete rejected takes to make "
            "room. Settings, Productions, Storage has a button for it.")
