/* Stage 01, Screenplay (2026-12-30): the page is the script. A strip with a
   bar for every scene, the pages themselves, and a list to find a way
   around them. The read runs on the server (app/the_read.py); the show here
   is measured from the script, and says nothing about how far the read is.
   Loaded before app.js; $, $$, esc, api and the rest are its globals. */

const SY_WALK = 10;                 // seconds, for a script of any length
const SY_TYPES = ".pdf,.fdx,.txt,.fountain,.html,.htm";
const sy = { of: "", s: null, d: null, doc: null, n: 0, tab: "s", cur: 0, who: "", loc: "", q: "",
  bad: "", busy: false, drop: false, at: 0, show: null, timer: 0, fresh: false, went: null, url: 0, lock: 0 };
const syHost = () => $("#sy");
const syS = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;
const syName = k => sy.d.names[k] || k;
const syStem = f => f.replace(/\.[^.]+$/, "");
const syClock = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
const syStill = () => matchMedia("(prefers-reduced-motion:reduce)").matches;
const syArrow = d => `<svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="${d}"></path></svg>`;
const syB = (a, t, { v = "", c = "", off = false, label = "" } = {}) =>
  `<button type="button" class="pz-b ${c}" data-a="${a}" data-v="${esc(v)}"${off ? " disabled" : ""}${label ? ` aria-label="${esc(label)}"` : ""}>${t}</button>`;
const syT = (a, t, { v = "", c = "", label = "" } = {}) =>
  `<button type="button" class="pz-t ${c}" data-a="${a}" data-v="${esc(v)}"${label ? ` aria-label="${esc(label)}"` : ""}>${t}</button>`;
const syPeople = a => (a.length < 2 ? a.join("") : `${a.slice(0, -1).join(", ")} and ${a[a.length - 1]}`);
const noPicture = s => `${syPeople(s.faceless.map(x => x.name))} ${s.faceless.length === 1 ? "has" : "have"} no picture`;

/* ---- addresses: ?scene=83, ?cast=CHARLIE, ?location=GT40, ?q=warp+drive ---- */

const SY_KEYS = ["cast", "location", "q", "scene"];
function syRouteFrom(search) {
  const p = new URLSearchParams(search), at = parseInt(p.get("scene"), 10);
  Object.assign(sy, { who: p.get("cast") || "", loc: p.get("location") || "", q: p.get("q") || "",
    went: at > 0 ? at - 1 : null });
  if (sy.q) sy.tab = "s"; else if (sy.who) sy.tab = "c"; else if (sy.loc) sy.tab = "l";
}
const syQuery = () => [["cast", sy.who], ["location", sy.loc], ["q", sy.q.trim()],
  ["scene", !sy.who && !sy.loc && !sy.q.trim() && sy.cur ? String(sy.cur + 1) : ""]].filter(x => x[1]);
// Scrolling moves the scene many times a second; the address follows once.
function syUrl() {
  clearTimeout(sy.url);
  sy.url = setTimeout(() => { if (activeView === "screenplay" && !_modals.length) syncUrl(); }, 400);
}

/* ---- the script, once for each draft ---- */

function syRead(d) {
  const { pages, flat } = scriptPages(d), n = d.scenes.length, len = flat.map(t => t.length);
  const name = s => syName(s.location), count = list => {
    const c = {};
    list.forEach(ks => ks.forEach(k => { c[k] = (c[k] || 0) + 1; }));
    return c;
  };
  // An uneven pace, the same every time, that always takes ten seconds.
  let r = 7, t = 0;
  const steps = len.map(() => { r = (r * 16807) % 2147483647; return (t += .55 + (r % 1000) / 1000 * .9); });
  const cast = count(d.scenes.map(s => s.speakers)), places = count(d.scenes.map(s => [s.location]));
  const rank = c => Object.keys(c).sort((a, b) => c[b] - c[a] || a.localeCompare(b));
  sy.n = n;
  sy.doc = { pages, flat, low: flat.map(x => x.toLowerCase()), len, name,
    out: d.scenes.map(s => s.int_ext === "EXT"),
    tall: len.map(x => Math.round(Math.min(100, 14 + 86 * Math.sqrt(x / 2600)))),
    pace: steps.map(x => x / (t || 1)), cast, places, people: rank(cast), where: rank(places) };
}

async function sySync(whole = true) {
  const [s, d] = await Promise.all([api("/api/screenplay"), whole ? api("/api/screenplay/scenes") : sy.d]);
  const other = sy.of !== `${tabProduction}/${s.sha}`;
  Object.assign(sy, { s, d, of: `${tabProduction}/${s.sha}` });
  if (whole) syRead(d);
  return other;
}

async function renderScreenplay() {
  const was = sy.of, other = await sySync();
  if (activeView !== "screenplay") return;
  if (other && was) Object.assign(sy, { who: "", loc: "", q: "", tab: "s", cur: 0, bad: "" });
  if (sy.who && !sy.doc.cast[sy.who]) sy.who = "";
  if (sy.loc && !sy.doc.places[sy.loc]) sy.loc = "";
  if (sy.went !== null) sy.cur = sy.went;
  sy.cur = Math.max(0, Math.min(sy.n - 1, sy.cur));
  $("#main").innerHTML = `<section class="view pz sy" id="sy"></section>`;
  const host = syHost();
  host.addEventListener("click", syClick);
  host.addEventListener("input", syInput);
  host.addEventListener("dragover", e => { e.preventDefault(); if (syMode() === "first" && !sy.drop) { sy.drop = true; syPile(); } });
  host.addEventListener("dragleave", e => { if (!host.contains(e.relatedTarget)) { sy.drop = false; syPile(); } });
  host.addEventListener("drop", e => {
    e.preventDefault(); sy.drop = false; syPile();
    const f = e.dataTransfer.files[0];
    if (f && syMode() === "first" && sy.s.can_add) syUpload(f);
  });
  Object.assign(MODAL_OPENERS, { replace: syReplace, gone: syGone, documents: syDocs });
  if (sy.s.read.state === "running") readWatch(sy.s.read);
  syDraw();
  // Where it was: a filter's first scene, or the scene in the address.
  if (syMode() === "ok" && sy.n) {
    const hits = syHits();
    syGo(syOn() && hits.length && (sy.went === null && !hits.includes(sy.cur)) ? hits[0] : sy.cur);
  }
  sy.went = null;
}

