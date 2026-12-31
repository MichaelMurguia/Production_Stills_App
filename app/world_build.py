"""Process World Visualization: fill Production Design from the read.

User, 2026-10-04: "Once the screenplay is read, I want the Production
Design to fill out automatically ... make the art direction bible first,
then render the thumbnails." Rulings from the same conversation:

- The upload button is the consent. It reads "Process World
  Visualization", says it can take up to an hour, and its click pays for
  everything below. Nothing here runs a second time for the same draft.
- Style anchors the director has not set take the script's proposal. The
  card shows the chosen style with Change, and nothing else.
- Proposed design languages and environments are CONFIRMED, so the Bible
  covers every one. (This replaces "confirming is the director's act",
  Gap 5 ruling §1, for the first build of a draft.)
- Every subject gets a small picture, as a proposal awaiting the
  director's verdict: characters, vehicles and props (user 2026-10-16:
  "let it generate all imagery", replacing "vehicles and props stay on
  demand"). The director can change every one of them.
- The palette is proposed, never approved here (user 2026-10-16). The
  pictures render without it; approving it later marks them outdated.
- Every image is a small thumbnail first.

The steps, in order, each reported as it runs:

  confirm  · anchors · bible · colour · languages · environments · cast

A step that fails is recorded and the build carries on where it still can:
thumbnails without a Bible are rendered as best guesses, and portraits
need a Bible, so they wait for one. A build runs once per screenplay
draft (`built_for` holds the draft's hash).

The production is fixed at the start. If the studio switches production
mid-build, the build stops before its next write and runs again on return,
because `paths` points every write at whichever production is active.
"""
from __future__ import annotations

import concurrent.futures as cf
import json
import contextvars
import threading
import traceback

from . import (anchor_plates, bible, casting, generate, language_previews, paths,
               store, wizard)

WORKERS = 3   # images rendered at once

STEPS = [
    ("confirm", "Confirming what the read found"),
    ("anchors", "Choosing the look from the script"),
    ("bible", "Writing the Art Direction Bible"),
    ("colour", "Proposing palettes"),
    ("languages", "Rendering design languages"),
    ("environments", "Rendering environments"),
    ("cast", "Rendering the cast"),
    ("examples", "Rendering style anchor examples from the story"),
]

_lock = threading.Lock()
_running: dict[str, threading.Thread] = {}


class Stopped(Exception):
    pass


class ReadFirst(Exception):
    """The script here has not been read, so there is nothing true to build."""


def _path():
    return paths.DATA / "world_build.json"


def _sha() -> str:
    return str((store.load_app_state().get("screenplay") or {}).get("sha256", ""))


def _read() -> dict:
    try:
        rec = json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    # A finished build with failed steps is INCOMPLETE and not built,
    # including a record written before that rule existed (2026-10-04:
    # the first real build's renders all failed and it was stamped done).
    if rec.get("state") == "done" and any(
            s.get("state") == "failed" for s in rec.get("steps") or []):
        rec["state"] = "incomplete"
        rec.pop("built_for", None)
    return rec


def status() -> dict:
    rec = _read()
    slug = paths.ACTIVE_PROJECT
    with _lock:
        alive = slug in _running and _running[slug].is_alive()
    if rec.get("state") == "running" and not alive:
        # A record says running but no thread is: the server restarted
        # mid-build. Say so; the next start resumes from what is missing.
        rec["state"] = "interrupted"
    rec.setdefault("state", "idle")
    rec["needed"] = needed()
    # Whether THIS draft's build was ever started by a click. Only then may
    # an interrupted build resume on arrival; a draft read before the
    # button existed is offered the build instead (arriving is not consent).
    rec["consented"] = bool(rec.get("sha")) and rec.get("sha") == _sha()
    rec["time_place"] = time_place_stated()
    rec["has_read"] = has_read()
    # Whether Production Design has run at all here, finished or not —
    # the header's button then reads Re-run.
    rec["ran"] = bool(rec.get("runs")) or bool(rec.get("finished_at"))
    return rec


def has_read() -> bool:
    a = store.load_wizard_analysis() or {}
    return bool(a.get("design_worlds") or a.get("environments") or a.get("subjects"))


