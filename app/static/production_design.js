/* Production Design (2026-12-29): the film's look, worlds, cast, locations
   and Art Bible. The server says what is left (app/design.py); this draws
   it. Opening the page never spends money, and drawing it again never
   takes text out of a box someone is typing in. */

const PZ_TABS = ["overview", "look", "worlds", "cast", "locations", "art-bible"];
const PZ_LOOKS = [
  { k: "texture", field: "texture", role: "WORLD_TEXTURE", h: "World texture", lib: () => TEXTURE_STYLES, q: "How worn is this world?" },
  { k: "cinematography", field: "light", role: "CINEMATOGRAPHY_STYLE", h: "Cinematography", lib: () => CINEMA_STYLES, q: "How does the camera tell the story?" },
  { k: "rendering", field: "medium", role: "BOARD_RENDERING_STYLE", h: "Board style", lib: () => RENDER_STYLES, q: "How are the boards drawn?" },
];
const PZ_STEPS = { read: "Reading what the script says", confirm: "Reading what the script says", anchors: "Choosing the look",
  bible: "Writing the Art Bible", colour: "Mixing the palettes", languages: "Picturing the worlds", environments: "Picturing the worlds",
  cast: "Casting the film", examples: "Drawing the look examples" };
const PZ_STEP_ORDER = [...new Set(Object.values(PZ_STEPS))];

const pz = { d: null, bible: null, a: null, refs: [], tl: { tests: [], models: [], open: "", ask: "" }, tab: "overview", id: "", turn: 0,
  filt: "all", act: 1, sort: "story", find: "", from: null, ed: "", busy: {}, fail: {}, timer: null, suggest: {}, conflicts: null, pic: "",
  q: [], run: 0, writing: "", kept: {}, stop: false };

