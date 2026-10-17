# CLAUDE.md — Production Stills App

## UI work

**UI work must follow `app/static/DESIGN_SYSTEM.md`. Read it before writing any
markup or CSS.**

The interface was redesigned in July 2026. Code that predates the redesign still
exists in places, and matching the style of surrounding code will reproduce the
problems the redesign fixed. If existing code conflicts with `DESIGN_SYSTEM.md`,
the design system wins — bring the old code forward rather than copying it.

**Every UI-touching change runs the `/design-verify` skill before it
commits** (`.claude/skills/design-verify/`): seeded env-clean headless
capture at the design width, mock comparison, the standing token
contracts (`tests/test_design_tokens.py` — extend them in the same commit
as the component), and for visual changes a capture sent to the user
BEFORE release. Delivered `*_SNIPPET.html` files are authoritative for
their element: transliterate (hex → existing token), never reinterpret,
delete when done.

**This applies to `storefront/` too** (ruled 2026-08-06). The store is a
separate design system, not an exempt one: its UI changes run the same
loop against `STORE_DESIGN_SYSTEM.md`, capture a booted storefront
instead of the app, and assert `storefront/tests/test_store_tokens.py`.
See the skill's store section for the recipe.

Two rules govern everything, both explained in full in that file:

1. **Amber (`--accent`) is a signal, not a decoration.** It marks the current
   pipeline stage, the one primary action in view, and focus. Nothing else.
2. **Courier carries machine data** — IDs, statuses, counts, timestamps, roles,
   hashes. Archivo carries hierarchy — headings, labels, prose.

Do not introduce a CSS framework, new fonts, new accent colors, gradients,
rounded corners, or emoji.

### Keeping the design system current — you own this

The user does not maintain these docs by hand. **You update them as part of the
work**, in the same commit as the feature. Do not ask permission and do not defer
it to a later pass.

**Most features need no new pattern.** A panel, a table, a badge, a gated button
— the design system already covers them. Reuse and ship.

**Every new feature is non-canon until Claude Design reviews it.** Whatever a
feature's UI is made of — a genuinely new pattern or pure reuse of canon
vocabulary — append a row for it to the `## Uncanonized patterns` table in
`app/static/DESIGN_SYSTEM.md` in the same commit: date, what it is, where it's
used, and what the designer should rule on (for pure-reuse features, note
"built from canon — review placement/copy only"). This applies to features from
design-handoff plans and user-directed changes alike; only the designer's
review moves a feature from that table into canon. ("Claude Design" = the
user's separate design-review Claude chat, which has this project folder
connected and delivers its rulings as `*_PLAN.md` files in the repo.
**Folder sync can resurrect retired plans** — before implementing any plan
or snippet file, check `docs/RETIRED_PLANS.md`; if listed, delete it again
rather than re-implementing. **And the inverse, ruled 2026-08-12: the
moment a plan file is implemented, DELETE it in the same commit and add
its row to the ledger** — a plan file left in the tree is a resurrection
waiting to happen. Partially implemented plans get trimmed to only their
un-built sections.)

**When a feature genuinely needs a pattern the design system doesn't cover,
additionally:**

1. Build the smallest thing that works, using existing tokens only.
2. Mark the CSS block `/* UNCANONIZED — <date> — <feature> */`.
3. Add a dated line to `## Changelog` at the bottom of that file.

The uncanonized table is a to-do list for a designer, not a permanent home. When
it reaches ~4 rows, tell the user in plain language that the UI has accumulated
patterns worth a design review: they open their design-review Claude chat with
this folder connected (re-syncing it so it sees the current files) and ask it to
review the Uncanonized table; it answers with a plan file to implement. Then
keep working — do not block on it.

**The store has the same cycle in its own file** (ruled 2026-08-06,
corrected same day). Store features land in `STORE_DESIGN_SYSTEM.md` →
`## Non-canon — awaiting review`, a table in the same structural position
as this app's, written in the same commit as the feature. **Do not log
store items only in that file's Changelog** — they were, and a design
review could not find them: a changelog is history, a table is a queue.
`RULED (...)` changelog entries record the answers as rows leave the
table. Same ~4-row trigger; the resulting plan implements against
`STORE_DESIGN_SYSTEM.md`, never the app's.

**Also update `DESIGN_SYSTEM.md` when you:** add or reorder a pipeline stage
(the nav band and its numbering are documented there), add a token, change a
gate, or retire a pattern. Keep edits surgical — amend the relevant section, add
a changelog line, and leave the rest alone.

**Direction is one-way.** The design system is upstream of the code. When they
disagree, the code is wrong. Never rewrite the design system to describe what the
code drifted into — the only legitimate reasons to change it are a deliberate new
pattern (logged as above) or an instruction from the user.

