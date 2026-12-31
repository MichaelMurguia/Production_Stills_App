"""The productions on this install: what Settings, Productions and the menu
under the name show for each, its cover, and its name."""
from __future__ import annotations

import os

from . import backup, generate, insights, paths, store

TAKEN = "You already have a production with this name."


def exists(slug: str) -> None:
    """KeyError unless it is one (the API's 404). Guards every path built
    from a slug the page sent."""
    if slug:
        paths.safe_id(slug)
        if not (paths.PROJECTS_DIR / slug).is_dir():
            raise KeyError(f"unknown production: {slug}")


def taken(name: str, but: str | None = None) -> bool:
    return any(p["name"].casefold() == name.casefold() and p["slug"] != but
               for p in paths.list_projects())


def create(name: str) -> str:
    if taken(name):
        raise FileExistsError(TAKEN)
    slug = backup.free_slug(name)
    d = paths.PROJECTS_DIR / slug
    d.mkdir(parents=True)
    store._atomic_write_json(d / "project.json",
                             {"name": name, "created_at": store.utcnow()})
    return slug


def _save(slug: str, **fields) -> None:
    """Change some of project.json; a field set to None goes."""
    base = paths._project_base(slug)
    with paths.SWITCH_LOCK:
        meta = {**backup._read_project_meta(base), **fields}
        base.mkdir(parents=True, exist_ok=True)
        store._atomic_write_json(base / "project.json",
                                 {k: v for k, v in meta.items() if v is not None})


def rename(slug: str, name: str) -> None:
    """The name only: the folder, and so every address, stays."""
    if taken(name, but=slug):
        raise FileExistsError(TAKEN)
    _save(slug, name=name)


# -------------------------------------------------------------------- covers

def pictures() -> list[dict]:
    """The approved takes of the production in view, newest first."""
    if not paths.BOARDS_DIR.exists():
        return []
    out = []
    for d in paths.BOARDS_DIR.iterdir():
        if not d.is_dir():
            continue
        try:
            takes = generate.list_candidates(d.name)
        except KeyError:
            continue
        for c in takes:
            at = d / f"{c.get('candidate_id')}.png"
            if (c.get("status") == "APPROVED" and at.exists()
                    and c.get("panel_id") not in generate.DERIVED_PANELS):
                out.append({"spec_id": d.name, "cand_id": c["candidate_id"],
                            "v": int(at.stat().st_mtime),
                            "at": str(c.get("updated_at") or c.get("created_at") or "")})
    return sorted(out, key=lambda c: (c["at"], c["cand_id"]), reverse=True)


def cover(slug: str, pics: list[dict]) -> dict | None:
    """The one chosen, while its picture is still an approved one; else the
    newest."""
    got = backup._read_project_meta(paths._project_base(slug)).get("cover") or {}
    chosen = next((p for p in pics if isinstance(got, dict)
                   and (p["spec_id"], p["cand_id"]) == (got.get("spec_id"), got.get("cand_id"))), None)
    return {**chosen, "chosen": True} if chosen else pics[0] if pics else None


def set_cover(slug: str, spec_id: str, cand_id: str) -> None:
    """With no take named, back to the newest."""
    if not cand_id:
        return _save(slug, cover=None)
    with paths.pinned(slug):
        if not any((p["spec_id"], p["cand_id"]) == (spec_id, cand_id) for p in pictures()):
            raise KeyError("That picture isn’t there any more.")
    _save(slug, cover={"spec_id": spec_id, "cand_id": cand_id})


# ----------------------------------------------------------------- the shelf

def _many(n: int, one: str) -> str:
    return f"{n} {one}{'' if n == 1 else 's'}"


def _waiting() -> int:
    """Panels with takes to look at and none approved."""
    n = 0
    for s in store.list_specs():
        by: dict[str, set] = {}
        for c in generate.list_candidates(s["specification_id"]):
            by.setdefault(str(c.get("panel_id")), set()).add(c.get("status"))
        n += sum(1 for v in by.values() if "CANDIDATE" in v and "APPROVED" not in v)
    return n


