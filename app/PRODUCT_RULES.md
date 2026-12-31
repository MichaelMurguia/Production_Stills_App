# Product rules

The rules this app is built on. They ship with the app, inside `app/`, so
a copy of the app carries its own rules. Each rule names the code that
enforces it; `tests/test_product_rules_ship.py` checks that every name
still exists, so this file cannot describe code that has gone.

Visual rules (amber, Courier, the copy voice) are in
`app/static/DESIGN_SYSTEM.md`, which also ships.

---

## 1. One pipeline, in order

Screenplay → art direction Bible → breakdown sheet → lock → panels →
board. A later stage is gated on the one before it: only a locked sheet
can generate panels, and a board needs every panel approved. The look
and the worlds are approved, once each, before the first breakdown is
made (2026-12-30). A production that already had breakdowns counts as
approved.

Enforced by: `app/design.py::def gate`, `app/generate.py::spec_locked`, `app/assemble.py::This board still needs an approved picture`

## 2. Gates are readable before they are hit

A gate is shown as state, never only as an error after the user acts:
the control is disabled, the unmet condition is stated beside it, and it
links to where the condition is met. The server still refuses (423), so
the page is never the only guard.

Enforced by: `app/main.py::HTTPException(423`, `app/static/production_design.js::function pzStop`

## 3. Nothing is ever upscaled

On a board, a small picture gets a smaller frame: the whole layout shrinks
until every picture is at its own size or less, at each export size. An edit is refused before it is paid for
when the model cannot make the painted part as sharp as the take. One that
comes back smaller anyway is kept, and the take says so.

Enforced by: `app/sheet.py::def sharp`, `app/static/boards.js::const boFits`, `app/generate.py::def _edit_size`

## 4. The user can change everything

The app may generate anything on its own, but nothing it makes is final.
Every picture, word, choice and assignment it produces has a visible way
to be changed, redone or replaced. A generated thing with no way to
change it is a bug.

Enforced by: `app/static/production_design.js::Render another`, `app/static/production_design.js::Edit heritage`, `app/static/production_design.js::function pzTimeWindow`

## 5. The raw screenplay never reaches a model

Models read the extracted text. The uploaded file is kept for the user
to open and nothing else. A screenplay with no extractable text is
refused with the fix, never sent as the original.

Enforced by: `app/autofill.py::The raw upload NEVER reaches a model`, `app/store.py::def screenplay_text_cached`

## 6. Time and Place are stated before anything renders

The director states when and where the story happens before the first
picture. They become the Bible's TIME AND PLACE section, which every
render reads; no code adds a second copy.

Enforced by: `app/world_build.py::def time_place_stated`, `app/bible.py::def time_place_section`

## 7. Every first-pass picture is the real pipeline

Thumbnails and the model test compile through the same panel prompt and
the same guards as a board panel, under the real Bible. Nothing renders
from a guess: a card the Bible does not cover gets its section written
first (rule 16).

**Try the look** tests one cast member or one location, never both: a cast
member alone on a plain backdrop, a location with nobody in it. Each model
chosen makes one picture, so the number on the button is the number paid
for. One picture proves little, because a model draws the same thing
differently each time; **Render another** adds a second beside it when the
user wants to pay for one. A test stays until the user deletes it, and says
when it was made with an earlier look.

Enforced by: `app/generate.py::def lookdev_inputs`, `app/generate.py::def lookdev_render`, `app/look_tests.py::def start`, `app/look_tests.py::def fingerprint`

Tested by: `tests/test_look_tests.py`

## 8. Casting reflects the screenplay and the place

An image engine given no heritage draws white, so saying nothing is not
neutral. Every character carries a heritage: from the screenplay where
it states or implies it (names, family, language, community); otherwise
cast as the story's time and place is really made up, from census
figures and the historical record. Mostly the majority where there is
one, never all one group unless the place truly is, never a quota. Every
path that draws a character casts it first or refuses. The user's choice
wins.

Enforced by: `app/casting.py::def ensure`, `app/casting.py::def cast`, `app/generate.py::subj = casting.ensure(subj)`

## 9. One look per portrait

A character described in more than one costume, moment or condition is
drawn in the first one, whole. Never parts of two on one body.

Enforced by: `app/generate.py::ONE LOOK`

## 10. Tone and Type choose the board rendering style

The second read states the film's type and tone, and the board rendering
style is chosen from them. They feed that anchor and nothing else, and
the user can edit both.

