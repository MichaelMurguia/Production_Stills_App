"""The AI's read of the screenplay, run on the server (2026-12-30).

It used to live inside one browser request, so a reload lost it and the
page had to stay open. Now a press starts it here, the page asks how it is
going, and closing the window changes nothing. It is held on the
production it started in: a switch does not send it to another one.

`data/read.json` is the last read: when it started, of which draft, by
whom, and how it ended. The read itself is one model call that reports
nothing from inside, so nothing here claims progress.
"""
from __future__ import annotations

import contextvars
import datetime as dt
import threading
import traceback

from . import (bible, design, generate, insights, locations, paths, scenes, store,
               story_refs, wizard)

# What each engine is called, and whose account pays for it.
_WHO = {"openai": ("ChatGPT", "OpenAI"), "gemini": ("Gemini", "Google"),
        "anthropic": ("Claude", "Anthropic"),
        "openrouter": ("OpenRouter", "OpenRouter"), "mock": ("The test model", "")}
_BUSY = ("rate limit", "rate_limit", "too many requests", "429", "resource_exhausted",
         "overloaded")

_lock = threading.Lock()
_running: dict[str, threading.Thread] = {}


class NotReady(Exception):
    """Why a read cannot start."""


def _path():
    return paths.DATA / "read.json"


def _sha() -> str:
    return str((store.load_app_state().get("screenplay") or {}).get("sha256") or "")


def who(provider: str) -> dict:
    name, account = _WHO.get(provider) or (provider, provider)
    return {"name": name, "account": account}


def running(slug: str | None = None) -> bool:
    slug = paths.ACTIVE_PROJECT if slug is None else slug
    with _lock:
        t = _running.get(slug)
        return bool(t and t.is_alive())


def status() -> dict:
    """{state: idle|running|done|failed, elapsed, engine, error}. The time
    is counted here, so a reload does not start it again."""
    rec = store._read_json(_path(), {}) or {}
    alive = running()
    if rec.get("state") == "running" and not alive:
        # It may have ended since that was read. How it ended is written
        # before its thread goes, so asked again now the record is final.
        rec = store._read_json(_path(), {}) or {}
    out = {"state": rec.get("state") or "idle", "sha": rec.get("sha", ""),
           "engine": who(rec.get("provider") or generate.narrative_default()),
           "error": rec.get("error"), "elapsed": 0.0}
    if out["state"] == "running":
        if alive:
            began = dt.datetime.fromisoformat(rec["started_at"])
            out["elapsed"] = max(0.0, (dt.datetime.now(dt.timezone.utc) - began).total_seconds())
        else:
            out.update(state="failed", error={
                "kind": "other", "said": "The app was restarted during the read."})
    # A failure of a draft that has been replaced is not this draft's.
    if out["state"] == "failed" and out["sha"] != _sha():
        out.update(state="idle", error=None)
    return out


def start(provider: str) -> dict:
    """Read the current draft. Asking twice never reads twice."""
    if not _sha():
        raise NotReady("There is no screenplay to read yet.")
    cap = generate.capability()
    if not cap["narrative"]["usable"]:
        raise NotReady(f"{cap['narrative']['why']}. The screenplay can’t be read until that is fixed."
                       if cap["any_credential"] else
                       "Connect a model first. The screenplay can’t be read without one.")
    slug = paths.ACTIVE_PROJECT
    with _lock:
        t = _running.get(slug)
        if not (t and t.is_alive()):
            store._atomic_write_json(_path(), {
                "state": "running", "sha": _sha(), "provider": provider,
                "started_at": dt.datetime.now(dt.timezone.utc).isoformat()})
            t = threading.Thread(target=contextvars.copy_context().run,
                                 args=(_run, slug, provider), daemon=True,
                                 name=f"read-{slug or 'default'}")
            _running[slug] = t
            t.start()
    return status()


def _run(slug: str, provider: str) -> None:
    with paths.pinned():
        rec = store._read_json(_path(), {}) or {}
        try:
            read(provider)
            rec.update(state="done")
        except Exception as e:  # said on the page, never lost in a log
            traceback.print_exc()
            rec.update(state="failed", error=_why(e))
        finally:
            store._atomic_write_json(_path(), rec)
            with _lock:
                if _running.get(slug) is threading.current_thread():
                    del _running[slug]


def _why(e: Exception) -> dict:
    said = str(e)[:600]
    low = said.lower()
    kind = ("credit" if isinstance(e, generate.OutOfCredits) or generate.out_of_credits(e)
            else "key" if isinstance(e, generate.KeyRefused) or generate.key_refused(e)
            else "busy" if any(w in low for w in _BUSY) else "other")
    return {"kind": kind, "said": said}