/* What the page is: the first visit, the read, or the script. */
function syMode() {
  if (sy.show) return "read";
  if (!sy.s.file || sy.bad || sy.s.ask) return "first";
  return "ok";
}

function syDraw() {
  const host = syHost();
  if (!host || !sy.s) return;
  clearTimeout(sy.timer);
  const mode = syMode(), on = document.activeElement, key = host.contains(on) && [on.dataset.a, on.dataset.v];
  host.innerHTML = mode === "first" ? syFirst() : syBar(mode) + syFilm(mode) + (mode === "read" ? syReading() : syScript());
  if (mode === "read") { scrollTo({ top: 0 }); syTick(true); return; }
  if (mode === "ok") { sySize(); syList(); syMark(); syStrip(); syWatchReel(); }
  if (key?.[0]) $$(`[data-a="${key[0]}"]`, host).find(x => x.dataset.v === key[1])?.focus({ preventScroll: true });
}

/* ---- the first visit ---- */

function syFirst() {
  const s = sy.s, ask = !sy.bad && s.file, say = sy.bad ? sy.bad : ask ? s.file : "";
  const models = `<div class="sy-nt"><div><b>${s.keys_off ? "Keys are off on this server" : esc(s.model_why && !s.model_why.startsWith("No text model") ? s.model_why : "Connect a model first")}</b><p>${
    s.keys_off ? "Start it with .\\dev.bat --keys to use them." : "The screenplay can’t be read without one."}</p></div>${syB("settings", "Open Settings", { c: "main" })}</div>`;
  const pages = sy.d.paged && sy.d.pages.length ? syS(sy.d.pages.length, "page") : "";
  return `<div class="sy-first"><div class="sy-pile${say ? " set" : ""}" data-f="pile"><span></span><span></span><span class="top"><b>${
      esc(say ? syStem(say).replace(/_+/g, " ") : "Drop it here")}</b><span>${sy.bad ? "no scenes" : ask ? pages : ""}</span></span></div>
    <div class="sy-fm">${sy.bad ? `<h1>No scenes found in this file</h1>
      <p>There is no scene heading in it, such as INT. SHACK – DAY. A scanned PDF is only pictures of pages, so there is no text to read.</p>
      <p>Export it again from your writing app, as a PDF or Final Draft file.</p>${syB("choose", sy.busy ? "Opening the file" : "Choose another file", { c: "main", off: sy.busy })}`
    : ask ? `<h1>When and where?</h1><p>Every picture is drawn for this time and place, so say it before the read starts.</p>
      <label>When is it set?<input class="pz-in" type="text" data-i="when" value="${esc(s.when)}" placeholder="200 years from now"></label>
      <label>Where is it set?<input class="pz-in" type="text" data-i="where" value="${esc(s.where)}" placeholder="Earth after the fall, and deep space"></label>
      ${s.can_read ? "" : models}<div class="row">${syB("read", "Read the screenplay", { c: "main", off: true })}${syT("choose", "Choose another file")}</div><p data-f="cost"></p>`
    : `<h1>Start with your screenplay</h1><p><span class="dk">Drop it on the page, or choose the file. </span>PDF, Final Draft, Fountain, text and HTML all work.</p>${
      s.can_add ? syB("choose", sy.busy ? "Opening the file" : "Choose a file", { c: "main", off: sy.busy }) : models}`}</div></div>`;
}
function syPile() {
  const p = $("[data-f=pile]", syHost());
  if (!p) return;
  p.classList.toggle("over", sy.drop);
  if (!sy.bad && !sy.s.file) $("b", p).textContent = sy.drop ? "Let go" : "Drop it here";
}
function syReady() {
  const v = i => $(`#sy [data-i="${i}"]`)?.value.trim(), go = $("#sy [data-a=read]");
  if (!go) return;
  const full = !!(v("when") && v("where"));
  go.disabled = !full || !sy.s.can_read || sy.busy;
  $("#sy [data-f=cost]").textContent = !sy.s.can_read ? "" : !full ? "Fill in both to start."
    : "The screenplay is read first. Then your look, worlds, cast and locations are made, which can take up to an hour. It’s charged to the account you connected.";
}

function syPickFile(then) {
  const i = document.createElement("input");
  Object.assign(i, { type: "file", accept: SY_TYPES });
  i.onchange = () => i.files.length && then(i.files[0]);
  i.click();
}
/* Saving the file spends nothing. One with no scenes is refused, and what
   was there stays. True once it is in. */
async function sySend(file) {
  const fd = new FormData();
  fd.append("file", file);
  return api("/api/screenplay", { method: "POST", body: fd });
}
const syNoScenes = err => /^No scenes found/.test(err.message);
async function syUpload(file) {
  sy.busy = true; syDraw();
  try { await sySend(file); sy.bad = ""; sy.cur = 0; }
  catch (err) { if (syNoScenes(err)) sy.bad = file.name; else oops(err, "The screenplay wasn’t added"); }
  sy.busy = false;
  if (activeView !== "screenplay") return showView("screenplay");
  await renderScreenplay();
  updateBand();
  $("#sy [data-i=when]")?.focus({ preventScroll: true });
}

/* ---- the bar and the strip ---- */

