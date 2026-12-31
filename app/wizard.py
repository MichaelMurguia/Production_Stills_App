"""Project setup wizard — establish art direction for a new screenplay.

Flow: the research model reads the screenplay and proposes the project's
design worlds (factions / technology families / distinct looks); the user
answers a short interview (touchstones, medium, palette, never-list) and
uploads reference photos; the model then drafts an Art Direction Bible in
the exact section schema `bible.py` parses — so everything downstream
(selective injection, scope checkboxes, drift rule) works immediately.

The draft is always reviewed and saved by the user; the wizard never
overwrites the bible silently.
"""
from __future__ import annotations

import re

from . import autofill, bible, generate, paths, store

ANALYZE_SCHEMA_NOTE = """Return ONLY a JSON object with exactly this shape:
{
  "logline": "one-sentence summary of the screenplay",
  "period": "WHEN the story's main action takes place - where the camera is, not the era a visitor or a flashback comes from - as a renderable constraint and nothing more, e.g. 'the 1940s', 'an analogue war, roughly 1950s technology', 'present day', 'Bronze Age'. Say UNSTATED if the screenplay genuinely does not fix a period. This governs what technology, dress, and machinery may appear in every render.",
  "place": "WHERE the main action takes place, as a renderable constraint - the world, region or culture, and whether it is real or invented, e.g. 'an invented coastal nation, no real-world countries, flags or insignia', '1940s Pacific theatre', 'rural Ohio'. Say UNSTATED if the screenplay does not fix one. This governs what architecture, insignia, uniforms and machinery may appear in every render.",
  "design_worlds": [
    {"name": "short name, e.g. a faction, culture, or technology family",
     "description": "1-2 sentences on what it is and what defines its look",
     "keywords": ["lowercase", "trigger", "words"]}
  ],
  "subjects": [
    {"name": "character or object name as the screenplay uses it",
     "kind": "CHARACTER | VEHICLE | PROP",
     "subtitle": "2-4 punchy role epithets separated by periods, e.g. BUILDER. PROTECTOR. FATHER.",
     "description": "One or two sentences on what this subject LOOKS like, from what the screenplay shows - the sentence an art department would hand an illustrator. Physical, not biographical. Say nothing the draft does not support.",
     "traits": ["terse production-note fragments, e.g.", "40s. Lean. Hard-edged.",
                "Former pilot.", "Carries a rifle.", "Lives simply."],
     "design_language": "the ONE design language this subject belongs to, copied VERBATIM from design_worlds above - the faction, culture or technology family the screenplay places it in. Empty string if the screenplay does not place it in one."}
  ],
  "environments": [
    {"name": "UPPERCASE biome/world name, e.g. FOREST, DESERT, ORBITAL / STATION",
     "notes": "one line — the palette, light, and atmosphere of this world",
     "keywords": ["lowercase", "trigger", "words"],
     "locations": ["entries copied VERBATIM from the LOCATION LIST"]}
  ],
  "key_locations": ["recurring locations that boards will likely depict"],
  "acts": [
    {"n": 1, "title": "SHORT UPPERCASE NAME FOR THIS ACT",
     "turn": "the scene or beat this act ends on, in the screenplay's own words"}
  ],
  "unresolved": ["visual questions the screenplay leaves open"]
}
Identify 2-5 design languages ("design_worlds" in the JSON) — distinct visual
cultures that each need their own design language (protagonist world,
antagonist institutions, exotic technology, etc.).
Identify 2-6 environments — the physical worlds panels live in (forest,
desert town, ship interior). Environments are not factions:
a faction's outpost in forest vs. desert shares its culture but not its
palette, light, or atmosphere. If a LOCATION LIST is provided below, assign
each of its entries to exactly ONE environment, copied verbatim — never
invent, merge, or rephrase a listed location.
List every subject the art department needs visual reference for: main
and supporting characters, hero vehicles, key props. Subtitles and traits are
clipped production-note prose drawn ONLY from what the screenplay states or
directly implies — no invented biography. Only what the screenplay supports;
do not invent.
Name the three acts ("acts"). A feature screenplay has a three-act shape
whether or not it prints ACT headings, and most do not print them — read the
turns and name what each act is ABOUT, in two or three words, uppercase, in
the screenplay's own vocabulary (THE FALL, THE LONG ROAD, TERRA NOVA). The
name is a reading of the story, not a summary of its locations. Give the beat
each act turns on so the reading can be checked. Return exactly three unless
the screenplay itself prints a different number of act headings."""


def analyze_screenplay(provider: str = "gemini") -> dict:
    if provider == "mock" and generate.mock_enabled():
        from . import mockflow
        result = mockflow.analyze()
        result["model"] = mockflow.MODEL_NAME
        return result
    doc, mime = autofill._screenplay_bytes()
    # Environment membership is ASSIGNMENT, not generation (Gap 6 ruling):
    # the model picks from the deterministic slugline parse, so the coverage
    # table and finder list group with zero fuzzy matching downstream.
    from . import insights
    slugs = [l["location"] for l in
             insights.locations().get("locations", [])]
    loc_note = ("\n\nLOCATION LIST — the screenplay's slugline locations. "
                "Assign each to exactly one environment, copied verbatim:\n"
                + "\n".join(f"- {s}" for s in slugs)) if slugs else ""
    instructions = (
        "You are the production designer's research assistant. Read the attached "
        "screenplay and identify the visual worlds a film art department would "
        "need to design.\n\n" + ANALYZE_SCHEMA_NOTE + loc_note)
    result, model = autofill._draft(provider, doc, mime, instructions)
    result["model"] = model
    return result


# The values that mean "nobody has said". `production_period()` reads the
# same list — an unstated period injects nothing into a prompt, because
# inventing an era is the fabrication the constraint exists to prevent.
_NO_PERIOD = ("", "UNSTATED", "UNKNOWN", "N/A", "NONE")


def _no_period(v) -> bool:
    return str(v or "").strip().upper() in _NO_PERIOD


MERGED_FIELDS = {"language": "design_worlds", "environment": "environments"}


def merged_into(a: dict, field: str, name) -> str:
    """The card this name was merged into, or the name itself."""
    into = (a.get("merged") or {}).get(field) or {}
    return into.get(str(name or "").strip().casefold(), str(name or ""))


def _subjects_follow(a: dict) -> None:
    """The read's subjects name the card that was kept."""
    if not a.get("subjects"):
        return
    a["subjects"] = [
        {**s, "design_language": merged_into(a, "design_worlds", s["design_language"])}
        if isinstance(s, dict) and s.get("design_language") else s
        for s in a["subjects"]]


def _add_places(kept: list[dict], fresh: list[dict]) -> None:
    """Places a new draft adds to an environment the user has. One that is
    already in an environment stays there."""
    cf = lambda x: str(x or "").strip().casefold()
    held = {cf(x) for e in kept for x in e.get("locations") or []}
    for n, e in enumerate(kept):
        new = [x for f in fresh if cf(f.get("name")) == cf(e["name"])
               for x in f.get("locations") or [] if cf(x) not in held]
        if new:
            held |= set(map(cf, new))
            kept[n] = {**e, "locations": [*(e.get("locations") or []), *new]}


def merge_analysis(prior: dict, fresh: dict) -> dict:
    """Re-run semantics (Gap 5, approved rulings): everything the user has
    confirmed survives by name — design languages and environments keep
    their notes, keywords, and location assignments; the fresh read's finds
    that don't match a confirmed name arrive as PROPOSED; answered questions
    carry over untouched. A first run (no prior analysis) returns the fresh
    read as-is — its worlds stand as confirmed by default (confirmation is
    the default state, not a badge)."""
    if not prior:
        return fresh
    out = dict(fresh)
    # Two cards the user merged stay one, whatever this read calls them.
    if prior.get("merged"):
        out["merged"] = prior["merged"]
        for field in MERGED_FIELDS.values():
            if fresh.get(field):
                out[field] = [{**w, "name": merged_into(prior, field, w.get("name"))}
                              for w in fresh[field]]
        _subjects_follow(out)
    # Act names survive a re-run. They are a reading of the story, and a
    # fresh scan that omits the field — or a name the user typed by hand —
    # must not be silently dropped by a run about design languages
    # (2026-08-16). A fresh read that DOES name them wins, like every
    # other field here.
    for field in ("acts", "acts_named_by"):
        if not out.get(field) and prior.get(field):
            out[field] = prior[field]
    # The period survives a re-run for the same reason the act names do:
    # the user can type it by hand, and a scan about design languages must
    # not silently drop it (2026-08-26).
    #
    # UNSTATED counts as not-stated, not as an answer. A fresh read that
    # cannot fix a period is told to say UNSTATED — storing that over a
    # period the director set would let the model overrule them by failing
    # to find something. Only a fresh read that names a real period wins.
    if _no_period(out.get("period")) and not _no_period(prior.get("period")):
        out["period"] = prior["period"]
    if _no_period(out.get("place")) and not _no_period(prior.get("place")):
        out["place"] = prior["place"]
    # Tone and Type come from the second read, not this one, so a re-run
    # of this read never carries them and must not drop them.
    for k in PROFILE_FIELDS:
        if not str(out.get(k, "") or "").strip() and prior.get(k):
            out[k] = prior[k]
    for field in ("design_worlds", "environments"):
        if field not in fresh and field not in prior:
            continue
        kept = [w for w in (prior.get(field) or [])
                if w.get("name") and w.get("status") != "PROPOSED"]
        have = {str(w["name"]).casefold() for w in kept}
        if field == "environments":
            _add_places(kept, out.get(field) or [])
        for w in (out.get(field) or []):
            name = str(w.get("name", "")).casefold()
            if name and name not in have:
                kept.append({**w, "status": "PROPOSED"})
                have.add(name)
        out[field] = kept
    if prior.get("question_answers"):
        out["question_answers"] = prior["question_answers"]
        # Only a question still listed is read, so an answered one stays.
        asked = list(out.get("unresolved") or [])
        out["unresolved"] = asked + [
            q for q, said in prior["question_answers"].items()
            if q not in asked and str((said or {}).get("answer") or "").strip()]
    # What the user typed by hand beats a re-run (user 2026-09-28). The
    # page marks a field in `hand_edited` when it is saved by hand; "Name
    # the acts" clears the mark, because asking the model is a choice too.
    hand = [f for f in (prior.get("hand_edited") or []) if f in HAND_EDITABLE]
    for f in hand:
        out[f] = prior.get(f)
        if f == "acts":
            out["acts_named_by"] = prior.get("acts_named_by")
    if hand:
        out["hand_edited"] = hand
    return out


