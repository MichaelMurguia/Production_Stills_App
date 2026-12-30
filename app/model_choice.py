"""The two models in use, one for text and one for images (rule 46).

The user picks them in Settings, Models. This is the one place that answers
which they are, whether they can run and, when they can't, why. A choice is
never swapped for another by itself: it is the user's money, and pictures
change when the model does. `page()` is what the Models page draws.
"""
from __future__ import annotations

import hashlib
import os
import re

from . import connectors, generate, narrative, openai_models, paths

FIELD = {"text": "narrative_provider", "image": "preferred_provider"}
KEY_FIELD = {"openai": "openai_api_key", "gemini": "gemini_api_key",
             "anthropic": "anthropic_api_key"}
NAMES = {"openrouter": "OpenRouter", "openai": "OpenAI", "gemini": "Google",
         "anthropic": "Anthropic", "fal": "fal.ai"}
TEXT = ("openai", "openrouter", "gemini", "anthropic")
OPENROUTER_IMAGE = "or:openai/gpt-image-2"
RUNS = ("ok", "no_network")       # a dropped connection is worth trying again


def account_of(pid: str) -> str:
    if pid.startswith("openai"):
        return "openai"
    return {"or": "openrouter", "fal": "fal"}.get(pid.split(":")[0], pid) \
        if ":" in pid and not pid.startswith("custom:") else pid


def account_name(acc: str) -> str:
    if acc.startswith("custom:"):
        return next((e.get("label") or e["id"] for e in generate.custom_engines()
                     if f"custom:{e['id']}" == acc), "Your own server")
    return NAMES.get(acc, acc)


def accounts() -> dict[str, dict]:
    """Every account and what is true of it now: gone, ok, refused,
    no_network, or off (saved, but this session is not allowed to see it)."""
    eng, s, off = generate.engine_credentials(), generate.load_settings(), \
        generate.suppressed_engines()
    out = {}
    for acc, field in KEY_FIELD.items():
        e = eng.get(acc) or {}
        test = e.get("last_test") or {}
        out[acc] = {
            "state": "off" if acc in off else "gone" if not e.get("configured")
            else "refused" if test.get("ok") is False else "ok",
            "ends": str(s.get(field, ""))[-4:], "outside": e.get("source") == "env",
            "at": test.get("at", ""), "tested": "ok" in test}
    for cid in connectors.REGISTRY:
        r = connectors.connector_public(cid)
        out[cid] = {
            "state": "off" if r["suppressed"] else
            {"NOT_CONNECTED": "gone", "SYNCED": "ok", "REJECTED": "refused",
             "NO_NETWORK": "no_network"}[r["status"]],
            "ends": r["key_hint"][-4:], "outside": False,
            "at": r["last_error"].get("at") or r["last_sync"], "tested": True}
    for e in generate.custom_engines():
        test = (eng.get(f"custom:{e['id']}") or {}).get("last_test") or {}
        out[f"custom:{e['id']}"] = {
            "state": "off" if not e.get("api_key") else
            "refused" if test.get("ok") is False else "ok",
            "ends": str(e.get("api_key", ""))[-4:], "outside": False,
            "at": test.get("at", ""), "tested": "ok" in test}
    if generate.mock_enabled():
        out["mock"] = {"state": "ok", "ends": "", "outside": False, "at": "", "tested": False}
    return out


# --------------------------------------------------------------- one model

def _said(model: str) -> str:
    """gpt-5.6 -> ChatGPT 5.6, claude-sonnet-5 -> Claude Sonnet 5"""
    m = model.split("/")[-1]
    if re.match(r"gpt-\d", m):
        return "ChatGPT " + m[4:].replace("-", " ")
    return " ".join(w[:1].upper() + w[1:] for w in m.split("-")) if m.startswith("claude-") else m


def text_name(pid: str) -> str:
    return {"openai": lambda: _said(generate._chat_model()), "gemini": lambda: "Gemini",
            "anthropic": lambda: _said(narrative.anthropic_model()),
            "openrouter": lambda: _said(narrative.OPENROUTER_NARRATIVE_MODEL),
            }.get(pid, lambda: "Mock engine" if pid == "mock" else pid)()


