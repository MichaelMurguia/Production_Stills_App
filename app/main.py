from __future__ import annotations

import hmac
import json
import os
import re
import urllib.parse

from fastapi import Body, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import (FileResponse, HTMLResponse, JSONResponse,
                               RedirectResponse, Response)
from fastapi.staticfiles import StaticFiles

from . import (activity, assemble, autofill, backup, bible, camera_recipes, composition, design,
               scan, scene_images, scenes,
               connectors, generate, insights, language_previews, locations, look_tests, looks, paths, sheet,
               secrets_at_rest, sheet_render, store, tutorials, wizard,
               worlds)
from . import validation
from .validation import check_spec, full_validate, lock_reasons

app = FastAPI(title="Screenboard Studio", version="0.2.0")
paths.ensure_dirs()

# ---------------------------------------------------- cloud workspace gate
# Set SCREENBOARD_ACCESS_TOKEN and the whole app sits behind a login that
# accepts exactly that token (hosted tenants get theirs at purchase).
# Unset — every standalone install — none of this exists and the app stays
# fully offline-capable.
ACCESS_TOKEN = os.environ.get("SCREENBOARD_ACCESS_TOKEN", "")
# The OAuth callback is exempt like every OAuth callback must be: the
# browser arrives from the provider, possibly on a host that never held
# the session cookie. Safe unauthenticated: pkce_finish only completes
# with the single-use server-stored verifier that an AUTHENTICATED
# /api/connectors/openrouter/auth call created, and a foreign code can
# never satisfy our challenge.
_AUTH_EXEMPT = {"/login", "/api/login", "/api/healthz", "/styles.css",
                "/favicon.ico", "/connectors/openrouter/callback"}

_LOGIN_HTML = r"""<!doctype html>
<html><head><meta charset="utf-8"><title>Screenboard Studio — workspace login</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="stylesheet" href="/styles.css"></head>
<body class="gate-page">
<div class="panel" id="gate">
  <span class="brand-title">SCREENBOARD</span>
  <h2>Screenboard access</h2>
  <p class="hint">Paste the access token from your order confirmation.</p>
  <form id="f" class="row" style="margin-top:12px">
    <input type="password" id="tok" placeholder="access token" style="flex:1" autofocus>
    <button class="primary">Enter</button>
  </form>
  <p class="mini hidden" id="err" style="color:var(--bad);margin-top:8px">That token doesn't match this Screenboard.</p>
</div>
<div class="panel hidden" id="signing">
  <h2>Signing you in&hellip;</h2>
</div>
<script>
// Arriving with a store handoff (/login#token): never flash the token
// form — show the quiet signing-in state instead.
if (location.hash.length > 1) {
  document.getElementById("gate").classList.add("hidden");
  document.getElementById("signing").classList.remove("hidden");
}
// The deep link that hit the gate rides ?next= — sign-in lands there.
// Same-origin paths only: a value not starting with a single "/" (or
// trying "//host") falls back to "/".
const rawNext = new URLSearchParams(location.search).get("next") || "/";
const next = /^\/(?!\/)/.test(rawNext) ? rawNext : "/";
const attempt = async token => {
  const r = await fetch("/api/login", { method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ token }) });
  if (r.ok) { location.replace(next); return; }
  document.getElementById("signing").classList.add("hidden");
  document.getElementById("gate").classList.remove("hidden");
  document.getElementById("tok").classList.add("bad");
  document.getElementById("err").classList.remove("hidden");
};
document.getElementById("f").onsubmit = e => {
  e.preventDefault();
  attempt(document.getElementById("tok").value.trim());
};
// Storefront handoff: /login#<token> signs in without a paste. The
// fragment never reaches any server or log; strip it immediately.
if (location.hash.length > 1) {
  const t = decodeURIComponent(location.hash.slice(1));
  history.replaceState(null, "", "/login" + location.search);
  attempt(t);
}
</script></body></html>"""


@app.middleware("http")
async def security_headers(request: Request, call_next):
    """Baseline hardening on every response — the app is an app, never a
    document to embed or sniff."""
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Referrer-Policy", "no-referrer")
    if not request.url.path.startswith("/api/"):
        # The UI must never run stale: without this, browsers heuristically
        # cache app.js/styles.css and a hosted studio can keep an old build
        # after the server updates (observed live 2026-08-01). no-cache
        # forces an ETag revalidation per load — a 304 when unchanged, the
        # new file the moment a release lands.
        resp.headers.setdefault("Cache-Control", "no-cache")
    return resp


@app.middleware("http")
async def workspace_auth(request: Request, call_next):
    if not ACCESS_TOKEN or request.url.path in _AUTH_EXEMPT:
        return await call_next(request)
    if hmac.compare_digest(request.cookies.get("sb_session", ""), ACCESS_TOKEN):
        return await call_next(request)
    if request.url.path.startswith("/api/"):
        return JSONResponse({"detail": "workspace login required"}, status_code=401)
    # A shared deep link must survive the gate: carry the destination so
    # signing in lands ON the addressed page, not on "/".
    from urllib.parse import quote
    nxt = quote(request.url.path, safe="/")
    dest = f"/login?next={nxt}" if nxt != "/" else "/login"
    return RedirectResponse(dest, status_code=303)


@app.get("/login")
def login_page():
    if not ACCESS_TOKEN:
        return RedirectResponse("/", status_code=303)
    return HTMLResponse(_LOGIN_HTML)


@app.post("/api/login")
def api_login(body: dict, request: Request):
    if not ACCESS_TOKEN:
        raise HTTPException(404)
    if not hmac.compare_digest(str(body.get("token", "")), ACCESS_TOKEN):
        import time
        time.sleep(0.5)  # keep online guessing expensive (sync route → threadpool)
        raise HTTPException(401, "wrong token")
    resp = JSONResponse({"ok": True})
    # Hosted tenants sit behind Railway's TLS terminator — the request
    # scheme can read http there unless uvicorn trusts the proxy headers,
    # and this cookie IS the workspace token. Railway presence forces
    # Secure; localhost standalone (no token gate anyway) is unaffected.
    on_railway = bool(os.environ.get("RAILWAY_GIT_COMMIT_SHA"))
    resp.set_cookie("sb_session", ACCESS_TOKEN, max_age=30 * 24 * 3600,
                    httponly=True, samesite="lax",
                    secure=request.url.scheme == "https" or on_railway)
    return resp


@app.get("/api/preview-render")
def api_preview_render():
    """One approved panel, for the store's workspace door (S1).

    Deliberately NOT auth-exempt: this is the customer's artwork, and an
    open endpoint would publish it to anyone who guessed the subdomain.
    The storefront calls it server-to-server with the workspace access
    token it already holds.

    Returns the panel's identity, not its bytes — the caller fetches the
    image through the existing candidate route with the same credential.
    """
    import random

    approved = []
    for meta in store.list_specs():
        sid = meta["specification_id"]
        for c in generate.list_candidates(sid):
            if c.get("status") == "APPROVED":
                approved.append((sid, c))
    if not approved:
        # A stated empty, not a 404: "looked, found none" is a different
        # fact from "this studio has no such endpoint".
        return {"found": False, "production": store.project_name()}
    sid, cand = random.choice(approved)
    return {
        "found": True,
        "production": store.project_name(),
        "board": sid,
        "candidate": cand.get("candidate_id", ""),
        "image": f"/api/specs/{sid}/candidates/{cand.get('candidate_id', '')}/image",
        "count": len(approved),
    }


def _app_sha() -> str:
    """Short git sha of the serving checkout, resolved once at process
    start. The fixture recorder stamps it into every bundle so the replay
    harness can tell the designer when its copy of the app has drifted
    from what the fixtures were recorded against (HARNESS tooling,
    2026-08-13). Deploys carry no .git — Railway's env sha is the same
    fact from the platform; "unknown" means no provenance at all."""
    try:
        import subprocess
        r = subprocess.run(["git", "rev-parse", "--short", "HEAD"],
                           cwd=str(paths.ROOT), capture_output=True,
                           text=True, timeout=5)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()
    except Exception:
        pass
    env = os.environ.get("RAILWAY_GIT_COMMIT_SHA", "")
    return env[:7] if env else "unknown"


APP_SHA = _app_sha()


@app.get("/api/healthz")
def api_healthz():
    """Liveness, serving revision, and product version — the provisioner's
    readiness probe and the future update-notice's source of truth."""
    ver = paths.ROOT / "VERSION"
    return {"ok": True,
            "rev": os.environ.get("RAILWAY_GIT_COMMIT_SHA", "local")[:12],
            "app_sha": APP_SHA,
            "version": ver.read_text(encoding="utf-8").strip()
                       if ver.exists() else "dev"}


# ------------------------------------------------------------------ projects
# One install holds many projects, each a full home (data/, project_state/,
# context/). Settings (API keys) are install-level and follow the user.
# The '' slug is the legacy root layout every existing install already has.

@app.get("/api/projects")
def api_list_projects() -> dict:
    projects = paths.list_projects()
    for p in projects:
        p["last_backup_at"] = backup.last_backup_at(p["slug"])
        p["days_since_backup"] = backup.days_since_backup(p["slug"])
    # First run (PRODUCTIONS_PLAN M6): nothing named, nothing in the root
    # layout — the app opens on "Name the show you're working on."
    first_run = (not any(p["slug"] for p in projects)
                 and paths.ACTIVE_PROJECT == ""
                 and not store.load_app_state().get("screenplay")
                 and not store.list_specs()
                 and not store.list_references())
    return {"active": paths.ACTIVE_PROJECT, "projects": projects,
            "first_run": first_run}


@app.get("/api/storage")
def api_storage() -> dict:
    """What this studio's volume is holding, and how much room is left.
    A cloud studio is one service with one volume; nothing measured it, so
    a full one first showed up as a 502 from a paid render (2026-08-07)."""
    from . import storage
    return storage.usage()


@app.get("/api/projects/safety-zip")
def api_safety_zip(slug: str = "") -> Response:
    """The newest pre-import safety copy, as a download. It was insurance
    with no way to collect it — written to the volume and unreachable."""
    if slug:
        paths.safe_id(slug)
    try:
        base = backup._project_base(slug)
    except KeyError as e:
        raise _err(e)
    zips = sorted(base.glob("pre-import-*.zip"), key=lambda z: z.stat().st_mtime)
    if not zips:
        raise HTTPException(404, "no safety copy — one is written before each import")
    newest = zips[-1]
    return Response(newest.read_bytes(), media_type="application/zip",
                    headers={"Content-Disposition":
                             f'attachment; filename="{newest.name}"'})


@app.get("/api/projects/backup")
def api_backup_project(slug: str = "") -> Response:
    """One zip of one project — screenplay, bible, references, sheets,
    boards, approvals. API keys are never included."""
    try:
        if slug:
            paths.safe_id(slug)  # traversal guard before any path math
        payload, filename = backup.make_backup(slug)
    except KeyError as e:
        raise _err(e)
    return Response(payload, media_type="application/zip",
                    headers={"Content-Disposition":
                             f'attachment; filename="{filename}"'})


@app.post("/api/projects/import/inspect")
async def api_inspect_import(file: UploadFile = File(...)) -> dict:
    """What a zip holds — read-only, writes nothing. An overwrite has to be
    describable BEFORE it is confirmed, not reported after."""
    payload = await file.read()
    try:
        return await run_in_threadpool(backup.inspect_backup, payload)
    except backup.BackupError as e:
        raise HTTPException(422, str(e))


@app.post("/api/projects/import")
async def api_import_project(file: UploadFile = File(...), slug: str = Form(""),
                             confirm_name: str = Form("")) -> dict:
    """Set an EXISTING production to the version in a backup zip. Destructive
    and confirmed by typed name, the same grammar as delete — this replaces
    the production's screenplay, library, sheets, boards and approvals."""
    if slug:
        paths.safe_id(slug)
    base = paths._project_base(slug)
    if not base.exists() or (slug and not (paths.PROJECTS_DIR / slug).is_dir()):
        raise HTTPException(404, f"unknown production: {slug}")
    name = paths._project_name(base, slug or "Untitled Production")
    if confirm_name.strip() != name:
        raise HTTPException(400, f'type the production name exactly — "{name}"')
    payload = await file.read()
    try:
        result = await run_in_threadpool(backup.import_into, slug, payload)
    except backup.BackupError as e:
        raise HTTPException(422, str(e))
    return {**result, "active": paths.ACTIVE_PROJECT,
            "was_active": slug == paths.ACTIVE_PROJECT}


@app.post("/api/projects/restore")
async def api_restore_project(file: UploadFile = File(...)) -> dict:
    """Restore a backup zip as a NEW project — existing projects are never
    touched; switch to it from the list when ready."""
    payload = await file.read()
    try:
        restored = await run_in_threadpool(backup.restore_backup, payload)
    except backup.BackupError as e:
        raise HTTPException(422, str(e))
    return {**restored, "active": paths.ACTIVE_PROJECT,
            "projects": paths.list_projects()}


def _switch_project(slug: str) -> None:
    with paths.SWITCH_LOCK:  # never interleave with a counter allocation
        paths.set_project(slug)
        paths.save_active_project(slug)
        paths.ensure_dirs()
        insights._text_cache.clear()  # screenplay cache is per-project


@app.post("/api/projects")
def api_create_project(body: dict) -> dict:
    name = str(body.get("name", "")).strip()
    if not name:
        raise HTTPException(422, "give the production a name")
    slug = "".join(c if c.isalnum() or c in "._-" else "-" for c in name).strip("-_.").lower()
    if not slug:
        raise HTTPException(422, "the name needs at least one letter or digit")
    if (paths.PROJECTS_DIR / slug).exists():
        raise HTTPException(409, f"a production already exists at: {slug}")
    d = paths.PROJECTS_DIR / slug
    d.mkdir(parents=True)
    store._atomic_write_json(d / "project.json",
                             {"name": name, "created_at": store.utcnow()})
    _switch_project(slug)
    return {"active": paths.ACTIVE_PROJECT, "projects": paths.list_projects()}


@app.post("/api/projects/rename")
def api_rename_project(body: dict) -> dict:
    """Rename a production — the ACTIVE one unless a slug is sent (the
    library's cards rename in place). The name lives in project.json and
    shows in the header, the shelf, and the switcher."""
    name = str(body.get("name", "")).strip()
    if not name:
        raise HTTPException(422, "give the production a name")
    slug = str(body.get("slug", paths.ACTIVE_PROJECT))
    if slug:
        paths.safe_id(slug)
        if not (paths.PROJECTS_DIR / slug).is_dir():
            raise HTTPException(404, f"unknown production: {slug}")
    base = paths._project_base(slug)
    meta_path = base / "project.json"
    meta = {}
    if meta_path.exists():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except Exception:
            meta = {}
    meta["name"] = name
    base.mkdir(parents=True, exist_ok=True)
    store._atomic_write_json(meta_path, meta)
    return {"name": name, "active": paths.ACTIVE_PROJECT,
            "projects": paths.list_projects()}


@app.post("/api/projects/activate")
def api_activate_project(body: dict) -> dict:
    slug = str(body.get("slug", ""))
    try:
        if slug:
            paths.safe_id(slug)  # traversal guard before any path math
    except KeyError as e:
        raise _err(e)
    if slug and not (paths.PROJECTS_DIR / slug).is_dir():
        raise HTTPException(404, f"unknown production: {slug}")
    _switch_project(slug)
    return {"active": paths.ACTIVE_PROJECT, "projects": paths.list_projects()}


# The card reach band's stage order (PRODUCTIONS_PLAN A7). Keys are the
# app's view ids; labels are the band's Courier text.
_REACH_STAGES = (("screenplay", "01 SCRIPT"), ("wizard", "02 DESIGN"),
                 ("specs", "03 BREAKDOWN"), ("boards", "04 PANELS"),
                 ("assembly", "05 BOARDS"))
_BLOCK_STAGE = {"dashboard": "screenplay", "references": "wizard",
                "wizard": "wizard", "specs": "specs", "boards": "boards"}