def read(provider: str) -> dict:
    """One read of the current draft, merged into what the user has kept."""
    # The draft it reads. Another may be uploaded before the read is back.
    sp = store.load_app_state().get("screenplay") or {}
    fresh = wizard.analyze_screenplay(provider)
    # Re-run merge: confirmed languages/environments and answered questions
    # survive; the fresh read's new finds arrive PROPOSED (Gap 5 rulings).
    analysis = wizard.merge_analysis(store.load_wizard_analysis() or {}, fresh)
    # Faction self-check — one extra cheap pass. Its failure degrades
    # silently to the main result; the read itself is already valid.
    try:
        proposed = wizard.faction_self_check(analysis, provider)
    except Exception:
        proposed = []
    # Merged again with what is saved NOW: the self-check is a model call,
    # and an edit made while it ran must not be written over.
    analysis = wizard.merge_analysis(store.load_wizard_analysis() or {}, fresh)
    have = {str(w.get("name", "")).casefold()
            for w in analysis.get("design_worlds", [])}
    analysis.setdefault("design_worlds", []).extend(
        m for m in proposed if m["name"].casefold() not in have)
    analysis["analyzed_at"] = store.utcnow()
    analysis["screenplay"] = sp.get("file", "")
    # WHICH draft this read. The filename cannot answer that — a revised
    # draft keeps its name — and without an answer a read can be attached
    # to a screenplay nobody read (see the recovery guard in app.js).
    analysis["screenplay_sha256"] = sp.get("sha256", "")
    store.save_wizard_analysis(analysis)
    # Pressing Read the screenplay is the consent for the rest (user
    # 2026-10-04): Production Design now fills itself in the background.
    # Once per draft; asking twice never builds twice.
    from . import world_build
    if world_build._sha() == analysis["screenplay_sha256"]:
        world_build.start()
    return analysis


# ---------------------------------------------------------------- the page

def about() -> dict:
    """The file, and what has been done with it. `ask`: nothing has read it
    or been made from it, so the page asks when and where first."""
    state = store.load_app_state()
    sp, a = state.get("screenplay") or {}, store.load_wizard_analysis() or {}
    now, cap = status(), generate.capability()
    said = store.interview_answers()

    def known(k: str) -> str:
        guess = str(a.get(k) or "").strip()
        return str(said.get(k) or "").strip() or (
            "" if guess.upper() in wizard._NO_PERIOD else guess)
    return {
        "file": sp.get("file", ""), "size": sp.get("size", 0),
        "sha": sp.get("sha256", ""), "added": sp.get("uploaded_at", ""),
        "read": now, "has_read": bool(a),
        "ask": bool(sp) and not a and now["state"] in ("idle", "done")
        and not store.list_specs() and not bible.load_text().strip(),
        "older": store.read_is_older(),
        "when": known("period"), "where": known("place"),
        "gone": len(insights.gone_quotes()), "docs": len(story_refs.items()),
        "can_read": cap["narrative"]["usable"], "can_add": cap["any_credential"],
        "keys_off": cap["keys_suppressed"], "model_why": cap["narrative"]["why"]}


def _same_person(cue: str, name: str) -> bool:
    """JOHN in the script is JOHN CRAFT in the cast."""
    a, b = cue.casefold().split(), name.casefold().split()
    return a == b or (len(a) == 1 and len(b) > 1 and a[0] in (b[0], b[-1])
                      and len(a[0]) > 2)


def _faceless() -> list[dict]:
    """Characters with no picture at all, not even one waiting."""
    refs = {r["id"]: r for r in store.list_references()}
    return [{"id": s["id"], "name": s["name"]} for s in store.list_subjects()
            if s.get("kind") == "CHARACTER" and not any(design.pictures_of(s, refs))]


def page() -> dict:
    """The script by page and scene, and everything both lists of scenes
    say about it: who has no picture, and whether a breakdown can be made."""
    out = scenes.script()
    everyone = [s["name"] for s in store.list_subjects() if s.get("kind") == "CHARACTER"]
    none = _faceless()
    names, who_is = {}, {}
    for s in out["scenes"]:
        names.setdefault(s["location"], locations.display_name(s["location"]))
        for cue in s["speakers"]:
            names.setdefault(cue, locations.display_name(cue))
            if cue not in who_is:
                fits = [n for n in everyone if _same_person(cue, n)]
                exact = [n for n in fits if n.casefold() == cue.casefold()]
                # Two Johns in the cast: the script does not say which.
                one = (exact or fits) if len(exact or fits) == 1 else []
                who_is[cue] = next((x["id"] for x in none if x["name"] in one), "")
        s["faceless"] = [] if s["spec_id"] else [
            {"id": who_is[c], "name": names[c]} for c in s["speakers"] if who_is[c]]
    lines = insights.screenplay_text().splitlines()
    return {**out, "names": names, "gate": design.gate(),
            "acts": [{"n": a["n"], "start": a["start"]} for a in
                     insights._acts(lines, out["scenes"])["acts"] if a["end"] > a["start"]]}
