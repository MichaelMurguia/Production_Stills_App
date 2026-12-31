/* Stage 04, Panels: look at a take, approve it, or say what should change.
   Loaded after breakdown.js and before app.js, and shares their globals.

   The page is drawn whole from `panelRoom`. Moving between panels and takes
   draws again from what is already here; anything that changes the server
   reads again first. */

let panelRoom = null;          // what the page is drawn from
let _boardTurn = 0;
let moreOpen = false;          // the More menu
let askOpen = false;           // the note box, on a narrow page
let noteEdit = null;           // { source, text } while a note is being edited
let acting = false;            // one act at a time

// Which panel and take each breakdown was left on. Kept across reloads.
const boardRoomSel = {};
const persistRoomSel = () => uiSet("roomSel", { ...uiGet("roomSel", {}), ...boardRoomSel });

const takesUnderway = {};      // "<breakdown>/<panel>" → its jobs, { id, ctrl, slow }
const takeTrouble = {};        // same key → { title, text, raw, open, again, verb, model, panel }
const knownJobs = new Set();   // jobs this page started or picked up
const landedTakes = new Set(); // takes a job has already claimed
const sugOff = new Set();      // "<note>:<change>" the user unticked
const oncePrompt = {};         // same key → prompt text for the next take only
const editDrafts = {};         // take id → { text, paint } not made yet

const DERIVED = { PALETTE: "Palette", MATERIALS: "Materials" };
const narrowPage = matchMedia("(max-width:1160px)");
const AXIS_WORDS = { camera_angle: "Angle", camera_orientation: "View",
  camera_lens: "Lens", camera_tilt: "Tilt", scale: "Shot size" };

const takeKey = pid => `${panelRoom.id}/${pid}`;
const takeUrl = (c, size = "") => `/api/specs/${encodeURIComponent(c.spec_id)}/candidates/${
  encodeURIComponent(c.candidate_id)}/image${pictureQuery(c, size)}`;
const takePath = (c, act = "") => `/api/specs/${encodeURIComponent(c.spec_id)}/candidates/${
  encodeURIComponent(c.candidate_id)}${act ? `/${act}` : ""}`;
const refUrl = id => `/api/references/${encodeURIComponent(id)}/image?size=thumb`;
const plural = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

/* ------------------------------------------------------ what is on the page */

const roomPick = () => boardRoomSel[panelRoom.id];
const panelNow = () => panelRoom.spec.panels.find(p => p.id === roomPick().panel) || null;
const takesOf = pid => panelRoom.takes.filter(c => c.panel_id === pid);   // oldest first
// The newest, as the board does.
const approvedOf = pid => takesOf(pid).findLast(c => c.status === "APPROVED") || null;
const heldPanel = pid => (panelRoom.spec.revision_scope?.carried || []).includes(pid);
// Takes whose record can't be read. They keep their number, so the others keep theirs.
const lostOf = pid => (panelRoom.damaged || []).filter(x => x.panel_id === pid);
const madeOf = pid => takesOf(pid).length + lostOf(pid).length;
const takeNo = c => [...takesOf(c.panel_id), ...lostOf(c.panel_id)].filter(x => x.candidate_id <= c.candidate_id).length;
const lostHtml = pid => [...lostOf(pid).map(c => [`Take ${takeNo(c)}`, c]), ...lostOf("").map(c => [`A take (${c.candidate_id})`, c])]
  .map(([n, c]) => `<div class="pp-tip" role="status"><p>${esc(n)} is damaged and was left out.${c.picture ? " Its picture is still on disk." : ""}</p></div>`).join("");
const jobsOf = pid => takesUnderway[takeKey(pid)] || [];
// The job whose empty place in the strip is picked.
const waitingFor = pid => jobsOf(pid).find(j => j.id === roomPick().staged?.[pid])
  || (takesOf(pid).length ? null : jobsOf(pid)[0]);
const shownTake = pid => {
  if (waitingFor(pid)) return null;
  const all = takesOf(pid);
  return all.find(c => c.candidate_id === roomPick().staged[pid])
    || approvedOf(pid) || all.at(-1) || null;
};
// A panel this revision left alone: its picture is in an earlier one.
const olderTake = pid => {
  const all = panelRoom.older.filter(c => c.panel_id === pid);
  return all.findLast(c => c.status === "APPROVED") || all.at(-1) || null;
};
const showTake = (specId, pid, id) => {
  const pick = boardRoomSel[specId] ??= {};
  (pick.staged ??= {})[pid] = id;
  persistRoomSel();
};

const noteDraft = key => uiGet("panelNotes", {})[key] || "";
const keepDraft = (key, text) => {
  const all = { ...uiGet("panelNotes", {}) };
  if (text) all[key] = text; else delete all[key];
  uiSet("panelNotes", all);
};

const STATE_WORDS = { APPROVED: ["ok", "Approved"], CANDIDATE: ["rev", "To review"],
                      REJECTED: ["no", "Rejected"] };
const takeState = c => STATE_WORDS[c.status] || ["", sentence(String(c.status).toLowerCase())];
const panelState = pid => stateOfPanel(panelRoom.id, panelRoom.spec, panelRoom.takes, pid);

/* ------------------------------------------------------------ take settings */

