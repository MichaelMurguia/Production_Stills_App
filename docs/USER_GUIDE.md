# Screenboard Studio — User Guide

*Working draft toward the full manual. Written 2026-07-29 (plan v3 UI);
core mechanics remain accurate, but the app has since gained productions
(multi-project), locked-stage gates, persistent UI state, structural
boards, cloud studios, provider connectors (one OpenRouter/fal
connection unlocks a model catalog; first run is a setup form), a
narrative role that runs on OpenAI, Gemini, Anthropic or OpenRouter,
and — 2026-08-10 — the **sheet grammar**: one renderer for boards, with
the **arrange room** inline on stage 05 (§8–§9; the standalone Lookbook
tool was rolled back 2026-08-12). See
[`INTENT.md`](INTENT.md) for the current shape and
[`ARCHITECTURE.md`](ARCHITECTURE.md) for the technicals.*

---

## 1. What this app is

Screenboard Studio builds **canon-locked art direction boards** for a
screenplay: native-4K production walls assembled from individually generated
panels, each panel justified by screenplay evidence and anchored to approved
reference images.

The failure mode it exists to prevent: image models **reinterpreting approved
work**. Once you approve something, the system makes drift structurally
difficult — approved specs are hash-locked, approved references have fixed
jurisdictions, every render re-anchors to approved canon instead of extending
an edit chain, and nothing is ever upscaled.

The engine is project-agnostic. Project content lives in the Art Direction
Bible and the data folder, not in code — *The Beltminers* is the proving
project.

You are the Production Designer. The app is your art department: it
researches, drafts, renders, and files paperwork — but **nothing becomes
canon without your approval**, and every approval is journaled.

## 2. The mental model

**The pipeline is strictly sequential** and the navigation band *is* the
pipeline:

> 01 SCREENPLAY → 02 PROD. DESIGN → 03 BREAKDOWNS → 04 PANELS → 05 BOARDS

Later stages are gated on earlier ones: only a saved Bible gives renders
their language; only a **locked** breakdown can generate panels; a
board assembles only from **approved** panels. Gates are always shown as
state (a disabled button with its reason beside it), never sprung as errors.

Core vocabulary:

| Term | Meaning |
|---|---|
| **Reference** | An image in the library with exactly one **role** — its jurisdiction. `CHARACTER_LIKENESS — JOHN STANNER` controls John's face and build, *not* his costume or lighting. References are PROVISIONAL until approved; approved ones are **canon anchors**. |
| **Style anchors** | The four-anchor shelf — **three movie parameters**: `WORLD_TEXTURE` (the world's condition — wear, patina, entropy), `COLOR_PALETTE` (the film's color language — hue, value key, saturation), `CINEMATOGRAPHY_STYLE` (light behaviour, lens, framing — never palette); and **one board parameter**: `BOARD_RENDERING_STYLE` (how boards are presented — medium only, nothing about the film). All four auto-attach to **every** generation, capped per role. `BOARD_LAYOUT_STYLE` is assembly grammar: it gates board assembly and never enters a panel render. |
| **Breakdown** (specification) | The brief you'd give a concept artist, written down and enforceable: subject, board type, slugline setting, scene paragraph, render intent, panels, forbidden elements, and the evidence ledger. Breakdowns are DRAFT until **approved & locked**. (Renamed from "breakdown sheet" 2026-08-10 — "sheet" now names exactly one thing, below.) |
| **Evidence ledger** | One row per visible object, saying why it may exist: the evidence class (screenplay-explicit → user-directed → weak inference), the cited quote or source, and a state — PASS renders, HOLD blocks the lock, REMOVE marks for removal. |
| **Spec hash** | Locking a breakdown mints a content hash. Every candidate records the hash it was generated against — the audit trail of *exactly what brief* produced *exactly what image*. |
| **Candidate / take** | A generated render. Always `CANDIDATE — UNAPPROVED` until you judge it. Rejected takes stay on file (dimmed) as a record, with your reason carried into future prompts as rejection feedback. |
| **Board** | The assembled 4K wall. Itself a candidate needing your approval; once approved it can be promoted to a `SCENE_REFERENCE` so future renders anchor to it. Since 2026-08-10 a board is a **sheet** with the `BOARD` archetype — one layout mechanism under everything. |
| **Sheet** | The board's presentation record: approved takes arranged on one page — masthead, blocks of slots, canon footer. Arranged in the **arrange room** (§9), inline on stage 05. |
| **Lessons** | Standing project-wide rules (Settings on the Production Design page) injected into every prompt. Rejection reasons feed panel-scoped feedback automatically. |
| **Prohibited inventions** | The never-render list, seeded from rejection history, enforced on every board. Shown on Status. |

