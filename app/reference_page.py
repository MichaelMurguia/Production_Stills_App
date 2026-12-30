"""What the Reference page shows and changes (2026-12-30).

One thing is a person, a vehicle, a place or a part of the look, with every
picture of it. Its pictures share one setting for what shots match. Panels
and prompts read the same records, so the page cannot say one thing while a
take does another. Nothing here spends money.
"""
from __future__ import annotations

import re
from functools import lru_cache

from . import design, generate, insights, locations, paths, store

UNSORTED = "UNSORTED"
NEW_ROLE = {"cast": "CHARACTER_LIKENESS", "thing": "PROP_REFERENCE",
            "place": "LOCATION_GEOMETRY"}
LOOKS = {"CINEMATOGRAPHY_STYLE": "Cinematography", "BOARD_RENDERING_STYLE": "Board style",
         "WORLD_TEXTURE": "World texture"}
KIND_OF = {**{h: "look" for h in LOOKS}, "BOARD_LAYOUT_STYLE": "look",
           "CHARACTER_LIKENESS": "cast", "LOCATION_GEOMETRY": "place",
           "ENVIRONMENT_LAYOUT": "place", "SCENE_REFERENCE": "place",
           "LIGHTING_REFERENCE": "place"}
ORDER = ("look", "cast", "thing", "place")
OPEN_PLACES = 12

# What shots can match, on and off to start.
_THING = (["Shape", "Details", "Color", "Inside"], ["Wear", "Light", "Angle"])
_PLACE = (["Buildings", "Layout", "Materials"], ["Light", "Weather", "Angle"])
MATCHES = {
    "CHARACTER_LIKENESS": (["Face", "Build", "Hair", "Age"], ["Clothes", "Pose", "Light"]),
    "CINEMATOGRAPHY_STYLE": (["Light", "Lens", "Framing"], ["Color", "What’s in it"]),
    "BOARD_RENDERING_STYLE": (["Medium", "Brushwork", "Finish"], ["What’s in it", "Color"]),
    "WORLD_TEXTURE": (["Wear", "Age", "Repairs"], ["Light", "Color", "What’s in it"]),
    "LIGHTING_REFERENCE": (["Light"], ["Buildings", "Layout", "Weather", "Angle"]),
}
# The words older pictures were given by hand.
_MEANS = {
    "geometry": ("Shape", "Buildings"), "silhouette": ("Shape",), "proportions": ("Shape",),
    "form": ("Shape",), "scale": ("Shape",), "style": ("Details",), "panels": ("Details",),
    "stance": ("Shape",), "condition": ("Wear",), "texture": ("Wear", "Materials"),
    "lighting": ("Light",), "palette": ("Color",), "composition": ("Layout",),
    "structure": ("Buildings",), "building": ("Buildings",), "location": ("Buildings",),
    "content": ("Buildings", "What’s in it"), "camera": ("Angle",), "camera angle": ("Angle",),
    "interior": ("Inside",), "costume": ("Clothes",), "materials": ("Materials", "Details"),
}


# ------------------------------------------------------------------ one thing

def _name(role: str) -> str:
    """What a picture's role names, without its family or its panel number."""
    head, raw = store.role_head(role), str(role or "")
    said = raw.split("—", 1)[1] if "—" in raw else (
        raw[len(head):] if raw.upper().startswith(head + "_") else
        "" if head in store.ROLE_FAMILY_HEADS else raw.replace("_", " "))
    said = " ".join(said.strip(" _-").split())
    return re.sub(r"^P\d{1,3}\s+(?=\S)", "", said).upper()


def key_of(role: str) -> str:
    """Which thing a picture belongs to. "" for a color or an unsorted one."""
    head = store.role_head(role)
    if head in (UNSORTED, "COLOR_PALETTE"):
        return ""
    if KIND_OF.get(head) == "look":
        head = "BOARD_RENDERING_STYLE" if head == "BOARD_LAYOUT_STYLE" else head
        return f"look:{head}|{_name(role)}".rstrip("|")
    return f"{KIND_OF.get(head, 'thing')}:{_name(role)}"


