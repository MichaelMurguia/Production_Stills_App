"""A world is a design language and its environments, shown as one thing
(2026-12-29).

The two lists stay as they are in the read, and prompts still get both
Bible sections. data/worlds.json only says which belong together, so
deleting that one file undoes it:

    {"worlds": [{"id", "name", "language", "environments": []}],
     "into": {<id>: <id>}}        a world that was merged into another

The match is worked out once per language and environment. After that the
saved link is used and never guessed again.
"""
from __future__ import annotations

import re
import uuid

from . import paths, store


def _named(rows) -> list[dict]:
    return [r for r in rows or [] if isinstance(r, dict) and str(r.get("name") or "").strip()]


def _cf(x) -> str:
    return str(x or "").strip().casefold()


def match(env: dict, languages: list[dict]) -> str:
    """The one language whose words this environment uses most. A tie, or
    nothing in common, is nobody."""
    hay = " ".join([str(env.get("name") or ""), str(env.get("notes") or ""),
                    *(str(k) for k in env.get("keywords") or [])]).upper()
    scores = []
    for w in languages:
        words = [t for t in re.split(r"[^A-Z0-9]+", w["name"].upper()) if len(t) >= 3]
        scores.append((2 * sum(t in hay for t in words)
                       + sum(str(k).upper() in hay for k in w.get("keywords") or [] if k),
                       w["name"]))
    best = max(scores, default=(0, ""))
    clear = best[0] > 0 and [s for s, _ in scores].count(best[0]) == 1
    return best[1] if clear else ""


def _new(name: str, language: str = "", environments: list | None = None) -> dict:
    return {"id": f"world_{uuid.uuid4().hex[:8]}", "name": name, "language": language,
            "environments": environments or []}


@store.writes
def _load() -> dict:
    """The saved links, with anything a new read found added at the end."""
    d = store._read_json(paths.WORLDS, {}) or {}
    d = {"worlds": d.get("worlds") or [], "into": d.get("into") or {}}
    a = store.load_wizard_analysis() or {}
    langs, envs = _named(a.get("design_worlds")), _named(a.get("environments"))
    before = len(d["worlds"]), sum(len(w["environments"]) for w in d["worlds"])
    have = {_cf(w["language"]) for w in d["worlds"]}
    for w in langs:
        if _cf(w["name"]) not in have:
            have.add(_cf(w["name"]))
            d["worlds"].append(_new(w["name"], w["name"]))
    held = {_cf(e) for w in d["worlds"] for e in w["environments"]}
    for e in envs:
        if _cf(e["name"]) in held:
            continue
        held.add(_cf(e["name"]))
        to = match(e, langs)
        row = next((w for w in d["worlds"] if to and _cf(w["language"]) == _cf(to)), None)
        if row:
            row["environments"].append(e["name"])
        else:
            d["worlds"].append(_new(e["name"], "", [e["name"]]))
    if (len(d["worlds"]), sum(len(w["environments"]) for w in d["worlds"])) != before:
        store._atomic_write_json(paths.WORLDS, d)
    return d


def listing() -> list[dict]:
    """The worlds that still have something in the read. A deleted language
    or environment keeps its link, in case it comes back."""
    d, a = _load(), store.load_wizard_analysis() or {}
    langs = {_cf(w["name"]) for w in _named(a.get("design_worlds"))}
    envs = {_cf(e["name"]) for e in _named(a.get("environments"))}
    out = []
    for w in d["worlds"]:
        row = {**w, "language": w["language"] if _cf(w["language"]) in langs else "",
               "environments": [e for e in w["environments"] if _cf(e) in envs]}
        if row["language"] or row["environments"]:
            out.append(row)
    return out


def get(wid: str) -> dict | None:
    into = _load()["into"]
    seen = set()
    while wid in into and wid not in seen:
        seen.add(wid)
        wid = into[wid]
    return next((w for w in listing() if w["id"] == wid), None)


def of_place(headings: list[str]) -> str:
    """The world whose environment lists exactly one of these names."""
    from . import locations
    envs = [e["name"] for e in _named((store.load_wizard_analysis() or {}).get("environments"))
            if any(locations._same(str(x), h) for x in e.get("locations") or []
                   for h in headings)]
    return next((w["id"] for w in listing()
                 if envs and _cf(envs[0]) in map(_cf, w["environments"])), "")


def look_of(wid: str, names: list[str]) -> tuple[list[str], list[str]]:
    """(its design language, its environment) for a place of these names:
    the environment that lists the place, else the world's first."""
    from . import bible, locations
    w = get(wid) if wid else None
    if w is None:
        return [], []
    listed = {_cf(e["name"]) for e in
              _named((store.load_wizard_analysis() or {}).get("environments"))
              if any(locations._same(str(x), n) for x in e.get("locations") or []
                     for n in names)}
    envs = w["environments"]
    return ([n for n in bible.design_language_names() if _cf(n) == _cf(w["language"])],
            ([e for e in envs if _cf(e) in listed] or envs)[:1])


@store.writes
def merged(kind: str, src: str, kept: str) -> None:
    """Two cards the user says are the same thing. Their links follow."""
    d = _load()
    key = _cf(src)
    if kind == "environment":
        for w in d["worlds"]:
            w["environments"] = [e for e in w["environments"] if _cf(e) != key]
    else:
        a = next((w for w in d["worlds"] if _cf(w["language"]) == key), None)
        b = next((w for w in d["worlds"] if _cf(w["language"]) == _cf(kept)), None)
        if a and b and a is not b:
            b["environments"] += [e for e in a["environments"] if e not in b["environments"]]
            d["worlds"].remove(a)
            d["into"][a["id"]] = b["id"]
        elif a:
            a["language"] = a["name"] = kept
    store._atomic_write_json(paths.WORLDS, d)


@store.writes
def link(environment: str, wid: str) -> list[dict]:
    """The user says which world an environment belongs to. "" makes it a
    world of its own."""
    d = _load()
    row = next((w for w in d["worlds"] if w["id"] == wid), None)
    name = next((e for w in d["worlds"] for e in w["environments"]
                 if _cf(e) == _cf(environment)), "")
    if not name or (wid and row is None):
        raise KeyError(wid or environment)
    for w in d["worlds"]:
        w["environments"] = [e for e in w["environments"] if e != name]
    if row:
        row["environments"].append(name)
    else:
        d["worlds"].append(_new(name, "", [name]))
    store._atomic_write_json(paths.WORLDS, d)
    return listing()


def _change(wid: str, **fields) -> None:
    d = _load()
    row = next((w for w in d["worlds"] if w["id"] == wid), None)
    if row is None:
        raise KeyError(wid)
    row.update(fields)
    store._atomic_write_json(paths.WORLDS, d)


@store.writes
def rename(wid: str, name: str) -> None:
    """What the user calls it. The language keeps its own name, because
    the Bible, the palette and the cast are filed under that."""
    _change(wid, name=name)


@store.writes
def describe(wid: str, words: str) -> None:
    """The user's words for a world of several environments and no language."""
    _change(wid, description=words)


@store.writes
def set_picture(wid: str, key: str) -> None:
    """The user's main picture: a panel, a preview or a location."""
    _change(wid, picture=key)