def _production_row(p: dict) -> dict:
    """One production's card/switcher row, computed against the currently
    pointed paths. PRODUCTIONS_PLAN A6/A7: reach per stage, counts, the
    per-production next verb, care state."""
    blockers = insights.blocking()
    real = [b for b in blockers if b.get("kind") != "CARE"]
    ss = insights.stage_summary(blockers)
    pd, bd = ss["production_design"], ss["breakdowns"]
    pn, bo = ss["panels"], ss["boards"]

    ever = {"screenplay": bool(ss["screenplay"]), "wizard": bool(pd["bible_saved"]),
            "specs": bd["locked"] > 0, "boards": pn["approved"] > 0,
            "assembly": bo["assembled"] > 0}
    blocked = {"screenplay" if b.get("kind") == "CITE"
               else _BLOCK_STAGE.get(b.get("action", ""), "specs") for b in real}
    reach = [{"label": label,
              "state": "bad" if key in blocked else "ok" if ever[key] else "never"}
             for key, label in _REACH_STAGES]

    scenes = 0
    if ss["screenplay"]:
        try:
            scenes = sum(g.get("scenes", 0)
                         for g in insights.locations().get("locations", []))
        except Exception:
            pass
    # One board is not "1 BOARDS" (user 2026-08-07). Every count on this
    # line can legitimately be 1 — a production with one board, one panel,
    # one reference — so each carries its own plural.
    def _n(count: int, one: str, many: str = "") -> str:
        return f"{count} {one if count == 1 else (many or one + 'S')}"

    counts = (" · ".join([_n(scenes, "SCENE"), _n(pn["approved"], "PANEL"),
                          _n(bo["assembled"], "BOARD"),
                          _n(len(store.list_references()), "REF")])
              if ss["screenplay"] else "NO SCREENPLAY YET")

    # A6 — every card states its own next verb; ALL STAGES CLEAR has none.
    if not ss["screenplay"]:
        nxt = {"kicker": "DO THIS NEXT", "text": "Upload a screenplay to start the read"}
    elif not pd["bible_saved"]:
        nxt = {"kicker": "DO THIS NEXT",
               "text": "Answer the read's open questions and draft the bible"}
    elif real:
        nxt = {"kicker": "DO THIS NEXT", "text": real[0]["text"]}
    elif bd["locked"] + bd["drafts"] == 0:
        nxt = {"kicker": "DO THIS NEXT", "text": "Pick a location and create its breakdown"}
    else:
        # C1 (ratified 2026-08-01): never say "Wrapped" — the app does not
        # know principal photography finished. State only what it knows.
        last = ""
        try:
            lines = activity._log_path().read_text(encoding="utf-8").splitlines()
            if lines:
                import datetime as _dt
                d = _dt.date.fromisoformat(
                    str(json.loads(lines[-1]).get("ts", ""))[:10])
                last = f"{d.day} {d.strftime('%b').upper()}"
        except Exception:
            pass
        nxt = {"kicker": "ALL STAGES CLEAR", "clear": True,
               "text": f"NOTHING WAITING · LAST ACTIVITY {last}" if last
                       else "NOTHING WAITING"}

    # The switcher's one-line state preview (M4): where the production
    # stands, so switching is an informed move.
    holds = sum(1 for b in real if b.get("kind") == "HOLD")
    if nxt["kicker"] == "ALL STAGES CLEAR" and bo["assembled"]:
        preview = f"CLEAR · {bo['assembled']} BOARD{'S' if bo['assembled'] != 1 else ''}"
    else:
        keys = [k for k, _ in _REACH_STAGES]
        stage_no = next((i + 1 for i, r in enumerate(reach) if r["state"] == "bad"),
                        next((i + 1 for i, r in enumerate(reach) if r["state"] == "never"),
                             len(keys)))
        detail = ("NO SCREENPLAY" if not ss["screenplay"]
                  else f"{holds} HOLD{'S' if holds != 1 else ''}" if holds
                  else f"{len(real)} BLOCKED" if real
                  else f"{bd['drafts']} DRAFT{'S' if bd['drafts'] != 1 else ''}" if bd["drafts"]
                  else f"{bd['locked']} LOCKED" if bd["locked"] else "")
        preview = f"STAGE {stage_no:02d}" + (f" · {detail}" if detail else "")

    days = backup.days_since_backup(p["slug"])
    return {**p, "reach": reach, "counts": counts, "next": nxt,
            "preview": preview,
            "backup_chip": f"BACKUP {days}D" if days is not None and days >= 30 else "",
            "last_backup_at": backup.last_backup_at(p["slug"]),
            "days_since_backup": days}


@app.get("/api/projects/summary")
def api_projects_summary() -> dict:
    """One row per production for the library cards and the switcher.
    Each row is read under its own pin, so nothing else in the app sees
    the sweep. It used to point the shared paths at each production in
    turn, and a render or world build running at that moment followed it
    into the wrong one (2026-12-27)."""
    rows = []
    for p in paths.list_projects():
        with paths.pinned(p["slug"]):
            try:
                rows.append(_production_row(p))
            except Exception as e:  # one broken production never hides the shelf
                rows.append({**p, "reach": [], "counts": "", "error": str(e)[:200],
                             "next": {"kicker": "DO THIS NEXT",
                                      "text": f"This production failed to read: {str(e)[:120]}"}})
    return {"active": paths.ACTIVE_PROJECT, "projects": rows}


@app.post("/api/projects/duplicate")
def api_duplicate_project(body: dict) -> dict:
    """Copy a production — everything a backup would carry, never keys.
    The copy is its own production with a fresh created_at and no backup
    history; the source is untouched."""
    import shutil
    slug = str(body.get("slug", ""))
    if slug:
        paths.safe_id(slug)
    src = paths._project_base(slug)
    if not src.exists() or (slug and not (paths.PROJECTS_DIR / slug).is_dir()):
        raise HTTPException(404, f"unknown production: {slug}")
    name = f"{paths._project_name(src, slug or 'Untitled Production')} copy"
    slug_base = "".join(c if c.isalnum() or c in "._-" else "-"
                        for c in name.lower()).strip("-_.") or "copy"
    new_slug, n = slug_base, 2
    while (paths.PROJECTS_DIR / new_slug).exists():
        new_slug = f"{slug_base}-{n}"
        n += 1
    dest = paths.PROJECTS_DIR / new_slug
    dest.mkdir(parents=True)
    for top in backup.BACKUP_DIRS:
        d = src / top
        if d.exists():
            shutil.copytree(d, dest / top,
                            ignore=shutil.ignore_patterns("settings.json"))
    meta = {"name": name, "created_at": store.utcnow(),
            "duplicated_from": slug or "(root)"}
    store._atomic_write_json(dest / "project.json", meta)
    return {"slug": new_slug, "name": name, "active": paths.ACTIVE_PROJECT,
            "projects": paths.list_projects()}


@app.post("/api/projects/delete")
def api_delete_project(body: dict) -> dict:
    """Delete a production — its screenplay, library and every board. The
    open production can never be deleted (gate stated in the UI), and the
    caller must send the production's exact name as confirmation."""
    import shutil
    slug = str(body.get("slug", ""))
    confirm = str(body.get("confirm_name", "")).strip()
    if slug:
        paths.safe_id(slug)
    base = paths._project_base(slug)
    if not base.exists() or (slug and not (paths.PROJECTS_DIR / slug).is_dir()):
        raise HTTPException(404, f"unknown production: {slug}")
    if slug == paths.ACTIVE_PROJECT:
        raise HTTPException(409, "the open production cannot be deleted — "
                                 "open another production first")
    name = paths._project_name(base, slug or "Untitled Production")
    if confirm != name:
        raise HTTPException(422, f'type the production name exactly to '
                                 f'confirm deletion: "{name}"')
    if slug:
        shutil.rmtree(base)
    else:  # the legacy root layout: remove its content dirs, never HOME
        for top in backup.BACKUP_DIRS:
            if (paths.HOME / top).exists():
                shutil.rmtree(paths.HOME / top)
        (paths.HOME / "project.json").unlink(missing_ok=True)
    return {"active": paths.ACTIVE_PROJECT, "projects": paths.list_projects()}


def _redact_secrets(o):
    """Credentials must never land in the flight recorder — any string
    field whose name smells like a secret is masked before logging."""
    if isinstance(o, dict):
        return {k: ("…REDACTED" if isinstance(v, str) and any(
            t in k.lower() for t in ("key", "secret", "token", "password"))
            else _redact_secrets(v)) for k, v in o.items()}
    if isinstance(o, list):
        return [_redact_secrets(x) for x in o]
    return o


@app.middleware("http")
async def activity_middleware(request: Request, call_next):
    """Flight recorder: every mutating /api call, with body, outcome,
    duration, and — on failure — the error detail."""
    if request.method not in ("POST", "PUT", "DELETE") or not request.url.path.startswith("/api/"):
        return await call_next(request)
    if request.url.path == "/api/panel-camera":     # a question, not an act
        return await call_next(request)

    import time as _time
    ctype = request.headers.get("content-type", "")
    body_summary = None
    if "multipart" in ctype:
        body_summary = {"upload_bytes": int(request.headers.get("content-length", 0))}
        if request.query_params:
            body_summary.update(dict(request.query_params))
        req = request
    else:
        raw = await request.body()

        async def receive():
            return {"type": "http.request", "body": raw, "more_body": False}
        req = Request(request.scope, receive)
        if raw:
            try:
                body_summary = _redact_secrets(json.loads(raw))
            except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
                # UnicodeDecodeError is NOT a JSONDecodeError, and a body
                # that is not valid UTF-8 used to 500 here — in the FLIGHT
                # RECORDER, before any route saw the request, so the client
                # got "Internal Server Error" for what is a 422 (found
                # 2026-08-24 when a Windows shell sent a cp1252 em-dash).
                # The recorder must never be the thing that fails.
                body_summary = {"raw_bytes": len(raw)}

    # Endpoints that parse multipart forms can surface their fields here via
    # request.state.activity (e.g. the repair instruction) — the middleware
    # can't read a multipart body without consuming the upload stream.
    def enrich(summary):
        extra = request.scope.get("state", {}).get("activity")
        return {**(summary or {}), **extra} if extra else summary

    t0 = _time.perf_counter()
    try:
        response = await call_next(req)
    except Exception as e:
        activity.log({"method": request.method, "path": request.url.path,
                      "body": enrich(body_summary), "status": 500, "error": str(e)[:500],
                      "ms": round((_time.perf_counter() - t0) * 1000)})
        raise
    ms = round((_time.perf_counter() - t0) * 1000)

    detail = None
    if response.status_code >= 400:
        chunks = [section async for section in response.body_iterator]
        rawresp = b"".join(chunks)
        detail = rawresp.decode(errors="replace")[:600]
        response = Response(content=rawresp, status_code=response.status_code,
                            headers=dict(response.headers),
                            media_type=response.media_type)
    activity.log({"method": request.method, "path": request.url.path,
                  "body": enrich(body_summary), "status": response.status_code,
                  **({"error": detail} if detail else {}), "ms": ms})
    return response


@app.on_event("startup")
def _wrap_credentials_at_rest() -> None:
    """Any plaintext key left by an earlier version gets wrapped, once, at
    boot (2026-08-23 audit). Migrations run — they are never offered as a
    button, because a security fix nobody presses is not a fix.

    Silent when there is nothing to do, and a no-op where no wrap is
    available; `GET /api/settings` states which of the two it is rather
    than implying protection the platform cannot give."""
    try:
        r = generate.rewrap_settings_at_rest()
    except Exception as e:  # never block boot over storage hygiene
        print(f"[secrets] rewrap skipped: {e}")
        return
    if r["rewrapped"]:
        print(f"[secrets] wrapped {r['rewrapped']} credential(s) at rest "
              f"({r['scheme']})")


@app.on_event("startup")
def _collapse_legacy_revisions() -> None:
    """Revisions are retired (2026-08-16) — collapse any chain still on
    disk before the first request sees it.

    Synchronous and ahead of the variant warm: a request that arrived
    mid-migration could read a half-folded unit, and this is file moves on
    a handful of documents, not a render. The user asked for a migration,
    not a button: "we dont need UI to do this type of consolodation."
    """
    from . import revisions
    try:
        done = revisions.migrate_all_projects()
    except Exception:  # noqa: BLE001 — a boot that dies here serves nothing
        return
    for r in done:
        print(f"[migrate] {r['base']}: collapsed {', '.join(r['collapsed'])} "
              f"({r['files_moved']} take file(s) folded)", flush=True)
    # A SKIPPED chain used to reach a log nothing read, so a boot with three
    # collapses and one skip printed three lines and looked clean
    # (adversarial review F23). A chain that did not collapse is the one
    # case where deleting the revision machinery would change which takes a
    # board uses, so it is stated here and raised in insights.blocking().
    for r in revisions.skipped_migrations():
        print(f"[migrate] SKIPPED {r['base']}: {r['reason']} "
              "— the chain stays split; nothing was moved", flush=True)
    _fold_touchstones_everywhere()


@app.on_event("startup")
def _resync_bible_anchors() -> None:
    """Every production, once, at boot: bring each bible back onto its
    look anchors.

    The bug that made this necessary shipped renders, so the installs that
    have it are the ones already carrying a stale section. A migration
    runs — it does not wait to be asked (user ruling), and it costs a file
    read per production."""
    with paths.SWITCH_LOCK:
        prev = paths.ACTIVE_PROJECT
        try:
            for proj in paths.list_projects():
                paths.set_project(proj["slug"])
                try:
                    done = bible.sync_from_anchors()
                except Exception:  # noqa: BLE001 — one bad bible serves the rest
                    continue
                for r in done:
                    # "Production Painting -> Production Painting" reads as
                    # a no-op; say which kind of drift it actually was.
                    what = (f"{r['stated']} -> {r['chosen']}"
                            if r.get("kind") != "wording"
                            else f"{r['chosen']} re-transcribed from the "
                                 "style document")
                    print(f"[migrate] {proj['slug'] or 'main'}: "
                          f"{r['section']} {what} (bible rev {r['rev']})",
                          flush=True)
                # A drift the repairs cannot settle is not silent: the
                # texture feeds a SYNTHESIS of anchor and screenplay, and
                # only a re-draft can redo that.
                for line in bible.anchor_conflicts():
                    print(f"[migrate] STALE {proj['slug'] or 'main'}: {line} "
                          "— re-draft the Bible", flush=True)
        finally:
            paths.set_project(prev)


@app.on_event("startup")
def _warm_display_variants() -> None:
    """Pre-build the back-catalogue's display variants in the background at boot,
    so a cold board never triggers a storm of synchronous 4K resizes on first
    view (user 2026-08-09 — dozens at once saturated a tenant). Non-blocking,
    capped in imaging, best-effort; the lazy path stays as the backstop."""
    import threading

    def _run():
        try:
            generate.warm_all_candidates()
            store.warm_all_references()
        except Exception:
            pass
    threading.Thread(target=_run, name="variant-warm", daemon=True).start()


def _err(exc: Exception) -> HTTPException:
    codes = {KeyError: 404, FileExistsError: 409, PermissionError: 423, ValueError: 422,
             store.StaleSheet: 409}
    return HTTPException(status_code=codes.get(type(exc), 500), detail=str(exc))


# ------------------------------------------------------------------ dashboard

@app.get("/api/state")
def api_state() -> dict:
    app_state = store.load_app_state()
    refs = store.list_references()
    specs = store.list_specs()
    project_state = {}
    if paths.PROJECT_STATE.exists():
        project_state = json.loads(paths.PROJECT_STATE.read_text(encoding="utf-8"))

    missing = []
    if not app_state.get("screenplay"):
        missing.append("Screenplay not uploaded")
    if not any(r["role"] == "BOARD_LAYOUT_STYLE" and r["status"] == "APPROVED"
               for r in refs):
        missing.append("Master Board #001 (BOARD_LAYOUT_STYLE) not approved in reference library")

    blockers = insights.blocking()
    summary = insights.stage_summary(blockers)
    # A gap that belongs to a stage the user has not reached is future
    # work, not something they are failing at (user 2026-10-04: "When
    # onboarding I do not want to be faced with an error at all" — the
    # board layout master, a stage-05 input, was listed as BLOCKING at
    # stage 02). The row stays in the data; Status lists it once its
    # stage arrives.
    frontier = insights.frontier_rank(summary)
    for b in blockers:
        b["ahead"] = insights.stage_rank(b) > frontier
    return {
        # The active production's name — never hardcoded.
        "project": paths._project_name(
            paths._project_base(paths.ACTIVE_PROJECT), "Untitled Production"),
        "screenplay": app_state.get("screenplay"),
        "references": {
            "total": len(refs),
            "approved": sum(1 for r in refs if r["status"] == "APPROVED"),
            "provisional": sum(1 for r in refs if r["status"] == "PROVISIONAL"),
            "rejected": sum(1 for r in refs if r["status"] == "REJECTED"),
        },
        "specs": specs,
        "prohibited_inventions": project_state.get("prohibited_inventions", []),
        "missing_dependencies": missing,
        "blocking": blockers,
        # What this install can actually run (generate.capability). The
        # upload gate reads it, the tour's held step advances on it, and
        # the KEY blocker is built from it — one answer, three readers.
        "capability": generate.capability(),
        "stage_summary": summary,
        "next": insights.next_verb(summary, blockers),
        "suggested_roles": store.SUGGESTED_ROLES,
    }


@app.get("/api/activity")
def api_activity(limit: int = 10) -> list[dict]:
    """The flight recorder, phrased for humans — newest first."""
    return insights.recent_activity(max(1, min(int(limit), 50)))


# ----------------------------------------------------------------- screenplay

@app.get("/api/story-refs")
def api_story_refs() -> dict:
    """The production's References — supporting documents beside the
    screenplay (2026-10-17) — and how much of each is new to a read."""
    from . import story_refs
    return story_refs.status()


@app.post("/api/story-refs")
async def api_story_refs_add(files: list[UploadFile] = File(...)) -> dict:
    """Upload any number at once. Spends nothing: the next read uses them."""
    from . import story_refs
    added, refused = [], []
    for f in files:
        try:
            added.append(story_refs.add(f.filename or "reference", await f.read()))
        except story_refs.RefError as e:
            refused.append(str(e))
    return {**story_refs.status(), "added": added, "refused": refused}


@app.delete("/api/story-refs/{rid}")
def api_story_refs_remove(rid: str) -> dict:
    from . import story_refs
    try:
        story_refs.remove(rid)
    except KeyError:
        raise HTTPException(404, f"no reference {rid}")
    return story_refs.status()


@app.post("/api/screenplay")
async def api_upload_screenplay(file: UploadFile = File(...)) -> dict:
    # User ruling 2026-08-18: the screenplay is locked until an AI model is
    # connected. The read is the first thing the app does with the draft
    # and it cannot happen without an engine, so accepting the file would
    # be taking work the studio cannot start. 423 is the app's gate status
    # (the same one the production-design gate uses), and the UI states
    # this as state before anyone reaches it.
    #
    # THE authority of the three: the Status lead and the screenplay
    # form's file input mirror this refusal so it reads as state, but this
    # is the one that enforces it.
    #
    # NOT YET AMENDED. On 2026-09-01 the user ruled that stage 01 no
    # longer waits for a credential — uploading spends nothing, the READ
    # spends. That unlocked the TAB. Finishing it means accepting a draft
    # that then sits un-read, which is a product decision nobody has made,
    # so this still refuses. Raise it rather than quietly relaxing it.
    # CLAUDE.md → "The dev key-guard" carries the full map.
    if not generate.capability()["any_credential"]:
        raise HTTPException(423, "Connect an AI model first — Settings → AI "
                                 "& engines. The screenplay is read the "
                                 "moment it lands, and that read needs an "
                                 "engine.")
    content = await file.read()
    if not content:
        raise HTTPException(422, "empty file")
    try:
        record = await run_in_threadpool(
            store.set_screenplay, file.filename or "screenplay.pdf", content)
    except ValueError as e:
        raise _err(e)
    # Re-search every quoted evidence citation in the new draft. Report-only:
    # specs are never auto-mutated — broken citations surface as blockers.
    if store.list_specs():
        try:
            report = await run_in_threadpool(insights.citation_check)
            record["citation_check"] = {
                "quotes_checked": report.get("quotes_checked", 0),
                "missing": len(report.get("missing", [])),
            }
        except Exception:
            pass  # the upload must never fail because the audit hiccuped
    return record


