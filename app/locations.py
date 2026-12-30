"""The places a production is set in (2026-12-29).

Production Design owns the place. A breakdown owns what happens there. Set
a location up once, and every scene set there uses it.

data/locations.json holds the places. A heading no saved location claims is
its own location, read from the script and not saved until something is set.
data/location_links.json holds what one breakdown does with them, beside
the sheets for the reason scene_links.json is: writing to a locked sheet
changes its version.

    {<spec_id>: {"swap": {<location>: <location>},   use another
                 "only": {<location>: "words"},      a change for here only
                 "uses": {<location>: 2}}}           an older version, kept
                                                     until the user accepts
A breakdown with no `uses` for a place has the current one.
"""
from __future__ import annotations

import contextvars
import copy
import hashlib
import json
import os
import re
import tempfile
import threading
import uuid
from pathlib import Path

from . import insights, paths, revisions, scenes, store, worlds
from .validation import norm_name, word_in

DESIGN = ("description", "include", "exclude", "pictures", "world")   # what a version is
PICTURES_SENT = 3
RESTARTED = "The app restarted while the picture was being made."
PICTURE_ROLES = ("LOCATION_GEOMETRY", "SCENE_REFERENCE")


class Changed(Exception):
    """The location moved on after the page opened it."""


class Ask(Exception):
    """Needs the user's yes first. The message says what will happen."""


# ----------------------------------------------------------- names and scenes

_SMALL = {"a", "an", "and", "at", "by", "for", "from", "in", "near", "of",
          "on", "or", "over", "the", "to", "with"}
_INITIALS = {"POV", "UFO", "USA", "AI", "ID"}


def display_name(heading: str) -> str:
    """SHACK as a person writes it. GRM, GT40 and R&D stay as they are, and MCGUIRE is McGuire."""
    def word(n: int, w: str) -> str:
        bare = re.sub(r"[^A-Za-z]", "", w)
        if (w.upper() in _INITIALS or re.search(r"\d", w)
                or bare and not re.search(r"[AEIOUY]", bare.upper())):
            return w.upper()
        w = w.lower()
        w = w if n and w in _SMALL else re.sub(r"[a-z]", lambda m: m[0].upper(), w, count=1)
        return re.sub(r"\bMc([a-z])", lambda m: "Mc" + m[1].upper(), w)
    return " ".join(word(n, w) for n, w in enumerate(heading.split()))


def _place_of(heading: str) -> str:
    return (insights.heading_parts(heading) or ("", ""))[1]


def _script() -> dict[str, list[dict]]:
    """Every name the script gives a place, in story order, with its scenes."""
    out: dict[str, list[dict]] = {}
    for h in insights.scene_heads(insights.screenplay_text().splitlines()):
        out.setdefault(h["location"], []).append(
            {"line": h["line"], "heading": h["heading"]})
    return out


def _same(a: str, b: str) -> bool:
    return norm_name(a).strip() == norm_name(b).strip()


# ------------------------------------------------------------------ the store

def _new_id(heading: str, taken: set[str]) -> str:
    """The same id every time for a place nobody has saved yet."""
    n = 0
    while True:
        lid = "loc_" + hashlib.sha1(f"{heading}|{n}".encode("utf-8")).hexdigest()[:8]
        if lid not in taken:
            return lid
        n += 1


def _blank(heading: str, lid: str) -> dict:
    return {"id": lid, "name": display_name(heading), "headings": [heading],
            "world": None, "description": "", "include": [], "exclude": [],
            "pictures": [], "version": 1, "history": []}


def _file() -> dict:
    d = store._read_json(paths.LOCATIONS, {}) or {}
    return {"locations": d.get("locations") or [], "joined": d.get("joined") or []}


def _write(d: dict) -> None:
    store._atomic_write_json(paths.LOCATIONS, d)


def _pictures_named(heading: str) -> list[str]:
    """Approved pictures of exactly this name. A near name is the user's
    call, not ours."""
    out = []
    for r in store.list_references():
        head, _, name = str(r.get("role") or "").partition("—")
        if (r.get("status") == "APPROVED" and head.strip() in PICTURE_ROLES
                and name.strip() and _same(name, heading)):
            out.append(r["id"])
    return out


def _unsaved(d: dict, script: dict) -> list[dict]:
    claimed = {h for x in d["locations"] for h in x["headings"]}
    taken = {x["id"] for x in d["locations"]} | {j["was"]["id"] for j in d["joined"]}
    out = []
    for h in script:
        if h not in claimed:
            rec = _blank(h, _new_id(h, taken))
            taken.add(rec["id"])
            rec["pictures"] = _pictures_named(h)
            rec["world"] = worlds.of_place([h]) or None
            out.append(rec)
    return out