def needed() -> bool:
    """A build is due when there is a read of the current draft that has
    not been built yet."""
    if not has_read():
        return False
    sha = _sha()
    return bool(sha) and _read().get("built_for") != sha


def time_place_stated() -> bool:
    """The director has said WHEN and WHERE (2026-10-16). Every picture
    the build makes carries both, so it does not start without them: the
    "US airplane" renders came from a build that had neither."""
    a = store.interview_answers()
    return bool(str(a.get("period", "")).strip() and str(a.get("place", "")).strip())


def start(rerun: bool = False) -> dict:
    """Start the build for the active production if it is due and not
    already running. Idempotent: asking twice never builds twice. Never
    without the director's Time and Place.

    `rerun` is the director asking for it again (user 2026-10-17: "the
    user may change things on the production design page and re-run it
    until they are happy"). It runs whether or not this draft was built,
    keeps everything they changed, fills whatever is missing, and
    re-renders the thumbnails their changes left out of date.

    Refused while the read is of an earlier draft (user 2026-12-31): the
    account would be charged for pictures of a script that was replaced."""
    slug = paths.ACTIVE_PROJECT
    if store.read_is_older():
        raise ReadFirst("Your new draft hasn’t been read yet. Read it first, "
                        "then the world is built from it.")
    with _lock:   # status() takes this lock too, so it is read after
        t = _running.get(slug)
        due = needed() or (rerun and has_read())
        if not (t and t.is_alive()) and due and time_place_stated():
            t = threading.Thread(target=contextvars.copy_context().run,
                                 args=(_run, slug, _sha()), daemon=True,
                                 name=f"world-build-{slug or 'default'}")
            _running[slug] = t
            _save({**_fresh(_sha()), "rerun": bool(rerun),
                   "runs": int(_read().get("runs") or 0)})
            t.start()
    return status()


# ------------------------------------------------------------------ running

def _fresh(sha: str) -> dict:
    return {"state": "running", "sha": sha, "started_at": store.utcnow(),
            "step": "", "message": "Starting", "errors": [],
            "steps": [{"key": k, "label": l, "state": "waiting", "detail": ""}
                      for k, l in STEPS]}


def _save(rec: dict) -> None:
    paths.ensure_dirs()
    store._atomic_write_json(_path(), rec)


class _Run:
    def __init__(self, slug: str, sha: str):
        self.slug, self.sha = slug, sha
        # The exact data folder, not only the production's name: a home
        # that moved (another install, a test's temporary home) is as much
        # "not ours" as a switched production.
        self.data = paths.DATA
        rec = _read()
        # The record start() wrote, or a fresh one when run directly.
        self.rec = rec if rec.get("steps") and rec.get("sha") == sha else _fresh(sha)
        self.mutex = threading.RLock()   # error() re-enters step()

    def guard(self):
        # The production open NOW, not this build's pinned view of it.
        now = paths.live()
        if now["ACTIVE_PROJECT"] != self.slug or now["DATA"] != self.data:
            raise Stopped("the production was switched")

    def step(self, key: str, state: str, detail: str = ""):
        with self.mutex:
            for s in self.rec["steps"]:
                if s["key"] == key:
                    s["state"], s["detail"] = state, detail
                    if state == "now":
                        self.rec["step"] = key
                        self.rec["message"] = s["label"] + (f" · {detail}" if detail else "")
            self.guard()
            _save(self.rec)

    def error(self, key: str, err: Exception):
        with self.mutex:
            self.rec["errors"].append({"step": key, "error": str(err)[:300]})
        self.step(key, "failed", str(err)[:160])


def _run(slug: str, sha: str) -> None:
    """The build, held on its own production throughout: a switch stops it
    at the next guard, and whatever is mid-render still lands at home."""
    with paths.pinned():
        _build(slug, sha)


