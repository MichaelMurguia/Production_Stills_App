"""Correction intake — a rejection becomes structure, not just prose.

Found 2026-08-13 (CANYON_GRM_GT40_GETAWAY): a carried rejection asking
for a side view, a destroyed hover jet and enclosing canyon walls rode
the next prompt as one prose bullet and mostly lost. The verbatim
DIRECTOR'S CORRECTIONS block still carries (head and tail, see
generate.compile_panel_prompt) — this module additionally parses the
rejection into applicable deltas: camera axis changes, required/forbidden
content, a brief extension.

The model PROPOSES; the user APPLIES — never auto (the codebase's own
rule: the user, not the model, promotes weak evidence). A proposal lives
with the note it was read from (`correction_intake`): on the rejected
take's record, or on the note's own row (NOTE-0001) when it was not about
a rejected take (2026-12-28). One per note, replaced on re-propose. Applying routes every delta through
the existing controlled-edit contract: store.amend_panel_camera and
store.amend_panel_content — approved-take freeze, lock re-stamp,
approval-log entry naming the source rejection.

Answering an offer settles its note (Michael, 2026-12-30): what was ticked is
the panel's, what was not is gone, and the note stops being sent. `rest`, the
words no delta covers, goes on as a shorter note. The original is kept,
stopped, and can be used again. An offer nobody answers changes nothing.
"""
from __future__ import annotations

import json

from . import camera_recipes, generate, store
from .autofill import AutofillError, _draft, narrative_choices

KINDS = ("camera", "require", "forbid", "purpose_append")
MAX_DELTAS = 8
MAX_TEXT = 200


def _instructions(reason: str, panel: dict) -> str:
    vocab = []
    for field, allowed in store.CAMERA_FIELDS.items():
        if hasattr(allowed, "match"):
            vocab.append(f"- {field}: a focal length like 24MM")
        else:
            vocab.append(f"- {field}: {' | '.join(sorted(allowed))}")
    return f"""A film director looked at a rendered take of one panel and asked for this
change, verbatim:

{reason}

Translate the reason into STRUCTURED deltas for the panel's specification.
The panel currently has:
- purpose: {str(panel.get('purpose', '')).strip()}
- required content: {', '.join(str(x) for x in panel.get('required_objects', [])) or 'none'}
- forbidden content: {', '.join(str(x) for x in panel.get('forbidden_objects', [])) or 'none'}
- camera: {'  '.join(f"{f}={v}" for f, v in camera_recipes.camera_for(panel).items()) or 'inherited'}

Delta kinds:
- camera: set one camera axis. Values MUST come from exactly this vocabulary:
{chr(10).join(vocab)}
- require: content that MUST appear (one concrete noun phrase per delta).
- forbid: content that must NOT appear.
- purpose_append: one short clause extending the panel's brief.

Rules: extract only what the director actually said — do not invent,
generalise, or editorialise. Prefer a camera delta over prose whenever the
reason names an angle, view, distance or framing. A reason with no
structural content yields zero deltas; that is a valid answer.

"rest": whatever the director asked for that NO delta covers, in their own
words. Tone, mood, performance and light often belong here. Leave nothing out:
what is in neither a delta nor "rest" is lost. "" when the deltas cover it all.

Return ONLY JSON:
{{"deltas": [
  {{"kind": "camera", "field": "camera_orientation", "value": "SIDE"}},
  {{"kind": "require", "value": "the hover jet exploding in a fireball"}},
  {{"kind": "forbid", "value": "an open flat horizon"}},
  {{"kind": "purpose_append", "value": "canyon walls rise close on both sides"}}
], "rest": "make it feel hopeless"}}
"""