const shortModel = id => String(panelRoom.settings.providers?.[id] || id || "")
  .split(/ \(| — | - /)[0];
// What a model the user added says it accepts. The built-in ones never refused.
const promptLimit = id => (panelRoom.settings.custom_engines || [])
  .find(e => `custom:${e.id}` === id)?.prompt_limit || 0;
function modelsNow(settings = panelRoom.settings) {
  const all = Object.keys(settings.providers || {}).filter(v => v !== "mock");
  const usable = all.filter(v => providerUsable(settings, v));
  const failed = all.filter(v => !usable.includes(v) && (settings.engines?.[v]?.configured || /^(or|fal):/.test(v)));
  // The free test model stands in on a development install when the chosen
  // one has no account.
  if (settings.engines?.mock?.configured && (!usable.length
    || (settings.capability.image.usable && !usable.includes(settings.preferred_provider)))) usable.push("mock");
  return { usable, failed };
}

/* The model for the next take: the Image model from Settings, or another
   picked here. A pick is remembered with the Image model it replaced, so
   changing that in Settings applies to new takes again. */
function modelNow() {
  const s = panelRoom.settings, main = s.preferred_provider, { usable, failed } = modelsNow();
  const gen = uiGet("gen", {});
  if (gen.model && !("over" in gen)) uiSet("gen", { ...gen, over: main });
  if (gen.model && (gen.over ?? main) === main && [...usable, ...failed].includes(gen.model)) return gen.model;
  return !usable.includes(main) && usable.includes("mock") ? "mock" : main;
}
const useModel = id => uiSet("gen", { ...uiGet("gen", {}), model: id, over: panelRoom.settings.preferred_provider });

/* What the next take of this panel will be made with. The model and size are
   remembered for the production, the shape for the panel: one that was made
   in Scope must not come back at 16:9. */
function takeSettings(p) {
  const s = panelRoom.settings, gen = uiGet("gen", {});
  // A chosen model that stopped working stays chosen: the page says so
  // instead of quietly making the take with another one.
  const model = modelNow();
  const shapes = (s.aspects || ASPECT_FALLBACK).map(a =>
    ({ ...a, can: !a.engines?.length || a.engines.includes(model) }));
  // An OpenRouter model picks the shape itself, so that one was not chosen.
  const want = uiGet("takeShape", {})[takeKey(p.id)] || takesOf(p.id).findLast(c => !String(c.provider).startsWith("or:"))?.aspect_ratio
    || gen.aspect || "16:9";
  let shape = shapes.find(a => a.id === want) || shapes.find(a => a.id === "16:9") || shapes[0];
  if (shape && !shape.can) {
    const near = shapes.filter(a => a.can);
    if (near.length) shape = near.reduce((b, a) =>
      Math.abs(a.value - shape.value) < Math.abs(b.value - shape.value) ? a : b);
  }
  return { model, size: ["1K", "2K", "4K"].includes(gen.size) ? gen.size : "2K",
           shape: shape?.id || "16:9", shapes };
}

// The approved references that are about something, one group per name. The
// production's look rides every take by itself and is not a choice here.
function refGroups() {
  const out = new Map(), rides = new Set(placeGroup(panelNow())?.ids);
  for (const r of panelRoom.refs) {
    if (r.status !== "APPROVED" || rides.has(r.id) || AUTO_ATTACH_HEADS.includes(roleHead(r.role))) continue;
    const name = String(r.role).split("—")[1]?.trim() || String(r.role).trim();
    const key = name.toUpperCase();
    if (!out.has(key)) out.set(key, { name, ids: [] });
    // The key image stands for the group and is sent first.
    out.get(key).ids[r.key ? "unshift" : "push"](r.id);
  }
  return [...out.values()];
}
/* Where the panel is, and the pictures of it that ride by themselves because
   Production Design set the location up. The user turns one off by its id with
   a minus before it, the way a palette is turned off. */
const placeOf = p => p ? panelRoom.places?.panels?.[p.id]?.now || null : null;
function placeGroup(p) {
  const l = placeOf(p), live = new Set(panelRoom.refs.filter(r => r.status === "APPROVED").map(r => r.id));
  const ids = l?.set_up ? l.pictures.slice(0, 3).filter(id => live.has(id)) : [];
  return ids.length ? { name: l.name, ids, place: true } : null;
}
const placeOff = p => (placeGroup(p)?.ids || []).filter(id => (p.ref_ids || []).includes(`-${id}`));
// The location first, then everything the user can choose.
const cardsOf = p => [placeGroup(p), ...refGroups()].filter(Boolean);

/* The references one object names. Any word of a name will do, unless other
   references share its words: "GRM soldiers" is not the GRM hover jet, "blue
   light" is not the GRM light truck, and "GRM light truck" is not the heavy
   one. A person is still called by one name. */
function groupsNamed(o) {
  const all = refGroups().map(g => ({ g, words: nameWords(g.name),
    person: roleHead(panelRoom.refs.find(r => r.id === g.ids[0])?.role || "").startsWith("CHARACTER") }));
  const phrase = normName(o), holders = w => all.filter(x => x.words.includes(w)).length;
  const hits = all.map(x => ({ ...x, said: x.words.filter(w => wordIn(w, phrase)) })).filter(x => {
    if (!x.words.length) return namesPhrase(o, x.g.name);
    if (x.person || !x.words.some(w => holders(w) > 1)) return x.said.length > 0;
    const last = x.words.at(-1);
    return x.said.length > 1 || (x.said.includes(last) && holders(last) === 1);
  });
  return hits.filter(x => x.person || !hits.some(y => y !== x && y.said.length > x.said.length
    && x.said.every(w => y.said.includes(w)))).map(x => x.g.name);
}
const objectsNaming = (p, g) => g.place ? [] : (p.required_objects || []).filter(o =>
  !(p.ref_exclusions?.[String(o)] || []).includes(g.name) && groupsNamed(o).includes(g.name));
// Named by the panel, but the user's own choice leaves its picture out.
const leftOut = p => refGroups().filter(g => !groupOn(p, g) && objectsNaming(p, g).length);

/* Which groups are on. What the user chose wins, and an empty choice is a
   choice. Otherwise what the last take used, and what the panel's objects name
   now: an object added after a take brings its picture (2026-12-29). */
function groupOn(p, g) {
  if (g.place) return placeOff(p).length < g.ids.length;
  const last = takesOf(p.id).at(-1), saved = Array.isArray(p.ref_ids) ? p.ref_ids : null;
  const live = new Set(panelRoom.refs.filter(r => r.status === "APPROVED").map(r => r.id));
  // Its picture was deleted and a new one supplied: the object keeps its
  // reference instead of losing it without a word.
  const replaced = (last?.references || []).some(r => !live.has(r.id)
    && (!saved || saved.includes(r.id))
    && String(r.role).split("—")[1]?.trim().toUpperCase() === g.name.toUpperCase());
  if (replaced) return true;
  if (saved) return g.ids.some(id => saved.includes(id));
  // A picture that rode for the location is not one the user chose.
  return g.ids.some(id => (last?.references || []).some(r => r.id === id && !r.location))
    || objectsNaming(p, g).length > 0;
}
const picksKey = p => `refpick.${panelRoom.id}.${p.id}`;
// Which pictures of a group are used.
function picturesOf(p, g) {
  if (g.place) return g.ids.filter(id => !placeOff(p).includes(id));
  const saved = uiGet(picksKey(p), {})[g.name], left = g.ids.filter(id => saved?.includes(id));
  if (left.length || (Array.isArray(saved) && !saved.length)) return left;
  const last = takesOf(p.id).at(-1), rode = new Set((last?.references || []).map(r => r.id));
  // Chosen in another browser: the panel remembers which.
  const kept = g.ids.filter(id => p.ref_ids?.includes(id));
  if (kept.length && !g.ids.some(id => rode.has(id))) return kept;
  if (g.ids.some(id => rode.has(id)))
    // A picture added since that take is one the user means to see used.
    return g.ids.filter(id => (kept.length ? kept.includes(id) : rode.has(id))
      || String(panelRoom.refs.find(r => r.id === id)?.added_at || "") > String(last.created_at || ""));
  return g.ids;
}
// The saved palettes, one per design language. A palette is used whole.
function palettes() {
  const out = new Map();
  for (const r of panelRoom.refs) {
    if (r.status !== "APPROVED" || roleHead(r.role) !== "COLOR_PALETTE") continue;
    const sw = swatchNotes(r.notes);
    if (!sw.hex) continue;
    const name = sw.language || sw.name || r.id;
    (out.get(name) || out.set(name, []).get(name)).push(r.id);
  }
  return [...out].map(([name, ids]) => ({ name, ids }));
}
const paletteOf = p => {
  const saved = p.ref_ids || [];
  if (saved.includes("-COLOR_PALETTE")) return "none";
  return palettes().find(x => x.ids.some(id => saved.includes(id)))?.name || "";
};
const paletteIds = name => name === "none" ? ["-COLOR_PALETTE"]
  : palettes().find(x => x.name === name)?.ids || [];
const refsFor = p => [...refGroups().filter(g => groupOn(p, g)).flatMap(g => picturesOf(p, g)),
                      ...placeOff(p).map(id => `-${id}`), ...paletteIds(paletteOf(p))];

function settingsLine(p) {
  const s = takeSettings(p), n = cardsOf(p).filter(g => groupOn(p, g)).length, over = tooMany(p);
  if (over) return { text: `${over} too many pictures`, warn: true };
  if (n && !sendsPlates(panelRoom.settings, s.model))
    return { text: `${shortModel(s.model)}, can’t use references`, warn: true };
  const off = sendsPlates(panelRoom.settings, s.model) ? leftOut(p) : [];
  if (off.length) return { warn: true,
    text: off.length === 1 ? `${off[0].name} picture is off` : `${off.length} required objects’ pictures are off` };
  return { warn: false, text: [shortModel(s.model), s.size, plural(n, "reference"),
    ...(oncePrompt[takeKey(p.id)] || p.prompt_override ? ["edited prompt"] : [])].join(", ") };
}

/* How many pictures a take would send. The server counts: it knows what the
   production's look adds and that a palette is one picture. */
const countKey = p => `${p.id}|${refsFor(p).join(",")}`;
const countOf = p => panelRoom.counts?.[countKey(p)];
const tooMany = p => {
  const m = countOf(p);
  return m?.over && sendsPlates(panelRoom.settings, takeSettings(p).model) ? m.count - m.max : 0;
};
async function askCount(p) {
  const room = panelRoom, key = countKey(p), all = room.counts ??= {};
  if (key in all) return all[key];
  all[key] = null;
  try {
    all[key] = await api(`/api/specs/${encodeURIComponent(room.id)}/panels/${encodeURIComponent(p.id)}/attachments?refs=${
      encodeURIComponent(refsFor(p).join(","))}`);
  } catch { /* the take itself will say */ }
  return all[key];
}

/* ---------------------------------------------------------------- the page */

const notLoaded = (host, again) => {
  host.innerHTML = `<div class="pp-e"><h1 class="pp-h1">Couldn’t load the panels</h1>
    <p>Check that the app is running, then try again.</p>
    <button type="button" class="pp-b main" data-act="reload">Try again</button></div>`;
  $("[data-act=reload]", host).onclick = again;
};

async function renderBoards() {
  useTemplate("tpl-boards");
  const host = $("#panels-page");
  panelRoom = null;
  scrollTo({ top: 0, behavior: "instant" });
  let list;
  drawBar();
  try { barScenes = await api("/api/specs"); list = barScenes.filter(s => s.locked); }
  catch { if (host.isConnected) notLoaded(host, renderBoards); return; }
  if (!host.isConnected) return;
  drawBar();
  if (!list.length) {
    host.innerHTML = `<div class="pp-e"><h1 class="pp-h1">No panels yet</h1>
      <p>Approve a scene breakdown, and its panels appear here.</p>
      <button type="button" class="pp-b main" data-act="scenes">Prepare panels</button></div>`;
    $("[data-act=scenes]", host).onclick = () => showView("specs");
    return;
  }
  bindRoom(host);
  const was = uiGet("boardSpec", "");
  const id = list.some(s => s.specification_id === was) ? was : list[0].specification_id;
  if (id !== was) { uiSet("boardSpec", id); syncUrl(); }
  uiSet("openSpec", id);
  host.innerHTML = `<div class="pp-e" role="status"><div class="pp-ring"></div><p>Loading panels</p></div>`;
  await loadRoom(id, list);
}

// Read again, if this breakdown is still the one on the page.
const refreshPanels = specId =>
  activeView === "boards" && panelRoom && (!specId || panelRoom.id === specId)
    ? loadRoom(panelRoom.id) : Promise.resolve();

async function loadRoom(specId, list = panelRoom?.list) {
  const turn = ++_boardTurn, enc = encodeURIComponent(specId);
  // Before the takes: one that lands in between is then in one of the two.
  const said = api(`/api/specs/${enc}/carried-feedback`).catch(() => ({ items: [] }));
  let got;
  try {
    got = await Promise.all([
      api(`/api/specs/${enc}`), api("/api/references"),
      said.then(() => api(`/api/specs/${enc}/candidates?scope=base`)), api("/api/settings"),
      said,
      api(`/api/specs/${enc}/locations`).catch(() => ({ locations: [], panels: {} })),
      loadCinemaStyles(), loadCameraRecipes()]);
  } catch (err) {
    if (turn !== _boardTurn || !$("#panels-page")) return;
    if (panelRoom?.id === specId) { oops(err, "This page may be out of date"); return; }
    notLoaded($("#panels-page"), () => loadRoom(specId, list));
    return;
  }
  // Approve acts on what is painted here: a slow answer for the breakdown
  // picked before must not land under the one picked now.
  if (turn !== _boardTurn || !$("#panels-page")) return;
  const [{ spec, library, cameras, damaged }, refs, takes, settings, notes, places] = got;
  const real = takes.filter(c => c.kind !== "assembled_board");
  const fresh = panelRoom?.id !== specId;
  panelRoom = { id: specId, list, spec, library: library || [], cameras: cameras || {}, damaged: damaged || [], refs, settings,
    takes: real.filter(c => c.spec_id === specId),
    older: real.filter(c => c.spec_id !== specId),
    notes: notes.items || [], places };

  const pick = boardRoomSel[specId] ??= uiGet("roomSel", {})[specId] || {};
  pick.staged ??= {};
  const ids = spec.panels.map(p => p.id);
  if (_routePanel && (ids.includes(_routePanel) || DERIVED[_routePanel])) pick.panel = _routePanel;
  if (!ids.includes(pick.panel) && !DERIVED[pick.panel])
    pick.panel = (spec.revision_scope?.revised || []).find(id => ids.includes(id)) || ids[0] || "PALETTE";
  if (_routePanel) { _routePanel = ""; syncUrl(); }

  for (const k of Object.keys(MODAL_OPENERS)) if (k.startsWith("panel-")) delete MODAL_OPENERS[k];
  for (const id of ids) MODAL_OPENERS[`panel-${id}`] = () => toPrepare(id);
  MODAL_OPENERS["new-panel"] = () => toPrepare(null);
  MODAL_OPENERS["take-settings"] = () => panelNow() && openTakeSettings();
  if (fresh) markPanel(specId, DERIVED[pick.panel] ? "" : pick.panel);
  drawRoom();
  if (fresh) showInList();
  pickUp(specId, notes.making || []);
}

/* Draw over what is there without losing the reader's place: scroll, focus,
   the caret, and the pictures already loaded. */
function drawOver(host, html) {
  const at = document.activeElement, inside = host.contains(at) && at !== host;
  const key = inside ? at.closest("[data-k]")?.dataset.k : "";
  const caret = inside && "selectionStart" in at && at.tagName === "TEXTAREA"
    ? [at.selectionStart, at.selectionEnd] : null;
  const scrolls = $$("[data-keep]", host).map(e => [e.dataset.keep, e.scrollTop, e.scrollLeft]);
  const loaded = new Map($$("img", host).filter(i => i.complete).map(i => [i.getAttribute("src"), i]));
  const y = window.scrollY, next = document.createElement("template");
  next.innerHTML = html;
  for (const img of $$("img", next.content)) {
    const old = loaded.get(img.getAttribute("src"));
    if (!old) continue;
    loaded.delete(img.getAttribute("src"));
    old.alt = img.alt;
    img.replaceWith(old);
  }
  host.replaceChildren(next.content);
  for (const [k, top, left] of scrolls) {
    const e = $(`[data-keep="${k}"]`, host);
    if (e) { e.scrollTop = top; e.scrollLeft = left; }
  }
  if (window.scrollY !== y) window.scrollTo({ top: y, behavior: "instant" });
  if (!inside) return;
  const to = key && $$("[data-k]", host).find(e => e.dataset.k === key && !e.disabled);
  (to || $("[data-home]", host))?.focus({ preventScroll: true });
  if (to && caret && to.tagName === "TEXTAREA") to.setSelectionRange(...caret);
}

// The picked take is in sight when the pick changes. Otherwise the strip stays
// where the user scrolled it.
let _stripAt = "";
function showInStrip() {
  const c = $("#panels-page .pp-k[aria-current=true]"), l = c?.parentElement, at = `${roomPick().panel}|${c?.dataset.id}`;
  if (!l || at === _stripAt) return;
  _stripAt = at;
  const a = c.getBoundingClientRect(), b = l.getBoundingClientRect();
  if (a.left < b.left) l.scrollLeft += a.left - b.left - 4;
  else if (a.right > b.right) l.scrollLeft += a.right - b.right + 4;
}
function showInList() {
  const c = $("#panels-page .pp-p[aria-current=true]"), l = c?.parentElement;
  if (!l) return;
  const a = c.getBoundingClientRect(), b = l.getBoundingClientRect();
  if (l.scrollWidth > l.clientWidth + 4) l.scrollLeft += a.left - b.left - (b.width - a.width) / 2;
  else if (a.top < b.top || a.bottom > b.bottom) l.scrollTop += a.top - b.top - (b.height - a.height) / 2;
}

const textBtn = (act, label, extra = "") =>
  `<button type="button" class="pp-t" data-act="${act}" data-k="${act}" ${extra}>${label}</button>`;
const bigBtn = (act, label, extra = "") =>
  `<button type="button" class="pp-b main big" data-act="${act}" data-k="${act}" ${extra}>${label}</button>`;

function drawRoom() {
  const host = $("#panels-page");
  if (!host || !panelRoom) return;
  const { spec } = panelRoom, on = roomPick().panel, p = panelNow();
  drawBar();
  const thumb = (c, id, alt = "") => c
    ? `<span class="pp-th"><img src="${takeUrl(c, "thumb")}" alt="${alt}" loading="lazy"></span>`
    : `<span class="pp-th no">${esc(id)}</span>`;
  const row = (id, title, pic, [tone, word]) => `
    <button type="button" class="pp-p" data-act="go" data-pid="${esc(id)}" data-k="go-${esc(id)}" aria-current="${on === id}">
      ${pic}<span><span class="pp-n">${esc(title)}</span><span class="pp-s ${tone}">${word}</span></span></button>`;
  drawOver(host, `<div class="pp-w">
    <div class="pp-room"><div class="pp-list" data-keep="list" role="group" aria-label="Panels">${
      spec.panels.map(x => {
        const c = approvedOf(x.id) || takesOf(x.id).at(-1) || olderTake(x.id);
        return row(x.id, x.title || x.purpose || x.id, thumb(c, x.id),
          panelState(x.id));
      }).join("")}
      <div class="pp-lh">Made from approved panels</div>${
      Object.entries(DERIVED).map(([id, name]) => {
        const c = approvedOf(id) || takesOf(id).at(-1);
        const state = jobsOf(id).length ? ["gen", "Rendering"]
          : c ? takeState(c) : ["", "Not made yet"];
        return row(id, name, thumb(c, ""), state);
      }).join("")}</div>
      ${p ? panelHtml(p) : derivedHtml(on)}</div></div>`);
  showInStrip();
  if (!p || countKey(p) in (panelRoom.counts ||= {})) return;
  const room = panelRoom;
  askCount(p).then(m => m?.over && panelRoom === room && drawRoom());
}

function panelHtml(p) {
  const all = takesOf(p.id), wait = waitingFor(p.id);
  const own = shownTake(p.id), c = own || (!wait && heldPanel(p.id) ? olderTake(p.id) : null);
  const small = narrowPage.matches, bad = takeTrouble[takeKey(p.id)];
  const must = p.required_objects || [];
  const no = [...new Map([...(p.forbidden_objects || []), ...(panelRoom.spec.forbidden_elements || [])]
    .map(x => [String(x).toLowerCase(), String(x)])).values()];
  const chip = !c ? null : own ? takeState(c)
    : c.status === "APPROVED" ? ["ok", "Approved in an earlier revision"] : ["", "From an earlier revision"];
  const stage = c
    ? `<button type="button" class="pp-pic" data-act="zoom" data-k="zoom" aria-label="View full size">
        <img src="${takeUrl(c, "md")}" alt="${esc(p.title || p.id)}"></button>
       <div class="pp-u"><span class="pp-s b ${chip[0]}">${chip[1]}</span>
        ${own ? `<span class="pp-dim">Take ${takeNo(c)} of ${madeOf(p.id)}</span>` : ""}
        <span class="pp-sp"></span>${own ? usedBy(own) ? `<span class="pp-dim">${usedBy(own)}</span>` : textBtn("replace", "Replace") : ""}${textBtn("details", "Details")}${own ? textBtn("more", "More", `aria-expanded="${moreOpen}"`) : ""}
        ${own && moreOpen ? moreHtml(c) : ""}</div>
       ${own ? askedHtml(c) : ""}${(c.warnings || []).map(w => `<div class="pp-tip"><p>${esc(w)}</p></div>`).join("")}`
    : `<div class="pp-pic pp-none${wait ? " busy" : ""}" data-keep="stage"><div>${wait ? `<div class="pp-ring"></div>` : ""}<b>${
        wait ? `Rendering take ${jobNo(p.id, wait)}` : "No take yet"}</b><br><span>${
        wait ? (wait.slow ? "Taking longer than usual" : "Usually 30 to 120 seconds")
          : heldPanel(p.id) ? "" : "It will appear here"}</span>${
        wait || heldPanel(p.id) ? "" : `<p class="pp-prep">Did you prep this panel?</p>
        <button type="button" class="pp-b" data-act="panel" data-k="panel-mid">Prepare Panel</button>`}</div>${wait ? sentHtml(p, wait) : ""}</div>`;
  return `<div class="pp-c">${small && bad ? failHtml(bad) : ""}${stage}${lostHtml(p.id)}${stripHtml(p.id)}</div>
    <aside class="pp-r" aria-label="${esc(p.title || p.id)}"><div class="pp-i" data-keep="info">
      ${suggestionsHtml(p)}
      <div class="pp-sec"><div class="pp-hr"><span class="pp-dim">${esc(p.id)}</span><button type="button" class="pp-b pp-back"
        data-act="panel" data-k="panel">${ROAD_ARROW("left")}${approvedOf(p.id) ? "See how it was prepared" : "Prepare this panel"}</button></div>
        <h1 class="pp-h1">${esc(p.title || p.id)}</h1><p>${esc(p.purpose || "")}</p></div>
      ${placeHtml(p)}
      ${must.length ? `<div class="pp-sec"><h2 class="pp-h2">Must be included</h2><ul class="pp-ul">${
        must.map(m => `<li>${esc(sentence(m))}</li>`).join("")}</ul></div>` : ""}
      ${notesHtml(p)}
      ${no.length ? `<div class="pp-sec"><h2 class="pp-h2">Must exclude</h2><p class="pp-dim">${esc(no.join(", "))}</p></div>` : ""}
    </div>${actionHtml(p, own)}</aside>`;
}

// An approved take keeps the location it was made with, whatever changed since.
function placeHtml(p) {
  const l = placeOf(p), made = approvedOf(p.id)?.location;
  const then = made?.name && l && made.id !== l.id;
  if (!l) return "";
  const pic = then ? "" : placePicture(l), only = then ? made.only : l.only;
  return `<div class="pp-sec"><h2 class="pp-h2">Location</h2><button type="button" class="pp-lb" data-act="place" data-k="place"
    aria-label="Open ${esc(then ? made.name : l.name)}">${pic ? `<span class="pp-th"><img src="${pic}" alt=""></span>` : ""}<span><b>${esc(then ? made.name : l.name)}</b><span class="pp-dim">${
    only ? `Changed for this breakdown: ${esc(only)}` : then ? "The approved take was made here" : l.set_up ? "From Production Design" : "Not set up yet"}</span></span></button></div>`;
}

const jobNo = (pid, job) => madeOf(pid) + 1 + jobsOf(pid).indexOf(job);
// One take at a time. An edit can start beside another.
const waitsFor = (pid, bad) => !bad.edit && jobsOf(pid).length > 0;
const ONE_COMING = "One is on its way";
const failHtml = bad => `<div class="pp-fail" role="alert"><div class="pp-hr"><p class="pp-q">${esc(bad.title)}</p>${
    textBtn("dismiss", "Dismiss")}</div><p>${esc(bad.text)}</p>
  ${bad.raw && bad.open ? `<p class="pp-dim">${esc(bad.raw)}</p>` : ""}
  <div class="pp-na">${bad.cure ? textBtn("cure", bad.cure.t) : ""}${bad.again ? textBtn("again", bad.verb || "Try again", waitsFor(roomPick().panel, bad) ? "disabled" : "")
    + (waitsFor(roomPick().panel, bad) ? `<span class="pp-dim">${ONE_COMING}</span>` : "") : ""}${bad.panel ? textBtn("panel", "Prepare this panel") : ""}${
    bad.model ? textBtn("settings", "Change the model") : ""}${
    bad.raw ? textBtn("said", bad.open ? "Hide the error" : "Show the error") : ""}</div></div>`;

function stripHtml(pid) {
  const all = takesOf(pid), jobs = jobsOf(pid), shown = shownTake(pid), on = waitingFor(pid);
  if (all.length < 2 && !(jobs.length && all.length)) return "";
  return `<div class="pp-strip" data-keep="strip" role="group" aria-label="Takes">${all.map(c => `
    <button type="button" class="pp-k${c.status === "REJECTED" ? " out" : ""}" data-act="take" data-id="${esc(c.candidate_id)}"
      data-k="take-${esc(c.candidate_id)}" aria-current="${c === shown}"><span class="pp-th"><img src="${takeUrl(c, "thumb")}" alt=""></span>
      <span class="pp-s ${takeState(c)[0]}"><span class="pp-sr">${takeState(c)[1]}, </span>Take ${takeNo(c)}</span></button>`).join("")}${
    jobs.map(j => `<button type="button" class="pp-k" data-act="take" data-id="${j.id}" data-k="take-${j.id}" aria-current="${j === on}">
      <span class="pp-th"></span><span class="pp-s gen"><span class="pp-sr">Rendering, </span>Take ${jobNo(pid, j)}</span></button>`).join("")}</div>`;
}

// While a take is made: what was asked, and whether it is in what was sent.
function sentHtml(p, job) {
  if (job.said == null) return "";
  const { sent, said } = job;
  const [tone, word] = !sent ? ["gen", "Sending"]
    : !said ? ["ok", "Sent"]
    : sent.said ? ["ok", "Your words are in the prompt"]
    : ["warn", "Your words are not in the prompt"];
  const also = sent?.follows || [];
  return `<div class="pp-sent"><h2 class="pp-h2">${said ? "You asked for" : "Made from the panel’s description"}</h2>
    <p class="pp-said">${esc(said || p.purpose || "")}</p>
    <p class="pp-s b ${tone}" role="status">${esc(word)}</p>
    ${also.length ? `<h2 class="pp-h2">Also following your earlier notes</h2><ul class="pp-ul">${also.map(n => `<li>${esc(n)}</li>`).join("")}</ul>` : ""}
    ${sent ? textBtn("sent", "See the full prompt") : ""}</div>`;
}
// The full prompt, with the user's own words picked out.
function openSentPrompt() {
  const { sent, said } = waitingFor(roomPick().panel), words = said.replace(/\s+/g, " ").trim();
  const mine = [said, words].find(x => x && sent.prompt.includes(x));
  const text = mine ? sent.prompt.split(mine).map(esc).join(`<mark>${esc(mine)}</mark>`) : esc(sent.prompt);
  ppWindow({ url: "sent-prompt", label: "The prompt that was sent", home: "#panels-page [data-act=sent]", mount: (box, close) => {
    box.innerHTML = `${windowTop("The prompt that was sent")}<div class="pp-db"><p class="po-tx">${text}</p></div>
      <div class="pp-df"><button type="button" class="pp-b" data-x="copy">Copy</button></div>`;
    $("[data-x=close]", box).onclick = close;
    $("[data-x=copy]", box).onclick = e => copyText(sent.prompt, e.currentTarget);
  } });
}

// What this take was asked for. Older takes do not say.
function askedHtml(c) {
  const of = id => takesOf(c.panel_id).find(x => x.candidate_id === id);
  if (c.rerendered_from) {
    const from = of(c.rerendered_from);
    return `<p class="pp-asked"><b>Full-size version${from ? ` of take ${takeNo(from)}` : ""}</b></p>`;
  }
  if (c.uploaded) return `<p class="pp-asked" title="${esc(c.uploaded)}"><b>You uploaded:</b> ${esc(c.uploaded)}</p>`;
  if (!c.asked_for) return "";
  const from = c.repaired_from && of(c.repaired_from);
  const says = !c.repaired_from ? "You asked for:" : from ? `Edit of take ${takeNo(from)}:` : "Edit:";
  return `<p class="pp-asked" title="${esc(c.asked_for)}"><b>${says}</b> ${esc(c.asked_for)}</p>`;
}

// What another take is being made from this one for, or "".
const usedBy = c => {
  const j = jobsOf(c.panel_id).find(x => x.of === c.candidate_id);
  return !j ? "" : j.full ? "Full-size version on its way" : "Being edited";
};
const canGo = pid => takesOf(pid).filter(c => c.status === "REJECTED" && !usedBy(c));
function moreHtml(c) {
  const ok = c.status === "APPROVED", off = ok ? "" : "disabled", under = jobsOf(c.panel_id).length > 0, busy = usedBy(c);
  const item = (act, label, extra = "") => `<button type="button" data-act="${act}" data-k="${act}" ${extra}>${label}</button>`;
  return `<div class="pp-menu" data-menu>${item("bigger", "Make a full-size version", under ? "disabled" : "")}${under ? `<p>${ONE_COMING}</p>` : ""}
    ${ok ? "" : `<p>Approve this take first to use these</p>`}
    ${item("to-ref", "Save as a reference", off)}${item("crop", "Crop part of it as a reference", off)}
    ${item("light", "Try other lighting", off)}
    ${c.has_previous && !ok ? item("previous", "Previous picture") : ""}
    ${c.status === "REJECTED" ? item("delete", "Delete this take", `class="pp-del" ${busy ? "disabled" : ""}`) + (busy ? `<p>${busy}</p>` : "") : ""}
    ${canGo(c.panel_id).length ? item("purge", "Delete all rejected takes", `class="pp-del"`) : ""}</div>`;
}

/* ---- your notes, and what the AI suggests from one ---- */

const suggestionWord = d => d.kind === "camera"
  ? [`Camera, ${(AXIS_WORDS[d.field] || "setting").toLowerCase()}`, axisWord(d.field, d.value)]
  : { require: ["Must be included", sentence(d.value)], forbid: ["Must exclude", sentence(d.value)] }[d.kind]
    || ["Description", `Add: ${d.value}`];

/* The newest note of this panel the AI found a change in. One at a time.
   Nothing while a take is approved: the server refuses changes then. */
function offerFor(p) {
  if (approvedOf(p.id)) return null;
  return panelRoom.notes.find(n => n.panel_id === p.id && !n.retired
    && (!n.spec_id || n.spec_id === panelRoom.id)
    && n.intake && !n.intake.dismissed && "rest" in n.intake && n.intake.deltas?.some(d => !d.applied)) || null;
}
const offered = n => n.intake.deltas.map((d, i) => ({ d, i, on: !sugOff.has(`${n.source}:${i}`) })).filter(x => !x.d.applied);

function suggestionsHtml(p) {
  const n = offerFor(p);
  if (!n) return "";
  const all = offered(n), at = `data-id="${esc(n.source)}"`, some = all.some(x => x.on);
  return `<div class="pp-sug"><h2 class="pp-h2">Make your note part of the panel?</h2><p class="pp-dim">“${esc(n.reason)}”</p>
    <div>${all.map(({ d, i, on }) => { const [what, how] = suggestionWord(d); return `<label class="pp-ck"><input type="checkbox"
      data-f="sug" ${at} data-n="${i}" data-k="sug-${esc(n.source)}-${i}" ${on ? "checked" : ""}><span><b>${esc(what)}</b>${esc(how)}</span></label>`; }).join("")}</div>
    <p class="pp-dim">Anything you uncheck is left out of new takes.${n.intake.rest ? ` This stays as your note: “${esc(n.intake.rest)}”` : ""}</p>
    <button type="button" class="pp-b" data-act="sug-apply" ${at} data-k="sug-apply">${some ? "Add to panel" : "Leave these out"}</button></div>`;
}

function notesHtml(p) {
  const mine = panelRoom.notes.filter(n => n.panel_id === p.id);
  // Nothing new is being made while a take is approved, so the notes wait.
  if (approvedOf(p.id) || !mine.length) return "";
  return `<div class="pp-sec"><h2 class="pp-h2">Your notes</h2><p class="pp-dim">Every new take follows these.</p>${
    mine.map(n => {
      const s = esc(n.source), at = `data-id="${s}"`;
      const btn = (act, label) => `<button type="button" class="pp-t" data-act="${act}" ${at} data-k="${act}-${s}">${label}</button>`;
      return `<div class="pp-note${n.retired ? " off" : ""}">${noteEdit?.source === n.source
        ? `<textarea class="pp-area" rows="3" data-f="note-edit" data-k="note-edit" aria-label="Edit note">${esc(noteEdit.text)}</textarea>
           <span class="pp-na">${btn("note-done", "Done")}${btn("note-delete", "Delete note")}</span>`
        : `<span class="pp-nt">${esc(n.reason)}</span><span class="pp-na">${btn("note-open", "Edit")}${
            btn("note-flip", n.retired ? "Use again" : "Stop using")}</span>`}</div>`;
    }).join("")}</div>`;
}

/* ---- the action box ---- */

function nextPanel(p) {
  const all = panelRoom.spec.panels, i = all.indexOf(p);
  return [...all.slice(i + 1), ...all.slice(0, i)].find(x => !approvedOf(x.id) && !heldPanel(x.id));
}

// Why nothing can be rendered, or null.
function noModel() {
  const s = panelRoom.settings, { usable } = modelsNow(), on = modelNow(), cap = s.capability?.image || {};
  if (usable.includes(on)) return null;
  if (!usable.length && (s.keys_suppressed || s.capability?.keys_suppressed || _bandState?.capability?.keys_suppressed))
    return { title: "No model connected", text: "Your key is saved, but this session is hiding it.", act: "Open Settings" };
  // The one from Settings says why itself; one picked here is asked about.
  const mine = on === s.preferred_provider, why = mine ? cap.why || "" : "";
  const other = usable.find(v => v !== "mock") || "", more = other ? ", or use another model" : "";
  if (/^No image model/.test(why)) return { title: "No model connected", text: "Connect one to render takes.", act: "Connect a model", other };
  const key = mine ? /refused its key$/.test(why) : s.engines?.[on]?.last_test?.ok === false;
  return { title: key ? "Your model needs a new key" : "Your model needs attention", act: "Open Settings", other,
    line: key ? "Your model’s key was refused" : why || "Your model can’t be used",
    text: `${key ? "Its key was refused. Update it" : `${why || `${shortModel(on)} can’t be used now`}. Fix it`} in Settings${more}.` };
}

function actionHtml(p, c) {
  const key = takeKey(p.id), under = jobsOf(p.id).length > 0, bad = takeTrouble[key], none = noModel();
  const wait = waitingFor(p.id), over = tooMany(p), n = wait ? jobNo(p.id, wait) : 0;
  const state = wait ? "gen" : c?.status === "APPROVED" ? "ok" : heldPanel(p.id) ? "held"
    : !c ? (none ? "key" : "none") : c.status === "REJECTED" ? "out" : "rev";
  const canAsk = state === "rev" || state === "out", small = narrowPage.matches;
  const asking = canAsk && (!small || askOpen), line = none ? null : settingsLine(p);
  const off = none || under || over ? "disabled" : "";
  const why = under ? ONE_COMING : over ? "Too many pictures" : "Makes a new one";
  const way = (act, main, a, b, extra = "") => `<button type="button" class="pp-b pp-way${main ? " main" : ""}"
    data-act="${act}" data-k="${act}" ${extra}><b>${a}</b><span>${b}</span></button>`;
  const two = act => `<div class="pp-two even">${way("fix", false, "Edit this take", "Keeps this picture")}${
    way(act, state === "out", "New take", why, off)}</div>`;
  const next = state === "ok" ? nextPanel(p) : null;
  const body = {
    gen: () => `<p class="pp-q" role="status">${wait.slow ? "Still rendering" : "Rendering"} take ${n}</p>
      <p>${wait.slow ? "This is taking longer than usual. It will appear here when it’s done."
        : n > 1 ? "Look at your other takes or another panel while you wait." : "You can work on another panel while you wait."}</p>
      ${wait.slow ? `<button type="button" class="pp-b" data-act="stop" data-k="stop">Stop waiting</button>` : ""}`,
    ok: () => `<p class="pp-q">Take ${takeNo(c)} is the shot</p>${
      next ? `<button type="button" class="pp-b big pp-wrap main" data-act="next" data-k="next">Next: ${esc(next.title || next.id)}</button>`
        : `<p>Every panel in this scene is approved.</p>${bigBtn("boards", "Go to Boards")}`}
      <div class="pp-hr">${textBtn("withdraw", "Withdraw approval")}${textBtn("fix", "Edit this take")}</div>`,
    held: () => `<p class="pp-q">Not in this revision</p><p class="pp-h">Add it to work on this panel.</p>${bigBtn("revise", "Add to revision")}`,
    key: () => `<p class="pp-q">${esc(none.title)}</p><p>${esc(none.text)}</p>${bigBtn("connect", none.act)}${
      none.other ? textBtn("other", `Use ${esc(shortModel(none.other))} instead`) : ""}`,
    none: () => `<p class="pp-q">Ready for its first take</p>${bigBtn("generate", "Render first take", off)}`,
    rev: () => small && askOpen ? "" : `<p class="pp-q pp-h">Is this the shot?</p><div class="pp-two">
      <button type="button" class="pp-b big" data-act="reject" data-k="reject">Reject</button>${bigBtn("approve", "Approve")}</div>`,
    out: () => `<div class="pp-hr"><p class="pp-q">Take ${takeNo(c)} rejected</p>${textBtn("undo", "Undo")}</div>`,
  }[state]();
  return `<div class="pp-a ${state}" data-home tabindex="-1" role="group" aria-label="What to do with this panel">
    ${bad && !small ? failHtml(bad) : ""}
    ${body}
    ${canAsk && small && !askOpen ? two("ask") : ""}
    ${asking ? `<div class="pp-ask"><label for="pp-why">What should change?</label>
      <textarea id="pp-why" class="pp-area" rows="2" data-f="note" data-k="note" placeholder="Example: bigger jet, more dust">${esc(noteDraft(key))}</textarea>
      ${small ? `<button type="button" class="pp-b${state === "out" ? " main big" : ""}" data-act="generate" data-k="generate" ${off}>Render new take</button>`
              : two("generate")}</div>` : ""}
    ${state === "none" || asking ? (none
      ? `<button type="button" class="pp-set warn" data-act="${none.other ? "settings" : "connect"}" data-k="settings"><span>${esc(none.line || none.title)}</span><u>Fix</u></button>`
      : `<button type="button" class="pp-set${line.warn ? " warn" : ""}" data-act="settings" data-k="settings" aria-label="Change take settings: ${esc(line.text)}"><span>${esc(line.text)}</span><u>Change</u></button>`) : ""}
    ${canAsk && small && askOpen ? `<button type="button" class="pp-b" data-act="ask-off" data-k="ask-off">Cancel</button>` : ""}
  </div>`;
}

/* ---- palette and materials ---- */

const inkOn = hex => {
  const [r, g, b] = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16));
  return r * .299 + g * .587 + b * .114 > 140 ? "#111" : "#fff";
};
function derivedHtml(id) {
  const c = shownTake(id), under = waitingFor(id), bad = takeTrouble[takeKey(id)], pal = id === "PALETTE";
  const from = panelRoom.takes.concat(panelRoom.older).some(x => x.status === "APPROVED" && !DERIVED[x.panel_id]);
  const n = pal && c ? (c.references || []).length : 0, none = pal ? null : noModel();
  const off = !from || jobsOf(id).length || none ? "disabled" : "";
  const says = !c ? !from ? (pal ? "Approve a panel first. The palette is measured from your approved panels."
      : "Approve a panel first. Materials are made from your approved panels.")
    : pal ? "The main colors in your approved panels, measured from the pictures."
      : "Close-up studies of the surfaces in your approved panels, such as metal, dust and rubber."
    : [{ APPROVED: pal ? "Approved." : "Approved. It will appear on the board.", REJECTED: "Rejected." }[c.status] || "Is this right for the board?",
       n ? `Sampled from ${plural(n, "approved panel")}.` : ""].join(" ").trim();
  const make = (label, main) => `<button type="button" class="pp-b${main ? " main" : ""}" data-act="derive" data-k="derive" ${off}>${label}</button>`;
  const model = pal || (none && !none.other) ? "" : `<label class="pp-f pp-dm"><span>Model</span><select class="pp-sel" data-f="der-model" data-k="der-model">${
    modelOptions(takeSettings({ id }).model)}</select></label>`;
  const picture = !c ? "" : c.swatches?.length
    ? `<div class="pp-sw">${c.swatches.map(h => `<span style="flex:1;background:${esc(h)};color:${inkOn(h)}">${esc(h)}</span>`).join("")}</div>`
    : `<button type="button" class="pp-pic" data-act="zoom" data-k="zoom" aria-label="View full size"><img src="${takeUrl(c, "md")}" alt="${DERIVED[id]}"></button>`;
  return `<div class="pp-c pp-der" data-home tabindex="-1">${bad ? failHtml(bad) : ""}
    <div class="pp-sec"><h1 class="pp-h1">${DERIVED[id]}</h1><p>${says}</p></div>
    ${under && !c ? `<div class="pp-pic pp-none"><div role="status"><div class="pp-ring"></div><b>Rendering ${DERIVED[id].toLowerCase()}</b><br><span>${
        under.slow ? "Taking longer than usual" : "You can keep working"}</span></div></div>${
        under.slow ? `<div><button type="button" class="pp-b" data-act="stop" data-k="stop">Stop waiting</button></div>` : ""}`
      : c ? `${picture}<div class="pp-na pp-verbs">${make(pal ? "Sample again" : "Make another")}${
          c.status === "CANDIDATE" ? `<button type="button" class="pp-b main" data-act="approve" data-k="approve">Approve</button>`
            : c.status === "APPROVED" ? textBtn("withdraw", "Withdraw approval") : `${textBtn("undo", "Undo")}${textBtn("delete", "Delete")}`}</div>`
      : `${model}<div>${make(pal ? "Sample the palette" : "Render materials", true)}</div>`}
    ${none ? `<button type="button" class="pp-set warn" data-act="connect" data-k="connect"><span>${esc(none.line || none.title)}</span><u>Fix</u></button>` : ""}
    ${stripHtml(id)}</div>`;
}

