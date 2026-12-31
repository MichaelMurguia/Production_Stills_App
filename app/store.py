from __future__ import annotations

import datetime as dt
import functools
import hashlib
import json
import os
import re
import shutil
import tempfile
import time
from pathlib import Path
from typing import Any

from PIL import Image

from . import imaging, paths, revisions

REF_STATUSES = {"PROVISIONAL", "APPROVED", "REJECTED"}

# Camera & composition vocabulary (user 2026-08-09). The allowed values for the
# structured per-panel/per-bible camera fields; the model-facing phrasing lives
# in generate.CAMERA_*_PHRASING, and the JS label consts by TIMES_OF_DAY.
_LENS_RE = re.compile(r"^\d{1,3}MM$")  # a focal length like 24MM — presets + custom
CAMERA_FIELDS = {
    "camera_angle": {"EYE_LEVEL", "LOW", "HIGH", "BIRDS_EYE", "WORMS_EYE"},
    # Orientation is the azimuth axis (2026-08-13): which face of the subject
    # the camera sees. camera_angle is elevation only, which left "side view"
    # inexpressible as structure — a director's correction asking for one
    # could only ride as prose.
    "camera_orientation": {"FRONT", "THREE_QUARTER_FRONT", "SIDE",
                           "THREE_QUARTER_REAR", "REAR"},
    "camera_lens": _LENS_RE,
    "camera_tilt": {"LEVEL", "DUTCH"},
    "scale": {"AERIAL", "EXTREME_WIDE", "WIDE", "MEDIUM", "CLOSE",
              "EXTREME_CLOSE", "MACRO", "MICRO"},
}
# A new production starts from this camera grammar (user 2026-08-10); stored
# values override, and every panel inherits it unless it sets its own axis.
# camera_orientation has NO baseline: it is subject-relative, and a house
# default would fight every panel's references — unset means the model
# chooses, exactly like any empty axis.
CAMERA_BASELINE = {"camera_angle": "EYE_LEVEL", "camera_lens": "24MM",
                   "camera_tilt": "LEVEL", "scale": "WIDE"}
# Pre-camera-enum autofill shot vocabulary (2026-08-12 review): drafted specs
# persisted FULL_BODY / DETAIL verbatim. Mapped onto the canon enum wherever a
# scale is read — the same lazy style as generate._LEGACY_LENS; a sheet save
# persists the migrated form.
LEGACY_SCALE = {"FULL_BODY": "WIDE", "DETAIL": "EXTREME_CLOSE"}


def _camera_valid(field: str, value: str) -> bool:
    allowed = CAMERA_FIELDS[field]
    return bool(allowed.match(value)) if hasattr(allowed, "match") else value in allowed


def _clean_camera_fields(fields: dict) -> dict:
    """Validate/normalise a camera payload: upper-cased, only known fields, each
    value valid for its axis (an enum, or a focal length for the lens). Empty
    values are dropped (they mean clear/inherit), so the result carries only
    fields being SET. Raises ValueError on a bad value."""
    out = {}
    for field in CAMERA_FIELDS:
        if field not in fields:
            continue
        v = str(fields.get(field) or "").strip().upper()
        if not v:
            continue
        if not _camera_valid(field, v):
            raise ValueError(f"{field}: {v!r} is not a valid value")
        out[field] = v
    return out

# Roles suggested by context/02_CANON_AND_REFERENCE_RULES.md; free-form roles
# are also allowed — these seed the UI dropdown.
SUGGESTED_ROLES = [
    "WORLD_TEXTURE",
    "COLOR_PALETTE",
    "CINEMATOGRAPHY_STYLE",
    "BOARD_RENDERING_STYLE",
    "CHARACTER_LIKENESS",
    "VEHICLE_GEOMETRY",
    "ENVIRONMENT_LAYOUT",
    "SCENE_REFERENCE",
    "LIGHTING_REFERENCE",
    "MATERIAL_REFERENCE",
    "PROP_REFERENCE",
]

# The four-anchor ruling (user, 2026-08-03): THREE MOVIE PARAMETERS —
# WORLD_TEXTURE (condition/patina), COLOR_PALETTE (hue/value/saturation),
# CINEMATOGRAPHY_STYLE (light behaviour/lens/framing) — and ONE BOARD
# PARAMETER, BOARD_RENDERING_STYLE (the medium boards are drawn in; how
# the work is PRESENTED, nothing to do with the film). All four
# auto-attach to every panel generation, capped per role so style never
# starves the subject-anchoring budget. BOARD_LAYOUT_STYLE is a role old
# productions still hold; nothing asks for it and it is never sent.
MOVIE_STYLE_ROLES = ("WORLD_TEXTURE", "COLOR_PALETTE", "CINEMATOGRAPHY_STYLE")
AUTO_STYLE_ROLES = {*MOVIE_STYLE_ROLES, "BOARD_RENDERING_STYLE"}
STYLE_ATTACH_CAP = 2  # N per role ride each render: the ones chosen, then the newest


# The role vocabulary the picker offers, as families. Kept here so both
# the em-dash form and the fully underscore-sanitized one resolve to the
# same head.
ROLE_FAMILY_HEADS = (
    "BOARD_RENDERING_STYLE", "BOARD_LAYOUT_STYLE", "CINEMATOGRAPHY_STYLE",
    "CHARACTER_LIKENESS", "LOCATION_GEOMETRY", "VEHICLE_GEOMETRY",
    "ENVIRONMENT_LAYOUT", "LIGHTING_REFERENCE", "MATERIAL_REFERENCE",
    "SCENE_REFERENCE", "PROP_REFERENCE", "WORLD_TEXTURE", "COLOR_PALETTE",
)


def role_head(role: str) -> str:
    """The role's family name, tolerant of legacy underscore-sanitized
    records: 'CHARACTER_LIKENESS_—_JOHN' splits on the dash, and
    'CHARACTER_LIKENESS_JOHN' — where the dash itself was replaced — is
    resolved by family prefix. Without the second pass a titled reference
    had no recognisable family, so it fell through to the generic
    jurisdiction line in a render prompt (2026-08-07)."""
    raw = str(role or "").split("—")[0].strip(" _-").upper()
    fams = sorted((h for h in ROLE_FAMILY_HEADS
                   if raw == h or raw.startswith(h + "_")),
                  key=len, reverse=True)
    return fams[0] if fams else raw


def utcnow() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def writes(fn):
    """One writer at a time. Every function that reads a production's file,
    changes it and saves it back holds the same lock from the read to the
    save. Without it two saves at once each start from the same copy and the
    second drops the first one's change: a Bible save did that to the take
    counter, two renders got one id, and one picture replaced the other
    (found 2026-12-27). Reentrant, so writers may call writers. Never hold
    it across a model call."""
    @functools.wraps(fn)
    def held(*args, **kwargs):
        with paths.SWITCH_LOCK:
            return fn(*args, **kwargs)
    return held


_DRAWING: list[str] = []        # the productions requests are drawing for


def draws(fn):
    """Marks a render that runs inside its request, so an import into the
    same production waits for it (backup.rendering)."""
    @functools.wraps(fn)
    def held(*args, **kwargs):
        here = str(paths.DATA)
        _DRAWING.append(here)
        try:
            return fn(*args, **kwargs)
        finally:
            _DRAWING.remove(here)
    return held


def drawing() -> bool:
    return str(paths.DATA) in _DRAWING


def _atomic_write_json(path: Path, data: Any) -> None:
    _atomic_write_text(path, json.dumps(data, indent=2, ensure_ascii=False) + chr(10))


def _atomic_write_text(path: Path, text: str) -> None:
    """Write-then-rename, with the rename retried.

    On Windows `os.replace` fails with PermissionError [WinError 5] if any
    other handle has the DESTINATION open — including a reader merely
    part-way through `read_text`. So a concurrent read did not return
    stale data, which is the race everyone expects; it made the WRITE
    fail, and the caller lost its save.

    Found 2026-09-01 from an intermittent failure of the concurrency test
    (about one full-suite run in five), then reproduced deterministically
    at 8 threads: `next_counter` raised PermissionError three times in
    2,400 allocations. Every one of those is a lost ID allocation or a
    lost app-state save in a running studio.

    A reader's handle lives for microseconds, so a bounded retry is the
    whole fix — POSIX never enters the loop. It stays bounded: something
    holding the file open for good must reach the caller as an error
    rather than spin.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        for attempt in range(_REPLACE_TRIES):
            try:
                os.replace(tmp, path)
                break
            except PermissionError:
                if attempt == _REPLACE_TRIES - 1:
                    raise
                time.sleep(min(0.004 * (attempt + 1), 0.05))
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


# About a second of retries in total. It was 140ms, which a busy machine
# outlasted (2026-12-29): the save was lost. Still short enough that a
# genuinely locked file is an error.
_REPLACE_TRIES = 26


def _read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    # Windows can refuse the READ too, while a save is being moved in.
    for attempt in range(_REPLACE_TRIES):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except PermissionError:
            if attempt == _REPLACE_TRIES - 1:
                raise
            time.sleep(min(0.004 * (attempt + 1), 0.05))


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def append_approval_log(entry: str) -> None:
    line = f"\n- {utcnow()} — {entry}"
    with paths.APPROVAL_LOG.open("a", encoding="utf-8") as f:
        f.write(line)


# ---------------------------------------------------------------- app state

def load_app_state() -> dict:
    return _read_json(paths.APP_STATE, {"ref_counter": 0, "screenplay": None})


def save_app_state(state: dict) -> None:
    _atomic_write_json(paths.APP_STATE, state)


@writes
def update_app_state(change) -> dict:
    """The one way to change app_state.json: `change(state)` edits it in
    place. It also holds the id counters, so a save made from an old copy
    hands out an id twice."""
    state = load_app_state()
    change(state)
    save_app_state(state)
    return state


def bump_bible_rev() -> int:
    def up(state):
        state["bible_rev"] = int(state.get("bible_rev", 0)) + 1
    return update_app_state(up)["bible_rev"]


def next_counter(key: str, prefix: str) -> str:
    """Allocate 'PREFIX-000N' atomically. The read-increment-persist is a
    race without the lock: two concurrent renders both read N and one
    candidate record silently clobbered the other. paths.SWITCH_LOCK (not
    a private lock) so an allocation can also never land while the
    summary sweep has the path globals pointed at another production."""
    with paths.SWITCH_LOCK:
        state = load_app_state()
        state[key] = int(state.get(key, 0)) + 1
        save_app_state(state)
        return f"{prefix}-{state[key]:04d}"


# The screenplay analysis (design languages, subjects, key locations) lives
# server-side so it survives browser storage and can be debriefed.
def load_wizard_analysis() -> dict | None:
    return _read_json(paths.WIZARD_ANALYSIS, None)


def save_wizard_analysis(analysis: dict) -> None:
    _atomic_write_json(paths.WIZARD_ANALYSIS, analysis)


def read_is_older() -> bool:
    """The last read was of an earlier draft than the script here now. The
    one answer: the pages show it, and a build is refused on it."""
    a, sp = load_wizard_analysis() or {}, load_app_state().get("screenplay") or {}
    if not (a and sp):
        return False
    read_of = str(a.get("screenplay_sha256") or "")
    # A read before 2026-08-31 names only the file.
    return (read_of != sp.get("sha256") if read_of
            else bool(a.get("screenplay")) and a["screenplay"] != sp.get("file"))


# ---------------------------------------------------------------- screenplay

_EXTRACTED_NAME = "_extracted.txt"


_PAGES_NAME = "_pages.json"


def _write_page_offsets(pdf: Path, pages: list[str]) -> None:
    """Character offset of each page's first character in the joined text.

    A sidecar, never a marker inside the text — see the caller. Written
    beside the extraction so a lookup is a bisect rather than a re-parse.
    """
    off, out = 0, []
    for text in pages:
        out.append(off)
        off += len(text) + 1          # the newline the join puts between pages
    try:
        # STAMPED with the draft it was computed from. Without this the
        # sidecar was trusted on existence alone, so a second upload left
        # the cast screen citing the FIRST draft's pagination — and a
        # .txt draft, which has no pages at all, inherited them. The read
        # record learned to name its draft this release; so does this.
        _atomic_write_json(pdf.parent / _PAGES_NAME,
                           {"offsets": out, "sha256": sha256_file(pdf)})
    except Exception:
        pass                          # no sidecar costs page refs, nothing else


def page_offsets() -> list[int]:
    """Where each page starts, backfilled from the stored PDF when the
    extraction predates the sidecar."""
    sc = paths.SCREENPLAY_DIR / _PAGES_NAME
    rec = load_app_state().get("screenplay") or {}
    here = str(rec.get("sha256") or "")
    if sc.exists():
        side = _read_json(sc, {}) or {}
        # Only if it is a sidecar for THIS draft. An unstamped one is from
        # before the stamp existed and cannot prove what it describes, so
        # it is rebuilt rather than believed.
        if here and str(side.get("sha256") or "") == here:
            return list(side.get("offsets") or [])
        sc.unlink(missing_ok=True)
    pdf = paths.SCREENPLAY_DIR / str(rec.get("file", ""))
    if pdf.suffix.lower() != ".pdf" or not pdf.exists():
        return []
    try:
        from pypdf import PdfReader
        _write_page_offsets(pdf, [(pg.extract_text() or "")
                                  for pg in PdfReader(str(pdf)).pages])
    except Exception:
        return []
    return list((_read_json(sc, {}) or {}).get("offsets") or [])


def page_of(offset: int) -> int:
    """1-based page for a character offset; 0 when it cannot be known."""
    import bisect
    offs = page_offsets()
    return bisect.bisect_right(offs, offset) if offs else 0


def _decode_html(raw: bytes) -> str:
    """Bytes to text the way a browser would: BOM first, then the page's
    own declared charset, then UTF-8. Script archives are old pages, and a
    windows-1252 one decoded as UTF-8 turns every curly quote into U+FFFD."""
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8", "replace")
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", "replace")
    m = re.search(rb"""charset\s*=\s*["']?([A-Za-z0-9_.:-]+)""", raw[:4096], re.I)
    for enc in ([m.group(1).decode("ascii")] if m else []) + ["utf-8"]:
        try:
            return raw.decode(enc)
        except (LookupError, UnicodeDecodeError):
            continue
    return raw.decode("cp1252", "replace")


