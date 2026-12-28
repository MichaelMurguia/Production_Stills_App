# App design system

Updated 2026-12-27. Where this section and the reference below differ, this
section wins. Earlier rulings are kept in `docs/DESIGN_SYSTEM_HISTORY.md`,
for reference; the copy voice Michael set there (Copy → Voice) still applies.

## The rules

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

## Still firm

These protect Michael's work, money and accounts. They do not loosen.

- Nothing is pushed or deployed until Michael says push.
- `app/PRODUCT_RULES.md` stays in force. In particular: saved work is never quietly replaced, a redraw keeps the picture it replaces, blocked actions say why before they are pressed, and every pop-up has an address.
- An approved take freezes its panel. The server refuses the change, not only the screen.
- Keys and settings files are never opened, printed or copied. `SCREENBOARD_NO_KEYS` stays on in development, so tests cost nothing.
- Nothing from `data/` or `project_state/` goes into a release.
- Both test suites pass on every commit, and a fixed bug gets a test.

**The user can change everything.** Whatever the app generates carries a visible
way to change, redo or replace it: `app/PRODUCT_RULES.md`, rule 4.

New screens carry the `sb` class, which holds the new tokens. Screens not yet
rebuilt keep the old ones in `styles.css` → `:root`.

---

# Reference

Screenboard Studio turns a screenplay into approved concept art and finished boards. The people who use it are directors, production designers and art directors. They think in scenes, characters and pictures, so the app shows those and keeps its own workings out of sight.

## Five rules

1. **The picture leads.** It is the largest thing on any screen that has one. Facts, controls and words follow it.
2. **Amber points.** `accent` marks where you are, the one main action, and focus. If two things on screen are amber fills, one is wrong.
3. **Four states.** Draft, To review, Approved, Rejected. Generating and Failed pass through. No other state words.
4. **Typewriter is the script talking.** `t-script` sets words from the screenplay. Everything the app says is Archivo, numbers and codes included.
5. **Nothing smaller than 10px.** No letter, capital or lowercase, is drawn under 10px tall. If something does not fit, show less.

## Color

True greys, with no blue in them. A tinted surround shifts how a picture's color reads, and this app is for judging pictures.

- Page on `ground`. Cards and empty areas on `surface`. Dialogs, menus and notices on `raised`. The selected row on `active`. Inputs on `field`.
- Any picture being judged sits on `stage`, the darkest value.
- Text is `ink` first, `ink-2` for secondary, `ink-3` for labels and counts. There is no fourth grey.
- `line` separates. `line-control` is the edge of anything you can press or type in.
- `approved`, `to-review` and `rejected` belong to their marks. Each always comes with its shape and its word, so they read without color.
- Text on `accent` is `on-accent`, never white.
- **Selected** is an `ink` outline, 3px, with a 3px gap. Never a color, so a selected picture still shows its state.

One theme, dark. Pictures are judged on it, so there is no light one.

## Type

| Style | Size | Face | For |
|---|---|---|---|
| `t-film` | 72 | Archivo Wide | The film's name, on its home page |
| `t-display` | 44 | Archivo Wide | The page's subject |
| `t-heading` | 29 | Archivo Wide | Sections, dialog titles |
| `t-title` | 23 | Archivo | Names on cards |
| `t-body` | 19 | Archivo | Everything read |
| `t-strong` | 19 | Archivo | Buttons, labels, row names |
| `t-label` | 15 | Archivo capitals | State marks, key hints |
| `t-script` | 22 | Courier Prime | The screenplay's own words |

- 19px is the smallest sentence-case size and 15px the smallest for capitals. Both draw 10px letters. These two numbers are the floor.
- One `t-display` or `t-film` on a page.
- `t-label` is for four words at most. A sentence in capitals is a mistake.
- Numbers are tabular everywhere, so counts line up.
- Reading text stops at `measure`, however wide the screen is.
- On a phone, `t-film` becomes 44 and `t-display` 29. The rest keep their size.
- The stylesheet holds no other font sizes. Markup carries a `t-` class, and the sizes live in one table.
- All fonts ship with the app. Nothing loads from another site.

