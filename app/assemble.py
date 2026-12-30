"""Stage 05: every approved scene's board, and the files made from it.

A board always exists and is always current. What is on it comes from the
panels' approved takes each time it is read; the user's arrangement of them
is the only thing saved (sheet.py), and exporting draws a file from it
(sheet_render.py). Nothing here approves anything, and an export never holds
its breakdown.
"""
from __future__ import annotations

import errno
import json

from . import generate, looks, paths, revisions, sheet, sheet_render, store


class AssemblyError(Exception):
    pass


def check_canvas(width: int, height: int) -> None:
    """Stated bounds on an export. Unchecked values once allowed a
    60000×60000 (~10 GB) allocation."""
    if not (1024 <= width <= 8192 and 576 <= height <= 8192):
        raise AssemblyError(
            f"canvas {width}×{height} is out of range — width 1024–8192, "
            "height 576–8192.")


def heading(spec: dict) -> str:
    """The scene heading printed under the title. Empty when the breakdown
    has no setting."""
    s = spec.get("setting") or {}
    where = ". ".join(x for x in (str(s.get("int_ext") or "").strip(". "),
                                  str(s.get("location") or "").strip()) if x)
    return " – ".join(x for x in (where, str(s.get("time_of_day") or "").strip())
                      if x).upper()


# ------------------------------------------------------------- the pictures

def _size(c: dict) -> tuple[int, int]:
    return int(c.get("width") or 0), int(c.get("height") or 0)


def _panels(base: str, spec: dict) -> dict[str, dict]:
    """What each panel has to put on the board: its approved take, or what
    is missing and the picture to show meanwhile. An approved palette or
    materials strip counts as one more picture."""
    pool = revisions.qualifying_approved_by_panel(base)
    waiting: dict[str, list[dict]] = {}
    for rid in revisions.revisions_of(base):
        for c in generate.list_candidates(rid):
            if (c.get("status") not in ("APPROVED", "REJECTED")
                    and str(c.get("candidate_id", "")).startswith("CAND-")):
                waiting.setdefault(str(c.get("panel_id")), []).append(
                    {**c, "take_spec_id": rid})
    names = {str(p["id"]): str(p.get("title") or p.get("purpose") or "")
             for p in spec.get("panels") or []}
    for pid in sheet.STRIPS:
        if pid in pool["qualifying"] or pid in pool["offered"] or pid in waiting:
            names.setdefault(pid, pid.capitalize())
    out = {}
    for pid, name in names.items():
        left = waiting.get(pid) or []
        take, state = pool["qualifying"].get(pid), "ok"
        if take is None and pool["offered"].get(pid):
            take, state = pool["offered"][pid][0], "old"
        elif take is None:
            take = max(left, key=lambda c: revisions._cand_num(c["candidate_id"]),
                       default=None)
            state = "pick" if take else "none"
        w, h = _size(take) if take else (0, 0)
        out[pid] = {
            "name": name, "state": state, "waiting": len(left),
            "kept": bool(take and take.get("kept")),
            "take": {"spec_id": take["take_spec_id"],
                     "candidate_id": take["candidate_id"], "w": w, "h": h,
                     "pixels": int(take.get("pixels") or 0)}
            if take and w and h else None}
    return out


def _spec_of(any_id: str) -> tuple[str, dict, bool]:
    """(the scene, its breakdown, approved) for any id a board route gets."""
    base, structure = revisions.resolve_board_id(any_id)
    every = revisions.revisions_of(base)
    spec = store.get_spec(structure or every[-1]) if every else None
    if spec is None:
        raise KeyError(any_id)
    return base, spec, structure is not None


def _layout(base: str, panels: dict[str, dict]) -> dict:
    """The user's arrangement of the pictures there are now. A panel the
    breakdown no longer has leaves, and its gap closes; this is worked out
    on every read and saved with the user's next change."""
    saved = sheet.load(base) or {}
    gutter = saved.get("gutter")
    rows = sheet.only(saved.get("rows") or [], set(panels))
    return {
        "rev": int(saved.get("rev") or 0),
        "rows": rows or sheet.arranged(
            [p for p in panels if p not in sheet.STRIPS],
            {p: x["take"]["w"] / x["take"]["h"] for p, x in panels.items() if x["take"]}),
        "gutter": sheet.GUTTER if gutter is None else gutter,
        "style": saved.get("style") or "dark",
        "show": {**sheet.SHOW, **(saved.get("show") or {})},
        "crops": {p: c for p, c in (saved.get("crops") or {}).items() if p in panels}}


def _missing(b: dict) -> list[str]:
    return [p for p in sorted(sheet.ids_of(b["rows"]))
            if b["panels"][p]["state"] != "ok"]