const modelOptions = on => {
  const { usable, failed } = modelsNow();
  return ([...usable, ...failed].includes(on) ? "" : `<option value="" disabled selected>Choose a model</option>`) + usable.map(v => `<option value="${esc(v)}"${v === on ? " selected" : ""}>${esc(shortModel(v))}</option>`).join("")
    + failed.map(v => `<option value="${esc(v)}" disabled${v === on ? " selected" : ""}>${esc(shortModel(v))}, needs attention</option>`).join("");
};

/* --------------------------------------------------------- making a take */

/* A long render can outlive the request: the connection is cut at about a
   minute and the take still lands. So keep asking for it, until it comes or
   the user stops waiting. */
async function pollForNewTake(specId, panelId, beforeIds, { tries = Infinity, delayMs = 5000, signal, match = () => true } = {}) {
  for (let i = 0; i < tries; i++) {
    await new Promise(r => setTimeout(r, delayMs));
    if (signal?.aborted) return null;
    try {
      const fresh = (await api(`/api/specs/${specId}/candidates`) || [])
        .find(c => c.panel_id === panelId && !beforeIds.has(c.candidate_id)
          && !landedTakes.has(c.candidate_id) && match(c));
      if (fresh) return fresh;
    } catch { /* it may come back */ }
  }
  return null;
}