@store.writes
def _load() -> tuple[dict, dict]:
    """(the file, the script's places). The first time there is a script and
    a read of it, each name is saved once, exactly as found."""
    d, script = _file(), _script()
    if script and not paths.LOCATIONS.exists() and store.load_wizard_analysis():
        d["locations"] = _unsaved(d, script)
        _write(d)
    # Nobody has given it a world: the one that names it, from then on.
    found = {r["id"]: w for r in d["locations"] if r["world"] is None
             if (w := worlds.of_place(r["headings"]))}
    if found:
        for r in d["locations"]:
            r["world"] = found.get(r["id"], r["world"])
        _write(d)
    return d, script


def _everything(d: dict, script: dict) -> list[dict]:
    """Saved and not, in story order. A saved one whose names have left the
    script comes last, at no scenes."""
    at = {h: n for n, h in enumerate(script)}
    recs = d["locations"] + _unsaved(d, script)
    return sorted(recs, key=lambda x: min([at[h] for h in x["headings"] if h in at],
                                          default=len(at)))


def _find(recs: list[dict], joined: list[dict], lid: str) -> dict | None:
    """By id. One that was joined to another is that other."""
    into = {j["was"]["id"]: j["into"] for j in joined}
    seen = set()
    while lid in into and lid not in seen and not any(x["id"] == lid for x in recs):
        seen.add(lid)
        lid = into[lid]
    return next((x for x in recs if x["id"] == lid), None)


def _saved(d: dict, script: dict, lid: str) -> dict:
    """The record inside `d`, putting it there if nobody has saved it yet."""
    rec = _find(_everything(d, script), d["joined"], lid)
    if rec is None:
        raise KeyError(lid)
    if not any(x is rec for x in d["locations"]):
        d["locations"].append(rec)
    return rec


def is_set_up(rec: dict | None) -> bool:
    """A picture alone is not enough."""
    return bool(rec and (str(rec.get("description") or "").strip()
                         or rec.get("include") or rec.get("exclude")))


def _approved(ids: list[str]) -> list[str]:
    ok = {r["id"] for r in store.list_references() if r.get("status") == "APPROVED"}
    return [x for x in ids if x in ok]


# --------------------------------------------------- what a breakdown does here

def _links() -> dict:
    return store._read_json(paths.LOCATION_LINKS, {}) or {}


def _links_of(links: dict, spec_id: str, spec: dict | None = None) -> dict:
    """A revision starts with what the one before it said."""
    if spec_id not in links:
        parent = revisions.parent_of(spec or store.get_spec(spec_id) or {})
        if parent in links:
            return copy.deepcopy(links[parent])
    return copy.deepcopy(links.get(spec_id) or {})


def _set_in(spec: dict, recs: list[dict], joined: list[dict], mine: dict,
            scene_links: dict | None = None) -> list[dict]:
    """The places a breakdown is set in, most scenes first:
    [{rec, from, lines}]. `from` is the script's own place."""
    if str(spec.get("board_type") or "").upper() in ("ASSET", "MASTER"):
        return []
    sid = str(spec.get("specification_id") or "")
    linked = (scene_links if scene_links is not None else scenes.links()).get(sid)
    if linked is None:
        return []                   # not a breakdown: a look being tried
    at = {h: r for r in recs for h in r["headings"]}
    found = [(at.get(_place_of(s["heading"])), s["line"]) for s in linked]
    if not any(r for r, _ in found):
        said = str((spec.get("setting") or {}).get("location") or "").strip()
        found = [(r, None) for h, r in at.items() if said and _same(h, said)][:1]
    out: list[dict] = []
    for rec, line in found:
        if rec is None:
            continue
        to = _find(recs, joined, (mine.get("swap") or {}).get(rec["id"], rec["id"])) or rec
        row = next((x for x in out if x["rec"]["id"] == to["id"]), None)
        if row is None:
            row = {"rec": to, "from": rec["id"], "lines": []}
            out.append(row)
        if line is not None:
            row["lines"].append(line)
    return sorted(out, key=lambda x: -len(x["lines"]))


def _as_used(rec: dict, mine: dict) -> tuple[dict, int, bool]:
    """(the design this breakdown renders with, its version, has it changed
    since)."""
    pin = (mine.get("uses") or {}).get(rec["id"])
    if pin and pin < rec["version"]:
        old = next((h for h in rec["history"] if h["version"] == pin), None)
        if old:
            return old, pin, True
    return rec, rec["version"], False