## Architecture

- FastAPI app (uvicorn, auto-reload) serving a **vanilla-JS single-page app** —
  no build step, no bundler, no npm. Edit the source files directly.
- `app/static/index.html` — shell, nav, and all view `<template>` elements.
- `app/static/app.js` — all view rendering and behavior.
- `app/static/styles.css` — the whole design system.
- `data/` — references, screenplay, sheets, boards, `settings.json` (API keys).
- `project_state/` — `approval_log.md` is the append-only approval record.

`app.js` generates markup against the class names in `styles.css`. **Do not
rename existing CSS classes** — the stylesheet deliberately preserves every one
of them so styling and behavior stay decoupled.

## Storefront & deployment

The repo holds **two apps**. `app/` is the internal production tool and is
never deployed. `storefront/` is the public sales site (the app itself is the
product — download license + cloud subscription via Stripe), deployed on
Railway with Root Directory `storefront`. Two references govern this, split by concern:
`docs/WEBAPP_GUIDE.md` (how the system works, development requirements,
tests — read before changing `storefront/` code; `agents/15_webapp_engineer.md`
defines the role) and `docs/DEPLOYMENT.md` (hosting, Stripe, env vars,
runbook — read before touching infra; `agents/14_devops_engineer.md`).
Update the governing doc in the same commit as any such change. Storefront
tests: `cd storefront && python -m unittest discover -s tests`.

Hard boundary: no imports across `app/` ↔ `storefront/`; nothing from
`data/` or `project_state/` is ever served publicly or packaged into a
release zip; secrets live only in Railway variables and local shells, never
in the repo. Store UI must follow `STORE_DESIGN_SYSTEM.md` (its own binding system:
imagery-as-argument, motion rules, trait-list pricing, stated gates,
profession vocabulary, the four sanctioned amber roles). It is a separate
surface — it does not add rows to the app DESIGN_SYSTEM.md's Uncanonized
table; store work logs `Non-canon:` Changelog entries in its own file and
runs `/design-verify` against the booted storefront (see "UI work").

## Product model

Strictly sequential: screenplay → art direction bible → breakdown sheet → lock →
panels → board. Later stages are gated on earlier ones (only a locked sheet can
generate panels; a board needs every panel approved).

Gates must be **readable as state before they are hit**, never surfaced only as
an error after the user acts. Show the disabled control, state the unmet
condition beside it, and link to where it gets resolved.

Renders are never upscaled. If a panel is smaller than its slot, flag it and
require regeneration.

