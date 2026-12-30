/* Reference (2026-12-30): every picture shots have to match, one card for
   each person, vehicle, place and part of the look. What a thing's pictures
   are, which are sent and what they match is worked out by the server
   (app/reference_page.py). Loaded before app.js; its helpers are globals. */

const RF_KINDS = {
  look: ["Look", "Sent with every picture", "Film stills or art with the light and style you want",
    "M6 14h36v24H6zM12 32l9-9 6 6 5-5 6 6M31 20h.1"],
  cast: ["People", "Sent when they’re in the shot", "Faces, clothes and costumes",
    "M24 24a8 8 0 1 0 0-16 8 8 0 0 0 0 16zM8 42c1-9 7-13 16-13s15 4 16 13"],
  thing: ["Vehicles and props", "Sent when they’re in the shot", "Cars, ships, tools, anything that has to look the same every time",
    "M4 31v-7l7-3 6-8h14l7 8 6 2v8h-4M16 31h16M4 31h2M11 27a5 5 0 1 0 0 10 5 5 0 0 0 0-10zM37 27a5 5 0 1 0 0 10 5 5 0 0 0 0-10z"],
  place: ["Locations", "Sent when the scene is set there", "Buildings, rooms and landscapes",
    "M5 23L24 8l19 15M10 20v20h28V20M20 40V28h8v12"],
};
// What a section is called in the address.
const RF_SHOW = { look: "look", people: "cast", things: "thing", locations: "place", removed: "out" };
const rfShown = k => Object.keys(RF_SHOW).find(x => RF_SHOW[x] === k) || "";
const rf = { d: null, show: "all", q: "", at: "", open: false, pic: "", cut: false, want: null, note: 0, saving: Promise.resolve() };
const rfHost = () => $("#rf");
const rfS = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;
const rfThing = k => rf.d.things.find(t => t.key === k);
const rfImg = (id, size = "md") => `/api/references/${encodeURIComponent(id)}/image?size=${size}`;
const rfJoin = a => (a.length < 2 ? a.join("") : `${a.slice(0, -1).join(", ")} and ${a[a.length - 1]}`);
const rfCap = s => s.charAt(0).toUpperCase() + s.slice(1);
const rfTakes = n => (n ? rfS(n, "take") : "No takes yet");
const rfIcon = k => `<span class="rf-cp slot"><svg width="72" height="72" viewBox="0 0 48 48" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="${RF_KINDS[k][3]}"></path></svg><i>Add pictures</i></span>`;
const rfArrow = d => `<svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="${d}"></path></svg>`;

/* ---- addresses: ?show=people, ?q=truck, ?thing=GT40&picture=REF-0030&cut=1 ---- */

const RF_KEYS = ["show", "q", "thing", "picture", "cut"];
function rfRouteFrom(search) {
  const p = new URLSearchParams(search);
  rf.want = { show: RF_SHOW[p.get("show")] || "all", q: p.get("q") || "", thing: p.get("thing") || "",
    pic: p.get("picture") || "", cut: p.get("cut") === "1" };
}
function rfQuery() {
  const t = rf.d && rfThing(rf.at);
  const list = t ? [["thing", t.name], ["show", t.shared_name ? rfShown(t.kind) : ""], ["picture", rf.pic], ["cut", rf.pic && rf.cut ? "1" : ""]]
    : [["show", rfShown(rf.show)], ["q", rf.q.trim()]];
  return list.filter(x => x[1]);
}
/* A thing is a page of its own, so Back returns to the list. */
function rfStep() {
  const to = currentPath() + pageSearch();
  if (location.pathname + location.search !== to) history.pushState(null, "", to);
}
const rfFind = (name, kind = "") => {
  const n = String(name).trim().toLowerCase();
  return rf.d.things.find(t => t.pictures.length && t.name.toLowerCase() === n && (!kind || t.kind === kind));
};
function rfTake(want) {
  const t = want.key ? rfThing(want.key) : want.thing ? rfFind(want.thing, want.show === "all" || want.show === "out" ? "" : want.show) : null;
  Object.assign(rf, { at: t ? t.key : "", open: false, pic: "", cut: false,
    show: t || want.thing ? "all" : want.show || "all", q: t ? "" : want.thing || want.q || "" });
  return t && t.pictures.some(p => p.id === want.pic) ? want.pic : "";
}

/* Opens the thing with this name, or looks for it. From any screen. */
function openReference(name) {
  rf.want = { thing: String(name || "") };
  return showView("references");
}

/* ---- drawing ---- */

const rfLoad = async () => { rf.d = await api("/api/references/page"); };
async function rfRefresh() {
  await rfLoad();
  if (rf.at && !rfThing(rf.at)?.pictures.length) rf.at = "";
  if (rfHost()) rfDraw();
}

async function renderReferences() {
  const want = rf.want || {};
  rf.want = null;
  await rfLoad();
  if (activeView !== "references") return;
  let pic = rfTake(want);
  $("#main").innerHTML = `<section class="view pz rf" id="rf"><div class="pz-bar"></div><main class="rf-m"></main></section>`;
  const host = rfHost();
  host.addEventListener("click", rfClick);
  host.addEventListener("change", rfChange);
  let wait = 0;
  host.addEventListener("input", e => {
    if (e.target.dataset.i !== "q") return;
    rf.q = e.target.value;
    if (rf.show === "out") rf.show = "all";
    clearTimeout(wait);
    wait = setTimeout(() => { if (rfHost() && !rf.at) { rfMain(); syncUrl(); } }, 140);
  });
  MODAL_OPENERS.add = () => rfAdd();
  rfDraw();
  if (pic) rfPicture(pic, want.cut);
}