def _hold_users(d: dict, script: dict, rec: dict, look_only: bool = False) -> None:
    """A place already set up is about to change. Every breakdown that uses
    it keeps the one it has until the user says otherwise. `look_only`: just
    its world, which a breakdown with a look of its own never used."""
    if not is_set_up(rec):
        return
    recs, links, scene_links = _everything(d, script), _links(), scenes.links()
    before = json.dumps(links, sort_keys=True)
    for meta in store.list_specs():
        sid = meta["specification_id"]
        spec = store.get_spec(sid) or {}
        if look_only and _own_look(spec):
            continue
        mine = _links_of(links, sid, spec)
        here = {x["rec"]["id"] for x in _set_in(spec, recs, d["joined"], mine, scene_links)}
        for p in spec.get("panels") or []:
            own = p.get("location_id") and _find(recs, d["joined"], p["location_id"])
            if own:
                here.add(own["id"])
        if rec["id"] in here and rec["id"] not in (mine.get("uses") or {}):
            mine.setdefault("uses", {})[rec["id"]] = rec["version"]
            links[sid] = mine
    if json.dumps(links, sort_keys=True) != before:
        store._atomic_write_json(paths.LOCATION_LINKS, links)


def _design(rec: dict) -> dict:
    return {k: copy.deepcopy(rec[k]) for k in DESIGN}


def _what_is_sent(rec: dict) -> list:
    return [rec["description"], rec["include"], rec["exclude"],
            _approved(rec["pictures"])[:PICTURES_SENT],
            (rec["world"] or "") if is_set_up(rec) else ""]


def _change(d: dict, script: dict, rec: dict, new: dict) -> None:
    """Every change to the design goes through here: the version goes up,
    the old one is kept, and nobody using it is surprised."""
    was, sent = _design(rec), _what_is_sent(rec)
    now = _what_is_sent({**rec, **new})
    if now != sent:
        _hold_users(d, script, rec, look_only=now[:-1] == sent[:-1])
        for h in rec["history"]:            # kept before a version had a world
            h.setdefault("world", rec["world"])
        rec["history"].append({"version": rec["version"], "at": store.utcnow(), **was})
        rec["version"] += 1
    rec.update(new)


def _words(v) -> list[str]:
    out: list[str] = []
    for x in v or []:
        x = " ".join(str(x).split())[:200]
        if x and x.casefold() not in [o.casefold() for o in out]:
            out.append(x)
    return out


# ------------------------------------------------------------ Production Design

def _picture_rows(ids: list[str], refs: dict[str, dict] | None = None) -> list[dict]:
    if refs is None:
        refs = {r["id"]: r for r in store.list_references()}
    main = next((i for i in ids if refs.get(i, {}).get("status") == "APPROVED"), "")
    return [{"id": i, "status": refs[i]["status"], "main": i == main,
             "name": str(refs[i].get("notes") or "")[:80]}
            for i in ids if i in refs and refs[i]["status"] != "REJECTED"]


def listing() -> dict:
    """Every location, in story order, with everything the pages show."""
    from . import scene_images
    refs = {r["id"]: r for r in store.list_references()}
    cover = insights.locations()
    d, script = _load()
    recs, links, scene_links = _everything(d, script), _links(), scenes.links()
    act = {x["location"]: x["act"] for x in cover["locations"]}
    used: dict[str, list[dict]] = {}
    world = {w: (worlds.get(w) or {}).get("id", "") for w in {r["world"] for r in recs} if w}
    for meta in store.list_specs():
        sid = meta["specification_id"]
        spec = store.get_spec(sid) or {}
        mine = _links_of(links, sid, spec)
        rows = _set_in(spec, recs, d["joined"], mine, scene_links)
        rows += [{"rec": r, "lines": []} for r, _ in _own_places(spec, recs, d["joined"]).values()
                 if not any(x["rec"]["id"] == r["id"] for x in rows)]
        for x in rows:
            used.setdefault(x["rec"]["id"], []).append({
                "spec_id": sid, "name": spec.get("subject") or sid,
                "picture": scene_images.url(sid),
                "scenes": len(x["lines"]), "panels": len(spec.get("panels") or []),
                "only": (mine.get("only") or {}).get(x["rec"]["id"], ""),
                "changed": _as_used(x["rec"], mine)[2]})
    rows = []
    for r in recs:
        here = sorted((s for h in r["headings"] for s in script.get(h, [])),
                      key=lambda s: s["line"])
        pics = _picture_rows(r["pictures"], refs)
        rows.append({
            **{k: r[k] for k in ("id", "name", "description", "include",
                                 "exclude", "version")},
            "world": world.get(r["world"], ""),
            "set_up": is_set_up(r),
            "headings": [{"heading": h, "name": display_name(h),
                          "scenes": len(script.get(h, []))} for h in r["headings"]],
            "scenes": len(here), "scene_list": here,
            "act": next((act[h] for h in script if h in r["headings"] and h in act), 0),
            "pictures": pics,
            "picture": next((p["id"] for p in pics if p["main"]), ""),
            "making": picture_status(r["id"]),
            "used_in": used.get(r["id"], [])})
    return {"available": cover["available"], "reason": cover.get("reason", ""),
            "acts": cover.get("acts", []), "scene_count": cover.get("scene_count", 0),
            "locations": rows}