def _extras(b: dict) -> tuple[bool, list[list[dict]]]:
    """What this board's style shows beside the pictures: the panel list,
    and the rows of colours and materials under them."""
    if b["style"] == "dark":
        return False, []
    return (b["style"] == "tech" and b["show"]["panel_list"],
            [x for x in (b["show"]["swatches"] and b["swatches"],
                         b["show"]["materials"] and b["materials"]) if x])


def fingerprint(b: dict) -> str:
    """Everything that shows on the board. Two boards with the same one are
    the same picture, whatever size and kind of file they were exported as."""
    from common import stable_hash
    on, (listed, bands) = sheet.ids_of(b["rows"]), _extras(b)
    return stable_hash({
        "rows": json.loads(json.dumps(b["rows"]), parse_float=lambda f: round(float(f), 4)),
        "gutter": b["gutter"], "style": b["style"], "bands": bands,
        "names": [b["panels"][p]["name"] for p in on] if listed else [],
        "crops": {p: b["crops"][p] for p in on if p in b["crops"]},
        "takes": {p: b["panels"][p]["take"] for p in on},
        "words": [b["name"], b["production"], b["heading"]]})


def board(any_id: str) -> dict:
    """One scene's board, as it is now. Reading it saves nothing."""
    base, spec, locked = _spec_of(any_id)
    panels = _panels(base, spec)
    b = {"id": base, "spec_id": str(spec["specification_id"]),
         "name": str(spec.get("subject") or base), "locked": locked,
         "production": store.project_name(), "heading": heading(spec),
         "panels": panels, "swatches": looks.swatches(spec),
         "materials": looks.materials(), **_layout(base, panels)}
    b["missing"] = _missing(b)
    b["exports"] = [_export_row(x) for x in reversed(boards_of(base))]
    b["changed"] = bool(b["exports"]) and (
        b["exports"][0]["fingerprint"] != fingerprint(b))
    return b


def _shown_ids() -> list[str]:
    """Scenes with a board: every approved breakdown, and one that is open
    for changes and has a board the user worked on."""
    seen: dict[str, None] = {}
    for m in store.list_specs():
        sid = m["specification_id"]
        base = revisions.base_of(sid)
        if base not in seen and (m["locked"] or sheet.load(base) or boards_of(base)):
            seen[base] = None
    return list(seen)


def boards() -> list[dict]:
    return [board(b) for b in _shown_ids()]


def counts() -> dict:
    """For the header: how many boards there are, how many could be exported
    now, how many of those never have been, and how many exports there are."""
    total = ready = made = waiting = 0
    for base in _shown_ids():
        _b, spec, locked = _spec_of(base)
        panels = _panels(base, spec)
        rows = _layout(base, panels)["rows"]
        total += 1
        can = locked and bool(rows) and not _missing({"rows": rows, "panels": panels})
        sent = len(boards_of(base))
        ready += can
        made += sent
        waiting += can and not sent
    return {"total": total, "ready": ready, "exported": made, "waiting": waiting}


def save(any_id: str, change: dict) -> dict:
    base, spec, _locked = _spec_of(any_id)
    sheet.save(base, set(_panels(base, spec)), change)
    return board(base)


def arrange(any_id: str, ids: list[str]) -> list[dict]:
    """The rows that crop these pictures least. Saves nothing: the page makes
    it a change like any other, so it can be undone."""
    base, spec, _locked = _spec_of(any_id)
    panels = _panels(base, spec)
    return sheet.arranged(
        [p for p in panels if p in set(ids)],
        {p: x["take"]["w"] / x["take"]["h"] for p, x in panels.items() if x["take"]})


# --------------------------------------------------------------- the exports

def boards_of(spec_id: str) -> list[dict]:
    """The scene's exports, oldest first."""
    out = []
    for rid in revisions.revisions_of(spec_id) or [spec_id]:
        d = paths.BOARDS_DIR / paths.safe_id(rid)
        for p in sorted(d.glob("BOARD-*.json")) if d.exists() else []:
            try:
                rec = store._read_json(p, None)
            except (OSError, ValueError):
                continue
            if isinstance(rec, dict):
                out.append({**rec, "dir": rid})
    return sorted(out, key=lambda b: str(b.get("candidate_id", "")))


def _export_row(rec: dict) -> dict:
    return {"id": rec.get("candidate_id"), "spec_id": rec["dir"],
            "at": rec.get("created_at"), "format": rec.get("format") or "png",
            "w": rec.get("width"), "h": rec.get("height"),
            "fingerprint": rec.get("fingerprint")}


def _export(any_id: str, board_id: str) -> tuple[dict, object]:
    rec = next((b for b in boards_of(revisions.base_of(any_id))
                if b.get("candidate_id") == board_id), None)
    if rec is None:
        raise KeyError(board_id)
    return rec, paths.BOARDS_DIR / paths.safe_id(rec["dir"])