function rfDraw() {
  const t = rf.at && rfThing(rf.at), bar = $("#rf .pz-bar");
  bar.className = `pz-bar ${t ? "rf-tb" : "rf-bar"}`;
  const add = `<button type="button" class="pz-b main" data-a="add">Add pictures</button>`;
  if (t) {
    const n = t.pictures.length, sent = t.pictures.filter(p => p.sent).length;
    bar.innerHTML = `<button type="button" class="pz-b bk" data-a="back"><svg class="ar" width="18" height="14" viewBox="0 0 18 14" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M17 7H2M8 1L2 7l6 6"></path></svg>Reference</button>
      <h2>${esc(t.name)}</h2><span class="dimt">${rfS(n, "picture")}${t.kind === "look" ? `, ${sent < n ? `${sent} ` : ""}sent with every picture`
        : t.takes ? `, in ${rfS(t.takes, "take")}` : ", no takes yet"}</span><span class="pz-sp"></span>${add}`;
  } else {
    bar.innerHTML = `<h2>Reference</h2><span class="dimt">Every shot matches these pictures</span><span class="pz-sp"></span>${
      rfEmpty() ? "" : `<input class="pz-in" type="search" data-i="q" placeholder="Find a picture" aria-label="Find a picture" value="${esc(rf.q)}">`}${add}`;
  }
  rfMain();
  syncUrl();
}
const rfCount = k => rf.d.things.reduce((n, t) => n + (!k || t.kind === k ? t.pictures.length : 0), 0);
// Nothing here, and no script to say what should be.
const rfEmpty = () => rf.d.stage === "not_read" && !rfCount() && !rf.d.decide.length && !rf.d.removed.length;

function rfMain() {
  const t = rf.at && rfThing(rf.at);
  $("#rf .rf-m").innerHTML = t ? rfOne(t) : rfList();
}

function rfList() {
  const d = rf.d, q = rf.q.trim().toLowerCase(), fresh = d.stage !== "under_way";
  if (rfEmpty()) return `<section class="rf-1"><h1>What should things look like?</h1>
    <p>Add photos, sketches or renders, and every shot matches them. You can start now, or read the screenplay first. Then everyone and everything in it is listed here.</p>
    <div class="rf-g four">${Object.keys(RF_KINDS).map(k => rfSlot(k)).join("")}</div></section>`;
  const tab = (k, name, n) => `<button type="button" aria-pressed="${rf.show === k}" data-a="show" data-v="${k}">${name}<em>${n}</em></button>`;
  const tabs = `<nav class="rf-f" aria-label="Show">${tab("all", "Everything", rfCount())}${
    Object.keys(RF_KINDS).map(k => tab(k, RF_KINDS[k][0], rfCount(k))).join("")}${tab("out", "Removed", d.removed.length)}</nav>`;
  if (rf.show === "out") return tabs + (d.removed.length ? `<section class="rf-s"><div class="rf-sh"><h2>Removed</h2><p>These are never used</p></div>
    <div class="rf-cs" style="margin-top:0">${d.removed.map(p => rfItem(p, "", [["return", "Put it back"], ["forever", "Delete for good"]])).join("")}</div></section>`
    : rfNone("Nothing removed", "Pictures you remove wait here until you delete them."));
  const hit = t => !q || t.name.toLowerCase().includes(q) || t.pictures.some(p => `${p.file} ${p.note}`.toLowerCase().includes(q));
  const kinds = fresh ? ["cast", "thing", "place", "look"] : Object.keys(RF_KINDS);
  const secs = kinds.filter(k => rf.show === "all" || rf.show === k).map(k => {
    const mine = d.things.filter(t => t.kind === k && (t.pictures.length || (t.open && !q)) && hit(t));
    const cards = mine.length ? mine.map(rfCard).join("") : d.stage === "not_read" && !q ? rfSlot(k) : "";
    return cards && `<section class="rf-s"><div class="rf-sh"><h2>${RF_KINDS[k][0]}</h2><p>${RF_KINDS[k][1]}${fresh && k === "look" ? ". Optional" : ""}</p></div>
      <div class="rf-g">${cards}</div></section>`;
  }).join("");
  const plain = rf.show === "all" && !q;
  const lead = !plain ? "" : d.stage === "read" ? (d.building
      ? "No pictures yet. Production Design is making them. If you have your own, add them here and shots will match yours."
      : "No pictures yet. If you have your own, add them here and shots will match yours.")
    : d.stage === "made" ? "Production Design made these. Add your own of anything you want shots to match." : "";
  return tabs + (plain ? rfDecide() : "") + (lead ? `<p class="rf-ld">${lead}</p>` : "")
    + (secs || (plain && d.decide.length ? "" : q ? rfNone("Nothing found", `No picture has “${esc(rf.q.trim())}” in its name or note.`, ["clear", "Clear the search"])
      : rfNone("No pictures yet", "Add photos, sketches or renders of your people, vehicles and places.", ["add", "Add pictures"])));
}
const rfNone = (h, p, b = null) => `<div class="rf-e"><h1>${h}</h1><p>${p}</p>${b ? `<button type="button" class="pz-b main" data-a="${b[0]}">${b[1]}</button>` : ""}</div>`;
const rfSlot = k => `<button type="button" class="rf-c" data-a="fill" data-v="${k}">${rfIcon(k)}<b>${RF_KINDS[k][0]}</b><small>${RF_KINDS[k][2]}</small></button>`;