@app.get("/api/screenplay/locations")
def api_screenplay_locations() -> dict:
    """Deterministic slugline coverage map — see insights.locations()."""
    return insights.locations()


@app.get("/api/worlds")
def api_worlds() -> list[dict]:
    """Which design language and environments are one world."""
    return worlds.listing()


@app.get("/api/design")
def api_design() -> dict:
    """Everything the Production Design page shows, and what is left."""
    return design.page()


def _design(fn, *args):
    try:
        return fn(*args)
    except (KeyError, FileExistsError) as e:
        raise _err(e)
    except generate.OutOfCredits as e:
        raise HTTPException(402, str(e))
    except (ValueError, autofill.AutofillError, generate.GenerationError,
            language_previews.PreviewError) as e:
        raise HTTPException(422, str(e))


# Before `{wid}`, so `link` is never taken for a world.
@app.put("/api/worlds/link")
def api_link_world(body: dict) -> list[dict]:
    try:
        return worlds.link(str(body.get("environment") or ""), str(body.get("world") or ""))
    except KeyError as e:
        raise _err(e)


@app.post("/api/worlds")
def api_add_world(body: dict) -> dict:
    return _design(design.add_world, body.get("name"), body.get("description"))


@app.put("/api/worlds/{wid}")
def api_save_world(wid: str, body: dict) -> dict:
    return _design(design.save_world, wid, body)


@app.delete("/api/worlds/{wid}")
def api_delete_world(wid: str) -> dict:
    return _design(design.delete_world, wid)


@app.post("/api/worlds/{wid}/picture")
def api_world_picture(wid: str, body: dict = Body(default={})) -> dict:
    """`{key}` makes a picture it has the main one, and spends nothing.
    Without a key it renders one."""
    key = str((body or {}).get("key") or "")
    if key:
        return _design(lambda: worlds.set_picture(wid, key) or {"ok": True})
    return _design(design.render_world, wid, _narrative_provider(body or {}))


@app.post("/api/subjects/{sid}/main")
def api_subject_main_picture(sid: str, body: dict) -> dict:
    return _design(design.main_portrait, sid, str(body.get("ref_id") or ""))


@app.post("/api/subjects/{sid}/pictures/{ref_id}")
def api_subject_picture(sid: str, ref_id: str, body: dict) -> dict:
    """`{do}` is out or back. Nothing is deleted."""
    do = {"out": design.take_out, "back": design.put_back}.get(str(body.get("do")))
    if do is None:
        raise HTTPException(422, "do must be out or back")
    return _design(do, sid, ref_id)


@app.get("/api/subjects/{sid}/renders")
def api_subject_renders(sid: str) -> dict:
    return _design(design.renders_of, sid)


@app.post("/api/subjects/{sid}/renders")
def api_subject_from_render(sid: str, body: dict) -> dict:
    """A take, or the part of it in `rect`, becomes one of their pictures."""
    return _design(design.picture_from_take, sid, str(body.get("spec_id") or ""),
                   str(body.get("candidate_id") or ""), body.get("rect"))


@app.get("/api/locations")
def api_locations() -> dict:
    """Every place in the script, with what Production Design says about it
    and the breakdowns set there."""
    return locations.listing()


def _location(fn):
    """Run one change to a location; every refusal has one shape."""
    try:
        return fn()
    except locations.Changed as e:
        raise HTTPException(409, str(e))
    except locations.Ask as e:
        raise HTTPException(409, {"ask": str(e)})
    except generate.GenerationError as e:
        raise HTTPException(422, str(e))
    except (KeyError, ValueError) as e:
        raise _err(e)


@app.put("/api/locations/{lid}")
def api_save_location(lid: str, body: dict, base: int | None = None) -> dict:
    return _location(lambda: locations.save(lid, body, base))


@app.post("/api/locations/{lid}/names")
def api_location_names(lid: str, body: dict) -> dict:
    if body.get("remove"):
        return _location(lambda: locations.remove_name(lid, str(body["remove"])))
    return _location(lambda: locations.add_name(
        lid, str(body.get("add") or ""), bool(body.get("confirm"))))


@app.post("/api/locations/{lid}/draft")
async def api_draft_location(lid: str, body: dict = Body(default={})) -> dict:
    """One narrative call, over the scenes set there and nothing else."""
    try:
        return await run_in_threadpool(locations.draft, lid, _narrative_provider(body))
    except (KeyError, ValueError) as e:
        raise _err(e)
    except (autofill.AutofillError, generate.GenerationError) as e:
        raise HTTPException(422, str(e))
    except Exception as e:
        raise HTTPException(502, f"The AI service did not answer: {e}")


@app.post("/api/locations/{lid}/picture", status_code=202)
def api_render_location(lid: str) -> dict:
    """Spends one image. Answers at once; the page asks how it is going."""
    return _location(lambda: locations.render_picture(lid))


@app.post("/api/locations/{lid}/upload")
async def api_upload_location(lid: str, file: UploadFile = File(...)) -> dict:
    content = await file.read()
    if not content:
        raise HTTPException(422, "empty file")
    return _location(lambda: locations.upload(lid, file.filename or "", content))


@app.post("/api/locations/{lid}/pictures/{ref_id}")
def api_location_picture(lid: str, ref_id: str, body: dict) -> dict:
    return _location(lambda: locations.picture(lid, ref_id, str(body.get("do") or "")))


@app.get("/api/specs/{spec_id}/locations")
def api_spec_locations(spec_id: str) -> dict:
    return _location(lambda: {"locations": locations.of_spec(spec_id),
                              "panels": locations.on_panels(spec_id)})


@app.put("/api/specs/{spec_id}/locations")
def api_set_spec_locations(spec_id: str, body: dict) -> dict:
    def go():
        locations.set_here(spec_id, str(body.get("location") or ""), body)
        return {"locations": locations.of_spec(spec_id),
                "panels": locations.on_panels(spec_id)}
    return _location(go)


@app.get("/api/screenplay/scenes")
def api_screenplay_scenes() -> dict:
    """The whole script by page and scene, with the breakdown that covers
    each one. See scenes.script()."""
    return scenes.script()


@app.get("/api/screenplay/file")
def api_screenplay_file():
    """The original uploaded file, served inline for the user to read.
    The pipeline never consumes this — models get the extracted text."""
    rec = store.load_app_state().get("screenplay")
    if not rec:
        raise HTTPException(404, "no screenplay uploaded")
    p = paths.SCREENPLAY_DIR / rec["file"]
    if not p.exists():
        raise HTTPException(404, f"screenplay file missing on disk: {rec['file']}")
    return FileResponse(p, filename=rec["file"],
                        content_disposition_type="inline")


@app.get("/api/screenplay/digest")
def api_screenplay_digest() -> dict:
    """Scene-by-scene parse for the reading surface. Deterministic and
    local — the model's read is a single opaque call, so this is what
    honest per-scene progress is made of."""
    return insights.screenplay_digest()


@app.get("/api/screenplay/keywords")
def api_screenplay_keywords(name: str = "") -> dict:
    """Trigger words for a design language, derived deterministically from
    the screenplay — see insights.derive_keywords()."""
    if not name.strip():
        raise HTTPException(422, "name is required")
    return insights.derive_keywords(name.strip())


@app.get("/api/screenplay/citation-report")
def api_citation_report() -> dict:
    return insights.load_citation_report() or {"available": False,
                                               "missing": []}


# ----------------------------------------------------------------- references

@app.get("/api/references")
def api_list_references() -> list[dict]:
    refs = store.list_references()
    usage = insights.reference_usage()
    keys = design.key_images(refs)
    for r in refs:
        r["key"] = r["id"] in keys
        r["used_in"] = usage.get(r["id"], 0)
        # Which design language this anchor belongs to, decided HERE and
        # not again in the client. Two places carry it — a titled role
        # (`WORLD_TEXTURE — SALT PANS`) and a swatch's notes — and a
        # second implementation of that rule in JS would be a twin free
        # to drift from the one the renders actually use.
        r["language"] = store.reference_language(r)
    return refs


@app.post("/api/references")
async def api_add_reference(
    file: UploadFile = File(...),
    role: str = Form(...),
    controls: str = Form(""),
    does_not_control: str = Form(""),
    notes: str = Form(""),
) -> dict:
    content = await file.read()
    if not content:
        raise HTTPException(422, "empty file")
    split = lambda s: [x.strip() for x in s.split(",") if x.strip()]
    try:
        return store.add_reference(file.filename or "reference.png", content,
                                   role, split(controls), split(does_not_control), notes)
    except ValueError as e:
        raise _err(e)


@app.post("/api/references/swatch")
async def api_add_swatch(body: dict) -> dict:
    """NON-CANON (2026-08-05, D8-ratified): a swatch reference — pure
    solid color (or a value-key pair, two halves), rendered locally at
    zero cost. No text in the pixels; name/hex/citation ride the notes."""
    from . import wizard

    hexv = wizard._clean_hex(body.get("hex"))
    if not hexv:
        raise HTTPException(422, "hex must look like #8A4B2E")
    pair = wizard._clean_hex(body.get("pair_hex")) or None
    name = str(body.get("name") or f"SWATCH {hexv}").strip()[:48].upper()
    # A label, not a paragraph — same rule the proposals follow.
    cite = wizard.short_cite(body.get("cite"))
    notes = " · ".join(x for x in
                       [name, hexv + (f" / {pair}" if pair else ""), cite] if x)
    try:
        ref = store.add_reference(f"{name.lower().replace(' ', '-')}.png",
                                  wizard.render_swatch_png(hexv, pair),
                                  "COLOR_PALETTE", [], [], notes,
                                  source="swatch-manual")
    except ValueError as e:
        raise _err(e)
    if body.get("approve"):
        ref = store.set_reference_status(ref["id"], "APPROVED")
    return ref


@app.post("/api/references/{ref_id}/swatch")
async def api_recolor_swatch(ref_id: str, body: dict) -> dict:
    """Repaint an existing swatch in place (user 2026-08-06). The reference
    keeps its id, name and review state — only its pixels change."""
    from . import wizard

    try:
        return await run_in_threadpool(
            wizard.recolor_swatch, ref_id, body.get("hex"),
            body.get("pair_hex"), body.get("name"))
    except KeyError:
        raise HTTPException(404, f"unknown reference: {ref_id}")
    except autofill.AutofillError as e:
        raise HTTPException(422, str(e))
    except ValueError as e:
        raise _err(e)


@app.post("/api/references/{ref_id}/hero")
async def api_set_swatch_hero(ref_id: str) -> dict:
    """Name this swatch the hero of its design language — the colour
    splashed through that faction's sets. Single-valued: setting it clears
    the previous hero in the same language (PALETTE_GROUPS_PLAN §4)."""
    from . import wizard

    try:
        return await run_in_threadpool(wizard.set_hero, ref_id)
    except KeyError:
        raise HTTPException(404, f"unknown reference: {ref_id}")
    except autofill.AutofillError as e:
        raise HTTPException(400, str(e))


@app.post("/api/wizard/swatches")
async def api_wizard_swatches(body: dict) -> dict:
    """Bible-cited palette proposals (NON-CANON widget) — proposals only;
    each approval lands through /api/references/swatch."""
    langs = [str(x).strip() for x in (body.get("languages") or []) if str(x).strip()]
    try:
        return await run_in_threadpool(
            wizard.generate_swatches, _narrative_provider(body),
            langs or None, str(body.get("note") or ""), bool(body.get("deep")))
    except autofill.AutofillError as e:
        raise HTTPException(409, str(e))


@app.patch("/api/references/{ref_id}")
async def api_update_reference(ref_id: str, fields: dict) -> dict:
    try:
        return store.update_reference(ref_id, fields)
    except (KeyError, PermissionError) as e:
        raise _err(e)


@app.post("/api/references/{ref_id}/rescope")
async def api_rescope_reference(ref_id: str, body: dict) -> dict:
    """Change what a reference GOVERNS without touching its approval.

    The generic PATCH deliberately refuses this on an approved reference —
    a jurisdiction change is not a field edit. This is the stated act, and
    it is journaled."""
    try:
        return store.rescope_reference(
            ref_id, str(body.get("role", "")),
            body.get("controls"), body.get("does_not_control"))
    except ValueError as e:
        raise HTTPException(422, str(e))
    except KeyError as e:
        raise _err(e)


@app.post("/api/references/{ref_id}/status")
async def api_reference_status(ref_id: str, body: dict) -> dict:
    try:
        return store.set_reference_status(ref_id, body.get("status", ""),
                                          body.get("reason", ""))
    except (KeyError, ValueError) as e:
        raise _err(e)


@app.delete("/api/references/{ref_id}")
def api_delete_reference(ref_id: str) -> dict:
    try:
        return store.delete_reference(ref_id)
    except KeyError as e:
        raise _err(e)


@app.get("/api/references/{ref_id}/image")
def api_reference_image(ref_id: str, size: str = "full", thumb: bool = False):
    p = store.reference_image_path(ref_id, size=size, thumb=thumb)
    if p is None:
        raise HTTPException(404, f"no image for {ref_id}")
    return FileResponse(p)


# ---------------------------------------------------------------------- specs

@app.get("/api/specs")
def api_list_specs() -> list[dict]:
    from . import revisions
    return [{**s, "base_id": revisions.base_of(s["specification_id"]),
             "approved": store.approved_outputs(s["specification_id"])}
            for s in store.list_specs()]


def _require_production_design() -> None:
    """Breakdowns draw their rendering language, environments and subjects
    from the Art Direction Bible — without it a sheet has nothing to draw
    from. 423: the resource is locked by an unmet upstream condition (the
    UI states this gate before it is ever hit)."""
    if not bible.load_text().strip():
        raise HTTPException(423, "production design incomplete — save the "
                                 "Art Direction Bible before drafting "
                                 "breakdowns")


@app.post("/api/specs")
async def api_new_spec(body: dict) -> dict:
    _require_production_design()
    try:
        return store.new_spec(body["specification_id"].strip(),
                              body.get("subject", "").strip(),
                              body.get("mode", "CANON_EXTRACTION"),
                              body.get("board_type", "LOCATION"))
    except (KeyError, ValueError, FileExistsError) as e:
        raise _err(e)


@app.get("/api/specs/{spec_id}")
def api_get_spec(spec_id: str) -> dict:
    spec = store.get_spec(spec_id)
    if spec is None:
        raise HTTPException(404, f"unknown specification: {spec_id}")
    return {"spec": spec, "locked": store.spec_locked(spec_id),
            "lock_hash": store.spec_lock_hash(spec_id),
            "version": store.spec_version(spec),
            # What refuses an unlock, and what refuses an approval.
            "approved": store.approved_outputs(spec_id),
            "blocked": lock_reasons(spec),
            # What one approval settles for the whole sheet: the editor sends
            # these back exactly as it got them.
            "board_level_fields": list(store.BOARD_LEVEL_FIELDS),
            "used_panel_ids": sorted(store.panel_ids_with_takes(spec_id)),
            "bible_catalog": bible.sections_catalog(),
            "bible_inferred": scene_images.inferred(spec),
            "cameras": {p["id"]: camera_recipes.describe(p)
                        for p in spec.get("panels") or [] if p.get("id")},
            "library": scenes.library_for(spec)}


@app.post("/api/panel-camera")
def api_panel_camera(panel: dict) -> dict:
    """The camera a panel would render with, before it is saved. Free."""
    return camera_recipes.describe(panel)


@app.put("/api/specs/{spec_id}")
def api_save_spec(spec_id: str, spec: dict, response: Response,
                  base: str = "") -> dict:
    """`?base=` is the version the editor opened; a sheet that has moved on
    since answers 409. X-Sheet-Version is the version to send next time."""
    try:
        saved = store.save_spec(spec_id, spec, base)
    except (KeyError, ValueError, PermissionError, store.StaleSheet) as e:
        raise _err(e)
    response.headers["X-Sheet-Version"] = store.spec_version(saved)
    return saved


@app.post("/api/specs/{spec_id}/validate")
def api_validate_spec(spec_id: str) -> dict:
    spec = store.get_spec(spec_id)
    if spec is None:
        raise HTTPException(404, f"unknown specification: {spec_id}")
    return check_spec(spec)


@app.post("/api/specs/{spec_id}/approve")
def api_approve_spec(spec_id: str) -> dict:
    try:
        return store.approve_spec(spec_id, full_validate)
    except (KeyError, ValueError, PermissionError) as e:
        raise _err(e)


@app.post("/api/specs/{spec_id}/revision-scope")
def api_upgrade_revision_panel(spec_id: str, body: dict) -> dict:
    """'Add to revision' — a carried panel joins the
    revision, locked or not. One-way, journaled."""
    try:
        return store.upgrade_revision_panel(spec_id,
                                            str(body.get("panel_id", "")))
    except KeyError as e:
        raise _err(e)
    except ValueError as e:
        raise HTTPException(422, str(e))


@app.put("/api/specs/{spec_id}/board-keeps/{panel_id}")
def api_set_board_keep(spec_id: str, panel_id: str, body: dict) -> dict:
    """The KEEP act: seat a below-floor approved take on the unit's board
    anyway — explicit and journaled; the slot stops asking."""
    from . import revisions
    try:
        return revisions.set_keep(revisions.base_of(spec_id), panel_id,
                                  str(body.get("candidate_id", "")))
    except KeyError as e:
        raise _err(e)
    except ValueError as e:
        raise HTTPException(422, str(e))