## Space and shape

- Steps: 4, 8, 12, 16, 24, 32, 48, 64. Nothing between.
- Related things sit `space-2` to `space-4` apart. Sections sit `space-12` apart. Space separates sections; boxes do not.
- Everything is square. `radius` is 0. The two exceptions are the generating ring and the working ring.
- Shadows only under things that float: `shadow-lift`.
- Controls are `control` tall, 44px. Decisions, and main actions on a phone, are `control-large`, 56px.

**Widths**

| Screen | Page edge | Side column |
|---|---|---|
| 1360 | `space-8` | `rail`, 360 |
| 1440 | `space-8` | `rail`, 360 |
| 1920 | `space-16` | `rail`, 360. The picture takes the rest |
| Phone, under 640 | `space-4` | None. Review and approve only |

One side column at most. Two side columns squeeze the picture and the names.

## Pictures

- Real output only, at its true shape: `ratio-scope`, `ratio-wide`, `ratio-portrait`.
- Portraits crop from the bottom.
- Never larger than they were generated. One too small for its place is generated again, larger.
- Pressing one opens it larger.
- Nothing sits on a picture except its state mark, on solid `stage`.

## States and motion

| State | How it looks |
|---|---|
| Under the pointer | `raised` ground, edge to `ink`. The main button goes `accent-hover` |
| Pressed | `active` ground |
| Focus | 3px solid `accent`, 3px gap. On every control, 5.9:1 or better on every surface |
| Selected | 3px `ink` outline, or `active` ground in a list |
| Blocked | Dashed edge, `ink-3` label, reason and link beneath |
| Working | The label becomes the act: "Saving". Size does not change |

- `quick` for hover and press. `settle` for things arriving: a fade and an 8px rise. Things leaving just go.
- Pictures fade in over `settle`. They never slide or zoom by themselves.
- With Reduce Motion on, everything is simply there.

## Words

Labels only on the page. "Scene" is the screenplay's word: "34 scenes", scene headings. The panels planned from one are a Breakdown. Explanations live behind **Help**. Prompts, codes, sizes, dates and model names live in **Details**.

| Say | Not |
|---|---|
| Breakdown | Spec, sheet |
| Panel | Shot card, slot |
| Take | Candidate, render |
| Board | Sheet, assembly |
| Reference | Plate, anchor, asset |
| To review | Hold, candidate |
| Look | Style anchor, rendering style |
| Render, for a panel. Generate, for everything else | Paint |
| Approved | Locked, signed off, settled, frozen, confirmed |

- Names lead, written the way a person writes them: "Pump station, flooded". Codes go in Details.
- Buttons start with a verb and name the thing: "Render 12 panels".
- After an act, a few words: "Bible saved".
- When something fails, say what stopped and what to press: "The image service did not answer." Try again.
- What comes next is written as a job: "Render panel 2 larger". Not "Panel P02 rendered 3136×1344px into a 3479×795px slot".
- Examples come from no particular film: "200 years into the future", "Rural Ohio", "A Mars colony".
- Sentence case. No exclamation marks, no "I", no emoji, no dashes joining two thoughts.

## Icons

- 24px grid, 2px line, square ends, no fill. They take the color of the text beside them.
- An icon sits beside its word. Alone only for close, back, and `?`, each with a spoken label.
- State shapes are filled and belong to **StateMark**. Do not use them as icons.
- AI services wear their own real marks, in Settings only.

## The mark

- `icon.svg` at 48px and up. `icon-small.svg` at 16 and 32px.
- Never recolored, rounded, tilted or set on a photograph.
- Beside it, the name is set in `t-title`. There is no drawn wordmark.

## Keyboard

- Everything that can be pressed can be reached with Tab and pressed with Enter.
- Focus is always visible.
- Dialogs keep focus inside and give it back when they close. Enter presses the focused button, never another one.
- Escape closes the top thing only.
- In review: A approve, R redo, X reject, C compare, arrows move, Space larger.
