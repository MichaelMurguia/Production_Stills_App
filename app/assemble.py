"""Stage 05 — judging whether a scene's approved panels are ready, and
assembling the board when they are.

Since SHEET_SYSTEM_PLAN a board is a sheet with the BOARD archetype:
the packing functions live in sheet.py (aliased below under their old
names) and the pixels come from sheet_render.render_sheet — one renderer,
so the stage-05 preview, the composer preview and the export cannot
drift. This module keeps what stage 05 is for: slot readiness, the
never-upscale gate, assembly, board records, the spec hash. Its public
signature, AssemblyError cases and /api/specs/{id}/assemble are unchanged;
the letterbox-and-flag fallback is preserved via allow_letterbox=True
(ruling R2 — sheets themselves never letterbox).
"""
from __future__ import annotations

import json

from . import generate, looks, paths, revisions, sheet, sheet_render, store

# The packing functions moved to sheet.py (SHEET_SYSTEM_PLAN §2) so boards
# and sheets share one layout implementation. Aliased under their old names
# — geometry and callers unchanged.
from .sheet import (GUTTER, LABEL_H,                 # noqa: F401
                    aspect_rects as _aspect_rects,
                    grid_rects as _grid_rects,
                    layout_rects as _layout_rects)


class AssemblyError(Exception):
    pass


def _arranged_sheet(spec_id: str) -> dict | None:
    """The UNIT's arranged BOARD sheet, if the user has arranged one.
    Once it exists it IS the board's layout truth (user 2026-08-13):
    the slot map reports it and assembly renders it — the packer only
    speaks for never-arranged boards. Matching is by BASE (one board per
    unit, 2026-08-13): a legacy pair of sheets — one per revision —
    resolves to the newest sheet id; the older stays inert on disk."""
    if not paths.SHEETS_DIR.exists():
        return None
    base = revisions.base_of(spec_id)
    hit = None
    for p in sorted(paths.SHEETS_DIR.glob("SH-*.json")):
        s = json.loads(p.read_text(encoding="utf-8"))
        if (s.get("archetype") == "BOARD"
                and revisions.base_of(s.get("spec_id") or "") == base
                and s.get("arrangement")):
            hit = s["sheet_id"]  # sorted glob: the last match is newest
    return sheet.get_sheet(hit) if hit else None


def boards_of(spec_id: str) -> list[dict]:
    """The unit's assembled boards, oldest first."""
    out = []
    for rid in revisions.revisions_of(spec_id) or [spec_id]:
        d = paths.BOARDS_DIR / paths.safe_id(rid)
        if d.exists():
            out += [json.loads(p.read_text(encoding="utf-8"))
                    for p in sorted(d.glob("BOARD-*.json"))]
    return sorted(out, key=lambda b: str(b.get("candidate_id", "")))


def _takes(placed: dict[str, tuple[str, str]]) -> dict[str, dict]:
    """Each panel's take and its picture count, as a board records them:
    replacing a picture keeps the take's id and counts `pixels` up."""
    return {pid: {"spec_id": sid, "candidate_id": cid,
                  "pixels": int((generate.get_candidate(sid, cid) or {})
                                .get("pixels") or 0)}
            for pid, (sid, cid) in placed.items()}


def changed_since(board: dict) -> list[str]:
    """Panels whose picture is no longer the one on this board. A board
    from before takes were recorded names none."""
    out = []
    for pid, t in (board.get("takes") or {}).items():
        rec = generate.get_candidate(t["spec_id"], t["candidate_id"])
        if rec is None or int(rec.get("pixels") or 0) != t["pixels"]:
            out.append(pid)
    return out


def _arranged_print(view: dict) -> str:
    """Everything the renderer is given, and each take's pixels: two boards
    with the same print are the same picture."""
    from common import stable_hash
    return stable_hash({
        **{k: view.get(k) for k in ("size", "style", "blocks", "dress",
                                    "dress_masthead")},
        "heading": [view["masthead"].get(k) for k in ("title", "subject")],
        "takes": _takes(_placed(view))})


def _placed(view: dict) -> dict[str, tuple[str, str]]:
    return {s["panel_id"]: (str(s.get("spec_id")), s["candidate_id"])
            for _b, s in sheet._iter_slots(view)
            if s.get("panel_id") and s.get("candidate_id")}