@app.delete("/api/specs/{spec_id}/board-keeps/{panel_id}")
def api_clear_board_keep(spec_id: str, panel_id: str) -> dict:
    from . import revisions
    try:
        return revisions.clear_keep(revisions.base_of(spec_id), panel_id)
    except KeyError as e:
        raise _err(e)


@app.get("/api/specs/{spec_id}/revisions")
def api_list_revisions(spec_id: str) -> dict:
    """The unit's revision family — feeds the boards-stage base picker
    and the FROM R(n) provenance chips."""
    from . import revisions
    base, structure = revisions.resolve_board_id(spec_id)
    out = []
    for rid in revisions.revisions_of(base):
        s = store.get_spec(rid) or {}
        out.append({"specification_id": rid,
                    "revision": revisions.revision_of(rid),
                    "status": s.get("status", ""),
                    "locked": store.spec_locked(rid),
                    "revision_scope": s.get("revision_scope")})
    return {"base": base, "structure_spec_id": structure, "revisions": out}


@app.get("/api/specs/{spec_id}/consolidation")
def api_consolidation_plan(spec_id: str) -> dict:
    """What collapsing this unit into one breakdown would do — read before
    the act, so the consequence is state rather than an after-the-fact
    report."""
    from . import revisions
    return revisions.consolidation_plan(spec_id)


@app.post("/api/specs/{spec_id}/consolidate")
def api_consolidate(spec_id: str) -> dict:
    """Collapse a revision chain into one breakdown (user ruling
    2026-08-16). Revisions are retired; this is the migration off them."""
    from . import revisions
    try:
        return revisions.consolidate(spec_id)
    except KeyError as e:
        raise _err(e)
    except (ValueError, FileExistsError) as e:
        raise HTTPException(422, str(e))


@app.post("/api/specs/{spec_id}/unlock")
def api_unlock_spec(spec_id: str) -> dict:
    try:
        return store.unlock_spec(spec_id)
    except (KeyError, ValueError, PermissionError) as e:
        raise _err(e)


@app.delete("/api/specs/{spec_id}")
def api_delete_spec(spec_id: str) -> dict:
    try:
        return store.delete_spec(spec_id)
    except (KeyError, PermissionError) as e:
        raise _err(e)


@app.post("/api/specs/{spec_id}/scene-image", status_code=202)
def api_make_scene_image(spec_id: str) -> dict:
    """Spends one image. Answers at once; the page asks how it is going."""
    try:
        return scene_images.start(spec_id)
    except KeyError as e:
        raise _err(e)
    except generate.GenerationError as e:
        raise HTTPException(422, str(e))


@app.get("/api/specs/{spec_id}/scene-image")
def api_scene_image(spec_id: str) -> dict:
    try:
        return scene_images.status(spec_id)
    except KeyError as e:
        raise _err(e)


@app.get("/api/specs/{spec_id}/scene-image/file")
def api_scene_image_file(spec_id: str, size: str = "full") -> FileResponse:
    try:
        return FileResponse(scene_images.file(spec_id, size))
    except KeyError as e:
        raise _err(e)


@app.post("/api/specs/{spec_id}/scene-image/take/{cand_id}")
def api_choose_scene_image(spec_id: str, cand_id: str) -> dict:
    """Show an approved panel as the scene image. Spends nothing."""
    try:
        return scene_images.choose(spec_id, cand_id)
    except (KeyError, ValueError) as e:
        raise _err(e)


# ----------------------------------------------------------------- settings

@app.get("/api/settings")
def api_get_settings() -> dict:
    import os
    generate.refresh_openai_models()
    s = generate.load_settings()
    gkey = s.get("gemini_api_key", "")
    okey = s.get("openai_api_key", "")
    genv = generate.env_key("GEMINI_API_KEY")
    oenv = generate.env_key("OPENAI_API_KEY")
    # Which engines hold a credential is ONE question with one answer
    # (generate.engine_credentials, 2026-08-18) — it used to be computed
    # here, again for the header dots, and a fourth time in the client.
    engines = generate.engine_credentials()
    customs = [{"id": e["id"], "label": e.get("label") or e["id"],
                "model": e["model"], "base_url": e.get("base_url", ""),
                # C9 — stated so the engine card can show it and the
                # prompt preview can say how much room is left. A gate has
                # to be readable BEFORE it is hit, not surfaced as an
                # error after the user acts (product model).
                "prompt_limit": e.get("prompt_limit") or 0,
                "key_hint": f"…{e['api_key'][-4:]}"}
               for e in generate.custom_engines()]
    akey = s.get("anthropic_api_key", "")
    from . import narrative
    provider_meta = generate.all_providers()
    return {"capability": generate.capability(),
            "secrets_at_rest": secrets_at_rest.status(),
            "openai_env_key_hint": f"…{oenv[-4:]}" if oenv else None,
            "anthropic_api_key_set": bool(akey),
            "anthropic_api_key_hint": f"…{akey[-4:]}" if akey else None,
            "gemini_api_key_set": bool(gkey),
            "gemini_api_key_hint": f"…{gkey[-4:]}" if gkey else None,
            "openai_api_key_set": bool(okey),
            "openai_api_key_hint": f"…{okey[-4:]}" if okey else None,
            "model": generate.MODEL,
            "openai_model": generate.OPENAI_MODEL,
            "openai_chat_model": generate._chat_model(),
            "openai_chat_model_default": generate.OPENAI_CHAT_MODEL,
            "providers": {k: v["label"] for k, v in provider_meta.items()},
            "provider_meta": provider_meta,
            "aspects": generate.aspect_catalog(),
            "board_templates": store.BOARD_TEMPLATES,
            "custom_engines": customs,
            "debug_tools": generate.debug_tools_enabled(),
            "default_provider": generate.DEFAULT_PROVIDER,
            # One stoplist, not two (adversarial review F10). The client had
            # its own copy and the server had none; a divergence here is a
            # panel silently matching or missing a reference.
            "name_stopwords": sorted(validation.NAME_STOPWORDS),
            "preferred_provider": generate.preferred_provider(),
            "narrative_provider": (s.get("narrative_provider") or "openai"),
            "anthropic_model": narrative.anthropic_model(),
            "openrouter_narrative_ready": narrative.usable("openrouter"),
            "openrouter_narrative_model": narrative.OPENROUTER_NARRATIVE_MODEL,
            "roles": _role_states(engines),
            "engines": engines}


def _role_states(engines: dict) -> dict:
    """One state per AI role for the header marks (C8): the worst state
    among everything that role needs. ok / warn (degraded, still runs) /
    bad (blocked) / none (not configured)."""
    def key_state(e):
        if not e or not e.get("configured"):
            return "none"
        t = e.get("last_test")
        if t and t.get("ok") is False:
            return "bad"
        if t and t.get("ok"):
            return "ok"
        return "warn"  # configured but never proven by a test

    narrative = key_state(engines.get("openai"))

    image_states = [key_state(engines[k]) for k in engines]
    for row in (connectors.connector_public(cid) for cid in connectors.REGISTRY):
        if row["enabled_count"] == 0 and row["status"] == "NOT_CONNECTED":
            continue
        image_states.append({"SYNCED": "ok", "REJECTED": "bad",
                             "NO_NETWORK": "warn",
                             "NOT_CONNECTED": "bad"}[row["status"]])
    live = [s for s in image_states if s != "none"]
    if not live:
        image = "none"
    elif "ok" in live:
        image = "ok" if "bad" not in live and "warn" not in live else "warn"
    else:
        image = "bad"
    return {"narrative": narrative, "image": image}


@app.post("/api/settings")
async def api_save_settings(body: dict) -> dict:
    for f in ("gemini_api_key", "openai_api_key", "anthropic_api_key"):
        if f in body and generate.malformed_key(str(body[f])):
            raise HTTPException(400, generate.NOT_A_KEY)
    with paths.SWITCH_LOCK:   # two saves at once must not drop a key
        _apply_settings(body)
    return await run_in_threadpool(api_get_settings)


def _apply_settings(body: dict) -> None:
    s = generate.load_settings()
    if "gemini_api_key" in body:
        s["gemini_api_key"] = str(body["gemini_api_key"]).strip()
    if "openai_api_key" in body:
        s["openai_api_key"] = str(body["openai_api_key"]).strip()
    if "anthropic_api_key" in body:
        # F6 backend live: the key now powers the narrative role directly.
        s["anthropic_api_key"] = str(body["anthropic_api_key"]).strip()
    if "narrative_provider" in body:
        p = str(body["narrative_provider"]).strip()
        if p not in {"openai", "gemini", "anthropic", "openrouter"}:
            raise HTTPException(422, f"unknown narrative provider: {p}")
        s["narrative_provider"] = p
    if "debug_mock" in body:
        if not generate.debug_tools_enabled():
            raise HTTPException(404)  # the feature does not exist here
        s["debug_mock"] = bool(body["debug_mock"])
        # Turning the dry-run engine off must never leave it selected.
        if not s["debug_mock"] and s.get("preferred_provider") == "mock":
            s["preferred_provider"] = generate.DEFAULT_PROVIDER
    if "preferred_provider" in body:
        p = str(body["preferred_provider"]).strip()
        if p not in generate.all_providers():
            raise HTTPException(422, f"unknown provider: {p}")
        s["preferred_provider"] = p
    if "openai_chat_model" in body:
        # Role 01's selection — empty string returns to the default.
        s["openai_chat_model"] = str(body["openai_chat_model"]).strip()
    generate.save_settings(s)


# ---------------------------------------------------------------- connectors
# CONNECTORS_PLAN N3/N4: state rows, key save + sync, refresh, disconnect,
# enable/disable, the catalog for browser and picker, OpenRouter PKCE.
# Every failure is a stated row condition, never a bare 500; a failing
# connector never silently reroutes a render.

@app.get("/api/connectors")
def api_connectors_state() -> dict:
    return {"connectors": [connectors.connector_public(cid)
                           for cid in connectors.REGISTRY],
            "stats": connectors.stats()}


@app.post("/api/connectors/{cid}/key")
def api_connector_key(cid: str, body: dict = Body(...)) -> dict:
    if cid not in connectors.REGISTRY:
        raise HTTPException(404)
    key = str(body.get("key", "")).strip()
    if not key:
        raise HTTPException(422, "key required")
    try:
        return connectors.save_key(cid, key)
    except connectors.ConnectorError as e:
        raise HTTPException(422, str(e))


@app.post("/api/connectors/{cid}/refresh")
def api_connector_refresh(cid: str) -> dict:
    if cid not in connectors.REGISTRY:
        raise HTTPException(404)
    try:
        return connectors.sync(cid)
    except connectors.ConnectorError as e:
        raise HTTPException(422, str(e))


@app.post("/api/connectors/{cid}/disconnect")
def api_connector_disconnect(cid: str) -> dict:
    if cid not in connectors.REGISTRY:
        raise HTTPException(404)
    connectors.disconnect(cid)
    return connectors.connector_public(cid)


@app.post("/api/connectors/enable")
def api_connector_enable(body: dict = Body(...)) -> dict:
    mid = str(body.get("id", ""))
    try:
        return connectors.set_enabled(mid, bool(body.get("on")))
    except connectors.ConnectorError:
        # A server-side search hit the cache has never seen: the client
        # sends the record along; adopt it, then enable.
        rec = body.get("record")
        if not (isinstance(rec, dict) and rec.get("id") == mid):
            raise HTTPException(422, f"unknown catalog model: {mid}")
        try:
            connectors.adopt_record(rec)
            return connectors.set_enabled(mid, bool(body.get("on")))
        except connectors.ConnectorError as e:
            raise HTTPException(422, str(e))


@app.get("/api/connectors/catalog")
def api_connectors_catalog(q: str = "", refs: bool = False, fourk: bool = False,
                           priced: bool = False, scope: str = "all") -> dict:
    records = (connectors.enabled_records() if scope == "enabled"
               else connectors.catalog_records())
    hits = connectors.filter_records(records, query=q, refs_only=refs,
                                     fourk_only=fourk, priced_only=priced)
    searched = "enabled models" if scope == "enabled" else "the synced catalogs"
    # The field never returns "no results" while results exist upstream
    # (C7): a miss with a query escalates to fal's server-side search.
    if q and scope == "all" and not hits:
        fal_pub = connectors.connector_public("fal")
        if fal_pub["status"] == "SYNCED":
            key = connectors.load_state().get("fal", {}).get("key", "")
            try:
                server = connectors.fal_search(key, q)
                known = {m["id"] for m in records}
                hits = connectors.filter_records(
                    [m for m in server if m["id"] not in known],
                    refs_only=refs, fourk_only=fourk, priced_only=priced)
                searched = "the synced catalogs and fal's live catalog"
            except Exception:
                searched = "the synced catalogs (fal unreachable — cache only)"
    return {"records": hits, "total": len(records), "searched": searched}


# C6 — the witnessed test frame: one standardised in-house prompt through
# the user's own key; the result becomes the model's preview — our
# witnessed output, never the vendor's marketing sample. Cached to disk,
# served from disk, works air-gapped afterward.
_PREVIEW_PROMPT = (
    "Production still, working film set at dusk: a practical interior "
    "location with visible light rigging, one crew member adjusting a "
    "flag on a C-stand, honest colour, shallow depth of field, no text, "
    "no watermark, no logo.")


@app.post("/api/connectors/preview")
def api_connector_preview(body: dict = Body(...)) -> dict:
    import re as _re
    mid = str(body.get("id", ""))
    rec = next((m for m in connectors.enabled_records() if m["id"] == mid), None)
    if rec is None:
        raise HTTPException(404, "enable the model first")
    connectors.cache_dir().mkdir(parents=True, exist_ok=True)
    name = _re.sub(r"[^A-Za-z0-9._-]", "_", mid) + ".png"
    out = connectors.cache_dir() / name
    try:
        generate._render_connector(mid, _PREVIEW_PROMPT, [], "1K", "3:2", out)
    except generate.GenerationError as e:
        raise HTTPException(422, str(e))
    state = connectors.load_state()
    state.setdefault(rec["connector"], {}).setdefault("previews", {})[mid] = name
    connectors.save_state(state)
    return {"id": mid, "preview": f"/api/connectors/preview-image/{name}"}


@app.get("/api/connectors/preview-image/{name}")
def api_connector_preview_image(name: str):
    p = connectors.cache_dir() / paths.safe_id(name)
    if not p.exists():
        raise HTTPException(404)
    return FileResponse(p, media_type="image/png")


@app.get("/api/connectors/openrouter/auth")
def api_openrouter_auth(request: Request) -> dict:
    # The callback must name the address the BROWSER is on — behind the
    # cloud studio's wildcard router that is X-Forwarded-Host (set by our
    # proxy, which strips any inbound copy), never request.base_url
    # (the internal railway host, where the session cookie doesn't live).
    fwd_host = request.headers.get("x-forwarded-host", "").strip()
    base = f"https://{fwd_host}" if fwd_host else str(request.base_url).rstrip("/")
    return {"url": connectors.pkce_start(base + "/connectors/openrouter/callback")}


@app.get("/connectors/openrouter/callback")
def api_openrouter_callback(code: str = ""):
    try:
        connectors.pkce_finish(code)
    except Exception as e:
        return HTMLResponse(
            "<pre>OpenRouter connect did not complete: "
            f"{str(e)[:300]}\n\nReturn to the app and start again from "
            "Settings → AI &amp; engines.</pre>", status_code=400)
    # F3 — the notice's promise: connecting sets the recommended defaults.
    # gpt-image-2 via OpenRouter becomes the enabled starting engine (the
    # narrative default is already gpt-5.6). A courtesy, never a failure.
    try:
        target = "or:openai/gpt-image-2"
        if any(m["id"] == target for m in connectors.catalog_records()):
            connectors.set_enabled(target, True)
            s = generate.load_settings()
            if not s.get("preferred_provider"):
                s["preferred_provider"] = target
                generate.save_settings(s)
    except Exception:
        pass
    # The app restores the last view (Settings) on load.
    return RedirectResponse("/", status_code=303)


# -------------------------------------------------- page-text edits
# Rewrite any static UI text in place (user request 2026-08-03), applied
# client-side after every render. Exact-text → replacement pairs.
#
# TWO LAYERS, because "an admin's changes reach every studio at the next
# redeploy" and "a studio can try wording without publishing it" are
# different needs (user 2026-08-23):
#
#   SHIPPED  app/content/ui_text.json — part of the repo, so it rides every
#            deploy and lands on every studio and every downloadable copy.
#            This is the published copy of record.
#   LOCAL    <HOME>/text_overrides.json — this install only. A scratchpad:
#            never in backups, wiped by a volume replacement, invisible to
#            anyone else.
#
# The local layer wins where both name the same string, so an editor always
# sees their own edit. `publish` promotes local onto shipped; because a
# tenant's filesystem is not the repo, it writes when the repo is writable
# and otherwise hands back the exact JSON to commit, saying which happened.
# It never pretends a tenant edit reached anyone.

def _text_overrides_path():
    return paths.HOME / "text_overrides.json"


def _shipped_text_path():
    return paths.STATIC.parent / "content" / "ui_text.json"


def _read_overrides(p) -> dict:
    try:
        data = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def _require_debug_tools() -> None:
    if not generate.debug_tools_enabled():
        raise HTTPException(404)


@app.get("/api/debug/text-overrides")
def api_get_text_overrides() -> dict:
    """The merged view the client renders from: shipped, then local on top.

    Open, unlike the write routes. The SHIPPED layer is published product
    copy and every studio must render it whether or not its owner has debug
    tools on — gating this behind the debug flag would mean a customer's
    studio quietly showed the pre-edit wording."""
    shipped = _read_overrides(_shipped_text_path())
    local = _read_overrides(_text_overrides_path())
    return {"overrides": {**shipped, **local},
            "shipped": shipped, "local": local}