// What went wrong in plain words. The service's own words are kept beside it.
function troubleFrom(err, { n = 0, edit = false }) {
  const [head, detail = ""] = String(err.message).split("Provider said:");
  const said = head.replace(/^.*?(?:generation|re-render|region repair|derivation) failed: /i, "").trim();
  const quote = t => t.trim() ? `Reason given: “${t.trim().slice(0, 600)}”` : "";
  const out = { title: edit ? "Your edit wasn’t made" : `Take ${n} wasn’t made`, text: said, raw: "", kind: "failed", cure: poFix(head).actions?.[0] || null };
  const who = head.match(/^(.*?) (?:is out of credits|refused its key)\./)?.[1]?.replace(/^.*: /, "");
  const is = (kind, text, more = {}) => Object.assign(out, { kind, text, ...(edit ? {} : more) });
  if (head.startsWith("ENGINE REFUSED")) {
    is("refused", "The content breaks this model’s rules. Change the panel, or use another model.", { panel: true, model: true });
    out.raw = quote(detail);
  } else if (/ is out of credits\./.test(head))
    is("credits", `Your ${who ? `${who} ` : ""}account is out of credit. Nothing was charged${n > 2 ? `, and your ${n - 1} other takes are fine` : n > 1 ? ", and your other take is fine" : ""}.`, { model: true });
  else if (/^Not enough disk space/.test(head))
    is("space", `There’s no room for it. ${head.match(/: (.+?\.)(?:\s|$)/)?.[1] || head}`);
  else if (/ refused its key\./.test(head)) is("key", `Your ${who ? `${who} ` : ""}key was refused. Nothing was charged.`, { model: true });
  else {
    const plain = [[/timed? ?out|deadline/i, "It took too long."],
      [/\b(503|529)\b|overloaded|unavailable/i, "The model is too busy right now."],
      [/\b429\b|rate.?limit|too many requests/i, "Too many requests. Wait a minute."],
      [/connection error|getaddrinfo|network/i, "The app couldn’t connect."],
      [/returned no image/i, "No picture came back."],
      [/[{}<>]|Error code|\b500\b|Traceback/, "It stopped before the picture was finished."]].find(([re]) => re.test(said));
    if (plain) { out.text = plain[1]; out.raw = quote(said); }
  }
  return out;
}

/* Everything that ends in a new picture goes through here. One new take at a
   time for each panel, though another take can be edited meanwhile. It carries on whatever the user moves to: when it is done
   it is shown only to someone still looking at its place in the strip. */
async function makeTake(pid, send, { again = null, verb = "", engine = "", edit = false, match, landed = null, kept = null, said = null, of = "", full = false, back = "" } = {}) {
  const specId = panelRoom.id, key = `${specId}/${pid}`;
  if (takesUnderway[key] && !edit && !back) return null;
  const before = new Set(panelRoom.takes.map(c => c.candidate_id));
  const pick = boardRoomSel[specId], staged = pick.staged ??= {}, was = back ? "" : staged[pid];
  const p = panelRoom.spec.panels.find(x => x.id === pid), n = madeOf(pid) + 1 + jobsOf(pid).length;
  const name = DERIVED[pid] || `Take ${n} of ${p?.title || pid}`;
  // The id stands in for its take in the strip, and is the same after a reload.
  const token = back || `${Date.now().toString(36)}${Math.random().toString(36).slice(2)}`;
  const ctrl = new AbortController(), mine = { id: `new-${token}`, ctrl, slow: false, said, engine, of, full, sent: null };
  knownJobs.add(token);
  (takesUnderway[key] ??= []).push(mine);
  const slow = () => { if (!mine.slow) { mine.slow = true; drawRoom(); } };
  const clock = setTimeout(slow, 200000);
  const looking = () => activeView === "boards" && panelRoom?.id === specId && roomPick().panel === pid;
  // Said on every other screen. This panel's own page shows it in the picture's place.
  const job = working(`Making ${edit ? `your edit of ${p?.title || pid}` : DERIVED[pid] ? DERIVED[pid].toLowerCase() : `take ${n} of ${p?.title || pid}`}`, { stop: () => ctrl.abort(), shown: looking });
  delete takeTrouble[key];
  if (!back) { staged[pid] = mine.id; persistRoomSel(); moreOpen = askOpen = false; }
  drawRoom();
  if (said != null) hearBack(mine, key, token);
  let take = null, bad = null;
  try {
    take = await send(ctrl.signal, token);
  } catch (err) {
    if (err.name !== "AbortError") {
      if (err instanceof TypeError || (err.gateway && err.status >= 500)) {
        slow();
        take = await pollForNewTake(specId, pid, before, { signal: ctrl.signal, match });
      } else bad = { ...troubleFrom(err, { n, edit }), verb, edit };
    }
  }
  clearTimeout(clock); job.done();
  const saved = await kept?.(!!take, ctrl.signal.aborted);
  // The same words would be refused again. An edit's paint is worth going back to.
  if (bad && (edit || bad.kind !== "refused")) bad.again = again;
  if (bad && saved) bad.text += ` ${saved}`;
  if (take) { landedTakes.add(take.candidate_id); await landed?.(); }
  takesUnderway[key] = takesUnderway[key].filter(j => j !== mine);
  if (!takesUnderway[key].length) delete takesUnderway[key];
  // Still on the empty place in the strip: the picture fills it.
  const here = staged[pid] === mine.id;
  if (here) { if (take || was) staged[pid] = take ? take.candidate_id : was; else delete staged[pid]; persistRoomSel(); }
  if (take && !(here && looking())) say(`${name} ${pid === "MATERIALS" ? "are" : "is"} ready`);
  if (bad) {
    takeTrouble[key] = bad;
    if (DERIVED[pid]) bad.title = `${DERIVED[pid]} ${pid === "MATERIALS" ? "weren’t" : "wasn’t"} made`;
    if (!looking()) problem(edit || DERIVED[pid] ? bad.title : `${name} wasn’t made`, bad.text, [...(bad.cure ? [bad.cure] : []), { t: "Go to the panel", go: () => toRender(specId, pid) }]);
  }
  if (ctrl.signal.aborted && !take) {
    say("Stopped. If it still arrives, it will be with the takes");
    pollForNewTake(specId, pid, before, { tries: 60, match }).then(c => c && refreshPanels(specId).then(() => refreshTakes(specId)));
  }
  await refreshPanels(specId);
  await refreshTakes(specId);
  return take;
}

/* Takes the server is still making that this page did not start: it was
   reloaded, or opened in another tab. They wait like any other. */
