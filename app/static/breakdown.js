/* One open breakdown on Scene Breakdowns (2026-12-28): the scene card, the
   panel cards, and the two pop-ups they open.
   Loaded before app.js; $, $$, esc, api and the rest are its globals.

   Everything here works on the saved document, never on what happens to be
   in a form. A panel's Save sends the saved sheet with that one panel
   changed, so it cannot carry anything else along. */

/* Scene details apply as they are typed and are saved in step 5. Until
   then they are kept here, so closing the pop-up or visiting another page
   loses nothing: "production/spec" -> { field: { now, was } }. */
const sceneEdits = {};
addEventListener("beforeunload", e => {
  if (Object.values(sceneEdits).some(x => Object.keys(x).length)) e.preventDefault();
});

let openSheetNow = null;      // the breakdown on the page
const copyOf = x => JSON.parse(JSON.stringify(x));
const sameThing = (a, b) => JSON.stringify(a) === JSON.stringify(b);

const SCENE_FIELDS = {
  subject: ["subject"], mode: ["mode"], board_type: ["board_type"],
  canvas: ["layout", "canvas"], int_ext: ["setting", "int_ext"],
  location: ["setting", "location"], time_of_day: ["setting", "time_of_day"],
  atmosphere: ["setting", "atmosphere"], scene: ["scene"],
  render_intent: ["render_intent"], forbidden: ["forbidden_elements"],
  weak: ["canon_budget", "weak_inference_max"],
  design_languages: ["design_languages"], environments: ["environments"],
  scene_lessons: ["scene_lessons"],
};
const SCOPE_FIELDS = ["design_languages", "environments", "scene_lessons"];
const SHEET_STEPS = ["identity", "direction", "questions", "scope", "panels"];
const HAS_SETTING = ["SCENE", "LOCATION", "LIGHTING_STUDY"];
const HAS_PANEL_LIGHT = ["LOCATION", "LIGHTING_STUDY"];
const TRASH = `<svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true"><path d="M3 5h12M7 5V3h4v2M4.5 5l.7 10h7.6l.7-10M7.5 8v4.5M10.5 8v4.5"></path></svg>`;

/* ------------------------------------------------ prepare and render */

/* Scene Breakdowns and Panels are two jobs on the same panels (2026-12-28).
   One bar serves both. It stands outside the page, so it cannot move when
   the user goes from one to the other. Both pages show the same scene:
   opening one here or there writes both `openSpec` and `boardSpec`. A draft
   has nothing to render, so beside one Panels keeps its last approved scene. */

let barScenes = null;          // every breakdown, as /api/specs last gave them
const markedPanel = {};        // "production/spec" -> the panel last worked on
let prepareNext = null;        // { pid } to open in Prepare: a panel, or null for a new one
const ROAD_ARROW = way => `<svg width="18" height="14" viewBox="0 0 18 14" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="${
  way === "left" ? "M17 7H2M8 1L2 7l6 6" : "M1 7h15M10 1l6 6-6 6"}"/></svg>`;
const markOf = specId => markedPanel[`${tabProduction}/${specId}`] || "";

// Where the user is, on both pages. No panel: Palette and Materials have no card.
function markPanel(specId, pid) {
  markedPanel[`${tabProduction}/${specId}`] = pid || "";
  if (pid) {
    const pick = boardRoomSel[specId] ??= uiGet("roomSel", {})[specId] || {};
    pick.panel = pid;
    persistRoomSel();
  }
  $$("#spec-editor .pwrap").forEach(w =>
    w.classList.toggle("sel", !!pid && !!$(`[data-panel="${pid}"]`, w)));
}

// A panel's state, said the same way on both pages.
function stateOfPanel(specId, spec, takes, pid) {
  const all = takes.filter(c => c.panel_id === pid);
  if (takesUnderway[`${specId}/${pid}`]?.length) return ["gen", "Rendering"];
  if (all.some(c => c.status === "APPROVED")) return ["ok", "Approved"];
  if ((spec.revision_scope?.carried || []).includes(pid)) return ["", "Not in revision"];
  if (all.some(c => c.status !== "REJECTED")) return ["rev", "To review"];
  return all.length ? ["no", "Rejected"] : ["", "No take yet"];
}

function drawBar() {
  const host = $("#scene-bar");
  if (!host) return;
  const prep = activeView === "specs";
  host.hidden = !prep && activeView !== "boards";
  if (host.hidden) return;
  const from = prep ? openSheetNow : panelRoom;
  const id = prep ? (drafting ? "" : uiGet("openSpec", "")) : panelRoom?.id || uiGet("boardSpec", "");
  const all = barScenes || [], here = all.find(s => s.specification_id === id);
  // What the page itself holds is newer than the list.
  // While it loads, the other page's copy of the same scene stands in.
  const now = [from, openSheetNow, panelRoom].find(x => x?.id === id);
  if (here && now) { here.subject = now.spec.subject; if (now === openSheetNow) here.locked = !!now.locked; }
  const list = prep ? all : all.filter(s => s.locked), draft = prep && !!here && !here.locked;
  const seg = now && now.spec.panels.map(p => stateOfPanel(id, now.spec, now.takes, p.id)[0]);
  const ok = seg?.filter(x => x === "ok").length;
  const job = (key, on, title, says, no = false) => `<button type="button" class="sw-s${on ? " on" : no ? " no" : ""}"
    data-bar="${key}" data-k="bar-${key}" ${on ? `aria-current="page"` : ""} ${no ? `aria-disabled="true"` : ""}>${
    !on && key === "prepare" ? ROAD_ARROW("left") : ""}<span class="sw-t"><b>${title}</b><span${no ? ` class="sw-amber"` : ""}>${says}</span></span>${
    !on && !no && key === "render" ? ROAD_ARROW("right") : ""}</button>`;
  const name = s => `${s.subject || s.specification_id}${revOf(s) > 1 ? `, revision ${revOf(s)}` : ""}${s.locked ? "" : ", draft"}`;
  drawOver(host, `<div class="sw-two" role="group" aria-label="Prepare or render panels">${
      job("prepare", prep, "Prepare panels", "Say what each shot needs")}${
      job("render", !prep, "Render panels", draft ? "Approve the breakdown first" : "Make takes, pick the shot", draft)}</div>
    <div class="sw-r">${list.length ? `<select class="sw-sel" data-bar="scene" data-k="bar-scene" aria-label="Scene">${
        here ? "" : `<option value="">Choose a scene</option>`}${list.map(s =>
        `<option value="${esc(s.specification_id)}"${s === here ? " selected" : ""}>${esc(name(s))}</option>`).join("")}</select>` : ""}${
      prep && list.length && !here ? `<span class="sw-say">or pick one in the script below</span>` : ""}${
      seg && !draft ? `<div class="sw-p"><span class="sw-bar" aria-hidden="true">${
        seg.map(x => `<i class="${x}"></i>`).join("")}</span><span>${ok} of ${seg.length} approved</span></div>` : ""}
      <span class="sw-sp"></span>${draft ? `<button type="button" class="sw-b sw-main" data-bar="approve" data-k="bar-approve">Approve breakdown</button>` : ""}${
      here ? `<button type="button" class="sw-b" data-bar="add" data-k="bar-add">Add panel</button>` : ""}</div>`);
  placeBar();
}

// It stays in view under whatever above it stays in view.
function placeBar() {
  const host = $("#scene-bar");
  if (!host || host.hidden) return;
  const stuck = el => el && getComputedStyle(el).position === "sticky" ? el.offsetHeight : 0;
  host.style.top = `${stuck($("header")) + stuck($("nav#nav"))}px`;
}

function bindBar() {
  const host = $("#scene-bar"), prep = () => activeView === "specs";
  host.addEventListener("click", e => {
    const b = e.target.closest("button[data-bar]"), what = b?.dataset.bar;
    if (!what || b.getAttribute("aria-disabled") || b.getAttribute("aria-current")) return;
    if (what === "prepare") showView("specs");
    else if (what === "render") showView("boards");
    else if (what === "approve") { if (openSheetNow) openSceneDetails(openSheetNow, { approve: true }); }
    else if (!prep()) toPrepare(null);
    else if (openSheetNow) openPanelDetails(openSheetNow, null);
  });
  host.addEventListener("change", e => {
    const id = e.target.value;
    if (!id) return;
    if (prep()) { openSpecEditor(id, { move: true }); return; }
    moreOpen = askOpen = false; noteEdit = null;
    uiSet("boardSpec", id);
    uiSet("openSpec", id);
    syncUrl(true);
    loadRoom(id);
  });
  const size = new ResizeObserver(placeBar);
  size.observe($("header"));
  size.observe($("nav#nav"));
}

// A window that closes steps back in the address. Go on once that has happened.
async function windowsClosed() {
  for (let i = 0; i < 100; i++) {
    await new Promise(r => setTimeout(r, i ? 10 : 0));
    if (!_modals.length && !_modalBacking) return;
  }
}

// To Render, on this panel.
async function toRender(specId, pid) {
  await windowsClosed();
  markPanel(specId, pid);
  uiSet("boardSpec", specId);
  uiSet("openSpec", specId);
  return showView("boards");
}

// To Prepare, with this panel's details open. No panel: a new one.
function toPrepare(pid) {
  prepareNext = { pid };
  return showView("specs");
}

// A take finished while the user was preparing: its card shows it.
async function refreshTakes(specId) {
  const b = openSheetNow;
  if (activeView !== "specs" || b?.id !== specId) return;
  const takes = await api(`/api/specs/${encodeURIComponent(specId)}/candidates`).catch(() => null);
  if (!Array.isArray(takes) || openSheetNow !== b) return;
  b.takes = takes;
  drawSheet(b);
}

/* What the way from a panel to Render is called. Null on a draft. */
function roadWord(b, pid) {
  if (!b.locked) return null;
  if (isFrozen(b, pid)) return "Go to Renders";
  if (b.carried.has(pid)) return "Open in Render panels";
  return b.takes.some(c => c.panel_id === pid) ? "Go to Renders" : "Render this panel";
}

/* ---------------------------------------------------------- the document */

async function readSheet(id) {
  const [got, subjects, refs, cands, image, places] = await Promise.all([
    api(`/api/specs/${id}`), api("/api/subjects"), api("/api/references"),
    api(`/api/specs/${id}/candidates`).catch(() => []),
    api(`/api/specs/${id}/scene-image`),
    api(`/api/specs/${id}/locations`),
    loadCinemaStyles(), loadCameraRecipes()]);
  const takes = Array.isArray(cands) ? cands : [];
  const frozen = new Set(takes.filter(c => c.status === "APPROVED").map(c => c.panel_id));
  const { spec, locked, approved = [], blocked = [] } = got;   // approved boards too
  return {
    id, spec, locked, version: got.version, subjects, refs, takes, frozen, image, places,
    key: `${tabProduction}/${id}`,
    bible: got.bible_catalog, inferred: got.bible_inferred, library: got.library,
    cameras: got.cameras || {},
    separate: got.separate || "", damaged: got.damaged || [],
    usedIds: got.used_panel_ids || [],
    approved, blocked,
    // One approval settles the board-level fields for the whole sheet.
    settled: approved.length > 0,
    settledBy: approved.length
      ? `SETTLED BY ${approved.map(c => c.candidate_id).join(", ")}` : "",
    // Panels carried from the revision this one was made from are read-only.
    carried: new Set(spec.revision_scope?.carried || []),
  };
}

const panelsOf = b => b.spec.panels || [];
const isFrozen = (b, pid) => b.frozen.has(String(pid).toUpperCase());
const takeOf = (b, pid) => {
  const list = b.takes.filter(c => c.panel_id === pid);
  // Nothing approved: the newest take still in the running, not the first made.
  // Of two approved, the newest: the board shows that one.
  return list.findLast(c => c.status === "APPROVED")
    || list.findLast(c => c.status === "CANDIDATE") || list.at(-1) || null;
};
const shareOf = (b, pid) =>
  (b.spec.layout?.panels || []).find(p => p.id === pid)?.allocation_percent ?? "";

function environmentsOf(b) {
  const wiz = (wizACache()?.environments || []).filter(e => e.name);
  const notes = Object.fromEntries(wiz.map(e => [String(e.name), e.notes || ""]));
  const names = [...(b.bible?.environments || [])];
  for (const n of Object.keys(notes))
    if (!names.some(o => o.toLowerCase() === n.toLowerCase())) names.push(n);
  // The read's own verbatim location assignment, never a fuzzy guess.
  const at = Object.fromEntries(wiz.flatMap(e =>
    (e.locations || []).map(l => [String(l).toLowerCase(), e.name])));
  const loc = String(b.spec.setting?.location || "").toLowerCase().trim();
  const inferred = !loc ? "" : at[loc]
    || Object.entries(at).find(([l]) => l.includes(loc) || loc.includes(l))?.[1] || "";
  return { names, notes, inferred };
}

const savedField = (b, f) => {
  const v = SCENE_FIELDS[f].reduce((o, k) => o?.[k], b.spec);
  if (v !== undefined && v !== null) return v;
  if (f === "board_type") return "LOCATION";
  if (f === "weak") return 2;
  if (f === "forbidden") return [];
  if (f === "environments") return b.inferred?.environments || [environmentsOf(b).inferred].filter(Boolean);
  if (SCOPE_FIELDS.includes(f)) return b.inferred?.[f] || [];
  return "";
};
const editsOf = b => (b.settled ? {} : sceneEdits[b.key] || {});
const fieldNow = (b, f) => (f in editsOf(b) ? editsOf(b)[f].now : savedField(b, f));
function editField(b, f, now) {
  if (b.settled) return;
  const mine = sceneEdits[b.key] ||= {};
  const was = mine[f]?.was ?? savedField(b, f);
  if (sameThing(now, savedField(b, f))) delete mine[f];
  else mine[f] = { now, was };
  if (!Object.keys(mine).length) delete sceneEdits[b.key];
}

// The sheet as step 5 saves it: every scene field as the pop-up shows it.
function withSceneFields(b) {
  const out = copyOf(b.spec);
  if (b.settled) return out;
  for (const [f, path] of Object.entries(SCENE_FIELDS)) {
    if (SCOPE_FIELDS.includes(f) && !b.bible?.exists) continue;
    const v = fieldNow(b, f), last = path[path.length - 1];
    const at = path.slice(0, -1).reduce((o, k) => o[k] ||= {}, out);
    at[last] = typeof v === "string" ? v.trim() : v;
  }
  out.canon_budget.unsupported_max = 0;
  out.layout.panels ||= [];
  return out;
}

/* Every save names the version it was made from, so a sheet that changed
   elsewhere is refused and never written over. One at a time: the second
   must carry the version the first one made. */
function putSheet(b, make) {
  return b.saving = (b.saving || Promise.resolve()).catch(() => {}).then(async () => {
    const doc = make();
    b.spec = await api(`/api/specs/${b.id}?base=${encodeURIComponent(b.version || "")}`, {
      method: "PUT", json: doc,
      onHeaders: h => { b.version = h.get("X-Sheet-Version") || b.version; } });
  });
}

