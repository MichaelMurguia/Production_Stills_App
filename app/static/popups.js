"use strict";
/* Every pop-up the app opens (2026-12-30): the window shell, questions,
   forms, the picture viewer, reading windows, messages, and the bar that
   says the app isn't answering. Screens call these and never draw their own.
   Their styles are in popups.css. */

const poB = (label, { cls = "", type = "button", at = "" } = {}) =>
  `<button type="${type}" class="pz-b${cls ? " " + cls : ""}"${at ? " " + at : ""}>${esc(label)}</button>`;
// An address made from a title.
const urlName = t => String(t).toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 60) || "window";
const poClock = ms => { const s = Math.max(0, Math.floor(ms / 1000)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; };

/* ---------------------------------------------------------------- messages */

/* say() is good news and goes by itself. problem() stays until it is closed.
   working() is for a job the page on screen doesn't show. One place, bottom
   middle, on every screen. */
let poTell = null;
const poWork = [];
function poHost() {
  if (poTell) return poTell;
  const el = document.createElement("div");
  el.id = "messages"; el.className = "pz po-ms";
  el.innerHTML = `<p class="po-mo" hidden></p><div class="po-ps"></div><div class="po-ws"></div><div class="po-os" role="status"></div>`;
  document.body.append(el);
  return poTell = el;
}

let poGone = 0;
function say(text, { undo = null } = {}) {
  const host = $(".po-os", poHost());
  clearTimeout(poGone);
  const el = document.createElement("div");
  el.className = "po-ok";
  el.innerHTML = `<b>${esc(text)}</b>${undo ? `<button type="button">Undo</button>` : ""}`;
  host.replaceChildren(el);
  let left = undo ? 8000 : 4000, since = Date.now();
  const go = () => { since = Date.now(); clearTimeout(poGone); poGone = setTimeout(() => el.remove(), left); };
  // It waits while it is pointed at or has the keyboard.
  const hold = () => { clearTimeout(poGone); left = Math.max(1500, left - (Date.now() - since)); };
  el.onmouseenter = el.onfocusin = hold;
  el.onmouseleave = () => { if (!el.contains(document.activeElement)) go(); };
  el.onfocusout = () => { if (!el.matches(":hover")) go(); };
  go();
  if (undo) $("button", el).onclick = async () => {
    el.remove();
    try { await undo(); say("Undone"); } catch (err) { oops(err, "It wasn’t undone"); }
  };
}

/* actions: [{ t: "Try again", go: () => {} }]. Close is always there. */
function problem(title, text = "", actions = [], raw = "") {
  const host = $(".po-ps", poHost()), key = `${title}\n${text}`;
  // The same thing twice is one message, moved to the bottom.
  [...host.children].find(x => x._key === key)?.remove();
  const el = document.createElement("div");
  el._key = key;
  el.className = "po-c bad";
  el.setAttribute("role", "alert");
  el.innerHTML = `<div><b>${esc(title)}</b>${text ? `<p>${esc(text)}</p>` : ""}${
    raw ? `<details><summary>Show the error</summary><p>${esc(raw)}</p></details>` : ""}</div><div class="ac">${
    actions.map((a, i) => poB(a.t, { at: `data-n="${i}"` })).join("")}<button type="button" class="pz-t" data-x>Close</button></div>`;
  const back = document.activeElement;
  const shut = () => {
    const had = el.contains(document.activeElement);
    el.remove(); poCount();
    if (had) ([...host.children].pop()?.querySelector("[data-x]") || (back?.isConnected && back !== document.body ? back : null))?.focus({ preventScroll: true });
  };
  $("[data-x]", el).onclick = shut;
  $$("[data-n]", el).forEach(b => b.onclick = () => { shut(); actions[+b.dataset.n].go(); });
  host.append(el);
  poCount();
}
// Three at most, the newest at the bottom. The rest wait their turn.
function poCount() {
  const all = [...$(".po-ps", poHost()).children], more = Math.max(0, all.length - 3), n = $(".po-mo", poTell);
  all.forEach((x, i) => { x.hidden = i < more; });
  n.hidden = !more;
  n.textContent = `${more} more`;
}

/* An error from the server, in a message. `title` says what didn't happen.
   While the app isn't answering, its bar has said so already. */
async function oops(err, title = "That didn’t work", actions = []) {
  if (err?.name === "AbortError") return;
  if (err?.offline && await offline.checking) return;
  const text = String(err?.message || ""), fix = poFix(text);
  problem(fix.title || title, fix.text || text, [...(fix.actions || []), ...actions], err?.raw || "");
}
// The three the user can fix, each with the button that fixes it.
function poFix(text) {
  const who = text.match(/(?:Your )?([A-Z][\w.]*(?: [A-Z][\w.]*)?)(?: account)? (?:is out of credits|refused its key)/)?.[1];
  if (/^Not enough disk space|Settings, Productions, Storage/.test(text))
    return { title: "There’s no room for new takes", text: text.replace(/^Not enough disk space:?\s*/, ""),
             actions: [{ t: "See what to delete", go: () => openProductions(["storage", ""]) }] };
  if (/ refused its key\./.test(text)) return { actions: [{ t: "Fix the key", go: () => openModels() }] };
  if (/ is out of credits\./.test(text)) {
    const url = who && typeof mdBill === "function" && mdBill(who);
    return { actions: [{ t: "Add credit", go: () => url ? window.open(url, "_blank", "noopener") : openModels() }] };
  }
  return {};
}

/* `shown` answers whether the page on screen shows this job itself. */
function working(title, { stop = null, shown = () => false } = {}) {
  const job = { title, stop, shown, t0: Date.now() };
  poWork.push(job);
  poBusy();
  return { title: t => { job.title = t; poBusy(); }, done: () => { const i = poWork.indexOf(job); if (i >= 0) poWork.splice(i, 1); poBusy(); } };
}
let _poTick = 0;
function poBusy() {
  clearTimeout(_poTick);
  const host = $(".po-ws", poHost()), out = poWork.filter(j => !j.shown()), job = out[0];
  if (poWork.length) _poTick = setTimeout(poBusy, 1000);
  if (!job) return host.replaceChildren();
  if (host._job !== job || !host.firstChild) {
    host._job = job;
    host.innerHTML = `<div class="po-c"><span class="pz-ring"></span><div role="status"><b></b><p aria-live="off"></p></div>${job.stop ? `<div class="ac">${poB("Stop")}</div>` : ""}</div>`;
    if (job.stop) $("button", host).onclick = () => job.stop();
  }
  const say1 = (sel, t) => { const el = $(sel, host); if (el.textContent !== t) el.textContent = t; };
  say1("b", `${job.title}${out.length > 1 ? `, and ${out.length - 1} more` : ""}`);
  say1("p", `${poClock(Date.now() - job.t0)}. You can keep working.`);
}

/* ---------------------------------------------------- the app isn't answering */

/* api() reports here. A call that can't reach the server is checked once, so
   one dropped connection never raises the bar. What was typed stays where it
   is; whenBack() sends it once when the app answers. */
const offline = { on: false, checking: null, misses: 0, left: 0, timer: 0, back: new Map() };
const whenBack = (key, fn) => { offline.back.set(key, fn); };
async function poAnswers() {
  try { const r = await fetch("/api/healthz", { cache: "no-store", signal: AbortSignal.timeout(4000) }); return r.ok && !!(await r.json()).ok; }
  catch { return false; }
}
function offlineCheck() {
  if (offline.on) return offline.checking = Promise.resolve(true);
  return offline.checking ||= poAnswers().then(ok => {
    offline.misses = 0;
    if (!ok) offlineShow();
    else offline.checking = null;
    return !ok;
  });
}
function offlineShow() {
  offline.on = true;
  const el = document.createElement("div");
  el.id = "offline"; el.className = "pz po-off"; el.setAttribute("role", "alert");
  el.innerHTML = `<div><b>The app isn’t answering</b><p>Changes you make now won’t be saved. <span aria-live="off"></span></p></div>${poB("Try now")}`;
  $("#scene-bar").before(el);
  const size = () => document.body.style.setProperty("--offh", `${el.offsetHeight}px`);
  document.body.classList.add("is-off"); size();
  const sized = new ResizeObserver(size);
  sized.observe(el);
  let busy = false;
  const tick = async (now = false) => {
    clearTimeout(offline.timer);
    if (busy) return;
    if (now || --offline.left < 1) {
      busy = true;
      $("span", el).textContent = "Trying again.";
      const ok = await poAnswers();
      busy = false;
      if (ok) return over();
      offline.left = 5;
    }
    $("span", el).textContent = `Trying again in ${offline.left}.`;
    offline.timer = setTimeout(tick, 1000);
  };
  const over = async () => {
    sized.disconnect();
    el.remove(); document.body.classList.remove("is-off"); document.body.style.removeProperty("--offh");
    offline.on = false; offline.checking = null;
    const again = [...offline.back.values()];
    offline.back.clear();
    say("Connected again");
    for (const fn of again) { try { await fn(); } catch (err) { oops(err, "Your change wasn’t saved"); } }
  };
  $("button", el).onclick = () => tick(true);
  offline.left = 6;
  tick();
}

/* ------------------------------------------------------------- the window */

/* The shell: the dark behind, Escape, a click outside, Tab kept inside.
   mayClose(how) answers for every way out ("key", "outside", "button",
   "back"). `mount` fills it. Its address comes from data-url or its title. */
function modal({ html = "<div></div>", mount = null, mayClose = null, cls = "", label = "" }) {
  return new Promise(resolve => {
    const ov = document.createElement("div");
    ov.className = `modal-scrim${cls ? " " + cls : ""}`;
    ov.innerHTML = `<div class="modal modal-custom" role="dialog" aria-modal="true"${label ? ` aria-label="${esc(label)}"` : ""}>${html}</div>`;
    document.body.append(ov);
    const dlg = $(".modal", ov);
    const done = val => { window.removeEventListener("keydown", onKey, true); ov.remove(); resolve(val); };
    ov._mayClose = mayClose;
    ov._quit = how => { if (!mayClose || mayClose(how)) done(null); };
    const onKey = e => {
      // Only the one on top answers.
      if ($$(".modal-scrim").pop() !== ov || $("#lightbox")) return;
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); ov._quit("key"); }
      else if (e.key === "Tab") poTab(e, dlg);
    };
    window.addEventListener("keydown", onKey, true);
    ov.addEventListener("mousedown", e => { if (e.target === ov || e.target === dlg && dlg.matches(".pzw-box")) ov._quit("outside"); });
    if (mount) mount(ov, done);
    // It starts in the box to fill in, or on the button that changes nothing.
    dlg.tabIndex = -1;
    ($("[data-first]:not(:disabled)", dlg) || $(".pz-win [data-shut]", dlg) || dlg).focus({ preventScroll: true });
  });
}
// Tab goes round the window, and round the messages lying over it.
function poTab(e, dlg) {
  const all = [dlg, ...(poTell ? [poTell] : [])].flatMap(el => $$("button, input, select, textarea, a[href], summary, [tabindex='0']", el))
    .filter(x => !x.disabled && x.tabIndex >= 0 && x.getClientRects().length);
  if (!all.length) return e.preventDefault();
  const i = all.indexOf(document.activeElement), to = e.shiftKey ? i - 1 : i + 1;
  if (i >= 0 && all[to] && dlg.contains(all[to]) === dlg.contains(all[i])) return;
  e.preventDefault();
  all.at(to < 0 ? -1 : to % all.length).focus();
}

