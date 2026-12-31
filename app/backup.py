"""Backing up, opening a backup, copying and deleting productions.

A backup is one zip of one project's whole home (data/, project_state/,
context/, project.json). Install-level settings (API keys) are NEVER
included — a backup is shareable creative work, not credentials. Restore
always creates a NEW project (never overwrites), with every archive member
validated against zip-slip before a byte is written.
"""
from __future__ import annotations

import datetime as dt
import errno
import io
import json
import re
import shutil
import time
import uuid
import zipfile
import zlib
from pathlib import Path

from . import paths, storage, store

# The size limit is the disk, never a fixed total: a 4 GB cap refused large
# productions' own backups (found 2026-12-29). What stays refused is an
# archive that unpacks to far more than pictures ever do: takes barely
# compress, so no real backup comes near this.
BOMB_RATIO = 200
BOMB_FLOOR = 1024 * 1024 * 1024

BACKUP_DIRS = ("data", "project_state", "context")


class BackupError(Exception):
    pass


class NoRoom(BackupError):
    """The disk cannot hold it. Nothing was written."""


class Busy(BackupError):
    """Takes are being made in that production."""


def _project_base(slug: str) -> Path:
    base = paths._project_base(slug)
    if not base.exists() or (slug and not (paths.PROJECTS_DIR / slug).is_dir()):
        raise KeyError(slug or "(root)")
    return base


# Pictures barely compress, and trying is most of the wait.
_STORED = {".png", ".jpg", ".jpeg", ".webp", ".zip", ".gif"}


def _files(base: Path) -> list[Path]:
    """What a backup of this production carries. Never its keys."""
    return [p for top in BACKUP_DIRS if (base / top).exists()
            for p in sorted((base / top).rglob("*"))
            if p.is_file() and p.relative_to(base).as_posix() != "data/settings.json"]


def _size(files: list[Path]) -> int:
    n = 0
    for p in files:
        try:
            n += p.stat().st_size
        except OSError:
            continue
    return n


def _write_zip(slug: str, dest: Path, tell=None, when: str = "") -> None:
    """The production as one zip at `dest`, whole or not at all. Read and
    written a piece at a time: a large one used to be built in memory.
    `when` is set on a backup for the user, never on a copy kept to put back."""
    base = _project_base(slug)
    files = _files(base)
    total = _size(files)
    _require_space(total)
    done = 0
    half = dest.with_name(dest.name + ".part")
    half.parent.mkdir(parents=True, exist_ok=True)
    try:
        with zipfile.ZipFile(half, "w", zipfile.ZIP_DEFLATED) as z:
            meta = _read_project_meta(base)
            meta["name"] = paths._project_name(base, slug or "main-project")
            if when:
                meta["backed_up_at"] = when
            z.writestr("project.json", json.dumps(meta, indent=2) + "\n")
            for p in files:
                try:
                    z.write(p, p.relative_to(base).as_posix(),
                            zipfile.ZIP_STORED if p.suffix.lower() in _STORED else None)
                    done += p.stat().st_size
                except FileNotFoundError:
                    continue   # deleted since the list was made
                if tell:
                    tell(done, total)
        half.replace(dest)
    except BaseException:
        half.unlink(missing_ok=True)
        raise


# Backups and uploads on their way through. On the same disk as the work, and
# emptied at every start.
def _transfer(name: str) -> Path:
    d = paths.HOME / ".transfer"
    d.mkdir(parents=True, exist_ok=True)
    return d / name


# What each backup being made has come to, for the page that asked for it.
_RUNS: dict[str, dict] = {}


def run_status(run: str) -> dict:
    return dict(_RUNS.get(run) or {"state": "none", "pct": 0, "error": ""})