# The fields of a read the page lets a person type. Everything else a
# re-run can replace (design languages and environments are kept by their
# own confirmed-status rule above).
HAND_EDITABLE = ("period", "acts")


def faction_self_check(analysis: dict, provider: str = "gemini") -> list[dict]:
    """Gap 5's second pass: one cheap re-read hunting for named groups no
    design language covers. The covered list is the analysis worlds PLUS the
    Bible's current language sections — the Bible can hold confirmed
    languages the analysis never emitted. Returns uncovered groups as
    PROPOSED worlds; the model never adds a language itself."""
    from . import bible

    if provider == "mock":
        return []  # the mock scan proposes nothing beyond its own read
    covered = [str(w.get("name", "")) for w in analysis.get("design_worlds", [])
               if w.get("name")]
    for n in bible.design_language_names():
        if n not in covered:
            covered.append(n)
    doc, mime = autofill._screenplay_bytes()
    instructions = (
        "You are auditing a screenplay read for missed visual cultures. List "
        "every named faction, order, culture, corporation, or recurring group "
        "in the attached screenplay. For each, decide which of these design "
        "languages covers it:\n"
        + "\n".join(f"- {n}" for n in covered)
        + "\n\nReturn ONLY a JSON object with exactly this shape:\n"
          '{"missing": [\n'
          '  {"name": "a group with its own visual identity that NONE of the '
          'design languages above covers",\n'
          '   "description": "1-2 sentences on what it is and what defines its look",\n'
          '   "keywords": ["lowercase", "trigger", "words"]}\n'
          "]}\n"
          "missing must contain only groups with a distinct visual identity "
          "that no listed language covers. Do not re-litigate, rename, or "
          'include the listed languages. If everything is covered, return '
          '{"missing": []}.')
    result, _model = autofill._draft(provider, doc, mime, instructions)
    known = {c.casefold() for c in covered} | set(
        (analysis.get("merged") or {}).get("design_worlds") or {})
    out = []
    for m in result.get("missing", []):
        name = str(m.get("name", "")).strip() if isinstance(m, dict) else ""
        if not name or name.casefold() in known:
            continue
        out.append({"name": name,
                    "description": str(m.get("description", "")),
                    "keywords": [str(k) for k in (m.get("keywords") or [])],
                    "status": "PROPOSED", "source": "self-check"})
    return out


# Let the screenplay propose the three look anchors (2026-08-29).
#
# The anchors LEAD this stage, and that ordering is a ruling: the
# director states what the film should feel like before the machine reads
# anything (2026-08-07). This does not overturn it. It adds a second door
# for the director who would rather be shown three candidates than face
# three empty cards, and everything it produces is a PROPOSAL — the same
# confirm-or-drop cycle the design languages already use.
#
# Three catalogues, one from each, and never a fourth: colour is not a
# catalogue. Its palette is proposed FROM the Bible, which is why the
# palette anchor moved out of this step entirely on the same day.
#
# What comes back is a KEY plus a reason. The key is validated against
# the live document, so a model that invents a style produces nothing
# rather than a value nobody can look up; the reason is what the director
# argues with, and an anchor accepted without one is a look nobody chose.
SUGGEST_LIBS = ("texture", "cinematography", "rendering")


def _stated_profile() -> dict:
    """The director's own Tone and Type, where they have changed the
    read's (2026-10-17). Empty fields are the read's to fill."""
    iv = store.interview_answers()
    return {k: str(iv.get(k, "")).strip() for k in PROFILE_FIELDS}


# Tone and Type (user 2026-10-17): the second read states what kind of
# film this is and how it feels, and the board rendering style is chosen
# from them. They feed that one anchor and nothing else.
PROFILE_FIELDS = ("film_type", "tone")


def _suggest_instructions(text: str, stated: dict | None = None) -> str:
    from . import style_docs
    stated = stated or {}
    given = [f"  {label}: {stated[k]}" for k, label in
             (("film_type", "TYPE"), ("tone", "TONE")) if stated.get(k)]
    given_block = (NL + "The director has stated these. Use them exactly as "
                   "written and return them unchanged:" + NL + NL.join(given)
                   + NL) if given else ""
    menus = []
    for lib in SUGGEST_LIBS:
        rows = style_docs.styles(lib)
        noun = style_docs.LIBRARIES[lib][2]
        menus.append(f"{noun.upper()} — choose exactly one `key`:\n" + "\n".join(
            f"  {st['key']} — {st['name']}: {st['subtitle']}. {st['description']}"
            for st in rows))
    return f"""You are a production designer reading a screenplay to propose its look.

Choose ONE option from each of the three catalogues below. They are the app's
own documents and you may not invent an option that is not listed.

{chr(10).join(menus)}

First, say what kind of film this is and how it feels:
  TYPE - what the finished film is (live action, animated, or mixed), its
         format and genre, and who it is for. e.g. "Live-action feature.
         War drama. Adult audience."
  TONE - two to four words for how it feels, each from something the
         screenplay shows. e.g. "Bleak, intimate, slow-burning."
{given_block}
How to choose, in this order:
  1. What is this film ABOUT — not its genre, its subject. A film about
     scarcity and repair is a different world texture from one about a place
     that has never been touched.
  2. What does the screenplay SHOW repeatedly — the surfaces, the light
     sources, the hours it keeps returning to. Recurrence is the evidence.
  3. What would fight the material. State that in your reason where a strong
     second choice exists.

The three are independent. World texture is the world's condition; the
cinematography grammar is how the camera tells the story; the rendering style
is how the BOARDS are painted. Choose the rendering style from the TYPE and
TONE: what the finished film will be and how it feels - an animated family
film and a live-action war drama are boarded differently. Do not let one
drag the other two after it.

Return ONLY a JSON object with exactly this shape:
{{
  "film_type":     "the TYPE, one short line",
  "tone":          "the TONE, two to four words",
  "texture":       {{"key": "one key from the world texture list", "why": "one sentence, grounded in something the screenplay actually shows"}},
  "cinematography":{{"key": "one key from the cinematography list", "why": "one sentence"}},
  "rendering":     {{"key": "one key from the rendering list", "why": "one sentence naming the TYPE or TONE that chose it"}},
  "showcase": {{
    "texture":        {{"moment": "...", "location": "...", "characters": ["..."]}},
    "cinematography": {{"moment": "...", "location": "...", "characters": ["..."]}},
    "rendering":      {{"moment": "...", "location": "...", "characters": ["..."]}}
  }}
}}

SHOWCASE - for each of the three, pick ONE moment from this screenplay that
would show that choice best, so every option in its catalogue can be drawn
as the same moment and compared:
  texture        - a place with surfaces, machines and objects in frame.
  cinematography - a moment with people, action and staging.
  rendering      - a character in their world.
"moment" is one or two plain sentences of what is in the frame, from the
screenplay. "location" is copied verbatim from the screenplay's scene
headings. "characters" are names exactly as the screenplay uses them, at
most three, or an empty list.

Every `why` must name something in THIS screenplay. A reason that would fit any
film is not a reason.

THE SCREENPLAY FOLLOWS.

{text}"""


def _proposal_cache_path():
    return paths.DATA / "anchor_proposals.json"