/* A window with an address. `bare` names the styles a screen brings for its
   own; without it the window gets a title and Close at the top. `home` is
   where the keyboard goes when nothing had it before. */
function popUp({ url, label, mayClose = null, mount, bare = false, home = "", question = false }) {
  const back = document.activeElement;
  const card = back?.dataset.panel ? `[data-panel="${back.dataset.panel}"]`
    : back?.dataset.f ? `#spec-editor [data-f="${back.dataset.f}"]` : home;
  const own = bare === true ? "pn" : bare || "pzw";
  return modal({ cls: `sb ${own}${question ? " po-ask" : ""}`, label, mayClose,
    html: bare ? "<div></div>" : `<div class="pz pz-win lg po-old"><div class="pz-wt"><h2>${esc(label)}</h2><span class="pz-sp"></span>${
      poB("Close", { at: "data-shut" })}</div><div class="pop-fill"></div></div>`,
    mount: (ov, done) => {
      ov.dataset.url = url;
      if (question) ov._question = true;
      const box = $(".modal", ov);
      box.classList.add(`${own}-box`);
      if (question) box.setAttribute("role", "alertdialog");
      if (!bare) $("[data-shut]", box).onclick = () => ov._quit("button");
      mount(bare ? box : $(".pop-fill", box), () => done(null));
    } }).then(() => {
    // The page behind may have been drawn again since.
    (back?.isConnected && back !== document.body ? back : (card && $(card)) || (home && $(home)))?.focus?.({ preventScroll: true });
  });
}

