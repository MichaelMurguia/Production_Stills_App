"""The script by page and scene, and which scenes a breakdown covers.

The links live beside the breakdowns, in data/scene_links.json, never
inside them: writing to a locked sheet changes its version, and approvals
record the sheet their picture was rendered from.

    {"_draft": <sha of the draft>, "_heads": [[line, heading], ...],
     <spec_id>: [{"line": 952, "heading": "INT. GT40 – DAY"}, ...]}
"""
from __future__ import annotations

import bisect
import difflib
import re

from . import insights, paths, revisions, store
from .validation import NAME_STOPWORDS, norm_name, word_in

LINES_PER_PAGE = 55         # files with no pages of their own

_PAGE_FURNITURE = re.compile(
    r"^(\d{1,3}[A-Z]?\.?|\(?(MORE|CONTINUED)\)?:?|CONTINUED:.*)$")
_TIME = re.compile(
    r"\b(PRE[- ]DAWN|DAWN|SUNRISE|MORNING|DAY|AFTERNOON|SUNSET|DUSK|EVENING|"
    r"NIGHT|LATER|CONTINUOUS|SAME)\b(?!.*\b(PRE[- ]DAWN|DAWN|SUNRISE|MORNING|"
    r"DAY|AFTERNOON|SUNSET|DUSK|EVENING|NIGHT|LATER|CONTINUOUS|SAME)\b)")


# --------------------------------------------------------- lines and cues

# Some PDFs lose the break between a name and its line: "JOHNHow bad?".
# The capitals run one letter into the speech.
_GLUED = re.compile(r"^([A-Z][A-Z .'’-]*?[A-Z.])(\s*\([^)]*\))?"
                    r"(?=[A-Z“\"][a-z’']|\.\.\.|…)")
_AFTER_NAME = re.compile(r"[A-Z][a-z’']|[IA] |[A-Z]{2,}[!?.]|[“\"…]|\.\.\.")


def _speakers_run_in(lines: list[str]) -> set[str]:
    """The names in a draft whose cues are glued to their lines. Empty
    for a draft with proper cue lines."""
    alone, glued = 0, {}
    for raw in lines:
        t = raw.strip()
        if insights.cue_name(t):
            alone += 1
        m = _GLUED.match(t)
        if m and not insights.heading_parts(t):
            name = m[1].strip()
            if len(name) > 1 and not name.endswith("."):
                glued[name] = glued.get(name, 0) + 1
    if sum(glued.values()) <= alone:
        return set()
    names = {n for n, c in glued.items() if c > 1 or len(n) > 3}
    # A capital too many or too few: "JAK" and "CHARLIEI" beside JAKE and
    # CHARLIE. The name said more often is the name.
    def slip(n):
        end = n.split()[-1]
        return any(glued[o] > glued[n] and abs(len(o) - len(end)) == 1
                   and (o.startswith(end) or end.startswith(o))
                   for o in names if o != n)
    return {n for n in names if not slip(n)}


def _split_glued(t: str, names: list[str]):
    """(cue, speech) when the line opens with a known speaker."""
    for name in names:              # longest first
        if not t.startswith(name):
            continue
        rest = t[len(name):]
        m = re.match(r"\s*(\([^)]*\))\s*", rest)
        if m:                       # JOHN(CONT'D)You keep moving.
            tail = rest[m.end():]
            if tail and re.match(r"\((CONT|O\.? ?S|V\.? ?O)", m[1]):
                return f"{name} {m[1]}", tail
            if tail and not rest[:1].isspace():
                return name, f"{m[1]} {tail}"
        elif _AFTER_NAME.match(rest):
            return name, rest
    return None


