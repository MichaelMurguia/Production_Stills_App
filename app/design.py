"""What the Production Design page shows (2026-12-29).

One answer for the whole page: the film, its worlds, its cast, and what
is still left to do. `todo` is the only rule for "left", so the page, the
stage tab and the button that makes missing pictures always agree.
Nothing here spends money.
"""
from __future__ import annotations

import json
import re

from . import bible, generate, insights, language_previews, paths, store, wizard, worlds


def _cf(x) -> str:
    return str(x or "").strip().casefold()


def _set(x) -> str:
    """A value the read could not settle ("UNSTATED") is not a value."""
    return "" if wizard._no_period(x) else str(x).strip()


def _url(ref: dict, size: str = "md") -> str:
    return f"/api/references/{ref['id']}/image?size={size}"


# ------------------------------------------------------------ what's left

def pictures_of(subj: dict, refs: dict) -> tuple[list[dict], list[dict]]:
    """(in use, waiting to be chosen), the main picture first."""
    rows = [refs[i] for i in subj.get("ref_ids") or [] if i in refs]
    return ([r for r in rows if r["status"] == "APPROVED"],
            [r for r in rows if r["status"] == "PROVISIONAL"])


def picture_for(subj: dict) -> dict | None:
    """The one picture to send: the key image, else the latest one waiting."""
    ok, waiting = pictures_of(subj, {r["id"]: r for r in store.list_references()})
    return next(iter(ok or waiting[-1:]), None)


def questions(a: dict) -> list[dict]:
    said = a.get("question_answers") or {}
    return [{"q": q, "answer": str((said.get(q) or {}).get("answer") or ""),
             "later": bool((said.get(q) or {}).get("deferred"))}
            for q in a.get("unresolved") or [] if str(q).strip()]


# ----------------------------------------------------------- the approvals

APPROVALS = ("look", "worlds")


def approved() -> dict:
    """{look, worlds}: when the user approved each. A production that already
    had a breakdown when this began was approved by making it."""
    got = store.load_app_state().get("approved")
    if got is None and store.list_specs():
        now = store.utcnow()

        def put(state):
            state.setdefault("approved", {k: now for k in APPROVALS})
        got = store.update_app_state(put)["approved"]
    return dict(got or {})


def approve(what: str) -> dict:
    """The user agrees to the look, or to the worlds. Changing either later
    does not ask again."""
    if what not in APPROVALS:
        raise KeyError(what)
    if not bible.load_text().strip():
        raise PermissionError("Production Design is not finished yet.")
    before = approved()

    def put(state):
        state["approved"] = {**before, what: before.get(what) or store.utcnow()}
    store.update_app_state(put)
    return gate()


def gate(ph: str = "") -> dict:
    """Whether a breakdown can be made, and what it waits for: `building`,
    `bible`, `both`, `look` or `worlds`. The only answer, for the server and
    every page."""
    from . import world_build
    done = approved()
    left = [k for k in APPROVALS if not done.get(k)]
    why = ""
    if not bible.load_text().strip() or left:
        ph = ph or phase(world_build.status(), store.load_wizard_analysis() or {},
                         store.list_subjects())
        why = ("building" if ph == "building" else "bible" if not bible.load_text().strip()
               else "both" if len(left) > 1 else left[0])
    return {"can_break_down": not why, "waits_for": why, "approved": done}


def set_prohibited(items: list) -> list[str]:
    """What no picture in this production may show. Only this list changes in
    `project_state.json`; the rest of the file stays as it was."""
    said = [" ".join(str(x).split())[:200] for x in items]
    with paths.SWITCH_LOCK:
        state = {}
        if paths.PROJECT_STATE.exists():
            state = json.loads(paths.PROJECT_STATE.read_text(encoding="utf-8"))
        state["prohibited_inventions"] = [x for x in said if x]
        paths.PROJECT_STATE.parent.mkdir(parents=True, exist_ok=True)
        store._atomic_write_json(paths.PROJECT_STATE, state)
    return generate.project_negatives()


def phase(build: dict, a: dict, subjects: list[dict]) -> str:
    """noscript, first, building or ready."""
    from . import the_read
    if build.get("state") == "running" or (not a and the_read.running()):
        return "building"
    if paths.BIBLE.exists() or build.get("ran") or build.get("consented") \
            or (subjects and a):
        return "ready"
    return "first" if store.load_app_state().get("screenplay") or a else "noscript"