/* --------------------------------------------------------------- questions */

/* A question, answered by its two buttons. true, false, or "extra" for the
   third way out. It has no address: Back answers it with `no`. */
async function askConfirm({ title, text = "", yes, no, extra = "", picture = "" }) {
  let said = false;
  await popUp({ url: "", label: title, bare: "pzw", question: true, mount: (box, close) => {
    box.innerHTML = `<div class="pz pz-win po-q"><div class="po-qb">${picture ? `<img src="${esc(picture)}" alt="">` : ""}<h2>${esc(title)}</h2>${
      text ? `<p>${esc(text)}</p>` : ""}</div><div class="pz-wf">${extra ? `<button type="button" class="pz-t" data-x="extra">${esc(extra)}</button>` : ""}<span class="pz-sp"></span>${
      poB(no, { at: `data-first data-x="no"` })}${poB(yes, { cls: "main", at: `data-x="yes"` })}</div></div>`;
    box.onclick = e => {
      const x = e.target.closest("[data-x]")?.dataset.x;
      if (!x) return;
      said = x === "extra" ? "extra" : x === "yes";
      close();
    };
  } });
  return said;
}

/* ------------------------------------------------------------------- forms */

/* A window that is filled in. state(box) says { off, why, typed }: whether
   the button works, why not, and whether anything would be lost. save(box)
   does it; the window closes only once that worked, so nothing typed is ever
   lost to a failed save. */