def make_backup(slug: str, run: str = "") -> tuple[Path, str]:
    """Zip the production to a file: (where, the name to send it under). It is
    not the user's backup until all of it has been sent: see `sent`."""
    base = _project_base(slug)
    name = paths._project_name(base, slug or "main-project")
    now = {"state": "making", "pct": 0, "error": ""}
    if run:
        while len(_RUNS) > 20:
            _RUNS.pop(next(iter(_RUNS)))
        _RUNS[run] = now
    at = _transfer(f"backup-{uuid.uuid4().hex}.zip")
    try:
        _write_zip(slug, at, lambda done, total: now.update(
            pct=min(99, int(done * 100 / total)) if total else 99), store.utcnow())
    except BaseException as e:
        now.update(state="stopped", error=str(e) if isinstance(e, BackupError) else "")
        raise
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
    safe = re.sub(r"[^A-Za-z0-9._-]+", "-", name).strip("-") or "project"
    return at, f"screenboard-backup-{safe}-{stamp}.zip"


def sent(slug: str, at: Path, whole: bool, run: str = "") -> None:
    """The download is over. Only a whole one counts as a backup."""
    at.unlink(missing_ok=True)
    if whole:
        _record_backup(_project_base(slug))
    if run in _RUNS:
        _RUNS[run].update(state="done" if whole else "stopped", pct=100)


HELD_FOR = 6 * 3600


def hold(file) -> str:
    """Keep an uploaded backup on disk while its window is open, and answer
    with what to call it. Never read whole into memory."""
    token = uuid.uuid4().hex
    at = _transfer(f"upload-{token}.zip")
    # One whose page went away without saying so.
    for old in at.parent.glob("upload-*.zip"):
        try:
            if time.time() - old.stat().st_mtime > HELD_FOR:
                old.unlink()
        except OSError:   # in use, or gone already
            pass
    try:
        with at.open("wb") as out:
            shutil.copyfileobj(file, out, 1 << 20)
    except BaseException as e:
        at.unlink(missing_ok=True)
        if isinstance(e, OSError):
            raise NoRoom("There isn’t enough room for this. Nothing was changed.") from e
        raise
    return token


def held(token: str) -> Path:
    if re.fullmatch(r"[0-9a-f]{32}", str(token)):
        at = _transfer(f"upload-{token}.zip")
        if at.exists():
            return at
    raise BackupError("That file isn’t here any more. Choose it again.")


def release(token: str) -> None:
    try:
        held(token).unlink(missing_ok=True)
    except (BackupError, OSError):
        pass