## 3. Reading the screen

**Header** — project name, two **engine dots** (credentials only: filled
green = key saved, blue = environment variable, hollow = none; never a fake
"connected"), and the tools: **Status · Reference · Productions
· Settings**. Tools are not stages — the band condenses while one is open.

**Every page is a shareable address** (2026-08-12). The URL always names
what you're looking at, and pasting one lands anyone (after sign-in)
exactly there: `/screenplay`, `/production-design`,
`/breakdowns/SPEC-0001`, `/panels/SPEC-0001` (add `/P03` to land on one
panel), `/boards/SPEC-0001`, `/boards/SPEC-0001/arrange` (the arrange
room open), `/boards/SPEC-0001/BOARD-0002` (a completed board), plus
`/reference`, `/productions`, `/settings`. Back/forward walk your steps.

**The band** — five stages, each cell showing a live status subline
("2 locked · 1 draft", "11 approved of 26"). The top border tells you where
things stand: **green** complete, **amber** the current stage (the one you're
viewing, otherwise the work frontier), **red** carrying a blocker, grey not
reached. The `HERE` chip marks the stage you're standing in. Every stage opens
at any time; one with nothing in it yet is simply empty.

**Status** (the landing page) — leads with **DO THIS NEXT**: the single next
action, which is always the first blocker when anything blocks. Below it,
the **Blocking** list — every obstacle as a row with a kind badge and a
resolving jump:

| Kind | Meaning | Resolve |
|---|---|---|
| `HOLD` | Required objects on a draft breakdown lack PASS evidence rows | Review the breakdown's ledger |
**DO THIS NEXT names the stage you are on.** Blockers are ranked by the
stage they block, and the lead is the earliest one you can actually act on
— a stage 05 need never becomes the verb while stage 02 is unfinished,
because the later thing is usually produced by the earlier one. Blockers
beyond that point stay listed under BLOCKING, where they are true and
useful, without pulling you out of sequence. A missing credential is the
exception that always leads: it blocks every stage at once.

| `GAP` | A missing input — no screenplay, no approved Master Board, a subject with no approved reference | Add the missing piece |
| `KEY` | No usable credential for an AI role — the research passes, or renders, or both, cannot run at all | Connect an engine in Settings → AI & engines |
| `SIZE` | An approved render is smaller than its board slot | Regenerate larger — never upscaled |
| `CITE` | A cited quote no longer exists in the current screenplay draft | Review the flagged rows |

The sidebar carries library counts, the **Recent** feed (from the activity
log, newest first), and the prohibited-inventions chips.

## 4. Stage 01 — Screenplay

The root dependency gets its own room.

- **The coverage table** ("what the script gave us"): every location the
  deterministic slugline parser found, with scene count and a **detail
  meter** — four segments; green segments show how much the script actually
  describes; a single amber segment means *thin* — a breakdown here will
  lean on inference, and inference is budgeted. Locations already covered by
  a breakdown show its LOCKED/DRAFT chip (with a held-row count when
  evidence blocks the lock); uncovered ones offer **Create breakdown**,
  which jumps to
  Breakdowns with the location pre-filled.
- **While the read runs** ("reading the draft"): the read takes minutes,
  and stage 01 now shows it happening. A **scene ladder** lists every
  slugline the local parser found, each bar filling as its scene is read;
  the scene's **own lines** sit beside it, set as screenplay; and a ticker
  states what the parse noticed — `VERA speaks in 16 of 24 scenes —
  probably a lead`, `GT40 appears in 4 scenes — the draft shouts it`.
  Everything on this panel is **counted from your file**, never guessed.
  Three phases run left to right: **PARSE** (local, instant), **MODEL**
  (one call — it reports no per-scene progress, and the panel says so
  rather than inventing a bar), and **FOUND**, which names the design
  languages and subject count and offers → Prod. Design. Leaving stage 01
  and coming back does not lose it.
  *(Owner installs can replay this without calling a model: Settings →
  Debug tools → **Preview the read on stage 01**. Same parse, same
  animation, no spend — it stops at a `previewed` phase that says plainly
  no model was called.)*
- **The file card**: size, SHA-256, upload time, and what the read produced.
  **Downstream of this file**: design languages, breakdowns, cited evidence
  rows, approved panels — everything hanging off this exact draft.
- **Replacing the draft**: upload a new file any time. Approved work is
  never invalidated. Instead, every quoted citation on every breakdown is
  **re-searched in the new text**; quotes that vanish surface as CITE
  blockers and in the Broken Citations panel here — for *your* review.
  Nothing is auto-corrected; locked breakdowns are immutable by canon rule.