def _coerce_deltas(draft: dict, panel: dict, dropped: list | None = None) -> list[dict]:
    """Enum-validate camera deltas, dedupe content against the panel's
    current lists (so a re-proposal after partial application stays
    clean), cap length and volume. Invalid rows drop silently — the
    worst outcome of a misparse is a bad PROPOSAL, never a bad spec.
    `dropped` collects the words of the ones that could not be offered."""
    have_req = {str(x).casefold() for x in panel.get("required_objects", [])}
    have_forb = {str(x).casefold() for x in panel.get("forbidden_objects", [])}
    purpose = str(panel.get("purpose", "")).casefold()
    out: list[dict] = []
    seen: set[tuple] = set()
    lost = [] if dropped is None else dropped
    for d in (draft.get("deltas") or []):
        if not isinstance(d, dict):
            break
        kind = str(d.get("kind", "")).strip()
        value = str(d.get("value", "")).strip()[:MAX_TEXT]
        if not value:
            continue
        if kind not in KINDS or len(out) >= MAX_DELTAS:
            lost.append(value)
            continue
        if kind == "camera":
            field = str(d.get("field", "")).strip()
            if field not in store.CAMERA_FIELDS:
                lost.append(value)
                continue
            v = value.upper()
            if field == "camera_lens":
                v = generate._LEGACY_LENS.get(v, v)
            elif field == "scale":
                v = store.LEGACY_SCALE.get(v, v)
            if not store._camera_valid(field, v):
                lost.append(_said({"kind": kind, "field": field, "value": value}))
                continue
            if camera_recipes.camera_for(panel).get(field) == v:
                continue  # already set — nothing to propose
            key = ("camera", field)
            row = {"kind": "camera", "field": field, "value": v}
        else:
            low = value.casefold()
            if (kind == "require" and low in have_req) or \
               (kind == "forbid" and low in have_forb) or \
               (kind == "purpose_append" and low in purpose):
                continue
            key = (kind, low)
            row = {"kind": kind, "value": value}
        if key in seen:
            continue
        seen.add(key)
        out.append({**row, "applied": False})
    return out


def _said(d: dict) -> str:
    """One change, in words a prompt can carry."""
    if d["kind"] == "camera":
        name = d["field"].removeprefix("camera_").replace("_", " ")
        return f"Camera {name}: {d['value'].replace('_', ' ').lower()}"
    return {"require": "Must include: ", "forbid": "Must not include: "}.get(
        d["kind"], "") + d["value"]


def _rest(draft: dict, deltas: list[dict], dropped: list[str]) -> str:
    said = draft.get("rest")
    if deltas and not isinstance(said, str):
        # Without it, answering the offer could lose what the user asked for.
        raise AutofillError("the note was only partly read, so nothing is suggested")
    return ". ".join(x.strip().rstrip(".") for x in [str(said or ""), *dropped] if x.strip())


def _note(spec_id: str, source: str) -> tuple[dict, str, dict]:
    """The record a note is kept on, its words, and the panel it is about.
    `source` is a rejected take, or a note that stands on its own."""
    spec = store.get_spec(spec_id)
    if spec is None:
        raise KeyError(spec_id)
    record = generate.get_candidate(spec_id, source)
    if record is None:
        record = generate.archived_note(spec_id, source)
        if record is None:
            raise KeyError(source)
        words = str(record.get("reason", "")).strip()
    else:
        words = str(record.get("status_reason", "")).strip()
        if record.get("status") != "REJECTED" or not words:
            raise generate.GenerationError(f"There is no note on {source} to read.")
    panel = next((p for p in spec.get("panels", [])
                  if p.get("id") == record.get("panel_id")), None)
    if panel is None:
        raise KeyError(f"{spec_id} has no panel {record.get('panel_id')}")
    return record, words, panel


@store.writes
def _keep(spec_id: str, source: str, words: str, intake: dict) -> bool:
    """Save a proposal onto its note as the note is NOW. The model took its
    time: a note edited or undone meanwhile must not be written back, so
    the proposal is dropped instead."""
    try:
        record, now, _panel = _note(spec_id, source)
    except (KeyError, generate.GenerationError):
        return False
    if now != words:
        return False
    if "candidate_id" in record:
        record["correction_intake"] = intake
        store._atomic_write_json(
            generate._spec_board_dir(spec_id) / f"{source}.json", record)
    else:
        generate.set_archived_intake(spec_id, source, intake)
    return True


