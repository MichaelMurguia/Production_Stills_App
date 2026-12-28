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

/* ---------------------------------------------------------- the document */

async function readSheet(id) {
  const [got, subjects, refs, cands, image] = await Promise.all([
    api(`/api/specs/${id}`), api("/api/subjects"), api("/api/references"),
    api(`/api/specs/${id}/candidates`).catch(() => []),
    api(`/api/specs/${id}/scene-image`),
    loadCinemaStyles(), loadCameraRecipes()]);
  const takes = Array.isArray(cands) ? cands : [];
  const approved = takes.filter(c => c.status === "APPROVED");
  const frozen = new Set(approved.map(c => c.panel_id));
  const { spec, locked } = got;
  return {
    id, spec, locked, version: got.version, subjects, refs, takes, frozen, image,
    key: `${tabProduction}/${id}`,
    bible: got.bible_catalog, inferred: got.bible_inferred, library: got.library,
    cameras: got.cameras || {},
    usedIds: got.used_panel_ids || [],
    // One approval settles the board-level fields for the whole sheet.
    settled: approved.length > 0,
    settledBy: approved.length
      ? `SETTLED BY ${approved.map(c => c.candidate_id).join(", ")}` : "",
    // Panels carried from the revision this one was made from are read-only.
    carried: new Set(!locked && spec.status === "DRAFT"
      ? (spec.revision_scope?.carried || []) : []),
  };
}