function syBar(mode) {
  const s = sy.s, r = mode === "read";
  const d = new Date(s.added), when = isNaN(d) ? "" : d.toLocaleDateString("en-US", { month: "long", day: "numeric",
    ...(d.getFullYear() === new Date().getFullYear() ? {} : { year: "numeric" }) });
  const facts = [sy.d.paged ? syS(sy.d.pages.length, "page") : "", when ? `added ${when}` : ""].filter(Boolean).join(", ");
  return `<div class="pz-bar sy-bar"><h2 data-f="title">${r ? "Reading your screenplay" : esc(syStem(s.file))}</h2><span class="dimt">${
    r ? esc(s.file) : esc(facts)}</span><span data-f="gone">${r ? "" : syGoneLink()}</span><span class="pz-sp"></span>${r ? `<span class="sy-clock" aria-label="Time so far"></span>`
    : syB("file", /\.pdf$/i.test(s.file) ? "Open the PDF" : "Open the file") + syB("replace", "Replace")}</div>`;
}
const syGoneLink = () => sy.s?.gone && uiGet("goneSeen", "") === sy.s.sha
  ? syT("gone", `${syS(sy.s.gone, "line")} ${sy.s.gone === 1 ? "is" : "are"} gone`) : "";
const syBarAt = (i, h) => `M${i * 10 + 1} 100V${100 - (h || sy.doc.tall[i])}h8V100z`;
function syFilm(mode) {
  const n = sy.n || 1, any = sy.d.scenes.some(s => s.spec_id);
  return `<div class="sy-film"><div class="sy-acts" aria-hidden="true">${sy.d.acts.map(a =>
      `<span class="act" style="left:${(a.start / n * 100).toFixed(2)}%">Act ${a.n}</span>`).join("")}</div>
    <div class="sy-st"><svg viewBox="0 0 ${n * 10} 100" preserveAspectRatio="none" aria-hidden="true">${
      ["no", "ex", "in", "hit", "bdn", "cur"].map(c => `<path class="${c}"></path>`).join("")}</svg>${
      mode === "ok" ? `<input type="range" min="0" max="${n - 1}" value="${sy.cur}" data-i="strip" aria-label="Scene">` : ""}</div>
    <div class="sy-cap"><p><span data-f="capn"></span> <span class="cour" data-f="caph"></span></p><span class="pz-sp"></span>
      <div class="sy-chip" data-f="chip" role="status" hidden></div>
      <span class="k" data-f="key"><span><i></i>Inside</span><span><i class="e"></i>Outside</span>${
        mode === "ok" && any ? `<span><i class="b"></i>Has a breakdown</span>` : ""}</span></div></div>`;
}
/* `done`: how many scenes are read so far. Nothing is dimmed when it is all. */
function syStrip(done = sy.n, cur = sy.cur) {
  const host = syHost(), doc = sy.doc, p = { no: "", ex: "", in: "", hit: "", bdn: "", cur: "" };
  if (!host || !sy.n) return;
  const read = !!sy.show, hits = !read && syOn() ? new Set(syHits()) : null;
  for (let i = 0; i < sy.n; i++) {
    p[read && i > done ? "no" : hits ? (hits.has(i) ? "hit" : "no") : doc.out[i] ? "ex" : "in"] += syBarAt(i);
    if (!read && sy.d.scenes[i].spec_id) p.bdn += `M${i * 10 + 1} 100v-8h8v8z`;
  }
  p.cur = syBarAt(cur, Math.max(30, doc.tall[cur]));
  for (const c in p) $(`.sy-st .${c}`, host).setAttribute("d", p[c]);
  syCap(cur);
}
function syCap(cur) {
  const host = syHost(), head = sy.d.scenes[cur]?.heading || "";
  $("[data-f=capn]", host).textContent = `Scene ${cur + 1}`;
  $("[data-f=caph]", host).textContent = head;
  const range = $("[data-i=strip]", host);
  if (range) { range.value = cur; range.setAttribute("aria-valuetext", `Scene ${cur + 1}, ${head}`); }
}

/* ---- the read ---- */

function syReading() {
  return `<div class="sy-m"><div class="sy-rd"><div class="sy-pg" aria-hidden="true"></div><div>
    <div class="sy-num"><div><b data-f="ns">0</b><span>scenes</span></div><div><b data-f="nc">0</b><span>speaking parts</span></div><div><b data-f="nl">0</b><span>locations</span></div></div>
    <div data-f="turn"></div></div></div></div>`;
}
const SY_AI = [["Worlds", "Which people and places share a look"], ["Cast", "Who and what needs its own picture"],
  ["Locations", "What each place is like"], ["Open questions", "What the script leaves open"]];
const syTally = (list, n) => { const c = {}; for (let i = 0; i < n; i++) list(sy.d.scenes[i]).forEach(k => { c[k] = (c[k] || 0) + 1; }); return c; };

/* One step of the show. How far the walk is comes from the time that has
   passed, so a tab left behind, or a reload, picks it up where it should be. */