Enforced by: `app/wizard.py::def _stated_profile`, `app/wizard.py::Choose the rendering style from the TYPE and`

## 11. Production Design runs again on request

Run production design, then Re-run production design. A re-run keeps
every change, fills what is missing and redraws what those changes left
out of date, keeping the pictures it replaces (rule 20). Someone taken out
of the cast stays out, two worlds that were merged stay one, a picture put
back with Previous picture is left, and a suggested world waits for the user.

Enforced by: `app/world_build.py::def start(rerun`, `app/language_previews.py::def due(kind: str, outdated`

## 12. Every page and every modal has an address

Each stage, tab, item page and modal has its own URL, and Back closes
the top modal before it leaves the page.

Enforced by: `app/static/app.js::function modalsFollowUrl`, `app/static/production_design.js::function pdRoutePath`

## 13. The style anchors show the story, and nothing else

Each anchor's examples are one moment from this screenplay drawn under
every style in that library. No style anchor is applied underneath them:
they carry only the story half of the Bible (Time and Place, the design
languages, the environment) and the cast's likeness and heritage, from a
plain-realism baseline. World texture and board rendering hold each
style to the baseline frame; cinematography gets no frame to copy,
because the camera is what it changes. The app's template plates are the
fallback, a picture opens full screen, and every library can be drawn
again.

Enforced by: `app/anchor_plates.py::def _story_context`, `app/anchor_plates.py::BASELINE = `, `app/world_build.py::def _step_examples`, `app/static/app.js::return own ? [own, ...shots] : shots;`

## 14. An empty account is said once, and the asking stops

When an engine's account has no credits left, every further call fails
the same way. The app names it in one plain sentence, stops sending
requests, and marks the work unfinished so the cause shows where the
user re-runs it. It never reports a build as done over failed pictures
it could not have drawn.

Enforced by: `app/generate.py::class OutOfCredits`, `app/generate.py::def out_of_credits`, `app/world_build.py::def _credit_gate`, `app/anchor_plates.py::except generate.OutOfCredits as e:`

## 15. References add to the screenplay; the screenplay wins

Any documents can be uploaded beside the screenplay as References. Every
read gets them beneath the screenplay, marked as supporting material:
they fill what the screenplay leaves open, the screenplay is followed
where they disagree, and the disagreement comes back as an open question.
Text the screenplay already holds is never read twice. Uploading spends
nothing; the next read uses them.

Enforced by: `app/story_refs.py::def block`, `app/autofill.py::story_refs.block()`, `app/story_refs.py::def combined`

## 16. Every card has its Bible section, or says why not

Every design language and environment is drawn from its own Bible
section. A run adds the sections the Bible lacks, in the Bible's own
shape, and never changes a line already written. A world still without
one says so on its page and offers to write it; it is never skipped in
silence. A world the read found twice under two names says it looks like
the other and offers Merge, and nothing is paid to
describe one culture twice.

Enforced by: `app/bible.py::def add_sections`, `app/wizard.py::def cover_bible`, `app/wizard.py::def merge_language`, `app/world_build.py::wizard.cover_bible(`, `app/language_previews.py::"covered": bool(b["kind"])`, `app/static/production_design.js::Add to the Art Bible`
Tested by: `tests/test_world_fidelity.py`

## 17. A panel is an example of its main design language only

An approved panel stands as the picture on one design-language card:
its first language's. A panel naming two cultures never shows on both
cards as if they looked the same.

Enforced by: `app/design.py::def _panels_by_language`
Tested by: `tests/test_world_fidelity.py`

## 18. Altered humans are drawn altered

A human whose body the screenplay changes (engineered, mutated,
augmented, superhuman) is cast with a heritage like anyone else, and
also carries what the screenplay changes about the body. Portraits,
panels and the model test draw it. The character page shows it and the
user can change or clear it.

Enforced by: `app/casting.py::ALTERED HUMANS`, `app/casting.py::def altered`, `app/generate.py::ALTERED BODY`, `app/static/production_design.js::Edit altered body`
Tested by: `tests/test_world_fidelity.py`

## 19. People wear their world's condition

The world texture is the condition of the whole world, its people
included. A portrait's clothing, gear, skin and hair take their world's
condition even where the words do not mention it: a decayed world's
people wear decay, a pristine world's are pristine. The Bible states
each design language's condition on people. The World Texture examples
change the people's condition with every surface.