const fieldWords = (f, v) => Array.isArray(v) ? v.join("\n") : String(v ?? "").replace(/_/g, " ");
const FIELD_NAMES = { scene: "scene", render_intent: "render intent", int_ext: "inside or outside", weak: "weak inference budget", forbidden: "forbidden elements", mode: "kind of breakdown" };
const fieldName = f => FIELD_NAMES[f] || f.replace(/_/g, " ");
/* `extra` is what else to save, or a function of the sheet it is saved over. */
async function saveScene(b, extra = {}, tries = 0) {
  // Something typed here may also have been changed on Panels since.
  const clash = Object.entries(editsOf(b)).filter(([f, e]) => !sameThing(e.was, savedField(b, f)));
  if (clash.length) {
    const keep = await askWhich(clash.map(([f, e]) => ({ name: fieldName(f), mine: fieldWords(f, e.now), theirs: fieldWords(f, savedField(b, f)) })));
    if (!keep) return false;
    for (const [f, e] of clash)
      if (keep[fieldName(f)] === "theirs") delete sceneEdits[b.key][f]; else e.was = savedField(b, f);
  }
  try { await putSheet(b, () => ({ ...withSceneFields(b), ...(typeof extra === "function" ? extra(b.spec) : extra) })); }
  catch (err) {
    // Saved somewhere else since: read that, and only ask when both changed the same thing.
    if (err.status !== 409 || tries > 2) throw err;
    await rereadSheet(b);
    return saveScene(b, extra, tries + 1);
  }
  delete sceneEdits[b.key];
  return true;
}

function nextPanelId(b) {
  // A number that still has takes is taken, even with its panel gone: the
  // new panel would open wearing the old one's pictures.
  const used = new Set([...panelsOf(b).map(p => p.id), ...b.usedIds]);
  let n = 1, id;
  do id = `P${String(n++).padStart(2, "0")}`; while (used.has(id));
  return id;
}

const rowsFor = (doc, pid) => (doc.evidence_ledger || [])
  .filter(r => String(r.panel_id || "").toUpperCase() === pid);

// The saved sheet with one panel changed, and its evidence with it.
function withPanel(b, d) {
  const doc = copyOf(b.spec), pid = d.panel.id;
  doc.panels ||= [];
  const at = doc.panels.findIndex(p => p.id === pid);
  if (at < 0) doc.panels.push(d.panel); else doc.panels[at] = d.panel;
  if (!b.settled) {
    doc.layout ||= {};
    const shares = doc.layout.panels ||= [];
    const mine = shares.find(p => p.id === pid);
    const share = parseFloat(d.share) || 0;
    if (mine) mine.allocation_percent = share;
    else shares.push({ id: pid, allocation_percent: share });
  }
  const old = rowsFor(b.spec, pid);
  const ledger = [];
  for (const r of doc.evidence_ledger || []) {
    if (String(r.panel_id || "").toUpperCase() !== pid) { ledger.push(r); continue; }
    const kept = d.rows.find(x => x.from >= 0 && sameThing(old[x.from], r) && !x.used);
    if (kept) { kept.used = true; ledger.push(kept.row); }
  }
  let top = Math.max(0, ...(doc.evidence_ledger || [])
    .map(r => parseInt(String(r.object_id || "").replace(/\D/g, ""), 10) || 0));
  for (const x of d.rows) {
    if (x.from < 0) ledger.push({ ...x.row,
      object_id: `OBJ-${String(++top).padStart(3, "0")}` });
    delete x.used;
  }
  doc.evidence_ledger = ledger;
  return doc;
}

function withoutPanel(b, pid) {
  const doc = copyOf(b.spec);
  doc.panels = (doc.panels || []).filter(p => p.id !== pid);
  doc.evidence_ledger = (doc.evidence_ledger || [])
    .filter(r => String(r.panel_id || "").toUpperCase() !== pid);
  if (!b.settled && doc.layout?.panels)
    doc.layout.panels = doc.layout.panels.filter(p => p.id !== pid);
  return doc;
}

/* What still stops an approval — the rules validate_spec.py enforces. Those
   that do not change as the user types come with the sheet, as `blocked`. */
function lockReasons(b) {
  const doc = b.settled ? b.spec : withSceneFields(b);
  const rows = doc.evidence_ledger || [], out = [];
  const pass = new Set(rows.filter(r => r.status === "PASS")
    .map(r => `${String(r.panel_id).toUpperCase()}|${String(r.object).toLowerCase()}`));
  const gaps = (doc.panels || []).flatMap(p => (p.required_objects || [])
    .filter(o => !pass.has(`${p.id}|${String(o).toLowerCase()}`)).map(() => p.id));
  const on = pid => [...new Set(pid)];
  if (gaps.length) out.push({ text: `${gaps.length} REQUIRED OBJECT(S) WITHOUT A PASS ROW`,
                              panels: on(gaps) });
  const share = (doc.layout?.panels || [])
    .filter(x => (doc.panels || []).some(p => p.id === x.id))
    .reduce((n, x) => n + (+x.allocation_percent || 0), 0);
  if ((doc.panels || []).length && (share < 99 || share > 101))
    out.push({ text: `ALLOCATION ${Math.round(share * 10) / 10}% OF 100%`, panels: [] });
  const bare = rows.filter(r => !String(r.source || "").trim());
  if (bare.length) out.push({ text: `${bare.length} EVIDENCE ROW(S) WITHOUT A CITATION`,
                              panels: on(bare.map(r => r.panel_id)) });
  const weak = rows.filter(r => r.evidence_class === "WEAK_INFERENCE" && r.status === "PASS");
  const most = +doc.canon_budget?.weak_inference_max || 0;
  if (weak.length > most) out.push({ text: `WEAK INFERENCE ${weak.length} OF ${most} ALLOWED`,
                                     panels: on(weak.map(r => r.panel_id)) });
  return [...out, ...(b.blocked || [])];
}

/* What to withdraw before a breakdown can be unlocked or deleted, "" when
   nothing holds it. */
function withdrawFirst(held, to) {
  if (!held?.length) return "";
  const word = { BOARD: "the board", PALETTE: "Palette", MATERIALS: "Materials" };
  const names = [...new Set(held.map(x => word[x.panel_id] || x.panel_id))];
  const what = held.length > 2 ? `${held.length} approvals`
    : names.length < held.length ? `${held.length} approvals of ${names[0]}`
    : `the approval${names.length > 1 ? "s" : ""} of ${names.join(" and ")}`;
  return `Withdraw ${what} to ${to}`;
}

// The next breakdown of this place gets the same name. It must not find
// what was ticked, typed and picked for this one.
function forgetSheet(id) {
  uiSet(`spconf.${id}`, {});
  delete sceneEdits[`${tabProduction}/${id}`];
  delete boardRoomSel[id];
  const { [id]: gone, ...rest } = uiGet("roomSel", {});
  uiSet("roomSel", rest);
}

/* Step confirmations are the reader's own ticks and never block anything.
   A settled step was fixed by an approved take, so there is no tick. */
const ticksOf = b => uiGet(`spconf.${b.id}`, {});
const stepSettled = (b, s) => b.settled && ["identity", "direction", "scope"].includes(s);
const stepDone = (b, s) => !!ticksOf(b)[s] || stepSettled(b, s);
function tickStep(b, s, on) {
  const t = { ...ticksOf(b) };
  if (on) t[s] = 1; else delete t[s];
  uiSet(`spconf.${b.id}`, t);
}

/* ---------------------------------------------------------- on the page */

/* `arrive`: the page was just opened, so it stands still at the panel the
   user was on instead of sliding to the top of the breakdown. */
async function openSpecEditor(specId, { move = false, arrive = false } = {}) {
  uiSet("openSpec", specId);
  syncUrl(true);
  drawBar();
  let b;
  try { b = await readSheet(specId); }
  catch (err) {
    oops(err, "The breakdown didn’t open");
    closeBreakdown();
    return;
  }
  if (uiGet("openSpec", "") !== specId || !$("#spec-editor")) return;
  openSheetNow = b;
  if (b.locked) uiSet("boardSpec", specId);
  underScript("sheet");
  drawSheet(b);
  watchImage(b);
  MODAL_OPENERS["scene-details"] = () => openSceneDetails(b);
  MODAL_OPENERS["scene-image"] = () => pickSceneImage(b);
  for (const l of b.places.locations) {
    MODAL_OPENERS[`change-${l.id}`] = () => changePlaceHere(b, l.id);
    MODAL_OPENERS[`replace-${l.id}`] = () => useAnotherPlace(b, l.id);
  }
  for (const p of panelsOf(b))
    MODAL_OPENERS[`panel-${p.id}`] = () => openPanelDetails(b, p.id);
  MODAL_OPENERS["new-panel"] = () => openPanelDetails(b, null);
  pointScript(b, move);
  const stood = placeCameFrom?.id === specId ? placeCameFrom.y : null;
  placeCameFrom = null;
  if (stood !== null) scrollTo({ top: stood, behavior: "instant" });
  else if (!arrive) requestAnimationFrame(() => toSheetTop($("#spec-editor")));
  else if (!toCard(markOf(specId))) toSheetTop($("#spec-editor"), false);
  const next = prepareNext;
  prepareNext = null;
  if (next) openPanelDetails(b, next.pid);
}

function pointScript(b, move) {
  scriptView?.open(b.id);
  const first = move && scriptView?.scenes.find(x => x.spec_id === b.id);
  if (first) scriptView.goLine(first.line);
}

// Put a panel's card in the middle of what is in view, and the keyboard on it.
function toCard(pid) {
  const card = pid && $(`#spec-editor [data-panel="${pid}"]`);
  if (!card) return false;
  const at = card.parentElement.getBoundingClientRect(), top = $("#scene-bar").getBoundingClientRect().bottom;
  scrollBy({ top: at.top - top - Math.max(24, (innerHeight - top - at.height) / 2), behavior: "instant" });
  card.focus({ preventScroll: true });
  return true;
}

// Read it again after a save, and redraw it if it is still the one open.
async function rereadSheet(b) {
  const { saving } = b;
  Object.assign(b, await readSheet(b.id), { saving });
  for (const p of panelsOf(b))
    MODAL_OPENERS[`panel-${p.id}`] = () => openPanelDetails(b, p.id);
  drawSheet(b);
}

const scenesOf = b => (scriptView?.scenes || []).filter(s => s.spec_id === b.id);

function sceneWhere(b) {
  const list = scenesOf(b), set = b.spec.setting || {};
  if (!list.length) {
    const place = [set.int_ext ? `${set.int_ext}.` : "", set.location || ""]
      .filter(Boolean).join(" ") + (set.location && set.time_of_day ? ` – ${set.time_of_day}` : "");
    return { tag: place.trim().toUpperCase(), page: "" };
  }
  const first = list[0], last = list[list.length - 1];
  const more = list.length > 1 ? `and ${list.length - 1} more` : "";
  const pages = !scriptView.paged ? "" : first.page === last.page
    ? `page ${first.page}` : `pages ${first.page} to ${last.page}`;
  return { tag: first.heading, page: [more, pages].filter(Boolean).join(", ") };
}

/* The scene image. Only a click here makes one: the server starts the first
   when a breakdown is created, and opening a breakdown only looks. */
async function watchImage(b) {
  if (b.watching) return;
  b.watching = true;
  try {
    while (openSheetNow === b && $("#spec-editor .scard") && b.image.status === "generating") {
      await new Promise(r => setTimeout(r, 2000));
      const now = await api(`/api/specs/${b.id}/scene-image`);
      if (!sameThing(now, b.image)) showImage(b, now);
    }
  } catch { /* deleted, or another production is open now */ }
  finally { b.watching = false; }
}

function showImage(b, image) {
  b.image = image;
  const wrap = openSheetNow === b && $("#spec-editor .scwrap");
  if (wrap) wrap.innerHTML = sceneCardHtml(b);
}

async function makeImage(b) {
  if (b.image.status === "generating" || b.asked) return;
  b.asked = true;
  try {
    // It is made from the saved breakdown, so what was typed goes in first.
    if (Object.keys(editsOf(b)).length) {
      if (!(await saveScene(b))) return;
      drawSheet(b);
    }
    showImage(b, await api(`/api/specs/${b.id}/scene-image`, { method: "POST" }));
    watchImage(b);
  } catch (err) { showImage(b, { ...b.image, status: "failed", reason: err.message }); }
  finally { b.asked = false; }
}

// An approved panel as the scene image. The server keeps the one it replaces.
function pickSceneImage(b) {
  const list = panelsOf(b).map(p => [p, takeOf(b, p.id)]).filter(([, c]) => c?.status === "APPROVED");
  return ppWindow({ url: "scene-image", label: "Select a scene image", wide: true,
    home: "#spec-editor [data-f=pick-image]", mount: (box, close) => {
      box.innerHTML = `${windowTop("Select a scene image")}<div class="pp-db">${list.length
        ? `<div class="pp-refs pp-big">${list.map(([p, c]) => `
          <button type="button" class="pp-ref" data-take="${esc(c.candidate_id)}" aria-current="${c.candidate_id === b.image.from_take}">
            <span class="pp-th"><img src="/api/specs/${b.id}/candidates/${encodeURIComponent(c.candidate_id)}/image${pictureQuery(c, "thumb")}" alt=""></span>
            <span><b>${esc(p.title || p.id)}</b><span>${c.candidate_id === b.image.from_take ? "In use" : esc(p.id)}</span></span></button>`).join("")}</div>`
        : `<p>No approved panels yet. Approve one in Render panels and it appears here.</p>`}
        <p class="pp-amber" role="alert" data-x="bad" hidden></p></div>`;
      $("[data-x=close]", box).onclick = close;
      $$("[data-take]", box).forEach(t => t.onclick = async () => {
        const all = $$("[data-take]", box);
        all.forEach(x => x.disabled = true);
        try {
          showImage(b, await api(`/api/specs/${b.id}/scene-image/take/${encodeURIComponent(t.dataset.take)}`, { method: "POST" }));
          close();
        } catch (err) {
          all.forEach(x => x.disabled = false);
          const bad = $("[data-x=bad]", box);
          bad.textContent = err.message; bad.hidden = false;
        }
      });
      setTimeout(() => ($("[aria-current=true]", box) || $("[data-take]", box) || $("[data-x=close]", box))?.focus(), 0);
    } });
}

// A take whose picture was replaced has a new address, so the old one is never shown from memory.
const pictureQuery = (c, size = "") => [c.pixels ? `v=${c.pixels}` : "", size ? `size=${size}` : ""].filter(Boolean).join("&").replace(/^(?=.)/, "?");

// Scene details that the picture is made from.
const IN_THE_PICTURE = ["subject", "int_ext", "location", "time_of_day", "atmosphere",
  "scene", "render_intent", "forbidden", "design_languages", "environments"];

function leadPicture(b) {
  const lead = panelsOf(b).find(p => p.composition_role === "hero") || panelsOf(b)[0];
  const ok = b.takes.filter(c => c.status === "APPROVED");
  const c = ok.findLast(x => x.panel_id === lead?.id) || ok[0]
    || takeOf(b, lead?.id) || b.takes[0];
  return c ? `/api/specs/${b.id}/candidates/${encodeURIComponent(c.candidate_id)}/image${pictureQuery(c)}` : "";
}