def _build(slug: str, sha: str) -> None:
    run = _Run(slug, sha)
    try:
        for key, _label in STEPS:
            run.guard()
            fn = globals()[f"_step_{key}"]
            run.step(key, "now")
            try:
                detail = fn(run) or ""
                run.step(key, "done", detail)
            except Stopped:
                raise
            except Exception as e:      # recorded; the build carries on
                traceback.print_exc()
                run.error(key, e)
        run.guard()
        with run.mutex:
            failed = [s for s in run.rec["steps"] if s["state"] == "failed"]
            run.rec["runs"] = int(run.rec.get("runs") or 0) + 1
            if failed:
                # Not marked built: the draft stays due, and running it
                # again redoes only what is missing (every step skips work
                # already done). User-hit 2026-10-04: every render failed
                # and the build still read as done, so nothing would ever
                # retry it.
                run.rec.update(state="incomplete", finished_at=store.utcnow(),
                               step="", message=f"{len(failed)} step"
                               f"{'s' if len(failed) != 1 else ''} did not finish")
            else:
                run.rec.update(state="done", built_for=sha, finished_at=store.utcnow(),
                               step="", message="World visualized")
            _save(run.rec)
    except Stopped as e:
        # Not written: the switched-to production's folder is not ours.
        print(f"[world build] {slug}: stopped — {e}")
    finally:
        with _lock:
            if _running.get(slug) is threading.current_thread():
                del _running[slug]


# ------------------------------------------------------------------- steps

@store.writes
def _step_confirm(run: _Run) -> str:
    if _outdated(run):
        return "suggested worlds wait for the user"
    a = store.load_wizard_analysis() or {}
    n = 0
    for field in ("design_worlds", "environments"):
        for item in a.get(field) or []:
            if item.get("status") == "PROPOSED":
                item.pop("status", None)
                n += 1
    run.guard()
    store.save_wizard_analysis(a)
    return f"{n} confirmed" if n else "nothing to confirm"


ANCHOR_FIELDS = {"texture": "texture", "cinematography": "light", "rendering": "medium"}


def _step_anchors(run: _Run) -> str:
    answers = store.interview_answers()
    empty = [p for p, f in ANCHOR_FIELDS.items() if not answers.get(f, "").strip()]
    if not empty:
        return "already set"
    got = wizard.suggest_anchors(generate.narrative_default())
    props = got.get("proposals") or {}
    set_, found = [], {}
    for p in empty:
        val = str((props.get(p) or {}).get("value", "")).strip()
        if val:
            found[ANCHOR_FIELDS[p]] = (val, (props.get(p) or {}).get("name") or p)
    run.guard()
    # Read again: the model took a while, and the director may have answered
    # meanwhile. Only what is STILL empty is filled.
    with paths.SWITCH_LOCK:
        answers = store.interview_answers()
        for field, (val, name) in found.items():
            if not answers.get(field, "").strip():
                answers[field] = val
                set_.append(name)
        store._atomic_write_json(paths.DATA / "interview.json", answers)
        bible.sync_from_anchors()
    return ", ".join(set_) if set_ else "no proposal"


def _bible_answers() -> dict:
    """What the Create button sends the drafter, assembled server-side."""
    a = store.load_wizard_analysis() or {}
    iv = store.interview_answers()
    qa = [f"Q: {q} / A: {a['question_answers'][q]['answer']}"
          for q in (a.get("unresolved") or [])
          if (a.get("question_answers") or {}).get(q, {}).get("answer")]
    return {
        "worlds": [{"name": str(w.get("name", "")).strip(),
                    "notes": str(w.get("description", "")).strip(),
                    "keywords": w.get("keywords") or []}
                   for w in a.get("design_worlds") or [] if str(w.get("name", "")).strip()],
        "environments": [{"name": str(e.get("name", "")).strip(),
                          "notes": str(e.get("notes", "")).strip()}
                         for e in a.get("environments") or [] if str(e.get("name", "")).strip()],
        "texture": iv.get("texture", ""), "palette": iv.get("palette", ""),
        "light": iv.get("light", ""), "medium": iv.get("medium", ""),
        "never": iv.get("never", ""),
        "notes": "\n".join(x for x in [iv.get("notes", ""), *qa] if x),
        # The director's Time and Place: the Bible is written knowing when
        # and where, not left to guess either.
        "period": iv.get("period", ""), "place": iv.get("place", ""),
        "ref_ids": [r["id"] for r in store.auto_style_references()],
    }


