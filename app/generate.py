from __future__ import annotations

import contextlib
import copy
import functools
import inspect
import io
import json
import os
import re
import shutil
import threading
import time
import urllib.error
import uuid
from pathlib import Path

from . import (bible, imaging, mockflow, openai_models, palette_plate, paths, revisions,
               secrets_at_rest, storage, store)

MODEL = "gemini-3-pro-image"  # default provider's model (Gemini / Nano Banana Pro)
OPENAI_MODEL = "gpt-image-2"
OPENAI_CHAT_MODEL = "gpt-5.6"  # mainline model that rewrites the prompt, as ChatGPT does
OPENAI_CHAT_IMAGE_MODEL = "chatgpt-image-latest"  # whatever image model ChatGPT itself uses

PROVIDERS = {
    # `plates` is the fact this whole product rests on: does the IMAGE model
    # receive the attached reference images, or only words about them?
    # (user-caught 2026-08-16, holding a likeness plate beside a render of a
    # different man entirely: "we need to use a model that uses image
    # reference — this application depends on it".)
    #
    # gemini and openai hand the files to the image model itself. The
    # ChatGPT pipeline cannot: GPT-5.6 sees the photographs and calls an
    # image tool that takes text only, so a likeness survives exactly as
    # well as the rewriter's prose describes it — and it used to write "the
    # same recognizable man established by the approved likeness reference",
    # which instructs the tool to match nothing at all.
    "gemini": {"model": MODEL, "label": "Gemini (Nano Banana Pro)",
               "plates": True, "edits": True},
    "openai": {"model": OPENAI_MODEL, "label": "GPT Image 2 (OpenAI)",
               "plates": True, "edits": True},
    "openai-chat": {"model": f"{OPENAI_CHAT_IMAGE_MODEL} via {OPENAI_CHAT_MODEL}",
                    "label": "ChatGPT pipeline (OpenAI)",
                    "plates": False},
}


# C9 — how long a prompt this engine will accept (2026-08-25).
#
# Nothing checked this. No limit has ever been hit — 21,179 characters
# went through gpt-image-2, and 132 takes from 289 to 21,179 all
# succeeded, which is the measurement that ended the "the prompt is too
# long" theory. The built-in engines therefore state NO limit, because
# inventing one would be inventing the very constraint that was just
# disproved.
#
# A custom engine is different: it is a user-supplied endpoint with
# unknown limits, and some image APIs do impose one. A refusal there
# arrives as an API error from the middle of a paid render, which is the
# one place this app tries never to fail. So the OWNER of that engine can
# state its limit, and it becomes a gate readable before the spend rather
# than an error after it.
#
# 0 means no stated limit, and that is not the same as "unlimited" — it
# is "nobody has said", which is why nothing here guesses.
def prompt_limit(provider: str) -> int:
    """Characters this engine has been declared to accept, or 0."""
    p = all_providers().get(provider) or {}
    try:
        return max(0, int(p.get("prompt_limit") or 0))
    except (TypeError, ValueError):
        return 0


def _require_prompt_fits(provider: str, prompt: str) -> None:
    """Refuse before the spend, in the same voice as every other gate.

    Stated with both numbers and with what to do, because a limit that
    only says "too long" leaves the user guessing at how much to cut —
    and the honest answer is usually to cut nothing and raise the limit."""
    cap = prompt_limit(provider)
    n = len(str(prompt or ""))
    if not cap or n <= cap:
        return
    label = (all_providers().get(provider) or {}).get("label", provider)
    raise GenerationError(
        f"This prompt is {n:,} characters and {label} is set to accept "
        f"{cap:,}. Nothing has been spent. Either shorten the prompt on this "
        f"panel, or raise the engine's stated limit under Settings → Engines "
        f"& keys if it actually accepts more.")


def sends_plates(provider: str) -> bool:
    """Does this engine put the reference IMAGES in front of the image
    model? Connector models declare it as `refs`; a custom engine speaks the
    OpenAI Images API, which means images.edit, which means yes."""
    p = all_providers().get(provider) or {}
    if "plates" in p:
        return bool(p["plates"])
    if "refs" in p:
        return bool(p["refs"])
    return True
DEFAULT_PROVIDER = "gemini"


def custom_engines() -> list[dict]:
    """User-added image engines (Settings → Engines & keys). The contract:
    the endpoint must speak the OpenAI Images API (images.generate /
    images.edit) at its base_url with the given key and model. Stored in
    data/settings.json under custom_engines."""
    out = []
    for e in load_settings().get("custom_engines", []):
        if e.get("id") and e.get("api_key") and e.get("model"):
            out.append(e)
    return out


def debug_tools_enabled() -> bool:
    """Debug tools exist only where the OWNER runs the app: the env flag
    is set on the user's own machines and, for cloud studios, by the
    provisioner only on workspaces whose purchase email is in the store's
    OWNER_EMAILS. Customers never see the tab, the endpoints, or the
    mock provider (user ruling 2026-08-03: linked to my account)."""
    import os
    return bool(os.environ.get("SCREENBOARD_DEBUG_TOOLS"))


def mock_enabled() -> bool:
    """Debug tools → Mock engine: the whole pipeline at zero cost."""
    return debug_tools_enabled() and bool(load_settings().get("debug_mock"))


def all_providers() -> dict:
    """Built-in engines plus every OpenAI image model the user's key can use
    (ids 'openai:<model>'), plus every user-added one (ids 'custom:<id>'),
    plus every ENABLED connector model (ids 'or:<id>' / 'fal:<id>'),
    plus the mock engine while the debug toggle is on."""
    providers = dict(PROVIDERS)
    key = openai_key()
    offered = openai_models.usable(key)
    if offered is not None:
        # "openai" is GPT Image 2: the default, and what every older take says.
        if OPENAI_MODEL not in offered:
            del providers["openai"]
        if OPENAI_CHAT_IMAGE_MODEL not in openai_models.listed(key):
            del providers["openai-chat"]
        for m in offered:
            if m != OPENAI_MODEL:
                providers[f"openai:{m}"] = {
                    "model": m, "label": f"{openai_models.label(m)} (OpenAI)",
                    "plates": True, "edits": True}
    for e in custom_engines():
        providers[f"custom:{e['id']}"] = {
            "model": e["model"], "label": e.get("label") or e["id"],
            # C9 — what this endpoint's owner says it accepts, if they
            # said. Absent means nobody has, and nothing is checked.
            "prompt_limit": e.get("prompt_limit") or 0,
            "custom": True}
    try:
        from . import connectors as cx
        for m in cx.enabled_records():
            providers[m["id"]] = {
                "model": m["provider_model_id"], "label": m["label"],
                "connector": m["connector"], "refs": m.get("refs"),
                "max_px": m.get("max_px"), "price": m.get("price_per_image"),
                "aspect_enum": m.get("aspect_enum"), "task": m.get("task"),
                "status": m.get("status")}
    except Exception:
        pass  # a corrupt connectors file must never hide the built-ins
    if mock_enabled():
        providers[mockflow.PROVIDER_ID] = {
            "model": mockflow.MODEL_NAME, "label": mockflow.LABEL,
            "mock": True}
    return providers


def openai_key() -> str:
    return (load_settings().get("openai_api_key", "").strip()
            or env_key("OPENAI_API_KEY"))


def openai_image_model(provider: str) -> str:
    """The OpenAI model behind a provider id, or "" when it is not one that
    OpenAI's Images API serves directly."""
    if provider == "openai":
        return OPENAI_MODEL
    return provider[7:] if provider.startswith("openai:") else ""


def can_edit(provider: str) -> bool:
    """Can it change part of a picture, or redraw one from itself?"""
    return bool(all_providers().get(provider, {}).get("edits"))


_ASKING = threading.Lock()
_no_answer: dict[str, float] = {}     # key -> when asking last failed


def refresh_openai_models() -> None:
    """Ask OpenAI which models this key can use, when the answer is missing or
    old. It costs nothing. A first answer is waited for, a newer one is not,
    and one that does not come changes nothing."""
    import os
    key = openai_key()
    if not key or os.environ.get("SCREENBOARD_OFFLINE") or openai_models.is_fresh(key) \
            or time.time() - _no_answer.get(key, 0) < 600:
        return

    def ask():
        with _ASKING:
            if openai_models.is_fresh(key) or time.time() - _no_answer.get(key, 0) < 600:
                return
            try:
                list_openai_models()
            except Exception:
                _no_answer[key] = time.time()
    if openai_models.listed(key) is None:
        ask()
    elif not _ASKING.locked():
        threading.Thread(target=ask, daemon=True).start()


def list_openai_models(key: str = "") -> list[str]:
    """Ask now. An unsaved `key` is only proved: what it can use is not kept."""
    client = _openai_client(timeout_s=8.0, key=key).with_options(max_retries=0)
    ids = [m.id for m in client.models.list()]
    if not key:
        openai_models.remember(openai_key(), ids)
    return ids


def suppressed_engines() -> set[str]:
    """The engines with a key on disk that this session won't look at."""
    import os
    if not os.environ.get("SCREENBOARD_NO_KEYS"):
        return set()
    raw = _raw_settings()
    return {pid for pid, field in (("gemini", "gemini_api_key"),
                                   ("openai", "openai_api_key"),
                                   ("openai-chat", "openai_api_key"),
                                   ("anthropic", "anthropic_api_key"))
            if str(raw.get(field, "")).strip()}


def engine_credentials() -> dict:
    """Which engines hold a credential, and where it came from.

    THE single source for this fact. `/api/settings` renders its `engines`
    block from it, the header dots derive from that, and `capability()`
    below answers "can this role run" with it. Before 2026-08-18 the same
    question was computed inline in the settings route, again per-role for
    the dots, and a fourth time in the client as `anyCred` — which is how a
    keyless install could show a control panel on one screen and a setup
    form on another.

    Honest status only: `configured` says where a key came from; it never
    claims the key WORKS. `last_test` is the persisted outcome of the
    user's own Test click.

    And a test result NEVER outlives the credential it tested (2026-08-26).
    `engine_tests` is stored in settings.json and persists; the credential
    can stop being visible to a process without the file changing — the
    dev loop blanks stored keys unless `--keys` is passed, and does it by
    making this process unable to see them rather than by editing
    anything. So the Settings page showed `LAST TEST PASS 2026-08-16`
    beside an engine this process holds no key for, and the honest reading
    of that screen is "connected". The user's reading of it was "it is not
    connecting to GPT auth even though tests ok before", which is the same
    screen read correctly.

    A PASS for a key nobody can see is the same fault as a take badge
    naming a framing that was not in its prompt: a record describing an
    intention rather than the present fact.
    """
    import os
    s = load_settings()
    tests = s.get("engine_tests", {})
    # WHICH engines have a key on disk that this process is refusing to
    # look at. `load_settings()` has already blanked them, so every reader
    # downstream sees an install with no credential and says so — and the
    # user is sent to Settings to add a key that is sitting there saved
    # (2026-08-16 as a stale PASS badge; again 2026-09-01 as "my api key
    # is not saving"). Reported per engine, so a row can say what is
    # actually true of it rather than "Authenticate".
    suppressed = suppressed_engines()

    def test_of(pid: str, configured: bool):
        t = tests.get(pid)
        if not t or configured:
            return t
        # Kept, not dropped — when it ran and what it said is still worth
        # reading. Marked, so nothing downstream can mistake it for the
        # state of a credential that is not here.
        return {**t, "stale": True,
                "stale_why": "no credential is visible to this process — "
                             "the key was there when this ran"}

    gkey = s.get("gemini_api_key", "")
    okey = s.get("openai_api_key", "")
    genv = env_key("GEMINI_API_KEY")
    oenv = env_key("OPENAI_API_KEY")
    gemini_src = "settings" if gkey else ("env" if genv else None)
    openai_src = "settings" if okey else ("env" if oenv else None)
    # One key, one test: ChatGPT and the image models share it.
    tests = {"openai-chat": tests.get("openai"), **tests}

    eng = {
        "gemini": {"configured": bool(gemini_src), "source": gemini_src,
                   "last_test": test_of("gemini", bool(gemini_src)),
                   "suppressed": "gemini" in suppressed},
        "openai": {"configured": bool(openai_src), "source": openai_src,
                   "last_test": test_of("openai", bool(openai_src)),
                   "suppressed": "openai" in suppressed},
        "openai-chat": {"configured": bool(openai_src), "source": openai_src,
                        "last_test": test_of("openai-chat", bool(openai_src)),
                        "suppressed": "openai-chat" in suppressed},
    }
    for pid in all_providers():
        if pid.startswith("openai:"):
            eng[pid] = dict(eng["openai"])     # one key, one test
    if mock_enabled():
        # The debug dry-run engine: always "configured" while the toggle is
        # on — it has no key and no test because it never calls anything.
        eng["mock"] = {"configured": True, "source": "debug", "last_test": None}
    for e in custom_engines():
        pid = f"custom:{e['id']}"
        eng[pid] = {"configured": True, "source": "settings",
                    "last_test": tests.get(pid)}
    if str(s.get("anthropic_api_key", "")).strip():
        # A narrative credential, carried in the same block and the same
        # honest-status grammar as the image engines.
        eng["anthropic"] = {"configured": True, "source": "settings",
                            "last_test": tests.get("anthropic"),
                            "suppressed": False}
    elif "anthropic" in suppressed:
        eng["anthropic"] = {"configured": False, "source": None,
                            "last_test": test_of("anthropic", False),
                            "suppressed": True}
    return eng


# Engines that serve the NARRATIVE role (research passes, bible drafting).
# The image role is everything else — the two roles fail separately and a
# studio can be able to run one and not the other.
NARRATIVE_ENGINES = ("openai", "gemini", "anthropic")


def capability() -> dict:
    """Can this install actually RUN each AI role?

    A credential that failed its own test is NOT usable — telling someone
    to connect an engine when they have one that is failing sends them to
    the wrong fix, so `failed` distinguishes the two and the copy differs.

    `any_credential` is the weaker question the Settings page asks (is
    there anything here at all), and deliberately excludes the mock engine:
    the debug dry-run makes the pipeline RUNNABLE without making the
    install CONFIGURED, and the setup form must still appear for its owner.
    """
    eng = engine_credentials()

    def live(pid: str) -> bool:
        e = eng.get(pid)
        if not e or not e["configured"]:
            return False
        return (e.get("last_test") or {}).get("ok") is not False

    def configured(pid: str) -> bool:
        return bool(eng.get(pid, {}).get("configured"))

    from . import narrative
    mock = mock_enabled()

    narr = [p for p in NARRATIVE_ENGINES if live(p)]
    narr_configured = [p for p in NARRATIVE_ENGINES if configured(p)]
    if narrative.usable("openrouter"):
        narr.append("openrouter")
        narr_configured.append("openrouter")

    # A key can be connected and not have a given image model.
    offered = all_providers()
    image = [p for p in eng if p in offered and p != "mock" and live(p)]
    image_configured = [p for p in eng
                        if p in offered and p != "mock" and configured(p)]
    # A connector's models run while its account does.
    from . import model_choice
    accs = model_choice.accounts()
    for p in offered:
        if p.startswith(("or:", "fal:")):
            st = accs[model_choice.account_of(p)]["state"]
            image += [p] if st in model_choice.RUNS else []
            image_configured += [p] if st != "gone" else []

    if mock:
        narr.append("mock")
        image.append("mock")

    connected = False
    try:
        from . import connectors as cx
        connected = any(cx.connector_public(cid)["status"] != "NOT_CONNECTED"
                        for cid in cx.REGISTRY)
    except Exception:
        pass  # a corrupt connectors file must never hide a real key

    # `usable` is about the model that was CHOSEN (rule 46): another account
    # that works does not make this job runnable. `engines` is every one that
    # could be picked. `why` and `account` say what to fix.
    def job(name: str, engines: list, configured: list) -> dict:
        m = model_choice.now(name)
        return {"usable": bool(model_choice.runs(name)), "engines": sorted(set(engines)),
                "failed": m["state"] == "refused" or bool(configured) and not engines,
                "why": model_choice.why(name),
                "account": m["account"] if m["state"] in ("refused", "gone") else ""}

    return {
        "narrative": job("text", narr, narr_configured),
        "image": job("image", image, image_configured),
        "any_credential": bool(
            [p for p in eng if p != "mock" and eng[p]["configured"]] or connected),
        # The dev loop blanks stored credentials so a mis-click cannot
        # spend (SCREENBOARD_NO_KEYS). Without this flag the app reports
        # the same shape as a genuinely un-configured install, and every
        # surface then tells the user to go and add the key they can see
        # already saved in Settings — which is what happened
        # (user, 2026-09-01: "I added key and cant access the screenplay
        # tab"). A gate must name the condition it is actually enforcing.
        "keys_suppressed": bool(os.environ.get("SCREENBOARD_NO_KEYS")),
    }


def _custom_engine(provider: str) -> dict:
    eng = next((e for e in custom_engines()
                if f"custom:{e['id']}" == provider), None)
    if eng is None:
        raise GenerationError(f"unknown custom engine: {provider}")
    return eng

DEFAULT_BOARD_TYPE = "LOCATION"  # legacy specs predate types; they behaved as location boards

IMAGE_SIZES = {"1K", "2K", "4K"}

# Aspect catalog — the single source of truth for every ratio the app
# offers. `id` is the exact string stored on candidate records; film
# formats carry their names into the dropdowns. Per-engine support follows
# each API's real contract: Gemini accepts a fixed enum; the OpenAI Images
# API takes arbitrary pixel dimensions (so GPT Image 2 and custom engines
# render everything); the ChatGPT pipeline's image tool has exactly three
# presets — it never silently approximates anymore.
ASPECT_CATALOG = [
    {"id": "2.55:1", "label": "CinemaScope (1953) — 2.55:1"},
    {"id": "2.39:1", "label": "Scope — 2.39:1"},
    {"id": "21:9",   "label": "21:9 — ultrawide"},
    {"id": "16:9",   "label": "16:9 — HD"},
    {"id": "3:2",    "label": "VistaVision — 3:2"},
    {"id": "1.37:1", "label": "Academy — 1.37:1"},
    {"id": "4:3",    "label": "4:3"},
    {"id": "1:1",    "label": "1:1 — square"},
    {"id": "3:4",    "label": "3:4"},
    {"id": "2:3",    "label": "2:3"},
    {"id": "9:16",   "label": "9:16 — tall"},
]
ASPECT_RATIOS = {a["id"] for a in ASPECT_CATALOG}
GEMINI_RATIOS = {"21:9", "16:9", "3:2", "4:3", "5:4", "1:1", "4:5", "3:4",
                 "2:3", "9:16"}  # the API's fixed enum
CHAT_RATIOS = {"1:1", "3:2", "2:3"}  # the image tool's three true presets

MAX_REFERENCE_IMAGES = 14


def aspect_value(aspect_ratio: str) -> float:
    w, h = (float(x) for x in aspect_ratio.split(":"))
    return w / h


def aspect_catalog() -> list[dict]:
    """Catalog rows with decimal value and the provider ids that can
    genuinely render each ratio — the UI greys the rest."""
    providers = all_providers()
    out = []
    for a in ASPECT_CATALOG:
        engines = []
        for pid in providers:
            if pid == "gemini":
                ok = a["id"] in GEMINI_RATIOS
            elif pid == "openai-chat":
                ok = a["id"] in CHAT_RATIOS
            elif pid.startswith(("or:", "fal:")):
                # A connector model with a stated aspect enum keeps it;
                # one without is treated as arbitrary, judged at render.
                enum = providers[pid].get("aspect_enum")
                ok = a["id"] in enum if enum else True
            else:  # openai + custom engines: arbitrary pixel sizes
                ok = True
            if ok:
                engines.append(pid)
        out.append({**a, "value": round(aspect_value(a["id"]), 4),
                    "engines": engines})
    return out

CANDIDATE_STATUSES = {"CANDIDATE", "APPROVED", "REJECTED"}


class GenerationError(Exception):
    pass

# Content-policy refusals are a stated condition, not a raw error blob
# (user ruling 2026-08-02, after a legitimate scene — an overdose tableau
# from the screenplay — was refused). The app never routes around a
# provider's safety system; it explains the refusal and the craft answer.
_SAFETY_MARKS = ("safety system", "content policy", "content_policy",
                 "safety_violations", "blocked by", "responsible ai",
                 "prohibited_content", "moderation")


def _wrap_engine_error(engine: str, e: Exception) -> "GenerationError":
    msg = str(e)
    if any(m in msg.lower() for m in _SAFETY_MARKS):
        return GenerationError(
            f"ENGINE REFUSED — CONTENT POLICY: {engine} declined to render "
            f"this panel's content. This is the provider's safety system, "
            f"not an app error, and it cannot be bypassed. The craft answer "
            f"is usually to restage the panel — imply the sensitive element "
            f"rather than inventory it — or try a different engine, whose "
            f"policy line may differ. Provider said: {msg[:300]}")
    return GenerationError(f"{engine} generation failed: {e}")



# --------------------------------------------------------------- style bible

def load_style_bible() -> str:
    """The Art Direction Bible is the single source of truth; the legacy
    data/style_bible.md condensation is a per-project fallback. There is
    deliberately NO template default (director's ruling 2026-08-01):
    every production's rendering style is set by its own Cinematography
    and Rendering content — an empty return is a stated upstream gap,
    never silently painted over with another film's art direction."""
    text = bible.load_text()
    if text:
        return text
    p = paths.DATA / "style_bible.md"
    if p.exists():
        return p.read_text(encoding="utf-8")
    return ""


def save_style_bible(text: str) -> None:
    bible.save_text(text)


# ------------------------------------------------------ project negatives
#
# `rejection_lessons.json` and its add/remove/load trio were deleted on
# 2026-08-17 (adversarial review F2). They were read by the prompt
# compiler, the breakdown instructions, the dashboard and the stage
# summary — and nothing in the app ever wrote them. The only writers were
# two routes with no caller, so the file was never created, the PROJECT
# LESSONS LEARNED block never appeared in a prompt, and the stage summary
# reported a count that was structurally always zero.
#
# Rejection reasons were never lost: archive_feedback / carried_feedback /
# rejection_feedback are real, per-panel, and ride every future prompt for
# that panel as DIRECTOR'S CORRECTIONS. That mechanism does this job
# honestly, which is why the empty scaffolding beside it could go.

def project_negatives() -> list[str]:
    """Project-wide negative constraints — the prohibited inventions
    recorded in `project_state.json`.

    The user changes the list in the Art Bible (`design.set_prohibited`). It
    is a standing rule for the whole production, so it is set by a person and
    never grown from single rejections. Per-panel corrections are a separate
    mechanism (rejection_feedback).
    """
    out: list[str] = []
    if paths.PROJECT_STATE.exists():
        state = json.loads(paths.PROJECT_STATE.read_text(encoding="utf-8"))
        out.extend(str(x) for x in state.get("prohibited_inventions", []))
    seen: set[str] = set()
    return [x for x in out if not (x.casefold() in seen or seen.add(x.casefold()))]


# ------------------------------------------------------------------ settings

# Every credential in settings.json is wrapped on the way out and unwrapped
# on the way in (2026-08-23 audit). This is the ONLY place either happens —
# paths.SETTINGS is touched in exactly these two functions, which is what
# made at-rest encryption a small change rather than a refactor. Callers
# see plain strings and are unaware, by design.
_SECRET_FIELDS = ("gemini_api_key", "openai_api_key", "anthropic_api_key")


def _map_secrets(settings: dict, fn) -> dict:
    """Apply fn to every credential, in place, including the ones nested in
    the custom-engine registry — a user-added engine's key is exactly as
    sensitive as the three first-class ones and was the likelier leak in
    the audit."""
    for f in _SECRET_FIELDS:
        if isinstance(settings.get(f), str) and settings[f]:
            settings[f] = fn(settings[f])
    engines = settings.get("custom_engines")
    if isinstance(engines, list):
        for e in engines:
            if isinstance(e, dict) and isinstance(e.get("api_key"), str) and e["api_key"]:
                e["api_key"] = fn(e["api_key"])
    return settings


def env_key(name: str) -> str:
    """A credential from the ENVIRONMENT, honouring the dev key-guard.

    `_no_keys` blanked only STORED settings; every env read went straight
    to os.environ, so a server started with SCREENBOARD_NO_KEYS=1 but
    without dev.py (which also blanks the env vars) still found a shell's
    OPENAI_API_KEY and sent real renders (found 2026-10-16: an unattended
    world build reached OpenAI under the guard; the key was invalid, so
    nothing was spent). One door for every env credential, and the guard
    closes it."""
    if os.environ.get("SCREENBOARD_NO_KEYS"):
        return ""
    return os.environ.get(name, "").strip()