def names() -> list[dict]:
    """Every location, {id, name}, without the work a page needs."""
    d, script = _load()
    return [{"id": r["id"], "name": r["name"]} for r in _everything(d, script)]


def cards() -> list[dict]:
    """Every location with its pictures and how many scenes are set there."""
    d, script = _load()
    return [{"id": r["id"], "name": r["name"], "headings": r["headings"],
             "pictures": list(r["pictures"]),
             "scenes": sum(len(script.get(h, [])) for h in r["headings"])}
            for r in _everything(d, script)]


def place_of(lid: str) -> tuple[dict, list[str]]:
    """(what a prompt needs to know about it, INT or EXT for each scene there)."""
    d, script = _load()
    rec = _find(_everything(d, script), d["joined"], lid)
    if rec is None:
        raise KeyError(lid)
    heads = [insights.heading_parts(s["heading"]) for h in rec["headings"]
             for s in script.get(h, [])]
    return as_place(rec), [h[0] for h in heads if h]


def one(lid: str) -> dict:
    d, script = _load()
    rec = _find(_everything(d, script), d["joined"], lid)
    row = rec and next((x for x in listing()["locations"] if x["id"] == rec["id"]), None)
    if row is None:
        raise KeyError(lid)
    return row


@store.writes
def save(lid: str, fields: dict, base: int | None = None) -> dict:
    d, script = _load()
    rec = _saved(d, script, lid)
    if base is not None and int(base) != rec["version"]:
        raise Changed(f"{rec['name']} was changed somewhere else, so this was not "
                      "saved. Reopen it to see the newer one.")
    if "name" in fields:
        rec["name"] = " ".join(str(fields["name"]).split())[:120] or rec["name"]
    new = {}
    if "world" in fields:
        new["world"] = str(fields["world"] or "").strip()
        if new["world"] and not worlds.get(new["world"]):
            raise ValueError("That world is no longer in this production.")
    if "description" in fields:
        new["description"] = str(fields["description"] or "").strip()
    for k in ("include", "exclude"):
        if k in fields:
            new[k] = _words(fields[k])
    _change(d, script, rec, new)
    _write(d)
    return one(rec["id"])


@store.writes
def add_name(lid: str, heading: str, confirm: bool = False) -> dict:
    """Another name in the script means this place. Its scenes come along."""
    d, script = _load()
    rec = _saved(d, script, lid)
    if heading in rec["headings"]:
        return one(rec["id"])
    if heading not in script and not any(heading in x["headings"] for x in d["locations"]):
        raise KeyError(heading)
    other = next(x for x in _everything(d, script) if heading in x["headings"])
    gone = other["headings"] == [heading]
    if gone and is_set_up(other) and not confirm:
        raise Ask(f"{other['name']} is already set up. {rec['name']} keeps its own "
                  f"details and gets the pictures of {other['name']}.")
    rec["headings"].append(heading)
    if gone:
        was = copy.deepcopy(other)
        d["locations"] = [x for x in d["locations"] if x["id"] != other["id"]]
        more = [p for p in other["pictures"] if p not in rec["pictures"]]
        if more:
            _change(d, script, rec, {"pictures": rec["pictures"] + more})
        # What the join brought, so that remove_name can take it back.
        d["joined"].append({"into": rec["id"], "was": was, "pictures": more,
                            "links": _links_follow(other["id"], rec["id"])})
    else:
        other["headings"].remove(heading)
    _write(d)
    return one(rec["id"])


def _links_follow(old: str, new: str) -> list[list]:
    """What a breakdown said about a place that is now part of another.
    Returns it, as [breakdown, which box, what it said]."""
    links, moved = _links(), []
    for sid, mine in links.items():
        for k in ("swap", "only", "uses"):
            box = mine.get(k) or {}
            if old not in box:
                continue
            v = box.pop(old)
            moved.append([sid, k, v])
            if k == "only" and box.get(new):
                box[new] = f"{box[new]}\n{v}"
            elif k != "uses" and new not in box and v != new:
                box[new] = v
    if links:
        store._atomic_write_json(paths.LOCATION_LINKS, links)
    return moved