function rfCard(t) {
  const p = t.pictures;
  if (!p.length) return `<button type="button" class="rf-c" data-a="fill" data-v="${esc(t.key)}">${rfIcon(t.kind)}<b>${esc(t.name)}</b><small>No picture yet</small></button>`;
  const loose = ["cast", "thing"].includes(t.kind) && !t.subject && rf.d.stage !== "not_read";
  return `<button type="button" class="rf-c" data-a="thing" data-v="${esc(t.key)}"><span class="rf-cp${t.key.startsWith("look:BOARD") ? " fit" : ""}"><img src="${rfImg(p[0].id)}" alt="" loading="lazy"></span>${
    p.length > 1 ? `<span class="rf-st">${p.slice(1, 5).map(x => `<span><img src="${rfImg(x.id, "thumb")}" alt="" loading="lazy"></span>`).join("")}</span>` : ""}
    <b>${esc(t.name)}</b><small>${rfS(p.length, "picture")}${t.kind === "look" ? "" : t.takes ? `, in ${rfS(t.takes, "take")}` : ", no takes yet"}</small>${
    loose ? `<small class="no">Not in the cast</small>` : ""}</button>`;
}

/* A picture and what can be done about it, for the bar and for Removed. */
const rfItem = (p, body, acts) => `<div class="rf-ci" data-item="${esc(p.id)}"><span><img src="${rfImg(p.id, "thumb")}" alt="${esc(p.name)}" loading="lazy"></span>
  <div><b>${esc(p.name)}</b>${body || `<p>${esc(p.file)}</p>`}<div class="rw">${acts.map(([a, w], i) =>
    `<button type="button" class="${i || acts.length < 2 ? "pz-t" : "pz-b"}" data-a="${a}" data-v="${esc(p.id)}" aria-label="${esc(`${w}: ${p.name}`)}">${w}</button>`).join("")}</div></div></div>`;
function rfDecide() {
  const list = [...rf.d.decide].sort((a, b) => (b.why === "unsorted") - (a.why === "unsorted"));
  if (!list.length) return "";
  return `<section class="rf-ck"><h2>${rfS(list.length, "picture")} need${list.length === 1 ? "s" : ""} a decision</h2><div class="rf-cs">${list.map(p =>
    p.why === "unsorted" ? rfItem({ ...p, name: "Not sorted yet" }, `<p>${esc(p.file)}</p><select class="pz-sel" style="margin:10px 0 0" data-i="sort" data-v="${esc(p.id)}" aria-label="What does ${esc(p.file)} show?">${rfOptions("", "What does it show?")}</select>`, [["drop", "Remove"]])
      : p.why === "twice" ? rfItem(p, "<p>This picture is here twice</p>", [["one", "Remove one"], ["both", "Keep both"]])
        : rfItem(p, "<p>Not used until you say it’s right</p>", [["use", "Use it"], ["drop", "Remove"]])).join("")}</div></section>`;
}
/* Everything a picture can show, by name, the look last. */
function rfOptions(now, first = "") {
  const all = rf.d.things.map(t => ({ v: t.key, t: `${t.kind === "look" ? "Look: " : ""}${t.name}`, look: t.kind === "look" }))
    .sort((a, b) => a.look - b.look || a.t.localeCompare(b.t));
  return (first ? `<option value="">${first}</option>` : "") + all.map(o => `<option value="${esc(o.v)}"${o.v === now ? " selected" : ""}>${esc(o.t)}</option>`).join("");
}

/* ---- one thing ---- */

function rfOne(t) {
  const ps = t.pictures, low = a => rfJoin(a.map(x => x.toLowerCase())), off = t.match.all.filter(x => !t.match.on.includes(x)), them = t.kind === "cast";
  const under = (p, i) => (t.kind === "look" ? (p.sent ? "Sent with every picture" : p.never ? "Not sent" : `Not sent. Only ${rf.d.limit} go with each`)
    : i === 0 && ps.length > 1 ? "Main picture" : p.takes ? `In ${rfS(p.takes, "take")}` : "No takes yet");
  const pd = t.kind === "look" ? [`Choose the ${t.name.toLowerCase()} itself in Production Design`, "These pictures go along with your choice there.", "Open Look"]
    : t.subject ? [`${t.name} is described in Production Design`, them ? "Who they are, their world and their traits." : "What it is, its world and its details.", "Open in Production Design"]
      : t.location ? [`${t.name} is set up in Production Design`, "What’s there, its light and its world.", "Open in Production Design"]
        : t.kind === "place" || rf.d.stage === "not_read" ? null : [`${t.name} isn’t in the cast`,
          `${ps.length > 1 ? "These pictures are" : "This picture is"} used when a panel names ${them ? "them" : "it"}. In the cast, you can describe ${them ? "them" : "it"} and choose a world too.`, "Add to the cast"];
  return `<section class="rf-cy"><div><p>Shots match ${ps.length > 1 ? "these pictures" : "this picture"} for <b>${esc(low(t.match.on))}</b>.</p>${
    off.length ? `<p>${esc(rfCap(low(off)))} ${off.length > 1 ? "come" : "comes"} from the scene.</p>` : ""}</div>
    <button type="button" class="pz-b" aria-expanded="${rf.open}" data-a="change">${rf.open ? "Done" : "Change"}</button>${
    rf.open ? `<div class="rf-tg" role="group" aria-label="What shots match">${t.match.all.map(w =>
      `<button type="button" aria-pressed="${t.match.on.includes(w)}" data-a="match" data-v="${esc(w)}">${esc(w)}</button>`).join("")}</div>` : ""}</section>
    <div class="rf-rows">${ps.map((p, i) => `<button type="button" class="rf-p${t.kind === "look" && !p.sent ? " dim" : ""}" style="flex:${p.shape} 1 ${Math.round(p.shape * 230)}px;max-width:${Math.round(p.shape * 380)}px" data-a="pic" data-p="${esc(p.id)}" data-v="${esc(p.id)}"><img src="${rfImg(p.id)}" alt="${esc(`${t.name}, picture ${i + 1}`)}" style="aspect-ratio:${p.shape}" loading="lazy"><b>${under(p, i)}</b><small>${esc(p.file)}</small></button>`).join("")}</div>${
    pd ? `<section class="rf-cy" style="margin:36px 0 0"><div><p><b>${esc(pd[0])}</b></p><p>${pd[1]}</p></div><button type="button" class="pz-b" data-a="design">${pd[2]}</button></section>` : ""}`;
}