function pickUp(specId, making) {
  for (const m of making) {
    if (knownJobs.has(m.job)) continue;
    const match = c => m.kind === "edit" ? c.repaired_from === m.of : m.kind === "full" ? c.rerendered_from === m.of
      : !c.repaired_from && !c.rerendered_from;
    makeTake(m.panel, signal => untilMade(specId, m, match, signal), { back: m.job, match, engine: m.engine,
      said: m.asked, of: m.of, edit: m.kind === "edit", full: m.kind === "full" });
  }
}
async function untilMade(specId, m, match, signal) {
  const at = `/api/specs/${encodeURIComponent(specId)}`;
  let over = false;
  while (!signal.aborted) {
    await new Promise(r => setTimeout(r, 5000));
    try {
      over = !(await api(`${at}/carried-feedback`)).making.some(x => x.job === m.job);
      if (!over) continue;
      const made = (await api(`${at}/candidates`)).findLast(c => c.panel_id === m.panel
        && c.created_at >= m.started && !landedTakes.has(c.candidate_id) && match(c));
      if (made) return made;
    } catch { continue; /* it may come back */ }
    throw new Error("This page was opened after it started, so the reason is not known.");
  }
  return null;
}

// Ask what was really sent, until the server has sent it.
async function hearBack(job, key, token) {
  for (let i = 0; i < 40; i++) {
    await new Promise(r => setTimeout(r, i < 10 ? 600 : 3000));
    if (!takesUnderway[key]?.includes(job)) return;
    try {
      const got = await api(`/api/takes/sent/${token}`);
      if (got.prompt) { job.sent = got; drawRoom(); return; }
    } catch { /* asked again */ }
  }
}

// The note as the server keeps it, or null.
async function noteKept(specId, pid, text) {
  try {
    const { items } = await api(`/api/specs/${encodeURIComponent(specId)}/carried-feedback`);
    return items.find(n => n.panel_id === pid && n.reason.trim().toLowerCase() === text.toLowerCase()) || null;
  } catch { return null; }
}

/* `retry` is the note and take of a try that failed: the same note goes again,
   and the server knows it as the one it has. */
async function newTake(retry = null) {
  const p = panelNow();
  if (!p || noModel() || tooMany(p)) return;
  const key = takeKey(p.id), specId = panelRoom.id;
  const note = noteDraft(key).trim() || retry?.note || "", from = retry?.from || shownTake(p.id)?.candidate_id || "";
  const s = takeSettings(p), once = oncePrompt[key] || "", refs = refsFor(p);
  let mine = null;
  await makeTake(p.id, (signal, job) => api(`/api/specs/${encodeURIComponent(specId)}/panels/${encodeURIComponent(p.id)}/generate`, {
    method: "POST", signal, json: { ref_ids: refs, image_size: s.size, aspect_ratio: s.shape,
      provider: s.model, render_prompt: once, note, from_candidate: from, job } }), {
    engine: s.model, said: note, match: c => !c.repaired_from && !c.rerendered_from, again: () => newTake({ note, from }),
    kept: async () => {
      if (!note) return "";
      mine = await noteKept(specId, p.id, note);
      if (mine && noteDraft(key).trim() === note) keepDraft(key, "");
      return mine ? "Your note is saved." : "";
    },
    landed: () => {
      if (noteDraft(key).trim() === note) keepDraft(key, "");
      if (oncePrompt[key] === once) delete oncePrompt[key];
    },
  });
  // Read once. A note already answered, or found to change nothing, is not asked about again.
  const old = mine?.intake?.deltas?.length && !mine.intake.dismissed && !("rest" in mine.intake);   // read before 2026-12-30
  if (mine && (!mine.intake || old) && !mine.retired && (!mine.spec_id || mine.spec_id === specId))
    proposeCorrections(specId, mine.source, () => offerArrived(specId, p.id));
}
async function offerArrived(specId, pid) {
  await refreshPanels(specId);
  if (activeView === "boards" && panelRoom?.id === specId && roomPick().panel === pid && narrowPage.matches && offerFor(panelNow()))
    say("Suggested changes are below");
}

/* A note is read for changes to the panel itself. Only advice: without a
   writing model there is none, and the note still applies. */
async function proposeCorrections(specId, source, onDone = () => refreshPanels(specId)) {
  try {
    const r = await api(`/api/specs/${encodeURIComponent(specId)}/candidates/${encodeURIComponent(source)}/correction-intake`,
      { method: "POST", json: {} });
    if ((r.deltas || []).length) onDone();
  } catch { /* advice only */ }
}

const editThisTake = () => {
  const p = panelNow(), c = shownTake(p.id), n = takeNo(c), refs = refsFor(p);
  return openEdit({ id: c.candidate_id, src: takeUrl(c), title: `Edit take ${n}`,
    text: noteDraft(takeKey(p.id)).trim(), model: takeSettings(p).model, settings: panelRoom.settings,
    keeps: `Only the painted part changes. Take ${n} is kept, and the edit is added as a new take.`,
    send: (mask, words, provider) => {
      const key = takeKey(p.id), body = new FormData(), draft = editDrafts[c.candidate_id];
      body.append("mask", mask, "mask.png");
      body.append("instruction", words);
      body.append("ref_ids", JSON.stringify(refs));
      // Back to the picture this edit is of, wherever the user has gone since.
      const reopen = () => { showTake(c.spec_id, p.id, c.candidate_id); drawRoom(); editThisTake(); };
      makeTake(p.id, (signal, job) => api(`${takePath(c, "repair")}?provider=${encodeURIComponent(provider)}&job=${job}`,
        { method: "POST", signal, body }), {
        engine: provider, edit: true, said: words, of: c.candidate_id, match: x => x.repaired_from === c.candidate_id, again: reopen, verb: "Open the edit again", kept: () => "Your paint and text are saved.",
        landed: () => {
          // Painted on since it was sent: that is the next edit, not this one.
          if (editDrafts[c.candidate_id] === draft) delete editDrafts[c.candidate_id];
          if (noteDraft(key).trim() === words) keepDraft(key, "");
        } });
    } });
};

/* ---------------------------------------------------------------- the acts */

// One act: do it, read again, say why when it was refused.
async function act(work, after = null) {
  if (acting) return;
  acting = true;
  const specId = panelRoom.id;
  try { await work(); after?.(); await refreshPanels(specId); }
  catch (err) { oops(err, "Your change wasn’t saved"); }
  finally { acting = false; }
}
// Paint belongs to the picture it was put on. The words stay.
const unpaint = c => { if (editDrafts[c.candidate_id]) editDrafts[c.candidate_id].paint = null; };
const setStatus = (c, status) => api(takePath(c, "status"), { method: "POST",
  json: status === "REJECTED" ? { status, reason: "" } : { status } });
const deleteTake = c => api(takePath(c), { method: "DELETE" });

const roomActs = {
  go: ({ pid }) => {
    roomPick().panel = pid; persistRoomSel();
    markPanel(panelRoom.id, DERIVED[pid] ? "" : pid);
    moreOpen = askOpen = false; noteEdit = null;
    drawRoom(); showInList();
    const info = $("#panels-page .pp-i");
    if (info) info.scrollTop = 0;
  },
  take: ({ id }) => { showTake(panelRoom.id, roomPick().panel, id); moreOpen = askOpen = false; drawRoom(); },
  boards: () => showView("assembly"),
  other: () => { useModel(noModel().other); drawRoom(); },
  next: () => roomActs.go({ pid: nextPanel(panelNow()).id }),
  panel: () => toPrepare(panelNow().id),
  // To the location the box names, and back to this panel.
  place: () => {
    const p = panelNow(), id = panelRoom.id, made = approvedOf(p.id)?.location;
    openLocation(made?.name ? made.id : placeOf(p).id, { label: p.title || p.id, go: () => toRender(id, p.id) });
  },
  zoom: () => {
    const pid = roomPick().panel, own = takesOf(pid), c = shownTake(pid) || olderTake(pid);
    const all = own.includes(c) ? own : [c];
    openLightbox(all.map(x => ({ src: takeUrl(x), name: `${panelNow()?.title || DERIVED[pid]}${
      DERIVED[pid] ? "" : `, take ${takeNo(x)}`}` })), all.indexOf(c));
  },
  details: () => { moreOpen = false; drawRoom(); openTakeDetails(); },
  more: () => { moreOpen = !moreOpen; drawRoom(); },
  settings: () => openTakeSettings(),
  connect: () => openModels("image"),
  ask: () => { askOpen = true; moreOpen = false; drawRoom(); $("#pp-why")?.focus({ preventScroll: true }); },
  "ask-off": () => { askOpen = false; drawRoom(); },
  generate: () => newTake(),
  fix: () => { moreOpen = false; editThisTake(); },
  sent: () => openSentPrompt(),
  stop: () => waitingFor(roomPick().panel)?.ctrl.abort(),
  again: () => takeTrouble[takeKey(roomPick().panel)].again(),
  cure: () => takeTrouble[takeKey(roomPick().panel)].cure.go(),
  said: () => { const t = takeTrouble[takeKey(roomPick().panel)]; t.open = !t.open; drawRoom(); },
  dismiss: () => { delete takeTrouble[takeKey(roomPick().panel)]; drawRoom(); },

  approve: () => act(async () => {
    const pid = roomPick().panel, c = shownTake(pid);
    const others = takesOf(pid).filter(x => x !== c && x.status === "APPROVED");
    await setStatus(c, "APPROVED");
    // One take is the shot. The one it replaces goes back to review.
    for (const x of others) await api(takePath(x, "unapprove"), { method: "POST" });
  }, () => { askOpen = false; updateBand(); }),
  withdraw: () => act(async () => {
    const c = shownTake(roomPick().panel);
    showTake(panelRoom.id, c.panel_id, c.candidate_id);
    await api(takePath(c, "unapprove"), { method: "POST" });
  }, updateBand),
  reject: async () => {
    const c = shownTake(roomPick().panel);
    showTake(panelRoom.id, c.panel_id, c.candidate_id);
    await act(() => setStatus(c, "REJECTED"));
    if (!narrowPage.matches && !matchMedia("(pointer:coarse)").matches) $("#pp-why")?.focus({ preventScroll: true });
  },
  undo: () => act(() => setStatus(shownTake(roomPick().panel), "CANDIDATE")),
  revise: async () => {
    const p = panelNow();
    if (!(await askConfirm({ title: `Change ${p.id} in this revision?`, yes: "Change it", no: "Leave it as it is",
      text: "You can edit it from now on, and the board will need a new take for it. This can’t be undone." }))) return;
    act(() => api(`/api/specs/${encodeURIComponent(panelRoom.id)}/revision-scope`, { method: "POST", json: { panel_id: p.id } }), updateBand);
  },

  replace: async () => {
    const c = shownTake(roomPick().panel), n = takeNo(c), ok = c.status === "APPROVED";
    if (ok && !(await askConfirm({ title: `Replace take ${n}?`, yes: "Choose a picture", no: "Keep this one", picture: takeUrl(c, "md"),
      text: "This take is approved. Replacing its picture withdraws the approval, so the board loses it until you approve it again." }))) return;
    const file = await pickPicture();
    if (!file) return;
    const body = new FormData();
    body.append("file", file);
    showTake(c.spec_id, c.panel_id, c.candidate_id);
    const job = working("Adding your picture");
    await act(() => api(`${takePath(c, "replace")}${ok ? "?withdraw=true" : ""}`, { method: "POST", body }),
      () => { unpaint(c); say(`Take ${n} is now your picture. The old one is under More, Previous picture`); updateBand(); });
    job.done();
  },
  previous: () => {
    const c = shownTake(roomPick().panel);
    moreOpen = false; drawRoom();
    act(() => api(takePath(c, "previous-picture"), { method: "POST" }), () => unpaint(c));
  },

  bigger: () => { moreOpen = false; drawRoom(); openFullSize(); },
  "to-ref": () => { moreOpen = false; drawRoom(); openSaveReference(); },
  crop: () => { moreOpen = false; drawRoom(); openSaveReference(true); },
  light: () => { moreOpen = false; drawRoom(); tryOtherLighting(panelRoom.id, shownTake(roomPick().panel)); },
  delete: async () => {
    const c = shownTake(roomPick().panel);
    moreOpen = false; drawRoom();
    if (!(await askConfirm({ title: DERIVED[c.panel_id] ? `Delete ${c.panel_id === "MATERIALS" ? "these materials" : "this palette"}?` : `Delete take ${takeNo(c)}?`,
      text: `${DERIVED[c.panel_id] ? "" : "Your note about it is kept. "}This can’t be undone.`, yes: "Delete it", no: "Keep it", picture: c.swatches?.length ? "" : takeUrl(c, "md") }))) return;
    act(() => deleteTake(c), () => delete roomPick().staged[c.panel_id]);
  },
  // This panel's only. Every other panel's takes stay.
  purge: async () => {
    const pid = roomPick().panel, gone = canGo(pid);
    moreOpen = false; drawRoom();
    if (!(await askConfirm({ title: `Delete ${plural(gone.length, "rejected take")}?`, yes: gone.length === 1 ? "Delete it" : "Delete them", no: gone.length === 1 ? "Keep it" : "Keep them",
      text: `Your notes about ${gone.length === 1 ? "it" : "them"} are kept. This can’t be undone.` }))) return;
    act(async () => { for (const c of gone) await deleteTake(c); });
  },

  "note-open": ({ id }) => {
    noteEdit = { source: id, text: panelRoom.notes.find(n => n.source === id).reason };
    drawRoom();
    $("#panels-page [data-f=note-edit]")?.focus();
  },
  "note-done": async ({ id }) => {
    const n = panelRoom.notes.find(x => x.source === id), text = (noteEdit?.text || "").trim();
    // An empty note is not a deleted one: the old words come back.
    if (!text || text === n.reason) { noteEdit = null; drawRoom(); return; }
    await act(() => noteCall(n, "feedback-edit", { reason: text }), () => { noteEdit = null; });
  },
  "note-flip": ({ id }) => {
    const n = panelRoom.notes.find(x => x.source === id);
    act(() => noteCall(n, "feedback-retire", { retired: !n.retired }));
  },
  "note-delete": async ({ id }) => {
    if (!(await askConfirm({ title: "Delete this note?", text: "New takes stop following it.", yes: "Delete it", no: "Keep it" }))) return;
    act(() => noteCall(panelRoom.notes.find(x => x.source === id), "feedback-delete", {}), () => { noteEdit = null; });
  },
  "sug-apply": ({ id }) => {
    const n = panelRoom.notes.find(x => x.source === id), indices = offered(n).filter(x => x.on).map(x => x.i);
    act(() => noteCall(n, "correction-intake/apply", { indices }), () => say(indices.length ? "Added to the panel" : "Left out of new takes"));
  },

  derive: () => {
    const id = roomPick().panel, url = `/api/specs/${encodeURIComponent(panelRoom.id)}/derive/${id.toLowerCase()}`;
    const engine = id === "MATERIALS" ? takeSettings({ id }).model : "";
    const old = takesOf(id).filter(c => c.status === "CANDIDATE");
    makeTake(id, (signal, job) => api(url, { method: "POST", signal, ...(engine ? { json: { provider: engine, job } } : {}) }), {
      engine, again: () => roomActs.derive(),
      // The new one takes its place once there is one. An approved one keeps
      // its place on the board until the new one is approved.
      landed: async () => { for (const c of old) await setStatus(c, "REJECTED").catch(() => {}); } });
  },
};
// One picture from the user's computer, or null.
const pickPicture = () => new Promise(done => {
  const input = Object.assign(document.createElement("input"), { type: "file", accept: "image/*", hidden: true });
  input.dataset.f = "own-picture";
  const end = file => { input.remove(); done(file); };
  input.onchange = () => end(input.files[0] || null);
  input.oncancel = () => end(null);
  document.body.append(input);
  input.click();
});
// The take a note came from may belong to an older revision.
const noteCall = (n, what, json) => api(`/api/specs/${encodeURIComponent(n.spec_id || panelRoom.id)}/candidates/${
  encodeURIComponent(n.source)}/${what}`, { method: "POST", json });