const pzPlural = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;
const pzList = a => a.length < 2 ? a.join("") : a.slice(0, -1).join(", ") + " and " + a[a.length - 1];
const pzSlug = s => String(s || "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
const pzShort = c => {
  const w = c.show.split(" ");
  return c.kind === "CHARACTER" && w.length > 1 && w[0].toLowerCase() !== "the"
    && pz.d.cast.filter(x => x.show.split(" ")[0] === w[0]).length === 1 && pz.d.cast.some(x => x.id === c.id)
    ? w[0] : c.show;
};
/* Words the script read left in capitals, as a sentence. */
const pzCase = t => t && t === t.toUpperCase() ? t.toLowerCase().replace(/(^|[.:]\s+)([a-z])/g, (m, a, b) => a + b.toUpperCase()) : t;
const pzOops = (err, title) => oops(err, title || "Your change wasn’t saved");
const pzWorld = id => pz.d.worlds.find(w => w.id === id);
const pzCast = id => pz.d.cast.find(c => c.id === id);
const pzPlace = id => pz.d.places.locations.find(l => l.id === id);
const pzPlacePic = l => l.picture ? `/api/references/${l.picture}/image?size=md` : "";
const pzImg = (src, alt = "") => `<img src="${esc(src)}" alt="${esc(alt)}" loading="lazy">`;
const pzB = (a, t, { v = "", c = "", off = false, label = "" } = {}) =>
  `<button type="button" class="pz-b${c ? " " + c : ""}" data-a="${a}" data-v="${esc(v)}"${label ? ` aria-label="${esc(label)}"` : ""}${off ? " disabled" : ""}>${esc(t)}</button>`;
const pzT = (a, t, { v = "", c = "", label = "", off = false } = {}) =>
  `<button type="button" class="pz-t${c ? " " + c : ""}" data-a="${a}" data-v="${esc(v)}"${label ? ` aria-label="${esc(label)}"` : ""}${off ? " disabled" : ""}>${esc(t)}</button>`;
const PZ_STAR = `<svg width="18" height="18" viewBox="0 0 18 18" fill="currentColor" aria-hidden="true"><path d="M9 1.5l2.3 4.8 5.2.7-3.8 3.6.9 5.2L9 13.3l-4.6 2.5.9-5.2L1.5 7l5.2-.7z"/></svg>`;
// The empty place in a row of pictures: press it to add your own.
const pzPlus = (a, v, wide) => `<button type="button" class="pz-plus${wide ? " wide" : ""}" data-a="${a}" data-v="${esc(v)}" aria-label="Add pictures"><svg width="28" height="28" viewBox="0 0 28 28" stroke="currentColor" stroke-width="2.5" aria-hidden="true"><path d="M14 4v20M4 14h20"/></svg></button>`;
const pzHead = (h, extra = "") => `<div class="pz-sh st"><h2>${esc(h)}</h2>${extra}</div>`;
const PZ_ARROW = `<svg width="18" height="14" viewBox="0 0 18 14" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M1 7h15M10 1l6 6-6 6"/></svg>`;
const PZ_BACK = `<svg width="18" height="14" viewBox="0 0 18 14" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M17 7H2M8 1L2 7l6 6"/></svg>`;

/* Why nothing can be made right now, said beside the button it stops. */
function pzStop(kind = "image", { bible = true, words = true } = {}) {
  const cap = pz.d.capability;
  if (!cap[kind].usable) return cap.keys_suppressed ? { t: "Keys are off on this server" }
    : { t: cap[kind].why || "No model is connected", a: "settings", b: "Open Settings" };
  if (bible && !pz.d.bible.saved) return { t: "The Art Bible comes first", a: "go", v: "art-bible", b: "Open it" };
  if (!words) return { t: "It needs a description first" };
  return null;
}
const pzWhy = s => s ? `<p class="pz-dim pz-why">${esc(s.t)}${s.b ? " " + pzT(s.a, s.b, { v: s.v || "" }) : ""}</p>` : "";

/* ---- addresses: /production-design/<tab>[/<item>] ---- */

function pdRouteFrom(segs) {
  let [tab = "overview", id = "", b = ""] = segs;
  if (tab === "anchors") return { tab: "look", id: "" };
  if (tab === "bible") return { tab: "art-bible", id: "" };
  if (tab === "world") return { tab: "worlds", id: b ? `~${id}~${b}` : "" };     // an old link: language/<n>-<name>
  if (!PZ_TABS.includes(tab)) return { tab: "overview", id: "" };
  if (tab === "worlds") id = id.split("-")[0];
  return { tab, id };
}
function pdRoutePath(tab, id) {
  if (!tab || tab === "overview") return "";
  const w = tab === "worlds" && id ? pzWorld(id) : null;
  return `/${tab}${id ? "/" + encodeURIComponent(w ? `${w.id}-${pzSlug(w.name)}` : id) : ""}`;
}
const pdPathNow = () => pdRoutePath(pz.tab, pz.id);

/* A link from before worlds: the language or environment it named. */
function pzOldWorld(id) {
  const [, kind, rest] = id.split("~"), name = rest.replace(/^\d+-?/, "");
  const is = n => name && pzSlug(n) === name;
  const old = (kind === "language" ? pz.a?.design_worlds : pz.a?.environments)?.[parseInt(rest, 10)]?.name;
  const w = pz.d.worlds.find(x => kind === "language" ? is(x.language) : x.air.some(e => is(e.name)))
    || pz.d.worlds.find(x => old && (x.language === old || x.air.some(e => e.name === old)));
  return w?.id || "";
}

/* `walk`: the people being chosen for, one after another. */
function pdOpen(tab, id = "", { push = true, from = null, walk = null } = {}) {
  Object.assign(pz, { tab, id: id || "", ed: "", from, walk });
  syncUrl(push);
  pzDraw();
  window.scrollTo({ top: 0 });
}

/* From a breakdown or a panel, with a way back to where it was opened. */
function openLocation(lid, from = null) {
  _pdRoute = { tab: "locations", id: lid, from };
  return showView("wizard");
}

/* ---- loading ---- */

async function pzLoad() {
  const [d, a, refs, bible] = await Promise.all([api("/api/design"), api("/api/wizard/analysis").catch(() => null),
    api("/api/references").catch(() => []), api("/api/style-bible").catch(() => ({ text: "" }))]);
  const read = a && Object.keys(a).length ? a : null;
  Object.assign(pz, { d, a: read, refs: refs.filter(r => r.status !== "REJECTED"), bible });
  if (read) wizACacheSet(read);
  return d;
}
/* A read made in this browser that the studio has lost, for this same draft. */
async function pzRestoreRead() {
  const mine = wizACache();
  if (pz.a || !mine?.screenplay_sha256 || mine.screenplay_sha256 !== pz.d.script.sha256) return false;
  try { await api("/api/wizard/analysis", { method: "PUT", json: mine }); return true; }
  catch (err) { oops(err, "The read of the script wasn’t saved"); return false; }
}
async function pzRefresh({ band = true } = {}) {
  const turn = pz.turn;
  try { await pzLoad(); } catch (err) { return pzOops(err); }
  if (band) updateBand();
  if (turn === pz.turn && activeView === "wizard") pzDraw();
}

async function renderWizard() {
  const turn = ++pz.turn, late = () => turn !== pz.turn || activeView !== "wizard";
  clearTimeout(pz.timer);
  if (_pdRoute) { const r = _pdRoute; _pdRoute = null; Object.assign(pz, { from: null, ed: "" }, r); }
  else if (activeView !== "wizard" || !$("#pz")) Object.assign(pz, { tab: "overview", id: "", from: null, ed: "" });
  await pzLoad();
  if (late()) return;
  if (await pzRestoreRead()) await pzLoad();
  if (late()) return;
  if (pz.id.startsWith("~")) pz.id = pzOldWorld(pz.id);
  $("#main").innerHTML = `<section class="view pz" id="pz"></section>`;
  const host = $("#pz");
  host.addEventListener("click", pzClick);
  host.addEventListener("change", pzChange);
  host.addEventListener("input", pzInput);
  host.addEventListener("keydown", pzKey);
  host.addEventListener("submit", async e => {
    e.preventDefault();
    const add = pzVal("never");
    if (!add) return;
    await pzBan([...pz.d.prohibited, add], "Added");
    $('#pz [data-i="never"]')?.focus({ preventScroll: true });
  });
  Object.assign(MODAL_OPENERS, { "missing-pictures": pzMakeWindow, questions: () => pzQuestions(), "time-and-place": pzTimeWindow, color: pzColorWindow, "choose-from-renders": pzRenders, "try-cast": tlCastWindow, "try-location": tlPlaceWindow },
    Object.fromEntries(PZ_LOOKS.map(l => [`look-${l.k}`, () => pzPick(l.k)])));
  syncUrl(false);
  pzDraw();
  // The look needs the style documents; the rest of the page does not wait.
  await Promise.all([loadTextureStyles(), loadCinemaStyles(), loadRenderStyles().then(adoptHouseStyle), loadPlateShots(), loadProdPlates(),
    tlLoad().catch(pzOops)]);
  if (late()) return;
  pzDraw({ soft: true });
  tlPoll();
}

/* ---- drawing ---- */

/* What is typed into an open edit is kept until it is saved or cancelled,
   so leaving the page, or drawing it again, never loses it. */
const pzHere = () => `${pz.tab}/${pz.id}`;
const pzEdited = () => { delete pz.kept[pzHere()]; pz.ed = ""; };

/* `soft`: something finished in the background, so a box being typed in or
   an open edit is left alone and only the bar moves. */
function pzDraw({ soft = false } = {}) {
  const host = $("#pz");
  if (!host || !pz.d) return;
  const on = document.activeElement, typing = host.contains(on) && on.matches("textarea,input,select");
  if (soft && (pz.ed || typing)) {
    const bar = $(".pz-bar", host);
    if (bar) bar.outerHTML = pzBar();
    return pzPoll();
  }
  const kept = pz.kept[pzHere()];
  if (kept) pz.ed = kept.ed;
  const key = host.contains(on) ? [on.dataset.a, on.dataset.v, on.dataset.i] : null;
  const p = pz.d.phase;
  host.innerHTML = p === "ready" ? pzBar() + (pz.from ? `<div class="pz-from">${pzFrom()}</div>` : "") + pzBody()
    : { building: pzBuilding, first: pzFirst, noscript: pzNoScript }[p]();
  if (kept) for (const [i, v] of Object.entries(kept.vals)) { const x = $(`[data-i="${i}"]`, host); if (x) x.value = v; }
  if (key?.[0]) $$(`[data-a="${key[0]}"]`, host).find(x => x.dataset.v === key[1])?.focus({ preventScroll: true });
  else if (key?.[2]) $(`[data-i="${key[2]}"]`, host)?.focus({ preventScroll: true });
  const tabs = $(".pz-tabs", host), cur = tabs && $(".on", tabs);
  if (cur) tabs.scrollLeft = cur.offsetLeft - (tabs.clientWidth - cur.offsetWidth) / 2;
  pzPoll();
}
const pzFrom = () => `<button type="button" class="pz-b" data-a="back">${PZ_BACK}Back to ${esc(pz.from.label)}</button>`;

function pzBar() {
  const d = pz.d, n = d.missing.length, tab = (k, t, c = "") =>
    `<button type="button" class="pz-tab${pz.tab === k ? " on" : ""}"${pz.tab === k ? ` aria-current="page"` : ""} data-a="go" data-v="${k}">${t}${c === "" ? "" : ` <i class="ct">${c}</i>`}</button>`;
  return `<div class="pz-bar"><nav class="pz-tabs" aria-label="Production design">${tab("overview", "Overview")}${tab("look", "Look")}${
    tab("worlds", "Worlds", d.worlds.length)}${tab("cast", "Cast", d.cast.length)}${tab("locations", "Locations", d.places.locations.length)}${
    tab("art-bible", "Art Bible")}</nav><span class="pz-sp"></span>${pz.q.length
    ? `<span class="pz-mk" role="status"><i class="pz-ring s"></i>${pz.stop ? "Finishing this one" : `Making ${pz.run - pz.q.length + 1} of ${pz.run}${pzT("stop", "Stop")}`}</span>`
    : n && !pzStop() ? pzB("make", n === 1 ? "Make 1 missing picture" : `Make ${n} missing pictures`) : ""}</div>`;
}
function pzBody() {
  const one = { worlds: pzWorld, cast: pzCast, locations: pzPlace }[pz.tab];
  if (pz.id && one && !one(pz.id)) { pz.id = ""; syncUrl(false); }
  return { overview: pzOverview, look: pzLook, worlds: pz.id ? pzOneWorld : pzWorlds, cast: pz.id ? pzPerson : pzCastTab,
    locations: pz.id ? pzOnePlace : pzPlaces, "art-bible": pzBible }[pz.tab]();
}

/* A card's picture, or where that picture has got to. */
const pzQueued = id => pz.q.findIndex(x => x.id === id);
function pzPic(src, id, { cls = "", alt = "", empty = "No picture yet" } = {}) {
  if (src) return `<span class="pz-pic${cls}">${pzImg(src, alt)}</span>`;
  const at = id ? pzQueued(id) : -1;
  return `<span class="pz-pic none${cls}"><span class="pz-em">${at === 0 ? `<i class="pz-ring"></i>Making the picture` : at > 0 ? "In line" : empty}</span></span>`;
}
const pzSw = s => `background:${/^#[0-9a-f]{6}$/i.test(s.hex) ? s.hex : "#000"}`;
const pzRamp = w => rampOrder(w.swatches.filter(s => !s.proposed));
const pzStrip = w => pzRamp(w).length ? `<span class="pz-strip">${pzRamp(w).map(s => `<i style="${pzSw(s)}"></i>`).join("")}</span>` : "";
const pzWorldSub = w => [w.cast.length ? `${w.cast.length} in the cast` : "", w.locations ? pzPlural(w.locations, "location") : ""].filter(Boolean).join(", ");
const pzWorldCard = (w, long) => `<button type="button" class="pz-c" data-a="world" data-v="${w.id}">${pzPic(w.picture?.url, w.id)}${
  long ? `${pzStrip(w)}<b class="pz-tt">${esc(w.name)}</b><small>${esc(pzWorldSub(w))}</small><span class="pz-cl">${esc(w.description)}</span>`
    : `<b>${esc(w.name)}</b><small>${esc(pzWorldSub(w))}</small>`}</button>`;
const pzPersonCard = (c, role) => `<button type="button" class="pz-c face" data-a="person" data-v="${c.id}">${
  pzPic((c.pictures[0] || c.waiting[0])?.url, c.id)}<b>${esc(c.show)}</b>${role && c.subtitle ? `<small>${esc(pzCase(c.subtitle))}</small>` : ""}<small>${
  pzPlural(c.scenes, "scene")}</small>${!c.pictures.length && c.waiting.length ? `<small>Waiting for you</small>` : ""}</button>`;

/* Choosing for everyone who is waiting: from "Choose" on Overview, or from the
   "Waiting for you" filter. Each choice opens the next one still waiting. */
const pzWaits = c => c.waiting.length > 0 && !c.pictures.length;
const pzWalk = () => pz.tab === "cast" && pz.walk?.ids.includes(pz.id) ? pz.walk : null;
const pzWalkFrom = (ids, id, back) => pdOpen("cast", id, { walk: { ids, back } });
function pzWalkOn(id) {
  const w = pzWalk();
  if (!w || pz.id !== id || activeView !== "wizard") return;
  const i = w.ids.indexOf(id), rest = [...w.ids.slice(i + 1), ...w.ids.slice(0, i)];
  const next = rest.map(pzCast).find(c => c && pzWaits(c) && pzQueued(c.id) < 0);
  if (next) pdOpen("cast", next.id, { walk: w }); else pdOpen(w.back);
}

/* ---- Overview ---- */

function pzLeft() {
  const people = ids => ids.map(pzCast).filter(Boolean).sort((a, b) => b.scenes - a.scenes);
  const who = p => p.length > 3 ? `${p.length} of your cast` : pzList(p.map(pzShort));
  return pz.d.items.map(t => ({
    approve_look: () => ["Approve the look", "Every picture is drawn from it", "Review the look", "go", "look"],
    approve_worlds: () => ["Approve the worlds", `${pzPlural(pz.d.worlds.length, "world")}, made from your script`, "Review the worlds", "go", "worlds"],
    model: () => t.off ? ["Keys are off on this server", "Start it with .\\dev.bat --keys to use them", "Open Settings", "settings"]
      : [(t.needs && pz.d.capability[t.needs === "text" ? "narrative" : "image"].why) || "No model is connected",
         t.needs && !/connected$/.test(pz.d.capability[t.needs === "text" ? "narrative" : "image"].why) ? "Nothing new can be made until this is fixed" : "Nothing new can be made until one is", "Open Settings", "settings"],
    build: () => pz.d.older_read ? ["Your new draft hasn’t been read", "The world is finished from it. What’s made already is kept", "Read this draft", "reread"]
      : ["The world isn’t finished", t.why || "It stopped part way. What it made is kept", "Finish it", "finish"],
    choose: () => { const p = people(t.ids); return [`${who(p)} ${p.length === 1 ? "has a picture" : "have pictures"} to choose from`,
      "Nothing uses one until you choose", "Choose", "walk", p.map(c => c.id).join(" ")]; },
    cast: () => { const p = people(t.ids), s = p.length && pzShort(p[0]); return !p.length ? null
      : [`${who(p)} ${p.length === 1 ? "has" : "have"} no picture`, `${s} is in ${pzPlural(p[0].scenes, "scene")}`,
         p.length === 1 ? `Give ${s} a face` : `Start with ${s}`, "person", p[0].id]; },
    time: () => ["No time or place yet", "Every picture is drawn from it", "Set it", "time"],
    questions: () => [`${pzPlural(t.n, "question")} the script leaves open`, "Optional", "Answer", "questions"],
  })[t.k]?.()).filter(Boolean);
}
/* The start of someone's own words, ending on a whole one. */
const pzHeadline = t => { const w = t.split(/[.;·,]/)[0].trim(); return w.length > 48 ? w.slice(0, 48).replace(/\s+\S*$/, "") : w[0].toUpperCase() + w.slice(1); };
const pzLookNow = l => {
  const words = String(pz.d.answers[l.field] || "").trim(), st = styleFor(l.lib(), words);
  const ref = pz.refs.find(r => r.status === "APPROVED" && roleHead(r.role) === l.role);
  return { words, st, ref, name: st?.name || (words ? pzHeadline(words) : ref ? "Your pictures" : "Not set"),
    desc: st ? st.description || st.desc || "" : words, art: styleArt(st)?.src || (ref ? `/api/references/${ref.id}/image?size=md` : "") };
};
function pzOverview() {
  const d = pz.d, s = d.story, left = pzLeft(), ready = !d.left && !pz.q.length, open = d.gate.can_break_down, later = d.questions.filter(q => q.later && !q.answer).length;
  const row = (k, v, a) => `<div><dt>${k}</dt><dd><span${v ? "" : ` class="pz-dim"`}>${esc(v || "Not set")}</span> ${pzT(a, "Edit", { label: `Edit ${k.toLowerCase()}` })}</dd></div>`;
  const places = d.places.locations.slice().sort((a, b) => !!b.picture - !!a.picture || b.scenes - a.scenes).slice(0, 4);
  const sec = (k, h, n, body) => `<section class="pz-s"><button type="button" class="pz-sh" data-a="go" data-v="${k}"><h2>${h}</h2>${
    n === "" ? "" : `<span class="pz-dim">${n}</span>`}<span class="pz-sp"></span><span class="pz-t">Open</span></button>${body}</section>`;
  const pals = d.worlds.filter(w => pzRamp(w).length).slice(0, 4);
  return `<div class="pz-m"><section class="pz-lead"><div class="pz-story"><p class="pz-log">${esc(d.logline)}</p><dl>${
    row("Time and place", s.stated ? [s.period, s.place].filter(Boolean).join(", ") : "", "time")}${row("Tone", [s.film_type, s.tone].filter(Boolean).map((x, i, a) => i < a.length - 1 ? x.trim().replace(/\.+$/, "") : x).join(". "), "time")}${
    later ? `<div><dt>Questions</dt><dd><span>${later} for later</span> ${pzT("questions", "Answer")}</dd></div>` : ""}</dl></div>
    <div class="pz-todo"><div class="pz-h"><h2>${ready ? "Ready for scenes" : "What’s left"}</h2><span class="pz-dim">${d.left || ""}</span><span class="pz-sp"></span>${
      open ? `<button type="button" class="pz-b${d.left ? "" : " main"}" data-a="scenes">Go to Scene Breakdowns ${PZ_ARROW}</button>` : ""}</div>${
      left.map(([t, sub, b, a, v], i) => `<div class="pz-tr"><div><b>${esc(t)}</b><p>${esc(sub)}</p></div>${pzB(a, b, { v: v || "", c: i || !d.left ? "" : "main" })}</div>`).join("")}</div></section>
    ${sec("look", "Look", "", `<div class="pz-look">${PZ_LOOKS.map(l => { const n = pzLookNow(l); return `<button type="button" class="pz-c" data-a="go" data-v="look">${
      pzPic(n.art, "", { empty: "" })}<small>${l.h}</small><b>${esc(n.name)}</b></button>`; }).join("")}<button type="button" class="pz-c pz-pl" data-a="color"><span class="pz-pals">${
      pals.map(w => `<span class="pz-pr">${pzStrip(w)}<em>${esc(w.name)}</em></span>`).join("") || `<span class="pz-pic none"><span class="pz-em">No colors yet</span></span>`}</span><small>Color</small><b>One palette per world</b></button></div>`)}
    ${sec("worlds", "Worlds", d.worlds.length, `<div class="pz-g4">${d.worlds.map(w => pzWorldCard(w)).join("")}</div>`)}
    ${sec("cast", "Cast", d.cast.length, `<div class="pz-g6">${d.cast.map(c => pzPersonCard(c)).join("")}</div>`)}
    ${sec("locations", "Locations", d.places.locations.length, `<div class="pz-g4">${places.map(l => `<button type="button" class="pz-c" data-a="place" data-v="${l.id}">${
      pzPic(pzPlacePic(l))}<b>${esc(l.name)}</b><small>${pzPlural(l.scenes, "scene")}${l.set_up ? "" : ", not set up yet"}</small></button>`).join("")}</div>`)}
    <div class="pz-ac pz-end">${pzT("rerun", "Re-run production design", { off: d.older_read })}${pzT("reread", d.older_read ? "Read this draft" : "Read the script again")}${d.older_read ? `<span class="pz-dim">Your new draft hasn’t been read. Read it before you re-run</span>` : ""}</div></div>`;
}

/* The user agrees to the look, and to the worlds, before a scene is broken
   down (rule 1). Asked once; changing either later does not ask again. */
const PZ_ASK = { look: ["Is this the look of your show?", "Every picture is drawn from it. You can still change it later."],
  worlds: ["Are these the worlds of your show?", "Each one gives its people and places a shared look. You can still change them later."] };
const pzApprove = k => pz.d.items.some(x => x.k === `approve_${k}`)
  ? `<section class="pz-ap"><div><h2>${PZ_ASK[k][0]}</h2><p>${PZ_ASK[k][1]}</p></div>${pzB("approve", `Approve the ${k}`, { v: k, c: "main" })}</section>` : "";

/* ---- Look ---- */

const pzSub = (text, h2, h3) => {
  const lines = String(text || "").split("\n"), out = [];
  let a = "", b = "";
  for (const l of lines) {
    if (/^##\s/.test(l)) { a = l.slice(3).trim(); b = ""; }
    else if (/^###\s/.test(l)) b = l.slice(4).trim();
    else if (a === h2 && (!h3 || b.toLowerCase() === h3) && /^\s*[-*]\s/.test(l)) out.push(l.replace(/^\s*[-*]\s+/, "").replace(/\*\*/g, ""));
  }
  return out;
};
function pzLook() {
  const t = pz.bible?.text, rule = (c, h, it) => `<div class="pz-rule"><h3 class="${c}">${h}</h3>${it.length
    ? `<ul>${it.slice(0, 8).map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : `<p class="pz-dim">Nothing yet</p>`}</div>`;
  const own = (k, h) => `<div class="pz-rule"><h3>${h}</h3><p class="${pz.d.answers[k] ? "pz-body" : "pz-dim"}">${esc(pz.d.answers[k] || "Nothing yet")}</p>${pzT("words", "Edit", { v: k, label: `Edit ${h.toLowerCase()}` })}</div>`;
  return `<div class="pz-m">${pzApprove("look")}<div class="pz-g3 lk3">${PZ_LOOKS.map(l => { const n = pzLookNow(l), s = pz.suggest[l.k]; return `<section class="pz-c">${pzPic(n.art, "", { alt: n.name, empty: "Not set" })}<p class="pz-dim">${l.h}</p><h2>${esc(n.name)}</h2><p class="pz-body">${esc(n.desc)}</p>${
      n.words || !s ? "" : `<p class="pz-body"><b>${esc(s.name)}</b> fits the script. ${esc(s.why || "")}</p>${pzB("suggested", `Use ${s.name}`, { v: l.k, c: "main" })}`}${pzB("pick", n.words ? "Change" : "Choose", { v: l.k, label: `${n.words ? "Change" : "Choose"} ${l.h.toLowerCase()}` })}</section>`; }).join("")}</div>
    ${PZ_LOOKS.some(l => !pzLookNow(l).words && !pz.suggest[l.k]) && pz.d.has_read ? `<div class="pz-ac">${pzB("suggest", "Suggest a look from the script", { off: !!pzStop("narrative", { bible: false }) || pz.busy.suggest })}${pzWhy(pzStop("narrative", { bible: false }))}</div>` : ""}
    <section class="pz-s">${pzHead("Rules for every picture", `<span class="pz-sp"></span>${pzT("go", "Edit in the Art Bible", { v: "art-bible" })}`)}<div class="pz-g3">${
      rule("pz-yes", "Required", pzSub(t, "Rendering Language", "required"))}${rule("pz-no", "Avoid", pzSub(t, "Rendering Language", "avoid"))}${rule("", "Lighting", pzSub(t, "Lighting Language"))}${own("never", "Never")}${own("notes", "Standing notes")}</div></section>
    ${pzTry()}</div>`;
}
/* ---- Try the look: one cast member or one location, never both. The box
   decides what is paid for; each test below names its own subject. ---- */

const TL_DOWN = `<svg width="16" height="10" viewBox="0 0 16 10" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M1 1l7 7 7-7"/></svg>`;
const TL_TICK = `<svg width="16" height="13" viewBox="0 0 16 13" fill="none" stroke="currentColor" stroke-width="3" aria-hidden="true"><path d="M1.5 6.5l4.5 4.5 8.5-9.5"/></svg>`;
const TL_KIND = { CHARACTER: "Character", VEHICLE: "Vehicle", PROP: "Prop" };
const tlSrc = (p, size = "md") => `${p.url}${size ? `&size=${size}` : ""}`;
const tlOwn = n => n + (/s$/.test(n) ? "’" : "’s");
const tlWhen = iso => {
  const d = new Date(iso), now = new Date();
  if (isNaN(d)) return "";
  const at = d.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" });
  const day = back => new Date(now.getFullYear(), now.getMonth(), now.getDate() - back).toDateString();
  return d.toDateString() === day(0) ? `Today, ${at}` : d.toDateString() === day(1) ? `Yesterday, ${at}`
    : `${d.toLocaleDateString("en-US", { month: "long", day: "numeric", ...(d.getFullYear() === now.getFullYear() ? {} : { year: "numeric" }) })}, ${at}`;
};
const tlTest = id => pz.tl.tests.find(t => t.id === id);
const tlBusy = () => pz.tl.tests.find(t => t.pictures.some(p => p.status === "rendering"));
const tlPlaces = () => pz.d.places.locations.slice().sort((a, b) => !!b.picture - !!a.picture || b.scenes - a.scenes);

/* What is chosen. The user's last choice, or the one with most to go on. */
function tlNow() {
  const kind = uiGet("tlKind", "cast"), cast = kind === "cast";
  const who = pzCast(uiGet("tlCast", "")) || pz.d.cast.find(c => c.kind === "CHARACTER" && c.pictures.length) || pz.d.cast[0];
  const l = pzPlace(uiGet("tlPlace", "")) || tlPlaces()[0], all = pz.tl.models, saved = uiGet("tlModels", null);
  let on = all.filter(m => saved ? saved.includes(m.id) : m.default);
  if (saved?.length && !on.length) on = all.filter(m => m.default);
  const x = cast ? who : l;
  return { cast, on, id: x?.id || "", none: !x,
    name: !x ? (cast ? "Nobody in the cast yet" : "No locations yet") : cast ? who.show : l.name,
    short: x && cast ? pzShort(who) : l?.name || "", person: cast && who?.kind === "CHARACTER",
    pic: !x ? "" : cast ? who.pictures[0]?.url || "" : pzPlacePic(l),
    sub: !x ? "" : `${cast ? `${TL_KIND[who.kind] || "Character"}, ` : ""}${pzPlural(x.scenes, "scene")}`,
    bare: !x || (cast ? !(who.pictures.length || who.description || who.subtitle || who.traits.length) : !(l.scenes || l.set_up || l.picture)),
    thin: !!x && !cast && !l.picture && !l.set_up };
}
/* The button, the line under it and the notes. Only the first reason it is
   off is said. */
function tlSays(c) {
  const busy = tlBusy(), cap = pz.d.capability, open = [c.cast ? "person" : "place", c.id], notes = [];
  const off = (cost, fix) => ({ off: true, cost, fix, busy, notes });
  if (!pz.tl.models.length) return cap.keys_suppressed ? off("Keys are off on this server.")
    : off(`${cap.image.why || "No image model is connected"}.`, ["settings", "", "Open Settings"]);
  if (!pz.d.bible.saved) return off("The Art Bible comes first. Every picture is drawn from it.", ["go", "art-bible", "Open the Art Bible"]);
  if (busy || pz.tl.sending) return off("You can leave this page. Finished pictures are kept.");
  if (c.bare) {
    if (!c.none) notes.push([`Nothing describes ${c.short} yet.`, "", open, `Describe ${c.short}`]);
    return off("There is nothing to draw from yet.");
  }
  if (c.cast && !c.pic) notes.push([`${c.short} has no picture yet.`, c.person ? "Each picture will have a different face." : "Each picture will look different.", open, "Add a picture"]);
  if (c.thin) notes.push([`${c.name} has no picture or description yet.`, "Only its scenes in the script will be used.", open, "Set it up"]);
  if (c.pic) c.on.filter(m => !m.pictures).forEach(m => notes.push([`${m.label} can’t be shown pictures.`, `Its picture may not match ${c.short}.`]));
  return c.on.length ? { off: false, cost: "Every picture is charged to the account you connected.", notes } : off("Choose at least one image model.");
}
const tlAsk = t => `<div class="tl-ask" role="alert"><span>Delete the test of ${esc(t.name)} and its ${t.pictures.length === 1 ? "picture" : `${t.pictures.length} pictures`}?</span>${
  pzB("tl-del", "Delete", { v: t.id })}${pzB("tl-keep", "Keep it", { v: t.id })}</div>`;

function tlPicture(t, p, i) {
  const same = t.pictures.slice(0, i + 1).filter(x => x.provider === p.provider).length, v = `${t.id}|${p.n}`;
  const m = pz.tl.models.find(x => x.id === p.provider), busy = tlBusy();
  const who = t.kind === "cast" && pzCast(t.subject) ? pzShort(pzCast(t.subject)) : t.name;
  const note = pz.tl.models.length && !p.live ? "Not connected now" : !p.saw_references ? `Made without ${tlOwn(who)} pictures` : same > 1 ? `Picture ${same}` : "";
  const f = { ready: `<button type="button" data-a="tl-zoom" data-v="${v}" aria-label="Full size: ${esc(t.name)}, ${esc(p.label)}">${pzImg(tlSrc(p), `${t.name}, ${p.label}`)}</button>`,
    rendering: `<span class="pz-em" role="status"><i class="pz-ring"></i>Rendering</span>`,
    failed: `<span class="pz-em" role="alert"><b>That didn’t render</b><span>${esc(p.reason)}</span>${p.live && t.there && !t.earlier_look ? pzB("tl-retry", "Try again", { v, label: `Try again with ${p.label}` }) : ""}</span>` }[p.status];
  return `<article class="tl-c"><span class="tl-f${p.status === "ready" ? "" : p.status === "failed" ? " none bad" : " none"}">${f}</span>
    <div class="tl-n"><b>${esc(p.label)}</b>${m?.default ? `<span>Default</span>` : ""}</div>${note ? `<small>${esc(note)}</small>` : ""}${
    p.status === "ready" && p.live ? `<div class="tl-ac">${m?.default ? "" : pzT("tl-default", "Make default", { v: p.provider, label: `Make ${p.label} the default` })}${
      t.earlier_look || !t.there || busy || pz.tl.sending ? "" : pzT("tl-more", "Render another", { v: `${t.id}|${p.provider}`, label: `Render another with ${p.label}` })}</div>` : ""}</article>`;
}
function tlResults() {
  const all = pz.tl.tests, last = all[0], t = tlTest(pz.tl.open) || last, rest = all.slice(1), shown = pz.tl.all ? rest : rest.slice(0, 3);
  if (!last) return `<div class="tl-res"><div class="tl-empty"><b>No tests yet</b><span>Your pictures appear here, side by side.</span></div></div>`;
  const asking = pz.tl.ask === t.id && pz.tl.askAt !== "row", busy = t.pictures.some(p => p.status === "rendering");
  return `<div class="tl-res"><div class="tl-rh"><div><h3>${esc(t.name)}</h3><span class="pz-dim">${tlWhen(t.created_at)}</span></div>${
      t.earlier_look ? `<span class="tl-tag">Made with an earlier look</span>` : ""}<span class="pz-sp"></span>${asking ? tlAsk(t) : `${
      t !== last ? pzT("tl-back", "Back to the latest test") : ""}${t.earlier_look && t.there ? pzB("tl-again", "Set up this test again", { v: t.id }) : ""}${
      busy ? "" : pzT("tl-ask", "Delete test", { v: t.id, label: `Delete the test of ${t.name}` })}`}</div>
    <div class="tl-g ${t.portrait ? "port p" : "l"}${Math.min(t.pictures.length, 6)}">${t.pictures.map((p, i) => tlPicture(t, p, i)).join("")}</div></div>
    ${rest.length ? `<section class="pz-s tl-old"><h3>Earlier tests<span>${rest.length}</span></h3><div>${shown.map(o => {
      const on = o.id === pz.tl.open;
      return `<div class="tl-r${on ? " on" : ""}">${pz.tl.ask === o.id && pz.tl.askAt === "row" ? tlAsk(o) : `<button type="button" data-a="tl-open" data-v="${o.id}" aria-pressed="${on}" aria-label="Look at ${esc(o.name)}, ${tlWhen(o.created_at)}"><span><b>${esc(o.name)}</b><small>${
        tlWhen(o.created_at)}, ${pzPlural(o.pictures.length, "picture")}</small></span><span class="tl-ths">${o.pictures.filter(p => p.status === "ready").slice(0, 4).map(p => `<span class="tl-tn">${pzImg(tlSrc(p, "thumb"))}</span>`).join("")}</span>${
        o.earlier_look ? `<span class="tl-tag">Earlier look</span>` : ""}</button>${pzT("tl-ask-row", "Delete", { v: o.id, label: `Delete the test of ${o.name}, ${tlWhen(o.created_at)}` })}`}</div>`; }).join("")}</div>${
      rest.length > shown.length ? pzT("tl-all", `Show all ${rest.length}`) : ""}</section>` : ""}`;
}
function pzTry() {
  const T = pz.tl, head = `<div class="pz-sh st"><h2>Try the look</h2><p class="pz-dim tl-sub">See one cast member or one location in this look before you pay for panels.</p></div>`;
  if (!T.loaded) return `<section class="pz-s tl">${head}</section>`;
  const c = tlNow(), s = tlSays(c), has = T.models.length > 0, n = c.on.length;
  const text = s.busy ? `Rendering, ${s.busy.pictures.filter(p => p.status === "ready").length} of ${s.busy.pictures.length} ready` : T.sending ? "Rendering" : n ? `Render ${pzPlural(n, "picture")}` : "Render";
  return `<section class="pz-s tl">${head}
    <div class="tl-box"><section><h3 class="tl-h">What to test</h3><div class="tl-seg" role="group" aria-label="What to test">${[["cast", "Cast member"], ["location", "Location"]].map(([k, h]) =>
      `<button type="button" class="${(k === "cast") === c.cast ? "on" : ""}" aria-pressed="${(k === "cast") === c.cast}" data-a="tl-kind" data-v="${k}">${h}</button>`).join("")}</div>
      <button type="button" class="tl-pk" data-a="tl-pick" data-v="" aria-haspopup="dialog" aria-label="${esc(c.name)}. Choose another ${c.cast ? "cast member" : "location"}"${c.none ? " disabled" : ""}><span class="tl-tn${c.pic ? "" : " none"}">${c.pic ? pzImg(c.pic) : ""}</span><span><b>${esc(c.name)}</b><small>${esc(c.sub)}</small></span>${TL_DOWN}</button></section>
    <section><h3 class="tl-h">Image models${has ? `<span>Each one makes one picture</span>` : ""}</h3>${has ? `<button type="button" class="tl-mb" data-a="tl-fold" data-v="" aria-expanded="${!!T.mo}"><span><b>${n ? pzPlural(n, "model") : "None chosen"}</b><small>${esc(n ? pzList(c.on.map(m => m.label)) : "Choose at least one")}</small></span>${TL_DOWN}</button>
      <div class="tl-ms${T.mo ? " mo" : ""}" role="group" aria-label="Image models">${T.models.map(m => { const on = c.on.includes(m), sub = m.default ? "Default" : m.pictures ? "" : "Can’t be shown pictures";
        return `<button type="button" class="tl-m${on ? " on" : ""}" role="checkbox" aria-checked="${on}" data-a="tl-model" data-v="${esc(m.id)}"><i>${TL_TICK}</i><b>${esc(m.label)}</b>${sub ? `<small>${sub}</small>` : ""}</button>`; }).join("")}</div>`
      : `<p class="tl-no">${pz.d.capability.keys_suppressed ? "Hidden on this server" : "None connected"}</p>`}</section>
    <section class="tl-go">${s.fix ? pzB(s.fix[0], s.fix[2], { v: s.fix[1], c: "main" }) : ""}${pzB("try", text, { c: s.fix ? "" : "main", off: s.off })}<p>${s.cost}</p></section>${
    s.notes.length ? `<div class="tl-ft" role="status">${s.notes.map(([b, t, go, l]) => `<p><b>${esc(b)}</b> ${esc(t)}${go ? pzT(go[0], l, { v: go[1] }) : ""}</p>`).join("")}</div>` : ""}</div>
    ${tlResults()}</section>`;
}
/* Only this section, so a picture that lands never disturbs the rest. */
function tlDraw(focus = "") {
  const was = $("#pz .tl");
  if (!was) return;
  const on = document.activeElement, key = was.contains(on) ? [on.dataset.a, on.dataset.v] : null;
  was.outerHTML = pzTry();
  const now = $("#pz .tl");
  (focus ? $(focus, now) : key && $$(`[data-a="${key[0]}"]`, now).find(x => x.dataset.v === key[1] && !x.disabled))?.focus({ preventScroll: true });
}
async function tlLoad() {
  const d = await api("/api/look-tests"), same = JSON.stringify(d) === pz.tl.seen;
  Object.assign(pz.tl, d, { loaded: true, seen: JSON.stringify(d) });
  return !same;
}
async function tlRefresh(focus = "") {
  try { await tlLoad(); } catch (err) { pzOops(err); }
  tlDraw(focus);
  tlPoll();
}
function tlPoll() {
  clearTimeout(pz.tl.timer);
  if (!tlBusy()) return;
  const turn = pz.turn;
  pz.tl.timer = setTimeout(async () => {
    if (turn !== pz.turn || activeView !== "wizard") return;
    try { if (await tlLoad()) tlDraw(); } catch { /* asked again in a moment */ }
    tlPoll();
  }, 2000);
}
const tlShow = block => $("#pz .tl-res")?.scrollIntoView({ block, behavior: matchMedia("(prefers-reduced-motion:reduce)").matches ? "auto" : "smooth" });
/* A press that spends: the button is off before the request leaves. */
async function tlSpend(send) {
  if (pz.tl.sending) return false;
  pz.tl.sending = true; tlDraw();
  let ok = true;
  try { await send(); } catch (err) { ok = false; pzOops(err); }
  pz.tl.sending = false;
  await tlRefresh();
  return ok;
}
const tlChose = (kind, id) => { uiSet("tlKind", kind); uiSet(kind === "cast" ? "tlCast" : "tlPlace", id); };
const tlBack = () => tlDraw("[data-a=tl-pick]");

function tlCastWindow() {
  const c = tlNow(), sel = c.cast ? c.id : "";
  return pzWindow("try-cast", "Choose a cast member", `${pzTop("Choose a cast member")}<div class="pz-wb">${[["CHARACTER", "People"], ["VEHICLE", "Vehicles"], ["PROP", "Props"]].map(([k, h]) => {
    const it = pz.d.cast.filter(x => x.kind === k);
    return it.length ? `<h3 class="tl-lh">${h}</h3><div class="tl-cg">${it.map(x => `<button type="button" class="tl-cc${x.id === sel ? " on" : ""}" aria-pressed="${x.id === sel}" data-id="${x.id}"><span class="tl-tn${x.pictures.length ? "" : " none"}">${
      x.pictures.length ? pzImg(x.pictures[0].url) : "No picture yet"}</span><b>${esc(x.show)}</b></button>`).join("")}</div>` : ""; }).join("")}</div>`, (box, close) => {
    box.onclick = e => { const b = e.target.closest("[data-id]"); if (b) { tlChose("cast", b.dataset.id); close(); } };
  }, { size: "tl-win" }).then(tlBack);
}
function tlPlaceWindow() {
  const c = tlNow(), sel = c.cast ? "" : c.id;
  return pzWindow("try-location", "Choose a location", `${pzTop("Choose a location")}<div class="pz-wb"><input class="pz-in" data-first type="search" placeholder="Find a location" aria-label="Find a location"><p class="pz-dim" role="status"></p><div class="tl-ls"></div></div>`, (box, close) => {
    const draw = () => {
      const f = $("input", box).value.trim().toLowerCase();
      const it = tlPlaces().filter(l => !f || [l.name, ...l.headings.flatMap(h => [h.name, h.heading])].some(n => n.toLowerCase().includes(f)));
      $("[role=status]", box).textContent = it.length ? pzPlural(it.length, "location") : "No location by that name.";
      $(".tl-ls", box).innerHTML = it.map(l => { const also = l.headings.map(h => h.name).filter(n => n !== l.name);
        return `<button type="button" class="tl-lo${l.id === sel ? " on" : ""}" aria-pressed="${l.id === sel}" data-id="${l.id}"><span class="tl-tn${l.picture ? "" : " none"}">${l.picture ? pzImg(pzPlacePic(l)) : ""}</span><span><b>${esc(l.name)}</b>${
          also.length ? `<small>Also ${esc(also.join(", "))}</small>` : ""}</span><span>${pzPlural(l.scenes, "scene")}</span></button>`; }).join("");
    };
    $("input", box).oninput = draw; draw();
    box.onclick = e => { const b = e.target.closest("[data-id]"); if (b) { tlChose("location", b.dataset.id); close(); } };
  }, { size: "tl-win" }).then(tlBack);
}

/* ---- Worlds ---- */

const pzWorlds = () => `<div class="pz-m">${pzApprove("worlds")}<div class="pz-g3 big">${pz.d.worlds.map(w => `<div class="pz-wc">${pzWorldCard(w, true)}</div>`).join("")
  }<button type="button" class="pz-add" data-a="add-world">Add a world</button></div></div>`;

const pzCrumb = (all, tab, rows, noAt) => {
  const i = rows.findIndex(x => x.id === pz.id), at = n => rows[(i + n + rows.length) % rows.length].id;
  return `<div class="pz-cr">${pzT("go", all, { v: tab })}<span class="pz-sp"></span>${noAt ? "" : `<span class="pz-dim">${i + 1} of ${rows.length}</span>`}${
    pzB("item", "Previous", { v: at(-1), c: "sm" })}${pzB("item", "Next", { v: at(1), c: "sm" })}</div>`;
};
const pzUl = (items, none) => items.length ? `<ul>${items.map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : `<p class="pz-dim">${none}</p>`;
const pzEdBox = (i, h, v, rows = 4, ph = "") => `<label>${h}<textarea class="pz-ta" rows="${rows}" data-i="${i}" placeholder="${esc(ph)}">${esc(v)}</textarea></label>`;

function pzOneWorld() {
  const w = pzWorld(pz.id), cast = w.cast.map(pzCast).filter(Boolean), at = pzQueued(w.id), stop = pzStop();
  const places = pz.d.places.locations.filter(l => l.world === w.id).sort((a, b) => b.scenes - a.scenes);
  const words = pzStop("narrative"), fail = pz.fail[w.id], prop = w.swatches.filter(s => s.proposed).length;
  const card = w.cards[0], pick = p => w.picture?.key === p.key;
  const pic = w.picture && at < 0 ? `<button type="button" class="pz-pic pz-zoom" data-a="zoom-world" data-v="${w.id}" aria-label="View larger">${pzImg(w.picture.url, w.name)}</button>`
    : `<span class="pz-pic none${fail ? " bad" : ""}"${fail ? ` role="alert"` : ""}><span class="pz-em">${at === 0 ? `<i class="pz-ring"></i>Making the picture` : at > 0 ? "In line"
      : `<b>${fail ? "That didn’t render" : "No picture yet"}</b>${fail ? `<span>${esc(fail)}</span>` : ""}${pzB("draw", fail ? "Try again" : "Render a picture", { v: w.id, c: "main", off: !!stop })}${pzWhy(stop)}`}</span></span>`;
  const facts = pz.ed === "world" ? pzWorldEdit(w) : "";
  return `<div class="pz-m">${pzCrumb("All worlds", "worlds", pz.d.worlds)}
    ${w.proposed.length ? `<div class="pz-lk wide"><span>Found in the script after the first read</span><span class="pz-ac">${pzB("confirm", "Keep it", { v: w.id })}${pzT("delete-world", "Remove it", { v: w.id })}</span></div>` : ""}
    <section class="pz-hero">${pic}<div><h1 class="pz-big">${esc(w.name)}</h1>${pz.ed === "world" ? "" : `<p class="pz-body">${esc(w.description)}</p>${pzT("edit", "Edit", { v: "world" })}`}
    ${w.same_as ? `<div class="pz-ac"><span class="pz-dim">Looks like ${esc(w.same_as)}</span>${pzT("merge", `Merge into ${w.same_as}`, { v: `${w.id}|${w.same_as}` })}${pzT("own", "Keep it separate", { v: w.id })}</div>` : ""}
    ${!w.covered && pz.d.bible.saved && !w.same_as && w.picture ? pzT("cover", "Add to the Art Bible", { v: w.id }) : ""}
    ${w.picture && at < 0 && !stop && w.covered ? pzT("draw", card?.state === "outdated" ? "Render it again, its rules have changed" : "Render another picture", { v: w.id }) : ""}
    ${w.cards.some(c => c.previous) ? w.cards.filter(c => c.previous).map(c => pzT("previous", w.cards.length > 1 ? `Previous picture of ${c.name}` : "Previous picture", { v: `${c.kind}|${c.name}` })).join("") : ""}</div></section>
    ${facts || `<div class="pz-g4 facts"><section><h3>How it’s built</h3>${pzUl(w.build, "Not written yet")}${w.build.length || w.covered ? "" : pzB("cover", pz.busy["cover" + w.id] ? "Writing" : "Write it from the script", { v: w.id, c: "sm", off: !!words || pz.busy["cover" + w.id] }) + pzWhy(words)}</section>
    <section><h3>Color and material</h3>${pzRamp(w).length ? `<ul class="pz-sws">${pzRamp(w).map(s => `<li><i style="${pzSw(s)}"></i>${esc(pzCase(s.name) || s.hex)}</li>`).join("")}</ul>` : `<p class="pz-dim">No colors yet</p>`}${
      prop ? pzB("review", `Review ${pzPlural(prop, "suggested color")}`, { v: w.id, c: "sm" }) : pzRamp(w).length ? "" : pzB("scan", pz.busy.scan ? "Reading" : "Suggest colors", { v: w.id, c: "sm", off: !!words || !w.language || pz.busy.scan }) + pzWhy(words)}${
      w.materials.length ? pzUl(w.materials.slice(0, 6), "") : ""}</section>
    <section><h3>Light and air</h3>${w.air.length ? w.air.map(e => `${w.air.length > 1 ? `<h4>${esc(e.name)}</h4>` : ""}<p>${esc(e.text)}</p>`).join("") : `<p class="pz-dim">Not written yet</p>${pzB("edit", "Add", { v: "world", c: "sm" })}`}</section>
    <section><h3>Must exclude</h3>${pzUl(w.exclude, "Nothing yet")}${w.exclude.length ? "" : pzB("edit", "Add", { v: "world", c: "sm", label: "Add something to exclude" })}</section></div>`}
    ${w.pictures.length ? `<section class="pz-s">${pzHead("Pictures")}<div class="pz-g4">${w.pictures.map(p => `<div class="pz-c"><span class="pz-pic">${pzImg(p.url, p.name)}</span><b>${esc(p.name)}</b>${
      pick(p) ? `<span class="pz-key">${PZ_STAR}Key image</span>` : pzT("main-world", "Make key image", { v: p.key, c: "l" })}</div>`).join("")}</div></section>` : ""}
    ${cast.length ? `<section class="pz-s">${pzHead("Who belongs here")}<div class="pz-g6 g8">${cast.map(c => pzPersonCard(c)).join("")}</div></section>` : ""}
    ${places.length ? `<section class="pz-s">${pzHead("Locations")}<ul class="pz-pls">${places.slice(0, 12).map(l => `<li>${pzT("place", l.name, { v: l.id })}<em>${pzPlural(l.scenes, "scene")}</em></li>`).join("")}</ul>${
      places.length > 12 ? pzT("go", `All ${places.length} locations`, { v: "locations", c: "l" }) : ""}</section>` : ""}</div>`;
}
function pzWorldEdit(w) {
  const others = pz.d.worlds.filter(x => x.id !== w.id), stop = pzStop("narrative"), on = pzRamp(w).length;
  return `<div class="pz-edit"><div class="pz-g2">
    <label>Name<input class="pz-in" data-i="w-name" value="${esc(w.name)}"></label>
    <label>Words that point to it in the script<input class="pz-in" data-i="w-keys" value="${esc(w.keywords.join(", "))}">${w.language ? pzT("derive", "Find them in the script", { v: w.language }) : ""}</label>
    ${pzEdBox("w-desc", "Description", w.description, 6)}
    ${w.covered && w.language ? pzEdBox("w-build", "How it’s built, one per line", w.build.join("\n"), 6) : ""}
    ${w.covered && w.language ? pzEdBox("w-no", "Must exclude, one per line", w.exclude.join("\n"), 6) : ""}
    ${w.air.map((e, i) => pzEdBox(`w-air-${i}`, w.air.length > 1 ? `Light and air: ${esc(e.name)}` : "Light and air", e.text, 6)).join("") || pzEdBox("w-air-new", "Light and air", "", 6)}</div>
    <div class="pz-ac">${pzB("save-world", "Save", { v: w.id, c: "main" })}${pzB("cancel", "Cancel")}</div>
    <div class="pz-g2 pz-more"><section><h3>Colors</h3><div class="pz-ac">${pzT("add-color", "Add a color", { v: w.language })}${on ? pzT("colors", "Edit the colors", { v: w.id }) : ""}${
      stop || !w.language ? "" : pzT("scan", "Suggest colors", { v: w.id }) + pzT("deep", "Look deeper", { v: w.id })}</div></section>
    <section><h3>This world</h3><div class="pz-ac">${w.air.length ? pzT("add-air", "Add another place type", { v: w.id }) : ""}${
      w.language && others.some(x => x.language) ? `<select class="pz-sel pz-pickw" data-i="merge-into" aria-label="Merge into another world"><option value="">Merge into</option>${others.filter(x => x.language).map(x => `<option value="${esc(x.language)}">${esc(x.name)}</option>`).join("")}</select>` : ""}${
      w.air.filter(() => w.language || w.air.length > 1).map(e => `<select class="pz-sel pz-pickw" data-i="move-air" data-name="${esc(e.name)}" aria-label="Move ${esc(e.name)} to another world"><option value="">Move ${esc(e.name)} to</option>${others.map(x => `<option value="${x.id}">${esc(x.name)}</option>`).join("")}<option value="*">A world of its own</option></select>`).join("")}${
      pzT("delete-world", "Delete this world", { v: w.id })}</div></section></div></div>`;
}

/* ---- Cast ---- */

function pzCastTab() {
  const all = pz.d.cast, wait = all.filter(pzWaits), none = all.filter(c => !c.pictures.length && !c.waiting.length), is = k => all.filter(c => c.kind === k);
  const kinds = [["all", "Everyone", all], ["wait", "Waiting for you", wait], ["none", "No picture", none], ["CHARACTER", "People", is("CHARACTER")], ["VEHICLE", "Vehicles", is("VEHICLE")], ["PROP", "Props", is("PROP")]]
    .filter(k => k[2].length || k[0] === pz.filt);
  const rows = kinds.find(k => k[0] === pz.filt)?.[2] || all, un = pz.d.uncast;
  const groups = [["CHARACTER", "People"], ["VEHICLE", "Vehicles"], ["PROP", "Props"]].map(([k, h]) => ({ k, h, it: un.filter(u => u.kind === k) })).filter(g => g.it.length);
  return `<div class="pz-m"><div class="pz-chs" role="group" aria-label="Show">${kinds.map(([k, h, r]) =>
      `<button type="button" class="pz-ch${pz.filt === k ? " on" : ""}" aria-pressed="${pz.filt === k}" data-a="filt" data-v="${k}">${h} <i class="ct">${r.length}</i></button>`).join("")}</div>
    ${rows.length ? "" : `<p class="pz-body">${!all.length ? "Nobody in the cast yet." : pz.filt === "wait" ? "Nobody is waiting for you to choose." : pz.filt === "none" ? "Everyone has a picture." : "Nobody here yet."}</p>`}<div class="pz-g6">${rows.map(c => pzPersonCard(c, true)).join("")}</div>
    ${groups.length ? `<section class="pz-s">${pzHead("In the script, not in the cast", `<span class="pz-dim">${un.length}</span>`)}<div class="pz-g3 un">${groups.map(g => `<div><div class="pz-h"><h3>${g.h}</h3><span class="pz-sp"></span>${
      g.it.length > 1 ? pzT("cast-all", `Add all ${g.it.length}`, { v: g.k, label: `Add all ${g.it.length} ${g.h.toLowerCase()} to the cast` }) : ""}</div>${g.it.map(u => `<div class="pz-ur"><p>${esc(u.show)}</p>${pzT("cast", "Add", { v: u.name, label: `Add ${u.show} to the cast` })}</div>`).join("")}</div>`).join("")}</div></section>` : ""}
    <div class="pz-ac">${pzT("cast-new", "Add someone the script missed")}</div></div>`;
}

const pzHasWords = c => !!(c.description.trim() || c.subtitle.trim() || c.traits.length);
function pzPerson() {
  const c = pzCast(pz.id), at = pzQueued(c.id), stop = pzStop("image", { words: pzHasWords(c) }), fail = pz.fail[c.id], n = pz.q.filter(x => x.id === c.id).length;
  const top = pzCrumb("All cast", "cast", pzWalk()?.ids.map(id => ({ id })) || pz.d.cast);
  if (c.waiting.length && !c.pictures.length && at < 0) return `<div class="pz-m">${top}<section class="pz-s"><h1 class="pz-big">${c.waiting.length > 1 ? `Which one is ${esc(pzShort(c))}?` : `Is this ${esc(pzShort(c))}?`}</h1>
    <div class="pz-g3 three">${c.waiting.map((r, i) => `<div class="pz-c face"><button type="button" class="pz-pic pz-zoom" data-a="zoom-ref" data-v="${r.id}" aria-label="View picture ${i + 1} larger">${pzImg(r.url, `Picture ${i + 1}`)}</button>${pzB("use-ref", "Use this one", { v: r.id, c: "main", label: `Use picture ${i + 1}` })}</div>`).join("")}</div>
    <div class="pz-ac">${pzB("render3", "Render three more", { v: c.id, off: !!stop })}${pzB("upload", "Upload a picture", { v: c.id })}${pzB("renders", "Choose from renders", { v: c.id })}${pzT("reject", "None of these", { v: c.id })}</div>${pzWhy(stop)}</section></div>`;
  const all = [...c.waiting, ...c.pictures], on = all.find(r => r.id === pz.pic) || all[0], fresh = c.waiting.includes(on), key = c.pictures[0];
  const wait = `<span class="pz-pic face none" role="status"><span class="pz-em">${at === 0 ? `<i class="pz-ring"></i>Rendering${n > 1 ? `, ${n} to go` : ""}` : "In line"}</span></span>`;
  const frame = on ? `<button type="button" class="pz-pic face pz-zoom" data-a="zoom-ref" data-v="${on.id}" aria-label="View larger">${pzImg(on.url, c.show)}</button>
      <div class="pz-ac pz-kr">${fresh ? pzB("keep-pic", "Keep it", { v: on.id, c: "main" }) + pzB("key-pic", "Make key image", { v: on.id })
        : on === key ? `<span class="pz-key">${PZ_STAR}Key image</span>` : pzB("key-pic", "Make key image", { v: on.id })}</div>`
    : at >= 0 ? wait : `<span class="pz-pic face none${fail ? " bad" : ""}"${fail ? ` role="alert"` : ""}><span class="pz-em"><b>${fail ? "That didn’t render" : "No picture yet"}</b>${fail ? `<span>${esc(fail)}</span>` : ""}${
      pzB("render3", fail ? "Try again" : "Render three to choose from", { v: c.id, c: "main", off: !!stop })}${pzWhy(stop)}</span></span>`;
  const left = `${frame}
      <div class="pz-tiles">${all.map((r, i) => `<span class="pz-tile${r === on ? " on" : ""}"><button type="button" class="pz-pic face" data-a="see-pic" data-v="${r.id}" aria-pressed="${r === on}" aria-label="Show picture ${i + 1}${r === key ? ", the key image" : ""}">${pzImg(r.url)}</button>${
        r === key ? `<i class="pz-star" data-tip="The key image">${PZ_STAR}</i>` : c.waiting.includes(r) ? `<i class="pz-new">New</i>` : ""}<button type="button" class="pz-bin" data-a="drop-pic" data-v="${r.id}" aria-label="Remove picture ${i + 1}">${TRASH}</button></span>`).join("")}${
        on && at >= 0 ? `<span class="pz-tile" role="status" aria-label="Rendering"><span class="pz-pic face none"><span class="pz-em">${at ? "In line" : `<i class="pz-ring"></i>`}</span></span></span>` : ""}${pzPlus("upload", c.id)}</div>
      ${on && fail && at < 0 ? `<p class="pz-body" role="alert">That didn’t render. ${esc(fail)}</p>` : ""}
      <div class="pz-ac">${pzB("renders", "Choose from renders", { v: c.id })}${on ? pzB("render1", "Render concept image", { v: c.id, off: !!stop }) : ""}</div>${on ? pzWhy(stop || (key && !pz.d.matches_pictures ? { t: "This image model can’t be shown pictures, so a new one may not match", a: "settings", b: "Open Settings" } : null)) : ""}`;
  const q = pz.quotes?.id === c.id ? pz.quotes.rows : null;
  if (!q) pzQuotes(c.id);
  return `<div class="pz-m">${top}<section class="pz-per"><div>${left}${c.library && at < 0 ? `<div class="pz-lib">${pzImg(c.library.url)}<div><b>Already in your library</b>${pzT("use-lib", "Use this picture", { v: c.library.id })}</div></div>` : ""}</div>
    <div class="pz-pi"><h1 class="pz-big">${esc(c.show)}</h1><p class="pz-dim">${esc(pzCase(c.subtitle))}</p><dl><div><dt>In the film</dt><dd>${pzPlural(c.scenes, "scene")}</dd></div>
    <div><dt>World</dt><dd><select class="pz-sel" aria-label="World" data-i="p-world"><option value="">${c.world && !c.chosen_world ? "From the script" : "No world"}</option>${pz.d.worlds.filter(w => w.language).map(w => `<option value="${esc(w.language)}"${c.world === w.id ? " selected" : ""}>${esc(w.name)}</option>`).join("")}</select></dd></div>
    ${c.kind === "CHARACTER" ? `<div><dt>Heritage</dt><dd><span${c.heritage ? "" : ` class="pz-dim"`} title="${esc(c.heritage_why)}">${esc(c.heritage || "Not set")}</span> ${pzT("heritage", "Edit", { v: c.id, label: "Edit heritage" })}</dd></div>${
      c.altered ? `<div><dt>Altered body</dt><dd><span>${esc(c.altered)}</span> ${pzT("heritage", "Edit", { v: c.id, label: "Edit altered body" })}</dd></div>` : ""}` : ""}</dl>
    <section><div class="pz-h"><h3>In every picture</h3><span class="pz-sp"></span>${pz.ed === "person" ? "" : pzT("edit", "Edit", { v: "person", label: "Edit what is in every picture" })}</div>${pz.ed === "person"
      ? `${pzEdBox("p-desc", "Description", c.description || c.subtitle, 5, "What they look like")}${pzEdBox("p-traits", "Always true, one per line", c.traits.join("\n"), 5)}<div class="pz-ac">${pzB("save-person", "Save", { v: c.id, c: "main" })}${pzB("cancel", "Cancel")}</div>`
      : `${c.description ? `<p class="pz-body">${esc(c.description)}</p>` : pzHasWords(c) ? "" : `<p class="pz-dim">Nothing yet</p>`}${c.traits.length ? `<ul>${c.traits.map(t => `<li>${esc(t)}</li>`).join("")}</ul>` : ""}`}</section>
    ${q?.length ? `<section><h3>In the script</h3>${q.map(x => `<blockquote><small>${x.page ? `Page ${x.page}` : `Scene ${x.scene || 0}`}</small>${esc(x.line)}</blockquote>`).join("")}</section>` : ""}
    <div class="pz-ac">${pzT("uncast", "Take out of the cast", { v: c.id })}</div></div></section></div>`;
}
async function pzQuotes(id) {
  pz.quotes = { id, rows: [] };
  const r = await api(`/api/subjects/${id}/evidence`).catch(() => ({ quotes: [] }));
  if (pz.quotes.id !== id) return;
  pz.quotes.rows = r.quotes || [];
  if (pz.id === id && pz.quotes.rows.length) pzDraw({ soft: true });
}

/* ---- Locations ---- */

const pzWorldOpts = sel => `<option value="">Choose a world</option>${pz.d.worlds.map(w => `<option value="${w.id}"${sel === w.id ? " selected" : ""}>${esc(w.name)}</option>`).join("")}`;
const pzActs = () => pz.d.places.acts.map(a => {
  const said = (pz.a?.acts || []).find(x => Number(x.n) === a.n);
  return { ...a, title: a.title || said?.title || "", own: !a.title };
});
function pzPlaceRows() {
  const all = pz.d.places.locations, f = pz.find.trim().toLowerCase();
  const rows = all.filter(l => f ? `${l.name} ${l.headings.map(h => h.name).join(" ")}`.toLowerCase().includes(f)
    : pz.act === "none" ? !l.world : pz.act === "set" ? l.set_up : l.act === pz.act);
  if (pz.sort === "most") rows.sort((a, b) => b.scenes - a.scenes);
  return rows.map(l => `<div class="pz-row"><button type="button" class="pz-ln" data-a="place" data-v="${l.id}"><span class="pz-lp${l.picture ? "" : " none"}">${l.picture ? pzImg(pzPlacePic(l)) : ""}</span><span><b>${esc(l.name)}</b><small>${
      l.headings.length > 1 ? `${l.headings.length} names in the script` : ""}</small></span></button><span class="pz-dim">${pzPlural(l.scenes, "scene")}</span>
    <select class="pz-sel${l.world ? "" : " unset"}" aria-label="World for ${esc(l.name)}" data-i="l-world-${l.id}" data-lid="${l.id}">${pzWorldOpts(l.world)}</select>
    <span class="pz-ui">${l.used_in.length > 1 ? `${l.used_in.length} breakdowns` : esc(l.used_in[0]?.name || "")}</span>${
    pzT("place", l.set_up ? "Open" : "Set up", { v: l.id, c: "pz-la", label: `${l.set_up ? "Open" : "Set up"} ${l.name}` })}</div>`).join("")
    || `<p class="pz-body">${f ? "No location by that name." : "Nothing here yet."}</p>`;
}
function pzPlaces() {
  const all = pz.d.places.locations, acts = pzActs(), none = all.filter(l => !l.world).length, f = pz.find.trim();
  if (!pz.d.places.available) return `<div class="pz-m"><p class="pz-body">${esc(pz.d.places.reason || "The script has no scene headings to read.")}</p></div>`;
  if (pz.act === "none" && !none) pz.act = 1;
  const chip = (v, h, t, n) => `<button type="button" class="pz-ch${!f && pz.act === v ? " on" : ""}" aria-pressed="${!f && pz.act === v}" data-a="act" data-v="${v}">${h}${t ? ` <em>${esc(t === t.toUpperCase() ? t.toLowerCase().replace(/(^|\s)[a-z]/g, m => m.toUpperCase()) : t)}</em>` : ""} <i class="ct">${n}</i></button>`;
  return `<div class="pz-m"><div class="pz-pt"><div class="pz-chs" role="group" aria-label="Show">${acts.map(a => chip(a.n, `Act ${a.roman}`, a.title, all.filter(l => l.act === a.n).length)).join("")}${
      chip("set", "Set up", "", all.filter(l => l.set_up).length)}${none ? chip("none", "No world yet", "", none) : ""}</div><span class="pz-sp"></span>
    <input class="pz-in" type="search" placeholder="Find a location" aria-label="Find a location" data-i="find" value="${esc(pz.find)}"><select class="pz-sel" aria-label="Order" data-i="sort"><option value="story">Story order</option><option value="most"${pz.sort === "most" ? " selected" : ""}>Most scenes</option></select></div>
    <div class="pz-tb"><div class="pz-row hd"><span>Location</span><span>Scenes</span><span>World</span><span>Used in</span><span></span></div><div id="pz-rows">${pzPlaceRows()}</div></div>
    ${acts.some(a => a.own) ? `<div class="pz-ac">${pzT("acts", acts.some(a => a.title) ? "Rename the acts" : "Name the acts")}</div>` : ""}</div>`;
}
const pzMain = l => l.pictures.find(p => p.main) || l.pictures.find(p => p.status === "APPROVED");
function pzOnePlace() {
  const l = pzPlace(pz.id), stop = pzStop("image"), read = pzStop("narrative", { bible: false }), wait = l.making.status === "generating" || pz.busy["l" + l.id];
  const failed = l.making.status === "failed" ? l.making.reason : "", names = l.headings, taken = new Set(names.map(h => h.heading));
  const list = (f, h, ph) => `<section><h3>${h}</h3><ul class="pz-ed">${l[f].map((x, i) => `<li><span>${esc(x)}</span><button type="button" class="pz-x" aria-label="Remove ${esc(x)}" data-a="l-drop" data-v="${f}|${i}">Remove</button></li>`).join("")}</ul><input class="pz-in" placeholder="Add something" aria-label="${ph}" data-i="l-${f}"></section>`;
  const others = pz.d.places.locations.filter(x => x.id !== l.id).flatMap(x => x.headings).filter(h => !taken.has(h.heading));
  const more = l.pictures.filter(p => p.status !== "REJECTED"), asked = pz.busy["d" + l.id];
  const hero = wait && !l.picture ? `<span class="pz-pic none"><span class="pz-em" role="status"><i class="pz-ring"></i>Rendering</span></span>`
    : l.picture ? `<button type="button" class="pz-pic pz-zoom" data-a="zoom-place" data-v="${pzMain(l)?.id || ""}" aria-label="View larger">${pzImg(pzPlacePic(l), l.name)}${wait ? `<span class="pz-em over"><i class="pz-ring"></i>Rendering</span>` : ""}</button>`
    : `<span class="pz-pic none${failed ? " bad" : ""}"${failed ? ` role="alert"` : ""}><span class="pz-em"><b>${failed ? "That didn’t render" : more.length ? "Choose a picture below" : "No picture yet"}</b>${failed ? `<span>${esc(failed)}</span>` : ""}${
      pzB("l-render", failed ? "Try again" : "Render a picture", { v: l.id, c: l.set_up && !more.length ? "main" : "", off: !!stop })}${pzWhy(stop)}${pzB("l-upload", "Upload a picture", { v: l.id })}</span></span>`;
  return `<div class="pz-m">${pzCrumb("All locations", "locations", pz.d.places.locations, true)}
    <section class="pz-hero">${hero}<div><h1 class="pz-big">${esc(l.name)}</h1><p class="pz-dim">${pzPlural(l.scenes, "scene")} in the film</p>
    <label class="pz-lw">World<select class="pz-sel${l.world ? "" : " unset"}" data-i="l-world-${l.id}" data-lid="${l.id}">${pzWorldOpts(l.world)}</select></label>${
    pz.ed === "place" ? `<textarea class="pz-ta" rows="6" aria-label="Description" data-i="l-desc" placeholder="What this place looks like">${esc(l.description)}</textarea><div class="pz-ac">${pzB("save-place", "Save", { v: l.id, c: "main" })}${pzB("cancel", "Cancel")}</div>`
    : asked ? `<p class="pz-mk" role="status"><i class="pz-ring s"></i>Reading the script</p>`
    : l.description ? `<p class="pz-body">${esc(l.description)}</p>${pzT("edit", "Edit", { v: "place" })}`
    : `<p class="pz-body">Set it up once, and every breakdown here uses it.</p><div class="pz-ac">${pzB("l-draft", l.used_in.length ? "Start from the breakdown" : "Start from the script", { v: l.id, c: "main", off: !!read })}${pzB("edit", "Describe it myself", { v: "place" })}</div>${pzWhy(read)}`}</div></section>
    <div class="pz-g3 facts">${list("include", "Must be included", "Add something that must be included")}${list("exclude", "Must exclude", "Add something to exclude")}
    <section><h3>Names in the script</h3><ul class="pz-ed">${names.map(h => `<li><span>${esc(h.name)} <em class="pz-dim">${pzPlural(h.scenes, "scene")}</em></span>${names.length > 1 ? `<button type="button" class="pz-x" aria-label="${esc(h.name)} is a different place" data-a="l-split" data-v="${esc(h.heading)}">Remove</button>` : ""}</li>`).join("")}</ul>
    <select class="pz-sel" aria-label="Add another name for this place" data-i="l-join"><option value="">Add another name</option>${others.map(h => `<option value="${esc(h.heading)}">${esc(h.name)}</option>`).join("")}</select></section></div>
    ${more.length ? `<section class="pz-s">${pzHead("Pictures", `<span class="pz-sp"></span>${stop || wait ? "" : pzT("l-render", "Render concept image", { v: l.id })}`)}${failed && l.picture ? `<p class="pz-body" role="alert">That didn’t render. ${esc(failed)}</p>` : ""}<div class="pz-g4">${more.map(p => `<div class="pz-c pz-hasbin"><button type="button" class="pz-pic pz-zoom" data-a="zoom-place" data-v="${p.id}" aria-label="View ${esc(p.name)} larger">${pzImg(`/api/references/${p.id}/image?size=md`, p.name)}</button><b>${esc(p.name || "Picture")}</b>${
      p.status === "PROVISIONAL" ? `<div class="pz-ac">${pzB("l-pic", "Use this picture", { v: `accept|${p.id}`, c: "main" })}</div>`
      : pzMain(l)?.id === p.id ? `<span class="pz-key">${PZ_STAR}Key image</span>` : pzT("l-pic", "Make key image", { v: `main|${p.id}`, c: "l" })}<button type="button" class="pz-bin" data-a="l-pic" data-v="reject|${p.id}" aria-label="Remove ${esc(p.name || "this picture")}">${TRASH}</button></div>`).join("")}${pzPlus("l-upload", l.id, true)}</div></section>` : ""}
    <section class="pz-s">${pzHead("Used in")}${l.used_in.length ? `<div class="pz-g3">${l.used_in.map(u => `<button type="button" class="pz-c" data-a="breakdown" data-v="${esc(u.spec_id)}">${pzPic(u.picture || "", "", { empty: "" })}<b>${esc(u.name)}</b><small>${pzPlural(u.scenes, "scene")} here, ${pzPlural(u.panels, "panel")}</small>${
      u.only ? `<span class="pz-only">${esc(u.only)}</span>` : ""}</button>`).join("")}</div>` : `<p class="pz-body">No breakdown is set here yet.</p><button type="button" class="pz-b l" data-a="scenes">Go to Scene Breakdowns</button>`}</section></div>`;
}

/* ---- Art Bible ---- */

const PZ_FILM_SECS = ["time and place", "overall visual identity", "rendering language", "lighting language", "composition rules", "character presentation", "production board presentation"];
const PZ_SEC_GROUPS = ["The film", "Worlds", "Light and air", "Scenes", "Rules"];
/* The document cut into the sections the page shows; each knows its own lines. */
function pzSections(text) {
  const lines = String(text || "").split("\n"), out = [], heads = [];
  const langs = new Set((pz.d.worlds || []).map(w => w.language.toLowerCase()).filter(Boolean));
  lines.forEach((l, i) => { const m = l.match(/^##\s+(.+)$/); if (m) heads.push({ i, t: m[1].trim() }); });
  heads.forEach((h, k) => {
    const end = heads[k + 1]?.i ?? lines.length;
    if (h.t.toLowerCase() === "environments") {
      const kids = [];
      for (let i = h.i + 1; i < end; i++) { const m = lines[i].match(/^###\s+(.+)$/); if (m) kids.push({ i, t: m[1].trim() }); }
      kids.forEach((c, j) => out.push({ key: `place-${pzSlug(c.t)}`, t: c.t, g: "Light and air", from: c.i + 1, to: kids[j + 1]?.i ?? end }));
      return;
    }
    out.push({ key: pzSlug(h.t), t: h.t, from: h.i + 1, to: end, g: PZ_FILM_SECS.includes(h.t.toLowerCase()) ? "The film"
      : langs.has(h.t.toLowerCase()) || /^core material|technology/i.test(h.t) ? "Worlds" : /scene/i.test(h.t) ? "Scenes" : "Rules" });
  });
  return { lines, secs: out };
}
const pzInline = t => esc(t).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/\*([^*\s][^*]*)\*/g, "<i>$1</i>");
function pzProse(lines) {
  const out = [];
  let para = [];
  const flush = () => { if (para.length) out.push(`<p>${pzInline(para.join(" "))}</p>`); para = []; };
  for (const raw of lines) {
    const t = raw.trim(), h = t.match(/^#{3,}\s+(.+)$/), li = t.match(/^[-*]\s+(.+)$/);
    if (!t || t === "---") flush();
    else if (h) { flush(); out.push(`<h2>${esc(h[1])}</h2>`); }
    else if (li) { flush(); out.push(`<p class="li">${pzInline(li[1])}</p>`); }
    else { if (/^\*\*[^*]+:\*\*/.test(t)) flush(); para.push(t); }
  }
  flush();
  return out.join("");
}
function pzBible() {
  const text = pz.bible?.text || "", stop = pzStop("narrative", { bible: false });
  if (pz.writing) return `<div class="pz-calm" role="status"><i class="pz-ring big"></i><h1>${pz.writing}</h1><p class="pz-dim">It is made from your script and your look. You can leave this page.</p></div>`;
  if (!text.trim()) return `<div class="pz-calm"><h1>No Art Bible yet</h1>${pz.ed === "bible-all" ? pzBibleAll("") : `<p class="pz-log">Every picture is drawn from it. It is written from your script and your look.</p>${pzB("write-bible", "Write the Art Bible", { c: "main lg", off: !!stop })}${pzWhy(stop)}${pzT("edit", "Write it myself", { v: "bible-all" })}`}</div>`;
  const m = pzSections(text), never = pz.id === "prohibited" && pz.ed !== "bible-all", sec = m.secs.find(s => s.key === pz.id) || m.secs.find(s => s.g === "The film") || m.secs[0];
  if (!sec || pz.ed === "bible-all") return `<div class="pz-m pz-bk"><span></span><article>${pzBibleAll(text)}</article></div>`;
  const body = m.lines.slice(sec.from, sec.to), ban = "Prohibited inventions", groups = PZ_SEC_GROUPS.filter(g => m.secs.some(s => s.g === g));
  const w = sec.g === "Worlds" ? pz.d.worlds.find(x => x.language && x.language.toLowerCase() === sec.t.toLowerCase())
    : sec.g === "Light and air" ? pz.d.worlds.find(x => x.air.some(e => e.name.toLowerCase() === sec.t.toLowerCase())) : null;
  const anchors = PZ_LOOKS.map(l => ({ h: l.h, r: pz.refs.find(r => r.status === "APPROVED" && roleHead(r.role) === l.role) })).filter(x => x.r), c = pz.conflicts, clash = pz.bible.anchor_conflicts || [];
  return `<div class="pz-m pz-bk"><aside aria-label="Sections">${groups.map(g => `<div><h3>${g}</h3>${m.secs.filter(s => s.g === g).map(s =>
      `<button type="button" class="pz-bi${s === sec && !never ? " on" : ""}"${s === sec && !never ? ` aria-current="true"` : ""} data-a="section" data-v="${s.key}">${esc(s.t)}</button>`).join("")}</div>`).join("")}<div><h3>Every picture</h3><button type="button" class="pz-bi${never ? " on" : ""}"${never ? ` aria-current="true"` : ""} data-a="section" data-v="prohibited">${ban}</button></div></aside>
    <select class="pz-sel pz-bs" aria-label="Section" data-i="section">${m.secs.map(s => `<option value="${s.key}"${s === sec && !never ? " selected" : ""}>${esc(s.t)}</option>`).join("")}<option value="prohibited"${never ? " selected" : ""}>${ban}</option></select>
    <article>${never ? pzNever(ban) : `<div class="pz-h"><h1>${esc(sec.t)}</h1><span class="pz-sp"></span>${pz.ed === "bible" ? "" : pzB("edit", "Edit", { v: "bible" })}</div>${pz.ed === "bible"
      ? `<textarea class="pz-ta" rows="20" aria-label="Section text" data-i="b-text">${esc(body.join("\n").trim())}</textarea><div class="pz-ac">${pzB("save-section", "Save", { v: sec.key, c: "main" })}${pzB("cancel", "Cancel")}</div>`
      : `<div class="pz-tx">${pzProse(body)}</div>${w ? pzT("world", `Open ${w.name}`, { v: w.id }) : ""}`}`}</article>
    <div class="pz-bv"><p>Version ${pz.bible.rev || 1}</p>${pzT("download", "Download")}${clash.length ? `<p class="pz-warn">${esc(clash.join(". "))}</p>` : ""}
    ${stop ? "" : pzT("check", pz.busy.check ? "Reading" : "Check for conflicts")}${c ? c.conflicts?.length ? `<div class="pz-conf"><b>${pzPlural(c.conflicts.length, "conflict")}</b>${c.conflicts.map(x => `<p>${esc(x.sections.join(" and "))}<br>${esc(x.why)}</p>${x.quotes.map(q => `<p class="pz-dim">“${esc(q)}”</p>`).join("")}`).join("")}</div>` : `<p>No conflicts</p>` : ""}
    ${pzT("edit", "Edit it all as text", { v: "bible-all" })}${stop ? "" : pzT("rewrite", "Write it again")}
    ${anchors.length ? `<h3>What wrote it</h3>${anchors.map(x => `<figure>${pzImg(`/api/references/${x.r.id}/image?size=thumb`)}<figcaption>${x.h}</figcaption></figure>`).join("")}` : ""}</div></div>`;
}
/* A rule for the whole production: every render and every breakdown is told it. */
const pzNever = title => `<div class="pz-nv"><div class="pz-h"><h1>${title}</h1></div><p class="pz-body">No picture may show these.</p>
  <ul class="pz-ed">${pz.d.prohibited.map((x, i) => `<li><span>${esc(x)}</span><button type="button" class="pz-x" aria-label="Remove ${esc(x)}" data-a="never-drop" data-v="${i}">Remove</button></li>`).join("")}</ul>
  <form class="pz-ac" data-f="never"><input class="pz-in" type="text" maxlength="200" data-i="never" aria-label="Something no picture may show" placeholder="Something no picture may show"><button type="submit" class="pz-b">Add</button></form></div>`;
const pzBan = (items, said) => pzDo(() => api("/api/design/prohibited", { method: "PUT", json: { items } }), said);
const pzBibleAll = text => `<textarea class="pz-ta" rows="26" aria-label="Art Bible text" data-i="b-all">${esc(text)}</textarea><div class="pz-ac">${pzB("save-bible", "Save", { c: "main" })}${pzB("cancel", "Cancel")}</div>`;

/* ---- before there is a world ---- */

const pzNoScript = () => `<div class="pz-calm"><h1>No world yet</h1><p class="pz-log">Upload a screenplay, and its look, worlds, cast and locations appear here.</p>${pzB("script", "Go to Screenplay", { c: "main lg" })}</div>`;
function pzFirst() {
  const d = pz.d, s = d.story, stop = pzStop("narrative", { bible: false }) || pzStop("image", { bible: false });
  const people = d.uncast.length, n = d.has_read ? d.worlds.reduce((k, w) => k + Math.max(1, w.cards.length), 0) + people + 24 : 0;
  return `<div class="pz-calm"><h1>Build the world</h1>${d.logline ? `<p class="pz-log">${esc(d.logline)}</p>` : ""}<div class="pz-form"><label>When is it set?<input class="pz-in" data-i="t1" value="${esc(s.period)}" placeholder="A century after the Fall"></label><label>Where?<input class="pz-in" data-i="t2" value="${esc(s.place)}" placeholder="Earth, and a station in orbit"></label></div>
    <p>The look, the worlds, the cast and the Art Bible, made from your script. You can change anything after.</p>${pzB("build", pz.busy.build ? "Starting" : "Build the world", { c: "main lg", off: !!stop || pz.busy.build || !(s.period && s.place) })}${pzWhy(stop)}
    <p class="pz-dim">${n ? `About ${Math.round(n / 5) * 5} pictures. ` : ""}${WORLD_CONSENT}.</p></div>`;
}
function pzBuilding() {
  const now = (pz.d.build.steps || []).find(s => s.state === "now"), label = PZ_STEPS[now?.key] || (pz.d.reading ? PZ_STEP_ORDER[0] : "Starting"), at = PZ_STEP_ORDER.indexOf(label);
  return `<div class="pz-calm mid" role="status"><i class="pz-ring big"></i><h1>Visualizing world</h1><p class="pz-log">${label}</p><p class="pz-dim">${at >= 0 ? `Step ${at + 1} of ${PZ_STEP_ORDER.length}. ` : ""}You can leave this page.</p></div>`;
}

/* While something is being made elsewhere, ask how it is going. */
function pzPoll() {
  clearTimeout(pz.timer);
  const making = pz.d.phase === "building", place = pz.d.places.locations.some(l => l.making.status === "generating") || pz.d.worlds.some(w => w.rendering && pzQueued(w.id) < 0);
  if (!making && !place) return;
  const turn = pz.turn;
  pz.timer = setTimeout(async () => {
    if (turn !== pz.turn || activeView !== "wizard") return;
    const was = pz.d.phase;
    try {
      const b = making ? await api("/api/world/status") : null;
      if (b?.state === "running") pz.d.build = b; else await pzLoad();
    } catch { return pzPoll(); }
    if (turn !== pz.turn || activeView !== "wizard") return;
    if (was !== pz.d.phase) updateBand();
    pzDraw({ soft: was === pz.d.phase });
  }, 3000);
}

/* ---- making pictures: one at a time, kept as they land ----
   The line lives here, not in the page, so it goes on while another page is
   open and drawing this one again never starts a second. */
async function pzMake(items) {
  if (!items.length) return;
  items.forEach(x => { delete pz.fail[x.id]; });
  const going = pz.q.length > 0;
  pz.q.push(...items); pz.run += items.length;
  pzDraw({ soft: true });
  if (going) return;
  pz.stop = false;
  let bad = 0, made = 0, why = "";
  const job = working("Making pictures", { stop: () => { pz.stop = true; }, shown: () => activeView === "wizard" });
  while (pz.q.length) {
    const x = pz.q[0];
    job.title(`Making ${x.name || "a picture"}${pz.q.length > 1 ? `, ${pz.q.length - 1} more to go` : ""}`);
    try {
      await (x.kind === "cast" ? api(`/api/subjects/${x.id}/generate`, { method: "POST", json: {} }) : api(`/api/worlds/${x.id}/picture`, { method: "POST", json: {} }));
      made++;
    } catch (err) { pz.fail[x.id] = why = err.message; bad++; pz.q = pz.q.filter((y, i) => !i || y.id !== x.id); }
    pz.q.shift();
    if (pz.stop) pz.q = [];
    if (activeView === "wizard") await pzRefresh({ band: !pz.q.length });
  }
  pz.run = 0;
  job.done();
  if (bad && !pz.stop) problem(bad === 1 ? "One picture wasn’t made" : `${bad} pictures weren’t made`, `${why}${made ? ` ${made === 1 ? "The other one is" : `The other ${made} are`} ready.` : ""}`, poFix(why).actions || []);
  else say(pz.stop ? "Stopped. Finished pictures are kept" : made === 1 ? "The picture is ready" : "The pictures are ready");
  pz.stop = false;
  if (activeView === "wizard") pzDraw({ soft: true }); else updateBand();
}

/* ---- windows ---- */

function pzWindow(url, label, html, mount, { size = "", mayClose = null, home = "#pz .pz-tab.on" } = {}) {
  return popUp({ url, label, bare: "pzw", mayClose, home, mount: (box, close) => {
    box.innerHTML = `<div class="pz pz-win${size ? " " + size : ""}">${html}</div>`;
    $$("[data-shut]", box).forEach(b => b.onclick = () => { if (!mayClose || mayClose()) close(); });
    mount(box, close);
  } });
}
const pzTop = (h, sub = "") => `<div class="pz-wt"><h2>${esc(h)}</h2>${sub ? `<span class="pz-dim" data-f="sub">${esc(sub)}</span>` : ""}<span class="pz-sp"></span><button type="button" class="pz-b" data-shut>Close</button></div>`;

function pzMakeWindow() {
  const m = pz.d.missing, stop = pzStop();
  if (stop) return problem("No pictures can be made yet", stop.t);
  if (!m.length) return say("Every picture is made");
  const g = (k, h) => { const it = m.filter(x => x.kind === k); return it.length ? `<div class="pz-ck"><h3>${h}</h3>${it.map(x => `<label><input type="checkbox" checked value="${esc(x.id)}">${esc(x.name)}</label>`).join("")}</div>` : ""; };
  return pzWindow("missing-pictures", "Make the missing pictures", `${pzTop("Make the missing pictures")}<div class="pz-wb">${g("cast", "Cast")}${g("world", "Worlds")}<p class="pz-dim">Pictures you already have stay as they are.</p></div>
    <div class="pz-wf"><span class="pz-sp"></span><button type="button" class="pz-b main" data-f="go"></button></div>`, (box, close) => {
    const go = $("[data-f=go]", box), on = () => $$("input:checked", box).map(x => x.value);
    const sync = () => { go.textContent = `Make ${pzPlural(on().length, "picture")}`; go.disabled = !on().length; };
    box.onchange = sync; sync();
    go.onclick = () => { const ids = on(); close(); pzMake(m.filter(x => ids.includes(x.id))); };
  });
}

function pzQuestions(at = null) {
  const qs = pz.d.questions;
  if (!qs.length) return say("The script leaves nothing open");
  let i = at ?? Math.max(0, qs.findIndex(q => !q.answer && !q.later));
  const said = qs.map(q => ({ ...q })), box0 = {};
  const keep = async (k, change) => {
    const a = await api("/api/wizard/analysis");
    a.question_answers = { ...(a.question_answers || {}), [said[k].q]: { ...(a.question_answers?.[said[k].q] || {}), ...change } };
    await api("/api/wizard/analysis", { method: "PUT", json: a });
  };
  return pzWindow("questions", "Questions the script leaves open", `${pzTop("Your call", " ")}<div class="pz-wb"><p class="pz-log" data-f="q"></p><textarea class="pz-ta" rows="4" data-first aria-label="Your answer" placeholder="Your answer"></textarea><div class="pz-dots"></div></div>
    <div class="pz-wf"><button type="button" class="pz-b" data-f="back">Back</button><span class="pz-sp"></span><button type="button" class="pz-t" data-f="later">Decide later</button><button type="button" class="pz-b main" data-f="next"></button></div>`, (box, close) => {
    const ta = $("textarea", box);
    const draw = () => {
      $("[data-f=sub]", box).textContent = `${i + 1} of ${qs.length}`;
      $("[data-f=q]", box).textContent = said[i].q;
      ta.value = said[i].answer;
      $("[data-f=back]", box).disabled = !i;
      $("[data-f=next]", box).textContent = i === qs.length - 1 ? "Done" : "Next";
      $(".pz-dots", box).innerHTML = said.map((q, k) => `<button type="button" class="pz-dot${k === i ? " on" : q.answer ? " ok" : ""}" aria-label="Question ${k + 1}" data-k="${k}"></button>`).join("");
      $$(".pz-dot", box).forEach(b => b.onclick = () => move(+b.dataset.k));
      ta.focus({ preventScroll: true });
    };
    const save = async () => {
      const v = ta.value.trim();
      if (v === said[i].answer) return true;
      try { await keep(i, { answer: v, deferred: false }); Object.assign(said[i], { answer: v, later: false }); box0.changed = true; return true; }
      catch (err) { oops(err, "Your change wasn’t saved"); return false; }
    };
    const move = async k => { if (!(await save())) return; if (k >= qs.length) return close(); i = k; draw(); };
    $("[data-f=back]", box).onclick = () => move(i - 1);
    $("[data-f=next]", box).onclick = () => move(i + 1);
    $("[data-f=later]", box).onclick = async () => {
      try { await keep(i, { deferred: true }); said[i].later = true; box0.changed = true; } catch (err) { return pzOops(err); }
      if (i === qs.length - 1) close(); else { i++; draw(); }
    };
    // Closing any way keeps what was typed.
    box0.last = save;
    box.addEventListener("focusout", e => { if (e.target === ta) save(); });
    draw();
  }).then(() => { if (box0.changed) pzRefresh(); });
}

function pzTimeWindow() {
  const s = pz.d.story, f = (k, h, v, ph, first) => `<label>${h}<input class="pz-in"${first ? " data-first" : ""} data-k="${k}" value="${esc(v)}" placeholder="${esc(ph)}"></label>`;
  return pzWindow("time-and-place", "Time, place and tone", `${pzTop("Time, place and tone")}<div class="pz-wb pz-form one">${f("period", "When is it set?", s.period, "A century after the Fall", true)}${f("place", "Where?", s.place, "Earth, and a station in orbit")}${
    f("film_type", "What kind of film is it?", s.film_type, "Grounded science fiction adventure")}${f("tone", "What is its tone?", s.tone, "Bleak and intimate")}</div><div class="pz-wf"><span class="pz-sp"></span><button type="button" class="pz-b main" data-f="save">Save</button></div>`, (box, close) => {
    const val = () => Object.fromEntries($$("input", box).map(x => [x.dataset.k, x.value.trim()])), save = $("[data-f=save]", box);
    const sync = () => { const v = val(); save.disabled = !(v.period && v.place); };
    box.oninput = sync; sync();
    save.onclick = async () => {
      save.disabled = true;
      try { await api("/api/wizard/interview", { method: "PUT", json: val() }); close(); pzRefresh(); }
      catch (err) { oops(err, "Your change wasn’t saved"); save.disabled = false; }
    };
  });
}

/* Change one part of the look: the one in use large on the left. */
async function pzPick(k) {
  const l = PZ_LOOKS.find(x => x.k === k);
  await Promise.all([loadTextureStyles(), loadCinemaStyles(), loadRenderStyles().then(adoptHouseStyle), loadPlateShots(), loadProdPlates()]);
  const now = pzLookNow(l), lib = l.lib();
  let cand = now.st || (now.words ? null : lib[0]), busy = false;
  return pzWindow(`look-${k}`, l.h, `${pzTop(l.h, l.q)}<div class="pz-wb pz-pk"><div class="pz-pb"></div><div class="pz-os"></div></div><div class="pz-wf"><span class="pz-dim" data-f="say"></span><span class="pz-sp"></span><button type="button" class="pz-b main" data-f="use"></button></div>`, (box, close) => {
    const mine = () => pz.refs.filter(r => roleHead(r.role) === l.role);
    const save = async (value, st, name) => {
      try {
        const r = await api("/api/wizard/interview", { method: "PUT", json: { [l.field]: value } });
        if (k === "cinematography") await saveCineSetting({ key: st?.key || "" });
        close(); say(`${l.h}: ${name}`); await pzRefresh(); return r;
      } catch (err) { oops(err, "Your change wasn’t saved"); }
    };
    const draw = () => {
      const art = cand ? styleArt(cand)?.src : now.art, same = cand ? now.st === cand : true, moment = PROD_PLATES?.moments?.[k];
      $(".pz-pb", box).innerHTML = `${pzPic(art, "", { empty: "No picture yet" })}<h3 class="pz-big">${esc(cand?.name || "In your own words")}</h3><p class="pz-body">${esc(cand ? cand.description || cand.desc || "" : now.words)}</p>
        <div class="pz-ac">${cand?.rich ? pzT("read", "Read its full rules") : ""}${pzStop("image", { bible: false }) || !moment ? "" : pzT("again", busy ? "Drawing" : "Draw these again from the story")}</div>
        <label>Your own words<textarea class="pz-ta" rows="3" data-f="own" placeholder="Describe it">${esc(now.st ? "" : now.words)}</textarea></label><div class="pz-ac">${pzB("own", "Use these words")}</div>
        <div class="pz-h"><h3>Your own pictures</h3><span class="pz-sp"></span>${pzT("add", "Add pictures")}</div>${mine().length ? `<div class="pz-ths">${mine().map(r => `<button type="button" class="pz-th" data-a="del" data-v="${r.id}" aria-label="Remove this picture">${pzImg(`/api/references/${r.id}/image?size=thumb`)}</button>`).join("")}</div>` : ""}`;
      $(".pz-os", box).innerHTML = lib.map((o, i) => `<button type="button" class="pz-opt${o === cand ? " on" : ""}" aria-pressed="${o === cand}" data-o="${i}">${pzPic(styleArt(o)?.src, "", { empty: "" })}<b>${esc(o.name)}</b>${o === now.st ? "<small>In use</small>" : ""}</button>`).join("");
      $("[data-f=say]", box).textContent = same ? "This is the look in use" : "New takes use it. Approved panels stay as they are.";
      const use = $("[data-f=use]", box);
      use.textContent = `Use ${cand?.name || "your words"}`; use.disabled = same && !!now.words;
    };
    box.onclick = async e => {
      const o = e.target.closest("[data-o]"), b = e.target.closest("[data-a]");
      if (o) { const top = $(".pz-os", box).scrollTop; cand = lib[+o.dataset.o]; draw(); $(".pz-os", box).scrollTop = top; return $(`[data-o="${o.dataset.o}"]`, box).focus({ preventScroll: true }); }
      if (e.target.closest("[data-f=use]")) return cand && save(cand.value, cand, cand.name);
      if (!b) return;
      if (b.dataset.a === "read") return readStyle(cand, cand === now.st ? null : () => save(cand.value, cand, cand.name));
      if (b.dataset.a === "own") { const v = $("[data-f=own]", box).value.trim(); if (v) return save(v, null, "your own words"); $("[data-f=own]", box).focus(); return; }
      if (b.dataset.a === "again" && !busy) {
        const n = lib.length + (k === "cinematography" ? 0 : 1); // and the one they are all compared with
        if (!(await askConfirm({ title: "Draw these examples again?", text: `This makes ${pzPlural(n, "new picture")} and replaces the ones you have. Your account is charged for them.`, yes: `Draw ${pzPlural(n, "picture")}`, no: "Keep these" }))) return;
        busy = true; draw();
        try { await api("/api/anchor-plates/render", { method: "POST", json: { library: k } }); await loadProdPlates(); } catch (err) { pzOops(err, "The examples weren’t drawn"); }
        busy = false; if (box.isConnected) draw();
      }
      if (b.dataset.a === "add") pzFiles(async files => { await pzAddAnchor(l.role, files); if (box.isConnected) draw(); });
      if (b.dataset.a === "del" && await askConfirm({ title: "Delete this picture?", text: "New takes stop using it. Approved panels stay as they are. This can’t be undone.", yes: "Delete it", no: "Keep it", picture: `/api/references/${b.dataset.v}/image?size=md` })) {
        try { await api(`/api/references/${b.dataset.v}`, { method: "DELETE" }); pz.refs = pz.refs.filter(r => r.id !== b.dataset.v); draw(); } catch (err) { pzOops(err, "The picture wasn’t deleted"); }
      }
    };
    draw();
  }, { size: "xl" }).then(() => pzRefresh({ band: false }));
}
function pzFiles(fn, many = true) {
  const i = document.createElement("input");
  Object.assign(i, { type: "file", accept: "image/*", multiple: many });
  i.onchange = () => i.files.length && fn([...i.files]);
  i.click();
}
async function pzAddAnchor(role, files) {
  try {
    for (const f of files) {
      const fd = new FormData();
      for (const [n, v] of [["file", f], ["role", role], ["controls", ""], ["does_not_control", ""], ["notes", "style anchor added in Production Design"]]) fd.append(n, v);
      const r = await api("/api/references", { method: "POST", body: fd });
      await api(`/api/references/${r.id}/status`, { method: "POST", json: { status: "APPROVED" } });
    }
    pz.refs = (await api("/api/references")).filter(r => r.status !== "REJECTED");
    say(`${pzPlural(files.length, "picture")} added`);
  } catch (err) { pzOops(err, "The picture wasn’t added"); }
}

/* ---- a cast member's pictures ---- */

const pzPicture = (ref, what) => api(`/api/subjects/${pz.id}/pictures/${ref}`, { method: "POST", json: { do: what } });

/* The takes they are in, and the pictures taken out. A take is a whole shot,
   so the part they are in can be cut out of it first. */
async function pzRenders() {
  const c = pzCast(pz.id);
  if (!c) return;
  let r;
  try { r = await api(`/api/subjects/${c.id}/renders`); } catch (err) { return pzOops(err); }
  let take = null, rect = null, changed = false;
  return pzWindow("choose-from-renders", "Choose from renders", `${pzTop("Choose from renders", c.show)}<div class="pz-wb"></div><div class="pz-wf" hidden><button type="button" class="pz-b" data-f="back">Back</button><span class="pz-sp"></span><button type="button" class="pz-b main" data-f="add"></button></div>`, (box, close) => {
    const body = $(".pz-wb", box), foot = $(".pz-wf", box), add = $("[data-f=add]", box);
    const list = () => {
      take = rect = null; foot.hidden = true;
      body.innerHTML = `${r.takes.length ? `<h3>Rendered panels</h3><div class="pz-g4">${r.takes.map((t, i) => `<button type="button" class="pz-c" data-t="${i}"><span class="pz-pic">${pzImg(`${t.url}?size=md`)}</span><b>${esc(t.name)}</b><small>${t.approved ? "Approved" : "Not approved"}</small></button>`).join("")}</div>`
        : `<p class="pz-body">No rendered panel has ${esc(pzShort(c))} yet.</p>`}${
        r.removed.length ? `<h3 class="pz-gap">Removed pictures</h3><div class="pz-g6">${r.removed.map(x => `<div class="pz-c face"><span class="pz-pic">${pzImg(x.url)}</span><button type="button" class="pz-b" data-back="${x.id}">Put it back</button></div>`).join("")}</div>` : ""}`;
    };
    const cut = () => {
      foot.hidden = false; add.textContent = "Use the whole picture";
      body.innerHTML = `<p class="pz-body">Drag around ${esc(pzShort(c))} to use only that part.</p><div class="pz-cut"><img src="${esc(take.url)}?size=md" alt="${esc(take.name)}" draggable="false"><i hidden></i></div>`;
      const area = $(".pz-cut", body), mark = $("i", area);
      let from = null;
      const at = e => { const b = area.getBoundingClientRect(), in1 = n => Math.max(0, Math.min(1, n)); return { x: in1((e.clientX - b.left) / b.width), y: in1((e.clientY - b.top) / b.height) }; };
      area.onpointerdown = e => { e.preventDefault(); area.setPointerCapture(e.pointerId); from = at(e); rect = null; };
      area.onpointermove = e => { if (!from) return; const p = at(e);
        rect = { x: Math.min(from.x, p.x), y: Math.min(from.y, p.y), w: Math.abs(p.x - from.x), h: Math.abs(p.y - from.y) };
        mark.hidden = false; Object.assign(mark.style, { left: `${rect.x * 100}%`, top: `${rect.y * 100}%`, width: `${rect.w * 100}%`, height: `${rect.h * 100}%` }); };
      area.onpointerup = area.onpointercancel = () => { from = null; if (!rect || rect.w < .02 || rect.h < .02) { rect = null; mark.hidden = true; }
        add.textContent = rect ? "Use this part" : "Use the whole picture"; };
    };
    box.onclick = async e => {
      const t = e.target.closest("[data-t]"), back = e.target.closest("[data-back]"), f = e.target.closest("[data-f]")?.dataset.f;
      if (t) { take = r.takes[+t.dataset.t]; cut(); return add.focus({ preventScroll: true }); }
      if (f === "back") { list(); return $("[data-shut]", box).focus(); }
      if (!back && f !== "add") return;
      const b = back || add;
      b.disabled = true;
      try {
        if (back) await api(`/api/subjects/${c.id}/pictures/${back.dataset.back}`, { method: "POST", json: { do: "back" } });
        else await api(`/api/subjects/${c.id}/renders`, { method: "POST", json: { spec_id: take.spec_id, candidate_id: take.id, rect } });
        if (!c.pictures.length) for (const x of c.waiting) await pzVerdict(x.id, "REJECTED");
        changed = true; close(); say("Picture added");
      } catch (err) { b.disabled = false; pzOops(err); }
    };
    list();
  }, { size: "lg" }).then(() => { if (changed) { delete pz.fail[c.id]; pzRefresh(); } });
}

/* ---- color ---- */

// A color and its partner are one band, one above the other.
const pzBand = s => s.pair_hex ? `background:linear-gradient(${s.hex} 50%, ${s.pair_hex} 50%)` : `background:${s.hex}`;
const PZ_HEX_BAD = "A color code has # and six letters or numbers, like #8A4B2E.";
// "8a4b2e", "#8A4" and "#8A4B2E" are all codes. Anything else is "".
const pzHex = t => {
  const x = String(t || "").trim().replace(/^#/, "");
  return !/^([0-9a-f]{3}|[0-9a-f]{6})$/i.test(x) ? "" : `#${x.length === 3 ? [...x].map(c => c + c).join("") : x}`.toUpperCase();
};
// The same color, much lighter, or much darker when it is light already.
const pzPartner = hex => {
  const c = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16)), light = c[0] * .3 + c[1] * .59 + c[2] * .11 > 128;
  return `#${c.map(v => Math.min(255, Math.round(light ? v * .5 : v * 1.6 + 24)).toString(16).padStart(2, "0")).join("")}`.toUpperCase();
};

/* One window to add a color or change one. `save` gets { name, hex, pair_hex }. */
function pzColorForm({ title, yes, start = {}, save }) {
  const picker = (k, label, v) => `<span class="po-hx"><input type="color" data-p="${k}" aria-label="Pick the ${label}" value="${pzHex(v) || "#000000"}"><input class="pz-in" data-c="${k}" aria-label="${sentence(label)} code" spellcheck="false" autocomplete="off" placeholder="#8A4B2E" value="${esc(v || "")}"></span>`;
  const el = (box, k) => $(`[data-c="${k}"]`, box);
  const read = box => {
    const on = el(box, "on").checked;
    return { name: el(box, "name").value.trim(), hex: pzHex(el(box, "hex").value), pair_hex: on ? pzHex(el(box, "pair").value) : "", on };
  };
  return poForm({ title, url: urlName(title), yes, bodyCls: "po-col", leave: start.hex ? "Close without saving?" : "Close without adding it?",
    body: `<div class="po-sw" aria-hidden="true"></div><div><label>Name<input class="pz-in" data-first data-c="name" maxlength="48" placeholder="Oxide rust" value="${esc(start.name || "")}"></label>
      <p class="lb">Color</p>${picker("hex", "color", start.hex)}<label class="ck"><input type="checkbox" data-c="on"${start.pair_hex ? " checked" : ""}>Add a light or dark partner</label><div data-c="two"${start.pair_hex ? "" : " hidden"}>${
      picker("pair", "partner’s color", start.pair_hex)}</div><p class="dm0 bad" role="status" data-c="bad"></p></div>`,
    state: box => {
      const v = read(box);
      return { off: !v.hex || v.on && !v.pair_hex, typed: v.name !== (start.name || "") || el(box, "hex").value.trim() !== (start.hex || "") || v.pair_hex !== (start.pair_hex || "") };
    },
    save: box => { const { name, hex, pair_hex } = read(box); return save({ name, hex, pair_hex }); },
    mount: box => {
      const draw = () => {
        const v = read(box), typed = k => el(box, k).value.trim();
        $(".po-sw", box).innerHTML = v.hex ? `<i style="background:${v.hex}"></i>${v.pair_hex ? `<i style="background:${v.pair_hex}"></i>` : ""}` : "<span>No color yet</span>";
        el(box, "two").hidden = !v.on;
        for (const k of ["hex", "pair"]) {
          const wrong = !!typed(k) && !pzHex(typed(k)) && (k === "hex" || v.on);
          if (v[k === "hex" ? "hex" : "pair_hex"]) $(`[data-p="${k}"]`, box).value = pzHex(typed(k)).toLowerCase();
          el(box, k).setAttribute("aria-invalid", String(wrong));
        }
        el(box, "bad").textContent = $("[aria-invalid=true]", box) ? PZ_HEX_BAD : "";
      };
      // In front of the form's own listener, so its button reads the new state.
      $(".po-col", box).addEventListener("input", e => {
        const p = e.target.dataset.p;
        if (p) el(box, p).value = e.target.value.toUpperCase();
        if (e.target.dataset.c === "on" && e.target.checked && !el(box, "pair").value.trim()) { const h = pzHex(el(box, "hex").value); if (h) el(box, "pair").value = pzPartner(h); }
        draw();
      });
      draw();
    } });
}
const pzAddColor = (language = "") => pzColorForm({ title: "Add a color", yes: "Add it", save: async v => {
  await api("/api/references/swatch", { method: "POST", json: { ...v, name: v.name || undefined, language: language || undefined, approve: true } });
  say("Color added"); await pzRefresh({ band: false });
} });

/* Ask the script for colors. It takes a while, so the window closes and the
   result opens for review when it is ready. */
function pzFindColors(world = null, deep = false) {
  const used = uiGet("swatchBriefs", []);
  return poForm({ title: world ? `Find colors for ${world.name}` : deep ? "Look deeper for colors" : "Find colors", url: "find-colors", yes: "Find colors",
    note: "You review them before any are used.", leave: "Close without looking?",
    body: `<label>What’s missing?<textarea class="pz-ta" data-first rows="3" placeholder="You can leave this empty"></textarea></label>${
      used.length ? `<p class="po-rc">Used before ${used.map((u, i) => `<button type="button" class="pz-t" data-u="${i}">${esc(u)}</button>`).join("")}</p>` : ""}`,
    state: box => ({ off: false, typed: !!$("textarea", box).value.trim() }),
    save: box => { const note = $("textarea", box).value.trim(); setTimeout(() => pzFound(world, note, deep)); },
    mount: (box, foot) => { box.addEventListener("click", e => {
      const u = e.target.closest("[data-u]");
      if (u) { const t = $("textarea", box); t.value = used[+u.dataset.u]; t.focus(); foot(); }
    }); } });
}
async function pzFound(world, note, deep) {
  if (note) uiSet("swatchBriefs", [note, ...uiGet("swatchBriefs", []).filter(x => x !== note)].slice(0, 3));
  if (pz.busy.scan) return;
  pz.busy.scan = true; pzDraw({ soft: true });
  const job = working("Finding colors");
  let r = null;
  try { r = await api("/api/wizard/swatches", { method: "POST", json: { note, deep, ...(world ? { languages: [world.language] } : {}) } }); }
  catch (err) { oops(err, "No colors were found", [{ t: "Try again", go: () => pzFound(world, note, deep) }]); }
  job.done(); pz.busy.scan = false;
  if (activeView === "wizard") await pzRefresh({ band: false });
  if (!r) return;
  if (r.collisions?.length) problem("Some colors are too close", r.collisions.map(c => c.text).join(" "));
  const n = r.groups.reduce((t, g) => t + g.swatches.length, 0);
  if (!n) return say("No new colors found");
  // Never over something else the user has opened since.
  if (activeView === "wizard" && !$(".modal-scrim, #lightbox")) return pzReview(world);
  say(`${pzPlural(n, "color")} to review`);
}

/* Look over a palette: the ones the app found, or (`done`) the ones in use.
   Nothing is saved until the button at the bottom; that one press can be
   undone. */
function pzReview(world = null, done = false) {
  // The line it came with, unless that only says its name again.
  const said = s => { const t = String(s.cite || "").replace(/^[\s"“”\-–—]+|[\s"“”]+$/g, ""); return lowered(t) === lowered(s.name) ? "" : t; };
  const pick = sw => rampOrder(sw.filter(s => !!s.proposed !== done)).map(s => ({ id: s.ref_id, name: s.name || "", hex: s.hex, pair_hex: s.pair_hex || "", cite: said(s), main: !!s.hero, was: s }));
  const every = { name: "Every world", language: "", swatches: pz.d.loose_swatches };
  const groups = (world ? [world] : done ? [every] : [...pz.d.worlds, every]).map(w => ({ name: w.name, language: w.language, sw: pick(w.swatches),
    has: !done && w.swatches.some(s => !s.proposed && s.hero) })).filter(g => g.sw.length);
  if (!groups.length) return;
  const all = () => groups.flatMap(g => g.sw), left = g => g.sw.filter(s => !s.out), title = groups.length > 1 ? "Colors to review" : `Colors for ${groups[0].name === "Every world" ? "every world" : groups[0].name}`;
  // A world's palette needs its main color; one it already has will do.
  const open = g => g.language && left(g).length && !g.has && (!done || g.sw.some(s => s.was.hero)) && !left(g).some(s => s.main);
  const moved = s => s.name !== (s.was.name || "") || s.hex !== s.was.hex || s.pair_hex !== (s.was.pair_hex || "");
  const dirty = () => all().some(s => s.out || moved(s) || s.main !== !!s.was.hero);
  let busy = false, bad = "", box, shut;
  const settle = async (body, said) => {
    busy = true; bad = ""; draw();
    try {
      const r = await api("/api/references/swatches/settle", { method: "POST", json: body });
      shut();
      say(said, { undo: async () => { await api("/api/references/swatches/settle", { method: "POST", json: r.undo }); if (activeView === "wizard") await pzRefresh({ band: false }); } });
      await pzRefresh({ band: false });
    } catch (err) { busy = false; bad = err.offline ? "The app isn’t answering. Your choices are still here." : err.message; draw(); }
  };
  const save = () => {
    const kept = groups.flatMap(left), out = all().filter(s => s.out);
    return settle({ change: Object.fromEntries(kept.filter(moved).map(s => [s.id, { hex: s.hex, pair_hex: s.pair_hex, name: s.name }])),
      approve: done ? [] : kept.map(s => s.id), leave_out: out.map(s => s.id),
      main: kept.filter(s => s.main && !s.was.hero).map(s => s.id), not_main: [...out, ...kept.filter(s => !s.main)].filter(s => s.was.hero).map(s => s.id) },
    done ? "Colors saved" : `${pzPlural(kept.length, "color")} approved`);
  };
  const mayClose = how => {
    if (busy) return false;
    if (!dirty()) return true;
    if (how !== "outside") askConfirm({ title: "Close without saving?", text: "The colors stay as they were.", yes: "Close it", no: "Keep editing" }).then(x => x && shut());
    return false;
  };
  const draw = (focus = "") => {
    const body = $(".pz-wb", box), top = body.scrollTop, kept = groups.flatMap(left).length, n = all().length - kept, wait = groups.find(open);
    body.innerHTML = groups.map(g => `${groups.length > 1 ? `<h3 class="po-gh">${esc(g.name)}</h3>` : ""}<div class="po-bar" aria-hidden="true">${left(g).map(s => `<i style="flex:${s.main ? 2.4 : 1};${pzBand(s)}"></i>`).join("")}</div>
      <ul class="po-cl">${g.sw.map(s => {
        const called = s.name || s.hex, b = (f, t, l) => `<button type="button" class="pz-t" data-f="${f}" data-id="${esc(s.id)}" aria-label="${esc(l)}">${t}</button>`;
        return `<li class="${s.out ? "off" : ""}"><i><i style="background:${s.hex}"></i>${s.pair_hex ? `<i style="background:${s.pair_hex}"></i>` : ""}</i><span><b>${esc(pzCase(called))}</b><small>${esc(s.hex)}${s.pair_hex ? ` and ${esc(s.pair_hex)}` : ""}</small>${
          s.cite ? `<q>“${esc(s.cite)}”</q>` : ""}</span><span class="ac">${s.out ? "" : s.main ? "<em>Main color</em>" : g.language ? b("main", "Make main", `Make ${called} the main color`) : ""}${
          s.out ? "" : b("edit", "Change", `Change ${called}`)}${b("out", s.out ? "Put back" : "Leave out", `${s.out ? "Put back" : "Leave out"} ${called}`)}</span></li>`; }).join("")}</ul>`).join("")
      + (groups.some(g => g.language) ? `<p class="dm0 sp">The main color shows up most in sets, costumes and props.</p>` : "");
    body.scrollTop = top;
    const why = bad || (!kept ? done ? "Put one back, or press Remove colors." : "Put one back, or press Leave all out." : wait ? `Choose a main color${groups.length > 1 ? ` for ${wait.name}` : ""}.` : n ? `${n} left out` : "");
    $(".pz-wf", box).innerHTML = `<button type="button" class="pz-t" data-f="none"${busy ? " disabled" : ""}>${done ? "Remove colors" : "Leave all out"}</button><p class="dm0${bad ? " red" : ""}" role="${bad ? "alert" : "status"}">${esc(why)}</p><span class="pz-sp"></span>${
      poB(busy ? "Saving" : done ? "Save" : kept ? `Approve ${pzPlural(kept, "color")}` : "Approve", { cls: "main", at: `data-f="go"${busy || !kept || wait || done && !dirty() ? " disabled" : ""}` })}`;
    if (focus) ($(focus, box) || $("[data-shut]", box)).focus({ preventScroll: true });
  };
  return pzWindow("review-colors", title, `${pzTop(title)}<div class="pz-wb"></div><div class="pz-wf"></div>`, (el, close) => {
    box = el; shut = close;
    draw();
    box.addEventListener("click", async e => {
      const b = e.target.closest("[data-f]");
      if (!b || busy) return;
      const f = b.dataset.f, g = groups.find(x => x.sw.some(s => s.id === b.dataset.id)), s = g?.sw.find(x => x.id === b.dataset.id);
      if (f === "main") { g.sw.forEach(x => { x.main = x === s; }); draw(`[data-f=out][data-id="${CSS.escape(s.id)}"]`); }
      if (f === "out") { s.out = !s.out; if (s.out) s.main = false; draw(`[data-f=out][data-id="${CSS.escape(s.id)}"]`); }
      if (f === "edit") await pzColorForm({ title: "Change this color", yes: "Change it", start: s, save: v => { Object.assign(s, v); draw(`[data-f=edit][data-id="${CSS.escape(s.id)}"]`); } });
      if (f === "go") save();
      if (f === "none" && !done) settle({ leave_out: all().map(x => x.id) }, "Colors left out");
      if (f === "none" && done) {
        const n = all().length;
        if (!(await askConfirm({ title: n === 1 ? "Remove this color?" : `Remove these ${n} colors?`, text: `New takes stop using ${n === 1 ? "it" : "them"}. This can’t be undone.`, yes: n === 1 ? "Remove it" : "Remove them", no: n === 1 ? "Keep it" : "Keep them" }))) return;
        busy = true; draw();
        try { for (const x of all()) await api(`/api/references/${x.id}`, { method: "DELETE" }); shut(); say(n === 1 ? "Color removed" : "Colors removed"); }
        catch (err) { shut(); oops(err, "Some colors weren’t removed"); }
        await pzRefresh({ band: false });
      }
    });
  }, { mayClose });
}

/* A style, told by its pictures. The words it adds to a take are folded away. */
function readStyle(st, use = null) {
  const shots = plateShots(plateKey(st)).slice(0, 3), art = shots.length ? shots : [styleArt(st)?.src].filter(Boolean);
  const pics = art.map(src => ({ src, name: st.name }));
  return pzWindow(urlName(st.name), st.name, `${pzTop(st.name)}<div class="pz-wb">${art.length ? `<div class="po-3 n${art.length}">${art.map((src, i) => `<button type="button" data-i="${i}" aria-label="${esc(st.name)}, picture ${i + 1}, open it larger">${pzImg(src)}</button>`).join("")}</div>` : ""}
    <p class="po-ld">${esc(st.description || st.desc || st.principle || "")}</p>${st.principle && (st.description || st.desc) ? `<p class="pz-body sp">${esc(st.principle)}</p>` : ""}${
    st.prompt ? `<details class="po-de"><summary>The words sent with every take</summary><p>${esc(st.prompt)}</p></details>` : ""}</div>${
    use ? `<div class="pz-wf"><span class="pz-sp"></span>${poB("Use this look", { cls: "main", at: "data-f=use" })}</div>` : ""}`, (box, close) => {
    box.addEventListener("click", e => {
      const b = e.target.closest("[data-i], [data-f=use]");
      if (!b) return;
      if (b.dataset.i) openLightbox(pics, +b.dataset.i); else { close(); use(); }
    });
  }, { size: "lg" });
}
function pzColorWindow() {
  const stop = pzStop("narrative");
  return pzWindow("color", "Color", `${pzTop("Color", "One palette per world")}<div class="pz-wb"></div><div class="pz-wf"><button type="button" class="pz-t" data-c="add">Add a color</button><button type="button" class="pz-t" data-c="pics">Add pictures</button><span class="pz-sp"></span>${
    stop ? `<span class="pz-dim">${esc(stop.t)}</span>` : `<button type="button" class="pz-t" data-c="deep">Look deeper</button><button type="button" class="pz-b main" data-c="scan">Find colors</button>`}</div>`, (box, close) => {
    const draw = () => {
      const loose = pz.d.loose_swatches, plates = pz.refs.filter(r => roleHead(r.role) === "COLOR_PALETTE" && !swatchNotes(r.notes).hex);
      const row = (name, sw, id) => { const ok = sw.filter(s => !s.proposed), prop = sw.length - ok.length; return `<div class="pz-tr"><div><b>${esc(name)}</b>${ok.length ? `<span class="pz-strip">${rampOrder(ok).map(s => `<i style="${pzSw(s)}"></i>`).join("")}</span>` : `<p class="pz-dim">No colors yet</p>`}</div>${
        prop ? `<button type="button" class="pz-b" data-c="review" data-w="${id}">Review ${prop}</button>` : ok.length ? `<button type="button" class="pz-b" data-c="edit" data-w="${id}">Edit</button>` : ""}</div>`; };
      const all = pz.d.worlds.flatMap(w => w.swatches).concat(loose).filter(s => s.proposed);
      $(".pz-wb", box).innerHTML = `${all.length ? `<div class="pz-ac"><b>${pzPlural(all.length, "suggested color")}</b><button type="button" class="pz-b" data-c="all">Review them</button></div>` : ""}${
        pz.d.worlds.filter(w => w.language).map(w => row(w.name, w.swatches, w.id)).join("")}${loose.length ? row("Every world", loose, "") : ""}${
        plates.length ? `<h3>Palette pictures</h3><div class="pz-ths">${plates.map(r => `<span class="pz-th on">${pzImg(`/api/references/${r.id}/image?size=thumb`)}</span>`).join("")}</div>` : ""}
        <label>In your own words<textarea class="pz-ta" rows="3" data-c="words">${esc(pz.d.answers.palette)}</textarea></label>`;
    };
    box.onchange = async e => { if (e.target.dataset.c !== "words") return; try { await api("/api/wizard/interview", { method: "PUT", json: { palette: e.target.value.trim() } }); pz.d.answers.palette = e.target.value.trim(); } catch (err) { oops(err, "Your change wasn’t saved"); } };
    box.onclick = async e => {
      const b = e.target.closest("button[data-c]");
      if (!b) return;
      const c = b.dataset.c, w = pzWorld(b.dataset.w), sw = w ? w.swatches : pz.d.loose_swatches;
      if (c === "add") await pzAddColor();
      if (c === "pics") await new Promise(r => pzFiles(async f => { await pzAddAnchor("COLOR_PALETTE", f); r(); }));
      // One window at a time: the find closes this one and opens the review.
      if (c === "scan" || c === "deep") { close(); return pzFindColors(null, c === "deep"); }
      if (c === "review" || c === "edit") await pzReview(w || { name: "Every world", language: "", swatches: sw }, c === "edit");
      if (c === "all") await pzReview();
      await pzRefresh({ band: false });
      if (box.isConnected) draw();
    };
    draw();
  }, { size: "lg" });
}

/* ---- what the buttons do ---- */

const pzVal = i => $(`#pz [data-i="${i}"]`)?.value.trim() ?? "";
const pzLines = i => pzVal(i).split("\n").map(x => x.trim()).filter(Boolean);
/* Do one thing, say so, and draw what the server now holds. */
async function pzDo(fn, said = "", { save = false } = {}) {
  try { await fn(); } catch (err) {
    // What was typed is still in its box; it is sent again once the app answers.
    if (err.offline && save) whenBack("design", () => $("#pz") && pzDo(fn, said, { save }));
    return pzOops(err);
  }
  if (save) pzEdited();
  if (said) say(said);
  await pzRefresh();
  return true;
}
async function pzBusy(key, fn, said) {
  pz.busy[key] = true; pzDraw({ soft: true });
  try { await fn(); if (said) say(said); } catch (err) { pzOops(err, "That didn’t work"); }
  delete pz.busy[key];
  await pzRefresh();
}
const pzVerdict = (id, status) => api(`/api/references/${id}/status`, { method: "POST", json: { status, reason: "CHOSEN IN PRODUCTION DESIGN" } });
async function pzCastOne(u) {
  return api("/api/subjects", { method: "POST", json: { name: u.name, kind: u.kind, subtitle: u.subtitle || "", traits: u.traits || [], description: u.description || "", source: "screenplay analysis" } });
}
async function pzSaveBible(text, said = "Saved to the Art Bible") {
  if (!text.trim()) return problem("The Art Bible wasn’t saved", "It can’t be empty.");
  pz.conflicts = null;      // it was about the text before this
  await pzDo(() => api("/api/style-bible", { method: "PUT", json: { text } }), said, { save: true });
}

/* Write the whole Bible from the look, the worlds and the answers. */
async function pzWriteBible() {
  const a = pz.a || {}, iv = pz.d.answers, named = k => (a[k] || []).filter(x => x.status !== "PROPOSED" && String(x.name || "").trim());
  if (pz.writing) return;
  pz.writing = "Writing the Art Bible"; pz.conflicts = null; pzEdited(); pzDraw();
  try {
    const qa = pz.d.questions.filter(q => q.answer).map(q => `Q: ${q.q} / A: ${q.answer}`);
    const roles = [...PZ_LOOKS.map(l => l.role), "COLOR_PALETTE"];
    const r = await api("/api/wizard/draft-bible", { method: "POST", json: { answers: { ...iv,
      worlds: named("design_worlds").map(w => ({ name: w.name.trim(), notes: (w.description || "").trim(), keywords: w.keywords || [] })),
      environments: named("environments").map(e => ({ name: e.name.trim(), notes: (e.notes || "").trim() })),
      notes: [iv.notes, ...qa].filter(Boolean).join("\n"),
      ref_ids: pz.refs.filter(x => roles.includes(roleHead(x.role)) && x.status === "APPROVED").map(x => x.id) } } });
    await api("/api/style-bible", { method: "PUT", json: { text: r.markdown } });
    pz.writing = "Mixing the palettes"; pzDraw({ soft: true });
    let color = "";
    try { await api("/api/wizard/swatches", { method: "POST", json: { note: "", deep: false } }); } catch (err) { color = err.message; }
    if (color) problem("The colors weren’t updated", `${color} The Art Bible itself is saved.`); else say("Art Bible saved");
  } catch (err) { pzOops(err); }
  pz.writing = "";
  await pzRefresh();
}

/* What a second read of the script keeps, adds and replaces. */
const askRerun = () => new Promise(done => {
  let yes = false;
  const col = (h, lines) => `<section><h3>${h}</h3><ul>${lines.map(x => `<li>${x}</li>`).join("")}</ul></section>`;
  pzWindow("read-again", "Read the script again", `${pzTop("Read the script again")}<div class="pz-wb"><div class="pz-g3 facts">${
    col("Kept", ["Worlds you have", "Their words and locations", "Questions you answered", "Your cast", "Act names you typed"])}${
    col("Added", ["New worlds, for you to keep or remove"])}${
    col("Replaced", ["The logline", "Open questions", "Suggested worlds you never kept", "Act names you didn’t type"])}</div></div><div class="pz-wf"><span class="pz-sp"></span><button type="button" class="pz-b" data-shut>Cancel</button><button type="button" class="pz-b main" data-f="go">Read it again</button></div>`,
    (box, close) => { $("[data-f=go]", box).onclick = () => { yes = true; close(); }; }, { size: "lg" }).then(() => done(yes));
});

const pzActions = {
  go: v => pdOpen(v), item: v => pdOpen(pz.tab, v, { from: pz.from, walk: pzWalk() }), world: v => pdOpen("worlds", v), walk: v => { const ids = v.split(" "); pzWalkFrom(ids, ids[0], "overview"); },
  person: v => pz.tab === "cast" && !pz.id && pz.filt === "wait" ? pzWalkFrom(pz.d.cast.filter(pzWaits).map(c => c.id), v, "cast") : pdOpen("cast", v), place: v => pdOpen("locations", v), section: v => { pz.ed = ""; pdOpen("art-bible", v); },
  back: () => pz.from.go(), settings: () => openModels(), script: () => showView("screenplay"), scenes: () => { uiSet("openSpec", ""); showView("specs"); },
  breakdown: v => { uiSet("openSpec", v); showView("specs"); },
  edit: v => { pz.ed = v; pzDraw(); $("#pz textarea, #pz .pz-edit input")?.focus({ preventScroll: true }); }, cancel: () => { pzEdited(); pzDraw(); },
  make: pzMakeWindow, stop: () => { pz.stop = true; pzDraw({ soft: true }); }, time: pzTimeWindow, questions: () => pzQuestions(pz.d.questions.some(q => !q.answer && !q.later) ? null : pz.d.questions.findIndex(q => !q.answer)), color: pzColorWindow, pick: pzPick,
  filt: v => { pz.filt = v; pzDraw(); }, act: v => { pz.act = isNaN(+v) ? v : +v; pz.find = ""; pzDraw(); },

  build: async () => {
    const period = pzVal("t1"), place = pzVal("t2");
    pz.busy.build = true;
    try {
      await api("/api/wizard/interview", { method: "PUT", json: { period, place } });
      // The read starts the build itself when it is in. One of an earlier
      // draft is not built from: this draft is read first.
      if (pz.d.has_read && !pz.d.older_read) await api("/api/world/build", { method: "POST" }); else await startRead();
    } catch (err) { pzOops(err); }
    pz.busy.build = false;
    await pzRefresh();
  },
  finish: () => !pz.d.story.stated ? pzTimeWindow() : pzDo(() => api("/api/world/build", { method: "POST" })),
  rerun: async () => {
    if (pz.d.older_read) return problem("Read your new draft first", "The world is built from what was read.", [{ t: "Read this draft", go: () => pzActions.reread() }]);
    const stop = pzStop("narrative", { bible: false }) || pzStop("image", { bible: false });
    if (stop) return problem("This can’t start yet", stop.t);
    if (!pz.d.story.stated) return pzTimeWindow();
    if (!(await askConfirm({ title: "Make what’s missing?", text: "It also redraws pictures your changes left out of date. Everything you changed stays. It can take up to an hour, and your account is charged for the pictures.", yes: "Start", no: "Not now" }))) return;
    pzDo(() => api("/api/world/build", { method: "POST", json: { rerun: true } }));
  },
  reread: async () => {
    const stop = pzStop("narrative", { bible: false });
    if (stop) return problem("This can’t start yet", stop.t);
    if (!(await askRerun())) return;
    try { await startRead("The script has been read again"); say("Reading the script"); } catch (err) { pzOops(err, "The script wasn’t read"); }
  },

  approve: async v => {
    let g;
    try { g = await api("/api/design/approve", { method: "POST", json: { what: v } }); } catch (err) { return pzOops(err, "It wasn’t approved"); }
    say(g.can_break_down ? "Approved. You can break down scenes now" : v === "look" ? "Look approved. The worlds are next" : "Worlds approved. The look is next");
    await pzRefresh();
    if (activeView === "wizard") pdOpen(g.can_break_down ? "overview" : v === "look" ? "worlds" : "look");
  },
  suggest: () => pzBusy("suggest", async () => { pz.suggest = (await api("/api/wizard/suggest-anchors", { method: "POST", json: { force: false } })).proposals || {}; }),
  suggested: async v => { const l = PZ_LOOKS.find(x => x.k === v), s = pz.suggest[v]; await pzDo(async () => { await api("/api/wizard/interview", { method: "PUT", json: { [l.field]: s.value } });
    if (v === "cinematography") await saveCineSetting({ key: styleFor(l.lib(), s.value)?.key || "" }); }, `${l.h}: ${s.name}`); },
  words: v => askText(v === "never" ? "Never" : "Standing notes", v === "never" ? "What it must never look like" : "Anything every picture should know", { url: `words-${v}`, value: pz.d.answers[v], textarea: true,
    save: async x => { await api("/api/wizard/interview", { method: "PUT", json: { [v]: x } }); await pzRefresh(); } }),
  "tl-kind": v => { uiSet("tlKind", v); tlDraw(); },
  "tl-pick": () => tlNow().cast ? tlCastWindow() : tlPlaceWindow(),
  "tl-fold": () => { pz.tl.mo = !pz.tl.mo; tlDraw(); },
  "tl-model": v => { const on = tlNow().on.map(m => m.id); uiSet("tlModels", on.includes(v) ? on.filter(x => x !== v) : [...on, v]); tlDraw(); },
  try: async () => {
    const c = tlNow();
    if (tlSays(c).off) return;
    if (await tlSpend(() => api("/api/look-tests", { method: "POST", json: { kind: c.cast ? "cast" : "location", subject: c.id, providers: c.on.map(m => m.id) } }))) {
      Object.assign(pz.tl, { open: "", ask: "" }); tlDraw(); tlShow("nearest");
    }
  },
  "tl-more": v => { const [id, provider] = v.split("|"); return tlSpend(() => api(`/api/look-tests/${id}/pictures`, { method: "POST", json: { provider } })); },
  "tl-retry": v => { const [id, n] = v.split("|"); return tlSpend(() => api(`/api/look-tests/${id}/pictures`, { method: "POST", json: { retry: +n } })); },
  "tl-default": async v => {
    const m = pz.tl.models.find(x => x.id === v);
    // The models chosen here stay as they are when the default changes.
    if (!uiGet("tlModels", null)) uiSet("tlModels", tlNow().on.map(x => x.id));
    try { await api("/api/settings", { method: "POST", json: { preferred_provider: v } }); say(`New pictures now use ${m.label}`); await pzLoad(); } catch (err) { return pzOops(err); }
    tlRefresh();
  },
  "tl-zoom": v => {
    const [id, n] = v.split("|"), t = tlTest(id), it = t.pictures.filter(p => p.status === "ready");
    openLightbox(it.map(p => ({ src: tlSrc(p, ""), name: `${t.name}, ${p.label}  ·  ${tlWhen(t.created_at)}${t.earlier_look ? ", made with an earlier look" : ""}` })), Math.max(0, it.findIndex(p => p.n === +n)));
  },
  "tl-open": v => { Object.assign(pz.tl, { open: v, ask: "" }); tlDraw(); tlShow("start"); },
  "tl-back": () => { pz.tl.open = ""; tlDraw(); tlShow("start"); },
  "tl-all": () => { pz.tl.all = true; tlDraw("[data-a=tl-open]"); },
  "tl-ask": v => { Object.assign(pz.tl, { ask: v, askAt: "top" }); tlDraw("[data-a=tl-del]"); },
  "tl-ask-row": v => { Object.assign(pz.tl, { ask: v, askAt: "row" }); tlDraw("[data-a=tl-del]"); },
  "tl-keep": v => { const row = pz.tl.askAt === "row"; pz.tl.ask = ""; tlDraw(`[data-a=${row ? "tl-ask-row" : "tl-ask"}][data-v="${v}"]`); },
  "tl-del": async v => {
    try { await api(`/api/look-tests/${v}`, { method: "DELETE" }); say("Test deleted"); } catch (err) { pzOops(err, "The test wasn’t deleted"); }
    Object.assign(pz.tl, { ask: "", open: pz.tl.open === v ? "" : pz.tl.open });
    tlRefresh("[data-a=tl-pick]");
  },
  "tl-again": v => {
    const t = tlTest(v), live = new Set(t.pictures.filter(p => p.live).map(p => p.provider));
    tlChose(t.kind, t.subject);
    if (live.size) uiSet("tlModels", [...live]);
    tlDraw(); say("Ready to render in the look you have now");
    $("#pz .tl").scrollIntoView({ block: "start" });
    $("#pz .tl [data-a=try]:not(:disabled)")?.focus({ preventScroll: true });
  },

  "add-world": () => askForm({ title: "Add a world", url: "add-a-world", yes: "Add it", leave: "Close without adding it?",
    fields: [{ name: "name", label: "Name", need: "Give it a name." }, { name: "description", label: "What defines its look", textarea: true }],
    save: async v => { const w = await api("/api/worlds", { method: "POST", json: v }); await pzLoad(); setTimeout(() => { pdOpen("worlds", w.id); updateBand(); }); } }),
  draw: v => pzMake([{ kind: "world", id: v, name: pzWorld(v).name }]),
  "zoom-world": v => { const w = pzWorld(v), full = u => u.replace(/\?size=md$/, ""); openLightbox(w.pictures.map(p => ({ src: full(p.url), name: `${w.name}, ${p.name}` })), Math.max(0, w.pictures.findIndex(p => p.key === w.picture.key))); },
  "main-world": v => pzDo(() => api(`/api/worlds/${pz.id}/picture`, { method: "POST", json: { key: v } }), "Key image changed"),
  previous: v => { const [kind, name] = v.split("|"); pzDo(() => api("/api/design-languages/previews/restore", { method: "POST", json: { kind, name } }), "The previous picture is back"); },
  cover: v => { const w = pzWorld(v); pzBusy("cover" + v, () => api("/api/bible/cover", { method: "POST", json: { kind: w.language ? "language" : "environment", name: w.language || w.air[0].name } }), "Added to the Art Bible"); },
  confirm: v => pzDo(() => api(`/api/worlds/${v}`, { method: "PUT", json: { confirm: true } }), "Kept"),
  own: v => pzDo(() => api(`/api/worlds/${v}`, { method: "PUT", json: { own: true } }), "It stays separate"),
  merge: v => { const [id, into] = v.split("|"); pzMergeWorld(id, into); },
  "save-world": v => {
    const w = pzWorld(v), air = {};
    w.air.forEach((e, i) => { const t = pzVal(`w-air-${i}`); if (t !== e.text) air[e.name] = t; });
    if (!w.air.length && pzVal("w-air-new")) air[""] = pzVal("w-air-new");
    const json = { name: pzVal("w-name"), description: pzVal("w-desc"), keywords: pzVal("w-keys").split(",").map(x => x.trim()).filter(Boolean), air };
    if ($("#pz [data-i=w-build]")) Object.assign(json, { build: pzLines("w-build"), exclude: pzLines("w-no") });
    let r = null;
    pzDo(async () => { r = await api(`/api/worlds/${v}`, { method: "PUT", json }); say(r.in_bible ? "Saved to the Art Bible" : "Saved"); }, "", { save: true });
  },
  derive: async v => { try { const r = await api(`/api/screenplay/keywords?name=${encodeURIComponent(v)}`); if (!r.available || !r.hits) return problem("No words were found", `The script never mentions ${v}.`); $("#pz [data-i=w-keys]").value = r.keywords.join(", "); } catch (err) { pzOops(err); } },
  "add-air": v => askForm({ title: "Add a place type", url: "add-a-place-type", yes: "Add it", leave: "Close without adding it?",
    fields: [{ name: "name", label: "Name", placeholder: "Forest", need: "Give it a name." },
      { name: "text", label: "Light and air", textarea: true, placeholder: "Soft green light through the trees, mist near the ground", need: "Say how it looks." }],
    save: async x => { await api(`/api/worlds/${v}`, { method: "PUT", json: { air: { [x.name]: x.text } } }); say(`${x.name} added`); await pzRefresh(); } }),
  "delete-world": async v => {
    const w = pzWorld(v);
    if (!(await askConfirm({ title: `Delete ${w.name}?`, text: "Its pictures and its words in the Art Bible stay. Reading the script again can bring it back.", yes: "Delete it", no: "Keep it" }))) return;
    try { await api(`/api/worlds/${v}`, { method: "DELETE" }); pzEdited(); pz.id = ""; say(`${w.name} deleted`); } catch (err) { return pzOops(err, `${w.name} wasn’t deleted`); }
    syncUrl(false); pzRefresh();
  },
  "add-color": v => pzAddColor(v),
  colors: v => pzReview(pzWorld(v), true), review: v => pzReview(pzWorld(v)),
  scan: v => pzFindColors(pzWorld(v)), deep: v => pzFindColors(pzWorld(v), true),

  cast: async v => { const u = pz.d.uncast.find(x => x.name === v); pzDo(() => pzCastOne(u), `${u.show} added to the cast`); },
  "cast-all": v => pzDo(async () => { for (const u of pz.d.uncast.filter(x => x.kind === v)) await pzCastOne(u); }, "Added to the cast"),
  "cast-new": () => pzWindow("add-to-cast", "Add to the cast", `${pzTop("Add to the cast")}<div class="pz-wb pz-form one"><label>Name<input class="pz-in" data-first data-f="name"></label><label>What is it?<select class="pz-sel" data-f="kind"><option value="CHARACTER">A person</option><option value="VEHICLE">A vehicle</option><option value="PROP">A prop</option></select></label></div><div class="pz-wf"><span class="pz-sp"></span><button type="button" class="pz-b main" data-f="go" disabled>Add</button></div>`, (box, close) => {
    const n = $("[data-f=name]", box), go = $("[data-f=go]", box);
    n.oninput = () => { go.disabled = !n.value.trim(); };
    n.onkeydown = e => { if (e.key === "Enter" && !go.disabled) go.click(); };
    go.onclick = async () => { try { const m = await pzCastOne({ name: n.value.trim(), kind: $("[data-f=kind]", box).value }); await pzLoad(); close(); pdOpen("cast", m.id); updateBand(); } catch (err) { pzOops(err); } };
  }),
  uncast: async v => {
    const c = pzCast(v);
    if (!(await askConfirm({ title: `Take ${c.show} out of the cast?`, text: "The pictures stay in Reference.", yes: "Take out", no: "Keep" }))) return;
    try { await api(`/api/subjects/${v}`, { method: "DELETE" }); pz.id = ""; say(`${c.show} is out of the cast`); } catch (err) { return pzOops(err); }
    syncUrl(false); pzRefresh();
  },
  render3: v => pzMake([1, 2, 3].map(() => ({ kind: "cast", id: v, name: pzCast(v).show }))),
  render1: v => pzMake([{ kind: "cast", id: v, name: pzCast(v).show }]),
  // A picture is added beside the ones there are; only the first is the key image.
  upload: v => pzFiles(files => pzDo(async () => { const c = pzCast(v);
    for (const f of files) { const fd = new FormData(); fd.append("file", f); await api(`/api/subjects/${v}/reference`, { method: "POST", body: fd }); }
    if (!c.pictures.length) for (const r of c.waiting) await pzVerdict(r.id, "REJECTED");
    delete pz.fail[v]; }, files.length === 1 ? "Picture added" : `${files.length} pictures added`)),
  "see-pic": v => { pz.pic = v; pzDraw(); },
  "keep-pic": v => pzDo(() => pzPicture(v, "back"), "Added to their pictures"),
  "key-pic": v => pzDo(async () => { if (pzCast(pz.id).waiting.some(r => r.id === v)) await pzPicture(v, "back");
    await api(`/api/subjects/${pz.id}/main`, { method: "POST", json: { ref_id: v } }); }, "Key image changed"),
  "drop-pic": v => pzDo(async () => { await pzPicture(v, "out"); if (pz.pic === v) pz.pic = ""; }, "Removed. It is kept under Choose from renders"),
  renders: () => pzRenders(),
  "use-ref": async v => { const c = pzCast(pz.id); const ok = await pzDo(async () => { await pzVerdict(v, "APPROVED"); await api(`/api/subjects/${c.id}/main`, { method: "POST", json: { ref_id: v } });
    for (const r of c.waiting) if (r.id !== v) await pzVerdict(r.id, "REJECTED"); }, c.kind === "CHARACTER" ? `${pzShort(c)} has a face` : `${pzShort(c)} has a picture`); if (ok) pzWalkOn(c.id); },
  reject: async v => { if (await pzDo(async () => { for (const r of pzCast(v).waiting) await pzVerdict(r.id, "REJECTED"); }, "Saved")) pzWalkOn(v); },
  "use-lib": v => pzDo(async () => { await api(`/api/subjects/${pz.id}/link`, { method: "POST", json: { ref_id: v } }); await api(`/api/subjects/${pz.id}/main`, { method: "POST", json: { ref_id: v } }); }, "Picture added"),
  "zoom-ref": v => { const c = pzCast(pz.id), all = [...c.waiting, ...c.pictures]; openLightbox(all.map(r => ({ src: `/api/references/${r.id}/image`, name: c.show })), all.findIndex(r => r.id === v)); },
  "save-person": v => pzDo(() => api(`/api/subjects/${v}`, { method: "PUT", json: { description: pzVal("p-desc"), traits: pzLines("p-traits") } }), "Saved", { save: true }),
  heritage: v => {
    const c = pzCast(v);
    return askForm({ title: c.show, url: "heritage", fields: [{ name: "heritage", label: "Heritage", value: c.heritage, hint: "“Mexican-American”, or “white, Irish descent”" },
      { name: "altered", label: "Altered body", value: c.altered, hint: "“Cybernetic left arm”. Empty for an ordinary person" }],
      save: async x => { await api(`/api/subjects/${v}`, { method: "PUT", json: { heritage: x.heritage, ...(x.altered !== c.altered ? { altered: x.altered } : {}) } }); await pzRefresh(); } });
  },

  "l-render": v => pzDo(() => api(`/api/locations/${v}/picture`, { method: "POST" })),
  "l-upload": v => pzFiles(files => pzDo(async () => { for (const f of files) { const fd = new FormData(); fd.append("file", f); await api(`/api/locations/${v}/upload`, { method: "POST", body: fd }); } }, "Picture added")),
  "l-draft": v => pzBusy("d" + v, () => api(`/api/locations/${v}/draft`, { method: "POST", json: {} }), "Drafted. Change anything"),
  "l-pic": async v => { const [what, id] = v.split("|");
    if (what === "reject" && pzPlace(pz.id).pictures.find(p => p.id === id)?.status === "APPROVED"
      && !(await askConfirm({ title: "Remove this picture?", text: "New takes here stop using it. Approved panels stay as they are.", yes: "Remove it", no: "Keep it", picture: `/api/references/${id}/image?size=md` }))) return;
    pzDo(() => api(`/api/locations/${pz.id}/pictures/${id}`, { method: "POST", json: { do: what } }), what === "reject" ? "Removed" : what === "accept" ? "Picture added" : "Key image changed"); },
  "l-drop": v => { const [f, i] = v.split("|"); pzSavePlace(pz.id, { [f]: pzPlace(pz.id)[f].filter((_, k) => k !== +i) }); },
  "l-split": v => { const n = pzPlace(pz.id).headings.find(h => h.heading === v).name; pzDo(() => api(`/api/locations/${pz.id}/names`, { method: "POST", json: { remove: v } }), `${n} is its own location again`); },
  "save-place": v => pzSavePlace(v, { description: pzVal("l-desc") }),
  "zoom-place": v => { const l = pzPlace(pz.id), all = l.pictures.filter(p => p.status !== "REJECTED"); openLightbox(all.map(p => ({ src: `/api/references/${p.id}/image`, name: [l.name, p.name].filter(Boolean).join(", ") })), Math.max(0, all.findIndex(p => p.id === v))); },
  acts: () => pzActsWindow(),

  "save-section": v => { const m = pzSections(pz.bible.text), s = m.secs.find(x => x.key === v); pzSaveBible([...m.lines.slice(0, s.from), "", ...pzVal("b-text").split("\n"), "", ...m.lines.slice(s.to)].join("\n").replace(/\n{3,}/g, "\n\n")); },
  "save-bible": () => pzSaveBible(pzVal("b-all")),
  "never-drop": v => pzBan(pz.d.prohibited.filter((_, i) => i !== +v), "Removed"),
  "write-bible": pzWriteBible,
  rewrite: async () => {
    const x = await askConfirm({ title: "Write the Art Bible again?", text: "It’s written from your look, your worlds and your cast. The text you have now is replaced, and you can’t get it back. Download it first to keep it.", yes: "Write it again", no: "Keep this one", extra: "Download it" });
    if (x === "extra") pzActions.download(); else if (x) pzWriteBible();
  },
  check: () => pzBusy("check", async () => { pz.conflicts = await api("/api/bible/self-check", { method: "POST", json: {} }); }),
  download: () => { const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([pz.bible.text], { type: "text/markdown" })); a.download = "Art Bible.md"; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000); },
};