Enforced by: `app/generate.py::"CONDITION"`, `app/wizard.py::**Condition on people:**`, `app/anchor_plates.py::def _likeness_line`, `app/anchor_plates.py::HOLD_PEOPLE`
Tested by: `tests/test_world_fidelity.py`

## 20. A redraw never destroys the picture it replaces

A card's picture replaced by a redraw, by hand or by a re-run, is kept,
and Previous picture puts it back. Swapping back keeps the other, so
nothing is lost either way. The same holds for a take whose picture the user
replaces with their own: an approved one first asks to withdraw the approval.
A style example stays until its new one is drawn.

Enforced by: `app/language_previews.py::def _keep_previous`, `app/language_previews.py::def restore_previous`, `app/static/production_design.js::Previous picture`, `app/generate.py::def replace_picture`, `app/generate.py::def previous_picture`
Tested by: `tests/test_world_fidelity.py`, `tests/test_replace_a_take.py`

## 21. Saved work is never quietly replaced

- A page saves only into the production it is showing. If another one has
  been opened since, the save is refused.
- A breakdown saved from an old copy is refused, never written over the
  newer one.
- An unapproved draft never takes a locked breakdown's place.
- A panel's id is not given to a new panel while takes carry it.
- An approval records the breakdown the picture was rendered from, not a
  later edit of it.
- A new screenplay is read before it replaces the old one.
- One production has one writer at a time, and a file is replaced whole or
  not at all.

Enforced by: `app/main.py::class PinProduction`, `app/store.py::class StaleSheet`, `app/revisions.py::def draft_over_locked`, `app/store.py::def panel_ids_with_takes`, `app/generate.py::"rendered_spec"`, `app/store.py::def set_screenplay`, `app/store.py::def writes`, `app/store.py::def _atomic_write_text`
Tested by: `tests/test_saved_work_is_protected.py`

## 22. Tabs never lock