Accepted formats: PDF, FDX, Fountain, TXT, HTML. (PDF text extraction is used for
the coverage map and citation check; an image-only PDF disables those two
features but nothing else.)

**The cinematography grammar is a default, not a decree.** Stage 02 picks
one for the production; any panel can then name a different grammar or
refuse one entirely (`Grammar` in the panel's camera row: *— production
default —*, *None — no grammar*, or one of the eight). Every take records which grammar it rendered under and where that choice
came from — the production or the panel.

**One button runs the Bible**, at the top of the section, and its label is
always the next thing to do: **Create Art Direction Bible** writes it from
the anchors, the scan and the cast *and saves it*, so stage 03 unlocks from
that one press. After that it reads **Edit** — which unlocks the text and
becomes **Save** — and a **Regenerate** button appears beside it. Escape
discards an edit; saving without changing anything just re-locks. A saved
Bible is read-only until you press Edit, and regenerating replaces it
permanently, so it asks first.

## 5. Stage 02 — Production Design

Six steps produce the **Art Direction Bible** — the locked lookbook every
render obeys. Each step's header badge states where it stands.

1. **Style reference images** — the four anchors in two groups (THE MOVIE:
   World Texture · Color Palette · Cinematography; THE BOARDS: Board
   Rendering Style), one column per role, each stating its jurisdiction
   (`CONTROLS … / NEVER …`). Files upload approved. Board *layout* is not
   here — it belongs to Assembly, where real panels exist.
2. **Read the screenplay** — the read presents as a reveal: a summary strip
   (counts link to their sections), then the project's **design languages**
   (distinct visual cultures: factions, eras, technology families) and
   **environments** (the physical worlds panels live in — palette, light,
   atmosphere; locations group under them). A second self-check pass hunts
   for named factions no language covers — its finds arrive as `PROPOSED`
   (dashed chips/cards) for you to CONFIRM or DROP; nothing enters the
   Bible unconfirmed. Open questions are answerable rows — answers ride
   into the Bible draft with the interview. The analysis locks after a
   successful run; re-running keeps everything you've confirmed and never
   touches answered questions or cast subjects.