const panelsOf = b => b.spec.panels || [];
const isFrozen = (b, pid) => b.frozen.has(String(pid).toUpperCase());
const takeOf = (b, pid) => {
  const list = b.takes.filter(c => c.panel_id === pid);
  return list.find(c => c.status === "APPROVED") || list[0] || null;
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
  if (f === "environments") return [environmentsOf(b).inferred].filter(Boolean);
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

async function saveScene(b, extra = {}) {
  // Something typed here may also have been changed on Panels since.
  const clash = Object.entries(editsOf(b))
    .filter(([f, e]) => !sameThing(e.was, savedField(b, f))).map(([f]) => f.replace(/_/g, " "));
  if (clash.length && !(await askConfirm("Changed somewhere else too",
    `Since you typed here, this was changed elsewhere: ${clash.join(", ")}. Saving keeps what you typed.`,
    "Save mine"))) return false;
  await putSheet(b, () => ({ ...withSceneFields(b), ...extra }));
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

/* What still stops an approval — the rules validate_spec.py enforces. */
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
  return out;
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

async function openSpecEditor(specId, { move = false } = {}) {
  uiSet("openSpec", specId);
  syncUrl(true);
  let b;
  try { b = await readSheet(specId); }
  catch (err) {
    toast(err.message, true);
    closeBreakdown();
    return;
  }
  if (uiGet("openSpec", "") !== specId || !$("#spec-editor")) return;
  openSheetNow = b;
  underScript("sheet");
  scriptView?.open(specId);
  drawSheet(b);
  watchImage(b);
  MODAL_OPENERS["scene-details"] = () => openSceneDetails(b);
  for (const p of panelsOf(b))
    MODAL_OPENERS[`panel-${p.id}`] = () => openPanelDetails(b, p.id);
  requestAnimationFrame(() => toSheetTop($("#spec-editor")));
  if (move) {
    const first = scriptView?.scenes.find(x => x.spec_id === specId);
    if (first) scriptView.goLine(first.line);
  }
}

// Read it again after a save, and redraw it if it is still the one open.
async function rereadSheet(b) {
  const { saving, asking } = b;
  Object.assign(b, await readSheet(b.id), { saving, asking });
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

// Scene details that the picture is made from.
const IN_THE_PICTURE = ["subject", "int_ext", "location", "time_of_day", "atmosphere",
  "scene", "render_intent", "forbidden", "design_languages", "environments"];

function leadPicture(b) {
  const lead = panelsOf(b).find(p => p.composition_role === "hero") || panelsOf(b)[0];
  const ok = b.takes.filter(c => c.status === "APPROVED");
  const c = ok.find(x => x.panel_id === lead?.id) || ok[0]
    || takeOf(b, lead?.id) || b.takes[0];
  return c ? `/api/specs/${b.id}/candidates/${encodeURIComponent(c.candidate_id)}/image` : "";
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
    : pic ? "" : !im.engine ? words("No AI model connected", "Connect one to generate this image", " sc-fail")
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
      verb[0] === "connect" ? ` title="${esc(noModelSentence())}"` : ""}>${verb[1]}</button>${
      im.has_previous && im.url ? `<button type="button" class="sc-rb" data-f="previous">Previous image</button>` : ""}${
      note ? `<span class="sc-st" role="status">${esc(note)}</span>` : ""}</div>`}`;
}

function panelCardHtml(b, p) {
  const take = takeOf(b, p.id), title = esc(p.title || "Untitled panel");
  const id = `<span class="k">${esc(p.id)}</span>`;
  const shot = p.scale ? `${esc(String(p.scale).replace(/_/g, " "))} SHOT` : "SHOT NOT SET";
  const objects = (p.required_objects || []).join(", ") || "No required objects";
  const face = take ? `
      <span class="made-frame">
        <img src="/api/specs/${b.id}/candidates/${encodeURIComponent(take.candidate_id)}/image?size=thumb" loading="lazy" alt="">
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
  const ask = b.asking !== p.id ? "" : fixed || held ? `
      <div class="pask" role="alert"><span class="pb-t">${esc(p.id)} is frozen</span>
        <span class="pa-d">${fixed
          ? "Its take is approved. Withdraw that approval in 04 Panels to delete it."
          : "It is carried from the locked revision."}</span>
        <span class="pa-b"><button type="button" class="ghost" data-keep>OK</button></span></div>` : `
      <div class="pask" role="alert"><span class="pb-t">Delete ${esc(p.id)}?</span>
        <span class="pa-d">${title}</span>
        <span class="pa-b"><button type="button" class="danger" data-delete="${esc(p.id)}">Delete</button>
          <button type="button" class="ghost" data-keep>Keep it</button></span></div>`;
  return `<div class="pwrap">
    <button type="button" class="pcard${take ? "" : " blank"}" data-panel="${esc(p.id)}"
      aria-label="Panel details, ${esc(p.id)}, ${title}">${face}</button>
    <button type="button" class="ptrash" data-trash="${esc(p.id)}"
      aria-label="Delete panel ${esc(p.id)}" title="Delete panel">${TRASH}</button>${ask}</div>`;
}

function drawSheet(b) {
  const host = $("#spec-editor");
  if (!host || openSheetNow !== b) return;
  const { spec, locked } = b, list = panelsOf(b);
  const okCount = list.filter(p => isFrozen(b, p.id)).length;
  const done = SHEET_STEPS.filter(s => stepDone(b, s)).length;
  const cites = spec.citations || {};
  const panel = document.createElement("div");
  panel.className = "panel spec-editor seq";
  panel.innerHTML = `
    <div class="seq-head"><span class="pid-badge k">${esc(b.id)}</span>
      <h2 class="seq-subject">${esc(fieldNow(b, "subject") || b.id)}</h2>
      <span class="seq-progress mono k">${[esc(spec.status), locked ? "LOCKED" : "",
        `R${spec.revision || 1}`, `${done} OF ${SHEET_STEPS.length} ${
          b.settled ? "SETTLED" : "CONFIRMED"}`].filter(Boolean).join(" · ")}</span>
      <button type="button" class="verb" data-f="close-sheet">Close breakdown</button></div>
    ${b.carried.size ? `<p class="mini mono k seq-by">REVISES ${
      spec.revision_scope.revised.length} OF ${list.length} PANELS · ${b.carried.size} CARRIED FROM ${
      esc(spec.revised_from?.specification_id || "")}</p>` : ""}
    ${locked ? `<div class="gate-strip lock-strip">
      <span class="gate-label k">LOCKED</span>
      <span class="gate-text mono k">${!okCount ? "NOTHING APPROVED · EDITABLE"
        : okCount === list.length ? "EVERY PANEL APPROVED · SETTLED"
        : `${okCount} OF ${list.length} PANELS FROZEN`}</span>
      <button type="button" class="block-act" data-f="lock-unlock">Unlock &amp; edit</button></div>` : ""}
    <div class="scwrap">${sceneCardHtml(b)}</div>
    <section class="made2" aria-label="Panels"><div class="step-head">
      <span class="step-label mono k">PANELS</span>
      <span class="step-meta mono k">${list.length} · ${okCount} APPROVED${cites.demoted
        ? ` · <span class="step-meta-alert">${cites.demoted} OF ${cites.claimed} CITATIONS NOT FOUND · HELD</span>` : ""}</span>
      <span class="step-acts">${locked ? `<button type="button" class="verb" data-f="to-panels">04 Panels</button>` : ""}
        ${ticksOf(b).panels
          ? `<button type="button" class="step-confirmed mono k" data-f="untick" title="Unconfirm">✓ CONFIRMED</button>`
          : `<button type="button" class="verb" data-f="tick">Confirm</button>`}</span></div>
      <div class="pgrid">${list.map(p => panelCardHtml(b, p)).join("")}
        <button type="button" class="pcard padd" data-f="add-panel">+ Add panel</button></div></section>`;
  host.replaceChildren(panel);
  panel.onclick = e => {
    const hit = k => e.target.closest(`[data-${k}]`);
    const act = hit("f")?.dataset.f;
    if (hit("trash")) { b.asking = hit("trash").dataset.trash; drawSheet(b);
      $(".pask button", $("#spec-editor"))?.focus(); }
    else if (hit("keep")) { const pid = b.asking; b.asking = ""; drawSheet(b);
      $(`[data-trash="${pid}"]`)?.focus(); }
    else if (hit("delete")) deletePanel(b, hit("delete").dataset.delete)
      .catch(err => toast(err.message, true));
    else if (hit("panel")) openPanelDetails(b, hit("panel").dataset.panel);
    else if (act === "scene") openSceneDetails(b);
    else if (act === "make") makeImage(b);
    else if (act === "connect") showView("settings");
    else if (act === "previous") api(`/api/specs/${b.id}/scene-image/previous`, { method: "POST" })
      .then(x => showImage(b, x), err => toast(err.message, true));
    else if (act === "add-panel") openPanelDetails(b, null);
    else if (act === "close-sheet") closeBreakdown();
    else if (act === "to-panels") goToPanel(b.id, null);
    else if (act === "tick" || act === "untick") { tickStep(b, "panels", act === "tick"); drawSheet(b); }
    else if (act === "lock-unlock") unlockSheet(b);
  };
}

async function deletePanel(b, pid) {
  await putSheet(b, () => withoutPanel(b, pid));
  b.asking = "";
  delete MODAL_OPENERS[`panel-${pid}`];
  await rereadSheet(b);
}

async function unlockSheet(b) {
  if (!(await askConfirm(`Unlock ${b.id} for editing`,
    "This VOIDS its approval (journaled in the approval log) and returns it to DRAFT — it disappears from Panels until you approve it again, and re-approving mints a new spec hash. Unapproved candidates keep the hash they were generated against.\n\nRefused automatically if any APPROVED candidate or board depends on this breakdown — approved canon can never change out from under what it was approved against.",
    "Unlock & edit", true))) return false;
  try {
    await api(`/api/specs/${b.id}/unlock`, { method: "POST" });
    toast(`${b.id} unlocked`);
    updateBand();
    await rereadSheet(b);
    return true;
  } catch (err) { toast(err.message, true); return false; }
}

// Selecting a panel on the workbench is roomSel.panel.
function goToPanel(specId, pid) {
  if (pid) {
    boardRoomSel[specId] = { ...(boardRoomSel[specId] || uiGet("roomSel", {})[specId] || {}),
                             panel: pid };
    persistRoomSel();
  }
  uiSet("boardSpec", specId);
  showView("boards");
}

/* ----------------------------------------------------------- the pop-ups */

/* The shell both pop-ups share: a top bar with Close, then `draw` fills
   the rest. mayClose() answers for Close, Escape, a click outside and the
   browser's Back alike. */
function popUp({ url, label, mayClose = null, mount }) {
  const back = document.activeElement;
  const card = back?.dataset.panel ? `[data-panel="${back.dataset.panel}"]`
    : back?.dataset.f ? `#spec-editor [data-f="${back.dataset.f}"]` : "";
  return modal({ custom: `
      <div class="pop-top"><span class="k">${esc(label.toUpperCase())}</span>
        <button type="button" class="ghost pop-x" data-pop-close>Close</button></div>
      <div class="pop-fill"></div>`,
    mayClose,
    mount: (ov, done) => {
      ov.dataset.url = url;
      ov.classList.add("sb");
      const box = $(".modal", ov);
      box.classList.add("pop");
      box.setAttribute("aria-label", label);
      const close = () => { if (!mayClose || mayClose()) done(null); };
      $("[data-pop-close]", box).onclick = close;
      box.addEventListener("keydown", e => {
        if (e.key !== "Tab") return;
        const all = $$("button, input, select, textarea", box)
          .filter(x => !x.disabled && x.offsetParent);
        const end = all[e.shiftKey ? 0 : all.length - 1];
        if (document.activeElement === end || document.activeElement === box) {
          e.preventDefault();
          (e.shiftKey ? all[all.length - 1] : all[0])?.focus();
        }
      });
      mount($(".pop-fill", box), () => done(null));
    } }).then(() => {
    // The page behind may have been drawn again since.
    (back?.isConnected ? back : card && $(card))?.focus?.({ preventScroll: true });
  });
}

function openSceneDetails(b) {
  return popUp({ url: "scene-details", label: "Scene details", mount: (box, close) => {
    const off = b.settled ? "disabled" : "";
    const val = f => esc(fieldNow(b, f));
    const pick = (f, list) => `<select data-f="${f}" ${off}>${list.map(([v, t]) =>
      `<option value="${esc(v)}"${String(fieldNow(b, f)) === v ? " selected" : ""}>${esc(t)}</option>`).join("")}</select>`;
    const ticks = (f, names, none) => names.map(n => `<label class="mini check"><input type="checkbox"
      data-many="${f}" value="${esc(n)}" ${fieldNow(b, f).includes(n) ? "checked" : ""} ${off}> ${esc(n)}</label>`).join("")
      || `<span class="mini mono">${none}</span>`;

    const footHtml = () => {
      const { all, answered } = answersOf(b);
      const left = SHEET_STEPS.filter(s => !stepDone(b, s)).length;
      const why = b.locked ? [] : lockReasons(b);
      const open = all.length - answered;
      const gate = b.locked ? "LOCKED — APPROVED AND READ-ONLY"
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
            <label class="k">Mode ${pick("mode", [["CANON_EXTRACTION", "CANON_EXTRACTION"], ["DESIGN_EXPLORATION", "DESIGN_EXPLORATION"]])}</label>
            <label class="k" title="${esc(boardTypeTitle("What kind of board this is."))}">Board type ${
              pick("board_type", BOARD_TYPES.map(t => [t.value, t.label]))}</label>
            <label class="k">Canvas <input type="text" data-f="canvas" value="${val("canvas")}" ${off}></label></div>
          <div class="grid-form">
            <label class="setf k" data-setf="int_ext">INT / EXT ${
              pick("int_ext", ["", "INT", "EXT", "INT/EXT"].map(v => [v, v || "—"]))}</label>
            <label class="setf k" data-setf="location">Location <input type="text" class="kb" data-f="location" placeholder="as the slugline names it…" value="${val("location")}" ${off}></label>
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
          ${allFixed ? "" : `<button type="button" class="primary" data-f="save">Save</button>
          <button type="button" class="ghost" data-f="validate">Validate</button>`}
          ${locked ? `<button type="button" class="danger" data-f="unlock">Unlock &amp; edit</button>`
                   : `<button type="button" class="ghost" data-f="approve">Approve &amp; lock</button>`}`,
          body: `<div data-f="foot"></div><div data-f="report"></div>` })}
        </div></div>`;
      $(".pop-scroll", box).scrollTop = top;
      live();
    };

    box.oninput = box.onchange = e => {
      const t = e.target, many = t.dataset.many;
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
      save: async () => { if (await saveScene(b)) toast(`${b.id} saved.`); },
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
        if (!(await askConfirm(`Approve & lock ${b.id}`,
          "Locking mints the spec hash every candidate is judged against.", "Approve & lock"))) return;
        if (!(await saveScene(b))) return;
        await api(`/api/specs/${b.id}/approve`, { method: "POST" });
        updateBand();
        toast(`${b.id} approved and locked`);
      },
      unlock: () => unlockSheet(b),
      "answer-qs": async () => {
        // A question is a decision: its answer rides every panel's prompt.
        const { all, said } = answersOf(b);
        const vals = await modal({ title: "Answer the design questions",
          body: b.spec.mode === "DESIGN_EXPLORATION"
            ? "A design exploration is where these get decided, so none is required. Anything you answer becomes canon for this board and rides every panel's prompt; anything left blank stays open."
            : "The screenplay does not answer these. An answer becomes canon for this board and rides every panel's prompt. Left blank, the question stays open and the render is told not to invent one.",
          fields: all.map((x, n) => ({ name: `q${n}`, label: x, value: said[x] || "",
            textarea: true, placeholder: "leave blank to keep it open" })),
          confirmLabel: "Save answers" });
        if (vals === null) return;
        const answers = {};
        all.forEach((x, n) => { if ((vals[`q${n}`] || "").trim()) answers[x] = vals[`q${n}`].trim(); });
        await saveScene(b, { question_answers: answers });
      },
    };
    let busy = false;
    box.onclick = async e => {
      const act = acts[e.target.closest("button")?.dataset.f];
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
        draw();
        if (typeof report === "string") $("[data-f=report]", box).innerHTML = report;
      } catch (err) {
        if (err.status !== 409) toast(err.message, true);
        // What was typed stays; the newer sheet is read under it.
        else {
          await rereadSheet(b).catch(() => {});
          draw();
          toast("This breakdown was changed somewhere else, so nothing was saved. What you typed is still here. Save again to keep it.", true);
        }
      } finally { busy = false; }
    };
    draw();
  } });
}

