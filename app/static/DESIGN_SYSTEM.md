# Screenboard Studio — design system

**For the agent working on this codebase: read this before writing any UI.**
Add to `CLAUDE.md`: `UI work must follow app/static/DESIGN_SYSTEM.md.`

This file is the contract. The app was redesigned in July 2026; markup written
against the old conventions will look wrong even if it "works". If a rule here
conflicts with surrounding code you find, this file wins — that code is v1
residue and should be brought forward.

---

## The two rules everything derives from

**1. Amber is a signal, not a decoration.** `--accent` marks exactly three
things: the current pipeline stage, the one primary action in view, and focus.
Nothing else. Not section titles, not IDs, not badges, not borders for emphasis.
The v1 failure was amber on every `h2`, every ID, and both borders and buttons —
used everywhere it pointed nowhere, and the one live action became unfindable.
Before you add amber, name which of the three things it is. If it isn't one of
them, use `--ink` or `--ink-dim`.

**Status owns colour; selection owns an outline** (2026-08-16, user-caught).
`--ok` means APPROVED and `--bad` means REJECTED, on every surface. Which item
you are currently LOOKING at is a different fact and takes an ink outline
(`outline: 2px solid var(--ink)`, offset so it draws outside the frame) — never
a status colour. Sharing one encoding made a merely-selected take read as
canon, and made an approved take you were viewing unable to say so. Two facts,
two encodings, both true at once.

**Stacking order, stated once so it stops drifting** (2026-08-16, user-caught:
a lightbox opened from a modal rendered behind it). Page chrome `< 100` ·
`.modal-scrim` 400 · `.cropper` 480 · `.lightbox` 500. **A viewer opened FROM
a surface must sit above it** — the lightbox is the topmost thing in the app,
because nothing opens on top of a picture at full size.

**2. Courier carries machine data.** Screenplays are typed in Courier, so the
app speaks the same hand. Spec IDs, statuses, counts, timestamps, roles, hashes,
sizes, file names, column headers → `var(--mono)`. Headings, labels, prose,
buttons → `var(--sans)` (Archivo). A reader should be able to tell data from
voice without reading a word. Never set body prose in Courier; never set an ID
in Archivo.

**3. The user can change everything** (foundational, ruled 2026-10-16). The
app may generate anything on its own — the world build fills Production
Design without asking — but nothing it makes is final. Every picture, word,
choice and assignment it produces carries a visible way to change, redo or
replace it, on the thing itself or on its page: a picture has Regenerate (and
where it is a reference, Attach your own); a choice has Change; a written
thing has Edit; a proposal has Use this / Change. A generated thing with no
way to change it is a bug, and the change door ships in the same commit as
the generator.

---

## Tokens

**`--ground` `#0b0c0e`** (added 2026-08-18, TUTORIAL_RULING Q3). Below the
whole panel ladder — the only surface darker than `--field` that is not a
film-roll material. It exists for one job: the tour layer's dim, which must
move every surface it covers *down*. The previous scrim was `--bg` at `.78`
— a panel colour over a darker ground, so it lightened the ground slightly
and read as "slightly darker" rather than "not this". Not for chrome; the
roll tokens remain off-limits to borrowing by eye.

Use variables. Never hardcode a hex in new CSS.

```
surfaces   --bg #121417  --bg2 #15181b  --panel #1a1d21  --panel2 #21252a
           --field #0f1114   (inputs sit INSET, darker than everything)
           --band #131619    (step-sequence alternating ground, 2026-08-14)
           --tile #181b1f    (a set member, one value ABOVE its ground)
lines      --line #2b3037    --line-soft #23272c
           --hairline #1e2226 (section separation inside a sequence)
           --line-strong #6b7278  --line-bright #9aa1a8
           (the retired TEXT greys — legal for a hairline, a dashed
            border, an underline, an inactive control's edge. Never glyphs.)
ink        --ink #eceef0      17:1   titles, button labels, primary text
           --ink-body #dfe3e6 15:1   body prose, list items, quotes
           --ink-dim #c3c9ce  11.5:1 secondary prose, explanatory lines
           --ink-faint #a3aab1  8:1  every Courier kicker, count, state
accent     --accent #e0a33f  --accent-ink #0b0c0e (text on amber)
status     --ok #6fae7a  --bad #cd6155  --hold #7d8fd0   (--warn deleted R3:
           it aliased the accent; --hold IS the warning color, hotter = --bad)
type       --sans Archivo    --mono "Courier New"
radius     --radius 0px      (square. do not add rounding)
```

Surfaces layer `--field` < `--bg` < `--band` < `--bg2` < `--tile` < `--panel`
< `--panel2`. Going deeper means "more active/selected", never "more
important". `--band` and `--tile` (STEP_SEQUENCE_SPEC §1.5, 2026-08-14) slot
INTO that ladder rather than beside it: a band sits one step below its
surface's ground and a set-member tile one step above, so a tile never falls
back to its border. `#111316` was tried for the band and measured 1.016:1 —
below perception, spending fill for nothing.

Amber has exactly two values: `--accent` at rest, `--accent-hover` under
the pointer — no third tint may be created (R1). Translucent amber is
`--accent-soft`; bordered amber regions use `--accent-line`; no raw
rgba(224,163,63,·) may appear in a rule (R2).

Status colors report state only. `--ok` is not a "success accent" for
decoration; `--bad` is not a red you reach for because something is loud.

### The ink tiers, and the colour floor (LEGIBILITY_FLOOR, 2026-09-12)
`--ink` for primary content, `--ink-body` for prose, `--ink-dim` for
supporting, `--ink-faint` for labels and metadata. Do not invent a fifth
grey — a mid-tone below `--ink-faint` will fail contrast on `--bg`. (This
happened twice: `#4f5459`, then the tiers themselves.)

**Text on the app's darks (`#0b0c0e`, `#0f1114`, `#121417`, `#131619`,
`#15181b`) measures 7:1 for body and label text and 4.5:1 for headline
scale (19px+). Measured, not eyeballed.** The seven text colours are the
four ink tiers plus `--accent` (8.6:1), `--ok` (7.4:1) and `--bad`
(4.6:1 — headline scale or paired with a hairline, never a body
paragraph). Nothing else may colour a glyph.

**Retired as text colours:** `#6b7278`, `#9aa1a8`, `#c8cdd2`, `#3a4046`,
`#4a4d52`, any `rgba(236,238,240,.7x)`. The first two survive as
`--line-strong` / `--line-bright` for lines.

**The rule is measured, not listed** (DELTA, 2026-09-12b). The first pass
replaced a fixed list of greys and a verifier found the ones the list
missed. So: every text colour must MEASURE ≥ 7:1 against the surface it
sits on, and anything that fails is replaced by the nearest token above.
`tests/test_design_tokens.py::TheColourFloorIsMeasuredNotListed` computes
it. Only glyph colour is governed — `border-color`,
`text-decoration-color`, `outline-color`, backgrounds, scrims and swatch
values are explicitly out of scope, and a swatch's fill is the
production's own data rather than anything this system owns.

**Status colour lives on the rule, not on the glyph.** `--hold` is not
one of the seven and colours no text at all; `--bad` is text only at
headline scale or beside a hairline. A held or failed thing states itself
with a 2px left rule (or its border) and reads its words in `--ink-faint`
— the `.cd-blocked` idiom, applied everywhere. Before this, a stated
blocker was the most important sentence on its card and the least
legible one.

**`--panel2` is the one ground where the palette falls short.** Measured,
`--ink-faint` is 8.33:1 on `--ground` and 6.56:1 on `--panel2`; `--accent`
is 8.83 and 6.96. Every other surface clears. Fixing it means changing an
ink the floor fixes or darkening a surface token it does not mention —
a designer's call. Recorded as a number in the token tests so it cannot
be rediscovered as a surprise.

`#4a4d52` on a disabled button is gone with them. A disabled control in
this app usually carries the reason it is disabled — *"Save the Bible in
step 04"* is the most important sentence on that card and it was the
least legible. The disabled signal is the ground, the border and the
cursor, not an unreadable label.

The cost note inside an amber button is `#1c1406` on `#e0a33f` (13:1).
Text over an image sits on a scrim — the gradient to `rgba(8,9,11,.97)` —
and is `--ink`, never a translucent white.

---

## Layout patterns

**The image is the hero** (STEP_SEQUENCE_SPEC §1.0, ruled 2026-08-14 —
this outranks the rest of this section where they conflict). **This app
makes movies.** Every surface exists to produce, judge or assemble a
picture, so on any surface that has one the picture is the largest element
on it, at the subject's own declared aspect ratio (`aspect-ratio`, never a
fixed height that letterboxes or drifts). Alternates are a filmstrip
directly beneath it at the same ratio, the shown one outlined; a rejected
take stays in the strip as a record. **Specification follows the image,
never precedes it** — the confirmation steps are what the picture was told
to be, and a form above an image inverts the reason the screen exists.
Facts about an image ride on it (id, take number, state, pixel size). A
rail holds only what has **no** picture. **A surface that could show
imagery and does not is a defect**, not a layout to preserve.

### The legibility floor (LEGIBILITY_FLOOR, ruled 2026-09-12)

**14px is the floor for anything a person reads. 13px is the floor for a
Courier kicker, and nothing else may be 13px.** Nothing on any surface is
smaller than 13px, ever — not a badge, not a count, not a caption, not a
legend, not a cost note inside a button.

The scale, and the only sizes in use:

| px | face | used for |
|---|---|---|
| 15 | Courier, **uppercase only** | section kickers, step labels — tracked ≥ .12em |
| 17 | Courier, **uppercase only** | state marks, counts, badges, cost notes, legends, turn ids |
| 18 | Archivo | tertiary links, secondary prose |
| 20 | Archivo / Courier | body prose, buttons, captions, list items, form fields; sluglines, file paths, page refs |
| 22 | Archivo | step titles, modal titles, detail-screen description |
| 24 | Archivo | bible section subjects |
| 27 | Archivo | bible `##` headings |
| 30 | Archivo | the logline |
| 33 | Archivo | screen titles |
| 36 | Courier | step numbers |
| 48 | Archivo | the bible's production title |

- No size between these steps and none outside them. **A fluid size
  cannot sit on the scale** — `clamp()`, `vw`, `em`, `%` in a `font-size`
  are failures in themselves. `.bf-sub` was `clamp(8px, 1vw, 13px)` and
  rendered at 9px on a 900px viewport.
- Courier is uppercase with `letter-spacing:.08em`–`.14em`. Letterspacing
  makes small type harder to read, not easier — which is why Courier gets
  a floor of its own and never goes below it.
- **If a layout only fits because its labels are small, the layout is
  wrong.** Give the label the room; do not shrink it.
- Line-height never below 1.4 on anything that wraps.

### The type scale is ONE table (2026-09-13)

**Every font-size in the app is one of eleven role tokens, declared at the
top of `styles.css` under `THE TYPE SCALE`. There are no literal px sizes
anywhere else — not in the stylesheet, not in `app.js`, not inline.**

| token | base | role |
|---|---|---|
| `--t-kicker` | 15 | Courier CAPS — section kickers, step labels |
| `--t-mark` | 17 | Courier CAPS — states, counts, badges, cost notes |
| `--t-minor` | 18 | Archivo — tertiary links, secondary prose |
| `--t-body` | 20 | Archivo body; Courier slugs, paths, refs |
| `--t-title` | 22 | step titles, modal titles, detail description |
| `--t-subject` | 24 | bible section subjects |
| `--t-head` | 27 | bible `##` headings |
| `--t-logline` | 30 | the logline |
| `--t-screen` | 33 | screen titles |
| `--t-step` | 36 | Courier step numbers |
| `--t-prod` | 48 | the bible's production title |

Each is `calc(<base>px * var(--t-scale))`. **Resizing the whole app is one
line**: `--t-scale`. Resizing one role is one line. The store has the same
table plus `--t-hero` for its sales headline.

