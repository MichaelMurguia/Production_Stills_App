"""Casting: who the characters are, by heritage, drawn from the screenplay
and the place it is set.

User, 2026-10-17: "You are literally making everyone a white person. You
should derive heritage and race from the screenplay ... what would a
southwestern town in New Mexico be made up of in terms of diversity? If it
is a backwoods small town in Northern California it would be realistic to
be mainly white - but not all. If it were the Bronx, perhaps more black,
but not all. This needs to be from census data or other knowledge so race
is represented realistically."

Why it happened: the read is told to describe only what the screenplay
states, and most screenplays never state a character's heritage. A
portrait prompt with no heritage in it gets the image engine's default,
and the default is white. Saying nothing was a choice, and the wrong one.

So each character gets a heritage, and says where it came from:

- SCREENPLAY - the script states or plainly implies it: a description,
  a name, family, a language spoken, a nationality, a community.
- SETTING - the script does not say, so it is cast the way the place and
  era the story is set in is actually made up, from census figures or
  the historical record. Realistic, so mostly the majority where there is
  one, and never all of one group unless the place truly is.

The user's own choice (`heritage`) always wins over the read's
(`read_heritage`), and the character page shows both the value and its
basis, with a way to change it.
"""
from __future__ import annotations

import json

from . import autofill, generate, insights, store

BASES = ("screenplay", "setting")


NOT_HUMAN = "not human"

# The casting pass a character has had. 2 asks, as well as heritage,
# whether the screenplay alters the body (2026-10-21: the Beltminers
# Genetics — "massive", "towering", "bullets sparking off his skin",
# "Genetics can be altered. Shaped." — were cast as an everyday ethnicity
# and drawn as ordinary people, because casting knew only "a heritage" or
# "not human").
CAST_V = 2


def heritage(subj: dict) -> str:
    """The heritage a render uses: the user's, else the read's."""
    return (str(subj.get("heritage", "")).strip()
            or str(subj.get("read_heritage", "")).strip())


def heritage_line(subj: dict) -> str:
    """What a prompt says about it: nothing for a creature, which is cast
    (so never drawn as the engine's default person) but has no heritage."""
    h = heritage(subj)
    return "" if h.casefold() == NOT_HUMAN else h


def altered(subj: dict) -> str:
    """What the screenplay changes about this person's body, if anything:
    the user's words when they have set them (even to nothing), else the
    casting pass's."""
    if "altered" in subj:
        return str(subj.get("altered") or "").strip()
    return str(subj.get("read_altered", "") or "").strip()


def _checked(s: dict) -> bool:
    return int(s.get("cast_v") or 0) >= CAST_V


def _uncast() -> list[dict]:
    """Characters with no heritage, or not yet asked whether they are
    altered. A heritage already given is kept: they are asked only the
    second question."""
    return [s for s in store.list_subjects()
            if s.get("kind") == "CHARACTER" and not (heritage(s) and _checked(s))]


def _instructions(subjects: list[dict]) -> str:
    from . import story_refs
    a = store.load_wizard_analysis() or {}
    # The references often say what the screenplay does not: a family, a
    # hometown, a surname's origin (2026-10-17). The screenplay still wins.
    refs = story_refs.block(limit=40_000)
    time_ = generate.production_period() or "not stated"
    place = generate.production_place() or "not stated"
    rows = []
    for s in subjects:
        try:
            quotes = [q["line"] for q in insights.subject_evidence(
                s["name"], quotes=4).get("quotes") or []]
        except Exception:
            quotes = []
        rows.append({"name": s["name"],
                     "description": s.get("description", ""),
                     "traits": s.get("traits") or [],
                     "already_cast": heritage(s),
                     "screenplay_lines": quotes})
    return f"""You are casting a film. For each character below, say what heritage
the actor playing them has - ancestry, ethnicity and skin tone, in the plain
words a casting director would use (e.g. "Mexican-American, medium-brown
skin", "Diné (Navajo)", "Black, dark skin", "white, Irish descent, fair",
"Korean", "mixed Black and white").

THE FILM
Logline: {a.get("logline", "")}
Time: {time_}
Place: {place}

HOW TO DECIDE, in this order:
1. SCREENPLAY - if the script states or plainly implies a character's
   heritage (their description, their name, their family, a language they
   speak, a nationality, a community they belong to), use it. basis =
   "screenplay".
2. SETTING - otherwise cast them as the time and place is really made up.
   Use what you know of census figures and the historical record for that
   place and era. A town in northern New Mexico is largely Hispanic and
   white with a Native American community; a small town in the far north of
   California is mostly white, but not entirely; a neighbourhood in the
   South Bronx is largely Hispanic and Black, but not entirely. Across the
   whole cast, the mix should look like that place - mostly its majority
   where it has one, with the other groups present at realistic rates.
   Never cast everyone as one group unless the place truly is. Never apply
   a quota. basis = "setting".
3. AN INVENTED PLACE - cast it from the real cultures the screenplay
   models it on; if it models none, cast a realistically varied mix.

A character with "already_cast" keeps that heritage: return it unchanged,
and answer "altered" for them.

A character the screenplay gives a role or rank to is cast the same way:
the role does not change the place's makeup.

A character who is not a human being - an alien, a creature, a robot, an
animal - has no heritage: heritage = "not human", basis = "screenplay".

ALTERED HUMANS. A human whose body the screenplay changes - engineered,
mutated, augmented, cybernetic, superhuman, a hybrid that is still a person -
is cast with a heritage like anyone else, AND gets "altered": what the
screenplay says is different about that body, in plain physical words a
concept artist can draw (size, build, skin, eyes, strength, what grows or
is fitted). Only what the screenplay's lines say or plainly imply; "" for
an ordinary person. A whole group named as one character (a faction, a
people) is cast as the group.

Return ONLY a JSON object:
{{
  "population": "one sentence: the makeup of this time and place you cast from",
  "characters": [
    {{"name": "exactly as given", "heritage": "the casting words",
      "basis": "screenplay | setting",
      "why": "one short sentence: the line that says it, or the setting fact",
      "altered": "what the screenplay changes about the body, or empty"}}
  ]
}}

THE CHARACTERS
{json.dumps(rows, ensure_ascii=False, indent=1)}{refs}"""