@app.put("/api/debug/text-overrides")
async def api_put_text_overrides(body: dict) -> dict:
    _require_debug_tools()
    overrides = body.get("overrides")
    if not isinstance(overrides, dict):
        raise HTTPException(422, "overrides must be an object of text → text")
    clean = {str(k)[:500]: str(v)[:500] for k, v in overrides.items()
             if str(k).strip()}
    store._atomic_write_json(_text_overrides_path(), clean)
    return {"overrides": clean}


@app.delete("/api/debug/text-overrides")
def api_clear_text_overrides() -> dict:
    """Clears the LOCAL layer only. Published copy is removed by publishing
    its removal, not by a studio deleting a file."""
    _require_debug_tools()
    _text_overrides_path().unlink(missing_ok=True)
    shipped = _read_overrides(_shipped_text_path())
    return {"overrides": shipped, "shipped": shipped, "local": {}}


@app.post("/api/debug/text-overrides/publish")
def api_publish_text_overrides() -> dict:
    """Promote this install's local edits into the SHIPPED layer.

    Where the repo is writable — a development install — this writes
    app/content/ui_text.json, and the edits reach every studio and every
    downloadable copy at the next deploy. It still needs a commit: the file
    is source, and nothing here touches git.

    On a cloud tenant the repo is not writable, so it writes nothing and
    returns the exact JSON to commit instead. That refusal is the point —
    an admin editing on a live studio must not be told their words shipped
    when they only landed on one volume."""
    _require_debug_tools()
    local = _read_overrides(_text_overrides_path())
    shipped = _read_overrides(_shipped_text_path())
    merged = {**shipped, **local}
    # An identical replacement is not an override, it is noise that would
    # sit in source forever.
    merged = {k: v for k, v in merged.items() if k != v}
    target = _shipped_text_path()
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        store._atomic_write_json(target, merged)
    except OSError as e:
        return {"published": False, "reason": str(e), "path": str(target),
                "overrides": merged, "count": len(merged),
                "detail": "This install cannot write its own source — commit "
                          "the JSON below to app/content/ui_text.json and "
                          "deploy; that is what reaches every studio."}
    return {"published": True, "path": str(target), "overrides": merged,
            "count": len(merged),
            "detail": f"{len(merged)} override(s) written to source. They "
                      "reach every studio and every downloadable copy at the "
                      "next deploy — commit the file."}


# ------------------------------------------------------------- tutorials
# Authored onboarding (see app/tutorials.py). The READ route is open —
# a customer's studio must be able to run the FTUE. Everything that
# writes CONTENT is owner-only, on the same gate as Debug tools; writing
# STATE is not, because that is the studio recording what it has seen.


@app.get("/api/tutorials")
def api_tutorials() -> dict:
    """What the runtime needs: live content, this install's seen-state,
    and the running version."""
    return tutorials.export_bundle()


@app.post("/api/tutorials/state")
def api_tutorial_state(body: dict) -> dict:
    """The studio records where it got to. Called on start, on every step,
    and on finish or dismiss — so a walkthrough abandoned halfway resumes
    instead of restarting."""
    tid = str(body.get("id", ""))
    try:
        st = tutorials.record(tid, str(body.get("status", "seen")),
                              int(body.get("step", 0) or 0),
                              int(body.get("rev", 1) or 1))
    except KeyError:
        raise HTTPException(404, "no such tutorial")
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    return {"state": st["tutorials"]}


@app.post("/api/tutorials/state/reset")
def api_tutorial_state_reset(body: dict) -> dict:
    """Forget a tutorial so it runs again. Not owner-gated: a user who
    wants to see the walkthrough again is entitled to, and the Tutorials
    tab is only where the act is *offered*."""
    tid = body.get("id")
    try:
        st = tutorials.reset(str(tid) if tid else None)
    except KeyError:
        raise HTTPException(404, "no such tutorial")
    return {"state": st["tutorials"]}


@app.get("/api/tutorials/admin")
def api_tutorials_admin() -> dict:
    """The CMS list: every document including disabled and invalid ones,
    each carrying where it came from, what is wrong with it, and what this
    install has seen. Broken content is a row with errors, never a silent
    absence."""
    _require_debug_tools()
    state = tutorials.load_state()["tutorials"]
    rows = []
    for doc in tutorials.resolved():
        rows.append({**doc, "errors": tutorials.validate(doc),
                     "state": state.get(doc["id"])})
    return {"tutorials": rows, "schema": tutorials.schema(),
            "can_ship": tutorials.can_ship(),
            "target": str(tutorials.target_dir()),
            "version": tutorials.version()}


@app.put("/api/tutorials/admin/{tutorial_id}")
def api_tutorial_save(tutorial_id: str, body: dict) -> dict:
    _require_debug_tools()
    doc = dict(body or {})
    doc["id"] = paths.safe_id(tutorial_id).lower()
    try:
        saved = tutorials.save(doc)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    return {"tutorial": saved, "can_ship": tutorials.can_ship()}


@app.delete("/api/tutorials/admin/{tutorial_id}")
def api_tutorial_delete(tutorial_id: str) -> dict:
    _require_debug_tools()
    try:
        tutorials.delete(tutorial_id)
    except KeyError:
        raise HTTPException(404, "no such tutorial")
    return {"ok": True}


@app.post("/api/settings/engines")
async def api_add_engine(body: dict) -> dict:
    """Add a user-owned image engine. Contract: the endpoint must speak the
    OpenAI Images API (images.generate / images.edit) at base_url."""
    import re as _re
    label = str(body.get("label", "")).strip()
    base_url = str(body.get("base_url", "")).strip()
    model = str(body.get("model", "")).strip()
    api_key = str(body.get("api_key", "")).strip()
    if not (label and base_url and model and api_key):
        raise HTTPException(422, "label, base_url, model, and api_key are all required")
    if not base_url.startswith(("http://", "https://")):
        raise HTTPException(422, "base_url must start with http:// or https://")
    eid = _re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-") or "engine"
    s = generate.load_settings()
    engines = s.get("custom_engines", [])
    if any(e.get("id") == eid for e in engines):
        raise HTTPException(409, f"an engine named '{eid}' already exists — remove it first")
    # C9 — the owner of a user-supplied endpoint can state what it
    # accepts, so an over-long prompt is refused before the spend instead
    # of arriving as an API error mid-render. Absent or 0 means nobody has
    # said, and nothing is checked.
    try:
        limit = max(0, int(body.get("prompt_limit") or 0))
    except (TypeError, ValueError):
        raise HTTPException(422, "prompt_limit must be a whole number of characters")
    engines.append({"id": eid, "label": label, "base_url": base_url,
                    "model": model, "api_key": api_key,
                    "prompt_limit": limit})
    s["custom_engines"] = engines
    generate.save_settings(s)
    return await run_in_threadpool(api_get_settings)


@app.delete("/api/settings/engines/{eid}")
@store.writes
def api_delete_engine(eid: str) -> dict:
    s = generate.load_settings()
    engines = s.get("custom_engines", [])
    if not any(e.get("id") == eid for e in engines):
        raise HTTPException(404, f"no custom engine '{eid}'")
    s["custom_engines"] = [e for e in engines if e.get("id") != eid]
    if s.get("preferred_provider") == f"custom:{eid}":
        s["preferred_provider"] = generate.DEFAULT_PROVIDER
    s.get("engine_tests", {}).pop(f"custom:{eid}", None)
    generate.save_settings(s)
    return api_get_settings()


_record_engine_test = generate.record_engine_test


@app.post("/api/settings/test")
async def api_test_settings(body: dict = None) -> dict:
    provider = (body or {}).get("provider", generate.DEFAULT_PROVIDER)
    # An UNSAVED key can be proved without being stored (user 2026-08-20).
    # The outcome is only recorded against the studio's own credential —
    # a pass for a key the studio does not hold would be a lie on the row.
    key = str((body or {}).get("key", "") or "")
    record = not key
    # "That is not a valid key." (user 2026-10-04) — 400, so the modal
    # shows it as-is rather than as "<provider> refused it: <401 body>".
    if generate.malformed_key(key):
        raise HTTPException(400, generate.NOT_A_KEY)
    try:
        result = await run_in_threadpool(generate.test_connection, provider, key)
    except Exception as e:
        if generate.key_refused(e):
            status, msg = 400, (f"{generate.NOT_A_KEY[:-1]} — "
                                f"{generate.provider_display_name(provider)} "
                                "did not accept it.")
        elif isinstance(e, generate.GenerationError):
            status, msg = 422, str(e)
        else:
            status, msg = 502, f"{provider} connection failed: {e}"
        if record:
            _record_engine_test(provider, False, msg)
        raise HTTPException(status, msg)
    if record:
        _record_engine_test(provider, True)
    return result


# --------------------------------------------------------------- generation

@app.get("/api/specs/{spec_id}/panels/{panel_id}/prompt")
def api_panel_prompt(spec_id: str, panel_id: str, refs: str = "") -> dict:
    ref_ids = [r for r in refs.split(",") if r]
    try:
        spec, panel, ref_records = generate._resolve_generation_inputs(
            spec_id, panel_id, ref_ids, limit=False)
    except KeyError as e:
        raise _err(e)
    except generate.GenerationError as e:
        raise HTTPException(422, str(e))
    compiled = generate.compile_panel_prompt(spec, panel, ref_records)
    saved = str(panel.get("prompt_override", "")).strip()
    if saved:
        saved = generate.prompt_to_send(spec, panel, ref_records)[0]
    # `prompt` is what a render would actually send — the workbench must not
    # have to work that out for itself. `compiled` rides alongside so the
    # editor can offer Revert without a second round trip, and so the state
    # line can tell an unsaved edit from a saved one.
    return {"prompt": saved or compiled,
            "compiled": compiled,
            # R1.5 — what the prompt is made of, so "why is my style not
            # reaching the image" has an answer that is not a guess. The
            # first measurement found CHARACTER PRESENTATION at 31.5% of a
            # panel that names no characters.
            "composition": generate.prompt_composition(saved or compiled),
            # R1.2 — and what the bible selection withheld from it. A
            # number saying a block is 31% of the prompt is evidence; a
            # list saying which paragraphs were left out is the decision
            # behind it.
            "bible_selection": generate.bible_selection(spec, panel),
            "saved": bool(saved),
            "saved_at": panel.get("prompt_override_at", ""),
            "frozen": bool(store.approved_takes_by_panel(spec_id).get(panel_id))}


@app.post("/api/specs/{spec_id}/panels/{panel_id}/object-refs")
def api_amend_object_refs(spec_id: str, panel_id: str, body: dict) -> dict:
    """Rule that a required object is NOT covered by named reference groups
    (`exclude`), or take that back (`include`). See store.amend_object_refs."""
    try:
        return store.amend_object_refs(
            spec_id, panel_id, str(body.get("object", "")),
            exclude=list(body.get("exclude") or []),
            include=list(body.get("include") or []))
    except (KeyError, PermissionError) as e:
        raise _err(e)
    except ValueError as e:
        raise HTTPException(422, str(e))


@app.post("/api/specs/{spec_id}/panels/{panel_id}/refs")
async def api_panel_refs(spec_id: str, panel_id: str, body: dict) -> dict:
    """Remember which references this panel has picked, so a tick survives
    a reject, a redraw, a panel switch and a reload."""
    try:
        return store.amend_panel_refs(spec_id, panel_id,
                                      body.get("ref_ids") or [])
    except KeyError as e:
        raise _err(e)


@app.post("/api/specs/{spec_id}/panels/{panel_id}/prompt")
def api_save_panel_prompt(spec_id: str, panel_id: str, body: dict) -> dict:
    """Save a hand-written prompt onto the panel, or clear it with an empty
    string. While one is saved, steps 01–04 no longer compile this panel's
    render. See store.amend_panel_prompt."""
    try:
        return store.amend_panel_prompt(
            spec_id, panel_id, str(body.get("prompt", "")))
    except (KeyError, PermissionError) as e:
        raise _err(e)
    except ValueError as e:
        raise HTTPException(422, str(e))


@app.post("/api/specs/{spec_id}/panels")
def api_add_panel(spec_id: str, body: dict) -> dict:
    """Add a panel to a sheet from the panels workbench — appended as a work
    order, the lock re-stamped (same controlled edit as a between-takes brief
    change). See store.add_panel."""
    try:
        return store.add_panel(spec_id, str(body.get("title", "")),
                               str(body.get("purpose", "")))
    except KeyError as e:
        raise _err(e)
    except ValueError as e:
        raise HTTPException(422, str(e))


@app.post("/api/specs/{spec_id}/panels/{panel_id}/camera")
def api_amend_panel_camera(spec_id: str, panel_id: str, body: dict) -> dict:
    """Set a panel's camera between takes — journaled, lock re-stamped; refused
    only when this panel already has approved canon output. See
    store.amend_panel_camera."""
    try:
        return store.amend_panel_camera(spec_id, panel_id, body or {})
    except (KeyError, PermissionError) as e:
        raise _err(e)
    except ValueError as e:
        raise HTTPException(422, str(e))


@app.post("/api/specs/{spec_id}/panels/{panel_id}/purpose")
def api_amend_panel_purpose(spec_id: str, panel_id: str, body: dict) -> dict:
    """The workbench's between-takes brief edit — journaled, lock re-stamped;
    refused only when this panel already has approved canon output."""
    try:
        return store.amend_panel_purpose(
            spec_id, panel_id, str(body.get("purpose", "")))
    except (KeyError, PermissionError, ValueError) as e:
        raise _err(e)


@app.get("/api/takes/sent/{job}")
def api_what_was_sent(job: str) -> dict:
    """The exact prompt a take under way was sent, and whether the user's
    words are in it. Empty until it has gone."""
    return generate.what_was_sent(job)


@app.post("/api/specs/{spec_id}/panels/{panel_id}/generate")
async def api_generate_panel(spec_id: str, panel_id: str, body: dict) -> dict:
    try:
        return await run_in_threadpool(
            generate.generate_panel, spec_id, panel_id,
            body.get("ref_ids", []),
            body.get("image_size", "2K"),
            body.get("aspect_ratio", "16:9"),
            body.get("provider") or generate.preferred_provider(),
            body.get("render_prompt", ""), str(body.get("note") or ""),
            str(body.get("from_candidate") or ""), str(body.get("job") or ""))
    except KeyError as e:
        raise _err(e)
    except generate.GenerationError as e:
        raise HTTPException(422, str(e))
    except Exception as e:
        raise HTTPException(502, f"generation failed: {e}")


@app.post("/api/specs/{spec_id}/panels/{panel_id}/draft-prose")
async def api_draft_prose(spec_id: str, panel_id: str, body: dict) -> dict:
    try:
        return await run_in_threadpool(
            generate.draft_render_prose, spec_id, panel_id, body.get("ref_ids", []),
            str(body.get("render_prompt") or ""))
    except KeyError as e:
        raise _err(e)
    except generate.GenerationError as e:
        raise HTTPException(422, str(e))
    except Exception as e:
        raise HTTPException(502, f"prose draft failed: {e}")


@app.get("/api/specs/{spec_id}/panels/{panel_id}/attachments")
def api_panel_attachments(spec_id: str, panel_id: str, refs: str = "") -> dict:
    """Exactly what a render would attach — resolved by the render's own
    code, so the workbench states a manifest it cannot get wrong. See
    generate.resolved_attachments (adversarial review F5/F8)."""
    ref_ids = [r for r in refs.split(",") if r]
    try:
        return generate.resolved_attachments(spec_id, panel_id, ref_ids)
    except KeyError as e:
        raise _err(e)
    except generate.GenerationError as e:
        raise HTTPException(422, str(e))


@app.post("/api/specs/{spec_id}/panels/{panel_id}/scan")
async def api_scan_panel(spec_id: str, panel_id: str, body: dict) -> dict:
    """Re-read the screenplay for ONE panel, answering what the user asks.
    Text-only, no image spend, nothing persisted — the finds come back as a
    PROPOSAL the caller chooses from. See app/scan.py."""
    try:
        return await run_in_threadpool(
            scan.scan_panel, spec_id, panel_id,
            str(body.get("ask", "")), str(body.get("provider") or ""))
    except KeyError as e:
        raise _err(e)
    except autofill.AutofillError as e:
        raise HTTPException(422, str(e))


@app.post("/api/specs/{spec_id}/panels/{panel_id}/composition-check")
async def api_composition_check(spec_id: str, panel_id: str, body: dict) -> dict:
    """Pre-render, text-only, advisory: the screenplay scene is re-derived
    and the compiled prompt judged against it — no image spend, nothing
    persisted. See app/composition.py."""
    try:
        return await run_in_threadpool(
            composition.check_panel, spec_id, panel_id,
            body.get("ref_ids", []), str(body.get("provider") or ""),
            str(body.get("render_prompt") or ""))
    except KeyError as e:
        raise _err(e)
    except (autofill.AutofillError, generate.GenerationError) as e:
        raise HTTPException(422, str(e))
    except Exception as e:
        raise HTTPException(502, f"composition check failed: {e}")


@app.get("/api/specs/{spec_id}/candidates")
def api_list_candidates(spec_id: str, scope: str = "") -> list[dict]:
    """One revision's takes by default; ?scope=base aggregates the whole
    unit — ordered revision-major, oldest first, each row annotated
    spec_id + revision, so a newest-wins fold over the list is correct
    (one board per unit, 2026-08-13)."""
    # `rendered_spec` is the approval's own record, a whole sheet per take;
    # no page reads it, so it stays out of the list.
    def rows(sid: str) -> list[dict]:
        return [{k: v for k, v in c.items() if k != "rendered_spec"}
                for c in generate.list_candidates(sid)]
    if scope != "base":
        return rows(spec_id)
    from . import revisions
    out = []
    for rid in revisions.revisions_of(revisions.base_of(spec_id)):
        for c in rows(rid):
            out.append({**c, "spec_id": rid,
                        "revision": revisions.revision_of(rid)})
    return out


@app.get("/api/specs/{spec_id}/carried-feedback")
def api_carried_feedback(spec_id: str) -> dict:
    """Every rejection note that carries into this spec's future prompts —
    live rejected takes and the archive rows deleted takes left behind.
    The rail renders this list, so visibility equals reality. With them, the
    takes still being made, for a page that was reloaded meanwhile."""
    return {"items": generate.carried_feedback(spec_id),
            "making": generate.being_made(spec_id)}