const answersOf = b => {
  const all = b.spec.unresolved_questions || [], said = b.spec.question_answers || {};
  return { all, said, answered: all.filter(q => String(said[q] || "").trim()).length };
};

function sceneCardHtml(b) {
  const at = sceneWhere(b), q = answersOf(b), im = b.image;
  const pic = im.url ? `${im.url}&size=md` : leadPicture(b);
  const making = im.status === "generating", failed = im.status === "failed";
  const stale = im.url && (im.stale || IN_THE_PICTURE.some(f => f in editsOf(b)));
  const words = (big, small, more = "") => `<span class="sc-wait${more}" role="status">${
    more ? "" : `<i class="sc-ring" aria-hidden="true"></i>`}<span class="sc-w1">${big}</span>${
    small ? `<span class="sc-w2">${esc(small)}</span>` : ""}</span>`;
  const over = making
    ? words(pic ? "Generating a new scene image" : "Generating the scene image",
            "From the description, the place and the time of day")
    : pic ? "" : !im.engine ? words("No model connected", "Connect one to generate this image", " sc-fail")
    : failed ? words("The scene image didn’t generate", im.reason, " sc-fail")
    : words("No scene image yet", "", " sc-fail");
  const note = !pic ? "" : failed ? im.reason : stale ? "Details changed since this image" : "";
  const verb = !im.engine && (!pic || failed) ? ["connect", "Connect a model"]
    : ["make", pic ? "Regenerate" : failed ? "Try again" : "Generate"];
  const facts = [String(fieldNow(b, "mode")).replace(/_/g, " "),
    q.all.length ? `${q.answered} OF ${q.all.length} QUESTIONS ANSWERED` : "NO QUESTIONS",
    Object.keys(editsOf(b)).length ? "NOT SAVED" : ""].filter(Boolean).join(" · ");
  return `
    <button type="button" class="scard" data-f="scene"
        aria-label="Scene details, ${esc(fieldNow(b, "subject"))}">
      <span class="sc-pic">${pic ? `<img${making ? ` class="old"` : ""} src="${pic}" alt="">` : ""}${over}</span>
      <span class="sc-paper"><span class="k sc-k">SCENE</span>
        ${at.tag ? `<span class="sc-h"><span class="sc-tag">${esc(at.tag)}</span>${
          at.page ? `<span class="sc-pg">${esc(at.page)}</span>` : ""}</span>` : ""}
        <span class="sc-d">${esc(fieldNow(b, "scene"))}</span>
        <span class="sc-f"><span class="k">${esc(facts)}</span><span class="sc-go">Scene details</span></span></span>
    </button>${making ? "" : `
    <div class="sc-re"><button type="button" class="sc-rb" data-f="${verb[0]}"${
      verb[0] === "connect" ? ` title="${esc(noModelSentence())}"` : ""}>${verb[1]}</button><button
      type="button" class="sc-rb" data-f="pick-image" aria-label="Select an approved panel as the scene image">Select</button>${
      note ? `<span class="sc-st" role="status">${esc(note)}</span>` : ""}</div>`}`;
}

function panelCardHtml(b, p) {
  const take = takeOf(b, p.id), title = esc(p.title || "Untitled panel");
  const id = `<span class="k">${esc(p.id)}</span>`;
  const shot = p.scale ? `${esc(String(p.scale).replace(/_/g, " "))} SHOT` : "SHOT NOT SET";
  const objects = (p.required_objects || []).join(", ") || "No required objects";
  const face = take ? `
      <span class="made-frame">
        <img src="/api/specs/${b.id}/candidates/${encodeURIComponent(take.candidate_id)}/image${pictureQuery(take, "thumb")}" loading="lazy" alt="">
        <span class="made-id k">${esc(p.id)}</span>
        <span class="made-foot"><span class="made-state k ${take.status === "APPROVED" ? "ok" : "hold"}">${esc(take.status)}</span></span>
      </span>
      <span class="pc-t">${title}</span><span class="pc-p">${esc(p.purpose || "")}</span>` : `
      <span class="pblank">
        <span class="pb-top">${id}<span class="k pb-n">· NO TAKE YET</span></span>
        <span class="pb-t">${title}</span>
        <span class="pb-d">${esc(p.purpose || "No description yet")}</span>
        <span class="pb-f"><span class="k">${shot}</span><span class="pb-m">${esc(objects)}</span></span>
      </span>`;
  const fixed = isFrozen(b, p.id), held = b.carried.has(p.id);
  const why = fixed ? "Its take is approved. Withdraw that approval first" : held ? "It is carried from the locked revision" : "";
  const road = roadWord(b, p.id);
  return `<div class="pwrap${markOf(b.id) === p.id ? " sel" : ""}">
    <button type="button" class="pcard${take ? "" : " blank"}" data-panel="${esc(p.id)}"
      aria-label="Panel details, ${esc(p.id)}, ${title}">${face}</button>
    <button type="button" class="ptrash" data-trash="${esc(p.id)}"
      aria-label="Delete panel ${esc(p.id)}${why ? `. ${why}` : ""}" title="${why || "Delete panel"}"${why ? ` aria-disabled="true"` : ""}>${TRASH}</button>${road ? `
    <button type="button" class="pgo" data-road="${esc(p.id)}" aria-label="${road}, ${esc(p.id)}">${road}${ROAD_ARROW("right")}</button>` : ""}</div>`;
}

function drawSheet(b) {
  const host = $("#spec-editor");
  if (!host || openSheetNow !== b) return;
  const { spec, locked } = b, list = panelsOf(b);
  const okCount = list.filter(p => isFrozen(b, p.id)).length;
  const done = SHEET_STEPS.filter(s => stepDone(b, s)).length;
  const cites = spec.citations || {}, held = withdrawFirst(b.approved, "unlock");
  const panel = document.createElement("div");
  panel.className = "panel spec-editor seq";
  panel.innerHTML = `
    <div class="seq-head"><span class="pid-badge k">${esc(b.id)}</span>
      <h2 class="seq-subject">${esc(fieldNow(b, "subject") || b.id)}</h2>
      <span class="seq-progress mono k">${[esc(spec.status), locked ? "LOCKED" : "",
        `R${spec.revision || 1}`, `${done} OF ${SHEET_STEPS.length} ${
          b.settled ? "SETTLED" : "CONFIRMED"}`].filter(Boolean).join(" · ")}</span>
      <button type="button" class="verb" data-f="close-sheet">Close breakdown</button></div>
    ${b.separate ? `<p class="mini" role="status">An older revision of this breakdown could not be joined to it, so both were kept. ${esc(b.separate)}</p>` : ""}
    ${b.carried.size ? `<p class="mini mono k seq-by">REVISES ${
      spec.revision_scope.revised.length} OF ${list.length} PANELS · ${b.carried.size} CARRIED FROM ${
      esc(spec.revised_from?.specification_id || "")}</p>` : ""}
    ${locked ? `<div class="gate-strip lock-strip">
      <span class="gate-label k">LOCKED</span>
      <span class="gate-text mono k">${!okCount ? held ? "SCENE DETAILS FROZEN" : "NOTHING APPROVED · EDITABLE"
        : okCount === list.length ? "EVERY PANEL APPROVED · SETTLED"
        : `${okCount} OF ${list.length} PANELS FROZEN`}${held ? ` · ${esc(held.toUpperCase())}` : ""}</span>
      <button type="button" class="block-act" data-f="lock-unlock"${held ? " disabled" : ""}>Unlock &amp; edit</button></div>` : ""}
    <div class="scwrap">${sceneCardHtml(b)}</div>
    ${placesHtml(b)}
    <section class="made2" aria-label="Panels"><div class="step-head">
      <span class="step-label mono k">PANELS</span>
      <span class="step-meta mono k">${list.length} · ${okCount} APPROVED${cites.demoted
        ? ` · <span class="step-meta-alert">${cites.demoted} OF ${cites.claimed} CITATIONS NOT FOUND · HELD</span>` : ""}</span>
      <span class="step-acts">${ticksOf(b).panels
          ? `<button type="button" class="step-confirmed mono k" data-f="untick" title="Unconfirm">✓ CONFIRMED</button>`
          : `<button type="button" class="verb" data-f="tick">Confirm</button>`}</span></div>
      <div class="pgrid">${list.map(p => panelCardHtml(b, p)).join("")}
        <button type="button" class="pcard padd" data-f="add-panel">+ Add panel</button></div></section>`;
  host.replaceChildren(panel);
  drawBar();
  panel.onclick = e => {
    const hit = k => e.target.closest(`[data-${k}]`);
    const act = hit("f")?.dataset.f;
    if (hit("trash")) { if (hit("trash").getAttribute("aria-disabled") !== "true") askDelete(b, hit("trash").dataset.trash); }
    else if (hit("road")) toRender(b.id, hit("road").dataset.road);
    else if (hit("panel")) openPanelDetails(b, hit("panel").dataset.panel);
    else if (act === "scene") openSceneDetails(b);
    else if (act === "make") makeImage(b);
    else if (act === "pick-image") pickSceneImage(b);
    else if (act === "connect") openModels("image");
    else if (act === "places-all") { b.allShown = !b.allShown; drawSheet(b); $("#spec-editor [data-f=places-all]")?.focus({ preventScroll: true }); }
    else if (act?.startsWith("place-")) placeActs[act](b, b.places.locations.find(l => l.id === e.target.closest("[data-lid]").dataset.lid));
    else if (act === "add-panel") openPanelDetails(b, null);
    else if (act === "close-sheet") closeBreakdown();
    else if (act === "tick" || act === "untick") { tickStep(b, "panels", act === "tick"); drawSheet(b); }
    else if (act === "lock-unlock") unlockSheet(b);
  };
}

async function askDelete(b, pid) {
  const p = panelsOf(b).find(x => x.id === pid), take = takeOf(b, pid);
  if (!(await askConfirm({ title: `Delete ${pid}?`, text: `${p?.title ? `${p.title}. ` : ""}Its description and its objects are deleted too. This can’t be undone.`, yes: "Delete it", no: "Keep it",
    picture: take ? `/api/specs/${b.id}/candidates/${encodeURIComponent(take.candidate_id)}/image${pictureQuery(take, "md")}` : "" }))) return false;
  try {
    await putSheet(b, () => withoutPanel(b, pid));
    delete MODAL_OPENERS[`panel-${pid}`];
    await rereadSheet(b);
    return true;
  } catch (err) {
    if (err.status === 409) await rereadSheet(b).catch(() => {});
    oops(err, `${pid} wasn’t deleted`, [{ t: "Try again", go: () => askDelete(b, pid) }]);
    return false;
  }
}

async function unlockSheet(b) {
  if (!(await askConfirm({ title: "Unlock this breakdown?", text: "You can change it again. It leaves Panels until you approve it once more. Takes you’ve made are kept.", yes: "Unlock it", no: "Keep it locked" }))) return false;
  try {
    await api(`/api/specs/${b.id}/unlock`, { method: "POST" });
    say("Breakdown unlocked");
    updateBand();
    await rereadSheet(b);
    return true;
  } catch (err) { oops(err, "It wasn’t unlocked"); return false; }
}

/* ----------------------------------------------------------- the pop-ups */

/* `approve`: opened to approve the breakdown, so it opens at that step and
   closes once it is done. */