function poForm({ title, url, body, yes, leave = "Close without saving?", note = "", cls = "", bodyCls = "", state, save, mount = null }) {
  let out = null, sure = false, busy = false, bad = "", box, shut;
  const foot = () => {
    const s = state(box), f = $("[data-po=foot]", box), sig = `${sure}|${busy}`;
    if (f.dataset.sig !== sig) {
      f.dataset.sig = sig;
      f.innerHTML = sure ? `<p class="up" role="alert">${esc(leave)}</p><span class="pz-sp"></span>${poB("Keep editing", { at: "data-x=stay" })}${poB("Close it", { cls: "main", at: "data-x=lose" })}`
        : `<p class="dm0" data-po="why"></p><span class="pz-sp"></span>${poB(yes, { cls: "main", type: "submit" })}`;
    }
    if (sure) return;
    const why = $("[data-po=why]", f);
    why.textContent = bad || s.why || (s.off ? "" : note);
    why.classList.toggle("red", !!bad);
    if (bad) why.setAttribute("role", "alert"); else why.removeAttribute("role");
    const go = $("[type=submit]", f);
    go.disabled = s.off || busy;
    go.textContent = s.yes || yes;
  };
  const mayClose = how => {
    if (busy) return false;
    if (!state(box).typed || sure && how !== "outside") return true;
    if (how !== "outside") { sure = true; foot(); $("[data-x=stay]", box).focus(); }
    return false;
  };
  return popUp({ url, label: title, bare: "pzw", mayClose, mount: (host, close) => {
    box = host; shut = close;
    box.innerHTML = `<form class="pz pz-win${cls ? " " + cls : ""}" novalidate><div class="pz-wt"><h2>${esc(title)}</h2><span class="pz-sp"></span>${poB("Cancel", { at: "data-shut" })}</div>
      <div class="pz-wb${bodyCls ? " " + bodyCls : ""}">${body}</div><div class="pz-wf" data-po="foot"></div></form>`;
    $("[data-shut]", box).onclick = () => { if (mayClose("button")) close(); };
    const form = $("form", box);
    form.addEventListener("input", () => { sure = false; bad = ""; foot(); });
    form.addEventListener("click", e => {
      const x = e.target.closest("[data-x]")?.dataset.x;
      if (x === "stay") { sure = false; foot(); $("[data-first]", box)?.focus(); }
      if (x === "lose") close();
    });
    form.onsubmit = async e => {
      e.preventDefault();
      if (busy || state(box).off) return;
      busy = true; bad = ""; foot();
      try { out = await save(box) ?? true; shut(); }
      catch (err) { busy = false; bad = err.offline ? "The app isn’t answering. What you typed is still here." : err.message; foot(); $("[type=submit]", box)?.focus(); }
    };
    mount?.(box, foot);
    foot();
  } }).then(() => out);
}

