"""Which image models the user's OpenAI key can use (rule 32).

OpenAI says, the app does not. The answer to its models list is kept beside
the keys (HOME/openai-models.json), under a fingerprint of the key that asked,
so another key never inherits it. The list names every model a key can use and
does not mark the image ones, so those are told by their name.
"""
from __future__ import annotations

import hashlib
import json
import re
import time

from . import paths, store

FRESH_FOR = 6 * 3600     # seconds before asking again
# Models that take three fixed sizes, not the size a panel asks for. OpenAI
# retired them all in 2026; one still listed for an account is not offered.
_FIXED_SIZES = re.compile(r"^(gpt-image-1(?:[.-]|$)|chatgpt-image|dall-e)")
_DATED = re.compile(r"-\d{4}-\d{2}-\d{2}$")


def _file():
    return paths.HOME / "openai-models.json"


def _tag(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()[:16]


def _saved(key: str) -> dict | None:
    try:
        got = json.loads(_file().read_text(encoding="utf-8"))
        return got if got["key"] == _tag(key) and isinstance(got["models"], list) else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def listed(key: str) -> list[str] | None:
    """Every image model OpenAI listed for this key. None: not asked yet."""
    got = _saved(key) if key else None
    return None if got is None else [str(m) for m in got["models"]]


def usable(key: str) -> list[str] | None:
    """The ones that can make a panel, newest first. None: not asked yet."""
    ids = listed(key)
    if ids is None:
        return None
    pick = {i for i in ids if not _FIXED_SIZES.match(i)
            # A dated copy of a model that is here under its own name.
            and _DATED.sub("", i) not in (set(ids) - {i})}

    def version(i):
        n = re.search(r"\d+(?:\.\d+)?", i)
        return float(n[0]) if n else 0.0
    return sorted(sorted(pick, reverse=True), key=version, reverse=True)


def is_fresh(key: str) -> bool:
    got = _saved(key)
    return bool(got) and 0 <= time.time() - float(got.get("at") or 0) < FRESH_FOR


def remember(key: str, ids: list[str]) -> None:
    store._atomic_write_json(_file(), {
        "key": _tag(key), "at": time.time(),
        "models": sorted({i for i in ids if "image" in i.lower()})})


def label(model: str) -> str:
    """gpt-image-2.6-sunburst -> GPT Image 2.6 Sunburst"""
    return " ".join("GPT" if w == "gpt" else w[:1].upper() + w[1:]
                    for w in re.split(r"-(?!\d{2}(?:-|$))", model))
