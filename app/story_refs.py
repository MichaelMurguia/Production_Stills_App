"""References: supporting documents uploaded beside the screenplay.

User, 2026-10-17: "I have a story world that provides more info than the
screenplay ... it should just be a 'references' slot with multi upload
because we never know what the 'references' will be. Yes screenplay wins."

A world book, character sheets, series notes, a lookbook's text — anything.
Each file's text is extracted once at upload (the original is kept for the
user and never sent to a model, the screenplay's own rule) and every read
of the screenplay is given the references beneath it, marked as supporting
material:

- The SCREENPLAY wins. A reference fills what the screenplay leaves open;
  where they disagree the screenplay is followed and the disagreement is
  raised as an open question.
- Text already in the screenplay, or in an earlier reference, is left out,
  so a "complete collection" that bundles the screenplay with its world
  book is not read twice.
- Uploading spends nothing. The next read uses them.

These are documents, not pictures: the reference IMAGE library (`refs`,
/api/references) is a different thing and is untouched.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from . import paths, store

EXTS = (".pdf", ".txt", ".md", ".fountain", ".fdx", ".html", ".htm")
MAX_CHARS = 120_000      # beside a feature screenplay; more is cut, and says so
_MIN_LINE = 20           # a line this long is distinctive enough to dedupe


class RefError(ValueError):
    pass


def _dir() -> Path:
    return paths.DATA / "story_refs"


def _index_path() -> Path:
    return _dir() / "index.json"


def items() -> list[dict]:
    try:
        return json.loads(_index_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _save(rows: list[dict]) -> None:
    _dir().mkdir(parents=True, exist_ok=True)
    store._atomic_write_json(_index_path(), rows)


def _extract(p: Path) -> str:
    """Plain text. A PDF is read here rather than through the screenplay's
    extractor, which also writes the SCREENPLAY's page index as a side
    effect — running it on a reference would overwrite that."""
    if p.suffix.lower() == ".pdf":
        try:
            from pypdf import PdfReader
            return "\n".join((pg.extract_text() or "") for pg in PdfReader(str(p)).pages)
        except Exception:
            return ""
    if p.suffix.lower() in (".txt", ".md"):
        return p.read_bytes().decode("utf-8", "replace")
    return store._extract_screenplay_text(p)   # fdx / fountain / html: no sidecar


def add(name: str, content: bytes) -> dict:
    safe = re.sub(r"[^A-Za-z0-9._ -]", "_", name or "reference")
    if Path(safe).suffix.lower() not in EXTS:
        raise RefError(f"{name}: use PDF, TXT, MD, FOUNTAIN, FDX or HTML.")
    sha = hashlib.sha256(content).hexdigest()
    rows = items()
    if any(r["sha256"] == sha for r in rows):
        raise RefError(f"{name} is already in the references.")
    rid = f"DOC-{len(rows) + 1:03d}"
    while any(r["id"] == rid for r in rows):
        rid = f"DOC-{int(rid[4:]) + 1:03d}"
    _dir().mkdir(parents=True, exist_ok=True)
    src = _dir() / f"{rid}{Path(safe).suffix.lower()}"
    src.write_bytes(content)
    text = _extract(src)
    if not text.strip():
        src.unlink(missing_ok=True)
        raise RefError(f"No text could be read from {name}. Export it with "
                       "selectable text, or upload a .txt.")
    (_dir() / f"{rid}.txt").write_text(text, encoding="utf-8")
    row = {"id": rid, "name": safe, "file": src.name, "text_file": f"{rid}.txt",
           "chars": len(text), "sha256": sha, "added_at": store.utcnow()}
    rows.append(row)
    _save(rows)
    return row


def remove(rid: str) -> dict:
    rows = items()
    row = next((r for r in rows if r["id"] == rid), None)
    if row is None:
        raise KeyError(rid)
    for f in (row["file"], row["text_file"]):
        (_dir() / f).unlink(missing_ok=True)
    _save([r for r in rows if r["id"] != rid])
    return {"removed": rid}


def _norm(line: str) -> str:
    return re.sub(r"\W+", " ", line).strip().casefold()


def combined() -> tuple[str, list[dict]]:
    """Every reference's NEW text — lines the screenplay or an earlier
    reference already holds are dropped, with the short lines (character
    cues, page numbers) that travel with them — and a per-file tally."""
    seen = {_norm(l) for l in store.screenplay_text_cached().splitlines()
            if len(_norm(l)) >= _MIN_LINE}
    parts, tally = [], []
    for r in items():
        try:
            lines = (_dir() / r["text_file"]).read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        keep = []
        for i, line in enumerate(lines):
            n = _norm(line)
            if len(n) >= _MIN_LINE:
                if n in seen:
                    continue
                keep.append(line)
                continue
            # A short line goes with the next distinctive line after it.
            nxt = next((_norm(l) for l in lines[i + 1:] if len(_norm(l)) >= _MIN_LINE), "")
            if not nxt or nxt not in seen:
                keep.append(line)
        for line in lines:
            if len(_norm(line)) >= _MIN_LINE:
                seen.add(_norm(line))
        body = "\n".join(keep).strip()
        tally.append({"id": r["id"], "name": r["name"], "chars": r["chars"],
                      "new_chars": len(body)})
        if body:
            parts.append(f"--- REFERENCE: {r['name']} ---\n{body}")
    return "\n\n".join(parts), tally


def block(limit: int = MAX_CHARS) -> str:
    """What a read is given beneath the screenplay, or "" with none."""
    text, _ = combined()
    if not text:
        return ""
    cut = ""
    if len(text) > limit:
        text, cut = text[:limit], "\n[References cut here: longer than this read takes.]"
    return ("\n\n=== REFERENCES — supporting material supplied with the screenplay ===\n"
            "The SCREENPLAY above is authoritative. Use these only to fill what it "
            "leaves open: a person's look or heritage, a place, the time, the world's "
            "history. Where a reference disagrees with the screenplay, follow the "
            "screenplay, and where your answer has a list of open questions, add the "
            "disagreement there as a question.\n\n" + text + cut)


def fingerprint() -> str:
    """Changes whenever the set of references changes — part of a cached
    read's key, so adding one asks again."""
    return hashlib.sha256("|".join(sorted(r["sha256"] for r in items())).encode()).hexdigest()[:16]


def status() -> dict:
    _, tally = combined()
    return {"items": tally}