def export_file(any_id: str, board_id: str) -> tuple[object, str]:
    """The file as it was made, and the name to save it under."""
    rec, d = _export(any_id, board_id)
    kind = rec.get("format") or "png"
    path = d / f"{paths.safe_id(board_id)}.{kind}"
    if not path.exists():
        raise KeyError(board_id)
    try:
        name = str(_spec_of(any_id)[1].get("subject") or board_id)
    except KeyError:
        name = board_id
    name = "".join(c for c in name if c.isprintable() and c not in '<>:"/\\|?*').strip(". ")
    return path, f"{name[:80] or board_id}.{kind}"


def delete_export(any_id: str, board_id: str) -> None:
    """Remove an export: the file, its picture and its record."""
    _rec, d = _export(any_id, board_id)
    for p in d.glob(f"{paths.safe_id(board_id)}.*"):
        p.unlink(missing_ok=True)
    store.append_approval_log(f"BOARD {board_id} ({any_id}) deleted.")


def face(b: dict) -> dict:
    """What the drawing needs: the board, and where each picture's file is."""
    ids = sheet.ids_of(b["rows"])
    listed, bands = _extras(b)
    files = {}
    for pid in ids:
        t = b["panels"][pid]["take"]
        files[pid] = generate.candidate_image_path(t["spec_id"], t["candidate_id"])
        if files[pid] is None:
            raise AssemblyError(f"The picture for {pid} is missing from this production’s files.")
    return {"title": b["name"], "production": b["production"], "heading": b["heading"],
            "rows": b["rows"], "gutter": b["gutter"], "style": b["style"],
            "crops": b["crops"], "files": files, "panel_list": listed, "bands": bands,
            "names": {p: b["panels"][p]["name"] for p in ids},
            "sizes": {p: (b["panels"][p]["take"]["w"], b["panels"][p]["take"]["h"])
                      for p in ids}}


def _unsaved(e: OSError) -> AssemblyError:
    return AssemblyError("The disk is full." if e.errno == errno.ENOSPC else
                         f"It could not be saved: {e.strerror or e}.")


def assemble_board(spec_id: str, width: int = 3840, height: int = 2160,
                   fmt: str = "png") -> dict:
    """Export the board as it is now: draw it, save the file and its record."""
    from common import stable_hash

    check_canvas(width, height)
    if fmt not in ("png", "pdf"):
        raise AssemblyError("The file has to be a PNG or a PDF.")
    b = board(spec_id)
    if not b["locked"]:
        raise AssemblyError("The breakdown is not approved. Approve it to export this board.")
    if not b["rows"]:
        raise AssemblyError("There is no picture on this board.")
    if b["missing"]:
        raise AssemblyError("This board still needs an approved picture for "
                            + ", ".join(b["missing"]) + ".")
    img = sheet_render.draw(face(b), (width, height))
    ids = sheet.ids_of(b["rows"])
    d = paths.BOARDS_DIR / paths.safe_id(b["id"])
    try:
        board_id = store.next_counter("board_counter", "BOARD")
        d.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise _unsaved(e)
    record = {
        "candidate_id": board_id, "kind": "assembled_board", "panel_id": "BOARD",
        "specification_id": b["spec_id"], "base_id": b["id"],
        "spec_hash": stable_hash(store.get_spec(b["spec_id"])),
        # Never shown and never approved: an export must not hold its
        # breakdown (store.approved_outputs).
        "status": "CANDIDATE",
        "format": fmt, "width": img.width, "height": img.height,
        "style": b["style"], "show": b["show"], "gutter": b["gutter"],
        "rows": b["rows"], "crops": {p: c for p, c in b["crops"].items() if p in ids},
        "panels_used": {p: b["panels"][p]["take"]["candidate_id"] for p in ids},
        "takes": {p: b["panels"][p]["take"] for p in ids},
        "provenance": {p: {"spec_id": b["panels"][p]["take"]["spec_id"],
                           "from_revision": revisions.revision_of(
                               b["panels"][p]["take"]["spec_id"]),
                           "kept": b["panels"][p]["kept"]} for p in ids},
        "fingerprint": fingerprint(b), "created_at": store.utcnow()}
    try:
        # The picture is kept beside a PDF too: it is what the page opens.
        img.save(d / f"{board_id}.png", "PNG")
        if fmt == "pdf":
            img.save(d / f"{board_id}.pdf", "PDF", resolution=300, quality=95)
        store._atomic_write_json(d / f"{board_id}.json", record)
    except OSError as e:
        for p in d.glob(f"{board_id}.*"):
            p.unlink(missing_ok=True)
        raise _unsaved(e)
    return record