def _step_bible(run: _Run) -> str:
    said = []
    if not bible.load_text().strip():
        r = wizard.draft_bible(_bible_answers(), generate.narrative_default())
        text = str(r.get("markdown", "")).strip()
        if not text:
            raise RuntimeError("the drafter returned an empty Bible")
        # Saved before asking whether the production was switched: this
        # build is held on its own, so the finished, paid-for Bible lands
        # at home either way. One written by hand meanwhile stays.
        with paths.SWITCH_LOCK:
            if bible.load_text().strip():
                said.append("already written")
            else:
                bible.save_document(text)
                said.append(f"written by {r.get('model') or 'the model'}")
    else:
        said.append("already written")
    # Every card is drawn from its own Bible section, and a Bible already
    # written is never rewritten — so the sections it lacks are added, and
    # nothing it says is touched (2026-10-21).
    run.guard()
    got = wizard.cover_bible(provider=generate.narrative_default(), guard=run.guard)
    if got["added"]:
        said.append(f"{len(got['added'])} section{'s' if len(got['added']) != 1 else ''} added")
    if got["same_as"]:
        said.append(f"{len(got['same_as'])} look like another card — merge offered")
    return "; ".join(said)


def _step_colour(run: _Run) -> str:
    if not bible.load_text().strip():
        return "waits for the Bible"
    have = [r for r in store.list_references()
            if store.role_head(r.get("role", "")) == "COLOR_PALETTE"]
    if have:
        return "already proposed"
    sw = wizard.generate_swatches(generate.narrative_default(), None, "", False)
    n = sum(len(g.get("swatches") or []) for g in (sw or {}).get("groups") or [])
    return f"{n} swatches proposed, awaiting approval"


def _render_gate(run: _Run) -> None:
    """Asked once before any picture is spent. A Bible that contradicts a
    style anchor would have every portrait refused one by one and every
    thumbnail drawn under the contradiction (found 2026-10-16 on a real
    production). Fixable drift is fixed first (anchor_conflicts syncs);
    what remains is the director's call, said once, and the image steps
    stop until it is settled — Run it again then picks up."""
    if "gate" in run.rec:
        if run.rec["gate"]:
            raise RuntimeError(run.rec["gate"])
        return
    clash = bible.anchor_conflicts() if bible.load_text().strip() else []
    with run.mutex:
        run.rec["gate"] = ("; ".join(clash) + ". Re-draft the Bible or change "
                           "the anchor, then run it again.") if clash else ""
    if clash:
        raise RuntimeError(run.rec["gate"])


def _out_of_credits(run: _Run, e: Exception) -> None:
    with run.mutex:
        run.rec["credits"] = str(e)
    raise RuntimeError(str(e))


def _credit_gate(run: _Run) -> None:
    """Once the account is empty, every later picture step stops at once
    with the same plain sentence instead of failing call by call."""
    if run.rec.get("credits"):
        raise RuntimeError(run.rec["credits"])


def _render_many(run: _Run, key: str, names: list, fn) -> str:
    if not names:
        return "nothing to render"
    generate.need_image_engine()
    _render_gate(run)
    _credit_gate(run)
    done, failed = 0, []
    run.step(key, "now", f"0 of {len(names)}")
    with cf.ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futs = {pool.submit(contextvars.copy_context().run, fn, n): n for n in names}
        for f in cf.as_completed(futs):
            try:
                f.result()
                done += 1
            except generate.OutOfCredits as e:
                # An empty account: nothing else will draw. Stop asking.
                for other in futs:
                    other.cancel()
                _out_of_credits(run, e)
            except Exception as e:
                failed.append(f"{futs[f]}: {e}")
            run.step(key, "now", f"{done} of {len(names)}")
    if failed and not done:
        raise RuntimeError(failed[0])
    with run.mutex:
        run.rec["errors"] += [{"step": key, "error": x[:300]} for x in failed]
    return f"{done} rendered" + (f", {len(failed)} failed" if failed else "")


def _outdated(run: _Run) -> bool:
    """A re-run also redraws what the director's changes left out of date;
    a first build only fills what is missing."""
    return bool(run.rec.get("rerun"))


def _step_languages(run: _Run) -> str:
    if not bible.load_text().strip():
        return "waits for the Bible"
    return _render_many(run, "languages", language_previews.due("language", _outdated(run)),
                        lambda n: language_previews.render(n, "language"))