def suggest_anchors(provider: str = "gemini", force: bool = False) -> dict:
    """Three proposed look anchors, read from the screenplay.

    Proposals, never assignments: the caller renders them for a director
    to accept or dismiss, and accepting writes exactly what picking from
    the catalogue by hand would write.

    A key the live document does not define is DROPPED rather than
    returned. An option nobody can open is worse than a shorter answer —
    it would put a style on a card that no picker could ever show.
    """
    from . import style_docs, story_refs
    text = store.screenplay_text_cached()
    if not text.strip():
        raise autofill.AutofillError(
            "No screenplay text to read. The original upload is never sent to "
            "a model, so a screenplay that yielded no text cannot be read "
            "here either — re-export it with selectable text.")
    # The references beneath it (2026-10-17), and in the cache key: adding
    # one is a different question.
    text = text + story_refs.block()
    refs_key = story_refs.fingerprint()

    # Proposed ONCE PER SCRIPT, and cached against that script's hash.
    #
    # This runs on arrival at Production Design now, so without a cache
    # every visit to the tab would spend — a bill that grows by
    # navigation rather than by work, which is the worst shape a cost can
    # have. A new draft has a new hash and is read again; `force` is the
    # user asking for another opinion on the same one.
    sha = str((store.load_app_state().get("screenplay") or {}).get("sha256", ""))
    # The director's Tone and Type are part of the question: a change to
    # either is a different question, so it is asked again.
    stated = _stated_profile()
    cache = store._read_json(_proposal_cache_path(), {}) or {}
    # A cache written before the showcase moments existed (2026-10-17) is
    # asked again once: the anchor examples need them.
    if (not force and sha and cache.get("sha256") == sha
            and (cache.get("stated") or {}) == stated
            and cache.get("refs", refs_key) == refs_key
            and "showcase" in (cache.get("result") or {})):
        _keep_profile(cache["result"])
        return {**cache["result"], "cached": True}
    if provider == "mock":
        return {"proposals": {}, "model": "mock"}
    result, model = autofill._draft(
        provider, None, None, _suggest_instructions(text, stated))
    out = {}
    for field, lib in (("texture", "texture"),
                       ("cinematography", "cinematography"),
                       ("rendering", "rendering")):
        row = result.get(field)
        if not isinstance(row, dict):
            continue
        key = str(row.get("key", "")).strip()
        st = next((x for x in style_docs.styles(lib) if x["key"] == key), None)
        why = str(row.get("why", "")).strip()
        # Both halves or neither. A style with no reason is a look nobody
        # chose, and the reason is the whole of what makes this a proposal
        # rather than an assignment.
        if not st or not why:
            continue
        out[field] = {"key": st["key"], "name": st["name"],
                      "subtitle": st["subtitle"], "value": st["value"],
                      "why": why[:400]}
    show = {}
    for lib in ("texture", "cinematography", "rendering"):
        row = (result.get("showcase") or {}).get(lib)
        if isinstance(row, dict) and str(row.get("moment", "")).strip():
            show[lib] = {"moment": " ".join(str(row["moment"]).split())[:400],
                         "location": " ".join(str(row.get("location", "")).split())[:120],
                         "characters": [" ".join(str(c).split())[:60]
                                        for c in (row.get("characters") or [])
                                        if str(c).strip()][:3]}
    result = {"proposals": out, "model": model, "showcase": show,
              **{k: " ".join(str(result.get(k, "") or "").split())[:200]
                 for k in PROFILE_FIELDS}}
    if sha:
        store._atomic_write_json(_proposal_cache_path(),
                                 {"sha256": sha, "stated": stated, "refs": refs_key,
                                  "result": result})
    _keep_profile(result)
    return {**result, "cached": False}


def _keep_profile(result: dict) -> None:
    """The read's Tone and Type, kept on the analysis beside its Time and
    Place so Production Design can show them and the director can change
    them. The director's own words live in the interview and win."""
    a = store.load_wizard_analysis()
    if not a:
        return
    got = {k: str(result.get(k, "")).strip() for k in PROFILE_FIELDS}
    got = {k: v for k, v in got.items() if v and a.get(k) != v}
    if got:
        a.update(got)
        store.save_wizard_analysis(a)


# R2 — does the Bible agree with itself? (2026-08-25)
#
# Selection is repair work. A Bible that does not contradict itself needs
# less of it.
#
# At draft time the whole document is wanted — that is the point of it.
# But nothing has ever read it back to ask whether its sections agree, and
# the production this was built from carried, in three different places:
#
#   Lighting Language     "use wide or moderate-wide lenses with deep focus"
#   Rendering Language    "readable form over surface"
#   Composition Rules     legibility everywhere
#
# Three sections independently ruling out selective focus, none of them
# aware of the others, under a Subjective/Poetic grammar whose whole
# subject is selective focus. Two days of renders came back flat and every
# part of the plumbing tested correct.
#
# Advisory, and it never edits the document. The director decides what a
# contradiction means; the app's job is to have READ the thing.
CONFLICT_NOTE = "bible-self-check"


def _consistency_instructions(text: str) -> str:
    return f"""You are auditing one film production's Art Direction Bible for
statements that CONTRADICT each other. The whole document follows.

A contradiction is two rules that CANNOT BOTH HOLD for the same subject in the
same frame. Nothing else counts.

This distinction is the whole job, so read it twice:

  DESIGNED CONTRAST is not a contradiction. `Weathered Present` against
  `Pristine Future` is the spine of a production, not an error: two rules
  scoped to DIFFERENT subjects, deliberately opposed. So are night against
  day, interior against exterior, one faction against another. A checker
  that reports these will be turned off within a day, and it will be right
  to turn off.

  A CONTRADICTION is one frame being told two incompatible things. "Use
  deep focus throughout" in one section and "let the background fall away"
  in another. "Desaturated, near-monochrome" and "colour carries the
  emotional argument". "Readable form over surface" and "surface detail is
  the subject". Same subject. Same frame. Both non-negotiable.

Judge only what the document SAYS. Do not invent rules it does not state, and
do not resolve anything — you are reporting, not editing.

Return ONLY a JSON object with exactly this shape:
{{
  "conflicts": [
    {{
      "sections": ["the section heading of the first rule",
                   "the section heading of the second"],
      "quotes": ["the exact sentence from the first", "the exact sentence from the second"],
      "why": "one sentence on what a single frame cannot do while both hold",
      "confidence": 0.9
    }}
  ]
}}

Return {{"conflicts": []}} when the document agrees with itself. An empty
answer is a good answer and is expected more often than not.

THE BIBLE:

{text}"""


def bible_self_check(text: str = "", provider: str = "gemini") -> dict:
    """Read the Bible against itself and report conflicts. R2.1.

    Never edits. Returns `{"conflicts": [...], "checked_chars": n}` — the
    length is in the answer because "no conflicts" from a read of 400
    characters and from a read of 40,000 are different facts.
    """
    from . import bible
    text = (text or bible.load_text()).strip()
    if not text:
        return {"conflicts": [], "checked_chars": 0}
    if provider == "mock":
        return {"conflicts": [], "checked_chars": len(text)}
    result, _model = autofill._draft(
        provider, None, None, _consistency_instructions(text))
    heads = set(bible.parse_sections(text))
    out = []
    for c in (result.get("conflicts") or []):
        if not isinstance(c, dict):
            continue
        secs = [str(x).strip() for x in (c.get("sections") or []) if str(x).strip()]
        quotes = [str(x).strip() for x in (c.get("quotes") or []) if str(x).strip()]
        # Both halves, or it is not a conflict between two things. A
        # one-sided report is a model complaining about a sentence it
        # dislikes, which is not what was asked for.
        if len(secs) < 2 or len(quotes) < 2:
            continue
        # R2.3 — the report lands in the Bible's own sections, so the fix
        # is one edit away from the reading. A section heading the
        # document does not have cannot be navigated to, and a quote the
        # document does not contain was not read from it.
        if not all(sec in heads for sec in secs[:2]):
            continue
        if not all(q[:60] in text for q in quotes[:2]):
            continue
        out.append({"sections": secs[:2], "quotes": quotes[:2],
                    "why": str(c.get("why", "")).strip()[:400],
                    "confidence": float(c.get("confidence", 0) or 0)})
    return {"conflicts": out, "checked_chars": len(text)}


# Which anchor answer draws on which style library, and which bible
# sections that anchor is fenced into. Palette has no library — its
# swatches are proposed FROM the bible, not chosen before it.
NL = chr(10)

_ANCHOR_LIBRARY = {
    "texture": ("WORLD_TEXTURE", "texture",
                "Overall Visual Identity and Core Material Language"),
    # LIGHT, not camera. The cinematography grammar became a switchable
    # per-panel axis on 2026-08-22, and a Bible that fixes the lens, the
    # focus depth or the staging makes that switch inert — the doctrine it
    # writes is "non-negotiable" and outlasts any later choice.
    "light": ("CINEMATOGRAPHY_STYLE", "cinematography",
              "Lighting Language — its LIGHT BEHAVIOUR only"),
    "medium": ("BOARD_RENDERING_STYLE", "rendering",
               "Rendering Language and Production Board Presentation"),
}


def style_depth(answers: dict) -> str:
    """The full document entry behind a picked style, for the drafter.

    An anchor answer is free text, and the picker writes a style's
    DIRECTIVE into it verbatim — name, subtitle, operating principle and
    the first six visual mechanics, capped at 600 characters. That is a
    summary of a document entry which also carries the remaining mechanics
    and an explicit Avoid list, and until 2026-08-22 the drafter never saw
    them: the depth existed and only a human ever read it.

    Matching is on the directive VERBATIM. An answer the director has
    edited is theirs, and must not silently drag a library's full
    mechanics along behind it — so an edited answer expands to nothing,
    which is the honest outcome rather than a near-miss.

    This strengthens the bible rather than routing around it — for the two
    anchors it still expands in full. A style's image-model prompt is not
    injected into renders as art direction: the bible's own sections are
    what reach a panel, and a second source for a fact the bible already
    carries is how the two drift apart.

    CINEMATOGRAPHY_STYLE is the exception, since 2026-08-24. Its mechanics
    are camera doctrine, the grammar became a per-panel axis on
    2026-08-22, and a Bible carrying one style's mechanics under a
    "non-negotiable" banner makes every later per-panel choice inert —
    found when a user picked Subjective/Poetic on a panel and got a
    faithful Deep-Space frame, because the Bible drafted months earlier
    still said "use wide or moderate-wide lenses with deep focus" and
    "light must clarify multiple planes rather than isolate one subject".
    That anchor now contributes light behaviour only.
    """
    from . import style_docs
    out = []
    for field, (role, lib, sections) in _ANCHOR_LIBRARY.items():
        said = (answers.get(field) or "").strip()
        if not said:
            continue
        match = next((st for st in style_docs.styles(lib)
                      if st["value"].strip() == said), None)
        if match is None:
            continue
        lines = [f"{role} — {match['name']} ({match['subtitle']}), from "
                 f"{style_docs.LIBRARIES[lib][0]}. Feeds {sections} and "
                 f"nothing else."]
        if match["principle"]:
            lines.append(f"  Operating principle: {match['principle']}")
        if match["mechanics"]:
            if role == "CINEMATOGRAPHY_STYLE":
                # A cinematography style's mechanics ARE camera doctrine —
                # selective focus, lens choice, staging depth, shot size.
                # Carrying them into the Bible was right while the grammar
                # was a production-wide constant, and the note below said
                # so: "a style's image-model prompt is deliberately NOT
                # injected into renders". Then 2026-08-22 made the grammar
                # switchable per panel, and the Bible's copy became the
                # thing that outranks the switch. The grammar block now
                # carries these words at render time, to whichever panels
                # ask for them.
                lines.append("  Visual mechanics: NOT carried into the "
                             "Bible. This anchor contributes LIGHT "
                             "BEHAVIOUR only; the camera doctrine behind "
                             "it reaches a render through the panel's own "
                             "cinematography grammar.")
            else:
                lines.append("  Visual mechanics:")
                lines += [f"    - {m}" for m in match["mechanics"]]
        if match["avoid"]:
            lines.append("  Avoid: " + ", ".join(match["avoid"]))
        out.append(NL.join(lines))
    if not out:
        return ""
    head = ("STYLE LIBRARY DETAIL — the director did not type these answers, "
            "they picked them from the studio" + chr(39) + "s style documents, "
            "and this is what those documents say in full. This is not a fifth "
            "answer or a set of extra decisions: it is the SAME answers above, "
            "at the depth they were authored at. Carry the mechanics into the "
            "sections each anchor feeds, using the document" + chr(39) + "s own "
            "vocabulary, and fold each Avoid list into that section" + chr(39)
            + "s avoid guidance. The section fence still governs — a mechanic "
            "may only land in a section its anchor feeds.")
    return NL + NL + head + NL + NL + (NL + NL).join(out)