def _shown(key: str) -> str:
    kind, _, name = key.partition(":")
    if kind == "look":
        head, _, world = name.partition("|")
        return LOOKS[head] + (f", {locations.display_name(world)}" if world else "")
    return locations.display_name(name) or "Unnamed"


def _choices(role: str) -> tuple[list[str], list[str]]:
    head = store.role_head(role)
    if head == "BOARD_LAYOUT_STYLE":
        head = "BOARD_RENDERING_STYLE"
    return MATCHES.get(head) or (_PLACE if KIND_OF.get(head) == "place" else _THING)


def _on(rec: dict) -> list[str]:
    """What shots match this picture for, in the page's words."""
    on, off = _choices(rec["role"])
    every, said = on + off, set()
    for x in rec.get("controls") or []:
        for w in re.split(r"[,.;]", str(x)):
            w = " ".join(w.split()).casefold()
            hit = [y for y in every if y.casefold() in (w, w.rstrip("s"))]
            said |= set(hit or [y for y in _MEANS.get(w) or _MEANS.get(w.rstrip("s"), ())
                                if y in every])
    return [x for x in every if x in said] or list(on)


def _same(refs: list[dict], key: str, status: str = "APPROVED") -> list[dict]:
    return [r for r in refs if key_of(r["role"]) == key and (not status or r["status"] == status)]


def _subject_of(key: str, subjects: list[dict]) -> dict | None:
    kind, _, name = key.partition(":")
    if kind not in ("cast", "thing"):
        return None
    here = [s for s in subjects if " ".join(s["name"].split()).upper() == name]
    return next((s for s in here if (s["kind"] == "CHARACTER") == (kind == "cast")), None)


def _place_of(key: str, ids: list[str], places: list[dict]) -> dict | None:
    if not key.startswith("place:"):
        return None
    name = key.partition(":")[2]
    return next((p for p in places if p["name"].upper() == name
                 or name in [str(h).upper() for h in p["headings"]]), None) \
        or next((p for p in places if set(ids) & set(p["pictures"])), None)


def _ordered(key: str, pics: list[dict], subj: dict | None, place: dict | None) -> list[dict]:
    """The main picture first, or the ones that are sent."""
    ids = [r["id"] for r in pics]
    if key.startswith("look:"):
        lead = sent_of(key)
    else:
        mine = (subj or {}).get("ref_ids") or (place or {}).get("pictures") or []
        lead = [i for i in mine if i in ids] or [r["id"] for r in pics if r.get("main")]
    return sorted(pics, key=lambda r: lead.index(r["id"]) if r["id"] in lead else len(lead))


def sent_of(key: str) -> list[str]:
    """The pictures of one part of the look that go with every take."""
    head, _, world = key.partition(":")[2].partition("|")
    return [r["id"] for r in store.auto_style_references([world] if world else [])
            if store.role_head(r["role"]) == head]


# ------------------------------------------------------------------- the page

@lru_cache(maxsize=2000)
def _shape(ref_id: str, sha: str, production: str) -> float:
    from PIL import Image
    p = store.reference_image_path(ref_id, size="thumb", include_quarantine=True)
    try:
        with Image.open(p) as im:
            return round(im.width / im.height, 3)
    except Exception:
        return 1.5


_AUTOMATIC = re.compile(
    r"^(reference for subject |generated reference |cropped from |copied from |promoted from "
    r"|uploaded via |style anchor added |geometry anchor |Rendered$)", re.I)
_FROM_TAKE = re.compile(r"^(crop of )?CAND-0*(\d+)\b")


def _file(r: dict, by: dict) -> str:
    """Where a picture came from, in words."""
    name = str(r.get("original_name") or "")
    if any(x.startswith("generated reference") or x == "Rendered"
           for x in (str(r.get("notes") or ""), str(r.get("source") or ""))):
        return "Made in Production Design"
    if m := _FROM_TAKE.match(name):
        return f"{'Cut' if m[1] else 'Copied'} from take {int(m[2])}"
    if m := re.match(r"crop of (REF-\d+)", name):
        src = by.get(m[1])
        return f"Cut from {_file(src, by)}" if src else "Cut from another picture"
    return name or "Added by hand"