function bindRoom(host) {
  host.addEventListener("click", e => {
    const b = e.target.closest("[data-act]");
    if (b && !b.disabled && panelRoom) roomActs[b.dataset.act]?.(b.dataset);
  });
  host.addEventListener("input", e => {
    if (e.target.dataset.f === "note") keepDraft(takeKey(roomPick().panel), e.target.value);
    if (e.target.dataset.f === "note-edit" && noteEdit) noteEdit.text = e.target.value;
  });
  host.addEventListener("change", e => {
    if (e.target.dataset.f === "der-model") { useModel(e.target.value); drawRoom(); }
    if (e.target.dataset.f === "sug") {
      const k = `${e.target.dataset.id}:${e.target.dataset.n}`;
      if (e.target.checked) sugOff.delete(k); else sugOff.add(k);
      drawRoom();
    }
  });
}
// A click anywhere else, or Escape, puts the menu away.
document.addEventListener("pointerdown", e => {
  if (!moreOpen || e.target.closest?.("[data-menu], [data-act=more]")) return;
  // Taken away in place: a full redraw here would lose the click under it.
  moreOpen = false;
  $("#panels-page [data-menu]")?.remove();
  $("#panels-page [data-act=more]")?.setAttribute("aria-expanded", "false");
});
document.addEventListener("keydown", e => {
  if (e.key !== "Escape" || _modals.length || activeView !== "boards") return;
  if (moreOpen) { moreOpen = false; drawRoom(); $("#panels-page [data-act=more]")?.focus({ preventScroll: true }); }
  else if (noteEdit) { noteEdit = null; drawRoom(); }
  else if (askOpen) { askOpen = false; drawRoom(); }
});
narrowPage.addEventListener("change", () => activeView === "boards" && drawRoom());

/* ------------------------------------------------------------- the windows */

const ppWindow = ({ url, label, wide = false, home = "", mount }) => popUp({ url, label, bare: "pp", home,
  mount: (box, close) => { box.classList.add("pp-dlg"); if (wide) box.classList.add("wide"); mount(box, close); } });
const windowTop = title => `<div class="pp-dh"><h2>${esc(title)}</h2><button type="button" class="pp-b" data-x="close" data-k="close">Close</button></div>`;

async function tryOtherLighting(specId, c) {
  if (!(await askConfirm({ title: "Try other lighting?", yes: "Create it", no: "Not now",
    text: "This makes a new breakdown with one panel for each lighting mood you approved in Prod. Design. The shot itself stays the same. You’ll find it in Scene Breakdowns." }))) return;
  try {
    await api(takePath({ ...c, spec_id: c.spec_id || specId }, "lighting-study"), { method: "POST", json: {} });
    say("Added to Scene Breakdowns");
    updateBand();
  } catch (err) {
    if (!/no atmospheres/i.test(err.message)) { oops(err, "The breakdown wasn’t made"); return; }
    if (await askConfirm({ title: "Approve lighting moods first?", yes: "Go to Prod. Design", no: "Not now",
      text: "This production has none yet. Each one you approve becomes a panel." })) showView("wizard");
  }
}

function openFullSize() {
  const c = shownTake(roomPick().panel), pid = c.panel_id, n = takeNo(c);
  const can = editorsNow(panelRoom.settings), on = takeSettings({ id: pid }).model;
  ppWindow({ url: "full-size", label: "Make a full-size version", home: "#panels-page [data-act=more]", mount: (box, close) => {
    box.classList.add("small");
    box.innerHTML = `${windowTop("Make a full-size version")}<div class="pp-db">
      <p>Take ${n} is redrawn at a larger size and added as a new take. Small details can change. Take ${n} is kept.</p>
      <div class="pp-3"><label class="pp-f"><span>Size</span><select class="pp-sel" data-x="size"><option value="4K">4K, final</option><option value="2K">2K, for review</option></select></label>
      <label class="pp-f"><span>Model</span><select class="pp-sel" data-x="model" ${can.length ? "" : "disabled"}>${
        can.map(v => `<option value="${v}"${v === on ? " selected" : ""}>${esc(shortModel(v))}</option>`).join("") || "<option>None connected</option>"}</select></label></div></div>
      <div class="pp-df">${can.length ? "" : `<p class="pp-dim">Connect OpenAI or Gemini in Settings first.</p>`}
      <button type="button" class="pp-b main" data-x="go" ${can.length ? "" : "disabled"}>Make it</button></div>`;
    $("[data-x=close]", box).onclick = close;
    $("[data-x=go]", box).onclick = () => {
      const json = { image_size: $("[data-x=size]", box).value, provider: $("[data-x=model]", box).value };
      close();
      makeTake(pid, (signal, job) => api(takePath(c, "rerender"), { method: "POST", signal, json: { ...json, job } }), {
        engine: json.provider, of: c.candidate_id, full: true, match: x => x.rerendered_from === c.candidate_id,
        again: () => { showTake(c.spec_id, pid, c.candidate_id); drawRoom(); openFullSize(); } });
    };
  } });
}

/* ---- a take, or part of one, saved as a reference ---- */

// What a reference can be, and what a new take may copy from each. The four
// roles that change every take of the film are set in Prod. Design, not here.
const REF_KINDS = {
  Scene: ["SCENE_REFERENCE", { Composition: "composition", Content: "content", Light: "light", Colors: "palette" }],
  Location: ["LOCATION_GEOMETRY", { Layout: "layout", Shapes: "geometry", Camera: "camera" }],
  Character: ["CHARACTER_LIKENESS", { Face: "face", Hair: "hair", Build: "build", Age: "age" }],
  Vehicle: ["VEHICLE_GEOMETRY", { Proportions: "proportions", "Body panels": "panels", Stance: "stance", Details: "details" }],
  Prop: ["PROP_REFERENCE", { Shape: "form", Size: "scale", Materials: "materials" }],
};
const MIN_BOX = .02;   // the server refuses a smaller crop

// A reference named after a cast or object card joins that card.
async function joinCard(ref, name) {
  try {
    const card = (await api("/api/subjects")).find(s => s.name.toUpperCase() === name.toUpperCase());
    if (card) await api(`/api/subjects/${card.id}/link`, { method: "POST", json: { ref_id: ref.id } });
  } catch { /* the reference itself is saved */ }
}

function openSaveReference(crop = false) {
  const p = panelNow(), c = shownTake(roomPick().panel), n = takeNo(c), specId = panelRoom.id;
  const title = crop ? "Crop a reference" : "Save as a reference", names = refGroups().map(g => g.name);
  const first = kind => new Set(Object.keys(REF_KINDS[kind][1]).slice(0, 2));
  let kind = "Scene", copy = first(kind), box = null, from = null, busy = false;
  return ppWindow({ url: crop ? "crop-reference" : "save-reference", label: title, wide: crop, home: "#panels-page [data-act=more]", mount: (win, close) => {
    const about = `<div class="pp-3"><label class="pp-f"><span>Name</span><input class="pp-in txt" data-x="name" list="pp-names" maxlength="60" value="${
        esc(crop ? "" : String(p?.title || c.panel_id).slice(0, 60))}"></label>
      <label class="pp-f"><span>What is it?</span><select class="pp-sel" data-x="kind">${Object.keys(REF_KINDS).map(k => `<option>${k}</option>`).join("")}</select></label>
      <datalist id="pp-names">${names.map(x => `<option value="${esc(x)}">`).join("")}</datalist></div>
      <div class="pp-sec"><h3 class="pp-h2">What should new takes copy from it?</h3><div class="pp-chips" data-x="chips"></div></div>`;
    if (crop) win.classList.add("pp-edit");
    win.innerHTML = `${windowTop(title)}<div class="pp-db">${crop ? `<div class="pp-sec"><h3 class="pp-h2">1. Drag a box around the part you want</h3>
        <div class="pp-fixw"><div class="pp-fix"><img src="${takeUrl(c)}" alt="" draggable="false"><i hidden></i></div></div></div>
        <h3 class="pp-h2">2. Say what it is</h3>` : `<p>New takes can match this picture. You choose where it is used.</p>`}${about}</div>
      <div class="pp-df pp-dfw"><p class="pp-dim" data-x="says" role="status"></p><button type="button" class="pp-b main" data-x="go">Save reference</button></div>`;
    const el = x => $(`[data-x=${x}]`, win), named = () => el("name").value.trim();
    const live = () => {
      const tiny = box && (box.w < MIN_BOX || box.h < MIN_BOX);
      el("go").disabled = busy || !named() || !copy.size || (crop && (!box || tiny));
      el("says").textContent = crop && !box ? "Drag a box on the picture first" : tiny ? "That box is too small"
        : !named() ? "Give it a name" : !copy.size ? "Choose at least one thing to copy" : crop ? `Take ${n} is not changed` : "";
    };
    const chips = () => {
      el("chips").innerHTML = Object.keys(REF_KINDS[kind][1]).map(k =>
        `<button type="button" class="pp-b" data-chip="${k}" aria-pressed="${copy.has(k)}">${k}</button>`).join("");
    };
    el("chips").onclick = e => {
      const b = e.target.closest("[data-chip]");
      if (!b) return;
      const on = copy.has(b.dataset.chip);
      if (on) copy.delete(b.dataset.chip); else copy.add(b.dataset.chip);
      b.setAttribute("aria-pressed", String(!on));
      live();
    };
    el("kind").onchange = e => { kind = e.target.value; copy = first(kind); chips(); live(); };
    el("name").oninput = live;
    el("close").onclick = close;
    if (crop) {
      const fix = $(".pp-fix", win), mark = $("i", fix), unit = v => Math.max(0, Math.min(1, v));
      const at = e => { const r = fix.getBoundingClientRect(); return [unit((e.clientX - r.left) / r.width), unit((e.clientY - r.top) / r.height)]; };
      fix.addEventListener("pointerdown", e => { if (e.button) return; e.preventDefault(); fix.setPointerCapture(e.pointerId); from = at(e); });
      fix.addEventListener("pointermove", e => {
        if (!from) return;
        const [x, y] = at(e);
        box = { x: Math.min(from[0], x), y: Math.min(from[1], y), w: Math.abs(x - from[0]), h: Math.abs(y - from[1]) };
        mark.hidden = false;
        mark.style.cssText = `left:${box.x * 100}%;top:${box.y * 100}%;width:${box.w * 100}%;height:${box.h * 100}%`;
        live();
      });
      for (const up of ["pointerup", "pointercancel"]) fix.addEventListener(up, () => { from = null; });
    }
    el("go").onclick = async () => {
      if (busy) return;
      busy = true; live();
      const [head, words] = REF_KINDS[kind], name = named();
      const json = { role: `${head} — ${name.toUpperCase()}`, controls: [...copy].map(k => words[k]).join(", ") };
      try {
        const ref = crop
          ? await api("/api/references/crop", { method: "POST", json: { ...json, rect: box, source: { type: "candidate", spec_id: c.spec_id, id: c.candidate_id } } })
          : await api(takePath(c, "promote"), { method: "POST", json });
        await joinCard(ref, name);
        close();
        say("Saved. You can turn it on in Take settings");
        refreshPanels(specId);
      } catch (err) { busy = false; live(); el("says").textContent = err.message; }
    };
    chips(); live();
  } });
}