def _packed_print(spec: dict, variant: str, width: int, height: int,
                  rects: dict, takes: dict) -> str:
    from common import stable_hash
    return stable_hash({
        "variant": variant, "canvas": [width, height], "takes": takes,
        "heading": [spec.get("subject"), _slug(spec), spec.get("mode"),
                    spec.get("specification_id")],
        "panels": [[p["id"], p.get("title") or p.get("purpose", "")]
                   for p in spec.get("panels", [])],
        "rects": {pid: list(r) for pid, r in rects.items()}})


def _assembled_as(base: str, variant: str, slots: list[dict],
                  print_of) -> str | None:
    """The board this map would make again, if there is one. A board from
    before prints were recorded is compared by layout and takes."""
    boards = boards_of(base)
    if not boards:
        return None
    now = print_of()
    takes = {s["panel_id"]: s["candidate_id"] for s in slots
             if s["candidate_id"]}
    for b in boards:
        if (b["fingerprint"] == now if b.get("fingerprint") else
                (b.get("layout_variant") or "aspect") == variant
                and (b.get("panels_used") or {}) == takes):
            return b["candidate_id"]
    return None


def _on_canvas(rec: dict, width: int, height: int) -> dict:
    """The arranged sheet as it is drawn. Dress is additive: the panel field
    keeps the requested width×height exactly, and a look extends the page
    around it."""
    return looks.dressed(dict(rec, size=[width, height],
                              size_source="CHOSEN"))


def _arranged_slot_map(spec_id: str, spec: dict, rec: dict,
                       width: int, height: int) -> dict:
    # The map mirrors the ROOM (corrected 2026-08-13): dress is additive
    # — the dressed page grows around the panel field, panel pixels and
    # verdicts are identical bare and dressed, so the raw arrangement is
    # the honest map and a look never makes the map disagree with the
    # room the user just arranged.
    cwf, chf, cxf, cyf = sheet._content_rect_fracs(rec)
    base = revisions.base_of(spec_id)
    keeps = revisions.load_keeps(base)
    floors: dict[str, int] = {}
    slots = []
    for b in rec.get("blocks", []):
        bf = b["frac"]
        for s in b.get("slots", []):
            if not s.get("panel_id"):
                continue
            f = s["frac"]
            ax = cxf + (bf["x"] + f["x"] * bf["w"]) * cwf
            ay = cyf + (bf["y"] + f["y"] * bf["h"]) * chf
            aw = f["w"] * bf["w"] * cwf
            ah = f["h"] * bf["h"] * chf
            cand_id = s.get("candidate_id")
            # The slot's OWN spec_id — the load-bearing cross-revision
            # lookup (one board per unit, 2026-08-13): a seated take may
            # live in any revision's directory.
            take_spec = s.get("spec_id") or spec_id
            cand = generate.get_candidate(take_spec, cand_id) if cand_id else None
            have = ((int(cand.get("width") or 0), int(cand.get("height") or 0))
                    if cand else (0, 0))
            pid = s["panel_id"]
            from_rev = revisions.revision_of(take_spec)
            floor = floors.setdefault(
                pid, revisions.panel_revision_floor(base, pid))
            kept = keeps.get(pid, {}).get("candidate_id") == cand_id
            if not cand:
                status = "NO_CANDIDATE"
            elif cand.get("status") != "APPROVED":
                status = "UNAPPROVED"
            elif from_rev < floor and not kept:
                # The panel was revised after this take was approved —
                # the seat is stale until re-rendered or explicitly kept.
                status = "STALE_APPROVAL"
            else:
                shown, need = sheet.shown_pixels(rec, b, s, have)
                status = ("TOO_SMALL" if (shown[0] + 1 < need[0]
                                          or shown[1] + 1 < need[1]) else "OK")
            panel = next((p for p in spec.get("panels", [])
                          if p.get("id") == pid), {})
            slots.append({
                "panel_id": pid,
                "title": panel.get("title") or panel.get("purpose", ""),
                "x": ax, "y": ay, "w": aw, "h": ah,
                "slot_width": int(aw * width),
                "slot_height": int(ah * height),
                "status": status,
                "candidate_id": cand_id,
                "candidate_width": have[0] or None,
                "candidate_height": have[1] or None,
                "allocation_percent": None,
                "take_spec_id": take_spec if cand else None,
                "from_revision": from_rev if cand else None,
                "kept": kept,
                **({"offered_candidate_id": cand_id,
                    "offered_from_revision": from_rev}
                   if status == "STALE_APPROVAL" else {}),
            })
    not_ready = [s for s in slots if s["status"] != "OK"]
    return {
        "spec_id": base,
        "base_id": base,
        "structure_spec_id": spec.get("specification_id"),
        "canvas": {"width": width, "height": height},
        "locked": store.spec_locked(str(spec.get("specification_id"))),
        "board_type": str(spec.get("board_type") or "LOCATION").upper(),
        "layout_variant": "arranged",
        "derived_strip": [],
        "slots": slots,
        "benched": (rec.get("arrangement") or {}).get("bench") or [],
        "assembled_as": _assembled_as(
            base, "arranged", slots,
            lambda: _arranged_print(_on_canvas(rec, width, height))),
        "ready": not not_ready,
        "assemblable": all(s["status"] in ("OK", "TOO_SMALL") for s in slots),
        "not_ready": [{"panel_id": s["panel_id"], "status": s["status"]}
                      for s in not_ready],
    }