function openSceneDetails(b, { approve = false } = {}) {
  return popUp({ url: "scene-details", label: "Scene details", mount: (box, close) => {
    const off = b.settled ? "disabled" : "";
    const val = f => esc(fieldNow(b, f));
    const pick = (f, list) => `<select data-f="${f}" ${off}>${list.map(([v, t]) =>
      `<option value="${esc(v)}"${String(fieldNow(b, f)) === v ? " selected" : ""}>${esc(t)}</option>`).join("")}</select>`;
    const ticks = (f, names, none) => names.map(n => `<label class="mini check"><input type="checkbox"
      data-many="${f}" value="${esc(n)}" ${fieldNow(b, f).includes(n) ? "checked" : ""} ${off}> ${esc(n)}</label>`).join("")
      || `<span class="mini mono">${none}</span>`;

    // The places Production Design lists. The strip and this menu are one answer.
    const placeOptions = () => {
      const here = b.places.locations.find(l => l.from), typed = String(fieldNow(b, "location"));
      const all = allPlaces.list || (here ? [here] : []);
      const now = here?.id || all.find(l => (l.headings || []).some(h => lowered(h.heading) === lowered(typed)))?.id || "";
      return `${now ? "" : `<option value="" selected>${esc(typed || "—")}</option>`}${all.map(l =>
        `<option value="${esc(l.id)}"${l.id === now ? " selected" : ""}>${esc(l.name)}</option>`).join("")}`;
    };
    const setPlace = async lid => {
      const here = b.places.locations.find(l => l.from), to = allPlaces.list?.find(l => l.id === lid);
      if (!to) return;
      if (here) { await placeHere(b, here.id, { swap: lid }, `This breakdown now uses ${to.name}`); draw(); }
      else { editField(b, "location", to.headings[0].heading); live(); drawSheet(b); }
    };

    const footHtml = () => {
      const { all, answered } = answersOf(b);
      const left = SHEET_STEPS.filter(s => !stepDone(b, s)).length;
      const why = b.locked ? [] : lockReasons(b);
      const open = all.length - answered;
      const gate = b.locked
        ? `LOCKED · ${esc((withdrawFirst(b.approved, "unlock") || "Editable").toUpperCase())}`
        : [open ? `${open} QUESTION${open === 1 ? "" : "S"} OPEN` : "",
           left ? `${left} STEP${left === 1 ? "" : "S"} UNCONFIRMED` : ""]
          .filter(Boolean).join(" AND ") || "EVERY STEP CONFIRMED, EVERY QUESTION ANSWERED";
      return `<div class="gen-gate mono k">${gate}</div>${why.map(r => `
        <div class="lock-why"><span class="gate-label k">CANNOT LOCK</span><span class="k">${esc(r.text)}</span>
          ${r.panels.slice(0, 6).map(pid => `<button type="button" class="verb" data-to-panel="${esc(pid)}">${esc(pid)}</button>`).join("")}</div>`).join("")}`;
    };
    const carryHtml = () => {
      const langs = fieldNow(b, "design_languages").map(x => x.toUpperCase());
      const env = fieldNow(b, "environments")[0], n = fieldNow(b, "scene_lessons").length;
      const own = panelsOf(b).filter(p => (p.design_languages || []).length || p.environment);
      return [`${own.length ? "BOARD CARRIES" : "PROMPT WILL CARRY"} — ${["RENDERING LANGUAGE (ALWAYS)",
        ...langs, ...(env ? [`ENV: ${env.toUpperCase()}`] : []),
        ...(n ? [`${n} SCENE LESSON${n === 1 ? "" : "S"}`] : [])].join(" · ")}`,
        ...own.map(p => `${p.id} OVERRIDES — ${[...(p.design_languages || []).map(x => x.toUpperCase()),
          ...(p.environment ? [`ENV: ${p.environment.toUpperCase()}`] : [])].join(" · ")}`)]
        .map(t => `<div class="k">${esc(t)}</div>`).join("");
    };
    // What moves as you type: the gate, what the prompt carries, and which
    // setting fields this kind of board has.
    const live = () => {
      $("[data-f=foot]", box).innerHTML = footHtml();
      const carry = $("[data-f=carry]", box);
      if (carry) carry.innerHTML = carryHtml();
      const kind = fieldNow(b, "board_type");
      $$("[data-setf]", box).forEach(l => l.classList.toggle("hidden",
        l.dataset.setf === "time_of_day" ? kind !== "SCENE" : !HAS_SETTING.includes(kind)));
      const lock = $("[data-f=approve]", box);
      if (lock) lock.disabled = !!lockReasons(b).length;
    };

    const draw = () => {
      const { spec, locked, bible } = b, q = answersOf(b), env = environmentsOf(b);
      const top = $(".pop-scroll", box)?.scrollTop || 0;
      const envNow = fieldNow(b, "environments")[0] || "";
      const allFixed = panelsOf(b).length && panelsOf(b).every(p => isFrozen(b, p.id));
      const step = (n, id, name, more) => seqStep({ n, id, label: name, done: stepDone(b, id),
        frozen: stepSettled(b, id), frozenWhy: b.settledBy, ...more });
      const tods = [...new Set(["", ...TIMES_OF_DAY, "MAGIC HOUR", ...(bible?.atmospheres || []),
                                fieldNow(b, "time_of_day")])];
      box.innerHTML = `<div class="pop-scroll spec-editor seq">
        ${spec.autofilled ? `<div class="step-note mono seq-autofill k">AUTO-FILLED</div>` : ""}
        ${spec.autofill ? `<p class="mini seq-by">Drafted by ${esc(spec.autofill.model)} from: “${esc(spec.autofill.prompt)}”</p>` : ""}
        <div class="steps">
        ${step("01", "identity", "IDENTITY", { body: `
          <div class="grid-form">
            <label class="k">Subject <input type="text" data-f="subject" value="${val("subject")}" ${off}></label>
            <label class="k">Mode ${pick("mode", [["CANON_EXTRACTION", "From the script"], ["DESIGN_EXPLORATION", "Design exploration"]])}</label>
            <label class="k" title="${esc(boardTypeTitle("What kind of board this is."))}">Board type ${
              pick("board_type", BOARD_TYPES.map(t => [t.value, t.label]))}</label>
            <label class="k">Canvas <input type="text" data-f="canvas" value="${val("canvas")}" ${off}></label></div>
          <div class="grid-form">
            <label class="setf k" data-setf="int_ext">INT / EXT ${
              pick("int_ext", ["", "INT", "EXT", "INT/EXT"].map(v => [v, v || "—"]))}</label>
            <label class="setf k" data-setf="location">Location <select data-f="location" ${off}>${placeOptions()}</select></label>
            <label class="setf k" data-setf="time_of_day">Time of day ${
              pick("time_of_day", tods.map(v => [v, v || "—"]))}</label>
            <label class="setf k" data-setf="atmosphere">Atmosphere <input type="text" data-f="atmosphere" list="atmo-list" placeholder="e.g. dusk and lanterns, storm approach…" value="${val("atmosphere")}" ${off}>
              <datalist id="atmo-list">${(bible?.atmospheres || []).map(t => `<option value="${esc(t)}">`).join("")}</datalist></label></div>` })}
        ${step("02", "direction", "DIRECTION", { body: `
          <div class="grid-form">
            <label class="wide k">The Scene <textarea data-f="scene" placeholder="One paragraph describing the scene" ${off}>${val("scene")}</textarea></label>
            <label class="wide k">Render intent <textarea data-f="render_intent" placeholder="How this board should feel" ${off}>${val("render_intent")}</textarea></label>
            <label class="wide k">Forbidden elements <textarea data-f="forbidden" placeholder="one per line" ${off}>${esc(fieldNow(b, "forbidden").join("\n"))}</textarea></label>
            <label class="k">Weak-inference budget <input type="number" min="0" data-f="weak" value="${val("weak")}" ${off}></label></div>` })}
        ${step("03", "questions", "OPEN QUESTIONS", {
          meta: q.all.length ? `${q.answered} OF ${q.all.length} ANSWERED` : "NONE",
          verbs: q.all.length ? `<button type="button" class="verb" data-f="answer-qs"${locked ? " disabled" : ""}>${
            q.answered ? "Edit answers" : "Answer these"}</button>` : "",
          body: !q.all.length ? "" : `<ul class="q-list">${q.all.map(x => `
            <li${String(q.said[x] || "").trim() ? ' class="answered"' : ""}>${esc(x)}${
              String(q.said[x] || "").trim() ? `<span class="q-ans kb">${esc(q.said[x])}</span>` : ""}</li>`).join("")}</ul>` })}
        ${step("04", "scope", "SCOPE", { meta: bible?.exists ? "" : "NEEDS THE ART DIRECTION BIBLE",
          body: !bible?.exists ? "" : `<div class="scope-cols">
            <div class="fgroup"><span class="f-label k">Design languages</span><div>${
              ticks("design_languages", bible.design_languages, "NONE")}</div></div>
            <div class="fgroup"><span class="f-label k">Environment</span>
              <select data-f="environments" ${off}><option value="">— none —</option>${env.names.map(n =>
                `<option value="${esc(n)}"${envNow.toLowerCase() === n.toLowerCase() ? " selected" : ""}>${esc(n)}${
                  env.notes[n] ? ` — ${esc(env.notes[n].slice(0, 44))}` : ""}${
                  bible.environments.includes(n) ? "" : " (not in Bible yet)"}</option>`).join("")}</select>
              ${!spec.environments && envNow ? `<p class="mini mono k">INFERRED FROM THE LOCATION</p>` : ""}</div>
            <div class="fgroup"><span class="f-label k">Scene lessons</span><div>${
              ticks("scene_lessons", bible.scene_lessons, "NONE YET")}</div></div></div>
          <div class="scope-carry" data-f="carry"></div>
          ${spec.design_languages ? "" : `<p class="mini mono k">INFERRED · NOT SAVED</p>`}` })}
        ${seqStep({ n: "05", label: "APPROVE &amp; LOCK", verbs: `
          ${allFixed ? "" : `<button type="button" class="${approve && !locked ? "ghost" : "primary"}" data-f="save">Save</button>
          <button type="button" class="ghost" data-f="validate">Validate</button>`}
          ${locked ? `<button type="button" class="danger" data-f="unlock"${b.approved?.length ? " disabled" : ""}>Unlock &amp; edit</button>`
                   : `<button type="button" class="${approve ? "primary" : "ghost"}" data-f="approve">Approve &amp; lock</button>`}`,
          body: `<div data-f="foot"></div><div data-f="report"></div>` })}
        </div></div>`;
      $(".pop-scroll", box).scrollTop = top;
      live();
    };

    box.oninput = box.onchange = e => {
      const t = e.target, many = t.dataset.many;
      if (t.dataset.f === "location") {
        if (e.type === "change") setPlace(t.value).catch(err => { oops(err, "The location wasn’t changed"); draw(); });
        return;
      }
      if (many) editField(b, many, $$(`[data-many="${many}"]:checked`, box).map(x => x.value));
      else if (t.dataset.f === "environments") editField(b, "environments", t.value ? [t.value] : []);
      else if (t.dataset.f === "forbidden") editField(b, "forbidden",
        t.value.split("\n").map(s => s.trim()).filter(Boolean));
      else if (t.dataset.f === "weak") editField(b, "weak", parseInt(t.value || "0", 10));
      else if (t.dataset.f in SCENE_FIELDS) editField(b, t.dataset.f, t.value);
      else return;
      live();
      drawSheet(b);
    };

    const acts = {
      save: async () => { if (await saveScene(b)) say("Breakdown saved"); },
      validate: async () => {
        if (!(await saveScene(b))) return;
        const r = await api(`/api/specs/${b.id}/validate`, { method: "POST" });
        const ok = r.valid && r.audit_decision !== "FAIL";
        const items = [...r.errors.map(x => `validator: ${x}`),
          ...r.audit_findings.map(f => `${f.severity} ${f.type}: ${f.message}`)];
        return `<div class="report ${ok ? "pass" : "fail"}"><b>${ok ? "SPEC_PASS" : "SPEC_FAIL"}</b> — audit: ${
          esc(r.audit_decision)}${items.length ? `<ul>${items.map(i => `<li>${esc(i)}</li>`).join("")}</ul>` : ""}</div>`;
      },
      approve: async () => {
        if (!(await askConfirm({ title: "Approve this breakdown?", text: "It’s locked, and its panels open on Panels. You can unlock it later.", yes: "Approve it", no: "Not yet" }))) return;
        if (!(await saveScene(b))) return;
        await api(`/api/specs/${b.id}/approve`, { method: "POST" });
        uiSet("boardSpec", b.id);
        updateBand();
        say("Breakdown approved");
      },
      unlock: () => unlockSheet(b),
      "answer-qs": async () => {
        // A question is a decision: its answer goes with every panel.
        const { all, said } = answersOf(b);
        await askForm({ title: "What the script doesn’t say", url: "what-the-script-doesnt-say", leave: "Close without saving?",
          lead: "Your answers are used in every panel of this scene. Leave one empty to decide later.",
          fields: all.map((x, n) => ({ name: `q${n}`, label: x, value: said[x] || "", textarea: true, rows: 2 })),
          save: async v => {
            const mine = all.map((x, n) => [x, v[`q${n}`]]).filter(([x, a]) => a !== String(said[x] || "").trim());
            // Only the ones changed here, so an answer given elsewhere stays.
            const done = await saveScene(b, spec => {
              const now = { ...(spec.question_answers || {}) };
              for (const [x, a] of mine) if (a) now[x] = a; else delete now[x];
              return { question_answers: now };
            });
            if (!done) throw new Error("Nothing was saved yet.");
          } });
      },
    };
    let busy = false;
    box.onclick = async e => {
      const name = e.target.closest("button")?.dataset.f, act = acts[name];
      const tick = e.target.closest("[data-confirm], [data-unconfirm]");
      const to = e.target.closest("[data-to-panel]");
      if (to) { close(); openPanelDetails(b, to.dataset.toPanel); return; }
      if (tick) {
        tickStep(b, tick.dataset.confirm || tick.dataset.unconfirm, !!tick.dataset.confirm);
        draw(); drawSheet(b);
        return;
      }
      if (!act || busy) return;
      busy = true;
      try {
        const report = await act();
        await rereadSheet(b);
        if (!box.isConnected) return;
        if (approve && b.locked) { close(); return; }
        draw();
        if (typeof report === "string") $("[data-f=report]", box).innerHTML = report;
      } catch (err) {
        oops(err, "Your change wasn’t saved", err.offline ? [] : [{ t: "Try again", go: () => box.isConnected && $(`[data-f="${name}"]`, box)?.click() }]);
        if (err.offline && name === "save") whenBack(`scene-${b.id}`, async () => { if (Object.keys(editsOf(b)).length) await saveScene(b); });
      } finally { busy = false; }
    };
    draw();
    allPlaces.read().then(() => {
      const menu = $("select[data-f=location]", box);
      if (menu) menu.innerHTML = placeOptions();
    });
    if (approve) requestAnimationFrame(() => {
      const all = $(".pop-scroll", box);
      if (all) all.scrollTop = all.scrollHeight;
      $("[data-f=approve]", box)?.focus({ preventScroll: true });
    });
  } });
}

// The one picture that stands for a cast member: the key image.
const keyPicture = (b, s) => (s.ref_ids || []).find(id => b.refs.some(r => r.id === id && r.key))
  || (s.ref_ids || []).find(id => b.refs.some(r => r.id === id && r.status === "APPROVED")) || "";

/* The reference that a required object will bring to the render. */
function referenceFor(b, obj) {
  const o = String(obj).toLowerCase(), withRefs = b.subjects.filter(s => keyPicture(b, s));
  let who = withRefs.find(s => wordIn(s.name.toLowerCase(), o) || s.name.toLowerCase().includes(o));
  if (!who) {
    // "McGuire" belongs to two characters. Two matches is no match: the
    // wrong face on a panel is worse than no marker.
    const named = b.subjects.filter(s => nameWords(s.name).some(w => wordIn(w, o)));
    if (named.length === 1 && keyPicture(b, named[0])) who = named[0];
  }
  if (who) return { name: who.name, id: keyPicture(b, who) };
  const ref = b.refs.filter(r => r.status === "APPROVED").find(r => {
    const tail = String(r.role).split("—")[1]?.trim().toLowerCase();
    return tail && (o.includes(tail) || tail.includes(o));
  });
  return ref ? { name: String(ref.role).split("—")[1].trim(), id: ref.id } : null;
}

// Everything that can be named as an object: the cast and subjects, and every
// approved reference that has a name.
function objectsOf(b) {
  const all = new Map(), kind = k => String(k || "").split("_")[0].toUpperCase();
  for (const s of b.subjects)
    all.set(s.name.toUpperCase(), { name: s.name, kind: kind(s.kind), ref: keyPicture(b, s) });
  for (const r of b.refs) {
    const [head, name] = String(r.role).split("—").map(x => x.trim());
    if (r.status !== "APPROVED" || !name) continue;
    const old = all.get(name.toUpperCase());
    if (old) old.ref ||= r.id;
    else all.set(name.toUpperCase(), { name, ref: r.id,
      kind: ["SCENE_REFERENCE", "LOCATION_GEOMETRY"].includes(head) ? "LOCATION" : kind(head) });
  }
  return [...all.values()];
}

/* What "Add an object" offers. Nothing typed: what this scene names. Typing
   searches everything, and anything typed can be added as it is. */
function suggestObjects(b, typed, has) {
  const all = objectsOf(b), q = typed.trim().toLowerCase();
  const inScene = new Set(b.library.map(x => x.name.toUpperCase()));
  const hits = q ? all.filter(x => `${x.name} ${x.kind}`.toLowerCase().includes(q))
                 : all.filter(x => inScene.has(x.name.toUpperCase()));
  const loose = namesIn(fieldNow(b, "scene"))
    .filter(t => t.toLowerCase().includes(q) && !all.some(x => x.name.toUpperCase() === t.toUpperCase()))
    .map(name => ({ name, kind: "", ref: "" }));
  const rows = [...hits, ...loose].filter(x => !has(x.name)).slice(0, 40);
  const exact = rows.some(x => x.name.toLowerCase() === q) || has(typed.trim());
  return (q && !exact ? [{ name: typed.trim(), kind: "", ref: "", typed: true }] : []).concat(rows);
}

// Names in the scene paragraph: runs of two or more capitalised words.
function namesIn(text) {
  const skip = new Set(["The", "A", "An", "It", "In", "On", "At", "And", "But", "Then",
    "This", "That", "Its", "His", "Her", "Their", "Int", "Ext"]);
  const out = new Set();
  for (const m of String(text || "").matchAll(/[A-Z][a-z]+(?:\s+[A-Z][a-z]+)+/g)) {
    const words = m[0].split(/\s+/);
    while (words.length && skip.has(words[0])) words.shift();
    if (words.length >= 2) out.add(words.join(" "));
  }
  return [...out];
}

