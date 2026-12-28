"""A2 — the framing a panel is rendered at, chosen once and readable.

Two days of renders came back flat under a Subjective/Poetic grammar
while every part of the plumbing tested correct. The grammar said
`selective focus`, `negative space`, `unusual subject placement` — and an
image model satisfies all three by doing nothing, because an
everything-sharp frame contains selective focus if the model decides it
does. There was never a lens, an aperture or a focus plane in the prompt
at all; only a production-wide default nobody chose.

A framing row cannot be satisfied by doing nothing. `50–100mm, f/1.4–2.8,
selective` has one reading.

The choice is made at BREAKDOWN time and stored on the panel, not
resolved at compile time, and that is the part to hold onto. Deciding it
during compile would repeat the failure this whole week was made of: a
decision the app makes invisibly, inferable only from the picture. On the
panel it is inspectable before the spend, arguable, editable, recorded on
the take, and paid for once.

Resolution, four states, the same shape the grammar already uses:

    camera overridden    → no framing; the panel's own camera alone
    panel names a row    → that row
    panel says nothing   → the grammar's row that suits the panel's words
    no grammar at all    → nothing, and renders are byte-identical to
                           before, which is what makes this reversible
"""
from __future__ import annotations

import re

from . import style_docs

PANEL_FIELD = "camera_recipe"
MODS_FIELD = "camera_recipe_mods"
PANEL_NONE = "NONE"


def recipes() -> list[dict]:
    return style_docs.camera_recipes()


def by_key(key: str) -> dict | None:
    return style_docs.camera_recipe(key)


def axes() -> list[dict]:
    return style_docs.modifier_axes()


def sanctioned(panel: dict | None = None) -> list[dict]:
    """The rows this panel's grammar sanctions, its default first.

    A grammar constrains the FAMILY without determining the row — an
    action beat under Subjective/Poetic is `subjective-poetic-character`
    or `immersive-inside-the-action` opened up, never
    `epic-environmental-wide`. With no grammar, every row is available:
    a production that has not chosen a grammar has not narrowed anything,
    and offering it five rows out of twenty would be inventing a rule.
    """
    from . import cinematography as _cine
    st = _cine.resolve(panel)
    ids = (st or {}).get("recipes") or []
    if not ids:
        return recipes()
    known = {r["key"]: r for r in recipes()}
    return [known[i] for i in ids if i in known]


def panel_choice(panel: dict | None) -> str:
    """What this panel says: "" inherit, "NONE" refuse, or a row ID.

    Unrecognised inherits. An unknown ID must not silently delete the
    framing from one render — that is the invisible-decision failure in
    miniature."""
    v = str((panel or {}).get(PANEL_FIELD) or "").strip()
    if not v:
        return ""
    if v.upper() == PANEL_NONE:
        return PANEL_NONE
    return v if by_key(v) else ""


OVERRIDE_FIELD = "camera_override"
AXES_OF_OVERRIDE = ("camera_angle", "camera_orientation", "camera_lens",
                    "camera_tilt")


def overridden(panel: dict | None) -> bool:
    """Whether this panel's camera is set by hand instead of by its framing.

    A panel from before the switch says so by what it holds: nothing but a
    person ever filled in an angle, a view, a lens or a tilt."""
    p = panel or {}
    if p.get(OVERRIDE_FIELD) is not None:
        return bool(p[OVERRIDE_FIELD])
    return (panel_choice(p) == PANEL_NONE
            or any(str(p.get(f) or "").strip() for f in AXES_OF_OVERRIDE))


def _scale(panel: dict | None) -> str:
    from . import store
    v = str((panel or {}).get("scale") or "").strip().upper()
    v = store.LEGACY_SCALE.get(v, v)
    return v if v and store._camera_valid("scale", v) else ""


def automatic(panel: dict | None = None) -> dict | None:
    """The framing the panel's own words and shot size call for, from the
    ones its cinematography uses. No model, so it costs nothing and gives
    the same answer on the screen and in the prompt."""
    from . import cinematography as _cine
    if not (_cine.resolve(panel) or {}).get("recipes"):
        return None
    p, table, rows = panel or {}, style_docs.camera_settings(), sanctioned(panel)
    text = " ".join(str(x) for x in (p.get("title"), p.get("purpose"),
                                     *(p.get("required_objects") or [])) if x).lower()
    size = _scale(p)

    def holds(r):
        return size in table.get(r["key"], {}).get("shots", [])

    if size:
        # The shot size is the panel's own and stands. Where nothing in this
        # style frames a detail that small, borrow a framing that does.
        known = {r["key"]: r for r in recipes()}
        rows = ([r for r in rows if holds(r)]
                or [known[k] for k in table if k in known and holds(known[k])] or rows)

    def score(r):
        words = table.get(r["key"], {}).get("words", [])
        return min(2, sum(bool(re.search(rf"\b{re.escape(w)}", text)) for w in words))
    return max(rows, key=score, default=None)    # a tie keeps the style's order


def resolve(panel: dict | None = None) -> dict | None:
    """The framing row this panel actually renders at."""
    if overridden(panel):
        return None
    return by_key(panel_choice(panel)) or automatic(panel)