def _assemble_arranged(spec_id: str, spec: dict, rec: dict,
                       width: int, height: int) -> dict:
    from common import stable_hash

    look = rec.get("look")
    # The artifact's size is whatever the dressed page came to.
    view = _on_canvas(rec, width, height)
    # Gate at the sheet's own size, as always (the letterbox contract
    # allows smaller renders); additive dress makes dressed and bare
    # verdicts identical, so the raw record is the same gate.
    gate = sheet.readiness(rec)
    if not gate["ready"]:
        raise AssemblyError(
            "the arranged board blocks assembly: "
            + "; ".join(f"{e['kind']} {e.get('slot_id', '')}".strip()
                        for e in gate["blocked"]))
    warnings: list[str] = []
    board = sheet_render.render_sheet(view, 1.0, allow_letterbox=True,
                                      warnings=warnings)
    used: dict[str, str] = {}
    rects: dict[str, list[float]] = {}
    provenance: dict[str, dict] = {}
    out_w, out_h = board.width, board.height
    cwf, chf, cxf, cyf = sheet._content_rect_fracs(view)
    base = revisions.base_of(spec_id)
    keeps = revisions.load_keeps(base)
    for b in view.get("blocks", []):
        bf = b["frac"]
        for s in b.get("slots", []):
            if not (s.get("panel_id") and s.get("candidate_id")):
                continue
            pid = s["panel_id"]
            used[pid] = s["candidate_id"]
            take_spec = str(s.get("spec_id") or spec_id)
            provenance[pid] = {
                "spec_id": take_spec,
                "from_revision": revisions.revision_of(take_spec),
                "kept": keeps.get(pid, {}).get("candidate_id")
                == s["candidate_id"]}
            f = s["frac"]
            rects[pid] = [
                (cxf + (bf["x"] + f["x"] * bf["w"]) * cwf) * out_w,
                (cyf + (bf["y"] + f["y"] * bf["h"]) * chf) * out_h,
                f["w"] * bf["w"] * cwf * out_w,
                f["h"] * bf["h"] * chf * out_h,
            ]
    board_id = store.next_counter("board_counter", "BOARD")
    d = paths.BOARDS_DIR / paths.safe_id(base)
    d.mkdir(parents=True, exist_ok=True)
    board.save(d / f"{board_id}.png", "PNG")
    record = {
        "candidate_id": board_id,
        "kind": "assembled_board",
        "specification_id": str(spec.get("specification_id") or spec_id),
        "base_id": base,
        "spec_hash": stable_hash(spec),
        "panel_id": "BOARD",
        "status": "CANDIDATE",
        "width": out_w,
        "height": out_h,
        "layout_variant": "arranged",
        "look": look,
        "panels_used": used,
        "takes": _takes(_placed(view)),
        "fingerprint": _arranged_print(view),
        "provenance": provenance,
        "rects": rects,
        "warnings": warnings,
        "created_at": store.utcnow(),
    }
    store._atomic_write_json(d / f"{board_id}.json", record)
    return record


