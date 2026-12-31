"""Settings, Workflow: the step that is next, and pictures to show each step
with. They are this production's own. Where one is missing the page uses an
example that ships with the app."""
from __future__ import annotations

from . import design, generate, insights, paths, productions, scenes, store


def _look() -> str:
    """The newest approved picture of the look."""
    rows = [r for r in store.list_references() if r["status"] == "APPROVED"
            and store.role_head(r["role"]) in insights.STYLE_ANCHOR_ROLES - {"COLOR_PALETTE"}]
    rows.sort(key=lambda r: str(r.get("added_at") or r.get("created_at") or r["id"]))
    return design._url(rows[-1]) if rows else ""


def _pages() -> list[dict]:
    """The first two headings of the script, with who speaks first."""
    if not store.load_app_state().get("screenplay"):
        return []
    return [{"heading": s["heading"], "cue": (s.get("speakers") or [""])[0]}
            for s in scenes.script()["scenes"][:2]]


def workflow() -> dict:
    d = design.page()
    takes = productions.pictures()[:4]
    panel = ""
    if takes:
        spec = store.get_spec(takes[0]["spec_id"]) or {}
        take = generate.get_candidate(takes[0]["spec_id"], takes[0]["cand_id"]) or {}
        p = next((x for x in spec.get("panels") or [] if x.get("id") == take.get("panel_id")), {})
        panel = str(p.get("title") or p.get("purpose") or spec.get("subject") or "")
    face = next((c["pictures"][0]["url"] for c in d["cast"] if c["pictures"]), "")
    world = next((w["picture"]["url"] for w in d["worlds"] if w["picture"]), "")
    blockers = insights.blocking()
    return {"next": productions._next(insights.stage_summary(blockers), blockers),
            "look": _look(), "world": world, "cast": face, "panel": panel,
            "slug": paths.ACTIVE_PROJECT, "takes": takes, "pages": _pages()}