function syTick(first = false) {
  clearTimeout(sy.timer);
  const host = syHost(), w = sy.show, doc = sy.doc;
  if (!host || !w || activeView !== "screenplay") return;
  const sec = (Date.now() - w.t0) / 1000, now = Date.now(), t = sec / SY_WALK;
  let at = doc.pace.findIndex(x => x > t);
  if (at < 0) at = sy.n;
  const walked = at >= sy.n;
  if (walked && (w.done || w.preview)) return syFinish();
  $(".sy-clock", host).textContent = syClock(sec);
  if (first || walked !== w.walked) {
    w.walked = walked; w.last = 0;
    const turn = $("[data-f=turn]", host);
    $("[data-f=title]", host).textContent = walked ? "Finding the story and cast" : "Reading your screenplay";
    $(".sy-st", host).classList.toggle("busy", walked);
    turn.innerHTML = walked ? `<ul class="sy-th" role="status">${SY_AI.map(([b, x]) => `<li><i></i><div><b>${b}</b><span>${x}</span></div></li>`).join("")}</ul>
      <p class="sy-ft">${sy.d.paged ? `All ${syS(sy.d.pages.length, "page")} are` : "All of it is"} read at once, so there’s no progress to show. You can leave this page.</p>`
      : `<div class="sy-rc">${doc.people.slice(0, 12).map(k => `<div class="sy-rw" data-k="${esc(k)}"><b>${esc(syName(k))}</b><i></i><span></span></div>`).join("")}</div><p class="sy-ft" data-f="fact"></p>`;
  }
  const turned = now - (w.last || 0) > (walked ? 4200 : syStill() ? 2600 : 820);
  if (turned) {
    w.last = now;
    w.shot = walked ? ((w.shot || 0) * 7 + 41) % sy.n : Math.min(sy.n - 1, at);
    syPaper(w.shot, walked);
  }
  if (!walked || first || turned) syStrip(walked ? sy.n : at, walked ? w.shot : Math.min(sy.n - 1, at));
  if (!walked || first || w.at !== at) {
    w.at = at;
    const seen = syTally(s => s.speakers, at), spots = syTally(s => [s.location], at);
    $("[data-f=ns]", host).textContent = at;
    $("[data-f=nc]", host).textContent = Object.keys(seen).length;
    $("[data-f=nl]", host).textContent = Object.keys(spots).length;
    if (!walked) { syRace(seen); $("[data-f=fact]", host).textContent = syFact(at, seen, spots, Math.floor(sec / 2.5) % 4); }
  }
  sy.timer = setTimeout(syTick, walked ? 250 : 90);
}
function syRace(seen) {
  const order = sy.doc.people.slice(0, 12).filter(k => seen[k]).sort((a, b) => seen[b] - seen[a]);
  const most = Math.max(6, seen[order[0]] || 0);
  $$("#sy .sy-rw").forEach(row => {
    const r = order.indexOf(row.dataset.k), n = seen[row.dataset.k] || 0;
    row.style.transform = `translateY(${r < 0 ? 340 : r * 39}px)`;
    row.style.opacity = r >= 0 && r < 8 ? 1 : 0;
    $("i", row).style.width = `${(n / most * 100).toFixed(1)}%`;
    $("span", row).textContent = n;
  });
}
/* Measured, every one. */
function syFact(n, seen, spots, which) {
  if (n < 3) return "";
  const top = c => Object.keys(c).sort((a, b) => c[b] - c[a])[0], out = sy.doc.out.slice(0, n).filter(Boolean).length;
  const who = top(seen), place = top(spots);
  if (which === 0 && who) return `${syName(who)} speaks in ${seen[who]} of the first ${n} scenes.`;
  if (which === 2 && spots[place] > 1) return `The story keeps returning to ${syName(place)}: ${syS(spots[place], "scene")}.`;
  if (which === 3) {
    const k = sy.doc.len.slice(0, n).reduce((b, x, i, a) => (x > a[b] ? i : b), 0), s = sy.d.scenes[k];
    return `Longest scene so far: ${sy.doc.name(s)}${sy.d.paged ? `, page ${s.page}` : ""}.`;
  }
  return `${syS(out, "scene")} outside so far, ${n - out} inside.`;
}
// The real page, from this scene's heading down.
function syPaper(i, slow) {
  const box = $("#sy .sy-pg"), k = sy.doc.pages.findIndex(p => p.blocks.some(b => b.kind === "heading" && b.scene === i));
  if (!box || k < 0) return;
  const p = sy.doc.pages[k], from = p.blocks.findIndex(b => b.kind === "heading" && b.scene === i);
  const lines = p.blocks.slice(from).concat(sy.doc.pages[k + 1]?.blocks || []).slice(0, 30);
  box.innerHTML = `<div class="sy-sh ${i % 2 ? "a" : "b"}${slow ? " slow" : ""}">${sy.d.paged ? `<span class="pn">${p.n}.</span>` : ""}${syLines(lines)}</div>`;
}

function syFinish() {
  const w = sy.show;
  sy.show = null; sy.fresh = !w.preview;
  Object.assign(sy, { cur: 0, who: "", loc: "", q: "", tab: "s" });
  sySync().then(() => {
    if (activeView !== "screenplay" || !syHost()) return;
    syDraw();
    syncUrl();
  }).catch(err => oops(err, "The screenplay didn’t load"));
}

/* The read, watched from any page. The Screenplay page shows it; the header
   and Production Design are told when it is over. */
let _reading = 0;
function readWatch(now = null, { say = "" } = {}) {
  if (now?.state === "running") {
    const t0 = Date.now() - now.elapsed * 1000;
    if (!sy.show || sy.show.preview || Math.abs(sy.show.t0 - t0) > 3000) sy.show = { t0, say: say || sy.show?.say || "" };
  }
  if (_reading) return;
  const ask = async () => {
    let r;
    try { r = await api("/api/read"); } catch { _reading = setTimeout(ask, 5000); return; }
    if (r.state === "running") { _reading = setTimeout(ask, 3000); return; }
    _reading = 0;
    const said = sy.show?.say, there = activeView === "screenplay" && !!syHost();
    if (sy.show) sy.show.done = true;
    if (!there || r.state === "failed") sy.show = null;
    updateBand();
    if (r.state === "failed") {
      if (there) { await sySync(false); syDraw(); syGo(sy.cur); }
      else { const [h, t, raw] = syStopped(r.error); problem(h, t, [{ t: "Open Screenplay", go: () => showView("screenplay") }], raw); }
    } else if (said) say(said);
    if (activeView === "wizard") pzRefresh();
  };
  _reading = setTimeout(ask, 2000);
}
/* Why a read stopped, for every page that says so: [heading, text, the raw words]. */
function syStopped(e) {
  const safe = "Your screenplay is here and safe.", stop = `The read stopped. ${safe}`;
  const [h, t] = { key: ["The key was refused", stop],
    credit: ["Your account has no credit left", `${stop} Add credit, then try again.`],
    busy: ["The read stopped because the service is busy", `${safe} Wait a few minutes, then try again.`],
  }[e?.kind] || ["The read stopped", safe];
  return [h, t, e?.said || ""];
}
async function startRead(say = "") {
  const r = await api("/api/read", { method: "POST" });
  readWatch(r, { say });
  if (activeView === "screenplay" && syHost()) { sy.s.read = r; syDraw(); }
  updateBand();
  return r;
}
async function syBegin(answers = null) {
  if (sy.busy) return;
  sy.busy = true;
  try {
    if (answers) await api("/api/wizard/interview", { method: "PUT", json: answers });
    const r = await startRead();
    sy.s.read = r;
  } catch (err) { oops(err, "The read didn’t start"); }
  sy.busy = false;
  syDraw();
}
/* Settings, for the owner: the show alone, with no model called. */
async function previewRead() {
  await showView("screenplay");
  if (!sy.n || sy.show) return problem("Nothing to show", sy.show ? "A read is running." : "There is no screenplay yet.");
  sy.show = { t0: Date.now(), preview: true };
  syDraw();
}