def _bible_instructions(answers: dict) -> str:
    worlds = answers.get("worlds") or []
    world_lines = "\n".join(
        f"- {w.get('name', '?')}: {w.get('notes') or w.get('description') or ''}"
        f" (keywords: {', '.join(w.get('keywords', []) or [])})"
        for w in worlds)
    envs = answers.get("environments") or []
    env_lines = "\n".join(
        f"- {e.get('name', '?')}: {e.get('notes') or ''}" for e in envs)
    refs_note = ""
    if answers.get("reference_roles"):
        refs_note = ("\nATTACHED REFERENCE PHOTOS — study them; each controls only "
                     "its stated scope. Fold what they show into the relevant "
                     "sections:\n"
                     + "\n".join(f"- image {i + 1}: {r}" for i, r in
                                 enumerate(answers["reference_roles"])))
    return f"""You are a film production designer writing the locked Art Direction Bible
for this screenplay (attached). The director has answered an interview; the bible must
reflect their answers and the screenplay's evidence — never your own inventions.

THE FOUR ANCHORS (ruled structure). The attached style anchors divide into
THREE MOVIE PARAMETERS and ONE BOARD PARAMETER, and the bible is structured
by that split:
- WORLD_TEXTURE (movie): the world's condition — wear, patina, entropy.
  Feeds Overall Visual Identity, Design Languages, Core Material Language.
- COLOR_PALETTE (movie): the film's color language — permitted hues, value
  key, saturation limits. Feeds Environments and Lighting Language.
- CINEMATOGRAPHY_STYLE (movie): LIGHT BEHAVIOUR ONLY — how light falls,
  what it separates, its contrast and direction. Feeds Lighting Language.
  It must NOT produce lens choices, focus depth, framing, staging or
  shot-size doctrine anywhere in the Bible. Those belong to the
  cinematography grammar, which is chosen per panel at render time; a
  Bible that fixes them makes that choice impossible to exercise.
- BOARD_RENDERING_STYLE (board): how the BOARDS are drawn. It says nothing
  about the film's world and feeds ONLY the Rendering Language and
  Production Board Presentation sections.
HARD RULE: the movie sections describe the FILM, never the medium — no
"painterly", "gouache", "photorealistic" or any rendering-technique
language outside Rendering Language and Production Board Presentation.
The film would be the same film boarded in a different medium.

SECTION FENCE (user-hit 2026-08-06): Rendering Language describes the
medium and finish of a SINGLE panel's artwork only — how one image is
painted: medium, brushwork, surface, finish. Board architecture — title
blocks, grids, modules, image cells, hero layouts, captions, callouts,
palette bars, annotations, information hierarchy — belongs ONLY in
Production Board Presentation. The app assembles boards and draws their
typography itself; the model renders single full-bleed panels. A
Rendering Language bullet that describes a board SHEET rather than a
panel's paint is wrong and will corrupt every render prompt. If an
attached BOARD_RENDERING_STYLE reference shows a full board layout,
take only its paint from it for Rendering Language; its layout goes to
Production Board Presentation.

DIRECTOR'S ANSWERS — BINDING. These are decisions, not suggestions: build
the Overall Visual Identity, Rendering Language and Lighting sections
AROUND them, carry their concrete vocabulary into the bible verbatim, and
translate the never-list item for item into the Avoid list. Where an
answer conflicts with your own instinct, the answer wins.
- WORLD_TEXTURE in words (wear, patina, entropy): {answers.get('texture') or 'not specified — propose, mark PROPOSED'}
- COLOR_PALETTE in words (hue, value key, saturation): {answers.get('palette') or 'not specified — propose, mark PROPOSED'}
- CINEMATOGRAPHY_STYLE in words (light behaviour, lens, framing): {answers.get('light') or 'not specified — propose, mark PROPOSED'}
- BOARD_RENDERING_STYLE in words (medium and finish): {answers.get('medium') or 'not specified — propose, mark PROPOSED'}
- TIME (when the main action happens): {answers.get('period') or 'not specified'}
- PLACE (where it happens; real or invented): {answers.get('place') or 'not specified'}
- It must NEVER look like: {answers.get('never') or 'not specified'}
- Additional notes: {answers.get('notes') or 'none'}{style_depth(answers)}

Each of those four answers is the WORDS half of the anchor it names, and
carries exactly that anchor's scope — the same fence its attached photos
carry. An answer feeds only its anchor's sections. Where an anchor has
both words and photos, they describe one thing: read them together, and
if they genuinely conflict the director's words win.

DESIGN LANGUAGES (one ## section each, in this order — first is the default world):
{world_lines or '- derive 2-4 from the screenplay'}

EACH DESIGN LANGUAGE OWNS ITS OWN COLOR (added 2026-08-22 after a bible whose
four worlds named no color at all between them, which left every downstream
palette identical). Give each world a `**Color identity:**` line that a
production designer could act on, and make the worlds DIFFER: they share a
film, not a palette. If two worlds genuinely share a look, say so in both
lines and name the one thing that still separates them on screen. Ground each
in the screenplay — a faction's materials, its era, its function, what it can
afford — never in decoration.

ENVIRONMENTS (one ### entry each under '## Environments' — the physical worlds
panels live in; palette, light, and atmosphere only, never culture):
{env_lines or '- none identified — omit the Environments section entirely'}
{refs_note}

OUTPUT FORMAT — return ONLY markdown in EXACTLY this section structure
(these headings are parsed by software; keep them verbatim where shown):

# <Project> — Locked Art Direction Bible

## Status
(one line: authoritative visual context; agents must not reinterpret without user instruction)

## Overall Visual Identity
(FIRST BULLET, exactly: `<Name> world texture — <subtitle>`, naming the
director's chosen world texture the way the Rendering Language section names
the rendering style. It is how the app can later tell that this section was
written under a texture the production has since changed — without it the
bible silently keeps describing the old world. Then the bulleted
feel/influences from the anchors + screenplay; end with one line on what the
world must feel designed for)

## Rendering Language
### Required
(bullets — a single panel's medium and finish ONLY, per the SECTION FENCE)
### Avoid
(bullets — seed from the director's never-list)

## Design Languages

## <World 1 name>
Keywords: <comma-separated lowercase trigger words>
**Design language:** <one line>
**Color identity:** <one line — the hues this world owns, its value key, how
far saturation travels, and WHAT SEPARATES IT FROM THE OTHER WORLDS here. A
reader must be able to tell two of these apart by this line alone.>
**Condition on people:** <one line — how this world's texture shows on the
people who live in it: the wear, dirt, repair, damage or polish of their
clothing and gear, their skin and hair. A decayed world's people wear decay;
a pristine world's people are pristine.>
(bullets)

## <World 2 name>
(same shape, for each world)

## Environments

### <Environment 1 name>
(bullets — the palette, light, and atmosphere of this world)

### <Environment 2 name>
(same shape, for each environment; omit the whole section if none were listed)

## Core Material Language
### <World 1 name>
(material bullets)
### <World 2 name>
(…)

## Lighting Language
(contrast rules — how light behaves, what it separates, its direction,
temperature and value. NEVER lens, focal length, depth of field, focus,
framing or staging: those are the cinematography grammar's, set per panel.
Then "Approved atmosphere studies include:" with 6-8 named studies)

## Composition Rules
(board readability rules — what must stay legible and in what relationship.
Say what the frame must COMMUNICATE, never how the camera achieves it: no
lens, focus, shot size or camera-position doctrine)

## Character Presentation
(grounding rules; do-not-invent list. People belong to their world: the
condition of their clothing, gear, skin and hair follows the world texture
and their design language's Condition on people — never cleaner or dirtier
than the place they live)

## Production Board Presentation
(preferred board characteristics)

## Current Locked Scene-Specific Lessons

(empty for now — lessons accrue from approved/rejected work)

## Drift Prevention Rule
(the five-question guardian checklist: which locked rules apply, which references
apply, what is prohibited, what is scene-specific, what must remain unchanged;
if unknown, generation stops until checked)

Anything you proposed without director input must be marked (PROPOSED) so the
director can confirm or replace it during review."""


