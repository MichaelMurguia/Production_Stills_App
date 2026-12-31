/* Settings, Workflow and FAQ (2026-12-31). Workflow is the five steps, how far
   along this production is, and one button each; the FAQ answers a question
   and opens the place where it is settled. Loaded before app.js; its helpers
   are globals.

   Every answer is a promise about what the app does. When that changes, the
   answer changes in the same commit (tests/test_help.py). */

const hl = { d: null, q: "", at: "", open: {} };
const HL_STEPS = [
  { v: "screenplay", t: "Screenplay", a: "Add your script. It’s read once, and every scene, character and location is listed." },
  { v: "wizard", t: "Production Design", a: "Choose the look, the worlds, the cast and the locations. Every picture is made from these." },
  { v: "specs", t: "Scene Breakdowns", a: "Pick a scene. It’s split into panels: what each shot shows, and what has to be in it. Approve it when it’s right." },
  { v: "boards", t: "Panels", a: "Make takes of each shot. Reject, change or approve them until you have the one you want." },
  { v: "assembly", t: "Boards", a: "Your approved pictures are laid out for you. Arrange them, then export the board to share." }];
// q, a (paragraphs), l: [button, where]
const HL_QA = [
  ["Starting", [
    ["What do I need to start?", ["A screenplay with scene headings, like INT. KITCHEN - DAY. It can be a PDF, Final Draft, Fountain, web page or plain text file.", "You also connect a text model and an image model. One account can give you both."], ["Open Models", "models"]],
    ["Why can’t I create a breakdown?", ["Approve your look and your worlds first. Every scene is drawn from them.", "You also need a text model."], ["Open Production Design", "wizard"]],
    ["Why can’t I make a take?", ["The scene’s breakdown has to be approved, and an image model has to be connected. Panels says which one is missing."], ["Open Panels", "boards"]],
    ["What’s the difference between From the script and Design exploration?", ["From the script shows only what your screenplay supports. Use it for final boards.", "Design exploration is for things the script leaves open. You see ideas and choose."], null],
    ["Can I work on more than one film?", ["Yes. Each one is its own production, with its own script, look and pictures. Switch by pressing the name at the top."], ["Open Productions", "productions"]]]],
  ["Pictures", [
    ["How do I make every picture match?", ["Give each character, vehicle and location a picture. New takes copy from them.", "When a panel comes out right, open More on it and choose Save as a reference. Later takes can match it too."], ["Open Reference", "references"]],
    ["Why doesn’t someone look like themselves?", ["They may have no picture yet. Open the cast, choose the person, and add one or make one.", "Also check that your image model can use reference pictures. Some can’t."], ["Open Production Design", "wizard"]],
    ["How do I change just part of a picture?", ["Press Edit this take, paint over the part, and say what should be there. You get a new take. The old one is kept."], ["Open Panels", "boards"]],
    ["What happens when I reject a take?", ["It stays in the row of takes, so you can look back. The reason you give guides the next ones.", "To remove it, open More and choose Delete this take."], null],
    ["What size should I use?", ["Use 2K while you’re trying things. When you have the one you want, open More and choose Make a full-size version."], null]]],
  ["Changing things later", [
    ["What happens if I replace the screenplay?", ["Nothing you made changes. Every line your breakdowns quote is looked up in the new draft, and you see any that are gone."], ["Open Screenplay", "screenplay"]],
    ["Can I change a breakdown after I approve it?", ["Yes. Unlock it, change it, then approve it again.", "If one of its panels is approved, withdraw that approval first."], ["Open Scene Breakdowns", "specs"]],
    ["If I change the look, do my finished pictures change?", ["No. Approved panels stay as they are. New takes use the new look."], null]]],
  ["Boards", [
    ["Why won’t a picture get any larger?", ["It’s as large as it can be and stay sharp. Make a full-size version of that panel, then approve it."], ["Open Boards", "assembly"]],
    ["What can I export?", ["A picture (PNG) or a PDF, at 4K or print size."], null]]],
  ["Money and files", [
    ["What does it cost?", ["The company you connected charges you for each picture, including the ones you reject. Reading a script and writing breakdowns cost a little too.", "Arranging and exporting boards is free."], ["Open Models", "models"]],
    ["Where is my work kept?", ["On this computer, or in your online studio if you use one.", "When you ask for something, the words and pictures it needs are sent to the company you connected. Nothing else is."], null],
    ["How do I back up my work?", ["Open Productions and press Back up. You get one file with everything in it except your keys. Any Screenboard can open it."], ["Open Productions", "productions"]],
    ["I’m running out of space. What can I delete?", ["Productions shows what takes the most room, and can delete every rejected take at once. Your notes are kept."], ["Open Productions", "productions"]]]]];

/* ---- Workflow ---- */