/* ---- the script ---- */

const SY_IN = { heading: 0, action: 0, cue: 20, dialogue: 10, transition: 51 };
const syCue = t => t.replace(/\s*\(.*$/, "").trim();
const syVerb = s => (s.spec_id ? "Open" : "Create");
const syCan = s => !!s.spec_id || sy.d.gate.can_break_down;
const syLines = (blocks, tools = null) => blocks.map((b, i) => {
  const gap = !i ? 0 : b.kind === "heading" ? 1.26 : blocks[i - 1].kind === "cue" ? 0 : .63;
  const c = b.kind === "heading" ? " h" : b.kind === "cue" ? " c" : "";
  return `<div class="sy-ln${c}" style="padding-left:${SY_IN[b.kind]}ch;margin-top:${gap}em"${
    tools && b.kind === "cue" ? ` data-cue="${esc(syCue(b.text))}"` : ""}${tools && b.kind === "heading" ? ` data-s="${b.scene}"` : ""}><span${
    tools ? " data-w" : ""} style="max-width:${SCRIPT_WIDE[b.kind]}ch">${esc(b.text)}</span>${tools && b.kind === "heading" ? tools(b.scene) : ""}</div>`;
}).join("");
const syTag = i => {
  const s = sy.d.scenes[i];
  // The list has the same button, so Tab does not stop at all of these.
  return syCan(s) ? `<button type="button" tabindex="-1" class="sy-bd${s.spec_id ? " on" : ""}" data-a="breakdown" data-v="${i}" aria-label="${
    s.spec_id ? "Open the breakdown" : "Create a breakdown"}, ${esc(s.heading)}">${syVerb(s)} breakdown</button>` : "";
};

/* One bar at most: a read that failed, lines that are gone, Production
   Design, then a draft nobody has read. */
function syNote() {
  const s = sy.s, r = s.read, g = sy.d.gate;
  const bar = (c, t, d, buttons, raw = "") => `<section class="sy-nt${c}" role="status"><div><b>${esc(t)}</b><p>${esc(d)}</p></div>${buttons}${
    raw ? `<details><summary>Show the error</summary>${esc(raw)}</details>` : ""}</section>`;
  const again = c => c ? syB("again", "Try again", { c }) : syT("again", "Try again");
  if (r.state === "failed") {
    const [h, t, raw] = syStopped(r.error);
    return bar(" bad", h, t, r.error?.kind === "key" ? syB("settings", "Open Settings", { c: "main" }) + again("") : again("main"), raw);
  }
  // Once opened, the quiet link in the bar above carries it (syGoneLink):
  // this one would hide those below it until every line is settled.
  if (s.gone && uiGet("goneSeen", "") !== s.sha) return bar("", `${syS(s.gone, "line")} your breakdowns quote ${s.gone === 1 ? "is" : "are"} gone`,
    "The new draft no longer has them. Nothing was changed.", syB("gone", "Review them", { c: "main" }));
  if (s.has_read && !g.can_break_down) {
    const go = syB("design", "Go to Production Design", { c: "main" }), w = g.waits_for;
    return w === "building" ? bar("", "Production Design is next", "Your look, worlds and cast are being made there. Approve the look and worlds, then you can break down scenes.", go)
      : bar("", `Approve your ${w === "look" || w === "worlds" ? w : "look and worlds"} next`, "Every scene is drawn from them. Then you can break down scenes.", go);
  }
  if ((s.older || !s.has_read) && uiGet("keepRead", "") !== s.sha) return s.has_read
    ? bar("", "Your cast and worlds came from the earlier draft", "Reading this one adds what’s new and keeps what you approved. It’s charged to the account you connected.",
      syB("reread", "Read this draft", { c: "main" }) + syT("keep", "Keep as it is")) : "";
  return "";
}

function syScript() {
  const s = sy.s, tab = (k, t, n, c = "") => `<button type="button" role="tab" class="${c}" data-a="tab" data-v="${k}" aria-selected="${sy.tab === k}">${t}<em>${n}</em></button>`;
  const fade = sy.fresh ? " sy-in" : "";
  sy.fresh = false;
  return `<div class="sy-m${fade}"><div data-f="note">${syNote()}</div><div class="sy-w">
    <div class="sy-reel${sy.tab === "p" ? "" : " off"}" tabindex="0" role="region" aria-label="The screenplay"><div class="sy-fit">${sy.doc.pages.map(p =>
      `<section class="sy-ful" aria-label="Page ${p.n}">${sy.d.paged ? `<span class="pn">${p.n}.</span>` : ""}${syLines(p.blocks, syTag)}</section>`).join("")}</div></div>
    <div class="sy-sd${sy.tab === "p" ? " scr" : ""}"><input class="pz-in" type="search" data-i="q" placeholder="Search the script" aria-label="Search the script" value="${esc(sy.q)}">
      <div class="sy-tb" role="tablist">${tab("p", "Script", "", "ps")}${tab("s", "Scenes", sy.n)}${tab("c", "Cast", sy.doc.people.length)}${tab("l", "Locations", sy.doc.where.length)}</div>
      <ul class="sy-ls"></ul>
      <div class="sy-dc"><div><b>Other documents</b><p>${s.docs ? syS(s.docs, "file") : "A world book, character sheets, notes"}</p></div>${syB("docs", s.docs ? "Open" : "Add")}</div></div></div></div>`;
}

/* ---- finding ---- */

const syWords = () => sy.q.trim().toLowerCase().replace(/\s+/g, " ");
const syOn = () => !!sy.who || !!sy.loc || syWords().length > 1;
function syHits() {
  const q = syWords(), { low } = sy.doc;
  return sy.d.scenes.map((s, i) => i).filter(i => { const s = sy.d.scenes[i];
    return (!sy.who || s.speakers.includes(sy.who)) && (!sy.loc || s.location === sy.loc) && (q.length < 2 || low[i].includes(q)); });
}
function sySnip(i) {
  const q = syWords(), { flat, low } = sy.doc;
  if (q.length < 2) return "";
  const k = low[i].indexOf(q, sy.d.scenes[i].heading.length);
  if (k < 0) return "";
  const a = flat[i].lastIndexOf(" ", Math.max(0, k - 24)) + 1, b = flat[i].indexOf(" ", k + q.length + 26);
  return `… ${flat[i].slice(a, b < 0 ? undefined : b)} …`;
}
function syList() {
  const host = syHost(), list = $(".sy-ls", host), on = syOn(), hits = syHits(), { cast, places, people, where } = sy.doc;
  if (!list) return;
  const row = (k, sel, act, c, cells) => `<li class="${sel ? "on" : ""}"><button type="button" class="sy-go ${c}" aria-pressed="${sel}" data-a="${act}" data-v="${esc(k)}">${cells}</button></li>`;
  list.innerHTML = sy.tab === "c" ? people.map(k => row(k, sy.who === k, "who", "br", `<b>${esc(syName(k))}</b><i style="width:${Math.max(1.5, cast[k] / cast[people[0]] * 100).toFixed(1)}%"></i><span class="pg">${cast[k]}</span>`)).join("")
    : sy.tab === "l" ? where.map(k => row(k, sy.loc === k, "loc", "lc", `<span>${esc(syName(k))}</span><i style="width:${Math.max(4, places[k] / places[where[0]] * 100).toFixed(1)}%"></i><span class="pg">${places[k]}</span>`)).join("")
    : hits.map(i => { const s = sy.d.scenes[i], t = sySnip(i);
      return `<li data-s="${i}" class="${i === sy.cur ? "on" : ""}"><button type="button" class="sy-go" data-a="scene" data-v="${i}"><span class="cour">${esc(s.heading)}</span><span class="pg">${
        sy.d.paged ? `p. ${s.page}` : ""}</span>${t ? `<span class="sn">${esc(t)}</span>` : ""}</button>${
        syCan(s) ? syT("breakdown", syVerb(s), { v: i, c: s.spec_id ? "mk" : "", label: `${s.spec_id ? "Open the breakdown" : "Create a breakdown"}, ${s.heading}` }) : ""}${
        s.faceless.length && syCan(s) ? `<button type="button" class="sy-ms" data-a="face" data-v="${s.faceless[0].id}">${esc(noPicture(s))}</button>` : ""}</li>`; }).join("")
      || `<li class="none">Nothing found</li>`;
  $$(".sy-tb button", host).forEach(b => b.setAttribute("aria-selected", b.dataset.v === sy.tab));
  $(".sy-tb [data-v=s] em", host).textContent = hits.length;
  $(".sy-reel", host).classList.toggle("off", sy.tab !== "p");
  $(".sy-sd", host).classList.toggle("scr", sy.tab === "p");
  const chip = $("[data-f=chip]", host), n = syS(hits.length, "scene");
  chip.hidden = !on; $("[data-f=key]", host).hidden = on;
  if (on) chip.innerHTML = `<b>${esc(sy.who ? syName(sy.who) : sy.loc ? syName(sy.loc) : `“${sy.q.trim()}”`)}</b><span>${sy.who ? `<span class="sp">speaks in </span>` : ""}${n}</span>${
    syB("step", syArrow("M17 9H2M8 3L2 9l6 6"), { v: "-1", label: "Previous one", off: !hits.length })}${syB("step", syArrow("M1 9h15M10 3l6 6-6 6"), { v: "1", label: "Next one", off: !hits.length })}${syT("clear", "Clear")}`;
}
/* Marks the words searched for, and the lines a chosen character speaks. */
function syMark() {
  const host = syHost(), q = syWords();
  $$(".sy-ful .marked", host).forEach(e => { e.textContent = e.textContent; e.classList.remove("marked"); });
  $$(".sy-ful [data-cue]", host).forEach(e => e.classList.toggle("lit", !!sy.who && e.dataset.cue === sy.who));
  if (q.length < 2) return;
  $$(".sy-ful [data-w]", host).forEach(e => {
    const t = e.textContent, l = t.toLowerCase();
    if (!l.includes(q)) return;
    let out = "", from = 0, k;
    while ((k = l.indexOf(q, from)) >= 0) { out += `${esc(t.slice(from, k))}<mark>${esc(t.slice(k, k + q.length))}</mark>`; from = k + q.length; }
    e.innerHTML = out + esc(t.slice(from));
    e.classList.add("marked");
  });
}
function syLook(tab = sy.tab) {
  const on = document.activeElement, was = on?.closest(".sy-ls") && [on.dataset.a, on.dataset.v];
  sy.tab = tab;
  syList(); syMark(); syStrip();
  if (was) $$("#sy .sy-ls button").find(b => b.dataset.a === was[0] && b.dataset.v === was[1])?.focus({ preventScroll: true });
  const hits = syHits();
  if (syOn() && hits.length) syGo(hits[0]); else syUrl();
}

/* ---- moving ---- */

function syAt(i) {
  if (i === sy.cur) return;
  sy.cur = i;
  $$("#sy .sy-ls li[data-s]").forEach(li => li.classList.toggle("on", +li.dataset.s === i));
  $("#sy .sy-st .cur")?.setAttribute("d", syBarAt(i, Math.max(30, sy.doc.tall[i])));
  syCap(i);
  syFollow();
  syUrl();
}
function syFollow() {
  const l = $("#sy .sy-ls"), o = l && $("li.on", l);
  if (!o || l.scrollHeight <= l.clientHeight + 2) return;
  const a = o.offsetTop - l.offsetTop;
  if (a < l.scrollTop || a + o.offsetHeight > l.scrollTop + l.clientHeight) l.scrollTop = a - 60;
}
/* The script at a scene, or at the first word found in it. */
function syGo(i) {
  if (!sy.n) return;
  syAt(i); syFollow(); syUrl();
  const reel = $("#sy .sy-reel"), head = $(`.sy-ful [data-s="${i}"]`, reel || document);
  if (!reel?.clientHeight || !head) return;
  const next = $(`.sy-ful [data-s="${i + 1}"]`, reel), mark = $$("mark", reel).find(m => head.compareDocumentPosition(m) & 4 || head.contains(m));
  const mine = mark && (!next || mark.compareDocumentPosition(next) & 4) ? mark : null;
  const far = mine && !head.contains(mine) && mine.getBoundingClientRect().top - head.getBoundingClientRect().top > reel.clientHeight - 80;
  sy.lock = Date.now() + 400;
  scriptJump(reel, far ? mine : head, far ? 120 : i ? 16 : 200);   // the first shows its page's top
}
function syWatchReel() {
  const reel = $("#sy .sy-reel");
  if (!reel) return;
  const sheets = $$(".sy-ful", reel), first = sheets.map(s => $$("[data-s]", s).map(h => +h.dataset.s));
  let wait = 0;
  reel.addEventListener("scroll", () => {
    if (wait) return;
    wait = requestAnimationFrame(() => {
      wait = 0;
      if (Date.now() < sy.lock || !reel.isConnected || !reel.clientHeight) return;
      const y = reel.getBoundingClientRect().top + 120;
      let a = 0, b = sheets.length - 1;
      while (a < b) { const m = (a + b + 1) >> 1; if (sheets[m].getBoundingClientRect().top <= y) a = m; else b = m - 1; }
      let k = 0;
      for (let p = a; p >= 0; p--) if (first[p].length) {
        const above = p < a ? first[p] : first[p].filter(i => $(`[data-s="${i}"]`, sheets[p]).getBoundingClientRect().top <= y);
        if (above.length) { k = above[above.length - 1]; break; }
      }
      syAt(k);
    });
  }, { passive: true });
  const size = new ResizeObserver(() => { if (reel.isConnected) sySize(); else size.disconnect(); });
  size.observe(reel);
}
// The page keeps its 61 letters a line and is shown smaller instead.
function sySize() {
  const reel = $("#sy .sy-reel"), fit = reel && $(".sy-fit", reel), w = reel?.clientWidth;
  if (!w) return;
  const z = Math.min(1, (w - (w < 700 ? 0 : 32)) / 757);
  if (fit.style.zoom && Math.abs(z - fit.style.zoom) < .002) return;
  fit.style.zoom = z;
  fit.style.setProperty("--z", z);
  sy.lock = Date.now() + 400;
  const head = $(`[data-s="${sy.cur}"]`, reel);
  if (head) scriptJump(reel, head, sy.cur ? 16 : 200);
}

/* ---- windows ---- */

const sySay = () => `<div class="sy-q"><b data-f="name">No file chosen</b><p data-f="kind">PDF, Final Draft, Fountain, text or HTML</p>${syB("", "Choose a file")}</div>`;
function syReplace() {
  if (!sy.s?.file) return;
  return pzWindow("replace", "Replace the screenplay", `<div class="pz-wt"><h2>Replace the screenplay</h2></div><div class="pz-wb sy-win"><p>Your cast, worlds, breakdowns, panels and boards all stay.</p>
    <ul><li>Every line your breakdowns quote is looked up in the new draft. You’re shown any that are gone.</li><li>You choose afterwards whether to read the new draft for new cast and worlds.</li></ul>${sySay()}</div>
    <div class="pz-wf"><span class="pz-sp"></span><button type="button" class="pz-b" data-shut>Cancel</button><button type="button" class="pz-b main" data-f="go" disabled>Replace</button></div>`, (box, close) => {
    let file = null;
    const f = k => $(`[data-f=${k}]`, box), pick = $(".sy-q .pz-b", box);
    const show = () => { f("name").textContent = file.name; f("kind").textContent = `${(file.size / 1048576).toFixed(1)} MB`; pick.textContent = "Choose another"; f("go").disabled = false; };
    pick.onclick = () => syPickFile(x => { file = x; show(); });
    f("go").onclick = async () => {
      f("go").disabled = pick.disabled = true; f("go").textContent = "Replacing";
      try {
        await sySend(file);
        close(); say("Screenplay replaced");
        await renderScreenplay(); updateBand();
      } catch (err) {
        pick.disabled = false; f("go").textContent = "Replace"; f("kind").textContent = err.message;
      }
    };
  }, { size: "sm" });
}
/* A line is settled only by the user: the breakdown is changed, or the line is
   kept as it is. Opening this list settles nothing. */
async function syGone() {
  let { missing } = await api("/api/screenplay/citation-report");
  if (!missing.length) return;
  const row = (m, i) => `<div class="sy-q"><b>${esc([m.subject, m.panel_id].filter(Boolean).join(", "))}</b><p class="cour">“${esc(m.quote.replace(/^["“]|["”]$/g, ""))}”</p><div class="sy-ga"><button type="button" class="pz-t" data-open="${esc(m.spec_id)}">Open the breakdown</button><button type="button" class="pz-t" data-keep="${i}">Keep it as it is</button></div></div>`;
  const show = () => {
    uiSet("goneSeen", sy.s?.sha || "");
    if (sy.s) sy.s.gone = missing.length;
    const note = $("#sy [data-f=note]"), link = $("#sy [data-f=gone]");
    if (note) note.innerHTML = syNote();
    if (link) link.innerHTML = syGoneLink();
    updateBand();
  };
  return pzWindow("gone", "Lines that are gone", `${pzTop("Lines that are gone")}<div class="pz-wb sy-win"><p>These breakdowns quote lines the new draft no longer has. Nothing was changed.</p><div data-f="rows"></div></div>
    <div class="pz-wf"><p class="pz-dim" role="status"></p><span class="pz-sp"></span><button type="button" class="pz-b" data-f="all">Keep them all</button></div>`, (box, close) => {
    const rows = $("[data-f=rows]", box), send = async (lines, keep) => {
      missing = (await api("/api/screenplay/citation-report", { method: "POST", json: { lines: lines.map(({ spec_id, panel_id, quote }) => ({ spec_id, panel_id, quote })), keep } })).missing;
      show(); draw();
    };
    const draw = () => {
      if (!box.isConnected) return;
      rows.innerHTML = missing.map(row).join("");
      $("[role=status]", box).textContent = `${syS(missing.length, "line")} left`;
    };
    const keep = async lines => {
      try { await send(lines, true); } catch (err) { return oops(err, lines.length === 1 ? "The line wasn’t kept" : "The lines weren’t kept"); }
      say(lines.length === 1 ? "Kept as it is" : `${lines.length} lines kept as they are`, { undo: () => send(lines, false) });
      if (!missing.length) close(); else $("[data-keep]", rows)?.focus({ preventScroll: true });
    };
    draw();
    show();
    rows.onclick = e => {
      const b = e.target.closest("button");
      if (b?.dataset.keep) keep([missing[+b.dataset.keep]]);
      else if (b) { close(); setTimeout(() => openSheet(b.dataset.open)); }
    };
    $("[data-f=all]", box).onclick = () => keep(missing);
  });
}
/* A world book, character sheets, notes: read beside the script next time. */
async function syDocs() {
  const now = await api("/api/story-refs");
  let changed = false;
  return pzWindow("documents", "Other documents", `${pzTop("Other documents")}<div class="pz-wb sy-win"><p>A world book, character sheets, notes. They fill in what the screenplay leaves out. Where they disagree, the screenplay wins.</p>
    <div data-f="rows"></div><button type="button" class="pz-b" data-f="add">Add files</button></div><div class="pz-wf"><p>Used the next time the script is read.</p></div>`, box => {
    const add = $("[data-f=add]", box), rows = $("[data-f=rows]", box);
    const draw = items => { rows.innerHTML = items.map(d => `<div class="sy-q doc"><div><b>${esc(d.name)}</b><p>${
      d.new_chars ? `${d.new_chars.toLocaleString("en-US")} characters the script doesn’t have` : "Nothing the script doesn’t already say"}</p></div><button type="button" class="pz-t" data-rm="${esc(d.id)}" aria-label="Remove ${esc(d.name)}">Remove</button></div>`).join(""); };
    draw(now.items || []);
    rows.onclick = async e => {
      const id = e.target.dataset.rm;
      if (!id) return;
      try { draw((await api(`/api/story-refs/${encodeURIComponent(id)}`, { method: "DELETE" })).items || []); changed = true; add.focus(); } catch (err) { oops(err, "It wasn’t removed"); }
    };
    add.onclick = () => {
      const i = document.createElement("input");
      Object.assign(i, { type: "file", multiple: true, accept: ".pdf,.txt,.md,.fountain,.fdx,.html,.htm" });
      i.onchange = async () => {
        const fd = new FormData();
        [...i.files].forEach(f => fd.append("files", f));
        add.disabled = true;
        try {
          const out = await api("/api/story-refs", { method: "POST", body: fd });
          (out.refused || []).forEach(m => problem("A file wasn’t added", m));
          draw(out.items || []); changed = true;
        } catch (err) { oops(err, "The files weren’t added"); }
        add.disabled = false;
      };
      i.click();
    };
  }).then(() => { if (changed) sySync(false).then(() => { if (syHost()) { syDraw(); syGo(sy.cur); } }); });
}

/* ---- pressing ---- */

/* The scene's people with no picture, opened with a way back. */
function openPerson(id, label, go) {
  _pdRoute = { tab: "cast", id, from: { label, go } };
  return showView("wizard");
}
const syActions = {
  choose: () => syPickFile(syUpload), settings: () => openModels("text"),
  read: () => syBegin({ period: $("#sy [data-i=when]").value.trim(), place: $("#sy [data-i=where]").value.trim() }),
  again: () => syBegin(), reread: () => syBegin(),
  keep: () => { uiSet("keepRead", sy.s.sha); $("#sy [data-f=note]").innerHTML = syNote(); $("#sy .sy-reel").focus({ preventScroll: true }); },
  file: () => window.open("/api/screenplay/file", "_blank"), replace: syReplace, gone: syGone, docs: syDocs,
  design: () => showView("wizard"),
  tab: v => { sy.tab = v; syList(); if (v === "p") { sySize(); syGo(sy.cur); } else syFollow(); },
  // A phone shows the list or the script, so a scene chosen there opens it.
  scene: v => { if (!$("#sy .sy-reel").clientHeight) { sy.tab = "p"; syList(); sySize(); } syGo(+v); },
  who: v => { sy.who = sy.who === v ? "" : v; sy.loc = ""; syLook(); },
  loc: v => { sy.loc = sy.loc === v ? "" : v; sy.who = ""; syLook(); },
  step: v => { const h = syHits(), k = +v > 0 ? h.find(i => i > sy.cur) : h.filter(i => i < sy.cur).pop(); syGo(k ?? h[+v > 0 ? 0 : h.length - 1]); },
  clear: () => { Object.assign(sy, { who: "", loc: "", q: "" }); $("#sy [data-i=q]").value = ""; syLook(); $("#sy [data-i=q]").focus({ preventScroll: true }); },
  breakdown: v => { const s = sy.d.scenes[+v]; if (s.spec_id) openSheet(s.spec_id); else goToScript({ line: s.line }); },
  face: v => openPerson(v, "Screenplay", () => showView("screenplay")),
};
function syClick(e) {
  const b = e.target.closest("[data-a]");
  if (b && !b.disabled) Promise.resolve(syActions[b.dataset.a]?.(b.dataset.v)).catch(err => oops(err));
}
let _syWait = 0;
function syInput(e) {
  const i = e.target.dataset.i;
  if (i === "strip") syGo(+e.target.value);
  if (i === "when" || i === "where") { sy.s[i] = e.target.value; syReady(); }
  if (i === "q") { sy.q = e.target.value; clearTimeout(_syWait); _syWait = setTimeout(() => { if (syHost()) syLook(sy.tab === "p" ? "p" : "s"); }, 140); }
}