def _kinds(lines: list[str], heads: set[int]) -> list[tuple[int, str, str]]:
    """(line, kind, text) for every line worth showing."""
    names = sorted(_speakers_run_in(lines), key=len, reverse=True)
    spaced = sum(1 for x in lines if not x.strip()) > len(lines) * .05
    out, talking, last = [], False, ""
    for i, raw in enumerate(lines):
        t = raw.strip()
        if not t:
            talking = False
            continue
        if _PAGE_FURNITURE.match(t):
            continue
        if i in heads:
            out.append((i, "heading", t))
            talking = False
            continue
        if (out and out[-1][1] == "heading" and out[-1][0] == i - 1
                and re.search(r"[-–—]$", out[-1][2]) and t == t.upper()
                or out and out[-1][1] == "heading" and re.match(r"[-–—]", t)):
            out[-1] = (out[-1][0], "heading", f"{out[-1][2]} {t}")
            continue                # a heading too long for its line
        split = _split_glued(t, names) if names else None
        if split:
            out += [(i, "cue", split[0]), (i, "dialogue", split[1])]
            talking = False
            continue
        if not names and insights.cue_name(t):
            out.append((i, "cue", t))
            talking, last = True, ""
            continue
        if insights.is_transition(t):
            out.append((i, "transition", t))
            talking = False
            continue
        if talking:
            # Extraction drops the blank line that ends a speech, so a
            # speech runs while its lines are as short as speeches are
            # and the one before it was full.
            carries = (not last or spaced or last.startswith("(")
                       or (25 <= len(last) <= 38 and len(t) <= 38))
            if carries:
                out.append((i, "dialogue", t))
                last = t
                continue
            talking = False
        out.append((i, "action", t))
    return out


def _printed(lines: list[str], page: list[int]):
    """(page of the file, number printed at its top or foot)."""
    for i, raw in enumerate(lines):
        m = re.fullmatch(r"(\d{1,3})\.?", raw.strip())
        if m and (i == 0 or i == len(lines) - 1
                  or page[i - 1] != page[i] or page[i + 1] != page[i]):
            yield page[i], m[1]


# --------------------------------------------------------------- the script