@app.post("/api/specs/{spec_id}/candidates/{cand_id}/feedback-edit")
def api_edit_feedback(spec_id: str, cand_id: str, body: dict) -> dict:
    """Rewrite a rejection note in place (live record or archive row) —
    journaled; the note keeps carrying with its new words."""
    try:
        return generate.edit_feedback(spec_id, cand_id,
                                      str(body.get("reason", "")))
    except KeyError as e:
        raise _err(e)
    except generate.GenerationError as e:
        raise HTTPException(422, str(e))


@app.post("/api/specs/{spec_id}/candidates/{cand_id}/feedback-delete")
def api_delete_feedback(spec_id: str, cand_id: str) -> dict:
    """Remove a rejection note from every future prompt — an explicit,
    logged user act (2026-08-13 ruling: notes are destroyed only by their
    own Delete verb, never as a side effect)."""
    try:
        return generate.delete_feedback(spec_id, cand_id)
    except KeyError as e:
        raise _err(e)


@app.post("/api/specs/{spec_id}/candidates/{cand_id}/correction-intake")
async def api_correction_intake(spec_id: str, cand_id: str, body: dict) -> dict:
    """Read a note for proposed changes to the panel (camera, require,
    forbid, brief extension). `cand_id` is a rejected take or a note of its
    own, NOTE-0001. Proposals only: applying is a separate, user-driven
    call."""
    from . import corrections
    try:
        return await run_in_threadpool(
            corrections.propose, spec_id, cand_id,
            str(body.get("provider") or ""))
    except KeyError as e:
        raise _err(e)
    except (autofill.AutofillError, generate.GenerationError) as e:
        raise HTTPException(422, str(e))
    except Exception as e:
        raise HTTPException(502, f"correction intake failed: {e}")


@app.post("/api/specs/{spec_id}/candidates/{cand_id}/correction-intake/apply")
def api_correction_apply(spec_id: str, cand_id: str, body: dict) -> dict:
    """Apply selected proposed deltas through the journaled controlled-edit
    doors (amend_panel_camera / amend_panel_content). An approved take's
    freeze propagates as the same stated refusal those doors give."""
    from . import corrections
    try:
        return corrections.apply(spec_id, cand_id,
                                 list(body.get("indices") or []))
    except (KeyError, PermissionError) as e:
        raise _err(e)
    except (ValueError, generate.GenerationError) as e:
        raise HTTPException(422, str(e))


@app.post("/api/specs/{spec_id}/candidates/{cand_id}/correction-intake/dismiss")
def api_correction_dismiss(spec_id: str, cand_id: str) -> dict:
    from . import corrections
    try:
        return corrections.dismiss(spec_id, cand_id)
    except KeyError as e:
        raise _err(e)
    except generate.GenerationError as e:
        raise HTTPException(422, str(e))


@app.post("/api/specs/{spec_id}/candidates/{cand_id}/feedback-retire")
def api_retire_feedback(spec_id: str, cand_id: str, body: dict) -> dict:
    """A rejection reason that was satisfied or superseded stops carrying
    into future prompts (user 2026-08-08: a stale "closer adherence"
    correction stood as a counter-order against the newer "remove the
    person"). The rejection and its history are untouched."""
    try:
        return generate.retire_feedback(spec_id, cand_id,
                                        bool(body.get("retired", True)))
    except KeyError as e:
        raise _err(e)


@app.delete("/api/specs/{spec_id}/candidates/{cand_id}")
def api_delete_candidate(spec_id: str, cand_id: str) -> dict:
    try:
        return generate.delete_candidate(spec_id, cand_id)
    except KeyError as e:
        raise _err(e)
    except generate.GenerationError as e:
        raise HTTPException(422, str(e))


@app.post("/api/specs/{spec_id}/candidates/{cand_id}/lighting-study")
async def api_lighting_study(spec_id: str, cand_id: str, body: dict) -> dict:
    try:
        return generate.create_lighting_study(
            spec_id, cand_id, body.get("atmospheres"))
    except KeyError as e:
        raise _err(e)
    except generate.GenerationError as e:
        raise HTTPException(422, str(e))


@app.post("/api/specs/{spec_id}/derive/palette")
def api_derive_palette(spec_id: str) -> dict:
    try:
        return generate.derive_palette(spec_id)
    except KeyError as e:
        raise _err(e)
    except generate.GenerationError as e:
        raise HTTPException(422, str(e))


@app.post("/api/specs/{spec_id}/derive/materials")
async def api_derive_materials(spec_id: str, body: dict) -> dict:
    try:
        return await run_in_threadpool(
            generate.derive_materials, spec_id,
            body.get("provider") or generate.preferred_provider(),
            body.get("image_size", "2K"), str(body.get("job") or ""))
    except KeyError as e:
        raise _err(e)
    except generate.GenerationError as e:
        raise HTTPException(422, str(e))
    except Exception as e:
        raise HTTPException(502, f"materials derivation failed: {e}")


@app.post("/api/references/crop")
async def api_crop_reference(body: dict) -> dict:
    """Harvest a cell: crop a region of an approved candidate or reference
    image into a new reference with its own narrow role."""
    from PIL import Image
    import io

    src = body.get("source") or {}
    rect = body.get("rect") or {}
    role = str(body.get("role", "")).strip()
    if not role:
        raise HTTPException(422, "role is required")
    try:
        x, y, w, h = (max(0.0, min(1.0, float(rect.get(k, 0)))) for k in ("x", "y", "w", "h"))
    except (TypeError, ValueError):
        raise HTTPException(422, "rect must be relative {x,y,w,h} in 0..1")
    if w < 0.02 or h < 0.02:
        raise HTTPException(422, "crop region is too small")

    try:
        if src.get("type") == "candidate":
            p = generate.candidate_image_path(str(src.get("spec_id", "")), str(src.get("id", "")))
            origin = f"{src.get('id')} of {src.get('spec_id')}"
        elif src.get("type") == "reference":
            p = store.reference_image_path(str(src.get("id", "")))
            origin = str(src.get("id"))
        else:
            raise HTTPException(422, "source.type must be candidate or reference")
    except KeyError as e:
        # Traversal-shaped ids are a 404, not a 500 (same contract as
        # api_candidate_image).
        raise _err(e)
    if p is None:
        raise HTTPException(404, "source image not found")

    with Image.open(p) as im:
        im = im.convert("RGB")
        box = (round(x * im.width), round(y * im.height),
               round(min(1.0, x + w) * im.width), round(min(1.0, y + h) * im.height))
        crop = im.crop(box)
        buf = io.BytesIO()
        crop.save(buf, "PNG")

    controls = [x.strip() for x in str(body.get("controls") or "").split(",") if x.strip()]
    ref = store.add_reference(
        f"crop of {origin}.png", buf.getvalue(), role, controls, [],
        notes=str(body.get("notes", "")) or f"cropped from {origin}")
    return store.set_reference_status(ref["id"], "APPROVED")


@app.post("/api/specs/{spec_id}/candidates/{cand_id}/repair")
async def api_repair_region(request: Request, spec_id: str, cand_id: str,
                            mask: UploadFile = File(...),
                            instruction: str = Form(...),
                            ref_ids: str = Form("[]"),
                            provider: str = "openai", job: str = "") -> dict:
    try:
        ids = json.loads(ref_ids)
        if not isinstance(ids, list):
            raise ValueError
    except ValueError:
        raise HTTPException(422, "ref_ids must be a JSON list")
    # Flight recorder: the repair prompt belongs in the log (the middleware
    # only sees the multipart byte count).
    request.state.activity = {"instruction": instruction, "ref_ids": ids}
    try:
        mask_bytes = await mask.read()
        return await run_in_threadpool(
            generate.repair_region, spec_id, cand_id, mask_bytes,
            instruction, ids, provider, job)
    except KeyError as e:
        raise _err(e)
    except generate.GenerationError as e:
        raise HTTPException(422, str(e))
    except Exception as e:
        raise HTTPException(502, f"region repair failed: {e}")


@app.post("/api/specs/{spec_id}/candidates/{cand_id}/replace")
async def api_replace_picture(spec_id: str, cand_id: str,
                              file: UploadFile = File(...),
                              withdraw: bool = False) -> dict:
    """The user's own picture in this take's place. The old one is kept."""
    content = await file.read()

    def work() -> dict:
        out = generate.replace_picture(spec_id, cand_id, content,
                                       file.filename or "", withdraw)
        # Its small copies now, so the page does not go black for them.
        generate.warm_candidate_variants(spec_id, cand_id)
        return out
    try:
        return await run_in_threadpool(work)
    except KeyError as e:
        raise _err(e)
    except generate.GenerationError as e:
        raise HTTPException(422, str(e))


@app.post("/api/specs/{spec_id}/candidates/{cand_id}/previous-picture")
def api_previous_picture(spec_id: str, cand_id: str) -> dict:
    try:
        out = generate.previous_picture(spec_id, cand_id)
        generate.warm_candidate_variants(spec_id, cand_id)
        return out
    except KeyError as e:
        raise _err(e)
    except generate.GenerationError as e:
        raise HTTPException(422, str(e))


@app.post("/api/specs/{spec_id}/candidates/{cand_id}/rerender")
async def api_rerender(spec_id: str, cand_id: str, body: dict) -> dict:
    """Re-performance for resolution: the take anchors itself, rendered at
    the requested size. Never interpolation — the no-upscaling rule stands."""
    try:
        return await run_in_threadpool(
            generate.rerender_full, spec_id, cand_id,
            body.get("image_size", "4K"), body.get("provider", "openai"),
            str(body.get("job") or ""))
    except KeyError as e:
        raise _err(e)
    except generate.GenerationError as e:
        raise HTTPException(422, str(e))
    except Exception as e:
        raise HTTPException(502, f"re-render failed: {e}")


@app.post("/api/subjects/{sid}/link")
async def api_link_subject_ref(sid: str, body: dict) -> dict:
    """Link an EXISTING reference to a subject card, so library anchors and
    card mosaics stay one view of the same canon."""
    ref_id = str(body.get("ref_id", "")).strip()
    if store.get_reference(ref_id) is None:
        raise HTTPException(404, f"unknown reference: {ref_id}")
    try:
        return store.link_subject_ref(sid, ref_id)
    except KeyError as e:
        raise _err(e)


@app.get("/api/specs/{spec_id}/candidates/{cand_id}/image")
def api_candidate_image(request: Request, spec_id: str, cand_id: str,
                        size: str = "full", thumb: bool = False):
    try:
        p = generate.candidate_variant_path(spec_id, cand_id, "thumb" if thumb else size)
        if p is None:
            # Base-keyed URLs (one board per unit): the take may live in a
            # sibling revision's directory — candidate ids are production-
            # global, so the first hit is the only hit.
            from . import revisions
            for rid in revisions.revisions_of(revisions.base_of(spec_id)):
                if rid == spec_id:
                    continue
                p = generate.candidate_variant_path(rid, cand_id,
                                                    "thumb" if thumb else size)
                if p is not None:
                    break
    except KeyError as e:  # traversal-shaped ids → the same 404 as unknown ids
        raise _err(e)
    if p is None:
        raise HTTPException(404, f"no image for {cand_id}")
    # A take's picture can be replaced, so a browser asks before it reuses
    # one. The answer is almost always "the same", and costs nothing.
    out = FileResponse(p, stat_result=p.stat(),
                       headers={"Cache-Control": "no-cache"})
    if request.headers.get("if-none-match") == out.headers.get("etag"):
        return Response(status_code=304, headers={
            "etag": out.headers["etag"], "Cache-Control": "no-cache"})
    return out


@app.post("/api/specs/{spec_id}/candidates/{cand_id}/status")
async def api_candidate_status(spec_id: str, cand_id: str, body: dict) -> dict:
    try:
        return generate.set_candidate_status(
            spec_id, cand_id, body.get("status", ""), body.get("reason", ""))
    except KeyError as e:
        raise _err(e)
    except generate.GenerationError as e:
        raise HTTPException(422, str(e))


@app.post("/api/specs/{spec_id}/candidates/{cand_id}/unapprove")
async def api_candidate_unapprove(spec_id: str, cand_id: str) -> dict:
    """Withdraw an approval without rejecting the take (user 2026-08-16).
    Its own act because a rejection is a judgement that carries into every
    future prompt for the panel — wanting to edit the brief is not that."""
    try:
        return generate.unapprove_candidate(spec_id, cand_id)
    except KeyError as e:
        raise _err(e)
    except generate.GenerationError as e:
        raise HTTPException(422, str(e))


@app.post("/api/specs/{spec_id}/candidates/{cand_id}/promote")
async def api_candidate_promote(spec_id: str, cand_id: str, body: dict) -> dict:
    """Promote an APPROVED render into the reference library with a role —
    this is how approved output becomes a canon anchor for future generations."""
    record = generate.get_candidate(spec_id, cand_id)
    if record is None:
        raise HTTPException(404, f"unknown candidate: {cand_id}")
    if record.get("status") != "APPROVED":
        raise HTTPException(422, f"{cand_id} is {record.get('status')}; only APPROVED "
                                 "renders can be promoted to references")
    p = generate.candidate_image_path(spec_id, cand_id)
    if p is None:
        raise HTTPException(404, f"image file missing for {cand_id}")
    role = str(body.get("role", "")).strip()
    if not role:
        raise HTTPException(422, "role is required")
    split = lambda v: [x.strip() for x in str(v or "").split(",") if x.strip()]
    ref = store.add_reference(
        f"{cand_id} ({spec_id}).png", p.read_bytes(), role,
        split(body.get("controls")), split(body.get("does_not_control")),
        body.get("notes", f"promoted from {cand_id} of {spec_id}"))
    ref = store.set_reference_status(ref["id"], "APPROVED")
    generate.mark_promoted(spec_id, cand_id, ref["id"])
    return ref


# --------------------------------------------------------------- style bible

@app.get("/api/style-bible")
def api_get_style_bible() -> dict:
    return {"text": generate.load_style_bible(),
            "is_default": not paths.BIBLE.exists(),
            "rev": int(store.load_app_state().get("bible_rev", 0)),
            # Readable as state before a render is paid for, never only as
            # an error afterwards. Empty when they agree, which is the
            # normal case now that the save reconciles.
            "anchor_conflicts": bible.anchor_conflicts(),
            "medium": bible.stated_style("medium")}


@app.put("/api/style-bible")
async def api_save_style_bible(body: dict) -> dict:
    text = str(body.get("text", "")).strip()
    if not text:
        raise HTTPException(422, "style bible cannot be empty")
    # The missing trigger (user-hit 2026-08-22, on a standard first-run
    # setup: pick the anchors, draft the Bible, press Generate a sample,
    # and be refused). A Bible DRAFTED after the anchors was written by a
    # model in its own words, and nothing re-derived its Rendering
    # Language afterwards — so save_document re-derives it on every save,
    # however the Bible was written.
    rev = bible.save_document(text)
    return {"text": text + "\n", "is_default": False, "rev": rev}


@app.post("/api/wizard/acts")
def api_name_acts(body: dict) -> dict:
    """Name the three acts, touching nothing else in the analysis. A full
    re-scan would overwrite curated design languages, environments and
    subjects to fill one field (user 2026-08-16)."""
    from . import wizard as _wiz
    try:
        return _wiz.name_acts(_narrative_provider(body))
    except autofill.AutofillError as e:
        raise HTTPException(422, str(e))
    except Exception as e:
        raise HTTPException(502, f"naming the acts failed: {e}")


@app.get("/api/styles/{library}")
def api_style_library(library: str) -> dict:
    """An anchor's style library, parsed from its document. Read, never
    copied: the document is the source of truth, so editing it updates the
    picker and there is never a second list to keep in step (user ruling
    2026-08-16 for cinematography; extended to world texture and rendering
    style 2026-08-22, when those two WERE the second list).

    One route for three libraries. A second endpoint answering the same
    question per anchor is how the answers drift."""
    from . import style_docs
    if library not in style_docs.LIBRARIES:
        raise HTTPException(404, f"no style library named {library!r}")
    return {"library": library, "styles": style_docs.styles(library)}


@app.get("/api/camera-recipes")
def api_camera_recipes() -> dict:
    """The framings and modifier axes, read from `docs/CAMERA_RECIPES.md`.

    Deliberately NOT a fourth entry on /api/styles: that route answers
    "what is this style FOR" and returns essays keyed by anchor. This
    answers "how is the shot taken" and returns a table. One route per
    question rather than one route with a shape that depends on its
    argument."""
    from . import style_docs
    return {"recipes": style_docs.camera_recipes(),
            "axes": style_docs.modifier_axes()}


@app.get("/api/cinematography/setting")
def api_get_cine_setting() -> dict:
    from . import cinematography
    return cinematography.setting()


@app.put("/api/cinematography/setting")
def api_save_cine_setting(body: dict) -> dict:
    """The switch. OFF by default and reversible at any moment: turning it
    off stops the grammar riding the next render, and every take already
    made under it keeps its own record of having done so."""
    from . import cinematography
    return cinematography.save_setting(
        key=body.get("key"))


@app.post("/api/wizard/suggest-anchors")
async def api_suggest_anchors(body: dict = Body(default={})) -> dict:
    """Three proposed look anchors, read from the screenplay (2026-08-29).

    Proposals only. Nothing is written here — the client renders them for
    the director to accept or dismiss, and accepting takes the same path
    a manual pick takes."""
    from . import wizard
    try:
        return await run_in_threadpool(
            wizard.suggest_anchors, _narrative_provider(body),
            bool((body or {}).get("force")))
    except (autofill.AutofillError, generate.GenerationError) as e:
        raise HTTPException(422, str(e))