Why it exists: four plans and two user rulings moved this scale in a single
day, and each move meant rewriting 300–550 literal declarations and then
chasing every test that pinned a number. That is an architecture fault, not
bad luck (user, 2026-09-13: *"You should have a table of strings and font
sizes and be able to change like 5 lines in settings"*). Tests pin the
ROLE now, never the number, so a scale change touches nothing but the
table. `tests/test_design_tokens.py::TheTypeScaleIsOneTable` fails the
build if a literal size reappears.

**`--t-scale` is currently `.8`** — 20% below the ruled ladder, by the
user's instruction on 2026-09-13. At `1` the smallest rendered glyph is
10px; at `.8` it is 7px. The ladder's ratios are unchanged.

### The ratios: TYPE_SCALE_R2 × 1.5 (2026-09-12)

`TYPE_SCALE_R2_2026-09-12.md` supersedes the floor's own §1 table and
restores range — its complaint, correctly, was that a flat floor made
"kickers, captions and body all read at nearly one size". Its ladder is
10/11/12/13/15/16/18/20/22/24/32 in FONT-SIZE, and its floor tier renders
7px caps and 5px x-height on this platform, which is below the ruling
below. **Ruled by the user: keep the ink floor, keep R2's ratios —
multiply the ladder by 1.5 so its floor tier lands at 10px of ink.**

Two tiers carry a condition. 15px and 17px Courier clear 10px on CAP
height and fail it on x-height (7px and 8px), so they are legal **only
where the text renders uppercase** — which is R2's own rule for its
equivalent tier. A rule earns one by declaring the transform or by being
MEASURED rendering uppercase; anything unproven stays at 20px, where both
cases clear. The tight tiers grow as surfaces are measured, never by
assumption.

### The 10px glyph floor (user ruling, 2026-09-12)

**No letter, upper or lower case, renders smaller than 10px. Ever.**

That is a measurement of INK, not of `font-size`, and the two do not
track each other — not across faces, and not between cases of the same
face. Measured by pixel scan:

| face | size | cap | x-height |
|---|---|---|---|
| Archivo | 14px | 10 | 8 |
| Archivo | **18px** | 13 | **10** |
| Consolas | 15px | 10 | 7 |
| Consolas | **20px** | 13 | **10** |
| Courier New | 15px | 8 | 6 |

So the live scale is **Archivo 18 / Courier 20**, with 19, 20, 24 and 34
above them. Everything below 18px is retired: at those sizes a lowercase
letter is 6–9px of ink whatever the font-size says.

Courier is 20px rather than 15 even though most of it is uppercase,
where 15px already clears the cap floor. One size, no exceptions: the
per-rule version of this needed a list of which classes render lowercase,
and that list was wrong three times in a row because CSS cannot select on
case and a more specific rule kept winning. A floor with exceptions is a
floor someone has to maintain.

**The Courier step is 15px, not 13** (user-caught 2026-09-12: "site still
has 9px tall fonts"). The floor is written in font-size; what a person
reads is CAP HEIGHT, and the two do not track each other across faces.
Measured by pixel scan:

| face | cap@13 | cap@14 | cap@15 | cap@17 |
|---|---|---|---|---|
| Courier New | 8 | 8 | 8 | 10 |
| Consolas | 8 | 9 | 10 | — |
| Cascadia Mono | 9 | 10 | 10 | — |
| Archivo | 9 | **10** | 11 | — |

Courier New is hinted flat: its cap height is 8px from 11.5px through
15px, so raising the floor from 11.5 to 13 moved the rendered letter by
**zero** and the fault the floor names survived it. Two levers reach cap
height — the size and the face — and both moved the minimum needed:
`--mono` now leads with Consolas (narrower than Courier New, so no label
costs more room), and Courier sits at 15px, where it renders the same
10px cap Archivo gives at the 14px prose floor. **Every Courier rule
carries a size**; one that inherits the 14px body renders 9px caps, so
the shared family group sets 15px early and components override it later.

Why: an audit of the shipped stage found Courier labels rendering at 8–9px
cap height. The app had been answering this one surface at a time — each
plan raised its own labels and named the app-wide drift as a later job —
and a floor that any one rule can slip under is not a floor.
`tests/test_design_tokens.py::TheLegibilityFloor` asserts the whole
stylesheet mechanically for that reason.

**Three type sizes per surface, and the largest anchors the rest**
(§1.2). `24px/600/-.015em` the subject, exactly one per surface · `15px`
headings (600, `--ink`) and body (400, `--ink-dim`) · `15px` Courier for
everything else. Two roles may share 15px separated by weight ONLY because 24px
exists above them. At the smallest size the family carries the meaning:
Courier is a machine fact, Archivo is a verb. The measured fault this
replaced was nine sizes between 9.5px and 15px — nine steps inside five
and a half pixels, which is not a weak hierarchy but a continuum, and a
continuum reads as one size with noise. Gradations are not contrast.
(The smallest of the three was 11.5px until the floor above raised it;
the rule — three sizes, not a continuum — is unchanged.)

**One 24px element per surface, per VOICE** (§1.2, amended by A5,
2026-08-16). The subject is Archivo 600; a step spine is Courier, and the two
never compete because §1.3 already makes the family carry the meaning at
13px — it carries it at 24px too. A surface whose job is a sequence may set
its step numbers at 24px in Courier beside its 24px Archivo subject; it may
not set two Archivo elements there. A surface with no sequence has no second
24px element.

**Promote by ink tier and position before size** (§1.2, A6, 2026-08-16). A
thing that reads too quietly is usually dim, or filed in a row beside a label,
or both — change those first. The scale gains a step only when a genuinely new
structural role appears, and three sizes have never yet failed to carry one. A
fourth size chosen because 15px "did not separate enough" is the first step
back toward the nine-sizes-in-five-pixels continuum this rule was written to
kill.

**Fill classifies; border does not** (§1.3). A border cannot classify
because a tag and a button both carry one. `--accent` fill is the primary
act (already canon); `--tile` + a `--line` stroke is a set member; no fill
+ a stroke is a secondary control. A set-member tile always sits one value
above its ground. Alternating `--band` grounds are the one sanctioned
exception — a ground is not a tile.

**A verb is full ink and underlined, and every verb on a surface aligns to
one right edge** (§1.4). At label size colour alone fails: an `--ink-dim` verb
sits at the same value as the fact beside it, so `Change camera` read as
part of the camera string. `color: var(--ink)`, `text-decoration:
underline`, `text-decoration-color: var(--line-bright)`,
`text-underline-offset: 3px`, `white-space: nowrap`; hover raises the
underline to `--ink`. Not each row's own right edge — ONE shared vertical
line, so the eye finds actions by running down a single column.

**Verb or tool — the test is whether ONE object is visible beside it** (§1.4,
A7, 2026-08-16). A **verb** sits inline beside the single object it acts on:
`--ink`, underlined, no box, on the surface's one right edge. A **tool** sits
in a bar of peer tools acting on the REGION rather than on a row: `--line`
border, 14px/600, no underline. A bar of underlined 13px verbs reads as a
row of footnotes — the measured fault that produced this rule. Facts about a
picture ride on the picture, never in the bar beside it.

**A surface whose job is a sequence numbers its steps** (§1.6/§1.7), and
the number — not a label gutter — is the spine. **The vocabulary is scoped
to `.steps`** — every `.step*` declaration lives under that container and
none is written bare. `.panel.step` is the production-design wizard's own,
older pattern (a numbered PANEL, its number drawn in a 46px `::before`
gutter) and shares nothing but the word: an unscoped `.step { display:
flex }` captured every wizard panel and scattered its contents into
columns (user-caught 2026-08-16). A shared class name is not a shared
component. Within that scope: a label says what KIND of
thing a row is, a number says where you are in the work. Three states, and
the third is not a fourth tick (A8, 2026-08-16). `NEEDS YOU` — number
`--ink`, its own verb. `✓ CONFIRMED` — **you** ruled it; number `--ok`,
label `--ink-dim`, and it offers `Unconfirm`. `✓ SETTLED` — the **work**
ruled it: an approved take settled the step and the user never ruled
anything, so it carries no verb, its title names what settled it
(`SETTLED BY TAKE 03`) and says withdrawing the approval is the way back.
Number stays `--ok` in both confirmed states.

**A tick you made and a fact that settled it must not look identical.**
Rendering both as `✓ CONFIRMED` claims an action the user did not take,
and the count in the head is what makes it matter: `5 OF 5 STEPS
CONFIRMED` on a panel nobody confirmed anything on is a false report. The
head counts them separately or generically — `n OF n STEPS SETTLED` when
every remaining one is frozen, never `CONFIRMED`.

A confirmed step dims but stays fully legible — it is evidence you already
ruled, not clutter to be hidden. Do not collapse it.

**A gate states its condition and does not lie** (§2.4). A reserved shape is
still forbidden — **except** a frame that earns it by STATING THE BLOCKER
that keeps it empty (C2, 2026-08-16). The exception is the sentence, not
the shape: a dashed cell that says nothing remains forbidden. That extends to
the CURSOR: `not-allowed` may only mark something that genuinely does
nothing. A control that explains itself on click takes `help`; one that
navigates takes `pointer` (2026-08-16). If unconfirmed
steps do not block the act, say so — `3 STEPS UNCONFIRMED — YOU CAN STILL
RENDER` — rather than disabling the button. A render is the end of a
sequence, not a reward for finishing one.

**The gutter is for rows, not blocks** (§1.8). A label with a one-line
value earns an aligned gutter; a label with a grid under it does not —
reserving a label column plus a verb column squeezed a twelve-tile grid
into two wrapped columns. A block label sits above its content and the
content takes the full column.

**Cap prose measures independent of surface width** (§1.9). 15px body
across a 1200px column runs to ~140 characters a line: cap prose at
`max-width: 720px` and Courier annotation at `900px` whatever the surface
is. Extra width goes to rails and grid columns, never to line length.

**Pipeline band.** `nav#nav` is the product's spine: numbered stages 01–04 in
work order, then `.nav-gap`, then off-pipeline tools (Reference, Settings). A new
*stage* gets a number and joins the band in sequence. A new *tool* goes right of
the gap. Stage cells use `minmax(0,1fr)` tracks and their labels are
`white-space: nowrap` — a long label must be shortened, never allowed to inflate
its track.

**One lead per screen.** At most one `.panel.panel-lead` (amber left border,
`--panel2`) per view, and it holds the thing blocking the user. Everything else
is a plain `.panel`. Two leads = no lead.

**An empty state never reserves the shape of the missing thing.** (PANEL_CARD
ruling, 2026-08-03.) No hatched rectangles, no dashed image-sized wells whose
only message is *there is nothing here*. Show what the user has, and make the
act that fills the gap the primary action. A component with an empty life and
a filled life ships as one component with two states — the empty state is a
different layout, not the filled layout minus its content.

**The control panel states, it never explains** (SETTINGS_CONTROL_PANEL
P1/P4, designer-ruled 2026-08-05): once a surface's setup life has done
the persuading, its configured life carries required information only —
machine facts in Courier, at most one Courier footnote per section, zero
paragraphs. Explanation lives in first run and in the modal a row opens.
Worked example: the configured AI & engines tab — two role cards with
live selectors (`EACH PANEL KEEPS ITS OWN PICKER`), one equal-row
credential list (`BILLED PER RENDER — REJECTED TAKES COST THE SAME`),
and a one-line MODELS summary (`N ENABLED · N IN CATALOG · SYNCED
<AGE>`). A row that isn't connected shows a name and Authenticate —
never a status chip for something that hasn't happened. Failing states
(`401 — REJECTED`, `NO NETWORK`, `KEY FAILED`) are machine facts and
always stay.

**A step states what it does to the movie, never what it is**
(PRODUCTION_DESIGN_V3, designer-ruled 2026-08-06, app-wide): prose that
explains the app's own architecture to the user is cut; prose that tells
the user what a control will do to their film stays. When a sentence can
become a section label, it becomes the label. Courier condition lines on
step headings carry the surviving conditions; jurisdiction pairs read
`SETS … / NOT …`.

**Two doors, one section** (B1, ruled 2026-08-06). When two controls
perform the same act by different means, they sit **side by side in one
section** — never one at the top of the page and the other hidden under
a table. Amber marks the recommended door only (`--accent` top border,
`--accent-line` frame); the alternative is a plain `--line` card with a
ghost submit. Each door states its nature once, in Courier, beside its
name (`READS THE WHOLE SCREENPLAY` / `YOU FILL EVERYTHING`). Worked
example: Breakdowns' auto-breakdown and blank-sheet doors.

**A table holds data; a create form never renders as its last rows**
(B4). A form living inside a table's panel reads as another row and is
found by nobody looking for it. Move it to the section that owns the
act; the table keeps its heading, its count, and its rows.

**Tags ride the image; verbs sit beneath it** (T1, ruled 2026-08-06).
Where a picture is the evidence, its state and identity overlay the
picture — state chip top-left, identity bottom-right, each on
`rgba(11,12,14,.82)` with a `--line` border so they read on any render —
and the row below carries verbs only. **Horizontal scroll on navigation
is never acceptable**: an action that scrolls out of view is an action
the user cannot find, so a row of verbs wraps to a second line and never
scrolls. A chip swallows its own click; the picture opens the lightbox.

**The labelled table** (D4, canon): a data table gets a Courier header
row on the same fixed grid tracks as its rows (worked example: the
locations table, `minmax(0,1fr) 240px 120px 190px`), group headers on
`--field`, and it never scrolls inside a fixed-height box — the page
scrolls, the table does not.

**The verb is the form** (R8, canon with its boundary): a lead may carry
the unblocking form itself only when ONE input satisfies the blocker.
Two fields or more is a task, and tasks live in their stage — the lead
then links, stated, to the stage.

**One surface per document** (R11, canon): the Art Direction Bible has
one editor; Draft is primary amber (it creates the thing the gate
needs), Save is ghost bookkeeping, and the overwrite confirm protecting
unsaved text is mandatory.

**Sticky chrome & the z-ladder** (R13, canon): the pipeline band is the
literal ceiling. Ladder: sticky band 44 · header 45 · toast 50 · popover
55 · menus 60 · lightbox 100 · modal 400. New floating surfaces slot in;
no new z-index value may be coined without a row here.

**The two-mode band** (BAND_CONDENSE ruling, 2026-08-05): tools are not
stages. While a tool view (Status / Reference / Productions /
Settings) is open the band condenses to half height — sublines and the HERE chip
leave, cells drop to one row (7/8px padding), backgrounds recede
`--bg2` → `--bg`, labels fall to `--ink-faint` (dimmer, never
unreadable). Progress top borders survive — the map keeps reporting —
and no cell reads "current" in tool mode; that absence IS the signal you
are outside the pipeline. Sticky position and z-order untouched; the
condensed band stays fully clickable (it is the way back) and hover
still lifts a cell to `--panel` + `--ink`. 150ms ease-out; snaps under
reduced motion. Keyed on `body.tool-mode`, toggled at the router
chokepoint so boot-restored views wake correct.

**Main/side split.** Work goes left in `.dash-main` at generous width; counts,
standing rules, and history recede into `.dash-side`. Counts are not the point
of a screen — the next action is.

**Wizard steps.** `.panel.step[data-step="N"]` renders its number in the gutter
with a connecting rule. If you add or reorder steps, renumber `data-step` — it
is static markup, not generated.

**Ledger rows.** `.ledger-row` — every row *including the header* carries
`border-left: 2px solid transparent`. A state marker colors that border in. Never
add the border only to marked rows; it shifts columns 2px and destroys vertical
scanning. Non-PASS rows tint `--panel` (inline style beats the zebra rule).

**Pipeline band (v3).** Five stage cells in `minmax(0,1fr)` tracks, each with
number, label, a live Courier subline from `stage_summary`, and a top border
stating progress: `--ok` complete, `--accent` current (the viewed stage, else
the work frontier — exactly one amber in the chrome), `--bad` blocked,
`--line` unreached. `HERE` chip marks the viewed stage only. Tools (Status ·
Reference · Productions · Settings) live in the header with the
engine credential dots.

**Cursor band vs reach band — both are canon; do not "fix" one into the
other** (PRODUCTIONS_PLAN A7). The nav band is a *cursor*: where the user
is standing right now. A production card's band (`.prod-band`) is a
*reach* indicator: what this production has ever achieved. Same four
colors, different mapping:

| | Nav band (cursor) | Card band (reach) |
|---|---|---|
| `--ok` | stage complete | production has **ever** completed this stage |
| `--accent` | the stage you are on | *not used — a card has no cursor* |
| `--bad` | stage carries a blocker | any of this production's sheets is blocked here |
| `--line` | not reached | never reached |

A production may legally read green through 05 with 03 in red — it has
boarded work and one blocked breakdown right now.

**Judging room** (`.board-room` = `.board-rail` 230px · `.board-stage` ·
`.board-side` 300px). Rail: sheet block, panel list with latest-take thumbs
and readiness marks, derived entry, assembly pointer. Stage: panel strip, one
big staged render on `--field`, status chip left / actions right (Approve
panel is the screen's only amber; → Reference disabled until approved), ghost
secondary row (Repair region · Crop → reference · → Light study · Delete
forever on rejected takes only), takes filmstrip (rejected dims the image
only), then the generation bench — whose Generate button is deliberately not
amber. Side: THIS RENDER facts, ANCHORED TO, COMPILED PROMPT with Full
toggle, CARRIED REJECTIONS.

**Blocking rows + DO-THIS-NEXT.** Row grid `badge · text · action`: kind
badge fixed 52px Courier 10px bordered in its status color (never filled),
rows split by `--line-soft` top borders, action is an amber text link-button
(`.block-act`), not a bordered button. The DO-THIS-NEXT lead is blocking[0]
promoted into `.panel-lead` — Courier amber kicker, one-line verb headline
(Archivo 600 21px), one supporting sentence max, primary button right. It is
a presentation of the first blocker, never a second list. Blocking rows
report what stops the next render. Advisory rows (care of existing work,
kind `CARE`) render below an `ADVISORY` divider with a faint kind badge
(`--ink-faint`, never `--warn`), are never counted as blockers, and are
never promoted to the lead (review 2026-08-01 §9).

**Stated-path empty states** (PRODUCTIONS_PLAN M6, superseded in part by
LOCKED_STAGE_PLAN L4). A dead end states the path to the outcome the user
came for — as the **stage checklist** (see Components), never as an
explanation box plus a go-to-stage button. The *middle* state (locked
sheets, no boards yet) still gets exactly one Courier `--ink-faint` line
above the bench — `NO BOARDS YET — APPROVE EVERY PANEL IN A SHEET, THEN
ASSEMBLE` (ratified C2) — because the picker and bench already state the
path by being present. First run (no productions, empty root) is the same
idea at app scale: one centered panel, "Name the show you're working
on.", create + restore, the pipeline band hidden until there is a
production to stand in.

**Locked stage cells** (LOCKED_STAGE_PLAN L1, mock 12b). A stage whose
gate is unmet is a condition, not a destination: its band cell is inert —
no navigation, no view change, no history entry — on the sanctioned
`#17191c` ground with `cursor: not-allowed` and a bordered `--hold`
`LOCKED` chip beside the name. Labels stay `--ink-faint`; never dimmer —
the band is the product's map and every stage name must stay readable
(`#4a4d52` is for disabled buttons only). Cells stay focusable with
`aria-disabled` so keyboard users get the same explanation. Every unmet
stage locks, not just the next one.

**Anchored lock explanation** (LOCKED_STAGE_PLAN L2, mock 12b). Clicking
a locked cell explains in place: a popover on `--panel2` with a `#3a4048`
border and no top border (it hangs from the band), anchored under the
**first unmet stage's cell** — the cell the user actually needs — roughly
two cells wide. Header: bordered `--hold` chip (`03 IS LOCKED`) and `×`.
One sentence stating the gate with the live remaining count; the
remaining steps in Courier, current `→` amber, rest `·` faint; footer
`03 UNLOCKS ITSELF THE MOMENT …`. Dismiss on ×, Esc, outside click. The
view behind never changes.

**An act lives where its precondition is met; its result lives where it
belongs** (SWATCH_GENERATE_RULING, ruled 2026-08-06 — the pair to the
anchored explanation above, and reading them together is what makes
either memorable). When those are different places, the act states where
its output landed and links there. **Never place a verb next to its
result if the verb cannot run there.** Worked example: `Generate palette
swatches` reads the SAVED Bible, so it stands under the Bible in step 5
as a bordered ghost row (Draft owns that page's amber; generation is a
follow-on) with the Courier line `FROM THE SAVED BIBLE · LANDS IN STEP
1 / COLOR PALETTE`; on completion it states `N SWATCHES PROPOSED IN
COLOR PALETTE` with a link that scrolls there. The swatches themselves —
and their approve/reject controls — stay in the Color Palette column,
because judging a swatch happens where the swatch is. Before the
precondition exists the row does not render at all: the stage's own gate
already explains the situation, and stating it twice on one screen is
verbosity.

**A verb sits with the thing it acts on, and never in the row of verbs
that judge it** (NON_CANON_REVIEW_2026-08-07 — the pair to
*act-where-condition-is-met* above; that one says a verb waits for its
precondition, this one says it stands next to its object). Making,
reading and judging are three different acts, and a bar that mixes them
makes the user read every button before pressing any. **Generation lives
in the header of what it regenerates** — `Rescan this language` sits in
the swatch viewer's header, not its footer, because the footer is the
verdict bar. **Verdicts live in the footer.** **Destruction lives wherever
it can be read in full**, which is never a 44px row.

Three consequences, all canon:

- **A destructive act is only offered where its object can be read in
  full.** Not in a row, not in a strip — in the view that shows what will
  be lost. The approved ramp row carries no `×`; `Remove group` is a
  right-aligned `.text-act` in the viewer's footer, confirming with the
  count, because by then the user can see all eight swatches.
- **A bulk verdict is withheld until everything it judges has been seen.**
  State the condition beside the withheld verb; never state it and then
  permit the act anyway. `Approve all 19` is disabled while any language
  is unopened, with `2 OF 5 LANGUAGES UNOPENED` as its explanation.
  `Discard the rest` is NOT withheld — rejecting unread proposals is
  legitimate and every rejection is logged.
- **Amber marks what blocks. A report has no amber**, however urgent it
  reads. If a surface only tells you something, its verbs are
  `.text-act`. The breakdown's design-questions block is the case: nothing
  is blocked by an unanswered question, so its verb is not amber and its
  count (`4 OF 7 ANSWERED`) is a fact in Courier `--ink-faint`.

**A resolved item fades its label and keeps its answer.** An answered
design question stays inline — collapsing it would hide the answer, and
the answer is the only part worth re-reading; the question is just its
label. Question to `--ink-faint`, answer below it in `--ink`.

**A card is for a thing with a picture** (canon pass R4, 2026-08-10, mock
au-ref-register). Where a record has no image to judge, it is a row in a
labelled table, not a card with an empty well — an uncast-style card is an
image-sized well whose only message is that there is no image, and it
invites a judgement that cannot be made. A register of such rows belongs
under the shelf that would hold its answers, never beside it as a peer.
Worked example: unanchored screenplay locations — a labelled table
(`.loc-register`, tracks `minmax(0,1fr) 130px 210px 170px`) beneath the
SCENES card grid, section label `UNANCHORED · FROM THE SCREENPLAY'S
SLUGLINES`, one `Add reference` text act per row prefilling
`LOCATION_GEOMETRY — <NAME>`, footer stating `CASTING STAYS
SUBJECTS-ONLY`. The shelf count states the finding factually — never an
apology.

**A room is owed when other records inherit the prose** (canon pass R3 —
the discriminator on *edit a paragraph in a room, not in a cell*). Prose
only its own record reads is edited in place; the room exists so a save
can state its blast radius, and a record with no inheritors has none. The
discriminator is inheritance, not length. Worked example: the panel brief
edits in place (`.brief-row`), its Courier line stating `JOURNALED · NEXT
TAKE PAINTS FROM THE NEW BRIEF · NOTHING ELSE INHERITS IT`; the
environment editor keeps its room because sheets inherit it.

**One control, two presentations** (canon pass R7, mock au-wb-camera). A
setting authored on one surface and merely in force on another shows its
full controls where it is authored and a single stated Courier line where
it is inherited — with the verb beside the line. A summary always states
the value, never the word "Custom". Worked example: the camera axes —
full `.cam-row` on the Look Interview and the breakdown editor (authoring
surfaces); on the panels workbench one line, `EYE LEVEL · 24MM · LEVEL ·
WIDE — PRODUCTION DEFAULT` / `Change camera`, opening the four selects on ask
with `Save camera` / `Cancel`; an approved take freezes the act in place
with the condition in its `title`. Provenance suffixes `— PRODUCTION
DEFAULT` / `— THIS PANEL` answer "why does this say 24mm" without a
sentence. The first read `— FROM BIBLE` until 2026-08-16 and named the
wrong document: the default lives in `data/camera_defaults.json`, set on
the Cinematography anchor, and the Art Direction Bible has never held it.
A provenance label that points at the wrong place is worse than none.

**Geometry is computed once and declared** (canon pass R2). When one
component draws and another must aim at what was drawn, the drawer emits
its rects and the aimer consumes them. Two implementations of one
geometry is a drift bug with a permanent maintenance cost, not a
tolerance to tune. Worked example: `render_sheet` returns a geometry
manifest (block outer, image band, slot rects) riding the preview
response as `X-Sheet-Geometry`; the composer overlay positions from it
and measures nothing.

**A set that means something as a set renders as one object**
(PALETTE_GROUPS_PLAN, ruled 2026-08-06) — the members live inside it, one
click away, not spread beside it. Grids are for things that merely share a
type; a ramp, a rig, a call sheet are single objects with an inside. A
palette is the case that names the rule: the ramp IS the swatch, the
colours are its inside.

Worked example, and the shape to copy. A design language renders as one
contiguous `.sw-ramp` — hero band leftmost at `flex:2`, the rest ordered
light → dark by relative luminance (`0.2126R + 0.7152G + 0.0722B`, ties
broken on the hex so the order never reshuffles), bands touching: no gap,
no radius, an `outline` rather than a border so nothing insets them. A
value-key pair is ONE swatch, so it takes one band split top/bottom. Under
it, a Courier label — language, count, and either `HERO #4F766C` or
`OPEN` in amber where no hero is set. Clicking anywhere opens the **swatch
viewer**, which holds every per-colour fact and verb: the ramp again at
92px where clicking a band sets the hero, one row per colour (chip, name,
hex, citation, and `Recolor · Approve · Reject` as text acts), and a
footer running the same per-reference status records the group bar runs.
Amber does three jobs here and only these: the hero band's inset outline,
the `HERO` chip, and `OPEN` on a group still asking for one — a hero is
the single thing the page asks a designer to decide.

Two consequences worth stating because they are easy to get wrong. **A
rejected hero leaves the group `OPEN`** — the user chooses a hero, the app
never guesses one after the fact. And the members are still individually
governed: every approve and reject remains its own reference status record
with a reason (D8), and removing a grouped row deletes each reference
through the normal path so the log records every one. Grouping is a way of
SEEING, never a way of acting on many things as if they were one.

**A long list shows its head and states its tail**
(SCAN_CONSOLIDATION, ruled 2026-08-07). Five rows per group, then one row
that says how many more — `Expand — 35 more` with the group's name in
Courier beside it, swapping to `Collapse` when open. Groups of five or
fewer render no expand row at all, and a collapsed group states `SHOWING
5` beside its count. **Search always ignores the cap:** while the finder
has a needle every match renders, in every group, and the cap returns when
the field clears. A list that hides matches behind an expand is a list
that lies. Expansion is per group and lives outside the render, so a
re-draw does not forget what the user opened. One helper (`capList` /
`capRow`) serves every capped list, so two of them cannot drift apart.

**Edit a paragraph in a room, not in a cell** (same ruling). When the
thing being edited is prose that other records INHERIT, it opens a modal
that shows both the prose and what inherits it, and states the blast
radius before the save. The environment editor is the case that names the
rule: `.envm` at 960px on the `modal({custom})` shell — a 150px textarea
for the rules, the optional LIGHT and MATERIAL facts a designer always
separates from the prose, the design language's palette ramp read-only at
22px, and a right column listing the inheriting locations (capped by the
rule above) over the Courier line `EDITING THE RULES REPAINTS ALL N SHEETS
THAT HAVE NOT BEEN OVERRIDDEN`. The room's own primary act carries amber;
a verdict on a PROPOSED record stays on the card, because a verdict
happens where the proposal is.

**Recent feed.** `.recent-row` — timestamp column flex-none Courier
`--ink-faint`, text Archivo 13px `--ink-dim`, machine IDs inside the text in
Courier `--ink` (`monoIds()`). No icons, no dots — the timestamp column is
the rhythm.

**Coverage meter.** `.loc-meter` — 4 segments 11×4px, 3px gap; filled =
`--ok`; a single amber first segment means "thin — inference will be spent
here"; empty = `--line-soft`. This is the project's only meter vocabulary —
reuse it anywhere "how much support exists" appears (canon budget included);
never invent another bar.

**Slot map.** `.slotmap` — exact assembler geometry as absolutely-positioned
`.slot` cells on `--bg2` in a `--line` frame; panel ID chip top-left, verdict
chip bottom-right (status-color border, never filled); TOO-SMALL tints
border + id `--bad`; app-drawn title/canon blocks are labeled `APP-DRAWN`.
The map is read-only geometry — actions live outside it.

**CANNOT-LOCK gate strip.** `.gate-strip` — amber left border, Courier amber
label, one line per failing validate condition (the *server's* rules: PASS
gaps, allocation, citations, weak budget), "Jump to first ↓" as a text
action. Approve & lock disabled while it shows.

**Lock strip** (`.gate-strip.lock-strip`). The gate strip vocabulary in grey
(`--line` left border, Courier `--ink-dim` LOCKED label) stating why editing
is off, with the resolving action inline (Unlock & edit).
Amber gate = "cannot proceed forward"; grey lock = "cannot edit backward."
Any state that hides controls must surface one of the two.

**Placeholder bands** (`.hatch` / `.hatch-fine` / `.hatch-bad`). Opaque
two-tone 135° bands — the Board Assembly stripe everywhere; no thin lines,
no translucent ink. `.hatch` 7/14px for blocks ≥ 60px tall; `.hatch-fine`
5/10px for smaller thumbs; `.hatch-bad` the red-shifted pair for TOO-SMALL
and error surfaces (with the `--bad` border — border and label carry the
state). Band tones are deliberate near-surface pairs, not new greys. Hatch
means "an image belongs here and isn't here" — never on populated surfaces,
never behind body text. Applied by class only; the rules stay LAST in the
component cascade — `background:` shorthands reset the image.

**Finder list** (`.loc-search/.loc-scroll/.scene-row`). A Courier search
field over a `--field` scrollable list (max-height, global scrollbar);
parent rows expand to children; every row ends in its one verb (Create
Breakdown / Open Breakdown — the product's own vocabulary, ruled
2026-08-01). Row anatomy follows registry rows: Courier identity
left, facts middle, ghost/text action right. Reuse for any >30-item
findable list; below ~30, the coverage-table pattern is enough.

**One reference library** (`.shelf`, the Reference view). There is ONE
library ("Research" was renamed REFERENCE), on three shelf sections
ordered by *when an image rides along*, not how it arrived: STYLE (every
render, automatically) · SUBJECTS (when its subject appears on a panel —
subject cards ARE this shelf) · SCENES (when a board covers its scene).
**The ramps ARE the STYLE shelf** (canon pass R5, 2026-08-10, mock
au-ref-style-shelf): one 34px ramp per design language — name and count
above, `Open group` beneath — with individual plates behind the group
viewer each ramp already opens; no plate grid on the shelf. Quarantined
swatches keep their cards below, under `QUARANTINED · AWAITING A
VERDICT` (*a verdict happens where the proposal is*), and a mixed
group's count reads `N PROVISIONAL` in `--bad`. The shelf count states
`N GROUPS · M SWATCHES`.
Shelf header (`.shelf-head`): Courier bold shelf name · faint Courier
ride-along line (`RIDES ALONG — …`) · right-aligned Courier counts
(`.shelf-count`). Intake lives behind `+ Add reference` (the role
dialog); the search field uses the finder-list vocabulary and filters
every shelf. Production Design step 4 ("Cast the film", `.uncast-block`)
is a *door* into SUBJECTS: extraction proposals grouped CHARACTERS /
VEHICLES / PROPS under Courier faint fixed-width row labels; casting a
chip creates the card in the library. The wizard owns the moment and the
gate (step badge `n CAST · m UNCAST`, `--hold` while uncast > 0); the
library owns the data.

**The read reveal** (`.reveal-strip` + step-2 order, mock 6a). A completed
screenplay read presents as a summary, not a wall. The strip is the lead
treatment inside the step (amber left border, `--panel2`, Courier amber
kicker `THE READ FOUND`): Courier counts that link to their sections
(segments render only when their data exists — never `0 ENVIRONMENTS`),
logline beneath. Then in order: language chips, environment cards, the
locations finder (grouped under `.loc-group` headers by the read's verbatim
environment assignments when they exist, flat otherwise — the coverage
table and the wizard list share one `buildLocFinder` code path), and open
questions as answerable rows (`.q-row` — ledger border box, `--ok` left
border when answered, deferred rows dim their text only). Answers persist
in the analysis payload and append to the interview at draft time.

**Scope inheritance** (spec editor panels — review 2026-08-01 §3+4). Sheet
scope is the board's baseline and applies to every panel. A panel may
declare an exception for design languages and environment — opt-in, visible,
reversible. Inheriting panels state it in one quiet Courier `.pscope-line`
(`SCOPE — INHERITS BOARD · …`, live against the board's scope) with a ghost
`Override` text action — never an empty control that looks unset. Overriding
reveals the facet chips and environment select in place with `Revert to
board`; the panel head gains a Courier `--hold` bordered `SCOPE OVERRIDE`
chip (proposed-state family). The `.scope-carry` receipt splits when any
panel overrides: `BOARD CARRIES — …` plus one `Pnn OVERRIDES — …` line per
diverging panel (`.carry-ovr`, `--ink-dim`); unchanged otherwise. A panel's
environment is exactly one (the sheet's is one-per-board); languages stay
multi-select. Locking freezes overrides with the rest of the scope.

**Gallery drill-in** (Board assembly — review 2026-08-01 §5). A stage that
holds many finished artifacts opens on a grid of them; selecting one
replaces the grid with a single contained full-width card carrying that
artifact's judge actions, and a `← All boards` text action returns. The
contained image never crops — finished work is judged whole, unlike takes,
which cover-crop into slots. The bench/picker above the grid persists in
both states, so producing more never requires leaving the drill-in. Same
shape as the judging room (many small, one big) — keep the two consistent.

**Entry gate** (`.gate-page` — review 2026-08-01 §6). A standalone centered
`.panel` (~380px) on `--bg` holding the wordmark, one field, one `.primary`,
and at most one line of `.hint`. No nav band, no header tools, no brand-sub
project name — there is no project context before auth. Errors render as
the field's own state (`input.bad`) plus one `--bad` line, never a toast.
The gate is the only screen allowed to be vertically centered; the
centering lives in `.gate-page`, never inline.

**An in-card wait states its phase in sentence case and its progress in
Courier beneath** (ruled 2026-08-07). Two facts, two voices — never one
sentence carrying both. `Packing the production…` on `.busy-label`, then
`12.4 MB OF 88.1 MB` on `.busy-prog` in `--ink-faint`. The strip belongs
to the card it describes, at its foot, collapsed when idle: the wait
belongs to one production and the shelf shows several.

**Pending take tile + take state tags** (`.take.pending/.take-spin`).
In-flight work holds its place: a pending tile sits in the filmstrip with
the `.busy` spinner vocabulary (honoring `prefers-reduced-motion`) and
survives closing whatever screen launched it. State reads at a glance in
the strip: approved = `--ok` border + label; promoted = `· REF` suffix on
the tile and a `REFERENCE · REF-xxxx` bordered badge on the stage (status
color border, never filled — the verdict-chip grammar).

**Three-question Settings order** (CONNECTORS_UI_PLAN, ruled 2026-08-03;
headers renamed by SETTINGS_FIRST_RUN_PLAN F7). The AI & engines tab
answers exactly three questions, in order, never mixed: SET DEFAULT
MODELS (the two AI roles and their selection) · WHAT PAYS FOR IT (every
credential — built-in keys and connectors in ONE list; splitting them
would imply a hierarchy that does not exist) · WHAT ELSE IS REACHABLE
(the synced catalogs and the enabled set). The numeric 01/02/03 prefixes
retired with the rename — the order carries the meaning.

**Capability before vendor** (ruled 2026-08-03). Wherever models list —
the catalog browser, every Model dropdown, the engine picker — they group
by what they can do (`ANCHORS REFERENCES` first, `STYLE STUDIES ONLY`
second), never by who sells them. At the point of choice the question is
whether this model can hold a subject, not who bills for it.

**The two lives** (SETTINGS_FIRST_RUN_PLAN, ruled 2026-08-03). Before a
credential exists the AI & engines page is a SETUP FORM (quick-start hero,
account list, withheld-verb role tags); after one exists it is a CONTROL
PANEL (the standing layout). A dropdown is never an error message, and a
control that cannot act does not render as a control — an unmet role
renders the dashed withheld-verb tag (`NEEDS THE OPENAI KEY`), never a
disabled dropdown. First run carries required information only: no
footnotes, no rationale cards, no zero-count stat tiles.

**A record has no status colour** (HARNESS_AUDIT U1, ruled 2026-08-14).
Status colour marks live state — what blocks, what needs attention. A
resolved judgement, an applied delta, a past rejection is history:
`--ink` and `--ink-dim`. The mirror of *a report has no amber*. Worked
example: the carried-notes rail — the `SIZE` tag on Status earns `--bad`;
a note riding the next take does not.

**A person's sentence is never Courier** (HARNESS_AUDIT U1, ruled
2026-08-14). Courier is for ids, sizes, counts and statuses.
User-authored prose is Archivo in the case it was typed, even when it
sits in a rail full of machine facts.

**The lead promotes, it does not copy** (HARNESS_AUDIT U2, ruled
2026-08-14). A row promoted into `.panel-lead` is removed from the list
it came from, and that list's count excludes it (`Blocking — 1 more`;
the section is omitted at zero). One fact, one place, one act.

**A stage that knows what you were doing must not ask** (HARNESS_AUDIT
U3, ruled 2026-08-14). A surface with a remembered or single-valued
selection opens on the work; the selector remains as a switcher above
it, never as the whole screen. At genuinely zero, one stated line points
at the stage that resolves it — never an empty select as the screen.

**A locked surface reads as a document, not a disabled form**
(HARNESS_AUDIT R10, promoted 2026-08-14 from the evidence ledger).
Controls drop their affordance and read as values (`:disabled` with
transparent chrome). Applies to every locked surface, not just the
ledger.

**The tour is made of board stock** (TUTORIAL_MATERIAL, ruled 2026-08-19).
A tour step is a note written on the same paper the studio prints its
boards on — of the product, but not part of the interface, which is exactly
the relationship a tour has to an app. Removing the amber ring fixed a
*colour* collision and left a *material* one: a `--panel2` card with a
`--line` hairline sat beside a spotlit app card that is also a dark panel
with a hairline, and nothing told a first-time user which layer was the
teacher. **Dimming cannot fix that** — it makes the app quieter, not the
tour different.

It works because it separates on **hue as well as value**: the app is cool
near-black, parchment is warm, and `#ece4d2` is off-white and desaturated,
so it is legible at night without being a lamp. It applies to every tour
surface — anchored, centred and the announcement — so the tour reads as one
layer everywhere. `.tut-pop` shares the `.sheet[data-style="ART_BOARD"]`
declaration outright, so its material cannot drift from the artifact it is
made of.

**This is the one sanctioned exception to *artifact ink, never `:root`,
never chrome*.** A tour is not chrome: it is an artifact laid over the app.
Nothing else may borrow sheet ink.

On that paper: **emphasis is type and rule, not colour** — the held line is
ink at weight under a 2px `--sheet-accent` rule, which is the sheet's own
masthead grammar. **The primary act inverts rather than colouring** (paper
on ink). And chrome amber never appears on the tour layer at all — on
parchment the rule holds by construction rather than by a discipline the
build has to remember.

**An artifact's ink is calibrated for the size it is printed at**
(TUTORIAL_MATERIAL, ruled 2026-08-19). A screen surface that borrows it
re-checks contrast at screen size and derives what fails, naming the
derivation. `ART_BOARD`'s own `dim` is print-legible on 3840×2160 artwork
and measures 3.94:1 as 9px UI text; `--sheet-dim-ui` (`#695e4c`, 5.02:1) is
that derivation and belongs to the tour layer only — `sheet_render.py` must
never adopt it, because in print the original is correct.

**Over a dimmed app, elevation cannot be drawn with shadow**
(TUTORIAL_MATERIAL). Near-black on a ground dimmed to near-black is about
one value step in 255 — invisible in the mock and in production. A layer
above the app separates by material or not at all.

**A tour is never the work. It points at the work** (TUTORIAL_RULING §0,
ruled 2026-08-18 — the tour layer's opening sentence). On a step whose
subject is one of the app's own controls, nothing in the tour is amber —
not the target, not `Next`. The only amber left in the view is the control
the step is asking for. On a step with no target the tour is all there is,
and its `Next` takes the amber it has earned. A ghost `Next` makes the
tour's progression feel weightless, which is correct: the tour is not the
achievement.

The layer, ruled: the target is **matted, not lit** — an 8px `--field`
mount closed by a `1px --ink-faint` hairline, no ring, no colour; the dim
is `--ground` at `.90`, darker than the app's darkest panel so every dimmed
surface moves the same direction; two widths, one component (anchored
`440px`, centred `620px` — the app's prose measure, and the anchor-missing
fallback takes it); the held line is Courier `--ink-dim`, the most
important line in the popover at that moment; an announcement earns one
structural distinction, a `--line-soft` rule under its kicker, standing in
for the counter a flow has; and **hatch has exactly one job here** — the
blocked target, the only state where the user is shown something they
cannot touch.

**A list may mix scopes if it names them** (TRIAGE §2, ruled 2026-08-18).
Where a list of blockers, records or facts contains one whose truth does not
travel with the production, the groups take a Courier scope head — and the
second head is drawn only when the first group is non-empty, so a list with
one scope is unchanged.

**Where a surface exists so you can judge pictures, the pictures are the
surface** (RULE_PASS_2 E0, ruled 2026-08-18 — the modal case of *the image
is the hero*, beside B1's card rule). They lead, at their own ratio, at the
largest size the surface affords — not a thumbnail with the judgement
written beside it. Text on such a surface is reduced to what the picture
cannot say: its id, its jurisdiction, its provenance. Anything that rewards
reading goes behind one door. The reference viewer exists because one
rear-view plate produced weird renders, and it showed those plates at
thumb tier under five lines of text; the cast modal exists to decide what a
character looks like, and it put the photos last.

**A record that entered a reviewed set without review says so in the badge**
(RULE_PASS_2 E2, extending B6). `APPROVED ON SUPPLY` is a different fact
from `APPROVED`, and the journal is not where someone reads a card.

**A structure the app *read* discloses itself per item, not per surface**
(RULE_PASS_2 D1, ruled 2026-08-18). A provenance line at the head of a list
describes the list; a reader judging one entry needs it on that entry. Where
some members are authored and some inferred, each says which — in the
`--ink-faint` Courier marker, never a chip. And the evidence behind an
inferred reading is printed, not hidden in a `title`: an act name with no
beat behind it is a guess wearing a label.

**A ghost is a working state, not a style** (RULE_PASS_2 A3, ruled
2026-08-18). Where the surface's subject is the arrangement rather than the
image, the images carry a scrim so the geometry reads over them — and hover
returns the photograph, because what a frame *contains* still decides where
it belongs. The scrim is `--field` at `.45`, lifting to `.12`. Tags,
dimensions and verdicts sit on solid `--field` and are unaffected by either
state. This is the sanctioned exception to *the image is the hero*, and it
earns itself: you are judging shape, and one hover gets the picture back.

**A mode hands over the whole surface, not one panel** (RULE_PASS_2 A7,
ruled 2026-08-18). When a surface switches into a mode, everything the mode
replaces goes with it — not just the panel it most obviously supersedes.
The arrange room hid the readiness map but left this spec's earlier boards
below it, each with a live `Approve` and a live `Delete forever`: two
copies of the board *plus* the destructive verbs of a different task. One
board on screen at a time.

**A blocked-by-geometry frame is not a rejected one** (RULE_PASS_2 A5,
ruled 2026-08-18). `--bad` is reserved for REJECTED. A condition with a
remedy states itself in Courier on the object and spends the surface's
amber once, in the gate that names the consequence. A SHORT frame is not a
rejection: the take is fine, the frame is currently bigger than the plate
can fill, and both remedies are in the room.

**Sheet-render typography is the artifact's; app chrome is the
system's** (HARNESS_AUDIT R4.6b, ruled 2026-08-14). A render may bundle
a face the chrome may not use — the same separation as sheet ink not
being a design token. The font ban in this file governs chrome.

---

## Copy

**No on-page explanations or instructions** (user ruling, 2026-10-07 —
outranks everything below where they disagree). A page carries LABELS:
kickers, field labels, column heads, button text, badges, counts, state
marks, status chips, the band. Never a lede, a "what this does" line, a
hint, an instruction, or a cost line. A locked control stays visible with
a short label and the link that fixes it — `NEEDS THE BIBLE · Open it`.
An empty state is a Courier label (`NO PANELS YET`); a toast is a few
words of what happened (`Bible saved`), and an error toast keeps its
reason but no advice. Explanation lives only where the reader asked for
it: modals and confirm dialogs, the tour, `?` help cards and `title`
tooltips. This retires "Cost is a token" below (spend lines are gone,
except the world build's `Can take up to an hour`) and the A9 head-grammar
line (that grammar is a tooltip now).

### Voice — built from the user's own edits (started 2026-09-28)

The user asked for this: *"start learning from my text updates. Build a
writing style."* Every rule below comes from a line the user rewrote or
cut. **Add to it whenever the user edits copy** — quote the before and
after, then the rule it teaches.

**What the user wrote, verbatim (typos fixed, wording kept):**

| Was | User's version |
|---|---|
| `NO REFERENCE SCOPED TO THIS LANGUAGE YET` | Examples will appear here from your panels. |
| Exposure has done its work and someone has answered it. Sun has pulled colour out of upward faces, water has run and left its track, metal has oxidised where coating failed — and then a human intervened: a patch, a mismatched panel, a re-coat that does not quite match. The presence of repair is what separates weathered from decayed. This world is fought for. | Exposure has done its work. Sun fading, water damage, rust. Maintained. A patch, a mismatched panel, a re-coat that does not quite match. The presence of repair is what separates weathered from decayed. |
| Every render is held to this. Say it the way you would say it to a concept artist — a decade, a century, an era, or a distance from now. | Period description. "200 years into the future", or "The 1930s", or "A long time ago in a galaxy far far..." |
| *(a button with no explanation)* | Selecting will show confirmation modal and details. |
| Nothing runs yet. This brings back the model picker and Build Design Plan. The re-run reads the current draft and makes two paid model calls. | Rerun the design review using an updated script. |
| *(reused, 2026-10-16)* the user's period hint | Time field: "200 years into the future", or "The 1930s", or "A long time ago in a galaxy far far..." — Place field in the same shape: "An invented country, no real flags", or "Rural Ohio", or "A Mars colony" |

**Cut outright, no replacement:** `WHAT A PANEL IS ALLOWED TO LOOK
LIKE` · `Every render is held to this — nothing in frame may postdate it.` ·
the read's file name, upload date, read date and model · the `READ` badge ·
the `MODEL` label and its locked picker · `Descendant.pdf · 59,422
CHARACTERS Open screenplay` · a `?` popover that was long and quoted the
user's own script · `2 CALLS · CHATGPT — GPT-5.6` in the rerun dialog's footer
(this overrules "cost is a token" for that dialog).

**The rules they teach:**

1. **Name the thing, then stop.** Lead with what it is — *"Period
description."* No preamble, no reason why it matters.
2. **Fragments and noun lists beat clauses.** *"Sun fading, water damage,
rust."* not *"Sun has pulled colour out of upward faces…"*. One word can
be a sentence: *"Maintained."*
3. **Do not explain the machinery.** How the system uses a value
(*"Every render is held to this"*) is a rule for this document, not
copy for the screen.
4. **Examples: two or three, in quotes, spanning genres, never from the
production's own script.** Playful is fine — *"A long time ago in a
galaxy far far..."*.
5. **Say what a control will do in one line; put the detail behind it.**
The consequences of a rerun live in its dialog, not beside its button.
6. **Metadata nobody acts on goes.** File names, timestamps, model names,
character counts. Keep a fact only if it changes what the user does
next (`OLDER DRAFT` stays; `uploaded 2026-08-31T13:57:05` does not).
7. **Plain words, the user's words.** *script*, *design review*,
*rerun*. Not *the read's merge semantics*, not *analysis*.
8. **Nothing that reads as machine-written.** The user: *"Write like a
human. Concise. Stop marking the sentence structure so it can be
identified as Claude."* So none of:
   - the em-dash pivot (*"…and then a human intervened: a patch"*)
   - the *"X, not Y"* / *"rather than"* antithesis
   - the closing aphorism (*"This world is fought for."*)
   - three-beat lists added for rhythm rather than content
   - colon reveals, *"the point"*, *"worth noting"*, *"deliberate"*,
     *"legible"*, *"honest"*
9. **Fix the user's typos, never their wording.** They type fast;
*"usingon an updated scritpt"* ships as *"using an updated script"*.

### Say it once, or show it (COPY_DISCIPLINE, ruled 2026-09-13)

**A control explains itself by how it looks and what it is called. Not by
a sentence beside it.**

The stage had grown a second layer of copy — an uppercase Courier aside
under or beside most controls, restating what the control already did.
Each one was true, and together they made the screen unreadable: the eye
could not find the control for the prose about the control.

Three tests, in order:

1. **Does the control's own label already say it?** Then the aside goes.
   `Run the scan` does not need `READS THE SCREENPLAY AND REPORTS WHAT IT
   FOUND`.
2. **Is it a state the user must know?** Then it is a MARK, not a
   sentence — one to four words, Courier, next to the thing: `LOCKED`,
   `1 CALL`, `ADVISORY`, `OPTIONAL`, `REV 4`.
3. **Is it a rule about how the system behaves?** Then it belongs in this
   document, not on the surface. `A SECOND READ MERGES — CONFIRMED
   LANGUAGES AND ANSWERED QUESTIONS SURVIVE` is true, useful, and nobody
   needs it while looking at a button.

**Show the state, don't narrate it.** An unavailable control is carried
by its appearance and named by one mark: `cursor: default` and no hover
transition, borders down to `--hairline`, and a locked segment's amber
border dimming to `--accent-line` rather than going grey. **The glyph
never drops below `--ink-faint`** — an unreadable label is not a disabled
state, it is a bug.

**Cost is a token, not a warning.** Every model-spending verb still
states its price before it is pressed — `1 CALL`, `2 CALLS`, `1 RENDER`,
`SPENDS MONEY`. Inside an amber primary the note is `#1c1406`.

**What is NOT an aside and must stay:**

- **State marks** — anything naming the current condition of the thing
  beside it.
- **Data** — counts, dimensions, identifiers, field values, ratios, page
  refs, slugline fields, ledger tallies. A `·`-separated run of values is
  data.
- **Legends** — a line naming what a set of swatches, icons or columns
  *are*.
- **Refusals** — the sentence explaining why the app declined to spend a
  call. That is the app accounting for itself and is worth the words.
- **Provenance** — screenplay quotes with their page numbers.
- **A control with no visible label** — `ESC DISCARDS` stays, because
  removing it hides a capability rather than a sentence.

**A state shared by every row belongs to the TABLE, not to the rows.**
`NEEDS THE BIBLE` was on all seventeen location rows — one fact, restated
per line, beside a SHEET column already reading `NONE` on each. It is one
sentence above the table now, with the route to resolve it. The test is
the same as the others: if the reader has already been told, do not tell
them again.

**Rule 2 outranks a habit.** An all-caps Courier run is not automatically
machine data. `TURNS ON — <a 23-word narrative sentence>` was uppercased
into Courier because everything around it was; it is prose and now reads
as prose, in Archivo and its own case. The KICKER stays Courier — a label
is machine data even when the thing it labels is not.


**A name a human wrote is Archivo, even in a list shaped like data** (B5,
2026-08-16). Courier is machine data — ids, counts, hashes, states. Film
titles, people's names and place names are proper nouns somebody chose,
and setting them in Courier claims they were emitted by something.

**An axis the app has never taught is stated by what it is NOT, before its
options appear** (B8, 2026-08-16). `not mood, not light, not
cinematography` does more work than a paragraph of definition. A field
whose answer comes from a known vocabulary shows what was CHOSEN — the
name — not the directive that choice writes.

**A label names its effect on the work, not its destination in the data
model** (A1, ruled 2026-08-16). `EACH BECOMES A BIBLE SECTION` describes our
filing; the user is asking what changes in the picture. If a label can be
answered with "so what?", it is naming a destination. Where a label genuinely
has no effect on the render, say THAT — `SPEC ID — JUST A NAME` — leading with
the reassurance. Every Courier caps label in stages 02-05 is audited against
this: one naming a store, a file, a section, a record or a table is wrong. A
`?` card alongside is the right home for an asymmetry the label cannot carry
(design languages fall back to keyword inference; environments never infer).

**A reassurance precedes its consequence** (B3, ruled 2026-08-06). When a
field is bookkeeping, say so *before* stating what is permanent about it.
Worked example: the Spec ID help opens `Just a name. Does not affect
generation.` and only then names the permanence. The previous copy led
with "used in filenames, prompts, and the audit trail", which reads as
*this steers the render* — and users stalled on a field that decides
nothing. A help affordance is the canonical `?` beside the label, never a
bare `title`: a tooltip nobody knows exists is not documentation.


Prose was ~3:1 over interface by area in v1. Rules:

- One `p.hint` per panel, max. It is capped at `74ch` — respect that.
- A control's explanation goes in its `title` tooltip, not beside it. Never both.
- Constraints render as structure, not sentences. `CONTROLS face · hair · build`
  / `NOT costume · light · lens` in Courier beats a four-line paragraph.
- Every step or blocking state ends with the single next verb. If a screen has no
  verb, it isn't finished.
- Sentence case in prose; uppercase only for Courier labels and badges.

---

**A direct-manipulation surface states its grammar once, at its head**
(RULE_PASS_2 A9, ruled 2026-08-18 — an exception to *an explanation goes in
a tooltip, never beside the control*). Where the control *is* the surface
there is nothing to hang a tooltip on, and four verbs in one line beats
four gestures discoverable by accident. One line, at the head, in sans;
never repeated per element.

**The app has no first person** (RULE_PASS_2 C5, ruled 2026-08-18). It names
what happens to the work, not who does it. `THE SCREENPLAY IS READ FOR IT`,
not `I READ THE SCREENPLAY FOR IT`. An interface that says "I" is claiming
to be an agent with intent, and then every honest statement of a limit reads
as a personality trait. Four first-person constructions arrived on one
surface and would have spread, because whoever writes the next door copies
the last one.

**Where one control performs different acts depending on what is filled in,
its label states the act it will perform** (RULE_PASS_2 C2, ruled
2026-08-18). A branch the user cannot see before committing is a branch they
will discover by undoing. Recomputed as they type — the breakdown door's one
submit reads `Scan Screenplay` / `Break down the pasted section` (and, before
the doors split, `Create an empty sheet`).

**A primary is sized to its label, or the label to its button** (RULE_PASS_2
A8 + C7, ruled 2026-08-18). Three primaries clipped their own text past the
button's bottom edge on one pass — three instances is a rule, not three
accidents.

**A verb repeated per row is never amber** (RULE_PASS_2 D6, ruled
2026-08-18). Amber marks one action in view. A row-level verb is a property
of the row, not the surface's next act — and forty of them in a column is
the definition of a signal that has stopped being one. `Create breakdown`
sat amber on every location without a sheet: five stacked on a first look,
thirty-eight more after one `Expand`, on a screenplay whose normal day-one
state is exactly that.

**A line that tells the user what to do does not also narrate the app's
state** (TUTORIAL_RULING Q4, ruled 2026-08-18). `UPLOAD THE SCREENPLAY AND
THIS STEP MOVES ON`, not `WAITING — UPLOAD…`. Telling them what to do is
the line's only job.

**A tour does not teach what a blocker already states** (TRIAGE §3.1, ruled
2026-08-18). A tour that explains a condition the app states by itself is a
tour teaching the app's failure to state things. The walkthrough's
credential step went when the `KEY` blocker made credentials readable on
Status from first boot.

**Layered content waits its turn** (promoted from `docs/FIRST_RUN.md`,
2026-08-18). Where the app has its own first-run screen, authored content
does not open on top of it: an empty install is already onboarding.

### Density

Five rules from the 2026-08-17 density pass. They are general, and they are
the part worth keeping once the surfaces ship.

1. **A prose hint that explains a control is deleted; a Courier line that
   states a fact replaces it.** `<p class="hint">` appeared 14 times across
   the live templates and in 11 of those it explained something the reader
   could already see. The exception is a surface with no data to state.
2. **Counts collapse into one line in the surface's head.** Four integers in
   `.card` blocks spent ~180px of vertical; a tally line carries the same
   four plus two more in 22px, and reads left to right like a slate.
3. **Every surface that has a picture leads with it, at the subject's own
   ratio, and the specification sits in a rail.** The sanctioned exception
   is a surface whose subject is text.
4. **A full-width panel that appears and disappears becomes a standing rail
   register.** Broken citations, CANNOT-LOCK, rejection reasons and slot
   readiness all shifted everything beneath them when they rendered. In a
   rail they occupy the same space whether populated or not, and their empty
   state is one Courier line.
5. **A status word becomes a compound fact where the reader's next question
   is obvious.** `LOCKED` → `LOCKED · 4 OF 9 APPROVED`. `14.2 / 40 GB` →
   `ROOM FOR ~640 MORE 4K TAKES`. The highest value per character in the
   pass, and it applies almost everywhere.

## Components

**A card has an empty life and a filled life, and they are ONE component**
(B1, 2026-08-16). Empty: the head, its SETS/NOT line, one button — nothing
reserved, no dashed well, an honest empty state rather than the filled
layout minus its content. Filled: **the picture is the largest element, at
its own ratio, first** — then the name, then the words, then a Courier
provenance line where one exists — and clicking anywhere on it reopens
whatever sets it, because the thing you are looking at is the thing you
would change. Both lives and the catalogue cell render from **one
function** at two scales: if the catalogue gains a field, the card gains
it or deliberately drops it in one place. Two drawings of one thing always
drift.

**Never pad to three** (B3, 2026-08-16). Where a set has fewer members
than its layout expects, show the members that exist and state the absence
in one Courier line — `REFERENCE FRAMES — NOT YET IN THE LIBRARY`. Empty
cells are reserving the shape of the missing thing, and the sanctioned
exception earns itself by naming the blocker; a dashed cell names nothing.

**Four text roles on a card, not seven** (B4, 2026-08-16). Canon's cards
carry two or three. Seven is a document rendered as a cell — it is what
makes a description wrap to a column an inch wide. Anything that rewards
reading goes behind one door, in a reading view with `Copy`, because
nobody reads an essay inside a grid.

**A placeholder says it is one, once per surface** (B2, 2026-08-16). A
diagram teaches an axis; a picker has to sell a look; those are different
jobs. A stand-in is allowed while the real thing is missing, disclosed in
**one line at the head of the panel** — never a mark on every card, which
is nine statements where one is honest. Where real imagery already exists,
the placeholder is not permitted at all.

**A generated entry and an authored one must not look identical** (B6,
2026-08-16). Where the app captures something from the user's own work and
places it beside things we wrote, the captured entry leads with a Courier
provenance line and a hairline under it. Position alone does not disclose.

**An escape hatch is not a member of the set it escapes** (B7,
2026-08-16). It sits below the set, after a hairline, full width, as a
labelled row — never as the last cell of the grid, because a set-member
tile classifies by fill (§1.3) and an escape hatch is not a member. And it
appears **once**: the same control drawn in two places is the fault
`one-control-two-presentations` already names.

**A confirmation never changes what a control can do** (C3, 2026-08-16).
Confirmations are advisory (§2.4), so a control that loses its affordance
when a step is confirmed is a confirmation that gated something — and two
rules cannot both be true. The evidence ledger reads as a document **when
the sheet locks**, never when step 06 is ticked; editing after the lock
goes through the withdraw path.

**A film roll may hide its scrollbar, on one condition** (C4, 2026-08-16):
drag and wheel both work, the contents are visible at rest, and **arrow
keys step it when it has focus**. A bar drawn across a piece of film is
chrome, but removing a standard control without replacing it is not a
trade — the keys are what close the gap. Frames load the `thumb` tier and
the full image only on click, and a drag swallows exactly one click so
ending a swipe never opens the lightbox.

**A report may be a control when it has nothing to show** (C5,
2026-08-16). Two frames side by side may do materially different things on
click — zoom versus navigate — because the difference *is* the only thing
distinguishing them and it is visible: a filled frame has a picture, an
empty one has none, so its click becomes the act that resolves the
consequence it states. Where a report has something to show, showing it is
the act.

**A stale tab says so, and cannot be dismissed** (C7, 2026-08-16). When
the running build no longer matches the server's `app_sha`, a persistent
bar states it and offers the reload. It is not dismissable because
dismissing it leaves someone working confidently inside a build that no
longer exists. It re-checks every 60s and on `visibilitychange` — a
navigation-only check never notices, which was the original bug.

**An act that calls a third party reports on itself where it was fired**
(A3, ruled 2026-08-16). It names the half it is on, disables so it cannot fire
twice, and after **three seconds** states elapsed whole seconds in Courier —
an eight-second call and a hung one are indistinguishable without them. Its
failure lands in the same place, in `--bad`; a toast may repeat it, never
replace it. Any control that aborts the act stays live throughout. This is
`.busy.busy-inline`, not a second vocabulary: `.busy` replaces a region's
contents, which a modal cannot do to its own form, and that is a difference
of PLACEMENT, not of voice.

| Need | Use | Not |
|---|---|---|
| Primary action | `button.primary` (one per region) | amber on multiple buttons |
| Secondary | `button.ghost` | a second `.primary` |
| Destructive | `button.danger` | red fill |
| State | `.badge.APPROVED / .DRAFT / .REJECTED / .LOCKED` | colored text alone |
| Machine value | `<span class="mini">` + Courier child | Archivo |
| Section title | `.panel h2` (quiet Courier label) | amber headline |

`.badge.LOCKED` is deliberately grey: locked is a fact, not an action.

**Panel card, two lives** (PANEL_CARD ruling, 2026-08-03 — mocks
13a/13b). Before its first take the card is a **work order**: the spec is
the content — required objects as a numbered two-column table
(`.req-table`, Courier ordinal + per-row `✓ REF`/`HOLD` marks driven
from real state), forbidden as dashed chips with provenance stated in the
header, a Courier SCOPE line, and the single amber `Generate first take`.
After a take it is a **light table**: the image leads, the spec collapses
to chips, and generate is a ghost. Keyed on `candidates.length === 0`.

**Summarised auto-attachment** (`.anchor-sum`, from P4). Anything
attached automatically and un-uncheckable is summarised — one row per
role with a count, a bordered `ALWAYS ON` chip in `--ok` stating the
mandatory part out loud, and the full ID list behind a `SHOW IDS` text
act. Full-size badge walls are for things the user can act on.

**The stated zero state** (`.nomatch`, from P5/P8). When the app decided
and the answer was *nothing* — no reference group matched, no subject
anchors on a render — that is a finding, not a null: a bordered `--bad`
notice naming the state and its consequence ("it will render from text
and style alone"). Zeros the user should act on are never blank space or
an unexplained `0`.

**One-bar action grouping** (`.act-bar`, from P7). A thing being judged
gets exactly one bordered action bar: its status fenced left, *use this
thing* and *derive from it* split by an internal rule, and the
destructive act fenced right — never adjacent to a promotion. Buttons
inside the bar are borderless text; the bar never wraps.

**The withheld verb** (R9, canon): where an action would appear but its
gate is unmet, a dashed `--ink-faint` bordered tag states the gate in
Courier (`.wv-tag`, `.pd-lock`). It is never a disabled button, never
clickable, and its copy names the act that unlocks it. Worked
example (D4): the locations table once showed a per-row COMPLETE
PRODUCTION DESIGN button — a gate wearing a verb. It is the tag `NEEDS
THE BIBLE` until the Bible exists; only then does the cell hold the real
verb (`Make sheet` / `Open sheet`). A disabled control may also carry
the tag beside it (the Bible editor's Save + `NOTHING TO SAVE UNTIL A
DRAFT EXISTS`).

**The credential modal** (R6, canon): a provider that offers true OAuth
(OpenRouter) gets the one-click connect; a provider that doesn't gets the
Courier step chain (`OPEN THE KEY PAGE → SIGN IN & CREATE A KEY → PASTE
IT HERE`) with the console opening only on an explicit ghost click —
never a connect-styled button over a paste flow.

**Notification marks** (R7, canon): one filled square dot in the severity
color after the tool label — `--bad` for errors, `--hold` for holds. No
counts, no chips, no badges, anywhere, ever: a count is a queue and this
product's queues live in the views; the dot points, the view states. Two
conditions never stack — the worse one wins.

**The stated refusal** (R14, canon): an engine's content-policy refusal
is a third kind of stop — not an error (nothing broke), not a gate
(nothing unlocks it): `--hold` border, stated meaning, the craft answer,
the provider's own words in Courier. Refusal copy never speculates about
why beyond the provider's words.

**The mode chip** (R17, canon — binds all future modes): a mode that
changes what clicks do MUST show a fixed bottom-left Courier chip with an
amber left border (sanctioned — an armed mode is a primary state),
stating the mode and its exit. One mode at a time; entering a second
exits the first.

**Debug quarantine** (R16, canon): a debug tool may be reachable but may
never look like a peer of a paid feature — in dropdowns it renders last,
after a disabled Courier `— DEBUG —` divider, in `--ink-faint`.

**The structural board** (R12, canon): an assembled board renders as its
layout frames (1px `--line` chrome — containment, not content) holding
the real panels, click-through to the uncropped take, the composite
demoted to "Export board". The click-through affordance is stated once
per view in Courier `--ink-faint` (`CLICK ANY FRAME FOR THE FULL TAKE`).
Content exemption: panel imagery and the drawn title block follow the
production's own art, not the app tokens.

**Wizard group labels** (R18, canon): Courier group labels inside one
step (`.wiz-group-label`, THE MOVIE / THE BOARDS) — capability-before-
vendor applied to parameters.

**The sheet grammar** (SHEET_SYSTEM_PLAN §13, canonized 2026-08-10 with
the plan's implementation; **the Lookbook surface was rolled back by the
user 2026-08-12** — the sheet model stays as the boards' engine, and the
composer survives only as the arrange room opened inline on stage 05):

1. **A tool is not a stage.** The band is the pipeline. A surface that
   spans the production rather than advancing it goes in the header
   beside Reference. (The Lookbook was the case; it is gone — the rule
   stands for future tools.)
2. **One grammar per artifact class.** Two surfaces that both arrange
   approved images onto a canvas are one mechanism with two archetypes.
   Before adding a layout engine, name what the existing one cannot
   express.
3. **A style declares surface, edge and voice — never layout, size or
   content.** And a style may not be named after the feature that uses
   it (`PLATE`, not `LOOKBOOK`).
4. **Derived sizes are recommended, never imposed** — and the cost of
   moving is named in the unit the medium is read in, points or pixels,
   not adjectives.
5. **One failure vocabulary per surface.** Two ways of being unready are
   two entries in one list, not two mechanisms. (Stage 05 keeps its
   `slot_map` shape; the sheet speaks `TYPE_FLOOR` / `SLOT_PIXELS`;
   `TOO_SMALL` maps across at the boundary only.)
6. **Never auto-adopt an upstream change into approved work.** Report
   the drift (`SOURCE MOVED`), offer take-it or freeze-it, let the user
   rule.
7. **Composer overlays are app chrome and never enter the artifact.**
   Anything drawn to help the user aim lives in the DOM; the sheet
   carries only its ink — namespaced under `.sheet[data-style]`, never
   `:root`.
8. **A sheet composes the pictures it has** (RULE_PASS_2 B1, ruled
   2026-08-18). A panel with no approved take is not drawn — an empty
   frame reserves the shape of a missing thing and promises a picture the
   board does not have. The packer works with the panels that exist and
   the absence is stated once, in the sheet's own Courier foot beside the
   size (`9 PANELS · 4 COMPOSED · P05–P09 HAVE NO APPROVED TAKE`), so the
   export gate is not the only place the truth lives.
9. **A legend that cannot be read is decoration** (RULE_PASS_2 B2). A
   swatch strip draws the design languages the board's own panels cite,
   capped at twelve, and **a name is never truncated — a strip that
   cannot fit its names draws fewer swatches, not shorter words.** A hex
   is recoverable from the pixel; a material name is not, so the name is
   the half that survives. What is left out is stated (`AND 7 MORE
   LANGUAGES IN THE REFERENCE LIBRARY`).
10. **Nothing on a sheet clips mid-word** (RULE_PASS_2 B3). A sheet is a
    fixed page; there is no scroll to recover lost content. Text wraps to
    two lines at the sheet's measure and ellipsises only at that limit.
11. **Artifact ink is mirrored, both ways** (RULE_PASS_2 B4). Every style
    in `sheet_render.STYLE_INK` has a `.sheet[data-style="…"]` mirror, so
    a DOM-rendered ground cannot drift from the exported pixels — asserted
    by test, because two of eight styles had silently fallen outside it.
    Look styles carry the same rule: `ART_BOARD` paper `#ece4d2` / mat
    `#ded4c0` / ink `#28221a`; `TECH_DESIGN` paper `#101216` / ink
    `#e2e6eb`. Artifact ink, never `:root`, never chrome.
8. **A rule applies to shipped output too.** When unification changes
   what already ships — type sizes, a ground colour, a default — change
   the output. Do not exempt it, and do not fork a style to preserve
   the old look. (Boards moved to the `INK` ground and the type floor.)
9. **Type that owns a column reflows; type in a rect does not.** Prose
   grows to the legibility floor and takes the room; a caption under an
   image cannot, so it is what decides the size. Nothing is ever exempt
   from being legible.
10. **One word, one meaning.** Two artifacts sharing a name is not fixed
    by copy discipline. Rename one — stage 03's artifact is a
    *breakdown*; "sheet" names the presentation artifact alone.

**Preset looks** (D7, canon ahead of its library): a look is five
pre-rendered plates the product ships — never a text prompt. Three
rules: (1) selecting a look adds real reference images, so the Bible
cites images rather than adjectives; (2) looks filter to the column that
opened the browser — a cinematography look can never land in board
rendering; (3) selecting never destroys user uploads — plates land as
approved refs alongside them, individually removable, and the footer
states it verbatim. Plates live in `app/static/look_library/<slug>/`
with a `looks.json` manifest and enter the library with
`source: "look:<slug>"` so provenance survives.

**The code is not the authority on hierarchy — the decision is**
(17a, ruled 2026-08-08, superseding T2's one-grammar clause). T2 reasoned
from the source: *they are all `mk(…, "ghost")`, so they are all ghost
buttons.* That inverted the direction of authority — a shared constructor
is an implementation fact, never a design argument. When the source
renders as peers things the user does not experience as peers, the source
is what changes.

The take bar is the worked example: **one verdict and two lists.** The
filled-amber `Approve panel` (this screen's only amber, as canon already
said — `--ok` is the *state* colour of an approved panel, not the colour
of the act that approves it); `USE` and `DERIVE` as Courier-kickered
lists of text acts, DERIVE dimmed because nothing in it advances this
panel toward approval; `Reject` fenced right, `--bad` on hover only.
Arrows come off the labels — one arrow marks a promotion, six mark
nothing. T2's *wraps, never scrolls* holds and is strengthened: **a group
collapses to `⋯` before the row wraps** — a group folding is legible; a
row breaking mid-list is not. Measured with a `ResizeObserver` on the bar
itself, because the rail and side panel change the stage's width without
changing the viewport's.

**The hatch is the only empty-image surface** (HATCH_RULE, ruled
2026-08-06). Wherever an image is expected and absent — panel slots, take
thumbs, board frames, reference rows, the storefront's workspace-door
preview — the surface is one of three canonical classes, never an inline
gradient:

| class | pattern | use |
|---|---|---|
| `.hatch` | `repeating-linear-gradient(135deg, #21252a 0 7px, #1c1f23 7px 14px)` | blocks ≥ 60px |
| `.hatch-fine` | same at 5px/10px | thumbs < 60px |
| `.hatch-bad` | `#211b1b`/`#1b1717` at 7px | TOO-SMALL and error surfaces |

Always **135°**, always two near-equal thick bands — not hairlines, not
45°. Re-declaring the gradient inline is a conformance failure even when
the values match, because the next hand-copy is where they stop matching.
A hatch block states its condition in a bordered Courier chip on
`--panel` in `--ink-dim` (`NO RENDERS YET — THE FIRST APPROVED PANEL
LANDS HERE`); it never renders bare and never shows a broken-image glyph.
`storefront/` mirrors the three definitions with identical values
(H3) — `storefront/tests/test_store_tokens.py` compares them to this
stylesheet's and fails the build if they diverge.

**Intake row** (`.ref-add`, `.chip-add`). High-frequency entry into the
list/library directly above it. Max 6 fields; placeholders name fields,
tooltips explain them; only the one field a first-timer can't guess gets a
Courier `--ink-faint` ghost prefix (dropped under 1100px). The submit is
ghost — an intake row never spends the screen's amber. An intake row is
always a full-width row of its own — never placed inside a column of a
wider grid, where a sibling's intrinsic size can starve the input; the text
input is the widest element, selects are capped. Anything needing
explanation beyond a tooltip belongs in a dialog instead.

**Subject card** (`.subj-card`, built once by `buildSubjectCard` — one
component, two hosts: the SUBJECTS shelf and wizard step 4). Anatomy:
Courier bold name · bordered grey kind badge (`.kind-badge`) ·
CAST/UNCAST badge (`.cast-badge`, `--ok`/`--hold` border, never filled)
· editable identity text (sans 12px `--ink-dim`; click to edit — it
rides in every prompt the subject appears in) · photo mosaic with a `+`
drop slot (`.subj-slot`) · Courier facts line (`n PHOTOS · ROLE — NAME ·
USED IN n RENDERS`, `.subj-facts`). Uncast recommendations are
dashed-border cards with a `Cast this subject` ghost button. In the
wizard the facts line ends with a `VIEW IN REFERENCE` text link
(`.text-act` — Courier bold, ink, never amber).

**Environment card** (`.env-card`, wizard step 3 — mock 6a). Registry-card
family: Courier bold name · sans notes (palette / light / atmosphere) ·
Courier facts line (`n LOCATIONS`). While proposed: dashed `--hold` border
and a `· PROPOSED — CONFIRM / DROP` facts line; edit-and-save is an
implicit confirm. Environments live in the Bible as `###` entries under
the `## Environments` container (the level-3 mechanism, like materials and
lessons) — never as top-level sections, which the parser reads as design
languages. A sheet carries at most one; a panel may override it with exactly one of
its own (scope inheritance, review 2026-08-01). Its block injects between
languages and lessons, and the sheet's own atmosphere wins overlaps.

**Scope carry line** (`.scope-carry`, spec editor — mock 6c). The scope
block's live receipt: quiet Courier on `--field` stating what the prompt
will carry, in injection order (`RENDERING LANGUAGE (ALWAYS) · <languages>
· ENV: <NAME> · n SCENE LESSONS`). A receipt, never an action — no amber.

**Registry rows** (`.eng-row`). User-registered externals (engines, any
future integrations): sans name · Courier facts (ellipsize the middle) ·
Courier test-state (verdict word in `--ok`/`--bad`, date stays faint) ·
ghost actions. Rows separated by `--line-soft` top borders; no
cards-within-cards. A registry row's Courier facts may carry a care state
(`BACKED UP <date>` / `NEVER BACKED UP`) — faint, never a badge; not-yet-done
is not a failure (review 2026-08-01 §8). Care escalates by age but never
blocks (PRODUCTIONS_PLAN A4): under 14 days `--ink-faint`; 14–29 days the
same text in `--hold`; at 30+ days the text goes `--bad` and the row's
first action becomes `Back up now` with a `--bad-line` border; `NEVER
BACKED UP` stays faint. Backup age never enters the blocking list and is
never eligible for DO-THIS-NEXT; the Status view's ADVISORY divider may
carry one row for the active production only, at 30+ days.

**Inline rename** (PRODUCTIONS_PLAN A5, canonical — `inlineRename()` in
app.js, `.inline-rename` input). A label the user owns is renamed in
place: the label becomes an input at the same position and type size,
pre-filled and selected; Enter commits, Esc reverts, blur commits. Never
a dialog, never a separate edit screen. The affordance is a `✎` that
appears on hover of the label — always present for keyboard/touch (do
not gate it on hover alone in the accessibility tree). One helper serves
every host: the header production name and the library cards.

**Production card** (`.prod-card`, the Screenboard Library). Anatomy, top
to bottom: sans-bold name + Courier amber `OPEN` marker on the open card
(3px `--accent` left border, `--panel2` fill — never a badge; open is
navigation state, not approval) + Courier slug right · 5-cell reach band
(see Layout patterns) · Courier counts row (`n SCENES · n PANELS · n
BOARDS · n REFS`, or `NO SCREENPLAY YET`) · `DO THIS NEXT` block (Courier
amber kicker + one sentence, computed per production by the same rule as
the Status blocking list; `ALL STAGES CLEAR` in `--ink-faint` when
nothing waits — no verb, no amber; its line reads `NOTHING WAITING ·
LAST ACTIVITY <d MMM>` in Courier `--ink-faint` — never "Wrapped", which
asserts a production state the app cannot know (ratified 2026-08-01; the
switcher's all-clear preview is `CLEAR · n BOARDS` for the same reason)) · footer: care line left (escalation
per Registry rows), ghost actions right (`Back up`/`Back up now` ·
`Open` · `Rename` · `⋯` menu holding Duplicate and typed-name-confirmed
Delete via the app modal).

**Stage checklist** (`stageChecklist()` / `.stage-check`,
LOCKED_STAGE_PLAN L4, mock 12c). One bordered list for any stage's
reachable-but-empty state: kicker (`NO BOARDS YET — N STEPS LEFT`),
headline, one row per gate step. Each unfinished row IS the link — verb
(sans 600), one-line subtitle, Courier address (`STAGE 02 ↗`); the
current row wears the amber left border and `--panel2` fill; done rows
collapse to a single `✓` line; a terminal info row reads `NO ACTION
NEEDED`. No generic navigation button anywhere on the screen. Rows come
from `gateChain()` — real state, so completed steps drop off as they are
done; a checklist that doesn't move is a poster. Optional steps (the look
interview — blanks come back PROPOSED) list plainly with an `OPTIONAL`
suffix but never hold the `→` pointer and never count toward "N steps
left" — a gate must never claim a step the product does not require
(user-caught 2026-08-01).

**Derive affordance** (review 2026-08-01 §2). A ghost button at the field's
label row that deterministically fills an editable field from data the app
already has ("Derive from screenplay"). Never amber (not the region's
primary action), never a spinner — it must be instant; if it can't be, it
is a generation and belongs on a primary button with the `.busy`
vocabulary. Disabled with the reason stated when its source is missing.
The filled value is ordinary editable content; the button carries no state
and does not mark the field as derived.

**Project switcher** (`.brand-switch` / `.proj-menu` — review 2026-08-01
§7). Switching projects is navigation and lives on the header project name:
same Courier treatment plus a `▾` and hover border, opening a compact menu
of Courier project names (active marked with the `.cast-badge` grammar —
bordered `--ok`, never filled) ending in one `Manage projects…` text action
to Settings. Settings keeps the registry (rows + intake + backup), titled
`Projects — this install` — projects are per-install content while
engines/keys are install-level configuration.

**Vocabulary picker** (`roleDialog()`, `.role-suggest/.role-preview`). For
finite, load-bearing vocabularies (roles, and any future controlled names).
Suggestion chips above the field harvest existing app values — clicking
fills the field and the chip never stays selected; free text remains
possible but reuse is the easy path. Multi-select facet chips use
`.vchip.set` (ink on `--panel2`), never amber — amber selection fill is
reserved for single-choice chips (variant, filter). A passive Courier
`WILL BE STORED AS` preview (label faint, value dim, no field chrome) shows
the normalized value only when it differs from the input. Notes and other
provenance prose stay free text. Suggestion chips can be *grouped by
provenance* (`.obj-suggest`, object intake): groups under Courier faint
labels naming what picking one means — solid `.vchip` = harvested from
the library, the exact title guarantees the match (faint `· SCENE` /
`· GEOMETRY` suffixes); dashed `.vchip.loose` = a scene-paragraph noun
that will need evidence like any free-typed value. The same dashed = not-yet-real
grammar carries the governed-vocabulary **PROPOSED state** (`.chip.proposed`,
design languages and environments): dashed `--hold` border and text, suffixed
`· PROPOSED — CONFIRM / DROP` acting in place. Confirmation is the default
state — a confirmed entry is the plain chip/card, no badge, no color.

**Reading view** (`.modal.prompt-full`). The app dialog at
`min(900px, 94vw)` holding one scrollable Courier document on `--field`,
an identity line above it (Courier faint — what the document is), Copy +
Close. Copy feedback via toast with the character count. Use it for any
machine document too long for a rail — prompts, logs, raw JSON. Never for
forms.

**Recommendation** (`.rec-chip` + `.rec-reason`, ruled 2026-08-03). A
bordered `--ink-dim` Courier chip reading `RECOMMENDED`, always followed
by ONE sentence of reason on the same line. Never amber (a recommendation
is not the current stage, the primary action, or focus — it is a stated
fact), never ordering alone, never unexplained: a recommendation without
a stated reason is an advertisement. With no key behind it, it renders as
the gate grammar, never a preselected broken default.

**Credential row** (`.cred-row`, ruled 2026-08-03). One row per provider
in the §02 list: 36px Courier initials tile on `--field` · name + Courier
powers-and-limits meta (flex) · state · identity · actions, fixed column
widths so every action sits on a shared baseline. Connector states are
exactly four: `NOT CONNECTED` (hollow mark — the only disconnected term),
`SYNCED` (`--ok`), `401 — REJECTED <stamp>` (`--bad`; the cached catalog
stays visible with its age stated, enabled models stay listed and fail
loudly at render — never a silent substitution), `NO NETWORK` (`--hold`;
everything but Refresh and rendering works air-gapped). Rows expand in
place for auth — no modal — and the two auth kinds read differently:
one-click Connect only where the provider offers OAuth; a paste field
never dresses as a connect button.

**Capability badges** (`.cbadge`, ruled 2026-08-03). Courier, bordered in
their meaning's color, never filled: `REFS ≤N` `--ok` · `NO REFERENCES`
`--hold` · `4K NATIVE` `--ink-dim` · `2K MAX` **`--accent`** (the one
amber badge — a ceiling below the board bar is the fact that disappoints
after the money is spent, so it bites at the point of choice) · `$X/IMG`
`--ink-dim` · `NO PRICE` dashed `--line` (never invented) · `DEPRECATED
UPSTREAM` `--bad` (deprecated-but-enabled keeps a `--bad` left border and
STAYS enabled — we report upstream, we do not overrule the user) ·
`UNSUPPORTED SHAPE` dashed `--hold` (dimmed row, reason line never dimmer
than the name it explains).

**`modal()` field kinds.** Text, `textarea`, and **colour** (`.mf-color`,
ruled 2026-08-07): a Courier hex beside a native `<input type="color">`
stripped of its OS chrome and given the field's border — square at the
field's own height, so the pair reads as one control rather than a
control and an ornament. The hex remains the value of record; the picker
is a second view of it. A colour is the one value no amount of type can
show, which is why the native control is admissible in a system this
typographic. An empty one wears `.hatch-fine` — the pattern for any field
whose real value is a rendered thing, not text. A free-text field may
also carry **recall**: the last three values as `.text-act` beneath it,
filling the field when clicked. Recall, never constraint — a chip list
cannot express "no Onyx Unit black, and no reds".

**Card menus read top to bottom in increasing consequence** (ruled
2026-08-07). Duplicate, then Import backup, then Delete — terminal and
last, separated from what precedes it by the menu's own rule.

**The dropdown panel** (HARNESS_AUDIT R15, ruled 2026-08-14; first use:
the workbench palette selector). A ghost summary states the live outcome
(`AUTO · 2 NEWEST OF 19`) and opens a floating panel: `--panel` ground,
`--line` border, no shadow, no radius, no animation, never taller than
60vh, below-left of its summary unless clipped, closes on Escape and on
outside click. One pattern — the next dropdown is a reuse, not a
reinvention.

## Scrollbars

Scrollbars are chrome, not content. The global rules in `styles.css` cover
every scroll container — never restyle one locally.

- Thin (10px), square, thumb inset 2px so it reads as a 6px bar.
- Track invisible; the thumb is `--line`, `--ink-faint` on hover. No amber,
  no status colors — a scrollbar is never a signal.
- Overlays (`.lightbox`, `.cropper`) use `--line-soft` so the thumb doesn't
  glow against near-black.
- New scroll containers (rails, filmstrips, code blocks) inherit this
  automatically. If a thumb is invisible against a custom surface, fix the
  surface color, not the scrollbar.
- `overflow: auto`, not `scroll` — no dead tracks on content that fits.

Rejected reference cards dim the **image only** (`.ref-card.REJECTED img`). Never
dim the card — the rejection reason is the entire payload of a rejected card.

---

## Verifying against mocks

Every design mock is authored at **1360px content width**. A screen is not
done until it passes this loop:

1. **Seed the same data.** Load the app with demo state matching the mock's
   content. Text/count differences are expected; structural ones are not.
2. **Screenshot at the design width.** Headless browser, viewport 1360 wide
   (plus page chrome), full-page capture.
3. **Diff.** `pixelmatch`/`odiff` the capture against the mock. Read the
   marked-up output image; fix; re-shoot. Iterate until only content-driven
   regions differ.
4. **Assert the tokens mechanically.** Image diff catches layout; computed
   styles catch the rest. For each new component assert via
   `getComputedStyle`: font-family, font-size, colors, border, padding,
   letter-spacing against the mock's stated values. This is more reliable
   than eyes for hex values and 1px differences.

**What must match exactly:** tokens (hex, sizes, weights, spacing, borders),
structure (order, alignment, grouping, fixed column widths), and
**containment** — if the mock draws a bordered panel around a region, the
region is inside a bordered panel, not floating on the page.
**What never matches:** the demo content itself.

**The truthful deviation** (R19): the one sanctioned reason to diverge
from a mock without a designer round-trip is when the mock states a
falsehood about the system (mock 16b's "NO KEY HELD" vs the PKCE key
that really lives on this machine). The true statement ships; the
deviation is reported. Worked example: the OpenRouter credential row.

The most common failure is not a wrong value but a **dropped wrapper**:
content rendered at full page width because the mock's outer panel, its
padding, or its internal hairline was skipped. Check containment first.

---

## Sequence and gates

**Facts about an image ride ON it** (B10, 2026-08-16). An experiment that
changes output must be legible in its output: a take that rendered under a
cinematography grammar carries `GRAMMAR — <NAME>` in Courier on the hero
and in the lightbox, and a take that did not carries nothing. A fact that
is sometimes true is only readable if its absence is also a fact.

**A manifest belongs with the thing it becomes** (C6, 2026-08-16). What
is attached is counted where it is chosen — by role, `SUBJECT + PALETTE +
STYLE` — and listed in full beside the prompt it rides in, not beside the
picker. A palette composites to ONE plate and costs one of the fourteen
reference slots however many colours it holds.

**A migration has no surface** (A2, ruled 2026-08-16). §2.4's "a gate must be
readable as state before it is hit" governs **decisions the user still has**.
Legacy data we should already have migrated is not a decision — a screen
offering the choice is us asking the user to do our work. A migration runs at
boot, under three conditions: the change is **recorded** in the production's
own journal, the prior state is **recoverable** from an on-disk backup, and it
is **not a preference in disguise** (if two users could reasonably want
different outcomes, it is a decision and §2.4 applies in full). What §2.4
forbids is *unrecorded* mutation, not automatic mutation.

**A confirm guards the irreversible direction only** (A4, ruled 2026-08-16). A
confirm is friction spent on consequence: spend it entering a state that
changes output or destroys work, and spend nothing leaving one when leaving
restores what was there before. **An asymmetric confirm is correct, not an
oversight** — a confirm on the way out is friction on the act that makes an
experiment safe to run. Governs every toggle whose ON state changes what comes
out and whose OFF state restores byte-identical prior behaviour.

The product is strictly sequential: screenplay → bible → breakdown → lock →
panels → board. Gates must be **readable as state before they are hit**, never
discovered as an error toast. When you add a gated action:

1. Show the disabled control with `:disabled` styling (visible, not hidden).
2. State the unmet condition next to it, in Courier if it's a count.
3. Link to where it gets resolved.

"Only locked sheets generate" should be visible on the sheet, not a surprise on
the button.

---

## Adding a feature — checklist

- [ ] Does it belong to a stage, or is it a tool? That decides where it lives.
- [ ] Reused an existing class before writing a new one?
- [ ] Tokens only — no new hex, no new grey, no border-radius.
- [ ] Amber used zero or one time, and it's the primary action?
- [ ] Machine values in Courier, prose in Archivo?
- [ ] One `p.hint`; longer explanation moved to `title`?
- [ ] Screen still has exactly one obvious next verb?
- [ ] New grid tracks use `minmax(0,1fr)`?

**Precedence: written rule > mock.** When a plan's prose and its mock
disagree, the prose wins and the deviation is reported in the response
document — never silently reconciled either way. Worked example (ratified
2026-08-01): mock 10a filled two buttons amber; the "one primary action"
rule held, `Open` shipped ghost, and the ruling confirmed the mock was
wrong.

---

## Brand

**The mark ("15d2, three and larger").** A near-black `--field` tile, three
perforations per side in `--ink-dim`, two frames between them: the top one
`--accent`, the lower one `--ink`. It says what the interface says — one
thing leads, the rest support. Amber appears once and carries meaning.

**Two masters, not one.** `icon.svg` (3 perfs/side) renders everything 48px
and above; `icon-small.svg` (2 larger perfs) exists solely for 16px and
32px, where six tiny perforations would smear. It is the only sanctioned
deviation — never generate 16px assets from the 3-perf master. Masters and
the full raster set live in `brand/icons/` and are copied (not linked) into
`app/static/icons/` and `storefront/app/static/icons/`, served at
`/icons/` on both surfaces.

**Placement.** The icon may appear in-product — an About dialog, the
standalone build's splash, the storefront header — because it is the app's
own field colour spending amber the way the interface does. It must never
sit inside a working view where it competes with the stage band. No
inverted or light variant exists or is needed; never re-colour it, add a
gradient, round its corners (platforms apply their own masks), set it on a
busy photograph, or render it below 16px. The PNGs are full-bleed;
`maskable-512.png` alone carries a safe zone (art at 80%) and is used only
for the manifest's maskable purpose.

## Icons

- **Header marks: one square per AI role** (ruled 2026-08-03) — NARRATIVE
  and IMAGE, filled squares (never circles), Courier-labelled, carrying
  the worst state among everything that role needs: green ok · amber
  degraded-still-runs · red blocked · hollow not configured. The count is
  fixed at two forever, however many connectors exist.
- **Third-party marks ride transparent icons — app-wide** (SETTINGS_
  CONTROL_PANEL P3, designer-ruled 2026-08-05, extending F4): wherever a
  third-party service appears in the product — credential rows, model
  pickers, the marquee, connector modals, activity lines that name a
  provider — it is represented by its real brand icon: the LobeHub
  static set, dark variants, transparent PNG, served locally from
  `app/static/provider-icons/`, set on a `--field` tile with a `--line`
  border (36px in lists, 22px inline). Never favicons, never recolored,
  never on a light backing, never hotlinked. The Courier initials tile
  (`OAI`, `ORT`…) is the stated fallback when no icon exists in the set —
  and the only place initials may appear once an icon does exist is the
  OpenRouter tile, which has no dark mark (`ORT` stands). The marquee
  stays a masked, duplicated, ~36s auto-scrolling strip, still under
  `prefers-reduced-motion`.
- **Model imagery is the typographic tile plus the witnessed frame**
  (ruled 2026-08-03; developer mark upgraded by P3): a model tile's
  developer mark rides the brand icon where the set has one, Courier
  initials on `--field` otherwise (`BFL`, `IDG`…). No vendor thumbnails
  ever — a grid of third-party marketing samples is a slot machine and
  other people's marketing presented as our evidence. The only image a
  model may wear is a **witnessed test frame**: one standardised
  in-house prompt rendered through the user's own key (cost stated
  before the click), cached to disk, served from disk. Empty state is a
  stated `NO PREVIEW`, never a broken image.

## Do not

- **No italic.** The system has two voices and they are families, not
  slants; adding italic for emphasis is how a third voice starts. Emphasis
  is ink tier, weight, or position (B5, 2026-08-16).

- Add a CSS framework, or Inter/Roboto.
- Add gradients, rounded cards, drop shadows for decoration, or emoji.
- Introduce a new accent color, or use a status color decoratively.
- Wrap content in more nested panels — depth was the v1 clutter mechanism.
- Rename existing CSS classes. `app.js` generates markup against these names;
  the stylesheet was written to preserve every one of them.
- **Grant a feature an exemption from the two rules** (canon pass R1). A
  plan may not authorise amber outside its three roles; if a mark is not
  stage, primary act or focus, it is `--ink` or Courier. The composer is
  the worked refusal: five requested spends ruled down to two — the
  selection outline (focus) and Export-when-ready (primary act); the
  block chip became the tags-ride-the-image label, `AUTHORED` a plain
  Courier fact (amber marks what blocks, and an authored caption blocks
  nothing), and the stale acts equal ghosts.
- **Truncate a title** (STEP_SEQUENCE_SPEC §1.10, 2026-08-14).
  `Residence and Workshop Interior` and `Residence and Workshop Exterior`
  are the same string once cut. In a narrow rail the title takes its own
  row and wraps in full — height is the cheap axis there.
- **State a count without making it provable** (§9). `2 WITH A REFERENCE`
  requires a mark on those two. Never mix an image count against a group
  denominator — `12 OF 19 ATTACHED` claimed most references were attached
  when one group was selected.
- **Use two words for one state** (§10). `✓ REVIEWED` and `✓ CONFIRMED`
  on one surface invents a third state the head then miscounts.
- **Add a second bar** (canon pass R6). The coverage meter is the only
  meter. A capacity is a Courier number line whose colour carries its
  state — `FREE 214 GB OF 500 GB · 57% USED`, uncoloured while healthy,
  `--hold` when tight, `--bad` once a render would be refused.
- **Put a verb where it must wrap** (HARNESS_AUDIT U4, ruled 2026-08-14).
  `.ghost` and `.text-act` carry `white-space: nowrap`; if the label
  cannot fit, the container is wrong, not the label.
- **Offer two verbs for one outcome** (HARNESS_AUDIT R17, ruled
  2026-08-14). `Retire` and `Delete` both stopped a note carrying; one
  reversible act plus a stated state (`NOT CARRIED`) replaces both, and
  the destructive door moves out of pointer range (into the Edit modal,
  confirmed).
- **Dress dev tooling in product signals** (HARNESS_AUDIT R16, ruled
  2026-08-14). Tooling outside the product (the recorder chip, the
  harness chrome) is exempt from this system, but may not borrow its
  colours — a status colour on a non-product surface teaches the wrong
  lesson to the next reader. The recorder chip is `--hold`
  (attention-not-blocking); the harness staleness banner is `--bad`
  precisely because a stale harness does block trustworthy review.

---

## Uncanonized patterns

**Every new feature lands here until Claude Design reviews it** (rule of
2026-07-31) — genuinely new patterns AND pure-reuse features alike; the
latter noted "built from canon — review placement/copy only". New patterns
are additionally built with existing tokens and marked
`/* UNCANONIZED — date — feature */` in the CSS.

This table is a to-do list, not a home. At ~4 rows, tell the user the UI has
accumulated patterns worth a design review — they open their design-review
Claude chat (the one with this folder connected, which delivers `*_PLAN.md`
files), re-sync the folder so it sees current files, and ask it to review this
table. The resulting plan folds patterns into the sections above, and the rows
are then deleted.

**The store keeps its own queue.** This table covers the product app only.
Storefront work lands in `STORE_DESIGN_SYSTEM.md` → `## Non-canon —
awaiting review`, and is reviewed against that file's rules (its amber has
four sanctioned roles; this file's scarcity rule does not apply there). A
review pass should read both tables — they are different systems with
different vocabularies, and a ruling for one is not a ruling for the other.

> **State of this queue, 2026-08-22 — THIRTEEN rows against a threshold of
> about four.** It has not been reviewed since the pass that produced
> RULE_PASS_2 and TRIAGE. Three weeks of work sit here, and it is now large
> enough that reviewing it row by row is the wrong shape — several rows are
> the same question asked in different places.
>
> **The threads worth ruling on as threads, not rows:**
>
> 1. **Long operations that must be watched.** Three rows describe the same
>    surface: the screenplay read, its preview, and the bible/palette act.
>    One pattern (`.rd-*`) now serves all of them and is still uncanonized.
>    Rule on the pattern and three rows collapse.
> 2. **Gates.** Four rows are gates — the screenplay lock, the palette lock,
>    the tour's held step, the chain link. Canon has `.up-gate` (a faint line
>    under a disabled control) and now `.pal-gate` (a framed block that
>    out-weighs the control). One scale with two weights, or two patterns?
> 3. **Verdicts on a SET.** `.sw-collide` reports that a group of items
>    repeats itself, where every item is individually fine. Canon has no
>    vocabulary for this and it will recur — the same shape fits a board
>    whose panels are too alike.
> 4. **Controls whose verb changes.** The bible's one button and the panel's
>    grammar select both replace a choice-between-controls with a control
>    that knows the state. Is that canon now?
>
> The rest are placement and copy questions and can be ruled quickly.

| Date | Pattern | Used in | Why nothing existing worked |
|---|---|---|---|
| 2026-10-16 | **Time and Place before anything renders** (user: "We got the US Airplane problem again. Need to enter General Time and Place as soon as you hit the generate button"): every button that starts the world build — the screenplay upload, Process World Visualization, Run it again — first opens one dialog, `Time and place`, two fields pre-filled from the director's answers then the read's guess, both required, `Continue`. The hints are the user's own period copy and a place line in the same voice. The period card becomes `TIME AND PLACE`, the place under the time, and its Edit opens the same dialog | Status lead, stage 01 upload, Production Design world offer and the read strip | Built from canon (`modal()` fields). Review (1) a dialog on the upload itself, before the file goes up; (2) whether Place belongs on the card or deserves its own |
| 2026-10-16 | **Every generated picture can be changed** (rule 3, user: "We will provide the ability for a user to change EVERYTHING"): a design-language or environment page gains `Regenerate` (`Generate` when it has none) beside `Edit`; a subject's page gains a DESIGN LANGUAGE select — `From its description` or one of the production's languages — which decides the language its picture renders under. The thumbnail's stale mark reads `OUT OF DATE` (was `BIBLE CHANGED`): the palette and approved anchors now count, not only the Bible | Production Design item pages; the cast detail; design-language and environment cards | Built from canon (`.ghost`, a plain select). Review (1) whether the language select belongs on the character page or with the description's Edit; (2) still missing: replacing a thumbnail with your own image, and editing the logline |
| 2026-10-16 | **Production Design as a Bento overview with primary tabs and item pages** (PRODUCTION_DESIGN_R4_BENTO, design review): the title and its `?`, then a full-width tab bar on its own `--line` hairline — Overview · Style anchors · World · Cast · Bible · Locations — `--t-body`/600 Archivo, ~14×20 hit area, a Courier count after every label but Overview, the current tab `--ink` on a 2px `--accent` underline (the bar's one amber), the rest `--ink-dim`, hover to `--bg`. The tab bar is the only navigation; the step rail and the gutter step numbers are gone. **Overview**: the logline, then a 12-column grid (14px gaps) of named panels — `--bg` on a `--line` border with a header bar (name, Courier count, `Open →`) that opens the tab: Style anchors (12: world texture 2fr · cinematography · board rendering · palette strip .75fr, ~290px), Design languages (6), Environments (6, 2×2), Cast (8, one row of 1:1.25 portraits cropped from the bottom), and stacked Bible (section-group chips) and Locations (a bar per act). Picture tiles carry their name on the canon bottom scrim, anchors add their Courier kicker. **Tabs** show the existing stage parts — the four anchors in one group (world and cinematography two rows high, board rendering beside the palette, which now lives with them), the World grids at 3-up and 2-up with name, count and one line on the scrim, the cast screen, the sectioned Bible, the act workbook. **Item pages**: a page, not a modal — breadcrumb `← <tab> / <name>`, picture 1.586 at ~1.7fr beside a `--bg` panel (kicker, `--t-head` name, one line, count, locations, `Edit`), a filmstrip of siblings with the current one outlined amber; the character page is the cast detail; the anchor page is the picker as a 3-up grid with `IN USE` and "Anchor changed" | Production Design | Plan implemented as drawn. Review (1) the model test, not one of the six tabs, sits at the foot of Style anchors; (2) the anchor page lists the whole library (5–10 styles) where the plan says six; (3) the world-offer, period, rerun and open questions sit at the top of World — the plan does not place them; (4) the page still scrolls sideways under ~760px, from the header and band, which predates this |
| 2026-09-28 | **A design language generates its own picture** (user: "have a generate button that will generate an image. Before art bible, the thumbnail a progress spinner that says 'waiting for art bible'. Once the Art Bible is created, thumbnails will generate and populate these panels."): each `.lang-card` picture is, in order, its generated plate; `.busy.busy-inline.lang-wait` — a stacked spinner over a sentence-case line (`Generating`, `Waiting for art bible`, `Queued`); an approved panel in the language; or a stated blank (`No image model connected.`, `Didn't render.` with the reason on hover, `Not generated yet.`). A `.lang-gen` button in the picture's corner (Generate / Regenerate; disabled with a title when the Bible or an image model is missing). Once the Bible saves, confirmed languages with no plate render one at a time, once per page; PROPOSED ones only on Generate | Stage 02 → Design plan → design languages | New pattern — review (1) the button over the picture; (2) a spinner for a state that is waiting rather than working (the user asked for it); (3) that the plate now outranks an approved panel as the card's picture — "Examples will appear here from your panels." is retired |
| 2026-09-28 | **The rerun dialog is the rerun** (user: "The confirmation modal should execute the rerun. It should use the current AI model currently selected for script reads, not prompt for a new model." / "Format the confirmation modal so it is not ass."): `Rerun design review` opens a custom modal — the user's lead line, then three columns KEPT / ADDED / REPLACED, each under a 2px rule in its outcome colour (`--ok`, `--hold`, `--line-bright`; the colour is on the rule, never the word), and a footer with Cancel and the primary `Rerun` (a Courier cost line was there briefly; the user cut it). Confirming runs the read with the Settings script-read model through the same ladder Build Design Plan uses; the model picker no longer returns. Stacks to one column under 640px. Beside the button, the user's line: "Selecting will show confirmation modal and details." | Stage 02 step 2 | New pattern — review the three-column consequence layout as a reusable shape for any destructive rerun, and whether the button's explanatory line is still needed now the dialog carries it |
| 2026-09-28 | **The step rail reads as buttons, and lands below the band** (user: "I was not sure what I could click"; "make sure they go to the top line of that section, and the title is on screen"): each `.rail-chip` is now bordered `--line` on `--field`, 6px apart, `--line-bright` on hover — separators alone read as a line of labels. Every in-page jump (the rail and six others) subtracted a fixed 80px while the sticky header + band is ~137px, so titles landed under the band; one `scrollUnderBand()` now measures `nav#nav`. The screenplay file line and its `Open screenplay` left the stage head | Stage 02 head; every in-page jump | New pattern for the rail chip — review whether bordered chips compete with the pipeline band above them; the last step (TEST) still cannot reach the band because the page ends |
| 2026-09-27 | **A read says which draft it read**: replacing a draft does not re-read it, and stage 02 labelled the old read with the new draft's name. The lock line now names the draft the read was of, and when that is not the loaded draft its badge is `.badge.DRAFT` `OLDER DRAFT` instead of `READ`; stage 01's READ fact reads `3 LANGUAGES (OLDER DRAFT) · 11 LOCS` | Stage 02 read lock line; stage 01 READ fact | Built from canon — review the copy only |
| 2026-09-27 | **One control uploads the screenplay** (user: "you have two buttons. Upload a new draft and Choose File. That's confusing right?"): every screenplay form showed the browser's own file input — unstyled, `No file chosen` beside it — next to the verb, and the verb stayed disabled until the input had been used, so the live-looking button was the browser's and the one dressed as the action was dead. The native input is now hidden; the verb opens the file dialog and choosing a file submits, the dialog itself being the confirmation (cancel does nothing) — the shape `Add images` already had. Only the engine gate can disable it now. **Replace drops from `.primary` to `.ghost`**: always live now, it would otherwise put permanent amber on an occasional act on a stage whose next step is the band's | All three screenplay forms — the Status lead, stage 01's empty state, and stage 01 → Replace | Built from canon — no new pattern. Review (1) Replace as `.ghost` — the stage now shows no amber action once a script is loaded; (2) whether a draft replacement, which re-checks every cited quote, wants a confirmation step that picking a file no longer gives it |
| 2026-09-16 | **Two gates that were only pretending** (release review of .90, no new vocabulary): (1) the cast detail's **APPEARS IN** reserved a cell and then rendered it EMPTY for exactly the subjects that had a picture — the condition was inverted, so every cast subject showed a labelled blank where the blocker belongs (B3: a reserved shape states its blocker or is not reserved). It now says `NOT UNTIL THIS SUBJECT IS ON A BREAKDOWN` for everyone, cast or not, because nothing in the app maps a subject to an act. (2) The **generate gate** on the cast screen read a `state` snapshot taken when the stage was entered, so saving the Art Direction Bible in step 04 left `NEEDS THE BIBLE` under every generate button until the stage was left and re-entered — the gate now asks a live question and arms itself the moment the Bible saves | The cast detail; both generate buttons on stage 02 | A CORRECTION, no new pattern — review only that the APPEARS IN cell is now never blank, which means every cast detail carries one more line of Courier than it did |
| 2026-08-22 | **The breakdown intake has TWO doors again** (user: "I want two separate columns") — **this REVERSES C1 / RULE_PASS_2 C, ruled 2026-08-18**, which merged them, and it is written here so the next pass does not re-merge them from the same reasoning. That ruling gave three reasons and all three are answered, not ignored: it said the blank door was *"a strict superset"* calling the same endpoint — so the blank door now carries NO brief, NO paste and NO panel list, makes an empty sheet and nothing else, and the two call different endpoints (`/api/specs` vs `/api/specs/autofill`), which is what makes them two acts rather than one form with a hidden branch; it said *"amber sat on the superseded one"* — amber is on the AUTO door and the blank sheet's submit is a ghost; it said *"at 1440 the grid stacked"* — `.intake-doors` stacks at 980, verified side by side in a 1420 capture. The auto door keeps its own two acts behind one recomputing verb (Scan Screenplay / break down the pasted section); the third act it used to hide is the other door now **Rebuilt the same day from the user's own mock**: label-left `.door-row` rows so both doors sit at a readable height; **`What should I get?` IS the search** — every typed word must appear somewhere in a heading or its location, in any order, so `terra` returns all seven Terra Nova locations with their scene counts and `terra bridge` returns the one; locations lead, and picking either writes the brief the scene anchor matches on. A native `<datalist>` was tried first and withdrawn: it filters however the browser feels like it, cannot rank, and cannot show that a location holds seven scenes. **The search runs while you type, and the pick is a POINTER** (ruled same day, after a submit-only version lived for one afternoon): the search was moved onto the submit because results under the caret interrupted writing a brief — the user's reply was that it no longer auto-filled, so the suggestions are back on `input` and `focus`, and what the button does now is READ a saved scene rather than run a search. Picking a scene saves `{heading, line}`; the field keeps only the TITLE and the line beneath it states what was saved — `SCENE SAVED · LINE 2857`, Courier, `--ok` (a met condition, not an act, so not amber). **Everything else the pick knows moves into the paste row's slot** (user, 2026-08-22: "whatever lands in that What should I get field is awkward… all the other information, put it in a section below the select field and have it take the place of the Or paste a section area"): a `The scene` / `The location` row carrying `READ EXACTLY — LINE 2857` or `MATCHED BY NAME — 7 SCENES`, the composed brief as an EDITABLE textarea — it is the ask, and the composed sentence is a starting point — and a `Clear selection` text-act where `Open screenplay ↗` sits in the row it replaced. Removing the selection brings the paste row back. **The results list is also the door's source switch**: `None` and `Paste a section` stand above the matches in `--ink-dim`, because with a selection made the paste row is off screen and a switch you cannot reach is not one. Paste mode is STATED (`pasting`), not inferred from the box having text — the switch turns it on while the box is still empty; emptying the box is the one way back. The submit is `Scan Screenplay`, and it quotes the scene AT that line instead of matching the brief to a slugline — the match has landed on the wrong scene twice, and a location holding seven scenes cannot be narrowed by matching at all. Typing over the TITLE drops the pointer and the brief with it — typing means searching again, and an orphaned hand-edited brief would be invisible in a hidden row and still submitted. Editing the brief itself does not: they are two fields now precisely so the ask can change without the reference. A replaced draft makes the pointer refuse rather than read the wrong scene. A no-match says nothing at all — two versions of a message here were tried and both were noise over a field the user was still typing in. **The brief and the pasted section are alternatives** — typing in one makes the other unavailable, because `source_text` REPLACES the screenplay and a brief beside it would name material the model has been told not to look at. A panel-count dropdown lived here for an afternoon and was withdrawn when the mock kept the list | Stage 03, New breakdown | This is the 2026-08-06 **Two doors, one section** canon restored to the surface that was its own worked example — that rule is on line 254 and still cites Breakdowns, so canon and code agree again. Review (1) whether the reversal should be folded back into canon as-is or whether the merge's reasoning applies to some OTHER pair; (2) the blank door's short column beside a tall one, which the merge did not have to solve; (3) `SCENE SAVED · LINE 2857` — a field that reports a saved reference in Courier beneath itself, which canon has no vocabulary for, and which disappears the moment the field is typed over; (4) ONE SLOT holding either of two `.door-row`s depending on state, which is new — canon disables an alternative (`.is-off`), it has never swapped one out; (5) two action rows at the head of a results list, which makes a list of matches also a mode switch |
| 2026-08-22 | **The style pickers became document-backed, and rich** (user: "are there in depth prompts for each?"): world texture (5) and rendering style (9) were arrays in `app.js` carrying a one-line description and a ~60-character directive; they are now read from `docs/WORLD_TEXTURE_STYLES.md` and `docs/RENDERING_STYLES.md` in the same shape cinematography has used since 2026-08-16. The pickers upgraded themselves as a consequence: both now render the RICH card — full description, `Read the grammar` reader, an Avoid fence — where they previously rendered the plain card with a one-line `desc` and a `NOT` line | Stage 02, World Texture and Rendering Style pickers | Built from canon — the rich card already existed for cinematography. Review (1) whether the plain card still has any user at all, or whether it should be retired now that all three anchors are rich; (2) the two-up rich grid at the anchor column's width, which was designed for eight cinematography grammars and now also carries nine rendering styles |
| 2026-08-22 | **Picker plates are photographs, not diagrams** (user supplied the renders): cinematography (8 grammars) and world texture (5) now show THREE real frames per style — the same three subjects under every condition, so a set reads as one comparison rather than five unrelated pictures. Rendering style still shows its drawn `.rs-plate` diagrams, and a rich card falls back to its diagram rather than the `REFERENCE FRAMES — NOT YET IN THE LIBRARY` placeholder, which now appears only where a diagram is genuinely being shown | Stage 02, all three style pickers | Built from canon — `.rs-frames` already existed. Review (1) the mixed state, where two anchors show photographs and one shows diagrams in the same visual language; (2) `.rs-cards-rich .rs-frame` at 16/9, which makes a drawn plate take a photograph's shape so the two read as the same kind of thing — arguably they should not |
| 2026-08-22 | **DESCRIBE THE LOOK** (user: "the breakdown sheet is broken because — what is style reference?"): the gate chain's stage 02 link read `ADD STYLE REFERENCE` with a sub-line naming "board layout, cinematography and rendering plates — the three anchors", which named an anchor that is not one of these and miscounted the four as three. It now reads `DESCRIBE THE LOOK` — "any one of the four anchors — world texture, colour, cinematography, rendering style — in words or a picture" — and is satisfied by an anchor stated in EITHER form, where it previously counted approved images only | Status gate chain, stage 03's locked state | Built from canon — a gate-chain link. Review the copy only: whether a chain link should name a VERB (`Describe the look`) or a CONDITION, since the others in the chain are a mix of both |
| 2026-08-22 | **The bible is written and coloured in one act, watched** (user: "generating the art direction bible and swatches should happen in a single step ... same razzle-dazzle feedback as the screenplay read"): one press writes the bible, saves it, and proposes a palette per design language. A `.rd-*` progress panel — the read surface's own vocabulary, reused not reinvented — carries four phases: **ASSEMBLE** (local, real: one ladder row per design language, the director's answers beside it), **WRITE** (one call, `.busy` spinner, states it reports nothing until done), **SECTIONS** (the returned bible's own headings, and each language's row says `OWNS ITS COLOUR` or `NO COLOUR OF ITS OWN`), **COLOUR** (one call, then each row's cell becomes that language's real ramp). Plus `.sw-collide`, a **dismissible** `--bad-line` block reporting a measured verdict on the SET — 23 of 27 colours repeating across four languages | Stage 02, step 4 | Reuses the read panel wholesale; `.bb-ramp` and `.sw-collide` are new. Review (1) whether one pattern serving two long operations should be named canon now rather than sitting uncanonized twice; (2) `.sw-collide` — a verdict on a set, which canon has no vocabulary for: every item can be defensible while the set repeats, and it reports without blocking so it must not wear amber; (3) the ladder row whose right-hand cell changes meaning three times as the phases advance |
| 2026-08-22 | **One button, four verbs** (user: "I should not have to detail out how creating, editing and saving should work — make it all one button"; then "it should be at the top of the section — have a regenerate button only once created"): stage 02's Bible panel now carries ONE primary control at the top whose verb is a function of state — `Create Art Direction Bible` when empty, `Save Art Direction Bible` when text is pasted but unsaved, `Edit` when saved, `Save` while editing — plus `Regenerate`, which appears only once a bible exists and hides again while editing. Escape discards an edit; saving an unchanged bible re-locks without bumping the revision. Previously: stage 02's Bible panel had a gold `Draft Art Direction Bible` that drafted into an editor and stopped, and a grey `Save Art Direction Bible` underneath that was the only thing which actually opened Breakdowns. The gold verb is now `Create Art Direction Bible` and it saves what it writes. The grey button reads `Edit` over a read-only editor (`--field` ground, `--ink-dim` ink — not dimmed, which would say unavailable), becomes an amber `Save Art Direction Bible` while editing, and returns to `Edit` on save | Stage 02, step 4 | Built from canon — two existing buttons, one new read-only state on a textarea. Review (1) a primary verb that both generates and commits, which no other step does — everywhere else generation proposes and a second act accepts; (2) whether the grey button changing its own label is legible, or whether Edit and Save should be two controls with one disabled; (3) the read-only textarea's ground, which is the first place this system has used `--field` to mean *not being edited* rather than *input* |
| 2026-08-22 | **A panel can name or refuse the cinematography grammar** (user): the grammar was production-wide with no way to vary or suppress it per render, and the Production Design card carried a `RENDERS` on/off strip that has now been **retired** (user: "there should be no switch on the panels in the Production Design tab — that sets the default, it should be over-rideable on the panel render tab"). Two levers, not three. The camera row gains a `Grammar` select carrying the same three states every camera axis already uses — `— production default —`, `None — no grammar`, or one of the eight — saved through the existing camera amend, so it is journaled, re-stamps the lock and is refused once a take is approved. It appears only where a blank option exists, so the production-defaults card does not offer a control pointing at itself. The take's stamp records which grammar rode and whether it came from the panel or the production, and a panel that refused records `refused: true` | Stage 03 sheet editor, stage 04 workbench | Built from canon — the select is a sixth `.cam-field` in an existing row. Review (1) whether a grammar belongs in a row labelled CAMERA at all, since it is not a camera axis and the row's heading now undersells it; (2) `None — no grammar` sitting above the named grammars rather than at the foot of the list; (3) whether a panel that overrides the production default should say so on the card face, where today it is only visible inside the opened camera editor |
| 2026-08-23 | **The open questions state that they are optional** (user: highlight "Optional. You can do this over time"). The section header gains `OPTIONAL — YOU CAN DO THIS OVER TIME` in `--ok` green Courier beside the count. Green, never amber: amber marks what blocks, and this line exists to say the questions do NOT | Stage 02, Scene Scan → Open Questions header | New use of `--ok` for reassurance copy rather than a met condition. Review whether that stretches the token — the alternative was plain `--ink`, which did not read as highlighted |
| 2026-08-23 | **A design language's swatches approve as ONE palette** (user: "the swatches need to be approved as one... only one approve button"; "it should say 4 proposed, not 24"). The proposal viewer's rows keep per-colour `Edit` (rename + repaint + value-key pair) and per-colour `Reject` (drop one colour, the rest approve together), but the VERDICT moved to the footer: one `Approve palette` primary per group, `Approve all N palettes` across groups. The footnote `EACH VERDICT IS ITS OWN REFERENCE RECORD` became `A LANGUAGE'S SWATCHES APPROVE AS ONE PALETTE`. Every proposal row in the anchor column carries its own `Edit` / `Approve` text-acts — the ramp states every colour on the row, so a group verdict judges nothing unseen. The anchor badge counts GROUPS: a column of pending proposals reads `4 PROPOSED` (PROVISIONAL), an approved column reads the palette count, never the colour count; `Review all` names palettes too. Render-time was already one reference — `palette_plate.collapse` folds a language's swatches into one composite before the 14-cap — so the records stay per-swatch underneath and only the surfaces changed | Stage 02 Color Palette column, swatch viewer, Reference ramps | Amends the D8/R5 vocabulary: per-swatch verdicts are retired, the unopened-gate on Approve-all keeps its rule but the per-row Approve bypasses it deliberately (the row shows all its colours). Review (1) a `primary` inside a modal footer that also carries text-acts; (2) `ok-act` green on the row's Approve beside a plain Edit |
| 2026-08-22 | **The rendering picker becomes PARTLY photographed** (user supplied five renders). Five of the ten styles — Production Painting, Photo Real, Ink & Wash, Hand-Drawn Cartoon, 3D Rendered Cartoon — now show a real frame; the other five keep their drawn diagram, and `PLATES ARE DIAGRAMS UNTIL THE REFERENCE LIBRARY LANDS` stays because it keys off the CARDS, not the library. One frame per style rather than cinematography's and world texture's three. **RULED the same day, by the user: a row is as wide as it has frames** — `.rs-frames[data-n]` gives one frame the full card width and two frames a half each, so a lone render reads at the diagram's size instead of as a thumbnail beside it. B3 is untouched: nothing pads to three, the row stops pretending there are three. **Also ruled: the captured house plate opens like every other frame** — `.rs-shot` carried no `data-lb`, which is what the picker binds the lightbox to, so the production's OWN plate was the one picture in the modal you could not open. The drawn diagram still gets none: an SVG at 68×56 has no full size. Every openable frame now says so with `cursor: zoom-in` | Stage 02, Board Rendering picker | Built from canon. Review (1) a grid where a one-frame card sits beside a three-frame card and a diagram card, which is three shapes in one row — the widths agree now but the counts still do not |
| 2026-08-22 | **A tenth rendering style: `Rendered Illustration — No Visible Hand`** (user-directed, from a reference image they were trying to match). The gap it fills: their target was a high-finish digital painting with no visible mark, and the library had nothing for it — Production Painting is brushwork-supporting-form and Photo Real explicitly refuses illustration, so whichever they picked pushed away from the look. The user wrote the Image-Model Prompt; the Description, Operating Principle and nine Visual Mechanics are that paragraph split into the document's own sections, nothing invented beyond it. New `markRendered` plate diagram — the plate palette's own greys stepped as continuous tone, one sharp specular, one soft shape behind | Stage 02, Board Rendering picker (and every render prompt, via the Bible's Rendering Language) | Built from canon — the rich card and the plate vocabulary already existed, and the document is the only place the style is stated. Review (1) `No Visible Hand` beside Photo Real's `No Mark Of The Hand`, which are two subtitles a reader has to hold apart in one picker; (2) whether ten cards is past the point where the picker wants grouping — painted / drawn / technical — rather than one flat list |
| 2026-08-22 | **The palette adder is a button, not a live row** (user-hit: "I am still getting the odd Oxide color swatch that shows up when there are no other color swatches"). It was never a swatch: `.swatch-add` held an `<input type="color" value="#8a4b2e">`, which a browser draws as a filled rust square, sitting in the column of a production that had none — and `#8a4b2e` was a magic hex nobody chose, the same one seeding the swatch-proposal prompt's JSON example. `Add swatch` now opens the modal that already edited a swatch, so there is ONE statement of what a swatch is (name · colour · value-key pair) instead of two forms that had already drifted — the inline row could not state a pair at all, though the endpoint has always taken one | Stage 02, Color Palette column | Built from canon — an existing modal and an existing ghost button. Review (1) whether a colour input may ever sit unopened on a surface that also displays colours, since the two are visually the same object; (2) the dashed `.swatch-add` frame now holding a single button, which may want to be just the button |
| 2026-08-22 | **The Bible states when its medium disagrees with the anchor** (user-hit: Photo Real set, an oil painting back). The bible's `Rendering Language` section is now DERIVED from the rendering-style anchor and rebuilt whenever the anchor names a different style — so in the normal case there is nothing to show. What survives is the one case the app must not overrule: a director who edits that section by hand back onto a different medium. `#style-status` then carries a `REJECTED` badge reading `MEDIUM` beside the existing `REV n` badge, and one sentence naming both sides — "the Art Direction Bible's Rendering Language says Production Painting, and the board rendering style is Photo Real". The Model Test refuses on the same condition rather than spending a render proving it | Stage 02, step 4 Bible panel | Built from canon — an existing badge in an existing status line. Review (1) whether `REJECTED` is the right badge for a CONTRADICTION rather than a refusal — nothing here was rejected, two things disagree; (2) whether a status line is the right home for a condition that blocks a render two panels away, or whether it belongs beside the Model Test's own verb as a stated gate |
| 2026-08-22 | **Two controls stop speaking machine** (both user-directed). (a) The **board-type select** offered `LIGHTING_STUDY` — a machine token on screen, which the user had already ruled out the same day on `BOARD_LAYOUT_STYLE` ("that underscore is not for end users, has no meaning"). `BOARD_TYPES` has carried `label: "LIGHTING STUDY"` since it was written; the sheet editor rendered through it and the intake rendered around it. One list now, with each type's definition on it, composing BOTH selects' tooltips — the intake's named three of the five, and the intake is where a sheet is made. (b) The wizard's **Camera grammar** hint read "the production default — every panel inherits it unless it overrides", which describes the mechanism; it now reads "choose the default lens — you can override it when you render", which describes what the reader does | Stage 03 New breakdown + Blank sheet, stage 03 sheet editor, stage 02 Camera grammar | Built from canon — no new pattern, two labels and two tooltips. Review the copy only: whether a hint should state the MECHANISM or the READER'S NEXT ACT, since this system has both and they are not interchangeable |
| 2026-08-22 | **A gate you cannot act through** (`.pal-gate`, user: "it's not disabled, totally unclear, I can add swatches — disable this section with an obvious callout on why"): stage 02's Color Palette manual swatch adder is genuinely disabled — every input and its verb — while no Art Direction Bible is saved, behind an `--accent-line` framed, `--accent-soft` filled block with a Courier amber kicker `LOCKED — NO ART DIRECTION BIBLE` and one 12px sentence, the user's own copy verbatim: "Color swatches reference the Art Direction Bible once created. **Step 4**" — the step named in bold amber inline, with **no verb** (ruled 2026-08-22: the step is on the same page and a button that only scrolls is not worth a primary's weight). Everything in the column that STATES a palette locks together — the swatch adder, `In words` and `Add images` — and the block sits above the first of them; only the existing thumbs and their viewer stay reachable, because those only read. It is the column's only amber while locked, and it removes itself the moment a Bible exists | Stage 02, Color Palette column | New pattern: canon has stated gates (`.up-gate`, 9.5px `--ink-faint` beneath a disabled control) but nothing for a gate that must OUT-WEIGH the control it governs. The faint line was tried first and the user's reply was "totally unclear" — it is compliant and unreadable beside a live input. Review (1) whether `.up-gate` and `.pal-gate` should be one scale with two weights rather than two patterns; (2) amber-on-amber-soft as a block fill, which no other surface uses; (3) **the product question underneath**: a hand-added swatch is attached to the Bible draft as a reference photo, so gating it removes the director's ability to state palette colour BEFORE the Bible is written. The user asked for the gate knowing the column also holds `Add images` and `In words`, which stay live; if colour-in-advance matters, the gate belongs on generation only |
| 2026-08-21 | **Preview the read** (owner tools only): Settings &rarr; Debug tools gains a `Preview the read on stage 01` verb that replays the reading surface against the screenplay the install already holds. It walks the SAME local parse the real read does, so the ladder, the snapshots and the observations are real; what it cannot do is call a model, so it stops at a fourth phase, `previewed`, which states `PREVIEW ONLY — THE PARSE IS COMPLETE AND REAL. NO MODEL WAS CALLED, SO THE READ'S OWN FINDINGS ARE NOT HERE.` and offers `Close preview`. The header's engine slot reads `PREVIEW — NO MODEL CALLED` in place of an engine name | Settings &rarr; Debug tools; stage 01 | Built from canon — review the copy and the fourth phase only. The panel itself is the 2026-08-20 read surface. Worth a ruling on (1) whether a phase strip that stops short should show MODEL and FOUND at all, or drop them — today they sit unlit, which reads as "not yet" rather than "not coming"; (2) whether an owner-only preview belongs in the Uncanonized queue at all, since no customer can reach it |
| 2026-08-20 | **The read, as it happens** (user: "this part needs to be fun"): the screenplay's read takes minutes and reported itself with two toasts and nothing between them. A panel now leads stage 01 for the duration — a **scene ladder** (one Courier row per parsed slugline, its bar filling over the dwell), the scene's **own lines set as screenplay** beside it, and a ticker of observations that are counts (`VERA speaks in 3 of 5 scenes — probably a lead`). Three phases as a sentence, not a bar: PARSE (`--ok`), MODEL, FOUND. The panel's **one amber is the bar of the scene being read now** — the phase strip deliberately yields it, and during MODEL there is no amber at all, because nothing is current. Everything shown is parsed locally from `GET /api/screenplay/digest`; the model's phase says in words that it has one call and no per-scene progress to report, and is given no bar to lie with | Stage 01, while a read runs | New pattern: a **progressive** meter, which canon does not have — `.loc-meter` counts coverage in four fixed segments and is finished the moment it is drawn. Review (1) whether live feedback for an opaque remote call should be made of local work at all, or whether that is a borrowed progress bar wearing an honest label; (2) the ladder's dwell — it is paced to ~60s regardless of the real call, so a fast read finishes with bars still filling and a slow one sits in MODEL; (3) the screenplay-format snapshot, which is the first place the app sets the script as a script rather than as data; (4) whether FOUND should stay in this panel or hand off to stage 02 **Amended 2026-08-21 after the first watched run:** the panel is a FIXED height end to end — the snapshot column re-flowed per scene and the finding feed grew as it filled, so the surface popped for the whole read; both are reserved now and long content scrolls in place. The findings moved off the footnote and onto their own `--field` ground with an `--ok` rule, at 13px, newest at full ink and older ones stepping back. The MODEL phase gained the app's own `.busy` spinner reading `Scoping production needs`, and while it runs `body[data-read-busy]` disables every action and field in the view — navigation deliberately excluded, since locking someone out of their own app for the length of a model call is worse than the double-spend it prevents. |
| 2026-08-18 | **The screenplay is locked until a model is connected** (user, reversing two rulings from the same day's pass): `POST /api/screenplay` refuses with 423, both upload forms disable their file input and their verb, and the condition is stated beneath in Courier with `Connect one ↗` beside it. The Status lead no longer renders the upload form when it cannot be used — it falls through to the promoted `KEY` blocker, so the lead never names an act the studio will refuse. The `KEY` row now **leads** the blocking list. The walkthrough starts on Settings → AI & engines on a **third tour surface, `page`** — docked in a corner, **no scrim, no cutout, the page fully usable** — because OpenRouter, OpenAI, Gemini, Anthropic and a custom endpoint are all correct answers and a cutout around one of them would be the app recommending it. Held until a credential exists, skipped for a studio that already has one. Meanwhile **every stage in the band is locked by the app**, with the credential as the first link in the existing gate chain — so someone who skips the tour meets the same wall and the tour explains the gate rather than being it | Status lead, stage 01, the blocking order, the walkthrough | **This reverses TRIAGE §3.1 and §2**, which removed the walkthrough's credential step (*a tour does not teach what a blocker already states*) and kept the upload unblocked with the screenplay leading (*the upload needs no engine and is the root dependency*). Both were sound before the user ruled that the upload requires an engine; that premise is now void. Review (1) whether a tour step held on a credential is still a tour or has become a wizard — it is the only step in the app that cannot be passed by reading; (2) the `page` surface itself — a tour popover with no scrim is new, and it raises whether a step with nothing dimmed still reads as part of a sequence; (3) the gate line's tier, which sits under a disabled control rather than beside it; (4) whether `DO THIS NEXT` should ever be a blocker's own text, which it now is on a keyless install |
| 2026-08-25 | **The production camera card is retired** (cinematography plan A4): the `Camera grammar` card inside the Cinematography anchor on stage 02 is removed — the row of five selects and its saved-status line. Consolidation put it there on 2026-08-16 because it could contradict the anchor beside it; that was the right diagnosis and the weaker cure, since a production-wide `Eye level · 24mm · Level · Wide` nobody chose still rode every prompt as a directive. The anchor's copy now says each grammar carries the framings it sanctions. `camera_defaults.json` survives as a silent fallback and the panel camera override is untouched | Stage 02, Cinematography anchor card | A REMOVAL — review whether the anchor card reads complete without it, and whether anything is now missing from stage 02 that a director expects to set there |
| 2026-08-25 | **Why this framing, and where it fights** (cinematography plan A3): a `.cam-note` under the framing select, empty most of the time. It carries the one line the breakdown pass wrote saying why that row and not its nearest neighbour, and — where the chosen row is not one the panel's grammar sanctions — a sentence naming the disagreement and the rows that grammar does sanction. A statement, never a gate: choosing a framing that pulls against a grammar is a director's decision. The select keeps showing a held row it does not sanction, labelled `— outside this grammar`, because dropping it would silently replace a deliberate choice on the next save | Stage 03 breakdown row, stage 04 workbench | Built from canon — `--ink-faint` prose, no amber. Review (1) whether a disagreement this soft is soft enough to be ignored entirely; (2) it is the first prose sentence inside a `.cam-field`, which forced a voice reset against the axis-label rule; (3) whether `— outside this grammar` in an option label is clear or reads as an error |
| 2026-08-25 | **The framing a panel renders at** (cinematography plan A2): a `Framing` select beside `Cinematography` in the camera row, on both the breakdown row and the panel workbench. Every option states its optics — `Intimate close-up — 75–100mm, f/2–2.8` — and the inherit option names the row it would inherit rather than saying "production default". Options are only the framings the panel's grammar sanctions, redrawn when the grammar changes. A matching `.shot-tag-framing` joins the take's badge stack, one step below the cinematography tag, stating focal length, aperture, focus and any modifier count | Stage 03 breakdown row, stage 04 workbench, take badge stack | Built from canon — the same `.cam-field` select as the five camera axes, the same right-hand badge stack. Review (1) whether a select is the right control for twenty options with two facts each, or whether this wants the rich style picker the grammars use; (2) the badge stack is now four tags deep in one corner; (3) `None — no framing` sits above the real options, matching the grammar select, but reads oddly when the list is all twenty |
| 2026-08-29 | **The cast screen** (PRODUCTION_DESIGN_UI_PLAN §3.4, revised): a roster grouped by kind under Courier kickers, six up, each card led by its picture at the subject's own ratio — `.8` for a character, `1.85` for a vehicle or prop, never letterboxed into the other — with name, subtitle and photo count beneath. The uncast sit under a hairline as dashed chips with the manual door inside the same block, because they have no picture and a list is the honest shape. Clicking a card opens a DETAIL SCREEN, not a modal: hero at the subject's ratio, an alternates filmstrip ending in ADD ANOTHER, then WHO THIS IS, WHAT RIDES EVERY PROMPT as rule-marked traits, and LIVES ON / RIDES AS in Courier | Stage 02 step 03 | Built from canon. Every door still goes through the one cast modal and the one photo chooser; the screen writes no card itself. Review (1) a detail with no photograph is a large hatched panel stating its blocker — right, or too big; (2) the roster and the Reference/Subjects shelf now show the same cards two ways; (3) six-up at 1420 gives a character card ~210px |
| 2026-08-29 | **The Bible reads as a document** (PRODUCTION_DESIGN_UI_PLAN §3.5, revised — the plan calls this "the ruling that matters most in this section"): three views over one file, behind a `READING | MARKDOWN` segment with the file path beside it. READING is the default and renders the markdown — `#` a 30px title, `##` a 19px Archivo heading over a `--hairline` rule in the document's OWN casing, `###` a Courier kicker, prose at 15.5/1.7 on a 68ch measure, an Avoid list as bordered chips, `**Design language:**` leads as grey inline labels, and a design language's own reference frame and swatch ramp beside it where the production has them. MARKDOWN is the literal file, read-only, under the parse warning. A third column carries the section index, WHAT WROTE IT anchor thumbnails, and the self-check | Stage 02 step 04 | Built from canon plus `.bible-doc` and `.bible-rail`. The renderer never writes, supports only what `draft_bible` emits, and escapes everything. Review (1) three columns at 1420 leaves the doc at 68ch with air either side; (2) whether MARKDOWN should be a view or a download; (3) the `##` under `## Design Languages` are language names and render at the same weight as real sections |
| 2026-08-31 | **The logline leads the stage** (user-directed): it leaves step 2's read strip for its own unnumbered `.wiz-logline` section above Style Anchors — intact, same markup, same amber rule, same 720px measure. A numbered step promises something is done to it there and nothing is; it is what the read understood the film to BE, and every step below answers to it | Stage 02, above step 1 | Built from canon — transliterated, not reinterpreted. Review (1) an unnumbered panel in a numbered column: does the rhythm hold; (2) whether PERIOD should follow it up rather than stay in the tile strip |
| 2026-09-01 | **The casting modal asks for the profile, and offers the second door** (user-caught): the profile field and the generate option were built on the cast DETAIL — the surface reached AFTER casting — so the one place a subject's words are first written had neither ("None of your changes seem to be in"). The modal now carries *Who this is* beside *Identity*, and a `.cast-gen` checkbox beside the photo tray that renders once the card exists, with the spend stated on the option. **Its type was also brought back to §1.3**: it had drifted to four sizes — 9, 10, 10.5 and 12.5 — three under the 11.5px floor, and the user could not read them. Now three: 15px title and closing verbs, 11.5px everything else | The casting modal | Built from canon. **The type fix is scoped to `.cast-modal` on purpose** — `.f-label` is 10.5px and `.hint` 12.5px APP-WIDE, which is the same drift on every other surface and deserves one deliberate pass rather than a side effect of a casting fix. Designer: is that pass worth doing? |
| 2026-08-31 | **A subject has a profile, and two doors to a picture** (user-directed, finishing §3.4's detail): a subject had ONE text field and the mocks show two sentences — the role on the roster card, the profile on the detail — so `description` is its own field now, shown as WHO THIS IS and edited by *Edit the description*. The filmstrip ends in the plan's dashed `.cd-more` **GENERATE ANOTHER**, and the acts row gains **Generate one** beside *Attach a photograph*: it renders from the subject's own words under the Bible and the approved anchors, at the subject's own ratio (4:5 character, 16:9 vehicle/prop — never letterboxed), and lands exactly where an upload lands, an APPROVED reference carrying the subject's role. The spend is stated beside the buttons, never discovered after. APPEARS IN states what would make it knowable rather than guessing — nothing in the app maps a subject to an act. The hero column went 560px→380px, the mock's proportion | The cast detail | Built from canon — `.ghost`, `.busy`, the same `--hold`/dashed vocabulary. Review (1) three ghost buttons in one row; (2) the header says N PHOTOS where the mock says N SCENES — scene counts per subject do not exist |
| 2026-08-31 | **The findings show what the read found** (PRODUCTION_DESIGN_UI_PLAN §3.3, the other half never built): design languages were Courier chips and are now image-led `.lang-card`s leading with a reference actually scoped to that language (`store.reference_language`), stating the blank when there is none; environments were a grid of cards stating a COUNT of locations and are now `.env-row`s NAMING those locations in Courier; and a new `.subj-rail` shows the subjects the read found as chips — dashed until cast, solid once carded — under **Cast what is uncast**, since the SUBJECTS counter previously pointed at a step without ever saying what it counted. NOT built: the plan's 120px thumb per environment row — an environment has no picture anywhere in this app and a slot that can never fill is worse than no slot | Stage 02 step 2, the findings | Built from canon. **Designer: where should an environment's picture come from?** That is the one part of §3.3 left open. Also review (1) four stated-blank language cards on a fresh production — is the hatching worth it before any reference is scoped; (2) `+ ADD DESIGN LANGUAGE` now sits in a row of 190px cards |
| 2026-09-01 | **"NO ENGINE" becomes "NO AI MODEL", and a suppressed install stops seeing the setup form** (user-directed): "engine" is this codebase's word for a provider — the band chip, two dropdowns and two gate lines now all say NO AI MODEL, which is what Settings calls it and what the store sells. And Settings picks between its setup form and its control panel on `any_credential`, which the dev key-guard makes false — so a CONFIGURED install met "Connect to many models" and a row of Authenticate buttons, and the row taught yesterday to say KEY SAVED — HIDDEN never rendered. The choice is configured-OR-suppressed now | The nav band; Settings / AI & engines | Built from canon — copy and a branch condition, no new tokens. Review (1) whether "AI model" should replace "engine" in the CODE's vocabulary too, not just the copy; (2) the suppressed row's remedy is a shell command in a GUI |
| 2026-09-01 | **A credential the process is hiding says so, instead of offering Authenticate** (user-caught): the dev loop blanks stored keys so a mis-click cannot spend, and does it by making the process unable to SEE them rather than by editing the file — so the Settings row rendered identically to an install with no key and invited the user to add theirs again ("my api key is not saving"). It was saving every time. The row now carries a `--hold` mark, `KEY SAVED — HIDDEN BY THIS DEV SESSION`, and the command that lifts it in place of the button. New: `.cred-fix` | Settings / AI & engines | Built from canon — `--hold` and Courier for a machine fact. This is the THIRD surface this one guard has misreported (a stale PASS badge 2026-08-16, the nav band and this row 2026-09-01); review whether the suppression deserves one banner on the page rather than a per-row line |
| 2026-09-01 | **Stage 01 stops waiting for an engine, and the gate names its real condition** (user-directed; AMENDS the ruling of 2026-08-18 that with no model connected the whole pipeline waits): uploading a screenplay spends nothing — the READ spends, and has its own gate — so stage 01 is no longer locked on a missing credential. Everything downstream still is. Separately, `capability` now reports `keys_suppressed`, and the lock popover distinguishes "no key" from "your key is saved, this dev session is hiding it so a mis-click cannot spend" | The nav band's lock popover | Built from canon — no new tokens. Found because the dev loop's spend guard made the app look un-configured and it sent the user to Settings to add a key already saved there ("I added key and cant access the screenplay tab"). Review whether the 01 sub-line should say anything while the rest of the band is locked |
| 2026-09-14 | **Stage 01 loses its second route to stage 02** (user-directed: "remove this button"): `Review the read on Prod. Design` sat under the DOWNSTREAM OF THIS FILE counts. It was added 2026-08-31 to replace a button that removed itself after seven seconds — the TIMER was the fault and stays fixed; the button was the wrong repair. The numbered pipeline band is the navigation, it is on every view, and `02 PROD. DESIGN` is one click from that panel at all times. A second route under a block of counts competes with the band that already does it. The counts themselves are untouched | Stage 01, the downstream panel | Built from canon — a control removed. Review whether any OTHER stage carries a duplicate route the band already provides; this was the only one on 01 |
| 2026-09-14 | **The locations table stops shouting** (user-caught: "this doesnt look corrected. Is it?" — it was not): two things the 09-13 copy pass classified wrongly. `NEEDS THE BIBLE` sat on all seventeen rows, one fact restated per line beside a SHEET column already reading NONE — it is one sentence above the table now, with the route to step 04, and the cell is an em dash. And `TURNS ON — <23-word narrative sentence>` was `.toUpperCase()`d into Courier: I had kept it as "provenance", but provenance is a screenplay quote with a page number, and this is prose. It is Archivo in its own case now, with only the TURNS ON kicker left in Courier. The ENVIRONMENT column header dropped its `— ITS VISUAL RULES` | Stage 02, the locations table | Built from canon — two rules already written, applied where they had not been. Review whether the act group's `READ — 7 · SHOWING 5` and the `Expand — 2 more` row read clearly now that the block around them is quieter |
| 2026-09-13 | **Say it once, or show it** (COPY_DISCIPLINE_2026-09-13): the stage had grown a second layer of copy — an uppercase Courier aside beside most controls, restating what the control already did. Each was true and together they made the screen unreadable. Eleven removed or cut to a mark on stage 02 and the cast screen: the design-plan and cast subtitles, the second-read merge note, `EVERY CARD HERE IS A CARD ON REFERENCE / SUBJECTS`, `THESE HAVE NO PICTURE, SO THEY ARE A LIST`, the locations' `EACH BECOMES ONE BREAKDOWN`, the ENVIRONMENTS / SUBJECTS / OPEN QUESTIONS definitions, `IT NEVER EDITS · NOT RUN ON SAVE` → `ADVISORY`, `OPTIONAL — YOU CAN DO THIS OVER TIME` → `OPTIONAL`, and three Bible state sentences. Cost is a token: `1 RENDER`, `2 RENDERS PER ENGINE · SPENDS MONEY`. A locked segment now DIMS to `--accent-line` and drops its borders to `--hairline` instead of carrying two sentences | Every surface | Built from canon — words removed, no new pattern. Review the four judgement calls where I kept something the mechanical rule would have cut: `SECTION HEADINGS ARE PARSED — DO NOT RENAME` (a footgun in a free-text editor), `ESC DISCARDS` (a control with no visible label), `SAME LOCATION · SAME BIBLE · SAME ANCHORS` (a ·-run, so data by the plan's own test), and `LOCKED — NO ART DIRECTION BIBLE` (a refusal) |
| 2026-09-13 | **The type scale is one table, and the app is 20% smaller** (user-directed: "everything should be reduced by 20%... You should have a table of strings and font sizes and be able to change like 5 lines in settings. If its not set up that way - fix that"): four plans and two rulings moved this scale in one day, and each move meant rewriting 300–550 literal declarations and then chasing every test that pinned a number. Every font-size is now one of eleven ROLE tokens — `--t-kicker` … `--t-prod` — each `calc(<base>px * var(--t-scale))`, declared once at the top of `styles.css`. 675 literals across both stylesheets and all the markup became token references; zero literals remain, and a test fails the build if one returns. Tests pin the ROLE, never the number. The 20% is then `--t-scale: .8`, a single line | Every surface, both apps | Built from canon — no new visual pattern, the same ladder scaled. Review (1) at `.8` the smallest rendered glyph is 7px against 10px at `1` — the 10px ink floor ruled on 09-12 no longer holds, by the same user's later instruction, and the knob makes it one edit either way; (2) the scale yields fractional sizes (13.6px, 17.6px, 26.4px) which render fine but read oddly in devtools — whether the bases should be re-chosen so `.8` lands on integers is a designer's call |
| 2026-09-12 | **The scale is TYPE_SCALE_R2 × 1.5** (designer plan + user ruling): R2 supersedes the floor's type table and is right that a flat floor made kickers, captions and body read as one size — but its ladder is font-size, and its floor tier measures 7px caps / 5px x-height here, under the same day's ruling. The user ruled proportional: R2's ratios, the user's floor, so the ladder is multiplied by 1.5 and its floor tier lands at 10px of ink. Live tiers are 15/17/20/22/33/36 against two before. **15px and 17px Courier are conditional** — they clear the floor on cap height and fail it on x-height, so a rule earns one only by declaring `text-transform: uppercase` or by being MEASURED rendering uppercase on the page; 291 Courier rules were classified that way and 10 were held back at 20px for rendering lowercase | Every surface | Review (1) only 90 of 320 Courier selectors are reachable on this project's unlocked stages, so the tight tiers are populated for stages 01–02, Settings and Projects and conservative elsewhere — they grow as breakdowns/panels/boards become reachable; (2) the top of the ladder is now 48px, which is large for a production title; (3) `.prod-actions` and `.prod-card-head` gained `flex-wrap` to survive 1280px |
| 2026-09-12 | **The 10px glyph floor** (user ruling: "no case - upper or lower should be smaller than 10 px ever"): a floor on INK, not on font-size, and it binds on x-height rather than cap height because lowercase is the smaller of the two. Measured, Archivo needs 18px and Consolas 20px to put a lowercase letter at 10px — so body prose is 18px and ALL Courier is 20px. Everything below is retired. Courier is one size rather than 15px-for-caps / 20px-for-lowercase because CSS cannot select on case: the per-rule version was wrong three times running as more specific rules kept winning. The cast ribbon's names wrap to three lines, `.lang-card` widened to 240px, `.prod-grid` took `minmax(0,1fr)` | Every surface | RULED by the user, and it is a large change: type is ~30% larger everywhere and the app is much less dense. Review (1) whether 18/19/20/22/24/34 is the scale you want or whether the upper steps should stretch with it; (2) `-webkit-line-clamp` truncations (the anchor cards' descriptions) now cut mid-word, because the same box holds a third less text; (3) the storefront still has the OLD floor entirely — 9px and 9.5px throughout |
| 2026-09-12 | **The type floor is measured in CAP HEIGHT, and the Courier step is 15px** (user-caught: "site still has 9px tall fonts"): LEGIBILITY_FLOOR names its fault as "Courier labels rendering at 8–9px cap height" and prescribes a 13px font-size. Measured by pixel scan, Courier New's cap is 8px at 11.5, 13, 14 AND 15px — it is hinted flat — so implementing the plan exactly moved the rendered letter height by zero and left the fault it was written for. Both levers that reach cap height moved the minimum needed: `--mono` leads with Consolas / Cascadia Mono (Consolas is NARROWER than Courier New, so no label costs more room), and the Courier step is 15px, which renders the 10px cap Archivo gives at the 14px prose floor. Every Courier rule now carries a size, because one inheriting the 14px body rendered 9px caps | Every surface | **Needs a ruling on the FACE.** Rule 2 names Courier and this changes which mono actually renders — one line in `--mono` reverts it, at the cost of 8px caps. Also review (1) the 13px step is now unused, so the live scale is 14/15/16/17/19/20/24/34; (2) `.prod-grid` went to `minmax(0,1fr)` because 15px Courier pushed it 45px past a 1100px window |
| 2026-09-12 | **The colour floor is measured, not listed** (LEGIBILITY_FLOOR_DELTA_2026-09-12b): the first pass ported a LIST of greys; the delta rules that the implementation must port the RULE — every text colour measures ≥ 7:1 against the surface it sits on — and says "a lint that walks computed styles is the right shape". It is one now, and it found what a list could not: `--hold` (#7d8fd0, 5.70:1) colouring 29 glyphs and `--bad` (4.61:1) colouring 44. Both move to the RULE beside the words, which is where the delta already put red: a held or failed thing carries a 2px left rule or its own border and reads in `--ink-faint`. Ten marks whose state was ONLY a colour (`.stor-line.hold`, `.req-mark.hold`, `.gen-warn`, `.made-blocker`, the `.rail-mark` and `.prod-care` families) would otherwise have become three identical greys; they gained the rule instead | Every surface | RULED. Review (1) `--panel2` is the one ground where the plan's own inks land under 7:1 — 6.56 for `--ink-faint`, 6.96 for `--accent` — and fixing it means darkening a surface token the floor does not mention; (2) `--hold` now colours nothing anywhere, so "proposed" reads as a dashed border rather than a blue word; (3) a danger button's label is ink and its border carries the red |
| 2026-09-12 | **The legibility floor, app-wide** (LEGIBILITY_FLOOR, delivered in `design_handoff/font_updates.zip`): 14px is the floor for anything a person reads, 13px for a Courier kicker and nothing else may be 13px; the scale is nine steps and no size sits between them. 499 of 549 declarations moved. Colour: the four ink tiers are redefined so body and label text measures 7:1 on the app's darks — the audit found `#6b7278` glyphs on `#0b0c0e` at about 4:1, and since that value WAS the FAINT tier the fault was in the token rather than in any one rule. The old greys survive as `--line-strong` / `--line-bright` for hairlines, dashed borders and underlines, which is all the plan ever allowed them. Both halves are now asserted mechanically over the whole stylesheet (`TheLegibilityFloor`), because the previous answer — each plan raising its own labels and naming the drift as a later job — is how it survived three passes | Every surface | RULED, not for review — the plan supersedes §2.2, §2.3's greys and the type scale table of PRODUCTION_DESIGN_UI_PLAN. Review only the consequences: (1) a disabled button's label is now readable ink, so a disabled control reads less dead than it did — the plan leaves no colour for "inactive"; (2) the cast ribbon's names wrap to two lines because they no longer fit on one, per "give the label the room"; (3) surfaces that had three or four label sizes now have one, since everything under 13px collapsed onto it |
| 2026-09-12 | **The design-language card stops speaking in mechanism** (user-directed: "I have no idea what these blank spots are and neither will our users"): the header drops its subtitle to just `DESIGN LANGUAGES` — the explanation belongs behind the `?`, which is what the `?` is for. The card's picture now comes from an **approved panel rendered in that language** (`GET /api/design-languages/examples`, one walk of the sheets) instead of a reference plate scoped to it: a reference is an INPUT to a render, and "scoped" is a vocabulary nothing on this screen teaches. So the empty state can promise something the user will actually get — *Examples will appear here from your panels.* — in Archivo sentence case at 11.5px, where it was 9px uppercase Courier and read as an error code on a broken image. The `?` copy loses a third of its length and the three example names it opened with, which came from a different production's screenplay | Stage 02, the read's DESIGN LANGUAGES section | Built from canon — no new tokens. Review (1) the card is now empty for the whole of stages 01–03 by construction, since panels do not exist until stage 04 — whether a picture belongs on it at all this early is the open question; (2) a language scoped reference no longer has a surface that shows it |
| 2026-09-12 | **The casting modal is retired; every door is one gesture** (user-directed: "character cards still open this prior to generation. What you just implemented is a replacement"): the modal existed because casting used to write the card on click and then throw an OS file picker over the app (2026-08-16). The subject's own screen answers that better — it holds the read's words with the picture beside them — so the modal had become a form standing in front of a screen built for the same job, asking again for a name, a kind, a role line, a profile and traits the read had already proposed. All four doors (the ribbon's uncast tile, the roster's chip, the manual `+ Cast` row, and the Reference shelf's `Cast this subject`) now cast and land on that subject's screen; the shelf's crosses a view boundary via `castArriving`, consumed on read so a reload opens the roster. Neither abrupt thing came back: no picker opens by itself, and nothing renders until Generate. **Traits kept a door** — they ride every prompt and the modal was the only place to edit them, so §3 gains *Edit the traits*; §2 is untouched, as the plan drew it. `askText` now passes `textarea` through, so a description and a trait list are no longer typed into a one-line input. `.cast-modal`, `.cast-kind`, `.cast-gen` and `.read-mark` are deleted with it | Every casting door | RETIREMENT — review (1) the READ marker went with the modal: the screen's `FROM THE SCREENPLAY` kicker is now the only thing saying whose words these are, and it does not distinguish an edited description from a proposed one; (2) *Edit the traits* is a third ghost on §3, which the mock shows with two; (3) KIND is no longer editable anywhere — a wrongly-read kind means deleting the card and re-adding it from the manual row, which has a kind select |
| 2026-09-12 | **A character's screen asks for a verdict** (CAST_CHARACTER_SCREEN §2): before a picture exists the screen is a dashed 9:16 `.cd-frame` with a `FULL BODY` kicker and an expand glyph, holding **Generate** (the one amber primary) over **Attach**, with **Accept / Reject** beneath it inactive. A render now lands PROVISIONAL instead of approved — the 2026-08-18 reading that asking for a picture IS the review was true of a supplied plate, which the user had already seen, and false of a render, which nobody has seen when the call returns. Accepting it turns the screen into §3. A character renders FULL BODY at 9:16 and the card thumbnail is derived from that body shot, so one picture answers for a subject rather than a portrait and a body shot that disagree. The right column is the description at 16px/1.6 with a LARGE `Edit description` ghost — the only adjustment there is, since there is no adjust field — then the verbatim screenplay lines with their page refs (`SC nn` when the draft came in as text and has no page sidecar) | The cast detail, both states | New: `.cd-frame`, `.cd-verdict`, `.cd-expand`, `.cd-quote` / `.cd-page`, `.cd-head` / `.cd-name` / `.cd-meta` / `.cd-mark`, `.cd-kick` (replacing `.cd-lab`), `.cd-desc` (replacing `.cd-who`), `.cd-edit`. Review (1) amber on `NO PICTURE` **and** on Generate, two marks on one surface; (2) the empty column is 280px and the cast column 380px, so the screen re-proportions on Accept; (3) whether a pending picture should outrank an accepted one, which is what it does |
| 2026-09-12 | **The roster counts scenes, and casting is one gesture** (CAST_CHARACTER_SCREEN §1): a card's third line is `n SCENES` rather than a photograph tally — what the draft says about a subject, not what the app holds. An uncast chip and the manual `+ Cast` row now CAST and land on the empty detail screen, where the modal used to ask again for a name, a role line and a profile the read already supplied. The plan's 12px floor is applied across both screens, including `#cast-screen`-scoped overrides for `.wiz-group-label`, `.cost` and `.text-act`, which are app-wide at 9.5–10.5px | The cast roster and detail | Built from canon. Review the scoped type overrides: they are a patch over an app-wide 9.5px drift that still wants a deliberate pass |
| 2026-09-12 | **The cast screens show their pictures for the first time** (bug fix, found from the DOM): `castShot()` returned `background-image:url("…")` and every caller interpolated it into a `style="…"` ATTRIBUTE, which ends at the first inner double quote — the browser parsed `style="background-image:url("` and discarded the URL. Every picture on the cast row, the roster and the detail had been missing since those surfaces were built, silently and all at once, which is why it read as *the pictures do not work* rather than as one wrong character | The cast row, roster and detail | Built from canon — no new pattern, the pictures simply arrive. Review nothing; noted because three surfaces change appearance |
| 2026-09-11 | **Casting carries what the read found** (user-caught: "the screenplay read should get all these character profiles — why is the character information not populated?"): the read returns a subtitle and a page of traits for every subject, and BOTH casting doors were rebuilding a bare name+kind from the tile's data attributes — so the modal opened blank and the card was cast with nothing on it. One `recFor()` now hands over the read's own record; a hand-typed name still falls back to an empty one. The read is additionally asked for a `description` — the look, as the sentence an art department hands an illustrator — which is the field WHO THIS IS shows and a generated reference renders from | The casting modal, from the step-03 ribbon and the cast screen | Built from canon — no visual change, a data-carrying fix. Review: the modal now opens with six trait lines pre-filled, which is a lot of text to arrive already written |
| 2026-09-11 | **The file opens; only the model reads** (user-directed): stage 01's `Read the screenplay` became **Open screenplay**, matching the two other doors to the same file. "Read" is this app's word for the model pass — the one that spends and produces the findings, and the thing the whole stage-01 surface is named after — so a free button that opens a PDF was taking the expensive verb | Stage 01, Current screenplay panel | Built from canon — copy only. Review whether `Open screenplay ↗` (the third door, which carries the arrow) should be the single form |
| 2026-09-11 | **A catalogue pick ends the proposal standing on the card** (user-caught: "selected cinematography style and said 'use this' and nothing changed"): two doors answer an anchor — accepting the proposal, and picking from the catalogue — and only the first cleared `.ah-prop`. A pick SAVED correctly and stayed invisible, because the overlay sits at z-index 3 and went on covering the card, still offering *Use this* for a different style. One `anchorAnswered(role)` now ends a proposal for all three doors (accept, dismiss, pick) | Stage 02 step 1 anchor cards | Built from canon — no visual change. Review: the picker's own confirm button is also labelled **Use this**, the same words as the proposal overlay's — two different acts wearing one verb is what made this read as the proposal failing |
| 2026-09-11 | **Accepting one proposal no longer discards the other two** (user-caught: "why did cinematography and Board Rendering get unset?"): they were never set — accepting the texture proposal made the arrival guard's `anySet` true, so the next render skipped the suggestion entirely and the other two proposals, already paid for and cached, stopped being offered. Their cards fell back to *Not set*, which reads as something taken away. The guard now runs while ANY anchor is still empty, and `showProposals` skips a card that is already answered — the same rule, applied per card instead of across all three | Stage 02 step 1, on arrival | Built from canon — no visual change, a gate grain fix. Review whether a card whose proposal was dismissed should stay dismissed across a reload (it currently re-offers from cache) |
| 2026-09-11 | **A chosen style reads SELECTED, and the period stops citing one screenplay** (user-caught): the anchor badge answered IN WORDS for anything that was not a picture, so accepting a proposal or picking from the catalogue labelled the card as if the words had been typed by hand — and `syncAnchorBadges`, which runs after the row and on every change, knew only NONE ↔ IN WORDS and overwrote the row's answer a tick later. One `anchorWords()` now answers for both: **SELECTED** when the words are a catalogue style, IN WORDS when they are the director's own, NONE when empty. Separately the PERIOD card's consequence line named a failure from one production's screenplay (a development note, not app copy) and treated the string "UNSTATED" as a value — it now uses `wizNoPeriod`, offers **State it**, and says the read found no period rather than claiming renders are held to one | Stage 02, step 1 anchor badges and the read strip's period card | Built from canon — no new tokens. Review (1) SELECTED vs IN WORDS as the two words for a words-only anchor; (2) whether the period card should read as needing attention when unset rather than neutral (a 2026-08-24 question, still open) |
| 2026-09-10 | **The generate gate reads before it is hit** (user-caught): pressing *Generate one* with no saved Bible spun a `.busy` with its elapsed clock running — the server had refused in milliseconds, but the handler called `stop?.()` on an object whose disposer is `.done()`, which threw inside the `finally` and swallowed both the error and the spinner. The two conditions the server refuses on are knowable on the card, so both generate controls are now DISABLED with the reason stated beneath them in a `.cd-blocked` `--hold` rule, carrying a link to step 04 where it is resolved. The cost line is replaced by the reason rather than shown beside it — a price for something you cannot buy is noise | The cast detail | Built from canon — `--hold` for not-ready, never `--bad`; the existing gate grammar. Review (1) a disabled primary-looking ghost button beside two live ones; (2) whether the same gate belongs on the casting modal's render checkbox, which states NEEDS A SAVED BIBLE but is not disabled |
| 2026-09-10 | **Step 03 is a row of twelve, and it does not scroll** (user-directed; REVERSES the drag-to-scroll ribbon of 2026-09-01 below): `.cast-ribbon` is a 12-column grid filling the width beside the button, so a tile went from 62×78 to 99×124 and is legible at a glance. What the twelve do not show is COUNTED on the act that reaches it — `Open the cast +12` — rather than hidden off-screen behind a drag with no affordance. Every tile still acts: an uncast one casts in place, a cast one opens its own card | Stage 02 step 3 | Built from canon. Review (1) a cast-but-unphotographed tile and an uncast one differ only by a dashed border and the word UNCAST at this size; (2) whether twelve should fall to fewer on a narrow window rather than shrinking |
| 2026-09-01 | **Step 03 is a working ribbon** (user-directed, correcting the 2026-08-31 row below): that row was a PREVIEW — three photographed thumbs, a rule, three dashed chips and a text link — so nothing in it did anything and every act still meant opening the roster. It is now one `.cast-ribbon` holding the WHOLE cast plus every uncast name: an uncast tile opens the casting modal in place, a cast tile opens that subject's own card (the detail, not the roster). It scrolls and it DRAGS (pointer events, `touch-action: pan-y`), with a 4px guard so a drag that ends on a tile does not also click it. **Open the cast is a `.ghost` button, not a text link** — a link read as a caption on a row of pictures, and opening the full cast is now optional rather than the only way in | Stage 02 step 3 | Built from canon. This REVERSES yesterday's B3 call that only photographed subjects lead the rail: a hatched tile under a name is not an empty shape when the click that fills it is right there. Review (1) 32 tiles at 62px on one row; (2) the drag has no visible affordance beyond the cursor |
| 2026-08-31 | **Step 03 is a row; the cast is a screen** (PRODUCTION_DESIGN_UI_PLAN §3.4, the half of that plan never built): the step rendered the whole roster inline at 1,546px with the uncast list appearing TWICE, under two separate manual-add rows. It is now one `.cast-row` — up to three cast thumbnails, a rule, three dashed uncast chips with the rest counted, and **Open the cast**. The roster and the single uncast list live on `#cast-screen`, shown by `body[data-cast="1"]` (which hides the steps, the logline and the stage head) rather than floating in a modal — every card on it is a card on Reference / Subjects, and looking at one is not a dialog. Bulk casting moved onto the surviving list so no way of casting was lost | Stage 02 step 3, and the cast screen | Built from canon — review placement/copy only. Review (1) the step now shows no picture at all until a subject has one (B3), so a fresh production sees chips and a count; (2) whether the screen should keep the stage's step rail for orientation |
| 2026-08-31 | **The stages are held while the model reads** (user-directed, and a REVERSAL of the 2026-08-21 ruling that navigation stays live): `data-read-busy="1"` now dims and disables `#nav` and `#tools-nav` as well as the view's own controls ("the app allows me to switch tabs while it is 'scoping production'. I shouldn't be able to switch until it is done"). Every downstream stage is about to be rewritten by the answer in flight, so a stage reached mid-read shows numbers with a shelf life of seconds. The read panel STATES the hold rather than leaving dead buttons to be discovered, and carries the way out: a `.busy-cancel` **Stop waiting** on the busy row — not in the ticker, which runs to hundreds of scene rows, because an escape under the fold is not an escape. It stops the app waiting, never the read: the answer saves server-side either way and still toasts when it lands | Stage 01, model phase of a read | Built from canon — `.busy-cancel` is the existing vocabulary, down to its "stops waiting for the result" phrasing. Review (1) a whole-app lock for a call that can run minutes; (2) whether Settings should stay reachable, since a failing key is resolved there |
| 2026-08-31 | **The read walk is 10s and uneven; its route is permanent** (user-directed): the scene ticker spread a finished local parse over 60s at an identical interval per scene ("each scene is the exact same length of time") — now 10s with ±45% jitter per row, clamped 160–700ms. The finish panel showed a count and a Prod. Design button for 7s then removed itself, putting a primary action on a timer; it now shows nothing and goes AT ONCE — the 7s hold was removed too (measured: 25ms to clear, and that is the stage repainting, not a wait) — and the route is a permanent full-width `.ds-go` ghost button in the stage-01 side rail under the counts the read produced | Stage 01, during and after a read | Built from canon — the button is `.ghost`, since stage 01's one primary act is uploading a draft. Review (1) the walk is honest content at a chosen pace — whether it should exist at all; (1b) the stage now arrives with no beat between the last scene row and the filled inventory; (2) the route's placement under DOWNSTREAM OF THIS FILE |
| 2026-08-31 | **Stage 01 arrives settled** (bug fix, user-reported): `renderScreenplay` painted the template, awaited three fetches, then removed the Replace panel — so arriving at the stage with no screenplay showed a full side rail and took half of it away again ("this section on the right flashes on then goes away. janky"). The fetches now happen first and the stage paints once; the previous view holds for the ~80ms, which is what every other tab already does. No new tokens or classes | Stage 01, on arrival | Built from canon — review placement/copy only. Review (1) the ~80ms where the previous view is still up, against the alternative of a skeleton; (2) a failed fetch now leaves the old view plus an error rather than a half-painted new one |
| 2026-08-30 | **A proposal shows the look it proposes** (bug fix, user-reported): the three PROPOSED anchor cards named a style in words over a flat `--bg` panel, so the one card whose whole job is "here is a look, do you want it" showed a blank rectangle. `.ah-prop` is now the card's only scrim — a `to top` gradient like `.ah-scrim`, a little stronger for four lines — with the card's own hidden under `.anchor-hero.proposed`; the proposed style's own picture fills the frame behind it, resolved through the same matcher a hand-pick uses. The state badge reads `PROPOSED` in `--hold` rather than amber, the vocabulary its own kicker already speaks. Also: rendering slot 0 is the HOUSE slot, whose key the client rewrites to `house` — the plate manifest still files that style's photographs under the document key, so the first rendering style was the one style that could never show a photograph anywhere | Stage 02 step 1, the anchor cards while a read's proposals stand | Built from canon — review placement/copy only. Review (1) the reason now sits over a picture rather than a flat panel — legibility at the top of the gradient; (2) `PROPOSED` appears twice on the card, as badge and as kicker |
| 2026-08-30 | **The anchor hero paints what was actually chosen** (bug fix, user-reported): the three style-anchor cards in stage 02 showed hatching over anchors that were correctly set and stored. Three faults, each sufficient — the row painted before the interview filled its fields, before the style catalogues loaded, and it looked only for photographed frames. A style whose plate is drawn rather than shot (5 of the 10 board renderings) now paints that diagram as a data URI, whole, on `--field` rather than cropped to `cover`. New: `.ah-shot.drawn`, and an `.anchor-hero::before` top scrim mirroring `.ah-scrim` — the role and state labels washed out over a bright sky the moment real pictures began arriving | Stage 02 step 1, the three anchor cards | Built from canon — review placement/copy only. Review (1) the drawn plate at 62% on `--field` beside two photographed frames: does the mixed row read as one set; (2) the top scrim's weight (.72 vs the bottom's .93) |
| 2026-08-31 | **Stage 01 waits for the read** (user-directed): while the read is running, every panel on the screenplay stage hides except the read itself — the inventory, the citations block and the whole side rail. They return when it settles, with a 220ms `.stage-in` fade. Built because every number on that stage is about to change, and a page of counts that hold for the next forty seconds is a page you must re-read afterwards to know which of it still stands. A FAILED read gives the stage back too — the inventory is still true and it is the only thing left to act on | Stage 01, during a read | Built from canon. The fade is the plan's 220ms for a layer opening and is NOT an entrance animation on load — §2.5 forbids those and this only fires on the transition out of a read; it honours `prefers-reduced-motion`. Review (1) the stage goes to a single panel on a black field for ~40s; (2) whether the side rail's file facts are worth keeping visible since they do not change |
| 2026-08-30 | **The screenplay read takes the screen** (user-directed): the anchor suggestion's button, cost line and ladder are gone from stage 02. The read runs on arrival and locks the page behind `.sp-takeover` — a full-viewport scrim at 75% `--bg` with a 2px blur (amended 2026-08-30: it was opaque, which read as the app having gone away rather than as a pause) carrying a spinner, `Processing screenplay`, and one Courier line `READING IT FOR THE LOOK · ONCE PER DRAFT`. It appears only after 400ms, so the cached answer never flashes it, and it clears with the proposals painted on the cards. No bar: the read is one model call with nothing to see inside | Stage 02, on arrival | Built from canon — the `.busy` spinner enlarged, and it honours `prefers-reduced-motion` the way that one does. Review (1) a full-screen lock for a read that is usually cached; (2) the takeover has no cancel, so a slow model holds the stage; (3) whether 'Processing screenplay' or 'Reading the screenplay' is the better word |
| 2026-08-29 | **The screenplay proposes the look, and colour leaves step 01** (user-directed): a `Suggest from the screenplay` ghost act above the anchors, stating `COSTS A MODEL CALL · PROPOSES, NEVER SETS`, whose result lands as an `.ah-prop` overlay on each hero — a `--hold` dashed panel carrying `PROPOSED FROM THE SCREENPLAY`, the style's name, the reason, and `Use this` / `Dismiss`. Accepting writes exactly what a manual pick writes. Colour is no longer a step-01 anchor: its palette is proposed FROM the Bible, so it now sits in step 04's aside under `COLOUR — PROPOSED FROM THE BIBLE, NOT CHOSEN BEFORE IT`, and step 01 reads `n OF 3 SET` across three columns | Stage 02 steps 01 and 04 | Built from canon — `--hold` is the PROPOSED vocabulary the design languages already use, and no amber is spent on a card that already carries an overlay. Review (1) whether a proposal should cover its card or sit beneath it; (2) three anchors leaves THE BOARDS as one column against THE MOVIE's two; (3) whether the palette wants its hero at all in a 320px aside |
| 2026-08-29 | **Production Design restandardised** (PRODUCTION_DESIGN_UI_PLAN_2026-08-28, appearance only): the stage title and a Courier rail replace the head's label; anchor cards become 1.586:1 image heroes with the role top-left, the state top-right in amber Courier and the chosen look's name and line over a scrim, the whole card being the control; the SETS/NOT jurisdiction moves off the cards into all four pickers; the palette gets its own modal since it has no catalogue; the model choice becomes a segmented picker taking an amber BORDER and never a fill, dimmed when locked or gated; every spending verb states its cost in Courier beside it; the Bible becomes two columns with `SECTION HEADINGS ARE PARSED — DO NOT RENAME` over the editor; the sample acts become text links; and the run ladder gains one binary stage bar per phase — grey, amber, green — with no percentage and nothing creeping | Stage 02, all five steps | Built from canon plus five new blocks (`.anchor-hero`, `.seg`, `.cost`, `.bible-cols`, `.rl-phase`). **Three of the plan's own instructions were NOT followed** and are ledgered with reasons: two renames the user made after the plan was written, and the camera grammar row both mocks show, which stays retired by user ruling 2026-08-29. Review (1) whether the four heroes read as looks at this size; (2) the anchor state is the only amber in step 01 — correct, or too quiet; (3) §3.3's findings order and §3.4's casting block are NOT yet done |
| 2026-08-28 | **The run ladder, and three named acts** (user-directed): stage 01 gains an `Inventory Script` button under a `Script Inventory` headline — its deterministic parse was an invisible act with no button and no name. Stage 02 step 2 becomes `Build Design Plan` (was `Script scene scan`, which named a mechanism and collided with stage 01), and the rail chip follows. Step 4's verb becomes `Build Art Direction Bible`, so the three acts share one grammar. Both new acts use `.rl`, a generalisation of the Bible draft's `.rd` live panel: phases across the top, then one row per real result — label in Archivo `--ink-faint`, value in Courier, `--ink` once it lands and an em dash in `--ink-faint` until it does. **No progress bar anywhere**, because where a phase is one model call there is nothing to measure. Stage 01's ladder stays after it finishes (the act takes under a second, so the ladder IS the inventory); the Bible's still dismisses | Stage 01 main panel, stage 02 step 2 | Built from canon — reuses `.rd`. Review (1) whether a sub-second act deserves a ladder at all or wants a different shape; (2) two ladders and the Bible's panel now sit on one pipeline, all slightly different; (3) `Inventory Script` vs `Script Inventory` — verb button, noun heading — is the pattern; step 2 uses the same words for both |
| 2026-08-26 | **A take says when its framing did NOT ride** and **the camera step states the camera the render will use**: a `.shot-tag-didnt` variant reading `FRAMING — NOT IN THIS PROMPT · <NAME> WOULD RIDE A RECOMPILE` in `--ink-faint`, and the closed camera summary now leads with the framing and its optics, listing only axes the panel itself set. The framing picker also opens to all twenty rows, the non-sanctioned ones under an `optgroup` labelled `Outside this grammar — a choice, not an error`. All three are the same fault: a surface stating an intention as if it were a fact | Stage 04 take badge and camera step, stage 03 breakdown row | Built from canon. Review (1) the badge stack is four tags deep and one is now a two-clause sentence; (2) whether an optgroup is the right way to offer a choice the app mildly advises against; (3) the closed camera line is now long — `Subjective / poetic character · 50–100mm · f/1.4–2.8 · selective focus · low — subjective / poetic (this panel)` |
| 2026-08-25 | **The two-run style probe** (cinematography plan C6): each engine's style sample renders twice from one prompt and shows both side by side at equal size in a `.wiz-pair` grid, with one faint line saying what differs between them is the engine's variance and not a decision it made. A sample from before the rule, or one whose second run failed, shows one image and says so. Both open in one lightbox captioned `RUN 1 OF 2`. Built because twenty renders were read as evidence about a cinematography grammar over two days while nobody had established what two identical runs look like | Stage 02, engine style samples | Built from canon — equal-size pair, no first-and-second hierarchy, because making one larger would make it the answer and neither is. Review (1) two images per engine across three engines is now six pictures on one screen; (2) whether the variance sentence should appear once for the row rather than under each card |
| 2026-08-25 | **What the engine will accept** (cinematography plan C9): the prompt preview's `MADE OF · N CHARACTERS` head gains `· OF N THIS ENGINE ACCEPTS` where an engine has a stated limit, and the custom-engine card states `PROMPTS UP TO N CHARACTERS` or `NO STATED PROMPT LIMIT`. Only user-added engines have one — the built-ins have never refused a prompt, and 132 takes from 289 to 21,179 characters all succeeded, so giving them a figure would invent the constraint that measurement disproved. Over the limit is refused before the render with both numbers | Stage 04 prompt preview, Settings → Engines & keys | Built from canon — Courier machine data in an existing head, no new component. Review (1) whether "no stated limit" belongs on the card or is noise; (2) whether the preview should warn as it approaches a limit rather than only stating it |
| 2026-08-25 | **The bible read against itself** (cinematography plan R2): a `Check it agrees with itself` ghost button under the bible editor, and a `.bc-row` report beneath it — the two section names in Courier joined by `✕`, each rule quoted in Archivo, and one faint line saying what a single frame cannot do while both hold. Headed `N CONFLICTS — ADVISORY, NOTHING WAS CHANGED`. A clean read says how many characters it read and that deliberate contrast between different subjects was not counted. The act sits under the document rather than in the act row, which stays one primary verb plus Regenerate | Stage 02, under the Art Direction Bible editor | Built from canon — `--line` rule, `--ink-dim` headings, `--ink` quotes, `--ink-faint` consequence, no amber and no `--bad` because a contradiction the director meant is still their call. Review (1) whether an advisory report with no action beside it is useful or just noise; (2) whether the section names should link into the document; (3) `✕` between two headings — clear, or does it read as a close control |
| 2026-08-25 | **What the selection withheld** (cinematography plan R1.2): a `.pc-with` line closing the `.prompt-comp` panel, separated by a `--line-soft` rule. It names how many lines of Character Presentation were left out and who they describe, and says the lines that govern any frame still ride. Where the selector cannot tell, it says so instead — "no saving here" is a result and an empty panel is not. Built because the measurement above says a block is 31% of the prompt, and this says which paragraphs the app decided not to send; a selector that drops canon silently is the failure being fixed | Stage 04, prompt preview | Built from canon — `--ink-faint` prose, `--ink-dim` lead-in, no amber and no `--bad`, because withholding a paragraph about someone not in the frame is the system working. Review (1) whether this belongs inside the composition panel or beside it; (2) whether the withheld LINES should be readable, not just their subjects |
| 2026-08-25 | **What a prompt is made of** (cinematography plan R1.5): a `.prompt-comp` block above the prompt editor — one row per compiled block, biggest first, each with a value-ground bar, its share, its name in Courier and its character count, under `MADE OF · N CHARACTERS`, capped at 74ch — it ran the full workbench width and put each bar a screen away from its label. Closed with one line saying why it matters: a block describing something the panel does not contain is not neutral, it competes with the ones that do. Built because the figure that drove two days of work was counted by hand from one panel; the first automated reading corrected it and found CHARACTER PRESENTATION at 31.5%, describing two characters not in the frame | Stage 04, prompt preview | Built from canon — `--line` bars, `--ink-dim` labels, no `--bad` and no amber, because a measurement is not a verdict and no block is wrong on its own. Review (1) whether a bar chart belongs in this app at all, which has none elsewhere; (2) top-eight truncation with no statement of what was dropped; (3) whether the share or the character count is the number a director reads |
| 2026-08-25 | **What a take was rendered from** (cinematography plan C4): a second `.shot-tag` above the cinematography one, reading `SENT — HAND-EDITED ↗` or `SENT — THE COMPILE ↗`, opening the exact text the image model received. A take keeps two prompts — the steps 01–04 compile as governance record, and `render_prompt` when an override rode — and no screen showed either; `Preview prompt` reads the panel's CURRENT compile, which for any older take describes a render that never happened. The overlay leads with what was SENT, states both character counts, and shows the compile beneath it labelled as not sent | Stage 04, staged take's tag row | Built from canon — same tag grammar, same corner, no new tokens. Review (1) two stacked tag-buttons in one corner, which is a density canon has not ruled on; (2) whether `SENT` is the right word for a compile that was, in fact, sent; (3) whether the tag should say the character count itself, since that one number is the fact that mattered |
| 2026-08-25 | **No colour reference** (user: "I cant see a way to remove the color swatch reference"): the panel's Palette menu gained a third answer beneath a rule — a `.pal-row` whose ramp is an empty hatched slot rather than a colour, because the row's meaning is the absence of one. The menu chose WHICH palette rode and ticking nothing meant the shelf's automatic pick, so there was no way to say none; the foot line changed from `NONE SELECTED = AUTO` to `NOTHING TICKED = AUTO` now that the two are different answers. Sent to the server as `-COLOR_PALETTE`, since omitting a palette is what triggers the automatic top-up | Stage 04 workbench, palette menu | Built from canon — existing `.pal-row` grammar, no new tokens. Review (1) whether a negative option belongs in a list of positives or wants its own control; (2) the hatched empty ramp as a way of drawing absence, which canon has no precedent for; (3) whether the other auto-attached anchors (world texture, cinematography style, board rendering) deserve the same refusal, since the suppression mechanism is general and only the palette exposes it |
| 2026-08-24 | **The cinematography a take rode, readable** (first user test follow-up): the take's `GRAMMAR — X` tag became `CINEMATOGRAPHY — X ↗` and is now a button. It opens the style's full entry — description, principle, mechanics, avoid, films, and the block SENT TO THE MODEL VERBATIM — read live from `docs/CINEMATOGRAPHY_STYLES.md`, never copied, and footed with that path so the reader knows where to edit. Step 03's summary also names the panel's cinematography now; without it a saved change left the panel looking identical | Stage 04, the staged take's tag row | Built from canon — same tag, same corner, font and border inherited so it still reads as a fact rather than a control. Review (1) whether a tag that is also a button needs any affordance beyond the ↗; (2) whether the other tags (model, hash, size) deserve the same treatment, since every one of them names something a director might want to read; (3) `promptOverlay` was built for prompts and is doing duty as a document reader |
| 2026-08-24 | **A frozen step says why, on screen** (first user test follow-up): every frozen step in the panel workbench gained `.step-frozen`, a dim line under the head naming the take that froze it, the door out (Withdraw approval, on that take in the strip) and what is still allowed (generating is never blocked). Before, a frozen step showed only a green `✓ SETTLED` chip — which reads as GOOD — beside a disabled verb whose explanation lived in a hover title: "it says I cant change camera... I get the 'no' icon when i hover over change camera." Third instance of this same defect in a week, so the fix is in `seqStep` and covers every step rather than the camera alone | Stage 04 workbench, all sequence steps | Built from canon — ink, not `--bad`, because a settled panel is not an error. Review (1) whether `✓ SETTLED` is the right chip at all when it sits above a sentence explaining a refusal; (2) whether the line belongs under the head or beside the disabled verb it explains; (3) whether a one-take camera override should exist, the way the prompt editor already allows a one-take prompt — an approval settles the SHEET, and the user's instinct was that it should not settle the experiment |
| 2026-08-24 | **The app answers its own fields** (first user test, plan S2.2/S2.3/S2.5, and a re-request): Sample location became a real `<select>` of the screenplay's own locations with a `Somewhere else — type it…` escape — it was a `datalist`, which shows nothing until you type, so a user whose screenplay had just been read saw an empty box. Spec ID's note changed from `A NAME ONLY` to `NAMED FROM YOUR SCENE · EDIT IF YOU LIKE` (it already filled itself; the copy invited typing, and on the call it was dictated by hand). Step 5's heading is now `Test your model`. And the per-panel cinematography axis was relabelled `Grammar` → `Cinematography`, because the user who asked for it in August asked again in September, unable to find it | Stage 02 model test; stage 03 auto door; stage 04 camera editor | Built from canon — no new pattern, three of four are words. Review (1) whether a picker with a type-your-own option should be the house pattern for every field the scan can answer; (2) whether `Cinematography` beside `Angle · View · Lens · Tilt · Shot` reads as a camera axis when it is a grammar; (3) the manual breakdown door still says `A NAME ONLY` and keeps its example placeholder — deliberate, since there is no scene to name it from, but the two doors now differ |
| 2026-08-24 | **A pick you made outranks a pick you rendered** (first user test, plan D2.1/D3.2): the reference rows' reason text gained two states — `YOU PICKED THIS` / `YOU LEFT THIS OFF` — which replace `RODE THE PREVIOUS TAKE` once a panel has chosen for itself. The selection is now written to the panel rather than living in the DOM, because a take-derived memory can only remember what has already been RENDERED and the moment between ticking a reference and generating with it is exactly when a user has an intention. Beneath the attachment manifest, `.attached-note` states an attachment the panel will NOT get — a design language with no palette of its own — in ink, not `--bad`, because it is a fact about the render and not a fault | Stage 04 workbench, references step | Built from canon — existing row grammar and one dim note line. Review (1) whether two memories should be visible as two (a picked row and a rode-the-last-take row read identically apart from their reason text); (2) whether an un-rendered pick deserves a mark of its own, since it is the one state the take record cannot show; (3) the note's placement under the manifest rather than beside the palette group it concerns |
| 2026-08-24 | **Edit a reference** (first user test, plan D2.4): an `Edit` `text-act` on every reference card that reopens the role dialog prefilled with the reference's current family, title, and both jurisdiction lists. A tester filed a spaceship as `CHARACTER_LIKENESS` because that was the role the walkthrough named, and nothing in the app could take it back — the PATCH endpoint existed and no screen had ever called it, so the role picked at intake was permanent. Re-scoping keeps the approval and the image; only what the reference GOVERNS changes, and it is journaled | Reference library, every card | Built from canon — the existing role dialog, no new pattern. Review (1) whether `Edit` belongs beside Crop/Reject or under a quieter affordance, since it is rare and consequential; (2) whether the jurisdiction fields should be prefilled from the OLD family (as now, so nothing is silently lost) or reseeded from the new family's suggestions; (3) whether the card should show that a reference has been re-scoped |
| 2026-08-24 | **The production's period** (first user test, plan D1.4): a `.read-period` card beside the logline in stage 02's read strip — a Courier value (`241 YEARS IN THE FUTURE` / `UNSTATED`), a `text-act` to state or edit it, and one line of `.mini` saying what it costs to leave blank. Pre-filled by the screenplay scan, editable by hand so a production built before the field exists can state it without paying for another read. Every render is then held to it as a forbidden clause. His screenplay is set 241 years ahead and no panel ever said so, which is how a WW2 aircraft reached a far-future salt pan | Stage 02, read strip | Built from canon — Courier for the value because it is a constraint renders are held to, Archivo for the explanation. Review (1) whether it belongs beside the LOGLINE (both are what the read understood) or with the gates it enforces; (2) whether `UNSTATED` should read as a gap needing attention or as a neutral default — it is currently neutral, and it silently constrains nothing; (3) whether one line of consequence copy under a field is a pattern we want to repeat |
| 2026-08-23 | **An answer you can save** (first user test, retest): the interview answer field had no save affordance — Enter or lose it — so typing and clicking away discarded the answer with no request and therefore no feedback. **The row's own `Answer` button becomes `Save`** (`ghost`→`primary`) while the field is open, and `Decide later` becomes `Cancel`; `.q-edit` holds only the input and a Courier `ENTER SAVES · ESC DISCARDS` hint. A second Save button beside the first was tried and rejected by the user — 'the answer button should become save, not spawn a new button'. Clicking away SAVES; Escape is the only discard. The stated gate from the row below also grew from dim caption text into `.repair-gate`, a bordered full-ink chip — it was stated and still missed among eight toolbar controls | Stage 02 open questions; Repair Region dialog | Built from canon — `primary`/`text-act`/`mono`, no new tokens. Review (1) whether blur-saves is the right default for this app, since canon has no ruling on implicit commit; (2) whether a four-element edit row belongs inline or should displace the question text; (3) the chip's border weight against the disabled primary next to it |
| 2026-08-23 | **A refusal that states its condition** (first user test, plan B2): two controls refused silently in the first forty minutes. Repair Region's primary is disabled until the user has BOTH painted and typed an instruction, and said neither — a `.mini mono` gate line now sits left of the button naming whichever condition is unmet, and reads before the first stroke rather than after it. The locked-stage popover gained `.bp-tally`, a dimmer second line under a gate's label carrying its live count (`3 TAKES RENDERED · NONE APPROVED YET · ONE IS ENOUGH`) — the author guessed the wrong rule about his own gate live on the call, so the label alone was not enough | Repair Region dialog; stage-band lock popover | Built from canon — `.mini mono` and `--ink-faint`, no new tokens, never amber (a gate is a statement of fact, not the live signal). Review (1) whether a gate line belongs LEFT of its button or beneath it — canon has no placement rule for a condition attached to one control; (2) whether the tally's two-line step breaks the popover's rhythm at four steps; (3) the voice — these are Courier state strings, but they read as sentences |
| 2026-08-23 | **Publish to every studio** (user: "it is important that we set this up so an admin's changes are migrated to the apps at next redeploy"): the Alt-click text editor's drawer gained a third `.ghost` act beside Clear. Text overrides are now two layers — a SHIPPED layer in source that rides every deploy and reaches every studio and every downloadable copy, and the existing LOCAL layer which is this install's scratchpad and wins on conflict so an editor always sees their own words. Publish promotes local into source where the repo is writable, and where it is not — every cloud tenant — it writes nothing and returns the exact JSON to commit, in the `promptOverlay`. It never reports success for an edit that reached one volume | Debug text-edit drawer | Built from canon — review placement/copy only. Review (1) whether a two-outcome act belongs on one button or wants a stated precondition beside it the way canon's gates do, since on a tenant it can only ever refuse and the drawer does not say so before it is pressed; (2) whether "every studio" is the user's word for the fleet; (3) whether the returned-JSON case should be an overlay at all, or a copyable block in the drawer |
| 2026-08-17 | **A demoted citation, and the count that explains it** (adversarial review F21/F6/F7): a `SCRIPT_EXPLICIT` evidence row whose quote is not in the screenplay is now demoted at the write — `WEAK_INFERENCE`/`HOLD` on the narrative draft, `USER_DIRECTED` on a hand-written add — so a breakdown the user opens can carry rows at HOLD they did not put there, and the reason lives in `rationale`. The verdict now reads on stage 03's step 06 EVIDENCE meta in amber — `N OF M CITATIONS NOT FOUND IN THE SCREENPLAY — THOSE ROWS ARE HELD`, or `ALL N FOUND` when they hold. `unverified_citations` from the objects endpoint still has no surface | Stage 03 evidence ledger (existing rendering, new states) | Built from canon — nothing new is drawn yet, which is the point of the row. Review (1) where `N OF M CITATIONS COULD NOT BE FOUND IN THE SCREENPLAY` belongs — it is a fact about a draft's trustworthiness that the user needs BEFORE reviewing the ledger, and stage 03 has no home for a per-draft verdict; (2) whether a demoted row should read differently from one the model honestly filed weak, since today they are identical in the table; (3) whether a citation failure is a `--bad` fact or a neutral one — it is not the user's error |
| 2026-08-17 | **Tell me about this panel** (user, reframing the 2026-08-16 "Scan screenplay"): a verb beside the panel's BRIEF on the workbench and beside PURPOSE on the breakdown row — "I want to be able to say just about anything and have it considered ... It is not an object scan". Free prose in, and back come a proposed BRIEF and proposed required content, each stating whose fact it is: `THE SCREENPLAY SAYS` (--ok, with the verbatim line) or `FROM WHAT YOU SAID` (dim ink, no citation, ever) opens a modal that asks ONE question, with `Open screenplay ↗` to read it yourself. Findings render as evidence — the reading, then the screenplay's own words in a Courier `blockquote` behind a rule, then one `+ object` act. Quotes are verified verbatim server-side; drops are counted on screen. Nothing changes until a find is accepted | Stage 04 step 02, and stage 03 panel row | New pattern: a MODEL PROPOSAL the user accepts item by item, which canon has no vocabulary for. Review (1) the quote-as-evidence block; (2) a modal that both asks and reports, growing downward after Scan; (3) whether an accepted find should be marked as screenplay-sourced in the ledger rather than USER_DIRECTED |
| 2026-08-16 | **A prompt can be saved onto the panel** (user): the one-take edit above grew an explicit `Save prompt to this panel` · `Clear saved prompt`, beside `Revert to compiled` which restores the COMPILE in the box without touching the save. While one is saved, steps 01–04 no longer write that panel's text — so step 05's head reads `SAVED PROMPT — STEPS 01–04 DO NOT WRITE THIS PANEL` and step 06 repeats it where the spend happens, both amber. Journaled, lock re-stamped, refused on an approved take. Saving patches those two heads in place rather than redrawing the card, which would close the editor you saved from | Panels workbench, steps 05 and 06 | Review (1) a step that declares the steps ABOVE it inert — the sequence has never had one, and this is the first control that can switch off part of the pipeline; (2) amber in two places on one card for one fact; (3) whether an override this sharp should be visible from the panel list, not only inside the open card |
| 2026-10-04 | **HTML joins the screenplay formats** (user-directed): the format line under every upload control reads `PDF · FDX · FOUNTAIN · TXT · HTML` and the file inputs accept `.html`/`.htm`. A saved web page is converted to plain text once at import, like FDX (`store._html_screenplay_text`) | Stage 01 upload form, the Replace card, the Status lead's upload | Built from canon — copy and an `accept` list, no markup or CSS. Review copy only: whether five formats still read as one `.mini` line, and whether `HTML` should be named in the user's words (`web page`) as the tutorial step now does |
| 2026-10-04 | **That is not a valid key** (user-hit: a pasted error message was sent as the key and Test answered with OpenAI's raw 401 body, echoing it back): the connect-a-key modal's state line reads `That is not a valid key.` for a value no provider issues (whitespace, non-ASCII — refused before any call, on Test and Save) and `That is not a valid key — OpenAI did not accept it.` for a provider's own refusal. Network, quota and model failures keep their own messages | Connect-a-key modal (Settings, first run) | Built from canon — the existing `.busy-inline.bad` state line. Review copy only: whether the provider clause earns its place, or the bare sentence is enough in both cases |
| 2026-10-04 | **The first-run upload verb waits for a file, and a future stage is not an error** (user-directed: the button "should not even show up until a screenplay is selected"; "Analyze script world"; "When onboarding I do not want to be faced with an error at all"). (a) On the Status lead and stage 01's empty state the submit is `hidden` until the file input holds a file, then appears as the one amber primary reading `Analyze script world`. The Replace card keeps its stated disabled button. (b) `/api/state` marks a blocker `ahead` when its stage is past the frontier, and Status's BLOCKING list leaves those rows out until their stage arrives; at stage 02 that removed the red `GAP` row for the board layout master, a stage-05 input | Status lead, stage 01 empty state, Status BLOCKING list | Built from canon. Review: (1) (a) REVERSES the gate rule's "show the disabled control, state the unmet condition beside it" for this one control, where the empty file input is itself the stated condition; rule whether that generalises to every first-run verb or stays an exception; (2) whether an `ahead` row should appear anywhere at all before its stage (a quiet "later" list?) or stay invisible; (3) the verb's copy |
| 2026-10-04 | **A proposal's verbs are Use this · Change** (user-directed: "the links should be 'Use this' and 'Change' not 'Dismiss'"). `Change` opens the card's own picker (the one a click on the card opens), and the proposal stands until a pick replaces it, so backing out of the picker loses nothing. Clicks inside `.ah-prop` no longer reach the card's button underneath: `Use this` had also been opening the picker | Stage 02 style-anchor cards | Built from canon — two `.text-act` verbs. Review: (1) with Dismiss gone, a proposal can only be replaced, not refused outright; rule whether "none of these" needs a door; (2) on the cinematography card the `PROPOSED FROM THE SCREENPLAY` kicker overlaps the card's role label when the reason runs long (seen in the 2026-10-04 capture, not introduced here) |
| 2026-10-04 | **Design-language cards render their own thumbnail** (user-directed: "auto generate images once an art direction bible is created. Before that, it should make thumbnail renderings based on 'Best Guess'"). A card with no approved panel shows a 1K thumbnail rendered from the read's description and the style anchors (`BEST GUESS`), re-rendered once from the language's Bible section when the Bible first covers it (`FROM THE BIBLE`). A later Bible edit reads `BIBLE CHANGED` with a `Re-render` text-act and spends nothing by itself. While rendering, the card carries the canon `.busy-inline` spinner; a failed render states its reason with `Try again`. Under the cards a Courier line states the spend: `THUMBNAILS · 1 IMAGE PER LANGUAGE ON <ENGINE> · 1 MORE WHEN THE BIBLE FIRST COVERS IT`. New CSS: `.lang-basis` (a `--field` strip along the image's bottom edge, `--ink-faint` Courier) and `.lang-cost` | Stage 02, design languages | Rule on: (1) the `.lang-basis` strip, a fact riding on a picture, against `.shot-tag`; (2) whether a spend that runs without a click is acceptable at all once stated, or needs a one-time consent; (3) `Re-render` inside the image strip vs the card body; (4) an approved panel still replaces the thumbnail; should the card ever show both |
| 2026-10-04 | **Process World Visualization** (user-directed: "Once the screenplay is read, I want the Production Design to fill out automatically ... make the art direction bible first, then render the thumbnails"). The first-run upload verb reads `Process World Visualization`, and beside every button that starts the build a `.mini` line states its cost in words: "Reads the screenplay, writes the Art Direction Bible, and renders small thumbnails of every design language, environment and character. This could take up to an hour." (`WORLD_CONSENT`). That click is the consent; arriving at the stage is not. A draft read but never built is offered the same verb in a `.world-offer` panel at the top of stage 02 | Status lead, stage 01 empty state, stage 02 `.world-offer` | Rule on: (1) a cost stated in prose, not Courier figures, because the cost is time and image count, not money the app can know; (2) `.world-offer` is a second amber primary on stage 02 whenever the Bible's Create also shows; (3) the upload verb now names the whole build, not the upload |
| 2026-10-04 | **Visualizing world** (user-directed: "an elegant blank screen with a 'Visualizing World' label on it - and a throbber ... give status updates periodically ... have the page background hue shift very very slowly"). While the build runs, stage 02 is one centred column: the canon spinner (amber, its one spend), `Visualizing world` at `--t-screen`, then ONE step at a time (user, same day: "Just show one process step at a time"): the running step's name at `--t-title`, its own progress in Courier (`2 OF 7`), and `STEP 5 OF 7 · 3 MIN · THIS CAN TAKE UP TO AN HOUR`. Finished and waiting steps are not listed. Polled every 3 s. The ground is one flat colour that drifts over 240 s between three near-black tokens (`--world-a/b/c`, new, uncanonized), never a gradient, and is still under `prefers-reduced-motion` | Stage 02 while the world build runs | New pattern. Rule on: (1) three new near-black tokens whose only job is the drift; (2) a skipped step is not shown on this screen at all (the stage states what is missing once the build ends); (3) whether the band should say the stage is building rather than "no bible yet" |
| 2026-10-04 | **Environment rows carry their thumbnail** (follows the world build). An environment row with a thumbnail becomes a two-column grid: a 200px 3:2 `.env-shot` on the left carrying the same `.lang-basis` strip as the language cards, the row's existing content on the right. A row without one is unchanged, so the slot is drawn only when its picture exists (B3) | Stage 02, environments | Built from the language-card thumbnail. Rule on: (1) 200px against §3.3's 120px, chosen so the basis label fits on one line; (2) the strip's tighter tracking (`.04em`) in this one place |
| 2026-10-04 | **The Bible, one section at a time** (user-directed: "For the app it should be whatever context document is most efficient. For humans looking at the interface, it should be a well-formatted, sectioned document"; ruled: an index with one section shown at a time, each section editable on its own). The READING view is a two-column split: a sticky index of the file's own headings grouped `THE LOOK` · `DESIGN LANGUAGES` · `ENVIRONMENTS` (the `###` entries under `## Environments`) · `REFERENCE`, selection an ink bar; and the chosen section at a 68ch measure with its group kicker, `Edit` text-act, its thumbnail (click for the lightbox), a language's approved reference and swatch ramp, and a language's materials from `Core Material Language` (shown there, edited there). A `**Label:**` line opens its own paragraph; a `Keywords:` line is a Courier line of its own. Edit opens that section's text only and saves through the one Bible save. The rail's SECTIONS index is retired in favour of this one. The file the models read is unchanged, and each render already receives only the sections it needs | Stage 02, the Art Direction Bible | New pattern. Rule on: (1) the split against the existing 3-column `bible-cols`; (2) per-section edit as a textarea in place, versus a modal; (3) materials shown on the language page but edited elsewhere |
| 2026-10-04 | **A character thumbnail keeps the head** (user-directed: "don't change the size or aspect ratio or composition, but in the thumbnail frame, crop from bottom so the character's head is always in the frame"). Character pictures in the stage-02 cast row (`.cast-tile-shot`) and the cast screen (`.cast-shot`) are anchored `center top`, so a tall 9:16 portrait in a 4:5 frame loses its feet, never its head. Vehicles and props stay centred. The cast-row tile now carries `data-kind` like the roster card | Stage 02 cast row, cast screen | Built from canon. Rule on: whether the detail screen's hero and alternates should anchor the same way (left centred here) |
| 2026-10-04 | **Environments are a grid of anchor-style cards** (user-directed: "make a card similar to the Style Anchor cards. Include the titles and the description on the cards. The individual locations and editing can happen by clicking the card. Make the whole environment section a grid of cards"; and the thumbnail's strip names the environment instead of saying FROM THE BIBLE). Each environment is an `.anchor-hero.env-card` in a 3-column `.env-cards` grid: its thumbnail as the picture, its NAME in the `.ah-role` slot, a 3-line clamped description and a Courier `N LOCATIONS` in the scrim, and an `.ah-state` only when there is one (PROPOSED, BIBLE CHANGED, BEST GUESS). The click opens the environment room, which now leads its side column with the larger thumbnail (click for the lightbox), its basis and Re-render when stale. RETIRES the §3.3 environment rows (`.env-row`, Courier location lists on the stage), and the row-thumbnail pattern added earlier the same day | Stage 02, environments; the environment room | Built from the anchor card. Rule on: (1) a name in the role slot, where anchors name a ROLE; (2) locations now one click away, where §3.3 put them on the stage; (3) a card with no thumbnail falls back to the hatched `.ah-shot.none` |
| 2026-10-04 | **Locations are a workbook, one tab per act** (user-directed: "a tabbed workbook section. Tabs are acts. The acts contain the locations"). A `.loc-tabs` strip sits between the search box and the table: one `.loc-tab` per act (`ACT II — THE CORRECTION` + a Courier count) and, last, `NOT IN A SCENE HEADING` for the register. The chosen tab is remembered per production and shows that act's head (READ, Rename, TURNS ON) and ALL its locations, so the per-act cap and its `FIVE SHOWN PER ACT` label are retired for tabs. A search reads across every act: the list shows matches grouped by act under the old cap rule, and the tabs carry their match counts (a tab with none dims). Selection is an ink rule under the tab | Stage 02, locations | New pattern (the app's first tab strip inside a section). Rule on: (1) tabs vs the segmented `.seg` control used elsewhere; (2) the act head repeated under the selected tab; (3) the dimmed no-match tab during a search |
| 2026-10-07 | **No on-page explanations or instructions** (user ruling). Every lede, `.hint`, `.next-support`, `.f-note`, `.door-foot`, `.sec-foot`, cost line and "what this does" sentence removed; gates cut to a short label + the link that fixes it (`NEEDS THE BIBLE · Open it`, `NO AI MODEL · Connect one ↗`, `NEEDS A LOCKED BREAKDOWN · Open Breakdowns ↗`, CANNOT LOCK reasons as Courier labels); empty states as Courier labels (`NO PANELS YET`, `NO BREAKDOWNS YET`, `NOTHING UNCAST`); toasts shortened to what happened. Built from canon — no new classes, existing `mini mono`/`text-act` reused | Every view: Status, 01–05 (incl. cast screen, Bible, workbench, arrange room), Reference, Settings / Productions, Debug | Rule on: the gate-label format (`LABEL · Link ↗`, and the label vocabulary — NEEDS X vs NO X); which empty states read as labels (some rows kept a short sentence-case `No description yet`) |
| 2026-10-17 | **The model test picks a cast member** (user-directed: "The test image render should be a scene with a character … derived from the Cast"). Step 5 gains a `#wiz-sample-cast` select beside the location select (characters with pictures first); the busy label reads "Rendering {who} in {location}". The Bible card list leads with `Time and Place`. Thumbnails and the test now render through the panel pipeline — built from canon — review placement/copy only. | Step 5 model test; Bible look list | Placement of the second select; whether the label should name the character's faction. |
| 2026-10-17 | **Run / Re-run production design** (user-directed: "keep the button to run Production design, and then it should be "re-run" production design once it has been run"). `.pd-run` in `.pd-title-row`, before the `?`: `Run production design` (`.primary`, with the `Can take up to an hour` consent line) until the first run, then `Re-run production design` as a plain button. Without a read it is disabled with `NEEDS THE SCREENPLAY READ · Screenplay ↗`. An unfinished build's cause sits beneath the row (`.pd-run-why`). Replaces the `.world-offer` panel on this page. | Production design header | Placement in the title row; whether Re-run should ever take amber; the consent line beside Run. |
| 2026-10-17 | **Tone and Type card** (user-directed: tone and type feed the board rendering style, and can be changed). A second `.read-period` block, `TONE AND TYPE`, beside Time and Place: Type and Tone in `.rp-val`, `Edit` / `State it` opens a two-field modal. Built from canon — review placement/copy only. | Production design read strip | Whether Tone and Type belong in Courier like Time and Place; card order. |
| 2026-10-17 | **Every page and modal has an address** (user-directed: "every page and modal needs a unique url"; reported as "could not go back" from the palette modal). Production Design tabs and item pages are paths (`/production-design/world/language/0-<name>`, `/anchors/<role>`, `/cast/<id>`), settings tabs too; every `.modal-scrim` and the lightbox push `?m=<title-slug>` and Back closes the top one. No visible UI. | Router | Whether modal names should be shown anywhere; whether generic confirm dialogs deserve addresses. |
| 2026-10-17 | **A modal's verbs stay in view.** `.modal > .modal-actions:last-child` sticks to the modal's bottom edge on `--panel2` with a `--line` top rule. The palette modal gains an `.sv-x` close in its title row. | Every modal with an actions row | The sticky rule and hairline; × placement in the palette title row. |
| 2026-10-17 | **Style descriptions under the picker tiles** (user-directed: "no way to see the description of the board rendering styles"). `.pd-pick-cell` wraps each tile with `.pd-pick-sub` (Courier subtitle) and `.pd-pick-desc` (Archivo description). | Anchor picker pages | Courier for the subtitle tag; description length (unclamped today). |
| 2026-10-17 | **References panel on the Screenplay page** (user-directed: "a 'references' slot with multi upload because we never know what the 'references' will be"). A third side panel under Replace: `References`, one `.story-ref` row a file (name, Courier `NK NEW` or `ALREADY IN THE SCREENPLAY`, Remove), `Add files` (ghost, multi-select), and a Courier formats line ending `USED ON THE NEXT READ`. | Screenplay page side rail | The panel's name beside the nav's image "Reference" library; whether the formats line is an on-page instruction the 2026-10-07 ruling forbids. |
| 2026-10-17 | **An anchor picker's picture opens full screen; choosing is a button** (user-directed: "I need to be able to click the image and see the full screen version"). `.pd-pick-tile` opens the lightbox (zoom-in cursor), stepping through every style's frame; `.pd-use` ("Use this", ghost) under the words chooses. The style in use keeps its `IN USE` mark and has no button. | Anchor picker pages | Whether "Use this" should be ghost or text-act; whether the lightbox should offer Use this too. |
| 2026-10-17 | **Style anchor examples drawn from the story** (user-directed: "use story content - but it needs to populate all the example images"). Each anchor picker page opens with `.pd-moment`: kicker `DRAWN FROM THE STORY` (or `TEMPLATE EXAMPLES`), the moment in `.pd-item-line`, and `Draw these again`. The production's own frame leads every style's pictures; template plates follow. | Anchor picker pages, anchor cards, Overview anchors | Whether the moment line belongs above the grid; how to mark a story frame vs a template frame on a tile. |
| 2026-10-17 | **The palette is part of the Art Direction Bible, not a style anchor** (user-directed: "I dont need palette in style anchors. Get rid of it and make it part of the Art Bible"). The palette column stays in the Bible's side panel under COLOUR (no longer moved into the anchors' row); Style anchors shows three; the Overview's Bible panel leads with `.pd-pal-row`, the palette strip on its side, which opens the palette modal. RETIRED: the palette tile on the anchors panel and the `pa` grid area. | Production Design: Style anchors, Bible, Overview | The palette card in the Bible side panel still shows a hatched hero with "Not set" while swatches are proposed — should it show the strip? |
| 2026-10-17 | **HERITAGE row on the character page** (user-directed: "derive heritage and race from the screenplay ... represented realistically"). `.cd-heritage`: kicker, the casting words, a Courier basis (`FROM THE SCREENPLAY` / `CAST FOR THE SETTING` / `YOUR CHOICE`, the why in its tooltip), and `Change` / `Set it`. | Cast character page, both states | Placement under design language; whether the basis's why should be visible rather than a tooltip. |
| 2026-10-17 | **Rendering plates: all ten styles under the three locked scenes** (user-directed: "render board rendering styles for the current placeholder images - based on our 3 archetypes"). Object / Figure / Environment, Production Painting rendered first and held as the reference for the rest. Replaces every rendering diagram and fills the empty frame slots; the user's five spaceport frames stay first on their styles (restored same day — the first import overwrote them). Built from canon — review the pictures only. | Rendering picker, anchor cards | Whether the calibration driver should be recast (he reads as white, the same default this session's casting work addresses). |
| 2026-10-21 | **A card states its Bible standing** (user-directed: "many images not rendered, design languages, environments"). An uncovered design-language or environment tile carries `NOT IN THE BIBLE` (or `LOOKS LIKE <OTHER>`) in its `.pd-kick`; the world view's `.lang-shot` says the same instead of `NO PANELS YET`. Its item page shows the state as a `.wv-tag` beside ghost `Add to the Bible` (and `Merge into <other>` for a likely duplicate) in place of Regenerate. | Production Design overview tiles, the item page, the world view's cards | Built from canon — review placement/copy only. Whether the tile kicker is enough, or the tile wants the hatch plus a tag; the short `NEEDS BIBLE` / `REPEAT` on narrow language tiles and their 8px scrim padding (UNCANONIZED). |
| 2026-10-21 | **Previous picture** (user-directed, rule 20: a redraw never destroys the picture it replaces). Ghost `Previous picture` in `.pd-item-acts` when a card has an earlier thumbnail; it swaps them. | Design-language and environment item pages | Built from canon — review placement/copy only. |
| 2026-10-21 | **ALTERED row on the character page** (user-directed: "The Genetics are human and not described that way"). A second `.cd-heritage` row under HERITAGE: kicker `ALTERED`, the screenplay's changes to the body, Courier basis `FROM THE SCREENPLAY` / `YOUR CHOICE`; shown only when there is something to say. Set or cleared in the Heritage modal's new `Altered body` field. | Character page | Built from canon — review placement/copy only. Whether ALTERED belongs in the heritage row or beside the description. |
| 2026-12-27 | **Protecting saved work** (user: "Start with protecting the work"): Generate reads `Generating…` and stays off through a redraw while its take renders; `Create revision` is gone from the lock strip and step 07; refusals are toasts (a sheet changed elsewhere, a tab on another production, a file that is not a screenplay); a damaged take is a CARE row on Status. | Panels, Breakdowns, Status | Built from canon — review placement/copy only |

---

## Changelog

- **2026-12-27** — RETIRED: `Create revision` (lock strip, step 07 and its panel-scope dialog). An open draft revision replaced the locked sheet at the next start.
- **2026-10-21** — Card Bible standing (`NOT IN THE BIBLE` / `LOOKS LIKE …` in `.pd-kick` and `.lang-shot`; `.wv-tag` + `Add to the Bible` / `Merge into …` on item pages), `Previous picture`, the `ALTERED` row and `Altered body` field. Narrow language tiles carry the short form (`NEEDS BIBLE` / `REPEAT`, the sentence in the tile's title) and `.pd-langs .pd-scrim` gives them 8px side padding (UNCANONIZED).
- **2026-10-17** — References panel on the Screenplay page (`.story-ref`, `.story-refs-add`).
- **2026-10-17** — Anchor picker: picture → lightbox, `.pd-use` chooses. Story examples carry no style anchor (plain-realism baseline).
- **2026-10-17** — `.pd-moment` on anchor picker pages; story-drawn anchor examples lead each style's frames.
- **2026-10-17** — The palette moved from Style anchors to the Art Direction Bible; `.pd-pal-row` on the Overview's Bible panel. RETIRED: the anchors-row palette tile and `pa` area.
- **2026-10-17** — RESTORED: the five spaceport rendering frames lead their styles again; the importer never replaces them (`KEEP`).
- **2026-10-17** — Addresses for every page and modal (router, `?m=`); sticky `.modal-actions`; palette `.sv-x`; `.pd-pick-sub`/`.pd-pick-desc`; `.cd-heritage`; rendering plates replaced by the 30-frame calibration set.
- **2026-10-17** — `.pd-run` (Run / Re-run production design) in the title row; RETIRED on this page: the `.world-offer` panel. `TONE AND TYPE` card (`.read-tone`). The board rendering style is chosen from Tone and Type.
- **2026-10-17** — First-pass imagery is the panel pipeline: thumbnails and the model test compile through `compile_panel_prompt` under the real Bible (no guess basis). Time and Place is a Bible section, not a code-added block. Model test: `#wiz-sample-cast`.
- **2026-10-16** — `Time and place` dialog at every build door; `TIME AND PLACE` card; `.rp-place`.
- **2026-10-16** — Rule 3, "The user can change everything", added to the two rules. `Regenerate` on item pages; `.cd-lang` select; `OUT OF DATE` replaces `BIBLE CHANGED`.
- **2026-10-16** — R4 Bento: `.pd-head`, `.pd-tabs`/`.pd-tab`, `.pd-bento`/`.pd-panel`/`.pd-tile`, `.pd-item`/`.pd-crumb`/`.pd-strip`, `.pd-pick`; `body[data-pd-tab]` / `[data-pd-item]` show each tab's part of the stage. RETIRED: `.step-rail`/`.rail-chip` and the `.panel.step` gutter numbers under the tabs; the environment card's name moves from the role slot to the scrim.
- **2026-10-16** — MERGE RECONCILED (01aa17a joined two branches and was pushed broken: `app.js` did not parse). RETIRED: my 2026-09-28 design-language plates (`.lang-gen`, `.lang-wait`, `/api/design-languages/plates`) in favour of the 2026-10-04 best-guess-then-Bible thumbnails; my 2026-09-27 one-control upload in favour of the 2026-10-04 file-first reveal; the "Selecting will show confirmation modal and details." line (2026-10-07 labels-only). KEPT: no READ badge, Rerun design review and its dialog.
- **2026-09-28** — Design-language plates: `/api/design-languages/plates`, `.lang-gen`, `.lang-wait`; the Bible save starts them.
- **2026-09-28** — The rerun dialog (`.rr`, three outcome columns + cost footer) runs the read with the script-read model; a hand-typed period or act names survive a rerun. Copy → Voice section added from the user's edits.
- **2026-09-28** — Stage 02 read line is `Unlock & re-run` only — no READ badge; the MODEL picker and its label hide once read and return on Unlock (file, upload/read dates and model removed; an older draft keeps its filename). The period card drops "Every render is held to this".
- **2026-09-28** — `.rail-chip` bordered with a hover; in-page jumps land below the measured band (`scrollUnderBand`); the stage-02 head loses the screenplay line.
- **2026-09-27** — A read of a replaced draft is marked `OLDER DRAFT` (stage 02 badge, stage 01 READ fact) and named by the draft it read.
- **2026-09-27** — Screenplay upload is one control: the native file input is hidden, the verb opens the picker and choosing a file submits. Replace becomes `.ghost`.
- **2026-09-16** — APPEARS IN states its blocker for a CAST subject too (the condition was inverted and the cell rendered blank); the cast screen's generate gate asks a live question instead of the entry snapshot, so it arms when the Bible saves.
- **2026-08-23** — Text overrides split into a shipped layer (`app/content/ui_text.json`, rides every deploy) and the existing local layer (this install only, wins on conflict); `Publish to every studio` in the debug drawer promotes one into the other, and states plainly when it cannot. The READ route is open — published copy must render on a studio whose owner has no debug tools.
Newest first. One line per change, dated. Amend the relevant section above as
well — this log records what changed, it does not replace the rules.

- **2026-10-07** — **The design-plan step shows no read line and no model** (user: get rid of the "file — uploaded … — read … — by gpt-5.6" line, and "Get rid of Model"). The read mark is `READ` + `Unlock & re-run`. The Model row is hidden, not removed: `#wiz-provider` still answers every narrative call and defaults to the studio's own engine. Supersedes "a read names the draft it read" (2026-08-31) and §3.3's locked model segments for this step.
- **2026-10-07** — **RULED (user): no on-page explanations or instructions.** "Scan all tabs and pages for instructions and explanations. Remove them. Labels are fine." Six rulings: (1) a gate keeps its disabled control and becomes a SHORT LABEL + the LINK that fixes it (`NEEDS THE BIBLE · Open it`, `NO AI MODEL · Connect one ↗`); (2) on-page cost statements are removed (`COSTS A MODEL CALL`, `ADVISORY`, `1 RENDER`, `2 RENDERS PER ENGINE · SPENDS MONEY`, `1 PER DESIGN LANGUAGE…`) — the one exception, the world-build consent, is reduced to `Can take up to an hour`; (3) modals and dialogs that explain (modal bodies, askConfirm/askText bodies, the tour, `?` help cards) are kept as they are; (4) `title` tooltips and `?` buttons are kept — explanations removed from a surface moved into a tooltip where a capability would otherwise be hidden (the arrange room's gesture line); (5) empty states become short Courier labels and toasts a few words of what happened, while error toasts keep their reason and drop the advice; (6) labels stay — kickers, field labels, column heads, buttons, badges, counts, state marks, chips, the band. Swept every view in `index.html` and `app.js`: Status, 01, 02 (incl. cast screen and Bible), 03, 04, 05, Reference, Settings/Productions, Debug. The Copy section's opening states the rule; "Cost is a token" and A9 are superseded by it.
- **2026-10-04** — **"Scene heading", never "slugline", on screen** (user: "What does 'Not in a Slugline' mean? Do you mean 'Not in a Scene Heading'?"). Every visible label, hint, placeholder and tooltip says scene heading; "slugline" is screenwriting jargon the interface no longer uses. Code, comments and class names (`.rd-slugline`, `_SLUG_RE`) keep their names.
- **2026-10-04** — **RULED (user): the world build confirms proposals.** Proposed design languages and environments are confirmed by Process World Visualization so the Art Direction Bible covers every one. This replaces Gap 5 ruling §1 ("confirming is what writes a Bible section") for the build; CONFIRM / DROP remain for anything proposed afterwards. Same ruling: unset style anchors take the script's proposal and the card shows the chosen style with Change and no provenance label; characters receive one small portrait each as a proposal awaiting a verdict. Uncanonized rows: Process World Visualization, Visualizing world, environment thumbnails.
- **2026-08-22** — **The breakdown intake goes back to two doors** (user instruction, reversing RULE_PASS_2 C). The blank door is no longer a superset — no brief, no paste, no panel list — so the two are genuinely different acts on different endpoints, and amber moves to the stronger one.
- **2026-08-22** — **Bible + palette are one watched act.** New `.bb-ramp` and `.sw-collide`; the read panel's `.rd-*` vocabulary carries a second long operation. Diagnosed the same day: four design languages shared one palette because the bible's section spec never asked a language for a colour of its own.
- **2026-08-22** — **The Bible is created and saved by one button.** `Create Art Direction Bible` writes and saves; the editor below is read-only until `Edit`, which becomes `Save`. Also: the gate chain's `ADD STYLE REFERENCE` became `DESCRIBE THE LOOK` and now counts an anchor stated in words, not only an approved picture.
- **2026-08-22** — **World texture's picker plates are the user's own renders**, three scenes per texture (the same three subjects under all five conditions, so the set reads as one comparison). The `PLATES ARE DIAGRAMS` apology now shows only over an actual diagram — it keyed off "has a plate", which stays true once a library gains photographs, so two libraries were apologising for diagrams they no longer showed.
- **2026-08-22** — **The cinematography grammar becomes a per-panel axis.** `Grammar` joins the camera row with inherit / None / a named grammar; the picker now says it sets a default that any render can change. Also: the eight grammars' picker plates are the user's own renders, three scenes each.
- **2026-08-23** — **Open questions say they are optional** — `OPTIONAL — YOU CAN DO THIS OVER TIME` in `--ok` beside the count.
- **2026-08-23** — **Palettes approve as one.** Per-colour Approve retired; Edit/Reject stay per colour, the verdict is the group's. Anchor badge counts palettes (`4 PROPOSED`, never 24, never NONE over pending colour); proposal rows carry Edit/Approve on the row.
- **2026-08-22** — **A plate row is as wide as it has frames**, and the captured house plate opens full size (it was the one picture in the picker with no `data-lb`). New `.rs-frames[data-n]`; `[data-lb] { cursor: zoom-in }`.
- **2026-08-22** — **Five rendering styles get real plates.** The picker is the first partly-photographed library: five frames in, five diagrams still standing.
- **2026-08-22** — **Rendering styles: nine become ten.** `Rendered Illustration — No Visible Hand` fills the gap between Production Painting's visible mark and Photo Real's refusal of illustration. New `markRendered` plate diagram.
- **2026-08-22** — **The palette adder stops looking like a swatch.** Its pre-filled colour input read as an unexplained rust swatch in an empty column; the form moved into the modal that already edits one. Also: the anchor/Bible reconciliation now covers world texture and cinematography, not just the rendering style.
- **2026-08-22** — **The rendering anchor is upstream of the Bible.** Changing the board rendering style rewrites the Bible's Rendering Language section from the style's own document entry — deterministic, free, no button (a production set Photo Real, ran the Model Test and got an oil painting, because the section still said Production Painting). A hand-edited section that disagrees is STATED on the Bible panel and refused by the Model Test, never overwritten.
- **2026-08-22** — **Board types read as English, and say what they do.** `LIGHTING STUDY` replaces `LIGHTING_STUDY` on screen and one list composes both selects' definitions, where the intake's tooltip had documented three of five. The Camera grammar hint states the reader's next act rather than the inheritance rule.
- **2026-08-22** — **The selection gets its own row.** Only the scene's title lands in `What should I get?`; the brief, the line pointer and `Clear selection` take the paste row's slot, and the paste row returns when the selection is dropped. The results list gains `None` and `Paste a section` at its head — it is the door's source switch now, because a selection hides the paste row. New: `.door-row[hidden]`, `.scene-hit.is-act`.
- **2026-08-22** — **A picked scene is a pointer, not a guess.** The breakdown search auto-fills on typing again (the submit-only version from the same morning is withdrawn), and choosing a scene saves the line its slugline sits on. `Scan Screenplay` reads THAT scene: `insights.scene_anchor_at` quotes it exactly and refuses if the draft changed under the pointer, where `scene_anchor` had to work out which scene the words meant and got it wrong twice.
- **2026-08-22** — **The palette adder is gated on the Bible.** New `.pal-gate` block (UNCANONIZED): disabled controls, amber framed callout, the reason and the door. Replaces a `.up-gate` line the user called "totally unclear". Also: twelve stale wizard step numbers corrected — the 2026-08-16 renumbering shifted the panels and left the prose behind, and `tests/test_step_numbers.py` now derives the numbering from the markup.
- **2026-08-21** — **The read panel is stage 01's, and it leaves when the work does.** It had been mounting into whichever view was open, so it followed the user to stage 02; and its finished state sat on the stage indefinitely. It now mounts only into `.dash-main`, and the FOUND state clears itself after a beat with the result carried by the toast. The Scene Scan reports through its own busy line, as it always did.
- **2026-08-21** — **The read stops moving while it is watched, and says what it is doing.** Fixed panel height (both columns and the finding feed), findings promoted onto their own ground, a `Scoping production needs` spinner for the model phase, and a page-wide action lock for its duration. Also: screenplay grammar (INT, EXT, DAY, CONTINUOUS…) can no longer be reported as a finding about a draft.
- **2026-08-21** — **A read can be previewed without an engine.** Owner-only, on the Debug tools tab; adds a fourth phase `previewed` to the read panel rather than letting a preview wear the MODEL phase's copy. No new CSS.
- **2026-08-20** — **Stage 01 reports the read while it runs.** New `.rd-*` block, marked UNCANONIZED, tokens only. The one amber is the current scene's bar; the phase strip uses `--ink`/`--ok` so the panel never carries two. Logged in the table above — which is now at FIVE rows, past the review threshold.
- **2026-08-20** — **The tutorial CMS transliterated from its board.**
  Turn 2a of `Tutorial System.dc.html` had ruled the editor; the rulings
  had shipped from the plan's prose but never from the mock. Now taken
  value by value: the list is a grid of the board's eight tracks on
  hairline rows, field labels and their facts are Courier caps at the
  faint tier, editor inputs sit on `--ground`, the step card carries
  `STEP 02 · SPOTLIGHT · HELD` with `↑ ↓ Duplicate Remove`, nested
  conditions are numbered, the save refusal reads address-then-fault on a
  `--bad` keyline, and the trigger gains a plain-English restatement
  (`RUNS WHEN A PRODUCTION EXISTS AND …`) — a trigger you can read back is
  one you can check. The CMS stays **chrome**: the board-stock material
  belongs to the tour layer and is deliberately not here.
- **2026-08-19** — **The tour is made of board stock.** The popover stops
  being a `--panel2` panel and becomes the paper the studio prints its
  boards on, reading `.sheet[data-style="ART_BOARD"]`'s own declaration so
  it cannot drift. Chrome amber leaves the tour layer entirely; the held
  line is ink at weight under a 2px sheet-accent rule; the primary act
  inverts; the shadow is withdrawn as unrenderable over a dimmed app; the
  dim rises to `--ground` at `.92`. One derived value, `--sheet-dim-ui`,
  named as a screen-calibrated derivation rather than an eighth sheet ink.
  `--accent-hover` ratified as-is after two weeks unratified.
- **2026-08-18** — **The screenplay is locked until a model is
  connected** (user). Enforced at the endpoint (423), stated as state on
  both upload forms, and the `KEY` blocker now leads. The walkthrough
  starts on Settings, held until a model is connected. **Reverses TRIAGE
  §3.1 and §2 from the same day** — logged in the Uncanonized table so the
  next review sees the reversal rather than re-ruling it.
- **2026-08-18** — **Claude Design's ruling pass lands: fifteen rows
  emptied.** Eight plans implemented in one sweep (RULE_PASS_2 A–E,
  TUTORIAL_RULING + snippet, TRIAGE §1–§2, and the density pass's rules).
  The arrange room lost five of its six ambers and stopped using the
  approval colour for autosave and the rejection colour for a frame that
  is merely too small; a sheet now composes the pictures it has and states
  what it could not; the two breakdown doors became one and the app lost
  its first person; the act strip discloses a read name per heading and
  prints the beat it turns on; the reference viewer and the cast modal put
  their pictures first. The tour layer's amber ring is **refused** — the
  target is matted, not lit — its dim moved onto a new `--ground` token,
  its foot decides its own amber (`a tour is never the work`), and the
  walkthrough lost its credential step because a tour does not teach what
  a blocker already states. The blocking list gained scope heads. Canon
  gained a **Density** subsection, seven Components rules and four Copy
  rules. Plans deleted and ledgered per the 2026-08-12 rule.
- **2026-08-18** — **Non-canon: a missing credential is a blocker** (user
  ruling). Status gains a fifth blocking kind, `KEY`, built from the
  existing row: `--bad` badge, `Connect` verb, resolving jump to Settings →
  AI & engines. Rows may now carry a `stage` naming what they block, so a
  credential reddens stages 02 and 04 rather than the action-map's default
  of 03. Behind it, `generate.capability()` became the single answer to
  "can this role run" — the same question had four implementations, and the
  client's copy is deleted. Row logged above.
- **2026-08-17** — **Non-canon: the tutorial layer.** Onboarding became
  content: a first-run walkthrough and release announcements are authored
  JSON (`app/content/tutorials/`), written in Settings → Tutorials on owner
  installs, and shipped to the fleet by committing them. Two new surfaces —
  the spotlight (four masks, a real cutout, `--accent` ring, placed popover)
  and the tutorial modal — plus a Courier waiting line that states what a
  held step is waiting for. Steps name an **anchor**, never a selector, so a
  redesign moves one line in `content/tutorial_schema.json` instead of
  breaking every walkthrough. Row logged above; `/* UNCANONIZED */` block at
  the foot of `styles.css`; token contracts in `tests/test_design_tokens.py`.
- **2026-08-17** — **Non-canon: citations are verified at the write.** An
  adversarial whole-app review (REVIEW_v1/v2, answered in docs/REVIEW_ROUND_1.md
  and _2.md) found the app guarding the evidence class it could not check and
  skipping the only falsifiable one. Three write paths now verify; the visible
  consequence is rows arriving at HOLD, and two new counts with nowhere to go
  yet — hence the table row rather than a silent fix.

- **2026-08-17** — **`.mini` prose stops wearing Courier's clothes** (user: "the
  description font is a strange choice. check against design system"). `.grid-form
  label, .fgroup` puts LABEL typography on the container; controls and `.hint`
  reset it but `.mini` reset only the FAMILY, so helper prose inherited
  uppercase + 700 + .13em and rendered as Archivo shouting — against §2 (Courier
  carries machine data, Archivo carries prose) and §Copy (sentence case in prose).
  `.mini` now carries the full prose reset. **And the scan is reframed**: it takes
  free direction, not a query, and proposes the brief as well as the content.

- **2026-08-17** — **Scan screenplay moves to where you look at panels** (user:
  "Dont see it" — it had shipped only on the breakdown editor, ~3600px down).
  It now leads step 02 REQUIRED on the workbench, and an accepted find is
  written server-side with the screenplay line as SCRIPT_EXPLICIT evidence.
  Objects join the brief and the camera as things amendable between takes.

- **2026-08-16** — **Non-canon: Scan screenplay on a panel.** Building it found a
  live bug in `scene_anchor`: it stopped at the FIRST location overlapping the
  subject, so a board in "TERRA NOVA SECURE BAY" anchored to "TERRA NOVA" and
  the composition check had been judging framing against the wrong scene.

- **2026-08-16** — **The breakdown editor stops over-locking**, plus two smaller
  user fixes: the plate viewer's Close becomes **Save** once you change the
  selection (and commits on it), and slot verdicts (`TOO_SMALL`,
  `STALE_APPROVAL`) leave the breakdown page for stage 05, which already
  reports them three ways.
  **Superseded 2026-08-18 (RULE_PASS_2 C1): the two doors are one.**

- **2026-08-16** — **The take selection stroke is ONE 1px outer line** (user:
  "this highlight state is aweful ... on outer strok 1 px"). It was 2px at a 1px
  offset around an already-framed tile — three concentric lines for one bit of
  state. Status still owns colour, selection still owns the outline; only the
  weight changed. **Also: the stylesheet now has a parse guard.** A comment
  fault while making this change dropped the parsed sheet from 1519 rules to
  482 with no error anywhere — the file read fine, the server returned 200, and
  every test passed, because they all read the TEXT rather than what a parser
  makes of it. A stray `}` from an earlier edit was found and removed too.

- **2026-08-16** — **Non-canon: an object can say a plate is not its reference.**
  The looser matcher shipped earlier the same day made "airlock hatch behind
  Sal" green against SAL CRAFT — the phrase names Sal because Sal is in it,
  though the object is an airlock. A matcher cannot read grammar, so it has to
  be overrulable per object.

- **2026-08-16** — **Non-canon: engines declare whether reference images reach
  the image model.** Two of three do; the ChatGPT pipeline cannot, and every take
  of the confrontation board had gone through it — plates attached, manifest
  saying seven references, image model receiving none. The rewriter also now
  DESCRIBES what it sees in a plate instead of pointing at it.

- **2026-08-16** — **One rule for "does this phrase name that thing"** (user: a
  panel with "Sal's eyes" showed `+ REF` — "it should find that ref because I
  have Sal Ref"). A FOURTH copy of the matcher drove the green REF marker and
  the first-take tick default, so a Sal panel offered no Sal plate and said
  nothing. Possessives and hyphens now normalise on both sides. On the user's
  own board: P02 went 1/5 objects with a reference to 5/5, P01 0/10 to 6/10.

- **2026-08-16** — **A redraw holds the reader's place** (user: "the page jumps
  to the top"). The panels host blanked itself to `Loading…` on every redraw,
  not just on load, collapsing the document so the browser clamped the scroll
  to 0. Old DOM stays up until the new one is ready; scroll restored. Found
  alongside it: a shared `/panels/<spec>/<panel>` link had been landing on
  whichever panel was last open, because it looked for a `.panel-card` this
  host stopped rendering when the workbench became one card at a time. No
  table row: both are defects against stated behaviour, not new patterns.

- **2026-08-16** — **REVERSED (user): a filmstrip click stages a take and does
  nothing else.** It also opened the lightbox (ruled 2026-08-15, same user) and
  that was wrong in use: staging is the frequent act — you walk the strip
  comparing takes — and a modal on every step is a door to close before the
  next one. Full size stays one click away on the staged image. No table row:
  this REMOVES a behaviour rather than adding a pattern.

- **2026-08-16** — **Non-canon: Withdraw approval.** The only way out of an
  approval was Reject, whose reason is carried into every future prompt for
  that panel — so unlocking an edit poisoned the work after it. The verb and
  the endpoint had existed since that morning with no caller.

- **2026-08-16** — **Non-canon: a frozen panel says so where the button is.**
  An approved take froze the prompt and the only statement of why was a
  tooltip. Also hardened: a server answering the prompt endpoint without
  `compiled` threw out of the handler, killing Save, Clear and Revert while
  the editor still looked usable.

- **2026-08-16** — **Non-canon: a saved panel prompt**, plus two fixes it
  surfaced. The SUBJECT IDENTITIES block used the same too-narrow name match
  the workbench did, so a character's canon identity never reached the model
  unless the object was written as their full filed name; and a crop saved to
  the library did not appear in the view that made it until you navigated
  away and back.

- **2026-08-16** — **Non-canon: the compiled prompt is editable** (user-caught
  bug). Step 05's verb said `Read & edit` and only read. The override was
  wired end to end already — it was the UI that never offered it.

- **2026-08-16** — **The blank sheet becomes a breakdown door** (user):
  say what you want and the screenplay is read for it, or paste the
  section and that wins outright; name the panels or leave them to the
  model. Nothing typed still makes an empty sheet.
- **2026-08-16** — **RULED (RULE_PASS_2026-08-16 Part B):** stage 02's
  anchor cards. **The direction is ratified in full** — one place to set
  the look, each card a door onto a catalogue, the catalogue teaching its
  axis before offering options. Six corrections inside it. The card is ONE
  component with an empty life and a filled life, rendered by one function
  shared with the catalogue cell — the two drawings were already drifting.
  Diagrams are a stated placeholder, disclosed once per panel, and
  forbidden where real frames exist. Nothing pads to three. Seven text
  roles cut to four, with the key question, the operating principle and the
  prompt behind `Read the grammar`. No italic anywhere; film titles leave
  Courier. The captured card leads with its provenance and a hairline. The
  escape hatch leaves the grid and stops being drawn twice. And B10's
  defect is closed: a take that rode the grammar says `GRAMMAR — <NAME>` on
  the hero and in the lightbox, which is what made the experiment
  evaluable at all.
- **2026-08-16** — **RULED (RULE_PASS_2026-08-16 Parts C, D, E):** the
  sequence surfaces, the film rolls, the ledger, Settings, and the store.
  **Ratified as built:** stage 04's six steps including all four reported
  deviations from its mock — in every case the build followed canon and the
  mock did not; stage 03's transfer of the same vocabulary; the 35mm window
  and the fitted image; the empty frame as a way IN; the composite palette
  plate and `Choose plates`; the stale-tab bar; Productions as Settings'
  first tab. **Corrected:** the evidence ledger freezes on the LOCK, not on
  step 06's confirmation — a confirmation is advisory and cannot gate a
  control's affordance; the reference manifest moves to step 05, beside the
  prompt it becomes; the film rolls gain arrow-key stepping, which is what
  buys them the hidden scrollbar; the Settings strip gains a gap after
  Productions, marking the one tab you ACT on rather than SET. **Store
  (E1):** the fleet table stays whole and gains a headline stating its
  worst state, and `UNREACHABLE` splits — a studio that answers but cannot
  measure itself is `CANNOT MEASURE`, because sending an operator to look
  for a dead host is the wrong errand. Arrange room deferred a second time
  and stays in the table.
- **2026-08-16** — **Casting opens a modal** (user). What the screenplay
  read proposed, editable, with a photo tray that stages files rather
  than uploading them; nothing is written until `Cast` is pressed.
- **2026-08-16** — **Act names come from the reading, divisions from the
  parse** (user: their screenplay is traditionally formatted and prints
  no ACT headings — checked, zero). Naming an act is interpretation, so
  the scene scan is asked for it and returns the name plus the beat the
  act turns on, so the reading can be checked. The slugline parse keeps
  the divisions, because those are arithmetic and must not drift between
  runs. A printed heading always beats an inferred name, and the head
  states which half came from where.
- **2026-08-16** — **Locations read in acts, chronologically** (user),
  five per act behind the existing Expand. Acts come from the screenplay
  when it marks them, titles and all; otherwise the standard split,
  unnamed.
- **2026-08-16** — **Lessons learned leaves stage 02** (user: "I dont
  think this belongs on the Production Design tab at all"). The panel and
  its renderer are deleted. `/api/lessons` still feeds every prompt and
  Status still lists prohibited inventions read-only — what went with the
  panel is the only place to ADD or REMOVE a standing rule by hand.
- **2026-08-16** — **RULED (RULE_PASS_2026-08-16 Part A):** seven rows
  emptied, eight rules folded into canon. A label names its effect, not
  its filing destination (§Copy). A migration has no surface, under three
  conditions — recorded, recoverable, not a preference in disguise (§2.4).
  An act that calls a third party reports on itself where it was fired, as
  `.busy.busy-inline` and NOT a second vocabulary; elapsed appears after
  three seconds (§Components). An asymmetric confirm is correct — guard
  the irreversible direction only (§gates). **Refused:** 16.5px for the
  logline; promote by ink tier and position before size, so it ships at
  15px/400 `--ink` capped at 720px. **Refused:** `✓ CONFIRMED` on a frozen
  step — a tick you made and a fact that settled it must not look
  identical, so the work's word is `✓ SETTLED`, it carries no verb, and
  the head counts `n OF n STEPS SETTLED`. **Ratified:** the 24px Courier
  spine (one 24px element per surface PER VOICE) and the verb/tool
  boundary (the test is whether ONE object is visible beside it).
- **2026-08-16** — **A locked stage offers `help`, not `not-allowed`**
  (user-caught on the condensed band). Clicking one opens the popover
  naming its blocker, so `not-allowed` claimed the one thing that is not
  true of it. It is still not a destination — `aria-disabled` stays and
  the click never navigates — but it IS an explanation. Genuinely inert
  things (`.made-gated`) keep the no-entry cursor.
- **2026-08-16** — **Productions moves into Settings as its first tab**
  (user). The header drops to three tools. Order and default are
  separated: first in the strip, but a first visit still lands on `AI &
  engines`, and `/productions` opens Settings on the tab.
- **2026-08-16** — **The authenticate modal reports on itself** (user).
  Which half is running, how long it has taken, and the failure in
  place. Cancel stays live so a slow provider cannot lock the modal.
- **2026-08-16** — **Two labels start saying what they do** (user), and
  the `?` card binder becomes shared rather than copied a second time.
  Also `scripts/dev.py` — a local polish loop, so a UI change stops
  costing a version bump, a zip, a push and a fleet deploy before it can
  be looked at.
- **2026-08-16** — **A three-frame strip on the page, a lightbox that is
  actually on top, and a logline that leads** (user, three catches). The
  chosen cinematography grammar draws its three frames under the button.
  The lightbox was z-index 100 against every modal's 400, so it had
  ALWAYS opened behind them — the reference viewer had the same bug and
  nobody had looked; the stack is written down now. And the logline, the
  one sentence saying what the read understood, was set quieter than the
  tile labels beneath it.
- **2026-08-16** — **Real reference frames, and the card stops being a
  button** (user: "add the thumbnails in the /docs folder to the
  adventure cine style"). Classical Adventure carries three real frames;
  the other seven keep dashed empty cells. Landing them exposed invalid
  markup that had been there since the rich card shipped — a `<button>`
  card containing the prompt link's `<button>`, which the parser hoists
  OUT, tearing the card apart on screen. The card is a `div` with
  `role="button"`, `tabindex` and Enter/Space handling; its own buttons
  stay buttons. **A card that holds interactive parts cannot itself be a
  button** — worth remembering the next time a card grows a verb.
- **2026-08-16** — **Green means approved, and only approved**
  (user-caught: "selecting the new take made it green border without it
  being approved"). Status and selection were sharing one encoding, so a
  take you had merely clicked read as canon — and an approved take you
  were looking at lost its `APPROVED` caption to `SHOWN`. Status owns
  COLOUR; selection owns an ink OUTLINE, drawn outside the frame so it
  composes with any status instead of replacing it, and the caption
  states the durable fact. Retires the `PANEL_CARD P7` reading that
  shown keeps `--ok`. Added as a rule below the two, not a table row.
- **2026-08-16** — **The grammar's prompt can ride a render, and can be
  taken back** (user). The anchor's words never reached a render
  directly — they feed the bible draft, which writes the sections that
  ride. The document's image-model prompt is written for an image model,
  so it rides the render itself as its own block, after the CAMERA block
  and explicitly subordinate to it on framing. OFF by default; turning
  it off restores the previous prompt byte for byte, which is the
  difference between a rollback and a second variant.
- **2026-08-16** — **The cinematography catalogue is the document**
  (user). The seven hand-written light looks are replaced by the eight
  grammars in `docs/CINEMATOGRAPHY_STYLES.md`, parsed at request time by
  `app/cinematography.py`. The directive that rides a render is the
  style, its operating principle and its mechanics — never the reference
  film titles, per the document's own Usage Note. The panel's definition
  changed with it: a grammar is camera behaviour, lighting, composition,
  depth and movement, not light alone. Subtitles are `--ink-dim`, not
  amber — eight amber subtitles on one surface is eight of nothing.
- **2026-08-16** — **The chosen card stacks, and keeps knowing what it
  is** (user-caught). Picture on top, words underneath. The house card
  now re-matches a saved answer on its opening 110 characters rather
  than the whole string — its value is re-derived from the bible on
  every open, so a bible that gained a line reported the user's own
  answer back as `In your own words` with an empty plate. And the
  capture caps on a line boundary: a directive ending "Board layo" was
  the cap cutting a word in half.
- **2026-08-16** — **The captured card shows the style, not the fact of
  the capture** (user-caught). Its description is the bible's own
  Rendering Language text; where it came from dropped to a Courier
  footnote. `house_style()` also reads a bible written as prose now —
  the first pass took bullets only and returned nothing for those — and
  still never lets the Avoid list in.
- **2026-08-16** — **A selected style is visible without reopening its
  panel** (user): a compact card under the button, plate and all.
- **2026-08-16** — **The house style is captured, not authored**
  (user). `GET /api/bible/house-style` reads the saved bible's Rendering
  Language Required bullets and the newest approved take; the rendering
  catalogue's first card adopts both before the panel opens. Feeding the
  bible's own words back is deliberate — a re-draft then restates the
  established look instead of drifting off it.
- **2026-08-16** — **Words and pictures combine behind one button**
  (user). An anchor card is its button; the panel behind it holds the
  catalogue (each card with an example plate), `Add your own` with a `+`
  for an image and a field for words, and any control the anchor owns
  but does not style — the camera, the never-list — which travel in and
  out with their bindings intact. `app/static/style-plates/` is the
  drop-in slot for real generated images; a key with no picture keeps
  its diagram, so nothing is ever a broken image.
- **2026-08-16** — **Stage 02 loses a step** (user rulings). The look
  interview asked the same four questions the anchors ask; everything
  in it moved to where it acts — per-axis words onto their anchor card,
  the camera onto Cinematography (whose CAMERA block overrides the
  reference's own framing, so the two inputs that can contradict now
  sit together), the never-list onto Board Rendering (whose Avoid list
  it always fed), standing notes beside the Draft button. `touchstones`
  retired: the one input no anchor fenced, reaching the render by the
  weakest route while able to muddy all four deliberate answers. Saved
  values fold into notes at boot.
- **2026-08-16** — **A cinematography look never dictates the lens**
  (user: "a cinematographer will pick any lens to get the shot"). The
  catalogue was mixing two lifetimes — light behaviour is a production
  constant, lens and framing are per-shot. Anamorphic Wide, Long Lens
  Compression, Handheld and Formal Symmetry were shot choices dressed
  as anchors and are gone; the seven that remain are light only.
- **2026-08-16** — **The interview and the anchors stop asking the same
  four questions** (user). The per-axis fields moved onto the anchor
  cards they duplicated; the interview keeps the three no anchor can
  hold. Two new interview keys (`texture`, `light`) give World Texture
  and Cinematography a words half, and each answer is fenced to its own
  anchor's sections in the drafting prompt. Board Rendering and
  Cinematography answer from a catalogue via one shared picker. The
  table stands at sixteen — well past the review threshold.
- **2026-08-16** — **The step vocabulary is scoped to `.steps`**
  (user-caught): `.panel.step` has been the production-design wizard's
  own pattern since long before the sequence existed, and a bare
  `.step { display: flex }` captured it — every wizard panel became a
  flex row with its contents in columns. Recorded in the sequence canon
  above: a shared class name is not a shared component.
- **2026-08-16** — **Four rows added to the queue** — the migration-has-
  no-surface rule, the compact roll, the frame-as-a-way-in, and the
  stale-tab bar (which predates the 2026-08-14 audit but was never among
  the rows it emptied). The table stands at fourteen.
- **2026-08-16** — **Revisions collapse into one breakdown — with no
  surface at all** (user ruling "Yes Collapse"; then, on being shown a
  strip with a verb: "we dont need UI to do this type of consolodation. I
  was asking you to migrate it"). `revisions.consolidate()` folds a
  `_R<n>` chain into the base id and `migrate_all_projects()` runs it over
  every production at boot, ahead of the variant warm. Nothing to find,
  nothing to click. **The design note is the deletion**: a legacy data
  shape is not a state the user should have to read and resolve, so it
  gets no gate strip, no verb and no row in the table below — the rule
  that gates must be readable as state applies to decisions the user
  still has, not to work we should simply have finished.
- **2026-08-15** — **An empty frame is the way to the work that fills
  it** (user): clicking a `NO TAKE YET` frame opens the panels workbench
  with that panel active. A filled frame opens its take full size; an
  empty one has no picture to open, so its click is the act that resolves
  the consequence it states. On a sheet that is not signed off yet the
  frame states the gate instead — stage 04 lists locked breakdowns only,
  so the click would otherwise land on whatever sheet it falls back to.
- **2026-08-15** — **The roll loses its scrollbar and its edge print**
  (user): a bar drawn across a piece of film is chrome, so both rolls
  hide it — honest only because both drag, and wheel/trackpad still work.
  The edge marking is retired: it cost two lines of height on a strip
  whose job is the pictures. (The rule that put OUR data there rather
  than a stock name stands, should it ever return.) A board frame now
  opens its take full size on click, like a take frame; a drag swallows
  exactly one click so ending a swipe never opens the lightbox.
- **2026-08-15** — **One roll, every strip of frames** (user, after four
  rounds of "I don't see it"): the film treatment went on the TAKES strip
  on stage 04 while the user was looking at the BOARD strip on the
  breakdown page the whole time. Both are a row of frames, so the
  treatment is now a `.filmroll` class both wear — perforated base, edge
  marking, frame lines — rather than one page's styling. A visual
  vocabulary that names a THING ("a strip of frames") must be written as
  that thing, or it lands on one surface and silently misses its twin.
- **2026-08-15** — **A perforation is a hole** (user, twice: "I don't
  see the filmstrip look"). The CSS was deployed and correct, but the
  perfs were drawn DARKER than the film base — which reads as an embossed
  rectangle, not a hole. On a lit strip a perforation transmits light and
  reads LIGHTER than the base. Inverted, and the strip is unmistakable.
- **2026-08-15** — **A parked tab now learns about a release** (user:
  "it says live but there are no changes live"). The server was correct —
  `no-cache`, a fresh ETag, the new bytes on disk — but this is a SPA that
  re-renders from in-memory JS, and the staleness check rode on NAVIGATION
  alone. A tab parked on one panel, which is exactly the tab someone has
  open while a fix is being shipped for them, never learned. It now also
  checks on a 60s timer and whenever the tab is brought back to the front.
  Still stated, never auto-reloaded: reloading is the user's act, mid-work.
- **2026-08-15** — **Film, tiers, and full size** (user, three
  corrections). The takes strip now actually looks like 35mm: a dark
  base, ROUNDED perforations along both edges drawn as a repeated inline
  SVG tile, edge markings printed in the margin between the perfs and the
  frames, and thin frame lines between takes. The perf is the one rounded
  corner in the app — it depicts a physical hole, not a control. Strips
  ask for the `thumb` tier (the board strip had been pulling `md` for a
  300px cell). And the lightbox now ENDS at full size without ever
  waiting to open: `md` paints immediately, the raw file loads behind it
  and swaps in when decoded, so the 2026-08-09 no-stall ruling and the
  ask for full size both hold.
- **2026-08-15** — **The board strip stops inventing a blocker**
  (user-caught). Every empty frame carried a hardcoded `SIZE —`, naming a
  problem the panel did not have: a panel that has simply never been
  rendered has no size problem. The frame now reads the SLOT MAP and
  states the real verdict — the true `SIZE — 3136×1344 INTO A 3479×795
  SLOT` where one exists, `NO APPROVED TAKE` where that is the issue, and
  nothing at all for a status it has no line for. Say the true thing or
  say nothing. The frames are also one window shape now (35mm, the take
  fitted inside), because per-take ratios made a strip that would not
  line up.
- **2026-08-15** — **The takes strip is film** (user): 35mm windows with
  each take fitted inside longest-edge first, perforated edges, and an
  edge marking carrying the panel and take count where a stock name would
  sit. Clicking a frame makes that take current and opens it full size —
  the window shows less than the take by design, so the way to the rest
  is the same click that selects it.
- **2026-08-15** — **A board's panels read along one strip** (user): the
  opener wrapped nine panels into three rows and pushed the specification
  off the screen. It is now a single horizontal strip you drag — pointer
  events, so pen and touch behave like a mouse — with momentum on a flick
  that decays per frame and stops at either end rather than coasting into
  a wall. Momentum is motion, so `prefers-reduced-motion` gets the drag
  without the glide.
- **2026-08-15** — **An object's REF shows what actually covers it**
  (user): clicking `REF` on a required object opened the whole library
  group; it now opens the plates SELECTED for that object, with `Show all
  n` one verb away — a set you cannot see is a set you cannot widen
  again. Choosing there writes back to the same per-panel pick the
  reference row reads, so the two can never disagree.
- **2026-08-15** — **Production bug: a paid render was thrown away by
  bookkeeping.** Generation returned `{"detail": "'sha256'"}` — a
  KeyError raised by the take-RECORD write, which runs after the image
  has come back from the engine. The synthetic palette plate carried no
  `sha256`, so one missing field on one reference destroyed a render the
  user had been charged for. The plate now carries its own hash, and the
  record reads every reference field defensively: nothing about
  bookkeeping may discard work that already succeeded.
- **2026-08-15** — **One palette, one reference** (user): the swatches of
  a palette now composite into a single labelled plate and ride as one
  image. Colour by colour, an eight-colour design language quietly spent
  eight of the render's fourteen reference slots — a panel with ONE
  subject group ticked reported "13 SUBJECT" and sat over the cap with
  nothing on screen to explain it. The count now names the palette as its
  own role, and step 04 ends with a manifest of every plate that will
  ride. **And a group's plates are chosen by looking at them** (user):
  `Choose plates` opens the group's photos with a USE tick per plate, so
  a five-plate group can ride as two.
- **2026-08-14** — **A reference row can be ticked, and looks it**
  (user: "nothing there lets me ADD a ref that was not automatically
  selected"). The off rows were tickable the whole time — the marker was
  a 13px `○` with no box, which reads as a bullet, not a control. §2.3
  ruled `○` over a bare dot so the off state read as half of a PAIR
  rather than as absence; an empty bordered box keeps that and adds the
  affordance `○` lacked. The row is now the hit target and says so on
  hover, and a tick confirms itself — the row brightens and states
  `ATTACHED — RIDES THE NEXT TAKE` in `--hold`, because a change you just
  made is your decision, not the app's.
- **2026-08-14** — **A reference row names its plates** (user asked "I
  can't tell what references are being used for the panel"): the rows
  stated a GROUP and a count, the plate ids sat in a hover title, and the
  verb called `Show ids` revealed the always-on anchors' ids only. Show
  ids now names every plate on every row — ticked and unticked — with a
  consecutive run collapsing to its ends (`REF-0028 → REF-0032`). The
  provenance rail and the reference rows share one renderer, so the two
  can never disagree about what rode a render.
- **2026-08-14** — **An approved take keeps its tools** (user-reported
  bug): approving a take hid the entire USE group — Full-size take,
  Repair region and Reject — because the empty-zone check tested only the
  FIRST `.act-items` span in the zone, which after the step-sequence
  rebuild was `act-approve`. Approve panel correctly steps aside once a
  take is approved; everything beside it went too. The zone now counts
  every button it holds. Rejecting an approved take is precisely when
  Reject matters most.
- **2026-08-14** — **A tool in a toolbar is a button** (user): the act
  bar's verbs went back to bordered controls at 13.5px/600. §1.4 still
  governs a verb inline beside its fact; a bar of tools is a different
  thing, and at 11.5px underlined text it stopped reading as tools at
  all. The run facts moved from the bar onto the image — facts about a
  picture ride on it, and in the bar they were folding three tools
  behind the `⋯` to protect a caption.
- **2026-08-14** — **Stage 03 joins the step sequence** (Part 3, mock
  hier-5a): one `seqStep()` now renders both surfaces, so the vocabulary
  cannot drift between them. Seven steps, the questions promoted out of a
  bullet into step 03 with their consequence stated, an approve gate that
  states its condition instead of lying, and the breakdown finally opens
  on the pictures it describes — an approved take per panel, or an empty
  frame at the panel's own ratio stating the blocker that keeps it empty.
  Per the user's rulings: the ledger is a hybrid (selects while drafting,
  a stated record once confirmed or locked), creation cards stay, and the
  forbidden-list duplicates stay. Vocabulary class generalised `.wb-card`
  → `.seq`; stage 02 remains, and only after this survives real use.
- **2026-08-14** — **The palette picker attaches a palette whole**
  (user-caught, twice). First fault: it carried its own inline notes
  reader that assumed the hex sat at index 1, but the shape is `language ·
  name · hex[/pair] · cite` — so it read the NAME as the hex (falling back
  to `#666666` for all nineteen) and the LANGUAGE as the name, printing
  "RESISTANCE #666666" nineteen times. It now reads through
  `swatchNotes()` like every other surface. Second fault: the rebuild
  offered a grid of individual colours, which is the exact shape *a set
  that means something as a set renders as one object* names as wrong —
  the ramp IS the swatch and the colours are its inside. It now offers one
  row per design language drawn with the shelf's own `.sw-ramp` (hero band
  leftmost, luminance order, pair split top/bottom), selection is an amber
  outline, and choosing a row attaches that palette whole.
- **2026-08-14** — **The step sequence** (STEP_SEQUENCE_SPEC, mock
  hier-4a): stage 04 rebuilt as six confirmations ending in a render, and
  Part 1's vocabulary folded into canon above — the image is the hero
  (outranking the rest of Layout patterns), three type sizes, fill
  classifies, verbs ink + underlined on one right edge, the step number as
  the spine, honest gates, row-not-block gutters, capped prose measures;
  three Do-nots (no truncated titles, no unprovable counts, no two words
  for one state). Three tokens added: `--band`, `--tile`, `--hairline`.
  **Fixed a live defect the sequence surfaced**: the Aspect select
  hardcoded 16:9 while the panel head reported the LAST TAKE's ratio, so
  Generate silently re-shaped a 21:9 hero panel — it now opens on the
  panel's established shape and states a mismatch in `--bad`. Also
  removed a headless `.stor-bar` rule body orphaned by canon-pass R6,
  which had left this stylesheet's braces unbalanced since 2026-08-10.
  Scoped to `.wb-card`; stage 03 is the next transfer, stage 02 only
  after this survives real use.
- **2026-08-14** — **RULED (HARNESS_AUDIT_2026-08-14, the first
  audit-by-use):** 16 of 18 Uncanonized rows ruled and emptied; R2
  (arrange room) and four parts of R4 (board looks) deferred pending the
  next recording walk. Six Layout canons added (record-has-no-status-
  colour, person's-sentence-never-Courier, lead-promotes-not-copies,
  knowing-stage-must-not-ask, locked-reads-as-document, artifact-vs-
  chrome typography), the dropdown panel componentized, three Do-nots
  (no wrapping verbs, no two-verbs-one-outcome, no product signals on
  dev tooling). Six use-found defects fixed: carried-notes rail
  repainted as a record (label `CARRIED NOTES · n`, notes in Archivo as
  typed, `Edit` + one reversible `Stop carrying`, hard delete inside the
  Edit modal); Status lead now promotes its blocker out of the list;
  stage 04 lands on the last breakdown worked; `.ghost`/`.text-act`
  never wrap; camera row breaks 3+2; composition check states its clean
  verdict. Dress kinds renamed into the closed block vocabulary;
  md-tier-preview-only enforced in the renderer; recorder chip to
  `--hold`.
- **2026-08-13** — **Harness tooling** (HARNESS_PLAN): `?record=1` loads
  app/static/recorder.js, which wraps `window.fetch`, records every /api/
  response off a real session, and downloads a fixture bundle via an
  amber-bordered Courier chip; `tools/build_harness.py <bundle>` packages
  the shipped frontend byte-identical with a replay shim so the designer
  clicks the actual UI offline. Fixtures are recorded, never authored;
  `/api/healthz` gained `app_sha` so the harness states its own staleness.
- **2026-08-13** — **One board across revisions** (user model): boards key
  on the base spec id; the newest locked revision defines structure;
  Create revision declares its panel scope in a checkbox modal; carried
  panels ride read-only and their approvals flow to the board; a revised
  panel's old take is OFFERED (`REVISED SINCE`) until re-rendered or
  explicitly Kept (journaled); provenance always stated (`FROM R(n)`,
  `KEPT`, `BUILT ON R(n)`).
- **2026-08-13** — **Per-swatch palette selection** (user): the whole
  palette no longer rides every render (all 19 attached via one
  suffix-less group checkbox, colliding with the 14-image cap). A
  `Palette` selector leads the rendering settings; empty = the shelf's
  capped newest-2, any pick owns the role exactly.
- **2026-08-13** — **Rejection notes are indestructible by accident**
  (user ruling): deleting a take archives its note WITH its retired flag
  and the rail keeps showing it (`TAKE DELETED, NOTE CARRIES`); notes are
  edited by their Edit verb and die only by their own confirmed, journaled
  Delete verb. `GET /carried-feedback` is the rail's single source.
- **2026-08-13** — **Correction intake** (user, from the GT40 rejection
  debrief): a saved rejection is parsed into proposed structural deltas
  (camera axis, require/forbid, brief extension) shown as a checklist
  under its CARRIED REJECTIONS row; applying routes through the existing
  journaled amend doors; the verbatim carry coexists until retired.
- **2026-08-13** — **Composition check** (user): a free pre-render verdict —
  the narrative model reads the panel's screenplay scene and judges the
  compiled prompt's subject prominence, angle, action coverage and
  composition; advisory only, rendered in the existing `.report` host with
  an Apply-suggested-camera handoff into the existing camera editor.
- **2026-08-13** — **Camera orientation axis** (user, from the GT40
  rejection debrief): the shared camera row gains a fifth `View` select
  (azimuth — front/three-quarter/side/rear); no baseline, unset = model's
  choice, stated line omits it when unset.
- **2026-08-13** — **The arrange room works in the content field**
  (user bug report, second round: the room still disagreed with the
  board). The sheet grammar renders panels inside the content rect —
  margins plus the masthead band, a ~2.02:1 field on a 16:9 page — but
  the room previewed tiles across a full 16:9 surface and computed its
  pixel readouts against the full canvas, so every panel previewed
  ~14% narrower than the export rendered it, and the advisory readouts
  disagreed with the gate. Corrected: `GET /api/sheets/{id}` states the
  derived `content_rect`, and the room's surface aspect, readouts,
  ratio snap, and crop aspects all work in that field — room, map, gate
  and export now describe identical panels.
- **2026-08-13** — **Dress is additive** (user bug report: exported
  panels cropped differently than arranged, and the slot map disagreed
  with the room). The original model carved dress bands out of the
  fixed canvas and rescaled the panels, warping every slot's aspect —
  and since a crop is framing intent, the display window re-derived
  differently on export. Corrected: the page GROWS to hold the dress
  (Art Board taller, Tech Design wider+taller) and the panel field
  keeps its exact arranged pixels — crops, room, map, and pixel
  verdicts identical bare and dressed; the slot map shows the raw
  arrangement again. Also: swatch labels clip to their own cell,
  compact swatches keyline (VOID BLACK vanished on the dark ground),
  and the atmosphere strip states place/hour only (the render intent
  already reads as the masthead tagline). The assembled record states
  the artifact's real dims.
- **2026-08-13** — **Board looks** (user): an arranged board can carry a
  presentation style — Art Board (parchment, serif masthead + tagline,
  hand annotations from the slots' own annotation text, palette swatch
  strip, atmosphere slug) or Tech Design (near-black, mono, keylined
  panels with registration ticks and panel ids, spec table column,
  material chips, compact hex row) — chosen in the room's `Style…`
  picker from real renders of the board itself. The look is a sheet
  sibling (`look`), survives every arrangement commit, and dresses
  previews, export and assembly ONLY: the room stays INK (user ruling).
  Dress is pure derivation (`looks.dressed`), resolved from canon at
  render time; readiness and the export gate judge the dressed sheet.
  Render faces are now bundled OFL files (EB Garamond, IBM Plex Mono,
  Inter, Zilla Slab, + new hand voice Caveat) — Linux tenants rendered
  bitmap type before this. Non-canon: see the table (seven questions).
- **2026-08-13** — **Lab migration + mode switch** (user): Arrange is a
  MODE — the readiness map hands over to the room and `Done arranging`
  brings it back (two boards on one page read as a copy). Tiles render
  THROUGH the crop's display window; the crop modal is one full-plate
  stage with HAND/CROP icon tools and a live ON-THE-PANEL preview.
  **Crop-as-framing-intent canonized in code** (`sheet.display_window`,
  one function feeding renderer, readiness and the ladder): the drawn
  window re-derives for the frame's aspect and only the plate gates —
  `SHORT — PLATE SHOWS…`. Claims are one-step (through the next panel;
  refugees stack, never dock beside). Boards remember the breakdown and
  drilled board being worked on; slots follow the latest approved take.
- **2026-08-12** — **The arrange room gets its physics** (user-directed,
  iterated in the Reflow Lab artifact until it felt right): tiles are
  the real takes, ghosted; linked resize, split-docking, claim arrows,
  bench/trash/+, ratio + grid snap, live pixel gate. The client edits a
  rows→columns→cells STRUCTURE and commits it whole
  (`PUT /api/sheets/{id}/arrangement`); the server maps structure to
  slot geometry — R2's "geometry computed once" now reads: once, on the
  server, per commit. The stage-05 slot map also shows each panel's
  take, ghosted, under its verdict chrome. Non-canon: see the table.
- **2026-08-12** — **Every page is a shareable address** (user): plain
  paths for every stage and selection — `/breakdowns/<spec>`,
  `/panels/<spec>[/<panel>]`, `/boards/<spec>[/arrange|/<board-id>]`,
  and the tools. The server boots the stamped SPA for any non-API path;
  sign-in carries the destination (`/login?next=`); selections keep the
  address honest; Back/Forward walk history. Non-canon: URL vocabulary
  row in the table (no visible UI).
- **2026-08-12** — **The Lookbook surface is rolled back** (user: "too
  big, and separate from the Board panel"). Gone: the nav tool, the
  shelf, sheet authoring (archetypes/styles/sizes/block tray/captions),
  lookbook PDF sets, and their API routes. Stays: the sheet model as the
  boards' one renderer, and the composer as the **inline arrange room**
  on stage 05 (`Arrange this board` unfolds it under the slot map;
  Fill/Swap/Crop/Clear per slot, drag-resize, stated export gate, PNG +
  PDF export). §13 items amended in place; non-canon row above. The
  band's tool list loses Lookbook everywhere it was enumerated.
- **2026-08-12** — **Review fix batch** (2026-08-12 review of .14–.21): the
  composer's export gate gains the `SLOT_APPROVAL` kind (slots hold
  approved takes only — arrange leaves unapproved panels as empty slots,
  and a take rejected after placement turns the gate red); arrange chunks
  oversized boards into multiple blocks instead of a 422; arranged
  mastheads are born BOUND; legacy autofill shot words (FULL_BODY/DETAIL)
  migrate onto the camera enum everywhere a scale is read. Non-canon: see
  the Uncanonized table (copy-only review).
- **2026-08-10** — **Canonization pass** (CANONIZATION_PASS_2026-08-10,
  R1–R10 + mocks au-*): all nine Uncanonized rows ruled and the table
  emptied. Composer amber exemption REFUSED — two spends survive
  (selection, Export); block chip → tags-ride-the-image, AUTHORED → plain
  Courier fact, stale acts equal ghosts. Overlay drift resolved by
  structure: the renderer emits its geometry manifest and the JS mirror is
  deleted (geometry-computed-once canonized). Unanchored locations become
  a labelled REGISTER under the SCENES grid (card-is-for-a-picture
  canonized; no own shelf). The ramps ARE the STYLE shelf; quarantine
  keeps cards below. Storage bar deleted — Courier number line carries
  the state (no-second-bar canonized). Workbench camera collapses to a
  stated line with `Change camera` (one-control-two-presentations
  canonized); brief stays in place with inheritance stated
  (room-owed-on-inheritance canonized). Board type moves above the brief.
  Remembered-selection copy: `RODE THE PREVIOUS TAKE`.
- **2026-08-10** — **The sheet grammar lands** (SHEET_SYSTEM_PLAN, rulings
  R1–R8): boards and lookbook pages become one mechanism — twelve block
  types, six sheet styles (INK is the boards'; its ground moves to
  #131418 deliberately), the fixed-floor size ladder with elastic
  evidence type, caption bindings that never auto-adopt, and the
  composer (tray · fitted sheet · rail) behind a Lookbook tool button.
  Stage 03 copy renamed **breakdown** (R7 — "sheet" now means exactly one
  thing). Sheet ink is namespaced under `.sheet[data-style]`, never
  `:root` (token-test enforced). Non-canon: see the Uncanonized table.
- **2026-08-08** — **Editable panel brief + remembered reference selection**
  (user): the workbench purpose line gains an `Edit brief` text act (in-place
  textarea, ghost Save, journaled amend, lock re-stamped; APPROVED take
  freezes the brief and the gate reads as state), and the reference
  checkboxes now remember the newest take's selection instead of resetting to
  the matcher. Both in the Uncanonized table.
- **2026-08-07** — **The look interview leads Production Design** (user):
  the rail is now `01 Interview · 02 Anchors · 03 Scan · 04 Cast ·
  05 Bible · 06 Bake-off`. What the director wants it to feel like is
  stated before the machine reads anything; the interview is five
  free-text fields with no dependency on the scan, so nothing gates it.
  Steps 3 and 4 remain swapped per LOCKED_STAGE_PLAN L3 — the interview
  still precedes casting. Also corrected here: three step numbers in this
  file had drifted (Cast documented as 3, implemented as 4; the
  environment card as 2, implemented in the scan step), and the SUBJECTS
  read-tile had been scrolling to the interview instead of Cast since that
  swap.
- **2026-08-07** — One act, one name (user): the link that creates a
  breakdown from a location read `Create Breakdown` on Screenplay and
  `Make sheet` on Production Design. Both are `Create breakdown` now, and
  `Open sheet` is `Open breakdown` — sentence case, like every other
  button. `tests/test_vocabulary.py` holds it.
- **2026-08-08** — Carried rejections become **retirable** (user): a
  correction that was satisfied — or that a newer note supersedes — can be
  retired from the provenance rail and stops entering future prompts; the
  rejection and its history stay, the retirement is logged, and Reinstate
  reverses it. Corrections also order newest-first in the prompt: the
  latest note is the director's current mind. Found when two carried notes
  contradicted — "get rid of the person at the window" lost to an older
  "closer adherence to the reference provided" whose reference contained
  the person; an image plus adhere-closer beats a text negation.
- **2026-08-08** — Take action bar: Approve panel becomes the filled
  amber verdict, the six remaining verbs become text acts in labelled USE
  and DERIVE groups, arrows dropped, DERIVE collapses to ⋯ before the row
  wraps. T2's one-grammar clause superseded; decision-not-code-owns-
  hierarchy canonized. (Supersedes the 14a peer-cluster geometry shipped
  earlier the same day.)
- **2026-08-08** — The screenplay's **locations reach the Reference
  library** (user): the SCENES shelf gains the uncast pattern's twin —
  unanchored places as cards with one act that prefills a titled
  `LOCATION_GEOMETRY` role, anchored-ness judged by the panel matcher's
  own two-way containment so shelf and pre-check cannot disagree, and
  library search covering location names and environments. Casting stays
  subjects-only: subjects ride per panel appearance, places ride per
  scene coverage. Flagged for a full design pass, per the user.
- **2026-08-08** — Take action bar brought to **corrected mock 14a**
  (comparison pass, pending since the mock arrived after T1/T2 shipped
  from written spec): the identity tag moves to the TOP right and states
  `CAND-0008 · TAKE 2 OF 2` — ordinal by creation position, not list
  index; the bar loses its box, fences and internal rule — each verb's
  ghost border is the only chrome, Approve holding the left in its green,
  the cluster right-aligned, wrapping never scrolling. Reported
  deviation: Reject stays at the far end — the mock omits it, but
  removing a verb is functionality, and styling work does not change
  functionality.
- **2026-08-08** — Reference's STYLE shelf **consolidates swatches into
  ramps** (user): the same one-object-per-language presentation as the
  Production Design column, opening the same viewer. Doing it honestly
  meant hoisting the swatch viewer to module scope — one viewer, two
  pages — with the page-specific facts as options: `refresh` names the
  view to re-render, and `onRescan` is absent where no engine picker
  exists, so Rescan only renders where it can actually run. Quarantined
  swatches keep their card; a mixed group offers Approve only on rows
  still provisional.
- **2026-08-07** — Disk space is a **gate, not a 502** (user incident): a
  studio filled its volume and region repair died mid-write with
  `[Errno 28]`. Every render path now refuses before the spend, stating
  what is free and how to reclaim it; Settings carries a storage readout
  with a by-kind breakdown; and the pre-import safety copy is capped at
  ONE, is refused outright when it would not fit, and is finally
  downloadable — it was insurance with no way to collect it.
- **2026-08-07** — The auto breakdown takes a **stated board type** (user
  bug): a scene-seeded draft rewritten as a location study in prose came
  back as the seeded scene. The brief was never dropped — it simply could
  not outweigh a scene anchor that asserted "This board is about THESE
  scenes" for every board, derived only from the location name, so a
  rewritten brief produced a byte-identical anchor. The anchor now supplies
  the evidence base and the board type states the shape; the `scene` field
  stops asking a LOCATION board to describe a scene; and a stated type
  outranks the model's reading of the prose.
- **2026-08-07** — Canonization pass: all seven Uncanonized rows ruled.
  Verb-sits-with-its-object canonized as the pair to act-where-condition-
  is-met; bulk verdicts withheld until everything judged has been seen;
  destructive acts only offered where their object can be read in full;
  amber confirmed as blocking-only, never a report. The approved ramp
  row's × is removed; Rescan leaves the verdict bar.
- **2026-08-07** — Step 2: logline above the counts, stat tiles cut a
  third; environments edit in a full modal that names their inheriting
  sheets; locations capped at five per environment with an expand row.
  Head-and-tail lists and edit-in-a-room canonized.
- **2026-08-07** — Swatches can be **rescanned** (user): aimed at one
  design language or run as a wider **Deep scan**, both taking an optional
  brief. Either way the engine is told what the palette already holds AND
  what was already rejected, so a rescan proposes what is missing instead
  of re-asking a settled question.
- **2026-08-07** — Breakdown **design questions can be answered**, and the
  answers are canon (user): they ride every panel's prompt as DESIGN
  DECISIONS. Unanswered ones are never sent — an open question in a prompt
  is an invitation to invent. The block's copy is mode-aware now; it used
  to tell the user to run a design exploration while they were reading one.
- **2026-08-07** — **Time of day is a select** (user bug): it was an input
  with a datalist, and a datalist filters itself away against a value like
  `SAME`, leaving nothing to pick. `SAME` / `CONTINUOUS` / `LATER` are
  screenplay continuity markers, not hours, and no longer become one at
  extraction; an unrecognised stored value is still offered so opening a
  sheet never silently changes it.
- **2026-08-07** — **Review all N** reaches the approved column too
  (user): the proposal bar's act disappears with the proposals, so a
  finished palette could only be read one language at a time. A text act
  under the ramp rows opens every approved language in one scroll.
- **2026-08-07** — The palette review gains **Review all N** and reaches
  approved swatches (user): `Approve all 19` could act across languages
  nobody had opened, so the viewer now takes a LIST of groups — one for a
  ramp click, all of them for the bar's new act — and the bar states how
  many languages are still unopened. Approved ramp rows open the same
  viewer in an APPROVED mode (`Recolor · Reject`, no `Approve`, no bulk
  verbs); that header case was written into PALETTE_GROUPS_PLAN §2.1 and
  had nothing reaching it, which broke the ramp's own rule that members
  are one click away. `Reject` there demotes out of canon and is NOT the
  row's `×`, which deletes.
- **2026-08-06** — Palette swatches group into one ramp per design
  language (hero leftmost, double width); per-colour facts and verdicts
  move into the swatch viewer. **Set-as-one-object canonized** — see the
  composition section. RULED: the hero chip and `OPEN` carry amber after
  all (the earlier non-canon build made them `--ink-dim`); the recolour
  pencil is retired — `Recolor` is a text act in the viewer, so the app
  still has no action glyph.
- **2026-08-06** — Swatches gain a hero, a shorter tongue and an editable
  colour (user): each design language names ONE hero colour — the one a
  production designer splashes through that faction's sets so the area
  reads on sight; the edit takes a colour picker beside the hex (user), the
  two kept in sync and an unset one hatched rather than shown as black;
  citations become LABELS ("cold GRM white light",
  "GT40 yellow") rather than quoted sentences, clamped to six words on the
  way in; and a pencil on the swatch repaints it in place, keeping the
  reference id so recorded approvals are not orphaned. Generating them now
  states its wait in the canon `.busy` strip instead of swapping a button
  label. Non-canon: see the Uncanonized table.
- **2026-08-06** — Backing up a production states its wait (user): the
  Back up button streamed nothing and showed nothing, so a large
  production packed in silence. It now hosts the canon `.busy` strip on
  its own card — "Packing …", then live bytes as the zip downloads.
  Non-canon: see the Uncanonized table.
- **2026-08-06** — Productions gain **Import backup** (user): restore has
  always made a NEW production; import sets an EXISTING one to the version
  in a zip. The zip is read before the warning is written, so the modal
  names what the archive holds, and the confirmation is the typed
  production name — the same grammar as Delete, because it destroys the
  same things. Non-canon: see the Uncanonized table.
- **2026-08-06** — The compiled prompt gains Download (user): a
  16,000-character prompt is a file, not a clipboard payload. It writes a
  .md whose header carries what the prompt body cannot — engine, size,
  and the references actually attached, or a stated "none, this rendered
  from the spec and style anchors alone".

- **2026-08-06** — Intake widths corrected (user): the blank door's Mode
  and Board type truncated. Mode options shed their explanatory suffixes
  (a select is only as wide as its longest option), the door ratio went
  1.5fr → 1.15fr, and Spec ID took its own row so the two machine-value
  selects have a full half each — mock 13a grouped them on one row, which
  no honest split of that column affords.

- **2026-08-06** — Breakdown intake (BREAKDOWN_INTAKE B1–B5, mock 13a):
  the two ways to make a sheet became one section of two doors with amber
  on the recommended one; the brief leads the auto door; the Spec ID help
  became a `?` card that reassures before it warns; the sheets table is
  data only, with the labelled-table treatment and a count.

- **2026-08-06** — Take viewer (TAKE_ACTIONS T1–T3): state and identity
  moved onto the image, the action row carries verbs only and wraps
  instead of scrolling, and the six peer verbs all render as ghost
  buttons — they were one button and five bare text links, which read as
  one action plus five footnotes.

- **2026-08-06** — The hatch canonized as the only empty-image surface
  (HATCH_RULE H1–H3): three classes, always 135°, never re-declared
  inline. Audit found zero drift in `app/`; the storefront gained a
  mirrored copy with a contract comparing the two stylesheets.

- **2026-08-06** — Swatch generation moved to step 5 beside the saved
  Bible; act-where-condition-is-met canonized as the pair to anchored
  explanation. The Uncanonized table is empty.

- **2026-08-06** — Production Design v3 (PRODUCTION_DESIGN_V3_PLAN D1–D6,
  D8, D9; mock pd3-full-page): states-not-explains canonized app-wide;
  Courier step headings + condition lines; six-step rail; READ FOUND
  stat tiles + accent-ruled logline; labelled locations table (fixed
  tracks, withheld-verb gate, no inner scroll); open questions two-up;
  interview two-column. D8 rulings: swatch proposals persist as
  PROVISIONAL refs, approve-all ghosted, Save gate as dashed tag, update
  bar below the band, four-anchor row and no-use-in-draft ratified —
  Uncanonized table emptied. Preset-look pattern canonized ahead of its
  plate library (D7 pending). Dead reveal-strip CSS deleted.

- **2026-08-05** — Settings control panel (SETTINGS_CONTROL_PANEL_PLAN
  P1–P4, mock 18b): the configured AI & engines tab rebuilt to the
  states-never-explains economy — role cards stripped to name + live
  selector, one equal-row credential list (unconnected rows carry only
  Authenticate), stat tiles replaced by the one-line MODELS summary.
  Third-party brand icons canonized app-wide (P3); dead CSS deleted
  (grep-proofed): ai-head/bill-warn/sec-sub/role-jobs/role-sel-meta/
  rec-*/role-note/cred-tag/cred-ident/cred-foot/cred-mark.none/sec-act/
  reach-*/cred-grid4/cred-connect/ok-k.

- **2026-08-05** — The two-mode band (BAND_CONDENSE_PLAN B1–B3, snippet
  verbatim): the pipeline band condenses while a tool view is open.

- **2026-08-04** — Canonization pass: Uncanonized table emptied under
  CANONIZATION_PASS.md R1–R19; --warn deleted (aliased accent),
  translucent ambers tokenized, mock-16b deviation ratified as the
  truthful-deviation example, notification/mode/refusal/withheld-verb
  vocabularies ruled. Dead CSS deleted (grep-proofed):
  boards-empty/be-*/path-box/path-row, engine-cards/eng-head/eng-model,
  prod-moved, take-label state rules; kept .subj-add and .take-label
  base (still generated).

- **2026-08-04** — Reference snippets delivered and adopted (marquee +
  AI-models notice), all hexes mapped to tokens: the marquee's channel/
  tile anatomy is final; the notice gains the typewriter grammar — a
  one-time amber rule-sweep and a Courier block caret blinking with
  steps(1) (a fading caret reads as a glitch), both under
  prefers-reduced-motion. The verification loop is now EXECUTABLE:
  `.claude/skills/design-verify/` + the standing token contracts in
  `tests/test_design_tokens.py` (CI-enforced), mandated by CLAUDE.md for
  every UI-touching change.

- **2026-08-04** — Conformance audit (21 findings, user-prompted): `.mono`
  utility DEFINED at last — it was used ~45 times but never existed, so a
  swath of canonized Courier (lock-popover steps, prod-card slugs, the
  C2 line, SCOPE, bf-pid…) silently rendered Archivo. Card Approve
  buttons stop multiplying amber (--ok approve grammar); `a.ghost`
  styled; not-yet-done badges move REJECTED→LOCKED grammar; CANDIDATE
  chip, held counts, open-production marks, `+ New production`, toast
  border and pending counts leave the amber budget; warn states ride
  `--warn`; Consolas→`var(--mono)`; wrong token fallbacks dropped;
  `--accent-hover` tokenizes the pre-existing hover tint (ratify);
  selection hygiene extended; structural-board palette marked as a
  content exemption. Open questions logged in the Uncanonized table.

- **2026-08-04** — Verifying-against-mocks process added (MOCK_PARITY
  ruling) and applied to the first-run Settings screen: outer panel
  restored (the dropped-wrapper failure), notice divider at 34px, role
  cards back to one row with text-sized chips, active tab marker moved
  to a 2px bottom border on --bg, Add model set in Archivo, PRODUCTIONS
  MOVED pointer hidden on first run, panel/section spacing per mock.

- **2026-08-04** — F6 backend shipped: the narrative role now runs on
  the Anthropic key or the OpenRouter connection as well as OpenAI and
  Gemini. The credential row's STORED — USED ONCE… interim copy retires
  (it now tests and states NARRATIVE · <model>); the narrative role
  select lists every usable home and persists `narrative_provider`; the
  research selects (Scene Scan, breakdown draft) get their own narrative
  filler — image-model ids had leaked into them since the connectors
  rewrite, where every pick was a server-side 422.

- **2026-08-03** — First-run rebuilt (SETTINGS_FIRST_RUN_PLAN F1–F7): the
  AI & engines page gains two lives — a setup form before any credential
  (OpenRouter quick-start hero with the page's only amber, provider
  marquee from the locally-served LobeHub set, account list with
  Authenticate modals, withheld-verb role tags) and the standing control
  panel after. Connecting OpenRouter sets the recommended defaults
  (gpt-5.6 narrative · GPT Image 2 via OpenRouter). Anthropic Claude row
  ships ahead of its backend — the key stores with the condition stated.
  Section headers renamed: SET DEFAULT MODELS / WHAT PAYS FOR IT / WHAT
  ELSE IS REACHABLE (numeric prefixes retired). New canon: the two-lives
  rule, the withheld-verb tag over disabled dropdowns, the marquee and
  icon-source rules.
- **2026-08-03** — The four-anchor ruling (user, adversarially reviewed):
  style anchors restructure as three MOVIE parameters (WORLD_TEXTURE,
  COLOR_PALETTE, CINEMATOGRAPHY_STYLE — palette explicitly outside
  cinematography's jurisdiction) plus one BOARD parameter
  (BOARD_RENDERING_STYLE, presentation only). All four auto-attach,
  capped at 2 per role so style never starves subject anchoring;
  BOARD_LAYOUT_STYLE leaves Production Design for Assembly (its gate
  already lived there); the bible drafter is forbidden medium language
  outside Rendering Language / Board Presentation.
- **2026-08-03** — Settings rebuilt for two AI roles and connectors
  (CONNECTORS_UI_PLAN C1–C9): recommendation ruled as a stated fact with
  a reason, credentials unified into one list, catalog grouped by
  capability, per-panel picker gains search with server-side reach,
  header dots become one square per role. New canon: three-question
  Settings order, capability-before-vendor grouping, the recommendation /
  credential-row / capability-badge components, role squares and
  typographic tiles under Icons. One truthful deviation from mock 16b:
  OpenRouter's PKCE key IS stored on this machine (calls need it), so the
  row states SCOPED KEY — REVOKE FROM THEIR DASHBOARD rather than the
  mock's "no key held" claim.
- **2026-08-03** — Brand icon lands (designer handoff `icon_update`): new
  **Brand** section (the mark, two-master rule, placement rules); icons
  served at `/icons/` on both surfaces with full favicon/manifest head
  snippets. Handoff spec `brand/BRAND_ICON.md` folded in and deleted.
- **2026-08-03** — Panel card redesign (PANEL_CARD_PLAN P1–P9, designer
  ruling): the card ships as one component with two lives — work order
  (numbered required table with REF/HOLD marks, stated forbidden/scope,
  summarised style anchors, named zero-match state, one amber Generate
  first take + dispatch facts) and light table (one action bar, take
  captions, merged dossier with true shape label and the no-subject-
  references finding, legible navigator). New canon: empty-state rule,
  summarised auto-attachment, the stated zero state, one-bar action
  grouping. GET /api/specs/{id} gained lock_hash for the dispatch line.
- **2026-08-03** — Debug tools (user-directed): Settings gains a Debug
  tools tab (mock engine + page-text edit mode); new UNCANONIZED
  `.text-edit-chip` fixed mode banner (z 60, amber left border). Mock
  output is always stamped MOCK — it can never read as a real render.
  Same day, owner-linked (user ruling): the tab, endpoints and mock
  provider exist only on the owner's installs (`SCREENBOARD_DEBUG_TOOLS`,
  set by the store for OWNER_EMAILS studios) — customers never see them.
- **2026-08-01** — Locked-stage pass (LOCKED_STAGE_PLAN L1–L4): a locked
  stage is a condition, not a destination — unmet stages are inert with a
  LOCKED chip; clicking one opens the anchored explanation under the
  first unmet stage's cell; gate steps read from live state (scan_done
  added to stage_summary); the stage checklist replaces every
  explanation-plus-button empty state and the rows are the navigation;
  Production Design steps 3↔4 swapped (interview before casting).
- **2026-08-01** — Director's ruling: the template default art direction
  (DEFAULT_STYLE_BIBLE — the Beltminers-flavored VISUAL STYLE block) is
  deleted. Every production's rendering style comes only from its own
  bible (Cinematography and Rendering); with no bible the style text is
  empty and rendering is gated, never silently painted with another
  film's look. Breakdowns gate on the bible for the same reason.
- **2026-08-01** — Productions pass ratified: nav order, single amber
  fill, additive rename slug, duplicate/delete gates, reach-band panel
  semantics confirmed as built; "Wrapped" replaced with truthful
  last-activity phrasing; Boards middle state gets a one-line path.
- **2026-08-01** — Productions pass: projects renamed "production" in copy
  and moved out of Settings into their own view as cards with reach bands
  and per-production DO-THIS-NEXT; ACTIVE badge retired for the open-state
  vocabulary; inline rename canonized; backup age escalates as care, never
  as a blocker; first-run and empty-Boards states state the path.
- **2026-07-31** — Cloud/product split (director's ruling): the app gained
  an env-gated workspace login (`SCREENBOARD_ACCESS_TOKEN`; standalone
  installs unaffected) and a Projects panel in Settings (multi-project
  save/load; engines and keys stay install-level). Both logged as
  uncanonized — the auth surface and the switcher need design rulings.
- **2026-07-31** — Board layout grammar (director's ruling): "Aspect" is
  the new default variant — slot geometry derives from the takes' own
  aspect ratios (justified rows, aspect first, scale second, crop last,
  residual crop uniform and minimal); the old sheet-allocation hero
  grammar stays selectable as "Allocation". Variant chip vocabulary
  unchanged otherwise.
- **2026-07-31** — Four user-directed changes logged as uncanonized (see
  table): the Production Design locations verb became "Create Breakdown"
  (diverging from the canonical finder verb pair), design-language cards
  gained a "Derive from screenplay" keywords button, and panel cards
  gained per-panel environment and design-language overrides. The table
  is at the review threshold.
- **2026-07-31** — Stage-02 rebuild (PRODUCTION_DESIGN_PLAN P1–P9): the
  read presents as a reveal (strip with linking counts, answerable open
  questions, capped uncast triage with per-row bulk cast, locations as a
  finder list on the shared `buildLocFinder` code path); Gap 5 landed
  (CONFIRMED/PROPOSED worlds, merge-on-rerun preserving confirmations and
  answers, faction self-check that never adds a language itself); Gap 6
  landed (environments as a first-class axis — extraction with verbatim
  slugline assignment, `## Environments` level-3 Bible container, one
  environment per sheet injected between languages and lessons, grouped
  finder + coverage table, `PROMPT WILL CARRY` receipt). New canon: read
  reveal (Layout), environment card + scope carry line (Components),
  PROPOSED chip state (vocabulary picker); `.text-act` widened to the
  global text-action; step badges cover all six wizard steps.
- **2026-07-30** — One-library restructure (ONE_LIBRARY_PLAN D1–D6):
  Research renamed REFERENCE; the view became three shelves ordered by
  ride-along (STYLE / SUBJECTS / SCENES) with intake behind + Add
  reference; subject cards became the SUBJECTS shelf (one component, two
  hosts) with kind + CAST/UNCAST badges and editable identity text;
  wizard step 3 became "Cast the film" — a door into the shelf with
  grouped uncast proposals; object intake gained provenance-grouped
  suggestion chips (library / scene-paragraph). One-library model added
  to Layout patterns; subject card to Components; vocabulary picker
  amended with grouped suggestion chips.
- **2026-07-30** — Placeholder hatch superseded by user ruling: opaque
  two-tone 135° bands (assembly-style), 7/14px standard, 5/10px fine,
  red-shifted pair for error surfaces.
- **2026-07-30** — Review c: placeholder hatch specced by eye (2px/11px 45°,
  3.5% on --bg2 / 5% on --field, class-applied); pending tiles, take tags,
  finder list, lock strip canonized; object intake row folded into the
  intake-row rule.
- **2026-07-30** — Feature batch pending design review (see uncanonized
  table): pending take tiles, take state tags, scene browser, placeholder
  hatch. Presentation rulings the designer should know: boards now
  COVER-CROP takes to fill their slots (originals one click away; too-small
  takes letterbox and flag — slot-map TOO SMALL is now either-dimension);
  board grammars seed blank sheets (panel count + allocation only, per
  board type); promoted takes carry their reference id; sheet IDs enforce
  CAPS as typed; the screenplay stage gained Read-the-screenplay (reading
  view) and the scene browser.
- **2026-07-30** — Vocabulary picker canonized: suggestion chips stateless,
  facet toggles `.vchip.set` (never amber), conditional stored-as preview.
- **2026-07-30** — Design review: intake row, registry rows, and reading
  view canonized (with role prefix, test-state coloring, identity line);
  pipeline size cap surfaced on the Size select; custom engines stay out of
  repair by ruling. Aspect catalog shipped the same day: film-format names
  (CinemaScope 2.55:1, Scope 2.39:1, VistaVision 3:2, Academy 1.37:1),
  labels "Name — ratio", unsupported ratios disabled per engine, snap on
  model change — the pipeline no longer silently approximates.
- **2026-07-29** — First live-use findings pass: scrollbar amendment applied;
  repair overlay gains Esc + "Close — render continues"; Research intake
  compacted to a top row (uncanonized); custom user engines added to Settings
  (uncanonized rows) and every Model dropdown went dynamic; provenance prompt
  gains Copy / Expand reading view (uncanonized); ChatGPT-pipeline size
  400 fixed (tool presets only). See design_handoff/FEATURE_INVENTORY.md.
- **2026-07-29** — Scrollbar treatment added (thin, square, track invisible,
  thumb --line → --ink-faint on hover).
- **2026-07-29** — Plan v3 built (C1–C14): five-stage band with live
  sublines + engine dots; Status/Screenplay/Assembly views split out; the
  judging room (rail · stage · provenance); canonical blocking rows, recent
  feed, coverage meter, slot map, gate strip, fact rows — all folded into the
  sections above and the uncanonized table cleared. Variant chips, engine
  cards, filter chips, step badges added per mocks 4b/4c/4d/2a. Known
  deliberate ambers beyond the one-per-screen rule, both mock-sanctioned:
  the active variant/filter chip (selection state) and the band's current
  stage. Reject/quarantine copy corrected; Generate is not amber.
- **2026-07-29** — Backend-enablement UI (mocks 1a/4a/4b in the current nav):
  dashboard rebuilt around DO-THIS-NEXT + blocking rows + recent feed;
  screenplay panel gains the location coverage table; assembly gains the slot
  map; reference cards state their render usage; bible shows REV n; settings
  show last engine-test outcome. Four uncanonized patterns logged above —
  table is at the review threshold. Emoji stripped from Crop/Repair buttons
  (mock-sanctioned arrows on → Reference / → Light study kept).
- **2026-09-10** — `.cd-blocked` (a stated gate where the cost line sits when the act is available).
- **2026-09-12** — The board PREVIEW's type joins the scale: `.bf-title` 24px, `.bf-sub` 13px, both were `clamp()`. Its COLOURS stay on the board's palette (audit #15) — the 4K composite is drawn server-side by PIL and never comes from this DOM, so only the palette ever needed to match. The harness chip in `recorder.js` goes 12px → 13px.
- **2026-09-14** — RETIRED: `.ds-go` and the `go-wizard` button — the pipeline band is the route to stage 02.
- **2026-09-14** — Locations: the Bible gate is stated once above the table (`.loc-gate-one`) instead of on all seventeen rows; `.loc-turn` becomes Archivo in its own case, Courier kicker only; the ENVIRONMENT header loses its definition.
- **2026-09-13** — COPY DISCIPLINE: eleven asides removed or cut to marks; cost becomes a token; a locked segment is shown, not narrated (`--hairline` borders, the current one dimming to `--accent-line`, label never below `--ink-faint`).
- **2026-09-13** — THE TYPE SCALE IS ONE TABLE: eleven role tokens at the top of `styles.css`, each `calc(<base>px * var(--t-scale))`; 675 literal sizes across both apps replaced; tests pin roles, not numbers. `--t-scale: .8` makes the app 20% smaller in one line.
- **2026-09-12** — SCALE = TYPE_SCALE_R2 × 1.5: 15/17/18/20/22/24/27/30/33/36/48. The two tight Courier tiers (15, 17) are uppercase-only and earned by measurement. Live tiers went from 2 to 6; smallest rendered glyph stays 10px.
- **2026-09-12** — 10px GLYPH FLOOR (user ruling): no letter of either case renders under 10px. Archivo 18px, all Courier 20px; 13/14/15/16/17 retired. Smallest rendered glyph app-wide is 10px, measured at 1280 and 1560px.
- **2026-09-12** — TYPE FLOOR measured in cap height: `--mono` leads with Consolas; the Courier step is 15px (13px retired); every Courier rule carries a size. Smallest rendered cap height app-wide goes 8px → 10px, measured at 1100 and 1560px.
- **2026-09-12** — COLOUR FLOOR, measured: `--hold` colours no glyph and `--bad` only at headline scale or beside a hairline; status moves to a 2px left rule with the words in `--ink-faint`. `.gen-warn`, `.gen-gate`, `.made-blocker`, `.req-mark.hold`, `.stor-line.*`, `.lb-fill-v.*`, `.prod-care.*`, `.rail-mark.*` gain that rule.
- **2026-09-12** — LEGIBILITY FLOOR, app-wide: nine type steps (13/14/15/16/17/19/20/24/34) and nothing between or outside them; `--ink-dim` → `#c3c9ce` and `--ink-faint` → `#a3aab1`; new `--ink-body #dfe3e6`; the old greys move to `--line-strong` / `--line-bright` and are never glyphs; `#4a4d52` deleted. `#cast-screen`'s scoped 12px patch retired — the fault it patched is fixed at the source.
- **2026-09-12** — `.lang-shot.none i` becomes Archivo sentence case at 11.5px and resets the uppercase and tracking it inherits from `.fgroup` — it is a sentence to a reader, not a label.
- **2026-09-12** — RETIRED: `.cast-modal`, `.cast-kind`, `.cast-gen`, `.read-mark` — the casting modal is replaced by the subject's own screen. Its scoped 11.5px type block went with it; the app-wide `.f-label` / `.hint` drift it patched over did not.
- **2026-09-12** — `.cd-frame` / `.cd-verdict` / `.cd-expand` (a 9:16 slot that asks for a verdict), `.cd-quote` / `.cd-page` (a screenplay line with its page), `.cd-head` / `.cd-name` / `.cd-meta` / `.cd-mark`; `.cd-lab` → `.cd-kick` and `.cd-who` → `.cd-desc`; the cast screens raised to a 12px floor. `castShot()` quotes its URL so the `style` attribute survives — no picture on any cast surface had ever rendered.
- **2026-09-10** — `.cast-ribbon` becomes a 12-column grid (the drag-scroll and `.dragging` are retired); `.cast-open i` carries the count of what the row does not show.
- **2026-09-01** — `.cast-gen` (a stated-cost render option on the casting modal); `.cast-kind` and `.read-mark` raised to the 11.5px floor, and `.cast-modal` scoped to three sizes.
- **2026-08-31** — `.cd-more` becomes the dashed GENERATE ANOTHER slot; `.cd-spend` (a stated render cost) and `.cd-none` (a fact that is not knowable yet saying what would make it so).
- **2026-08-31** — `.lang-cards` / `.lang-card` / `.lang-shot` / `.lang-body` (design languages as image-led cards), `.env-rows` / `.env-row` / `.env-locs` (environments as rows, replacing `.env-grid` / `.env-card`), `.subj-rail` / `.subj-chip`.
- **2026-08-31** — `.cast-row` and its parts (`-thumbs`, `-shot`, `-rule`, `-chip`, `-more`, `-gap`), `.cast-head`, and `body[data-cast="1"]` — the cast screen replacing the stage.
- **2026-08-31** — `.wiz-logline` (the logline's own unnumbered section above the stage) and `.ds-go` (a full-width ghost route in a side rail).
- **2026-08-30** — `.ah-prop` changed from an opaque `--bg` panel to a bottom gradient so the proposed style's picture reads behind it; `.anchor-hero.proposed` hides the card's own `.ah-scrim` so only one scrim ever stands; `.ah-state.prop` (a proposal's badge, in `--hold`).
- **2026-08-30** — `.ah-shot.drawn` (a drawn style plate shown whole rather than cropped) and `.anchor-hero::before` (a top scrim for the role/state labels, the mirror of `.ah-scrim`). `.sp-takeover` changed from opaque `--bg` to 75% with a 2px blur — the stage stays visible behind the lock.
- **2026-07-29** — Initial system. Replaces v1: amber restricted to stage /
  primary action / focus, Courier assigned to machine data, prose capped and
  moved to tooltips, nav rebuilt as the numbered pipeline band, ledger rows given
  a uniform border box. All v1 class names preserved; `app.js` untouched.