def _note(r: dict) -> str:
    note, name = str(r.get("notes") or ""), str(r.get("original_name") or "")
    return "" if _AUTOMATIC.match(note) or note == name.rsplit(".", 1)[0] else note


def _takes(refs: list[dict]) -> tuple[dict, dict, bool]:
    """(takes each picture was in, takes each thing was in, any takes yet)."""
    key = {r["id"]: key_of(r["role"]) for r in refs}
    pic: dict[str, int] = {}
    thing: dict[str, int] = {}
    some = False
    for meta in store.list_specs():
        for c in generate.list_candidates(meta["specification_id"]):
            some = True
            ids = {x.get("id") for x in c.get("references") or [] if x.get("id")}
            for i in ids:
                pic[i] = pic.get(i, 0) + 1
            for k in {key[i] for i in ids if key.get(i)}:
                thing[k] = thing.get(k, 0) + 1
    return pic, thing, some


def _kept_pairs() -> set[str]:
    return set(store.load_app_state().get("kept_twice") or [])


def page() -> dict:
    refs, subjects = store.list_references(), store.list_subjects()
    by, places = {r["id"]: r for r in refs}, locations.cards()
    pic_takes, thing_takes, some = _takes(refs)
    production = str(paths.DATA)
    good: dict[str, list[dict]] = {}
    for r in refs:
        if r["status"] == "APPROVED" and (k := key_of(r["role"])):
            good.setdefault(k, []).append(r)

    read = bool(store.load_wizard_analysis())
    made = any(_file(r, by) == "Made in Production Design" for r in refs
               if r["status"] != "REJECTED")
    stage = "under_way" if some else "not_read" if not read and not subjects \
        else "made" if made else "read"

    # Every name a picture can be filed under, and whether it is in the cast.
    keys = dict.fromkeys(good)
    keys.update(dict.fromkeys(f"look:{h}" for h in LOOKS))
    for s in subjects:
        keys.setdefault(f"{'cast' if s['kind'] == 'CHARACTER' else 'thing'}:"
                        + " ".join(s["name"].split()).upper())
    named = {k: _place_of(k, [r["id"] for r in v], places) for k, v in good.items()}
    taken = {p["id"] for p in named.values() if p}
    for p in places:
        if p["id"] not in taken:
            keys.setdefault(f"place:{p['name'].upper()}")

    things, twin = [], {}
    for k, rows in good.items():
        for r in rows:
            twin.setdefault(r["sha256"], []).append((k, r["id"]))
    lead = {p["id"] for p in sorted(places, key=lambda p: -p["scenes"])[:OPEN_PLACES]}
    for k in keys:
        rows, kind = good.get(k, []), k.partition(":")[0]
        subj = _subject_of(k, subjects)
        place = named.get(k) or _place_of(k, [], places)
        rows = _ordered(k, rows, subj, place)
        sent = sent_of(k) if kind == "look" else []
        role = rows[0]["role"] if rows else k.partition(":")[2].partition("|")[0]
        role = role if rows or kind == "look" else NEW_ROLE[kind]
        on, off = _choices(role)
        now = _on(rows[0]) if rows else list(on)
        things.append({
            "key": k, "name": _shown(k), "kind": kind,
            "subject": subj["id"] if subj else "", "location": place["id"] if place else "",
            "takes": thing_takes.get(k, 0),
            "open": not rows and stage in ("read", "made") and (
                kind == "look" and k != "look:WORLD_TEXTURE" or bool(subj)
                or bool(place) and place["id"] in lead),
            "match": {"all": on + off, "on": now},
            "pictures": [{
                "id": r["id"], "file": _file(r, by), "note": _note(r),
                "added": r.get("added_at", ""), "takes": pic_takes.get(r["id"], 0),
                "shape": _shape(r["id"], r["sha256"], production),
                "sent": r["id"] in sent,
                "never": store.role_head(r["role"]) == "BOARD_LAYOUT_STYLE",
                "also": next(({"key": x, "name": _shown(x)} for x, _ in twin[r["sha256"]]
                              if x != k), None),
            } for r in rows]})
    # The same name in two sections needs the section in its address.
    seen: dict[str, int] = {}
    for t in things:
        seen[t["name"].casefold()] = seen.get(t["name"].casefold(), 0) + 1
    for t in things:
        t["shared_name"] = seen[t["name"].casefold()] > 1
    things.sort(key=lambda t: (ORDER.index(t["kind"]),
                               list(LOOKS.values()).index(t["name"].split(",")[0])
                               if t["kind"] == "look" else 0,
                               -t["takes"], -len(t["pictures"]), t["name"]))

    def row(r: dict) -> dict:
        k = key_of(r["role"])
        name = _shown(k) if k else "Not sorted"
        if store.role_head(r["role"]) == "COLOR_PALETTE":
            from . import wizard
            sw = wizard.parse_swatch_notes(r.get("notes", ""))
            name = locations.display_name(str(sw.get("name") or "")) or "A color"
        return {"id": r["id"], "key": k, "name": name, "file": _file(r, by)}

    decide = [{**row(r), "why": "unsorted" if store.role_head(r["role"]) == UNSORTED else "waiting"}
              for r in refs if r["status"] == "PROVISIONAL"
              and store.role_head(r["role"]) != "COLOR_PALETTE"]
    kept = _kept_pairs()
    for rows in good.values():
        first: dict[tuple, dict] = {}
        for r in sorted(rows, key=lambda x: (x.get("added_at", ""), x["id"])):
            was = first.setdefault((r["sha256"], store.role_head(r["role"])), r)
            if was is not r and f"{was['id']}|{r['id']}" not in kept:
                decide.append({**row(r), "why": "twice", "other": was["id"]})
    from . import world_build
    return {"stage": stage, "building": world_build.status().get("state") == "running",
            "limit": store.STYLE_ATTACH_CAP, "things": things, "decide": decide,
            "removed": [row(r) for r in reversed(refs) if r["status"] == "REJECTED"]}