/* ---- saying so, with a way back ---- */

function rfSay(words, undo = null, bad = false) {
  $("#rf-note")?.remove();
  clearTimeout(rf.note);
  const n = document.createElement("div");
  n.id = "rf-note"; n.className = "pz";
  n.innerHTML = `<div class="pz-note${bad ? " err" : ""}" role="status">${esc(words)}${undo ? ` <button type="button" class="pz-t">Undo</button>` : ""}</div>`;
  document.body.append(n);
  if (undo) $("button", n).onclick = async () => {
    n.remove();
    try { await undo(); await rfRefresh(); rfSay("Put back"); } catch (err) { rfSay(err.message, null, true); }
  };
  rf.note = setTimeout(() => n.remove(), undo ? 8000 : 4000);
}
const rfPost = (path, json = {}) => api(`/api/references/${path}`, { method: "POST", json });
const rfStatus = (id, status) => rfPost(`${id}/status`, { status });
/* A change, the page as it now is, then the words. */
async function rfDo(act, words, undo = null) {
  try {
    const got = await act();
    await rfRefresh();
    rfSay(typeof words === "function" ? words(got) : words, undo && (() => undo(got)));
    return got;
  } catch (err) { rfSay(err.message, null, true); throw err; }
}
const rfName = id => [...rf.d.decide, ...rf.d.removed].find(p => p.id === id)?.name
  || rf.d.things.find(t => t.pictures.some(p => p.id === id))?.name || "it";
/* Closing a window steps the address back a moment later; anything that
   changes the address waits for that. */
const rfSettled = () => new Promise(done => { const look = () => (_modalBacking ? setTimeout(look, 20) : done()); setTimeout(look, 0); });

function rfGo(key) {
  Object.assign(rf, { at: key, open: false, pic: "", cut: false });
  rfStep();
  rfDraw();
  window.scrollTo({ top: 0 });
  $("#rf .bk, #rf [data-a=add]")?.focus({ preventScroll: true });
}

function rfToDesign() {
  const t = rfThing(rf.at), back = () => { rf.want = { key: t.key }; return showView("references"); };
  if (t.kind === "look") { _pdRoute = { tab: "look", id: "", from: { label: "Reference", go: back } }; return showView("wizard"); }
  if (t.subject) return openPerson(t.subject, "Reference", back);
  if (t.location) return openLocation(t.location, { label: "Reference", go: back });
  return rfDo(() => rfPost("cast", { thing: t.key }), `${t.name} is in the cast`);
}

/* Saved one after another, so the last press is the one that stays. */
function rfMatch(word) {
  const t = rfThing(rf.at), on = t.match.all.filter(w => (w === word ? !t.match.on.includes(w) : t.match.on.includes(w)));
  if (!on.length) return rfSay("Keep at least one. Remove the pictures if it shouldn’t");
  t.match.on = on;
  rfMain();
  $(`#rf [data-a=match][data-v="${CSS.escape(word)}"]`)?.focus({ preventScroll: true });
  rf.saving = rf.saving.then(() => rfPost("match", { thing: t.key, on })).catch(async err => { await rfRefresh(); rfSay(err.message, null, true); });
}