def _no_keys(settings: dict) -> dict:
    """Honour SCREENBOARD_NO_KEYS by blanking every stored credential.

    ┌─ READ THIS BEFORE DIAGNOSING A CREDENTIAL ─────────────────────────┐
    │ This is the single most misleading thing in the codebase. It makes │
    │ a FULLY CONFIGURED install indistinguishable from an empty one,    │
    │ and has produced the same false diagnosis on three separate days:  │
    │ 2026-08-16 ("not connecting to GPT auth even though tests ok"),    │
    │ 2026-08-31, 2026-09-01 ("my api key is not saving"). The key was   │
    │ saved every time.                                                  │
    │                                                                    │
    │ Ask the app, do not read the file and do not guess:                │
    │   curl -s localhost:8080/api/state | grep -o '"keys_suppressed":[a-z]*'
    │                                                                    │
    │ Every surface this changes is listed in CLAUDE.md → "The dev       │
    │ key-guard". Fixing one of them is not fixing the symptom — that    │
    │ mistake was made on 2026-09-01, when a credential row was taught   │
    │ to say "key saved, hidden" and never rendered because `anyCred`    │
    │ sends the page to a different renderer first.                      │
    └────────────────────────────────────────────────────────────────────┘


    The dev loop promises "it blanks the API keys — a dev loop that can
    spend money on a mis-click is not a dev loop", and it kept that promise
    only for the ENVIRONMENT. Stored settings win over the environment
    here, so an install whose settings.json holds a key could render, and
    spend, with the guard nominally on (found 2026-08-24, about to be
    relied on). Nothing is written: the file keeps its keys, this process
    simply cannot see them.
    """
    if not os.environ.get("SCREENBOARD_NO_KEYS"):
        return settings
    return _map_secrets(copy.deepcopy(settings), lambda _v: "")


def _raw_settings() -> dict:
    """Settings as stored, guard and decryption bypassed.

    ONLY for asking "is there a key on disk that this process is hiding".
    It must never be a way to read a credential the guard is refusing —
    callers get the KEYS, never the values.
    """
    for p in (paths.SETTINGS, paths.HOME / "data" / "settings.json"):
        if p.exists():
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                return {}
    return {}