def draft_bible(answers: dict, provider: str = "gemini") -> dict:
    if provider == "mock" and generate.mock_enabled():
        from . import mockflow
        return {"markdown": mockflow.bible_markdown(answers),
                "model": mockflow.MODEL_NAME}
    doc, mime = autofill._screenplay_bytes()
    ref_ids = answers.get("ref_ids") or []
    ref_paths, roles = [], []
    for rid in ref_ids:
        r = store.get_reference(rid)
        p = store.reference_image_path(rid)
        if r and p:
            # Render-ready always (user ruling 2026-08-02): an engine that
            # cannot read a reference would either fail the draft or draft
            # the bible WITHOUT considering it — both unacceptable. Same
            # transcode backstop as panel generation.
            ref_paths.append(generate._render_ready(p))
            roles.append(f"{r.get('role', 'reference')} — {r.get('notes', '')}".strip(" —"))
    answers = dict(answers)
    answers["reference_roles"] = roles
    instructions = _bible_instructions(answers)

    if provider in ("anthropic", "openrouter"):
        from . import narrative
        try:
            text, model = narrative.complete(
                provider, doc, mime, instructions, tuple(ref_paths))
        except narrative.NarrativeError as e:
            raise autofill.AutofillError(str(e)) from e
    elif provider == "openai":
        import base64
        import mimetypes
        client = generate._openai_client()
        model = generate._chat_model()
        content = [{"type": "input_file", "filename": "screenplay.pdf",
                    "file_data": "data:application/pdf;base64,"
                                 + base64.b64encode(doc).decode()}
                   if mime == "application/pdf" else
                   {"type": "input_text",
                    "text": "SCREENPLAY FOLLOWS\n==================\n"
                            + doc.decode("utf-8", "replace")}]
        for p in ref_paths:
            m = mimetypes.guess_type(p.name)[0] or "image/png"
            content.append({"type": "input_image",
                            "image_url": f"data:{m};base64,"
                                         + base64.b64encode(p.read_bytes()).decode()})
        content.append({"type": "input_text", "text": instructions})
        response = client.responses.create(
            model=model, input=[{"role": "user", "content": content}])
        text = (getattr(response, "output_text", "") or "").strip()
    else:
        from google.genai import types
        from PIL import Image
        client = generate._client()
        model = autofill.pick_text_model(client)
        contents: list = [types.Part.from_bytes(data=doc, mime_type=mime)]
        for p in ref_paths:
            im = Image.open(p)
            im.load()  # release the handle before the long model call
            contents.append(im)
        contents.append(instructions)
        response = client.models.generate_content(model=model, contents=contents)
        text = (response.text or "").strip()

    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("markdown"):
            text = text[len("markdown"):]
        text = text.strip()
    if not text or "## Rendering Language" not in text:
        raise autofill.AutofillError(
            "The model did not return a bible in the expected structure. Try again.")
    return {"markdown": text, "model": model}


# ------------------------------------------------ the Bible, kept covering
# Every card is drawn from its Bible section, and a Bible is written once.
# A language or environment the read found afterwards — or one the Bible
# was written under another name — had no section, so its card was
# skipped in silence (Beltminers re-run, 2026-10-21: six of eight design
# languages and all five environments blank). This writes ONLY the
# missing sections, in the house shape, against the Bible as it stands.

CONDITION_ON_PEOPLE = (
    "**Condition on people:** <one line — how this world's texture shows on the "
    "people who live in it: the wear, dirt, repair, damage or polish of their "
    "clothing and gear, their skin and hair. A decayed world's people wear decay; "
    "a pristine world's people are pristine.>")


def _sections_instructions(languages: list[dict], environments: list[dict],
                           force: bool = False) -> str:
    text = bible.load_text()
    iv = store.interview_answers()
    langs = "\n".join(f"- {w['name']}: {w.get('notes', '')}" for w in languages) or "- none"
    envs = "\n".join(f"- {e['name']}: {e.get('notes', '')}" for e in environments) or "- none"
    same = ("" if force else """
SAME CULTURE, OTHER NAME. If a design language below is plainly the same
culture as one the Bible already has (a faction and its old name, a region
and the people who live in it), do NOT write it a section: answer
"same_as": "<the Bible's section name, verbatim>" and leave "markdown" empty.
The director is then offered a merge. Only when it is the same culture —
two factions that share a planet are two languages.""")
    return f"""You are the production designer who wrote this film's Art Direction
Bible (below). The read of the screenplay (attached) has found design
languages and environments the Bible has no section for. Write ONLY those
sections, in the Bible's own voice and shape, consistent with everything it
already says. Never restate or change an existing section. Ground every line
in the screenplay; mark anything you propose without its support (PROPOSED).

World texture the director chose: {iv.get('texture') or 'as the Bible states'}
Time: {iv.get('period') or 'as the Bible states'}
Place: {iv.get('place') or 'as the Bible states'}

DESIGN LANGUAGES WITH NO SECTION:
{langs}

ENVIRONMENTS WITH NO ENTRY:
{envs}
{same}
A design language section's markdown is EXACTLY this shape (no heading line;
the app adds `## <name>`):
Keywords: <comma-separated lowercase trigger words>
**Design language:** <one line>
**Color identity:** <one line — the hues it owns, its value key, and what
separates it from the Bible's other languages>
{CONDITION_ON_PEOPLE}
- <bullets: architecture, vehicles, objects, costume, materials>

An environment entry's markdown (no heading line; the app adds `### <name>`):
- <bullets: palette, light and atmosphere only, never culture>

Return ONLY JSON:
{{"languages": [{{"name": "exactly as listed", "markdown": "...", "same_as": ""}}],
  "environments": [{{"name": "exactly as listed", "markdown": "..."}}]}}

THE ART DIRECTION BIBLE AS IT STANDS
====================================
{text}"""


def draft_sections(languages: list[dict], environments: list[dict],
                   provider: str = "", force: bool = False) -> dict:
    """One text call for every section the Bible is missing. Returns
    {"languages": {name: markdown}, "environments": {name: markdown},
    "same_as": {name: existing}, "model": str}. Nothing is saved here.

    `force` writes a section even for a language the model would call a
    duplicate — the director's own "Add to the Bible" on that card."""
    provider = provider or generate.narrative_default()
    if not (languages or environments):
        return {"languages": {}, "environments": {}, "same_as": {}, "model": ""}
    if provider == "mock" and generate.mock_enabled():
        return {"languages": {w["name"]: f"Keywords: {w['name'].lower()}\n"
                              f"**Design language:** {w.get('notes') or w['name']}\n"
                              "**Color identity:** (PROPOSED)\n"
                              "**Condition on people:** (PROPOSED)"
                              for w in languages},
                "environments": {e["name"]: f"- {e.get('notes') or e['name']}"
                                 for e in environments},
                "same_as": {}, "model": "mock"}
    if not provider:
        raise autofill.AutofillError("Connect a model to fill in the Bible's missing sections.")
    doc, mime = autofill._screenplay_bytes()
    result, model = autofill._draft(provider, doc, mime,
                                    _sections_instructions(languages, environments, force))
    want_l = {w["name"].casefold(): w["name"] for w in languages}
    want_e = {e["name"].casefold(): e["name"] for e in environments}
    have = {n.casefold(): n for n in bible.design_language_names()}
    out = {"languages": {}, "environments": {}, "same_as": {}, "model": model}
    for row in result.get("languages") or []:
        if not isinstance(row, dict):
            continue
        name = want_l.get(str(row.get("name", "")).strip().casefold())
        if not name:
            continue
        same = have.get(str(row.get("same_as", "") or "").strip().casefold())
        body = str(row.get("markdown", "") or "").strip()
        if same and not force:
            out["same_as"][name] = same
        elif body:
            out["languages"][name] = body
    for row in result.get("environments") or []:
        if not isinstance(row, dict):
            continue
        name = want_e.get(str(row.get("name", "")).strip().casefold())
        body = str(row.get("markdown", "") or "").strip()
        if name and body:
            out["environments"][name] = body
    return out


def cover_bible(names: dict | None = None, provider: str = "",
                force: bool = False, guard=None) -> dict:
    """Write the Bible's missing sections and save them through the one
    Bible writer. `names` narrows it to {"languages": [...],
    "environments": [...]}; None means every uncovered card. A language
    the model calls a duplicate is not written — its card is marked
    `same_as` and offered the merge. `guard` is called before each write:
    the world build passes its own, which stops the write if the studio
    switched production during the model call."""
    from . import language_previews as lp
    a = store.load_wizard_analysis() or {}
    want = names or {"languages": lp.uncovered("language"),
                     "environments": lp.uncovered("environment")}
    pick = lambda field, key, wanted: [
        {"name": str(x.get("name", "")).strip(),
         "notes": str(x.get(key, "") or "").strip()}
        for x in a.get(field) or []
        if str(x.get("name", "")).strip().casefold()
        in {str(n).strip().casefold() for n in wanted or []}]
    langs = pick("design_worlds", "description", want.get("languages"))
    envs = pick("environments", "notes", want.get("environments"))
    if not (langs or envs):
        return {"added": [], "same_as": {}, "model": ""}
    got = draft_sections(langs, envs, provider, force=force)
    if guard:
        guard()
    text, added = bible.add_sections(bible.load_text(), got["languages"], got["environments"])
    if added:
        bible.save_document(text)
    if got["same_as"]:
        a = store.load_wizard_analysis() or {}
        for w in a.get("design_worlds") or []:
            hit = got["same_as"].get(str(w.get("name", "")).strip())
            if hit:
                w["same_as"] = hit
        store.save_wizard_analysis(a)
    return {"added": added, "same_as": got["same_as"], "model": got["model"]}