/* The reference that a required object will bring to the render. */
function referenceFor(b, obj) {
  const o = String(obj).toLowerCase(), withRefs = b.subjects.filter(s => (s.ref_ids || []).length);
  let who = withRefs.find(s => wordIn(s.name.toLowerCase(), o) || s.name.toLowerCase().includes(o));
  if (!who) {
    // "McGuire" belongs to two characters. Two matches is no match: the
    // wrong face on a panel is worse than no marker.
    const named = b.subjects.filter(s => nameWords(s.name).some(w => wordIn(w, o)));
    if (named.length === 1 && (named[0].ref_ids || []).length) who = named[0];
  }
  if (who) return { name: who.name };
  const ref = b.refs.filter(r => r.status === "APPROVED").find(r => {
    const tail = String(r.role).split("—")[1]?.trim().toLowerCase();
    return tail && (o.includes(tail) || tail.includes(o));
  });
  return ref ? { name: String(ref.role).split("—")[1].trim() } : null;
}

// Everything that can be named as an object: the cast and subjects, and every
// approved reference that has a name.
function objectsOf(b) {
  const all = new Map(), kind = k => String(k || "").split("_")[0].toUpperCase();
  for (const s of b.subjects)
    all.set(s.name.toUpperCase(), { name: s.name, kind: kind(s.kind), ref: s.ref_ids?.[0] || "" });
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

// Opens on what this scene names. Typing searches everything, and anything
// typed can be added as it is.
function openAddObject(b, has, add) {
  return popUp({ url: "add-object", label: "Add object", mount: (box, close) => {
    const all = objectsOf(b);
    const inScene = new Set(b.library.map(x => x.name.toUpperCase()));
    const names = namesIn(fieldNow(b, "scene")).filter(t => !all.some(x => x.name.toUpperCase() === t.toUpperCase()));
    box.closest(".modal").classList.add("pop-small");
    box.innerHTML = `<div class="pop-body add-object">
      <input type="text" data-f="find" aria-label="Search or type an object" placeholder="Search or type an object" autocomplete="off">
      <div data-f="found"></div></div>`;
    const input = $("[data-f=find]", box);
    const draw = () => {
      const typed = input.value.trim(), q = typed.toLowerCase();
      const hits = q ? all.filter(x => `${x.name} ${x.kind}`.toLowerCase().includes(q))
                     : all.filter(x => inScene.has(x.name.toUpperCase()));
      const loose = names.filter(t => t.toLowerCase().includes(q)).map(name => ({ name, kind: "", ref: "" }));
      const rows = [...hits, ...loose].filter(x => !has(x.name)).slice(0, 40);
      const exact = rows.some(x => x.name.toLowerCase() === q) || has(typed);
      $("[data-f=found]", box).innerHTML =
        (typed && !exact ? `<button type="button" class="add-row" data-pick="${esc(typed)}"><span class="add-pic"></span>
          <span>Add “${esc(typed)}”</span></button>` : "")
        + (rows.length && !q ? `<span class="f-label k">In this scene</span>` : "")
        + rows.map(x => `<button type="button" class="add-row" data-pick="${esc(x.name)}"><span class="add-pic">${x.ref
            ? `<img src="/api/references/${encodeURIComponent(x.ref)}/image?size=thumb" alt="" loading="lazy">` : ""}</span>
          <span>${esc(x.name)}</span><span class="k add-kind">${esc(x.kind)}</span></button>`).join("")
        + (typed && has(typed) ? `<p class="mini">Already on this panel.</p>` : "");
    };
    const take = name => { close(); add(name); };
    input.addEventListener("input", draw);
    input.addEventListener("keydown", e => {
      if (e.key !== "Enter" || !input.value.trim()) return;
      e.preventDefault();
      const typed = input.value.trim();
      if (!has(typed)) take(all.find(x => x.name.toLowerCase() === typed.toLowerCase())?.name || typed);
    });
    box.addEventListener("click", e => {
      const t = e.target.closest("[data-pick]");
      if (t) take(t.dataset.pick);
    });
    draw();
    input.focus();
  } });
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

function openPanelDetails(b, panelId) {
  const isNew = !panelId;
  const pid = panelId || nextPanelId(b);
  const saved = panelsOf(b).find(p => p.id === pid);
  if (!isNew && !saved) return;
  const fixed = isFrozen(b, pid), held = b.carried.has(pid), ro = fixed || held;
  const off = ro ? "disabled" : "";
  const d = {
    panel: saved ? copyOf(saved) : { id: pid, title: "", purpose: "", required_objects: [],
      forbidden_objects: [], evidence: ["USER_DIRECTED"],
      composition_role: panelsOf(b).length ? "support" : "hero" },
    share: shareOf(b, pid),
    rows: rowsFor(b.spec, pid).map((row, from) => ({ row: copyOf(row), from })),
  };
  // Rows of a locked sheet are its record; only a new object adds one.
  const canCite = !ro && !b.locked;
  const take = takeOf(b, pid);
  let askCamera = () => {};
  const p = d.panel;
  p.required_objects ||= [];
  let owns = !!((p.design_languages || []).length || p.environment);
  let ask = null, box, quit;

  const read = () => {
    if (ro) return;
    const v = f => $(`[data-f=${f}]`, box);
    p.title = v("title").value.trim();
    p.purpose = v("purpose").value.trim();
    p.forbidden_objects = v("forbidden").value.split(",").map(x => x.trim()).filter(Boolean);
    if (v("ptod")) p.time_of_day = v("ptod").value;
    if (!b.settled) d.share = v("share").value;
    Object.assign(p, readCameraFields("pcam", box));
    delete p.environment;
    delete p.design_languages;
    if (owns) {
      const langs = $$(".vchip.set[data-plang]", box).map(c => c.dataset.plang);
      if (langs.length) p.design_languages = langs;
      if (v("penv")?.value) p.environment = v("penv").value;
    }
  };
  let first = "";
  const now = () => { read(); return JSON.stringify(d); };
  const dirty = () => !ro && now() !== first;

  const has = o => p.required_objects.some(x => x.toLowerCase() === o.toLowerCase());
  const rowOf = o => d.rows.find(x => String(x.row.object || "").toLowerCase() === o.toLowerCase());
  const addRow = o => d.rows.push({ from: -1, row: { object_id: "", panel_id: pid, object: o,
    evidence_class: "USER_DIRECTED", source: "User direction", confidence: 1.0,
    status: "PASS", rationale: "" } });
  const addObject = raw => {
    const o = String(raw || "").trim();
    if (!o || has(o)) return false;
    p.required_objects.push(o);
    if (!rowOf(o)) addRow(o);
    drawObjects();
    return true;
  };

  const drawObjects = () => {
    $("[data-f=chips]", box).innerHTML = p.required_objects.map((o, i) => {
      const ref = referenceFor(b, o);
      return `<span class="chip k${ref ? " has-ref" : ""}"><button type="button" class="chip-go k" data-ref-of="${i}"
          title="${esc(ref ? `Open ${ref.name} in Reference` : "Add a reference")}">${esc(o)}</button>${
        ro ? "" : `<button type="button" class="chip-del" data-drop="${i}" aria-label="Remove ${esc(o)}" title="Remove">${TRASH}</button>`}</span>`;
    }).join("");
    drawEvidence();
  };

  const drawEvidence = () => {
    const bare = p.required_objects.filter(o => !rowOf(o));
    const n = d.rows.length;
    $("[data-f=ev-link]", box).textContent = n
      ? `Evidence, ${n} ${n === 1 ? "row" : "rows"}` : "Evidence, none yet";
    $("[data-f=ev-count]", box).textContent = `${n} ${n === 1 ? "ROW" : "ROWS"}`;
    const pick = (f, i, list, v) => `<select data-row="${i}" data-c="${f}" aria-label="${
      f === "status" ? "State" : "Source"}">${list.map(x =>
      `<option value="${x}"${x === v ? " selected" : ""}>${x.replace(/_/g, " ")}</option>`).join("")}</select>`;
    $("[data-f=ev]", box).innerHTML = !n && !bare.length
      ? `<p class="evz">No evidence yet. Each required object you add gets a row here.</p>` : `
      <div class="evt${canCite ? " evt-edit" : ""}"><div class="evr evh"><span class="k">OBJECT</span><span class="k">SOURCE</span>
        <span class="k">CITED EVIDENCE</span><span class="k">STATE</span></div>
      ${d.rows.map(({ row }, i) => `<div class="evr"><span>${esc(row.object)}${
          canCite && !has(String(row.object)) ? ` <button type="button" class="verb" data-unrow="${i}">Remove</button>` : ""}</span>
        ${canCite ? `<span class="k">${pick("evidence_class", i, EVIDENCE_CLASSES, row.evidence_class)}</span>
          <span class="ev-src"><input type="text" data-row="${i}" data-c="source" aria-label="Cited evidence" value="${esc(row.source || "")}"></span>
          <span>${pick("status", i, LEDGER_STATUSES, row.status)}</span>`
        : `<span class="k">${esc(String(row.evidence_class || "").replace(/_/g, " "))}</span>
          <span>${esc(row.source || "")}</span><span>${esc(row.status || "")}</span>`}</div>`).join("")}
      ${bare.map(o => `<div class="evr"><span>${esc(o)}</span><span class="k st-hold">NO EVIDENCE</span><span>${
        ro ? "" : `<button type="button" class="verb" data-row-for="${esc(o)}">Add your direction</button>`}</span><span></span></div>`).join("")}</div>`;
  };

  const drawScope = () => {
    const host = $("[data-f=pscope]", box);
    if (!host) return;
    host.classList.toggle("ovr", owns);
    const env = fieldNow(b, "environments")[0];
    host.innerHTML = !owns ? `<div class="fgroup"><span class="f-label k f-verb">Design languages ${
        ro ? "" : `<button type="button" class="text-act" data-f="own">Change for this panel</button>`}</span>
        <div class="pscope-now">${esc([fieldNow(b, "design_languages").join(", ") || "None", env].filter(Boolean).join(" · "))
          } <span class="pscope-same">(same as the scene)</span></div></div>` : `
      <div class="fgroup"><span class="f-label k f-verb">Design languages, this panel only ${
        ro ? "" : `<button type="button" class="text-act" data-f="disown">Use the scene’s</button>`}</span>
        <div class="chips">${b.bible.design_languages.map(n => `<button type="button" class="vchip k${
          (p.design_languages || []).includes(n) ? " set" : ""}" data-plang="${esc(n)}" ${off}>${esc(n)}</button>`).join("")}</div></div>
      <div class="fgroup"><span class="f-label k">Environment, this panel only</span>
        <select data-f="penv" aria-label="Panel environment" ${off}><option value="">Same as the scene</option>${
          [...new Set([...environmentsOf(b).names, ...(p.environment ? [p.environment] : [])])].map(n =>
            `<option value="${esc(n)}"${p.environment === n ? " selected" : ""}>${esc(n)}</option>`).join("")}</select></div>`;
  };

  const drawFoot = () => {
    const foot = $(".pop-foot", box);
    if (!foot) return;
    foot.innerHTML = (ask ? `<span class="note" role="alert">${esc(ask.text)}</span>
        <button type="button" class="ghost" data-f="ask-go">${esc(ask.go)}</button>` : "")
      + (ask?.keep ? `<button type="button" class="ghost" data-f="ask-keep">Keep it</button>`
                   : `<button type="button" class="primary" data-f="save">Save</button>`);
  };
  const question = q => { ask = q; drawFoot(); };
  const unsaved = then => question({ text: "Your changes aren’t saved.",
    go: "Close without saving", then });
  const leave = then => { if (dirty()) { unsaved(then); return; } quit(); then?.(); };

  const save = async () => {
    read();
    const btn = $("[data-f=save]", box);
    if (btn.disabled) return;
    btn.disabled = true;
    try {
      await putSheet(b, () => withPanel(b, d));
      quit();
      await rereadSheet(b);
    } catch (err) {
      btn.disabled = false;
      question(err.status === 409
        ? { text: "This breakdown was changed somewhere else, so nothing was saved.",
            go: "Show the newer one", then: async () => {
              await rereadSheet(b);
              openPanelDetails(b, isNew ? null : pid);
            } }
        : { text: err.message, go: "Close without saving" });
    }
  };

  return popUp({ url: isNew ? "new-panel" : `panel-${pid}`, label: "Panel details",
    mayClose: () => { if (!dirty()) return true; unsaved(); return false; },
    mount: (host, close) => {
      box = host; quit = close;
      const cam = b.cameras[pid] || {};
      const light = [...new Set([...(b.bible?.atmospheres || []),
        ...(p.time_of_day && !TIMES_OF_DAY.includes(p.time_of_day) ? [p.time_of_day] : [])])];
      const lit = t => `<option value="${esc(t)}"${p.time_of_day === t ? " selected" : ""}>${esc(t)}</option>`;
      box.innerHTML = `<div class="pop-body"><aside class="pop-side">
          <div class="made-frame${take ? "" : " made-empty"}">${take
            ? `<button type="button" class="pop-pic" data-f="look" aria-label="Open this picture at full size"><img src="/api/specs/${b.id}/candidates/${encodeURIComponent(take.candidate_id)}/image" alt=""></button>`
            : `<span class="made-none k">NO TAKE YET</span>`}</div>
          ${take ? `<p class="k ${take.status === "APPROVED" ? "st-ok" : "st-hold"}">${
            esc(take.candidate_id)} · ${esc(take.status)} · ${take.width} × ${take.height}</p>` : ""}
          ${fixed ? `<p class="kb">Frozen by its approved take.</p>` : ""}
          ${held && !fixed ? `<p class="kb">Carried from the locked revision.</p>
            <div><button type="button" class="verb" data-f="revise">Also revise</button></div>` : ""}
          ${isNew || !b.locked ? "" : `<div><button type="button" class="verb" data-f="to-panels">Open in 04 Panels</button></div>`}
          <div><button type="button" class="verb" data-f="ev-link"></button></div></aside>
        <div class="panel-card">
          <div class="head"><span class="pid-badge k">${esc(pid)}</span>
            <input type="text" data-f="title" aria-label="Panel title" placeholder="Panel title" value="${esc(p.title || "")}" ${off}>
            ${HAS_PANEL_LIGHT.includes(fieldNow(b, "board_type")) ? `<span class="alloc ptod-wrap"><select data-f="ptod" aria-label="Light" ${off}>
              <option value="">— light —</option><optgroup label="Time of day">${TIMES_OF_DAY.map(lit).join("")}</optgroup>
              <optgroup label="Atmosphere studies (Bible)">${light.map(lit).join("")}</optgroup></select></span>` : ""}
            <span class="alloc"><input type="number" class="kb" data-f="share" min="1" max="100" aria-label="Share of the board, percent" value="${esc(d.share)}" ${ro || b.settled ? "disabled" : ""}><span class="unit k">%</span></span>
            ${ro || isNew ? "" : `<button type="button" class="danger" data-f="delete" aria-label="Delete panel">${TRASH}</button>`}</div>
          <div class="fgroup"><span class="f-label k f-verb">Purpose ${ro || isNew ? ""
            : `<button type="button" class="text-act" data-f="tell">Tell me about this panel</button>`}</span>
            <textarea data-f="purpose" aria-label="Purpose" rows="2" placeholder="The production question this panel answers" ${off}>${esc(p.purpose || "")}</textarea></div>
          ${cameraRow("pcam", p, cam, ro)}
          <div class="two-col"><div class="fgroup"><span class="f-label k">Required objects</span><div class="chips" data-f="chips"></div>
              ${ro ? "" : `<div><button type="button" class="ghost" data-f="add-object">Add object</button></div>`}</div>
            <div class="fgroup"><span class="f-label k">Forbidden objects</span>
              <textarea data-f="forbidden" aria-label="Forbidden objects" rows="2" placeholder="comma-separated…" ${off}>${esc((p.forbidden_objects || []).join(", "))}</textarea></div></div>
          ${b.bible?.exists ? `<div class="pscope" data-f="pscope"></div>` : ""}
        </div>
        <section class="pev" aria-label="Evidence"><div class="step-head"><span class="step-label mono k">EVIDENCE</span>
          <span class="step-meta mono k" data-f="ev-count"></span></div><div data-f="ev"></div></section></div>
        ${ro ? "" : `<div class="pop-foot"></div>`}`;
      askCamera = wireCameraRow("pcam", box, () => { read(); return p; });
      drawScope(); drawObjects(); drawFoot();
      if (!ro) first = now();

      box.addEventListener("input", e => {
        const { row, c } = e.target.dataset;
        if (row !== undefined) { d.rows[+row].row[c] = e.target.value;
          if (c === "source") citeFrom(e.target); }
        if (ask) question(null);
      });
      // The words choose the automatic framing, so new words ask again.
      box.addEventListener("change", e => {
        if (["title", "purpose"].includes(e.target.dataset.f)) askCamera();
      });
      // An approved reference can be cited by picking it.
      const citeFrom = input => {
        const cell = input.closest(".ev-src"), t = input.value.trim().toLowerCase();
        $(".cite-list", cell)?.remove();
        const hits = !t ? [] : b.refs.filter(r => r.status === "APPROVED"
          && `${r.id} ${r.role} ${r.notes || ""}`.toLowerCase().includes(t)).slice(0, 8);
        if (!hits.length) return;
        const list = document.createElement("div");
        list.className = "cite-list";
        list.innerHTML = hits.map(r => `<button type="button">${esc(`${r.id} — ${r.role}`)}</button>`).join("");
        list.onmousedown = e => {
          e.preventDefault();
          const hit = e.target.closest("button");
          if (!hit) return;
          input.value = d.rows[+input.dataset.row].row.source = hit.textContent;
          list.remove();
        };
        input.onblur = () => list.remove();
        cell.append(list);
      };

      box.addEventListener("click", async e => {
        const t = e.target.closest("button");
        if (!t) return;
        const f = t.dataset.f;
        if (t.dataset.drop !== undefined) {
          const [gone] = p.required_objects.splice(+t.dataset.drop, 1);
          d.rows = d.rows.filter(x => String(x.row.object || "").toLowerCase() !== gone.toLowerCase());
          drawObjects();
          askCamera();
        } else if (t.dataset.refOf !== undefined) {
          const o = p.required_objects[+t.dataset.refOf], ref = referenceFor(b, o);
          if (ref) leave(() => openReference(ref.name));
          else addReferenceDialog({ head: "PROP_REFERENCE", title: o }, { approve: true, onDone: async () => {
            b.refs = await api("/api/references");
            drawObjects();
          } });
        } else if (f === "add-object") openAddObject(b, has, o => { if (addObject(o)) askCamera(); });
        else if (t.dataset.unrow !== undefined) { d.rows.splice(+t.dataset.unrow, 1); drawEvidence(); }
        else if (t.dataset.rowFor) { addRow(t.dataset.rowFor); drawEvidence(); }
        else if (t.dataset.plang) t.classList.toggle("set");
        else if (f === "own" || f === "disown") {
          read();
          owns = f === "own";
          drawScope();
        } else if (f === "save") save();
        else if (f === "delete") question({ text: "Delete this panel?", go: "Delete panel", keep: true,
          then: () => deletePanel(b, pid).catch(err => toast(err.message, true)) });
        else if (f === "ask-keep") question(null);
        else if (f === "ask-go") { const then = ask.then; quit(); then?.(); }
        else if (f === "to-panels") leave(() => goToPanel(b.id, pid));
        else if (f === "ev-link") $(".pev", box).scrollIntoView({ block: "start",
          behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
        else if (f === "look") openLightbox([{ caption: `${take.candidate_id} — ${pid} (${take.status}) ${take.width}×${take.height}`,
          src: `/api/specs/${b.id}/candidates/${encodeURIComponent(take.candidate_id)}/image` }], 0);
        else if (f === "tell") scanScreenplayDialog({ specId: b.id, panelId: pid,
          brief: $("[data-f=purpose]", box).value,
          acceptBrief: text => { $("[data-f=purpose]", box).value = text; },
          has: () => p.required_objects, accept: o => addObject(o) });
        else if (f === "revise") {
          if (!(await askConfirm(`Revise ${pid} in this revision`,
            "This panel joins the revision — editable here from now on, and the board will ask for a new take for its slot. Recorded in the revision's journal.",
            "Also revise"))) return;
          try {
            await api(`/api/specs/${b.id}/revision-scope`, { method: "POST", json: { panel_id: pid } });
            quit();
            await rereadSheet(b);
            openPanelDetails(b, pid);
          } catch (err) { toast(err.message, true); }
        }
        if (ask && t.dataset.refOf === undefined && f !== "save" && f !== "delete" && f !== "to-panels" && f !== "ask-go") question(null);
      });
    } });
}