/* ----------------------------------------------- the places it is set in */

/* Production Design owns a location. A breakdown says which one it uses, and
   what is different about it here. Both are kept beside the sheet, so a locked
   breakdown can change them too (rule 36). */

// Every location of the production, for the menus. Read when one opens.
const allPlaces = { list: null, of: "", async read() {
  const of = tabProduction;
  if (this.of !== of) this.list = null;
  try {
    const got = (await api("/api/locations")).locations;
    if (tabProduction === of) Object.assign(this, { of, list: got.sort((a, c) => a.name.localeCompare(c.name)) });
  } catch (err) { oops(err, "The locations didn’t load"); }
  return this.list || [];
} };
let placeCameFrom = null;       // where the page stood when a location was opened from it
const placeWords = {};          // "production/spec/location" -> a change typed and not saved
const placePicture = l => l?.pictures?.length || l?.picture
  ? `/api/references/${encodeURIComponent(l.picture || l.pictures[0].id || l.pictures[0])}/image?size=md` : "";
const manyScenes = n => `${n} ${n === 1 ? "scene" : "scenes"}`;

function placesHtml(b) {
  const all = b.places.locations;
  if (!all.length) return "";
  const act = (f, text, label = "") => `<button type="button" class="lo-t" data-f="${f}"${label ? ` aria-label="${esc(label)}"` : ""}>${text}</button>`;
  return `<section class="lo" aria-label="Locations"><div class="lo-h"><span class="lo-k">${all.length === 1 ? "LOCATION" : "LOCATIONS"}</span><span class="lo-dim">${
    all.length > 1 ? all.length : ""}</span><span class="lo-sp"></span>${all.length > 4
      ? `<button type="button" class="lo-t" data-f="places-all" aria-expanded="${!!b.allShown}">${b.allShown ? "Show fewer" : `Show all ${all.length}`}</button>` : ""}</div>
    <div class="lo-g">${(b.allShown || all.length < 5 ? all : all.slice(0, 3)).map(l => {
      const pic = placePicture(l), n = l.scenes ? `${manyScenes(l.scenes)} here`
        : l.panels ? `${l.panels} ${l.panels === 1 ? "panel" : "panels"} here` : "Set here";
      return `<div class="lo-c" data-lid="${esc(l.id)}">${pic ? `<div class="lo-pic"><img src="${pic}" alt="" loading="lazy"></div>` : `<div class="lo-pic none">No picture yet</div>`}
        <div class="lo-b"><b>${esc(l.name)}</b><span class="lo-s">${n}${l.set_up ? "" : ", not set up yet"}</span>${
          l.only ? `<p class="lo-only">${esc(l.only)}</p>` : ""}${
          l.changed ? `<p class="lo-new"><span>Location changed</span><button type="button" class="lo-btn" data-f="place-accept">Use the changes</button></p>` : ""}
          <div class="lo-a">${act("place-open", l.set_up ? "Open location" : "Set up this location", `${l.set_up ? "Open" : "Set up"} ${l.name}`)}${
            l.set_up || l.only ? act("place-change", l.only ? "Edit this change" : "Change it here only") : ""}${
            l.from ? act("place-swap", "Use another", `Use another location instead of ${l.name}`) : ""}</div></div></div>`;
    }).join("")}</div></section>`;
}

// Tell the server, and show what it now says.
async function placeHere(b, lid, change, said) {
  b.places = await api(`/api/specs/${b.id}/locations`, { method: "PUT", json: { location: lid, ...change } });
  for (const l of b.places.locations) {
    MODAL_OPENERS[`change-${l.id}`] = () => changePlaceHere(b, l.id);
    MODAL_OPENERS[`replace-${l.id}`] = () => useAnotherPlace(b, l.id);
  }
  // The scene image is made from the place too.
  b.image = await api(`/api/specs/${b.id}/scene-image`).catch(() => b.image);
  drawSheet(b);
  say(said);
}

function leaveForPlace(b, lid) {
  const y = scrollY;
  return openLocation(lid, { label: b.spec.subject || b.id, go: () => {
    placeCameFrom = { id: b.id, y };
    uiSet("openSpec", b.id);
    return showView("specs");
  } });
}

const placeActs = {
  "place-open": (b, l) => leaveForPlace(b, l.id),
  "place-change": (b, l) => changePlaceHere(b, l.id),
  "place-swap": (b, l) => useAnotherPlace(b, l.id),
  "place-accept": (b, l) => placeHere(b, l.id, { accept: true },
    "New takes use the changes. Approved panels stay as they are").catch(err => oops(err, "The changes weren’t used")),
};

// A window in the strip's own style. Drawing it again keeps its one address.
const loWindow = (b, url, label, lid, mount) => popUp({ url, label, bare: "low",
  home: `#spec-editor [data-lid="${lid}"] button`, mount: (box, close) => {
    box.innerHTML = `<div class="lo"></div>`;
    mount($(".lo", box), close);
  } });
const loTop = (title, close = true) => `<div class="lo-wt"><h2>${esc(title)}</h2><span class="lo-sp"></span>${close ? `<button type="button" class="lo-btn" data-x="close">Close</button>` : ""}</div>`;

function changePlaceHere(b, lid) {
  const l = b.places.locations.find(x => x.id === lid);
  if (!l) return;
  const key = `${b.key}/${lid}`;
  return loWindow(b, `change-${lid}`, `${l.name} in this breakdown`, lid, (box, close) => {
    let text = placeWords[key] ?? l.only, busy = false;
    const bad = `<p class="lo-bad" role="alert" data-x="bad" hidden></p>`;
    const send = async (change, said) => {
      if (busy) return;
      busy = true;
      try { await placeHere(b, lid, change, said); delete placeWords[key]; close(); }
      catch (err) { const el = $("[data-x=bad]", box); el.textContent = err.message; el.hidden = false; }
      finally { busy = false; }
    };
    const write = () => {
      const pic = placePicture(l);
      box.innerHTML = `<div class="lo-win">${loTop(`${l.name} in this breakdown`)}<div class="lo-wb lo-two"><div>${
        pic ? `<div class="lo-big"><img src="${pic}" alt=""></div>` : ""}<h3>From Production Design</h3><p class="lo-from">${esc(l.description || (l.set_up ? "" : "Not set up yet"))}</p>${
        l.include.length ? `<ul>${l.include.map(t => `<li>${esc(t)}</li>`).join("")}</ul>` : ""}<button type="button" class="lo-t" data-x="open">Edit the location</button></div>
        <div><h3>Only in this breakdown</h3><textarea rows="8" aria-label="Only in this breakdown" placeholder="After the fire: roof gone, walls charred">${esc(text)}</textarea>${bad}</div></div>
        <div class="lo-wf">${l.only ? `<button type="button" class="lo-t" data-x="clear">Remove this change</button>` : ""}<span class="lo-sp"></span>
          <button type="button" class="lo-btn" data-x="push">Save to location</button><button type="button" class="lo-btn main" data-x="save">Save to this breakdown</button></div></div>`;
      const ta = $("textarea", box), sync = () => {
        text = ta.value;
        if (text.trim() === l.only) delete placeWords[key]; else placeWords[key] = text;
        $("[data-x=push]", box).disabled = !text.trim();
        $("[data-x=save]", box).disabled = !text.trim() || text.trim() === l.only;
      };
      ta.oninput = sync; sync();
      const on = (x, fn) => { const el = $(`[data-x=${x}]`, box); if (el) el.onclick = fn; };
      on("close", close);
      on("open", async () => { close(); await windowsClosed(); leaveForPlace(b, lid); });
      on("clear", () => send({ only: "" }, "Back to the location as designed"));
      on("save", () => send({ only: text.trim() }, "Saved. Only this breakdown changes"));
      on("push", sure);
      setTimeout(() => ta.focus({ preventScroll: true }), 0);
    };
    const sure = () => {
      box.innerHTML = `<div class="lo-win">${loTop(`Change ${l.name} everywhere?`, false)}<div class="lo-wb">
        <p>This breakdown uses it now. Any other breakdown set here can choose to. Approved panels stay as they are.</p><p class="lo-only lo-long">${esc(text.trim())}</p>${bad}</div>
        <div class="lo-wf"><span class="lo-sp"></span><button type="button" class="lo-btn" data-x="back">Back</button><button type="button" class="lo-btn main" data-x="yes">Save to location</button></div></div>`;
      $("[data-x=back]", box).onclick = write;
      $("[data-x=yes]", box).onclick = () => send({ to_location: text.trim() }, `Saved to ${l.name}`);
      $("[data-x=yes]", box).focus({ preventScroll: true });
    };
    write();
  });
}

function useAnotherPlace(b, lid) {
  const l = b.places.locations.find(x => x.id === lid);
  if (!l) return;
  return loWindow(b, `replace-${lid}`, "Use another location", lid, (box, close) => {
    box.innerHTML = `<div class="lo-win sm">${loTop("Use another location")}<div class="lo-find"><input class="lo-in" type="search" placeholder="Find a location" aria-label="Find a location"></div>
      <div class="lo-wb"><p class="lo-dim" role="status">Loading</p></div></div>`;
    const field = $("input", box), list = $(".lo-wb", box);
    let all = null;
    const draw = () => {
      if (!all) return;
      const q = field.value.trim().toLowerCase();
      const hits = all.filter(x => x.id !== lid && (!q || [x.name, ...x.headings.map(h => h.name)].some(n => n.toLowerCase().includes(q))))
        .sort((x, y) => y.set_up - x.set_up || !!y.picture - !!x.picture || x.name.localeCompare(y.name));
      list.innerHTML = hits.map(x => { const pic = placePicture(x.picture ? x : null);
        return `<button type="button" class="lo-o" data-to="${esc(x.id)}">${pic ? `<span class="lo-pic"><img src="${pic}" alt="" loading="lazy"></span>` : `<span class="lo-pic none"></span>`}
          <span><b>${esc(x.name)}</b><span class="lo-s">${manyScenes(x.scenes)} in the film</span></span><span class="lo-dim">${x.set_up ? "" : "Not set up"}</span></button>`; }).join("")
        || `<p class="lo-dim">No location by that name.</p>`;
    };
    field.oninput = draw;
    $("[data-x=close]", box).onclick = close;
    list.onclick = async e => {
      const to = e.target.closest("[data-to]")?.dataset.to;
      if (!to || list.dataset.busy) return;
      list.dataset.busy = 1;
      try { await placeHere(b, lid, { swap: to }, `This breakdown now uses ${all.find(x => x.id === to).name}`); close(); }
      catch (err) { oops(err, "The location wasn’t changed"); }
      finally { delete list.dataset.busy; }
    };
    allPlaces.read().then(got => { all = got; if (box.isConnected) draw(); });
    setTimeout(() => field.focus({ preventScroll: true }), 0);
  });
}

/* ------------------------------------------------------- panel details */

// What is stored, and what it is called on screen.
const SOURCE_WORDS = {
  SCRIPT_EXPLICIT: "From the script", SCRIPT_NECESSARY_INFERENCE: "Implied by the script",
  VISUAL_CANON_LOCKED: "Locked design", USER_DIRECTED: "Added by you",
  STRONG_INFERENCE: "Strong inference", WEAK_INFERENCE: "Weak inference",
  PROPOSED_NOT_CANON: "Proposed", UNSUPPORTED: "Unsupported" };
const STATUS_WORDS = { PASS: "Include", HOLD: "On hold", REMOVE: "Remove" };
const TAKE_WORDS = { APPROVED: "Approved", CANDIDATE: "To review", REJECTED: "Rejected" };
const PANEL_AXES = ["camera_angle", "camera_orientation", "camera_lens", "camera_tilt", "scale"];
const PLUS = `<svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M8 1v14M1 8h14"></path></svg>`;
const CROSS = `<svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M1 1l10 10M11 1L1 11"></path></svg>`;
const ZOOM = `<svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M11 2h5v5M7 16H2v-5M16 2l-6 6M2 16l6-6"></path></svg>`;
const lowered = x => String(x || "").trim().toLowerCase();
const sentence = x => { const s = String(x || ""); return s && s[0].toUpperCase() + s.slice(1); };
// Counted within the panel, oldest first: the same number Panels shows.
const takeName = (b, take) => `Take ${[...b.takes, ...b.damaged].filter(c =>
  c.panel_id === take.panel_id && c.candidate_id <= take.candidate_id).length}`;

// Two records that say the same thing, whatever order their fields are in and
// whether an empty one is written down.
const saysSame = x => JSON.stringify(x, (k, v) => v && typeof v === "object" && !Array.isArray(v)
  ? Object.fromEntries(Object.entries(v).filter(([, y]) => y !== undefined && y !== "")
      .sort(([m], [n]) => (m < n ? -1 : 1))) : v);

/* A citation reads "EXT. PIER – DAY: “The gulls lift.”" Only the script's own
   words are set as script; anything else is a note. */