def _links_back(old: str, new: str, moved: list[list]) -> None:
    """The other way. Words changed since the join stay where they are too."""
    links = _links()
    for sid, k, v in moved:
        if sid not in links:
            continue                # the breakdown is gone
        box = links[sid].setdefault(k, {})
        box[old] = v
        now = box.get(new)
        if k != "uses" and now == v:
            del box[new]
        elif k == "only" and str(now or "").endswith(f"\n{v}"):
            box[new] = now[:-len(v) - 1]
    if moved:
        store._atomic_write_json(paths.LOCATION_LINKS, links)


@store.writes
def remove_name(lid: str, heading: str) -> dict:
    """That name is a different place after all. If it was one before it was
    joined here, it comes back as it was, and takes back what it brought."""
    d, script = _load()
    rec = _saved(d, script, lid)
    if heading not in rec["headings"]:
        raise KeyError(heading)
    if len(rec["headings"]) == 1:
        raise ValueError(f"{display_name(heading)} is this location's only name.")
    rec["headings"].remove(heading)
    old = next((j for j in reversed(d["joined"]) if j["was"]["headings"] == [heading]), None)
    if old:
        d["joined"].remove(old)
        d["locations"].append(old["was"])
        into = next((x for x in d["locations"] if x["id"] == old["into"]), rec)
        brought = old.get("pictures") or []     # a join from before this was kept has none
        if set(brought) & set(into["pictures"]):
            _change(d, script, into, {"pictures": [p for p in into["pictures"]
                                                   if p not in brought]})
        _links_back(old["was"]["id"], into["id"], old.get("links") or [])
    _write(d)
    return one(rec["id"])


# ------------------------------------------------------------------- pictures

@store.writes
def add_picture(lid: str, ref_id: str) -> dict:
    d, script = _load()
    rec = _saved(d, script, lid)
    if ref_id not in rec["pictures"]:
        _change(d, script, rec, {"pictures": rec["pictures"] + [ref_id]})
        _write(d)
    return one(rec["id"])


@store.writes
def leave(ref_id: str) -> None:
    """A picture that shows something else now is off every location."""
    d, script = _load()
    mine = [r for r in d["locations"] if ref_id in r["pictures"]]
    for rec in mine:
        _change(d, script, rec, {"pictures": [p for p in rec["pictures"] if p != ref_id]})
    if mine:
        _write(d)


@store.writes
def picture(lid: str, ref_id: str, do: str) -> dict:
    """main, accept or reject. Accepting one is the user's yes to renders
    using it, the same as anywhere else."""
    d, script = _load()
    rec = _saved(d, script, lid)
    if ref_id not in rec["pictures"]:
        raise KeyError(ref_id)
    if do == "accept":
        # Adding it as if new is what lets _change see the difference.
        rest = [p for p in rec["pictures"] if p != ref_id]
        rec["pictures"] = rest
        store.set_reference_status(ref_id, "APPROVED")
        _change(d, script, rec, {"pictures": rest + [ref_id]})
    elif do == "reject":
        _change(d, script, rec, {"pictures": [p for p in rec["pictures"] if p != ref_id]})
        store.set_reference_status(ref_id, "REJECTED", "not this place")
    elif do == "main":
        if ref_id not in _approved(rec["pictures"]):
            raise ValueError("Accept this picture first.")
        _change(d, script, rec, {"pictures": [ref_id] + [p for p in rec["pictures"]
                                                         if p != ref_id]})
    else:
        raise ValueError(f"unknown: {do}")
    _write(d)
    return one(rec["id"])


def upload(lid: str, name: str, content: bytes) -> dict:
    """The user has seen their own picture, so it is approved as it lands."""
    row = one(lid)
    ref = store.add_reference(name or "location.png", content,
                              f"LOCATION_GEOMETRY — {row['name'].upper()}", [], [],
                              notes=Path(name or "Uploaded").stem[:80])
    store.set_reference_status(ref["id"], "APPROVED", "ON SUPPLY")
    return add_picture(row["id"], ref["id"])


_running: dict[tuple[str, str], object] = {}
_lock = threading.RLock()


def _run_file(lid: str) -> Path:
    return paths.DATA / "location_runs" / f"{paths.safe_id(lid)}.json"


def picture_status(lid: str) -> dict:
    with _lock:
        if (str(paths.DATA), lid) in _running:
            return {"status": "generating", "reason": ""}
    run = store._read_json(_run_file(lid), None)
    if run is None:
        return {"status": "none", "reason": ""}
    return {"status": "failed", "reason": run.get("reason") or RESTARTED}