# ----------------------------------------------------------------- the changes

def _role_for(key: str, refs: list[dict], subjects: list[dict]) -> str:
    """The role a picture gets when it is filed under this thing."""
    kind, _, name = key.partition(":")
    if kind == "look":
        head, _, world = name.partition("|")
        if head not in LOOKS:
            raise ValueError("That is not something a picture can show.")
        return f"{head} — {world}" if world else head
    if kind not in NEW_ROLE or not name.strip():
        raise ValueError("Say what the picture shows.")
    if have := _same(refs, key) or _same(refs, key, ""):
        return have[0]["role"]
    subj = _subject_of(key, subjects)
    head = store.SUBJECT_ROLE_PREFIX[subj["kind"]] if subj else NEW_ROLE[kind]
    return f"{head} — {' '.join(name.split()).upper()}"


def new_key(name: str, kind: str) -> str:
    name = " ".join(str(name).replace("—", "-").split())[:80]
    if not name or kind not in NEW_ROLE:
        raise ValueError("Name the new thing first.")
    return f"{kind}:{name.upper()}"


def _file_with(ref_id: str, key: str) -> None:
    """Put an approved picture with the cast card or the location it shows."""
    if subj := _subject_of(key, store.list_subjects()):
        design.link_picture(subj["id"], ref_id)
        return
    mine = [r["id"] for r in _same(store.list_references(), key) if r["id"] != ref_id]
    if place := _place_of(key, mine, locations.cards()):
        locations.add_picture(place["id"], ref_id)


@store.writes
def file_new(ref_id: str, thing: str, name: str = "", kind: str = "") -> dict:
    """A picture the user just added. They have seen it, so it is approved
    as it lands. One they will sort later is never used until then."""
    if not thing and not name:
        return store.get_reference(ref_id)
    move(ref_id, thing or new_key(name, kind))
    early = None if store.load_wizard_analysis() else True
    return store.patch_reference(ref_id, {"early": early, "moved_from": None})