def _image(pid: str, offered: dict) -> dict:
    p = offered.get(pid) or generate.PROVIDERS.get(pid) or {}
    name = {"gemini": "Nano Banana Pro", "openai-chat": "ChatGPT", "mock": "Mock engine"}.get(pid) \
        or re.sub(r"\s*\(OpenAI\)$", "", p.get("label", "")) \
        or (openai_models.label(pid[7:]) if pid.startswith("openai:") else pid.split("/")[-1])
    acc = account_of(pid)
    px = p.get("max_px") if "connector" in p or acc.startswith("custom:") else \
        1536 if pid == "openai-chat" else 3840
    return {"id": pid, "name": p.get("model") or name if acc.startswith("custom:") else name,
            "account": acc, "account_name": account_name(acc), "px": px or 0,
            "refs": generate.sends_plates(pid), "price": p.get("price") or "",
            "old": (p.get("status") or "active") != "active", "listed": pid in offered}


def _text(pid: str) -> dict:
    return {"id": pid, "name": text_name(pid), "account": pid, "account_name": account_name(pid),
            "listed": True}


def _choices(job: str, accs: dict) -> list[str]:
    """Every model that could do this job, the ones to start with first."""
    if job == "text":
        return [a for a in TEXT if accs[a]["state"] != "gone"]
    offered = generate.all_providers()
    rank = ["openai", *[p for p in offered if p.startswith("openai:")], "gemini", OPENROUTER_IMAGE]
    ids = [p for p in rank if p in offered] + [p for p in offered if p not in rank]
    return [p for p in ids if p != "mock" and accs.get(account_of(p), {}).get("state", "gone") != "gone"]


def _pick(job: str, accs: dict) -> str:
    """What to start with when nothing was ever chosen. One that runs comes
    first; failing that, the one whose account needs attention."""
    ids = [p for p in _choices(job, accs) if p != "openai-chat"]
    return next((p for p in ids if accs[account_of(p)]["state"] in RUNS), ids[0] if ids else "")


def _saved(job: str) -> str | None:
    """None: never chosen. "": the model it had was taken out by the user."""
    v = generate.load_settings().get(FIELD[job])
    return None if v is None or (v == "mock" and not generate.mock_enabled()) else str(v)


def now(job: str) -> dict:
    """The model this job uses: {id, state, name, account, ...}. States are
    the account's, and none (nothing chosen) or unlisted (not offered any
    more)."""
    accs, saved = accounts(), _saved(job)
    pid = _pick(job, accs) if saved is None else saved
    if not pid:
        return {"id": "", "state": "none", "name": "", "account": "", "account_name": ""}
    m = _text(pid) if job == "text" else _image(pid, generate.all_providers())
    state = accs.get(m["account"], {}).get("state", "gone")
    return {**m, "state": state if state not in RUNS or m["listed"] else "unlisted"}


def settle() -> None:
    """Write down what was started with, so a new account cannot change it.
    Never in a session that is hiding the keys."""
    if os.environ.get("SCREENBOARD_NO_KEYS"):
        return
    for job, field in FIELD.items():
        if generate.load_settings().get(field) is None:
            m = now(job)
            if m["id"] and m["state"] in RUNS:
                _write(**{field: m["id"]})


def _write(**fields) -> None:
    with paths.SWITCH_LOCK:
        s = generate.load_settings()
        s.update(fields)
        generate.save_settings(s)


def runs(job: str) -> str:
    """The id to use now, or "" when it can't run. The mock engine, which
    only the owner can turn on, stands in while no account can."""
    m = now(job)
    if m["state"] in RUNS:
        return m["id"]
    return "mock" if generate.mock_enabled() and m["state"] in ("none", "gone", "off") else ""


def why(job: str) -> str:
    """Why it can't run, in one line with no full stop. "" when it can."""
    if runs(job):
        return ""
    m = now(job)
    kind = "text" if job == "text" else "image"
    if m["state"] == "none":
        ready = [p for p in _choices(job, accounts()) if p]
        return f"No {kind} model is chosen" if ready else f"No {kind} model is connected"
    return {"refused": f"{m['account_name']} refused its key",
            "gone": f"{m['name']} can’t be used because {m['account_name']} isn’t connected",
            "unlisted": f"{m['name']} is no longer offered",
            "off": "Keys are off on this server"}[m["state"]]