@app.post("/api/bible/self-check")
def api_bible_self_check(body: dict = None) -> dict:
    """R2 — read the Bible against itself and report contradictions.

    Advisory and on demand. NOT run on every save: a save happens on every
    edit, and a paid re-read of the whole document on each one would train
    people to stop saving. It reports; it never edits."""
    from . import wizard
    body = body or {}
    try:
        return wizard.bible_self_check(
            str(body.get("text", "") or ""), _narrative_provider(body))
    except Exception as e:
        raise HTTPException(422, str(e))


@app.get("/api/bible/house-style")
def api_house_style() -> dict:
    """This production's own rendering style, read from what already
    governs it — the saved bible's Rendering Language and a panel it
    actually produced (user ruling 2026-08-16)."""
    from . import bible as _bible
    return _bible.house_style()


@app.get("/api/bible/sections")
def api_bible_sections() -> dict:
    return bible.sections_catalog()


# ----------------------------------------------------------------- subjects

@app.get("/api/subjects")
def api_list_subjects() -> list[dict]:
    return store.list_subjects()


@app.get("/api/design-languages/previews")
def api_language_previews() -> dict:
    """Every design-language card's thumbnail state, and which are DUE.
    language_previews decides what spends; the client only asks."""
    from . import language_previews
    return language_previews.status()


@app.post("/api/design-languages/previews/restore")
def api_language_preview_restore(body: dict = Body(default={})) -> dict:
    """Put a card's picture from before its last redraw back (2026-10-21:
    a redraw never destroys the picture it replaces). Spends nothing."""
    from . import language_previews
    try:
        return language_previews.restore_previous(
            str((body or {}).get("name", "")),
            str((body or {}).get("kind", "") or "language"))
    except KeyError:
        raise HTTPException(404, "no such card")
    except language_previews.PreviewError as e:
        raise HTTPException(422, str(e))


@app.post("/api/design-languages/merge")
def api_language_merge(body: dict = Body(default={})) -> dict:
    """Fold one design language or environment card into another the
    director says is the same thing. Spends nothing."""
    b = body or {}
    try:
        out = wizard.merge_language(str(b.get("kind", "") or "language"),
                                    str(b.get("from", "")), str(b.get("into", "")))
    except KeyError as e:
        raise HTTPException(404, f"no such card: {e}")
    return out


@app.post("/api/bible/cover")
def api_bible_cover(body: dict = Body(default={})) -> dict:
    """Write the Bible section ONE card is missing — the card's own "Add
    to the Bible". One text call; the card can render afterwards."""
    b = body or {}
    kind = str(b.get("kind", "") or "language")
    name = str(b.get("name", "")).strip()
    if kind not in ("language", "environment") or not name:
        raise HTTPException(422, "say which card")
    if not bible.load_text().strip():
        raise HTTPException(409, "Write the Art Direction Bible first.")
    key = "languages" if kind == "language" else "environments"
    try:
        out = wizard.cover_bible({key: [name]}, _narrative_provider(b), force=True)
    except autofill.AutofillError as e:
        raise HTTPException(422, str(e))
    except generate.OutOfCredits as e:
        raise HTTPException(402, str(e))
    except generate.GenerationError as e:
        raise HTTPException(422, str(e))
    if not out["added"]:
        raise HTTPException(422, f"The model returned no section for {name}. Try again.")
    return out


@app.get("/api/design-languages/previews/{slug}.png")
def api_language_preview_image(slug: str):
    from . import language_previews
    try:
        p = language_previews.image_path(slug)
    except KeyError:
        raise HTTPException(404)
    if not p.exists():
        raise HTTPException(404)
    return FileResponse(p, media_type="image/png")


@app.post("/api/subjects")
async def api_add_subject(body: dict) -> dict:
    try:
        rec = store.add_subject(
            str(body.get("name", "")), str(body.get("kind", "CHARACTER")),
            str(body.get("subtitle", "")), body.get("traits") or [],
            str(body.get("source", "")))
        if str(body.get("description", "")).strip():
            rec = store.update_subject(
                rec["id"], {"description": str(body["description"])})
        return rec
    except (ValueError, FileExistsError) as e:
        raise _err(e)


@app.put("/api/subjects/{sid}")
async def api_update_subject(sid: str, body: dict) -> dict:
    try:
        return store.update_subject(sid, body)
    except KeyError as e:
        raise _err(e)


@app.delete("/api/subjects/{sid}")
def api_delete_subject(sid: str) -> dict:
    try:
        return store.delete_subject(sid)
    except KeyError as e:
        raise _err(e)


@app.get("/api/subjects/{sid}/evidence")
def api_subject_evidence(sid: str) -> dict:
    """What the screenplay says about this subject, and where.

    CAST_CHARACTER_SCREEN §2: the character screen shows the verbatim
    lines the scan pulled the character from, each with its page, and the
    header states how many scenes they are in. Both are DERIVED, locally
    and deterministically — no model call, nothing inferred — so opening a
    card costs nothing.
    """
    subj = store.get_subject(sid)
    if subj is None:
        raise HTTPException(404, f"unknown subject: {sid}")
    return insights.subject_evidence(subj["name"])


@app.post("/api/subjects/{sid}/generate")
async def api_subject_generate(sid: str, body: dict) -> dict:
    """The second door to a subject's picture (user, 2026-08-31: "the
    option to upload or generate an image").

    It lands where the upload lands EXCEPT for the verdict: a reference
    carrying the subject's role, linked to its card, but PROVISIONAL
    rather than approved (CAST_CHARACTER_SCREEN §2, 2026-09-12). Asking
    for a render is not the same as accepting the one that came back —
    nobody has seen it when this returns — so the screen puts Accept /
    Reject under the frame. A supplied plate still lands approved,
    because the user had already seen that picture.

    It spends a render, which the caller states before it is pressed.
    """
    try:
        return await run_in_threadpool(
            generate.subject_portrait, sid, str(body.get("provider", "")))
    except generate.GenerationError as e:
        raise HTTPException(422, str(e))


@app.post("/api/subjects/{sid}/reference")
async def api_subject_reference(sid: str, file: UploadFile = File(...)) -> dict:
    """Upload a reference image INTO a subject's title card: the reference is
    created with the card's role (e.g. CHARACTER_LIKENESS — JOHN STANNER),
    approved, and linked to the card."""
    subj = store.get_subject(sid)
    if subj is None:
        raise HTTPException(404, f"unknown subject: {sid}")
    role = f"{store.SUBJECT_ROLE_PREFIX[subj['kind']]} — {subj['name'].upper()}"
    try:
        ref = store.add_reference(
            file.filename or "subject.png", await file.read(), role, [], [],
            notes=f"reference for subject {subj['name']} ({sid})")
    except ValueError as e:
        raise _err(e)
    # E2 (RULE_PASS_2 E, ruled 2026-08-18): supplying it deliberately IS
    # the review, and Reject in Reference is the recourse — but it wore a
    # bare APPROVED badge, identical to a plate that survived Reference's
    # review. Two facts stay true at once: it attaches like any approved
    # plate, and nobody later mistakes it for one that was judged.
    store.set_reference_status(ref["id"], "APPROVED", "ON SUPPLY")
    # The first picture is the key image; a later one never takes its place.
    return design.link_picture(sid, ref["id"])


# ------------------------------------------------------------ setup wizard

def _look_test(do):
    try:
        return do()
    except (KeyError, ValueError) as e:
        raise _err(e)
    except generate.GenerationError as e:
        raise HTTPException(422, str(e))


@app.get("/api/look-tests")
def api_look_tests() -> dict:
    """Try the look: every test, newest first, and the models that can draw one."""
    return look_tests.listing()


@app.post("/api/look-tests", status_code=202)
def api_start_look_test(body: dict = Body(default={})) -> dict:
    """Spends one image for each model. Answers at once; the page asks how it is going."""
    return _look_test(lambda: look_tests.start(
        str(body.get("kind", "")), str(body.get("subject", "")),
        [str(p) for p in body.get("providers") or []]))


@app.post("/api/look-tests/{tid}/pictures", status_code=202)
def api_add_look_picture(tid: str, body: dict = Body(default={})) -> dict:
    """Spends one image: another from one model, or the one that failed again."""
    if body.get("retry") is not None:
        return _look_test(lambda: look_tests.retry(tid, int(body["retry"])))
    return _look_test(lambda: look_tests.another(tid, str(body.get("provider", ""))))


@app.get("/api/look-tests/{tid}/pictures/{n}")
def api_look_picture(tid: str, n: int, size: str = "full") -> FileResponse:
    return _look_test(lambda: FileResponse(look_tests.file(tid, n, size)))


@app.delete("/api/look-tests/{tid}")
def api_delete_look_test(tid: str) -> dict:
    _look_test(lambda: look_tests.delete(tid))
    return {"deleted": tid}


@app.get("/api/wizard/analysis")
def api_get_wizard_analysis() -> dict:
    return store.load_wizard_analysis() or {}


@app.put("/api/wizard/analysis")
def api_put_wizard_analysis(body: dict) -> dict:
    """Save an edited read — or restore one a browser is holding.

    That second caller is why this refuses a read of a different draft.
    A browser keeps its own copy so a read is never trapped on one
    machine, and on finding the studio without one it uploads it back.
    Unguarded, that path put a read of a DELETED screenplay into a
    project that had none, two minutes before a new upload arrived — and
    the stage then showed 17 locations and 4 design languages for a read
    that never ran (user-caught 2026-08-31: "it did not go through the
    reading process").

    A read is about one draft. If it cannot name the draft in front of
    it, it is not a read of that draft.
    """
    said = str(body.get("screenplay_sha256") or "")
    here = str((store.load_app_state().get("screenplay") or {}).get("sha256") or "")
    # An UNSTAMPED body used to skip the guard entirely — which is exactly
    # the shape of the reads this guard exists to stop, because the field
    # postdates them and a browser's cached copy has none.
    #
    # It cannot simply be required, either: an analysis read before the
    # stamping also has no sha, and editing one (confirming a language,
    # answering a question, renaming an act) comes back through here. A
    # blanket refusal would 409 every edit on every project read before
    # this release.
    #
    # The two cases separate cleanly by what the STUDIO holds. A restore
    # arrives when there is nothing here; an edit arrives when there is.
    held = store.load_wizard_analysis()
    if held is None:
        # A RESTORE: it must name this draft.
        if not said:
            raise HTTPException(409,
                "That read cannot name the draft it read, so it cannot be "
                "restored here. Read this draft rather than carrying another "
                "one's answers over.")
        if not here:
            raise HTTPException(409, "There is no screenplay here to have read. "
                                     "Upload one and read it.")
        if said != here:
            raise HTTPException(409,
                "That read is of a different draft — it names screenplay "
                f"{said[:8]} and this project holds {here[:8]}. Read this "
                "draft rather than carrying the other one's answers over.")
    else:
        # An EDIT. A replaced draft is not re-read, so the read may be of
        # an older draft — the edit keeps whatever stamp it has. Checking it
        # against the current draft 409'd every edit after a replacement;
        # stamping it with the current draft (2026-09-16) hid that it was
        # stale. Found 2026-09-27.
        body["screenplay_sha256"] = str(held.get("screenplay_sha256") or "")
    store.save_wizard_analysis(body)
    return {"ok": True}


def _narrative_provider(body: dict | None) -> str:
    """The text model a call uses when the caller names none: the
    narrative engine this studio HAS. Hardcoding gemini meant an
    OpenAI-only install got a stated-unavailable engine for any caller
    that did not pass one (found 2026-08-20 wiring the upload's own read).

    ONE rule for every narrative call. On 2026-10-04 the read had it and
    four others still defaulted to gemini, so on an OpenAI-only studio the
    anchor proposals failed on every arrival at stage 02, silently, and
    the three cards sat blank (user-hit: "These are blank. Fix")."""
    provider = str((body or {}).get("provider") or "")
    return provider or generate.narrative_default()


@app.post("/api/wizard/analyze")
async def api_wizard_analyze(body: dict) -> dict:
    provider = _narrative_provider(body)
    # The draft it reads. Another may be uploaded before the read is back.
    sp = store.load_app_state().get("screenplay") or {}
    try:
        analysis = await run_in_threadpool(wizard.analyze_screenplay, provider)
    except autofill.AutofillError as e:
        raise HTTPException(422, str(e))
    except generate.GenerationError as e:
        raise HTTPException(422, str(e))
    except Exception as e:
        raise HTTPException(502, f"screenplay analysis failed: {e}")
    # Re-run merge: confirmed languages/environments and answered questions
    # survive; the fresh read's new finds arrive PROPOSED (Gap 5 rulings).
    fresh = analysis
    analysis = wizard.merge_analysis(store.load_wizard_analysis() or {}, fresh)
    # Faction self-check — one extra cheap pass. Its failure degrades
    # silently to the main result; the read itself is already valid.
    try:
        proposed = await run_in_threadpool(
            wizard.faction_self_check, analysis, provider)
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
    # The read is the first step of Process World Visualization, whose
    # click is the consent for the rest (user 2026-10-04): Production
    # Design now fills itself in the background, Bible first, then the
    # thumbnails. Once per draft; asking twice never builds twice.
    from . import world_build
    if world_build._sha() == analysis["screenplay_sha256"]:
        world_build.start()
    return analysis


@app.get("/api/world/status")
def api_world_status() -> dict:
    """Where the background world build is: each step, its detail, and a
    one-line message for the Visualizing World screen."""
    from . import world_build
    return world_build.status()


@app.get("/api/anchor-plates")
def api_anchor_plates() -> dict:
    """The production's own anchor examples, drawn from the story
    (2026-10-17): {plates: {style key: url}, moments: {library: words}}."""
    from . import anchor_plates
    return {"plates": anchor_plates.manifest(), "moments": anchor_plates.moment_words()}


@app.get("/api/anchor-plates/{lib}/{name}")
def api_anchor_plate_file(lib: str, name: str):
    from . import anchor_plates
    if lib not in anchor_plates.LIBS or not re.fullmatch(r"[a-z0-9-]+\.png", name):
        raise HTTPException(404, "no such example")
    f = anchor_plates._dir(lib) / name
    if not f.exists():
        raise HTTPException(404, "no such example")
    return FileResponse(f)


@app.post("/api/anchor-plates/render")
async def api_anchor_plates_render(body: dict = Body(default={})) -> dict:
    """Draw one library's examples again from its story moment — the
    picker page's own door (the user can change everything)."""
    from . import anchor_plates
    lib = str((body or {}).get("library", ""))
    try:
        return await run_in_threadpool(anchor_plates.render, lib, "", False)
    except KeyError:
        raise HTTPException(404, f"unknown library: {lib}")
    except generate.GenerationError as e:
        raise HTTPException(422, str(e))


@app.post("/api/world/build")
def api_world_build(body: dict = Body(default={})) -> dict:
    """Start the world build if this draft has a read that was never
    built. Idempotent — the screen calls it on arrival. `{"rerun": true}`
    is the Re-run production design button: it runs again on purpose."""
    from . import world_build
    return world_build.start(rerun=bool((body or {}).get("rerun")))


# One question per anchor, plus the three no anchor can hold (user ruling
# 2026-08-16 — "we now have duplicative entries"). `texture` and `light`
# are new: the interview and the style anchors were the same four
# questions asked in two media, and folding the words INTO the anchor
# cards left World Texture and Cinematography without a words half.
# `palette` predates the split and holds legacy "palette and light" text
# from before it — it lands on the Color Palette card, which is where the
# larger half of it always belonged.
_INTERVIEW_FIELDS = store.INTERVIEW_FIELDS   # one list (it was two)


def _fold_touchstones() -> None:
    """`touchstones` is retired (user ruling 2026-08-16). It was the one
    input with no fence — "Blade Runner 2049" sets texture, palette, light
    and medium at once, by the weakest of the three routes to a render, so
    it could not reliably deliver the look but could reliably muddy the
    four answers given deliberately. What a production already typed is
    not thrown away: it folds into the standing notes, where an unfenced
    sentence is at least labelled as one."""
    p = _interview_path()
    if not p.exists():
        return
    try:
        saved = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return
    if "touchstones" not in saved:
        return
    old = str(saved.pop("touchstones", "")).strip()
    if old:
        note = f"Visual touchstones (from the retired interview): {old}"
        saved["notes"] = chr(10).join(
            x for x in (str(saved.get("notes", "")).strip(), note) if x)
    store._atomic_write_json(p, saved)


def _fold_touchstones_everywhere() -> None:
    """Every production, once, at boot — a migration runs, it is not
    offered (ruled 2026-08-16)."""
    with paths.SWITCH_LOCK:
        prev = paths.ACTIVE_PROJECT
        try:
            for proj in paths.list_projects():
                paths.set_project(proj["slug"])
                try:
                    _fold_touchstones()
                except Exception:  # noqa: BLE001 — boot must survive
                    pass
        finally:
            paths.set_project(prev)


def _interview_path():
    return paths.DATA / "interview.json"


@app.get("/api/wizard/interview")
def api_get_interview() -> dict:
    """The look interview, persisted per production (user ruling
    2026-08-01: a refresh must never lose it). Lives in data/ so backups
    carry it."""
    p = _interview_path()
    if not p.exists():
        return {k: "" for k in _INTERVIEW_FIELDS}
    try:
        saved = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {k: "" for k in _INTERVIEW_FIELDS}
    return {k: str(saved.get(k, "")) for k in _INTERVIEW_FIELDS}


@app.put("/api/wizard/interview")
async def api_save_interview(body: dict) -> dict:
    # Only the fields SENT change (2026-10-16). It replaced the whole file,
    # so the anchors' own save — which never sends Time and Place — would
    # have wiped them.
    with paths.SWITCH_LOCK:   # the world build fills these too
        fields = api_get_interview()
        fields.update({k: str(body.get(k, "")).strip() for k in _INTERVIEW_FIELDS if k in body})
        paths.ensure_dirs()
        store._atomic_write_json(_interview_path(), fields)
    # Changing the rendering style rewrites the bible's Rendering Language
    # (user ruling 2026-08-22: "if a rendering style is changed after the
    # Art Direction Bible was generated, the bible needs to update"). It
    # runs here rather than offering a button, because there is no
    # judgement in it — the anchor IS the decision and the section is its
    # transcription. Free and deterministic: the style's document entry is
    # what the section is made of.
    fields["bible_sync"] = bible.sync_from_anchors()
    return fields