def render_picture(lid: str) -> dict:
    """Make one in the background. Asked again while one is being made, it
    changes nothing, so two tabs cannot pay twice."""
    from . import generate
    row = one(lid)
    engine = generate.image_engine()
    if not engine:
        raise generate.GenerationError("No model connected")
    key, mine = (str(paths.DATA), row["id"]), object()
    with _lock:
        if key in _running:
            return row
        _running[key] = mine
    try:
        store._atomic_write_json(_run_file(row["id"]), {"started": store.utcnow()})
        with paths.pinned():
            ctx = contextvars.copy_context()
        threading.Thread(target=ctx.run, args=(_make, row["id"], engine, key),
                         name=f"location-{row['id']}", daemon=True).start()
    except BaseException:
        with _lock:
            _running.pop(key, None)
        raise
    return one(row["id"])


def _make(lid: str, engine: str, key) -> None:
    try:
        _render(lid, engine)
        _run_file(lid).unlink(missing_ok=True)
    except Exception as e:
        store._atomic_write_json(_run_file(lid), {
            "reason": str(e).strip() or "It stopped before it was finished"})
    finally:
        with _lock:
            _running.pop(key, None)


def _render(lid: str, engine: str) -> None:
    from . import generate
    place, inside = place_of(lid)
    langs, envs = worlds.look_of(place["world"], place["headings"])
    prompt, refs = generate.lookdev_inputs(
        look_id=f"LOCATION-{lid}", subject=place["name"], board_type="LOCATION",
        design_languages=langs, environments=envs,
        purpose=f"One wide view of {place['name']}, showing the whole place and how it "
                "is laid out. No people.",
        location=place["name"], int_ext=max(set(inside), key=inside.count) if inside else "",
        place=place, subject_refs=[
            r for r in map(store.get_reference, _approved(place["pictures"])[:1]) if r])
    fd, name = tempfile.mkstemp(prefix=".location-", suffix=".png", dir=paths.DATA)
    os.close(fd)
    tmp = Path(name)
    try:
        generate.lookdev_render(engine, prompt, refs, tmp, "2K", "16:9")
        content = tmp.read_bytes()
    finally:
        tmp.unlink(missing_ok=True)
    if not content:
        raise generate.GenerationError("No picture came back")
    # Asking for a picture is not accepting the one that came back.
    ref = store.add_reference(f"{lid}-{uuid.uuid4().hex[:6]}.png", content,
                              f"LOCATION_GEOMETRY — {place['name'].upper()}", [], [],
                              notes="Rendered")
    add_picture(lid, ref["id"])


# ---------------------------------------------------------------- a first draft

def draft(lid: str, provider: str) -> dict:
    """The description and both lists, from every scene there. Fills only
    what is empty. The model sees those scenes and nothing else."""
    from . import autofill
    row = one(lid)
    if not row["scene_list"]:
        raise ValueError(f"No scene in this script is set in {row['name']}.")
    doc = scenes.scene_text(row["scene_list"])
    notes = [str((store.get_spec(u["spec_id"]) or {}).get("scene") or "").strip()
             for u in row["used_in"]]
    said = "\n\n".join(n for n in notes if n)
    ask = (
        f"The text above is every scene set in {row['name']}. Describe THE PLACE, so "
        "a production designer can draw it the same way in every one of these scenes.\n"
        + (f"\nIt has already been broken down like this. Use only what is about the "
           f"place:\n{said}\n" if said else "")
        + "\nReturn JSON: {\"description\": \"two to four plain sentences: what it is, "
        "how it is built and laid out, what it is made of\", \"include\": [\"short names "
        "of up to 6 fixed things the text puts there\"], \"exclude\": [\"up to 4 things "
        "the text rules out, or an empty list\"]}\n"
        "Only what the text supports. Where it is silent, leave it out. No people, no "
        "events, no weather, no time of day.")
    got, _ = autofill._draft(provider, doc.encode("utf-8"), "text/plain", ask)
    found = {"description": " ".join(str(got.get("description") or "").split()),
             "include": _words(got.get("include") if isinstance(got.get("include"), list) else []),
             "exclude": _words(got.get("exclude") if isinstance(got.get("exclude"), list) else [])}
    if not found["description"]:
        raise ValueError("The script says too little about this place. Describe it yourself.")
    now = one(row["id"])            # the user may have typed while it read
    return save(row["id"], {k: v for k, v in found.items() if v and not now[k]})


# --------------------------------------------------------------- in a breakdown