def light(job: str) -> str:
    """The header light."""
    m = now(job)
    return {"ok": "ok", "no_network": "warn", "refused": "bad", "unlisted": "bad"}.get(
        m["state"], "none")


# -------------------------------------------------------------- connecting

# Keys that were just shown to work, as fingerprints. A key is checked before
# it is saved, and saved only when the user has not cancelled meanwhile.
_proved: set[str] = set()


def _print(acc: str, key: str) -> str:
    return hashlib.sha256(f"{acc}\n{key.strip()}".encode()).hexdigest()


def proved(acc: str, key: str) -> None:
    _proved.add(_print(acc, key))


def was_proved(acc: str, key: str) -> bool:
    return _print(acc, key) in _proved


def connect(acc: str, key: str) -> list[str]:
    """Save a key that works. Returns the jobs that got a model."""
    if not was_proved(acc, key):
        generate.test_connection(acc, key)
    before = none_ready()
    if acc in connectors.REGISTRY:
        r = connectors.save_key(acc, key)
        if r["status"] == "REJECTED":
            raise generate.KeyRefused(f"{NAMES[acc]} refused its key.")
    else:
        _write(**{KEY_FIELD[acc]: key.strip()})
        generate.record_engine_test(acc, True)
        if acc == "openai":
            generate.refresh_openai_models()
    _proved.discard(_print(acc, key))
    return fill(acc, before)


def none_ready() -> bool:
    return all(a["state"] == "gone" for k, a in accounts().items() if k != "mock")


def fill(acc: str, was_empty: bool = False) -> list[str]:
    """Give a model to each job that has none. Another job's model is never
    touched. `was_empty`: no account at all was connected before this one, so
    a choice left over from a disconnected account is no choice."""
    accs, done = accounts(), []
    if acc == "openrouter":
        if any(m["id"] == OPENROUTER_IMAGE for m in connectors.catalog_records()):
            connectors.set_enabled(OPENROUTER_IMAGE, True)
    for job, field in FIELD.items():
        if _saved(job) and not was_empty:
            continue
        # Never chosen, but something else already runs: that is its model.
        first = "" if _saved(job) == "" or was_empty else _pick(job, {
            **accs, acc: {**accs[acc], "state": "gone"}})
        mine = next((p for p in _choices(job, accs) if account_of(p) == acc
                     and p != "openai-chat"), "")
        if acc == "fal":          # the user adds the first one
            mine = ""
        if first and accs[account_of(first)]["state"] in RUNS:
            _write(**{field: first})
        elif mine:
            _write(**{field: mine})
            done.append(job)
    return done


# ---------------------------------------------------------------- the page

def page() -> dict:
    settle()
    accs, offered = accounts(), generate.all_providers()
    text, image = now("text"), now("image")
    uses = {k: [{"job": j, "name": m["name"]} for j, m in (("text", text), ("image", image))
                if m["id"] and m["account"] == k] for k in accs}
    texts = [{**_text(p), "state": accs[p]["state"]} for p in _choices("text", accs)]
    images = [{**_image(p, offered), "state": accs[account_of(p)]["state"]}
              for p in _choices("image", accs)]
    if "mock" in accs:
        images.append({**_image("mock", offered), "state": "ok"})
    # Which company made it, for the picture beside its name.
    dev = {m["id"]: m["developer"] for m in connectors.enabled_records()}
    for m in [*images, image]:
        m["by"] = dev.get(m["id"], "")
    own = [{"id": e["id"], "name": e.get("label") or e["id"], "model": e["model"],
            "address": e.get("base_url", ""), "limit": e.get("prompt_limit") or 0}
           for e in generate.custom_engines()]
    return {
        "first": all(a["state"] == "gone" for k, a in accs.items() if k != "mock"),
        "text": text, "image": image, "texts": texts, "images": images, "own": own,
        "accounts": {k: {**a, "uses": uses[k]} for k, a in accs.items() if k != "mock"},
        "openai_text": generate._chat_model(), "openai_text_default": generate.OPENAI_CHAT_MODEL,
    }