@store.writes
def move(ref_id: str, key: str) -> dict:
    """What a picture shows. It leaves the old cast card or location and
    joins the new one, and takes the new thing's setting."""
    refs, subjects = store.list_references(), store.list_subjects()
    rec = next((r for r in refs if r["id"] == ref_id), None)
    if rec is None:
        raise KeyError(ref_id)
    role, was = _role_for(key, refs, subjects), key_of(rec["role"])
    if was == key:
        return rec
    before = {k: rec.get(k) for k in _MOVES}
    before["cast"] = {s["id"]: s["ref_ids"].index(ref_id) for s in subjects
                      if ref_id in (s.get("ref_ids") or [])}
    _leave(ref_id)
    like = next((r for r in _same(refs, key) if r["id"] != ref_id), {})
    rec = store.rescope_reference(ref_id, role, like.get("controls") or [],
                                  like.get("does_not_control") or [],
                                  matched=bool(like.get("matched")))
    if not was:
        rec = store.set_reference_status(ref_id, "APPROVED", "ON SUPPLY")
    store.patch_reference(ref_id, {"moved_from": before})
    if rec["status"] == "APPROVED":
        _file_with(ref_id, key)
    return rec


_MOVES = ("role", "status", "status_reason", "controls", "does_not_control",
          "matched", "match_was", "main")


def _leave(ref_id: str) -> None:
    subjects = store.list_subjects()
    for s in subjects:
        s["ref_ids"] = [i for i in s.get("ref_ids") or [] if i != ref_id]
    store._save_subjects(subjects)
    locations.leave(ref_id)


@store.writes
def move_back(ref_id: str) -> dict:
    """Undo for `move`: the same record, in the same place on its card."""
    rec = store.get_reference(ref_id)
    if rec is None or not rec.get("moved_from"):
        raise KeyError(ref_id)
    before = dict(rec["moved_from"])
    on = before.pop("cast", {})
    _leave(ref_id)
    rec = store.patch_reference(ref_id, {**before, "moved_from": None})
    subjects = store.list_subjects()
    for s in subjects:
        if s["id"] in on:
            s["ref_ids"].insert(on[s["id"]], ref_id)
    store._save_subjects(subjects)
    if not on and rec["status"] == "APPROVED" and key_of(rec["role"]):
        _file_with(ref_id, key_of(rec["role"]))
    return rec


@store.writes
def set_match(key: str, on: list) -> list[str]:
    """One setting for every picture of a thing. Back at what it was to
    start, the pictures get their own words back and prompts read as before."""
    refs = store.list_references()
    mine = _same(refs, key, "")
    lead = next((r for r in mine if r["status"] == "APPROVED"), None)
    if lead is None:
        raise KeyError(key)
    every = [w for part in _choices(lead["role"]) for w in part]
    chosen = [w for w in every if w in on]
    if not chosen:
        raise ValueError("Keep at least one.")
    start = _on({**lead, **(lead.get("match_was") or {})})
    if chosen == [w for w in every if w in start]:
        change = None
    else:
        change = {"controls": chosen, "does_not_control": [w for w in every if w not in chosen],
                  "matched": True}
    store.set_shared_match([r["id"] for r in mine], change,
                           f"{_shown(key)}: shots match {', '.join(chosen).lower()}.")
    return chosen


@store.writes
def make_main(ref_id: str) -> dict:
    """The picture that comes first, here and wherever one is shown."""
    refs = store.list_references()
    rec = next((r for r in refs if r["id"] == ref_id and r["status"] == "APPROVED"), None)
    key = key_of(rec["role"]) if rec else ""
    if not key:
        raise KeyError(ref_id)
    if key.startswith("look:"):
        return send(ref_id)
    ids = [r["id"] for r in _same(refs, key)]
    store.set_main_reference(ref_id, ids)
    if subj := _subject_of(key, store.list_subjects()):
        store.link_subject_ref(subj["id"], ref_id)
        design.main_portrait(subj["id"], ref_id)
    elif (place := _place_of(key, ids, locations.cards())) and ref_id in place["pictures"]:
        locations.picture(place["id"], ref_id, "main")
    return {"instead_of": ""}