**The user can change everything** (foundational, ruled 2026-10-16: "We will
provide the ability for a user to change EVERYTHING. That has to be a
foundational principle."). The app may generate anything on its own — the
world build fills Production Design without asking — but nothing it makes is
final. Every picture, word, choice and assignment it produces has a visible
way to be changed, redone or replaced by the user. Building a feature that
generates something means building the way to change it in the same commit.
A generated thing with no way to change it is a bug.

**Casting reflects the screenplay and the place** (ruled 2026-10-17: "You
are literally making everyone a white person ... This needs to be from census
data or other knowledge so race is represented realistically."). An image
engine given no heritage draws white, so silence is not neutral. Every
character carries a heritage: from the screenplay where it states or implies
it, otherwise cast as the story's time and place is really made up — mostly
its majority where it has one, never all one group unless the place truly is,
never a quota. `app/casting.py` does it before any portrait; the user can
change it. Any new path that renders a person must carry it.

## Two speeds — read the mode before you ship

`.claude/iteration.json` says whether we are iterating **locally** (fast,
nothing deploys, changes batch until told) or **online** (every change
runs the release chain). **Read it before any change to code** — context
gets compacted, that file does not. No file means online, which is the
safe default.

The `/iterate` skill (`.claude/skills/iterate/`) owns the switch, the
batching and the one-shot release chain. Two things never bend in either
mode: both suites stay green on every commit, and every UI-touching change
still logs its design-system row. Batching is about deploys, not about
lowering the bar.

**In local mode, NOTHING is pushed until the user says push** (ruled
2026-08-16, replacing an earlier carve-out). There is no category of
change that ships on Claude's own judgement — not a live-tenant fix, not
a migration, not a security fix. The earlier rule listed exceptions and
the exceptions got stretched: a fix the user reported while working
online was shipped, and a *feature* rode along in the same commit under
the same justification. Judging which changes are urgent enough to
deploy is not Claude's call to make.

Some changes genuinely cannot be proven locally — a boot migration, a
live-tenant fix, anything touching `storefront/` or billing. Those get
**built, tested, committed and named to the user as unproven**, at the
top of the pending list, with one line on what a deploy would settle.
The user decides when. If a push feels urgent, say so and wait.

## The dev key-guard — check this BEFORE diagnosing a credential

`.\dev.bat` sets `SCREENBOARD_NO_KEYS=1`, and `generate._no_keys()` honours
it by blanking every stored credential **for that process**. Credentials in the
**environment** go through `generate.env_key()`, which the same flag closes
(2026-10-16: before that, a server started with the flag but without
`dev.bat` still read a shell's `OPENAI_API_KEY` and sent real renders). The file is
never touched. A dev loop that can spend money on a mis-click is not a dev
loop, and `--keys` opts back in.

**The cost of this guard is that a fully configured install becomes
indistinguishable from an empty one**, and it has now produced the same
false diagnosis on three separate days (2026-08-16, 2026-08-31,
2026-09-01) — "my key is not saving", "it is not connecting to GPT auth
even though tests ok before". The key was saved every time.

**First move when a credential looks wrong — one command, no guessing:**

```bash
curl -s localhost:8080/api/state | grep -o '"keys_suppressed":[a-z]*'
```

`true` means the key is fine and this process is refusing to look at it.
Do not read the settings file, do not re-add the key, do not conclude the
save path is broken. Say so and offer `.\dev.bat --keys`.

### Every surface the guard changes

Fixing one of these is not fixing the symptom. The whole list:

| Surface | Reads | Shows when suppressed |
|---|---|---|
| Nav band stage locks | `any_credential` | 02–05 locked; 01 stays open (2026-09-01) |
| Lock popover sentence | `keys_suppressed` | "Your key is saved, but this dev session is hiding it" |
| Band stage chip | `any_credential` | `NO AI MODEL` |
| Settings page branch | `any_credential` **or** any `engines[*].suppressed` | the control panel, NOT the setup form |
| A credential row | `engines[pid].suppressed` | `KEY SAVED — HIDDEN BY THIS DEV SESSION` |
| Engine test badge | `last_test.stale` | `NO KEY HERE — LAST TEST <date>` |
| Status "do this next" | `any_credential` | falls through to the credential blocker |
| Screenplay upload form | `any_credential` | **file input disabled** |
| `POST /api/screenplay` | `any_credential` | **423** |

**Known open, ruled but not finished** (2026-09-01): the user amended the
2026-08-18 "whole pipeline waits" rule so stage 01 no longer locks —
uploading spends nothing, the READ spends. The tab opens; the last three
rows above still refuse the upload, so the stage is reachable and inert.
Finishing it means letting a draft land un-read, which is a product
decision the user has not made. Raise it; do not quietly change the 423.

### Verifying a fix to any of these

**Read the DOM, not the source.** A branch present in the served file is
not a branch that renders. On 2026-09-01 a row fix was reported as done on
the strength of `grep` finding it in `app.js` — and it never appeared,
because `anyCred` sends the whole page to a different renderer first.
`/design-verify` exists for this; at minimum, attach to the page and print
what the element actually says.

(And when attaching over CDP on this machine, pick the target whose URL
is the app — Edge's first `page` target is a sync dialog.)

## Testing — you own this

Two suites, both green before any push:

- **Product app:** `python -m unittest discover -s tests -v` at repo root —
  unit tests (bible section model, re-run merge, board layout, size rules,
  keyword derivation, project paths) plus functional API tests via
  TestClient (auth gate, projects lifecycle) against a throwaway home.
- **Storefront:** `cd storefront && python -m unittest discover -s tests -v`
  — fulfillment idempotency, Stripe-shaped objects, provisioning.

**Every new feature or bug fix updates or extends the unit and functional
tests for what it touched, in the same commit.** A bug that reached
production gets a regression test that reproduces it before the fix. Tests
never touch the real install — redirect `app.paths` to a temp home (see
`tests/test_app_api.py`) and inject fakes for external services (see
`storefront/tests/test_provisioner.py`).

## Autonomy

This project runs with permission prompts bypassed
(`.claude/settings.local.json` → `"defaultMode": "bypassPermissions"`,
gitignored — never ship it in the repo or a release zip). The user has
stated they never read confirmation modals; the prompts were pure
friction. Do not re-create that friction in text — act, don't ask. What
remains is judgment, not ceremony: for truly irreversible or
outward-facing actions (deleting user data, force-pushes, publishing,
spending real money), state what you're doing in one line as you do it,
and stop only when the evidence genuinely contradicts the request.

## Changes

Functionality is not to change as part of design or styling work. Keep existing
endpoints, actions, and data shapes intact unless a change is explicitly
requested.