Every stage opens at any time (user, 2026-12-27: "Never lock tabs. Just
keep them empty."). A stage with nothing in it says so in one label and
links to the stage that fills it. The gates belong to the acts inside a
stage, never to its tab, and the server still refuses early work.

Enforced by: `app/static/app.js::const stageEmpty`
Tested by: `tests/test_tabs_never_lock.py`

## 23. Only a scene can be broken down

A breakdown is made from a scene heading in the script, and from nowhere
else (user's design, 2026-12-28). Older breakdowns of a character or an
object still open.

Enforced by: `app/static/app.js::async function draftScene`, `app/scenes.py::def link`
Tested by: `tests/test_script_page.py`

## 24. A new breakdown makes its own scene image

Once, when it is created. After that only a click makes another. Opening
a breakdown never spends, and editing one only says the image is out of
date.

Enforced by: `app/main.py::A new breakdown makes its own scene image`, `app/scene_images.py::def _stale`
Tested by: `tests/test_scene_images.py`

## 25. A scene image is never a take

It is never approved, counted as a panel, put on a board or attached to a
render, and it changes nothing in the breakdown.

An approved panel can be shown as the scene image. That is a copy: the take
is only read, and withdrawing its approval later leaves the scene image as
it is. The image it replaces stays in the project's files. The card has no button for it (ruled 2026-12-29).

Enforced by: `app/scene_images.py::SCENE_IMAGES_DIR`, `app/scene_images.py::def choose`
Tested by: `tests/test_scene_images.py`

## 26. A panel is offered what its scene names

Add object opens on the library references this breakdown's description or
panels name, and its script when it covers a single scene. A place is listed
only when the breakdown is set there. Two references that share a word, two
trucks, are told apart by the words that differ. Search finds the rest of the
library, and any other name can be typed.

Enforced by: `app/scenes.py::def library_for`
Tested by: `tests/test_scene_library.py`

## 27. A panel has one camera

Cinematography and framing set the angle, view, lens, tilt and shot. Until
someone picks a framing, the app takes the one the panel's own words and shot
size call for. Manual hands the five to the user, and then no
framing is sent. The screen and the prompt read the same answer.

Enforced by: `app/camera_recipes.py::def camera_for`
Tested by: `tests/test_panel_camera.py`

## 28. Your notes reach every new take

Whatever is written under "What should change?" goes with the next take and
every one after it, until it is stopped or deleted. That holds for a take that
was never rejected, for a panel with its own saved prompt, and after a
rejection is undone. A failed render keeps the note.

Answering the suggestions settles the note they came from: what is
checked becomes part of the panel, what is not is left out, and anything the
suggestions did not cover goes on as a shorter note. The original is stopped,
never deleted. Suggestions nobody answers change nothing.

While a take is being made, the page shows the words it was asked for and
whether they are in the prompt that was sent. That is read from the text handed
to the model, never assumed, and the whole prompt is one click away.

Enforced by: `app/generate.py::def save_note`, `app/generate.py::def carried_feedback`, `app/generate.py::def refresh_notes`, `app/generate.py::def keep_sent`, `app/static/panels.js::function newTake`, `app/static/panels.js::function sentHtml`, `app/corrections.py::def apply`

Tested by: `tests/test_panels_page.py`, `tests/test_panels_screen.py`, `tests/test_correction_intake.py`

## 29. An edit changes only what was painted

The model paints a patch, and the app puts only that patch into the
picture. The edited take is kept, and the edit is a new one. "Whole picture"
is the user's own choice to paint all of it, and is kept at the size and
shape the model made. A take cannot be deleted while it is being edited.

Enforced by: `app/static/panels.js::async function openEdit`, `app/generate.py::def repair_region`

Tested by: `tests/test_panels_screen.py`

## 30. A take being made never takes over

While one is made, every other take can be approved, rejected or edited, and
the page does not move the user when it is done: it says so. A try that fails
says why in plain words, keeps the model's own words one click away, and loses
nothing the user wrote or painted. The same request is not offered again when
the model refused its content. After a reload the page still shows what is
being made.

Enforced by: `app/static/panels.js::async function makeTake`, `app/static/panels.js::function pickUp`, `app/generate.py::def being_made`, `app/static/panels.js::function troubleFrom`, `app/generate.py::def _named_failure`

Tested by: `tests/test_panels_screen.py`, `tests/test_panels_page_server.py`

## 31. Prepare and Render are two sides of one panel

Scene Breakdowns and Panels always show the same scene, and going from one to
the other keeps the user on the same panel. The way to Render saves the panel
first, and a save that is refused keeps the user where they are with what they
typed. A draft renders nothing: the bar says to approve it first. Beside a
draft, Panels keeps the last approved scene, and its tab still opens (rule 22).

Enforced by: `app/static/breakdown.js::function drawBar`, `app/static/breakdown.js::function markPanel`, `app/static/breakdown.js::async function toRender`, `app/static/breakdown.js::function roadWord`

Tested by: `tests/test_prepare_and_render.py`

## 32. OpenAI says which of its models a key can use

One connected OpenAI key offers every image model OpenAI lists for it. None is
written into the app as the only one, a new one appears by itself, and one that
OpenAI no longer lists is not offered. The one in use does not move because
something newer exists or because OpenAI retired it: the page says so, and only
the user changes it (rule 46). Asking costs nothing, and no answer changes
nothing.

Enforced by: `app/openai_models.py::def usable`, `app/generate.py::def refresh_openai_models`, `app/generate.py::def all_providers`, `app/generate.py::def preferred_provider`

Tested by: `tests/test_openai_models.py`

## 33. A required object brings its picture

A new take sends the reference of every object the panel requires, also one
added after the last take. The user's own choice in Take settings wins, and
then the page says which required picture is off before the render is paid for.
A word that several references share does not pick one of them.

Enforced by: `app/static/panels.js::function groupOn`, `app/static/panels.js::function groupsNamed`, `app/static/panels.js::const leftOut`

Tested by: `tests/test_panels_screen.py`

## 34. A location never blocks

A place that is not set up still works, by name only, and its prompts are
exactly what they were. Set up means a description, or something it must
include or exclude. A picture alone is not enough. The closest word wins:
the panel, then this breakdown's change, then the location, then its world.

The world gives a panel its design language and environment only when its
breakdown names neither. A breakdown with a look of its own keeps it.

Enforced by: `app/locations.py::prompt_lines`, `app/locations.py::is_set_up`, `app/locations.py::def look`

Tested by: `tests/test_locations.py`, `tests/test_worlds.py`

## 35. Approved work keeps the location it was rendered with

A take records the location, its version and the breakdown's own change. No
edit to a location touches a take that exists.

Enforced by: `app/generate.py::generate_panel`, `app/locations.py::stamp`

Tested by: `tests/test_locations.py`

## 36. Editing a location never changes a breakdown by itself

A breakdown that uses a location keeps the version it had, says Location
changed, and moves on only when the user presses Use the changes. Setting a
location up for the first time is not a change.

Enforced by: `app/locations.py::_hold_users`, `app/locations.py::_as_used`

Tested by: `tests/test_locations.py`

## 37. The app never guesses which place is which

Only identical names are one place. Every other joining is the user's, is
saved, and can be taken back with what was there before. Every scene is
counted once.

Enforced by: `app/locations.py::add_name`, `app/locations.py::remove_name`

Tested by: `tests/test_locations.py`

## 38. A locked breakdown is never written to for a location

Which place it uses, its own changes and the version it renders with live in
`data/location_links.json`, beside the sheets.

Enforced by: `app/locations.py::set_here`

Tested by: `tests/test_locations.py`

## 39. A location's pictures come by themselves, and each can be turned off

A take of a panel in a location that is set up carries its main picture and
up to two more, and Take settings shows them. Turning one off is remembered
for that panel. They are not the user's own choice, so they do not follow a
panel that moves somewhere else, and they never push out a picture the user
chose. When there is no room for all of them, Take settings says how many go.

Enforced by: `app/generate.py::_resolve_generation_inputs`, `app/static/panels.js::function placeGroup`

Tested by: `tests/test_locations_screen.py`

## 40. A world is linked, never merged

A design language and its environments are shown as one world. The read keeps
both lists and prompts get both sections. The match is made once, only when
one language clearly fits, and a new read never changes a saved link.

Enforced by: `app/worlds.py::match`, `app/worlds.py::_load`

Tested by: `tests/test_worlds.py`

## 41. The user picks the key image

One picture stands for each cast member wherever a single one is shown, and
it is sent first to a render. Only the first picture becomes it by itself. An
upload or a render added later never takes its place. A picture that is taken
out is kept and can be put back.

Enforced by: `app/design.py::link_picture`, `app/design.py::take_out`, `app/static/panels.js::The key image stands for the group`

Tested by: `tests/test_design_page.py`

## 42. A new picture of a cast member matches the ones they have

A render from their page is sent their accepted pictures, the key image
first, and is told to draw the same one. Where the pictures and the words
differ, the key image wins. A model that cannot be shown pictures is said to
be one before the render is paid for.

Enforced by: `app/generate.py::_own_pictures`, `app/static/production_design.js::matches_pictures`

Tested by: `tests/test_design_page.py`

---

## 43. A board is always the approved pictures

Every approved breakdown has a board, and nobody makes it. It shows each
panel's newest approved take, read fresh every time. A deleted panel leaves
it and the gap closes; a panel added after the user arranged it waits under
**Not on this board**. Only the arrangement is saved, each change as it is
made, and every change can be undone. Opening a board saves nothing.

Enforced by: `app/assemble.py::def _layout`, `app/sheet.py::def save`, `app/static/boards.js::function boEdit`
Tested by: `tests/test_boards.py`

## 44. An export is a file, not a decision

An export is exactly what the page shows, at the size chosen. It is never
approved and never holds its breakdown: the user can open the breakdown for
changes, and the earlier file stays as it was made until they delete it.

Enforced by: `app/assemble.py::def assemble_board`, `app/store.py::assembled_board`
Tested by: `tests/test_boards.py`, `tests/test_board_layout.py`

## 45. What shots match is one setting for a thing

All the pictures of a person, vehicle, prop, location or part of the look
share one setting for what shots match, and the next picture added takes it.
Until the user changes it, prompts read as they always have. The user also
chooses which pictures of the look go with every take. A picture nobody has
sorted is never used.

Enforced by: `app/reference_page.py::def set_match`, `app/reference_page.py::def send`, `app/store.py::def auto_style_references`, `app/generate.py::def _reference_role_lines`
Tested by: `tests/test_reference_page.py`

## 46. The two models in use are the user's choice

One model is used for text and one for images, chosen in Settings, Models. The
app never swaps one for another by itself: not when a new account is connected,
a key is refused, an account is disconnected or a model is retired. It stops,
says why, and offers the choice. Connecting an account fills only a job that
has no model. A key is checked before it is saved, and one that does not work
is never saved. No full key is ever sent back to the page or written to a log.

Enforced by: `app/model_choice.py::def now`, `app/model_choice.py::def connect`, `app/model_choice.py::def fill`, `app/generate.py::def need_image_engine`, `app/connectors.py::def save_key`, `app/main.py::def api_models_connect`
Tested by: `tests/test_models_page.py`

## 47. A production can be put back

- A backup counts as made only when all of it has been sent. It never holds
  keys, and making one never needs memory the size of the production.
- Opening a backup adds a production. Replacing one keeps what was there, so
  it can be put back with every file as it was, until the user deletes the
  kept copy or replaces it again. Putting it back says first that later
  changes go. Neither starts while takes are being made.
- A copy or a backup that does not fit is refused before a byte is written,
  and one that stops part way leaves nothing behind.
- Clearing storage deletes only rejected takes that nothing uses, and the
  notes given with them still go into later prompts.
- Two productions never have the same name. One that cannot be read never
  hides the others.
- Looking at the productions never changes which one is open.
- A production with no picture shows its name. Never the screenplay's own
  title page, which can hold a home address.

Enforced by: `app/backup.py::def sent`, `app/backup.py::def put_back`, `app/backup.py::def _require_space`, `app/backup.py::def sweep`, `app/storage.py::def rejected`, `app/productions.py::def taken`, `app/productions.py::def shelf`, `app/static/productions.js::function prPicture`
Tested by: `tests/test_productions_page.py`

## 48. A pop-up says what will change

- A question's title is the question, and its two buttons answer it. It starts
  on the one that changes nothing. "This can't be undone" is said only when it
  can't. Questions have no address; every other window does.
- Closing a window that holds something typed asks first.
- A problem stays until the user closes it, and says what didn't happen, why,
  and what fixes it.
- When the same thing was changed in two places, both versions are shown and
  the user picks. Neither is dropped quietly.
- When the app stops answering, one bar says so on every screen. What was
  typed stays, and an unsaved change is sent once when the app is back.
- A color review saves nothing until its button is pressed, and one Undo puts
  all of it back.

Enforced by: `app/static/popups.js::function askConfirm`, `app/static/popups.js::function problem`, `app/static/popups.js::async function askWhich`, `app/static/popups.js::function offlineShow`, `app/wizard.py::def settle_swatches`
Tested by: `tests/test_popups.py`

## The dev key-guard

A development server started with `SCREENBOARD_NO_KEYS=1` hides every
stored credential, and every credential in the environment, for that
process only. The settings file is never touched. A dev loop that can
spend money on a mis-click is not a dev loop. `/api/state` reports
`keys_suppressed`, and the app says so wherever it matters, so a hidden
key never reads as a missing one.

Enforced by: `app/generate.py::def _no_keys`, `app/generate.py::def env_key`, `app/generate.py::"keys_suppressed"`

Every surface the guard changes:

| Surface | Reads | Shows when suppressed |
|---|---|---|
| Band chip tooltip | `keys_suppressed` | "Your key is saved, but this dev session is hiding it" |
| Production Design | `keys_suppressed` | "Keys are off on this server", in What's left and beside each button that would spend |
| Band stage chip | `any_credential` | "No model connected" |
| Settings, the two models | the account's state, `off` | "Key saved, but off in this session", and how to start with keys |
| Settings, an account | the account's state, `off` | "Off in this session", never Connect |
| Scene card on a breakdown | `image_engine()` | "No model connected" |
| Screenplay page | `any_credential` | the file button is off, with "Keys are off on this server" |
| `POST /api/screenplay` | `any_credential` | 423 |

**Open, decided in part (2026-09-01):** no tab locks now (rule 22), and stage 01 opened first, because
uploading spends nothing and the read spends. The last two rows still
refuse the upload, so the stage opens but cannot take a draft. Finishing
it means letting a draft land unread, which has not been decided.

## 49. Nothing is red, or waiting, without saying so

- A stage is lit only while its page is open. A red one says why in words.
- A line a new draft lost stays listed until the user settles it, by changing
  the breakdown or by keeping the line as it is. Opening the list settles
  nothing. Keeping a line never touches the breakdown, and can be undone.
- One count, one place: Settings, Workflow says what the stage bar says, and a
  panel with two approved takes is one approved panel.
- Choosing pictures for the cast goes to the next one still waiting, and ends
  where it started.
- A closed production is read again only when its files, or the models it can
  use, change.
- Production Design is never built from a read of an earlier draft. The new
  draft is read first, and the page says so before the button is pressed.
- Every FAQ answer is a promise. When the behavior changes, the answer changes
  in the same commit.

Enforced by: `app/store.py::def read_is_older`, `app/world_build.py::class ReadFirst`, `app/insights.py::def keep_lines`, `app/insights.py::def gone_quotes`, `app/productions.py::def _remembered`, `app/static/app.js::function stageSubs`, `app/static/production_design.js::function pzWalkOn`, `app/static/help.js::function hlStatus`
Tested by: `tests/test_help.py`, `tests/test_read_first.py`