def _read_project_meta(base: Path) -> dict:
    meta = base / "project.json"
    if meta.exists():
        try:
            return json.loads(meta.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def _record_backup(base: Path) -> None:
    try:
        meta = _read_project_meta(base)
        meta["last_backup_at"] = dt.datetime.now(dt.timezone.utc).isoformat(
            timespec="seconds")
        store._atomic_write_json(base / "project.json", meta)
    except Exception:
        pass


def last_backup_at(slug: str) -> str:
    try:
        return str(_read_project_meta(paths._project_base(slug))
                   .get("last_backup_at") or "")
    except Exception:
        return ""


def _safe_member(name: str) -> str:
    """Zip-slip guard: reject absolute paths, drive letters, backslashes,
    and any traversal component; only expected top-level dirs extract."""
    if "\\" in name or name.startswith("/") or ":" in name:
        raise BackupError(f"unsafe archive member: {name}")
    parts = name.split("/")
    if any(p in ("", ".", "..") for p in parts):
        raise BackupError(f"unsafe archive member: {name}")
    if parts[0] != "project.json" and parts[0] not in BACKUP_DIRS:
        raise BackupError(f"unexpected archive member: {name}")
    return name


def _require_space(need: int) -> None:
    """Refused before a byte is written. A volume that cannot be measured
    never blocks, as in storage.require_room."""
    need += storage.RENDER_HEADROOM
    free = storage.free_bytes()
    if free and free < need:
        raise NoRoom("There isn’t enough room for this. It needs "
                     f"{storage.human(need)} and {storage.human(free)} is free.")


def rendering(slug: str) -> str:
    """What is being made in this production now: "takes", "read" for its
    screenplay, or "". Asked of what already tracks each kind."""
    from . import (language_previews, locations, look_tests, scene_images,
                   the_read, world_build)
    with paths.pinned(slug):
        if the_read.running(slug):
            return "read"
        here = str(paths.DATA)
        build = world_build._running.get(slug)
        return "takes" if (
            store.drawing()
            or (build and build.is_alive())
            or look_tests._drawing()
            or any(k[0] == here for k in list(locations._running))
            or any(k[0] == here for k in list(language_previews._busy))
            or any(k[0] == str(paths.SCENE_IMAGES_DIR)
                   for k in list(scene_images._running))) else ""


def _refuse_while_rendering(slug: str) -> None:
    """A picture that lands after the swap would be filed in the imported
    work, under a number that work may already use. A read would be saved
    over the imported one."""
    doing = rendering(slug)
    if doing:
        name = paths._project_name(_project_base(slug), slug or "This production")
        if doing == "read":
            raise Busy(f"{name} is reading its screenplay. Wait for it to finish, then try again.")
        raise Busy(f"{name} is making takes. Wait for them to finish, then try again.")


def _open_archive(src: Path | bytes) -> zipfile.ZipFile:
    try:
        return zipfile.ZipFile(io.BytesIO(src) if isinstance(src, bytes) else src)
    except zipfile.BadZipFile as e:
        raise BackupError("that file is not a production backup zip") from e


def _validated_members(z: zipfile.ZipFile) -> list[zipfile.ZipInfo]:
    """Every member checked for zip-slip, and the total against the disk,
    before a single byte is written. Shared by restore (new project) and import (overwrite)
    so the two paths can never drift apart on safety."""
    total = 0
    members = []
    for info in z.infolist():
        if info.is_dir():
            continue
        _safe_member(info.filename)
        total += info.file_size
        members.append(info)
    if not members:
        raise BackupError("the archive is empty")
    if total > BOMB_FLOOR and total > BOMB_RATIO * z.fp.seek(0, io.SEEK_END):
        raise BackupError("that file unpacks to far more than a production "
                          "holds, so it was not opened")
    _require_space(total)
    return members


def _archive_meta(z: zipfile.ZipFile) -> dict:
    try:
        return json.loads(z.read("project.json").decode("utf-8"))
    except Exception:
        return {}


def _extract_members(z: zipfile.ZipFile, members: list[zipfile.ZipInfo],
                     staging: Path) -> None:
    """Every size was judged from the headers, so a member may not write
    more than its header declared."""
    for info in members:
        target = staging / info.filename
        # Belt and braces on top of _safe_member.
        if not target.resolve().is_relative_to(staging.resolve()):
            raise BackupError(f"unsafe archive member: {info.filename}")
        target.parent.mkdir(parents=True, exist_ok=True)
        written = 0
        try:
            with z.open(info) as src, target.open("wb") as out:
                while chunk := src.read(1 << 20):
                    written += len(chunk)
                    if written > info.file_size:
                        raise BackupError(
                            f"archive member exceeds its declared size: {info.filename}")
                    out.write(chunk)
        except (zipfile.BadZipFile, zlib.error, EOFError, RuntimeError) as e:
            raise BackupError("That backup is damaged. Nothing was changed.") from e


def _made_at(z: zipfile.ZipFile, meta: dict) -> str:
    """When this backup was made. One from before 2026-12-30 doesn't say, and
    its `last_backup_at` is the backup before it; the zip dates its own files."""
    if meta.get("backed_up_at"):
        return str(meta["backed_up_at"])
    try:
        return dt.datetime(*z.getinfo("project.json").date_time).astimezone(
            dt.timezone.utc).isoformat(timespec="seconds")
    except (KeyError, ValueError, OverflowError, OSError):
        return ""


def inspect_backup(src: Path | bytes) -> dict:
    """Read a backup zip and write NOTHING — what the archive holds, so an
    overwrite can be described accurately before it is confirmed rather
    than reported after it has happened."""
    with _open_archive(src) as z:
        members = _validated_members(z)
        meta = _archive_meta(z)
        size = z.fp.seek(0, io.SEEK_END)
        made = _made_at(z, meta)
    return {
        "name": str(meta.get("name") or "Unnamed production"),
        "created_at": str(meta.get("created_at") or ""),
        "backed_up_at": made,
        "files": len(members),
        "bytes": sum(m.file_size for m in members),
        "size": size,
        "counts": {top: sum(1 for m in members
                            if m.filename.startswith(f"{top}/"))
                   for top in BACKUP_DIRS},
    }


def _swap(base: Path, staging: Path, ready) -> None:
    """Put what `staging` holds in place of the production's own folders. By
    renames only, and a failure puts back what it moved, so a half-written
    production is never the result. If the app itself dies part way, `sweep`
    puts it back at the next start."""
    old = base / OLD
    if old.exists():
        shutil.rmtree(old)
    ready()   # a take may have started meanwhile
    old.mkdir(parents=True)
    (base / RUNNING).touch()
    moved: list[str] = []
    try:
        for top in BACKUP_DIRS:
            if (base / top).exists():
                (base / top).rename(old / top)
                moved.append(top)
            if (staging / top).exists():
                (staging / top).rename(base / top)
        # Never in a backup, so it is the one file that has to be carried.
        if (old / "data" / "settings.json").exists():
            (base / "data").mkdir(exist_ok=True)
            shutil.copy2(old / "data" / "settings.json", base / "data" / "settings.json")
    except BaseException as e:
        _undo_swap(base)
        if isinstance(e, OSError):
            raise BackupError("One of its files is in use. Nothing was changed. "
                              "Try again.") from e
        raise
    (base / RUNNING).unlink()   # from here on it is done, whatever is left
    shutil.rmtree(old, ignore_errors=True)


STAGING, OLD, RUNNING = ".import-staging", ".import-replaced", ".import-running"


def _undo_swap(base: Path) -> None:
    old = base / OLD
    for top in BACKUP_DIRS:
        if (old / top).exists():
            shutil.rmtree(base / top, ignore_errors=True)
            (old / top).rename(base / top)
    (base / RUNNING).unlink(missing_ok=True)
    shutil.rmtree(old, ignore_errors=True)


def _unpack(z: zipfile.ZipFile, members: list[zipfile.ZipInfo], base: Path) -> Path:
    staging = base / STAGING
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    _extract_members(z, members, staging)
    return staging


def _forget_what_was_read() -> None:
    from . import insights
    insights._text_cache.clear()


def import_into(slug: str, src: Path | bytes) -> dict:
    """Set an EXISTING production to the version a backup holds.

    It keeps its identity: name, slug, place on the shelf. What was there is
    packed beside it first, so it can be put back (`put_back`).
    """
    base = _project_base(slug)
    _refuse_while_rendering(slug)
    with _open_archive(src) as z:
        members = _validated_members(z)
        theirs = _archive_meta(z)
        source_name = str(theirs.get("name") or "Unnamed production")

        # Two imports inside one second must not collide: the second safety
        # zip is the one you want when the first import was the mistake.
        stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%S")
        safety = base / f"pre-import-{stamp}.zip"
        n = 2
        while safety.exists():
            safety = base / f"pre-import-{stamp}-{n}.zip"
            n += 1
        # Filling the disk to protect against an import is self-defeating, and
        # the import that follows needs room too.
        _require_space(_size(_files(base)) + sum(m.file_size for m in members))
        _write_zip(slug, safety)
        try:
            staging = _unpack(z, members, base)
            _swap(base, staging, lambda: _refuse_while_rendering(slug))
        except BaseException:
            safety.unlink(missing_ok=True)   # nothing was replaced
            raise
        finally:
            shutil.rmtree(base / STAGING, ignore_errors=True)

    meta = _read_project_meta(base)
    meta["name"] = paths._project_name(base, slug or "Untitled Production")
    meta["imported_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    meta["imported_from"] = source_name
    # The incoming content has never been backed up BY THIS PRODUCTION, and
    # the old stamp and cover described work that is no longer here.
    meta.pop("last_backup_at", None)
    meta.pop("cover", None)
    if theirs.get("cover"):
        meta["cover"] = theirs["cover"]
    store._atomic_write_json(base / "project.json", meta)

    # Only now. Pruned before the swap, an import that then failed had
    # already deleted the last good copy.
    _prune_safety_zips(base)
    _forget_what_was_read()
    return {"slug": slug, "name": meta["name"], "imported_from": source_name,
            "files": len(members), "safety_zip": safety.name}


def _kept(base: Path) -> list[Path]:
    """The copies taken before an import, oldest first. By mtime, NOT by
    name: two in one second are "…-120000.zip" and "…-120000-2.zip", and "-"
    sorts before "."."""
    return sorted(base.glob("pre-import-*.zip"), key=lambda z: z.stat().st_mtime)


def replaced_at(slug: str) -> str:
    """When it was last replaced, while it can still be put back."""
    base = paths._project_base(slug)
    zips = _kept(base)
    if not zips:
        return ""
    return str(_read_project_meta(base).get("imported_at")
               or dt.datetime.fromtimestamp(zips[-1].stat().st_mtime,
                                            dt.timezone.utc).isoformat(timespec="seconds"))


def put_back(slug: str) -> dict:
    """The production as it was before a backup replaced it: its files, its
    name and its backup date. The kept copy goes only once it is in place."""
    base = _project_base(slug)
    zips = _kept(base)
    if not zips:
        raise BackupError("There is nothing to put back.")
    _refuse_while_rendering(slug)
    with _open_archive(zips[-1]) as z:
        members = _validated_members(z)
        try:
            staging = _unpack(z, members, base)
            meta = _read_project_meta(staging)
            _swap(base, staging, lambda: _refuse_while_rendering(slug))
        finally:
            shutil.rmtree(base / STAGING, ignore_errors=True)
    store._atomic_write_json(base / "project.json", meta)
    for kept in zips:
        kept.unlink(missing_ok=True)
    _forget_what_was_read()
    return {"slug": slug, "name": str(meta.get("name") or slug)}


def _prune_safety_zips(base: Path, keep: int = 1) -> None:
    """Safety zips are insurance, not an archive — keep the newest ONE.

    Three full copies of a production on the same volume the production
    lives on is a lot of disk for insurance (user 2026-08-07, after a
    studio filled its volume). One copy, downloadable, is the useful
    amount; older ones go as soon as a newer one exists."""
    zips = _kept(base)
    for stale in zips[:-keep] if len(zips) > keep else []:
        stale.unlink(missing_ok=True)


def free_name(name: str) -> str:
    """`name`, or `name 2` when a production already has it."""
    taken = {p["name"].casefold() for p in paths.list_projects()}
    out, n = name, 2
    while out.casefold() in taken:
        out, n = f"{name} {n}", n + 1
    return out


def free_slug(name: str) -> str:
    """A folder for it. Letters outside a to z are fine in a name, never in
    an address."""
    base = re.sub(r"[^a-z0-9._-]+", "-", name.lower()).strip("-_.") or "production"
    slug, n = base, 2
    while (paths.PROJECTS_DIR / slug).exists():
        slug, n = f"{base}-{n}", n + 1
    return slug


def _settle(staging: Path, slug: str) -> None:
    staging.rename(paths.PROJECTS_DIR / slug)


def restore_backup(src: Path | bytes) -> dict:
    """Create a NEW production from a backup; returns {slug, name}. Nothing
    that exists is touched: a name already in use gets a number."""
    with _open_archive(src) as z:
        members = _validated_members(z)
        theirs = _archive_meta(z)
        name = free_name(str(theirs.get("name") or "Restored production"))
        slug = free_slug(name)
        # Built in a hidden folder and renamed into place, so a half-written
        # one never appears on the shelf.
        staging = paths.PROJECTS_DIR / f".restore-{slug}"
        if staging.exists():
            shutil.rmtree(staging)
        staging.mkdir(parents=True)
        try:
            _extract_members(z, members, staging)
            meta = _read_project_meta(staging)
            meta["name"] = name
            meta["restored_at"] = store.utcnow()
            meta.pop("backed_up_at", None)
            # The file it came from is its last backup.
            if made := _made_at(z, theirs):
                meta["last_backup_at"] = made
            store._atomic_write_json(staging / "project.json", meta)
            _settle(staging, slug)
        except BaseException:
            shutil.rmtree(staging, ignore_errors=True)
            raise
    return {"slug": slug, "name": name}


def duplicate(slug: str) -> dict:
    """Copy a production: what a backup would carry, never keys. Checked for
    room first, and hidden until it is whole."""
    src = _project_base(slug)
    files = _files(src)
    _require_space(_size(files))
    name = free_name(f"{paths._project_name(src, slug or 'Untitled Production')} copy")
    new = free_slug(name)
    staging = paths.PROJECTS_DIR / f".copy-{new}"
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    try:
        for p in files:
            to = staging / p.relative_to(src)
            to.parent.mkdir(parents=True, exist_ok=True)
            try:
                shutil.copy2(p, to)
            except FileNotFoundError:
                continue   # deleted since the list was made
        meta = {"name": name, "created_at": store.utcnow(),
                "duplicated_from": slug or "(root)"}
        if cover := _read_project_meta(src).get("cover"):
            meta["cover"] = cover
        store._atomic_write_json(staging / "project.json", meta)
        _settle(staging, new)
    except BaseException as e:
        shutil.rmtree(staging, ignore_errors=True)
        if isinstance(e, OSError) and e.errno == errno.ENOSPC:
            raise NoRoom("There isn’t enough room for this. Nothing was changed.") from e
        raise
    return {"slug": new, "name": name}


def delete(slug: str) -> None:
    """Gone from the shelf in one step, then from the disk, so a file in use
    cannot leave half a production behind."""
    base = _project_base(slug)
    _refuse_while_rendering(slug)
    if slug:
        gone = paths.PROJECTS_DIR / f".deleted-{slug}-{uuid.uuid4().hex[:6]}"
        try:
            base.rename(gone)
        except OSError as e:
            raise BackupError("One of its files is in use. Nothing was deleted. "
                              "Try again.") from e
        shutil.rmtree(gone, ignore_errors=True)
        return
    # The legacy root layout: its content, never HOME itself.
    for top in BACKUP_DIRS:
        if (base / top).exists():
            shutil.rmtree(base / top)
    (base / "project.json").unlink(missing_ok=True)
    for kept in _kept(base):
        kept.unlink(missing_ok=True)


def sweep() -> None:
    """At start, before anything is asked for: clear what a stopped app left
    half made, and finish undoing a replace it died in the middle of."""
    shutil.rmtree(paths.HOME / ".transfer", ignore_errors=True)
    if paths.PROJECTS_DIR.exists():
        for d in paths.PROJECTS_DIR.iterdir():
            if d.is_dir() and d.name.startswith((".restore-", ".copy-", ".deleted-")):
                shutil.rmtree(d, ignore_errors=True)
    for base in [paths.HOME, *(d for d in (paths.PROJECTS_DIR.iterdir()
                                           if paths.PROJECTS_DIR.exists() else ()) if d.is_dir())]:
        if (base / RUNNING).exists():
            _undo_swap(base)
        for left in (STAGING, OLD):
            shutil.rmtree(base / left, ignore_errors=True)
        for half in base.glob("pre-import-*.zip.part"):
            half.unlink(missing_ok=True)


def days_since_backup(slug: str) -> int | None:
    """None = never backed up; otherwise whole days since the last one."""
    stamp = last_backup_at(slug)
    if not stamp:
        return None
    try:
        then = dt.datetime.fromisoformat(stamp)
    except ValueError:
        return None
    return max(0, (dt.datetime.now(dt.timezone.utc) - then).days)