def todo(cap: dict | None = None) -> dict:
    """{phase, left, items}. `left` counts what is required; the open
    questions are optional and never counted."""
    from . import world_build
    cap = cap or generate.capability()
    a, subjects = store.load_wizard_analysis() or {}, store.list_subjects()
    refs = {r["id"]: r for r in store.list_references()}
    build = world_build.status()
    ph = phase(build, a, subjects)
    items: list[dict] = []
    if ph != "ready":
        return {"phase": ph, "left": 0, "items": items}
    if bible.load_text().strip():
        done = approved()
        items += [{"k": f"approve_{k}"} for k in APPROVALS if not done.get(k)]
    words, pics = cap["narrative"]["usable"], cap["image"]["usable"]
    if not (words and pics):
        items.append({"k": "model", "off": cap["keys_suppressed"],
                      "needs": "" if not words and not pics else "image" if words else "text"})
    if build.get("state") in ("interrupted", "incomplete") and build.get("consented"):
        why = next((f"{s['label']}: {s['detail']}" for s in build.get("steps") or []
                    if s["state"] == "failed"), "")
        items.append({"k": "build", "why": why})
    none, choose = [], []
    for s in subjects:
        ok, wait = pictures_of(s, refs)
        if not ok:
            (choose if wait else none).append(s["id"])
    if choose:
        items.append({"k": "choose", "ids": choose})
    if none:
        items.append({"k": "cast", "ids": none})
    if not world_build.time_place_stated():
        items.append({"k": "time"})
    left = len(items)
    open_q = sum(1 for q in questions(a) if not q["answer"] and not q["later"])
    if open_q:
        items.append({"k": "questions", "n": open_q})
    return {"phase": ph, "left": left, "items": items}


# ------------------------------------------------------------- the worlds

def _line(body: str, label: str) -> str:
    m = re.search(rf"^\s*\*\*{re.escape(label)}:\*\*[ \t]*(.*)$", body, re.M | re.I)
    return m.group(1).strip() if m else ""


def _with_line(body: str, label: str, value: str) -> str:
    """The section with one labelled line changed, added or taken out.
    Every other line is left as it is."""
    value = " ".join(value.split())
    new = f"**{label}:** {value}" if value else ""
    pat = re.compile(rf"^\s*\*\*{re.escape(label)}:\*\*.*$", re.M | re.I)
    if pat.search(body):
        return pat.sub(lambda _: new, body, count=1)
    return f"{body.rstrip()}\n\n{new}".strip() if new else body


def _bullets(body: str) -> list[str]:
    """The first list in a section: how the world is built."""
    out: list[str] = []
    for ln in body.splitlines():
        m = re.match(r"^\s*[-*]\s+(.+)$", ln)
        if m and not ln.lstrip().startswith("**"):
            out.append(m.group(1).strip())
        elif out and ln.strip():
            break
    return out


def _with_bullets(body: str, items: list[str]) -> str:
    lines, first, last = body.splitlines(), None, None
    for i, ln in enumerate(lines):
        if re.match(r"^\s*[-*]\s+.+$", ln) and not ln.lstrip().startswith("**"):
            first = i if first is None else first
            last = i
        elif first is not None and ln.strip():
            break
    new = [f"- {x}" for x in items]
    if first is None:
        return "\n".join([*lines, "", *new]).strip()
    return "\n".join([*lines[:first], *new, *lines[last + 1:]]).strip()


def _exclude(body: str) -> list[str]:
    return [x.strip() for x in _line(body, "Must exclude").split(";") if x.strip()]


def _section(sections: dict, name: str) -> tuple[str, str]:
    """(the heading as the Bible spells it, its text)."""
    key = next((k for k in sections if name and _cf(k) == _cf(name)), "")
    return key, sections.get(key, "")


def _bible_parts() -> dict:
    top = bible.parse_sections(bible.load_text())
    sub = lambda k: bible.parse_sections(top.get(k, ""), level=3)
    return {"top": top, "materials": sub(bible.MATERIALS_SECTION),
            "envs": sub(bible.ENVIRONMENTS_SECTION)}