def propose(spec_id: str, cand_id: str, provider: str = "") -> dict:
    """Parse the note into proposed deltas and store them with it.
    Idempotent per note: re-proposing replaces. Zero deltas is a stated
    outcome (prose-only correction), not an error."""
    _record, reason, panel = _note(spec_id, cand_id)

    provider = str(provider or generate.narrative_default()).strip()
    if provider not in narrative_choices() and not (
            provider == "mock" and generate.mock_enabled()):
        raise AutofillError(
            f"provider must be one of {sorted(narrative_choices())}, "
            f"not: {provider}")

    if provider == "mock":
        from . import mockflow
        draft, model = mockflow.correction_deltas(reason, panel), mockflow.MODEL_NAME
    else:
        draft, model = _draft(provider, reason.encode("utf-8"), "text/plain",
                              _instructions(reason, panel))

    dropped: list[str] = []
    deltas = _coerce_deltas(draft, panel, dropped)
    intake = {
        "provider": provider, "model": model, "created_at": store.utcnow(),
        "deltas": deltas, "rest": _rest(draft, deltas, dropped), "dismissed": False,
    }
    if not _keep(spec_id, cand_id, reason, intake):
        intake["deltas"] = []
    return {"candidate_id": cand_id, **intake}


@store.writes
def apply(spec_id: str, cand_id: str, indices: list[int]) -> dict:
    """Apply the selected proposed deltas to the panel through the
    controlled-edit doors. PermissionError (approved take) propagates —
    that freeze is the point, not an obstacle. This answers the whole offer:
    the note stops being sent, and what was left unticked goes with it. No
    index at all leaves every change out."""
    record, words, panel = _note(spec_id, cand_id)
    intake = record.get("correction_intake") or {}
    deltas = intake.get("deltas") or []
    picked = [deltas[i] for i in indices
              if isinstance(i, int) and 0 <= i < len(deltas)]
    if not deltas or (indices and not picked):
        raise generate.GenerationError("no valid deltas selected")
    if intake.get("dismissed"):
        return {"candidate_id": cand_id, "applied": 0, "deltas": deltas}
    if "rest" not in intake:        # read before 2026-12-30
        raise generate.GenerationError(
            "These suggestions are out of date. Your note is still used.")

    camera = {d["field"]: d["value"] for d in picked if d["kind"] == "camera"}
    required = [d["value"] for d in picked if d["kind"] == "require"]
    forbidden = [d["value"] for d in picked if d["kind"] == "forbid"]
    extensions = [d["value"] for d in picked if d["kind"] == "purpose_append"]

    panel_id = str(record.get("panel_id", ""))
    if camera:
        store.amend_panel_camera(spec_id, panel_id, camera)
    if required or forbidden or extensions:
        store.amend_panel_content(spec_id, panel_id,
                                  add_required=required,
                                  add_forbidden=forbidden,
                                  purpose_append=" — ".join(extensions),
                                  source=cand_id)
    for d in picked:
        d["applied"] = True
    _keep(spec_id, cand_id, words, {**intake, "dismissed": True})
    rest = [intake["rest"]] if intake["rest"] else []
    if str(panel.get("prompt_override", "")).strip():
        # A saved prompt does not read the panel, only its notes.
        rest += [_said(d) for d in picked]
    # Stopped first: should the rest be the very same words, saying them
    # again turns the note back on.
    generate.retire_feedback(spec_id, cand_id, True)
    generate.archive_feedback(spec_id, panel_id, ". ".join(rest),
                              store.next_counter("note_counter", "NOTE") if rest else "",
                              noted_at=generate._note_date(record))
    return {"candidate_id": cand_id, "applied": len(picked),
            "deltas": deltas}