async function pzMergeWorld(id, into) {
  const w = pzWorld(id);
  if (!(await askConfirm({ title: `Merge ${w.name} into ${into}?`, text: "Its cast, locations and words move across. Its pictures are kept.", yes: "Merge them", no: "Keep both" }))) return pzDraw();
  try { const r = await api("/api/design-languages/merge", { method: "POST", json: { kind: "language", from: w.language, into } }); pzEdited(); say(`Merged into ${r.kept}`); await pzLoad(); pz.id = pz.d.worlds.find(x => x.language === r.kept)?.id || ""; syncUrl(false); updateBand(); pzDraw(); }
  catch (err) { pzOops(err); }
}
async function pzSavePlace(lid, fields) {
  const l = pzPlace(lid), n = l.used_in.length, words = !("world" in fields) || l.set_up;
  await pzDo(() => api(`/api/locations/${lid}?base=${l.version}`, { method: "PUT", json: fields }), words ? n ? `Saved. ${pzPlural(n, "breakdown")} can use the changes` : "Saved" : "World changed", { save: "description" in fields });
}
async function pzJoin(lid, heading, confirm = false) {
  const url = `/api/locations/${lid}/names`, l = pzPlace(lid), name = pz.d.places.locations.flatMap(x => x.headings).find(h => h.heading === heading)?.name || heading;
  try { await api(url, { method: "POST", json: { add: heading, confirm } }); say(`${name} is now part of ${l.name}`); }
  catch (err) {
    const ask = err.detail?.ask;
    if (ask && !confirm) { if (await askConfirm({ title: `Is ${name} part of ${l.name}?`, text: ask, yes: "Add it", no: "Leave it out" })) return pzJoin(lid, heading, true); }
    else pzOops(err);
  }
  pzRefresh();
}
function pzActsWindow() {
  const acts = pzActs().filter(a => a.own), stop = pzStop("narrative", { bible: false });
  return pzWindow("acts", "Name the acts", `${pzTop("Name the acts")}<div class="pz-wb pz-form one">${acts.map((a, i) => `<label>Act ${a.roman}<input class="pz-in"${i ? "" : " data-first"} data-n="${a.n}" value="${esc(a.title)}"></label>`).join("")}</div>
    <div class="pz-wf">${stop ? `<span class="pz-dim">${esc(stop.t)}</span>` : `<button type="button" class="pz-t" data-f="read">Name them from the script</button>`}<span class="pz-sp"></span><button type="button" class="pz-b main" data-f="save">Save</button></div>`, (box, close) => {
    const read = $("[data-f=read]", box);
    if (read) read.onclick = async () => { read.disabled = true; read.textContent = "Reading the script"; try { await api("/api/wizard/acts", { method: "POST", json: {} }); close(); pzRefresh(); } catch (err) { pzOops(err); read.disabled = false; read.textContent = "Name them from the script"; } };
    $("[data-f=save]", box).onclick = async () => {
      try {
        const a = await api("/api/wizard/analysis"), was = a.acts || [];
        a.acts = $$("input", box).map(x => ({ n: +x.dataset.n, title: x.value.trim().toUpperCase(), turn: was.find(y => Number(y.n) === +x.dataset.n)?.turn || "" })).filter(x => x.title);
        markHandEdited(a, "acts");
        await api("/api/wizard/analysis", { method: "PUT", json: a });
        close(); pzRefresh();
      } catch (err) { oops(err, "Your change wasn’t saved"); }
    };
  });
}

