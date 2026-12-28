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
approval-log entry naming the source rejection. The verbatim block and
the applied structure coexist until the director retires the former
(the existing Retire button; never auto-retired — prose can carry nuance
the deltas don't).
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

Return ONLY JSON:
{{"deltas": [
  {{"kind": "camera", "field": "camera_orientation", "value": "SIDE"}},
  {{"kind": "require", "value": "the hover jet exploding in a fireball"}},
  {{"kind": "forbid", "value": "an open flat horizon"}},
  {{"kind": "purpose_append", "value": "canyon walls rise close on both sides"}}
]}}
"""


def _coerce_deltas(draft: dict, panel: dict) -> list[dict]:
    """Enum-validate camera deltas, dedupe content against the panel's
    current lists (so a re-proposal after partial application stays
    clean), cap length and volume. Invalid rows drop silently — the
    worst outcome of a misparse is a bad PROPOSAL, never a bad spec."""
    have_req = {str(x).casefold() for x in panel.get("required_objects", [])}
    have_forb = {str(x).casefold() for x in panel.get("forbidden_objects", [])}
    purpose = str(panel.get("purpose", "")).casefold()
    out: list[dict] = []
    seen: set[tuple] = set()
    for d in (draft.get("deltas") or []):
        if not isinstance(d, dict) or len(out) >= MAX_DELTAS:
            break
        kind = str(d.get("kind", "")).strip()
        value = str(d.get("value", "")).strip()[:MAX_TEXT]
        if kind not in KINDS or not value:
            continue
        if kind == "camera":
            field = str(d.get("field", "")).strip()
            if field not in store.CAMERA_FIELDS:
                continue
            v = value.upper()
            if field == "camera_lens":
                v = generate._LEGACY_LENS.get(v, v)
            elif field == "scale":
                v = store.LEGACY_SCALE.get(v, v)
            if not store._camera_valid(field, v):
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

    settings = generate.load_settings()
    provider = str(provider or settings.get("narrative_provider")
                   or "openai").strip()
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

    intake = {
        "provider": provider, "model": model, "created_at": store.utcnow(),
        "deltas": _coerce_deltas(draft, panel), "dismissed": False,
    }
    if not _keep(spec_id, cand_id, reason, intake):
        intake["deltas"] = []
    return {"candidate_id": cand_id, **intake}


@store.writes
def apply(spec_id: str, cand_id: str, indices: list[int]) -> dict:
    """Apply the selected proposed deltas to the panel through the
    controlled-edit doors. PermissionError (approved take) propagates —
    that freeze is the point, not an obstacle. Applying answers the whole
    offer: what was left unticked was turned down."""
    record, words, _panel = _note(spec_id, cand_id)
    intake = record.get("correction_intake") or {}
    deltas = intake.get("deltas") or []
    picked = [deltas[i] for i in indices
              if isinstance(i, int) and 0 <= i < len(deltas)]
    if not picked:
        raise generate.GenerationError("no valid deltas selected")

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
    return {"candidate_id": cand_id, "applied": len(picked),
            "deltas": deltas}


@store.writes
def dismiss(spec_id: str, cand_id: str) -> dict:
    """An unwanted proposal stops being offered; the note and its verbatim
    carry are untouched."""
    record, words, _panel = _note(spec_id, cand_id)
    intake = record.get("correction_intake")
    if not intake:
        raise KeyError("no correction intake on this note")
    _keep(spec_id, cand_id, words, {**intake, "dismissed": True})
    return {"candidate_id": cand_id, "dismissed": True}
