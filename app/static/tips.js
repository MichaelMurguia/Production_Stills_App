/* Tooltips (2026-12-29). One place for what every button says when it is
   pointed at, or reached with the keyboard. A tip adds what the label cannot;
   it never holds the only copy of something, because a touch screen has no
   pointer. An element's own `data-tip` or `title` wins over this list. */

const TIPS = [
  /* the bar over Prepare and Render panels */
  ["[data-bar=approve]", "Locks the breakdown so its panels can be rendered"],
  ["[data-bar=add]", "Adds an empty panel to this scene"],

  /* Production Design */
  [".pz [data-a=make]", "Renders each missing picture, one at a time. Uses your image model."],
  [".pz [data-a=stop]", "Finishes the picture being made, then stops"],
  [".pz [data-a=rerun]", "Makes what is missing and what your changes left out of date. Charged to the account you connected."],
  [".pz [data-a=reread]", "Reads the script again for new worlds, cast and questions. Uses your text model."],
  [".pz [data-a=suggest]", "Picks looks that fit the script. Uses your text model."],
  [".pz [data-a=pick]", "See every choice and pick another"],
  [".pz [data-a=try]", "Renders one picture with each model you chose. Uses your image models."],
  [".pz [data-a=tl-more]", "Renders one more with this model, to see how much it varies"],
  [".pz [data-a=tl-retry]", "Renders only this picture again"],
  [".pz [data-a=tl-default]", "New pictures are made with this model"],
  [".pz [data-a=tl-again]", "Fills in the box above. It renders nothing."],
  [".pz [data-a=tl-ask], .pz [data-a=tl-ask-row]", "Deletes this test and its pictures. You are asked first."],
  [".pz [data-a=draw]", "This will render a concept image of this world"],
  [".pz [data-a=main-world]", "Shows this picture wherever the world has only one"],
  [".pz [data-a=cover]", "Writes this world into the Art Bible, so prompts can use it"],
  [".pz [data-a=derive]", "Fills this in with words the script uses for it"],
  [".pz [data-a=scan]", "Suggests a palette from the script. Uses your text model."],
  [".pz [data-a=deep]", "Searches more of the script for colors. Uses your text model."],
  [".pz [data-a=cast]", "Adds them to the cast, so they can have pictures"],
  [".pz [data-a=uncast]", "Their pictures stay in Reference"],
  [".pz [data-a=render3]", "This will render three concept images to choose from"],
  [".pz [data-a=render1]", () => `This will render a concept image of this ${{ VEHICLE: "vehicle", PROP: "prop" }[pzCast(pz.id)?.kind] || "character"}${pzCast(pz.id)?.pictures.length && pz.d.matches_pictures ? ", matched to the pictures here" : ""}.`],
  [".pz [data-a=renders]", "Use a panel you have rendered, or put back a picture you removed"],
  [".pz [data-a=upload], .pz [data-a=l-upload]", "Upload pictures"],
  [".pz [data-a=key-pic]", "The key image is shown wherever there is only one, and is sent first to a render"],
  [".pz [data-a=keep-pic]", "Adds it to the pictures sent to a render"],
  [".pz [data-a=drop-pic]", "Remove. You can put it back later."],
  [".pz [data-a=see-pic]", "Show it larger"],
  [".pz [data-a=reject]", "Removes these pictures. You can put them back later."],
  [".pz [data-a=heritage]", "Said in every picture of this person"],
  [".pz [data-i=p-world]", "Whose design language they are drawn in"],
  [".pz [data-a=l-render]", "This will render a concept image of this location"],
  [".pz [data-a=l-draft]", "Writes a first description for you to change. Uses your text model."],
  [".pz [data-a=l-pic][data-v^=main]", "The key image is shown wherever there is only one, and is sent first to a render"],
  [".pz [data-a=l-pic][data-v^=accept]", "Takes set here will use this picture"],
  [".pz [data-a=l-pic][data-v^=reject]", "Remove this picture"],
  [".pz [data-a=l-split]", "Makes it a location of its own"],
  [".pz [data-i=l-join]", "For a place the script calls by two names"],
  [".pz [data-a=acts]", "Name the acts of the story"],

  /* a scene breakdown */
  [".scard", "Edit the scene: description, time, place and questions"],
  [".sc-rb[data-f=make]", "Renders a new scene image. Uses your image model."],
  [".sc-rb[data-f=pick-image]", "Use one of this scene’s approved panels as the scene image"],
  [".pgo", "Open this panel to make and review takes"],
  [".pcard.padd", "Adds an empty panel to this scene"],
  [".lo [data-f=place-open]", "Opens it in Production Design. Changes there reach every breakdown."],
  [".lo [data-f=place-change]", "Changes this breakdown and leaves the location as it is"],
  [".lo [data-f=place-swap]", "Set this scene in a different location"],
  [".lo [data-f=place-accept]", "Brings this breakdown up to date with the location"],

  /* Panel details */
  [".pn [data-f=tell]", "Say what you want in your own words, and get suggested changes"],
  [".pn [data-f=road]", "Saves, then opens the panel to make takes"],
  [".pn [data-f=approve]", "Locks the breakdown so its panels can be rendered"],
  [".pn [data-f=own]", "Choose design languages for this panel only"],
  [".pn [data-f=disown]", "Uses the scene’s design languages again"],
  [".pn [data-f=open-place]", "Opens it in Production Design"],
  [".pn [data-hand='0']", "The app sets the camera from the cinematography and framing"],
  [".pn [data-hand='1']", "Set angle, lens and shot yourself"],
  [".pn [data-mine]", "Says you added this and the script does not mention it"],

  /* Render panels */
  [".pp [data-act=panel]", "Say what this shot needs before you render it"],
  [".pp [data-act=generate], .pp [data-act=ask]", "Renders another version. The ones you have are kept."],
  [".pp [data-act=fix]", "Change part of this take. The result is a new take."],
  [".pp [data-act=approve]", "Makes this take the shot, and freezes the panel"],
  [".pp [data-act=reject]", "Marks it as not the shot. You can undo this."],
  [".pp [data-act=withdraw]", "Opens the panel for changes again. The take is kept."],
  [".pp [data-act=settings]", "Model, size, shape, references and prompt"],
  [".pp [data-act=bigger]", "Renders this take again at full size. Uses your image model."],
  [".pp [data-act=to-ref]", "New takes can use it as a reference picture"],
  [".pp [data-act=crop]", "Cut out one thing and keep it as a reference picture"],
  [".pp [data-act=light]", "Renders the same shot under different light"],
  [".pp [data-act=previous]", "Puts back the picture this one replaced"],
  [".pp [data-act=replace]", "Upload your own picture into this take. The old one is kept."],
  [".pp [data-act=place]", "Where this panel is set"],
  [".pp [data-act=stop]", "Stops waiting here. The take may still arrive."],
  [".pp [data-act=sent]", "Every word sent for this take"],
  [".pp [data-act=note-flip]", "Whether new takes follow this note"],
  [".pp [data-x=erase]", "Rub out part of what you painted"],
  [".lb-get", "Save this picture at full size"],
];