def camera_for(panel: dict | None = None) -> dict:
    """The five camera settings this panel renders with. The screen and the
    prompt both ask here, so neither can show a camera the other lacks."""
    from . import generate, store
    p, row = panel or {}, resolve(panel)
    got = style_docs.camera_settings().get(row["key"]) if row else None
    if got:
        size, shots = _scale(p), got["shots"]
        source = [{**got, "scale": size if size in shots else (shots or [""])[0]}]
    else:
        source = [p, store.camera_defaults()]
    out = {}
    for field in store.CAMERA_FIELDS:
        for src in source:
            v = str(src.get(field) or "").strip().upper()
            if field == "camera_lens":
                v = generate._LEGACY_LENS.get(v, v)
            elif field == "scale":
                v = store.LEGACY_SCALE.get(v, v)
            if v and store._camera_valid(field, v):
                out[field] = v
                break
    return out


def describe(panel: dict | None = None) -> dict:
    """Everything the camera controls show for this panel."""
    from . import cinematography as _cine
    row, auto = resolve(panel), automatic(panel)
    return {"override": overridden(panel),
            "cinematography": (_cine.resolve(panel) or {}).get("key", ""),
            "production": (_cine.active() or {}).get("key", ""),
            "framing": row["key"] if row else "",
            "automatic": auto["key"] if auto else "",
            "camera": camera_for(panel)}


def mods(panel: dict | None = None) -> list[dict]:
    """The modifier deltas set on this panel, as {axis, name, setting}.

    Deltas only, and only where the shot departs from the row's baseline,
    so a prompt carries the difference rather than restating the row it
    already named. An axis or setting the document no longer defines is
    dropped: the document is the source of truth, and a stale delta would
    ride a prompt describing a camera move nobody can find."""
    raw = (panel or {}).get(MODS_FIELD) or {}
    if not isinstance(raw, dict):
        return []
    out = []
    for ax in axes():
        v = str(raw.get(ax["key"]) or "").strip()
        if not v:
            continue
        hit = next((s for s in ax["settings"] if s["setting"] == v), None)
        if hit:
            out.append({"axis": ax["key"], "name": ax["name"],
                        "setting": hit["setting"], "effect": hit["effect"]})
    return out


def lines(panel: dict | None = None) -> list[str]:
    """The framing as prompt lines, for the top of the CAMERA block.

    Not its own block. The recipe IS the camera, and giving it a separate
    heading would put two camera authorities in one prompt — which is the
    contradiction that made a 19,094-character prompt render worse than a
    1,782-character one."""
    r = resolve(panel)
    if not r:
        return []
    out = [f"- FRAMING — {r['value']}."]
    for m in mods(panel):
        out.append(f"- {m['name'].upper()} — {m['setting']}: {m['effect'].rstrip('.')}.")
    return out


LINE_HEAD = "- FRAMING —"


def stamp(panel: dict | None = None, sent: str = "") -> dict:
    """What a take records about the framing it rode.

    `sent` is the text the image model was actually given. Pass it.

    C4 was about reading `prompt` when `render_prompt` was the truth, and
    this is the same mistake one level up: a stamp built from the panel's
    CURRENT fields reports what the app intends, not what it sent. Those
    differ whenever a saved prompt is in force, because the CAMERA block
    is deliberately not one of the blocks refreshed into a saved prompt —
    it is the panel's own wording, which is the right rule and makes the
    stamp a liar without this check.

    Caught by the user on CAND-0035 (2026-08-26): the badge read
    `FRAMING — SUBJECTIVE / POETIC CHARACTER · 50-100mm, f/1.4-2.8,
    SELECTIVE` over a deep-focus wide of a ship on a salt pan. The panel
    did resolve that framing. The prompt that rendered it was saved before
    framings existed and still said 24mm, wide, deep — and the image is
    exactly what it asked for. The record was the only thing that was
    wrong.
    """
    r = resolve(panel)
    pick = panel_choice(panel)
    if r and sent and LINE_HEAD not in sent:
        # It resolves, and it did not ride. Both facts, because "no
        # framing" alone would read as a panel that never chose one.
        return {"rides": False, "refused": False, "in_prompt": False,
                "would_be": r["key"], "would_be_name": r["name"],
                "why": "the prompt this take was rendered from carries its "
                       "own CAMERA block, saved before this framing was set"}
    if not r:
        out = {"rides": False, "refused": pick == PANEL_NONE}
        return {**out, "override": True} if overridden(panel) and pick != PANEL_NONE else out
    return {"rides": True, "key": r["key"], "name": r["name"],
            "focal": r["focal"], "aperture": r["aperture"], "focus": r["focus"],
            "from": "panel" if pick else "grammar",
            "mods": [{"axis": m["axis"], "setting": m["setting"]}
                     for m in mods(panel)]}


WHY_FIELD = "camera_recipe_why"


def conflict(panel: dict | None = None) -> str:
    """A3.3 — a panel whose framing fights its own grammar, said plainly.

    Not silently resolved, and not refused either. The research pass is
    only offered rows its grammar sanctions, so this arises the other way
    round: someone chooses a framing and then changes the grammar under
    it, or overrides the grammar on one panel. Both are legitimate — a
    director wanting an epic environmental wide under a subjective grammar
    is making a choice, not a mistake.

    What is NOT legitimate is the app knowing the two disagree and saying
    nothing, which is how a production-wide 24mm sat under a
    selective-focus grammar for two days.
    """
    r = resolve(panel)
    if not r:
        return ""
    from . import cinematography as _cine
    st = _cine.resolve(panel)
    ids = (st or {}).get("recipes") or []
    if not ids or r["key"] in ids:
        return ""
    return (f"{r['name']} is not a framing {st['name']} sanctions. "
            f"That grammar's own rows are "
            + ", ".join((by_key(i) or {}).get("name", i) for i in ids[:3])
            + ". Rendering it is a choice, not an error — but the two "
              "will pull against each other.")