def _html_screenplay_text(raw: bytes) -> str:
    """A screenplay saved as a web page, as the plain text a .txt of the
    same script would hold.

    - `<pre>` keeps its layout exactly. Script archives (IMSDb and its
      kind) publish the whole script in one, and the indentation is the
      script's structure.
    - When `<pre>` holds most of the page's text, it IS the script and the
      rest — site menus, ads, footers — is dropped rather than billed.
    - Otherwise block elements become paragraphs separated by a blank
      line, the shape a plain-text script has.
    - An element whose class names a scene heading or a cue (`slug`,
      `scene-heading`, `cue`, ...) is upper-cased: exporters style both
      with text-transform, and the slugline and cue parsers only see
      capitals.
    - Inside a `dialogue` block the cue, parenthetical and line sit on
      consecutive lines, as a printed script sets them.
    """
    from html.parser import HTMLParser

    skip = {"script", "style", "title", "noscript", "template", "svg",
            "nav", "footer", "iframe", "select", "button", "textarea"}
    block = {"p", "div", "section", "article", "main", "header", "aside",
             "h1", "h2", "h3", "h4", "h5", "h6", "li", "ul", "ol", "dl",
             "dt", "dd", "tr", "table", "blockquote", "center", "hr",
             "figure", "figcaption", "body"}
    void = {"br", "hr", "img", "meta", "link", "input", "area", "base",
            "col", "embed", "source", "track", "wbr", "param"}
    capitals = re.compile(r"\b(slug(line)?|scene[\s_-]*head(ing)?|cue)\b", re.I)
    dialogue = re.compile(r"dialog", re.I)

    class _Script(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.out: list[str] = []
            self.pres: list[str] = []
            self.pre_buf: list[str] = []
            self.pre_depth = 0
            # (tag, upper-case its text, inside it lines sit tight)
            self.stack: list[tuple[str, bool, bool]] = []

        def _break(self, n: int) -> None:
            # Breaks merge rather than stack: one element's close and the
            # next one's open are one boundary, not two.
            if any(tight for _, _, tight in self.stack):
                n = 1
            if self.out and not self.out[-1].strip("\n"):
                self.out[-1] = "\n" * max(len(self.out[-1]), n)
            else:
                self.out.append("\n" * n)

        def handle_starttag(self, tag, attrs):
            if tag == "br":
                self._break(1)
                if self.pre_depth:
                    self.pre_buf.append("\n")
                return
            if tag in block:
                self._break(2)
            if tag == "pre":
                self._break(2)
                self.pre_depth += 1
            if tag in void:
                return
            a = dict(attrs)
            names = f"{a.get('class') or ''} {a.get('id') or ''}"
            self.stack.append((tag, bool(capitals.search(names)),
                               bool(dialogue.search(names))))

        def handle_endtag(self, tag):
            if tag in block:
                self._break(2)
            if tag == "pre" and self.pre_depth:
                self.pre_depth -= 1
                self._break(2)
                if not self.pre_depth:
                    self.pres.append("".join(self.pre_buf))
                    self.pre_buf = []
            # Pop back to the matching open tag: HTML leaves <p> and <li>
            # unclosed, and a missed close must not strand a skip.
            for i in range(len(self.stack) - 1, -1, -1):
                if self.stack[i][0] == tag:
                    del self.stack[i:]
                    break

        def handle_data(self, data):
            if any(t in skip for t, _, _ in self.stack):
                return
            if any(up for _, up, _ in self.stack):
                data = data.upper()
            if self.pre_depth:
                self.out.append(data)
                self.pre_buf.append(data)
                return
            data = re.sub(r"\s+", " ", data)
            if not self.out or self.out[-1].endswith("\n"):
                data = data.lstrip()
            if data:
                self.out.append(data)

    def tidy(text: str) -> str:
        text = text.replace("\xa0", " ").replace("\r\n", "\n").replace("\r", "\n")
        text = "\n".join(line.rstrip() for line in text.split("\n"))
        return re.sub(r"\n{3,}", "\n\n", text).strip("\n")

    parser = _Script()
    parser.feed(_decode_html(raw))
    parser.close()
    if parser.pre_buf:  # a <pre> the page never closed
        parser.pres.append("".join(parser.pre_buf))
    page = tidy("".join(parser.out))
    pre = tidy("\n\n".join(parser.pres))
    if pre.strip() and len(pre) >= 0.5 * len(page):
        return pre
    return page


def _extract_screenplay_text(p: Path) -> str:
    """The screenplay's plain text — the model-efficient format. A PDF
    billed to a model costs per PAGE (image + text); the same script as
    text costs a fraction and prompt-caches. Empty return = extraction
    failed (image-only scan) and callers fall back to the original file."""
    if p.suffix.lower() == ".pdf":
        try:
            from pypdf import PdfReader
            pages = [(page.extract_text() or "") for page in PdfReader(str(p)).pages]
            # The page boundaries are thrown away by this join, and a
            # screenplay quote is worth nothing without the page it is
            # on (CAST_CHARACTER_SCREEN §2 wants "P 41" beside each
            # line). They are kept BESIDE the text, never in it: a
            # marker inside would change what every parser sees and
            # what every model is billed for, to carry a fact one
            # reader wants.
            _write_page_offsets(p, pages)
            return "\n".join(pages)
        except Exception:
            return ""
    if p.suffix.lower() == ".fdx":
        # Final Draft is XML. Passed through raw it is still READABLE — the
        # slugline parser finds scene headings inside the markup — but it is
        # three times the characters for the same script, and every one of
        # them is billed on every model call, against this module's own rule
        # that import converts ONCE to the efficient format (found by
        # testing the four claimed formats, 2026-08-20).
        try:
            import xml.etree.ElementTree as ET
            root = ET.fromstring(p.read_bytes().decode("utf-8", "replace"))
            out = []
            for para in root.iter("Paragraph"):
                line = "".join(t.text or "" for t in para.iter("Text")).rstrip()
                # A scene heading gets the blank line that separates scenes
                # in a plain-text script, so the parse sees what it expects.
                if (para.get("Type") or "").strip() == "Scene Heading" and out:
                    out.append("")
                out.append(line)
            text = chr(10).join(out).strip()
            if text:
                return text
        except Exception:
            pass  # not parseable as Final Draft — fall through to raw text
    if p.suffix.lower() in (".html", ".htm"):
        # A web page is markup around a script, and the markup is billed on
        # every model call just as FDX's was. Converted once, here. Unlike
        # FDX there is no raw fallback: raw HTML is the thing being avoided,
        # and empty is the documented "nothing readable" signal.
        try:
            return _html_screenplay_text(p.read_bytes())
        except Exception:
            return ""
    try:
        return p.read_bytes().decode("utf-8", "replace")
    except Exception:
        return ""


def screenplay_text_cached() -> str:
    """The stored extraction (user ruling 2026-08-02: convert at import).
    Productions that predate the rule extract once here and persist."""
    state = load_app_state()
    rec = state.get("screenplay")
    if not rec:
        return ""
    tp = paths.SCREENPLAY_DIR / _EXTRACTED_NAME
    if rec.get("text_file") and tp.exists():
        return tp.read_text(encoding="utf-8")
    p = paths.SCREENPLAY_DIR / rec["file"]
    if not p.exists():
        return ""
    text = _extract_screenplay_text(p)
    if text.strip():  # backfill the efficient format for legacy uploads
        _atomic_write_text(tp, text)

        def backfill(now):
            held = now.get("screenplay") or {}
            if held.get("file") == rec["file"]:   # not replaced meanwhile
                held["text_file"] = _EXTRACTED_NAME
                held["text_chars"] = len(text)
        update_app_state(backfill)
    return text


# What the upload form offers, held at the door too.
SCREENPLAY_TYPES = (".pdf", ".fdx", ".txt", ".fountain", ".html", ".htm")


class NoScenes(ValueError):
    """The file is readable and has no scene heading anywhere in it."""


def set_screenplay(original_name: str, content: bytes, need_scenes: bool = False) -> dict:
    """Read the new draft first, then replace the old one. A file that is
    not a screenplay used to take the good draft's place before anything
    had looked at it (found 2026-12-27)."""
    paths.ensure_dirs()
    safe = re.sub(r"[^A-Za-z0-9._ -]", "_", original_name)
    ext = Path(safe).suffix.lower()
    if ext not in SCREENPLAY_TYPES:
        raise ValueError(f"{original_name} is not a screenplay file. Use "
                         f"{', '.join(SCREENPLAY_TYPES)}.")
    if (b"%PDF" not in content[:1024]) if ext == ".pdf" else (
            b"\x00" in content[:4096]
            and content[:2] not in (b"\xff\xfe", b"\xfe\xff")):
        raise ValueError(f"{original_name} is not a readable {ext} file.")
    staging = Path(tempfile.mkdtemp(prefix=".incoming-", dir=paths.SCREENPLAY_DIR))
    try:
        new = staging / safe
        new.write_bytes(content)
        text = _extract_screenplay_text(new)
        has_text = bool(text.strip())
        if not has_text and (load_app_state().get("screenplay") or {}).get("text_chars"):
            raise ValueError(f"No text could be read from {original_name}, so "
                             "your current screenplay was kept. Export it "
                             "again with selectable text.")
        if need_scenes:
            from . import insights
            if not insights.scene_heads(text.splitlines()):
                raise NoScenes("No scenes found in this file. There is no scene "
                               "heading in it, such as INT. SHACK – DAY.")
        record = {
            "file": safe,
            "sha256": sha256_file(new),
            "size": new.stat().st_size,
            "uploaded_at": utcnow(),
        }
        # Convert to the efficient format ONCE at import — every model call
        # reads this, not the PDF.
        with paths.SWITCH_LOCK:
            os.replace(new, paths.SCREENPLAY_DIR / safe)
            # A new draft invalidates the page sidecar: it maps offsets in
            # the OLD extraction, and a stale page ref is silently wrong
            # rather than visibly broken.
            pages = paths.SCREENPLAY_DIR / _PAGES_NAME
            if (staging / _PAGES_NAME).exists():
                os.replace(staging / _PAGES_NAME, pages)
            else:
                pages.unlink(missing_ok=True)
            if has_text:
                _atomic_write_text(paths.SCREENPLAY_DIR / _EXTRACTED_NAME, text)
                record["text_file"] = _EXTRACTED_NAME
                record["text_chars"] = len(text)

            def put(state):
                state["screenplay"] = record
            update_app_state(put)
            # Keep the governance project_state in sync so the existing
            # scripts and docs see the dependency as satisfied.
            ps = _read_json(paths.PROJECT_STATE, None)
            if ps is not None:
                ps.setdefault("screenplay", {})
                ps["screenplay"]["current_file"] = safe
                ps["screenplay"]["status"] = "CURRENT"
                _atomic_write_json(paths.PROJECT_STATE, ps)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return record


# ---------------------------------------------------------------- references

def _load_refs() -> list[dict]:
    return _read_json(paths.REF_INDEX, [])


def _save_refs(refs: list[dict]) -> None:
    _atomic_write_json(paths.REF_INDEX, refs)


def list_references() -> list[dict]:
    return _load_refs()


# ---------------------------------------------------------------- subjects
# The cast & key-subjects collection: characters, vehicles, props — WHO and
# WHAT the film needs visual reference for. Each subject is a title card
# (name, subtitle epithets, terse traits from the screenplay) that
# encapsulates its reference images.

SUBJECT_KINDS = {"CHARACTER", "VEHICLE", "PROP"}
SUBJECT_ROLE_PREFIX = {"CHARACTER": "CHARACTER_LIKENESS",
                       "VEHICLE": "VEHICLE_GEOMETRY",
                       "PROP": "PROP_REFERENCE"}


def list_subjects() -> list[dict]:
    if not paths.SUBJECTS.exists():
        return []
    try:
        return json.loads(paths.SUBJECTS.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        # Corrupt cast file: set aside, never brick /api/state.
        paths.SUBJECTS.replace(paths.SUBJECTS.with_suffix(".json.corrupt"))
        return []


def _save_subjects(subjects: list[dict]) -> None:
    _atomic_write_json(paths.SUBJECTS, subjects)


def get_subject(sid: str) -> dict | None:
    return next((s for s in list_subjects() if s["id"] == sid), None)


@writes
def add_subject(name: str, kind: str, subtitle: str = "",
                traits: list[str] | None = None, source: str = "") -> dict:
    name = name.strip()
    if not name:
        raise ValueError("subject name is required")
    kind = kind.strip().upper()
    if kind not in SUBJECT_KINDS:
        raise ValueError(f"kind must be one of {sorted(SUBJECT_KINDS)}")
    subjects = list_subjects()
    if any(s["name"].casefold() == name.casefold() for s in subjects):
        raise FileExistsError(f"subject already exists: {name}")
    rec = {
        "id": next_counter("subject_counter", "SUBJ"),
        "name": name,
        "kind": kind,
        "subtitle": subtitle.strip(),
        # The role line and the profile are two different sentences and the
        # mocks show both: "Fugitive pilot" on the roster card, and on the
        # detail "Dark hair, mid-thirties, weather on the face. Reads the
        # same at wide as at close." One field was doing both jobs, so the
        # profile had nowhere to live (user, 2026-08-31: "you need to
        # include the character profile description").
        "description": "",
        "traits": [str(t).strip() for t in (traits or []) if str(t).strip()],
        "ref_ids": [],
        "source": source,
        "created_at": utcnow(),
    }
    subjects.append(rec)
    _save_subjects(subjects)
    if name.casefold() in removed_subjects():
        _remember_removed(name, False)
    return rec


def removed_subjects() -> list[str]:
    """Who the user took out of the cast. A re-run does not bring them back."""
    return load_app_state().get("removed_subjects") or []


def _remember_removed(name: str, gone: bool) -> None:
    def put(state):
        rest = [n for n in state.get("removed_subjects") or [] if n != name.casefold()]
        state["removed_subjects"] = rest + ([name.casefold()] if gone else [])
    update_app_state(put)


@writes
def update_subject(sid: str, fields: dict) -> dict:
    subjects = list_subjects()
    rec = next((s for s in subjects if s["id"] == sid), None)
    if rec is None:
        raise KeyError(sid)
    # design_language: which Bible design language this subject belongs to
    # (2026-10-16). Set by the user; "" means "work it out from its words".
    # heritage: the user's casting (2026-10-17); read_heritage, its basis
    # and why are the casting step's, and the user's always wins.
    # altered: what the screenplay changes about a human body — engineered,
    # mutated, augmented (2026-10-21) — read_altered the casting step's,
    # altered the user's, which wins. cast_v: which casting pass ran.
    for k in ("subtitle", "name", "description", "design_language", "read_language",
              "heritage", "read_heritage", "heritage_basis", "heritage_why",
              "altered", "read_altered", "cast_v"):
        if k in fields:
            rec[k] = str(fields[k]).strip()
    if "traits" in fields:
        rec["traits"] = [str(t).strip() for t in fields["traits"] if str(t).strip()]
    _save_subjects(subjects)
    return rec


@writes
def link_subject_ref(sid: str, ref_id: str) -> dict:
    subjects = list_subjects()
    rec = next((s for s in subjects if s["id"] == sid), None)
    if rec is None:
        raise KeyError(sid)
    if ref_id not in rec["ref_ids"]:
        rec["ref_ids"].append(ref_id)
    _save_subjects(subjects)
    return rec


@writes
def delete_subject(sid: str) -> dict:
    """Remove the title card. Its reference images stay in the library —
    they are canon anchors in their own right."""
    subjects = list_subjects()
    rec = next((s for s in subjects if s["id"] == sid), None)
    if rec is None:
        raise KeyError(sid)
    _save_subjects([s for s in subjects if s["id"] != sid])
    _remember_removed(rec["name"], True)
    return {"deleted": sid, "kept_references": rec["ref_ids"]}


@writes
def delete_reference(ref_id: str) -> dict:
    """Permanently delete a reference image and its record — an explicit,
    journaled act (deleting an approved anchor changes future generations).
    Past candidates are unaffected: they store their own copies of the
    reference metadata."""
    refs = _load_refs()
    rec = next((r for r in refs if r["id"] == ref_id), None)
    if rec is None:
        raise KeyError(ref_id)
    for folder in (paths.REF_ORIGINALS, paths.REF_THUMBS, paths.REF_QUARANTINE):
        for f in folder.glob(f"{ref_id}.*"):
            f.unlink(missing_ok=True)
    _atomic_write_json(paths.REF_INDEX, [r for r in refs if r["id"] != ref_id])
    subjects = list_subjects()
    changed = False
    for s in subjects:
        if ref_id in s.get("ref_ids", []):
            s["ref_ids"].remove(ref_id)
            changed = True
    if changed:
        _save_subjects(subjects)
    append_approval_log(
        f"REFERENCE {ref_id} ({rec.get('role', '?')}, was {rec.get('status', '?')}) "
        "permanently deleted.")
    return {"deleted": ref_id}


def role_scope(role: str) -> str:
    """What a titled role is scoped TO — the part after the dash.

    `COLOR_PALETTE — FENN HARROW COMPACT` is scoped to a design language;
    a bare `COLOR_PALETTE` is scoped to the whole production. Mirrors
    role_head, which returns the other half."""
    raw = str(role or "")
    if "—" in raw:
        return raw.split("—", 1)[1].strip(" _-").upper()
    return ""


def reference_language(ref: dict) -> str:
    """Which design language an anchor belongs to, or "" for the whole
    production.

    Two places carry it and both are real. A titled role says it outright
    (`WORLD_TEXTURE — SALT PANS`). A colour swatch says it in its notes,
    because a swatch is one colour of a named ramp and the ramp's name is
    the language (`THE CATCHMENT · DARK IRON · #343936 · HERO`) — which is
    why filtering on the role alone found nothing to filter."""
    scope = role_scope(ref.get("role", ""))
    if scope:
        return scope
    if role_head(ref.get("role", "")) == "COLOR_PALETTE":
        from . import wizard
        try:
            return str(wizard.parse_swatch_notes(
                ref.get("notes", "")).get("language", "") or "").strip().upper()
        except Exception:
            return ""
    return ""


def auto_style_references(languages: list[str] | None = None) -> list[dict]:
    """Approved style anchors attached to every panel generation — capped
    per role (newest first) so four global anchors cannot starve the
    subject-reference budget that holds faces and vehicles on model.

    Scoped anchors ride only the panels that use their design language
    (first user test, 2026-08-23). Before this, the bucket was the role
    HEAD alone: his production held 30 approved palettes across three
    factions, all filed `COLOR_PALETTE`, and a panel got whichever two
    were newest. The salt-pan panel — design language THE DESCENT TEAM,
    whose whole point is a pristine future arriving into a worn world —
    was handed the FENN HARROW COMPACT palette, the weathered wartime
    faction's, as the ONE image it saw, holding authority over the film's
    entire colour language. The bible said "unweathered bodies must
    register as pristine" and the picture said otherwise.

    `languages` None means no filtering — callers that genuinely want every
    anchor (the library's own preview) still get it."""
    want = {str(x).strip().upper() for x in (languages or []) if str(x).strip()}
    chosen = load_app_state().get("look_sent") or {}
    by_role: dict[str, list[dict]] = {}
    for r in _load_refs():
        if r["status"] != "APPROVED" or role_head(r["role"]) not in AUTO_STYLE_ROLES:
            continue
        scope = reference_language(r)
        # An unscoped anchor is the production's own and rides everything.
        # A scoped one rides only where its language is in play — and when
        # the caller states no languages, scoping cannot be judged, so
        # nothing is filtered.
        if languages is not None and scope and scope not in want:
            continue
        by_role.setdefault(role_head(r["role"]), []).append(r)
    out = []
    for role, refs in by_role.items():
        ordered = sorted(refs, key=lambda r: r.get("added_at", ""), reverse=True)
        # What the user chose on the Reference page comes before the newest.
        said = chosen.get(role) or []
        ordered.sort(key=lambda r: said.index(r["id"]) if r["id"] in said else len(said))
        # The cap exists so global anchors cannot starve the subject
        # budget that holds faces and vehicles on model. Palette swatches
        # are not subject to that arithmetic: palette_plate.collapse()
        # composites however many of them into ONE image, so capping at
        # two does not save a slot — it just sends two colours of a ramp
        # and calls it the film's colour language.
        out.extend(ordered if role == "COLOR_PALETTE"
                   else ordered[:STYLE_ATTACH_CAP])
    return out


def get_reference(ref_id: str) -> dict | None:
    return next((r for r in _load_refs() if r["id"] == ref_id), None)


def _ref_variant_cache(ref_id: str, size: str) -> Path:
    return paths.REF_THUMBS / f"{ref_id}.{size}.webp"


def _warm_reference_variants(src: Path, ref_id: str) -> str:
    """Build every display tier (see app.imaging) for a reference at intake, so
    the library grid never waits on a first-request downscale. Returns the thumb
    filename for the record (back-compat with the `thumb` field)."""
    imaging.warm(src, lambda s: _ref_variant_cache(ref_id, s))
    return f"{ref_id}.thumb.webp"


# The engines accept exactly these (OpenAI and Gemini alike) — anything
# else the modern web hands us (AVIF above all, TIFF, BMP…) transcodes at
# intake so the library only ever holds render-ready files. Observed live
# 2026-08-02: an AVIF reference 400'd a whole generation at image[12].
RENDER_SAFE_FORMATS = {"JPEG", "PNG", "WEBP"}
_SAFE_EXT = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}


def _render_safe(content: bytes, original_name: str) -> tuple[bytes, str]:
    """(bytes, ext), transcoded if the actual format (sniffed, never the
    filename) is one no engine accepts. Alpha keeps PNG; else JPEG q95."""
    import io

    from PIL import Image
    im = Image.open(io.BytesIO(content))
    fmt = (im.format or "").upper()
    if fmt in RENDER_SAFE_FORMATS:
        ext = Path(original_name).suffix.lower() or _SAFE_EXT[fmt]
        return content, ext
    buf = io.BytesIO()
    if "A" in im.getbands():
        im.save(buf, "PNG")
        return buf.getvalue(), ".png"
    im.convert("RGB").save(buf, "JPEG", quality=95)
    return buf.getvalue(), ".jpg"


def add_reference(original_name: str, content: bytes, role: str,
                  controls: list[str], does_not_control: list[str],
                  notes: str = "", source: str = "") -> dict:
    paths.ensure_dirs()
    # Allocated-and-persisted atomically — a crash after the file write
    # can never reuse this id and overwrite the previous image.
    ref_id = next_counter("ref_counter", "REF")

    try:
        content, ext = _render_safe(content, original_name)
    except Exception:
        raise ValueError(f"{original_name} is not a readable image")
    file_name = f"{ref_id}{ext}"
    dest = paths.REF_ORIGINALS / file_name
    dest.write_bytes(content)
    try:
        thumb = _warm_reference_variants(dest, ref_id)
    except Exception:
        dest.unlink(missing_ok=True)
        raise ValueError(f"{original_name} is not a readable image")

    record = {
        "id": ref_id,
        "original_name": original_name,
        "file": file_name,
        "thumb": thumb,
        "role": role.strip().upper(),
        "controls": controls,
        "does_not_control": does_not_control,
        "status": "PROVISIONAL",
        "notes": notes,
        "source": source,
        "sha256": sha256_file(dest),
        "added_at": utcnow(),
        "updated_at": utcnow(),
    }
    # Read again here, not before the image work: another upload may have
    # landed while this one was being resized.
    with paths.SWITCH_LOCK:
        refs = _load_refs()
        from .reference_page import key_of
        # What shots match is one setting for a thing, so a new picture of
        # it takes the one the user made.
        key = key_of(record["role"])
        like = next((r for r in refs if r.get("matched") and key and key_of(r["role"]) == key), None)
        if like:
            record.update(controls=list(like["controls"]), matched=True,
                          does_not_control=list(like["does_not_control"]))
        refs.append(record)
        _save_refs(refs)
    return record


@writes
def update_reference_notes(updates: dict[str, str]) -> list[dict]:
    """Rewrite several references' notes in ONE load/save. Hero is a
    single-valued fact across a design language, so setting it moves two
    records at once — doing that as separate update_reference calls would
    leave a window with two heroes, or none."""
    refs = _load_refs()
    touched = []
    by_id = {r["id"]: r for r in refs}
    missing = [k for k in updates if k not in by_id]
    if missing:
        raise KeyError(missing[0])
    for ref_id, notes in updates.items():
        by_id[ref_id]["notes"] = notes
        by_id[ref_id]["updated_at"] = utcnow()
        touched.append(by_id[ref_id])
    _save_refs(refs)
    return touched


@writes
def replace_reference_image(ref_id: str, content: bytes,
                            original_name: str) -> dict:
    """Swap a reference's pixels, keeping its id, role, status and history.
    Only the image, its thumb and its hash change — used by swatch recolour,
    where a new id would orphan the approvals already recorded against it."""
    refs = _load_refs()
    for r in refs:
        if r["id"] != ref_id:
            continue
        try:
            content, ext = _render_safe(content, original_name)
        except Exception:
            raise ValueError(f"{original_name} is not a readable image")
        old = paths.REF_ORIGINALS / r["file"]
        dest = paths.REF_ORIGINALS / f"{ref_id}{ext}"
        dest.write_bytes(content)
        if old.name != dest.name:
            old.unlink(missing_ok=True)
        r["file"] = dest.name
        r["thumb"] = _warm_reference_variants(dest, ref_id)
        r["sha256"] = sha256_file(dest)
        r["updated_at"] = utcnow()
        _save_refs(refs)
        return r
    raise KeyError(ref_id)


@writes
def rescope_reference(ref_id: str, role: str, controls: list | None = None,
                      does_not_control: list | None = None,
                      matched: bool | None = None) -> dict:
    """Change what an existing reference GOVERNS, approval intact.

    `update_reference` locks the role of an APPROVED reference and tells
    the user to reject it first. That is right for a silent PATCH — an
    approved reference's role is its jurisdiction, and every render that
    used it meant something by it — but it left no way to correct a
    misfiling at all, and the client never offered one either. A tester
    filed a spaceship as CHARACTER_LIKENESS because that was the role the
    walkthrough named, and nothing in the app could take it back
    (2026-08-24: "I cant edit and change Dark Ship refference type").

    Rejecting to re-scope is the wrong remedy: REJECTED is a judgement on
    the image, and this image was never the problem. So this is the
    explicit act — stated, journaled, and it keeps the approval.
    """
    role = str(role or "").strip().upper()
    if not role:
        raise ValueError("a reference must have a role")
    refs = _load_refs()
    for r in refs:
        if r["id"] != ref_id:
            continue
        was = r.get("role", "")
        if was == role and controls is None and does_not_control is None:
            return r
        r["role"] = role
        if controls is not None:
            r["controls"] = list(controls)
        if does_not_control is not None:
            r["does_not_control"] = list(does_not_control)
        if matched is not None:
            r.pop("match_was", None)
            r.pop("main", None)
            r["matched"] = matched
        r["updated_at"] = utcnow()
        _save_refs(refs)
        # A canon anchor changing jurisdiction is a production fact, not a
        # UI preference: renders made under the old role meant something
        # different by this image.
        try:
            append_approval_log(
                f"REFERENCE {ref_id} RE-SCOPED — role {was or '(none)'} -> {role}. "
                "The image is unchanged and its approval stands; what it "
                "GOVERNS in future renders has changed.")
        except Exception:
            pass
        return r
    raise KeyError(ref_id)


@writes
def set_shared_match(ids: list[str], change: dict | None, said: str) -> None:
    """One setting on every picture of a thing, in one save and one line in
    the log. `None` gives each picture its own words back."""
    refs = _load_refs()
    for r in refs:
        if r["id"] not in ids:
            continue
        if change:
            if not r.get("matched"):
                r["match_was"] = {k: r.get(k) or [] for k in ("controls", "does_not_control")}
            r.update(change)
        elif r.get("matched"):
            r.update(r.pop("match_was", None) or {"controls": [], "does_not_control": []})
            r["matched"] = False
        r["updated_at"] = utcnow()
    _save_refs(refs)
    append_approval_log(f"REFERENCE {said}")


@writes
def set_main_reference(ref_id: str, among: list[str]) -> None:
    refs = _load_refs()
    for r in refs:
        if r["id"] in among:
            r["main"] = r["id"] == ref_id
    _save_refs(refs)


@writes
def patch_reference(ref_id: str, fields: dict) -> dict:
    """Exact fields, for the app's own bookkeeping. None takes one off."""
    refs = _load_refs()
    r = next((x for x in refs if x["id"] == ref_id), None)
    if r is None:
        raise KeyError(ref_id)
    r.update(fields)
    for k in [k for k, v in fields.items() if v is None]:
        r.pop(k, None)
    _save_refs(refs)
    return r


@writes
def update_reference(ref_id: str, fields: dict) -> dict:
    refs = _load_refs()
    for r in refs:
        if r["id"] == ref_id:
            if r["status"] == "APPROVED" and any(
                    k in fields for k in ("role", "controls", "does_not_control")):
                raise PermissionError(
                    f"{ref_id} is APPROVED; its role assignment is locked. "
                    "Reject it first if the role must change.")
            if "notes" in fields and not r.get("source"):
                r["source"] = r.get("notes") or ""      # where it came from
            for k in ("role", "controls", "does_not_control", "notes"):
                if k in fields:
                    r[k] = fields[k]
            if "role" in fields:
                r["role"] = str(fields["role"]).strip().upper()
            r["updated_at"] = utcnow()
            _save_refs(refs)
            return r
    raise KeyError(ref_id)


@writes
def set_reference_status(ref_id: str, status: str, reason: str = "") -> dict:
    if status not in REF_STATUSES:
        raise ValueError(f"invalid status: {status}")
    refs = _load_refs()
    for r in refs:
        if r["id"] == ref_id:
            previous = r["status"]
            if previous == status:
                return r
            if status == "APPROVED" and role_head(r["role"]) == "UNSORTED":
                raise ValueError("Say what this picture shows first.")
            r["status"] = status
            r["updated_at"] = utcnow()
            if reason:
                r["status_reason"] = reason
            original = paths.REF_ORIGINALS / r["file"]
            quarantined = paths.REF_QUARANTINE / r["file"]
            # Rejected references are physically quarantined so no future
            # pipeline stage can attach them to a generation call.
            if status == "REJECTED" and original.exists():
                shutil.move(str(original), str(quarantined))
            elif previous == "REJECTED" and status != "REJECTED" and quarantined.exists():
                shutil.move(str(quarantined), str(original))
            _save_refs(refs)
            if status == "APPROVED":
                append_approval_log(
                    f"REFERENCE {ref_id} ({r['original_name']}) approved as "
                    f"{r['role']}. Controls: {', '.join(r['controls']) or 'unspecified'}.")
            return r
    raise KeyError(ref_id)


def reference_image_path(ref_id: str, size: str = "full", thumb: bool = False,
                         include_quarantine: bool = False) -> Path | None:
    """Resolve a reference's image at a display tier. `size='full'` is the raw
    original; a tier in `imaging.VARIANTS` is a cached WebP derived from it.
    `thumb=True` is a back-compat alias for `size='thumb'`.

    Quarantined (REJECTED) files resolve only when the record itself says
    REJECTED or the caller explicitly asks — the physical quarantine must hold
    even if index and disk ever disagree; generation paths must never attach a
    rejected file (they call with the default `size='full'`)."""
    if thumb:
        size = "thumb"
    r = get_reference(ref_id)
    if not r:
        return None
    src = paths.REF_ORIGINALS / r["file"]
    if not src.exists():
        q = paths.REF_QUARANTINE / r["file"]
        if (include_quarantine or r.get("status") == "REJECTED") and q.exists():
            src = q
        else:
            return None
    if size == "full" or size not in imaging.VARIANTS:
        return src
    edge, quality = imaging.VARIANTS[size]
    return imaging.variant_path(src, _ref_variant_cache(ref_id, size), edge, quality)


# --------------------------------------------------------------------- specs

def _spec_path(spec_id: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9._-]+", spec_id):
        raise ValueError(f"invalid specification_id: {spec_id}")
    # safe_id refuses dot-led names ('..' matched the regex above, and
    # delete_spec builds an rmtree target from this id) — the guard
    # belongs here, not in whichever caller happens to run first.
    paths.safe_id(spec_id)
    return paths.SPECS_DIR / f"{spec_id}.json"


def _load_locks() -> dict:
    return _read_json(paths.SPEC_LOCKS, {})


def list_specs() -> list[dict]:
    locks = _load_locks()
    out = []
    for p in sorted(paths.SPECS_DIR.glob("*.json")):
        if p.name == paths.SPEC_LOCKS.name:
            continue
        try:
            spec = json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        sid = spec.get("specification_id", p.stem)
        out.append({
            "specification_id": sid,
            "subject": spec.get("subject", ""),
            "mode": spec.get("mode", ""),
            "status": spec.get("status", "DRAFT"),
            "revision": spec.get("revision", 1),
            "panel_count": len(spec.get("panels", [])),
            "evidence_count": len(spec.get("evidence_ledger") or []),
            "locked": sid in locks,
        })
    return out


def get_spec(spec_id: str) -> dict | None:
    p = _spec_path(spec_id)
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


class StaleSheet(Exception):
    """The sheet moved on after the editor opened it."""


def spec_version(spec: dict | None) -> str:
    from common import stable_hash  # scripts/common.py via paths sys.path hook
    return stable_hash(spec) if spec else ""


def spec_lock_hash(spec_id: str) -> str:
    """The locked hash the sheet was approved under, '' when unlocked —
    the card states it at the moment of dispatch (PANEL_CARD_PLAN P6)."""
    return str((_load_locks().get(spec_id) or {}).get("hash", ""))


# The look interview's four anchor answers, read in one place. main.py's
# routes owned this and bible.py now asks too — a second reader of a file
# this small is how the medium ended up with two answers to begin with.
# `period` and `place` are the director's Time and Place (2026-10-16): asked
# at the click that starts the world build, and every render carries them.
INTERVIEW_FIELDS = ("texture", "palette", "light", "medium", "never", "notes",
                    "period", "place", "film_type", "tone")


def interview_answers() -> dict:
    p = paths.DATA / "interview.json"
    blank = {k: "" for k in INTERVIEW_FIELDS}
    if not p.exists():
        return blank
    try:
        saved = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return blank
    return {k: str(saved.get(k, "")) for k in INTERVIEW_FIELDS}


def spec_locked(spec_id: str) -> bool:
    return spec_id in _load_locks()


# Board grammars (director's ruling 2026-07-30): a template is panel COUNT
# and ALLOCATION structure only — never camera views, never content. The
# board may crop images to fit its layout; originals stay one click away.
BOARD_TEMPLATES = {
    "SCENE": [50, 25, 25],
    "LOCATION": [50, 25, 25],
    "ASSET": [60, 20, 20],
    "LIGHTING_STUDY": [25, 25, 25, 25],
    "MASTER": [55, 15, 15, 15],
}


def template_panels(board_type: str) -> tuple[list[dict], list[dict]]:
    """Structural panels for a fresh sheet: neutral titles, empty purposes
    (the lock gate keeps them honest), hero-weighted allocations."""
    allocs = BOARD_TEMPLATES.get(board_type, BOARD_TEMPLATES["LOCATION"])
    panels, layout = [], []
    for i, a in enumerate(allocs, 1):
        pid = f"P{i:02d}"
        panels.append({
            "id": pid,
            "title": "Hero" if i == 1 else f"Support {i - 1}",
            "purpose": "",
            "required_objects": [],
            "forbidden_objects": [],
            "evidence": ["USER_DIRECTED"],
            "scale": "WIDE" if i == 1 else "MEDIUM",
            "composition_role": "hero" if i == 1 else "support",
        })
        layout.append({"id": pid, "allocation_percent": a})
    return panels, layout


def project_name() -> str:
    """The active production's name — prompts and records carry it, never
    a hardcoded film's (user ruling 2026-08-02)."""
    return paths._project_name(paths._project_base(paths.ACTIVE_PROJECT),
                               "Untitled Production")


@writes
def new_spec(spec_id: str, subject: str, mode: str,
             board_type: str = "LOCATION") -> dict:
    if mode not in {"CANON_EXTRACTION", "DESIGN_EXPLORATION"}:
        raise ValueError(f"invalid mode: {mode}")
    if board_type not in BOARD_TEMPLATES:
        raise ValueError(f"invalid board type: {board_type}")
    p = _spec_path(spec_id)
    if p.exists():
        raise FileExistsError(f"specification already exists: {spec_id}")
    panels, layout_panels = template_panels(board_type)
    spec = {
        "specification_id": spec_id,
        "project": project_name(),
        "subject": subject,
        "mode": mode,
        "board_type": board_type,
        "status": "DRAFT",
        "revision": 1,
        "canon_sources": [
            {"id": "CURRENT_SCREENPLAY", "type": "screenplay", "status": "CURRENT"},
            {"id": "MASTER_BOARD_001", "type": "presentation_grammar", "status": "APPROVED"},
        ],
        "forbidden_elements": [],
        "canon_budget": {
            "weak_inference_max": 2 if mode == "CANON_EXTRACTION" else 10,
            "unsupported_max": 0,
        },
        "layout": {
            "canvas": "wide cinematic production board",
            "panels": layout_panels,
        },
        "render_intent": ("Painterly production-development board, warm neutral "
                          "ground, strong hierarchy, visible brushwork, concise labels."),
        "panels": panels,
        "evidence_ledger": [],
    }
    _atomic_write_json(p, spec)
    return spec


@writes
def create_spec_from_dict(spec: dict) -> dict:
    spec_id = spec.get("specification_id", "")
    p = _spec_path(spec_id)
    if p.exists():
        raise FileExistsError(f"specification already exists: {spec_id}")
    _atomic_write_json(p, spec)
    return spec


def resolve_spec_current(spec_id: str) -> dict | None:
    """The unit's CURRENT truth: the newest locked revision of the id's
    base, else the spec itself. Board-facing reads use this instead of
    get_spec because the base id is also R1's id — reading it directly
    silently serves a stale revision (one board per unit, 2026-08-13)."""
    current = revisions.newest_locked_revision(revisions.base_of(spec_id))
    return get_spec(current or spec_id)


def evidence_rows_for_panel(spec: dict, panel_id: str) -> list[dict]:
    """Which evidence rows justify a panel's required objects: its own, and
    those that name one of its objects and no panel. Another panel's row for
    the same object is that panel's: a truck in two panels used to freeze
    both once one was approved (found 2026-12-29).

    ONE list, read by the approval SNAPSHOT and by the GATE that protects
    it. A comment above the snapshot copy already claimed they shared it —
    "what an approval freezes and what a locked breakdown refuses must be
    the same set, or the app promises one thing and guards another" — and
    what was actually shared was the board-field list, not this predicate.
    The two agreed by coincidence of having been typed twice (adversarial
    review F13). A comment asserting a sharing that does not exist is worse
    than no comment: the next reader trusts it and changes one side.
    """
    objs = {str(o).lower()
            for o in next((p.get("required_objects") or []
                           for p in (spec.get("panels") or [])
                           if p.get("id") == panel_id), [])}
    def its_own(r: dict) -> bool:
        pid = str(r.get("panel_id") or "").upper()
        return (pid == str(panel_id).upper() if pid
                else str(r.get("object", "")).lower() in objs)
    return [r for r in (spec.get("evidence_ledger") or []) if its_own(r)]


def _refuse_frozen_edits(spec_id: str, current: dict, incoming: dict) -> None:
    """What a breakdown will not accept once a take is approved, locked or
    not (user rulings 2026-08-16).

    One breakdown, edited in place. An approval freezes exactly what it
    was approved against and nothing else: that panel's own fields, the
    evidence rows justifying its objects, and — because they ride into
    every prompt — the board-level fields for the whole sheet."""
    approved = approved_takes_by_panel(spec_id)
    if not approved:
        return

    changed_board = [f for f in BOARD_LEVEL_FIELDS
                     if f in incoming and incoming.get(f) != current.get(f)]
    if changed_board:
        refuse_if_any_panel_approved(spec_id, changed_board)

    cur_panels = {p.get("id"): p for p in (current.get("panels") or [])}
    new_panels = {p.get("id"): p for p in (incoming.get("panels") or [])}
    for pid in approved:
        if pid not in new_panels and pid in cur_panels:
            raise PermissionError(
                f"{pid} has an approved take and cannot be removed from the "
                "breakdown. Withdraw that approval first.")
        if pid in new_panels and new_panels[pid] != cur_panels.get(pid):
            refuse_if_panel_approved(spec_id, pid, "specification")

    # Evidence rows are frozen for an approved panel's objects — they are
    # the justification for what actually got rendered (user ruling).
    rows_for = evidence_rows_for_panel

    for pid in approved:
        if rows_for(incoming, pid) != rows_for(current, pid):
            raise PermissionError(
                f"the evidence rows justifying {pid}'s objects are frozen — "
                f"{pid} has an approved take that those rows account for. "
                "Withdraw that approval to change them.")


def _keep_panel_places(current: dict, spec: dict) -> None:
    """A place a panel has just chosen is saved with it, so it still means
    that place in the next draft of the script."""
    from . import locations
    was = {p.get("id"): p.get("location_id") for p in current.get("panels") or []}
    for p in spec.get("panels") or []:
        lid = p.get("location_id")
        if not lid:
            p.pop("location_id", None)
        elif lid != was.get(p.get("id")):
            try:
                p["location_id"] = locations.known(str(lid))
            except KeyError:
                raise ValueError("That location is no longer in this production. "
                                 "Choose another one.")


@writes
def save_spec(spec_id: str, spec: dict, base: str = "") -> dict:
    """`base` is the version the editor opened (spec_version). When the
    sheet has changed since, the save is refused: a second tab, or a change
    made on Panels, used to be silently undone by it."""
    if spec.get("specification_id") != spec_id:
        raise ValueError("specification_id may not change on save")
    # A locked sheet IS approved and says so in the editor's copy. Refusing
    # that refused every edit to its unapproved panels, which the ruling of
    # 2026-08-16 allows (_refuse_frozen_edits holds the approved ones).
    if spec.get("status") == "APPROVED" and not spec_locked(spec_id):
        raise ValueError("status APPROVED can only be set via the approve action")
    p = _spec_path(spec_id)
    if not p.exists():
        raise KeyError(spec_id)
    if base and base != spec_version(get_spec(spec_id)):
        raise StaleSheet(
            f"{spec_id} changed after you opened it here, so this save was "
            "refused and nothing was overwritten. Reopen it to see the "
            "newer version, then make your change again.")
    violation = _carried_panel_violation(spec_id, spec)
    if violation:
        raise ValueError(violation)
    # The scope declaration itself is server-owned: a save may not
    # rewrite it (the panel floors trust what revise/upgrade journaled).
    current = get_spec(spec_id) or {}
    stored_scope = current.get("revision_scope")
    if stored_scope is not None:
        spec["revision_scope"] = stored_scope
    locked = spec_locked(spec_id)
    if locked:
        spec["status"] = current.get("status", "APPROVED")
    _refuse_frozen_edits(spec_id, current, spec)
    shares = (spec.get("layout") or {}).get("panels")
    if shares and not approved_takes_by_panel(spec_id):
        # The share of a deleted panel stays while a take holds the layout.
        # Left after that, no split could ever add up to 100.
        ids = {p.get("id") for p in spec.get("panels") or []}
        spec["layout"]["panels"] = [x for x in shares if x.get("id") in ids]
    _keep_panel_places(current, spec)
    _atomic_write_json(p, spec)
    if locked:
        # The lock re-stamps to the amended document and the change is
        # journaled — every take keeps the hash it was rendered against,
        # so provenance stays per-candidate rather than per-sheet.
        from common import stable_hash
        locks = _load_locks()
        prev = locks.get(spec_id, {})
        locks[spec_id] = {**prev, "hash": stable_hash(spec), "amended_at": utcnow()}
        _atomic_write_json(paths.SPEC_LOCKS, locks)
        changed = [f for f in BOARD_LEVEL_FIELDS
                   if f in spec and spec.get(f) != current.get(f)]
        append_approval_log(
            f"SPECIFICATION {spec_id} amended post-lock (lock re-stamped "
            f"{prev.get('hash', '?')[:16]}… → {locks[spec_id]['hash'][:16]}…)"
            + (f": {', '.join(changed)}." if changed else ".")
            + " Existing takes keep the hash they were generated against.")
    return spec


@writes
def approve_spec(spec_id: str, validate_fn) -> dict:
    from common import stable_hash  # scripts/common.py via paths sys.path hook
    spec = get_spec(spec_id)
    if spec is None:
        raise KeyError(spec_id)
    if spec_locked(spec_id):
        raise PermissionError(f"{spec_id} is already approved and locked")
    errors = validate_fn(spec)
    if errors:
        raise ValueError("specification failed validation: " + "; ".join(errors))
    spec["status"] = "APPROVED"
    _atomic_write_json(_spec_path(spec_id), spec)
    locks = _load_locks()
    locks[spec_id] = {"hash": stable_hash(spec), "approved_at": utcnow()}
    _atomic_write_json(paths.SPEC_LOCKS, locks)
    append_approval_log(
        f"SPECIFICATION {spec_id} approved and locked (hash {locks[spec_id]['hash'][:16]}…).")
    return spec


def _board_records(spec_id: str) -> list[dict]:
    d = paths.BOARDS_DIR / paths.safe_id(spec_id)
    out = []
    if d.exists():
        for j in d.glob("*.json"):
            try:
                out.append(json.loads(j.read_text(encoding="utf-8")))
            except (OSError, ValueError):
                pass
    return out


def panel_ids_with_takes(spec_id: str) -> set[str]:
    return {str(r.get("panel_id", "")).upper()
            for r in _board_records(spec_id) if r.get("panel_id")}


def approved_outputs(spec_id: str) -> list[dict]:
    """Approved takes generated AGAINST this spec id, in any of the unit's
    revision folders. A board is an export of them, and never holds its
    breakdown, whenever it was made (2026-12-30)."""
    out = []
    for rid in revisions.revisions_of(revisions.base_of(spec_id)) or [spec_id]:
        for r in _board_records(rid):
            if (r.get("status") == "APPROVED"
                    and r.get("kind") != "assembled_board"
                    and str(r.get("specification_id") or rid) == spec_id):
                out.append({"candidate_id": r.get("candidate_id"),
                            "panel_id": str(r.get("panel_id") or "")})
    return out


def _approved_outputs(spec_id: str) -> list[str]:
    return [r["candidate_id"] for r in approved_outputs(spec_id)]


@writes
def unlock_spec(spec_id: str) -> dict:
    """Explicitly unlock an approved spec back to an editable DRAFT.

    Core promise enforced here: nothing upstream of an approval may change.
    A spec with APPROVED candidates or boards cannot be unlocked — that canon
    was approved against this exact spec hash. Reject that output first (an
    explicit, journaled act of destruction).

    The lock hash is journaled before removal, and candidates keep the
    spec_hash they were generated against, so provenance survives the unlock.
    Re-approving after edits mints a new hash."""
    spec = get_spec(spec_id)
    if spec is None:
        raise KeyError(spec_id)
    if not spec_locked(spec_id):
        raise ValueError(f"{spec_id} is not locked")
    approved = _approved_outputs(spec_id)
    if approved:
        raise PermissionError(
            f"{spec_id} has approved work ({', '.join(approved)}), so it can’t be "
            "unlocked. Withdraw that approval first if you want to change it.")
    locks = _load_locks()
    old = locks.pop(spec_id)
    _atomic_write_json(paths.SPEC_LOCKS, locks)
    spec["status"] = "DRAFT"
    _atomic_write_json(_spec_path(spec_id), spec)
    append_approval_log(
        f"SPECIFICATION {spec_id} UNLOCKED for editing — approval of "
        f"{old.get('approved_at', '?')} (hash {old.get('hash', '?')[:16]}…) is "
        "void; existing candidates keep the hash they were generated against.")
    return spec


# The fields that belong to the BOARD rather than to one panel. They ride
# into every panel's prompt, so they are exactly what an approval freezes
# — and this one list is both what a snapshot captures and what the gate
# protects, so the promise and the guard can never drift apart.
BOARD_LEVEL_FIELDS = (
    "subject", "board_type", "setting", "scene", "mode", "render_intent",
    "forbidden_elements", "canon_budget", "design_languages", "scene_lessons",
    "environments", "layout",
)


def approved_takes_by_panel(spec_id: str) -> dict[str, list[str]]:
    """panel_id → the approved candidate ids that freeze it."""
    out: dict[str, list[str]] = {}
    for r in _board_records(spec_id):
        if r.get("status") == "APPROVED":
            out.setdefault(str(r.get("panel_id", "")), []).append(
                str(r.get("candidate_id", "")))
    return out


def refuse_if_panel_approved(spec_id: str, panel_id: str, what: str) -> None:
    """The one gate of the one-breakdown model (user ruling 2026-08-16): a
    locked breakdown is edited in place, and the only thing that stops an
    edit is an approved take ON THAT PANEL.

    Withdrawing is the way through, NOT rejecting — a rejection is a
    judgement that rides into every future prompt for the panel, and
    wanting to change what the panel asks for is not that."""
    approved = approved_takes_by_panel(spec_id).get(panel_id, [])
    if approved:
        raise PermissionError(
            f"{panel_id} has an approved take ({', '.join(approved)}) made "
            f"from its current {what}. Withdraw that approval first to change "
            "it. The picture is kept.")


def refuse_if_any_panel_approved(spec_id: str, fields: list[str]) -> None:
    """Board-level fields lock the moment ANY panel is approved (user
    ruling 2026-08-16). They ride into every prompt, so letting them drift
    under an approved image would leave that image accounted for by a
    document it was never rendered from."""
    approved = approved_takes_by_panel(spec_id)
    if not approved:
        return
    who = ", ".join(f"{pid} ({', '.join(ids)})" for pid, ids in sorted(approved.items()))
    raise PermissionError(
        f"{', '.join(fields)} {'is' if len(fields) == 1 else 'are'} board-level "
        f"and every panel renders from it. {who} already approved against the "
        "current text, so it is frozen. Withdraw that approval to change it.")


def _refuse_carried(spec: dict, panel_id: str) -> None:
    """A panel carried by a revision's scope is read-only in that revision
    file forever — the stored scope is what the unit's panel floors trust,
    so it must always match what actually happened to the panels. The way
    to change a carried panel is a newer revision that declares it
    revised, or 'Add to revision' on the newest one."""
    scope = spec.get("revision_scope")
    if scope and panel_id in (scope.get("carried") or []):
        raise PermissionError(
            f"{panel_id} is carried read-only in "
            f"{spec.get('specification_id')} — it is not part of this "
            "revision. Use 'Add to revision' to change it.")


@writes
def amend_object_refs(spec_id: str, panel_id: str, obj: str,
                      exclude: list[str] | None = None,
                      include: list[str] | None = None) -> dict:
    """Say that a required object is NOT covered by a reference group, or
    take that back (user 2026-08-16: "I have reference for 'airlock hatch
    behind Sal' and it's green but the reference is wrong so I want to
    delete it").

    The app decides which plates cover an object by matching the object's
    wording against the group's name, and that match cannot read grammar:
    "airlock hatch behind Sal" names Sal because Sal is IN the phrase, even
    though the object is an airlock and Sal is only where it sits. Guessing
    harder is the wrong answer — a possessive, a preposition and a subject
    all look alike to a matcher. The right answer is that the production
    can overrule it, per object, and the overrule is remembered.

    Kept on the PANEL rather than in UI state: "this object is not about
    that plate" is a fact about the breakdown, it travels with the project,
    and it should survive a different browser."""
    spec = get_spec(spec_id)
    if spec is None:
        raise KeyError(spec_id)
    panel = next((p for p in spec.get("panels", []) if p.get("id") == panel_id), None)
    if panel is None:
        raise KeyError(f"{spec_id} has no panel {panel_id}")
    _refuse_carried(spec, panel_id)
    refuse_if_panel_approved(spec_id, panel_id, "object references")

    key = str(obj).strip()
    if not key:
        raise ValueError("which required object?")
    table = dict(panel.get("ref_exclusions") or {})
    now = {str(x) for x in (table.get(key) or [])}
    now |= {str(x) for x in (exclude or [])}
    now -= {str(x) for x in (include or [])}
    if now:
        table[key] = sorted(now)
    else:
        table.pop(key, None)
    if table:
        panel["ref_exclusions"] = table
    else:
        panel.pop("ref_exclusions", None)

    _atomic_write_json(_spec_path(spec_id), spec)
    if spec_locked(spec_id):
        from common import stable_hash
        locks = _load_locks()
        prev = locks.get(spec_id, {})
        locks[spec_id] = {**prev, "hash": stable_hash(spec), "amended_at": utcnow()}
        _atomic_write_json(paths.SPEC_LOCKS, locks)
    append_approval_log(
        f"SPECIFICATION {spec_id} panel {panel_id} object \"{key[:80]}\": "
        + (f"reference groups {', '.join(sorted(now))} ruled NOT its reference."
           if now else "reference match restored.")
        + " Affects which plates the panel offers and pre-ticks, never a take "
          "already rendered.")
    return {"panel_id": panel_id, "object": key, "excluded": sorted(now)}


@writes
def amend_panel_prompt(spec_id: str, panel_id: str, text: str) -> dict:
    """Save a hand-written prompt onto one panel, or clear it (empty text).

    The workbench could edit the compiled prompt for a single take but not
    keep it (user 2026-08-16: "I need to be able to Save the prompt once I
    edit it — explicit button"). A test run is one take; a correction the
    compile cannot express is a standing fact about the panel.

    This is the sharpest override in the app and it is deliberately loud:
    while a panel carries one, steps 01–04 STOP FEEDING ITS RENDER. Editing
    the camera or the required objects then changes nothing visible, which
    is exactly the silent trap the gate rules exist to prevent — so the
    saved text is stamped with the compile it replaced, and every surface
    that shows a step says the panel is off the compile.

    Same lock discipline as amend_panel_purpose: journaled, lock re-stamped,
    refused only where an APPROVED take already froze this panel."""
    spec = get_spec(spec_id)
    if spec is None:
        raise KeyError(spec_id)
    panel = next((p for p in spec.get("panels", []) if p.get("id") == panel_id), None)
    if panel is None:
        raise KeyError(f"{spec_id} has no panel {panel_id}")
    _refuse_carried(spec, panel_id)
    refuse_if_panel_approved(spec_id, panel_id, "prompt")

    body = str(text or "").strip()
    had = bool(str(panel.get("prompt_override", "")).strip())
    if body:
        # A prompt short enough to be an accident is not a prompt. The
        # compile runs to ~11k characters; a stray paste of one line would
        # silently strip the panel of its canon rules.
        if len(body) < 200:
            raise ValueError(
                "Your prompt replaces the whole automatic one: rules, camera and "
                f"references. This one is {len(body)} characters, which is too "
                "short. Change the automatic text instead of replacing it.")
        panel["prompt_override"] = body
        panel["prompt_override_at"] = utcnow()
    else:
        panel.pop("prompt_override", None)
        panel.pop("prompt_override_at", None)

    _atomic_write_json(_spec_path(spec_id), spec)
    if spec_locked(spec_id):
        from common import stable_hash  # scripts/common.py via paths sys.path hook
        locks = _load_locks()
        prev = locks.get(spec_id, {})
        locks[spec_id] = {**prev, "hash": stable_hash(spec), "amended_at": utcnow()}
        _atomic_write_json(paths.SPEC_LOCKS, locks)
    append_approval_log(
        f"SPECIFICATION {spec_id} panel {panel_id} "
        + (f"prompt SAVED by hand ({len(body)} characters) — steps 01–04 no "
           "longer compile this panel's render."
           if body else
           "saved prompt CLEARED — the panel compiles from steps 01–04 again.")
        + " Existing takes keep the prompt and hash they were generated against.")
    return {"panel_id": panel_id, "saved": bool(body),
            "was_saved": had, "chars": len(body)}


@writes
def amend_panel_refs(spec_id: str, panel_id: str, ref_ids: list) -> dict:
    """Remember which references a panel has picked.

    Until now the tick lived only in the open page. The generate call took
    `ref_ids` as a per-request parameter and nothing ever wrote them down,
    so rejecting a take, switching panel, or any redraw dropped the
    selection silently — and the next render went out without the
    reference the user had just chosen, which is precisely what happened
    to a tester's ship (first user test, 2026-08-23: he added "dark ship",
    ticked it, rejected the take, generated, and the take attached the
    palette and nothing else).

    Not journaled and no lock re-stamp, deliberately: picking a reference
    is not an amendment to the sheet's canon, it is how the user aims the
    next take. Only ids are stored — the reference library stays the one
    record of what a reference IS."""
    spec = get_spec(spec_id)
    if spec is None:
        raise KeyError(spec_id)
    panel = next((p for p in spec.get("panels", []) if p.get("id") == panel_id), None)
    if panel is None:
        raise KeyError(f"{spec_id} has no panel {panel_id}")
    clean, seen = [], set()
    for rid in ref_ids or []:
        rid = str(rid).strip()
        if rid and rid not in seen:
            seen.add(rid)
            clean.append(rid)
    panel["ref_ids"] = clean
    _atomic_write_json(_spec_path(spec_id), spec)
    return {"panel_id": panel_id, "ref_ids": clean}


def panel_refs(spec_id: str, panel_id: str) -> list | None:
    """The panel's remembered picks, or None if it has never chosen.

    None and [] are different answers and the difference matters: None
    means "fall back to the last take", [] means "the user deliberately
    unticked everything", and collapsing them would resurrect references
    the user had just removed.

    Filtered to references that still exist and are still APPROVED — a
    deleted or rejected one must not come back as a tick nobody can
    explain."""
    spec = get_spec(spec_id)
    if spec is None:
        return None
    panel = next((p for p in spec.get("panels", []) if p.get("id") == panel_id), None)
    if panel is None or "ref_ids" not in panel:
        return None
    live = {r["id"] for r in _load_refs() if r.get("status") == "APPROVED"}
    # "-REF-0012" is a location's picture the user turned off.
    return [rid for rid in (panel.get("ref_ids") or [])
            if rid.removeprefix("-") in live]


def panel_prompt_override(spec_id: str, panel_id: str) -> str:
    """The panel's saved prompt, or '' — one reader so the preview, the
    render and the state line can never disagree about what will be sent."""
    spec = get_spec(spec_id)
    if spec is None:
        return ""
    panel = next((p for p in spec.get("panels", []) if p.get("id") == panel_id), None)
    return str((panel or {}).get("prompt_override", "")).strip()


@writes
def amend_panel_purpose(spec_id: str, panel_id: str, purpose: str) -> dict:
    """Amend one panel's purpose — the brief that rides into its prompt —
    without unlocking the sheet (user 2026-08-08: a purpose that says
    "the three people" keeps painting three people; the fix belongs on
    the workbench, between takes).

    The lock's core promise survives because provenance is per-candidate:
    every take records the spec_hash it was generated against, so old
    takes keep the old hash, the lock re-stamps to the amended spec, and
    the amend itself is journaled. The one hard gate is the same as
    unlock's, scoped to this panel: an APPROVED take was approved against
    the old brief and freezes it."""
    spec = get_spec(spec_id)
    if spec is None:
        raise KeyError(spec_id)
    panel = next((p for p in spec.get("panels", []) if p.get("id") == panel_id), None)
    if panel is None:
        raise KeyError(f"{spec_id} has no panel {panel_id}")
    _refuse_carried(spec, panel_id)
    refuse_if_panel_approved(spec_id, panel_id, "purpose")
    if not str(purpose).strip() and not panel.get("required_objects"):
        # validation's own rule, held through the amend: a panel needs a
        # purpose or at least one required object, else nothing to render
        raise ValueError(
            f"{panel_id} has no required objects — its purpose is the only thing "
            "steering the render and cannot be emptied, only rewritten.")
    old_text = str(panel.get("purpose", ""))
    panel["purpose"] = str(purpose).strip()
    _atomic_write_json(_spec_path(spec_id), spec)
    if spec_locked(spec_id):
        from common import stable_hash  # scripts/common.py via paths sys.path hook
        locks = _load_locks()
        prev = locks.get(spec_id, {})
        locks[spec_id] = {**prev, "hash": stable_hash(spec), "amended_at": utcnow()}
        _atomic_write_json(paths.SPEC_LOCKS, locks)
        append_approval_log(
            f"SPECIFICATION {spec_id} panel {panel_id} purpose amended post-lock "
            f"(lock re-stamped {prev.get('hash', '?')[:16]}… → "
            f"{locks[spec_id]['hash'][:16]}…): \"{old_text[:120]}\" → "
            f"\"{panel['purpose'][:120]}\". Existing takes keep the hash they "
            "were generated against.")
    return {"spec_id": spec_id, "panel_id": panel_id, "purpose": panel["purpose"]}


def warm_all_references() -> int:
    """Build display variants for every reference (back-catalogue predates
    eager warming). References are smaller than 4K renders but the same
    on-demand-build cost applies to their first view. Best-effort; capped in
    imaging. Returns the count warmed."""
    warmed = 0
    for r in _load_refs():
        try:
            src = paths.REF_ORIGINALS / r.get("file", "")
            if src.exists():
                imaging.warm(src, lambda s, rid=r["id"]: _ref_variant_cache(rid, s))
                warmed += 1
        except Exception:
            pass
    return warmed


def camera_defaults() -> dict:
    """The production's default camera grammar — the default angle/tilt/lens/scale
    every panel inherits unless it sets its own. A production starts from
    CAMERA_BASELINE (Eye level · 24mm · Level · Wide, user 2026-08-10); stored
    values override. Its own file so it never races app_state's counter writes."""
    return {**CAMERA_BASELINE, **_read_json(paths.CAMERA_DEFAULTS, {})}


@writes
def save_camera_defaults(fields: dict) -> dict:
    """Replace the production camera default. Only known fields with valid enum
    values survive; empties clear. Returns the stored dict."""
    clean = _clean_camera_fields(fields)
    _atomic_write_json(paths.CAMERA_DEFAULTS, clean)
    return clean


# Per-panel render settings that are NOT camera axes but are set in the
# same place, between takes, under the same contract: journaled, lock
# re-stamped, refused once a take is approved (user, 2026-08-22 — "check
# that we can actually set it when rendering a panel, including None").
PANEL_GRAMMAR_FIELDS = ("cinematography", "camera_recipe", "camera_recipe_mods",
                        "camera_override")


def _clean_panel_grammar(fields: dict) -> dict:
    """Validate a panel's grammar override. Three states: absent/empty
    inherits the production's choice, NONE refuses it for this panel, and
    a key names one. An unknown key is refused rather than dropped — a
    silent drop would read on screen as "inherit" and render something the
    user did not ask for."""
    from . import cinematography
    out = {}
    if "cinematography" not in fields:
        return out
    v = str(fields.get("cinematography") or "").strip()
    if not v:
        out["cinematography"] = ""
        return out
    if v.upper() == cinematography.PANEL_NONE:
        out["cinematography"] = cinematography.PANEL_NONE
        return out
    if not any(st["key"] == v for st in cinematography.styles()):
        raise ValueError(f"unknown cinematography grammar: {v}")
    out["cinematography"] = v
    return out


def _clean_panel_recipe(fields: dict) -> dict:
    """Validate a panel's camera recipe and its modifier deltas (A2).

    Same three states as the grammar — absent inherits the grammar's
    default row, NONE refuses a framing for this panel, an ID names one —
    and the same refusal of unknown values rather than a silent drop.

    Modifiers are validated per axis against the document, because a
    delta naming a setting the document no longer defines would ride a
    prompt describing a camera move nobody can look up."""
    from . import camera_recipes as recipes
    out = {}
    if "camera_recipe" in fields:
        v = str(fields.get("camera_recipe") or "").strip()
        if not v:
            out["camera_recipe"] = ""
        elif v.upper() == recipes.PANEL_NONE:
            out["camera_recipe"] = recipes.PANEL_NONE
        elif recipes.by_key(v) is None:
            raise ValueError(f"unknown camera recipe: {v}")
        else:
            out["camera_recipe"] = v
    if "camera_recipe_mods" in fields:
        raw = fields.get("camera_recipe_mods") or {}
        if not isinstance(raw, dict):
            raise ValueError("camera_recipe_mods must be an object")
        axes = {a["key"]: {s["setting"] for s in a["settings"]}
                for a in recipes.axes()}
        clean = {}
        for k, v in raw.items():
            k, v = str(k).strip(), str(v or "").strip()
            if not v:
                continue
            if k not in axes:
                raise ValueError(f"unknown modifier axis: {k}")
            if v not in axes[k]:
                raise ValueError(f"unknown setting for {k}: {v}")
            clean[k] = v
        out["camera_recipe_mods"] = clean
    return out


@writes
def amend_panel_camera(spec_id: str, panel_id: str, fields: dict) -> dict:
    """Set a panel's camera (angle/orientation/tilt/lens/scale) from the
    workbench between takes, without unlocking. Same controlled-edit contract as
    amend_panel_purpose: an APPROVED take was composed at its camera and freezes
    it; otherwise the lock re-stamps and the change is journaled. A present field
    with an empty value clears it (back to the bible default).

    Setting one control by hand overrides the camera, and the other four stay
    where the framing had them. Leaving override clears what was set by hand."""
    from . import camera_recipes
    clean = _clean_camera_fields(fields)  # validates before any mutation
    clean.update(_clean_panel_grammar(fields))
    clean.update(_clean_panel_recipe(fields))
    spec = get_spec(spec_id)
    if spec is None:
        raise KeyError(spec_id)
    panel = next((p for p in spec.get("panels", []) if p.get("id") == panel_id), None)
    if panel is None:
        raise KeyError(f"{spec_id} has no panel {panel_id}")
    _refuse_carried(spec, panel_id)
    refuse_if_panel_approved(spec_id, panel_id, "camera")
    if "camera_override" in fields:
        clean["camera_override"] = bool(fields["camera_override"])
    elif any(clean.get(f) for f in CAMERA_FIELDS):
        if camera_recipes.resolve(panel):
            panel.update(camera_recipes.camera_for(panel))
        panel["camera_override"] = True
    if clean.get("camera_override") is False:
        panel["camera_override"] = False
        for field in camera_recipes.AXES_OF_OVERRIDE:
            panel.pop(field, None)
    for field in (*CAMERA_FIELDS, *PANEL_GRAMMAR_FIELDS):
        if clean.get("camera_override") is False and field in (
                "camera_override", *camera_recipes.AXES_OF_OVERRIDE):
            continue
        if field in fields:  # only touch fields the caller sent
            v = clean.get(field, "")
            if v:
                panel[field] = v
            else:
                panel.pop(field, None)
    _atomic_write_json(_spec_path(spec_id), spec)
    if spec_locked(spec_id):
        from common import stable_hash  # scripts/common.py via paths sys.path hook
        locks = _load_locks()
        prev = locks.get(spec_id, {})
        locks[spec_id] = {**prev, "hash": stable_hash(spec), "amended_at": utcnow()}
        _atomic_write_json(paths.SPEC_LOCKS, locks)
        append_approval_log(
            f"SPECIFICATION {spec_id} panel {panel_id} camera amended post-lock "
            f"(lock re-stamped {prev.get('hash', '?')[:16]}… → "
            f"{locks[spec_id]['hash'][:16]}…): {clean or 'cleared'}. Existing takes "
            "keep the hash they were generated against.")
    # The grammar is amended by this call and was missing from its answer,
    # so nothing that read the response could confirm what it had just set
    # (2026-08-24). Same shape of omission as every other "success reported
    # without confirmation" this month.
    # Modifier deltas are a dict; the rest are strings. Defaulting a dict
    # field to "" would hand the client a shape it has to test for.
    blank = {"camera_recipe_mods": {}, "camera_override": False}
    return {"spec_id": spec_id, "panel_id": panel_id,
            **{f: panel.get(f, blank.get(f, ""))
               for f in (*CAMERA_FIELDS, *PANEL_GRAMMAR_FIELDS)}}


@writes
def amend_panel_content(spec_id: str, panel_id: str,
                        add_required: list[str] | None = None,
                        add_forbidden: list[str] | None = None,
                        purpose_append: str = "",
                        source: str = "") -> dict:
    """Add required/forbidden content or extend the brief between takes —
    the correction-intake apply path (2026-08-13), same controlled-edit
    contract as amend_panel_camera: an APPROVED take freezes the panel;
    otherwise the lock re-stamps and the change is journaled, naming the
    rejection it was structured from. Additive only: nothing here removes
    or rewrites what the breakdown research established."""
    spec = get_spec(spec_id)
    if spec is None:
        raise KeyError(spec_id)
    panel = next((p for p in spec.get("panels", []) if p.get("id") == panel_id), None)
    if panel is None:
        raise KeyError(f"{spec_id} has no panel {panel_id}")
    _refuse_carried(spec, panel_id)
    refuse_if_panel_approved(spec_id, panel_id, "content")
    changed = []
    for key, items in (("required_objects", add_required or []),
                       ("forbidden_objects", add_forbidden or [])):
        have = {str(x).casefold() for x in panel.get(key, [])}
        for item in items:
            item = str(item).strip()
            if item and item.casefold() not in have:
                panel.setdefault(key, []).append(item)
                have.add(item.casefold())
                changed.append(f"{key.split('_')[0]} + \"{item[:60]}\"")
    extra = str(purpose_append or "").strip()
    if extra and extra.casefold() not in str(panel.get("purpose", "")).casefold():
        panel["purpose"] = (str(panel.get("purpose", "")).strip()
                            + (" — " if panel.get("purpose") else "") + extra)
        changed.append(f"purpose + \"{extra[:60]}\"")
    if not changed:
        return {"spec_id": spec_id, "panel_id": panel_id, "changed": []}
    _atomic_write_json(_spec_path(spec_id), spec)
    if spec_locked(spec_id):
        from common import stable_hash  # scripts/common.py via paths sys.path hook
        locks = _load_locks()
        prev = locks.get(spec_id, {})
        locks[spec_id] = {**prev, "hash": stable_hash(spec), "amended_at": utcnow()}
        _atomic_write_json(paths.SPEC_LOCKS, locks)
        append_approval_log(
            f"SPECIFICATION {spec_id} panel {panel_id} content amended post-lock "
            f"(lock re-stamped {prev.get('hash', '?')[:16]}… → "
            f"{locks[spec_id]['hash'][:16]}…): {'; '.join(changed)}"
            + (f" — structured from {source}'s rejection" if source else "")
            + ". Existing takes keep the hash they were generated against.")
    return {"spec_id": spec_id, "panel_id": panel_id, "changed": changed}


@writes
def add_panel(spec_id: str, title: str, purpose: str) -> dict:
    """Append a panel to a sheet from the panels workbench, without a full
    unlock (user 2026-08-09: adding a panel mid-generation otherwise meant
    unlocking the sheet, which is blocked once any take is approved).

    Append-only, so nothing upstream of an existing approval changes: the new
    panel starts as a work order, the lock re-stamps, and the add is journaled
    — the same controlled-edit contract as `amend_panel_purpose`. It lands at
    0% allocation; the assembly gate surfaces the imbalance to be balanced in
    the sheet editor, readable as state before it is hit."""
    spec = get_spec(spec_id)
    if spec is None:
        raise KeyError(spec_id)
    purpose = str(purpose).strip()
    if not purpose:
        # validation's rule, held at the door: a panel needs a purpose or a
        # required object, and the workbench add only offers the brief.
        raise ValueError(
            "a new panel needs a brief — it is the only thing steering its "
            "render until objects are added on the sheet.")
    panels = spec.setdefault("panels", [])
    # A deleted panel's takes keep its id. Handing that id out again would
    # show the old panel's pictures, and its approval, on the new one.
    existing = {str(p.get("id", "")).upper() for p in panels}
    existing |= panel_ids_with_takes(spec_id)
    n = 1
    while f"P{n:02d}" in existing:
        n += 1
    pid = f"P{n:02d}"
    panel = {
        "id": pid,
        "title": str(title).strip() or pid,
        "purpose": purpose,
        "required_objects": [],
        "forbidden_objects": [],
        "evidence": ["USER_DIRECTED"],
        "scale": "MEDIUM",
        "composition_role": "support",
    }
    panels.append(panel)
    spec.setdefault("layout", {}).setdefault("panels", []).append(
        {"id": pid, "allocation_percent": 0})
    # A panel born inside a scoped revision is by definition revised there
    # — record it so the unit's panel floors stay truthful.
    if spec.get("revision_scope"):
        rs = spec["revision_scope"]
        if pid not in (rs.get("revised") or []):
            rs["revised"] = list(rs.get("revised") or []) + [pid]
    _atomic_write_json(_spec_path(spec_id), spec)
    if spec_locked(spec_id):
        from common import stable_hash  # scripts/common.py via paths sys.path hook
        locks = _load_locks()
        prev = locks.get(spec_id, {})
        locks[spec_id] = {**prev, "hash": stable_hash(spec), "amended_at": utcnow()}
        _atomic_write_json(paths.SPEC_LOCKS, locks)
        append_approval_log(
            f"SPECIFICATION {spec_id} panel {pid} added post-lock (lock re-stamped "
            f"{prev.get('hash', '?')[:16]}… → {locks[spec_id]['hash'][:16]}…): "
            f"\"{panel['title'][:80]}\". Allocation 0% until balanced; existing "
            "takes keep the hash they were generated against.")
    return panel


@writes
def delete_spec(spec_id: str) -> dict:
    """Permanently delete a specification and its candidates. Canon guard: a
    spec with APPROVED candidates or boards cannot be deleted — that output is
    locked canon. The deletion is journaled in the approval log."""
    spec = get_spec(spec_id)
    if spec is None:
        raise KeyError(spec_id)

    # Units dismantle newest-first (2026-08-13): the base dir is shared —
    # it is R1's take dir AND holds the unit's board artifacts, keeps and
    # floor history — so a revision with later siblings must not fall.
    newer = [rid for rid in revisions.revisions_of(revisions.base_of(spec_id))
             if revisions.revision_of(rid) > revisions.revision_of(spec_id)]
    if newer:
        raise PermissionError(
            f"{spec_id} has later revisions ({', '.join(newer)}) — the "
            "unit's board history and carried panels feed from it. Delete "
            "the newest revision first.")

    board_dir = paths.BOARDS_DIR / spec_id
    records = _board_records(spec_id)
    approved = _approved_outputs(spec_id)
    if approved:
        raise PermissionError(
            f"{spec_id} has approved work ({', '.join(approved)}), so it can’t be "
            "deleted. Withdraw those approvals first.")

    n_images = len(list(board_dir.glob("*.png"))) if board_dir.exists() else 0
    locked = spec_locked(spec_id)
    if locked:
        locks = _load_locks()
        locks.pop(spec_id, None)
        _atomic_write_json(paths.SPEC_LOCKS, locks)
    from . import generate, locations, scene_images, scenes, sheet
    base = revisions.base_of(spec_id)
    if not [r for r in revisions.revisions_of(base) if r != spec_id]:
        # The next breakdown of this place gets the same name. It must not
        # start with this one's notes and board layout.
        generate.forget_feedback(base)
        sheet.forget_board(base)
    if board_dir.exists():
        shutil.rmtree(board_dir)
    _spec_path(spec_id).unlink()
    scenes.unlink(spec_id)
    locations.forget(spec_id)
    scene_images.delete(spec_id)
    append_approval_log(
        f"SPECIFICATION {spec_id} permanently deleted"
        + (" (was APPROVED/locked)" if locked else "")
        + f"; {len(records)} candidate record(s) and {n_images} image(s) removed.")
    return {"deleted": spec_id, "was_locked": locked,
            "candidates_removed": len(records), "images_removed": n_images}


@writes
def revise_spec(spec_id: str, revise_panels: list[str] | None = None) -> dict:
    """Clone a locked spec into the next revision as an editable DRAFT.

    revise_panels (user model 2026-08-13) declares WHICH panels the
    revision changes: those become editable; the rest are CARRIED —
    read-only in the clone, and their approvals keep feeding the unit's
    board (see app/revisions.py panel floors). None = all revised
    (legacy callers). Empty list = a layout-only revision. The scope is
    a canon-shaping declaration, so it is journaled."""
    spec = get_spec(spec_id)
    if spec is None:
        raise KeyError(spec_id)
    base = revisions.base_of(spec_id)
    revision = int(spec.get("revision", 1)) + 1
    new_id = f"{base}_R{revision}"
    p = _spec_path(new_id)
    if p.exists():
        raise FileExistsError(f"revision already exists: {new_id}")
    panel_ids = [str(x.get("id")) for x in spec.get("panels", [])]
    if revise_panels is None:
        revised = list(panel_ids)
    else:
        unknown = sorted(set(revise_panels) - set(panel_ids))
        if unknown:
            raise ValueError(
                f"unknown panel(s) for revision scope: {', '.join(unknown)}")
        revised = [pid for pid in panel_ids if pid in set(revise_panels)]
    carried = [pid for pid in panel_ids if pid not in set(revised)]
    clone = json.loads(json.dumps(spec))
    clone["specification_id"] = new_id
    clone["revision"] = revision
    clone["status"] = "DRAFT"
    clone["revised_from"] = {"specification_id": spec_id,
                             "locked": spec_locked(spec_id)}
    clone["revision_scope"] = {"revised": revised, "carried": carried}
    _atomic_write_json(p, clone)
    append_approval_log(
        f"SPECIFICATION {new_id} drafted from {spec_id} — revising: "
        f"{', '.join(revised) or 'layout only'}; carried read-only: "
        f"{', '.join(carried) or 'none'}.")
    return clone


@writes
def upgrade_revision_panel(spec_id: str, panel_id: str) -> dict:
    """'Add to revision' — a carried panel joins the revision. One-way,
    journaled: the stored scope is what the panel floors trust, so it only
    ever moves toward 'revised'.

    Works on a locked revision too: the Panels page only shows locked ones,
    and that is where the wish comes up. The panel's words do not change, so
    the lock is stamped again rather than opened. Only the newest revision:
    an older one's scope decides which takes the newer ones stand on."""
    spec = get_spec(spec_id)
    if spec is None:
        raise KeyError(spec_id)
    scope = spec.get("revision_scope")
    if not scope:
        raise ValueError(f"{spec_id} is not a revision — nothing to add to")
    if revisions.revisions_of(revisions.base_of(spec_id))[-1] != spec_id:
        raise ValueError("A newer revision exists. Add the panel there.")
    if panel_id in (scope.get("revised") or []):
        raise ValueError(f"{panel_id} is already being revised")
    if panel_id not in (scope.get("carried") or []):
        raise KeyError(f"{spec_id} has no carried panel {panel_id}")
    scope["carried"] = [p for p in scope["carried"] if p != panel_id]
    scope["revised"] = list(scope.get("revised") or []) + [panel_id]
    _atomic_write_json(_spec_path(spec_id), spec)
    if spec_locked(spec_id):
        from common import stable_hash  # scripts/common.py via paths sys.path hook
        locks = _load_locks()
        locks[spec_id] = {**locks.get(spec_id, {}), "hash": stable_hash(spec),
                          "amended_at": utcnow()}
        _atomic_write_json(paths.SPEC_LOCKS, locks)
    append_approval_log(
        f"SPECIFICATION {spec_id}: {panel_id} upgraded into the revision "
        "(carried → revised) — its board slot will ask for a new take.")
    return scope


def _carried_panel_violation(spec_id: str, incoming: dict) -> str | None:
    """The carried-panel contract: while a draft revision declares a
    scope, its carried panels must remain byte-identical to the source
    revision's. Returns a stated violation, or None."""
    stored = get_spec(spec_id) or {}
    scope = stored.get("revision_scope")
    if not scope or stored.get("status") == "APPROVED" or spec_locked(spec_id):
        return None
    source_id = str((stored.get("revised_from") or {})
                    .get("specification_id", ""))
    source = get_spec(source_id) or {}
    src_by_id = {str(p.get("id")): p for p in source.get("panels", [])}
    inc_by_id = {str(p.get("id")): p for p in incoming.get("panels", [])}
    for pid in scope.get("carried", []):
        if pid not in src_by_id:
            continue
        if pid not in inc_by_id:
            return (f"{pid} is carried read-only in this revision and cannot "
                    "be removed — use 'Add to revision' first")
        if (json.dumps(inc_by_id[pid], sort_keys=True)
                != json.dumps(src_by_id[pid], sort_keys=True)):
            return (f"{pid} is carried read-only in this revision — use "
                    "'Add to revision' to edit it")
    return None