function openTakeDetails() {
  const p = panelNow(), c = shownTake(p.id) || olderTake(p.id), own = c.spec_id === panelRoom.id;
  const text = c.render_prompt || c.prompt || "", r = c.camera_recipe;
  const made = c.created_at && new Date(c.created_at);
  const seen = new Set(), refs = (c.references || []).filter(x => {
    const name = String(x.role).split("—")[1]?.trim();
    return name && !AUTO_ATTACH_HEADS.includes(roleHead(x.role)) && !seen.has(name.toUpperCase()) && seen.add(name.toUpperCase());
  });
  const facts = [
    ["Status", takeState(c)[1] + (c.status_reason ? `: ${c.status_reason}` : "")],
    ["Size", c.width && c.height ? `${c.width} × ${c.height}` : ""],
    ["Model", panelRoom.settings.providers?.[c.provider] ? shortModel(c.provider) : c.model],
    ["Made", made && !isNaN(made) ? made.toLocaleString("en-US", { dateStyle: "long", timeStyle: "short" }) : ""],
    ["Cinematography", c.cinematography?.rides ? c.cinematography.name : ""],
    ["Camera", r?.rides ? [r.name, r.focal, r.aperture].filter(Boolean).join(", ") : ""],
    ["Warning", (c.warnings || []).join(" ")],
    ["Saved as", c.promoted_ref ? `Reference ${c.promoted_ref}` : ""],
    ["File", c.candidate_id]].filter(([, v]) => v);
  const title = `${p.title || p.id}${own ? `, take ${takeNo(c)}` : ""}`;
  ppWindow({ url: "take-details", label: "Take details", home: "#panels-page [data-act=details]", mount: (box, close) => {
    box.innerHTML = `${windowTop(title)}<div class="pp-db"><dl class="pp-facts">${
      facts.map(([k, v]) => `<dt>${k}</dt><dd>${esc(v)}</dd>`).join("")}</dl>
      ${refs.length ? `<div class="pp-sec"><h2 class="pp-h2">References used</h2><div class="pp-refs">${refs.map(x => `<div class="pp-ref"><span class="pp-th"><img src="${refUrl(x.id)}" alt="" onerror="this.remove()"></span><span><b>${
        esc(sentence(String(x.role).split("—")[1].trim()))}</b></span></div>`).join("")}</div></div>` : ""}
      ${text ? `<div class="pp-sec"><div class="pp-hr"><h2 class="pp-h2">What this take was made from</h2></div><p class="po-tx">${esc(text)}</p></div>` : ""}
      ${c.model_notes ? `<div class="pp-sec"><h2 class="pp-h2">Notes from this take</h2><p class="pp-pre">${esc(c.model_notes)}</p></div>` : ""}</div>
      ${text ? `<div class="pp-df"><button type="button" class="pp-b" data-x="copy">Copy</button><button type="button" class="pp-b" data-x="save">Download</button></div>` : ""}`;
    $("[data-x=close]", box).onclick = close;
    if (!text) return;
    $("[data-x=copy]", box).onclick = e => copyText(text, e.currentTarget);
    $("[data-x=save]", box).onclick = () => {
      const a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([[`# ${title}`, "", ...facts.map(([k, v]) => `- ${k}: ${v}`),
        ...(c.references || []).map(x => `- Reference: ${x.id}, ${x.role}`), "", "---", "", text, ""].join("\n")],
        { type: "text/markdown;charset=utf-8" }));
      a.download = `${c.candidate_id}.md`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 5000);
    };
  } });
}

/* ---- take settings ---- */

function openTakeSettings() {
  const p = panelNow(), specId = panelRoom.id, key = takeKey(p.id);
  const base = `/api/specs/${encodeURIComponent(specId)}/panels/${encodeURIComponent(p.id)}`;
  let box, close, open = "", everything = false;
  // The prompt: `now` is what a take would send, `auto` what the panel makes.
  const pr = { open: false, now: "", auto: "", frozen: !!approvedOf(p.id), busy: "", bad: "", check: null };

  // The place and an object can share a name.
  const cardKey = g => `${g.place ? "place:" : ""}${g.name}`;
  const saveRefs = (groups, pal) => {
    const off = placeOff(p);
    p.ref_ids = [...groups.filter(g => !g.place).flatMap(g => picturesOf(p, g)), ...off.map(id => `-${id}`), ...paletteIds(pal)];
    sendRefs();
  };
  // Which of the location's pictures are left out.
  const savePlace = off => {
    const pal = paletteOf(p), on = refGroups().filter(g => groupOn(p, g)).flatMap(g => picturesOf(p, g));
    p.ref_ids = [...on, ...off.map(id => `-${id}`), ...paletteIds(pal)];
    sendRefs();
  };
  const sendRefs = () => {
    api(`${base}/refs`, { method: "POST", json: { ref_ids: p.ref_ids } })
      .catch(err => { oops(err, "This choice wasn’t saved"); if (err.offline) whenBack(`refs-${key}`, () => api(`${base}/refs`, { method: "POST", json: { ref_ids: p.ref_ids } })); });
    count();
    if (pr.open) readPrompt();
  };
  const count = () => askCount(p).then(() => paint());
  const readPrompt = async () => {
    pr.busy = pr.now ? "" : "Loading"; pr.bad = ""; paint();
    try {
      const got = await api(`${base}/prompt?refs=${encodeURIComponent(refsFor(p).join(","))}`);
      Object.assign(pr, { now: got.prompt, auto: got.compiled || got.prompt, frozen: !!got.frozen });
    } catch (err) { pr.bad = err.message; }
    pr.busy = "";
    paint();
  };
  const savePrompt = async text => {
    pr.busy = "Saving"; pr.bad = ""; paint();
    try {
      await api(`${base}/prompt`, { method: "POST", json: { prompt: text } });
      p.prompt_override = text;
      delete oncePrompt[key];
      pr.now = text || pr.auto;
      if (text) await readPrompt();
    } catch (err) { pr.bad = err.message; }
    pr.busy = ""; paint();
  };

  // Saved from a take of this scene, so it belongs with the scene's own.
  const madeHere = id => {
    const said = panelRoom.refs.find(r => r.id === id)?.notes || "";
    return panelRoom.takes.some(c => c.promoted_ref === id || said.includes(`${c.candidate_id} of `));
  };
  const groupsHtml = () => {
    const all = cardsOf(p), scene = new Set(panelRoom.library.map(x => String(x.name).toUpperCase()));
    // What this panel uses or its scene names. The rest is one click away.
    const near = all.filter(g => g.place || groupOn(p, g) || objectsNaming(p, g).length || scene.has(g.name.toUpperCase())
      || g.ids.some(madeHere));
    const shown = everything ? [...near, ...all.filter(g => !near.includes(g))] : near;
    return `${shown.length ? `<div class="pp-refs">${shown.map(g => {
      const on = groupOn(p, g), use = picturesOf(p, g), i = all.indexOf(g);
      return `<div class="pp-rc"><button type="button" class="pp-ref" data-x="ref" data-n="${i}" data-k="ref-${i}" aria-pressed="${on}">
          <span class="pp-th"><img src="${refUrl(use[0] || g.ids[0])}" alt=""></span>
          <span><b>${esc(g.name)}</b><span>${on ? "On" : "Off"}</span></span></button>
        ${on && g.ids.length > 1 ? `<button type="button" class="pp-t pp-wrap" data-x="pics" data-n="${i}" data-k="pics-${i}">${
          use.length === g.ids.length ? `All ${g.ids.length} ${g.place ? "location " : ""}pictures` : `${use.length} of ${g.ids.length} pictures`}</button>`
          : g.place ? `<span class="pp-dim">Location picture</span>` : ""}</div>`;
    }).join("")}</div>` : `<p>None yet. References you add for this scene appear here.</p>`}
    ${all.length > near.length ? `<div><button type="button" class="pp-t" data-x="all" data-k="all">${
      everything ? "Show only this scene’s" : `Show all ${all.length} references`}</button></div>` : ""}`;
  };
  // The pictures of one object, in place of the cards.
  const picturesHtml = g => {
    const use = picturesOf(p, g), i = cardsOf(p).findIndex(x => cardKey(x) === cardKey(g)), names = objectsNaming(p, g);
    return `<p class="pp-dim">Turn off any picture that pulls the take the wrong way.</p><div class="pp-refs">${g.ids.map((id, n) => `
      <button type="button" class="pp-ref" data-x="pic" data-n="${i}" data-id="${esc(id)}" data-k="pic-${esc(id)}" aria-pressed="${use.includes(id)}">
        <span class="pp-th"><img src="${refUrl(id)}" alt=""></span><span><b>Picture ${n + 1}</b><span>${use.includes(id) ? "On" : "Off"}</span></span></button>`).join("")}</div>
      ${names.map((o, n) => `<button type="button" class="pp-t pp-wrap" data-x="unmatch" data-n="${i}" data-o="${esc(o)}" data-k="un-${i}-${n}">“${esc(o)}” is not ${esc(g.name)}</button>`).join("")}`;
  };
  const refsHtml = blind => {
    const g = open && cardsOf(p).find(x => cardKey(x) === open), m = countOf(p), over = tooMany(p);
    const count = blind ? "None will be used" : over ? `Too many pictures. Turn off ${over}.` : m ? `${m.count} of ${m.max} pictures` : "";
    const others = modelsNow().usable.filter(v => sendsPlates(panelRoom.settings, v)).map(shortModel);
    return `<div class="pp-sec pp-gap"><div class="pp-hr"><h2 class="pp-h2">${g && !blind ? `${esc(g.name)} pictures` : "References"}</h2>${
        g && !blind ? `<button type="button" class="pp-t" data-x="back" data-k="back">Back to all references</button>`
          : `<span class="${blind || over ? "pp-amber" : "pp-dim"}" role="status">${count}</span>`}</div>
      ${blind ? `<div class="pp-tip"><b class="pp-amber">This model can’t use references</b><p>It only follows words, so characters and objects may not match.${
          others.length ? ` Choose ${esc(others.join(" or "))} to use them.` : ""}</p></div>`
        : g ? `${over ? `<p class="pp-amber">${count}</p>` : ""}${picturesHtml(g)}`
        : `<p class="pp-dim">The new take will match what is selected. Your production’s look is always included.</p>${
          m?.location_note ? `<p class="pp-dim">${esc(m.location_note)}</p>` : ""}${groupsHtml()}`}</div>`;
  };

  const SAYS = { auto: "Written automatically from this panel.", once: "Edited for the next take only.",
    saved: "Saved to this panel. Changes to the panel no longer update it. Your notes are still added." };
  const saysNow = () => SAYS[oncePrompt[key] ? "once" : p.prompt_override ? "saved" : "auto"];
  const tooLong = text => { const cap = promptLimit(takeSettings(p).model); return !!cap && text.length > cap; };
  const promptHtml = () => {
    const once = oncePrompt[key], saved = p.prompt_override, text = once || pr.now;
    const btn = (x, label, more = "") => `<button type="button" class="pp-t" data-x="${x}" data-k="${x}" ${more}>${label}</button>`;
    return `<div class="pp-sec"><div class="pp-hr"><h2 class="pp-h2">Prompt</h2>${btn("pr", pr.open ? "Hide" : "View and edit", `aria-expanded="${pr.open}"`)}</div>
      <p class="pp-dim" data-says>${saysNow()}</p>
      <p class="pp-amber" data-cap ${tooLong(text) ? "" : "hidden"}>This prompt is too long for this model.</p>
      ${pr.bad ? `<p class="pp-amber" role="alert">${esc(pr.bad)}</p>` : ""}
      ${pr.open ? `<div class="pp-na">${btn("rewrite", pr.busy === "rewrite" ? "Rewriting…" : "Rewrite it for me", pr.busy ? "disabled" : "")}${
          btn("check", pr.busy === "check" ? "Checking…" : "Check it against the scene", pr.busy ? "disabled" : "")}${
          btn("keep", "Save to this panel", `${once ? "" : "hidden"} ${pr.frozen ? "disabled" : ""}`)}${
          btn("auto", "Go back to automatic", `${once || saved ? "" : "hidden"} ${!once && pr.frozen ? "disabled" : ""}`)}</div>
        ${pr.frozen && (once || saved) ? `<p class="pp-dim">Withdraw the approval to change this panel’s own prompt.</p>` : ""}
        ${pr.check ? checkHtml(pr.check) : ""}
        <textarea class="pp-area" rows="7" data-x="text" data-k="text" data-keep="text" aria-label="Prompt" spellcheck="false" placeholder="${
          pr.now ? "" : "Loading"}">${esc(text)}</textarea>` : ""}</div>`;
  };
  const CHECKED = { ANGLE: "Camera", SUBJECT_PROMINENCE: "Subject", ACTION_COVERAGE: "Action", COMPOSITION: "Composition" };
  // Only what needs attention, with why and what to do instead.
  const checkHtml = v => {
    const warns = v.findings.filter(f => f.severity === "WARN");
    const cam = Object.entries(v.suggested_camera || {}).filter(([k, x]) => AXIS_WORDS[k] && x), add = v.purpose_amendment;
    const all = warns.length + (!warns.length && (cam.length || add) ? 1 : 0), off = pr.frozen ? "disabled" : "";
    const lost = v.anchor?.matched === false ? `<p class="pp-dim">The scene was not found in the script, so this was checked against the breakdown.</p>` : "";
    if (!all) return `<div class="pp-tip" role="status"><b>This matches the scene.</b>${lost}</div>`;
    return `<div class="pp-tip" role="status"><b>${plural(all, "thing")} to check</b>${lost}
      ${warns.map(f => `<p><b>${CHECKED[f.axis] || "Composition"}.</b> ${esc(f.note)}</p>${f.suggestion ? `<p>Suggested: ${esc(f.suggestion)}</p>` : ""}`).join("")}
      ${cam.length ? `<p>Suggested: ${esc(cam.map(([k, x]) => axisWord(k, x)).join(", ").toLowerCase())}.</p>
        <button type="button" class="pp-b" data-x="use-cam" data-k="use-cam" ${off}>Use this camera</button>` : ""}
      ${add ? `<p>Suggested description: ${esc(add)}</p><button type="button" class="pp-b" data-x="use-text" data-k="use-text" ${off}>Use this description</button>` : ""}
      ${pr.frozen && (cam.length || add) ? `<p class="pp-dim">Withdraw the approval to use these.</p>` : ""}
      <p class="pp-dim">Everything else matches the scene.</p></div>`;
  };

  const paint = () => {
    if (!box.isConnected) return;
    const s = takeSettings(p), pal = paletteOf(p), none = noModel(), blind = !sendsPlates(panelRoom.settings, s.model);
    const pick = (x, label, options) => `<label class="pp-f"><span>${label}</span><select class="pp-sel" data-x="${x}" data-k="${x}">${options}</select></label>`;
    const opt = (v, t, on, off) => `<option value="${esc(v)}"${on ? " selected" : ""}${off ? " disabled" : ""}>${esc(t)}</option>`;
    drawOver(box, `${windowTop("Take settings")}<div class="pp-db" data-keep="settings">
      <div class="pp-3">${pick("model", "Model", modelOptions(s.model))}
        ${pick("size", "Size", [["1K", "1K, quick draft"], ["2K", "2K, for review"], ["4K", "4K, final"]].map(([v, t]) => opt(v, t, v === s.size)).join(""))}
        ${pick("shape", "Shape", s.shapes.filter(a => a.can || a.id === s.shape).map(a => opt(a.id, a.label || a.id, a.id === s.shape)).join(""))}</div>
      ${s.model === "openai-chat" ? `<p class="pp-dim">${esc(shortModel(s.model))} makes pictures up to about 1.5K, whatever the size says.</p>`
        : s.model.startsWith("or:") ? `<p class="pp-dim">${esc(shortModel(s.model))} chooses the size and shape itself, whatever is set here.</p>` : ""}
      ${none ? `<div class="pp-tip"><b class="pp-amber">${esc(none.title)}</b><p>${esc(none.text)}</p><button type="button" class="pp-b" data-x="connect" data-k="connect">${none.act}</button></div>` : ""}
      ${refsHtml(blind)}
      <div class="pp-pal">${pick("pal", "Color palette", [opt("", "Automatic", !pal), ...palettes().map(x => opt(x.name, x.name, x.name === pal)),
        opt("none", "No color reference", pal === "none")].join(""))}${
        !blind && !pal && countOf(p)?.notes?.length ? `<p class="pp-dim">There is no palette for ${esc(countOf(p).languages.join(" or "))} yet. The colors come from the words in Prod. Design.</p>` : ""}</div>
      ${promptHtml()}</div>
      <div class="pp-df"><button type="button" class="pp-b" data-x="done" data-k="done">Done</button>
        <button type="button" class="pp-b main" data-x="go" data-k="go" ${noModel() || takesUnderway[key] || tooMany(p) ? "disabled" : ""}>Render take</button></div>`);
  };

  const ask = async (label, work) => {
    pr.busy = label; pr.bad = ""; paint();
    try { await work(); } catch (err) { pr.bad = err.message; }
    pr.busy = ""; paint();
  };
  const setText = text => { if (text.trim() && text.trim() !== pr.now.trim()) oncePrompt[key] = text; else delete oncePrompt[key]; };
  const onGroups = () => refGroups().filter(g => groupOn(p, g));
  const clicks = {
    close: () => close(), done: () => close(),
    go: () => { close(); newTake(); },
    all: () => { everything = !everything; paint(); },
    ref: ({ n }) => {
      const g = cardsOf(p)[+n], on = groupOn(p, g);
      if (g.place) {
        if (on && open === cardKey(g)) open = "";
        savePlace(on ? g.ids : []); paint(); return;
      }
      if (!on && !picturesOf(p, g).length) uiSet(picksKey(p), { ...uiGet(picksKey(p), {}), [g.name]: g.ids });
      if (on && open === cardKey(g)) open = "";
      const next = on ? onGroups().filter(x => x.name !== g.name) : [...onGroups(), g];
      saveRefs(next, paletteOf(p)); paint();
    },
    pics: ({ n }) => { open = cardKey(cardsOf(p)[+n]); paint(); $("[data-x=back]", box)?.focus({ preventScroll: true }); },
    back: () => { const i = cardsOf(p).findIndex(g => cardKey(g) === open); open = ""; paint(); $(`[data-k="pics-${i}"]`, box)?.focus({ preventScroll: true }); },
    connect: () => { close(); roomActs.connect(); },
    pic: ({ n, id }) => {
      const g = cardsOf(p)[+n], now = picturesOf(p, g), pal = paletteOf(p), on = onGroups();
      const next = g.ids.filter(x => (x === id) !== now.includes(x));
      if (g.place) {
        if (!next.length) open = "";
        savePlace(g.ids.filter(x => !next.includes(x))); paint(); return;
      }
      // The last picture off turns the whole reference off.
      if (!next.length) { open = ""; saveRefs(on.filter(x => x.name !== g.name), pal); paint(); return; }
      uiSet(picksKey(p), { ...uiGet(picksKey(p), {}), [g.name]: next });
      saveRefs(on, pal); paint();
    },
    unmatch: async ({ n, o }) => {
      const g = cardsOf(p)[+n], pal = paletteOf(p), on = onGroups();
      try {
        await api(`${base}/object-refs`, { method: "POST", json: { object: o, exclude: [g.name] } });
        ((p.ref_exclusions ??= {})[o] ??= []).push(g.name);
        open = ""; saveRefs(on.filter(x => x.name !== g.name), pal); paint();
      } catch (err) { oops(err, "Your change wasn’t saved"); }
    },
    pr: () => { pr.open = !pr.open; if (pr.open) readPrompt(); else paint(); },
    keep: () => savePrompt((oncePrompt[key] || "").trim()),
    auto: async () => {
      if (!p.prompt_override) { delete oncePrompt[key]; paint(); return; }
      if (await askConfirm({ title: "Use the automatic prompt?", text: "Your edited prompt for this panel is deleted. This can’t be undone.", yes: "Use automatic", no: "Keep mine" }))
        savePrompt("");
    },
    rewrite: () => ask("rewrite", async () => {
      const r = await api(`${base}/draft-prose`, { method: "POST", json: { ref_ids: refsFor(p), render_prompt: oncePrompt[key] || "" } });
      setText(r.prose);
    }),
    check: () => ask("check", async () => {
      pr.check = await api(`${base}/composition-check`, { method: "POST",
        json: { ref_ids: refsFor(p), render_prompt: oncePrompt[key] || "", provider: takeSettings(p).model === "mock" ? "mock" : "" } });
    }),
    "use-cam": () => ask("Saving", async () => {
      await api(`${base}/camera`, { method: "POST", json: { ...Object.fromEntries(
        Object.entries(pr.check.suggested_camera).filter(([k, x]) => AXIS_WORDS[k] && x)) } });
      // The camera it warned about is the one just changed.
      pr.check = { ...pr.check, suggested_camera: null, findings: pr.check.findings.filter(f => f.axis !== "ANGLE") };
      say("Camera changed on the panel");
      await readPrompt();
    }),
    "use-text": () => ask("Saving", async () => {
      const was = String(p.purpose || "").trim(), add = pr.check.purpose_amendment;
      await api(`${base}/purpose`, { method: "POST", json: { purpose: `${was}${was ? " " : ""}${add}` } });
      p.purpose = `${was}${was ? " " : ""}${add}`;
      pr.check.purpose_amendment = "";
      await readPrompt();
    }),
  };

  return ppWindow({ url: "take-settings", label: "Take settings", wide: true, home: "#panels-page [data-act=settings]", mount: (host, done) => {
    box = host; close = done;
    box.addEventListener("click", e => {
      const b = e.target.closest("[data-x]");
      if (b && !b.disabled) clicks[b.dataset.x]?.(b.dataset);
    });
    box.addEventListener("change", e => {
      const t = e.target, x = t.dataset.x;
      if (["model", "size", "shape"].includes(x)) {
        const was = takeSettings(p).shape;
        if (x === "model") useModel(t.value);
        else uiSet("gen", { ...uiGet("gen", {}), [x === "shape" ? "aspect" : x]: t.value });
        if (x === "shape") uiSet("takeShape", { ...uiGet("takeShape", {}), [key]: t.value });
        const s = takeSettings(p);
        if (x === "model" && s.shape !== was) say(`${shortModel(s.model)} can’t make ${was}. The shape is now ${s.shape}`);
        paint();
      }
      if (x === "pal") { saveRefs(onGroups(), t.value); paint(); }
    });
    box.addEventListener("input", e => {
      if (e.target.dataset.x !== "text") return;
      // Typed in place: only the lines around the box change.
      setText(e.target.value);
      const once = !!oncePrompt[key];
      $("[data-says]", box).textContent = saysNow();
      $("[data-x=auto]", box).hidden = !(once || p.prompt_override);
      $("[data-x=keep]", box).hidden = !once;
      $("[data-cap]", box).hidden = !tooLong(e.target.value);
    });
    paint();
    count();
    if (promptLimit(takeSettings(p).model)) readPrompt();
  } }).then(() => { if (activeView === "boards" && panelRoom?.id === specId) drawRoom(); });
}