@app.post("/api/wizard/draft-bible")
async def api_wizard_draft_bible(body: dict) -> dict:
    answers = body.get("answers", {})
    # The saved interview backstops the payload — a draft from any client
    # state still honors what the director recorded.
    saved = api_get_interview()
    for k in _INTERVIEW_FIELDS:
        if not str(answers.get(k, "")).strip() and saved.get(k):
            answers[k] = saved[k]
    try:
        return await run_in_threadpool(
            wizard.draft_bible, answers, _narrative_provider(body))
    except autofill.AutofillError as e:
        raise HTTPException(422, str(e))
    except generate.GenerationError as e:
        raise HTTPException(422, str(e))
    except Exception as e:
        raise HTTPException(502, f"bible draft failed: {e}")


@app.post("/api/specs/autofill")
async def api_autofill_spec(body: dict) -> dict:
    _require_production_design()
    try:
        spec = await run_in_threadpool(
            autofill.autofill_spec,
            str(body.get("specification_id", "")).strip(),
            str(body.get("prompt", "")),
            body.get("mode", "CANON_EXTRACTION"),
            _narrative_provider(body),
            str(body.get("board_type", "")),
            str(body.get("source_text", "")),
            str(body.get("panels", "")),
            body.get("scene_line", ""),
            str(body.get("scene_heading", "")))
        # A new breakdown makes its own scene image, here and nowhere else.
        # Without an image model the card says so; the draft stands.
        try:
            await run_in_threadpool(scene_images.start, spec["specification_id"])
        except Exception as e:
            print(f"[scene image] {spec['specification_id']}: {e}", flush=True)
        return spec
    except autofill.AutofillError as e:
        raise HTTPException(422, str(e))
    except generate.GenerationError as e:
        raise HTTPException(422, str(e))
    except Exception as e:
        raise HTTPException(502, f"auto-fill failed: {e}")


# ------------------------------------------------------------------ assembly

@app.get("/api/specs/{spec_id}/slot-map")
def api_slot_map(spec_id: str, width: int = 3840, height: int = 2160,
                 variant: str = "default") -> dict:
    """Slot geometry + per-slot readiness verdicts before any render is
    spent — makes the never-upscaled rule visible in advance. `variant`
    previews a presentation layout: default | grid | hero:<panel>."""
    try:
        return assemble.slot_map(spec_id, width, height, variant)
    except KeyError as e:
        raise _err(e)
    except assemble.AssemblyError as e:
        raise HTTPException(422, str(e))


@app.post("/api/specs/{spec_id}/assemble")
async def api_assemble(spec_id: str, body: dict) -> dict:
    try:
        return await run_in_threadpool(
            assemble.assemble_board, spec_id,
            int(body.get("width", 3840)), int(body.get("height", 2160)),
            body.get("variant", "default"))
    except KeyError as e:
        raise _err(e)
    except assemble.AssemblyError as e:
        raise HTTPException(422, str(e))


@app.get("/api/specs/{spec_id}/boards")
def api_list_boards(spec_id: str) -> list[dict]:
    """The UNIT's assembled boards — aggregated across every revision's
    directory (new boards land in the base dir; legacy per-revision
    boards still list), ordered by board id."""
    from . import revisions
    import json as _json
    out = []
    for rid in revisions.revisions_of(revisions.base_of(spec_id)) or [spec_id]:
        d = paths.BOARDS_DIR / paths.safe_id(rid)
        if not d.exists():
            continue
        out += [_json.loads(p.read_text(encoding="utf-8"))
                for p in sorted(d.glob("BOARD-*.json"))]
    return sorted(out, key=lambda b: str(b.get("candidate_id", "")))


# ------------------------------------------------- sheets & lookbooks (§9)
# The sheet grammar: one mechanism for boards and lookbook pages
# (SHEET_SYSTEM_PLAN). SheetError → 422, KeyError → 404 throughout.

def _sheet_call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except sheet.SheetError as e:
        raise HTTPException(422, str(e))
    except KeyError as e:
        raise _err(e)


@app.post("/api/specs/{spec_id}/arrange")
def api_arrange(spec_id: str) -> dict:
    """Stage 05's one new door: idempotent — a spec has at most one BOARD
    sheet, created on first call from the spec's current slot map."""
    if store.get_spec(spec_id) is None:
        raise HTTPException(404, spec_id)
    try:
        return sheet.arrange_board(spec_id)
    except sheet.SheetError as e:
        raise HTTPException(422, str(e))
    except assemble.AssemblyError as e:
        raise HTTPException(422, str(e))


# The sheet API was trimmed to the arrange room's needs 2026-08-12 (the
# Lookbook authoring surface was rolled back, user): sheets are made only
# by /api/specs/{id}/arrange, and the composer verbs that remain are
# slot edits (fill/crop/frac), readiness, render and export. The model
# layer keeps its full grammar — it is the boards' renderer.

# /candidates and /looks are declared BEFORE /{sheet_id} — FastAPI
# matches in declaration order, and neither must be captured as an id.
@app.get("/api/sheets/candidates")
def api_fill_candidates() -> list[dict]:
    return sheet.fill_candidates()


@app.get("/api/sheets/looks")
def api_looks_catalog() -> list[dict]:
    return looks.catalog()


@app.get("/api/sheets/{sheet_id}")
def api_get_sheet(sheet_id: str) -> dict:
    rec = _sheet_call(sheet.get_sheet, sheet_id)
    if rec is None:
        raise HTTPException(404, sheet_id)
    # BOARD sheets predating the arrange-room physics get an arrangement
    # inferred from their slot geometry (not persisted by a read).
    if rec.get("archetype") == "BOARD" and "arrangement" not in rec:
        rec["arrangement"] = sheet.derive_arrangement(rec)
    # The sheet states where its panels actually live (derived, never
    # persisted): blocks render inside the content rect — margins plus
    # the masthead band — not the full page. The arrange room MUST work
    # at this field's aspect or it previews panel shapes the export will
    # not have (user bug, 2026-08-13: room disagreed with map + export).
    # B6 (RULE_PASS_2 B, ruled 2026-08-18): the rect is the DRESSED one
    # when a look is in force. The room computed its pixel readouts from
    # the undressed field, while Tech Design's rail takes ~15% of the
    # width and the swatch band takes a strip off the bottom — so the room
    # said OK and the gate said SHORT for the same frame. Two numbers for
    # one fact; the gate was the one that was right. The room reads the
    # geometry of the look in force, and says which look that is.
    geo = looks.dressed(rec) if (rec.get("look") or {}).get("key") else rec
    cw, ch, cx, cy = sheet._content_rect_fracs(geo)
    if geo is not rec:
        # dressed() grows the PAGE to keep the panel field intact, so the
        # fracs are of that larger page — restate them against the stored
        # size the room actually draws.
        gw, gh = float(geo["size"][0]), float(geo["size"][1])
        sw_, sh_ = float(rec["size"][0]), float(rec["size"][1])
        cw, cx = cw * gw / sw_, cx * gw / sw_
        ch, cy = ch * gh / sh_, cy * gh / sh_
    rec["content_rect"] = {"w": cw, "h": ch, "x": cx, "y": cy}
    return rec


@app.put("/api/sheets/{sheet_id}/arrangement")
def api_set_arrangement(sheet_id: str, body: dict) -> dict:
    """The arrange room's commit door (2026-08-12): the client edits a
    rows/columns/cells structure; the server maps it to slot geometry and
    stores both. Gesture math in the client is feedback only."""
    return _sheet_call(sheet.set_arrangement, sheet_id, body)


@app.put("/api/sheets/{sheet_id}/blocks/{block_id}/slots/{slot_id}")
def api_set_slot(sheet_id: str, block_id: str, slot_id: str,
                 body: dict) -> dict:
    return _sheet_call(sheet.set_slot, sheet_id, block_id, slot_id, body)


@app.put("/api/sheets/{sheet_id}/look")
def api_set_look(sheet_id: str, body: dict) -> dict:
    """Persist (or clear, key null) a board's presentation look. The look
    is a sibling of the arrangement — it survives every arrange commit."""
    return _sheet_call(looks.set_look, sheet_id, body.get("key"),
                       body.get("options"))


@app.get("/api/sheets/{sheet_id}/readiness")
def api_sheet_readiness(sheet_id: str) -> dict:
    def _ready():
        rec = sheet.get_sheet(sheet_id)
        if rec is None:
            raise KeyError(sheet_id)
        # Judge what will ship: a look shrinks the panel area, and the
        # gate must be readable before export is hit.
        return sheet.readiness(looks.dressed(rec))
    return _sheet_call(_ready)


@app.post("/api/sheets/{sheet_id}/render")
async def api_render_sheet(sheet_id: str, body: dict) -> Response:
    """Preview PNG at a scale — the same renderer as export, so the two
    cannot drift (§10)."""
    rec = sheet.get_sheet(sheet_id)
    if rec is None:
        raise HTTPException(404, sheet_id)
    scale = max(0.05, min(1.0, float(body.get("scale", 0.25))))
    # Look resolution: by default the stored look dresses the render; a
    # "look" key in the body overrides WITHOUT persisting (the picker's
    # preview cards). {"look": null} previews the naked INK sheet.
    if "look" in body:
        rec = dict(rec)
        rec.pop("look", None)
        ov = body.get("look")
        if ov and ov.get("key"):
            try:
                rec["look"] = {"key": str(ov["key"]),
                               "options": looks.resolved_options(
                                   str(ov["key"]), ov.get("options"))}
            except KeyError:
                raise HTTPException(422, f"unknown look: {ov.get('key')}")
            except sheet.SheetError as e:
                raise HTTPException(422, str(e))
    try:
        view = looks.dressed(rec)
    except sheet.SheetError as e:
        raise HTTPException(422, str(e))
    # Preview-scale renders feed slot images from the md display tier —
    # a picker card must not decode a dozen 4K PNGs. Full-scale renders
    # (and export/assemble, which never pass a tier) read the source.
    tier = "md" if scale <= 0.25 else "full"
    import io

    manifest: list = []

    def _render() -> bytes:
        img = sheet_render.render_sheet(view, scale, allow_letterbox=True,
                                        manifest=manifest,
                                        image_tier=tier)
        buf = io.BytesIO()
        img.save(buf, "PNG")
        return buf.getvalue()
    try:
        data = await run_in_threadpool(_render)
    except sheet.SheetError as e:
        raise HTTPException(422, str(e))
    # R2 (canon pass): geometry is computed once and declared — the
    # renderer's own rects ride the response; the overlay aims with them
    # and measures nothing.
    return Response(content=data, media_type="image/png",
                    headers={"X-Sheet-Rev": str(rec.get("rev", 0)),
                             "X-Sheet-Scale": str(scale),
                             "X-Sheet-Geometry": json.dumps(manifest),
                             "Cache-Control": "no-store"})


@app.post("/api/sheets/{sheet_id}/export")
async def api_export_sheet(sheet_id: str, body: dict) -> dict:
    try:
        out = await run_in_threadpool(
            sheet_render.export_sheet, sheet_id,
            str(body.get("format", "png")))
    except sheet.SheetError as e:
        raise HTTPException(422, str(e))
    except KeyError as e:
        raise _err(e)
    return {"ok": True, "file": out.name}


@app.get("/api/sheets/{sheet_id}/export/{name}")
def api_download_sheet_export(sheet_id: str, name: str) -> FileResponse:
    p = sheet.sheet_export_dir(sheet_id) / paths.safe_id(name)
    if not p.exists():
        raise HTTPException(404, name)
    return FileResponse(p, filename=p.name)


# /api/lookbooks* removed 2026-08-12: the Lookbook surface was rolled back
# (user). The fill tray moved to /api/sheets/candidates (declared above the
# /{sheet_id} routes); any lookbook JSON files on disk stay inert.


# ------------------------------------------------------------------------ ui

# The stale-origin fix (user-hit twice, 2026-08-04). Two layers:
# 1. Direct browser hits on the internal *.up.railway.app host redirect
#    permanently to the branded address when one exists — customers
#    consolidate on ONE origin. Proxied traffic (X-Forwarded-Host set by
#    our router) and /api/* (healthz probes, programmatic use) pass.
# 2. "/" serves index.html with version-stamped asset URLs, so a cached
#    document can never pin last month's app.js — the URL itself changes
#    each release.
PUBLIC_URL = os.environ.get("SCREENBOARD_PUBLIC_URL", "").rstrip("/")


@app.middleware("http")
async def canonical_host(request: Request, call_next):
    # The EFFECTIVE external host decides: Railway's edge fronts direct
    # hits and forwards the railway hostname; our wildcard router
    # forwards the BRANDED hostname. Presence of the header proves
    # nothing (production-caught 2026-08-04) — its value does.
    #
    # ERR_TOO_MANY_REDIRECTS, production 2026-08-04: when the branded
    # address resolves straight to this service (a per-tenant custom
    # domain still attached at Railway, bypassing the router), the app
    # still sees a railway host and redirects to the branded address —
    # which lands here again. Three guards make a loop impossible:
    #   1. our router marks its traffic with a header Railway cannot set;
    #   2. one redirect only — the marker on the way out is refused on
    #      the way in;
    #   3. 302, never 301 — a misconfiguration must not be cached into
    #      the customer's browser permanently.
    host = (request.headers.get("x-forwarded-host")
            or request.headers.get("host", "")).split(":", 1)[0].lower()
    if (PUBLIC_URL and host.endswith(".up.railway.app")
            and request.method in ("GET", "HEAD")
            and not request.url.path.startswith("/api/")
            and request.headers.get("x-screenboard-router") != "1"
            and "_sb" not in request.query_params):
        q = request.url.query
        return RedirectResponse(
            PUBLIC_URL + request.url.path + ("?" + q + "&_sb=1" if q else "?_sb=1"),
            status_code=302)
    return await call_next(request)


class PinProduction:
    """Each request keeps the production it arrived in, start to finish. A
    render takes minutes; switching productions while one runs must not
    move where it lands. Plain ASGI and added last, so it is outermost and
    the flight recorder files under the same production as the work."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        with paths.pinned():
            here = paths.ACTIVE_PROJECT
            tag = _production_tag(here).encode("latin-1")
            said = next((v for k, v in scope["headers"]
                         if k == b"x-production"), None)
            if said not in (None, tag) and not _any_production(scope):
                return await JSONResponse(
                    {"detail": _other_production(said, here)}, 409)(
                        scope, receive, send)

            async def tagged(message):
                if message["type"] == "http.response.start":
                    message = {**message, "headers": [
                        *message.get("headers", ()), (b"x-production", tag)]}
                await send(message)
            await self.app(scope, receive, tagged)


# Which production a page is showing. Every answer names it, the page keeps
# the first one it hears and sends it back with every call, and a call about
# a production that is no longer the open one is refused. Without it, a tab
# left open on one production saved into whichever was opened last.
def _production_tag(slug: str) -> str:
    return urllib.parse.quote(slug, safe="") or "(main)"


def _any_production(scope) -> bool:
    """Calls that are not about the open production: the shelf, and opening
    another one, which is the way out of the refusal."""
    path = scope["path"]
    return (not path.startswith("/api/") or path == "/api/projects/activate"
            or (scope["method"] in ("GET", "HEAD")
                and path.startswith("/api/projects")))


def _other_production(said: bytes, here: str) -> str:
    slug = urllib.parse.unquote(said.decode("latin-1"))
    slug = "" if slug == "(main)" else slug

    def name(s: str) -> str:
        try:
            if s:
                paths.safe_id(s)
            return paths._project_name(paths._project_base(s),
                                       s or "Untitled Production")
        except (KeyError, ValueError):
            return "another production"
    return (f"This tab is showing {name(slug)}, but {name(here)} is open now. "
            f"Nothing was saved. Open {name(slug)} again to carry on here.")


app.add_middleware(PinProduction)


def _stamped_index() -> HTMLResponse:
    html = (paths.STATIC / "index.html").read_text(encoding="utf-8")
    ver = paths.ROOT / "VERSION"
    v = ver.read_text(encoding="utf-8").strip() if ver.exists() else "dev"
    html = html.replace('src="/app.js"', f'src="/app.js?v={v}"')
    for own in ("tips", "script_viewer", "breakdown", "panels", "production_design"):
        html = html.replace(f'src="/{own}.js"', f'src="/{own}.js?v={v}"')
    html = html.replace('src="/tutorial.js"', f'src="/tutorial.js?v={v}"')
    html = html.replace('href="/styles.css"', f'href="/styles.css?v={v}"')
    for own in ("sb", "pd"):
        html = html.replace(f'href="/{own}.css"', f'href="/{own}.css?v={v}"')
    # The tab remembers what it booted with, so a long-lived SPA tab can
    # notice the studio moving on beneath it (stale-tab bar, 2026-08-05).
    html = html.replace(
        "</head>", f'<script>window.SB_BOOT_VERSION={v!r};</script></head>')
    # Freshness is the no-cache middleware's job (tested contract, all
    # three UI paths) — do not set a second, weaker rule here.
    return HTMLResponse(html)


@app.get("/")
def serve_index() -> HTMLResponse:
    return _stamped_index()


app.mount("/", StaticFiles(directory=str(paths.STATIC), html=True), name="static")


@app.exception_handler(404)
async def not_found(request, exc):
    if request.url.path.startswith("/api/"):
        return JSONResponse({"detail": getattr(exc, "detail", "not found")}, status_code=404)
    # Deep links (user 2026-08-12): /panels/SPEC-0001, /boards/…/arrange —
    # any non-API path boots the SPA, which routes the address. Serve the
    # SAME stamped document as "/": the bare file would pin unversioned
    # asset URLs and reopen the stale-tab hole on shared links.
    return _stamped_index()