function citationOf(row) {
  const src = String(row.source || "").trim();
  if (String(row.evidence_class).startsWith("SCRIPT_")) {
    const m = src.match(/^([^:“"]+):\s*([“"][\s\S]*)$/);
    if (m) return { where: m[1].trim(), quote: m[2], note: "" };
    if (/^[“"]/.test(src)) return { where: "", quote: src, note: "" };
    if (src && src === String(row.quote || "").trim()) return { where: "", quote: `“${src}”`, note: "" };
  }
  return { where: "", quote: "", note: /^user direction\.?$/i.test(src) ? "" : src };
}

/* One line for each object with everything that is cited for it, then the
   evidence that matches no object. Nothing cited is left out. */
function includedRows(objects, rows) {
  const names = new Set(objects.map(lowered));
  const at = rows.map((x, i) => ({ ...x, i }));
  return [...objects.map((name, n) => ({ key: `o${n}`, name, n,
      rows: at.filter(x => lowered(x.row.object) === lowered(name)) })),
    ...at.filter(x => !names.has(lowered(x.row.object))).map(x => ({ key: `r${x.i}`,
      name: x.row.object || "Unnamed", n: -1, rows: [x] }))];
}

const axisWord = (key, v) => {
  if (!v) return "Any";
  const axis = CAMERA_AXES.find(a => a.key === key);
  return axis.opts.find(([o]) => o === v)?.[1].split(" — ")[0] || String(v).replace(/_/g, " ").toLowerCase();
};

/* Say what should be different, and pick from what the scene and those words
   suggest. Nothing changes until Use. `apply` gets { brief, finds }. */
function panelNotes({ b, pid, has, brief, apply }) {
  let notes = "", phase = "ask", found = [], wording = "", stop = null, tick = 0, t0 = 0, bad = "", box, shut;
  const off = new Set();
  const mayClose = how => {
    if (phase === "wait" || phase === "ask" && !notes.trim()) { stop?.abort(); return true; }
    if (how !== "outside") askConfirm({ title: "Close without changing it?", text: "Your notes aren’t kept.", yes: "Close it", no: "Keep editing" }).then(x => x && shut());
    return false;
  };
  const body = () => {
    if (phase === "wait") return `<div class="pz-wb"><div class="po-wk" role="status"><span class="pz-ring"></span><div><b>Reading the scene with your notes</b><p aria-live="off"><span data-x="clock">0:00</span>. No pictures are made.</p></div>${poB("Stop", { at: "data-x=stop data-first" })}</div></div>`;
    if (phase === "pick") return `<div class="pz-wb"><p class="dm0 fst">Nothing changes until you press Use.</p>${
      wording ? `<label class="po-f"><input type="checkbox" data-n="d" data-first${off.has("d") ? "" : " checked"}><span><small>New description</small><b>${esc(wording)}</b>${brief ? `<s>${esc(brief)}</s>` : ""}</span></label>` : ""}${
      found.map((f, i) => `<label class="po-f"><input type="checkbox" data-n="${i}"${i || wording ? "" : " data-first"}${off.has(String(i)) ? "" : " checked"}><span><small>${f.from === "screenplay" ? "From the script" : "From your notes"}</small><b>${esc(sentence(f.object))}</b>${
        f.detail && lowered(f.detail) !== lowered(f.object) ? `<span>${esc(f.detail)}</span>` : ""}${f.quote ? `<q>“${esc(f.quote)}”</q>` : ""}</span></label>`).join("")}</div>
      <div class="pz-wf"><button type="button" class="pz-t" data-x="back">Change my notes</button><p class="dm0" data-x="why"></p><span class="pz-sp"></span>${poB("Use changes", { cls: "main", at: "data-x=use" })}</div>`;
    return `<div class="pz-wb"><label>What should be different?<textarea class="pz-ta" data-first rows="4" placeholder="He keeps one hand on the wheel, and the flick is fast">${esc(notes)}</textarea></label>${
      phase === "none" ? `<div class="po-no" role="status"><b>Nothing to change</b><p>The panel already says this. Add more detail, or change the panel by hand.</p></div>` : ""}</div>
      <div class="pz-wf"><p class="dm0${bad ? " red" : ""}" data-x="why"${bad ? ` role="alert"` : ""}></p><span class="pz-sp"></span>${poB("Find changes", { cls: "main", type: "submit" })}</div>`;
  };
  const foot = () => {
    const why = $("[data-x=why]", box), n = found.length + (wording ? 1 : 0) - off.size;
    if (phase === "pick") { const u = $("[data-x=use]", box); u.disabled = !n; u.textContent = n ? `Use ${n} ${n === 1 ? "change" : "changes"}` : "Use changes"; why.textContent = n ? "" : "Pick at least one."; }
    else if (why) { $("[type=submit]", box).disabled = !notes.trim(); why.textContent = bad || (notes.trim() ? "" : "Write what to change first."); }
  };
  const draw = () => { $("[data-x=fill]", box).innerHTML = body(); foot(); $("[data-first]", box)?.focus({ preventScroll: true }); };
  const find = async () => {
    phase = "wait"; bad = ""; stop = new AbortController(); t0 = Date.now(); draw();
    tick = setInterval(() => { const c = $("[data-x=clock]", box); if (c) c.textContent = poClock(Date.now() - t0); }, 1000);
    try {
      const r = await api(`/api/specs/${b.id}/panels/${pid}/scan`, { method: "POST", json: { ask: notes.trim() }, signal: stop.signal });
      // What the panel has already isn't a change. Neither is the same thing twice.
      const on = new Set(has().map(lowered));
      found = r.finds.filter(f => f.object && !on.has(lowered(f.object)) && on.add(lowered(f.object)));
      wording = r.brief && lowered(r.brief) !== lowered(brief) ? r.brief.trim() : "";
      off.clear();
      phase = found.length || wording ? "pick" : "none";
    } catch (err) {
      phase = "ask";
      if (err.name !== "AbortError") bad = err.offline ? "The app isn’t answering. Your notes are still here." : err.message;
    } finally { clearInterval(tick); stop = null; }
    if (box.isConnected) draw();
  };
  return popUp({ url: "change-this-panel-with-notes", label: "Change this panel with notes", bare: "pzw", mayClose, mount: (host, close) => {
    box = host; shut = close;
    box.innerHTML = `<form class="pz pz-win" novalidate><div class="pz-wt"><h2>Change this panel with notes</h2><span class="pz-sp"></span>${poB("Cancel", { at: "data-shut" })}</div><div class="po-fill" data-x="fill"></div></form>`;
    $("[data-shut]", box).onclick = () => { if (mayClose("button")) close(); };
    const form = $("form", box);
    form.onsubmit = e => { e.preventDefault(); if (phase !== "wait" && phase !== "pick" && notes.trim()) find(); };
    form.oninput = e => {
      if (e.target.dataset.n) { if (e.target.checked) off.delete(e.target.dataset.n); else off.add(e.target.dataset.n); }
      else { notes = e.target.value; bad = ""; }
      foot();
    };
    form.addEventListener("click", e => {
      const x = e.target.closest("button")?.dataset.x;
      if (x === "stop") stop?.abort();
      if (x === "back") { phase = "ask"; draw(); }
      if (x === "use") { close(); apply({ brief: wording && !off.has("d") ? wording : "", finds: found.filter((f, i) => !off.has(String(i))) }); }
    });
    draw();
  } });
}

function openPanelDetails(b, panelId) {
  const isNew = !panelId;
  let pid = panelId || nextPanelId(b);
  if (!isNew && !panelsOf(b).some(p => p.id === pid)) return;
  if (!isNew) markPanel(b.id, pid);
  let fixed, held, ro, canCite, take, d, p, cam, first, box, quit;
  let bad, base, rowsAt, stale, open, turn = 0, busy = false, withdrawing, bandSays;
  let hand, auto, custom;             // the camera each side of the switch had

  // The parts of a panel, as they are named when something has to be said
  // about them. Compared in the form they are saved in.
  const PARTS = [["title", ["title"]], ["description", ["purpose"]], ["objects", ["required_objects"]], ["things to leave out", ["forbidden_objects"]],
    ["camera", ["cinematography", "camera_recipe", "camera_override", ...PANEL_AXES]], ["time of day", ["time_of_day"]], ["location", ["location_id"]],
    ["design languages", ["design_languages", "environment"]], ["size on the board", []]];
  const part = x => Object.fromEntries(PARTS.map(([name, keys]) => [name, !x ? "" : saysSame({ ...Object.fromEntries(keys.map(k => [k, x.panel[k] || ""])),
    ...(name === "objects" ? { rows: x.rows.map(r => r.row) } : {}), ...(name === "size on the board" ? { share: String(x.share) } : {}) })]));
  const partWords = (name, x) => !x ? "This panel was deleted" : name === "objects" ? x.panel.required_objects.map(sentence).join("\n")
    : name === "things to leave out" ? x.panel.forbidden_objects.map(sentence).join("\n") : name === "size on the board" ? `${x.share || 0}%`
    : name === "location" ? (allPlaces.list || []).find(l => l.id === x.panel.location_id)?.name || "Same as scene"
    : name === "camera" ? [x.panel.cinematography, x.panel.camera_recipe, ...PANEL_AXES.map(k => x.panel[k] && axisWord(k, x.panel[k]))].filter(Boolean).map(v => sentence(String(v).replace(/_/g, " ").toLowerCase())).join("\n")
    : PARTS.find(([n]) => n === name)[1].flatMap(k => x.panel[k] || []).join("\n");
  const inSheet = () => {
    const saved = panelsOf(b).find(x => x.id === pid);
    if (!saved) return null;
    const panel = { required_objects: [], forbidden_objects: [], ...copyOf(saved) };
    return { panel, share: shareOf(b, pid), rows: rowsFor(b.spec, pid).map((row, from) => ({ row: copyOf(row), from })) };
  };
  /* Saved somewhere else since this window opened. What only one of the two
     changed is kept from that one; the rest is asked. False: not decided. */
  const joinNewer = async () => {
    const old = d.rows.map(x => x.from >= 0 ? rowsAt[x.from] : null);
    await rereadSheet(b);
    // Until this is settled, no save may go over the newer one.
    stale = true;
    const newer = inSheet();
    if (isNew) {
      if (newer) { pid = nextPanelId(b); p.id = pid; }
      stale = false;
      return true;
    }
    const mine = part(d), theirs = part(newer), both = [];
    const take = name => {
      if (!newer) return;
      for (const k of PARTS.find(([n]) => n === name)[1]) if (newer.panel[k] === undefined) delete p[k]; else p[k] = newer.panel[k];
      if (name === "objects") d.rows = newer.rows;
      if (name === "size on the board") d.share = newer.share;
    };
    for (const [name] of PARTS) {
      if (mine[name] === theirs[name] || newer && theirs[name] === base[name]) continue;
      if (newer && mine[name] === base[name]) take(name); else if (mine[name] !== base[name]) both.push(name);
    }
    if (both.length) {
      const keep = await askWhich(both.map(name => ({ name, mine: partWords(name, d), theirs: partWords(name, newer) })));
      if (!keep) return false;
      both.filter(n => keep[n] === "theirs").forEach(take);
      if (!newer && both.every(n => keep[n] === "theirs")) { quit(); return false; }
    }
    // The evidence kept here finds its row again in the newer sheet.
    const now = rowsFor(b.spec, pid);
    d.rows.forEach((x, i) => { if (old[i] && x.from >= 0 && d.rows !== newer?.rows) x.from = now.findIndex(r => sameThing(r, old[i])); });
    base = theirs; rowsAt = now.map(copyOf); stale = false;
    return true;
  };

  const load = () => {
    const saved = panelsOf(b).find(x => x.id === pid);
    fixed = isFrozen(b, pid); held = b.carried.has(pid); ro = fixed || held;
    // Rows of a locked sheet are its record; only a new object adds one.
    canCite = !ro && !b.locked;
    // The picture on screen stays when its approval is withdrawn.
    take = b.takes.find(c => c.candidate_id === take?.candidate_id) || takeOf(b, pid);
    d = {
      panel: saved ? copyOf(saved) : { id: pid, title: "", purpose: "", required_objects: [],
        forbidden_objects: [], evidence: ["USER_DIRECTED"],
        composition_role: panelsOf(b).length ? "support" : "hero" },
      share: shareOf(b, pid),
      rows: rowsFor(b.spec, pid).map((row, from) => ({ row: copyOf(row), from })),
    };
    rowsAt = d.rows.map(x => copyOf(x.row));
    p = d.panel;
    p.required_objects ||= [];
    p.forbidden_objects ||= [];
    if (!p.design_languages?.length) delete p.design_languages;
    if (!p.environment) delete p.environment;
    cam = b.cameras[pid] || {};
    bad = ""; stale = false; base = part(saved ? d : null); open = ""; hand = auto = null; custom = false; withdrawing = false; bandSays = "";
  };
  load();
  const at = f => $(`[data-f=${f}]`, box);
  const owns = () => !!(p.design_languages || p.environment !== undefined);
  const own = () => !!cam.override;

  const read = () => {
    if (ro) return;
    p.title = at("title").value.trim();
    p.purpose = at("purpose").value.trim();
    if (at("share")) d.share = at("share").value;
  };
  const now = () => { read(); return saysSame({ ...d, share: String(d.share) }); };
  const dirty = () => !ro && (now() !== first || !!at("exclude").value.trim());
  const mark = () => {
    const changed = dirty(), set = (btn, on) => {
      btn?.classList.toggle("pn-off", !on);
      btn?.setAttribute("aria-disabled", String(!on));
    };
    set($("[data-f=save]", box), changed);
    const road = $("[data-f=road]", box);
    set(road, changed || !isNew);
    if (road) $("span", road).textContent = changed || isNew ? "Save and render" : roadWord(b, pid);
  };

  /* ---- the bottom bar: Delete, Save and the way to Render ---- */
  const drawFoot = () => {
    at("foot").innerHTML = `${isNew || ro ? "" : `<button type="button" class="pn-txt pn-red" data-f="delete">Delete panel</button>`}
        ${bad ? `<span class="pn-ask" role="alert">${esc(bad)}</span>` : ""}
        <span class="pn-sp"></span>${ro ? "" : `<button type="button" class="pn-btn" data-f="save">Save</button>`}${b.locked
          ? `<button type="button" class="pn-btn pn-main pn-road" data-f="road"><span></span>${ROAD_ARROW("right")}</button>`
          : `<span class="pn-gate">Approve the breakdown to render this panel</span>
             <button type="button" class="pn-btn pn-main" data-f="approve">Approve breakdown</button>`}`;
    mark();
  };
  let asked = false;
  const unsaved = async then => {
    if (asked) return;
    asked = true;
    read();
    const now = part(d), names = PARTS.map(([n]) => n).filter(n => now[n] !== base[n] || n === "things to leave out" && at("exclude").value.trim());
    const x = await askConfirm({ title: "Save your changes?", text: names.length ? `You changed ${andList(names.map(n => `the ${n}`))}.` : "", yes: "Save", no: "Keep editing", extra: "Don’t save" });
    asked = false;
    if (x === "extra") { quit(); then?.(); } else if (x) save(then);
  };
  const leave = then => { if (dirty()) { unsaved(then); return; } quit(); then?.(); };

  const save = async (then, tries = 0) => {
    addExclusions();
    read();
    if (busy) return;
    busy = true;
    if (p.design_languages && !p.design_languages.length) delete p.design_languages;
    if (!p.environment) delete p.environment;
    try {
      if (stale && !(await joinNewer())) { if (box.isConnected) draw(true); return; }
      await putSheet(b, () => withPanel(b, d));
      markPanel(b.id, pid);
      await rereadSheet(b);
      quit();
      then?.();
    } catch (err) {
      busy = false;
      if (err.status === 409 && tries < 3) {
        stale = true;
        return save(then, tries + 1);
      }
      bad = err.offline ? "The app isn’t answering. What you typed is still here." : err.message;
      drawFoot();
      $("[data-f=save]", box)?.focus();
      if (err.offline) { oops(err); whenBack(`panel-${b.id}-${pid}`, () => box.isConnected && dirty() && save(then)); }
    } finally { busy = false; }
  };

  /* ---- the notice: why this panel cannot be changed ---- */
  const approved = () => b.takes.filter(c => c.status === "APPROVED"
    && String(c.panel_id).toUpperCase() === String(pid).toUpperCase());
  const drawBand = () => {
    const n = approved().length;
    const says = bandSays || (!fixed ? "This panel is not part of the current revision."
      : !withdrawing ? "This panel is locked because its take is approved."
      : n > 1 ? `Withdraw the approval of ${n} takes? They go back to review, and you can edit this panel.`
      : `Withdraw the approval of ${takeName(b, take)}? It goes back to review, and you can edit this panel.`);
    at("band").innerHTML = !ro ? "" : `<div class="pn-band"><p role="status">${esc(says)}</p>${
      !fixed ? `<button type="button" class="pn-btn" data-f="revise">Add to revision</button>`
      : `${withdrawing ? `<button type="button" class="pn-btn" data-f="stay">Keep it approved</button>` : ""}
        <button type="button" class="pn-btn" data-f="withdraw">${withdrawing ? "Withdraw it" : "Withdraw approval"}</button>`}</div>`;
  };
  // Read again and drawn again, in the same window.
  const refresh = async (says = "") => {
    await rereadSheet(b);
    load();
    bandSays = says;
    draw();
    box.focus();
  };
  const withdraw = async () => {
    if (!withdrawing) { withdrawing = true; bandSays = ""; drawBand(); at("withdraw").focus(); return; }
    if (busy) return;
    busy = true;
    let refused = "";
    try {
      for (const c of approved())
        await api(`/api/specs/${b.id}/candidates/${encodeURIComponent(c.candidate_id)}/unapprove`, { method: "POST" });
    } catch (err) { refused = err.message; }
    try { await refresh(refused); updateBand(); }
    catch (err) { withdrawing = false; bandSays = refused || err.message; drawBand(); }
    finally { busy = false; }
  };
  const revise = async () => {
    if (!(await askConfirm({ title: `Change ${pid} in this revision?`, text: "You can edit it from now on, and the board will need a new take for it. This can’t be undone.", yes: "Change it", no: "Leave it as it is" }))) return;
    try {
      await api(`/api/specs/${b.id}/revision-scope`, { method: "POST", json: { panel_id: pid } });
      await refresh();
    } catch (err) { bandSays = err.message; drawBand(); }
  };

  /* ---- the camera: the server's answer, or the user's own five ---- */
  const kept = () => Object.fromEntries(PANEL_AXES.concat("camera_override").map(k => [k, p[k]]));
  const shown = () => ({ ...(cam.camera || {}), ...Object.fromEntries(
    PANEL_AXES.filter(k => own() && p[k]).map(k => [k, p[k]])) });
  const askCamera = async () => {
    if (ro || own()) return;
    const mine = ++turn;
    read();
    let got;
    try { got = await api("/api/panel-camera", { method: "POST", json: p }); }
    catch (err) { oops(err, "The camera didn’t load"); return; }
    if (mine !== turn || !box.isConnected || own()) return;
    cam = got;
    drawCamera();
  };
  const switchCamera = toHand => {
    if (toHand === own()) return;
    turn++;
    if (toHand) {
      const was = shown();
      auto = kept();
      Object.assign(p, hand || { ...Object.fromEntries(PANEL_AXES.map(k => [k, was[k] || ""])),
                                 camera_override: true });
      cam = { ...cam, override: true };
    } else {
      hand = kept();
      Object.assign(p, auto || { camera_override: false, camera_angle: "", camera_orientation: "",
                                 camera_lens: "", camera_tilt: "" });
      custom = false;
      cam = { ...cam, override: false };
      askCamera();
    }
    drawCamera();
  };
  const drawCamera = () => again(() => {
    const pick = (label, attrs, options, more = "") => `<label class="pn-f"><span>${label}</span>
      <select ${attrs}>${options}</select>${more}</label>`;
    const opt = (v, t, on) => `<option value="${esc(v)}"${on ? " selected" : ""}>${esc(t)}</option>`;
    const v = shown(), hands = own() && !ro;
    const lens = lensValue(v.camera_lens);
    const mm = custom || (!!lens && !CAMERA_LENSES.some(([o]) => o === lens));
    const axes = CAMERA_AXES.map(a => {
      const label = a.key === "scale" ? "Shot size" : a.label;
      const val = a.key === "camera_lens" ? lens : a.key === "scale" ? scaleValue(v.scale)
        : String(v[a.key] || "").toUpperCase();
      if (!hands) return `<div class="pn-f"><span>${label}</span><b>${esc(axisWord(a.key, val))}</b></div>`;
      const isLens = a.key === "camera_lens";
      return pick(label, `data-axis="${a.key}" data-k="ax-${a.key}" aria-label="${label}"`,
        (a.key === "camera_orientation" || (!val && !(isLens && mm)) ? opt("", "Any", !val) : "")
        + a.opts.map(([o, t]) => opt(o, t.split(" — ")[0], o === val)).join("")
        + (isLens ? opt("CUSTOM", "Custom…", mm) : ""),
        isLens && mm ? `<input type="number" class="pn-in" data-f="lens-mm" data-k="lens-mm" min="8" max="800" step="1"
          placeholder="mm" aria-label="Lens, millimeters" value="${custom && !p.camera_lens ? "" : esc(lens.replace(/MM$/, ""))}">` : "");
    }).join("");
    let lead = "";
    if (!ro && !own()) {
      const g = String(p.cinematography || ""), r = String(p.camera_recipe || "");
      const from = cinemaByKey(cam.production), auto1 = recipeByKey(cam.automatic);
      const ids = cinemaByKey(cam.cinematography)?.recipes || [];
      const rows = list => list.map(x => opt(x.key, x.name, x.key === r)).join("");
      const others = CAMERA_RECIPES.filter(x => !ids.includes(x.key));
      const note = framingNote(p, cam);
      lead = `<div class="pn-two">${pick("Cinematography", `data-f="grammar" data-k="grammar"`,
          opt("", from ? `${from.name} (production default)` : "None chosen", !g)
          + opt("NONE", "None", g.toUpperCase() === "NONE")
          + CINEMA_STYLES.map(x => opt(x.key, x.name, x.key === g)).join(""))}${
        pick("Framing", `data-f="framing" data-k="framing"`,
          opt("", auto1 ? `${auto1.name} (automatic)` : "None chosen", !r)
          + rows(ids.map(recipeByKey).filter(Boolean))
          + (ids.length ? `<optgroup label="Outside this cinematography">${rows(others)}</optgroup>` : rows(others)),
          note ? `<span class="pn-note">${note}</span>` : "")}</div>`;
    }
    let light = "";
    if (HAS_PANEL_LIGHT.includes(fieldNow(b, "board_type"))) {
      const t = p.time_of_day || "";
      const studies = [...new Set([...(b.bible?.atmospheres || []),
        ...(t && !TIMES_OF_DAY.includes(t) ? [t] : [])])];
      const word = x => (TIMES_OF_DAY.includes(x) ? sentence(x.toLowerCase()) : sentence(x));
      light = ro ? `<div class="pn-f"><span>Lighting</span><b class="pn-plain">${esc(t ? word(t) : "Same as scene")}</b></div>`
        : pick("Lighting", `data-f="light" data-k="light"`, opt("", "Same as scene", !t)
          + `<optgroup label="Time of day">${TIMES_OF_DAY.map(x => opt(x, word(x), x === t)).join("")}</optgroup>`
          + (studies.length ? `<optgroup label="Atmosphere studies">${studies.map(x => opt(x, word(x), x === t)).join("")}</optgroup>` : ""));
    }
    at("camera").innerHTML = `<div class="pn-head"><h2 class="pn-h">Camera</h2><span class="pn-sp"></span>${ro ? "" : `
        <div class="pn-seg" role="group" aria-label="Camera settings">
          <button type="button" data-hand="0" data-k="hand0" aria-pressed="${!own()}">Automatic</button>
          <button type="button" data-hand="1" data-k="hand1" aria-pressed="${own()}">Manual</button></div>`}</div>
      ${lead}<div class="pn-five${hands ? "" : " pn-read"}">${axes}</div>${light}`;
  });
  const setAxis = (key, value) => {
    const was = shown();
    for (const k of PANEL_AXES) p[k] = was[k] || "";
    p.camera_override = true;
    if (key === "camera_lens") {
      custom = value === "CUSTOM";
      if (custom) value = "";
    }
    p[key] = value;
    // What the server last said no longer applies to what was just set.
    cam = { ...cam, camera: { ...cam.camera, [key]: value } };
    if (key === "camera_lens") { drawCamera(); if (custom) at("lens-mm").focus(); }
  };

  /* ---- must be included: each object with what it rests on ---- */
  const has = o => p.required_objects.some(x => lowered(x) === lowered(o));
  const addRow = (o, quote = "") => d.rows.push({ from: -1, row: { object_id: "", panel_id: pid, object: o,
    evidence_class: quote ? "SCRIPT_EXPLICIT" : "USER_DIRECTED",
    source: quote || "User direction", ...(quote ? { quote } : {}), confidence: 1.0,
    status: "PASS", rationale: "" } });
  const addObject = (raw, quote = "") => {
    const o = String(raw || "").trim();
    if (!o || has(o)) return false;
    p.required_objects.push(o);
    if (!d.rows.some(x => lowered(x.row.object) === lowered(o))) addRow(o, quote);
    drawObjects();
    changed();
    askCamera();
    return true;
  };
  const mayEdit = x => canCite || (!ro && x.from < 0);

  const drawObjects = () => again(() => {
    const list = includedRows(p.required_objects, d.rows);
    at("n-must").textContent = p.required_objects.length || "";
    const pick = (f, i, label, words, v) => `<label class="pn-f"><span>${label}</span>
      <select data-row="${i}" data-c="${f}" data-k="${f}${i}" aria-label="${label}">${Object.entries(words).map(([x, t]) =>
        `<option value="${x}"${x === v ? " selected" : ""}>${t}</option>`).join("")}</select></label>`;
    const one = x => {
      const { row, i } = x, c = citationOf(row), cls = SOURCE_WORDS[row.evidence_class] || "";
      if (mayEdit(x)) return `${pick("evidence_class", i, "Source", SOURCE_WORDS, row.evidence_class)}
        <div class="pn-f pn-cites"><span>Evidence</span><textarea class="pn-area" rows="2" data-row="${i}" data-c="source" data-k="source${i}"
          aria-label="Evidence" placeholder="Script quote or reason">${esc(row.source || "")}</textarea></div>
        ${pick("status", i, "Status", STATUS_WORDS, row.status)}`;
      return `<div><p class="pn-dim">${esc([cls, c.where].filter(Boolean).join(", "))}</p>${
        c.quote ? `<p class="pn-q">${esc(c.quote)}</p>` : c.note ? `<p>${esc(c.note)}</p>` : ""}</div>`;
    };
    at("must").innerHTML = !list.length ? "" : `<ul class="pn-must${list.length > 4 ? " pn-tight" : ""}">${list.map(m => {
      const on = open === m.key, lead = m.rows[0], c = lead && citationOf(lead.row);
      const ref = m.n < 0 ? null : referenceFor(b, m.name);
      const bad = m.rows.find(x => x.row.status !== "PASS")?.row.status;
      const warn = !lead ? "No source yet" : bad === "HOLD" ? "On hold" : bad === "REMOVE" ? "Marked for removal" : "";
      const say = m.n < 0 ? "Not in the list above"
        : !lead || c.quote ? "" : SOURCE_WORDS[lead.row.evidence_class] || "";
      const drop = !ro && (m.n >= 0 || mayEdit(lead));
      return `<li${on ? ` class="pn-open"` : ""}><div class="pn-row">
        <button type="button" class="pn-go" data-open="${m.key}" data-k="open-${m.key}" aria-expanded="${on}"><span class="pn-tx">
          <span class="pn-nm">${esc(m.name)}</span>${say ? `<span class="pn-say">${esc(say)}</span>` : ""}${
          !on && c?.quote ? `<span class="pn-q">${esc(c.quote)}</span>` : ""}${
          warn ? `<span class="pn-say pn-warn">${warn}</span>` : ""}</span>${
          ref ? `<span class="pn-th"><img src="/api/references/${encodeURIComponent(ref.id)}/image?size=thumb" alt="" loading="lazy"></span>` : ""}
          <span class="pn-chev"></span></button>${!drop ? "" : `
        <button type="button" class="pn-ico" data-drop="${m.key}" data-k="drop-${m.key}" aria-label="Remove ${esc(m.name)}" title="Remove">${TRASH}</button>`}</div>${
        !on ? "" : `<div class="pn-more">${m.rows.map(one).join("")}${
          !lead && !ro ? `<div><button type="button" class="pn-btn" data-mine="${m.n}" data-k="mine">Mark as added by me</button></div>` : ""}${
          m.n < 0 ? "" : `<div class="pn-acts"><button type="button" class="pn-txt" data-ref-of="${m.n}" data-k="ref">${
            esc(ref ? `View ${ref.name} reference` : "Add reference image")}</button></div>`}</div>`}</li>`;
    }).join("")}</ul>`;
  });

  // Drawing a part again leaves the keyboard where it was.
  const again = fn => {
    const k = document.activeElement?.dataset?.k;
    fn();
    if (k && document.activeElement?.dataset?.k !== k)
      $(`[data-k="${k}"]`, box)?.focus({ preventScroll: true });
  };
  const changed = () => { if (bad) { bad = ""; drawFoot(); } else mark(); };

  /* ---- the two lists that open under a field ---- */
  const closeLists = () => {
    const lists = $$(".pn-sug", box);
    lists.forEach(x => x.remove());
    return lists.length > 0;
  };
  const listUnder = (host, html) => {
    $(".pn-sug", host)?.remove();
    if (!html) return;
    const el = document.createElement("div");
    el.className = "pn-sug";
    el.innerHTML = html;
    // The field keeps the keyboard while the pointer picks.
    el.onmousedown = e => { if (e.target.closest("button")) e.preventDefault(); };
    host.append(el);
    el.scrollIntoView({ block: "nearest" });
  };
  const drawSuggestions = () => {
    const typed = at("add").value;
    const rows = suggestObjects(b, typed, has);
    listUnder(at("adder"), rows.map(x => `<button type="button" data-pick="${esc(x.name)}"><span class="pn-th">${x.ref
        ? `<img src="/api/references/${encodeURIComponent(x.ref)}/image?size=thumb" alt="" loading="lazy">` : ""}</span>
      <span>${esc(x.typed ? `Add “${x.name}”` : x.name)}</span><span class="pn-dim">${esc(sentence(x.kind.toLowerCase()))}</span></button>`).join("")
      || (typed.trim() && has(typed) ? `<p>Already included</p>` : ""));
  };
  // An approved reference can be cited by picking it.
  const drawCites = field => {
    const t = lowered(field.value);
    const hits = !t ? [] : b.refs.filter(r => r.status === "APPROVED"
      && `${r.id} ${r.role} ${r.notes || ""}`.toLowerCase().includes(t)).slice(0, 8);
    listUnder(field.closest(".pn-cites"), hits.map(r =>
      `<button type="button" class="pn-cite" data-cite="${field.dataset.row}">${esc(`${r.id} — ${r.role}`)}</button>`).join(""));
  };
  const pickObject = name => {
    closeLists();
    at("add").value = "";
    addObject(name);
    at("add").focus();
    closeLists();
  };

  /* ---- must exclude, and design languages ---- */
  const drawExcluded = () => {
    const list = p.forbidden_objects;
    at("n-exclude").textContent = list.length || "";
    at("excluded").innerHTML = !list.length ? "" : `<div class="pn-tags">${list.map((t, i) => `
      <span class="pn-tag${ro ? " pn-ro" : ""}"><span>${esc(t)}</span>${ro ? "" : `<button type="button" data-allow="${i}"
        aria-label="Remove ${esc(t)}" title="Remove">${CROSS}</button>`}</span>`).join("")}</div>`;
  };
  const addExclusions = () => {
    const field = at("exclude");
    if (!field?.value.trim()) return;
    for (const x of field.value.split(",").map(s => s.trim()).filter(Boolean))
      if (!p.forbidden_objects.some(y => lowered(y) === lowered(x))) p.forbidden_objects.push(x);
    field.value = "";
    drawExcluded();
    changed();
  };
  const drawLanguages = () => again(() => {
    if (!at("languages")) return;
    const mine = p.design_languages || [];
    at("languages").innerHTML = `<div class="pn-head"><h2 class="pn-h">Design languages</h2><span class="pn-sp"></span>${
      ro ? "" : `<button type="button" class="pn-txt" data-f="${owns() ? "disown" : "own"}" data-k="own">${
        owns() ? "Reset to scene" : "Customize for this panel"}</button>`}</div>${!owns()
      ? `<p>${esc(fieldNow(b, "design_languages").join(", ") || "None")} <span class="pn-dim">(same as scene)</span></p>`
      : ro ? `<p>${esc([mine.join(", "), p.environment].filter(Boolean).join(" · "))}</p>` : `
      <div class="pn-tags">${b.bible.design_languages.map((n, i) => `<button type="button" class="pn-tog" data-plang="${esc(n)}"
        data-k="lang${i}" aria-pressed="${mine.includes(n)}">${esc(n)}</button>`).join("")}</div>
      <label class="pn-f"><span>Environment</span><select data-f="env" data-k="env"><option value="">Same as scene</option>${
        [...new Set([...environmentsOf(b).names, ...(p.environment ? [p.environment] : [])])].map(n =>
          `<option value="${esc(n)}"${p.environment === n ? " selected" : ""}>${esc(n)}</option>`).join("")}</select></label>`}`;
  });

  /* ---- where the shot is: the scene's place unless this panel has its own ---- */
  const drawPlace = () => again(() => {
    const host = at("place"), same = b.places.panels[pid]?.same || b.places.locations.find(l => l.from) || null;
    const all = allPlaces.list || [], mine = p.location_id || "";
    const own = mine && (all.find(l => l.id === mine) || [b.places.panels[pid]?.now].find(l => l?.id === mine) || { id: mine, name: mine });
    const now = own || same;
    host.hidden = !now && !(b.places.locations.length && all.length);
    if (host.hidden) return;
    const pic = placePicture(now), word = same ? `${same.name} (same as scene)` : "Same as scene";
    const rest = all.filter(l => l.id !== mine && l.id !== same?.id);
    host.innerHTML = `<div class="pn-head"><h2 class="pn-h">Location</h2><span class="pn-sp"></span>${
      now ? `<button type="button" class="pn-txt" data-f="open-place" data-k="open-place">Open location</button>` : ""}</div>
      <div class="pn-place${pic ? "" : " bare"}">${pic ? `<span class="pn-th"><img src="${pic}" alt=""></span>` : ""}${ro
        ? `<b>${esc(own ? own.name : word)}</b>`
        : `<select data-f="place-pick" data-k="place-pick" aria-label="Location"><option value="">${esc(word)}</option>${
            own ? `<option value="${esc(mine)}" selected>${esc(own.name)}</option>` : ""}${
            rest.map(l => `<option value="${esc(l.id)}">${esc(l.name)}</option>`).join("")}</select>`}</div>`;
  });

  // `keep`: what was typed is still not saved, so it still counts as changed.
  const draw = (keep = false) => {
    const word = take && (TAKE_WORDS[take.status] || sentence(String(take.status).toLowerCase()));
    const tone = !take ? "" : take.status === "APPROVED" ? "pn-ok" : take.status === "REJECTED" ? "pn-no" : "pn-rev";
    const share = ro || b.settled ? (d.share === "" ? "" : `<span>${esc(d.share)}% of the board</span>`)
      : `<input type="number" data-f="share" min="1" max="100" aria-label="Share of the board, percent" value="${esc(d.share)}"><span>% of the board</span>`;
    const shape = take?.width && take?.height ? ` style="aspect-ratio:${+take.width}/${+take.height}"` : "";
    box.innerHTML = `
      <div class="pn-top"><span class="pn-id">${esc(pid)}</span>
        <input type="text" class="pn-title${p.title ? "" : " pn-empty"}" data-f="title" aria-label="Panel title" placeholder="Panel title" value="${esc(p.title || "")}" ${ro ? "disabled" : ""}>
        <span class="pn-share">${share}</span><button type="button" class="pn-btn" data-f="close">Close</button></div>
      <div class="pn-notice" data-f="band"></div>
      <div class="pn-body"><div class="pn-l">
        ${take ? `<button type="button" class="pn-pic" data-f="look" aria-label="View full size"${shape}><img src="/api/specs/${b.id}/candidates/${
            encodeURIComponent(take.candidate_id)}/image${pictureQuery(take, "md")}" alt="${esc(p.title || pid)}"><span class="pn-zoom">${ZOOM}</span></button>`
          : `<div class="pn-pic pn-none"><b>No take yet</b><span>${b.locked ? "Render this panel to make the first one" : "Approve the breakdown first"}</span></div>`}
        <div class="pn-under">${take ? `<span class="pn-state ${tone}">${esc(word)}</span><span class="pn-dim">${takeName(b, take)}</span>` : ""}</div>
        <section class="pn-cam" aria-label="Camera" data-f="camera"></section>
      </div><div class="pn-r">
        <section class="pn-sec pn-s1" aria-label="Description"><div class="pn-head"><h2 class="pn-h">Description</h2><span class="pn-sp"></span>${
          ro || isNew ? "" : `<button type="button" class="pn-txt" data-f="tell">Change with notes</button>`}</div>${ro
          ? `<p>${esc(p.purpose || "")}</p>`
          : `<textarea class="pn-area" data-f="purpose" rows="3" aria-label="Description" placeholder="Describe what the panel shows">${esc(p.purpose || "")}</textarea>`}</section>
        <section class="pn-sec pn-loc" aria-label="Location" data-f="place" hidden></section>
        <section class="pn-sec pn-s2" aria-label="Must be included"><div class="pn-head"><h2 class="pn-h">Must be included</h2><span class="pn-dim" data-f="n-must"></span></div>
          <div data-f="must"></div>${ro ? "" : `<div data-f="adder"><div class="pn-add"><span class="pn-plus">${PLUS}</span>
            <input type="text" data-f="add" data-k="add" placeholder="Add an object" autocomplete="off" aria-label="Add an object that must be included"></div></div>`}</section>
        <section class="pn-sec pn-s3" aria-label="Must exclude"><div class="pn-head"><h2 class="pn-h">Must exclude</h2><span class="pn-dim" data-f="n-exclude"></span></div>
          <div data-f="excluded"></div>${ro ? "" : `<div class="pn-add"><span class="pn-plus">${PLUS}</span>
            <input type="text" data-f="exclude" placeholder="Add an exclusion" autocomplete="off" aria-label="Add an exclusion"></div>`}</section>
        ${b.bible?.exists ? `<section class="pn-sec pn-s4" aria-label="Design languages" data-f="languages"></section>` : ""}
      </div></div>
      <div class="pn-foot" data-f="foot"></div>`;
    drawBand(); drawPlace(); drawCamera(); drawObjects(); drawExcluded(); drawLanguages();
    if (!ro && !keep) first = now();
    drawFoot();
    if (isNew) askCamera();
  };

  const removeRow = key => {
    const list = includedRows(p.required_objects, d.rows), i = list.findIndex(m => m.key === key), m = list[i];
    if (m.n >= 0) p.required_objects.splice(m.n, 1);
    // An object's evidence goes with it, unless the same name is still listed.
    if (m.n < 0 || !has(m.name)) {
      const gone = new Set(m.rows.map(x => x.i));
      d.rows = d.rows.filter((x, n) => !gone.has(n));
    }
    open = "";
    drawObjects();
    ($$(".pn-ico", at("must"))[i] || at("add")).focus();
    closeLists();
    changed();
    askCamera();
  };

  const acts = {
    close: () => leave(),
    save: () => { if (dirty()) save(); },
    delete: async () => { if (await askDelete(b, pid)) quit(); },
    withdraw, revise,
    stay: () => { withdrawing = false; bandSays = ""; drawBand(); at("withdraw").focus(); },
    // Never on without the change: a save that fails keeps the window open.
    road: () => {
      const go = () => toRender(b.id, pid);
      if (dirty()) save(go);
      else if (!isNew) { quit(); go(); }
    },
    approve: () => leave(async () => { await windowsClosed(); openSceneDetails(b, { approve: true }); }),
    look: () => openLightbox([{ name: `${takeName(b, take)}, ${p.title || pid}`,
      src: `/api/specs/${b.id}/candidates/${encodeURIComponent(take.candidate_id)}/image${pictureQuery(take)}` }], 0),
    tell: () => {
      read();
      return panelNotes({ b, pid, has: () => p.required_objects, brief: at("purpose").value.trim(), apply: ({ brief, finds }) => {
        read();
        const was = copyOf(d);
        if (brief) { at("purpose").value = brief; p.purpose = brief; }
        for (const x of finds) addObject(x.object, x.from === "screenplay" ? x.quote : "");
        changed(); askCamera();
        const n = finds.length + (brief ? 1 : 0);
        say(`${n} ${n === 1 ? "change" : "changes"} added. Press Save to keep ${n === 1 ? "it" : "them"}`, { undo: () => {
          if (!box.isConnected) throw new Error("This panel is closed. Open it to change it.");
          read();
          // Only what was added comes out. Anything typed since stays.
          if (brief && p.purpose === brief) { p.purpose = was.panel.purpose; at("purpose").value = was.panel.purpose; }
          for (const x of finds) { const key = lowered(x.object); p.required_objects = p.required_objects.filter(o => lowered(o) !== key); d.rows = d.rows.filter(r => r.from >= 0 || lowered(r.row.object) !== key); }
          drawObjects(); changed(); askCamera();
        } });
      } });
    },
    own: () => { p.design_languages = [...fieldNow(b, "design_languages")]; drawLanguages(); changed(); },
    "open-place": () => {
      const lid = p.location_id || (b.places.panels[pid]?.same || b.places.locations.find(l => l.from))?.id;
      leave(async () => { await windowsClosed(); openLocation(lid, { label: p.title || pid, go: () => toPrepare(isNew ? null : pid) }); });
    },
    disown: () => { delete p.design_languages; delete p.environment; drawLanguages(); changed(); },
  };

  return popUp({ url: isNew ? "new-panel" : `panel-${pid}`, label: "Panel details", bare: true,
    home: isNew ? `#spec-editor [data-f="add-panel"]` : `[data-panel="${pid}"]`,
    mayClose: how => {
      if (busy) return false;
      // Escape puts away what is open before it closes the window.
      if (how === "key" && closeLists()) return false;
      if (how === "key" && withdrawing) { acts.stay(); return false; }
      if (!dirty()) return true;
      // A stray click outside never costs what was typed.
      if (how !== "outside") unsaved();
      return false;
    },
    mount: (host, close) => {
      box = host; quit = close;
      draw();
      allPlaces.read().then(() => box.isConnected && drawPlace());

      box.addEventListener("input", e => {
        const t = e.target, { row, c, f } = t.dataset;
        if (c === "source") { d.rows[+row].row.source = t.value; drawCites(t); }
        else if (f === "title") t.classList.toggle("pn-empty", !t.value);
        else if (f === "add") { drawSuggestions(); return; }
        else if (f === "exclude" && t.value.includes(",")) addExclusions();
        else if (f === "lens-mm") p.camera_lens = t.value.trim() ? `${t.value.trim()}MM` : "";
        changed();
      });
      box.addEventListener("change", e => {
        const t = e.target, { row, c, f, axis } = t.dataset;
        // The words choose the automatic framing, so new words ask again.
        if (f === "title" || f === "purpose") askCamera();
        else if (axis) setAxis(axis, t.value);
        else if (f === "grammar") { p.cinematography = t.value; p.camera_recipe = ""; askCamera(); }
        else if (f === "framing") { p.camera_recipe = t.value; askCamera(); }
        else if (f === "light") p.time_of_day = t.value;
        else if (f === "env") p.environment = t.value;
        else if (f === "place-pick") {
          if (t.value) p.location_id = t.value; else delete p.location_id;
          drawPlace();
        }
        else if (c === "evidence_class" || c === "status") { d.rows[+row].row[c] = t.value; drawObjects(); }
        else return;
        changed();
      });
      box.addEventListener("keydown", e => {
        const f = e.target.dataset?.f, list = $(".pn-sug", box);
        if (e.key === "Enter" && f === "add") {
          e.preventDefault();
          const typed = e.target.value.trim();
          if (typed && !has(typed))
            pickObject(objectsOf(b).find(x => lowered(x.name) === lowered(typed))?.name || typed);
        } else if (e.key === "Enter" && f === "exclude") { e.preventDefault(); addExclusions(); }
        else if (list && ["ArrowDown", "ArrowUp"].includes(e.key) && (f === "add" || list.contains(e.target))) {
          e.preventDefault();
          const all = [at("add"), ...$$("button", list)].filter(Boolean);
          all[all.indexOf(e.target) + (e.key === "ArrowDown" ? 1 : -1)]?.focus();
        }
      });
      box.addEventListener("focusin", e => {
        if (e.target.dataset?.f === "add" && !$(".pn-sug", at("adder"))) drawSuggestions();
      });
      box.addEventListener("focusout", e => {
        if (e.target.dataset?.f === "exclude") addExclusions();
        const list = $(".pn-sug", box);
        if (list && !list.parentElement.contains(e.relatedTarget)) list.remove();
      });
      box.addEventListener("click", e => {
        if (e.target.dataset?.f === "add" && !$(".pn-sug", at("adder"))) drawSuggestions();
        const t = e.target.closest("button");
        if (!t) return;
        const x = t.dataset;
        if (x.open) { open = open === x.open ? "" : x.open; drawObjects(); }
        else if (x.drop) removeRow(x.drop);
        else if (x.pick !== undefined) pickObject(x.pick);
        else if (x.cite !== undefined) {
          d.rows[+x.cite].row.source = t.textContent;
          closeLists(); drawObjects(); changed();
          $(`[data-k="source${x.cite}"]`, box)?.focus();
        } else if (x.mine !== undefined) { addRow(p.required_objects[+x.mine]); drawObjects(); changed(); }
        else if (x.refOf !== undefined) {
          const o = p.required_objects[+x.refOf], ref = referenceFor(b, o);
          if (ref) leave(() => openReference(ref.name));
          else rfAdd({ name: o, onDone: async () => {
            b.refs = await api("/api/references");
            drawObjects();
          } });
        } else if (x.allow !== undefined) {
          p.forbidden_objects.splice(+x.allow, 1);
          drawExcluded(); changed();
          ($$("[data-allow]", box)[+x.allow] || at("exclude")).focus();
        } else if (x.hand) { switchCamera(x.hand === "1"); changed(); }
        else if (x.plang) {
          const list = p.design_languages ||= [], i = list.indexOf(x.plang);
          if (i < 0) list.push(x.plang); else list.splice(i, 1);
          drawLanguages(); changed();
        } else acts[x.f]?.();
      });
    } });
}
