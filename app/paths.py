from __future__ import annotations
import contextlib
import contextvars
import os
import sys
import threading
import types
from pathlib import Path

# Guards the boot migrations, which point the module-level paths at each
# production in turn before the first request, and any read-modify-write that
# must not interleave (a counter allocation). Reading another production while
# the app is serving does not need it: use `pinned(slug)`. Reentrant.
SWITCH_LOCK = threading.RLock()

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
# SCREENBOARD_HOME relocates everything user-mutable (projects, settings) —
# cloud workspaces point it at their persistent volume. Unset (every
# standalone install), it is the repo root and nothing changes.
HOME = Path(os.environ.get("SCREENBOARD_HOME") or ROOT)
_START_HOME = HOME  # what this process booted on; the suite checks it

# Install-level, project-independent: API keys / engine registry, the
# active-project pointer, and the projects directory itself.
SETTINGS = HOME / "settings.json"
ACTIVE_PROJECT_FILE = HOME / "active_project.json"
PROJECTS_DIR = HOME / "projects"

STATIC = Path(__file__).resolve().parent / "static"

# The governance scripts (validate_spec, audit_spec, common) are the canon
# rule engine; the app imports them rather than reimplementing the rules.
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))


def safe_id(name: str) -> str:
    """Traversal guard for URL-supplied ids that become path components:
    one alnum-led component, no separators, no dot-led names (so '..' can
    never pass). KeyError → the API's 404. Use on every spec/candidate id
    that reaches the filesystem."""
    import re as _re
    n = str(name or "")
    if not _re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", n):
        raise KeyError(name)
    return n


def _project_base(slug: str) -> Path:
    """'' is the legacy root project (data/ directly under HOME — every
    install that predates multi-project); named projects live under
    HOME/projects/<slug>/."""
    return HOME if not slug else PROJECTS_DIR / slug


def _project_paths(slug: str) -> dict:
    """Every path that belongs to one production, and its slug."""
    base = _project_base(slug)
    data = base / "data"
    refs = data / "references"
    specs = data / "specs"
    state = base / "project_state"
    return {
        "ACTIVE_PROJECT": slug,
        "DATA": data,
        "REFERENCES": refs,
        "REF_ORIGINALS": refs / "originals",
        "REF_THUMBS": refs / "thumbs",
        "REF_QUARANTINE": refs / "quarantine",
        "REF_INDEX": refs / "references.json",
        "SCREENPLAY_DIR": data / "screenplay",
        "SPECS_DIR": specs,
        "SPEC_LOCKS": specs / "locks.json",
        "APP_STATE": data / "app_state.json",
        "CAMERA_DEFAULTS": data / "camera_defaults.json",
        "SUBJECTS": data / "subjects.json",
        "WIZARD_ANALYSIS": data / "wizard_analysis.json",
        "SCENE_LINKS": data / "scene_links.json",
        "WORLDS": data / "worlds.json",
        "LOCATIONS": data / "locations.json",
        "LOCATION_LINKS": data / "location_links.json",
        "SCENE_IMAGES_DIR": data / "scene_images",
        "BOARDS_DIR": data / "boards",
        "SHEETS_DIR": data / "sheets",
        "LOOKBOOKS_DIR": data / "lookbooks",
        "BIBLE": base / "context" / "01_ART_DIRECTION_BIBLE.md",
        "PROJECT_STATE": state / "project_state.json",
        "APPROVAL_LOG": state / "approval_log.md",
        "REJECTION_HISTORY": state / "rejection_history.md",
    }


# One install, one open production, many things running at once. The open
# production is module state; a PIN is one request's or one job's own view of
# it, and `paths.X` answers from the pin when there is one. Without it, the
# summary sweep pointed the whole app at each production in turn, and a paid
# render that asked for its folder in that window got another production's
# (found 2026-12-27; a real switch mid-render did the same).
#
# A plain thread or pool worker does NOT inherit its caller's pin: start it
# through contextvars.copy_context().run. run_in_threadpool already does.
_PINNED = frozenset(_project_paths(""))
_PIN: contextvars.ContextVar = contextvars.ContextVar("sb_production", default=None)


