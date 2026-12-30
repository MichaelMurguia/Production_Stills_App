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
their language, and a new breakdown needs one; only a **locked** breakdown can generate panels; a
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
| **Take** | A picture made for a panel. It is **To review** until you approve or reject it. Rejected takes are kept, dimmed, until you delete them. Your notes go with every new take. |
| **Board** | The assembled 4K wall. Itself a candidate needing your approval; once approved it can be promoted to a `SCENE_REFERENCE` so future renders anchor to it. Since 2026-08-10 a board is a **sheet** with the `BOARD` archetype — one layout mechanism under everything. |
| **Sheet** | The board's presentation record: approved takes arranged on one page — masthead, blocks of slots, canon footer. Arranged in the **arrange room** (§9), inline on stage 05. |
| **Lessons** | Standing rules for the whole production, in the Art Bible. They go into every prompt. Rejection reasons feed panel-scoped feedback automatically. |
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
  which opens that scene in Breakdowns.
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
refuse one entirely (**Cinematography** in the panel's camera: the
production's, *None*, or one of the eight). Every take records which grammar it rendered under and where that choice
came from — the production or the panel.

**The Art Bible is written for you** when you press **Build the world**. If
there is none yet, **Write the Art Bible** on its tab writes and saves one from
your script and your look, or press **Write it myself**. After that, **Edit**
changes one section and **Save** keeps it. **Write it again** replaces the
whole text, so it asks first.

## 5. Stage 02 — Production Design

Everything about how the film looks is here: the look, the worlds, the cast,
the locations and the **Art Bible**, which every render follows.

**The first time**, say when and where the film is set and press **Build the
world**. The app reads the script, chooses the look, writes the Art Bible and
makes the first pictures. You can leave the page while it works, and change
anything afterwards.

**Overview** starts with what is left to do. The number beside it is the same
one the stage tab shows. **Make the missing pictures** lists what it will make,
and you choose. They are made one at a time. **Stop** keeps the ones that are
finished. Opening the page never spends anything.

**Look** has the world texture, the cinematography and the board style, with
the color. **Try the look** at the bottom shows it on one cast member or one
location before you pay for panels. Choose which, tick the image models to
compare, and press the button: it says how many pictures you will pay for.
**Render another** makes one more with the same model, and **Make default** uses
that model for new pictures. Tests stay until you delete them. If you change the
look, older ones say so, and **Set up this test again** fills in the box for you.

**Worlds** are the cultures and places of the story, each with its pictures,
colors, people and locations. **Edit** changes its words, and its section of the
Art Bible follows.

**Cast** has the people, vehicles and props. **Render three to choose from**
makes three pictures of one. The picture you choose goes with every panel that
person is in. **Look deeper** searches the script for more about them.
On a cast member's page, **+** uploads pictures, the trash can takes one out,
and **Choose from renders** uses a panel you have rendered, or the part of it
you drag around. Pictures you took out are there too. The **key image** is the
one shown wherever there is room for only one, and it is sent first to a
render. Choose any picture and press **Make key image**.
**Render concept image** draws the same person, vehicle or prop again, matched to
the pictures already there.

**Art Bible** is the whole document, by section. Edit a section, or **Edit it
all as text**.

What you type stays until you press **Save** or **Cancel**, even if you leave
the page.

### Locations

Set a place up once, and every scene set there uses it.

**The list** has every place the script names. **Set up** means it has a
description, or something it must include or exclude. A picture alone is not
enough. A place you have not set up still works, by its name.

**One location** has:

- **Description**, and what must be included or excluded. **Start from the
  script**, or **Start from the breakdown** if there is one, writes a first
  draft and fills only what is empty.
- **Names in the script.** Add another name when the script calls one place two
  things. Remove it, and it is its own location again.
- **Pictures.** One you upload is used at once. One you render waits for **Use
  this picture**. A take uses the key image and up to two more.
- **Used in**, the breakdowns set there.

**Changing a location never changes a breakdown by itself.** The breakdown says
**Location changed**, and you choose **Use the changes**. Approved panels stay
as they are.

Once a location is set up, its **world** gives a new breakdown its design
language and environment. A breakdown that already has its own keeps them.

### The Art Bible's sections

The Bible is data-driven: any non-system `##` section is a design language;
a `Keywords:` line sets its auto-match triggers. Environments live as `###`
entries under the `## Environments` section. On a breakdown, step 04
**Scope** chooses which design languages and scene lessons
apply — keyword inference is only the fallback — plus **one environment**
per breakdown (a board lives somewhere; its entry injects between languages and
lessons, and the sheet's own ATMOSPHERE wins where they overlap). The
`PROMPT WILL CARRY` line under the scope is the live receipt. The Bible's
Drift Prevention Rule is enforced on the prose rewriter, which acts as the
Art Direction Guardian.

### A panel's camera

**Cinematography** and **Framing** sit above the camera and set it. The first
choice in each is made for you: the production's cinematography, and the
framing that suits what the panel says. Change either and the camera follows.

- **Angle**: Eye level, Low, High, Bird's-eye, Worm's-eye.
- **View**: which side of the subject the camera sees, or Any.
- **Lens**: 18, 24, 35, 50, 85 or 135 mm, or **Custom…** for any other.
- **Tilt**: Level or Dutch.
- **Shot size**: Aerial, Extreme wide, Wide, Medium, Close, Extreme close, Macro, Micro.

Choose **Manual** to set those five yourself. The render then uses your camera,
and the cinematography still gives the light and mood. **Automatic** goes back,
and switching between the two loses nothing. The controls are in
**Panel details**, on Scene Breakdowns and on Panels. A panel with an approved
take is frozen.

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

**The page is your screenplay.** Every scene heading has a button:
**Create Breakdown** if the scene has none, **Open** if it does. When one
place runs across several headings, they can all open the same breakdown.

**Finding a scene.** Turn pages with the arrows or the page pictures, pick a
scene from the menu, or type in **Search the script**.

**Creating one.** A model reads that scene in the context of the screenplay
and drafts its panels, required objects and evidence. You can leave the page
while it works. The breakdown opens when it is ready, and its scene image
starts by itself. Two headings with the same words make two separate
breakdowns. Choose the **Mode** first:

- `CANON_EXTRACTION`: an official board, with strict evidence.
- `DESIGN_EXPLORATION`: the screenplay is silent and you want options.
  Nothing is canon until you approve it.

**One scene card, one card for each panel.** An open breakdown takes the
place of the list. **Close breakdown** brings the list back.

**The scene image** shows the whole place. It is made from the scene
details, the design languages and your answers. It is never a take: it is not
approved and does not go on a board. If you change the details, the card says
**Details changed since this image**, and the picture stays until you press
**Regenerate**. Each image is one paid render. If one fails, the old
picture stays.

**Select** shows an approved panel there instead, and costs nothing. It lists
every approved panel in the scene. It uses a copy, so the panel does not change.

**Locations**, under the scene, are the places it is set in, from the script.
**Open location** shows one in Production Design, and **Back to** returns you
here. **Change it here only** is for what is different in this breakdown, such
as after a fire: it wins over the location's own words. **Save to location**
puts the change in Production Design instead. **Use another** picks a different
location for this breakdown and does not touch the script. All of this works on
a locked breakdown too.

**Scene details** holds the description, the location and time of day, design
languages, atmosphere, forbidden elements, lessons and open questions.

**Panel details** holds one panel: its picture and camera on the left, and its
description, its location, what must be included, what must be excluded and its design
languages on the right. **Refine with AI** rereads the scene with your notes and
suggests changes; nothing changes until you accept one.

**The bar under the stages** joins Scene Breakdowns and Panels. **Prepare
panels** is where you say what each shot needs, and **Render panels** is where
you make takes and pick the shot. Both show the same scene, and going from one
to the other keeps you on the same panel, outlined in white. **Render this
panel** on a card, or **Go to Renders** once it has takes, opens it there. In
Panel details with changes, the button reads **Save and render**: it saves first,
and if the save is refused you stay where you are. A draft renders nothing until
you choose **Approve breakdown**.

**Location** starts as the scene's own. Choose another when the shot is
somewhere else.

**Must be included** lists each object with the script line behind it. Click one
to see its source and open its reference; what you change there is used by the
next render. An object with no reference offers **Add reference image**. Click
**Add an object** to see what this scene names, or type to search the whole
library. **Must exclude** works the same way: type and press Enter.

**Nothing changes until you press Save.** Closing a panel with unsaved
changes asks you first. Scene details keep what you typed while the app is
open, and the card says `NOT SAVED`. If the breakdown was changed somewhere else in
the meantime, your save is refused and what you typed stays on screen.

**Evidence** says why each object may exist, and it sits with the panel that
needs the object. An object you add yourself reads **Added by you**. The model
puts its own guesses **On hold**. Read the evidence, and if you agree, set the
status to **Include**. On a locked breakdown the evidence is a record and cannot
be edited, except on objects you have just added.

**Approve & lock.** `CANNOT LOCK` lists what is missing: a required object
without a `PASS` row, panel shares that do not add up to 100%, an empty
citation, or too many weak guesses.

**After locking**, a panel with an approved take is frozen. **Withdraw approval**
in Panel details sends the take back to review, without rejecting it, and the
panel can be edited again. The others can still be edited and saved. **Unlock & edit** is refused while any approved
take or board depends on the breakdown. **Delete** in the list removes a
breakdown with its takes and scene image, and is refused for the same reason.

## 7. Stage 04 — Panels

Here you make takes of each panel and choose the one that is the shot. Pick the
scene in the bar at the top; every approved breakdown is there.

**The list** shows each panel with its picture and one state:

| State | Means |
|---|---|
| **No take yet** | Nothing has been made |
| **To review** | There is a take you have not rejected |
| **Rejected** | Every take was rejected |
| **Approved** | One take is the shot |
| **Not in revision** | This revision left the panel alone. **Add to revision** brings it in, and cannot be undone |
| **Rendering** | A take is being made. You can keep working, here or on another panel |

**Too small for the board** means the approved take has fewer pixels than its
place on the board needs. Choose **Make a full-size version**.

**Location**, under the panel's description, says where the shot is. Click it to
open the location.

**The picture** is the take you are looking at. Click it for full size. The
takes below it are numbered from the oldest. **Details** shows how a take was
made: its size, model, references and prompt. **Replace** puts a picture of your
own in the take's place. The old one is kept: **More**, then **Previous
picture** swaps them. At full size, **Download** saves the picture as a file.

**The decision** is at the bottom right:

- **Approve** makes this take the shot. If another take was approved, it goes
  back to review.
- **Reject** sets it aside. **Undo** brings it back.
- **What should change?** Write it once, then choose how. **Edit this take**
  keeps the picture and changes only what you paint over. **New take** makes a
  new picture.
- An approved panel is frozen. **Withdraw approval** opens it again.

**Your notes** are what you wrote for this panel. Every new take follows them.
**Edit** changes one or deletes it, and **Stop using** keeps it without sending
it. After a new note, the AI may offer to make it part of the panel. Uncheck what
you do not want and choose **Add to panel**. What is checked stays with the panel,
and what is not is left out of new takes. Anything the AI's list did not cover
stays as a shorter note. Your original is kept, stopped, and **Use again** brings
it back. Until you choose, nothing changes and your note is still followed.

**While a take is being made**, its place shows what you asked for, whether
those words are in the prompt that was sent, and any earlier notes it follows.
**See the full prompt** shows all of it. Meanwhile you can approve, reject or edit any other take.
The page stays where you are and says when the new one is ready. If it takes
longer than usual, **Stop waiting** lets you go on; the take still appears if it
arrives.

**When a take fails**, the page says why in plain words, and **What it said**
shows the model's own. Your note is saved, and so are the paint and text of an
edit.

**Change**, next to the model's name, opens **Take settings**: the model, size
and shape, the references to match, the color palette and the prompt. Click a
reference to turn it on or off, and the number under it to choose its pictures.
An object you add to a panel brings its own picture to the next take. Once you
choose references here, your choice stays, and the page says if a required
object's picture is off.
If the panel's location is set up, its pictures are here too, and come with every
take. Turn off any you do not want.
A model takes only so many pictures. Over that, the page says how many to turn
off.
The prompt is written from the panel. If you edit it, the edit is used for the
next take only, unless you choose **Save to this panel**. A saved prompt no
longer follows changes to the panel. **Go back to automatic** undoes it.

**More** holds the rest: **Make a full-size version**, **Save as a reference**,
**Crop part of it as a reference**, **Try other lighting**, and deleting
rejected takes. A reference, a crop or other lighting needs an approved take.
A saved reference is turned on for new takes in Take settings.

**Prepare this panel** opens its details in Scene Breakdowns. A panel with no take
yet also asks **Did you prep this panel?**, with the same door. On an approved panel
it reads **See how it was prepared**. **Add panel** adds one there. A note you have
not sent and a take being made are still here when you come back.

### Edit part of a take

Choose **Edit this take**, paint over what should change, and say what you want
there. **Only the painted part changes.** The AI model paints a patch, and the
app puts just that patch into your picture, so everything else stays exactly as
it was. **Whole picture** paints all of it, for a change to the light or mood.
The result is a new take, and the one you edited is kept.

OpenAI's image models and Gemini can edit. If one keeps missing a detail, choose the other
in Take settings and try again.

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
approved take**. A panel added later waits on the bench, and Boards says
it is not on the board. **Done arranging** (or the room's Close) brings the map
back; every change was already saved.

**Assemble 4K board** enables when every slot reads OK. Canvas choices: 4K
UHD, DCI-flavor wide, print-leaning. The board renders through the same
engine as every sheet (the `INK` style — matted panels on near-black),
so what you compose is what exports. The result is a BOARD CANDIDATE —
judge it like any take; approve it, then **→ Reference** promotes it as a
`SCENE_REFERENCE` and future renders anchor to it. That is how consistency
tightens over time without drifting.

**Made from approved panels** (at the end of the list on Panels): **Palette** —
dominant colors *measured* from the approved panels' pixels, no AI, zero
drift; **Materials** — a generated close-up strip whose only allowed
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
lost its approval — approve it again on Panels), `TYPE_FLOOR`
(type would set under the medium's floor). While anything is listed,
export is disabled and the gate below the board states every item.
**Export PNG** and **Export PDF** are the two doors.

## 10. Reference — one library, three shelves

There is **one reference library**, organized by *when an image rides
along*, not how it arrived:

- **STYLE** — rides along on every render, automatically.
- **SUBJECTS** — rides along when its subject appears on a panel. The cast
  cards ARE this shelf; **Cast** on Production Design is the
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
  and OpenAI. One OpenAI key gives you every image model OpenAI offers your
  account: the app asks OpenAI for the list, so a new model appears by itself
  and a retired one goes. Choose one in **Take settings** on Panels, or as the
  starting engine here. GPT Image 2 stays the default until you choose another,
  or OpenAI retires it. Status chips are honest: CONNECTED appears only after *your*
  Test passed, otherwise KEY SET / ENV VAR / NO KEY; LAST TEST shows
  PASS/FAIL and when. Note: OpenAI flags output above 2560×1440 as
  experimental — prefer Gemini for 4K.
- **Default engine** — any connected image model; pre-selected in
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
  edit anyway, first reject that output (an explicit, journaled act of
  destruction).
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
| `settings.json`, beside `data/` in the app's own folder | API keys, default engine, engine test results |
| `data/subjects.json` | Cast & subject title cards |
| `data/wizard_analysis.json` | The screenplay read |
| `data/locations.json` | Locations: names, descriptions, pictures, and every earlier version |
| `data/location_links.json` | Which location each breakdown uses, and its own changes |
| `data/worlds.json` | Which design language goes with which place |
| `data/activity_log.jsonl` | The flight recorder — every mutating action, rejection reason, and error, timestamped (secrets redacted) |
| `data/citation_report.json` | Latest citation re-check |
| `context/01_ART_DIRECTION_BIBLE.md` | The Bible (also editable in-app) |
| `project_state/` | Approval log, rejection history, prohibited inventions |

The command-line validators in `scripts/` are the same code the app calls.

## 14. Recipes

**Start a new project** — Upload the screenplay (01) → Build the world
(02) → draft and lock the first breakdown (03) → render and judge (04) →
assemble (05) → approve the board and promote it to a reference.

**Fight a wrong detail** (e.g. the GT40) — Reject, and write a *specific* note
(every new take follows it) → attach tighter geometry references →
regenerate; if the frame is right but the detail is wrong, **Edit this take**
and try the other model when one keeps failing → the winning take gets
approved and its crop harvested as a reference so the fight never repeats.

**New screenplay draft** — Upload on 01; read the toast; review any broken
citations; decide per row whether the breakdown still holds.

**Same brief, different painters** — Lock once, generate the same panel with
each engine, compare in the filmstrip; every take records its model.

**A presentable board** — Approve panels (04) → **Arrange this board**
(05) → swap, crop and resize takes in the arrange room until the page
reads right → Export PNG for screens, Export PDF for the meeting.

**Lighting study** — Approve a panel → **More** → **Try other lighting** → a geometry-locked
draft breakdown appears on 03 with one panel per approved atmosphere → trim,
lock, generate. Same place, same camera — only the light changes.

## 15. FAQ

**Why can't I render?** Only locked breakdowns render. The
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