3. **Cast the film** — the door into the library's SUBJECTS shelf. The
   screenplay read proposes uncast characters, vehicles, and props; casting
   one creates its card in Reference and carries the screenplay's identity
   text into every prompt it appears in. Photos uploaded into a card enter
   the library approved under the card's role (e.g. `VEHICLE_GEOMETRY —
   GT40`). The step badge reads `n CAST · m UNCAST`.
4. **Interview** — touchstones, medium, palette, never-list. Blanks come
   back marked (PROPOSED).
5. **Draft & review** — the model writes the Bible in the app's section
   schema; you edit and save. Saving increments the **REV** counter shown on
   the editor and the band.
6. **Model Test** — the same brief to every engine; pick a default.
   The brief is the saved Bible, so a Bible that disagrees with your
   rendering style would come back in the wrong medium. Changing the
   rendering style rewrites the Bible's Rendering Language section to
   match — you do not have to re-draft it, and nothing else in the
   Bible is touched. If you edit that section by hand back onto a
   different medium, the Bible panel says so rather than overruling
   you, and the Model Test refuses instead of spending a render on
   the contradiction.

The Bible is data-driven: any non-system `##` section is a design language;
a `Keywords:` line sets its auto-match triggers. Environments live as `###`
entries under the `## Environments` section. Sheets carry an explicit
**Art direction scope** choosing which design languages and scene lessons
apply — keyword inference is only the fallback — plus **one environment**
per breakdown (a board lives somewhere; its entry injects between languages and
lessons, and the sheet's own ATMOSPHERE wins where they overlap). The
`PROMPT WILL CARRY` line under the scope is the live receipt. The Bible's
Drift Prevention Rule is enforced on the prose rewriter, which acts as the
Art Direction Guardian.

### Camera grammar — the production's default shot language

At the top of the **Look interview** sits the **Camera grammar** bar: four
dropdowns that set the camera every panel is shot with unless it says otherwise.

- **Angle** — Eye level · Low (looks up, makes the subject powerful) · High
  (looks down, makes it small) · Bird's-eye (top-down) · Worm's-eye (straight up).
- **Lens** — a focal length: 18 · 24 · 35 · 50 · 85 · 135 mm, or **Custom…** to
  type any focal length. Wide lenses exaggerate depth and space; long lenses
  compress it and isolate the subject.
- **Tilt** — Level, or Dutch (a deliberately tilted, unsettled horizon).
- **Shot** — how much fills the frame: Aerial · Extreme wide · Wide · Medium ·
  Close · Extreme close · Macro · Micro.

A new production starts at **Eye level · 24 mm · Level · Wide**. Change any
dropdown and it saves immediately — the app writes a proper cinematography
directive into every render prompt from then on, and it is stated to **override
the framing of any reference image** you attach (references still control who and
what and the medium — never the camera).

**Overriding per shot.** Every panel inherits this grammar but can set its own:
on the **breakdown sheet** each panel row has the same four dropdowns (leave one
"— from bible —" to inherit), and in the **Panels** workbench you can change a
panel's camera **between takes** — it re-stamps the lock and the next take is shot
that way. A panel with an approved take is frozen (reject it first to reframe).

### The four style anchors, and where their vocabularies come from

Three of the four anchors offer a **catalogue** as well as free text —
World Texture (5), Cinematography (8) and Rendering Style (9). Those
catalogues are **documents**, not app code:

| anchor | its library |
|---|---|
| World Texture | [`docs/WORLD_TEXTURE_STYLES.md`](WORLD_TEXTURE_STYLES.md) |
| Cinematography | [`docs/CINEMATOGRAPHY_STYLES.md`](CINEMATOGRAPHY_STYLES.md) |
| Rendering Style | [`docs/RENDERING_STYLES.md`](RENDERING_STYLES.md) |

Edit one of those files and the picker changes — no code involved. Each
style carries a key question, a description, an operating principle, its
visual mechanics, an image-model prompt and an avoid list; **Read the
grammar** on any card opens the whole entry. Picking one writes its
directive into the anchor, and the Bible drafter is handed the *full*
entry — every mechanic and the avoid list, fenced into the sections that
anchor feeds.

Colour Palette has no catalogue on purpose: swatches are proposed **from**
the Bible rather than chosen before it.

### When a palette repeats itself

Every design language should own its own colour, and the Bible is asked to
say so in a `Color identity` line per language. When the proposals come
back they are **measured** — in CIE Lab, not by eye — and if the languages
turn out to share a palette the strip says so:

> `OVERLAP` 23 of 27 colours repeat across the 4 design languages — this is
> one palette relabelled, not one palette per language

It reports rather than blocks — the proposals are still there to approve — and it can be dismissed once you have read it.
The usual cause is a Bible whose design languages never named a colour, so
the palette pass had nothing to tell them apart by — regenerating the
Bible is the fix, not regenerating the swatches.

## 6. Stage 03 — Breakdowns

**Two doors, one section.** *Break it down for me* reads the screenplay;
*Blank sheet* makes an empty sheet you fill yourself. They are different
acts, so amber marks the one that does the work.

In the reading door, **What should I get?** is also the search. Type
`terra` and it lists every Terra Nova place with its scene count, then the
individual scenes; `terra bridge` narrows to the one. Every word you type
has to appear somewhere in the heading or its location, in any order.

**Picking one leaves the title in the field and nothing else.** The line
under it says what was saved — `SCENE SAVED · LINE 2857` — and a
new row appears in the place of *Or paste a section*: **The scene**, with
`READ EXACTLY — LINE 2857` beside it and the brief the scan will use.
That brief is a starting point, not a verdict: edit it to ask for
something narrower and the saved scene stays put.

**Scan Screenplay** then reads exactly that scene rather than working out
which scene your words meant. Picking a *location* saves no line — a
location is several scenes and the board covers all of them — so it says
`MATCHED BY NAME` instead.

Two rows stand at the top of the results:

- **None** — drops the selection. The field empties and *Or paste a
  section* comes back.
- **Paste a section** — hands the door over to the paste box and takes
  the search out of play. Empty the box again to come back.

They are there because a selection hides the paste row, so the list is the
only way to reach it once you have chosen something.

Typing over the title drops the saved scene, and the brief with it: the
title is the reference, and typing means you are searching again. If you
replace the screenplay after picking, the scan says so and asks you to
search again rather than reading whatever now sits at that line. If
nothing matches what you typed, nothing is said — it is a perfectly good
brief, and Scan Screenplay reads the screenplay for it the old way.

**Or paste a section** is the alternative, not an addition: filling one
makes the other unavailable, because a pasted section *replaces* the
screenplay rather than adding to it. The submit says which one it is about
to do, and a selection takes that row's place entirely. **Panels to include** names them one per line, or leave it empty
and the content decides.

**Drafting.** Describe the board ("Charlie's cabin — the workshop scenes
with the GT40") and **Run breakdown**: the research pass reads the whole
screenplay and drafts the breakdown — panels, objects, and an evidence ledger
where **every claim cites its source** and unknowns are left honest (HOLD).
Or create a blank breakdown and write it yourself. Two modes:
`CANON_EXTRACTION` (official board — strict evidence, tight weak-inference
budget) and `DESIGN_EXPLORATION` (the screenplay is silent; pitch options —
everything is proposed-not-canon until you promote a winner).

**The editor.** Three sections — *Identity* (subject, mode, board type,
canvas), *Setting* (the slugline: INT/EXT, location, time of day,
atmosphere — fields follow the board type), *Direction* (the scene
paragraph, render intent, forbidden elements, weak-inference budget) — then
panels and the ledger.

**Board types** govern slugline discipline: SCENE (one scene, one hour for
all panels), LOCATION (a place across times — light chosen per panel),
ASSET (no slugline; neutral presentation), LIGHTING_STUDY (derived,
geometry-locked), MASTER (presentation grammar).

**Panels.** Each answers one production question (its Purpose), carries
required/forbidden objects and a board-allocation %. Adding a required
object auto-creates its `USER_DIRECTED / PASS` ledger row; green chips mean
reference material exists for that object. The cast picker adds subjects
directly.

**The ledger** reads `ID · Object · Source · Cited evidence · State`.
HOLD rows carry a blue left edge, REMOVE red; non-PASS rows tint darker.
Auto-fill deliberately marks weak inferences HOLD — **the model may not
promote its own guesses**. Read the citation; if you agree, set PASS
yourself (you are the evidence: `USER_DIRECTED`).

**The lock gate.** While anything would fail approval, a `CANNOT LOCK`
strip under the title lists each failing condition — required objects
lacking a PASS row (missing, HOLD, and REMOVE all block), allocation ≠
100%, empty citations, weak budget exceeded — with **Jump to first ↓**, and
**Approve & lock** stays disabled. These are the same rules the server
enforces; the strip just tells you before the button does.

**After locking**: a panel with an approved take is frozen; the others can
still be edited and saved. **Unlock & edit** voids the approval (journaled) — and is refused while any
approved candidate or board depends on the breakdown. **Delete** removes a breakdown
and all its takes, with the same canon guard.

## 7. Stage 04 — Panels: the judging room

Pick a locked breakdown; the room has three regions.

**Left rail** — the breakdown block (LOCKED · CAN GENERATE), the panel list with
latest-take thumbnails and a readiness mark per panel: green dot = approved
take ready · amber count = takes exist, none approved · red `SIZE` = the
approved take is too small for its slot · `—` = no takes. Below: the
DERIVED entry (palette & materials) and the pointer to assembly.

**Center — the stage.** The panel's question on top (with its allocation %,
role, and aspect), then the **staged take** at full width. Under it:

- the status chip, and the primary actions — **Reject** (asks your reason;
  it is recorded verbatim and carried into this panel's future prompts),
  **→ Reference** (disabled until the take is approved), and **Approve
  panel** — deliberately the only amber on the screen.
- the ghost row — **Repair region**, **Crop → reference** (approved takes
  only; crops enter the library as approved canon), **→ Light study**
  (approved only), and **Delete forever** (rejected takes only).
- warnings, the rejection reason if any, and the model-notes/rewritten
  prompt under a disclosure.

**The takes filmstrip** — every take for this panel; rejected ones dim
(image only) with the reason on hover; click any thumb to stage it. The
purge button (delete all rejected, forever) lives here.

**The generation bench** — model / size / aspect selects, **Preview prompt**
(the exact compiled prompt, free), **Draft prose** (GPT-5.6 rewrites the
spec into editable render prose; *Generate from this prose* sends your
edited text verbatim and archives it with the candidate), and **Generate
candidate** — deliberately *not* amber; approval keeps that budget. Style
anchors auto-attach; subject reference groups pre-check when they match the
panel's required objects; the Courier counter tracks the 14-image limit.

**Right rail — provenance of the staged take.** THIS RENDER (model, pixel
size, run time, spec hash), ANCHORED TO (the exact references attached),
COMPILED PROMPT (excerpt, with Full), and CARRIED REJECTIONS — this panel's
rejected takes and your reasons, i.e. what the next prompt already knows.

### Region repair (M7)

**Repair region** opens the take full-screen: paint over the area to fix,
describe the change, and pick the engine. **Either way, only your painted
region can actually change**: the engine supplies a patch, and the app
composites it into the original image — every pixel outside your paint is
carried over from the source bit-identical, so provider re-encoding can
never add noise to the rest of the frame (this was the confirmed source of
the white-dot/crackle artifacts). The engines are simply different painters
for the patch:

- **GPT Image 2 — masked patch**: paints from a true mask.
- **Gemini — guided patch**: paints from a magenta-highlighted guide copy —
  a different hand when one engine keeps failing on a detail.

The result is a **new take** in the strip (`kind: repair`); the original is
untouched. Subject identities mentioned in your instruction are injected
into the repair prompt automatically.

## 8. Stage 05 — Boards: assembly

Stage 05 **judges whether a scene is ready**; how the board is *presented*
is arranged in the **arrange room** (§9), which opens inline on this same
page. The division (ruled 2026-08-10, rehomed 2026-08-12): readiness is a
judgement about the work; presentation is a judgement about the audience.
Stage 05 keeps both, in two panels of one page — the room never grows a
second opinion about whether a panel is big enough.

**The slot map** shows the exact assembler geometry on a true 4K canvas
before you spend anything: each slot with its panel ID, allocation, and a
verdict — `OK` · `UNAPPROVED` · `TOO SMALL` (the approved render would need
upscaling, which never happens — regenerate larger) · `NO CANDIDATE`. The
title and canon blocks are marked APP-DRAWN: all board typography is drawn
by the app, never by the model.

**Arrange this board** (the one door, beside Assemble) switches the page
into **arrange mode**: the readiness map hands over to the arrange room —
one board on screen, never two. The room works on this scene's own
`BOARD` sheet — created on first use from the current slot map, then
always the same sheet — with slots filled by each panel's **latest
approved take**. **Done arranging** (or the room's Close) brings the map
back; every change was already saved.

**Assemble 4K board** enables when every slot reads OK. Canvas choices: 4K
UHD, DCI-flavor wide, print-leaning. The board renders through the same
engine as every sheet (the `INK` style — matted panels on near-black),
so what you compose is what exports. The result is a BOARD CANDIDATE —
judge it like any take; approve it, then **→ Reference** promotes it as a
`SCENE_REFERENCE` and future renders anchor to it. That is how consistency
tightens over time without drifting.

**Derived panels** (from the judging room's rail): **Derive palette** —
dominant colors *measured* from the approved panels' pixels, no AI, zero
drift; **Derive materials** — a generated close-up strip whose only allowed
sources are the board's own approved panels. Both land as candidates; both
can join the board as a bottom strip.

## 9. The arrange room

> The standalone **Lookbook** tool (shelf, sheet archetypes, styles,
> block tray, lookbook PDF sets) was rolled back on 2026-08-12 — it was
> too big and too separate from the board work. What survives is this
> room: the same composer machinery, scoped to a scene's board and
> opened **inline on stage 05** by **Arrange this board**. Any sheets or
> lookbooks made before the rollback stay on disk untouched.

The room never changes canon: it shows approved takes; the takes, the
breakdowns and the references are never touched. The board is direct
manipulation — tiles are the real takes, ghosted so the chrome stays
readable — and there is no save button: **every change saves** (the
structure commits whole; the server maps it to stored geometry).

- **Drag a tile's edges or corners to resize** — its neighbors give and
  take space proportionally, in realtime. Edges land on a 24×12 grid;
  corner drags click through the film ratios (`2.39:1 · 16:9 · 4:3 ·
  1:1` and the take's own). Hold `Alt` for free-hand.
- **Drag a tile's middle to move it** — the rest of the board takes its
  post-drop positions live, with a dashed amber ghost marking the
  landing slot. **Drop on another tile to split it**: its left/right
  thirds put you beside it, its top/bottom thirds stack you with it.
  The thin bands between rows make a new row. `Esc` cancels.
- **Claim arrows** — hover a tile and an arrow sits at each edge's
  midpoint; hovering it outlines the territory a claim would take, and
  **clicking cuts through the next panel**: the edge extends to that
  neighbor's far edge and only that neighbor re-homes (into its nearest
  neighbor). Click again to keep walking toward the canvas. Expansion
  displaces, never destroys.
- **Trash and +** — the trash benches a panel off the board (the take
  is untouched); every tile's `+` docks a benched panel next to it, and
  the corner `+` returns one as a bottom row.
- **Crop** (the tile's crop chip) opens the **whole plate** with the
  crop box sitting on the region the panel currently displays, the
  outside dimmed, and a live ON THE PANEL preview beside it. The
  **HAND** icon slides the window from anywhere; the **CROP** icon
  edits the box — edges resize, inside moves, outside draws fresh,
  film-ratio chips apply. The frame never rotates; the image moves
  inside it.
- **A crop is framing intent, not a prison** — when a frame changes
  shape, the displayed window re-derives for the new aspect, growing
  back out toward the full plate. A deliberate slot-shaped zoom is
  honored exactly and still gates; `SHORT — PLATE SHOWS…` fires only
  when the plate itself runs out of pixels.
- **Gutter and readouts** — the gutter slider sets the board's breathing
  space (a sheet property, honored by exports); READOUTS toggles the
  per-frame pixel figures.
- **The pixel gate reads while you drag** — grow a frame past its
  take's native pixels and it hatches `SHORT` under your hand.
- **Style…** — an arranged board can carry a **presentation look**.
  The picker shows this board actually rendered three ways: **INK —
  none** (the bare working sheet), **Art Board** (parchment, serif
  masthead with the breakdown's render intent as a tagline, the slots'
  annotations handwritten on the images, a palette swatch strip from
  the approved design languages, an atmosphere slug line) and **Tech
  Design** (near-black, mono, keylined panels with registration ticks
  and panel ids, a spec table column, material reference chips, a
  compact hex row). Each look has option checkboxes; Apply saves it.
  **The room always works in INK** — the look dresses previews, export
  and the assembled board only, and everything it shows is pulled live
  from canon at render time, so an approved swatch added tomorrow is
  on tomorrow's export. **Dress is additive**: the page grows to hold
  the bands and column, and your arranged panels keep their exact
  pixels and crops — what you framed in the room is what exports, and
  the pixel verdicts never change because a style was applied. Material
  chips never upscale: a small source is skipped with a warning, never
  stretched, and never blocks export.

**The export gate** — one list, every kind of unready stated before a
pixel is spent: `SLOT_PIXELS` (a take short of the pixels its size
needs — regenerate larger or crop less), `SLOT_APPROVAL` (a placed take
lost its approval — approve it again on the workbench), `TYPE_FLOOR`
(type would set under the medium's floor). While anything is listed,
export is disabled and the gate below the board states every item.
**Export PNG** and **Export PDF** are the two doors.

## 10. Reference — one library, three shelves

There is **one reference library**, organized by *when an image rides
along*, not how it arrived:

- **STYLE** — rides along on every render, automatically.
- **SUBJECTS** — rides along when its subject appears on a panel. The cast
  cards ARE this shelf; Production Design step 3 ("Cast the film") is the
  door that fills it. Uncast screenplay proposals appear here as dashed
  cards until you cast them.
- **SCENES** — rides along when a board covers its scene: promoted takes,
  light studies, environment crops.

A search field filters every shelf; status counts sit top-right; **+ Add
reference** opens the intake dialog. Each reference card states its
jurisdiction as one block — `CONTROLS face · hair · build` in green, `NOT
costume · light · lens` in red — plus usage: `AUTO-ATTACHED · ALL RENDERS`
for style anchors, `USED IN n RENDERS` otherwise.

Approve → canon anchor. **Reject quarantines the file from the pipeline**
(it physically moves to quarantine and can never be attached) — and
**Reinstate** returns it to provisional review; the card shows the rejection
date and reason meanwhile. Delete is forever and journaled. **Crop** any
approved image to harvest a region as a new narrow-role reference.

## 11. Settings

- **Engines & keys** — a card per engine: Gemini (`gemini-3-pro-image`),
  OpenAI (`gpt-image-2`), and the **ChatGPT pipeline** (GPT-5.6 rewrites the
  spec into render prose under zero-invention rules, then calls the same
  image model ChatGPT uses — runs on the OpenAI key, no separate
  credential). Status chips are honest: CONNECTED appears only after *your*
  Test passed, otherwise KEY SET / ENV VAR / NO KEY; LAST TEST shows
  PASS/FAIL and when. Note: OpenAI flags output above 2560×1440 as
  experimental — prefer Gemini for 4K.
- **Default engine** — GEMINI / GPT IMAGE 2 / PIPELINE; pre-selected in
  every Model dropdown, always overridable per render.
- **Tutorials** *(owner installs only)* — the tutorial CMS. See §11a.
- The footer states the privacy facts: everything lives in `data/`; the
  approval record is `project_state/approval_log.md`; nothing leaves the
  machine except generation calls.

## 11a. Walkthroughs (2026-08-17)

*The whole arrival flow — login, naming your first production, credentials, and where this walkthrough sits among them — is `docs/FIRST_RUN.md`.*

**What you see as a user.** A new production with no screenplay starts a
short walkthrough: what the studio does, how the band works, where engine
credentials live, and then it hands you the real upload control and waits
while you use it. It runs **once per install** — finish it, skip it, or
close the tab mid-way and it resumes where you stopped. Esc ends it at any
point. A release can also raise a one-step note pointing at whatever
changed.

Nothing about it is a video or a recording: every step points at the actual
control on the actual screen, and the highlighted control stays clickable.

**Seeing one again.** Settings → Tutorials → **Forget** on a row, or
**Forget every tutorial on this install**. Forgetting touches nothing but
which walkthroughs you have seen.

**Writing them** *(owner installs only)*. Settings → **Tutorials** is a
small CMS: a trigger, then steps, each pointing at a named control and
optionally waiting for a real action before moving on. Preview runs what
is in the editor without recording anything. On a git checkout, saving
writes the copy that ships — commit and push and every studio gets it.
Full reference: `docs/TUTORIALS.md`.

## 12. Canon guarantees enforced in code

- Unsupported objects can never pass validation (`unsupported_max` = 0).
- Approved references have locked roles; rejected ones are quarantined on
  disk.
- Approved sheets are hash-locked; candidates record the hash they were
  generated against.
- **The upstream promise**: nothing upstream of an approval can change. A
  breakdown with approved candidates or boards refuses unlock and deletion; to
  edit anyway, create a revision or first reject that output (an explicit,
  journaled act of destruction).
- Renders are never upscaled — a too-small panel is flagged, not stretched.
- Citation re-checks report; they never mutate a breakdown.
- Every approval, rejection, and deletion is journaled
  (`project_state/approval_log.md`, `rejection_history.md`).

## 13. Where everything lives

| Path | Contents |
|---|---|
| `data/references/` | Library originals, thumbnails, quarantine, index |
| `data/screenplay/` | The current draft |
| `data/specs/` | Breakdown JSON + `locks.json` |
| `data/boards/<SPEC>/` | Candidates (`CAND-*.png/json`) and boards (`BOARD-*`) |
| `data/sheets/` | Board sheet JSON (`SH-*.json`) + per-sheet `export/` |
| `data/lookbooks/` | Pre-rollback lookbook JSON (`LB-*.json`) — inert since 2026-08-12, kept on disk |
| `data/settings.json` | API keys, default engine, engine test results |
| `data/subjects.json` | Cast & subject title cards |
| `data/wizard_analysis.json` | The screenplay read |
| `data/activity_log.jsonl` | The flight recorder — every mutating action, rejection reason, and error, timestamped (secrets redacted) |
| `data/citation_report.json` | Latest citation re-check |
| `context/01_ART_DIRECTION_BIBLE.md` | The Bible (also editable in-app) |
| `project_state/` | Approval log, rejection history, prohibited inventions |

The command-line validators in `scripts/` are the same code the app calls.

## 14. Recipes

**Start a new project** — Upload the screenplay (01) → wizard steps 1–6
(02) → draft and lock the first breakdown (03) → generate and judge (04) →
assemble (05) → approve the board and promote it to a reference.

**Fight a wrong detail** (e.g. the GT40) — Reject with a *specific* reason
(it feeds the next prompt) → attach tighter geometry references →
regenerate; if the frame is right but the detail is wrong, **Repair region**
and try the other engine when one keeps failing → the winning take gets
approved and its crop harvested as a reference so the fight never repeats.

**New screenplay draft** — Upload on 01; read the toast; review any broken
citations; decide per row whether the breakdown still holds.

**Same brief, different painters** — Lock once, generate the same panel with
each engine, compare in the filmstrip; every take records its model.

**A presentable board** — Approve panels (04) → **Arrange this board**
(05) → swap, crop and resize takes in the arrange room until the page
reads right → Export PNG for screens, Export PDF for the meeting.

**Lighting study** — Approve a panel → **→ Light study** → a geometry-locked
draft breakdown appears on 03 with one panel per approved atmosphere → trim,
lock, generate. Same place, same camera — only the light changes.

## 15. FAQ

**Why can't I generate?** Only locked breakdowns generate. The
CANNOT-LOCK strip on the breakdown lists exactly what's missing.

**Why is a row on HOLD?** Auto-fill refuses to promote its own guesses.
Read the citation; if you agree, set PASS yourself.

**What does a render cost?** Each is a paid API call on your key — rejected
takes cost the same as approved ones. That is why validation runs *before*
generation, and why the slot map exists.

**2K or 4K?** Iterate at 2K; regenerate final picks at 4K. Hero slots suit
4:3/3:2; strips suit 16:9/21:9. The slot map tells you when a take is too
small for its slot.

**Can I rearrange a board without touching the locked breakdown?** Yes —
**Arrange this board** on stage 05 opens the composer on the scene's own
BOARD sheet. Presentation, not canon; the breakdown is never touched.

**Why is Export disabled on my sheet?** The panel under the sheet lists
every reason — a caption under the legibility floor at this size, an
empty slot, or a take short of pixels. Fix any of the three or take the
recommended size.

**Where does my rejection reason go?** Onto the take's record, into the
rejection history, and into the panel's future prompts as rejection
feedback. Write it like a note to a concept artist.

**Does anything leave my machine?** Only generation/analysis calls to the
provider whose key you saved. Everything else is local files you can read.