const TIP_WAIT = 450;
const tipNow = { el: null, title: "", timer: 0 };

function tipText(el) {
  const own = el.dataset.tip || el.getAttribute("title");
  if (own) return own;
  const hit = TIPS.find(([where]) => el.matches(where));
  return !hit ? "" : typeof hit[1] === "function" ? hit[1]() : hit[1];
}

function tipHide() {
  clearTimeout(tipNow.timer);
  const { el, title } = tipNow;
  if (el) {
    // The page's own title goes back, unless the page has set a new one.
    if (title && !el.hasAttribute("title")) el.setAttribute("title", title);
    if (el.getAttribute("aria-describedby") === "tip") el.removeAttribute("aria-describedby");
  }
  Object.assign(tipNow, { el: null, title: "" });
  document.getElementById("tip")?.remove();
}

function tipShow(el, text) {
  if (!el.isConnected || tipNow.el !== el) return;
  const box = Object.assign(document.createElement("div"), { id: "tip", className: "tip", textContent: text });
  box.setAttribute("role", "tooltip");
  document.body.append(box);
  if (!el.hasAttribute("aria-describedby")) el.setAttribute("aria-describedby", "tip");
  const at = el.getBoundingClientRect(), me = box.getBoundingClientRect(), gap = 8;
  const above = at.top - me.height - gap, below = at.bottom + gap;
  const top = below + me.height <= innerHeight - gap || above < gap ? Math.min(below, innerHeight - me.height - gap) : above;
  const left = Math.max(gap, Math.min(at.left + at.width / 2 - me.width / 2, innerWidth - me.width - gap));
  Object.assign(box.style, { top: `${Math.max(gap, top)}px`, left: `${left}px` });
}

function tipFor(el) {
  if (el === tipNow.el) return;
  tipHide();
  const text = el && tipText(el);
  if (!text) return;
  tipNow.el = el;
  // The browser's own tooltip would show a second one.
  if (el.hasAttribute("title")) { tipNow.title = el.getAttribute("title"); el.removeAttribute("title"); }
  tipNow.timer = setTimeout(() => tipShow(el, text), TIP_WAIT);
}

const tipAt = t => t instanceof Element ? t.closest("[data-tip],[title],button,a,select,summary") : null;
document.addEventListener("pointerover", e => { if (e.pointerType !== "touch") tipFor(tipAt(e.target)); });
document.documentElement.addEventListener("pointerleave", tipHide);
document.addEventListener("focusin", e => { if (e.target.matches?.(":focus-visible")) tipFor(tipAt(e.target)); });
for (const ev of ["focusout", "pointerdown", "scroll"]) document.addEventListener(ev, tipHide, true);
document.addEventListener("keydown", tipHide, true);
// The page was drawn again under the pointer: its tip goes with it.
new MutationObserver(() => { if (tipNow.el && !tipNow.el.isConnected) tipHide(); })
  .observe(document.documentElement, { childList: true, subtree: true });