def _latest_approved_by_panel(spec_id: str) -> dict[str, dict]:
    """The unit's qualifying take per panel — across every revision of the
    base, floor-gated, newest wins, keeps honored (one board per unit,
    2026-08-13). Records ride annotated take_spec_id / from_revision /
    kept so every consumer can state provenance."""
    return revisions.qualifying_approved_by_panel(
        revisions.base_of(spec_id))["qualifying"]


def _slug(spec: dict) -> str:
    """The header's setting line — slugline discipline carried onto the board."""
    btype = str(spec.get("board_type") or "LOCATION").upper()
    if btype == "ASSET":
        return "ASSET BOARD"
    if btype == "MASTER":
        return "MASTER BOARD"
    s = spec.get("setting") or {}
    place = f"{s.get('int_ext', '')}. {s.get('location', '')}".strip(". ").strip()
    tod = str(s.get("time_of_day", "")).strip().upper()
    slug = " — ".join(x for x in [place, tod] if x)
    if btype == "LIGHTING_STUDY":
        return f"LIGHTING STUDY · {slug}" if slug else "LIGHTING STUDY"
    return slug


def check_variant(spec: dict, variant: str | None) -> str:
    """Layout variants are presentation grammar (director's 2026-07-29
    ruling): they rearrange how approved work hangs on the canvas and are
    recorded on the board record — the spec is never touched. 'aspect'
    (the default since 2026-07-31) lays slots out at the takes' own aspect
    ratios; 'allocation' is the sheet-allocation hero grammar that was the
    old default; 'grid' is the equal-comparison grammar; 'hero:<panel>'
    leads with that panel."""
    v = (variant or "default").strip()
    if v == "default":
        return "aspect"
    if v in ("aspect", "allocation", "grid"):
        return v
    if v.startswith("hero:"):
        pid = v[5:]
        if any(p.get("id") == pid for p in spec.get("panels", [])):
            return v
        raise AssemblyError(f"unknown hero panel: {pid}")
    raise AssemblyError(f"unknown layout variant: {v}")


def check_canvas(width: int, height: int) -> None:
    """Stated bounds on the board canvas. Unchecked query values once
    allowed a 60000×60000 (~10 GB) allocation — and tiny heights make the
    aspect solver find no feasible row partition at all."""
    if not (1024 <= width <= 8192 and 576 <= height <= 8192):
        raise AssemblyError(
            f"canvas {width}×{height} is out of range — width 1024–8192, "
            "height 576–8192.")


def _variant_rects(spec: dict, alloc: dict[str, float],
                   aspects: dict[str, float], variant: str,
                   x0: int, y0: int, w: int,
                   h: int) -> dict[str, tuple[int, int, int, int]]:
    panels = spec.get("panels", [])
    btype = str(spec.get("board_type") or "LOCATION").upper()
    if btype == "LIGHTING_STUDY" or variant == "grid":
        return _grid_rects(panels, x0, y0, w, h)
    if variant == "aspect":
        # The aspect solver scores every contiguous row partition —
        # 2^(n-1) of them. Past a dozen panels that's the dashboard's hot
        # path stalling for seconds; the grid is the honest fallback.
        if len(panels) > 12:
            return _grid_rects(panels, x0, y0, w, h)
        return _aspect_rects(panels, aspects, x0, y0, w, h)
    hero_id = variant[5:] if variant.startswith("hero:") else None
    return _layout_rects(panels, alloc, x0, y0, w, h, hero_id)


def _board_frame(spec: dict, spec_id: str, width: int,
                 height: int) -> tuple[dict, tuple[int, int, int, int]]:
    """The ephemeral BOARD sheet every stage-05 surface measures against,
    and its content rect — sheet_render.content_rect is the single
    geometry authority, so preview and board never drift."""
    eph = {"sheet_id": "", "archetype": "BOARD", "style": sheet.BOARD_STYLE,
           "medium": "SCREEN", "size": [width, height],
           "size_source": "CHOSEN", "spine": False,
           "masthead": {"title": str(spec.get("subject", spec_id)),
                        "subject": "", "binding": None},
           "blocks": []}
    return eph, sheet_render.content_rect(eph, width, height)