const rfActions = {
  add: () => rfAdd(rf.at ? { key: rf.at } : {}),
  fill: v => rfAdd(RF_KINDS[v] ? { kind: v } : { key: v }),
  show: v => { Object.assign(rf, { show: v, q: "" }); rfDraw(); $(`#rf .rf-f [data-v="${v}"]`)?.focus({ preventScroll: true }); },
  clear: () => { rf.q = ""; rfDraw(); $("#rf [data-i=q]")?.focus(); },
  back: () => rfGo(""), thing: v => rfGo(v), pic: v => rfPicture(v),
  change: () => { rf.open = !rf.open; rfMain(); $("#rf [data-a=change]").focus({ preventScroll: true }); },
  match: rfMatch, design: rfToDesign,
  use: v => { const n = rfName(v); return rfDo(() => rfPost(`${v}/use`), `${n} has a new picture`, () => rfStatus(v, "PROVISIONAL")); },
  drop: v => rfDo(() => rfStatus(v, "REJECTED"), "Removed", () => rfStatus(v, "PROVISIONAL")),
  one: v => rfDo(() => rfStatus(v, "REJECTED"), "One removed", () => rfStatus(v, "APPROVED")),
  both: v => rfDo(() => rfPost("keep-both", { a: rf.d.decide.find(p => p.id === v && p.why === "twice").other, b: v }), "Both kept"),
  return: v => { const n = rfName(v); return rfDo(() => rfPost(`${v}/use`), n === "Not sorted" ? "Back, not sorted yet" : `Back under ${n}`, () => rfStatus(v, "REJECTED")); },
  forever: v => rfForever(v),
};
function rfClick(e) {
  const b = e.target.closest("[data-a]");
  if (b && !b.disabled) Promise.resolve(rfActions[b.dataset.a]?.(b.dataset.v)).catch(() => {});
}
function rfChange(e) {
  const { i, v } = e.target.dataset, key = e.target.value;
  if (i === "sort" && key) rfDo(() => rfPost(`${v}/move`, { thing: key }), `Filed under ${rfThing(key).name}`, () => rfPost(`${v}/move`, { back: true })).catch(() => {});
}

function rfForever(id) {
  const n = rfName(id), sure = "Delete this picture for good?";
  return pzWindow("delete-picture", sure, `<div class="pz-wt"><h2>${sure}</h2></div><div class="pz-wb"><p>It shows ${esc(n)}. Takes that were made with it stay as they are. This can’t be undone.</p></div>
    <div class="pz-wf"><span class="pz-sp"></span><button type="button" class="pz-b" data-shut data-first>Keep it</button><button type="button" class="pz-b main" data-f="go">Delete it</button></div>`, (box, close) => {
    $("[data-first]", box).focus();
    $("[data-f=go]", box).onclick = async () => {
      close();
      await rfSettled();
      rfDo(() => api(`/api/references/${id}`, { method: "DELETE" }), "Deleted").catch(() => {});
    };
  }, { home: "#rf [data-v=out]" });
}

/* ---- one picture ---- */