def _materials(parts: dict, name: str) -> list[str]:
    for k, v in parts["materials"].items():
        if name and _cf(name) in [_cf(x) for x in k.split("/")]:
            return _bullets(v)
    return []


def _panels_by_language() -> dict[str, list[dict]]:
    """Approved panels under their MAIN language only, newest first."""
    out: dict[str, list[dict]] = {}
    for meta in store.list_specs():
        sid = meta["specification_id"]
        spec = store.get_spec(sid) or {}
        by = {str(p.get("id")): p for p in spec.get("panels") or []}
        for c in generate.list_candidates(sid):
            if c.get("status") != "APPROVED":
                continue
            p = by.get(str(c.get("panel_id", ""))) or {}
            langs = p.get("design_languages") or spec.get("design_languages") or []
            if langs:
                cid = c["candidate_id"]
                out.setdefault(_cf(langs[0]), []).append({
                    "key": f"panel:{sid}/{cid}", "at": str(c.get("created_at") or ""),
                    "name": str(p.get("title") or c.get("panel_id") or ""),
                    "url": f"/api/specs/{sid}/candidates/{cid}/image?size=md"})
    for rows in out.values():
        rows.sort(key=lambda r: r["at"], reverse=True)
    return out


def _swatches(refs: list[dict]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for r in refs:
        if store.role_head(r.get("role", "")) != "COLOR_PALETTE" or r["status"] == "REJECTED":
            continue
        p = wizard.parse_swatch_notes(r.get("notes", ""))
        if p["hex"]:
            out.setdefault(_cf(p["language"]), []).append(
                {**p, "ref_id": r["id"], "proposed": r["status"] == "PROVISIONAL"})
    return out


def _description(w: dict, lang: dict, envs: list[dict]) -> str:
    return (str(lang.get("description") or "").strip() or str(w.get("description") or "")
            or " ".join(str(e.get("notes") or "").strip() for e in envs))


def _world_rows(a: dict, subjects: list[dict], refs: dict, places_: list[dict]) -> list[dict]:
    parts = _bible_parts()
    prev = language_previews.status()
    lp = {_cf(x["name"]): x for x in prev["languages"]}
    ep = {_cf(x["name"]): x for x in prev["environments"]}
    langs = {_cf(w.get("name")): w for w in a.get("design_worlds") or []}
    envs = {_cf(e.get("name")): e for e in a.get("environments") or []}
    panels, palette = _panels_by_language(), _swatches(list(refs.values()))
    places: dict[str, list[dict]] = {}
    for l in places_:
        places.setdefault(l["world"], []).append(l)
    belongs = {s["id"]: next(iter(generate.subject_languages(s)), "")
               or s.get("design_language") or s.get("read_language") or "" for s in subjects}
    out, every = [], worlds.listing()
    for w in every:
        lang = langs.get(_cf(w["language"])) or {}
        mine = [envs[_cf(e)] for e in w["environments"] if _cf(e) in envs]
        _, body = _section(parts["top"], w["language"])
        pics = [{k: p[k] for k in ("key", "name", "url")} for p in panels.get(_cf(w["language"]), [])
                ] if w["language"] else []
        cards = [lp[_cf(w["language"])]] if _cf(w["language"]) in lp else []
        cards += [ep[_cf(e["name"])] for e in mine if _cf(e["name"]) in ep]
        pics += [{"key": f"preview:{c['slug']}", "name": c["name"], "url": c["url"]}
                 for c in cards if c["url"]]
        pics += [{"key": f"location:{p['id']}", "name": l["name"],
                  "url": f"/api/references/{p['id']}/image?size=md"}
                 for l in places.get(w["id"], []) for p in l["pictures"]
                 if p["status"] == "APPROVED"]
        main = next((p for p in pics if p["key"] == w.get("picture")), pics[0] if pics else None)
        card = cards[0] if cards else {}
        same = card.get("same_as", "")
        out.append({
            "id": w["id"], "name": w["name"], "language": w["language"],
            "description": _description(w, lang, mine),
            "keywords": list(lang.get("keywords") or []),
            "proposed": [x["name"] for x in ([lang] if lang else []) + mine
                         if x.get("status") == "PROPOSED"],
            "build": _bullets(body), "exclude": _exclude(body),
            "materials": _materials(parts, w["language"])
            or [str(e["material"]) for e in mine if e.get("material")],
            "air": [{"name": e["name"], "text": " ".join(
                str(e.get(k) or "").strip() for k in ("light", "notes") if e.get(k))}
                for e in mine],
            "covered": bool(card.get("covered")), "same_as": same,
            "same_world": next((x["id"] for x in every
                                if same and _cf(x["language"]) == _cf(same)), ""),
            "cards": [{k: c[k] for k in ("name", "kind", "state", "covered", "previous",
                                         "rendering", "url")} for c in cards],
            "swatches": palette.get(_cf(w["language"]), []) if w["language"] else [],
            "pictures": pics, "picture": main, "rendering": any(c["rendering"] for c in cards),
            "cast": [s["id"] for s in subjects
                     if w["language"] and _cf(belongs[s["id"]]) == _cf(w["language"])],
            "locations": len(places.get(w["id"], []))})
    return out


def _in_library(subj: dict, refs: dict) -> dict | None:
    """A picture of this person already in the library, on no card."""
    head, name = store.SUBJECT_ROLE_PREFIX[subj["kind"]], _cf(subj["name"])
    for r in refs.values():
        if (r["status"] == "APPROVED" and r["id"] not in (subj.get("ref_ids") or [])
                and store.role_head(r["role"]) == head
                and re.search(rf"(?<!\w){re.escape(name)}(?!\w)",
                              _cf(f"{r['role']} {r.get('notes', '')}"))):
            return {"id": r["id"], "url": _url(r)}
    return None


def page() -> dict:
    from . import locations, the_read, world_build
    a = store.load_wizard_analysis() or {}
    subjects, rows = store.list_subjects(), store.list_references()
    refs = {r["id"]: r for r in rows}
    said, cap = store.interview_answers(), generate.capability()
    left = todo(cap)
    counts = insights.subject_scene_counts(
        [s["name"] for s in subjects]
        + [str(x.get("name") or "") for x in a.get("subjects") or [] if isinstance(x, dict)])
    places = locations.listing()
    ws = _world_rows(a, subjects, refs, places["locations"]) if a else []
    of = {sid: w["id"] for w in ws for sid in w["cast"]}
    cast = []
    for s in subjects:
        ok, wait = pictures_of(s, refs)
        mine = "altered" in s
        cast.append({
            "id": s["id"], "name": s["name"], "show": locations.display_name(s["name"]), "kind": s["kind"], "subtitle": s.get("subtitle", ""),
            "description": s.get("description", ""), "traits": s.get("traits") or [],
            "scenes": counts.get(s["name"], 0), "world": of.get(s["id"], ""),
            "chosen_world": bool(s.get("design_language")),
            "heritage": s.get("heritage") or s.get("read_heritage") or "",
            "heritage_mine": bool(s.get("heritage")), "heritage_why": s.get("heritage_why", ""),
            "altered": s["altered"] if mine else s.get("read_altered", ""),
            "pictures": [{"id": r["id"], "url": _url(r)} for r in ok],
            "waiting": [{"id": r["id"], "url": _url(r)} for r in wait],
            "library": None if ok else _in_library(s, refs)})
    cast.sort(key=lambda c: -c["scenes"])
    have = {_cf(s["name"]) for s in subjects}
    uncast = [{**{k: x.get(k) or "" for k in ("name", "subtitle", "description")},
               "show": locations.display_name(str(x["name"])),
               "kind": str(x.get("kind") or "CHARACTER").upper(), "traits": x.get("traits") or [],
               "scenes": counts.get(str(x.get("name") or ""), 0)}
              for x in a.get("subjects") or []
              if isinstance(x, dict) and x.get("name") and _cf(x["name"]) not in have]
    script = store.load_app_state().get("screenplay") or {}
    missing = [{"kind": "cast", "id": c["id"], "name": c["show"]}
               for c in cast if not c["pictures"] and not c["waiting"]]
    missing += [{"kind": "world", "id": w["id"], "name": w["name"]}
                for w in ws if not w["picture"] and not w["same_as"]]
    palette = _swatches(rows)
    return {
        **left, "gate": gate(left["phase"]), "reading": the_read.running(), "build": world_build.status(), "capability": cap,
        "matches_pictures": generate.sends_plates(generate.image_engine() or generate.DEFAULT_PROVIDER),
        "prohibited": generate.project_negatives(),
        "logline": str(a.get("logline") or ""),
        "story": {"period": said["period"] or _set(a.get("period")),
                  "place": said["place"] or _set(a.get("place")),
                  "stated": world_build.time_place_stated(),
                  "film_type": said["film_type"] or _set(a.get("film_type")),
                  "tone": said["tone"] or _set(a.get("tone"))},
        "answers": said, "worlds": ws, "cast": cast, "uncast": uncast,
        "places": places, "missing": missing, "questions": questions(a),
        "loose_swatches": [s for k, v in palette.items()
                           if k not in {_cf(w["language"]) for w in ws if w["language"]} for s in v],
        "has_read": bool(a), "script": {k: script.get(k, "") for k in ("file", "sha256")},
        "older_read": bool(a.get("screenplay_sha256") and script)
        and a["screenplay_sha256"] != script.get("sha256", ""),
        "bible": {"saved": paths.BIBLE.exists(),
                  "rev": int(store.load_app_state().get("bible_rev", 0))}}


# ------------------------------------------------------------ the changes

def _write_section(name: str, change) -> bool:
    """Change one language's section, when the Bible has one."""
    text = bible.load_text()
    key, body = _section(bible.parse_sections(text), name)
    if not key:
        return False
    new = change(body)
    if new != body:
        bible.save_document(bible.replace_section(text, key, new + "\n"))
    return True


def _write_environment(name: str, words: str) -> None:
    """The same words on the environment's own entry, when the Bible has
    one: that entry is what a prompt carries."""
    text = bible.load_text()
    body = bible.parse_sections(text).get(bible.ENVIRONMENTS_SECTION, "")
    key, entry = _section(bible.parse_sections(body, level=3), name)
    if key:
        entries = bible.parse_sections(body, level=3)
        entries[key] = _with_line(entry, "Light and air", words)
        bible.save_document(bible.replace_section(
            text, bible.ENVIRONMENTS_SECTION,
            "\n\n".join(f"### {k}\n{v}" for k, v in entries.items()) + "\n"))


@store.writes
def save_world(wid: str, fields: dict) -> dict:
    """The user's own words for a world: in the read, and in its section
    of the Art Bible when it has one."""
    w = worlds.get(wid)
    if w is None:
        raise KeyError(wid)
    a = store.load_wizard_analysis() or {}
    lang = next((x for x in a.get("design_worlds") or []
                 if w["language"] and _cf(x.get("name")) == _cf(w["language"])), None)
    envs = [x for x in a.get("environments") or []
            if _cf(x.get("name")) in map(_cf, w["environments"])]
    was = json.dumps([a, w["name"]]), bible.load_text()
    # The page sends every box, so only a description that differs is an edit.
    reworded = "description" in fields and (
        str(fields["description"]).split() != _description(w, lang or {}, envs).split())
    if "name" in fields and str(fields["name"]).strip():
        worlds.rename(wid, str(fields["name"]).strip())
    if reworded:
        words = str(fields["description"]).strip()
        if lang is not None:
            lang["description"] = words
        elif len(envs) == 1:
            envs[0]["notes"] = words
        else:       # said of all of them, so it is no one environment's
            worlds.describe(wid, words)
    if "keywords" in fields and lang is not None:
        keys = [str(k).strip() for k in fields["keywords"] if str(k).strip()]
        if keys != (lang.get("keywords") or []):
            lang["keywords"] = keys
    for name, words in (fields.get("air") or {}).items():
        e = next((x for x in envs if _cf(x.get("name")) == _cf(name)), None)
        if e is not None:
            e["notes"] = str(words).strip()
            e.pop("light", None)
            _write_environment(e["name"], e["notes"])
        elif str(words).strip():
            new = str(name or w["name"]).strip().upper()
            if any(_cf(x.get("name")) == _cf(new) for x in a.get("environments") or []):
                raise FileExistsError(f"{new} is already in this film.")
            a.setdefault("environments", []).append(
                {"name": new, "notes": str(words).strip(), "keywords": [], "locations": []})
            store.save_wizard_analysis(a)
            worlds.link(new, wid)
    if fields.get("own"):
        for x in ([lang] if lang else []) + envs:
            x.pop("same_as", None)
    clean = lambda k: [" ".join(str(x).split()) for x in fields[k] if str(x).strip()]
    written = False
    if w["language"] and (reworded or {"build", "exclude"} & set(fields)):
        def change(body: str) -> str:
            if reworded:
                body = _with_line(body, "Design language", str(fields["description"]))
            if "build" in fields and clean("build") != _bullets(body):
                body = _with_bullets(body, clean("build"))
            if "exclude" in fields and clean("exclude") != _exclude(body):
                body = _with_line(body, "Must exclude", "; ".join(clean("exclude")))
            return body
        written = _write_section(w["language"], change)
    # Changing a suggested world is keeping it.
    now = json.dumps([a, (worlds.get(wid) or w)["name"]]), bible.load_text()
    if fields.get("confirm") or reworded or now != was:
        for x in ([lang] if lang else []) + envs:
            x.pop("status", None)
    store.save_wizard_analysis(a)
    return {"id": wid, "in_bible": written}


@store.writes
def add_world(name: str, description: str = "") -> dict:
    name = " ".join(str(name or "").split())
    if not name:
        raise ValueError("Give the world a name first.")
    a = store.load_wizard_analysis() or {}
    if any(_cf(x.get("name")) == _cf(name) for x in a.get("design_worlds") or []):
        raise FileExistsError(f"There is already a world called {name}.")
    ((a.get("merged") or {}).get("design_worlds") or {}).pop(_cf(name), None)
    a.setdefault("design_worlds", []).append(
        {"name": name, "description": str(description or "").strip(), "keywords": []})
    store.save_wizard_analysis(a)
    return next(w for w in worlds.listing() if _cf(w["language"]) == _cf(name))


@store.writes
def delete_world(wid: str) -> dict:
    """Out of the read. The Bible's text and every picture stay."""
    w = worlds.get(wid)
    if w is None:
        raise KeyError(wid)
    a = store.load_wizard_analysis() or {}
    gone = set(map(_cf, w["environments"]))
    a["design_worlds"] = [x for x in a.get("design_worlds") or []
                          if not w["language"] or _cf(x.get("name")) != _cf(w["language"])]
    a["environments"] = [x for x in a.get("environments") or [] if _cf(x.get("name")) not in gone]
    store.save_wizard_analysis(a)
    return {"deleted": wid}


def render_world(wid: str, provider: str = "") -> dict:
    """One picture of a world. Its Art Bible section is written first when
    it has none, because every picture is drawn from the Bible."""
    w = worlds.get(wid)
    if w is None:
        raise KeyError(wid)
    if not bible.load_text().strip():
        raise ValueError("Write the Art Bible first.")
    kind, name = ("language", w["language"]) if w["language"] else (
        "environment", w["environments"][0])
    if not language_previews._bible_covers(name, kind, bible.load_text()):
        out = wizard.cover_bible({kind + "s": [name]}, provider, force=True)
        if not out["added"]:
            raise ValueError(f"The model wrote nothing for {name}. Try again.")
    out = language_previews.render(name, kind)
    worlds.set_picture(wid, f"preview:{out['slug']}")
    return {"url": out["url"]}


@store.writes
def main_portrait(sid: str, ref_id: str) -> dict:
    """The key image: every prompt uses it first, and it stands for them
    wherever one picture is shown."""
    subjects = store.list_subjects()
    s = next((x for x in subjects if x["id"] == sid), None)
    if s is None or ref_id not in s["ref_ids"]:
        raise KeyError(ref_id if s else sid)
    s["ref_ids"] = [ref_id] + [r for r in s["ref_ids"] if r != ref_id]
    store._save_subjects(subjects)
    return s


@store.writes
def take_out(sid: str, ref_id: str) -> dict:
    """Take a picture off a cast member. It is kept, and put_back returns
    it. The next picture in use becomes the key image."""
    subjects = store.list_subjects()
    s = next((x for x in subjects if x["id"] == sid), None)
    if s is None or ref_id not in s["ref_ids"]:
        raise KeyError(ref_id if s else sid)
    rest = [r for r in s["ref_ids"] if r != ref_id]
    if any(ref_id in (x.get("ref_ids") or []) for x in subjects if x["id"] != sid):
        s["ref_ids"] = rest             # someone else still uses it
    else:
        s["ref_ids"] = rest + [ref_id]
        store.set_reference_status(ref_id, "REJECTED", "TAKEN OUT IN PRODUCTION DESIGN")
    store._save_subjects(subjects)
    return s


@store.writes
def put_back(sid: str, ref_id: str) -> dict:
    s = store.get_subject(sid)
    if s is None or ref_id not in s["ref_ids"]:
        raise KeyError(ref_id if s else sid)
    first = not _in_use(s)
    store.set_reference_status(ref_id, "APPROVED", "CHOSEN IN PRODUCTION DESIGN")
    return main_portrait(sid, ref_id) if first else s


def key_images(refs: list[dict]) -> set[str]:
    """The one picture that stands for each cast member."""
    by = {r["id"]: r for r in refs}
    return {ok[0]["id"] for s in store.list_subjects() if (ok := pictures_of(s, by)[0])}


@store.writes
def link_picture(sid: str, ref_id: str) -> dict:
    s = store.link_subject_ref(sid, ref_id)
    return main_portrait(sid, ref_id) if [r["id"] for r in _in_use(s)] == [ref_id] else s


def _in_use(subj: dict) -> list[dict]:
    return pictures_of(subj, {r["id"]: r for r in store.list_references()})[0]


def renders_of(sid: str) -> dict:
    """What can become a picture of this cast member: the takes of every
    panel that requires them, approved first, and what was taken out."""
    subj = store.get_subject(sid)
    if subj is None:
        raise KeyError(sid)
    subjects, takes = store.list_subjects(), []
    for meta in store.list_specs():
        spec_id = meta["specification_id"]
        spec = store.get_spec(spec_id) or {}
        here = {str(p.get("id")): p for p in spec.get("panels") or []
                if any(x["id"] == sid for o in p.get("required_objects") or []
                       for x in generate.subjects_for_object(str(o), subjects))}
        for c in generate.list_candidates(spec_id) if here else []:
            p = here.get(str(c.get("panel_id", "")))
            if p is None or c.get("status") == "REJECTED":
                continue
            cid = c["candidate_id"]
            takes.append({"spec_id": spec_id, "id": cid, "panel": str(p.get("id")),
                          "name": str(p.get("title") or p.get("id") or ""),
                          "approved": c.get("status") == "APPROVED",
                          "at": str(c.get("created_at") or ""),
                          "url": f"/api/specs/{spec_id}/candidates/{cid}/image"})
    takes.sort(key=lambda t: t["at"], reverse=True)
    takes.sort(key=lambda t: not t["approved"])
    refs = {r["id"]: r for r in store.list_references()}
    return {"takes": takes,
            "removed": [{"id": i, "url": _url(refs[i])} for i in reversed(subj["ref_ids"])
                        if i in refs and refs[i]["status"] == "REJECTED"]}


def picture_from_take(sid: str, spec_id: str, cand_id: str, rect: dict | None = None) -> dict:
    """A copy of a take, or of the part of it they are in, as one of their
    pictures. The user picked it, so it is approved as it lands."""
    import io

    from PIL import Image
    subj = store.get_subject(sid)
    if subj is None:
        raise KeyError(sid)
    src = generate.candidate_image_path(spec_id, cand_id)
    if src is None:
        raise KeyError(cand_id)
    content = src.read_bytes()
    if rect:
        try:
            x, y, w, h = (min(1.0, max(0.0, float(rect[k]))) for k in "xywh")
        except (KeyError, TypeError, ValueError):
            raise ValueError("That part of the picture could not be read.")
        if w < 0.02 or h < 0.02:
            raise ValueError("Choose a larger part of the picture.")
        with Image.open(io.BytesIO(content)) as im:
            im = im.convert("RGB")
            buf = io.BytesIO()
            im.crop((round(x * im.width), round(y * im.height),
                     round(min(1.0, x + w) * im.width),
                     round(min(1.0, y + h) * im.height))).save(buf, "PNG")
        content = buf.getvalue()
    ref = store.add_reference(
        f"{cand_id} ({spec_id}).png", content,
        f"{store.SUBJECT_ROLE_PREFIX[subj['kind']]} — {subj['name'].upper()}", [], [],
        notes=f"{'cropped' if rect else 'copied'} from {cand_id} of {spec_id}")
    store.set_reference_status(ref["id"], "APPROVED", "CHOSEN IN PRODUCTION DESIGN")
    return link_picture(sid, ref["id"])
