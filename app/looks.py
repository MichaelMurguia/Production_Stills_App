"""What a board can show beside its pictures: the colour swatches of the
design languages its panels name, and the production's material samples. Read
from the production each time, so a board never shows last week's palette."""
from __future__ import annotations

from . import bible, store, wizard

ACROSS = 6      # one row, wide enough for the names to be read


def _cited_languages(spec: dict) -> list[str]:
    """The design languages this board's own panels cite — the spec's
    explicit scope when it has one, the same keyword inference the prompt
    compiler uses when it does not. Reused, never reimplemented: the strip
    and the render must agree about which languages are in play."""
    from . import locations
    explicit = locations.look(spec, {})[0]
    if isinstance(explicit, list) and explicit:
        return [str(x) for x in explicit]
    haystack = " ".join(str(x) for x in [
        spec.get("subject", ""), spec.get("scene", ""),
        (spec.get("setting") or {}).get("location", ""),
        " ".join(str(p.get("purpose", "")) for p in spec.get("panels", [])),
    ])
    try:
        return bible.infer_selection(haystack).get("design_languages", [])
    except Exception:
        return []


def _said(name) -> str:
    """Bibles often name colours in capitals. Six of those do not fit a row."""
    name = str(name or "").strip()
    return name.capitalize() if name.isupper() else name


def swatches(spec: dict) -> list[dict]:
    """The first six colours of the languages this board's panels name, the
    leading colours first. Languages it does not name stand in when it names
    none that have a palette."""
    live, _dead = wizard.swatches_in_play(None)
    order = [n for n in _cited_languages(spec) if n in live] or list(live)
    every = [sw for n in order for sw in live[n]]
    every.sort(key=lambda sw: not sw.get("hero"))
    return [{"name": _said(sw.get("name")), "hex": str(sw.get("hex") or "")}
            for sw in every[:ACROSS]]


def materials() -> list[dict]:
    out = []
    for r in store.list_references():
        if (store.role_head(r.get("role", "")) != "MATERIAL_REFERENCE"
                or r.get("status") == "REJECTED"):
            continue
        name = (r.get("notes") or "").split("·")[0].strip() or r["id"]
        out.append({"id": r["id"], "name": name})
    return out[:ACROSS]