def as_place(rec: dict, mine: dict | None = None, named: bool = False) -> dict:
    """What a prompt, a take and a screen need to know about one place."""
    mine = mine or {}
    used, version, changed = _as_used(rec, mine)
    return {"id": rec["id"], "name": rec["name"], "version": version,
            "world": used.get("world", rec.get("world")) or "",
            "headings": list(rec["headings"]), "set_up": is_set_up(used), "changed": changed, "named": named,
            "only": str((mine.get("only") or {}).get(rec["id"]) or ""),
            "description": used["description"], "include": list(used["include"]),
            "exclude": list(used["exclude"]),
            "pictures": _approved(used["pictures"])}


def of_spec(spec_id: str) -> list[dict]:
    """The strip: one row per place this breakdown is set in."""
    spec = store.get_spec(spec_id)
    if spec is None:
        raise KeyError(spec_id)
    d, script = _load()
    recs = _everything(d, script)
    mine = _links_of(_links(), spec_id, spec)
    here = _set_in(spec, recs, d["joined"], mine)
    own = _own_places(spec, recs, d["joined"])
    # A place only a panel chose has no scene here, but its changes still
    # need somewhere to be answered.
    here += [{"rec": r, "from": "", "lines": []} for r, _ in own.values()
             if not any(x["rec"]["id"] == r["id"] for x in here)]
    return [{**as_place(x["rec"], mine), "from": x["from"], "scenes": len(x["lines"]),
             "panels": own.get(x["rec"]["id"], (None, 0))[1],
             "lines": x["lines"], "design_version": x["rec"]["version"]}
            for x in here]


def _own_places(spec: dict, recs: list[dict], joined: list[dict]) -> dict[str, tuple]:
    """{location: (record, how many panels chose it themselves)}"""
    out: dict[str, tuple] = {}
    for p in spec.get("panels") or []:
        rec = p.get("location_id") and _find(recs, joined, str(p["location_id"]))
        if rec:
            out[rec["id"]] = (rec, out.get(rec["id"], (rec, 0))[1] + 1)
    return out


class _Book:
    """Everything needed to place the panels of one breakdown, read once."""

    def __init__(self, spec: dict):
        self.spec = spec
        d, script = _load()
        self.joined, self.recs = d["joined"], _everything(d, script)
        self.mine = _links_of(_links(), str(spec.get("specification_id") or ""), spec)
        self.here = _set_in(spec, self.recs, self.joined, self.mine)
        self._text: tuple | None = None

    def text(self) -> tuple:
        if self._text is None:
            lines = insights.screenplay_text().splitlines()
            self._text = lines, insights.scene_heads(lines)
        return self._text


def for_panel(spec: dict, panel: dict, book: _Book | None = None) -> dict | None:
    """Where this shot is: the panel's own choice, else the place whose
    scene holds its quotes, else the breakdown's first."""
    if "_place" in spec:
        return spec["_place"]
    if str(spec.get("board_type") or "").upper() in ("ASSET", "MASTER"):
        return None
    sid = str(spec.get("specification_id") or "")
    if book is None:
        if sid not in scenes.links():
            return None
        book = _Book(spec)
    here, mine = book.here, book.mine
    own = panel.get("location_id") and _find(book.recs, book.joined, str(panel["location_id"]))
    if own:
        return as_place(own, mine, named=True)
    if not here:
        return None
    pick = here[0]
    if len(here) > 1:
        rows = store.evidence_rows_for_panel(spec, panel.get("id", ""))
        cited = [h["line"] for h in scenes._cited_scenes(
            {"evidence_ledger": rows}, *book.text())]
        held = [sum(n in x["lines"] for n in cited) for x in here]
        if max(held):
            pick = here[held.index(max(held))]
    return as_place(pick["rec"], mine, named=pick["rec"]["id"] != pick["from"])


def _own_look(spec: dict) -> bool:
    return any(spec.get(k) is not None for k in ("design_languages", "environments"))


def look(spec: dict, panel: dict) -> tuple[list[str] | None, list[str]]:
    """(design languages, environments) in force on a panel. The closest word
    wins: the panel's, then the breakdown's. One that says neither takes them
    from the world of the place, once that is set up. Languages None: nobody
    said, and the panel's words decide."""
    langs, envs = spec.get("design_languages"), spec.get("environments")
    if not _own_look(spec):
        place = for_panel(spec, panel)
        if place and place["set_up"]:
            langs, envs = worlds.look_of(place["world"], place["headings"])
            langs = langs or None
    return (panel.get("design_languages") or langs,
            [panel["environment"]] if panel.get("environment") else envs or [])


def on_panels(spec_id: str) -> dict[str, dict]:
    spec = store.get_spec(spec_id)
    if spec is None:
        raise KeyError(spec_id)
    linked = str(spec.get("specification_id") or "") in scenes.links()
    book, out = _Book(spec) if linked else None, {}
    for p in spec.get("panels") or []:
        same = for_panel(spec, {**p, "location_id": ""}, book)
        out[p["id"]] = {"same": same,
                        "now": for_panel(spec, p, book) if p.get("location_id") else same}
    return out