def _next(ss: dict, blockers: list[dict]) -> dict:
    """What is waiting, and the stage it waits on. One line, in the order the
    work is done."""
    pd, bd, bo = ss["production_design"], ss["breakdowns"], ss["boards"]
    if not ss["screenplay"]:
        return {"text": "Add a screenplay", "stage": "screenplay"}
    if pd["phase"] == "building":
        return {"text": "Production Design is being made", "stage": "wizard"}
    if pd["phase"] == "first":
        return {"text": "Start Production Design", "stage": "wizard"}
    if not pd["can_break_down"]:
        return {"text": {"look": "Approve the look", "worlds": "Approve the worlds",
                         "bible": "Finish the Art Bible"}.get(
                             pd["waits_for"], "Approve the look and worlds"), "stage": "wizard"}
    if pd["left"]:
        return {"text": f"{_many(pd['left'], 'thing')} left in Production Design",
                "stage": "wizard"}
    gone = sum(1 for b in blockers if b["kind"] == "CITE")
    if gone:
        return {"text": f"{_many(gone, 'breakdown')} "
                        f"{'quotes' if gone == 1 else 'quote'} lines the screenplay "
                        "no longer has", "stage": "screenplay"}
    if bd["drafts"]:
        return {"text": f"{_many(bd['drafts'], 'breakdown')} to finish", "stage": "specs"}
    if not bd["locked"]:
        return {"text": "Create the first breakdown", "stage": "specs"}
    if n := _waiting():
        return {"text": f"{_many(n, 'panel')} to review", "stage": "boards"}
    if n := bo["waiting"]:
        return {"text": f"{_many(n, 'board')} ready to export", "stage": "assembly"}
    return {"text": "Nothing waiting", "stage": "assembly", "clear": True}


def row(p: dict) -> dict:
    """One production, read against the paths in view."""
    slug = p["slug"]
    blockers = insights.blocking()
    ss = insights.stage_summary(blockers)
    broken = ss["breakdowns"]["locked"] + ss["breakdowns"]["drafts"]
    counts = ""
    if ss["screenplay"]:
        scenes = sum(g.get("scenes", 0) for g in insights.locations().get("locations", []))
        counts = f"{_many(scenes, 'scene')}, {broken or 'none'} broken down"
        if ss["panels"]["approved"]:
            counts += f", {_many(ss['panels']['approved'], 'panel')} approved"
    pics = pictures()
    return {**p, "at": counts, "script": bool(ss["screenplay"]),
            "next": _next(ss, blockers), "cover": cover(slug, pics),
            "pictures": len(pics), **_care(slug)}


def _care(slug: str) -> dict:
    return {"days_since_backup": backup.days_since_backup(slug),
            "last_backup_at": backup.last_backup_at(slug),
            "replaced_at": backup.replaced_at(slug)}


# What a closed production's row said, and the files it was read from.
_seen: dict[str, tuple] = {}


def _files(base) -> tuple:
    """Changes whenever a file under `base` is added, removed or written."""
    n = size = newest = 0
    stack = [str(base)]
    while stack:
        try:
            with os.scandir(stack.pop()) as it:
                for e in it:
                    st = e.stat(follow_symlinks=False)
                    if e.is_dir(follow_symlinks=False):
                        stack.append(e.path)
                    n, size, newest = n + 1, size + st.st_size, max(newest, st.st_mtime_ns)
        except FileNotFoundError:
            continue  # a temporary file, gone while it was being counted
    return n, size, newest


def _remembered(p: dict, cap: str) -> dict:
    """A closed production's row, read again only when its files, or the
    models it can use, have changed. Reading one is most of a second."""
    base = paths._project_base(p["slug"])
    if p["active"] or base == paths.HOME:
        return row(p)
    at = (_files(base), cap)
    if (got := _seen.get(str(base))) and got[0] == at:
        return {**got[1], **p, **_care(p["slug"])}
    out = row(p)
    _seen[str(base)] = (at, out)
    return out


def shelf(open_only: bool = False) -> list[dict]:
    """Every production, the open one first, then the newest opened. Each is
    read under its own pin, so nothing else in the app sees the sweep: it
    used to point the shared paths at each in turn, and a render running at
    that moment followed it into the wrong one (2026-12-27). One that cannot
    be read never hides the others."""
    when, cap = paths.opened(), repr(generate.capability())
    out = []
    for p in paths.list_projects():
        with paths.pinned(p["slug"]):
            try:
                r = {**p, "reading": True} if open_only and not p["active"] else _remembered(p, cap)
            except Exception as e:
                r = {**p, "at": "", "script": True, "cover": None, "pictures": 0,
                     "next": None, "error": str(e)[:200], **_care(p["slug"])}
            try:
                r["making"] = backup.rendering(p["slug"])
            except Exception:
                r["making"] = False
        meta = backup._read_project_meta(paths._project_base(p["slug"]))
        r["opened_at"] = when.get(p["slug"]) or max(
            str(meta.get("restored_at") or ""), str(meta.get("created_at") or ""))
        out.append(r)
    return sorted(out, key=lambda r: (r["active"], r["opened_at"]), reverse=True)