def merge_language(kind: str, src: str, into: str) -> dict:
    """Fold one card into another the director says is the same thing
    (2026-10-21: the read had found Post-Fall Frontier AND Resistance, GRM
    Order AND GRM). The kept card takes the other's keywords and words it
    lacks; every subject the read or the director gave the merged
    language moves to the kept one. Nothing else is deleted: the merged
    card's thumbnail stays on disk."""
    field = MERGED_FIELDS.get(kind)
    if not field:
        raise KeyError(kind)
    a = store.load_wizard_analysis() or {}
    rows = a.get(field) or []
    cf = lambda x: str(x or "").strip().casefold()
    s = next((r for r in rows if cf(r.get("name")) == cf(src)), None)
    t = next((r for r in rows if cf(r.get("name")) == cf(into)), None)
    if s is None or cf(src) == cf(into):
        raise KeyError(src)
    if t is None:
        # Merging into a Bible section the read never listed: the card
        # takes that name.
        if kind != "language" or cf(into) not in {cf(n) for n in bible.design_language_names()}:
            raise KeyError(into)
        s["name"] = next(n for n in bible.design_language_names() if cf(n) == cf(into))
        s.pop("same_as", None)
        t = s
    else:
        kw = list(t.get("keywords") or [])
        kw += [k for k in s.get("keywords") or [] if k not in kw]
        if kw:
            t["keywords"] = kw
        words = "description" if kind == "language" else "notes"
        if not str(t.get(words, "") or "").strip() and s.get(words):
            t[words] = s[words]
        if kind == "environment":
            locs = list(t.get("locations") or [])
            locs += [x for x in s.get("locations") or [] if x not in locs]
            if locs:
                t["locations"] = locs
        rows.remove(s)
    a[field] = rows
    # Remembered, so neither a re-run nor a new read brings the name back.
    into_ = a.setdefault("merged", {}).setdefault(field, {})
    into_.pop(cf(t["name"]), None)
    for k in [k for k, v in into_.items() if cf(v) == cf(src)]:
        into_[k] = t["name"]
    into_[cf(src)] = t["name"]
    _subjects_follow(a)
    store.save_wizard_analysis(a)
    moved = 0
    if kind == "language":
        for subj in store.list_subjects():
            ch = {k: t["name"] for k in ("design_language", "read_language")
                  if cf(subj.get(k)) == cf(src)}
            if ch:
                store.update_subject(subj["id"], ch)
                moved += 1
    from . import worlds
    worlds.merged(kind, src, t["name"])
    return {"kept": t["name"], "merged": src, "subjects_moved": moved}


# --------------------------------------------------------------- swatches
# NON-CANON (user-directed 2026-08-05, awaiting the designer's UI/UX
# pass). A swatch is an ordinary COLOR_PALETTE reference whose pixels are
# pure color — never text, since engines study these images. Generation
# is Bible-cited: the narrative model may only propose colors it can
# ground in a line of the saved Bible, grouped by Design Language, and
# nothing is persisted until the user approves a proposal.

_SWATCH_SCHEMA_NOTE = """Return ONLY a JSON array (no prose, no code fence) with this shape:
[
  {"language": "<a ## Design Language section title, verbatim>",
   "swatches": [
     {"name": "OXIDE RUST",
      "hex": "#8A4B2E",
      "pair_hex": null,
      "hero": false,
      "cite": "GT40 yellow"}
   ]}
]
Rules:
- 4 to 8 swatches per design language, nothing outside the Bible's languages.
- Every swatch must be grounded in the Bible — a color the Bible cannot
  support is not proposed.
- "cite" is a LABEL, not a quotation: the film's own short name for this
  color, worded as the Bible words it. "cold GRM white light".
  "GT40 yellow". "Onyx Unit black". TWO TO FIVE WORDS. Never a sentence,
  never a clause with commas, no trailing punctuation. Prefer the film's
  own proper nouns — units, factions, vehicles, materials — over generic
  color talk. If the Bible gives the color no name, use the shortest
  phrase that names where the color comes from.
- THE DESIGN LANGUAGES MUST NOT SHARE A PALETTE. Each one's `Color identity`
  line in the bible says what it owns and how it differs; honour that. Two
  languages whose ramps a viewer cannot tell apart have failed, however
  well each is grounded. In particular do not give every language the same
  six-slot recipe — a near-black, a cream, a neutral grey, a blue-grey, a
  brown and a rust red — which is what a model returns when it is writing
  one palette four times.
- Exactly ONE swatch per design language has "hero": true — the color a
  production designer would splash through that faction's sets, vehicles
  and costumes so the area reads on sight. Every other swatch is false.
- "pair_hex" is for a VALUE-KEY PAIR only: the same hue at the opposite
  value key (light-key/dark-key). Use it sparingly, null otherwise.
- Never propose time-of-day sets — a panel's hour is per-panel lighting,
  not palette.
- Uppercase hex like #8A4B2E. Names are short and concrete."""

# A label, not a paragraph (user 2026-08-06). The model is asked for the
# film's own name for the colour; anything longer is cut down to a label
# rather than shown as a run-on quote the eye skips.
_CITE_WORDS = 6
_CITE_CHARS = 44


def short_cite(v) -> str:
    """First clause, clamped to a label. Returns '' when nothing survives."""
    t = re.sub(r"\s+", " ", str(v or "")).strip().strip('"“”\'')
    t = re.split(r"[.;:—]|,\s", t)[0].strip()
    words = t.split()
    if len(words) > _CITE_WORDS:
        t = " ".join(words[:_CITE_WORDS])
    if len(t) > _CITE_CHARS:
        t = t[:_CITE_CHARS].rstrip()
    return t.strip(" ,;:-—\"'“”").strip()

_HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")


def _clean_hex(v) -> str:
    v = str(v or "").strip()
    if v and not v.startswith("#"):
        v = "#" + v
    return v.upper() if _HEX_RE.match(v) else ""


def _lab(hexv: str) -> tuple[float, float, float]:
    """sRGB hex to CIE L*a*b*. Distances in Lab are roughly perceptual,
    which RGB distances are not — two greys and two reds are not equally
    far apart just because their bytes are."""
    def inv(c):
        c /= 255
        return ((c + 0.055) / 1.055) ** 2.4 if c > 0.04045 else c / 12.92
    r, g, b = (inv(int(hexv.lstrip("#")[i:i + 2], 16)) for i in (0, 2, 4))
    x = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047
    y = (0.2126 * r + 0.7152 * g + 0.0722 * b) / 1.0
    z = (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883

    def f(t):
        return t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116
    fx, fy, fz = f(x), f(y), f(z)
    return (116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz))


def delta_e(a: str, b: str) -> float:
    """CIE76. Under ~10 two colours read as the same colour to most eyes;
    under ~5 they are hard to tell apart side by side."""
    la, aa, ba = _lab(a)
    lb, ab, bb = _lab(b)
    return ((la - lb) ** 2 + (aa - ab) ** 2 + (ba - bb) ** 2) ** 0.5


# Two languages whose HERO colours are this close are, on a board, the same
# faction. The hero is defined as "the color a production designer would
# splash through that faction's sets so the area reads on sight" — two that
# read alike defeat the only thing a hero is for.
HERO_MIN_DELTA = 18.0
SWATCH_MIN_DELTA = 6.0
# Two colours this close are the same colour in different words.
TWIN_DELTA = 9.0
# …and a language most of whose ramp has a twin in another language is not
# a second palette, it is the first one relabelled. This is what a viewer
# actually sees, and no per-colour check finds it: every individual swatch
# can be defensible while the SET repeats.
OVERLAP_SHARE = 0.6


def swatch_collisions(groups: list[dict]) -> list[dict]:
    """Where a proposal is repeating itself.

    Added 2026-08-22, after a four-world bible produced four ramps built
    from the same six-slot recipe — a near-black, a cream, a neutral grey,
    a blue-grey, a brown and a rust red — with four rusty reds inside
    ΔE 8 of each other. Every swatch was individually defensible and the
    set as a whole was one palette wearing four labels.

    Prompting alone cannot catch that; only measuring can. This reports it
    so the surface can say so instead of presenting the four ramps as if
    they were four palettes.
    """
    out = []
    heroes = [(g["language"], sw["hex"]) for g in groups
              for sw in g["swatches"] if sw.get("hero")]
    for i, (l1, h1) in enumerate(heroes):
        for l2, h2 in heroes[i + 1:]:
            d = delta_e(h1, h2)
            if d < HERO_MIN_DELTA:
                out.append({"kind": "HERO", "a": l1, "b": l2,
                            "hex_a": h1, "hex_b": h2, "delta": round(d, 1),
                            "text": f"{l1} and {l2} have the same main color "
                                    f"({h1} vs {h2}) — on a board they read as "
                                    "one faction"})
    # Set-level, not pairwise. Measured against the reporting production:
    # 22 of 27 swatches had a twin in ANOTHER language, but no single pair
    # of languages crossed 60% — the repetition was spread evenly across
    # all four. A pairwise test finds nothing and a viewer sees it at a
    # glance, so the question is asked of the whole set: how much of this
    # proposal already exists somewhere else in it?
    if len(groups) > 1:
        flat = [(g["language"], sw) for g in groups for sw in g["swatches"]]
        twinned = [(lang, sw) for lang, sw in flat
                   if any(l2 != lang and delta_e(sw["hex"], s2["hex"]) < TWIN_DELTA
                          for l2, s2 in flat)]
        share = len(twinned) / max(1, len(flat))
        if share >= OVERLAP_SHARE:
            out.append({
                "kind": "OVERLAP", "a": "", "b": "", "hex_a": "", "hex_b": "",
                "delta": round(share * 100),
                "text": f"{len(twinned)} of {len(flat)} colors repeat across "
                        f"the {len(groups)} design languages — this is one "
                        "palette relabelled, not one palette per language"})

    for g in groups:
        sw = g["swatches"]
        for i, a in enumerate(sw):
            for b in sw[i + 1:]:
                d = delta_e(a["hex"], b["hex"])
                if d < SWATCH_MIN_DELTA:
                    out.append({"kind": "SWATCH", "a": g["language"],
                                "b": g["language"], "hex_a": a["hex"],
                                "hex_b": b["hex"], "delta": round(d, 1),
                                "text": f"{g['language']}: {a['name']} and "
                                        f"{b['name']} are the same color "
                                        f"({a['hex']} vs {b['hex']})"})
    return out