def slot_map(spec_id: str, width: int = 3840, height: int = 2160,
             variant: str | None = None) -> dict:
    """The board's slot geometry BEFORE any pixels are spent, with a verdict
    per slot: OK, UNAPPROVED (candidates but none approved), TOO_SMALL
    (approved render smaller than its slot in both dimensions — it would
    need upscaling, which never happens), NO_CANDIDATE. Mirrors
    assemble_board's exact geometry so the preview is honest."""
    check_canvas(width, height)
    # One board per unit (2026-08-13): any revision id resolves to the
    # base; the newest LOCKED revision defines the structure. The base id
    # is also R1's spec id, so never read the "unit" through get_spec(base)
    # — always through the resolved structure spec.
    base, structure_id = revisions.resolve_board_id(spec_id)
    all_revs = revisions.revisions_of(base)
    if not all_revs:
        raise KeyError(spec_id)
    spec = store.get_spec(structure_id or all_revs[-1])
    if spec is None:
        raise KeyError(spec_id)
    # An arranged board IS the layout truth — the map reports it, with
    # verdicts judged the way the renderer will draw it.
    arranged = _arranged_sheet(base)
    if arranged is not None:
        return _arranged_slot_map(base, spec, arranged, width, height)
    variant = check_variant(spec, variant)

    qmap = revisions.qualifying_approved_by_panel(base)
    approved, offered = qmap["qualifying"], qmap["offered"]
    have: dict[str, dict] = {}
    for rid in all_revs:
        for c in generate.list_candidates(rid):
            if c.get("candidate_id", "").startswith("CAND-"):
                have[c["panel_id"]] = c

    alloc = {lp["id"]: float(lp.get("allocation_percent", 0))
             for lp in spec.get("layout", {}).get("panels", [])}
    # The aspect variant reads each panel's take geometry — approved take
    # first, else the latest take, else 16:9 until one exists.
    aspects = {pid: int(c["width"]) / int(c["height"])
               for pid, c in {**have, **approved}.items()
               if int(c.get("width") or 0) and int(c.get("height") or 0)}

    _eph, (inner_x, inner_y, inner_w, inner_h) = _board_frame(
        spec, spec_id, width, height)
    derived = [pid for pid in ("MATERIALS", "PALETTE") if pid in approved]
    if derived:
        inner_h -= max(220, int(inner_h * 0.16)) + GUTTER

    btype = str(spec.get("board_type") or "LOCATION").upper()
    panels = spec.get("panels", [])
    rects = _variant_rects(spec, alloc, aspects, variant,
                           inner_x, inner_y, inner_w, inner_h)

    slots = []
    for panel in panels:
        pid = panel["id"]
        rx, ry, rw, rh = rects[pid]
        img_h = rh - LABEL_H
        cand = approved.get(pid)
        status = "NO_CANDIDATE"
        cw = ch = None
        cand_id = None
        extra: dict = {}
        if cand:
            cand_id = cand["candidate_id"]
            cw = int(cand.get("width") or 0)
            ch = int(cand.get("height") or 0)
            # Cover-crop policy: filling the slot needs BOTH dimensions at
            # native size — a shortfall in either means letterboxing.
            status = "TOO_SMALL" if (cw < rw or ch < img_h) else "OK"
            extra = {"take_spec_id": cand.get("take_spec_id"),
                     "from_revision": cand.get("from_revision"),
                     "kept": bool(cand.get("kept"))}
        elif pid in offered:
            # Approved once, but the panel was revised since — offered,
            # not seated: "approved against R(m) — re-render or keep".
            off = offered[pid][0]
            status = "STALE_APPROVAL"
            extra = {"offered_candidate_id": off["candidate_id"],
                     "offered_from_revision": off["from_revision"]}
        elif pid in have:
            cand_id = have[pid]["candidate_id"]
            status = "UNAPPROVED"
        slots.append({
            "panel_id": pid,
            "title": panel.get("title") or panel.get("purpose", ""),
            "x": rx / width, "y": ry / height,
            "w": rw / width, "h": img_h / height,
            "slot_width": rw, "slot_height": img_h,
            "status": status,
            "candidate_id": cand_id,
            "candidate_width": cw, "candidate_height": ch,
            "allocation_percent": alloc.get(pid),
            **extra,
        })

    not_ready = [s for s in slots if s["status"] != "OK"]
    return {
        "spec_id": base,
        "base_id": base,
        "structure_spec_id": spec.get("specification_id"),
        "canvas": {"width": width, "height": height},
        "locked": structure_id is not None,
        "board_type": btype,
        "layout_variant": variant,
        "derived_strip": derived,
        "slots": slots,
        "benched": [],
        "assembled_as": _assembled_as(
            base, variant, slots, lambda: _packed_print(
                spec, variant, width, height, rects, _takes(
                    {pid: (str(c["take_spec_id"]), c["candidate_id"])
                     for pid, c in approved.items()
                     if pid in rects or pid in derived}))),
        "ready": not not_ready,
        "assemblable": all(s["status"] in ("OK", "TOO_SMALL") for s in slots),
        "not_ready": [{"panel_id": s["panel_id"], "status": s["status"]}
                      for s in not_ready],
    }


