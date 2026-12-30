# Screenboard Studio — User Guide

*Working draft toward the full manual. Written 2026-07-29 (plan v3 UI);
core mechanics remain accurate, but the app has since gained productions
(multi-project), locked-stage gates, persistent UI state, structural
boards, cloud studios, provider connectors (one OpenRouter/fal
connection unlocks a model catalog; first run is a setup form), a
narrative role that runs on OpenAI, Gemini, Anthropic or OpenRouter,
and, since 2026-12-30, boards that are always current (§8–§9). See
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
| **Reference** | A picture your shots match. It shows one person, vehicle, prop, location or part of the look, and that decides which shots it goes with. |
| **Look pictures** | Pictures of the cinematography, board style and world texture. They go with every render, two of each at most. |
| **Breakdown** (specification) | The brief you'd give a concept artist, written down and enforceable: subject, board type, slugline setting, scene paragraph, render intent, panels, forbidden elements, and the evidence ledger. Breakdowns are DRAFT until **approved & locked**. (Renamed from "breakdown sheet" 2026-08-10.) |
| **Evidence ledger** | One row per visible object, saying why it may exist: the evidence class (screenplay-explicit → user-directed → weak inference), the cited quote or source, and a state — PASS renders, HOLD blocks the lock, REMOVE marks for removal. |
| **Spec hash** | Locking a breakdown mints a content hash. Every candidate records the hash it was generated against — the audit trail of *exactly what brief* produced *exactly what image*. |
| **Take** | A picture made for a panel. It is **To review** until you approve or reject it. Rejected takes are kept, dimmed, until you delete them. Your notes go with every new take. |
| **Board** | One picture sheet for a scene, made from its approved panels. It is always current, and exports as a PNG or PDF. |
| **Lessons** | Standing rules for the whole production, in the Art Bible. They go into every prompt. Rejection reasons feed panel-scoped feedback automatically. |
| **Prohibited inventions** | The never-render list, seeded from rejection history, enforced on every board. Change it in Production Design, Art Bible. |

## 3. Reading the screen

**Header** — the production's name, which opens your other productions; two **lights**, one for the text model and
one for the image model (green: it can run; amber: the connection dropped;
red: its key was refused or the model is gone; hollow: none, or keys are off),
and the tools: **Reference** and **Settings**.

**Every page is a shareable address** (2026-08-12). The URL always names
what you're looking at, and pasting one lands anyone (after sign-in)
exactly there: `/screenplay`, `/production-design`,
`/breakdowns/SPEC-0001`, `/panels/SPEC-0001` (add `/P03` to land on one
panel), `/boards/SPEC-0001`, `/boards/SPEC-0001/BOARD-0002` (an export), plus
`/references`, `/productions`, `/settings`. Back/forward walk your steps.

**The band** — five stages, each cell showing a live status subline
("2 locked · 1 draft", "11 approved of 26"). The top border tells you where
things stand: **green** complete, **amber** the current stage (the one you're
viewing, otherwise the work frontier), **red** carrying a blocker, grey not
reached. The `HERE` chip marks the stage you're standing in. Every stage opens
at any time; one with nothing in it yet is simply empty.

## 4. Stage 01 — Screenplay

**The first time**, choose your script or drop it on the page, then say when
and where the film is set. **Read the screenplay** starts the read. It is
charged to the account you connected, and the page says so first. A file with no scenes in
it is refused, and your current script stays.

**While it reads**, you see your own script go by. You can leave the page,
reload it or close it. The read carries on, and the page finds it again. If it
fails, the page says why: the key was refused, the account is out of credit, the
service is busy, or something else.

**After that**, the page is your script, with every scene beside it. Choose a
scene to go to it. **Create breakdown** or **Open breakdown** is on each one, and
a character who has no picture yet has a link to add one.

**Replace** puts in a new draft. Nothing is read again until you ask, and
nothing you approved is changed. If a breakdown quotes a line the new draft no
longer has, the page says how many, and **Review** shows each one. Nothing is
corrected for you.

**Other documents** adds notes, a world book or character sheets. They are used
the next time the script is read.

Accepted formats: PDF, FDX, Fountain, TXT, HTML. A PDF that is only pictures of
pages has no text to list scenes from.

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
all as text**. **Prohibited inventions** is there too: what no picture may show.

**Before your first breakdown**, approve the look and then the worlds. Each has
its own button, and you are asked once. You can still change either one later.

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
**Create Breakdown** if the scene has none, **Open** if it does. Creating waits
until you have approved the look and the worlds in Production Design. When one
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
languages on the right. **Refine from notes** gives you
suggested changes that fit the scene; nothing changes until you accept one.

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
it. After a new note, you may be offered to make it part of the panel. Uncheck what
you do not want and choose **Add to panel**. What is checked stays with the panel,
and what is not is left out of new takes. Anything the list did not cover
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
there. **Only the painted part changes.** A patch is painted, and the
app puts just that patch into your picture, so everything else stays exactly as
it was. **Whole picture** paints all of it, for a change to the light or mood.
The result is a new take, and the one you edited is kept.

OpenAI's image models and Gemini can edit. If one keeps missing a detail, choose the other
in Take settings and try again.

## 8. Stage 05 — Boards

A board is one picture sheet for a scene, made from its approved panels.
Every approved breakdown gets one by itself, and it always shows the newest
approved pictures.

**All boards** shows every board and its state: **Ready to export**,
**Exported**, **Changed since the last export**, or how many pictures are
still to go. Click one to open it.

**Pictures to go** lists what is missing, beside the board. **Render it**,
**Review it** and **Choose one** take you to that panel. When a description
changed after you approved its picture, you can render it again or **Keep
it**. **Leave it off this board** goes on without it.