def cast(provider: str = "", only_missing: bool = True) -> dict:
    """Give every character without a heritage one. One text call for the
    whole cast, so the mix is decided together rather than one at a time.
    Writes `read_heritage`, `heritage_basis` and `heritage_why`; never
    touches a heritage the user set."""
    subjects = _uncast() if only_missing else [
        s for s in store.list_subjects() if s.get("kind") == "CHARACTER"]
    if not subjects:
        return {"cast": 0}
    provider = provider or generate.narrative_default()
    if not provider:
        raise generate.GenerationError("Connect an AI model to cast the characters.")
    result, model = autofill._draft(provider, None, None, _instructions(subjects))
    by_name = {s["name"].casefold(): s for s in subjects}
    n = 0
    for row in result.get("characters") or []:
        if not isinstance(row, dict):
            continue
        s = by_name.get(str(row.get("name", "")).strip().casefold())
        words = " ".join(str(row.get("heritage", "")).split())[:120]
        if not s:
            continue
        changed = " ".join(str(row.get("altered", "") or "").split())[:300]
        fields = {"read_altered": changed, "cast_v": str(CAST_V)}
        if only_missing and heritage(s):
            # Already cast: keep the heritage, answer only the new question.
            store.update_subject(s["id"], fields)
            n += 1
            continue
        if not words:
            continue
        basis = str(row.get("basis", "")).strip().lower()
        store.update_subject(s["id"], {
            **fields,
            "read_heritage": words,
            "heritage_basis": basis if basis in BASES else "setting",
            "heritage_why": " ".join(str(row.get("why", "")).split())[:240]})
        n += 1
    pop = " ".join(str(result.get("population", "")).split())[:400]
    if pop:
        a = store.load_wizard_analysis()
        if a:
            a["cast_population"] = pop
            store.save_wizard_analysis(a)
    return {"cast": n, "population": pop, "model": model}


def ensure(subj: dict, provider: str = "") -> dict:
    """The app's own guard: a CHARACTER is cast before it is drawn, on
    every path that draws one - the world build, Generate on a character,
    the model test. Casts the whole uncast cast at once (so the mix is
    decided together) and returns the subject as it now stands. Refuses
    when it cannot cast: drawing an uncast person draws the engine's
    default, which is what this module exists to stop."""
    if subj.get("kind") != "CHARACTER" or (heritage(subj) and _checked(subj)):
        return subj
    try:
        cast(provider)
    except Exception as e:
        if heritage(subj):
            # Cast before, only the altered question unanswered: draw them
            # as cast rather than refuse.
            return store.get_subject(subj["id"]) or subj
        raise generate.GenerationError(
            f"{subj['name']} has no heritage yet, and casting could not run "
            f"({e}). Set it on the character page.") from e
    now = store.get_subject(subj["id"]) or subj
    if not heritage(now):
        raise generate.GenerationError(
            f"{subj['name']} has no heritage yet. Set it on the character page.")
    return now