def load_settings() -> dict:
    """Settings (API keys, engines, preferences) are INSTALL-level — they
    follow the user across projects. Pre-multi-project installs kept them
    in data/settings.json; that copy is read until the first save moves
    them to the install home."""
    if paths.SETTINGS.exists():
        try:
            raw = json.loads(paths.SETTINGS.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            # A corrupt file must not brick every route — set it aside
            # (nothing is destroyed) and present a fresh, stated blank.
            paths.SETTINGS.replace(paths.SETTINGS.with_suffix(".json.corrupt"))
            return {}
        return _map_secrets(_no_keys(raw), secrets_at_rest.unprotect)
    legacy = paths.HOME / "data" / "settings.json"  # pre-multi-project home
    if legacy.exists():
        return _map_secrets(
            _no_keys(json.loads(legacy.read_text(encoding="utf-8"))),
            secrets_at_rest.unprotect)
    return {}


def _keep_hidden(settings: dict) -> dict:
    raw = _raw_settings()
    for f, v in raw.items():
        if f.endswith("_api_key") and v and not settings.get(f):
            settings[f] = secrets_at_rest.unprotect(v)
    had = {e.get("id"): e.get("api_key") for e in raw.get("custom_engines") or []
           if isinstance(e, dict)}
    for e in settings.get("custom_engines") or []:
        if not e.get("api_key") and had.get(e.get("id")):
            e["api_key"] = secrets_at_rest.unprotect(had[e["id"]])
    return settings


def save_settings(settings: dict) -> None:
    # Atomic — a truncated settings.json would 500 every route, including
    # the Settings page the user would need to repair it.
    paths.ensure_dirs()
    # Under the dev key-guard this process holds blanks where the keys are.
    # Saving a choice must not write those blanks over the keys (2026-12-30).
    if os.environ.get("SCREENBOARD_NO_KEYS"):
        settings = _keep_hidden(copy.deepcopy(settings))
    # Deep-copied first: callers hold this dict and must keep seeing plain
    # values. Wrapping in place handed one caller ciphertext as a key.
    store._atomic_write_json(
        paths.SETTINGS,
        _map_secrets(copy.deepcopy(settings), secrets_at_rest.protect))


def rewrap_settings_at_rest() -> dict:
    """Migration, run at boot — never offered as a button. Reads through
    the unwrap, writes back through the wrap, so a plaintext file left by
    any earlier version becomes wrapped once and stays that way."""
    if not secrets_at_rest.status()["wrapped"] or not paths.SETTINGS.exists():
        return {"rewrapped": 0, "scheme": secrets_at_rest.scheme()}
    try:
        raw = json.loads(paths.SETTINGS.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {"rewrapped": 0, "scheme": secrets_at_rest.scheme()}
    plain = [v for v in _collect_secrets(raw) if not secrets_at_rest.is_wrapped(v)]
    if not plain:
        return {"rewrapped": 0, "scheme": secrets_at_rest.scheme()}
    save_settings(load_settings())
    return {"rewrapped": len(plain), "scheme": secrets_at_rest.scheme()}


def _collect_secrets(settings: dict) -> list:
    out = [settings[f] for f in _SECRET_FIELDS
           if isinstance(settings.get(f), str) and settings[f]]
    for e in settings.get("custom_engines") or []:
        if isinstance(e, dict) and isinstance(e.get("api_key"), str) and e["api_key"]:
            out.append(e["api_key"])
    return out


def _client(timeout_ms: int = 300_000, key: str = ""):
    import os
    from google import genai
    key = (key or "").strip() or (load_settings().get("gemini_api_key", "").strip()
           or env_key("GEMINI_API_KEY")
           or env_key("GOOGLE_API_KEY"))
    if not key:
        raise GenerationError(
            "Google isn’t connected. Connect it in Settings, Models.")
    return genai.Client(api_key=key, http_options={"timeout": timeout_ms})


def _openai_client(timeout_s: float = 300.0, key: str = "", retries: int = 2):
    """`key` lets a caller verify a credential WITHOUT storing it first —
    the Test button's whole job (user 2026-08-20). Everything else passes
    nothing and reads the studio's own. Whatever makes a picture passes
    retries=0 and waits longer: a slow one asked for again by itself is paid
    for again, and one given up on is paid for and lost."""
    import os
    from openai import OpenAI
    key = (key or "").strip() or openai_key()
    if not key:
        raise GenerationError(
            "OpenAI isn’t connected. Connect it in Settings, Models.")
    return OpenAI(api_key=key, timeout=timeout_s, max_retries=retries)


NOT_A_KEY = "That is not a valid key."

# How each provider says "I do not recognise this key". 401 is the
# standard; Gemini answers 400 and names it in the body instead.
_KEY_REFUSED_MARKS = ("API_KEY_INVALID", "API key not valid", "invalid_api_key",
                      "Incorrect API key", "invalid x-api-key",
                      "authentication_error")


def malformed_key(key: str) -> bool:
    """No provider issues a key with whitespace or non-ASCII in it. A value
    like that is something else pasted by mistake — on 2026-10-04 it was
    the previous error message, still on the clipboard — and sending it to
    a provider only earns a raw 401 that echoes it back."""
    k = (key or "").strip()
    return bool(k) and (bool(re.search(r"\s", k)) or not k.isascii())


def key_refused(err: BaseException) -> bool:
    """The provider answered, and its answer was that the key is not one it
    issued — as opposed to a network failure, a missing model or a quota,
    which are not the key's fault and keep their own messages."""
    seen = 0
    while err is not None and seen < 5:
        if 401 in (getattr(err, "status_code", None), getattr(err, "code", None)):
            return True
        if any(m in str(err) for m in _KEY_REFUSED_MARKS):
            return True
        err, seen = err.__cause__ or err.__context__, seen + 1
    return False


def provider_display_name(provider: str) -> str:
    if provider.startswith("custom:"):
        try:
            return _custom_engine(provider).get("label") or provider[7:]
        except Exception:
            return provider[7:]
    return {"openai": "OpenAI", "openai-chat": "OpenAI", "gemini": "Gemini",
            "anthropic": "Anthropic", "fal": "fal.ai"}.get(provider, provider)


def test_server(eng: dict) -> str:
    """Reach the user's own server with its key. It need not be saved."""
    from openai import NotFoundError, OpenAI
    client = OpenAI(api_key=eng["api_key"], base_url=eng["base_url"],
                    timeout=20.0, max_retries=0)
    try:
        return getattr(client.models.retrieve(eng["model"]), "id", eng["model"])
    except Exception as e:
        if key_refused(e):
            raise
        # Not every OpenAI-compatible server has a list of models. Reaching
        # it and being let in is what matters, so "no such page" will do.
        try:
            client.models.list()
        except NotFoundError:
            pass
        return eng["model"]


def test_connection(provider: str = DEFAULT_PROVIDER, key: str = "") -> dict:
    """`key` proves a credential the studio has not saved. Testing must
    not mutate: writing the key first made a credential EXIST before the
    user had agreed to keep it — which advanced the first-run walkthrough
    on Test, and left the key behind after Cancel (user 2026-08-20)."""
    if provider == "anthropic":
        # Narrative-only credential (F6 backend): the models list proves
        # the key without spending a token.
        from . import narrative
        try:
            model = narrative.anthropic_test(key=key)
        except narrative.NarrativeError as e:
            raise GenerationError(str(e)) from e
        return {"ok": True, "provider": "anthropic", "model": model}
    if provider == "fal" and key:
        from . import connectors as cx
        try:
            cx.fal_probe(key)
        except urllib.error.HTTPError as e:
            # fal says 403 where the others say 401.
            raise KeyRefused(f"fal.ai refused the key ({e.code})") from e
        return {"ok": True, "provider": "fal", "model": "fal.ai"}
    # A key is proved by its account, whichever models that account offers.
    if provider != "openai" and provider not in all_providers():
        raise GenerationError(f"unknown provider: {provider}")
    if provider.startswith("custom:"):
        return {"ok": True, "provider": provider,
                "model": test_server(_custom_engine(provider))}
    if provider.startswith(("or:", "fal:")):
        from . import connectors as cx
        rec = next((m for m in cx.enabled_records() if m["id"] == provider), None)
        if rec is None:
            raise GenerationError(f"unknown provider: {provider}")
        pub = cx.sync(rec["connector"])
        if pub["status"] != "SYNCED":
            raise GenerationError(
                f"{pub['label']}: {pub['status']} — "
                f"{pub['last_error'].get('detail', 'see Settings')}")
        return {"ok": True, "provider": provider, "model": rec["provider_model_id"]}
    if provider in ("openai", "openai-chat"):
        if provider == "openai":
            # The list proves the key whichever models it can use, and keeps
            # the app's own list of them up to date.
            list_openai_models(key)
            return {"ok": True, "provider": provider, "model": "OpenAI"}
        client = _openai_client(timeout_s=20.0, key=key)
        model = client.models.retrieve(OPENAI_CHAT_MODEL)
        return {"ok": True, "provider": provider,
                "model": getattr(model, "id", OPENAI_CHAT_MODEL)}
    client = _client(timeout_ms=20_000, key=key)
    model = client.models.get(model=MODEL)
    return {"ok": True, "provider": "gemini", "model": getattr(model, "name", MODEL)}


# ------------------------------------------------------------ prompt compile

def _feedback_archive_path() -> Path:
    return paths.DATA / "feedback_archive.json"


def _note_date(row: dict) -> str:
    """When the user said it. Not when the take was made, and not when it
    was deleted: neither makes an old note the newest one."""
    return str(row.get("noted_at") or row.get("archived_at")
               or row.get("updated_at") or row.get("created_at") or "")


@store.writes
def archive_feedback(spec_id: str, panel_id: str, reason: str, source: str,
                     retired: bool = False, noted_at: str = "") -> None:
    """Preserve a rejection directive when its candidate record is deleted —
    institutional memory must outlive the image file. The retired flag
    survives too (found 2026-08-13: deleting a take whose note was retired
    silently resurrected the note as a live correction).

    The same words said twice are one note. Saying them again when that note
    was stopped turns it back on."""
    reason = (reason or "").strip()
    if not reason:
        return
    p = _feedback_archive_path()
    items = json.loads(p.read_text(encoding="utf-8")) if p.exists() else []
    base = revisions.base_of(spec_id)
    same = next((i for i in items if i["base"] == base and i["panel_id"] == panel_id
                 and i["reason"].casefold() == reason.casefold()), None)
    if same is not None:
        if not same.get("feedback_retired") or retired:
            return
        same.update(feedback_retired=False, noted_at=noted_at or store.utcnow())
    else:
        items.append({"base": base, "panel_id": panel_id, "reason": reason,
                      "source": source, "archived_at": store.utcnow(),
                      "noted_at": noted_at or store.utcnow(),
                      "feedback_retired": bool(retired)})
    paths.ensure_dirs()
    store._atomic_write_json(p, items)


@store.writes
def forget_feedback(base: str) -> None:
    """The breakdown is gone, and what was asked of its takes with it."""
    p = _feedback_archive_path()
    items = store._read_json(p, [])
    left = [i for i in items if i.get("base") != base]
    if len(left) != len(items):
        store._atomic_write_json(p, left)


def _archived(items: list[dict], spec_id: str, source: str) -> dict | None:
    base = revisions.base_of(spec_id)
    return next((i for i in items if i.get("source") == source
                 and i.get("base") == base), None)


def archived_note(spec_id: str, source: str) -> dict | None:
    """One note that stands on its own, or that a deleted take left behind."""
    p = _feedback_archive_path()
    return _archived(json.loads(p.read_text(encoding="utf-8")), spec_id,
                     source) if p.exists() else None


@store.writes
def set_archived_intake(spec_id: str, source: str, intake: dict) -> None:
    p = _feedback_archive_path()
    items = json.loads(p.read_text(encoding="utf-8"))
    _archived(items, spec_id, source)["correction_intake"] = intake
    store._atomic_write_json(p, items)


@store.writes
def save_note(spec_id: str, panel_id: str, note: str, from_candidate: str = "") -> None:
    """Keep what the user asked for so every new take of this panel follows
    it. On a rejected take with no reason yet it becomes the reason, which is
    what the suggestions read. Otherwise it stands on its own (NOTE-0001)."""
    note = (note or "").strip()
    if not note:
        return
    said = next((i for i in carried_feedback(spec_id) if i["panel_id"] == panel_id
                 and i["reason"].strip().casefold() == note.casefold()), None)
    if said:
        if said["retired"]:
            retire_feedback(said["spec_id"] or spec_id, said["source"], False)
        return
    take = get_candidate(spec_id, from_candidate) if from_candidate else None
    if (take and take.get("status") == "REJECTED" and take.get("panel_id") == panel_id
            and not str(take.get("status_reason", "")).strip()):
        now = store.utcnow()
        take.update(status_reason=note, noted_at=now, updated_at=now,
                    feedback_retired=False)
        store._atomic_write_json(_spec_board_dir(spec_id) / f"{from_candidate}.json", take)
        return
    archive_feedback(spec_id, panel_id, note, store.next_counter("note_counter", "NOTE"))


def carried_feedback(spec_id: str) -> list[dict]:
    """Everything rejection_feedback() draws on, with provenance — live
    rejected takes AND archived notes from deleted takes. The rail renders
    THIS list, so what the user sees is exactly what carries (found
    2026-08-13: the rail read only live records, so deleting a take made
    its still-carrying note invisible and it looked destroyed)."""
    base = revisions.base_of(spec_id)
    items: list[dict] = []
    p = _feedback_archive_path()
    if p.exists():
        for i in json.loads(p.read_text(encoding="utf-8")):
            if i.get("base") == base and str(i.get("reason", "")).strip():
                items.append({"source": str(i.get("source", "")),
                              "panel_id": str(i.get("panel_id", "")),
                              "reason": str(i.get("reason", "")),
                              "retired": bool(i.get("feedback_retired")),
                              "archived": True, "spec_id": "",
                              "intake": i.get("correction_intake"),
                              "at": _note_date(i)})
    if paths.BOARDS_DIR.exists():
        for d in sorted(paths.BOARDS_DIR.iterdir()):
            if not d.is_dir() or revisions.base_of(d.name) != base:
                continue
            for r in list_candidates(d.name):
                if (r.get("status") == "REJECTED"
                        and str(r.get("status_reason", "")).strip()):
                    items.append({"source": str(r.get("candidate_id", "")),
                                  "panel_id": str(r.get("panel_id", "")),
                                  "reason": str(r.get("status_reason", "")),
                                  "retired": bool(r.get("feedback_retired")),
                                  # The revision that holds the take: the
                                  # edit, stop and delete routes need it.
                                  "archived": False, "spec_id": d.name,
                                  "intake": r.get("correction_intake"),
                                  "at": _note_date(r)})
    return sorted(items, key=lambda i: (i["at"], i["source"]), reverse=True)


@store.writes
def edit_feedback(spec_id: str, cand_id: str, reason: str) -> dict:
    """Rewrite a rejection note in place — on the live record, or on the
    archive rows a deleted take left behind. The note keeps carrying with
    its new words; the take's history and status are untouched."""
    reason = (reason or "").strip()
    if not reason:
        raise GenerationError(
            "an empty edit would erase the note — use its Delete verb to "
            "remove it deliberately.")
    touched = False
    record = get_candidate(spec_id, cand_id)
    if record is not None and str(record.get("status_reason", "")).strip():
        old = record["status_reason"]
        record["noted_at"] = _note_date(record)   # new words, same note
        record.pop("correction_intake", None)     # read from the old words
        record["status_reason"] = reason
        record["updated_at"] = store.utcnow()
        store._atomic_write_json(_spec_board_dir(spec_id) / f"{cand_id}.json", record)
        touched = True
    else:
        p = _feedback_archive_path()
        if p.exists():
            items = json.loads(p.read_text(encoding="utf-8"))
            for i in items:
                if i.get("source") == cand_id:
                    old = i.get("reason", "")
                    i["reason"] = reason
                    i.pop("correction_intake", None)
                    touched = True
            if touched:
                store._atomic_write_json(p, items)
    if not touched:
        raise KeyError(cand_id)
    store.append_approval_log(
        f"{cand_id} ({spec_id}) rejection note edited: "
        f"\"{str(old)[:80]}\" → \"{reason[:80]}\"")
    return {"candidate_id": cand_id, "reason": reason}


@store.writes
def delete_feedback(spec_id: str, cand_id: str) -> dict:
    """Remove a rejection note from every future prompt — an explicit,
    logged user act, never a side effect (user ruling 2026-08-13: notes
    are destroyed only by their own Delete verb). On a live record the
    note clears but the take, its REJECTED status, and its history stay;
    archive rows are removed."""
    touched = False
    record = get_candidate(spec_id, cand_id)
    if record is not None and str(record.get("status_reason", "")).strip():
        old = record["status_reason"]
        record["status_reason"] = ""
        record["updated_at"] = store.utcnow()
        store._atomic_write_json(_spec_board_dir(spec_id) / f"{cand_id}.json", record)
        touched = True
    else:
        p = _feedback_archive_path()
        if p.exists():
            items = json.loads(p.read_text(encoding="utf-8"))
            keep = [i for i in items if i.get("source") != cand_id]
            if len(keep) != len(items):
                old = "; ".join(i.get("reason", "") for i in items
                                if i.get("source") == cand_id)
                store._atomic_write_json(p, keep)
                touched = True
    if not touched:
        raise KeyError(cand_id)
    store.append_approval_log(
        f"{cand_id} ({spec_id}) rejection note DELETED by the user: "
        f"\"{str(old)[:120]}\" — no longer carried into any prompt.")
    return {"candidate_id": cand_id, "deleted": True}


def rejection_feedback(spec_id: str, panel_id: str) -> list[str]:
    """Directives from the user's rejections of this panel's earlier candidates,
    across all revisions of the same spec — from live candidate records plus the
    archive of deleted ones. These are corrections to FOLLOW — injected in their
    own prompt section, never under a never-include header."""
    base = revisions.base_of(spec_id)
    out: list[str] = []
    seen: set[str] = set()

    def add(reason: str) -> None:
        reason = (reason or "").strip()
        if reason and reason.casefold() not in seen:
            seen.add(reason.casefold())
            out.append(reason)

    # (date, source_id, reason) so corrections can be ORDERED newest-first
    # — the latest note is the director's current mind — and so a RETIRED
    # correction (satisfied or superseded, user 2026-08-08) stops carrying:
    # two live corrections can contradict ("get rid of the person" vs an
    # older "closer adherence to the reference" whose reference contains
    # the person), and permanence turned every stale note into a standing
    # counter-order.
    pairs: list[tuple[str, str, str]] = []
    p = _feedback_archive_path()
    if p.exists():
        for i in json.loads(p.read_text(encoding="utf-8")):
            if (i.get("base") == base and i.get("panel_id") == panel_id
                    and not i.get("feedback_retired")):
                pairs.append((_note_date(i), str(i.get("source", "")),
                              i.get("reason", "")))
    if paths.BOARDS_DIR.exists():
        for d in sorted(paths.BOARDS_DIR.iterdir()):
            if not d.is_dir() or revisions.base_of(d.name) != base:
                continue
            for r in list_candidates(d.name):
                if (r.get("status") == "REJECTED" and r.get("panel_id") == panel_id
                        and not r.get("feedback_retired")):
                    pairs.append((_note_date(r), str(r.get("candidate_id", "")),
                                  str(r.get("status_reason", ""))))
    for _, _, reason in sorted(pairs, key=lambda x: x[:2], reverse=True):
        add(reason)
    return out


_NOTES_HEAD = "DIRECTOR'S CORRECTIONS — PRIMARY RULES."
_NOTES_TAIL = "The DIRECTOR'S CORRECTIONS above are binding"


def _notes_head(feedback: list[str]) -> list[str]:
    return [f"{_NOTES_HEAD} The director asked for these changes after seeing "
            "earlier takes of this exact panel. Each is binding for this "
            "render and overrides ANY conflicting instruction elsewhere in "
            "this prompt:"] + _bullets(feedback) + [""]


def _notes_tail(feedback: list[str]) -> list[str]:
    return [f"{_NOTES_TAIL} and override anything in this prompt that "
            "conflicts with them. They are, again, in full:"] + _bullets(feedback)


def _bullets(feedback: list[str]) -> list[str]:
    # One line each: a blank line inside a note would end the block early.
    return ["- " + " ".join(x.split()) for x in feedback]


def refresh_notes(text: str, feedback: list[str]) -> str:
    """Put the notes in force now into a prompt the user saved. A saved
    prompt is used as written, so without this a note typed after saving
    reached nothing, and one the user stopped was still followed."""
    lines = text.splitlines()

    def put(start: str, block: list[str], otherwise: int) -> None:
        a = next((i for i, ln in enumerate(lines) if ln.startswith(start)), None)
        if a is None:
            a = b = otherwise
        else:
            b = a + 1
            while b < len(lines) and lines[b].startswith("- "):
                b += 1
            if start == _NOTES_HEAD and b < len(lines) and not lines[b].strip():
                b += 1
        lines[a:b] = block

    # The end first, so the start can still be found where it was.
    put(_NOTES_TAIL, _notes_tail(feedback) if feedback else [], len(lines))
    put(_NOTES_HEAD, _notes_head(feedback) if feedback else [], 0)
    return "\n".join(lines)


def _bible_haystack(spec: dict, panel: dict) -> str:
    """The panel's searchable text — what the bible selector reads it as.

    Its own function because two callers need the SAME string: the
    compiler that selects with it, and the report that says what the
    selection withheld. Two copies would drift, and the drift would be
    invisible — the report would describe a selection the render did not
    make."""
    return " ".join(str(x) for x in [
        spec.get("subject", ""), spec.get("render_intent", ""),
        panel.get("title", ""), panel.get("purpose", ""),
        " ".join(panel.get("required_objects", [])),
        " ".join(panel.get("forbidden_objects", [])),
    ])


def bible_selection(spec: dict, panel: dict) -> dict:
    """R1.2 — what this panel's prompt carries from the bible, and what it
    withheld, with reasons.

    A selector that silently drops a section takes canon out of a render
    and leaves nobody able to see it. That is the precise failure this
    week was made of, so the selection is reported before it is trusted.
    """
    sel = bible.character_selection(_bible_haystack(spec, panel))
    # `carry` is the subsection path, `lines` the bullet path — real
    # bibles use the second. One count, whichever shape the section is in,
    # so the report never reads "0 carried" beside six carried lines.
    return {"carried": len(sel["carry"]) + len(sel.get("lines") or []),
            "withheld": sel["withheld"],
            # R1.3 — unsure carries everything and says so. A panel that
            # names no character may still be about one: a hand, a
            # silhouette, a chair someone has just left. Losing the roster
            # is worse than carrying it.
            "unsure": sel["unsure"]}


def _style_context(spec: dict, panel: dict) -> str:
    """Bible sections that apply to this panel; falls back to the flat style
    bible text if the bible file is missing."""
    haystack = _bible_haystack(spec, panel)
    # Explicit per-spec selection is the governed path; absent fields fall
    # back to keyword inference inside render_context. A panel's own scope
    # (design_languages / environment) overrides the sheet's for that panel
    # only. Environments never infer — no scope means none carried.
    # A breakdown that says neither takes them from its location's world.
    from . import locations
    languages, environments = locations.look(spec, panel)
    language = bible.render_context(
        haystack,
        languages,
        spec.get("scene_lessons") if "scene_lessons" in spec else None,
        environments=environments,
    ) or load_style_bible().strip()
    if not language:
        # Backstop behind the breakdown gate: never render without the
        # production's own art direction, never substitute a template's.
        raise GenerationError(
            "no rendering language — save the Art Direction Bible "
            "(Production Design) before rendering")
    return language


# The production's canon is not the panel's to freeze (user-hit
# 2026-08-22, reproduced: "I can change the rendering style on the
# production design page, go to the panel page and render — I don't get
# the rendering style").
#
# A prompt saved onto a panel rides every take, which is right: it is the
# panel's own words about its own subject. But the editor opens on the
# COMPILED prompt, so saving after any edit freezes a copy of everything
# it contained. From then on that panel could never see a production
# change, and nothing said so.
#
# So the authored half stays exactly as written and the DERIVED blocks
# are re-applied at render time. There are TWO of them, which is the
# answer to "did you confirm every other anchor does this as well?" — the
# first pass swapped only the art direction and left the cinematography
# grammar frozen, because that block sits ABOVE the detail budget and
# outside the window:
#
#   CINEMATOGRAPHY GRAMMAR ... DETAIL BUDGET      the live grammar
#   VISUAL STYLE ........... BOARD-SPECIFIC ...   the bible: overall
#                                                 identity, rendering
#                                                 language, lighting
#                                                 language, character
#                                                 presentation, the
#                                                 design languages,
#                                                 environments, lessons
#
# All four look anchors reach a render through one of those two, so both
# are refreshed. Everything else in the prompt — the setting, the camera,
# the required and forbidden content — is the PANEL's, and a saved prompt
# is exactly where a panel's own wording belongs.
_DERIVED_BLOCKS = (
    ("CINEMATOGRAPHY GRAMMAR", "DETAIL BUDGET"),
    ("VISUAL STYLE", "BOARD-SPECIFIC TREATMENT"),
)


def _span(lines: list[str], head: str, tail: str) -> tuple:
    a = next((i for i, ln in enumerate(lines) if ln.startswith(head)), None)
    if a is None:
        # Absent is a position too: a grammar can be turned ON after the
        # prompt was saved, and it belongs where the compiler puts it.
        t = next((i for i, ln in enumerate(lines) if ln.strip() == tail), None)
        return (t, t) if t is not None else (None, None)
    b = next((i for i, ln in enumerate(lines)
              if i > a and ln.strip() == tail), None)
    return (a, b) if b is not None else (None, None)


def refresh_art_direction(text: str, spec: dict, panel: dict) -> tuple[str, str]:
    """Re-apply the production's derived blocks to a saved prompt.

    Returns (prompt, note). A prompt with none of the markers — one
    written from scratch rather than edited from a compile — is returned
    untouched with a note saying so, because there is nothing to replace
    and inventing a place to put it would be worse than leaving it.
    """
    fresh = _compiled_lines(spec, panel)
    lines = text.splitlines()
    changed, seen = [], 0
    # Right to left: an earlier splice would move every later index.
    for head, tail in reversed(_DERIVED_BLOCKS):
        a, b = _span(lines, head, tail)
        fa, fb = _span(fresh, head, tail)
        if a is None or fa is None:
            continue
        seen += 1
        old_block, new_block = lines[a:b], fresh[fa:fb]
        if old_block == new_block:
            continue
        lines[a:b] = new_block
        changed.append(head.title() if head != "VISUAL STYLE"
                       else "art direction")
    if not seen:
        return text, "no production blocks in the saved prompt — left as written"
    if not changed:
        return chr(10).join(lines), ""
    return (chr(10).join(lines),
            " and ".join(reversed(changed)).lower()
            + " re-applied from the production")


def saved_prompt_now(spec: dict, panel: dict) -> tuple[str, str]:
    """The panel's own prompt as a render would send it today, with the
    production's look and the user's notes brought up to date."""
    text, note = refresh_art_direction(
        str(panel.get("prompt_override", "")).strip(), spec, panel)
    return refresh_notes(refresh_location(text, spec, panel), rejection_feedback(
        str(spec.get("specification_id", "")), panel.get("id", ""))), note


def refresh_references(text: str, refs: list[dict]) -> str:
    """What each attached picture is, for the pictures going with this take.
    An edited prompt named the ones it was written with. One with no place of
    ours for the block is left as written."""
    lines, block = text.splitlines(), _reference_block(refs)
    a = next((i for i, x in enumerate(lines) if x.startswith(_ROLES_HEAD)), None)
    if a is None:
        a = b = next((i for i, x in enumerate(lines)
                      if x.strip() == "FINAL INSTRUCTION"), None)
        if a is None or not block:
            return text
    else:
        b = a
        while b < len(lines) and lines[b].strip():
            b += 1
        b = min(b + 1, len(lines))
    lines[a:b] = block + [""] if block else []
    return "\n".join(lines)


def prompt_to_send(spec: dict, panel: dict, refs: list[dict],
                   render_prompt: str = "", note: str = "") -> tuple[str, str]:
    """The edited prompt a render sends, and what was brought up to date in
    it. Empty when the panel's own words are compiled instead."""
    # A prompt saved onto the panel is the panel's prompt: it rides EVERY
    # take, not just the one made from the editor (user 2026-08-16). A
    # per-call override still wins — that is the one-take test path, and a
    # test has to be able to try something other than what is saved.
    asked = (render_prompt or "").strip()
    override = asked or str(panel.get("prompt_override", "")).strip()
    # A per-call prompt is the one-take test path and renders as written,
    # but for which pictures are attached. A SAVED prompt is the panel's
    # words plus a frozen copy of the production's art direction, and only
    # the frozen copy is refreshed.
    ad_note = ""
    if override and not asked:
        override, ad_note = saved_prompt_now(spec, panel)
    elif asked and note:
        # The note came with this very render, so it has to reach it.
        override = refresh_notes(asked, rejection_feedback(
            str(spec.get("specification_id", "")), panel.get("id", "")))
    return refresh_references(override, refs), ad_note


def refresh_location(text: str, spec: dict, panel: dict) -> str:
    """The location as it is now, in a prompt the user saved before it was
    set up or changed. A prompt with no SETTING of ours has no place for it
    and is left as written."""
    from . import locations
    block = locations.prompt_lines(locations.for_panel(spec, panel), panel)
    lines = text.splitlines()

    def end(a: int) -> int:
        while a < len(lines) and lines[a].strip():
            a += 1
        return min(a + 1, len(lines))

    a = next((n for n, x in enumerate(lines) if x.startswith("LOCATION: ")), None)
    if a is None:
        at = next((n for n, x in enumerate(lines) if x.strip() == "SETTING"), None)
        if at is None or not block:
            return text
        a = b = end(at)
    else:
        b = end(a)
    lines[a:b] = block
    return "\n".join(lines)


def _compiled_lines(spec: dict, panel: dict) -> list[str]:
    """The blocks as the compiler writes them NOW. Built without the
    panel's references on purpose: the reference role lines are about
    which plates ride this take, not about the production's canon, and
    they are spliced from nothing here."""
    return compile_panel_prompt(spec, panel, []).splitlines()


def _grammar_precedence(panel: dict) -> list[str]:
    """Who wins when the art direction and the grammar disagree.

    This said LIGHT AND COLOUR, and gave the art direction "everything else
    without exception". It was written when the cinematography anchor fed
    the bible's Lighting Language, so the only conflict it anticipated was
    a lighting one — and for DEEP-SPACE MISE-EN-SCENE, whose demands
    (depth, layers, wide perspective) the art direction happened to agree
    with, nobody noticed.

    A cinematography grammar is mostly NOT about light. Subjective/Poetic
    is selective focus, negative space, partial framing, unusual placement,
    point of view. Scoping the axis to light and colour, in a clause that
    lands ~13,000 characters after the grammar itself and claims authority
    "without exception", told the model to ignore almost every instruction
    the grammar had just given it. Found 2026-08-24 after four renders came
    back objective: the user picked a grammar built entirely out of
    framing, and the prompt said framing was not its business.

    The split that is actually true: the art direction and the panel decide
    WHAT is in the frame. The grammar decides HOW it is seen. Those do not
    overlap, and an explicitly set CAMERA axis still wins over both.

    One carve-out, added the same day after the fix above was not enough
    (user: "Nope"). The bible's Rendering Language is a PRODUCTION-BOARD
    doctrine — "readable form over surface", "materials read at
    production-board viewing distance", "large value grouping", "strong
    silhouette design" — and a board exists to be read at a distance. Every
    one of those is phrased as a rule about medium and materials, which the
    clause above hands to the art direction, and their combined effect is
    that nothing in the frame may be unreadable. Selective focus is the
    deliberate act of making part of the frame unreadable, so the grammar
    could reorganise a composition and never soften a single edge — which
    is exactly what four renders showed.

    So readability is scoped to what it actually describes: how a surface
    is PAINTED where it is in focus. Which parts of the frame ARE in focus
    is a camera decision. The medium keeps brushwork, finish and material
    logic untouched; it simply no longer implies universal sharpness.

    Empty unless a grammar actually rides, so a production without one
    renders byte-identically to before."""
    from . import cinematography as _cine
    st = _cine.resolve(panel)
    if not st:
        return []
    return [
        f"WHERE THEY DISAGREE: the CINEMATOGRAPHY GRAMMAR above "
        f"({st['name'].upper()}) governs HOW THIS IS SEEN, in two domains "
        "and both of them fully. FRAMING: shot distance, focus and depth "
        "of field, subject placement, what is sharp and what is not, and "
        "point of view. LIGHT AND COLOUR: saturation, hue, contrast, value "
        "key, and the behaviour and colour of the light sources. Neither "
        "domain is subordinate to the other. Where the art direction above "
        "states a "
        "rule about ANY of those that the grammar contradicts, follow the "
        "GRAMMAR: it is the anchor set for exactly this, and the art "
        "direction may predate it. The art direction and the panel's "
        "required content still decide WHAT is in the frame — the "
        "subjects, medium, brushwork, finish, materials and the condition "
        "of the world. They do not decide how it is framed or focused. "
        "In particular, a rendering or material rule about READABILITY "
        "— readable form over surface, materials reading at "
        "production-board viewing distance, large value grouping, strong "
        "silhouette — describes how a surface is PAINTED where it is "
        "in focus. It does not require every part of the frame to be "
        "sharp. Where the grammar calls for selective focus, shallow "
        "depth of field, or a subject given up to softness, the grammar "
        "wins: WHAT is sharp is a camera decision, and the medium governs "
        "only the treatment of whatever is. "
        "Where the CAMERA block above names an angle, lens, tilt or shot "
        "size explicitly, that named axis wins over the grammar; every "
        "axis left at the production default is the grammar's to decide.",
        "",
    ]


def _setting_lines(spec: dict, panel: dict) -> list[str]:
    """The SETTING block — slugline discipline. Scene boards carry one time of
    day for every panel; location and lighting-study boards take it per panel.
    Asset and master boards get neutral presentation instead of a slugline."""
    btype = str(spec.get("board_type") or DEFAULT_BOARD_TYPE).upper()
    if btype in ("ASSET", "MASTER"):
        return ["SETTING",
                "Asset presentation — neutral, even presentation of the subject. "
                "No dramatic scene lighting, no implied narrative moment, unless "
                "the panel purpose explicitly asks for one.",
                ""]
    from . import locations
    s = spec.get("setting") or {}
    place = locations.for_panel(spec, panel)
    int_ext = str(s.get("int_ext", "")).strip()
    location = (place["name"].upper() if place and place["named"]
                else str(s.get("location", "")).strip())
    if btype in ("LOCATION", "LIGHTING_STUDY"):
        tod = str(panel.get("time_of_day", "")).strip() or str(s.get("time_of_day", "")).strip()
    else:
        tod = str(s.get("time_of_day", "")).strip()
    here = locations.prompt_lines(place, panel)
    if not (int_ext or location or tod):
        return here
    place = f"{int_ext}. {location}".strip(". ").strip() if (int_ext or location) else ""
    slug = " — ".join(x for x in [place, tod.upper() if tod else ""] if x)
    lines = ["SETTING", slug,
             "This setting governs light direction, color temperature, shadow, and "
             "atmosphere for this panel. It OVERRIDES the hour, hue, or weather of "
             "any attached style image."]
    atmo = str(s.get("atmosphere", "")).strip()
    if atmo:
        lines.insert(2, f"Atmosphere: {atmo}")
    return lines + [""] + here


# Camera & composition language (user 2026-08-09). Image models under-respond to
# terse tokens like "high angle"; the app owns the professional sentence instead.
# Each axis resolves panel value -> Art Direction Bible default -> unset (the
# model's own choice). Keep these vocabularies in sync with the JS label consts
# by TIMES_OF_DAY in app.js, and with store.CAMERA_FIELDS.
CAMERA_ANGLE_PHRASING = {
    "EYE_LEVEL": "EYE LEVEL — the camera sits at the subject's eye height for a "
                 "neutral, natural, observational point of view; horizon across the middle.",
    "LOW": "LOW ANGLE — the camera is below the subject looking up; the subject "
           "looms and reads powerful, dominant, imposing, with more space above it.",
    "HIGH": "HIGH ANGLE — the camera is above the subject looking down on it; the "
            "subject sits low in frame and reads smaller, diminished, vulnerable; "
            "the ground plane dominates.",
    "BIRDS_EYE": "BIRD'S-EYE VIEW — the camera is directly overhead facing straight "
                 "down, a top-down map of the space that flattens figures to their "
                 "footprint and emphasises layout and scale.",
    "WORMS_EYE": "WORM'S-EYE VIEW — the camera is at ground level pointing straight "
                 "up, an extreme upward view that exaggerates height and monumental scale.",
}
CAMERA_ORIENTATION_PHRASING = {
    "FRONT": "FRONT VIEW — the camera faces the subject head-on; the front "
             "face dominates and the sides recede to nothing; symmetric, "
             "confrontational presence.",
    "THREE_QUARTER_FRONT": "THREE-QUARTER FRONT VIEW — the camera sits ~45 "
                           "degrees off the subject's nose: the front and one "
                           "side both read, the classic volume-describing "
                           "product angle.",
    "SIDE": "SIDE VIEW — the camera faces the subject's side at a full 90 "
            "degrees, a true profile: the subject's whole length crosses the "
            "frame; neither the front nor the rear face is visible.",
    "THREE_QUARTER_REAR": "THREE-QUARTER REAR VIEW — the camera sits ~45 "
                          "degrees behind the subject's side: the rear and "
                          "one side both read; a departing, chased, or "
                          "left-behind feeling.",
    "REAR": "REAR VIEW — the camera is directly behind the subject; the rear "
            "face dominates, the subject looks or moves away from us.",
}
CAMERA_TILT_PHRASING = {
    "LEVEL": "",  # the default: horizon level, nothing to say
    "DUTCH": "DUTCH ANGLE — the camera is rolled so the horizon tilts off-level, an "
             "unbalanced, tense, disorienting frame.",
}
SCALE_PHRASING = {
    "AERIAL": "AERIAL SHOT — a high, wide view from well above the scene; vast scope, "
              "the subject small within the landscape below.",
    "EXTREME_WIDE": "EXTREME WIDE SHOT — the subject is small within a vast space; the "
                    "environment is the subject.",
    "WIDE": "WIDE SHOT — the full subject with generous surrounding context.",
    "MEDIUM": "MEDIUM SHOT — the subject from roughly the waist up; balanced subject "
              "and setting.",
    "CLOSE": "CLOSE SHOT — the subject fills the frame; setting falls away.",
    "EXTREME_CLOSE": "EXTREME CLOSE-UP — a single detail fills the frame.",
    "MACRO": "MACRO SHOT — an intimate detail at near life-size; a small object or "
             "surface fills the frame with tactile texture.",
    "MICRO": "MICRO SHOT — extreme magnification of a tiny detail, a microscopic "
             "fragment of a surface filling the whole frame.",
}


# Pre-2026-08-10 lens vocabulary, mapped onto focal lengths so any camera set
# under it keeps producing a directive.
_LEGACY_LENS = {"WIDE": "24MM", "NORMAL": "50MM", "TELEPHOTO": "135MM"}


def _lens_phrasing(value: str) -> str:
    """A focal length like '24MM' -> its authored directive. One source of truth
    for the presets AND any custom focal length the user types; the perspective
    character is derived from the millimetres."""
    v = _LEGACY_LENS.get(str(value).upper().strip(), str(value))
    try:
        mm = int(v.upper().rstrip("M"))
    except (ValueError, AttributeError):
        return ""
    if mm <= 20:
        char = ("an ultra-wide field of view — sweeping scope, strong perspective "
                "depth and edge stretch; the environment dominates the subject")
    elif mm <= 35:
        char = ("a wide field of view — generous context with mild perspective depth; "
                "the space reads large around the subject")
    elif mm <= 60:
        char = "a natural, normal field of view — neither compressed nor exaggerated"
    elif mm <= 105:
        char = ("a short-telephoto field of view — gentle compression that separates "
                "the subject cleanly from its background (a flattering portrait length)")
    else:
        char = ("a telephoto field of view — strong compression; the background is "
                "pulled close and flattened and the subject is isolated")
    return f"{mm}mm LENS — {char}."


def _camera_block(panel: dict) -> list[str]:
    """The CAMERA block: authored composition directives, resolved
    panel-value-or-bible-default, placed high in the prompt and stated to
    override the references' own framing. Emit order: shot, lens, orientation,
    angle, tilt (azimuth before elevation — one camera position, read left to
    right). Empty axes are omitted; an all-empty camera contributes nothing."""
    from . import camera_recipes as _rec
    said = str(panel.get("_camera") or "")
    framing = [f"- {said}"] if said else _rec.lines(panel)
    # One camera, never two: either the framing sets all five controls, or
    # the panel's own camera does and no framing is sent (rule 27).
    cam = {} if said else _rec.camera_for(panel)

    def resolve(field):
        return cam.get(field, "")

    directives = [d for d in (
        SCALE_PHRASING.get(resolve("scale")),
        _lens_phrasing(resolve("camera_lens")),
        CAMERA_ORIENTATION_PHRASING.get(resolve("camera_orientation")),
        CAMERA_ANGLE_PHRASING.get(resolve("camera_angle")),
        CAMERA_TILT_PHRASING.get(resolve("camera_tilt")),
    ) if d]
    if not directives and not framing:
        return []
    head = ("CAMERA — the shot's framing. Follow these exactly; where an "
            "attached reference shows a different angle, lens, or framing, follow "
            "THIS, not the reference's composition. References anchor identity, "
            "materials, colour and medium, never the camera.")
    return [head] + framing + [f"- {d}" for d in directives] + [""]


# The naming primitives live in app/validation.py — one stoplist, one
# normalisation, shared with the client through /api/state (adversarial
# review F10). This module's own POLICY on top of them is unchanged and
# deliberately stricter than the plate matcher's: see subjects_for_object.
from .validation import is_common_word as _is_common       # noqa: F401
from .validation import name_words as _name_words          # noqa: F401
from .validation import norm_name as _norm_name            # noqa: F401
from .validation import word_in as _word_in                # noqa: F401


def subjects_for_object(obj: str, subjects: list[dict]) -> list[dict]:
    """Which cast/subject cards a required object names — the way the SCRIPT
    writes it, not the way the card is filed.

    The same defect the workbench had (fixed 2026-08-16) lived here too, and
    this copy is the more damaging one: the workbench's version decides
    whether a REF marker appears, but THIS one decides whether the canon
    SUBJECT IDENTITIES block rides the prompt at all. It asked whether the
    phrase contained the card's WHOLE name, so `Sal inside the cryochamber`
    matched nothing — and a render with no identity text and no attached
    plate invents the person from scratch, which is how a dark-haired man in
    his forties comes back white-haired and bearded.

    Two rules differ from the workbench's deliberately, because the question
    is different. The workbench asks "which ONE card do I offer a photo
    from"; this asks "whose canon identity does this phrase invoke", and a
    phrase invokes as many as it names — `Sal inside the cryochamber` is
    about both of them, and sending neither is the worst of the three
    answers. Photos are also not required: identity text is worth sending on
    its own.

    Ambiguity is handled by DISTINCTIVENESS rather than by refusing outright.
    A name-word shared by two cards of the SAME KIND identifies neither and
    is ignored; anything else identifies its card. So `McGuire steps forward`
    names nobody, while `Kyra` names Kyra.

    Kind matters (adversarial review F10, refined). "Sal" is shared by SAL
    CRAFT and SAL'S CRYO-CHAMBER, and counting that as ambiguity dropped
    Sal's identity from every panel that mentioned him — the exact miss that
    rendered a stranger's face. A man and his prop are not two candidates
    for one slot; they are two things in the scene, and naming both is
    right. Two CHARACTERS sharing a surname genuinely is a question, and
    guessing there writes one person's traits onto another."""
    o = _norm_name(obj)
    # A word shared by two cards OF THE SAME KIND cannot pick between them.
    # Only cards that HAVE identity text count: ambiguity is about which
    # identity to assert, and a card with nothing to say was never a
    # candidate for the slot. Counting it dropped real matches — two props
    # sharing a word, one of them empty, refused both.
    counts: dict[tuple[str, str], int] = {}
    for s in subjects:
        if not (s.get("traits") or s.get("subtitle")):
            continue
        kind = str(s.get("kind", "")).upper()
        for w in set(_name_words(s.get("name", ""))):
            counts[(w, kind)] = counts.get((w, kind), 0) + 1

    out = []
    for s in subjects:
        if not (s.get("traits") or s.get("subtitle")):
            continue        # nothing to say about it; an empty line says nothing
        n = _norm_name(s.get("name", ""))
        if _word_in(n, o) or n in o or (o and o in n):
            out.append(s)   # the whole name is the strongest signal
            continue
        kind = str(s.get("kind", "")).upper()
        words = _name_words(n)
        # DISTINCTIVENESS is not enough on its own — a word can be unique
        # among the cards and still be ordinary English (first user test,
        # 2026-08-23: "six descending figures" summoned the aircraft
        # LEDGER SIX, because "six" was distinctive across his twenty
        # cards). A common word identifies a card only when it is the
        # card's ONLY word: for COIN or KETTLE that word is all the
        # evidence there is, while for LEDGER SIX the absence of "ledger"
        # is positive evidence the phrase means something else.
        hits = [w for w in words
                if counts.get((w, kind), 0) == 1 and _word_in(w, o)]
        if not hits:
            continue
        if len(words) > 1 and all(_is_common(w) for w in hits):
            continue
        out.append(s)
    return out


def _stated(field: str) -> str:
    """The director's Time or Place first, then the read's guess.

    The director states both at the click that starts the world build
    (2026-10-16 — the "US airplane" renders: the read set the period to the
    era the visitors come FROM, and no place at all, so the engine filled
    in modern American jets). An unstated value injects NOTHING: inventing
    an era or a country is the fabrication this exists to prevent."""
    from .wizard import _no_period  # late — wizard imports generate
    said = str(store.interview_answers().get(field, "") or "").strip()
    if not _no_period(said):
        return said
    try:
        a = store.load_wizard_analysis() or {}
    except Exception:
        return ""
    p = str(a.get(field, "") or "").strip()
    return "" if _no_period(p) else p


def production_place() -> str:
    """WHERE this production is set, as a renderable constraint."""
    return _stated("place")


def production_period() -> str:
    """WHEN this production is set, as a renderable constraint."""
    return _stated("period")


def compile_panel_prompt(spec: dict, panel: dict, refs: list[dict]) -> str:
    """Mechanical translation of one approved panel into render instructions.
    Mirrors scripts/compile_prompt.py but scoped to a single panel, with
    reference-role boundaries spelled out. Adds nothing creative."""
    from common import stable_hash  # scripts/ on sys.path via app.paths

    feedback = rejection_feedback(str(spec.get("specification_id", "")),
                                  panel.get("id", ""))
    lines = [
        f"{store.project_name().upper()} PRODUCTION RENDER — SINGLE PANEL",
        f"SPECIFICATION: {spec['specification_id']} (hash {stable_hash(spec)[:16]})",
        f"PANEL: {panel['id']} — {panel.get('title', panel.get('purpose', ''))}",
        f"MODE: {spec['mode']}",
        "",
        "NON-NEGOTIABLE SOURCE RULES",
        "Render only what this panel specification requires. Do not invent additional "
        "worldbuilding, objects, culture, technology, fauna, vehicles, symbols, "
        "characters, props, or action. Omit unspecified content rather than filling space.",
        "",
    ]
    # Time and Place are NOT added here (2026-10-16). They are the Bible's
    # own TIME AND PLACE section, transcribed from the director's answers,
    # and reach this prompt through _style_context like every other global
    # section. A second copy written by code was a second source of truth.
    # The director's corrections lead (user 2026-08-08): a rejection reason
    # is a PRIMARY rule for the next take, not a footnote. It used to ride
    # ~80% of the way into the prompt, after the forbidden list — in a
    # 16,000-character prompt that is a bullet competing with a spec. It
    # now sits at the head, and FINAL INSTRUCTION re-binds it at the tail.
    if feedback:
        lines += _notes_head(feedback)
    lines += _setting_lines(spec, panel)
    if str(spec.get("scene", "")).strip():
        lines += ["THE SCENE",
                  str(spec["scene"]).strip(),
                  ""]
    # Answered design questions are DECISIONS, not suggestions (user
    # 2026-08-07). The screenplay could not answer them; the designer has,
    # so they bind exactly like the sheet's own fields. Unanswered ones are
    # never sent — an open question in a prompt is an invitation to invent.
    answered = [(q, str(a).strip())
                for q, a in (spec.get("question_answers") or {}).items()
                if str(a).strip()]
    if answered:
        lines += ["DESIGN DECISIONS — the screenplay does not answer these; "
                  "the production designer has. Treat each answer as canon "
                  "for this board."]
        lines += [f"- {q} → {a}" for q, a in answered]
        lines += [""]
    lines += [
        "PANEL PURPOSE",
        panel.get("purpose", ""),
        "",
    ]
    lines += _camera_block(panel)
    # The production's cinematography grammar, verbatim from
    # docs/CINEMATOGRAPHY_STYLES.md — AFTER the camera and subordinate to
    # it on framing (user ruling 2026-08-16). Empty unless the production
    # has turned it on, so a render is byte-identical to before until it
    # does: that is what makes this reversible.
    from . import cinematography as _cine
    lines += _cine.prompt_block(panel)
    lines += [
        "DETAIL BUDGET",
        ("Hero panel: full rendering attention on the primary subject; "
         "secondary surfaces and ground cover simplify. Readable forms first — "
         "texture only where it states material, scale, wear, or manufacture."
         if panel.get("composition_role") == "hero" else
         "Supporting panel: medium detail. Simplify secondary surfaces and "
         "ground cover into large value shapes; never let texture become the "
         "subject."),
        "",
        _style_context(spec, panel),
        "",
        # Precedence, stated where it can be read LAST (user-hit
        # 2026-08-22: Chromatic / Operatic set, and a desaturated frame
        # back). The bible's Lighting Language is a SYNTHESIS written when
        # the bible was drafted — under whatever grammar was chosen then —
        # and it survives a change of anchor because the production's own
        # contrast rules and atmosphere studies live in it. That user's
        # bible carried "maintain generally restrained saturation" and
        # "avoid unmotivated colored light" from its Classical Adventure
        # draft, three lines below a CHROMATIC / OPERATIC grammar block,
        # and closed with "non-negotiable; it overrides model defaults".
        # The model obeyed the last and strongest thing it was told.
        #
        # The grammar is the anchor the director set for exactly this, so
        # on light and colour it wins. Narrow on purpose: the bible keeps
        # medium, finish, materials, world condition and what may appear.
        *_grammar_precedence(panel),
        "BOARD-SPECIFIC TREATMENT",
        str(spec.get("render_intent", "Painterly production concept art with visible "
            "brushwork; production-development treatment, not glossy marketing art.")),
        "This is one panel of a production board, not a complete board: render a "
        "single full-bleed image. Do not render any text, labels, captions, titles, "
        "borders, panel frames, or watermarks.",
        "",
        "REQUIRED CONTENT",
    ]
    lines += ([f"- {x}" for x in panel.get("required_objects", [])]
              or ["- No specific objects required: compose this panel from its "
                  "PANEL PURPOSE, using only content the canon rules above support."])

    # Canon subject identities: when a required object is a cast/subject card,
    # its screenplay-derived identity goes into the prompt by name — the
    # model's prior on a NAMED thing is stronger than any attached photo.
    idents = []
    seen_subj = set()
    subjects = store.list_subjects()  # one read, not one per object
    for obj in panel.get("required_objects", []):
        for s in subjects_for_object(str(obj), subjects):
            if s["id"] in seen_subj:
                continue
            seen_subj.add(s["id"])
            # Heritage rides with the name (2026-10-17), so a panel casts
            # the character the casting step did, not the engine's default.
            from .casting import altered as _altered, heritage_line as _heritage
            her = _heritage(s) if s.get("kind") == "CHARACTER" else ""
            alt = _altered(s) if s.get("kind") == "CHARACTER" else ""
            idents.append(f"- {s['name']} ({s['kind']}): "
                          + " ".join([s.get("subtitle", "")] + s.get("traits", [])
                                     + ([f"Heritage: {her}."] if her else [])
                                     + ([f"Altered body: {alt}."] if alt else [])).strip())
    if idents:
        # The heading used to assert "required content above INCLUDES these
        # canon subjects". It was not always true, and when it was false it
        # was catastrophic: a coincidental name match put a WW2 recon
        # aircraft into a far-future salt pan under an instruction the model
        # had every reason to obey (first user test, 2026-08-23). The block
        # says what it can actually vouch for — these subjects are named by
        # the panel's content — and the render rule that follows applies
        # only to whichever of them appear.
        lines += ["", "SUBJECT IDENTITIES — canon subjects the required content above "
                  "appears to name. Where one of these DOES appear in this panel, render "
                  "it as EXACTLY what it is named to be, never a generic substitute of "
                  "its type. Do not add a subject that the required content does not "
                  "call for:"]
        lines += idents
    lines += ["", "FORBIDDEN CONTENT"]
    forbidden = list(panel.get("forbidden_objects", [])) + list(spec.get("forbidden_elements", []))
    seen: set[str] = set()
    forbidden = [x for x in forbidden if not (x.casefold() in seen or seen.add(x.casefold()))]
    lines += [f"- {x}" for x in forbidden] or ["- None recorded"]
    feedback_keys = {f.casefold() for f in feedback}
    negatives = [n for n in project_negatives() if n.casefold() not in feedback_keys]
    if negatives:
        # Renamed 2026-08-17: this block carried the name of a mechanism
        # that never wrote to it. What it actually carries is the
        # production's standing never-include list, set deliberately by
        # whoever owns the canon — not corrections accumulated from
        # rejections, which are per-panel and lead this prompt already.
        lines += ["", "PROJECT RULES — standing never-include list for this "
                  "production, set deliberately. Each item is a rule: if it "
                  "names unwanted content, exclude that content; if it states "
                  "a directive, follow it:"]
        lines += [f"- {x}" for x in negatives]
    # (the corrections themselves lead the prompt; nothing repeats here)

    if refs:
        lines += [""] + _reference_block(refs)
    # Board-medium enforcement (user-hit 2026-08-06, bake-off — same guard
    # here so real panels can't drift photo-real past the board anchor).
    if any(store.role_head(r.get("role", "")) == "BOARD_RENDERING_STYLE" for r in refs):
        lines += ["",
                  "THE MEDIUM IS NOT NEGOTIABLE: the finished image must read "
                  "as the attached BOARD_RENDERING_STYLE reference's medium — "
                  "its brushwork, finish and surface — applied to this "
                  "subject. A photographic result is a failed render."]

    lines += ["",
              "FINAL INSTRUCTION",
              "The output is a CANDIDATE — UNAPPROVED. Do not add unsupported decorative content."]
    # The tail used to be a pointer back to the head; a lossy rewrite can
    # drop a pointer's target. The corrections now ride in full at BOTH
    # ends (2026-08-13) — primacy and recency both survive.
    if feedback:
        lines += _notes_tail(feedback)
    return "\n".join(lines)


_ROLES_HEAD = "APPROVED REFERENCE ROLES"


def _reference_block(refs: list[dict]) -> list[str]:
    return [_ROLES_HEAD,
            "Each attached reference image controls ONLY its assigned scope. "
            "Match its subject closely within that scope; it controls nothing else.",
            *_reference_role_lines(refs)] if refs else []


def _reference_role_lines(refs: list[dict]) -> list[str]:
    """Per-attachment scope declarations — what each reference image controls
    and what it must not. Shared by panel prompts and the bake-off samples."""
    style_defaults = {
        # The four-anchor ruling (2026-08-03): three movie parameters
        # (WORLD_TEXTURE, COLOR_PALETTE, CINEMATOGRAPHY_STYLE) and one
        # board parameter (BOARD_RENDERING_STYLE — presentation only).
        "BOARD_RENDERING_STYLE": (
            "the rendering and painting style of the artwork only — medium, "
            "brushwork, finish, surface texture. This is how the BOARD is "
            "drawn, not anything about the film's world",
            "content, subjects, composition, palette, or layout"),
        "WORLD_TEXTURE": (
            "the world's CONDITION only — wear, patina, age, grime, repair "
            "density, entropy: how used or how pristine everything in this "
            "film is allowed to look",
            "subjects, composition, palette, lighting, medium, or the scene"),
        "COLOR_PALETTE": (
            "the film's COLOR LANGUAGE only — the permitted hues, the global "
            "value key (how dark this film is allowed to get), and how far "
            "saturation may travel. The scene's own light still comes from "
            "the sheet's SETTING and Lighting Language, expressed inside "
            "this palette",
            "content, subjects, composition, framing, medium, or the "
            "specific light source and time of day"),
        "CINEMATOGRAPHY_STYLE": (
            "the film's photographic CHARACTER only — contrast handling, "
            "tonal depth, naturalism, lens and framing feel",
            "this panel's time of day, hue, or weather. The image is one "
            "moment from the film, not this panel's lighting: take the "
            "panel's actual light and palette from THE SCENE, the panel "
            "purpose, and the Lighting Language, not from this image's "
            "specific hour or color"),
        "LOCATION_GEOMETRY": (
            "the location's geometry, structure, layout, and composition — "
            "match them closely; this is the SAME place and camera setup",
            "lighting, palette, atmosphere, time of day, or weather — those "
            "are set by SETTING and vary per study panel"),
        "VEHICLE_GEOMETRY": (
            # Interiors added 2026-08-06 (user): one vehicle role covers inside
            # and out. It stays a GEOMETRY reference — what the vehicle looks
            # like. Nothing here binds layout or composition.
            "this EXACT vehicle's geometry, inside and out — proportions, "
            "panel shapes, intakes, lights, wheels, details, and the interior "
            "where an attached image shows one: what its instruments, controls "
            "and surfaces look like. It is this specific vehicle, "
            "not a generic vehicle of its type. The CAMERA block and any "
            "DIRECTOR'S CORRECTIONS choose the viewing angle: where they call "
            "for an angle, render THIS vehicle from that angle even if no "
            "attached image shows it — an attached image at the same angle is "
            "a bonus anchor, never a licence to reuse its angle",
            "the vehicle's placement, viewing angle, lighting, or the scene"),
        "CHARACTER_LIKENESS": (
            "this character's facial likeness, build, hair, and age — the "
            "same recognizable person in every render",
            "costume, pose, expression context, lighting, or the scene"),
        "PROP_REFERENCE": (
            "this exact object's design, construction, and materials",
            "its placement, scale in frame, lighting, or the scene"),
    }
    # The user chose what shots match on the Reference page (rule 45): who or
    # what it is stays in the sentence, and their words say which parts of it.
    leads = {
        "BOARD_RENDERING_STYLE": "how the artwork itself is drawn, never the film's world. Match its",
        "WORLD_TEXTURE": "the condition of the film's world only. Match its",
        "CINEMATOGRAPHY_STYLE": (
            "the film's photographic character only. The image is one moment from "
            "the film: this panel's time of day and weather come from THE SCENE. Match its"),
        "LOCATION_GEOMETRY": "this SAME place. Match its",
        "ENVIRONMENT_LAYOUT": "this SAME place. Match its",
        "SCENE_REFERENCE": "this SAME place. Match its",
        "VEHICLE_GEOMETRY": (
            "this EXACT vehicle. It is this specific vehicle, not a generic vehicle "
            "of its type, seen from the angle the CAMERA block chooses even when no "
            "attached image shows that angle. Match its"),
        "CHARACTER_LIKENESS": "this character, the same recognizable person in every render. Match their",
        "PROP_REFERENCE": "this exact object. Match its",
    }
    in_a_prompt = {"inside": "interior", "light": "lighting", "angle": "viewing angle",
                   "wear": "wear and condition", "clothes": "costume",
                   "what’s in it": "contents and subjects"}

    def _said(words: list) -> str:
        return ", ".join(in_a_prompt.get(str(w).lower(), str(w).lower()) for w in words)

    # Plates that share a role title are ONE subject photographed several
    # ways — declared once, together (user-hit 2026-08-14: five GT40
    # plates each got their own "this EXACT vehicle" line, so nothing
    # told the model they were one car from five angles; a model can read
    # five separate lines as five different vehicles and assemble a
    # contradictory one).
    groups: dict[str, list[tuple[int, dict]]] = {}
    for i, r in enumerate(refs, 1):
        groups.setdefault(str(r.get("role", "")), []).append((i, r))

    def _numbers(nums: list[int]) -> str:
        if len(nums) == 1:
            return f"image {nums[0]}"
        if nums == list(range(nums[0], nums[-1] + 1)):
            return f"images {nums[0]}–{nums[-1]}"
        return "images " + ", ".join(str(n) for n in nums)

    lines: list[str] = []
    for role, members in groups.items():
        nums = [i for i, _ in members]
        r = members[0][1]
        head = store.role_head(role)
        d_controls, d_not = style_defaults.get(head, ("its assigned role", ""))
        controls = ", ".join(r.get("controls", [])) or d_controls
        if r.get("matched"):
            controls = f"{leads.get(head, 'its subject. Match its')} {_said(r['controls'])}"
            d_not = "the scene"
        ids = ", ".join(m["id"] for _, m in members)
        if len(members) == 1:
            lines.append(f"- Attached {_numbers(nums)} ({ids}, role {role}): "
                         f"controls {controls}.")
        else:
            lines.append(
                f"- Attached {_numbers(nums)} ({ids}, role {role}): "
                f"{len(members)} IMAGES OF THE SAME SUBJECT — one subject "
                f"photographed {len(members)} ways, never {len(members)} "
                "different things. Read them TOGETHER as one description of "
                "it, and build it at the angle the CAMERA block specifies "
                "even when no single image shows that angle. Together they "
                f"control {controls}.")
        not_ctrl = ", ".join(r.get("does_not_control", [])) or d_not
        if r.get("matched"):
            not_ctrl = ", ".join(x for x in (_said(r["does_not_control"]), d_not) if x)
        if not_ctrl:
            lines.append(f"  It does NOT control: {not_ctrl}."
                         if len(members) == 1 else
                         f"  They do NOT control: {not_ctrl}.")
    return lines


# ---------------------------------------------------------------- candidates

def _require_room(what: str) -> None:
    """Disk pre-flight as a GenerationError, so it reaches the user through
    the same stated-error path as every other refusal to render."""
    try:
        storage.require_room(what=what)
    except storage.OutOfSpace as e:
        raise GenerationError(str(e)) from e


def _spec_board_dir(spec_id: str) -> Path:
    d = paths.BOARDS_DIR / paths.safe_id(spec_id)
    d.mkdir(parents=True, exist_ok=True)
    return d


def _resolve_generation_inputs(spec_id: str, panel_id: str, ref_ids: list[str],
                               limit: bool = True) -> tuple[dict, dict, list[dict]]:
    """`limit=False` only looks: a screen asking how many pictures there are
    must get the number, not the refusal a render would get."""
    spec = store.get_spec(spec_id)
    if spec is None:
        raise KeyError(spec_id)
    if not store.spec_locked(spec_id):
        raise GenerationError(
            f"{spec_id} is not approved. Only approved, locked specifications may generate.")
    panel = next((p for p in spec.get("panels", []) if p.get("id") == panel_id), None)
    if panel is None:
        raise KeyError(f"unknown panel: {panel_id}")

    # A caller can SUPPRESS an auto-attached role by naming it with a
    # leading dash: "-COLOR_PALETTE" means send no colour plate at all.
    # Until 2026-08-25 the panel could choose WHICH palette rode and had no
    # way to choose NONE — ticking nothing meant the shelf's automatic
    # pick — so a production whose every palette is low-saturation could
    # not ask a colour grammar what it would do unaided, and could not
    # tell a picture's influence from a paragraph's. Not a test harness:
    # a panel may legitimately want the Bible's colour words with no swatch
    # plate steering the hues.
    suppress = {str(x)[1:].strip().upper() for x in ref_ids
                if str(x).startswith("-")}
    ref_ids = [x for x in ref_ids if not str(x).startswith("-")]

    refs = []
    for rid in ref_ids:
        r = store.get_reference(rid)
        if r is None:
            raise KeyError(f"unknown reference: {rid}")
        # Canon rule enforced in code: only APPROVED references may anchor
        # a generation. Provisional and rejected/quarantined refs are refused.
        if r["status"] != "APPROVED":
            raise GenerationError(
                f"{rid} is {r['status']}, not APPROVED — it cannot be attached to a generation.")
        refs.append(r)

    # Style anchors (the four-anchor shelf: world texture, color palette,
    # cinematography, board rendering) are art direction, not subject
    # reference — they apply to every generation automatically, capped per
    # role, AFTER the panel's subject references (user 2026-08-13,
    # reversing the 2026-08-03 style-first placement): the GT40 board's
    # hover jet plate attached as "image 7 of 8" behind the style shelf
    # and lost. Identity anchors take the early positions; role scoping,
    # not position, is what binds the style anchors.
    #
    # A user-picked palette OWNS the role (2026-08-13): when the explicit
    # refs already include any COLOR_PALETTE swatch, the shelf's automatic
    # palette top-up stands down — "exactly these swatches" must mean
    # exactly these, not these plus the two newest.
    seen_ids = {r["id"] for r in refs}
    user_palette = any(store.role_head(r.get("role", "")) == "COLOR_PALETTE"
                       for r in refs)
    # The panel's own design languages decide which SCOPED anchors ride.
    # A panel about the pristine Descent Team must not be handed the
    # weathered airbase faction's palette as the one image it sees.
    from . import locations
    langs = [str(x) for x in locations.look(spec, panel)[0] or []]
    refs = refs + [r for r in store.auto_style_references(langs)
                   if r["id"] not in seen_ids
                   and store.role_head(r.get("role", "")) not in suppress
                   and not (user_palette and store.role_head(r.get("role", ""))
                            == "COLOR_PALETTE")]

    # Lighting studies are anchored to their parent board's approved geometry:
    # same place, same camera — only the light varies.
    gid = str(spec.get("geometry_ref") or "")
    if gid and gid not in {r["id"] for r in refs}:
        g = store.get_reference(gid)
        if g is None or g["status"] != "APPROVED":
            raise GenerationError(
                f"geometry anchor {gid} is missing or not APPROVED — this lighting "
                "study cannot generate without its location anchor.")
        refs.insert(0, g)

    # A palette is ONE reference (user ruling 2026-08-15): it is a swatch
    # OF colours, so its swatches collapse into a single composite plate
    # before the cap is counted. Colour by colour, an eight-colour design
    # language quietly spent eight of the fourteen slots.
    refs = palette_plate.collapse(refs)

    # The location's own pictures, after the ones chosen for this panel and
    # before the look. Only as many as fit: they never push out another.
    from . import locations
    place = locations.for_panel(spec, panel)
    if place and place["set_up"]:
        have = {r.get("id") for r in refs}
        more = [store.get_reference(x) for x in place["pictures"][:locations.PICTURES_SENT]
                if x not in have and x not in suppress]
        room = max(0, MAX_REFERENCE_IMAGES - len(refs))
        chosen = {*ref_ids, gid}
        at = next((n for n, r in enumerate(refs) if r.get("id") not in chosen), len(refs))
        refs[at:at] = [r for r in more if r][:room]

    if limit and len(refs) > MAX_REFERENCE_IMAGES:
        raise GenerationError(f"at most {MAX_REFERENCE_IMAGES} reference images per generation")
    return spec, panel, refs


def _subject_manifest(spec: dict, panel: dict) -> list[dict]:
    """Which canon subjects this panel's required content names, and which
    WORD did it — so a wrong one can be seen and struck rather than
    discovered in the render."""
    subjects = store.list_subjects()
    out, seen = [], set()
    for obj in panel.get("required_objects", []) or []:
        for s in subjects_for_object(str(obj), subjects):
            key = (s.get("name", ""), str(obj))
            if key in seen:
                continue
            seen.add(key)
            o = _norm_name(str(obj))
            why = [w for w in _name_words(_norm_name(s.get("name", "")))
                   if _word_in(w, o)]
            out.append({"name": s.get("name", ""), "kind": s.get("kind", ""),
                        "because": str(obj), "matched": why})
    return out


# R1.5 — what a compiled prompt is actually made of.
#
# Evidence for the selector, and a standing answer to "why is my style not
# reaching the image". The 4%-of-19,094 figure that drove two days of work
# came from one panel of one production, measured by hand.
#
# Blocks are recognised by their ALL-CAPS heads, which is how the compiler
# writes them. An unrecognised span is reported as such rather than folded
# into its neighbour: a breakdown that quietly attributes bytes to the
# wrong owner is worse than one that admits a gap.
_BLOCK_HEADS = (
    "NON-NEGOTIABLE SOURCE RULES", "TIME AND PLACE", "SETTING", "THE SCENE",
    "PANEL PURPOSE", "CAMERA", "CINEMATOGRAPHY GRAMMAR", "DETAIL BUDGET",
    "DIRECTOR'S CORRECTIONS", "VISUAL STYLE", "OVERALL VISUAL IDENTITY",
    "RENDERING LANGUAGE", "LIGHTING LANGUAGE", "COMPOSITION RULES",
    "CHARACTER PRESENTATION", "DESIGN LANGUAGES", "ENVIRONMENTS",
    "CORE MATERIAL LANGUAGE", "WHERE THEY DISAGREE",
    "BOARD-SPECIFIC TREATMENT", "REQUIRED CONTENT", "SUBJECT IDENTITIES",
    "FORBIDDEN CONTENT", "APPROVED REFERENCE ROLES",
)


def prompt_composition(text: str) -> dict:
    """A per-block byte breakdown of a compiled prompt.

    Returns blocks in the order they appear, each with its share, plus the
    total. The share is what matters: a style block is not weak because it
    is short, it is weak because everything disagreeing with it is long."""
    lines = str(text or "").splitlines()
    marks = []
    for i, ln in enumerate(lines):
        head = next((h for h in _BLOCK_HEADS
                     if ln.strip().upper().startswith(h)), None)
        if head:
            marks.append((i, head))
    total = len(text or "")
    if not marks:
        return {"total": total, "blocks": []}
    out = []
    if marks[0][0] > 0:
        pre = chr(10).join(lines[:marks[0][0]])
        if pre.strip():
            out.append({"head": "(header)", "chars": len(pre)})
    for n, (i, head) in enumerate(marks):
        j = marks[n + 1][0] if n + 1 < len(marks) else len(lines)
        body = chr(10).join(lines[i:j])
        out.append({"head": head, "chars": len(body)})
    for b in out:
        b["share"] = round(b["chars"] / total, 4) if total else 0.0
    return {"total": total, "blocks": out}


def resolved_attachments(spec_id: str, panel_id: str,
                         ref_ids: list[str]) -> dict:
    """Exactly what a render would attach, resolved by the code that does it.

    The workbench used to compute this itself and got it wrong in both
    directions (adversarial review F5/F8): its `isAutoStyle` knew two of the
    four auto-attach roles and had no per-role cap, so WORLD_TEXTURE plates
    rode unnamed while others were named and did not ride — and the same
    arithmetic printed `N OF 14`, a count the screen could not prove, with
    the cap written as a JS literal in two places. The lighting-study
    geometry anchor is inserted here, after the client had already counted,
    so a board at the cap was refused by a limit the screen said was clear.

    `_resolve_generation_inputs` is pure resolution — the disk work lives in
    `_reference_image_paths` — so this can answer the question without
    touching a file or spending anything.
    """
    spec, panel, refs = _resolve_generation_inputs(spec_id, panel_id, ref_ids,
                                                   limit=False)
    # D3.2 — silence beats the wrong faction, but only if the silence is
    # stated. A panel whose design language has no palette of its own used
    # to be handed whichever palette was newest; it now gets none, and
    # "none" must be visible or it is just a quieter version of the same
    # surprise (first user test, 2026-08-23).
    from . import locations
    langs = [str(x) for x in locations.look(spec, panel)[0] or []]
    place = locations.for_panel(spec, panel)
    notes = []
    if langs and not any(store.role_head(r.get("role", "")) == "COLOR_PALETTE"
                         for r in refs):
        have = {store.reference_language(r) for r in store.list_references()
                if r.get("status") == "APPROVED"
                and store.role_head(r.get("role", "")) == "COLOR_PALETTE"}
        have.discard("")
        notes.append(
            f"No color palette is scoped to {' / '.join(langs)}, so this "
            "render carries none — its color comes from the Bible's words "
            "alone."
            + (f" Palettes exist for: {', '.join(sorted(have))}." if have else ""))
    # The location's pictures never push out another, so near the limit some
    # stay behind. The card still says On, so this says how many go.
    off = {str(x)[1:].strip().upper() for x in ref_ids if str(x).startswith("-")}
    mine = ([x for x in place["pictures"][:locations.PICTURES_SENT] if x not in off]
            if place and place["set_up"] else [])
    fit = sum(x in {r.get("id") for r in refs} for x in mine)
    return {
        "panel_id": panel_id,
        "location_note": "" if fit == len(mine) else
            f"Only {fit} of {len(mine)} location pictures will be sent. There is no room for more.",
        "max": MAX_REFERENCE_IMAGES,
        "count": len(refs),
        "over": len(refs) > MAX_REFERENCE_IMAGES,
        "notes": notes,
        "languages": langs,
        # D1.3 — every canon subject this panel's words will summon, named
        # BEFORE the spend. A coincidental match cost a paid render and a
        # WW2 aircraft on a salt pan; the matcher is stricter now, but the
        # user is the only one who can say "that is not what I meant".
        "subjects": _subject_manifest(spec, panel),
        "attachments": [
            {"id": r.get("id", ""), "role": r.get("role", ""),
             "head": store.role_head(r.get("role", "")),
             # Why it rides: the user ticked it, or the shelf attaches it to
             # every render. The distinction the client kept getting wrong.
             "auto": r.get("id", "") not in set(ref_ids),
             # A picture of the place this panel is in, which rides because
             # the location is set up.
             "location": bool(place and place["set_up"]
                              and r.get("id", "") in place["pictures"])}
            for r in refs
        ],
    }


def list_candidates(spec_id: str) -> list[dict]:
    d = paths.BOARDS_DIR / paths.safe_id(spec_id)
    if not d.exists():
        return []
    return [r for _, r in _take_records(d) if r is not None]


def _take_records(d: Path) -> list[tuple[Path, dict | None]]:
    """Every take in one folder, None where the file cannot be read. One
    damaged record used to stop the whole panel page opening, every other
    take with it."""
    out = []
    for meta in sorted(d.glob("CAND-*.json")):
        try:
            rec = json.loads(meta.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            rec = None
        out.append((meta, rec if isinstance(rec, dict) else None))
    return out


def unreadable_takes(spec_id: str) -> list[dict]:
    """The takes the lists above leave out, so their panel can say so. The
    panel is read from what is left of the record, "" when that is gone."""
    d = paths.BOARDS_DIR / paths.safe_id(spec_id)
    if not d.exists():
        return []
    out = []
    for p, r in _take_records(d):
        if r is None:
            try:
                left = p.read_bytes().decode("utf-8", "replace")
            except OSError:
                left = ""
            on = re.search(r'"panel_id"\s*:\s*"([^"]+)"', left)
            out.append({"candidate_id": p.stem, "panel_id": on[1] if on else "",
                        "picture": p.with_suffix(".png").exists()})
    return out


def get_candidate(spec_id: str, cand_id: str) -> dict | None:
    p = paths.BOARDS_DIR / paths.safe_id(spec_id) / f"{paths.safe_id(cand_id)}.json"
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def candidate_image_path(spec_id: str, cand_id: str) -> Path | None:
    p = paths.BOARDS_DIR / paths.safe_id(spec_id) / f"{paths.safe_id(cand_id)}.png"
    return p if p.exists() else None


# A take is native 4K (20–40 MB), and the app shows it almost everywhere at a
# fraction of that size, so serving the full PNG for every strip/card/hero made
# pages crawl on load (user 2026-08-09). Display tiers (see app.imaging) serve a
# right-sized WebP instead — display-only: never feeds a render or a size gate
# (that still reads the record's real dimensions).


def _candidate_variant_cache(full: Path, size: str) -> Path:
    return full.with_name(f"{full.stem}.{size}.webp")


def candidate_variant_path(spec_id: str, cand_id: str, size: str = "full") -> Path | None:
    """Resolve a candidate render at a display tier. `size='full'` is the raw
    PNG; a tier name in `imaging.VARIANTS` is a cached WebP beside it, built on
    demand and falling back to the full image rather than 404."""
    full = candidate_image_path(spec_id, cand_id)
    if full is None or size == "full" or size not in imaging.VARIANTS:
        return full
    edge, quality = imaging.VARIANTS[size]
    return imaging.variant_path(full, _candidate_variant_cache(full, size), edge, quality)


def warm_candidate_variants(spec_id: str, cand_id: str) -> None:
    """Pre-build every display tier for one render. Deliberately NOT called from
    the render/repair/rerender/assembly request path (user 2026-08-09): a 4K
    decode+resize on top of the render's own memory could OOM a small tenant,
    surfacing as a gateway 502 the flight recorder never saw. New renders warm
    lazily on first view (bounded); the boot sweep covers the back-catalogue.
    Kept as a utility. Best-effort; the lazy path is the backstop."""
    full = candidate_image_path(spec_id, cand_id)
    if full is not None:
        try:
            imaging.warm(full, lambda s: _candidate_variant_cache(full, s))
        except Exception:
            pass


def warm_all_candidates() -> int:
    """Build display variants for every existing render across all boards. The
    back-catalogue predates eager warming (user 2026-08-09), so without this the
    first view of a cold board fires a synchronous 4K resize per tile — dozens
    at once saturated a tenant. Sequential and best-effort; concurrency is capped
    in imaging, so it's safe to run in a background thread at boot. Returns the
    count warmed. Skips files whose variants are already fresh (near-instant)."""
    warmed = 0
    root = paths.BOARDS_DIR
    if not root.exists():
        return 0
    for spec_dir in sorted(root.iterdir()):
        if not spec_dir.is_dir():
            continue
        for png in sorted(spec_dir.glob("*.png")):
            try:
                imaging.warm(png, lambda s, p=png: p.with_name(f"{p.stem}.{s}.webp"))
                warmed += 1
            except Exception:
                pass
    return warmed


def _render_ready(p: Path) -> Path:
    """Compose-time backstop for legacy library files: sniff the ACTUAL
    format and transcode anything the engines refuse (AVIF 400'd a live
    generation 2026-08-02) to a cached sibling JPEG. Intake normalizes
    going forward (store.RENDER_SAFE_FORMATS); this rescues files that
    predate it without re-uploading."""
    from PIL import Image
    try:
        with Image.open(p) as im:
            fmt = (im.format or "").upper()
    except Exception as e:
        raise GenerationError(f"unreadable reference image {p.name}: {e}")
    if fmt in store.RENDER_SAFE_FORMATS:
        return p
    safe = p.with_name(f"{p.stem}.render.jpg")
    if not safe.exists():
        with Image.open(p) as im:
            im.convert("RGB").save(safe, "JPEG", quality=95)
    return safe


def _reference_image_paths(refs: list[dict]) -> list[Path]:
    out = []
    for r in refs:
        # A synthetic reference (the composite palette plate) carries its
        # own file: it is a rendering OF references, not a library row.
        if r.get("_plate"):
            out.append(_render_ready(Path(r["_plate"])))
            continue
        p = store.reference_image_path(r["id"])
        if p is None:
            raise GenerationError(f"image file missing for {r['id']}")
        out.append(_render_ready(p))
    return out


def _render_gemini(prompt: str, ref_paths: list[Path],
                   image_size: str, aspect_ratio: str, out_path: Path) -> str:
    from google.genai import types
    from PIL import Image

    contents: list = [prompt]
    for p in ref_paths:
        im = Image.open(p)
        im.load()  # read fully and release the file handle (Windows locks)
        contents.append(im)

    client = _client()
    response = client.models.generate_content(
        model=MODEL,
        contents=contents,
        config=types.GenerateContentConfig(
            response_modalities=["TEXT", "IMAGE"],
            image_config=types.ImageConfig(
                aspect_ratio=aspect_ratio,
                image_size=image_size,
            ),
        ),
    )

    image_part = None
    note_text = []
    for part in (response.parts or []):
        if getattr(part, "text", None):
            note_text.append(part.text)
        elif part.as_image() is not None:
            image_part = part.as_image()
    if image_part is None:
        raise _gemini_sent_nothing(response, note_text)
    image_part.save(out_path)
    return " ".join(note_text)[:2000]


# OpenAI's Image API takes explicit pixel dimensions rather than Gemini's
# size-class + aspect-ratio pair, with hard constraints: edges must be
# multiples of 16, longest edge <= 3840, total pixels <= 8,294,400.
# "512" is the thumbnail budget (user 2026-10-04: "economical with image
# generation by rendering only small thumbnails at first. 512x512?") —
# the area of 512², shaped to whatever aspect the slot asks for.
_OPENAI_AREA = {"512": 512 * 512, "1K": 1024 * 1024, "2K": 2048 * 2048,
                "4K": 3840 * 2160}


def narrative_default() -> str:
    """The text model a call uses when nobody names one: the narrative
    engine this studio HAS. One rule for every narrative call (2026-10-04),
    now including the unattended world build."""
    from . import model_choice
    model_choice.settle()
    return model_choice.runs("text") or model_choice.now("text")["id"] or "gemini"


def thumb_size(provider: str) -> str:
    """The smallest size an engine can be asked for: 1K, on every engine.

    The thumbnail was first asked for at the 512² budget (624x416, 384x688)
    and gpt-image-2 refused both on the first real build, 2026-10-04:
    "Requested resolution is below the current minimum pixel budget". 1K is
    the smallest size proven to render, so it is the floor everywhere;
    the economy is in `quality="medium"`, not in the pixel count. Gemini's
    smallest is 1K too. Kept as a function so a proven smaller size has
    one place to land."""
    return "1K"


def image_engine() -> str:
    """The image model in use, or "" when it can't run. Never another one
    in its place (rule 46)."""
    from . import model_choice
    model_choice.settle()
    return model_choice.runs("image")


def need_image_engine() -> str:
    """The image model in use, or a stop that says why there is none."""
    got = image_engine()
    if not got:
        from . import model_choice
        raise GenerationError(model_choice.why("image") + ". Open Settings, Models.")
    return got


def openai_size(image_size: str, aspect_ratio: str) -> str:
    import math
    ar_w, ar_h = (float(x) for x in aspect_ratio.split(":"))  # 2.55:1 is legal
    area = _OPENAI_AREA[image_size]
    w = math.sqrt(area * ar_w / ar_h)
    if w > 3840:
        w = 3840
    h = w * ar_h / ar_w
    if h > 3840:
        h = 3840
        w = h * ar_w / ar_h
    w, h = (max(256, round(x / 16) * 16) for x in (w, h))
    return f"{w}x{h}"


def legal_openai_size(width: int, height: int) -> str:
    """Snap arbitrary pixel dimensions onto the Images API's legal grid
    (edges ×16, longest edge ≤3840, area ≤8,294,400) without changing the
    aspect — used so repairs can request their source's own resolution."""
    import math
    w, h = float(width), float(height)
    scale = min(3840 / max(w, h), math.sqrt(8_294_400 / (w * h)), 1.0)
    w, h = w * scale, h * scale
    return f"{max(256, round(w / 16) * 16)}x{max(256, round(h / 16) * 16)}"


def _render_openai(prompt: str, ref_paths: list[Path],
                   image_size: str, aspect_ratio: str, out_path: Path,
                   quality: str = "high", model: str = OPENAI_MODEL) -> str:
    import base64

    client = _openai_client(timeout_s=600.0, retries=0)
    size = openai_size(image_size, aspect_ratio)
    try:
        if ref_paths:
            # NOTE: no input_fidelity — gpt-image-2 rejects it (it was a
            # gpt-image-1.x parameter; the API returns invalid_input_fidelity_model).
            files = [p.open("rb") for p in ref_paths]
            try:
                response = client.images.edit(
                    model=model, image=files, prompt=prompt,
                    size=size, quality=quality)
            finally:
                for f in files:
                    f.close()
        else:
            response = client.images.generate(
                model=model, prompt=prompt, size=size, quality=quality)
    except Exception as e:
        raise _wrap_engine_error("OpenAI", e) from e

    if not getattr(response, "data", None) or not response.data[0].b64_json:
        raise GenerationError("OpenAI returned no image.")
    out_path.write_bytes(base64.b64decode(response.data[0].b64_json))
    return getattr(response.data[0], "revised_prompt", "") or ""


def _render_custom(provider: str, prompt: str, ref_paths: list[Path],
                   image_size: str, aspect_ratio: str, out_path: Path) -> str:
    """User-added engine: OpenAI Images API contract at the engine's
    base_url. References attach via images.edit when present; servers that
    return URLs instead of base64 are handled. Provider errors surface
    verbatim — the app can't paper over a third party."""
    import base64
    from openai import OpenAI

    eng = _custom_engine(provider)
    client = OpenAI(api_key=eng["api_key"], base_url=eng["base_url"], max_retries=0)
    size = openai_size(image_size, aspect_ratio)
    name = eng.get("label") or eng["id"]
    try:
        if ref_paths:
            files = [p.open("rb") for p in ref_paths]
            try:
                response = client.images.edit(
                    model=eng["model"], image=files if len(files) > 1 else files[0],
                    prompt=prompt, size=size)
            finally:
                for f in files:
                    f.close()
        else:
            response = client.images.generate(
                model=eng["model"], prompt=prompt, size=size)
    except Exception as e:
        raise _wrap_engine_error(name, e) from e

    data = getattr(response, "data", None)
    if data and getattr(data[0], "b64_json", None):
        out_path.write_bytes(base64.b64decode(data[0].b64_json))
    elif data and getattr(data[0], "url", None):
        # The URL comes from a user-configured engine — https only (no
        # file:// reads into a served artifact), bounded time and size.
        import urllib.request
        url = str(data[0].url)
        if not url.startswith(("https://", "http://")):
            raise GenerationError(
                f"{name} returned a non-HTTP image URL — refused.")
        with urllib.request.urlopen(url, timeout=120) as r:
            img = r.read(64 * 1024 * 1024 + 1)
        if len(img) > 64 * 1024 * 1024:
            raise GenerationError(f"{name} returned an image over 64 MB — refused.")
        out_path.write_bytes(img)
    else:
        raise GenerationError(f"{name} returned no image.")
    return getattr(data[0], "revised_prompt", "") or ""


# The rewriter gets one job: turn the spec into vivid render prose. The spec's
# canon constraints must survive the rewrite verbatim in effect, so the
# instruction pins invention to zero — same rule the spec itself states.
_REWRITER_RULES = """\
You are the render-prompt compiler for a locked film-production art board.
Rewrite the specification below into the strongest possible natural-language
prompt for the image generation tool, the way a director of photography would
describe the finished painting: one flowing description of subject, composition,
light, and paint handling.

Hard rules for your rewrite:
- Anything under DIRECTOR'S CORRECTIONS is the highest-priority rule set in
  the specification. Reproduce every correction in your rewrite — verbatim or
  stronger — and make each described change unmistakable in the prose. Never
  drop, soften, or average a correction against the references, the style
  sections, or your own composition sense. End your prompt by restating each
  correction.
- The CAMERA block is binding framing: carry its shot scale, lens, view,
  angle, and tilt into the prose explicitly — the description must be FROM
  that camera, whatever the attached references show.
- Every item under REQUIRED CONTENT must appear, described concretely.
- Nothing under FORBIDDEN CONTENT or PROJECT RULES may appear, and do
  not invent ANY object, character, creature, symbol, text, or worldbuilding
  the specification does not list. Sparse and specific beats full and generic.
- The VISUAL STYLE section is non-negotiable art direction — bake it into the
  description rather than quoting it.
- Respect the reference-image roles exactly as scoped.
- YOU ARE THE ONLY THING THAT SEES THE ATTACHED REFERENCE IMAGES. The image
  generation tool receives your text and nothing else — never the
  photographs. So "the same recognizable man established by the approved
  likeness reference" instructs it to match NOTHING: it will invent a face
  from whatever adjectives happen to sit near the name. For every attached
  reference, DESCRIBE WHAT YOU ACTUALLY SEE in concrete, drawable terms,
  staying inside that reference's role scope:
  * CHARACTER_LIKENESS — apparent age, build, face shape, skin, hair COLOUR
    and LENGTH and how it is worn, facial hair, eye colour, brow, nose, jaw,
    mouth, and any distinguishing mark. Write the description into the prose
    as fact about the person. Naming him and pointing at an attachment is not
    a description.
  * PROP / VEHICLE / LOCATION / GEOMETRY — form, proportion, construction,
    materials, finish, wear, and colour.
  * STYLE / PALETTE / CINEMATOGRAPHY — medium, brushwork, finish, value range
    and hues, as you see them.
  Describe only what each role controls, and say nothing about what it does
  not — a likeness reference tells you the face, never the costume, the
  lighting, or the camera.
"""

def _rewriter_rules() -> str:
    """Base rewrite rules plus the bible's Drift Prevention Rule, so the
    rewriter acts as the Art Direction Guardian. Read live: bible edits
    propagate without a restart."""
    rules = _REWRITER_RULES
    drift = bible.drift_prevention()
    if drift:
        rules += ("\nBefore finalizing, act as the Art Direction Guardian and "
                  "answer this locked Drift Prevention Rule from the "
                  "specification and attached references alone:\n" + drift +
                  "\nAutomation note: where the rule says generation stops, you "
                  "instead OMIT the uncertain detail entirely — never guess.\n")
    return rules


def _rewriter_instructions() -> str:
    return _rewriter_rules() + """\
Then call the image generation tool exactly once with that prompt.

SPECIFICATION FOLLOWS
=====================
"""


def _draft_instructions() -> str:
    return _rewriter_rules() + """\
Output ONLY the finished render prompt text — no headings, no preamble, no
commentary, no markdown fences.

SPECIFICATION FOLLOWS
=====================
"""

_VERBATIM_INSTRUCTIONS = """\
Call the image generation tool exactly once. Use the following render prompt
verbatim — do not rewrite, expand, trim, or comment on it.

RENDER PROMPT FOLLOWS
=====================
"""


def _chat_model() -> str:
    return load_settings().get("openai_chat_model", "").strip() or OPENAI_CHAT_MODEL


def preferred_provider() -> str:
    """The image model that was chosen, whether or not it can run now; what
    the app would start with when none was."""
    from . import model_choice
    # User ruling 2026-08-20: with an OpenAI key the default is GPT Image 2
    # DIRECT, not the ChatGPT pipeline. CONNECTORS_UI_PLAN C1 had ruled the
    # pipeline; use answered it. All 47 takes in the proving production
    # were rendered by `openai`, and the pipeline's Responses image tool
    # accepts only 1024/1536 sizes (`_chat_tool_size`), so it caps near
    # 1.5K in a product whose first rule is that nothing is ever upscaled.
    # A default that cannot reach the product's own output size is not a
    # recommendation. `model_choice._choices` starts with GPT Image 2 for as
    # long as OpenAI offers it to this key, then the newest one it does.
    return model_choice.now("image")["id"] or DEFAULT_PROVIDER


def draft_render_prose(spec_id: str, panel_id: str, ref_ids: list[str],
                       render_prompt: str = "") -> dict:
    """ChatGPT-style prompt crafting as a first-class, reviewable artifact:
    rewrite the compiled spec into render prose WITHOUT generating an image,
    so the user can edit the exact text before committing a render to it."""
    spec, panel, refs = _resolve_generation_inputs(spec_id, panel_id, ref_ids)
    compiled = (prompt_to_send(spec, panel, refs, render_prompt)[0]
                or compile_panel_prompt(spec, panel, refs))
    client = _openai_client(timeout_s=120.0)
    chat_model = _chat_model()
    try:
        response = client.responses.create(
            model=chat_model, input=_draft_instructions() + compiled)
    except Exception as e:
        raise GenerationError(f"prose draft failed: {e}") from e
    text = (getattr(response, "output_text", "") or "").strip()
    if not text:
        raise GenerationError("prose draft failed: the model returned no text.")
    return {"prose": text, "chat_model": chat_model}


def _chat_tool_size(aspect_ratio: str) -> str:
    """The Responses API image_generation tool accepts ONLY 1024x1024,
    1024x1536, 1536x1024, or auto — arbitrary pixel sizes 400 with
    invalid_value. Pick by orientation; the pipeline therefore caps near
    1.5K regardless of the Size selection — use a direct engine for
    larger renders."""
    try:
        w, h = (int(x) for x in aspect_ratio.split(":"))
    except (ValueError, AttributeError):
        return "auto"
    if w > h:
        return "1536x1024"
    if h > w:
        return "1024x1536"
    return "1024x1024"


def _render_connector(provider: str, prompt: str, ref_paths: list[Path],
                      image_size: str, aspect_ratio: str, out_path: Path) -> str:
    """A render through an enabled connector model. Never a silent
    substitution: any failure raises and states itself — the take is not
    quietly sent to a different engine."""
    from . import connectors as cx
    rec = next((m for m in cx.enabled_records() if m["id"] == provider), None)
    if rec is None:
        raise GenerationError(f"unknown connector model: {provider}")
    key = cx.key_of(rec["connector"])
    if not key:
        raise GenerationError(
            f"{rec['label']} can’t be used because {cx.REGISTRY[rec['connector']]['label']} "
            "isn’t connected. The take was not rendered anywhere else.")
    try:
        if rec["connector"] == "openrouter":
            return cx.openrouter_generate(key, rec["provider_model_id"],
                                          prompt, ref_paths, out_path)
        return cx.fal_generate(key, rec, prompt, ref_paths,
                               image_size, aspect_ratio, out_path)
    except Exception as e:
        raise _wrap_engine_error(rec["label"], e) from e


def _render_openai_chat(prompt: str, ref_paths: list[Path],
                        image_size: str, aspect_ratio: str, out_path: Path,
                        verbatim: bool = False) -> str:
    import base64
    import mimetypes

    client = _openai_client(timeout_s=600.0, retries=0)
    size = _chat_tool_size(aspect_ratio)
    chat_model = _chat_model()

    instructions = _VERBATIM_INSTRUCTIONS if verbatim else _rewriter_instructions()
    content: list[dict] = [{"type": "input_text", "text": instructions + prompt}]
    for p in ref_paths:
        mime = mimetypes.guess_type(p.name)[0] or "image/png"
        b64 = base64.b64encode(p.read_bytes()).decode()
        content.append({"type": "input_image", "image_url": f"data:{mime};base64,{b64}"})

    tool = {"type": "image_generation", "size": size, "quality": "high",
            "input_fidelity": "high", "model": OPENAI_CHAT_IMAGE_MODEL}
    try:
        try:
            response = client.responses.create(
                model=chat_model,
                input=[{"role": "user", "content": content}],
                tools=[tool],
                tool_choice={"type": "image_generation"},
            )
        except Exception as e:
            # Newer image models reject input_fidelity; retry once without it.
            if "input_fidelity" not in str(e):
                raise
            tool.pop("input_fidelity", None)
            response = client.responses.create(
                model=chat_model,
                input=[{"role": "user", "content": content}],
                tools=[tool],
                tool_choice={"type": "image_generation"},
            )
    except Exception as e:
        raise _wrap_engine_error("OpenAI (ChatGPT pipeline)", e) from e

    calls = [o for o in response.output if getattr(o, "type", "") == "image_generation_call"]
    if not calls or not getattr(calls[0], "result", None):
        text = getattr(response, "output_text", "") or "No details provided."
        raise GenerationError(f"OpenAI (ChatGPT pipeline) returned no image. {text[:500]}")
    out_path.write_bytes(base64.b64decode(calls[0].result))

    # Surface the rewrite for diagnostics: this is the prompt the image model
    # actually rendered, the same thing ChatGPT shows as its crafted prompt.
    notes = []
    revised = getattr(calls[0], "revised_prompt", "") or ""
    if revised:
        notes.append(f"REWRITTEN RENDER PROMPT ({chat_model}):\n{revised}")
    text = (getattr(response, "output_text", "") or "").strip()
    if text:
        notes.append(f"MODEL COMMENTARY:\n{text}")
    return "\n\n".join(notes)[:4000]


# --------------------------------------------- where each scene takes place

def _scene_places() -> dict:
    """{scene number: its location, INT/EXT and time of day}, numbered the
    way subject_evidence numbers scenes — by heading, in screenplay order."""
    from . import insights
    cov = insights.locations()
    heads = sorted(((s["line"], g["location"], g.get("int_ext", ""), s["heading"])
                    for g in (cov.get("locations") or []) for s in g.get("scene_list") or []),
                   key=lambda x: x[0])
    out, last = {}, ""
    for n, (_line, loc, ie, heading) in enumerate(heads, 1):
        parts = [p.strip() for p in re.split(r"\s[—-]\s", heading) if p.strip()]
        tod = parts[-1] if len(parts) >= 2 else ""
        # CONTINUOUS / LATER are the screenplay saying "the time we were
        # already in", so they inherit it rather than reach the render.
        if tod.upper() in ("CONTINUOUS", "LATER", "MOMENTS LATER", "SAME", "SAME TIME"):
            tod = last
        last = tod or last
        out[n] = {"location": loc, "int_ext": ie, "time_of_day": tod}
    return out


# ------------------------------------------------- a subject's own portrait

# The subject's own shape, per PRODUCTION_DESIGN_UI_PLAN §3.4: "at the
# subject's own ratio — 1:1.25 for a character, 1.85:1 for a vehicle or a
# prop, and never letterboxed into the other shape." A portrait rendered
# at 16:9 and shown in a 1:1.25 frame is letterboxing by another route, so
# it is rendered in the shape it will be seen in.
# A character is rendered FULL BODY, head to foot, at 9:16 — the
# CAST_CHARACTER plan's generation contract (2026-09-12). The 1:1.25 card
# thumbnail and the face crop are derived from that body shot, so there is
# one picture per character rather than a portrait and a body shot that
# disagree with each other. A vehicle or a prop keeps its landscape plate.
SUBJECT_ASPECT = {"CHARACTER": "9:16", "VEHICLE": "16:9", "PROP": "16:9"}


import threading as _threading
_LIBRARY_WRITE = _threading.Lock()


def subject_languages(subj: dict) -> list[str]:
    """The Bible design language(s) a subject renders under.

    The user's choice wins (`design_language`), then the read's
    assignment (`read_language`). Otherwise the ONE language
    whose keywords its own words name most — and none when they name none
    or two tie, never the first language by default: a global look is a
    truer guess than another faction's."""
    names = bible.design_language_names()
    chosen = str(subj.get("design_language", "")).strip()
    if chosen:
        hit = next((n for n in names if n.casefold() == chosen.casefold()), None)
        return [hit] if hit else []
    # The read's own assignment next: a model reading the screenplay says
    # which design language each subject belongs to (2026-10-16). Matching
    # the screenplay's quoted lines instead was tried and mislabelled a
    # coalition colonel as the descendants, because her scenes talk about
    # them — a wrong faction is worse than the general look.
    read = str(subj.get("read_language", "")).strip()
    if read:
        hit = next((n for n in names if n.casefold() == read.casefold()), None)
        if hit:
            return [hit]
    hay = " ".join([str(subj.get("name", "")), str(subj.get("subtitle", "")),
                    str(subj.get("description", "")),
                    *[str(t) for t in subj.get("traits") or []]])
    sections = bible.parse_sections(bible.load_text())
    low = hay.lower()
    hits = {n: sum(1 for k in bible._section_keywords(n, sections[n]) if k in low)
            for n in names}
    best = max(hits.values(), default=0)
    top = [n for n, h in hits.items() if h == best]
    # One language, the clear winner. Two factions' rules in one portrait
    # is a muddle, so a tie is the global look until the user picks.
    return top if best and len(top) == 1 else []


# How many of a cast member's own pictures a new one is matched to.
OWN_PICTURES_SENT = 6
_SAME_SUBJECT = {
    "CHARACTER": ("who this is: the face, build, skin, hair, age, and what they wear and carry",
                  "pose, expression, framing, lighting, or background"),
    "VEHICLE": ("exactly which vehicle this is: its proportions, body shape, colors, markings, "
                "lights, wheels, fittings and interior", "viewing angle, lighting, or background"),
    "PROP": ("exactly which object this is: its design, construction, materials and markings",
             "viewing angle, lighting, or background"),
}


def _own_pictures(subj: dict, provider: str, room: int) -> list[dict]:
    """The pictures of this cast member the user has accepted, the key image
    first, with one shared job: a new picture is of the same one (user
    2026-12-29). Nothing for an engine that cannot be shown a picture."""
    if not sends_plates(provider):
        return []
    from .design import pictures_of
    kind = subj.get("kind", "CHARACTER")
    controls, never = _SAME_SUBJECT[kind]
    ok = pictures_of(subj, {r["id"]: r for r in store.list_references()})[0]
    return [{**r, "role": f"{store.SUBJECT_ROLE_PREFIX[kind]} — {subj['name'].upper()}",
             "controls": [controls], "does_not_control": [never], "matched": False}
            for r in ok if store.reference_image_path(r["id"])][:max(0, min(OWN_PICTURES_SENT, room))]


def subject_portrait(sid: str, provider: str = "", size: str = "1K",
                     quality: str = "") -> dict:
    """Render one reference image FOR a subject, from its own words.

    The upload door already existed; this is the other one the user asked
    for (2026-08-31: "the option to upload or generate an image"). It ends
    exactly where the upload ends — an approved reference carrying the
    subject's role, linked to its card — so nothing downstream can tell
    the two apart, and Reject in Reference is the recourse for both.

    It renders under the SAME conditions a panel does: the Bible's
    rendering language and the approved style anchors. A portrait made
    outside the art direction would be a picture of a person rather than
    a reference for this production.
    """
    subj = store.get_subject(sid)
    if subj is None:
        raise GenerationError(f"unknown subject: {sid}")
    provider = provider or need_image_engine()
    if provider not in all_providers():
        raise GenerationError(f"provider must be one of {sorted(all_providers())}")
    # Cast before drawn (2026-10-17). The mock engine draws no one.
    if provider != "mock":
        from . import casting
        subj = casting.ensure(subj)

    # Under the subject's OWN design language (2026-10-16). It asked for
    # context with nothing to match on, and keyword inference on an empty
    # string falls back to the first language — so every character was
    # drawn in one faction's look.
    langs = subject_languages(subj)
    language = (bible.render_context("", design_languages=langs, scene_lessons=[])
                or load_style_bible().strip())
    if not language:
        raise GenerationError(
            "no rendering language — save the Art Direction Bible before "
            "generating a subject reference, or the render would invent one.")
    # Same refusal the probe makes, for the same reason: a bible that
    # contradicts the rendering anchor would spend a render proving it.
    clash = bible.anchor_conflicts()
    if clash:
        raise GenerationError(
            "; ".join(clash) + ". Re-draft the Bible, or set the anchor back "
            "— this renders FROM the Bible.")

    words = [w for w in (subj.get("description", ""), subj.get("subtitle", ""))
             if str(w).strip()]
    traits = [str(t).strip() for t in (subj.get("traits") or []) if str(t).strip()]
    if not words and not traits:
        raise GenerationError(
            f"{subj['name']} has no description and no traits. A reference "
            "rendered from a name alone is the engine's invention, not this "
            "production's — write who this is first.")

    kind = subj.get("kind", "CHARACTER")
    own = _own_pictures(subj, provider, MAX_REFERENCE_IMAGES)
    # The swatches are one plate, and the look takes what room is left.
    sent = (own + palette_plate.collapse(store.auto_style_references(langs))
            )[:MAX_REFERENCE_IMAGES]
    parts = [
        f"REFERENCE PLATE — {kind} — {subj['name'].upper()}",
        "",
        "Render ONE reference image of this subject, under the art direction "
        "below. This is a production's own reference plate: the subject "
        "isolated and legible, not a scene and not a story moment.",
        "",
        language,
        "",
        "THE SUBJECT",
        f"{subj['name']} — {kind.lower()}.",
    ]
    if words:
        parts.append(" ".join(str(w).strip() for w in words))
    # Heritage (user 2026-10-17): unstated, the engine casts everyone
    # white. The casting step states it, from the screenplay or from the
    # place it is set; the user can change it.
    from .casting import altered as _altered, heritage_line as _heritage
    if kind == "CHARACTER" and _heritage(subj):
        parts.append(f"Heritage: {_heritage(subj)}. Cast exactly this.")
    # An altered human (2026-10-21) is still cast, and the screenplay's
    # changes to the body are drawn over it: the Genetics are not an
    # everyday person in costume.
    if kind == "CHARACTER" and _altered(subj):
        parts.append(f"ALTERED BODY: {_altered(subj)}. The screenplay changes "
                     "this body; draw it so. It is not an ordinary person.")
    if own:
        n = len(own)
        parts += ["", "THE SAME SUBJECT",
                  f"{'Image 1 is an approved picture' if n == 1 else f'Images 1–{n} are approved pictures'} "
                  f"of {subj['name']}. Render the same one again: anyone who knows "
                  "these pictures must recognize it at once. "
                  + ("Image 1 is the key image. Where the pictures differ, or the words "
                     "below differ from them, follow image 1. " if n > 1 else
                     "Where the words below differ from it, follow image 1. ")
                  + "Do not copy a background, or repeat the same picture."]
    if traits:
        parts += ["", "EVERY ONE OF THESE MUST BE TRUE AND VISIBLE:"]
        parts += [f"- {t}" for t in traits]
    # Time and Place ride in `language` — the Bible's TIME AND PLACE section.
    parts += ["", "Show only what the words above "
                  + ("and the pictures of this subject " if own else "")
                  + "support. Invent no garment, "
                  "marking, era or equipment they do not state."]
    # Condition is the world's, not the subject's to state (2026-10-21:
    # the world texture reached walls and never clothes, so a decayed
    # world's people came out clean). Wear is not a garment.
    parts += ["", "CONDITION", "The condition of everything they wear and carry, "
              "and of their skin and hair — wear, dirt, repair, damage or polish — "
              "comes from their world: the world texture in the art direction above "
              "and their design language's own condition. A subject from a decayed "
              "world wears decay; one from a pristine world is pristine. Apply it "
              "even where the words above do not mention it."]
    # One look (user 2026-10-17). A screenplay describes a character as the
    # script meets them — "first seen in a bathing-suit photograph ... as
    # an actress backstage, she wears Elizabethan costume" — and the engine
    # answered with half a swimsuit and half a gown on one body. Pick one.
    parts += ["", "ONE LOOK",
              "If the words above describe this subject at more than one "
              "moment, in more than one costume, or in more than one "
              "condition, show ONLY the first one described, complete and "
              "whole. Never put parts of two costumes on one body, never "
              "split the subject down the middle, never show two versions "
              "side by side. A line above that belongs only to a look you are "
              "not showing is left out, even under MUST BE TRUE."]
    if kind == "CHARACTER":
        parts += ["", "FRAMING", "Full body, head to foot, inside the frame with "
                      "room above and below. Neutral standing pose, facing "
                      "camera, arms at the sides. Flat grey ground, no set, no "
                      "props the words do not state, no cast shadow."]
    if sent:
        parts += ["", "APPROVED REFERENCE ROLES",
                  "Each attached reference image controls ONLY its assigned scope. "
                  "Match it closely within that scope; it controls nothing else."]
        parts += _reference_role_lines(sent)
    parts += ["", "Render a single full-bleed image. No text, labels, or borders."]
    prompt = chr(10).join(parts)
    _require_prompt_fits(provider, prompt)

    aspect = SUBJECT_ASPECT.get(kind, "4:5")
    ref_paths = _reference_image_paths(sent)
    # A private temp file per render: a shared one let two portraits
    # rendering at once read, or delete, each other's paid image. This
    # avoids the single fixed path `data/subject_render.png` being reused
    # across calls and then unlinked in `finally`.
    import tempfile
    paths.ensure_dirs()
    fd, tmp = tempfile.mkstemp(prefix=".subject-", suffix=".png", dir=paths.DATA)
    os.close(fd)
    out = Path(tmp)
    try:
        render_to(provider, prompt, ref_paths, size, aspect, out,
                  verbatim=True, quality=quality)
        data = out.read_bytes()
    finally:
        out.unlink(missing_ok=True)

    role = f"{store.SUBJECT_ROLE_PREFIX[kind]} — {subj['name'].upper()}"
    # The library and the cast file are read-modify-write; the world build
    # renders several portraits at once, so their WRITES take turns.
    with _LIBRARY_WRITE:
        ref = store.add_reference(
            f"{subj['name']}.png", data, role, [], [],
            notes=f"generated reference for subject {subj['name']} ({sid}) "
                  f"by {provider}")
        store.link_subject_ref(sid, ref["id"])
    # It lands PROVISIONAL, not approved. Asking for a render is not the
    # same as accepting the one that came back, and the plan puts Accept /
    # Reject under the frame for exactly that (2026-09-12, replacing the
    # 2026-08-18 "the ask IS the review" reading — which was true of a
    # supplied plate, where the user had already SEEN the picture).
    # add_reference already defaults to PROVISIONAL — the change here is
    # the REMOVAL of the approve call that used to follow it.
    return {"subject": sid, "reference": ref["id"], "provider": provider,
            "aspect_ratio": aspect, "status": ref["status"], "design_languages": langs}


# ------------------------------------------------------------- region repair

# What each take under way was really sent, for the page to show while it
# waits. Memory only: the finished take keeps its own prompt.
_SENT: dict[str, dict] = {}


def keep_sent(job: str, prompt: str, said: str, notes: list[str]) -> None:
    """Called with the text handed to the model, just before it goes. The
    answer to "did it hear me" is read from that text, never assumed."""
    if not job:
        return

    def plain(x: str) -> str:
        return " ".join(x.split()).casefold()
    text, mine = plain(prompt), plain(said)
    while len(_SENT) >= 50:
        _SENT.pop(next(iter(_SENT)), None)
    _SENT[job] = {"prompt": prompt, "said": bool(mine) and mine in text,
                  "follows": [n for n in notes
                              if plain(n) != mine and plain(n) in text]}


def what_was_sent(job: str) -> dict:
    return _SENT.get(job) or {"prompt": ""}


# The takes being made now, so a page that was reloaded can show them and pick
# them up. Memory only: a restart ends the work too.
_MAKING: dict[str, dict] = {}


def listed(kind: str):
    """Keep this call in the list until it ends, whichever way it ends. A take
    it is made from is held meanwhile (reading_take)."""
    def wrap(fn):
        sig = inspect.signature(fn)

        @functools.wraps(fn)
        def run(*args, **kw):
            got = sig.bind(*args, **kw)
            got.apply_defaults()
            x = got.arguments
            of, panel = x.get("cand_id", ""), x.get("panel_id", "MATERIALS")
            if of:
                panel = (get_candidate(x["spec_id"], of) or {}).get("panel_id", "")
            job = x.get("job") or uuid.uuid4().hex
            _MAKING[job] = {
                "production": paths.ACTIVE_PROJECT, "spec_id": x["spec_id"],
                "panel": panel, "job": job, "kind": kind, "of": of,
                "engine": x["provider"], "started": store.utcnow(),
                "asked": x.get("note", x.get("instruction"))}
            try:
                with reading_take(of):
                    return fn(*args, **kw)
            finally:
                _MAKING.pop(job, None)
        return run
    return wrap


def being_made(spec_id: str) -> list[dict]:
    return [m for m in list(_MAKING.values()) if m["spec_id"] == spec_id
            and m["production"] == paths.ACTIVE_PROJECT]


# What Gemini 3 Pro Image makes at 1K, from its documentation. 2K and 4K are
# exactly two and four times it.
_GEMINI_1K = {"1:1": (1024, 1024), "2:3": (848, 1264), "3:2": (1264, 848),
              "3:4": (896, 1200), "4:3": (1200, 896), "4:5": (928, 1152),
              "5:4": (1152, 928), "9:16": (768, 1376), "16:9": (1376, 768),
              "21:9": (1584, 672)}


def _gemini_shape(w: int, h: int) -> str:
    return min(_GEMINI_1K, key=lambda a: abs(aspect_value(a) - w / max(1, h)))


def _edit_size(provider: str, w: int, h: int) -> tuple[str, str, int, int]:
    """The shape and size to ask an edit for: the smallest that covers the
    picture, or the largest the model makes. Last, its pixels."""
    if provider == "gemini":
        shape = _gemini_shape(w, h)
        a, b = _GEMINI_1K[shape]
        k = next((k for k in (1, 2, 4) if a * k >= w and b * k >= h), 4)
        return shape, f"{k}K", a * k, b * k
    a, b = (max(256, -(-x // 16) * 16) for x in (w, h))
    if max(a, b) > 3840 or a * b > 8_294_400:
        a, b = (int(x) for x in legal_openai_size(w, h).split("x"))
    return "", f"{a}x{b}", a, b


@store.draws
@listed("edit")
def repair_region(spec_id: str, cand_id: str, mask_png: bytes,
                  instruction: str, ref_ids: list[str] | None = None,
                  provider: str = "openai", job: str = "") -> dict:
    """Painted-mask fix (M7): regenerate ONLY the masked region of a candidate,
    optionally anchored by references. The mask PNG must match the source image
    dimensions, transparent where the repair goes. The engine supplies only
    the patch: its output is composited back into the ORIGINAL image, so
    pixels outside the mask are carried over bit-identical — provider
    re-encoding can never touch them (user-confirmed artifact source,
    2026-07-30). OpenAI paints from a true mask; Gemini from a
    magenta-highlighted guide copy."""
    from common import stable_hash
    from PIL import Image
    import io

    if not can_edit(provider) and not (
            provider == "mock" and mock_enabled()):
        raise GenerationError(
            "That model cannot change part of a picture. Use an OpenAI image "
            "model or Gemini.")
    instruction = (instruction or "").strip()
    if not instruction:
        raise GenerationError("describe what should change in the masked region")
    src = get_candidate(spec_id, cand_id)
    if src is None:
        raise KeyError(cand_id)
    src_path = candidate_image_path(spec_id, cand_id)
    if src_path is None:
        raise GenerationError(f"image file missing for {cand_id}")

    refs = []
    # "-REF-0012" is one the user turned off.
    for rid in (x for x in ref_ids or [] if not str(x).startswith("-")):
        r = store.get_reference(rid)
        if r is None:
            raise KeyError(f"unknown reference: {rid}")
        if r["status"] != "APPROVED":
            raise GenerationError(f"{rid} is not APPROVED")
        refs.append(r)

    src_im = guide_im = None
    with Image.open(io.BytesIO(mask_png)) as m, Image.open(src_path) as s:
        src_w, src_h = s.size
        if m.size != s.size:
            raise GenerationError(
                f"mask is {m.size[0]}x{m.size[1]} but the image is "
                f"{s.size[0]}x{s.size[1]} — they must match")
        # Painted all over, the result is a picture of its own.
        whole = m.convert("RGBA").getchannel("A").getextrema()[1] < 128
        shape, ask, most_w, most_h = _edit_size(provider, src_w, src_h)
        if provider != "mock" and not whole and (most_w < src_w or most_h < src_h):
            raise GenerationError(
                f"This take is {src_w} × {src_h}, and this model makes at most "
                f"{most_w} × {most_h}, so the painted part would be blurry. "
                "Nothing was spent. Use another model, or edit the whole picture.")
        if provider == "gemini":
            src_im = s.convert("RGB")
            # Mask is opaque where the image stays, transparent where the
            # repair goes — turn that hole into a visible magenta highlight.
            hole = m.convert("RGBA").getchannel("A").point(
                lambda a: 255 if a < 128 else 0)
            tint = Image.blend(src_im, Image.new("RGB", src_im.size,
                                                 (255, 0, 255)), 0.55)
            guide_im = Image.composite(tint, src_im, hole)

    idents = []
    for s_rec in store.list_subjects():
        if s_rec["name"].casefold() in instruction.casefold() and (
                s_rec.get("traits") or s_rec.get("subtitle")):
            idents.append(f"- {s_rec['name']} ({s_rec['kind']}): "
                          + " ".join([s_rec.get("subtitle", "")]
                                     + s_rec.get("traits", [])).strip())

    if provider == "gemini":
        lines = [
            "REGION REPAIR — targeted edit of an existing production render.",
            "The FIRST attached image is the source render. The SECOND is the "
            "same render with the repair region highlighted in magenta — the "
            "magenta is a location guide ONLY and must never appear in your "
            "output.",
            "Reproduce the source render EXACTLY — same composition, content, "
            "light, and paint style — changing ONLY what lies inside the "
            "highlighted region. The change must blend seamlessly with its "
            "surroundings.",
        ]
        refs_head = ("ATTACHED REFERENCES (after the source and guide images) "
                     "— each controls only its role:")
    else:
        lines = [
            "REGION REPAIR — masked edit of an existing production render.",
            "Edit ONLY the masked (transparent) region. Everything outside it "
            "must remain EXACTLY as it is — same content, same light, same "
            "paint style. The repair must blend seamlessly with its "
            "surroundings.",
        ]
        refs_head = ("ATTACHED REFERENCES (after the source image) — each "
                     "controls only its role:")
    lines += ["", "CHANGE REQUESTED", instruction]
    if idents:
        lines += ["", "SUBJECT IDENTITIES — render exactly, never a generic "
                  "substitute:"] + idents
    if refs:
        lines += ["", refs_head]
        lines += [f"- {r['id']}: {r['role']}" for r in refs]
    prompt = "\n".join(lines)

    ref_paths = _reference_image_paths(refs)
    new_id = _new_candidate_id()
    # Refuse before the spend, not after it: a full volume used to
    # surface as a 502 from the middle of a paid render (2026-08-07).
    _require_room("this repair")
    keep_sent(job, prompt, instruction, [])
    d = _spec_board_dir(spec_id)
    out_path = d / f"{new_id}.png"
    notes = ""

    if provider == "mock":
        # A visibly-different patch; the mask composite below still carries
        # every outside-mask pixel over bit-identical.
        mockflow.repair_patch(src_path, out_path)
        notes = mockflow.NOTES
        model_used = mockflow.MODEL_NAME
    elif provider == "gemini":
        from google.genai import types

        contents: list = [prompt, src_im, guide_im]
        for p in ref_paths:
            _im = Image.open(p)
            _im.load()  # release the handle before the long model call
            contents.append(_im)
        # Gemini accepts only its own shapes, and makes 1K when no size is
        # named, so the nearest shape goes at a size that covers the source.
        cfg = {"response_modalities": ["TEXT", "IMAGE"],
               "image_config": types.ImageConfig(aspect_ratio=shape, image_size=ask)}
        try:
            response = _client().models.generate_content(
                model=MODEL, contents=contents,
                config=types.GenerateContentConfig(**cfg))
        except Exception as e:
            raise _named_failure(provider, e) or GenerationError(
                f"region repair failed: {e}") from e
        image_part, note_text = None, []
        for part in (response.parts or []):
            if getattr(part, "text", None):
                note_text.append(part.text)
            elif part.as_image() is not None:
                image_part = part.as_image()
        if image_part is None:
            raise _gemini_sent_nothing(response, note_text)
        image_part.save(out_path)
        notes = " ".join(note_text)[:2000]
        model_used = MODEL
    else:
        import base64

        client = _openai_client(timeout_s=600.0, retries=0)
        files = [src_path.open("rb")]
        files += [p.open("rb") for p in ref_paths]
        try:
            # Request the source's own resolution: without a size the
            # provider returns its ~1.6MP default, so every repair pass was
            # silently downscaling AND re-encoding the whole canvas — the
            # compounding texture-mush artifact of chained repairs.
            response = client.images.edit(
                model=openai_image_model(provider),
                image=files if len(files) > 1 else files[0],
                mask=("mask.png", mask_png, "image/png"),
                prompt=prompt, quality="high",
                size=ask)
        except Exception as e:
            raise _named_failure(provider, e) or GenerationError(
                f"region repair failed: {e}") from e
        finally:
            for f in files:
                f.close()
        if not getattr(response, "data", None) or not response.data[0].b64_json:
            raise GenerationError("OpenAI returned no image for the repair.")
        out_path.write_bytes(base64.b64decode(response.data[0].b64_json))
        model_used = openai_image_model(provider)

    # THE MASK IS ENFORCED HERE, NOT TRUSTED THERE (user-confirmed 2026-07-30:
    # the masked edit itself introduces speckle/crackle — the API re-encodes
    # every pixel of the canvas, mask or no mask). So the model only supplies
    # the painted region: its output is composited into the ORIGINAL image,
    # and every pixel outside your paint is carried over bit-identical. A
    # feathered edge blends the seam. Applies to both engines — this also
    # hard-clips Gemini's guided-edit drift outside the region.
    from PIL import ImageFilter
    with Image.open(out_path) as patch_img, Image.open(src_path) as src_img, \
            Image.open(io.BytesIO(mask_png)) as m2:
        src_rgb = src_img.convert("RGB")
        patch = patch_img.convert("RGB")
        # It is paid for, so it is kept, and the take says so.
        small = patch.width < src_w or patch.height < src_h
        if whole:
            composed = patch        # its own size and shape, never stretched
        else:
            if patch.size != src_rgb.size:
                patch = patch.resize(src_rgb.size, Image.LANCZOS)
            hole = m2.convert("RGBA").getchannel("A").point(
                lambda a: 255 if a < 128 else 0)
            hole = hole.filter(ImageFilter.GaussianBlur(6))
            composed = Image.composite(patch, src_rgb, hole)
        composed.save(out_path)

    with Image.open(out_path) as im:
        width, height = im.size

    spec = store.get_spec(spec_id) or {}
    record = {
        "candidate_id": new_id,
        "specification_id": spec_id,
        "spec_hash": stable_hash(spec) if spec else src.get("spec_hash", ""),
        "rendered_spec": (src.get("rendered_spec")
                          or approval_snapshot(spec, src.get("panel_id", ""))),
        "panel_id": src.get("panel_id", ""),
        "kind": "repair",
        **({"location": src["location"]} if src.get("location") else {}),
        "repaired_from": cand_id,
        "asked_for": instruction,
        "status": "CANDIDATE",
        "provider": provider,
        "model": model_used,
        "warnings": [] if not small else [
            "This edit came back smaller than the take it was made from." if whole else
            "The painted part came back smaller than this take, so it may look soft."],
        "image_size": src.get("image_size", "-"),
        "aspect_ratio": src.get("aspect_ratio", "-"),
        "width": width, "height": height,
        "references": [{"id": r["id"], "role": r["role"],
                        "sha256": r.get("sha256", "")} for r in refs],
        "prompt": prompt,
        "model_notes": ((f"edit of the whole of {cand_id}" if whole else
                         f"region repair of {cand_id} — outside-mask pixels "
                         "carried over from the source unchanged (composited)")
                        + (f" — {notes}" if notes else "")),
        "created_at": store.utcnow(),
    }
    store._atomic_write_json(d / f"{new_id}.json", record)
    return record


def nearest_catalog_aspect(width: int, height: int) -> str:
    value = width / max(1, height)
    return min(ASPECT_CATALOG,
               key=lambda a: abs(aspect_value(a["id"]) - value))["id"]


RERENDER_PROMPT = """FULL-FIDELITY RE-RENDER of an approved production take.
Reproduce the attached source image EXACTLY — same composition, same contents,
same light, same palette, same paint handling — at full output resolution.
This is a re-performance for resolution, not a variation: add no objects,
remove none, reinterpret nothing. Where the small source could not hold
detail, render that detail truthfully within the forms it already shows —
never invent new content to fill space.

DAMAGE IS NOT CONTENT: the source is a small, generation-degraded file. Its
compression noise, speckle, white dot sparkle, crackle, embossed or
fingerprint-like repetition, and any dense repeating micro-pattern are file
damage — do NOT reproduce them. Repaint those regions as clean, coherent,
readable surfaces: ground reads as ground, grass as grass, in large value
shapes. Texture only where it states material, scale, or wear."""


@store.draws
@listed("full")
def rerender_full(spec_id: str, cand_id: str, image_size: str = "4K",
                  provider: str = "openai", job: str = "") -> dict:
    """Re-performance for resolution: the take is fed to the engine as its
    own sole anchor with a locked reproduce-exactly instruction and rendered
    at the requested size. Detail is re-synthesized, never interpolated —
    this is the sanctioned answer to a good take trapped at low resolution
    (the no-upscaling rule stands). Lineage recorded as kind: rerender."""
    from common import stable_hash
    from PIL import Image

    if not can_edit(provider) and not (
            provider == "mock" and mock_enabled()):
        raise GenerationError("That model cannot redraw a take. Use an OpenAI "
                              "image model or Gemini.")
    if image_size not in IMAGE_SIZES:
        raise GenerationError(f"image_size must be one of {sorted(IMAGE_SIZES)}")
    src = get_candidate(spec_id, cand_id)
    if src is None:
        raise KeyError(cand_id)
    src_path = candidate_image_path(spec_id, cand_id)
    if src_path is None:
        raise GenerationError(f"image file missing for {cand_id}")
    with Image.open(src_path) as im:
        src_w, src_h = im.size
    aspect = nearest_catalog_aspect(src_w, src_h)

    new_id = _new_candidate_id()
    # Refuse before the spend, not after it: a full volume used to
    # surface as a 502 from the middle of a paid render (2026-08-07).
    _require_room("this re-render")
    d = _spec_board_dir(spec_id)
    out_path = d / f"{new_id}.png"
    notes = ""

    if provider == "mock":
        notes = mockflow.render(RERENDER_PROMPT, [src_path], image_size,
                                aspect, out_path)
        model_used = mockflow.MODEL_NAME
    elif openai_image_model(provider):
        import base64
        client = _openai_client(timeout_s=600.0, retries=0)
        with src_path.open("rb") as f:
            try:
                response = client.images.edit(
                    model=openai_image_model(provider), image=f,
                    prompt=RERENDER_PROMPT,
                    quality="high", size=openai_size(image_size, aspect))
            except Exception as e:
                raise _named_failure(provider, e) or GenerationError(
                f"re-render failed: {e}") from e
        if not getattr(response, "data", None) or not response.data[0].b64_json:
            raise GenerationError("OpenAI returned no image for the re-render.")
        out_path.write_bytes(base64.b64decode(response.data[0].b64_json))
        model_used = openai_image_model(provider)
    else:
        from google.genai import types
        with Image.open(src_path) as s:
            src_im = s.convert("RGB")
        # With no shape named it makes 1K, whatever size was asked for.
        aspect = _gemini_shape(src_w, src_h)
        cfg = {"response_modalities": ["TEXT", "IMAGE"],
               "image_config": types.ImageConfig(
                   aspect_ratio=aspect, image_size=image_size)}
        try:
            response = _client().models.generate_content(
                model=MODEL, contents=[RERENDER_PROMPT, src_im],
                config=types.GenerateContentConfig(**cfg))
        except Exception as e:
            raise _named_failure(provider, e) or GenerationError(
                f"re-render failed: {e}") from e
        image_part, note_text = None, []
        for part in (response.parts or []):
            if getattr(part, "text", None):
                note_text.append(part.text)
            elif part.as_image() is not None:
                image_part = part.as_image()
        if image_part is None:
            raise _gemini_sent_nothing(response, note_text)
        image_part.save(out_path)
        notes = " ".join(note_text)[:2000]
        model_used = MODEL

    with Image.open(out_path) as im:
        width, height = im.size
    warnings = []
    if width <= src_w and height <= src_h:
        warnings.append(
            f"re-render returned {width}x{height} — no larger than the "
            f"{src_w}x{src_h} source; try the other engine or 4K")

    spec = store.get_spec(spec_id) or {}
    record = {
        "candidate_id": new_id,
        "specification_id": spec_id,
        "spec_hash": stable_hash(spec) if spec else src.get("spec_hash", ""),
        "rendered_spec": (src.get("rendered_spec")
                          or approval_snapshot(spec, src.get("panel_id", ""))),
        "panel_id": src.get("panel_id", ""),
        "kind": "rerender",
        **({"location": src["location"]} if src.get("location") else {}),
        "rerendered_from": cand_id,
        "status": "CANDIDATE",
        "provider": provider,
        "model": model_used,
        "image_size": image_size,
        "aspect_ratio": aspect,
        "width": width, "height": height,
        "warnings": warnings,
        "references": [],
        "prompt": RERENDER_PROMPT,
        "model_notes": (f"full-fidelity re-render of {cand_id} "
                        f"({src_w}x{src_h} source)" + (f" — {notes}" if notes else "")),
        "created_at": store.utcnow(),
    }
    store._atomic_write_json(d / f"{new_id}.json", record)
    return record


class OutOfCredits(GenerationError):
    """The engine's account has no money left. Every further call fails
    the same way, so whoever sees this stops asking (2026-10-17: a build
    went on to send eleven more requests to an empty account, then said
    "World visualized")."""


_NO_CREDIT = ("insufficient_quota", "credit_balance_exhausted", "billing_hard_limit",
              "no credits remaining", "exceeded your current quota")


def out_of_credits(err) -> bool:
    text = str(err).lower()
    return any(k in text for k in _NO_CREDIT)


class KeyRefused(GenerationError):
    """The provider did not accept the key. Kept as that engine's last test,
    so every page says so before the next try."""


@store.writes
def record_engine_test(provider: str, ok: bool, detail: str = "") -> None:
    from . import model_choice
    provider = model_choice.account_of(provider)     # the key is the account's
    if provider in ("openrouter", "fal"):
        from . import connectors as cx
        if not ok:
            cx.note_refused(provider, detail)
        return
    s = load_settings()
    tests = s.get("engine_tests", {})
    if provider == "openai":
        tests.pop("openai-chat", None)
    tests[provider] = {"ok": ok, "at": store.utcnow(),
                       **({"detail": detail[:200]} if detail else {})}
    s["engine_tests"] = tests
    save_settings(s)


def note_refused_text(provider: str, e: Exception) -> None:
    """A read or a rewrite was turned away because of the key, so every page
    says so before the next try."""
    if key_refused(e):
        from . import model_choice
        record_engine_test(provider, False,
                           f"{model_choice.account_name(provider)} refused its key.")


def _named_failure(provider: str, e: Exception) -> GenerationError | None:
    """The failures with a fix of their own, named the same way whichever
    way the picture was being made. None for anything else."""
    from . import model_choice
    who = all_providers().get(provider, {}).get("label", provider)
    # Money and keys belong to the account, so it is the account that is named.
    paid = model_choice.account_name(model_choice.account_of(provider))
    if out_of_credits(e):
        return OutOfCredits(f"{paid} is out of credits. Add credits to that "
                            "account, then run it again.")
    if key_refused(e):
        said = f"{paid} refused its key. Update the key in Settings, or use another model."
        record_engine_test(provider, False, said)
        return KeyRefused(said)
    if not isinstance(e, GenerationError) and any(m in str(e).lower() for m in _SAFETY_MARKS):
        return _wrap_engine_error(who, e)
    return None


_BLOCKED = ("SAFETY", "PROHIBITED", "BLOCKLIST", "SPII")


def _gemini_sent_nothing(response, note_text: list[str]) -> GenerationError:
    """Gemini answers a refusal with an empty success, so the reason has to
    be read off the response."""
    said = " ".join(note_text)[:500]
    whys = [getattr(getattr(response, "prompt_feedback", None), "block_reason", None)]
    whys += [getattr(c, "finish_reason", None)
             for c in (getattr(response, "candidates", None) or [])]
    for why in whys:
        name = str(getattr(why, "name", why) or "").upper()
        if any(b in name for b in _BLOCKED):
            return _wrap_engine_error("Gemini", Exception(
                f"blocked by its {name.lower().replace('_', ' ')} filter. {said}".strip()))
    return GenerationError("Gemini returned no image. " + (said or "No details provided."))


def render_to(provider: str, prompt: str, ref_paths: list[Path],
              image_size: str, aspect_ratio: str, out: Path,
              verbatim: bool = False, quality: str = ""):
    """Every render goes through here, so an empty account is named once,
    plainly, wherever it happens."""
    try:
        return _render_to(provider, prompt, ref_paths, image_size, aspect_ratio, out,
                          verbatim=verbatim, quality=quality)
    except (OutOfCredits, KeyRefused):
        raise
    except Exception as e:
        named = _named_failure(provider, e)
        if named:
            raise named from e
        raise


def _render_to(provider: str, prompt: str, ref_paths: list[Path],
               image_size: str, aspect_ratio: str, out: Path,
               verbatim: bool = False, quality: str = ""):
    """Render one image to `out` on `provider`. The panel's dispatch, made
    callable so another caller cannot drift from it: several copies of
    this branch existed and one had already lost the custom and connector
    engines, sending those renders to gemini instead (review 2026-10-04)."""
    if provider == "mock":
        return mockflow.render(prompt, ref_paths, image_size, aspect_ratio, out)
    if provider == "openai-chat":
        return _render_openai_chat(prompt, ref_paths, image_size, aspect_ratio,
                                   out, verbatim=verbatim)
    if provider.startswith("custom:"):
        return _render_custom(provider, prompt, ref_paths, image_size,
                              aspect_ratio, out)
    if provider.startswith(("or:", "fal:")):
        return _render_connector(provider, prompt, ref_paths, image_size,
                                 aspect_ratio, out)
    if openai_image_model(provider):
        # `quality` is the one OpenAI-only lever: thumbnails ask for
        # "medium"; panels keep the default, "high".
        return _render_openai(prompt, ref_paths, image_size, aspect_ratio, out,
                              model=openai_image_model(provider), **({"quality": quality} if quality else {}))
    return _render_gemini(prompt, ref_paths, image_size, aspect_ratio, out)


# ------------------------------------------------- the pipeline, for look-dev

# Every picture the world build and the model test make goes through the
# panel pipeline ITSELF (user 2026-10-16: "If these images in this first
# pass do not represent the product's rendering pipeline, they are
# useless."). Not a prompt that resembles a panel's: the same
# compile_panel_prompt, the same Bible selection, anchors, palette plate,
# cinematography grammar, camera defaults, answered design decisions and
# project rules — over a panel built from what the screenplay read says.
# No Bible, no picture: a first pass rendered before the real Bible would
# show a pipeline the product does not have.

def lookdev_inputs(*, look_id: str, subject: str, purpose: str,
                   required: list | None = None, design_languages: list | None = None,
                   environments: list | None = None, location: str = "",
                   int_ext: str = "", time_of_day: str = "", scene: str = "",
                   board_type: str = "SCENE", atmosphere: str = "",
                   render_intent: str = "", forbidden: list | None = None,
                   answers: dict | None = None,
                   subject_refs: list | None = None,
                   place: dict | None = None,
                   camera: str = "") -> tuple[str, list[dict]]:
    """The prompt and references a real panel with this content would get.
    `camera`: the framing in words, in place of the production's own."""
    if not bible.load_text().strip():
        raise GenerationError("Write the Art Direction Bible first — every picture "
                              "renders from it.")
    langs = [str(x) for x in (design_languages or []) if str(x).strip()]
    envs = [str(x) for x in (environments or []) if str(x).strip()]
    a = store.load_wizard_analysis() or {}
    answered = {q: str((a.get("question_answers") or {}).get(q, {}).get("answer", "")).strip()
                for q in (a.get("unresolved") or [])}
    medium = bible.stated_style("medium")
    spec = {
        "specification_id": look_id, "mode": "LOOK DEVELOPMENT", "subject": subject,
        "board_type": board_type,
        "setting": {"int_ext": int_ext, "location": location,
                    "time_of_day": time_of_day, "atmosphere": atmosphere},
        "scene": scene, "design_languages": langs, "scene_lessons": [],
        "environments": envs, "forbidden_elements": list(forbidden or []),
        "question_answers": {**{q: x for q, x in answered.items() if x}, **(answers or {})},
        "render_intent": render_intent or (f"{medium}, exactly as the Rendering Language above locks it."
                          if medium else "Exactly as the Rendering Language above locks it."),
    }
    if place:
        spec["_place"] = place          # locations.for_panel reads it back
    panel = {"id": "P01", "purpose": purpose, "composition_role": "hero",
             "required_objects": [str(x) for x in (required or [])],
             "forbidden_objects": [], "design_languages": langs,
             "environment": envs[0] if envs else ""}
    if camera:
        panel["_camera"] = camera       # _camera_block sends it, and no other
    refs = list(subject_refs or [])
    have = {r["id"] for r in refs}
    refs += [r for r in store.auto_style_references(langs) if r["id"] not in have]
    refs = palette_plate.collapse(refs)[:MAX_REFERENCE_IMAGES]
    return compile_panel_prompt(spec, panel, refs), refs


@store.draws
def lookdev_render(provider: str, prompt: str, refs: list[dict], out: Path,
                   size: str = "1K", aspect: str = "16:9", quality: str = "") -> str:
    """Render a look-dev panel exactly as a panel is rendered."""
    clash = bible.anchor_conflicts()
    if clash:
        raise GenerationError("; ".join(clash) + ". Re-draft the Bible, or set the "
                              "anchor back — every picture renders FROM the Bible.")
    _require_room("this picture")
    _require_prompt_fits(provider, prompt)
    return render_to(provider, prompt, _reference_image_paths(refs), size, aspect,
                     out, quality=quality) or ""


@store.draws
@listed("take")
def generate_panel(spec_id: str, panel_id: str, ref_ids: list[str],
                   image_size: str = "2K", aspect_ratio: str = "16:9",
                   provider: str = DEFAULT_PROVIDER,
                   render_prompt: str = "", note: str = "",
                   from_candidate: str = "", job: str = "") -> dict:
    from common import stable_hash
    from PIL import Image

    # What the user typed is kept before anything can fail: a refused or
    # broken render costs the picture, never the note.
    note = (note or "").strip()
    if note:
        _spec = store.get_spec(spec_id) or {}
        if not any(p.get("id") == panel_id for p in _spec.get("panels", [])):
            raise KeyError(f"{spec_id} has no panel {panel_id}")
        save_note(spec_id, panel_id, note, from_candidate)
    if image_size not in IMAGE_SIZES:
        raise GenerationError(f"image_size must be one of {sorted(IMAGE_SIZES)}")
    if aspect_ratio not in ASPECT_RATIOS:
        raise GenerationError(f"aspect_ratio must be one of {sorted(ASPECT_RATIOS)}")
    providers = all_providers()
    if provider not in providers:
        raise GenerationError(f"provider must be one of {sorted(providers)}")
    # Ratios are enforced per engine's real contract — never approximated.
    if provider == "gemini" and aspect_ratio not in GEMINI_RATIOS:
        raise GenerationError(
            f"Gemini cannot render {aspect_ratio} — its API accepts a fixed "
            "set of ratios. Use an OpenAI image model or a custom engine for "
            "film formats.")
    if provider == "openai-chat" and aspect_ratio not in CHAT_RATIOS:
        raise GenerationError(
            f"The ChatGPT pipeline cannot render {aspect_ratio} — its image "
            "tool has three preset sizes (1:1, 3:2, 2:3). Pick one of those "
            "or a direct engine.")
    if provider.startswith(("or:", "fal:")):
        enum = providers[provider].get("aspect_enum")
        if enum and aspect_ratio not in enum:
            raise GenerationError(
                f"{providers[provider]['label']} states a fixed aspect set "
                f"({', '.join(enum)}) — pick one of those.")

    spec, panel, refs = _resolve_generation_inputs(spec_id, panel_id, ref_ids)
    prompt = compile_panel_prompt(spec, panel, refs)
    from . import locations
    place = locations.for_panel(spec, panel)    # as it was when this was sent
    ref_paths = _reference_image_paths(refs)
    asked = (render_prompt or "").strip()
    override, ad_note = prompt_to_send(spec, panel, refs, asked, note)

    cand_id = store.next_counter("cand_counter", "CAND")

    # Refuse before the spend, not after it: a full volume used to
    # surface as a 502 from the middle of a paid render (2026-08-07).
    _require_room("this take")
    # C9 — and the same for a prompt the engine has been declared unable
    # to take. Built-in engines state no limit; this fires only where an
    # owner has said what their own endpoint accepts.
    _require_prompt_fits(provider, override or prompt)
    d = _spec_board_dir(spec_id)
    img_path = d / f"{cand_id}.png"
    keep_sent(job, override or prompt, note,
              rejection_feedback(spec_id, panel_id))
    # A user-edited prompt is final copy: openai-chat skips its rewrite.
    notes = render_to(provider, override or prompt, ref_paths, image_size,
                      aspect_ratio, img_path, verbatim=bool(override))
    with Image.open(img_path) as im:
        width, height = im.size
    # What really went and came back, where that is not what was asked.
    warnings = []
    fewer = getattr(notes, "refs_sent", None)
    if fewer is not None:
        refs, warnings = refs[:fewer], [str(notes)]
    if provider.startswith("or:"):
        image_size, aspect_ratio = "-", nearest_catalog_aspect(width, height)
        warnings.append("This model chose the size and shape.")

    from . import cinematography as _cine
    from .camera_recipes import stamp as _rec_stamp
    record = {
        "candidate_id": cand_id,
        "specification_id": spec_id,
        "spec_hash": stable_hash(spec),
        # Which cinematography grammar rode this render, if any — the
        # whole point of a reversible switch is being able to tell the
        # takes apart afterwards (user 2026-08-16).
        "cinematography": _cine.stamp(panel),
        # A2.3 — and the framing it rode, beside it. Two decisions, two
        # records: a take under a grammar with no framing renders very
        # differently from one under both, and until this the difference
        # was only visible in the picture.
        # Built from the text that was SENT, not from the panel's current
        # fields — those differ whenever a saved prompt is in force.
        "camera_recipe": _rec_stamp(panel, override or prompt),
        # The sheet as it was when this was painted. Approving it later
        # freezes THIS, not whatever the sheet says by then.
        "rendered_spec": approval_snapshot(spec, panel_id),
        "panel_id": panel_id,
        "status": "CANDIDATE",
        "provider": provider,
        "model": providers[provider]["model"],
        "image_size": image_size,
        "aspect_ratio": aspect_ratio,
        "width": width,
        "height": height,
        # .get, not [] — this runs AFTER the render has been paid for, so
        # a reference missing a field must not throw away the image that
        # came back (it did, 2026-08-15: a synthetic palette plate had no
        # sha256 and the whole generation surfaced as {"detail": "'sha256'"}).
        "references": [{"id": r.get("id", ""), "role": r.get("role", ""),
                        "sha256": r.get("sha256", ""),
                        # It rode for the place, not because anyone chose it.
                        **({"location": True} if place and place["set_up"]
                           and r.get("id") in place["pictures"]
                           and r.get("id") not in ref_ids else {})} for r in refs],
        **({"warnings": warnings} if warnings else {}),
        **({"location": {**locations.stamp(place), "name": place["name"]}} if place else {}),
        "prompt": prompt,
        "prompt_source": "edited" if override else "spec",
        "model_notes": notes,
        "created_at": store.utcnow(),
    }
    if override:
        # The compiled spec prompt above stays the canonical governance record;
        # this is the exact text the image model was actually given.
        record["render_prompt"] = override
        saved = bool(str(panel.get("prompt_override", "")).strip())
        # WHICH kind of override, kept beside prompt_source rather than
        # inside it: the take card's existing read tests for "edited" and a
        # third value there would silently relabel these takes. A take made
        # from the panel's saved prompt is reproducible from the panel; a
        # one-take test is not, and telling them apart later matters.
        if ad_note:
            record["prompt_art_direction"] = ad_note
        record["prompt_override_scope"] = (
            "panel" if saved and (not asked or asked == str(
                panel["prompt_override"]).strip()) else "take")
    if note:
        record["asked_for"] = note
    store._atomic_write_json(d / f"{cand_id}.json", record)
    return record


@store.writes
def mark_promoted(spec_id: str, cand_id: str, ref_id: str) -> None:
    """Back-link a promoted take to the reference it became, so the judging
    room can badge it."""
    record = get_candidate(spec_id, cand_id)
    if record is None:
        return
    record["promoted_ref"] = ref_id
    store._atomic_write_json(paths.BOARDS_DIR / spec_id / f"{cand_id}.json", record)


@store.writes
def retire_feedback(spec_id: str, cand_id: str, retired: bool = True) -> dict:
    """Stop (or resume) a rejection reason carrying into future prompts.
    The rejection itself is untouched — status, reason and history stay;
    only its standing order to future takes ends. Covers the live record
    and, for deleted takes, the archive rows it left behind."""
    touched = False
    record = get_candidate(spec_id, cand_id)
    if record is not None:
        record["feedback_retired"] = bool(retired)
        d = _spec_board_dir(spec_id)
        store._atomic_write_json(d / f"{cand_id}.json", record)
        touched = True
    p = _feedback_archive_path()
    if p.exists():
        items = json.loads(p.read_text(encoding="utf-8"))
        hit = False
        for i in items:
            if i.get("source") == cand_id:
                i["feedback_retired"] = bool(retired)
                hit = True
        if hit:
            store._atomic_write_json(p, items)
            touched = True
    if not touched:
        raise KeyError(cand_id)
    store.append_approval_log(
        f"{cand_id} ({spec_id}) rejection feedback "
        + ("retired — no longer carried into future prompts"
           if retired else "reinstated — carried into future prompts again"))
    return {"candidate_id": cand_id, "feedback_retired": bool(retired)}


# ------------------------------------------------------- the user's own picture
# A take's picture replaced by one the user uploads. The take keeps its id, so
# its place in the strip and on a board stay. The picture it had is kept in
# replaced/ with its record, newest last, and Previous picture swaps the two.

_READING: list[str] = []


@contextlib.contextmanager
def reading_take(cand_id: str):
    """An edit reads the picture at its start and again at its end."""
    _READING.append(cand_id)
    try:
        yield
    finally:
        _READING.remove(cand_id)


def _replaced(spec_id: str, cand_id: str) -> list[Path]:
    """The pictures this take had before, oldest first."""
    d = _spec_board_dir(spec_id) / "replaced"
    return sorted((p for p in d.glob(f"{paths.safe_id(cand_id)}-*.png")
                   if p.with_suffix(".json").exists()),
                  key=lambda p: int(p.stem.rsplit("-", 1)[1]))


def _swap_in(spec_id: str, record: dict, new: dict, picture: Path,
             old_at: Path) -> dict:
    """Put `picture` in the take's place. The one there goes to `old_at`."""
    cid = record["candidate_id"]
    full = candidate_image_path(spec_id, cid)
    if full is None:
        raise GenerationError("The picture of this take is missing.")
    old_at.parent.mkdir(parents=True, exist_ok=True)
    kept = old_at.with_suffix(".tmp")
    shutil.copy2(full, kept)
    store._atomic_write_json(old_at.with_suffix(".json"), record)
    # `picture` may be the very file kept at old_at: it moves out first.
    os.replace(picture, full)
    os.replace(kept, old_at)
    new = {**new, "status": "CANDIDATE", "has_previous": True,
           # Counts up, so a page never shows the old picture from its cache.
           "pixels": int(record.get("pixels") or 0) + 1,
           "updated_at": store.utcnow()}
    store._atomic_write_json(full.with_suffix(".json"), new)
    for size in imaging.VARIANTS:
        _candidate_variant_cache(full, size).unlink(missing_ok=True)
    return new


def _take_to_change(spec_id: str, cand_id: str) -> dict:
    record = get_candidate(spec_id, cand_id)
    if record is None:
        raise KeyError(cand_id)
    if record.get("panel_id") in DERIVED_PANELS:
        raise GenerationError("The palette and materials are made from your "
                              "approved panels, so they cannot be replaced.")
    if record.get("status") == "APPROVED":
        raise GenerationError("This take is approved. Withdraw its approval "
                              "before you replace the picture.")
    if cand_id in _READING:
        raise GenerationError("This take is being edited. Replace it when "
                              "the edit is done.")
    if record.get("status") == "REJECTED":
        # The old picture was rejected, not this one. Its note is kept.
        record = set_candidate_status(spec_id, cand_id, "CANDIDATE")
    return record


def _as_png(content: bytes) -> tuple[bytes, int, int]:
    """The upload as the PNG every take is, upright, at its own size."""
    from PIL import Image, ImageOps
    try:
        with Image.open(io.BytesIO(content)) as im:
            im.load()
            turned = im.getexif().get(0x0112, 1) != 1
            if im.format == "PNG" and not turned:
                return content, *im.size
            icc = im.info.get("icc_profile")
            im = ImageOps.exif_transpose(im)
            im = im.convert("RGBA" if "A" in im.getbands() else "RGB")
            buf = io.BytesIO()
            im.save(buf, "PNG", **({"icc_profile": icc} if icc else {}))
            return buf.getvalue(), *im.size
    except Exception as e:  # noqa: BLE001 — whatever it is, it is no picture
        raise GenerationError("The app can’t read that file as a picture. "
                              "Use a JPG, PNG or WebP.") from e


@store.writes
def replace_picture(spec_id: str, cand_id: str, content: bytes,
                    name: str = "", withdraw: bool = False) -> dict:
    """`withdraw` is the user's yes to losing the approval with the picture.
    Nothing changes until the upload has been read."""
    png, width, height = _as_png(content)
    _require_room("this picture")
    record = get_candidate(spec_id, cand_id)
    if withdraw and record and record.get("status") == "APPROVED" \
            and cand_id not in _READING:
        unapprove_candidate(spec_id, cand_id)
    record = _take_to_change(spec_id, cand_id)
    spec = store.get_spec(spec_id) or {}
    old = _replaced(spec_id, cand_id)
    n = int(old[-1].stem.rsplit("-", 1)[1]) + 1 if old else 1
    at = _spec_board_dir(spec_id) / "replaced" / f"{cand_id}-{n}.png"
    at.parent.mkdir(parents=True, exist_ok=True)
    tmp = at.with_suffix(".new")
    tmp.write_bytes(png)
    # Nothing about how the old one was made is true of this one.
    new = {"candidate_id": cand_id, "specification_id": spec_id,
           "spec_hash": store.spec_version(spec),
           "rendered_spec": approval_snapshot(spec, record["panel_id"]),
           "panel_id": record["panel_id"], "provider": "upload",
           "model": "Your own picture", "uploaded": name[:120] or "picture",
           "width": width, "height": height, "references": [], "prompt": "",
           "model_notes": "", "created_at": store.utcnow()}
    new = _swap_in(spec_id, record, new, tmp, at)
    store.append_approval_log(
        f"PANEL CANDIDATE {cand_id} ({spec_id} / {record['panel_id']}) picture "
        "REPLACED by an upload. The one it had is kept.")
    return new


@store.writes
def previous_picture(spec_id: str, cand_id: str) -> dict:
    """Swap with the picture before it. Asked again, it swaps back."""
    record = _take_to_change(spec_id, cand_id)
    old = _replaced(spec_id, cand_id)
    if not old:
        raise GenerationError("This take has no previous picture.")
    was = json.loads(old[-1].with_suffix(".json").read_text(encoding="utf-8"))
    return _swap_in(spec_id, record, was, old[-1], old[-1])


def delete_candidate(spec_id: str, cand_id: str) -> dict:
    """Permanently delete a rejected candidate's image and record. Guarded:
    only REJECTED candidates can be deleted — reject first, then delete. The
    deletion is logged to the rejection history so the trail survives the file."""
    record = get_candidate(spec_id, cand_id)
    if record is None:
        raise KeyError(cand_id)
    if record["status"] != "REJECTED":
        raise GenerationError(
            f"{cand_id} is {record['status']} — only REJECTED candidates can be "
            "permanently deleted. Reject it first.")
    if cand_id in _READING:
        raise GenerationError("This take is being edited. Delete it when "
                              "the edit is done.")

    archive_feedback(spec_id, record.get("panel_id", ""),
                     record.get("status_reason", ""), cand_id,
                     retired=bool(record.get("feedback_retired")),
                     noted_at=_note_date(record))

    line = (f"- {store.utcnow()} — {cand_id} ({spec_id}/{record.get('panel_id', '?')}, "
            f"{record.get('model', 'unknown model')}) permanently deleted. "
            f"Reason: {record.get('status_reason', '—')}\n")
    hist = paths.REJECTION_HISTORY
    header = "" if hist.exists() else "# Rejection History\n\n"
    with hist.open("a", encoding="utf-8") as f:
        f.write(header + line)

    d = paths.BOARDS_DIR / spec_id
    (d / f"{cand_id}.png").unlink(missing_ok=True)
    for size in imaging.VARIANTS:  # display derivatives
        (d / f"{cand_id}.{size}.webp").unlink(missing_ok=True)
    (d / f"{cand_id}.thumb.jpg").unlink(missing_ok=True)  # legacy pre-WebP thumb
    (d / f"{cand_id}.json").unlink(missing_ok=True)
    for p in _replaced(spec_id, cand_id):
        p.unlink(missing_ok=True)
        p.with_suffix(".json").unlink(missing_ok=True)
    return {"deleted": cand_id}


DERIVED_PANELS = {"PALETTE", "MATERIALS"}


def _approved_panel_candidates(spec_id: str) -> list[dict]:
    """The UNIT's qualifying panel takes (2026-08-13): derived panels
    sample the same cross-revision pool the board seats, so the palette
    can never disagree with what is actually on the board. Records carry
    take_spec_id for image lookups in their own revision's dir."""
    qual = revisions.qualifying_approved_by_panel(
        revisions.base_of(spec_id))["qualifying"]
    return [c for pid, c in sorted(qual.items())
            if pid not in DERIVED_PANELS
            and c.get("kind") != "assembled_board"]


def _new_candidate_id() -> str:
    return store.next_counter("cand_counter", "CAND")


def derive_palette(spec_id: str) -> dict:
    """Deterministic palette panel: dominant colors SAMPLED from the board's
    own approved panels — a measurement, not a generation. The board cannot
    disagree with its own palette."""
    from PIL import Image, ImageDraw

    sources = _approved_panel_candidates(spec_id)
    if not sources:
        raise GenerationError(
            "no approved panels to sample — approve at least one panel candidate first.")

    thumbs = []
    for c in sources:
        p = candidate_image_path(str(c.get("take_spec_id") or spec_id),
                                 c["candidate_id"])
        if p is None:
            continue
        with Image.open(p) as im:
            im = im.convert("RGB")
            im.thumbnail((512, 512))
            thumbs.append(im.copy())
    if not thumbs:
        raise GenerationError("approved panel images missing on disk.")

    strip_w = sum(t.width for t in thumbs)
    strip_h = max(t.height for t in thumbs)
    composite = Image.new("RGB", (strip_w, strip_h))
    x = 0
    for t in thumbs:
        composite.paste(t, (x, 0))
        x += t.width

    n_colors = 10
    quant = composite.convert("P", palette=Image.ADAPTIVE, colors=n_colors)
    palette = quant.getpalette()
    counts = sorted(quant.getcolors(maxcolors=n_colors * 2) or [], reverse=True)
    swatches = []
    for count, idx in counts[:n_colors]:
        r, g, b = palette[idx * 3: idx * 3 + 3]
        swatches.append((count, (r, g, b)))
    if not swatches:
        raise GenerationError("could not extract a palette from the approved panels.")

    w, h, label_h = 2400, 420, 90
    sw = w // len(swatches)
    out = Image.new("RGB", (w, h), (20, 20, 22))
    draw = ImageDraw.Draw(out)
    for i, (_, rgb) in enumerate(swatches):
        x0 = i * sw
        draw.rectangle([x0, 0, x0 + sw - 4, h - label_h], fill=rgb)
        hexcode = "#{:02X}{:02X}{:02X}".format(*rgb)
        draw.text((x0 + 12, h - label_h + 18), hexcode, fill=(232, 229, 221))

    cand_id = _new_candidate_id()
    # The derived take lands in the STRUCTURE revision's dir (2026-08-13)
    # so its own revision is the newest — it always qualifies for the
    # unit's board.
    spec = store.resolve_spec_current(spec_id) or {}
    target_id = str(spec.get("specification_id") or spec_id)
    d = _spec_board_dir(target_id)
    out.save(d / f"{cand_id}.png")

    from common import stable_hash
    record = {
        "candidate_id": cand_id,
        "specification_id": target_id,
        "spec_hash": stable_hash(spec) if spec else "",
        "panel_id": "PALETTE",
        "kind": "derived_palette",
        "status": "CANDIDATE",
        "provider": "deterministic",
        "model": "Colors measured from approved panels",
        "image_size": "-", "aspect_ratio": "-",
        "width": w, "height": h,
        "references": [{"id": c["candidate_id"], "role": "PALETTE_SOURCE",
                        "sha256": ""} for c in sources],
        "swatches": ["#{:02X}{:02X}{:02X}".format(*rgb) for _, rgb in swatches],
        "prompt": "",
        "model_notes": "Dominant colors sampled from: "
                       + ", ".join(c["candidate_id"] for c in sources),
        "created_at": store.utcnow(),
    }
    store._atomic_write_json(d / f"{cand_id}.json", record)
    return record


@store.draws
@listed("take")
def derive_materials(spec_id: str, provider: str = DEFAULT_PROVIDER,
                     image_size: str = "2K", job: str = "") -> dict:
    """Generated materials panel, anchored to the board's own approved
    imagery: the timber in the strip is THIS cabin's timber."""
    from common import stable_hash
    from PIL import Image

    providers = all_providers()
    if provider not in providers:
        raise GenerationError(f"provider must be one of {sorted(providers)}")
    sources = _approved_panel_candidates(spec_id)
    if not sources:
        raise GenerationError(
            "no approved panels to derive from — approve at least one panel candidate first.")
    spec = store.resolve_spec_current(spec_id)
    if spec is None:
        raise KeyError(spec_id)

    src_paths = []
    for c in sources:
        p = candidate_image_path(str(c.get("take_spec_id") or spec_id),
                                 c["candidate_id"])
        if p:
            src_paths.append(p)
    src_paths = src_paths[:MAX_REFERENCE_IMAGES]

    fake_panel = {"id": "MATERIALS", "title": "Materials strip",
                  "purpose": "Material and texture studies derived from this board's "
                             "approved panels."}
    prompt = "\n".join([
        f"{store.project_name().upper()} PRODUCTION RENDER — DERIVED MATERIALS PANEL",
        f"SPECIFICATION: {spec_id} (hash {stable_hash(spec)[:16]})",
        "",
        "TASK",
        "Create ONE full-bleed materials study strip: 4-6 close-up material and "
        "texture studies of surfaces VISIBLE in the attached approved panels of "
        "this board — the same wood, the same metal, the same weathering and age. "
        "Arranged side by side like a physical materials board. No new objects, "
        "no scene, no figures, no text or labels.",
        "",
        "SOURCE RULE",
        "Every material must come from the attached panels. Do not invent "
        "materials the panels do not show.",
        "",
        _style_context(spec, fake_panel),
        "",
        "ATTACHED IMAGES",
        "Each attached image is an approved panel of this board (role "
        "MATERIAL_SOURCE): it controls which materials, surfaces, and weathering "
        "exist. It does not control composition — this is a swatch strip, not a "
        "scene.",
    ])

    cand_id = _new_candidate_id()
    # Refuse before the spend, not after it: a full volume used to
    # surface as a 502 from the middle of a paid render (2026-08-07).
    _require_room("this study")
    # Structure revision's dir — the derived take always qualifies.
    target_id = str(spec.get("specification_id") or spec_id)
    d = _spec_board_dir(target_id)
    img_path = d / f"{cand_id}.png"
    if provider == "mock":
        notes = mockflow.render(prompt, src_paths, image_size, "21:9", img_path)
    elif provider == "openai-chat":
        notes = _render_openai_chat(prompt, src_paths, image_size, "21:9", img_path,
                                    verbatim=True)
    elif openai_image_model(provider):
        notes = _render_openai(prompt, src_paths, image_size, "21:9", img_path,
                               model=openai_image_model(provider))
    elif provider.startswith("custom:"):
        notes = _render_custom(provider, prompt, src_paths, image_size, "21:9", img_path)
    else:
        notes = _render_gemini(prompt, src_paths, image_size, "21:9", img_path)
    with Image.open(img_path) as im:
        width, height = im.size

    record = {
        "candidate_id": cand_id,
        "specification_id": target_id,
        "spec_hash": stable_hash(spec),
        "panel_id": "MATERIALS",
        "kind": "derived_materials",
        "status": "CANDIDATE",
        "provider": provider,
        "model": providers[provider]["model"],
        "image_size": image_size, "aspect_ratio": "21:9",
        "width": width, "height": height,
        "references": [{"id": c["candidate_id"], "role": "MATERIAL_SOURCE",
                        "sha256": ""} for c in sources],
        "prompt": prompt,
        "model_notes": notes,
        "created_at": store.utcnow(),
    }
    store._atomic_write_json(d / f"{cand_id}.json", record)
    return record


def create_lighting_study(spec_id: str, cand_id: str,
                          atmospheres: list[str] | None = None) -> dict:
    """Derive a lighting-study board from an approved panel: the panel is
    promoted to a LOCATION_GEOMETRY anchor, and each study panel renders the
    same place under one approved atmosphere."""
    parent = store.get_spec(spec_id)
    if parent is None:
        raise KeyError(spec_id)
    cand = get_candidate(spec_id, cand_id)
    if cand is None:
        raise KeyError(cand_id)
    if cand.get("status") != "APPROVED":
        raise GenerationError(
            f"{cand_id} is {cand.get('status')} — only an APPROVED panel can anchor "
            "a lighting study.")
    img = candidate_image_path(spec_id, cand_id)
    if img is None:
        raise GenerationError(f"image file missing for {cand_id}")

    atmos = [a.strip() for a in (atmospheres or bible.atmospheres()) if a.strip()][:8]
    if not atmos:
        raise GenerationError(
            "no atmospheres available — the Art Direction Bible's Lighting Language "
            "has no approved atmosphere studies to draw from.")

    ref = store.add_reference(
        f"{cand_id} geometry ({spec_id}).png", img.read_bytes(), "LOCATION_GEOMETRY",
        ["location geometry, structure, layout, composition"],
        ["lighting, palette, atmosphere, time of day, weather"],
        notes=f"geometry anchor promoted from {cand_id} of {spec_id}")
    ref = store.set_reference_status(ref["id"], "APPROVED")

    base = revisions.base_of(spec_id)
    study_id = f"{base}_LIGHT"
    n = 1
    while store.get_spec(f"{study_id}_V{n:03d}") is not None:
        n += 1
    study_id = f"{study_id}_V{n:03d}"

    study = store.new_spec(study_id, f"Lighting study — {parent.get('subject', spec_id)}",
                           "DESIGN_EXPLORATION")
    study["board_type"] = "LIGHTING_STUDY"
    study["setting"] = dict(parent.get("setting") or {})
    study["setting"].pop("time_of_day", None)
    study["scene"] = parent.get("scene", "")
    study["geometry_ref"] = ref["id"]
    study["derived_from"] = {"specification_id": spec_id, "candidate_id": cand_id}
    study["render_intent"] = ("Lighting study series: identical location, geometry, "
                              "and composition in every panel — only light, palette, "
                              "and atmosphere change.")
    # A study lives in its parent's world (plan P8), also when the parent has
    # that from its location: the study has no scene of its own to find it by.
    from . import locations
    langs, envs = locations.look(parent, {})
    if langs is not None:
        study["design_languages"] = list(langs)
        study["scene_lessons"] = list(parent.get("scene_lessons") or [])
    if envs:
        study["environments"] = list(envs)
    panels, layout = [], []
    share = round(100.0 / len(atmos), 2)
    for i, a in enumerate(atmos, 1):
        pid = f"P{i:02d}"
        panels.append({
            "id": pid, "title": a[:120],
            "purpose": (f"Lighting study: the anchor location under \"{a}\". Same "
                        "place, same camera; only the light changes."),
            "required_objects": [], "forbidden_objects": [],
            "evidence": ["USER_DIRECTED"], "scale": "WIDE",
            "composition_role": "lighting study",
            "time_of_day": a,
        })
        layout.append({"id": pid, "allocation_percent": share})
    layout[0]["allocation_percent"] = round(100.0 - share * (len(atmos) - 1), 2)
    study["panels"] = panels
    study["layout"] = {"canvas": "lighting study strip", "panels": layout}
    store.save_spec(study_id, study)
    return study


# The document a take was approved against, frozen onto the take itself
# (user rulings 2026-08-16). Revisions existed to answer "what was this
# approved AS?" — a snapshot answers it better: it is attached to the
# artifact instead of scattered across sibling records, and it stays true
# however the breakdown moves on afterwards.
#
# Board-level fields ride into the prompt as surely as the panel's own, so
# they are frozen too. Evidence rows are frozen for THIS panel's objects
# only — they are the justification for what actually got rendered.
# One list, read by both the snapshot and the gate that protects it: what
# an approval freezes and what a locked breakdown refuses must be the same
# set, or the app promises one thing and guards another.
SNAPSHOT_BOARD_FIELDS = store.BOARD_LEVEL_FIELDS


def approval_snapshot(spec: dict, panel_id: str) -> dict:
    """The exact specification that produced a take, as of now."""
    panel = next((p for p in spec.get("panels", [])
                  if p.get("id") == panel_id), None) or {}
    # The SAME predicate the gate uses (store.evidence_rows_for_panel).
    # These were typed twice and agreed by coincidence; the comment below
    # already claimed they were one list, which is what made it worth
    # fixing — the next reader would trust it and change one side.
    rows = store.evidence_rows_for_panel(spec, panel_id)
    return {
        "taken_at": store.utcnow(),
        "specification_id": spec.get("specification_id", ""),
        "revision": spec.get("revision", 1),
        "panel": copy.deepcopy(panel),
        "board": {k: copy.deepcopy(spec[k]) for k in SNAPSHOT_BOARD_FIELDS
                  if k in spec},
        "evidence": copy.deepcopy(rows),
    }


@store.writes
def set_candidate_status(spec_id: str, cand_id: str, status: str, reason: str = "") -> dict:
    if status not in CANDIDATE_STATUSES:
        raise GenerationError(f"invalid status: {status}")
    record = get_candidate(spec_id, cand_id)
    if record is None:
        raise KeyError(cand_id)
    if (record.get("status") == "REJECTED" and status == "CANDIDATE"
            and str(record.get("status_reason", "")).strip()):
        # Undo takes back the rejection, not what the user asked for. Only a
        # rejected take's reason is followed, so the note moves out first.
        archive_feedback(spec_id, record.get("panel_id", ""),
                         record.pop("status_reason"),
                         store.next_counter("note_counter", "NOTE"),
                         retired=bool(record.pop("feedback_retired", False)),
                         noted_at=_note_date(record))
        record.pop("noted_at", None)
    record["status"] = status
    if reason:
        record["status_reason"] = reason
        record["noted_at"] = store.utcnow()
        # Rejection reasons surface as REJECTION FEEDBACK directives on this
        # panel's future prompts (see rejection_feedback) — NOT as global
        # never-include lessons, which inverted directive-style feedback.
        # Project-wide rules are curated by hand in Settings.
    record["updated_at"] = store.utcnow()
    if status == "APPROVED":
        # Freeze the document that produced it. Everything downstream —
        # the as-approved reading view, the drift check, the amendment
        # ledger's "which takes did this invalidate" — reads this.
        #
        # The sheet may have been edited since the render, so the copy made
        # AT the render wins. A take from before that copy existed gets
        # today's sheet, marked when it is not the one it was painted from.
        _spec = store.get_spec(spec_id)
        if record.get("rendered_spec"):
            record["approved_spec"] = record["rendered_spec"]
        elif _spec is not None:
            record["approved_spec"] = approval_snapshot(_spec, record["panel_id"])
            if record.get("spec_hash") != store.spec_version(_spec):
                record["approved_spec"]["sheet_changed_since_render"] = True
    d = paths.BOARDS_DIR / spec_id
    store._atomic_write_json(d / f"{cand_id}.json", record)
    if status == "APPROVED":
        store.append_approval_log(
            f"PANEL CANDIDATE {cand_id} ({spec_id} / {record['panel_id']}) approved. "
            f"Spec hash {record['spec_hash'][:16]}…")
    return record


@store.writes
def unapprove_candidate(spec_id: str, cand_id: str) -> dict:
    """Withdraw an approval without rejecting the take (user ruling
    2026-08-16). "I want to change the brief" is not "this render was
    wrong": a rejection carries its reason into every future prompt for
    this panel, so using Reject to unlock an edit would poison the work
    that follows. The take returns to CANDIDATE with its image untouched.

    The snapshot STAYS on the record — it is the history of what was once
    approved and against what, and withdrawing does not make that untrue."""
    record = get_candidate(spec_id, cand_id)
    if record is None:
        raise KeyError(cand_id)
    if record.get("status") != "APPROVED":
        raise GenerationError(f"{cand_id} is not approved — nothing to withdraw.")
    record["status"] = "CANDIDATE"
    record["unapproved_at"] = store.utcnow()
    record.pop("status_reason", None)
    store._atomic_write_json(paths.BOARDS_DIR / spec_id / f"{cand_id}.json", record)
    store.append_approval_log(
        f"PANEL CANDIDATE {cand_id} ({spec_id} / {record['panel_id']}) approval "
        "WITHDRAWN — not a rejection; the take stands as a candidate, carries "
        "nothing into future prompts, and its panel is editable again.")
    return record
