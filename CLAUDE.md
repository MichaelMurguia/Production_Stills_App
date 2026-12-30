# CLAUDE.md — Production Stills App

## UI work

Updated 2026-12-27: Michael loosened the rules. `app/static/DESIGN_SYSTEM.md`
holds the app's tokens, type and components; the approved mock leads.

### The rules

1. **The mock leads.** Match its layout, order, words and feel. A few pixels either way is fine. Real data will differ, so adjust sensibly and carry on.
2. **The picture leads the screen.** It is the largest thing wherever there is one.
3. **Amber points.** Use it for where you are, the main action, and focus. When unsure, leave it out.
4. **Courier is the screenplay talking.** Everything the app says is Archivo, including IDs, counts and states.
5. **No letter smaller than 10px.** That means 19px for normal text and 15px for capitals.
6. **Readable contrast.** 4.5:1 for text, 3:1 for large text.
7. **Use the tokens first.** A one-off size, gap or shade is allowed when the tokens do not fit. If it appears a third time, make it a token.
8. **Few words.** Labels, states, errors and one-line help are fine. Paragraphs of instructions are not.
9. **Look before you say done.** Open what you changed at desktop and phone width, in each state it can be in.

Square corners, true greys and no decorative gradients are the house style. Treat them as the default, not as law.

### Still firm

These protect Michael's work, money and accounts. They do not loosen.

- Nothing is pushed or deployed until Michael says push.
- `app/PRODUCT_RULES.md` stays in force. In particular: saved work is never quietly replaced, a redraw keeps the picture it replaces, blocked actions say why before they are pressed, and every pop-up has an address.
- An approved take freezes its panel. The server refuses the change, not only the screen.
- Keys and settings files are never opened, printed or copied. `SCREENBOARD_NO_KEYS` stays on in development, so tests cost nothing.
- `.devhome/` is Michael's real work, not a test folder: The Beltminers in it is the master copy (ruled 2026-12-30). Never delete, reset or test on it, and never run `git clean -x` here. Test on a copy, with `SCREENBOARD_HOME` pointing elsewhere.
- Nothing from `data/` or `project_state/` goes into a release.
- Both test suites pass on every commit, and a fixed bug gets a test.

### Working with the design agent

A separate design agent designs; you implement. Its handoffs arrive as
`*_PLAN.md` files or bundles. Before implementing one, check
`docs/RETIRED_PLANS.md`: **folder sync can resurrect retired plans**, and a
listed one is deleted again, not rebuilt. When a plan is implemented,
delete it in the same commit and add its row to that ledger. A partly built
plan is trimmed to its un-built sections.

Note a new part in the design system only if other screens will reuse it.
`/design-verify` runs for new screens and big changes; for small ones, look
at the result at desktop and phone width.

### The storefront keeps its own rules

Store UI follows `STORE_DESIGN_SYSTEM.md`, never the app's system. Its
changes run `/design-verify` against a booted storefront and assert
`storefront/tests/test_store_tokens.py`. Store features land in
`STORE_DESIGN_SYSTEM.md` → `## Non-canon — awaiting review`, a table, in the
same commit as the feature. **Do not log store items only in that file's
Changelog**: a changelog is history, a table is a queue. `RULED (...)`
changelog entries record the answers as rows leave the table. At about four
rows, tell the user a store design review is worth having.

## Architecture

- FastAPI app (uvicorn, auto-reload) serving a **vanilla-JS single-page app** —
  no build step, no bundler, no npm. Edit the source files directly.
- `app/static/index.html` — shell, nav, and all view `<template>` elements.
- `app/static/app.js` — all view rendering and behavior.
- `app/static/styles.css` — the whole design system.
- `data/` — references, screenplay, sheets, boards, `settings.json` (API keys).
- `project_state/` — `approval_log.md` is the append-only approval record.

`app.js` generates markup against the class names in `styles.css`. Rename or
remove a class freely when rebuilding a screen, along with the code, tests and
tutorial steps that use it.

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

**The product's rules live in `app/PRODUCT_RULES.md`, which ships with the
app.** Read it before changing behaviour. A new product rule goes there, in
the same commit as the code that enforces it, naming that code — never only
here: this file is not part of a release (ruled 2026-10-17).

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

The full list of surfaces, and the open decision about stage 01, are in
`app/PRODUCT_RULES.md` → "The dev key-guard". Fixing one surface is not
fixing the symptom.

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
never touch the real install: every test file starts with `import
_isolated` (a throwaway home and no shell API keys; enforced by
`tests/test_isolation_guard.py`). Redirect `app.paths` per test on top (see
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