@store.writes
def send(ref_id: str) -> dict:
    """This picture goes with every take, first. The last one stops going."""
    refs = {r["id"]: r for r in store.list_references()}
    rec = refs.get(ref_id)
    if rec is None or rec["status"] != "APPROVED":
        raise KeyError(ref_id)
    head = store.role_head(rec["role"])
    if head not in LOOKS:
        raise ValueError("Only pictures of the look are sent with every take.")
    now = sent_of(key_of(rec["role"]))
    keep = [ref_id] + [i for i in now if i != ref_id][:store.STYLE_ATTACH_CAP - 1]
    left = [i for i in now if i not in keep]

    def put(state):
        said = state.setdefault("look_sent", {})
        said[head] = keep + [i for i in said.get(head) or [] if i not in keep + left and i in refs]
    store.update_app_state(put)
    return {"instead_of": _file(refs[left[0]], refs) if left else "", "was": now}


@store.writes
def send_these(ids: list) -> None:
    """Undo for `send`: exactly these, in this order."""
    refs = {r["id"]: r for r in store.list_references()}
    rows = [refs[i] for i in ids if i in refs]
    if not rows:
        raise KeyError("nothing to send")

    def put(state):
        said = state.setdefault("look_sent", {})
        head = store.role_head(rows[0]["role"])
        said[head] = [r["id"] for r in rows if store.role_head(r["role"]) == head]
    store.update_app_state(put)


@store.writes
def use(ref_id: str) -> dict:
    """The user's yes to a picture. It joins the card of what it shows. One
    nobody has sorted goes back to waiting for that."""
    rec = store.get_reference(ref_id)
    if rec is None:
        raise KeyError(ref_id)
    if store.role_head(rec["role"]) == UNSORTED:
        return store.set_reference_status(ref_id, "PROVISIONAL")
    rec = store.set_reference_status(ref_id, "APPROVED", "CHOSEN IN REFERENCE")
    if key := key_of(rec["role"]):
        _file_with(ref_id, key)
    return rec


def keep_both(a: str, b: str) -> None:
    for i in (a, b):
        if store.get_reference(i) is None:
            raise KeyError(i)
    store.update_app_state(lambda s: s.setdefault("kept_twice", []).append(f"{a}|{b}"))


@store.writes
def add_to_cast(key: str) -> dict:
    """A cast card for something that only had pictures, with all of them."""
    refs = store.list_references()
    mine = _ordered(key, _same(refs, key), None, None)
    if not mine or key.partition(":")[0] not in ("cast", "thing"):
        raise KeyError(key)
    head = store.role_head(mine[0]["role"])
    kind = next((k for k, h in store.SUBJECT_ROLE_PREFIX.items() if h == head), "PROP")
    subj = store.add_subject(_shown(key), kind, source="reference")
    for r in mine:
        store.link_subject_ref(subj["id"], r["id"])
    return store.get_subject(subj["id"])


@store.writes
def meet(subj: dict, names: list[str]) -> dict:
    """Pictures added before the script was read were filed under a name the
    user typed, often only a first name. A new cast card takes the ones that
    can only be its own. `names` is everyone the script has."""
    kind = "cast" if subj["kind"] == "CHARACTER" else "thing"
    whole = " ".join(subj["name"].split()).upper()
    first = whole.split(" ")[0]
    alone = sum(n.upper().split()[:1] == [first] for n in names) <= 1
    for r in store.list_references():
        if not r.get("early") or r["status"] != "APPROVED":
            continue
        said = key_of(r["role"]).partition(":")[2]
        if key_of(r["role"]).startswith("look:"):
            continue
        if said == whole or (alone and said == first):
            if key_of(r["role"]) == f"{kind}:{whole}":
                design.link_picture(subj["id"], r["id"])
            else:
                move(r["id"], f"{kind}:{whole}")
            store.patch_reference(r["id"], {"early": None})
    return store.get_subject(subj["id"]) or subj