/* A plain form. Each field: name, label, value, textarea, rows, placeholder,
   hint, and `need`, the sentence said while it is empty. */
function askForm({ title, url, fields, yes = "Save", leave, note, lead = "", save }) {
  const val = box => Object.fromEntries(fields.map((f, i) => [f.name, $(`[data-n="${i}"]`, box).value.trim()]));
  return poForm({ title, url, yes, leave, note,
    body: `${lead ? `<p class="dm0 fst">${esc(lead)}</p>` : ""}${fields.map((f, i) => `<label${i ? ` class="sp"` : ""}>${esc(f.label)}${f.textarea
      ? `<textarea class="pz-ta" rows="${f.rows || 4}" data-n="${i}"${i ? "" : " data-first"} placeholder="${esc(f.placeholder || "")}">${esc(f.value || "")}</textarea>`
      : `<input class="pz-in" data-n="${i}"${i ? "" : " data-first"} value="${esc(f.value || "")}" placeholder="${esc(f.placeholder || "")}">`}${
      f.hint ? `<small>${esc(f.hint)}</small>` : ""}</label>`).join("")}`,
    state: box => {
      const v = val(box), empty = fields.find(f => f.need && !v[f.name]);
      return { off: !!empty, why: empty?.need || "", typed: fields.some(f => v[f.name] !== String(f.value || "").trim()) };
    },
    save: box => save(val(box)) });
}
const askText = (title, label, { value = "", placeholder = "", textarea = false, url, save }) =>
  askForm({ title, url, fields: [{ name: "v", label, value, placeholder, textarea }], save: v => save(v.v) });

/* The same thing changed in two places. rows: [{ name, mine, theirs }].
   { field name: "mine" | "theirs" }, or null when nothing was chosen. */
async function askWhich(rows, { mine = "Yours, just now", theirs = "Saved since you started" } = {}) {
  const keep = {};
  let out = null;
  const names = rows.map(r => r.name), one = rows.length === 1;
  await popUp({ url: "changed-in-two-places", label: "This was changed in two places", bare: "pzw", mount: (box, close) => {
    box.innerHTML = `<div class="pz pz-win"><div class="pz-wt"><h2>This was changed in two places</h2><span class="pz-sp"></span>${poB("Cancel", { at: "data-shut" })}</div>
      <div class="pz-wb"><p class="dm0">The ${esc(andList(names))} changed somewhere else while you were typing here. Which ${one ? "one do" : "do"} you want?</p>${
      rows.map((r, i) => `${one ? "" : `<h3 class="sp">${esc(sentence(r.name))}</h3>`}<div class="po-2">${[["mine", mine, r.mine], ["theirs", theirs, r.theirs]].map(([k, l, t]) =>
        `<button type="button" aria-pressed="false" data-i="${i}" data-k="${k}"><small>${esc(l)}</small><span>${esc(t || "Empty")}</span></button>`).join("")}</div>`).join("")}</div>
      <div class="pz-wf"><p class="dm0" data-f="why"></p><span class="pz-sp"></span>${poB(one ? "Keep this one" : "Keep these", { cls: "main", at: "data-f=go" })}</div></div>`;
    const draw = () => {
      $$("[data-k]", box).forEach(b => b.setAttribute("aria-pressed", String(keep[rows[+b.dataset.i].name] === b.dataset.k)));
      const left = rows.some(r => !keep[r.name]);
      $("[data-f=go]", box).disabled = left;
      $("[data-f=why]", box).textContent = !left ? "" : one ? "Choose one." : "Choose one of each.";
    };
    box.onclick = e => {
      const b = e.target.closest("button");
      if (!b) return;
      if (b.dataset.k) { keep[rows[+b.dataset.i].name] = b.dataset.k; draw(); }
      else { if (b.dataset.f === "go") out = keep; close(); }
    };
    draw();
  } });
  return out;
}
const andList = a => a.length < 2 ? a.join("") : `${a.slice(0, -1).join(", ")} and ${a.at(-1)}`;