def parse_swatch_proposals(text: str) -> list[dict]:
    """Strict parse of the model's JSON: bad hexes are dropped, groups are
    clamped to 8 swatches, empty groups vanish. Raises AutofillError when
    nothing usable survives."""
    import json

    t = (text or "").strip()
    if t.startswith("```"):
        t = t.strip("`")
        if t.lower().startswith("json"):
            t = t[4:]
        t = t.strip()
    start, end = t.find("["), t.rfind("]")
    if start < 0 or end <= start:
        raise autofill.AutofillError(
            "The colors came back in a form that can’t be read. Try again.")
    try:
        raw = json.loads(t[start:end + 1])
    except ValueError as e:
        raise autofill.AutofillError(
            "The colors came back in a form that can’t be read. Try again.") from e
    return normalize_swatch_groups(raw)


def normalize_swatch_groups(raw) -> list[dict]:
    """The one shape swatches take, whatever produced them. The mock engine
    runs through here too — otherwise the debug path drifts from the real
    one and a capture taken against it proves nothing."""
    groups = []
    for g in raw if isinstance(raw, list) else []:
        if not isinstance(g, dict):
            continue
        swatches = []
        for s in (g.get("swatches") or [])[:8]:
            if not isinstance(s, dict):
                continue
            hexv = _clean_hex(s.get("hex"))
            if not hexv:
                continue
            pair = _clean_hex(s.get("pair_hex")) or None
            swatches.append({
                "name": str(s.get("name") or hexv).strip()[:48].upper(),
                "hex": hexv, "pair_hex": pair,
                "hero": bool(s.get("hero")),
                "cite": short_cite(s.get("cite")),
            })
        if swatches:
            # Exactly one hero per language — the colour that gets splashed
            # through that faction's sets. The model is asked for one; if it
            # flags several the first wins, and if it flags none the group
            # simply has no hero rather than one invented here.
            seen_hero = False
            for sw in swatches:
                if sw["hero"] and not seen_hero:
                    seen_hero = True
                else:
                    sw["hero"] = False
            groups.append({"language": str(g.get("language") or "PALETTE")
                          .strip()[:64], "swatches": swatches})
    if not groups:
        raise autofill.AutofillError(
            "No colors came back that fit the Art Bible. Try again.")
    return groups


HERO_MARK = "HERO"


def parse_swatch_notes(notes: str) -> dict:
    """Read a swatch's notes back into fields.

    Two shapes exist and neither is positional enough to trust blindly:
    proposals write LANGUAGE · NAME · HEX · CITE, manual swatches write
    NAME · HEX · CITE. The hex is the one segment with a fixed SHAPE, so
    it is found first and everything else is placed relative to it.
    """
    parts = [p.strip() for p in str(notes or "").split(" · ")]
    hero = bool(parts) and parts[-1] == HERO_MARK
    if hero:
        parts = parts[:-1]
    hx = next((i for i, p in enumerate(parts)
               if _HEX_RE.match(p.split(" / ")[0].strip())), None)
    if hx is None:
        return {"language": "", "name": parts[0] if parts else "",
                "hex": "", "pair_hex": None, "cite": "", "hero": hero}
    hexes = [x.strip() for x in parts[hx].split(" / ")]
    return {
        "language": parts[0] if hx >= 2 else "",
        "name": parts[hx - 1] if hx >= 1 else "",
        "hex": hexes[0],
        "pair_hex": hexes[1] if len(hexes) > 1 else None,
        "cite": " · ".join(parts[hx + 1:]),
        "hero": hero,
    }


def _with_hero(notes: str, hero: bool) -> str:
    parts = [p.strip() for p in str(notes or "").split(" · ") if p.strip()]
    if parts and parts[-1] == HERO_MARK:
        parts = parts[:-1]
    if hero:
        parts.append(HERO_MARK)
    return " · ".join(parts)


def set_hero(ref_id: str) -> dict:
    """Name this swatch the hero of its design language (PALETTE_GROUPS_PLAN
    §4). Single-valued: every other palette swatch sharing the language
    loses the mark in the same pass. A swatch with no language segment is
    its own group, so it only ever affects itself."""
    ref = store.get_reference(ref_id)
    if ref is None:
        raise KeyError(ref_id)
    if store.role_head(ref.get("role", "")) != "COLOR_PALETTE":
        raise autofill.AutofillError(
            f"{ref_id} is not a color, so it can’t be the main one.")

    language = parse_swatch_notes(ref.get("notes", ""))["language"]
    updates = {ref_id: _with_hero(ref.get("notes", ""), True)}
    if language:
        for other in store.list_references():
            if (other["id"] != ref_id
                    and store.role_head(other.get("role", "")) == "COLOR_PALETTE"
                    and parse_swatch_notes(other.get("notes", ""))["language"] == language
                    and parse_swatch_notes(other.get("notes", ""))["hero"]):
                updates[other["id"]] = _with_hero(other.get("notes", ""), False)
    store.update_reference_notes(updates)
    return {"language": language, "hero": ref_id,
            "cleared": [k for k in updates if k != ref_id]}


def settle_swatches(body: dict) -> dict:
    """Everything decided in Review colors, saved at once (2026-12-30):
    `change` {id: {hex, pair_hex, name}}, `approve`, `leave_out` and
    `waiting` as lists of ids, `main` the main color of each world and
    `not_main` the ones that stop being it. Every id is checked before
    anything is written. Returns the same shape holding what was there
    before, so Undo sends it straight back."""
    change = body.get("change") or {}
    lists = {k: [str(x) for x in body.get(k) or []]
             for k in ("approve", "leave_out", "waiting", "main", "not_main")}
    refs = {r["id"]: r for r in store.list_references()}
    ids = set(change).union(*lists.values())
    for i in ids:
        if i not in refs:
            raise KeyError(i)
        if store.role_head(refs[i].get("role", "")) != "COLOR_PALETTE":
            raise autofill.AutofillError(f"{i} is not a color.")
    for v in change.values():
        if not _clean_hex(v.get("hex")):
            raise autofill.AutofillError("A color code has # and six letters or numbers, like #8A4B2E.")

    was = {i: (r["status"], parse_swatch_notes(r.get("notes", ""))) for i, r in refs.items()
           if store.role_head(r.get("role", "")) == "COLOR_PALETTE"}
    back = {"change": {i: {k: was[i][1].get(k) or "" for k in ("hex", "pair_hex", "name")}
                       for i in change},
            "approve": [], "leave_out": [], "waiting": [], "main": [], "not_main": []}
    for i, v in change.items():
        recolor_swatch(i, v.get("hex"), v.get("pair_hex"), v.get("name"))
    slot = {"APPROVED": "approve", "REJECTED": "leave_out", "PROVISIONAL": "waiting"}
    for status, key in slot.items():
        for i in lists[key]:
            if was[i][0] != status:
                back[slot[was[i][0]]].append(i)
                store.set_reference_status(i, status, "" if status != "REJECTED"
                                           else "left out in Review colors")
    for i in lists["main"]:
        lang = was[i][1]["language"]
        old = [k for k, (_s, n) in was.items() if n["hero"] and k != i and lang and n["language"] == lang]
        if was[i][1]["hero"]:
            continue
        back["main"] += old
        if not old:
            back["not_main"].append(i)
        set_hero(i)
    if lists["not_main"]:
        store.update_reference_notes({i: _with_hero(store.get_reference(i).get("notes", ""), False)
                                      for i in lists["not_main"]})
    return {"undo": back}


def recolor_swatch(ref_id: str, hexv: str, pair: str | None = None,
                   name: str | None = None) -> dict:
    """Repaint an existing swatch (user 2026-08-06), and rename it while
    you are there (user 2026-08-22: "when you choose to recolor a swatch
    you need to be able to edit its name as well" — a colour whose name
    no longer describes it is worse than an unnamed one).

    The reference keeps its id, its language and its place in the review
    strip: a swatch IS its colour, and a new id would orphan every
    approval already recorded against it."""
    hexv = _clean_hex(hexv)
    if not hexv:
        raise autofill.AutofillError("A color code has # and six letters or numbers, like #8A4B2E.")
    pair = _clean_hex(pair) or None

    ref = store.get_reference(ref_id)
    if ref is None:
        raise KeyError(ref_id)
    if store.role_head(ref.get("role", "")) != "COLOR_PALETTE":
        raise autofill.AutofillError(
            f"{ref_id} is not a color, so it has no code to change.")

    store.replace_reference_image(
        ref_id, render_swatch_png(hexv, pair),
        f"{(ref.get('original_name') or ref_id).rsplit('.', 1)[0]}.png")

    # Proposals note LANGUAGE · NAME · HEX · CITE, manual swatches note
    # NAME · HEX · CITE — the hex is not at a fixed index, so it is found
    # by shape. Nothing else in the notes is touched.
    parts = str(ref.get("notes") or "").split(" · ")
    swatch_hex = hexv + (f" / {pair}" if pair else "")
    hex_at = next((i for i, seg in enumerate(parts)
                   if _HEX_RE.match(seg.split(" / ")[0].strip())), None)
    if hex_at is not None:
        parts[hex_at] = swatch_hex
        if name is not None:
            # The name sits immediately before the hex, and which index
            # that is depends on provenance rather than on counting: a
            # proposal leads with its design LANGUAGE, a manual swatch
            # leads with the name. Reading it off `source` means a
            # proposal that came back without a name cannot have its
            # language overwritten by a rename.
            # One added by hand inside a world leads with it too, and then
            # its hex is third.
            lead = 1 if hex_at > 1 or str(ref.get("source") or "").startswith("swatch-proposal") else 0
            clean = " ".join(str(name).split())[:48]
            if hex_at > lead:
                parts[lead] = clean
            else:
                parts.insert(lead, clean)
        store.update_reference(ref_id, {"notes": " · ".join(x for x in parts if x)})
    out = {**store.get_reference(ref_id), "hex": hexv, "pair_hex": pair}
    if name is not None:
        out["name"] = " ".join(str(name).split())[:48]
    return out