function rfPicture(id, cut = false) {
  // The page behind has the thing's address; the window's own is on top.
  Object.assign(rf, { pic: "", cut: false });
  syncUrl();
  Object.assign(rf, { pic: id, cut });
  const list = () => rfThing(rf.at)?.pictures || [];
  let box, shut, part = [.25, .2, .5, .6], shows = "";
  const now = () => list().find(p => p.id === rf.pic);
  const address = () => history.replaceState(history.state, "", modalUrl());
  const note = async () => {
    const p = now(), ta = $("textarea", box);
    if (!p || !ta || ta.value.trim() === p.note) return;
    const text = ta.value.trim();
    p.note = text;
    try { await api(`/api/references/${p.id}`, { method: "PATCH", json: { notes: text } }); }
    catch (err) { rfSay(`The note was not saved. ${err.message}`, null, true); }
  };
  const turn = async by => {
    const a = list(), i = a.findIndex(p => p.id === rf.pic);
    if (a.length < 2 || rf.cut) return;
    note();
    rf.pic = a[(i + by + a.length) % a.length].id;
    address(); draw();
  };
  const cutting = on => { rf.cut = on; part = [.25, .2, .5, .6]; shows = ""; address(); draw(); $(on ? ".rf-bx" : "[data-f=cut]", box)?.focus({ preventScroll: true }); };
  const leave = async (then = null) => { await note(); rf.cut = false; shut(); await rfSettled(); rf.pic = ""; if (then) await then(); else syncUrl(); };
  const draw = () => {
    const t = rfThing(rf.at), p = now(), a = list(), i = a.indexOf(p), look = t.kind === "look";
    const lead = look ? p.sent || p.never : i === 0;
    const added = p.added ? new Date(p.added).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" }) : "";
    const active = document.activeElement?.dataset?.f;
    $("[data-f=name]", box).textContent = t.name;
    $("[data-f=at]", box).textContent = a.length > 1 ? `Picture ${i + 1} of ${a.length}` : "";
    $(".rf-big", box).innerHTML = rf.cut ? `<div class="rf-cw"><div class="rf-cut"><img src="${rfImg(p.id)}" alt="${esc(t.name)}" draggable="false"><button type="button" class="rf-bx" aria-label="The part to cut out. Arrow keys move it, Shift and arrow keys size it"></button></div></div>`
      : `<img src="${rfImg(p.id)}" alt="${esc(t.name)}">${a.length > 1 ? `<button type="button" class="rf-ar l" data-f="prev" aria-label="Previous picture">${rfArrow("M17 9H2M8 3L2 9l6 6")}</button><button type="button" class="rf-ar r" data-f="next" aria-label="Next picture">${rfArrow("M1 9h15M10 3l6 6-6 6")}</button>` : ""}`;
    $(".rf-sd", box).innerHTML = rf.cut ? `<p>Drag on the picture to choose a part. It becomes a picture of its own, and this one stays as it is.</p>
      <label>What does the part show?<select class="pz-sel" data-f="shows">${rfOptions(shows, "Choose")}</select></label>
      <div class="rf-ac"><button type="button" class="pz-b main" data-f="save"${shows ? "" : " disabled"}>Save the part</button><button type="button" class="pz-b" data-f="stop">Cancel</button></div><p data-f="why">${shows ? "" : "Say what it shows to save it."}</p>`
      : `<label>It shows<select class="pz-sel" data-f="move">${rfOptions(t.key)}</select></label>${
        p.also ? `<div class="rf-tw"><p>The same picture is also under ${esc(p.also.name)}.</p><button type="button" class="pz-t" data-f="also">See ${esc(p.also.name)}</button></div>` : ""}
      <div class="rf-ac">${!lead && (look || a.length > 1) ? `<button type="button" class="pz-b" data-f="main">${look ? "Send this one" : "Make it the main picture"}</button>` : ""}<button type="button" class="pz-b" data-f="cut">Cut out a part</button><button type="button" class="pz-b" data-f="remove">Remove</button></div>
      <dl><dt>Copied in</dt><dd>${rfTakes(p.takes)}${look && !p.sent ? ", not sent now" : ""}</dd><dt>Added</dt><dd>${added}</dd><dt>From</dt><dd>${esc(p.file)}</dd></dl>
      <label>Note to yourself<textarea class="pz-ta" data-f="note">${esc(p.note)}</textarea></label>`;
    if (rf.cut) rfCutter(box, part);
    if (active && $(`[data-f="${active}"]`, box)) $(`[data-f="${active}"]`, box).focus({ preventScroll: true });
    else if (!box.contains(document.activeElement)) $("[data-f=close]", box).focus({ preventScroll: true });
  };
  const again = async () => { await rfLoad(); if (rfHost()) rfMain(); };
  const acts = {
    prev: () => turn(-1), next: () => turn(1), cut: () => cutting(true), stop: () => cutting(false),
    close: () => leave(), also: () => { const k = now().also.key; return leave(() => rfGo(k)); },
    remove: async () => {
      const p = now(), t = rfThing(rf.at), last = list().length < 2;
      await leave(async () => {
        if (last) { rf.at = ""; rfStep(); }
        await rfDo(() => rfStatus(p.id, "REJECTED"), `Removed from ${t.name}`, () => rfPost(`${p.id}/use`));
      });
    },
    main: async () => {
      const p = now(), t = rfThing(rf.at), was = list()[0]?.id, got = await rfPost(`${p.id}/main`);
      await again(); draw();
      if (t.kind === "look") rfSay(`Sent with every picture${got.instead_of ? `, in place of ${got.instead_of}` : ""}`,
        async () => { await rfPost("sent", { ids: got.was }); if (box.isConnected) { await again(); draw(); } });
      else rfSay(`Main picture of ${t.name}`, async () => { await rfPost(`${was}/main`); if (box.isConnected) { await again(); draw(); } });
    },
    save: async b => {
      b.disabled = true;
      const p = now(), [x, y, w, h] = part, key = shows;
      try { await rfPost("crop", { source: { type: "reference", id: p.id }, rect: { x, y, w, h }, thing: key }); }
      catch (err) { b.disabled = false; $("[data-f=why]", box).textContent = err.message; return; }
      await leave(async () => { await rfLoad(); rfGo(key); rfSay(`Saved under ${rfThing(key).name}`); });
    },
  };
  return pzWindow("picture", "Picture", `<div class="pz-wt"><h2 data-f="name"></h2><span class="pz-dim" data-f="at"></span><span class="pz-sp"></span><button type="button" class="pz-b" data-f="close">Close</button></div>
    <div class="rf-wb"><div class="rf-big"></div><div class="rf-sd"></div></div>`, (b, close) => {
    box = b; shut = close;
    box.addEventListener("click", e => { const x = e.target.closest("button[data-f]"); if (x && !x.disabled) Promise.resolve(acts[x.dataset.f]?.(x)).catch(err => rfSay(err.message, null, true)); });
    box.addEventListener("change", async e => {
      const f = e.target.dataset.f, key = e.target.value;
      if (f === "note") note();
      if (f === "shows") { shows = key; $("[data-f=save]", box).disabled = !key; $("[data-f=why]", box).textContent = key ? "" : "Say what it shows to save it."; }
      if (f !== "move") return;
      const p = now(), from = rf.at;
      try { await rfPost(`${p.id}/move`, { thing: key }); } catch (err) { draw(); return rfSay(err.message, null, true); }
      await rfLoad();
      rf.at = key;
      draw(); rfDraw();
      rfSay(`Moved to ${rfThing(key).name}`, async () => {
        await rfPost(`${p.id}/move`, { back: true });
        await rfLoad();
        rf.at = from;
        if (box.isConnected) { address(); draw(); }
      });
    });
    box.addEventListener("keydown", e => {
      if (rf.cut || /^(TEXTAREA|SELECT|INPUT)$/.test(e.target.tagName) || !/^Arrow(Left|Right)$/.test(e.key)) return;
      e.preventDefault(); turn(e.key === "ArrowRight" ? 1 : -1);
    });
    draw();
    $("[data-f=close]", box).focus();
  }, { size: "rf-w", home: `#rf [data-p="${id}"]`, mayClose: () => {
    // Escape leaves the cutting first, then the window.
    if (rf.cut) { cutting(false); return false; }
    note();
    return true;
  } }).then(async () => {
    await rfSettled();
    if (!rf.pic) return;
    Object.assign(rf, { pic: "", cut: false });
    if (rfHost()) syncUrl();
  });
}
/* Drag to draw a box, drag the box to move it, or use the arrow keys. */
function rfCutter(box, part) {
  const el = $(".rf-cut", box), bx = $(".rf-bx", box), unit = v => Math.max(0, Math.min(1, v));
  const show = () => { bx.style.cssText = `left:${part[0] * 100}%;top:${part[1] * 100}%;width:${part[2] * 100}%;height:${part[3] * 100}%`; };
  const at = e => { const r = el.getBoundingClientRect(); return [unit((e.clientX - r.left) / r.width), unit((e.clientY - r.top) / r.height)]; };
  let from = null, was = null;
  el.addEventListener("pointerdown", e => {
    if (e.button) return;
    e.preventDefault(); bx.focus({ preventScroll: true });
    el.setPointerCapture(e.pointerId);
    from = at(e); was = e.target === bx ? [...part] : null;
  });
  el.addEventListener("pointermove", e => {
    if (!from) return;
    const [x, y] = at(e);
    if (was) { part[0] = Math.max(0, Math.min(1 - part[2], was[0] + x - from[0])); part[1] = Math.max(0, Math.min(1 - part[3], was[1] + y - from[1])); }
    else {
      const w = Math.max(.03, Math.abs(x - from[0])), h = Math.max(.03, Math.abs(y - from[1]));
      part.splice(0, 4, Math.min(from[0], x, 1 - w), Math.min(from[1], y, 1 - h), w, h);
    }
    show();
  });
  for (const up of ["pointerup", "pointercancel"]) el.addEventListener(up, () => { from = null; });
  bx.addEventListener("keydown", e => {
    const d = { ArrowLeft: [-.02, 0], ArrowRight: [.02, 0], ArrowUp: [0, -.02], ArrowDown: [0, .02] }[e.key];
    if (!d) return;
    e.preventDefault(); e.stopPropagation();
    const [x, y, w, h] = part;
    if (e.shiftKey) { part[2] = Math.max(.04, Math.min(1 - x, w + d[0])); part[3] = Math.max(.04, Math.min(1 - y, h + d[1])); }
    else { part[0] = Math.max(0, Math.min(1 - w, x + d[0])); part[1] = Math.max(0, Math.min(1 - h, y + d[1])); }
    show();
  });
  show();
}