def live() -> dict:
    """The production actually open now, whatever this context is pinned to."""
    now = globals().copy()   # one C-level copy, so never half of a switch
    return {k: now[k] for k in _PINNED}


@contextlib.contextmanager
def pinned(slug: str | None = None):
    """Hold every production path still for this context: on `slug`, or on
    the production in view now. No other request or thread sees it."""
    view = (_project_paths(slug) if slug is not None
            else dict(_PIN.get() or live()))
    token = _PIN.set(view)
    try:
        yield
    finally:
        _PIN.reset(token)


def set_project(slug: str) -> None:
    """Open one production: every mutable path now points at it. All modules
    read these as paths.X at call time (verified: no `from .paths import X`
    anywhere), so this switches the whole app — except work already pinned
    elsewhere, which finishes where it started. The request doing the
    switching follows it."""
    view = _project_paths(slug)
    globals().update(view)
    mine = _PIN.get()
    if mine is not None:
        mine.update(view)


class _Paths(types.ModuleType):
    def __getattribute__(self, name):
        if name in _PINNED:
            pin = _PIN.get()
            if pin is not None:
                return pin[name]
        return super().__getattribute__(name)


_here = sys.modules[__name__]
_here.__class__ = _Paths


def list_projects() -> list[dict]:
    """Every directory under HOME/projects/, plus the legacy root project —
    which is listed only while it has content (a data/ dir), is active, or
    no named project exists yet. A migrated install therefore shows only
    its named projects; a fresh one still starts with 'Main project'."""
    # Dot-led dirs are staging areas (e.g. an in-flight restore), never
    # productions.
    named = ([d for d in sorted(PROJECTS_DIR.iterdir())
              if d.is_dir() and not d.name.startswith(".")]
             if PROJECTS_DIR.exists() else [])
    out = []
    active = _here.ACTIVE_PROJECT   # through the pin, not the bare global
    if (HOME / "data").exists() or active == "" or not named:
        out.append({"slug": "", "name": _project_name(HOME, "Untitled Production")})
    out += [{"slug": d.name, "name": _project_name(d, d.name)} for d in named]
    for p in out:
        p["active"] = p["slug"] == active
    return out


def _project_name(base: Path, fallback: str) -> str:
    import json as _json
    meta = base / "project.json"
    if meta.exists():
        try:
            return str(_json.loads(meta.read_text(encoding="utf-8")).get("name") or fallback)
        except Exception:
            pass
    return fallback


def save_active_project(slug: str) -> None:
    from . import store   # at call time: store imports this module
    store._atomic_write_json(ACTIVE_PROJECT_FILE, {
        "slug": slug, "opened": {**opened(), slug: store.utcnow()}})


def opened() -> dict[str, str]:
    """When each production was last opened."""
    import json as _json
    try:
        got = _json.loads(ACTIVE_PROJECT_FILE.read_text(encoding="utf-8")).get("opened")
    except Exception:
        return {}
    return got if isinstance(got, dict) else {}


def _load_active_project() -> str:
    import json as _json
    try:
        slug = str(_json.loads(
            ACTIVE_PROJECT_FILE.read_text(encoding="utf-8")).get("slug", ""))
    except Exception:
        return ""
    return slug if _project_base(slug).exists() else ""


# Point the module at the last active project on import; '' (the legacy
# root layout) when none is recorded.
set_project(_load_active_project())


def ensure_dirs() -> None:
    p = _here   # through the pin, not the bare globals
    for d in (p.DATA, p.REFERENCES, p.REF_ORIGINALS, p.REF_THUMBS,
              p.REF_QUARANTINE, p.SCREENPLAY_DIR, p.SPECS_DIR, p.BOARDS_DIR,
              p.SHEETS_DIR, p.LOOKBOOKS_DIR, p.PROJECT_STATE.parent,
              p.BIBLE.parent):
        d.mkdir(parents=True, exist_ok=True)