def assemble_board(spec_id: str, width: int = 3840, height: int = 2160,
                   variant: str | None = None) -> dict:
    from common import stable_hash

    check_canvas(width, height)
    base, structure_id = revisions.resolve_board_id(spec_id)
    if not revisions.revisions_of(base):
        raise KeyError(spec_id)
    if structure_id is None:
        raise AssemblyError(
            f"{base} is not approved; only locked specs can assemble.")
    spec = store.get_spec(structure_id)
    if spec is None:
        raise KeyError(spec_id)
    # An arranged board assembles AS ARRANGED (user 2026-08-13): the
    # sheet renders at the requested canvas — fractional geometry makes
    # the size free — gated on the sheet's own readiness (which covers
    # pixels and approval; deliberately benched panels don't block).
    arranged = _arranged_sheet(base)
    if arranged is not None:
        return _assemble_arranged(base, spec, arranged, width, height)
    variant = check_variant(spec, variant)

    qmap = revisions.qualifying_approved_by_panel(base)
    approved, offered = qmap["qualifying"], qmap["offered"]
    missing = [p["id"] for p in spec.get("panels", []) if p["id"] not in approved]
    if missing:
        stale = [pid for pid in missing if pid in offered]
        detail = ", ".join(missing)
        if stale:
            detail += (". " + ", ".join(
                f"{pid} was approved against R{offered[pid][0]['from_revision']} "
                "and revised since — re-render it or keep the old take"
                for pid in stale))
        raise AssemblyError(
            "every panel needs an APPROVED candidate before assembly; missing: "
            + detail)

    alloc = {lp["id"]: float(lp.get("allocation_percent", 0))
             for lp in spec.get("layout", {}).get("panels", [])}
    aspects = {pid: int(c["width"]) / int(c["height"])
               for pid, c in approved.items()
               if int(c.get("width") or 0) and int(c.get("height") or 0)}

    eph, (cx, cy, cw, ch) = _board_frame(spec, structure_id, width, height)
    sub = "  ·  ".join(x for x in [
        _slug(spec), structure_id, str(spec.get("mode", "")),
        "BOARD CANDIDATE — UNAPPROVED"] if x)
    eph["masthead"]["subject"] = sub

    # Approved derived strips (palette / materials) reserve a bottom band.
    derived = [(pid, approved[pid]) for pid in ("MATERIALS", "PALETTE")
               if pid in approved]
    inner_h = ch
    strip_h = 0
    if derived:
        strip_h = max(220, int(inner_h * 0.16))
        inner_h -= strip_h + GUTTER

    rects = _variant_rects(spec, alloc, aspects, variant, cx, cy, cw, inner_h)

    # The board as a sheet: one layout block carrying every panel slot at
    # its packed rect, plus the derived band. Fractions are derived from
    # the same rects the record states, so the click-through frames and
    # the pixels agree.
    used: dict[str, str] = {}
    main = {"block_id": "B-0001", "type": "GRID", "heading": None,
            "caption": None,
            "frac": {"x": 0.0, "y": 0.0, "w": 1.0, "h": inner_h / ch},
            "slots": []}
    provenance: dict[str, dict] = {}
    for panel in spec["panels"]:
        pid = panel["id"]
        cand = approved[pid]
        used[pid] = cand["candidate_id"]
        # The take's OWN spec id — it may live in any revision's directory.
        take_spec = str(cand.get("take_spec_id") or structure_id)
        provenance[pid] = {"spec_id": take_spec,
                           "from_revision": cand.get("from_revision"),
                           "kept": bool(cand.get("kept"))}
        if generate.candidate_image_path(take_spec, cand["candidate_id"]) is None:
            raise AssemblyError(f"image file missing for {cand['candidate_id']}")
        rx, ry, rw, rh = rects[pid]
        main["slots"].append({
            "slot_id": f"S{len(main['slots']) + 1}",
            "spec_id": take_spec, "candidate_id": cand["candidate_id"],
            "panel_id": pid,
            "label": f"{pid} — {panel.get('title') or panel.get('purpose', '')}",
            "frac": {"x": (rx - cx) / cw, "y": (ry - cy) / inner_h,
                     "w": rw / cw, "h": rh / inner_h},
            "crop": {"x": 0.0, "y": 0.0, "w": 1.0, "h": 1.0, "rotate": 0.0},
            "annotation": None})
    eph["blocks"].append(main)

    if derived:
        strip_labels = {
            "MATERIALS": "MATERIALS — DERIVED FROM APPROVED PANELS",
            "PALETTE": "PALETTE — SAMPLED FROM APPROVED PANELS",
        }
        sy = cy + inner_h + GUTTER
        strip = {"block_id": "B-0002", "type": "STRIP", "heading": None,
                 "caption": None,
                 "frac": {"x": 0.0, "y": (sy - cy) / ch, "w": 1.0,
                          "h": strip_h / ch},
                 "slots": []}
        n = len(derived)
        for i, (pid, cand) in enumerate(derived):
            used[pid] = cand["candidate_id"]
            strip["slots"].append({
                "slot_id": f"S{i + 1}",
                "spec_id": str(cand.get("take_spec_id") or structure_id),
                "candidate_id": cand["candidate_id"],
                "panel_id": pid, "label": strip_labels.get(pid, pid),
                "frac": {"x": i / n, "y": 0.0,
                         "w": 1 / n - (0.012 if n > 1 else 0), "h": 1.0},
                "crop": {"x": 0.0, "y": 0.0, "w": 1.0, "h": 1.0,
                         "rotate": 0.0},
                "annotation": None})
        eph["blocks"].append(strip)

    warnings: list[str] = []
    board = sheet_render.render_sheet(eph, 1.0, allow_letterbox=True,
                                      warnings=warnings)

    takes = _takes({s["panel_id"]: (s["spec_id"], s["candidate_id"])
                    for _b, s in sheet._iter_slots(eph)})
    board_id = store.next_counter("board_counter", "BOARD")

    # Board artifacts live in the UNIT's dir (the base) — one board per
    # creative unit, whatever revision structured it.
    d = paths.BOARDS_DIR / paths.safe_id(base)
    d.mkdir(parents=True, exist_ok=True)
    img_path = d / f"{board_id}.png"
    board.save(img_path, "PNG")

    record = {
        "candidate_id": board_id,
        "kind": "assembled_board",
        "specification_id": structure_id,
        "base_id": base,
        "spec_hash": stable_hash(spec),
        "panel_id": "BOARD",
        "status": "CANDIDATE",
        "width": width,
        "height": height,
        "layout_variant": variant,
        "panels_used": used,
        "takes": takes,
        "fingerprint": _packed_print(spec, variant, width, height, rects, takes),
        "provenance": provenance,
        # The structural layout (user ruling 2026-08-02): the board page
        # keeps panels as individual images in these frames — click-through
        # to the uncropped take — and the composite PNG becomes the export.
        "rects": {pid: list(r) for pid, r in rects.items()},
        "warnings": warnings,
        "created_at": store.utcnow(),
    }
    store._atomic_write_json(d / f"{board_id}.json", record)
    return record