@store.writes
def set_here(spec_id: str, lid: str, change: dict) -> list[dict]:
    """One breakdown's own word on one of its places: {"swap": <id>},
    {"only": "words"}, {"accept": true}, or {"to_location": "words"}."""
    spec = store.get_spec(spec_id)
    if spec is None:
        raise KeyError(spec_id)
    d, script = _load()
    links = _links()
    mine = _links_of(links, spec_id, spec)
    here = _set_in(spec, _everything(d, script), d["joined"], mine)
    row = next((x for x in here if lid in (x["rec"]["id"], x["from"])), None)
    own = any(p.get("location_id") == lid for p in spec.get("panels") or [])
    if row is None and not own:
        raise KeyError(lid)
    rec = _saved(d, script, row["rec"]["id"] if row else lid)
    if "swap" in change:
        if row is None:
            raise KeyError(lid)
        to = _saved(d, script, str(change["swap"]))
        recs, box = _everything(d, script), mine.setdefault("swap", {})
        # Two script places may show as one. Swapping it moves them all.
        for x in _set_in(spec, recs, d["joined"], {}):
            h = x["from"]
            now = _find(recs, d["joined"], box.get(h, h)) or x["rec"]
            if now["id"] == rec["id"]:
                box.pop(h, None)
                if to["id"] != h:
                    box[h] = to["id"]
    if "only" in change:
        text = str(change["only"] or "").strip()
        box = mine.setdefault("only", {})
        box.pop(rec["id"], None)
        if text:
            box[rec["id"]] = text
    if change.get("accept"):
        (mine.get("uses") or {}).pop(rec["id"], None)
    if "to_location" in change:
        text = str(change["to_location"] or "").strip()
        if not text:
            raise ValueError("Say what should change first.")
        said = rec["description"]
        said = f"{said}{'' if not said or said[-1] in '.!?' else '.'} {text}".strip()
        _change(d, script, rec, {"description": said})
        links = _links()            # the others now hold the version they had
        (mine.get("only") or {}).pop(rec["id"], None)
        (mine.get("uses") or {}).pop(rec["id"], None)
    links[spec_id] = {k: v for k, v in mine.items() if v}
    if not links[spec_id]:
        # An empty entry still says "not what the revision before me said".
        links[spec_id] = {}
    _write(d)
    store._atomic_write_json(paths.LOCATION_LINKS, links)
    return of_spec(spec_id)


@store.writes
def forget(spec_id: str) -> None:
    """The breakdown is gone."""
    links = _links()
    if links.pop(spec_id, None) is not None:
        store._atomic_write_json(paths.LOCATION_LINKS, links)


@store.writes
def follow(old: list[str], base: str, mine: dict) -> None:
    """Revisions became one breakdown, which says what the newest did."""
    links = _links()
    for sid in old:
        links.pop(sid, None)
    if mine or base in links:
        links[base] = mine
    store._atomic_write_json(paths.LOCATION_LINKS, links)


def known(lid: str) -> str:
    """The id a panel may keep, saved so it still means this place in the
    next draft."""
    with paths.SWITCH_LOCK:
        d, script = _load()
        rec = _saved(d, script, lid)
        _write(d)
        return rec["id"]


# ------------------------------------------------------------------ in a prompt

def _names(item: str, others: list) -> bool:
    a = norm_name(item)
    return any(word_in(norm_name(str(o)), a) or word_in(a, norm_name(str(o)))
               for o in others if str(o).strip())


def prompt_lines(place: dict | None, panel: dict) -> list[str]:
    """The LOCATION block. Nothing for a place that is not set up, so its
    prompt is exactly what it was. The panel wins over the place."""
    if not place or not (place["set_up"] or place["only"]):
        return []
    inc = [x for x in place["include"] if not _names(x, panel.get("forbidden_objects") or [])]
    exc = [x for x in place["exclude"] if not _names(x, panel.get("required_objects") or [])]
    lines = [f"LOCATION: {place['name']}"]
    if place["description"]:
        lines.append(place["description"])
    if inc:
        lines.append(f"Always present, where the frame shows it: {', '.join(inc)}")
    if exc:
        lines.append(f"Never present: {', '.join(exc)}")
    if place["only"]:
        lines.append("In this scene only, and it overrides the lines above"
                     + (" and the location's pictures" if place["pictures"] else "")
                     + f": {place['only']}")
    return lines + [""]


def stamp(place: dict | None) -> dict | None:
    """What a take remembers."""
    return place and {"id": place["id"], "version": place["version"], "only": place["only"]}