/* ---- one set of handlers for the whole page ---- */

function pzClick(e) {
  const b = e.target.closest("[data-a]");
  if (b && !b.disabled) pzActions[b.dataset.a]?.(b.dataset.v);
}
async function pzChange(e) {
  const t = e.target, i = t.dataset.i || "", v = t.value;
  if (i === "sort") { pz.sort = v; $("#pz-rows").innerHTML = pzPlaceRows(); return; }
  if (i === "section") return pzActions.section(v);
  if (i === "p-world") return pzDo(() => api(`/api/subjects/${pz.id}`, { method: "PUT", json: { design_language: v } }), "World changed");
  if (i.startsWith("l-world-")) return pzSavePlace(t.dataset.lid, { world: v });
  if (i === "l-join" && v) return pzJoin(pz.id, v);
  if (i === "merge-into" && v) return pzMergeWorld(pz.id, v);
  if (i === "move-air" && v) return pzDo(() => api("/api/worlds/link", { method: "PUT", json: { environment: t.dataset.name, world: v === "*" ? "" : v } }), "Moved");
  if (i === "l-include" || i === "l-exclude") return pzAddLine(t);
}
/* Enter and leaving the box both add it; only the first of the two counts. */
function pzAddLine(t) {
  const f = t.dataset.i.slice(2), v = t.value.trim(), l = pzPlace(pz.id);
  t.value = "";
  if (v && !l[f].some(x => x.toLowerCase() === v.toLowerCase())) { l[f] = [...l[f], v]; pzSavePlace(l.id, { [f]: l[f] }); }
}
function pzInput(e) {
  const i = e.target.dataset.i;
  if (i && pz.ed && e.target.matches(".pz-ta,.pz-in") && !/^l-(in|ex)clude$/.test(i))
    (pz.kept[pzHere()] ||= { ed: pz.ed, vals: {} }).vals[i] = e.target.value;
  if (i === "find") {
    pz.find = e.target.value;
    $("#pz-rows").innerHTML = pzPlaceRows();
    $$("#pz .pz-ch").forEach(b => { const on = !pz.find.trim() && b.dataset.v === String(pz.act); b.classList.toggle("on", on); b.setAttribute("aria-pressed", on); });
  }
  if (i === "t1" || i === "t2") { pz.d.story[i === "t1" ? "period" : "place"] = e.target.value; const b = $("#pz [data-a=build]"); b.disabled = !(pzVal("t1") && pzVal("t2")) || !!pzStop("narrative", { bible: false }) || !!pzStop("image", { bible: false }); }
}
function pzKey(e) {
  const i = e.target.dataset?.i;
  if (e.key === "Enter" && (i === "l-include" || i === "l-exclude")) { e.preventDefault(); const f = i; pzAddLine(e.target); setTimeout(() => $(`#pz [data-i="${f}"]`)?.focus({ preventScroll: true }), 400); }
  if (e.key === "Escape" && pz.tl.ask && !_modals.length) { e.preventDefault(); return pzActions["tl-keep"](pz.tl.ask); }
  if (e.key === "Escape" && pz.ed && !_modals.length) { e.preventDefault(); pzActions.cancel(); }
}