def render_swatch_png(hexv: str, pair: str | None = None) -> bytes:
    """Pure color, no text ever — engines study these pixels. A value-key
    pair renders as two vertical halves."""
    import io as _io

    from PIL import Image

    img = Image.new("RGB", (640, 400), hexv)
    if pair:
        img.paste(Image.new("RGB", (320, 400), pair), (320, 0))
    buf = _io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def persist_swatch_proposals(groups: list[dict]) -> list[dict]:
    """D8 ruling: proposals persist as PROVISIONAL references so a
    rejection leaves a record. Each swatch gains the ref id it landed
    under; notes carry language · name · hex · cite; provenance is
    source: swatch-proposal until the user's verdict."""
    for g in groups:
        for sw in g["swatches"]:
            notes = " · ".join(x for x in [
                # NOT uppercased: the viewer shows the language as the
                # Bible words it, and uppercasing here loses "GRM" vs
                # "Beltminer Technology" for good.
                g["language"], sw["name"],
                sw["hex"] + (f" / {sw['pair_hex']}" if sw.get("pair_hex") else ""),
                sw.get("cite", ""),
                # Trailing marker so a reload can rebuild the hero without a
                # second store — read and popped by the strip's restore.
                HERO_MARK if sw.get("hero") else ""] if x)
            ref = store.add_reference(
                f"{sw['name'].lower().replace(' ', '-')}.png",
                render_swatch_png(sw["hex"], sw.get("pair_hex")),
                "COLOR_PALETTE", [], [], notes, source="swatch-proposal")
            sw["ref_id"] = ref["id"]
    return groups


def swatches_in_play(languages: list[str] | None = None) -> tuple[dict, dict]:
    """What the palette already holds, and what it has already refused.

    A rescan that re-proposes an approved colour is noise; one that
    re-proposes a rejected colour is worse — it asks the designer to make
    the same decision twice. Both lists go into the prompt.
    """
    live: dict[str, list[dict]] = {}
    dead: dict[str, list[dict]] = {}
    for r in store.list_references():
        if store.role_head(r.get("role", "")) != "COLOR_PALETTE":
            continue
        p = parse_swatch_notes(r.get("notes", ""))
        if not p["hex"]:
            continue
        if languages and p["language"] not in languages:
            continue
        (dead if r.get("status") == "REJECTED" else live).setdefault(
            p["language"], []).append(p)
    return live, dead


def rescan_note(languages: list[str] | None = None, note: str = "",
                deep: bool = False) -> str:
    """The part of the instruction that makes a pass a RESCAN rather than a
    repeat of the first one (user 2026-08-07)."""
    live, dead = swatches_in_play(languages)
    out = []
    if languages:
        out.append("Propose swatches ONLY for these design languages, and "
                   "nothing else: " + ", ".join(languages) + ".")
    have = [f"{p['hex']} ({p['name']})" for ps in live.values() for p in ps]
    if have:
        out.append("The palette ALREADY HOLDS these — do not propose them "
                   "again, and do not propose near-duplicates. Propose what "
                   "is MISSING: " + ", ".join(have) + ".")
    refused = [f"{p['hex']} ({p['name']})" for ps in dead.values() for p in ps]
    if refused:
        out.append("These were already REJECTED by the designer. Do not "
                   "propose them again: " + ", ".join(refused) + ".")
    if deep:
        out.append("This is a DEEP pass — the obvious colours are already "
                   "found. Read for the ones the Bible mentions in passing: "
                   "materials and their finish, uniforms and insignia, "
                   "signage and hazard markings, practical light sources, "
                   "corrosion and staining, and any colour named as a "
                   "faction's own. Propose 4 to 8 per design language.")
    if note.strip():
        out.append('The production designer says: "' + note.strip()[:400]
                   + '" — treat that as the brief for this pass. Propose '
                     "colours that answer it, still grounded in the Bible.")
    return ("\n\n" + "\n".join(out)) if out else ""


def generate_swatches(provider: str = "gemini",
                      languages: list[str] | None = None,
                      note: str = "", deep: bool = False) -> dict:
    """Bible-cited palette proposals. Nothing is persisted here — the
    client holds the proposals and each approval creates a reference.

    languages / note / deep make it a RESCAN: the same act aimed at one
    design language, told what the designer thinks is missing, and told
    what the palette already holds so it stops re-proposing it."""
    from . import bible

    bible_text = bible.load_text().strip()
    if not bible_text:
        raise autofill.AutofillError(
            "There’s no Art Bible yet, and colors come from it. Write it first.")

    if provider == "mock" and generate.mock_enabled():
        from . import mockflow
        groups = normalize_swatch_groups(mockflow.mock_swatches(bible_text))
        if languages:
            groups = [g for g in groups if g["language"] in languages]
        if not groups:
            raise autofill.AutofillError(
                "The mock engine has nothing for "
                + (", ".join(languages) if languages else "this Bible") + ".")
        return {"groups": persist_swatch_proposals(groups),
                "collisions": swatch_collisions(groups),
                "model": mockflow.MODEL_NAME}

    instructions = (
        "You are the film's production designer. The saved Art Direction "
        "Bible follows. Propose the film's color swatches — grouped by its "
        "## Design Language sections, every color grounded in a quoted "
        "Bible line."
        + rescan_note(languages, note, deep)
        + "\n\n" + _SWATCH_SCHEMA_NOTE)
    doc = bible_text.encode("utf-8")
    mime = "text/plain"

    if provider in ("anthropic", "openrouter"):
        from . import narrative
        try:
            text, model = narrative.complete(provider, doc, mime,
                                             instructions, ())
        except narrative.NarrativeError as e:
            raise autofill.AutofillError(str(e)) from e
    elif provider == "openai":
        client = generate._openai_client()
        model = generate._chat_model()
        response = client.responses.create(
            model=model,
            input=[{"role": "user", "content": [
                {"type": "input_text",
                 "text": "ART DIRECTION BIBLE FOLLOWS\n" + bible_text},
                {"type": "input_text", "text": instructions}]}])
        text = (getattr(response, "output_text", "") or "").strip()
    else:
        client = generate._client()
        model = autofill.pick_text_model(client)
        response = client.models.generate_content(
            model=model, contents=[bible_text, instructions])
        text = (response.text or "").strip()

    parsed = parse_swatch_proposals(text)
    return {"groups": persist_swatch_proposals(parsed),
            # Measured, not asserted: the prompt asks the languages to
            # differ and only this can tell whether they did.
            "collisions": swatch_collisions(parsed),
            "model": model}


ACTS_SCHEMA_NOTE = """Return ONLY a JSON object with exactly this shape:
{
  "acts": [
    {"n": 1, "title": "SHORT UPPERCASE NAME, TWO OR THREE WORDS",
     "turn": "the scene or beat this act ends on, in the screenplay's own words"}
  ]
}
Name the three acts. A feature screenplay has a three-act shape whether or
not it prints ACT headings, and most do not print them — read the turns and
name what each act is ABOUT, in the screenplay's own vocabulary. The name is
a reading of the story, not a summary of its locations, and not a genre
label. Give the beat each act turns on so the reading can be checked.
Return exactly three unless the screenplay itself prints a different number
of act headings."""


def name_acts(provider: str = "gemini") -> dict:
    """Name the acts and NOTHING else.

    A full re-scan would rewrite design languages, environments and
    subjects the user has curated — on the draft this was written for,
    eight worlds, five environments and forty-four subjects. Naming the
    acts is one small read, so it gets its own call and merges one key
    into the stored analysis (user 2026-08-16: "No Act Titles", on an
    analysis that predates the field).
    """
    from . import autofill as _af
    if provider == "mock" and generate.mock_enabled():
        # the zero-cost path reads nothing — that is the point of it
        acts = [{"n": i, "title": t, "turn": "mock"} for i, t in
                enumerate(["THE SETUP", "THE LONG MIDDLE", "THE RECKONING"], 1)]
        model = "mock"
    else:
        doc, mime = _af._screenplay_bytes()
        raw, model = _af._draft(provider, doc, mime, ACTS_SCHEMA_NOTE)
        acts = raw.get("acts") if isinstance(raw, dict) else None
        if not isinstance(acts, list) or not acts:
            raise autofill.AutofillError(
                "the model returned no acts — try again, or a different model")

    clean = []
    for i, a in enumerate(acts, 1):
        if not isinstance(a, dict):
            continue
        title = str(a.get("title", "")).strip().upper()
        if not title:
            continue
        clean.append({"n": int(a.get("n") or i), "title": title,
                      "turn": str(a.get("turn", "")).strip()})
    if not clean:
        raise autofill.AutofillError("the model returned no usable act names")

    analysis = store.load_wizard_analysis() or {}
    analysis["acts"] = clean
    analysis["acts_named_by"] = model
    analysis["hand_edited"] = [f for f in (analysis.get("hand_edited") or [])
                               if f != "acts"]
    store.save_wizard_analysis(analysis)
    return {"acts": clean, "model": model}