// Shown until this production has its own.
const HL_PLATES = { look: "cine-classical-adventure-2", world: "cine-deep-space-mise-en-sc-ne-2", cast: "cine-subjective-poetic-2", take: "cine-formalist-architectural-2" };
const hlImg = (src, c = "") => `<img${c ? ` class="${c}"` : ""} src="${esc(src)}" alt="">`;
const hlPlate = k => `/style-plates/${HL_PLATES[k]}.webp`;
const hlPage = p => `<span class="pg"><b>${esc(p.heading)}</b><i></i><i></i><i class="s"></i>${p.cue ? `<em>${esc(p.cue)}</em><u></u><u class="s"></u>` : "<i></i><i></i>"}<i></i><i class="s"></i></span>`;

/* What the stage bar says, in a sentence, and never a second calculation. */
function hlStatus(ss) {
  const subs = stageSubs(ss);
  return Object.fromEntries(STAGE_ORDER.map(v => {
    const done = v === "screenplay" && ss.screenplay && !ss.reading && !ss.gone_lines;
    const t = done ? "done" : subs[v].replace(/ · /g, ", ");
    return [v, { t: t[0].toUpperCase() + t.slice(1), ok: done }];
  }));
}
function hlSteps(d, ss) {
  const begun = !!ss.screenplay || !!ss.reading, said = hlStatus(ss);
  const take = (i, k, size = "md") => d.takes[i] ? prPic(d.slug, d.takes[i], size) : hlPlate(k);
  const look = d.look || hlPlate("look"), world = d.world || hlPlate("world"), cast = d.cast || hlPlate("cast");
  const pages = [d.pages[0] || { heading: "INT. KITCHEN - DAY" }, d.pages[1] || { heading: "EXT. STREET - NIGHT" }];
  const pics = {
    screenplay: pages.map(hlPage).join(""),
    wizard: hlImg(look) + hlImg(world) + hlImg(cast),
    specs: `<span class="bk"><span>${hlImg(take(0, "take"))}<b>P01</b></span>${["P02", "P03", "P04"].map(p => `<span class="e"><b>${p}</b></span>`).join("")}</span>`,
    boards: hlImg(take(0, "take")),
    assembly: `<span class="bd">${hlImg(take(1, "world"), "w")}${hlImg(take(2, "look"))}${hlImg(take(3, "take"))}${hlImg(take(0, "cast"))}</span>`,
  };
  const now = !begun ? "screenplay" : d.next.clear ? "" : d.next.stage;
  return HL_STEPS.map((s, i) => {
    const on = now === s.v, st = begun ? said[s.v] : { t: i ? "" : "Start here" };
    return `<li><div class="pic p${i + 1}" aria-hidden="true">${pics[s.v]}</div><div class="tx">${st.t ? `<p class="st${on ? " now" : st.ok ? " ok" : ""}">${esc(st.t)}</p>` : ""}<h2><b>${i + 1}</b>${s.t}</h2><p>${s.a}</p></div><button type="button" class="pz-b${on ? " main" : ""}" data-go="${s.v}" aria-label="Open ${s.t}">Open</button></li>`;
  }).join("");
}
/* Only with a take of its own to end on. */
function hlGoes(d) {
  if (!d.takes.length) return "";
  const it = (go, pic, t, sub) => `<button type="button" data-go="${go}">${pic}<b>${t}</b><small>${sub}</small></button>`;
  return `<section class="hl-go"><h2>What goes into every picture</h2><p>That’s why you approve the look before the scenes. Change one of these, and new takes follow it.</p><div>${
    it("look", hlImg(d.look || hlPlate("look")), "The look", "Texture, light and style")}${
    it("worlds", hlImg(d.world || hlPlate("world")), "The world", "Shapes, materials, colors")}${
    it("cast", hlImg(d.cast || hlPlate("cast")), "The cast", "Faces, costumes, vehicles")}${
    it("panel", `<span class="wd"><span>${esc(d.panel || "What the shot shows")}</span></span>`, "The panel", "What the shot shows")}<div class="r">${hlImg(prPic(d.slug, d.takes[0], "md"))}<b>Your take</b><small>You decide if it’s right</small></div></div></section>`;
}
function hlGo(to) {
  if (to === "models") return openModels();
  if (to === "productions") return openProductions();
  if (["look", "worlds", "cast"].includes(to)) { _pdRoute = { tab: to, id: "", from: null }; return showView("wizard"); }
  if (to === "panel") return openSheet(hl.d.takes[0].spec_id);
  if (to === "specs") uiSet("openSpec", "");
  return showView(to);
}
async function renderWorkflow() {
  const host = $("#hl-w");
  const [d, state] = await Promise.all([api("/api/help/workflow"), api("/api/state")]);
  if (!host.isConnected) return;
  hl.d = d;
  const tour = window.Tutorials?.bundle()?.tutorials?.some(t => t.id === "first-board");
  host.innerHTML = `<div class="hl-m"><div class="hl-hd"><div><h1>From script to board, in five steps</h1><p>Go left to right along the top of the screen. You can come back to any step.</p></div>${
    tour ? `<button type="button" class="pz-b" data-tour>Show me around</button>` : ""}</div>
    <ol class="hl-st">${hlSteps(d, state.stage_summary || {})}</ol>${hlGoes(d)}</div>`;
  host.onclick = e => {
    const b = e.target.closest("button");
    if (b?.dataset.go) hlGo(b.dataset.go);
    else if (b) window.Tutorials.run("first-board", { from: 0 });
  };
}