**Not on this board** lists panels you took off, and panels added after you
arranged it. **Add** puts one back.

## 9. Arranging and exporting a board

Every change is saved as you make it. **Undo** and **Redo** go through all of
them, and so do `Ctrl+Z` and `Ctrl+Shift+Z`.

- **Move** — drag a picture. A dashed frame shows where it will land. `Esc`
  cancels.
- **Resize** — drag the bar between two pictures.
- **Choose a picture** for **Larger**, **Smaller**, the four **Move** arrows,
  **Crop**, **See the whole picture**, **Open in Panels** and **Take off this
  board**. On a phone, tap it. On a keyboard, `Tab` to it and press `Enter`.
- **Crop** — drag the picture inside the frame, zoom, or straighten it. The
  approved picture itself is never changed.
- **Arrange for me** — lays the pictures out in panel order with the least
  cropping.
- **Style** — **Dark**, **Paper** or **Technical**. Paper and Technical can
  also show colour swatches and material samples, and Technical a panel list.
  They add room to the page, so the pictures keep their size.
- **Spacing** — the space between pictures.

**Nothing is ever enlarged.** When a picture is small, its frame is smaller.
To give it more room, render that panel again at 4K, or choose **More** →
**Make a full-size version** on Panels, and approve the new take.

**Export** makes a PNG or a PDF, at 4K screen, 4K cinema or print size, and
downloads it. Earlier exports are listed beside the board, where you can open,
download or delete them. An export doesn't stop you changing the breakdown.

## 10. Reference

Every picture your shots match is here, grouped by what it shows: your
**Look**, **People**, **Vehicles and props** and **Locations**. Pictures of the
look are sent with every picture. The rest are sent when that person, thing or
location is in the shot.

- **Add pictures** takes as many as you like. Say what each one shows, or
  choose **I'll sort it later**. One you haven't sorted is never used.
- **Open a thing** to see all its pictures and what shots match them for, such
  as its shape and color. **Change** sets that for every picture of it.
- **Open a picture** to make it the main one, move it to something else, cut out
  a part, or remove it.
- **Needs a decision** holds pictures you haven't agreed to, copies, and ones
  that aren't sorted.
- **Removed** pictures are never used. Put one back, or delete it for good.

Two pictures of each part of the look are sent. **Send this one** chooses which.

## 11. Settings

**Productions**

- The one you have open is at the top, with what it needs next and a button
  that goes there. The others are below: press a picture to open one. You can
  also switch from the name at the top of every screen.
- **New production** asks for a name and opens it. The one you had open stays
  as it is.
- **Back up** downloads a .zip of everything in a production except your keys.
  It counts as backed up once the whole file has arrived.
- **Open a backup** adds it as a new production, or replaces one you have.
  When you replace one, what was there is kept, and **Put it back** brings it
  back as it was. Anything you changed in it since then goes, so it asks first.
- **More** has Rename, Choose a cover, Make a copy and Delete. You can't
  delete the one you have open. Deleting asks you to type the name.
- **Storage** shows what takes up room, across all your productions. You can
  delete every rejected take at once. A take that something else was made from
  stays, and your notes are kept.

**The other tabs**

- **Models** shows the two in use: a **text model** reads the screenplay and
  writes breakdowns and descriptions, an **image model** makes every new take.
  **Change** picks another. The app never changes either one by itself. If a
  key is refused or an account goes away, it stops, says why and offers what
  else you could use.
- **Accounts** connects OpenRouter, OpenAI, Google, Anthropic, fal.ai or a
  server of your own. Each company charges you for what you use. A key is
  checked before it is saved, which is free, and one that doesn't work is not
  saved. **Manage** checks it again, takes a new key, opens your charges or
  disconnects it. A key can work even when the account has no credit.
- **Your image models** are the ones you can pick for a take. One OpenAI key
  gives you every image model OpenAI offers your account, and a new one
  appears by itself. **Find more** adds models from OpenRouter and fal.ai; a
  sample shows what one looks like and costs one picture.
- To use another model for some takes, choose it in **Take settings** on
  Panels. Changing the image model here applies to new takes again.
- **Tutorials** *(owner installs only)* — the tutorial CMS. See §11a.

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
arrange and export the board (05).

**Fight a wrong detail** (e.g. the GT40) — Reject, and write a *specific* note
(every new take follows it) → attach tighter geometry references →
regenerate; if the frame is right but the detail is wrong, **Edit this take**
and try the other model when one keeps failing → the winning take gets
approved and its crop harvested as a reference so the fight never repeats.

**New screenplay draft** — Upload on 01; read the toast; review any broken
citations; decide per row whether the breakdown still holds.

**Same brief, different painters** — Lock once, generate the same panel with
each engine, compare in the filmstrip; every take records its model.

**A presentable board** — Approve panels (04) → open the scene on Boards
(05) → move, crop and resize until the page reads right → **Export** a PNG
for screens or a PDF for the meeting.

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
generation. Arranging and exporting a board costs nothing.

**2K or 4K?** Iterate at 2K; regenerate final picks at 4K. Hero slots suit
4:3/3:2; strips suit 16:9/21:9. A small picture gets a smaller
frame on the board.

**Can I rearrange a board without touching the locked breakdown?** Yes —
everything you do on Boards is saved with the board. The breakdown is
never touched.

**Why is Export disabled?** A picture is still to go, or the breakdown is
open for changes. The board says which.

**Where does my rejection reason go?** Onto the take's record, into the
rejection history, and into the panel's future prompts as rejection
feedback. Write it like a note to a concept artist.

**Does anything leave my machine?** Only generation/analysis calls to the
provider whose key you saved. Everything else is local files you can read.