def script() -> dict:
    """Every page and scene of the current draft. Parsed, never inferred."""
    text = insights.screenplay_text()
    if not text.strip():
        return {"available": False, "paged": False, "pages": [], "scenes": []}
    lines = text.splitlines()
    heads = insights.scene_heads(lines)
    offsets = store.page_offsets()
    if offsets:
        at, page = 0, []
        for raw in text.splitlines(keepends=True):
            page.append(max(1, bisect.bisect_right(offsets, at)))
            at += len(raw)
        # The number printed on the page, where the draft prints one: a
        # title page is not page 1, and people cite what is printed.
        printed = [n - int(t) for n, t in _printed(lines, page)]
        shift = max(set(printed), key=printed.count) if printed else 0
        if shift > 0 and printed.count(shift) > len(offsets) // 2:
            page = [n - shift for n in page]
        last = page[-1]
    else:
        page = [i // LINES_PER_PAGE + 1 for i in range(len(lines))]
        last = page[-1]

    first = min([page[h["line"]] for h in heads if page[h["line"]] < 1],
                default=1)
    pages = [{"n": n, "lines": []} for n in range(first, last + 1)]
    said: dict[int, list[str]] = {}
    starts = [h["line"] for h in heads]
    k = -1
    for i, kind, t in _kinds(lines, set(starts)):
        while k + 1 < len(starts) and starts[k + 1] <= i:
            k += 1
        if page[i] < first:
            continue                # the title page
        pages[page[i] - first]["lines"].append({"i": i, "text": t, "kind": kind})
        if kind == "cue" and k >= 0:
            who = re.sub(r"\s*\(.*$", "", t).strip()
            if who and who not in said.setdefault(k, []):
                said[k].append(who)

    covered = covered_by()
    scenes = [{**h, "page": page[h["line"]],
               "time": (_TIME.search(h["heading"]) or [""])[0],
               "speakers": said.get(n, []),
               "spec_id": covered.get(h["line"])}
              for n, h in enumerate(heads)]
    return {"available": True, "paged": bool(offsets),
            "pages": pages, "scenes": scenes}


# ---------------------------------------------------------------- the links

def _draft() -> str:
    return str((store.load_app_state().get("screenplay") or {})
               .get("sha256") or "")


def _cited_scenes(spec: dict, lines: list[str], heads: list[dict]) -> list[dict]:
    """The scenes holding the breakdown's own quotes. A quote that sits in
    more than one place proves nothing, so it is not counted."""
    bodies = [insights._squash(" ".join(lines[h["line"]:e]))
              for h, e in zip(heads, [x["line"] for x in heads[1:]]
                              + [len(lines)])]
    hit = set()
    for row in spec.get("evidence_ledger") or []:
        quotes = ([str(row["quote"])] if row.get("quote")
                  else insights._QUOTE_RE.findall(str(row.get("source", ""))))
        for q in quotes:
            q = insights._squash(q)
            where = [n for n, b in enumerate(bodies) if q in b]
            if len(q) >= 12 and len(where) == 1 and bodies[where[0]].count(q) == 1:
                hit.add(where[0])
    return [heads[n] for n in sorted(hit)]


def _first_match(spec: dict, lines: list[str], heads: list[dict]) -> list[dict]:
    if spec.get("board_type") in ("ASSET", "MASTER"):
        return []       # drawn from the whole script, not from a scene
    at = (spec.get("autofill") or {}).get("scene_line")
    if isinstance(at, int):
        named = [h for h in heads if h["line"] == at]
        if named:
            return named
    return _cited_scenes(spec, lines, heads)


def _slim(heads) -> list[dict]:
    return [{"line": h["line"], "heading": h["heading"]} for h in heads]


def _moved(old: list[list], new: list[dict]) -> dict[int, dict]:
    """Old line -> the same scene in the new draft, by heading and order."""
    a, b = [h for _, h in old], [h["heading"] for h in new]
    out = {}
    for blk in difflib.SequenceMatcher(None, a, b, autojunk=False
                                       ).get_matching_blocks():
        for n in range(blk.size):
            out[old[blk.a + n][0]] = new[blk.b + n]
    # A scene moved to another place in the script, if it is the only one
    # of its name on both sides.
    for line, h in old:
        if line not in out and a.count(h) == 1 and b.count(h) == 1:
            out[line] = new[b.index(h)]
    return out


@store.writes
def links() -> dict[str, list[dict]]:
    """Each breakdown's scenes in the current draft. Settled once per
    breakdown and draft, then read back."""
    saved = store._read_json(paths.SCENE_LINKS, {}) or {}
    lines = insights.screenplay_text().splitlines()
    ids = [s["specification_id"] for s in store.list_specs()]
    out = {k: v for k, v in saved.items() if k in ids}
    if lines:
        heads, draft = insights.scene_heads(lines), _draft()
        if saved.get("_draft") not in (None, draft):
            now = _moved(saved.get("_heads") or [], heads)
            out = {k: _slim(sorted((now[x["line"]] for x in v
                                    if x["line"] in now),
                                   key=lambda h: h["line"]))
                   for k, v in out.items()}
            # A new heading over the same words is the same scene. One that
            # is gone may be back in the draft after.
            for sid in [k for k, v in out.items() if not v]:
                spec = store.get_spec(sid) or {}
                if spec.get("board_type") not in ("ASSET", "MASTER"):
                    out[sid] = _slim(_cited_scenes(spec, lines, heads))
        for sid in ids:
            if sid in out:
                continue
            spec = store.get_spec(sid) or {}
            parent = revisions.parent_of(spec)
            out[sid] = (list(out[parent]) if parent in out
                        else _slim(_first_match(spec, lines, heads)))
        keep = {"_draft": draft,
                "_heads": [[h["line"], h["heading"]] for h in heads], **out}
        if keep != saved:
            store._atomic_write_json(paths.SCENE_LINKS, keep)
    return out


@store.writes
def link(spec_id: str, line: int) -> None:
    """A breakdown was drafted from the scene at this line."""
    out = links()
    h = next((h for h in insights.scene_heads(
        insights.screenplay_text().splitlines()) if h["line"] == line), None)
    if h is None or out.get(spec_id) == _slim([h]):
        return
    saved = store._read_json(paths.SCENE_LINKS, {}) or {}
    saved[spec_id] = _slim([h])
    store._atomic_write_json(paths.SCENE_LINKS, saved)


@store.writes
def unlink(spec_id: str) -> None:
    saved = store._read_json(paths.SCENE_LINKS, {}) or {}
    if saved.pop(spec_id, None) is not None:
        store._atomic_write_json(paths.SCENE_LINKS, saved)


@store.writes
def follow(old: list[str], base: str, mine: list[dict] | None) -> None:
    """Revisions became one breakdown, which covers what the newest did."""
    saved = store._read_json(paths.SCENE_LINKS, {}) or {}
    for sid in old:
        saved.pop(sid, None)
    if mine is not None:
        saved[base] = mine
    store._atomic_write_json(paths.SCENE_LINKS, saved)


def covered_by() -> dict[int, str]:
    """Scene line -> the breakdown its heading opens: the first one that
    covers it, in that breakdown's newest revision."""
    out: dict[int, str] = {}
    for sid, scenes in links().items():
        for s in scenes:
            had = out.get(s["line"])
            if had is None or (
                    revisions.base_of(had) == revisions.base_of(sid)
                    and revisions.revision_of(sid) > revisions.revision_of(had)):
                out[s["line"]] = sid
    return out


def of_spec(spec_id: str) -> list[dict]:
    """The scenes a breakdown covers, with their pages."""
    mine = {x["line"] for x in links().get(spec_id, [])}
    return [s for s in script()["scenes"] if s["line"] in mine] if mine else []


def scene_text(scenes: list[dict]) -> str:
    """The screenplay's own words for these scenes."""
    lines = insights.screenplay_text().splitlines()
    starts = [h["line"] for h in insights.scene_heads(lines)] + [len(lines)]
    return "\n\n".join(
        "\n".join(lines[s["line"]:next(e for e in starts if e > s["line"])])
        for s in scenes)


# ------------------------------------------------- what the library holds

_KINDS = {"CHARACTER_LIKENESS": "CHARACTER", "SCENE_REFERENCE": "LOCATION",
          "LOCATION_GEOMETRY": "LOCATION"}


def _core(name: str) -> list[str]:
    """The words that say what a thing is: "P02 SHACK IN THE MEADOW" is a
    shack, "SAL'S CRYO-CHAMBER" a cryochamber of Sal's."""
    words = re.split(r"[^a-z0-9]+", norm_name(name))
    words = [w for w in words if w and not re.fullmatch(r"p\d+", w)]
    for n, w in enumerate(words):
        if n and w in ("in", "of", "at", "on", "near", "with", "from"):
            words = words[:n]
            break
    return [w for w in words if w not in NAME_STOPWORDS]


def _named(kind: str, name: str, text: str, places: list[str],
           shared: frozenset = frozenset()) -> bool:
    core = _core(name)
    if not core:
        return False
    if kind == "LOCATION":          # the scene is set there
        return any(all(word_in(w, norm_name(p)) for w in core)
                   for p in places)
    if kind == "CHARACTER":
        # As a name is written, Sal or SAL. "mark" and "craft" are words.
        return any(re.search(rf"\b({w.capitalize()}|{w.upper()})(?![A-Za-z0-9])",
                             text) for w in core if len(w) > 2)
    said = norm_name(text)          # GRM HOVER JET: "jet", or "hoverjet"
    # Two trucks in the library: "truck" is neither, "light truck" is one.
    last = " ".join(core[-2:]) if core[-1] in shared else core[-1]
    return any(word_in(w, said) or word_in(w + "s", said)
               for w in (last, "".join(core[-2:])))


def library_for(spec: dict) -> list[dict]:
    """The approved references this breakdown's scene names: in the script,
    the description or any of its panels. A place only when the breakdown is
    set there: a chase that cuts once to the base is not set at the base.

    A breakdown that covers several scenes speaks for itself. Its script
    holds every cutaway, and with them people who are never in its panels."""
    mine = of_spec(spec["specification_id"])
    where = str((spec.get("setting") or {}).get("location") or "").strip()
    places = [where] if where else [s["heading"] for s in mine]
    said = [scene_text(mine) if len(mine) == 1 else "", *places, spec.get("scene"),
            spec.get("subject")]
    for p in spec.get("panels") or []:
        said += [p.get("title"), p.get("purpose"),
                 *(p.get("required_objects") or [])]
    text = "\n".join(str(x) for x in said if x)
    found: dict[str, str] = {}
    for r in store.list_references():
        head, _, name = str(r.get("role") or "").partition("—")
        if r.get("status") == "APPROVED" and name.strip():
            found.setdefault(name.strip().upper(), _KINDS.get(head.strip(), ""))
    for s in store.list_subjects():
        if s.get("ref_ids"):
            found.setdefault(s["name"].strip().upper(),
                             "CHARACTER" if s.get("kind") == "CHARACTER" else "")
    lasts = [c[-1] for n, k in found.items() if not k and (c := _core(n))]
    shared = frozenset(w for w in lasts if lasts.count(w) > 1)
    held = _places_pictures(spec)
    return [{"name": n, "kind": k} for n, k in found.items()
            if held.get(n, False) or _named(k, n, text, places, shared)]


def _places_pictures(spec: dict) -> dict[str, bool]:
    """Names whose picture belongs to the place this breakdown is mainly
    set in, or that one of its panels chose. The link says so, not a name."""
    from . import locations
    ids = set()
    for p in [{}, *(x for x in spec.get("panels") or [] if x.get("location_id"))]:
        ids |= set((locations.for_panel(spec, p) or {}).get("pictures") or [])
    out = {}
    for r in store.list_references():
        if r.get("id") in ids:
            out[str(r.get("role") or "").partition("—")[2].strip().upper()] = True
    return out
