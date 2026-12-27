# Design brief: Screenboard Studio

For the design agent. Written 2026-12-27.

Your job is a new design system for this app and the redesign of its main screens. You design. A
separate agent writes all the code. The owner approves your work before anything is built.

Start with one thing: a proposal for how the app is organised (Delivery, step 1). Stop there for the
owner's answer. Everything else depends on it.

## The product

A director uploads a screenplay. The app reads it, builds the film's world (look, places, cast), breaks
scenes into panels, paints each panel with an AI image model, and assembles approved panels into 4K
presentation boards.

The user is a director, production designer or art director. They think in scenes, characters and
pictures. They do not think in files, prompts or models.

**The promise:** once the director approves something, no AI model can quietly change it. Evidence,
locks and approvals exist to keep that promise.

## The problem

The app shows its rulebook instead of the film. The machinery that protects the work is on screen all
the time, at the same volume as the work.

| What we see | Evidence | Picture |
|---|---|---|
| Screens are too long and too busy | The editor for one 9-panel breakdown is 11,997px tall with 506 controls. Reference is 12,485px with 235 | 08, 14 |
| One job is split over two stages | A panel's content is edited in Breakdowns; its picture is made and judged in Panels | 08, 09 |
| Codes lead where names should | `CANYON_GRM_GT40_GETAWAY`, `CAND-0105`, `BOARD_RENDERING_STYLE` | 07, 09 |
| One thing has many names | breakdown, spec, sheet. Take, candidate, render. Reference, plate, anchor. About 42 status words | all |
| Next steps read like logs | "Panel P02 rendered 3136×1344px into a 3479×795px slot" | 01 |
| The same button repeats | 94 "Create breakdown" on Screenplay; 96 "Add reference" on Reference | 02, 14 |
| Text collides and is cut off | Panels at 1440px wide: panel names in a narrow column, anchors running past the edge | 09 |
| Three controls set one layout | Slot map, Arrange, and percentages inside the breakdown | 08, 12, 13 |
| Rejected work looks finished | "Completed boards" lists rejected boards | 11 |
| Keyboard users are shut out | Windows do not hold or return focus. Location rows, completed boards and the main picture cannot be reached. About 70 of 128 inputs have no label | – |

**What works, and should set the tone:** the dark, square, picture-led look; the Production Design
overview (03); the cast grid (05); and "Visualizing world", the calm screen shown while the app works,
which the owner called "a great screen".

Pictures are in `design_handoff/brief-2026-12-27/`, at 1440px wide. Files ending `-full` show the whole
page, scaled down, and the longest two stop at 7,000px. They were taken before today's fixes: Create
revision, seen in some of them, is gone.

## What the owner has already decided

These hold. If a design needs one changed, ask; do not design around it.

- **Pictures lead.** Thumbnails open larger. Portraits keep the head in frame.
- **Labels only on the page.** No instructions or explanations. Those go in windows, tooltips or `?`.
- **Plain words.** No internal vocabulary, and nothing written for one particular film.
- **No clutter about origins.** No file names, timestamps, model names or hashes on the page. The model
  picker is hidden.
- **The app does the work,** then the director changes what they want. Everything it makes has a visible
  way to change it.
- **While it works, one calm screen,** showing one step at a time.
- **Tabs never lock.** Every place opens at any time. One with nothing in it is simply empty.
- **Buttons appear when they can act.** A blocked control says why before it is pressed: a short label
  and a link that fixes it.
- **No errors during first use.** A gap in a later stage is future work.
- **Long material is split into sections,** never one long scroll.
- **The director approves.** Approved work never drifts. Spending is agreed to first.
- **Pictures are never upscaled.** One too small for its place is painted again, larger.

Sources: `docs/UI_DIRECTION_2026-10.md`, `app/PRODUCT_RULES.md`, and "Voice" in
`app/static/DESIGN_SYSTEM.md`, which is built from the owner's own edits to our copy.

## What is open to you

**Organisation, navigation, layout, components, type, colour, spacing, motion and the words for things.**
The current design system is a starting point, not a limit. Say what you keep, what you change and why.

Its two main ideas are worth testing before you drop them: amber marks only the current stage, the one
main action and focus; and typewriter type marks machine data. In practice the second has spread to
whole sentences.