/* ----------------------------------------------------------------- reading */

async function copyText(text, btn = null) {
  try {
    await navigator.clipboard.writeText(text);
    if (!btn) return say("Copied");
    const was = btn.textContent;
    btn.textContent = "Copied";
    setTimeout(() => { btn.textContent = was; }, 2500);
  } catch { problem("It wasn’t copied", "This browser didn’t allow it. Select the text and copy it yourself."); }
}
function readText({ title, url, sub = "", text }) {
  return popUp({ url, label: title, bare: "pzw", mount: (box, close) => {
    box.innerHTML = `<div class="pz pz-win po-r"><div class="pz-wt"><h2>${esc(title)}</h2><span class="pz-sp"></span>${poB("Copy", { at: "data-x=copy" })}${poB("Close", { at: "data-shut" })}</div>
      <div class="pz-wb">${sub ? `<p class="dm0 fst">${esc(sub)}</p>` : ""}<div class="po-tx" tabindex="0">${esc(text)}</div></div></div>`;
    $("[data-x=copy]", box).onclick = e => copyText(text, e.currentTarget);
    $("[data-shut]", box).onclick = close;
  } });
}

/* ---------------------------------------------------------- picture viewer */

/* items: [{ src, name }]. It opens on the md size and swaps the full one in
   behind it, so it never waits and never goes blank. Only our own picture
   addresses take ?size=. */
const lbSize = (s, sz) => /\/image(\?v=\d+)?$/.test(String(s || "")) ? `${s}${s.includes("?") ? "&" : "?"}size=${sz}` : s;
const LB_ARROW = d => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" aria-hidden="true"><path d="${d}"></path></svg>`;