def _step_environments(run: _Run) -> str:
    if not bible.load_text().strip():
        return "waits for the Bible"
    return _render_many(run, "environments", language_previews.due("environment", _outdated(run)),
                        lambda n: language_previews.render(n, "environment"))


def _step_cast(run: _Run) -> str:
    """Every subject the read found — characters, vehicles and props (user
    2026-10-16, replacing "characters only"). Each is cast from the read if
    it is not yet, then given one small picture at its own shape that waits
    for a verdict."""
    if not bible.load_text().strip():
        return "waits for the Bible"
    a = store.load_wizard_analysis() or {}
    have = {s["name"].casefold(): s for s in store.list_subjects()}
    removed = store.removed_subjects()
    todo = []
    names = [str(x.get("name", "")) for x in a.get("subjects") or []]
    for subj in a.get("subjects") or []:
        kind = str(subj.get("kind", "")).upper()
        if kind not in store.SUBJECT_KINDS:
            continue
        name = str(subj.get("name", "")).strip()
        if not name:
            continue
        rec = have.get(name.casefold())
        if rec is None:
            if name.casefold() in removed:
                continue            # the user took them out of the cast
            run.guard()
            rec = store.add_subject(name, kind, str(subj.get("subtitle", "")),
                                    subj.get("traits") or [], "read")
            if str(subj.get("description", "")).strip():
                rec = store.update_subject(rec["id"],
                                           {"description": str(subj["description"])})
            from . import reference_page
            rec = reference_page.meet(rec, names)
        # The read's design-language assignment, kept apart from the user's
        # own choice (`design_language`), which always wins.
        said = str(subj.get("design_language", "")).strip()
        if said and said != rec.get("read_language"):
            run.guard()
            rec = store.update_subject(rec["id"], {"read_language": said})
        if not rec.get("ref_ids") and (rec.get("description") or rec.get("traits")):
            todo.append(rec["id"])
    # Cast before anyone is drawn (user 2026-10-17: "you are ALL white").
    # A character with no heritage is not portrayed: the engine's default
    # is the very thing this step exists to stop.
    # Every run, not only when someone is still to be drawn: a cast that
    # was drawn before casting asked whether a body is altered (2026-10-21)
    # is asked now, so its character pages say so and a redraw uses it.
    if todo or casting._uncast():
        run.guard()
        try:
            casting.cast()
        except Exception as e:
            with run.mutex:
                run.rec["errors"].append({"step": "cast", "error": f"casting: {e}"[:300]})
        by_id = {s["id"]: s for s in store.list_subjects()}
        todo = [sid for sid in todo if by_id.get(sid, {}).get("kind") != "CHARACTER"
                or casting.heritage(by_id[sid])]
    eng = generate.image_engine()
    return _render_many(run, "cast", todo, lambda sid: generate.subject_portrait(
        sid, eng, size=generate.thumb_size(eng), quality="medium"))


def _step_examples(run: _Run) -> str:
    """Every style in the three anchor libraries, drawn as one moment
    from the story (user 2026-10-17). After the cast, so the people in
    the moment are cast and have a likeness to carry."""
    if not bible.load_text().strip():
        return "waits for the Bible"
    generate.need_image_engine()
    run.guard()
    wizard.suggest_anchors(generate.narrative_default())   # cached per draft
    due = anchor_plates.due()
    if not due:
        return "already drawn" if anchor_plates.moments() else "no story moments"
    _render_gate(run)
    _credit_gate(run)
    done, failed = 0, []
    for i, lib in enumerate(due):
        run.guard()
        run.step("examples", "now", f"{lib} ({i + 1} of {len(due)})")
        try:
            r = anchor_plates.render(lib)
            done += r["rendered"]
            failed += r["failed"]
        except generate.OutOfCredits as e:
            _out_of_credits(run, e)
        except Exception as e:
            failed.append(f"{lib}: {e}"[:300])
    with run.mutex:
        run.rec["errors"] += [{"step": "examples", "error": x} for x in failed]
    if failed and not done:
        raise RuntimeError(failed[0])
    return f"{done} drawn" + (f", {len(failed)} failed" if failed else "")