/* ---- adding pictures ---- */

/* What a file shows, from its name. Nothing when the name is not sure. */
function rfGuess(file) {
  const words = s => s.toLowerCase().replace(/\.[^.]+$/, "").replace(/['’]s\b/g, "").split(/[^a-z0-9]+/).filter(Boolean);
  const said = new Set(words(file)), all = rf.d.things.filter(t => t.kind !== "look").map(t => ({ t, w: words(t.name) }));
  const shared = w => all.filter(x => x.t.kind === "cast" && x.w[0] === w).length > 1;
  const hits = all.map(x => ({ ...x, n: x.w.filter(w => said.has(w)).length })).filter(x => x.n
    && (x.n === x.w.length || x.n > 1 && x.n * 2 > x.w.length || x.t.kind === "cast" && said.has(x.w[0]) && !shared(x.w[0])));
  const best = Math.max(0, ...hits.map(x => x.n)), top = hits.filter(x => x.n === best);
  return top.length === 1 ? top[0].t.key : top.find(x => x.t.pictures.length && top.every(y => y === x || !y.t.pictures.length))?.t.key || "";
}

/* `key` is the thing they belong to, `kind` the section it was opened from,
   `name` something with no picture yet. From another screen, `onDone` gets
   the control back once they are in. */
async function rfAdd({ key = "", kind = "", name = "", onDone = null } = {}) {
  if (!rf.d || onDone) await rfLoad();
  const to = key && rfThing(key), title = to ? `Add pictures of ${to.name}` : name ? `Add pictures of ${name}` : kind ? `Add pictures: ${RF_KINDS[kind][0].toLowerCase()}` : "Add pictures";
  let files = [], busy = false, done = 0, box, shut, n = 0;
  const good = () => files.filter(f => !f.bad);
  const first = f => {
    const guess = rfGuess(f.name);
    if (to) return { t: rf.at ? guess || key : key };
    if (name) return { t: "new", nn: name, nk: "thing" };
    if (kind === "look") return { t: "look:CINEMATOGRAPHY_STYLE" };
    if (guess || rf.d.stage !== "not_read") return { t: guess };
    const word = f.name.replace(/\.[^.]+$/, "").split(/[_.\s-]/)[0];
    return { t: "new", nn: /[a-z]{2}/i.test(word) && !/^(img|dsc|image|photo|screenshot|pxl)\d*$/i.test(word) ? rfCap(word) : "", nk: kind || "thing" };
  };
  const take = async list => {
    const got = [...list].map(file => ({ id: ++n, file, name: file.name, url: URL.createObjectURL(file), nn: "", nk: kind && kind !== "look" ? kind : "thing", ...first(file) }));
    await Promise.all(got.map(async f => { try { const im = new Image(); im.src = f.url; await im.decode(); } catch { f.bad = true; } }));
    files.push(...got);
    if (box.isConnected) draw();
  };
  const choose = () => {
    const i = document.createElement("input");
    Object.assign(i, { type: "file", multiple: true, accept: "image/*" });
    i.onchange = () => take(i.files);
    i.click();
  };
  const foot = () => {
    const ok = good(), un = ok.filter(f => !f.t), bare = ok.some(f => f.t === "new" && !f.nn.trim());
    $(".pz-wf", box).hidden = !files.length;
    $("[data-f=why]", box).textContent = busy ? "" : bare ? "Name the new thing first." : un.length === 1 ? "1 isn’t sorted. It won’t be used until it is."
      : un.length ? `${un.length} aren’t sorted. They won’t be used until they are.` : "";
    const go = $("[data-f=go]", box);
    go.disabled = busy || !ok.length || bare;
    go.textContent = busy ? `Adding ${done + 1} of ${ok.length}` : ok.length ? `Add ${rfS(ok.length, "picture")}` : "Add pictures";
  };
  const draw = () => {
    $(".pz-wb", box).innerHTML = !files.length ? `<div class="rf-dz"><h2>Drop pictures here</h2><p>As many as you like. PNG, JPG or WebP.</p><button type="button" class="pz-b main" data-f="choose">Choose files</button></div>`
      : `<p>What does each one show? It’s used in the shots that person, thing or location is in.</p><div class="rf-fs">${files.map(f => `<div class="rf-fi${f.bad ? " bad" : ""}" data-id="${f.id}"><span>${f.bad ? "" : `<img src="${f.url}" alt="">`}</span><div><p>${
        esc(f.name)}${f.bad ? " can’t be used. Save it as PNG, JPG or WebP." : ""}</p>${f.bad ? "" : `<select class="pz-sel" data-i="t" aria-label="What does ${esc(f.name)} show?">${rfOptions(f.t)}<option value="new"${f.t === "new" ? " selected" : ""}>Something new…</option><option value=""${f.t ? "" : " selected"}>I’ll sort it later</option></select>${
        f.t === "new" ? `<div class="nw"><input class="pz-in" data-i="nn" placeholder="Its name" aria-label="Its name" value="${esc(f.nn)}"><select class="pz-sel" data-i="nk" aria-label="What kind of thing it is">${[["cast", "Person"], ["thing", "Vehicle or prop"], ["place", "Location"]].map(([v, w]) => `<option value="${v}"${f.nk === v ? " selected" : ""}>${w}</option>`).join("")}</select></div>` : ""}`}</div>
        <button type="button" class="pz-t" data-f="off" aria-label="Take off ${esc(f.name)}">Take off</button></div>`).join("")}</div>`;
    foot();
  };
  const send = async () => {
    busy = true; done = 0; foot();
    let last = null, worked = 0;
    for (const f of good()) {
      const fd = new FormData();
      fd.append("file", f.file);
      if (f.t === "new") { fd.append("name", f.nn.trim()); fd.append("kind", f.nk); } else fd.append("thing", f.t);
      try { last = await api("/api/references", { method: "POST", body: fd }); f.in = true; worked++; }
      catch (err) { if (err.status === 422) f.bad = true; else { rfSay(`${f.name} was not added. ${err.message}`, null, true); break; } }
      done++;
      if (box.isConnected) foot();
    }
    busy = false;
    files = files.filter(f => !f.in);
    if (worked && onDone) onDone(last); else if (worked) await rfLoad();
    const over = !files.length || files.every(f => f.bad && f.known);
    if (over) { shut(); await rfSettled(); } else { files.forEach(f => { f.known = f.bad; }); draw(); }
    if (!worked) return;
    if (!onDone && rfHost()) {
      if (!rf.at) Object.assign(rf, { show: "all", q: "" });
      if (over) { rfDraw(); if (!rf.at) window.scrollTo({ top: 0 }); } else rfMain();
    }
    rfSay(`${rfS(worked, "picture")} added`);
  };
  return pzWindow("add", title, `<div class="pz-wt"><h2>${esc(title)}</h2><span class="pz-sp"></span><button type="button" class="pz-b" data-shut>Close</button></div><div class="pz-wb"></div>
    <div class="pz-wf"><p class="pz-dim" data-f="why" role="status"></p><span class="pz-sp"></span><button type="button" class="pz-b main" data-f="go"></button></div>`, (b, close) => {
    box = b; shut = close;
    const line = e => files.find(f => f.id === +e.target.closest("[data-id]")?.dataset.id);
    box.addEventListener("click", e => {
      const f = e.target.closest("button")?.dataset.f;
      if (busy) return;
      if (f === "choose") choose();
      if (f === "go") send();
      if (f === "off") { files = files.filter(x => x !== line(e)); draw(); ($("[data-f=off]", box) || $("[data-f=choose]", box)).focus(); }
    });
    box.addEventListener("input", e => { if (e.target.dataset.i === "nn") { line(e).nn = e.target.value; foot(); } });
    box.addEventListener("change", e => {
      const i = e.target.dataset.i, f = line(e);
      if (i === "nk") f.nk = e.target.value;
      if (i !== "t") return;
      f.t = e.target.value; draw();
      $(`[data-id="${f.id}"] ${f.t === "new" ? "[data-i=nn]" : "[data-i=t]"}`, box).focus();
    });
    const ov = box.closest(".modal-scrim"), over = on => $(".rf-dz", box)?.classList.toggle("on", on);
    ov.addEventListener("dragover", e => { e.preventDefault(); over(true); });
    ov.addEventListener("dragleave", e => { if (!ov.contains(e.relatedTarget)) over(false); });
    ov.addEventListener("drop", e => { e.preventDefault(); over(false); if (!busy) take(e.dataTransfer.files); });
    draw();
    $("[data-shut]", box).focus();
  }, { size: "rf-aw", home: "#rf [data-a=add]", mayClose: () => { if (busy) rfSay("Your pictures are still going in"); return !busy; } })
    .then(() => files.forEach(f => URL.revokeObjectURL(f.url)));
}