function openLightbox(items, index = 0) {
  $("#lightbox")?._shut();
  const back = document.activeElement, many = items.length > 1;
  const el = document.createElement("div");
  el.id = "lightbox"; el.className = "pz po-v"; el.setAttribute("role", "dialog"); el.setAttribute("aria-modal", "true");
  el.innerHTML = `<div class="po-vt"><h2></h2>${many ? `<span class="po-n"></span>` : ""}<span class="pz-sp"></span>${poB("Full size", { at: "data-x=full" })}${poB("Download", { at: "data-x=get" })}${poB("Close", { at: "data-x=close" })}</div>
    <div class="po-st"><img alt="" draggable="false"><div class="po-vb" role="alert" hidden><h2>This picture didn’t load</h2><p>The file may have been moved, or the app stopped answering.</p>${poB("Try again", { at: "data-x=again" })}</div>${
    many ? `<button type="button" class="po-ar l" data-x="prev" aria-label="Previous picture">${LB_ARROW("M15 4l-8 8 8 8")}</button><button type="button" class="po-ar r" data-x="next" aria-label="Next picture">${LB_ARROW("M9 4l8 8-8 8")}</button>` : ""}</div>${
    many ? `<div class="po-th">${items.map((x, i) => `<button type="button" data-i="${i}" aria-label="${esc(x.name || `Picture ${i + 1}`)}"><img src="${esc(lbSize(x.src, "thumb"))}" alt="" loading="lazy"></button>`).join("")}</div>` : ""}`;
  document.body.append(el);
  const q = x => $(`[data-x=${x}]`, el), stage = $(".po-st", el), img = $("img", stage), oops1 = $(".po-vb", el);
  let i = Math.max(0, index), s = 1, x = 0, y = 0, full = false, turn = 0;

  // How far to enlarge so one picture pixel is one screen pixel.
  const fit = () => Math.min(stage.clientWidth / img.naturalWidth, stage.clientHeight / img.naturalHeight);
  const real = () => full && img.naturalWidth ? 1 / (fit() * (devicePixelRatio || 1)) : 2.2;
  const place = () => {
    const f = fit() || 0, mx = Math.max(0, (img.naturalWidth * f * s - stage.clientWidth) / 2), my = Math.max(0, (img.naturalHeight * f * s - stage.clientHeight) / 2);
    x = Math.max(-mx, Math.min(mx, x)); y = Math.max(-my, Math.min(my, y));
    img.style.transform = s === 1 ? "" : `translate(${x}px,${y}px) scale(${s})`;
    stage.classList.toggle("z", s > 1);
    const can = oops1.hidden && (s > 1 || real() > 1.01), b = q("full");
    b.hidden = !can; b.textContent = s > 1 ? "Fit" : "Full size"; b.setAttribute("aria-pressed", String(s > 1));
    stage.classList.toggle("flat", !can);
  };
  const fitted = () => { s = 1; x = y = 0; place(); };
  // The spot that was pressed goes to the middle.
  const enlarge = (cx = 0, cy = 0) => { const z = real(); if (z <= 1.01) return; s = z; x = -cx * z; y = -cy * z; place(); };
  const toggle = (cx, cy) => s > 1 ? fitted() : enlarge(cx, cy);
  const middle = e => { const r = stage.getBoundingClientRect(); return [e.clientX - r.left - r.width / 2, e.clientY - r.top - r.height / 2]; };

  const show = () => {
    const it = items[i], mine = ++turn, big = it.src, first = lbSize(big, "md");
    el.setAttribute("aria-label", it.name || "Picture");
    $("h2", el).textContent = it.name || "Picture";
    if (many) $(".po-n", el).textContent = `${i + 1} of ${items.length}`;
    $$(".po-th button", el).forEach((b, k) => { b.classList.toggle("on", k === i); if (k === i) b.setAttribute("aria-current", "true"); else b.removeAttribute("aria-current"); });
    $(".po-th .on", el)?.scrollIntoView({ block: "nearest", inline: "nearest" });
    full = first === big; oops1.hidden = true; img.hidden = false; img.alt = it.name || "";
    img.onload = () => { if (mine === turn) place(); };
    img.onerror = () => { if (mine !== turn) return; img.hidden = true; oops1.hidden = false; fitted(); };
    img.src = first;
    fitted();
    if (full) return;
    const pre = new Image();
    pre.onload = () => {
      if (mine !== turn) return;
      const was = s;
      img.onload = () => {
        if (mine !== turn || full) return;
        full = true;
        if (was > 1 && s > 1) { const z = real(), k = z / s; if (z <= 1.01) return fitted(); s = z; x *= k; y *= k; }
        place();
      };
      img.src = big;
    };
    pre.src = big;
  };
  const step = d => { if (!many) return; i = (i + d + items.length) % items.length; show(); };

  const shut = () => {
    window.removeEventListener("keydown", onKey, true);
    removeEventListener("resize", place);
    turn++;
    el.remove();
    modalClosed(el);
    // The keyboard goes to the last picture looked at, when the page shows it.
    const base = u => String(u || "").split("?")[0], want = base(new URL(items[i].src, location.href).href);
    const seen = i !== index && $$("button img, [tabindex] img").find(p => base(p.src) === want)?.closest("button, [tabindex]");
    (seen || (back?.isConnected ? back : null))?.focus?.({ preventScroll: true });
  };
  el._shut = shut;
  const acts = { close: shut, prev: () => step(-1), next: () => step(1), full: () => toggle(), again: show, get: () => lbDownload(items[i], q("get")) };
  el.addEventListener("click", e => {
    const b = e.target.closest("button");
    if (!b) return;
    if (b.dataset.i) { i = +b.dataset.i; show(); } else acts[b.dataset.x]?.();
  });

  // Mouse: press to enlarge there, drag to move. Touch: swipe, pinch, double tap.
  const on = new Map();
  let moved = false, start = null, pinch = null, tap = null;
  stage.addEventListener("pointerdown", e => {
    if (e.target.closest("button") || e.button || !oops1.hidden) return;
    stage.setPointerCapture(e.pointerId);
    on.set(e.pointerId, [e.clientX, e.clientY]);
    if (on.size === 1) { moved = false; start = { px: e.clientX, py: e.clientY, x, y }; }
    if (on.size === 2) { moved = true; const [a, b] = [...on.values()]; pinch = { d: Math.hypot(a[0] - b[0], a[1] - b[1]) || 1, m: middle({ clientX: (a[0] + b[0]) / 2, clientY: (a[1] + b[1]) / 2 }), s, x, y }; }
  });
  stage.addEventListener("pointermove", e => {
    if (!on.has(e.pointerId)) return;
    on.set(e.pointerId, [e.clientX, e.clientY]);
    if (pinch && on.size === 2) {
      const [a, b] = [...on.values()], m = middle({ clientX: (a[0] + b[0]) / 2, clientY: (a[1] + b[1]) / 2 });
      s = Math.max(1, Math.min(Math.max(real(), 3), pinch.s * Math.hypot(a[0] - b[0], a[1] - b[1]) / pinch.d));
      x = m[0] - (pinch.m[0] - pinch.x) * s / pinch.s; y = m[1] - (pinch.m[1] - pinch.y) * s / pinch.s;
      return place();
    }
    if (!start) return;
    const dx = e.clientX - start.px, dy = e.clientY - start.py;
    if (Math.abs(dx) + Math.abs(dy) > 5) moved = true;
    if (s > 1) { x = start.x + dx; y = start.y + dy; place(); }
  });
  const lift = e => {
    if (!on.delete(e.pointerId)) return;
    if (pinch) { if (on.size < 2) { pinch = null; if (s < 1.05) fitted(); const [r] = on.values(); start = r ? { px: r[0], py: r[1], x, y } : null; } return; }
    const from = start;
    start = null;
    if (!from || e.type === "pointercancel") return;
    const dx = e.clientX - from.px, at = middle(e);
    if (moved) { if (s === 1 && Math.abs(dx) > 60) step(dx < 0 ? 1 : -1); return; }
    if (e.pointerType === "touch") {
      if (tap && Date.now() - tap.t < 320 && Math.hypot(at[0] - tap.at[0], at[1] - tap.at[1]) < 40) { tap = null; toggle(...at); }
      else tap = { t: Date.now(), at };
      return;
    }
    // Beside the picture is outside it.
    const f = fit();
    if (s === 1 && (Math.abs(at[0]) > img.naturalWidth * f / 2 || Math.abs(at[1]) > img.naturalHeight * f / 2)) return shut();
    toggle(...at);
  };
  stage.addEventListener("pointerup", lift);
  stage.addEventListener("pointercancel", lift);

  const onKey = e => {
    const d = { ArrowLeft: [1, 0], ArrowRight: [-1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] }[e.key];
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); if (s > 1) fitted(); else shut(); }
    else if (d && s > 1) { e.preventDefault(); x += d[0] * 120; y += d[1] * 120; place(); }
    else if (d && d[0]) { e.preventDefault(); step(-d[0]); }
    else if (e.key === "Tab") poTab(e, el);
  };
  window.addEventListener("keydown", onKey, true);
  addEventListener("resize", place);
  modalOpened(el, "picture", shut);
  show();
  q("close").focus({ preventScroll: true });
}

// The picture on screen, at full size, as a file.
async function lbDownload(item, btn) {
  const src = String(item.src).replace(/([?&])size=\w+/, "$1size=full");
  btn.disabled = true;
  try {
    const res = await fetch(src);
    if (!res.ok) throw new Error("The file may have been moved.");
    const blob = await res.blob(), url = URL.createObjectURL(blob);
    const ext = { "image/jpeg": "jpg", "image/svg+xml": "svg" }[blob.type] || blob.type.split("/")[1] || "png";
    const name = String(item.name || "").replace(/[\\/:*?"<>|\s]+/g, " ").trim().slice(0, 80) || "picture";
    const a = Object.assign(document.createElement("a"), { href: url, download: `${name}.${ext}` });
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
    say("Picture downloaded");
  } catch (err) {
    if (err instanceof TypeError) { err.offline = true; offlineCheck(); err.message = "The connection was cut. Try again."; }
    oops(err, "The picture wasn’t downloaded");
  } finally { btn.disabled = false; }
}