/* ------------------------------------------------- editing part of a take */

function editorsNow(settings) {
  // Which ones can change part of a picture is the server's to say.
  const can = Object.keys(settings.providers || {}).filter(v =>
    settings.provider_meta?.[v]?.edits && providerUsable(settings, v));
  can.sort((a, b) => (b === "openai") - (a === "openai"));
  return can.length || !modelsNow(settings).usable.includes("mock") ? can : ["mock"];
}

/* Paint over what should change and say what you want there. The server puts
   back every pixel outside the paint, so nothing else can move. */
async function openEdit({ id, src, title, text = "", model = "", settings = null, keeps, reason = "", send }) {
  settings ||= await api("/api/settings");
  const name = v => String(settings.providers?.[v] || v).split(/ \(| — | - /)[0];
  const can = editorsNow(settings), engine = can.includes(model) ? model : can[0] || "";
  const kept = editDrafts[id] || {};
  let paint = kept.paint || null, painted = !!paint, erase = false, size = 56, at = null, sent = false;
  return ppWindow({ url: "edit-take", label: title, wide: true, home: "#panels-page [data-act=fix]", mount: (box, close) => {
    box.classList.add("pp-edit");
    box.innerHTML = `${windowTop(title)}<div class="pp-db">
      ${reason ? `<p class="pp-warn" role="alert">The edit was not made. ${esc(reason)}</p>` : ""}
      <div class="pp-sec"><h2 class="pp-h2">1. Paint over what should change</h2>
        <div class="pp-tools"><span class="pp-seg"><button type="button" class="pp-b" data-x="paint" aria-pressed="true">Paint</button><button type="button" class="pp-b" data-x="erase" aria-pressed="false">Erase</button></span>
          <button type="button" class="pp-t" data-x="all">Whole picture</button>
          <label class="pp-rng">Brush size<input type="range" min="12" max="120" value="${size}" data-x="size"></label>
          <button type="button" class="pp-t" data-x="clear">Clear</button></div>
        <div class="pp-fixw"><div class="pp-fix"><img src="${src}" alt="" draggable="false"></div></div></div>
      <div class="pp-sec"><label class="pp-h2" for="pp-words">2. Say what you want there</label>
        <textarea id="pp-words" class="pp-area" rows="2" placeholder="Example: a clear red stripe across the left wing">${esc(kept.text || text)}</textarea>
        ${!engine ? `<p class="pp-warn">Only OpenAI and Gemini models can edit a take. Connect one in Settings.</p>`
          : model && engine !== model ? `<p class="pp-dim">${esc(name(engine))} makes this edit. ${esc(name(model))} can’t change part of a picture.</p>` : ""}</div></div>
      <div class="pp-df pp-dfw"><p class="pp-dim" data-x="says" role="status"></p>
        <button type="button" class="pp-b main" data-x="go">Make this edit</button></div>`;
    const el = x => $(`[data-x=${x}]`, box), fix = $(".pp-fix", box), img = $("img", fix), words = $("#pp-words", box);

    const live = () => {
      const said = !!words.value.trim();
      el("go").disabled = !(engine && painted && said);
      el("says").textContent = !painted ? "Paint over part of the picture first" : !said ? "Now say what you want there" : keeps;
      el("paint").setAttribute("aria-pressed", String(!erase));
      el("erase").setAttribute("aria-pressed", String(erase));
    };
    // What counts is what is still painted, not what was ever drawn.
    const look = () => {
      const d = paint.getContext("2d").getImageData(0, 0, paint.width, paint.height).data;
      painted = false;
      for (let q = 3; q < d.length; q += 28) if (d[q] > 127) { painted = true; break; }
      live();
    };
    const ring = () => {
      const c = size / 2, o = `<circle cx="${c}" cy="${c}" r="${c - 2}" fill="none" stroke=`;
      fix.style.cursor = `url("data:image/svg+xml,${encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" width="${size}" height="${size}">${o}"#000" stroke-width="3"/>${o}"#fff" stroke-width="1.5"/></svg>`)}") ${Math.round(c)} ${Math.round(c)}, crosshair`;
    };
    const ready = () => {
      if (!paint) {
        paint = document.createElement("canvas");
        paint.width = img.naturalWidth; paint.height = img.naturalHeight;
      }
      fix.append(paint);
      ring();
    };
    if (img.complete && img.naturalWidth) ready(); else img.onload = ready;

    const spot = e => {
      const r = paint.getBoundingClientRect(), k = paint.width / r.width;
      return [(e.clientX - r.left) * k, (e.clientY - r.top) * k, size * k];
    };
    const line = (x0, y0, x1, y1, w) => {
      const g = paint.getContext("2d");
      g.globalCompositeOperation = erase ? "destination-out" : "source-over";
      g.strokeStyle = "#8FA0FF"; g.lineCap = "round"; g.lineWidth = w;
      g.beginPath(); g.moveTo(x0, y0); g.lineTo(x1 + .01, y1); g.stroke();
    };
    fix.addEventListener("pointerdown", e => {
      if (!paint || e.button) return;
      e.preventDefault();
      fix.setPointerCapture(e.pointerId);
      const [x, y, w] = spot(e);
      line(x, y, x, y, w);
      at = [x, y];
    });
    fix.addEventListener("pointermove", e => {
      if (!at) return;
      const [x, y, w] = spot(e);
      line(...at, x, y, w);
      at = [x, y];
    });
    for (const up of ["pointerup", "pointercancel"]) fix.addEventListener(up, () => { if (at) { at = null; look(); } });

    el("paint").onclick = () => { erase = false; live(); };
    el("erase").onclick = () => { erase = true; live(); };
    el("size").oninput = e => { size = +e.target.value; ring(); };
    el("clear").onclick = () => { if (!paint) return; paint.getContext("2d").clearRect(0, 0, paint.width, paint.height); painted = erase = false; live(); };
    el("all").onclick = () => {
      if (!paint) return;
      const g = paint.getContext("2d");
      g.globalCompositeOperation = "source-over"; g.fillStyle = "#8FA0FF";
      g.fillRect(0, 0, paint.width, paint.height);
      painted = true; erase = false; live();
    };
    words.oninput = live;
    el("close").onclick = close;
    el("go").onclick = async () => {
      if (sent) return;
      sent = true;
      // Solid everywhere, clear where the paint is.
      const m = document.createElement("canvas"), g = m.getContext("2d");
      m.width = paint.width; m.height = paint.height;
      g.fillRect(0, 0, m.width, m.height);
      g.globalCompositeOperation = "destination-out";
      g.drawImage(paint, 0, 0);
      const mask = await new Promise(done => m.toBlob(done, "image/png")), say = words.value.trim();
      close();
      send(mask, say, engine);
    };
    live();
    // Kept until the edit is made, however this window is closed.
    box._keep = () => { editDrafts[id] = { text: words.value, paint: painted ? paint : null }; };
    words.addEventListener("input", box._keep);
    for (const e of ["pointerup", "click"]) box.addEventListener(e, box._keep);
  } });
}