/* ---- FAQ ---- */

const hlSlug = q => q.toLowerCase().replace(/[’']/g, "").replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
/* ?q= is an answer's own address, so an error anywhere can link to it, or
   else what was searched for. */
function hlRouteFrom(search) {
  const q = new URLSearchParams(search).get("q") || "";
  const one = HL_QA.some(([, l]) => l.some(x => hlSlug(x[0]) === q));
  hl.at = one ? q : ""; hl.q = one ? "" : q;
  hl.open = one ? { [q]: true } : {};
}
const hlQuery = () => [["q", hl.q.trim() || hl.at]];
/* Every word typed, in the question or its answer. */
function hlFind(q) {
  const words = q.toLowerCase().replace(/'/g, "’").split(/\s+/).filter(Boolean);
  return HL_QA.map(([t, l]) => [t, l.filter(x => { const all = `${x[0]} ${x[1].join(" ")}`.toLowerCase(); return words.every(w => all.includes(w)); })]).filter(s => s[1].length);
}
function hlDraw() {
  const host = $("#hl-f"), q = hl.q.trim(), found = hlFind(q), n = found.reduce((a, s) => a + s[1].length, 0);
  $("[role=status]", host).textContent = !q ? "" : n === 1 ? "1 answer" : n ? `${n} answers` : "No answers";
  $("[data-clear]", host).hidden = !hl.q;
  $(".hl-tp", host).hidden = !!q;
  $("[data-f=list]", host).innerHTML = found.map(([t, l]) => `<section id="hl-${hlSlug(t)}"><h2 tabindex="-1">${esc(t)}</h2>${l.map(([ask, says, to]) => {
    const k = hlSlug(ask), on = hl.open[k] ?? !!q;
    return `<div class="qa${on ? " on" : ""}" id="q-${k}"><h3><button type="button" data-q="${k}" aria-expanded="${on}"><span>${esc(ask)}</span><svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M3 6l5 5 5-5"/></svg></button></h3>${
      on ? `<div class="an">${says.map(p => `<p>${esc(p)}</p>`).join("")}${to ? `<button type="button" class="pz-b" data-go="${to[1]}">${esc(to[0])}</button>` : ""}</div>` : ""}</div>`;
  }).join("")}</section>`).join("") || `<div class="hl-no"><h2>Nothing about “${esc(q)}”</h2><p>Try one plain word, or ask us.</p></div>`;
}
function renderFaq() {
  const host = $("#hl-f"), still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  host.innerHTML = `<div class="hl-m hl-f"><h1 class="vh">Questions and answers</h1><div class="hl-q"><label><span class="vh">Search the answers</span><input class="pz-in" type="search" autocomplete="off" placeholder="What do you need help with?"></label><button type="button" class="pz-t" data-clear hidden>Clear</button><p role="status"></p></div>
    <nav class="hl-tp" aria-label="Topics">${HL_QA.map(([t]) => `<button type="button" class="pz-t" data-topic="${hlSlug(t)}">${esc(t)}</button>`).join("")}</nav>
    <div data-f="list"></div><p class="hl-ask">Can’t find it? <a href="mailto:help@screenboardstudio.com">help@screenboardstudio.com</a></p></div>`;
  const box = $("input", host);
  box.value = hl.q;
  box.oninput = () => { hl.q = box.value; hl.at = ""; hl.open = {}; hlDraw(); syncUrl(); };
  host.onclick = e => {
    const b = e.target.closest("button");
    if (!b) return;
    if (b.dataset.go) return hlGo(b.dataset.go);
    if (b.dataset.topic) {
      const s = $(`#hl-${b.dataset.topic}`);
      s.scrollIntoView({ block: "start", behavior: still ? "auto" : "smooth" });
      return $("h2", s).focus({ preventScroll: true });
    }
    if ("clear" in b.dataset) { box.value = ""; box.oninput(); return box.focus(); }
    const k = b.dataset.q, on = b.getAttribute("aria-expanded") !== "true";
    hl.open[k] = on;
    if (!hl.q.trim()) hl.at = on ? k : hl.at === k ? "" : hl.at;
    hlDraw(); syncUrl();
    $(`[data-q="${k}"]`, host).focus({ preventScroll: true });
  };
  hlDraw();
  if (hl.at) $(`#q-${hl.at}`, host)?.scrollIntoView({ block: "center" });
}