### An idea to accept, change or reject

The audit suggests this. **The owner has not approved it.**

- **Four places instead of eight:** Script, World, Scenes, Boards. Status becomes the production's home
  page. Reference moves into World, beside the character, place or style each picture belongs to.
- **Scenes joins Breakdowns and Panels.** A scene opens as a strip of its panels. Choose one to see its
  picture, what must be in it, three controls (what, camera, references), and Generate, Approve or Redo.
  Evidence, prompt and history sit in a Details drawer.
- **One set of words:** Scene, Panel, Take, Board, Reference, Look. Four states: Draft, Needs you,
  Approved, Rejected.

Whatever you propose, a scene's content is still approved before any of its panels can be painted.

## Questions we need you to answer

1. How is the app organised, and what does a returning user see first?
2. What does a panel's page show by default, and what waits behind Details?
3. How does someone review 20 panels quickly, and compare takes of one panel?
4. How do approved, frozen and waiting look different at a glance, without 42 words for them?
5. What is the one way to lay out a board?
6. How is the cost of a large run shown before the click? One click on a new film starts roughly 55 to
   105 images. The only notice today is "Can take up to an hour". The owner has ruled out cost lines on
   the page, so this probably belongs in the confirmation.
7. What happens when someone leaves a page with unsaved edits? Today the edits are lost without warning.
8. How small may text be? Two owner rulings conflict: no letter smaller than 10px (2026-09-12), and
   everything 20% smaller (2026-09-13), which takes the smallest to 7px. Recommend one for the owner.

## Situations every screen must cover

- Empty, working, ready, needs a decision, failed, and blocked with a reason.
- Long names, one item, and 100 or more: The Beltminers has 252 scenes and 105 locations.
- A picture still being painted while the user carries on elsewhere.
- Refused saves, new today: this breakdown changed somewhere else, or another production is now open in
  a second tab. These are brief messages at the bottom of the screen for now.
- Widths of 1360, 1440 and 1920px. Phones have not been considered; say if you think they should be.
- Full keyboard use, visible focus, labelled inputs and measured text contrast.

## What the build allows

- Plain HTML, CSS and JavaScript. No framework, no build step, nothing loaded from another site.
- Fonts must be free to ship with the app. Today: Archivo, and Courier New from the user's computer.
- Colours, sizes and spacing must be named values, so one change applies everywhere.
- Existing features and saved data stay. If a design removes a feature, list it as a question.
- The public store has its own design system and is not part of this.

## Delivery

Work in this order. The owner approves each step before the next.

1. **Organisation.** The map of places, the path from script to finished board, the word list, and where
   every current screen goes. Include rough layouts of the home page and the panel page. *Start here.*
2. **Foundations.** Type, colour, spacing, states, motion and writing rules, each with exact values.
3. **Components.** Each with all its states, its keyboard behaviour, and when not to use it.
4. **Screens.** The panel page first, then home, World, Script, Boards, and first use.

Put files in the root of the project folder:

- `DESIGN_SYSTEM_V2.md` for steps 2 and 3. It will replace `app/static/DESIGN_SYSTEM.md`, now over 3,400
  lines. Aim for something a person can read in one sitting.
- One `*_PLAN.md` for step 1, and one for each screen: what changes, in what order, what is removed, and
  how to tell it is right.
- An HTML mock for each screen, using your named values and realistic content from more than one film.

Before writing a plan, check `docs/RETIRED_PLANS.md` so an old plan is not repeated.

**About the waiting list.** The current design system has a table, "Uncanonized patterns", of 121
features waiting for a design review. Do not rule on them one by one. Your step 1 will remove many. For
the rest, say keep, change or drop in the plan for the screen they belong to.

## Where to look

| For | Read |
|---|---|
| Every problem found, with locations | `docs/AUDIT_2026-12-27.md`, sections 5 and 7. Section 2 is fixed, except unsaved edits (question 7) |
| Why the product works this way | `docs/INTENT.md` |
| What a new user meets | `docs/FIRST_RUN.md` |
| What each screen does today | `docs/USER_GUIDE.md` |
| The current system | `app/static/DESIGN_SYSTEM.md` |

If a question is about design, decide it and say why. If it changes what the product does, ask the owner.
