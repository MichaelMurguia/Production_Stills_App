/* Settings, Productions (2026-12-30): the open production, the others, and
   what they take up; the menu under the name, on every screen; and the first
   screen a new user sees. What each one needs next is worked out by the
   server (app/productions.py). Loaded before app.js; its helpers are globals. */

const pr = { d: null, st: null, first: false, more: "", ed: null, run: null, busy: {}, want: null, note: 0, menu: null };
const PR_KEYS = ["new", "backup", "cover", "delete", "storage"];
const PR_STAGE = { screenplay: "Screenplay", wizard: "Production Design", specs: "Scene Breakdowns", boards: "Panels", assembly: "Boards" };
const prHost = () => $("#pr");
const prOf = slug => pr.d?.projects.find(p => p.slug === slug);
const prPost = (path, json) => api(path, { method: "POST", json });
const prGB = n => n >= 1073741824 ? `${(n / 1073741824).toFixed(1)} GB` : n >= 1048576 ? `${Math.round(n / 1048576)} MB` : `${Math.max(n ? 1 : 0, Math.round(n / 1024))} KB`;
const prPic = (slug, c, size) => `/api/projects/picture?slug=${encodeURIComponent(slug)}&spec_id=${encodeURIComponent(c.spec_id)}&cand_id=${encodeURIComponent(c.cand_id)}&size=${size}&v=${c.v}`;
const prAgo = iso => {
  const t = new Date(iso), day = d => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime(), n = Math.max(0, Math.round((day(new Date()) - day(t)) / 864e5));
  return isNaN(t) ? { n: 0, t: "" } : { n, t: n === 0 ? "today" : `${n} day${n === 1 ? "" : "s"} ago` };
};

/* ---- addresses: ?new, ?backup, ?cover=slug, ?delete=slug, ?storage ---- */

function prRouteFrom(search) {
  const p = new URLSearchParams(search), k = PR_KEYS.find(x => p.has(x));
  pr.want = k ? [k, p.get(k)] : null;
}
async function openProductions(want = null) {
  pr.want = want;
  uiSet("settingsTab", "productions");
  await showView("settings");
}
const PR_OPEN = { new: () => prNew(), backup: v => prBackupWindow(v || null), cover: v => prCover(v), delete: v => prDelete(v), "put-back": v => prPut(v), storage: () => prToStorage() };
function prOpeners() {
  Object.entries(PR_OPEN).forEach(([k, go]) => { if (k !== "storage") MODAL_OPENERS[k] = go; });
}

/* ---- the page ---- */

async function renderProductions() {
  const host = prHost(), want = pr.want;
  pr.want = null; pr.more = ""; pr.ed = null;
  prOpeners();
  host.onclick = prClick;
  host.onkeydown = prKey;
  $("#pr-new").onclick = () => prNew();
  $("#pr-backup").onclick = () => prBackupWindow();
  await prLoad(want?.[0] === "storage", true);
  if (!host.isConnected) return;
  if (want) PR_OPEN[want[0]](want[1]);
}
async function prLoad(withSizes = false, quick = false) {
  if (quick) {
    // The open one at once; the others by name until each has been read.
    const now = await api("/api/projects/summary?open_only=true"), was = pr.d?.projects || [];
    now.projects = now.projects.map(p => { const had = p.reading && was.find(w => w.slug === p.slug && !w.reading); return had ? { ...had, name: p.name, active: false } : p; });
    pr.d = now;
    prDraw();
  }
  pr.d = await api("/api/projects/summary");
  prDraw();
  // Measuring the disk takes longer than reading the shelf.
  const sizes = api("/api/storage").then(s => { pr.st = s; prDraw(); }).catch(() => {});
  if (withSizes) await sizes;
}

function prDraw() {
  const host = prHost();
  if (!host || !pr.d) return;
  // A name being typed is left alone: what changed is drawn when it is done.
  if (pr.ed && $("[data-rn]", host)) return;
  const at = document.activeElement?.closest?.("#pr [data-a]"), key = at && [at.dataset.a, at.dataset.v];
  const all = pr.d.projects, open = all.find(p => p.active), rest = all.filter(p => !p.active), low = pr.st?.low;
  host.innerHTML = `<div class="pr-m">${low ? `<div class="pr-lo" role="status"><div><b>${prGB(pr.st.free)} of storage left</b><p>New takes will stop when it’s full.</p></div><button type="button" class="pz-b" data-a="storage" data-v="">See what to delete</button></div>` : ""}
    ${open ? prHero(open) : ""}
    ${rest.length ? `<section class="pr-o"><h2>Your other productions</h2><div class="pr-gr">${rest.map(prCard).join("")}</div></section>` : ""}
    ${prStorage()}</div>`;
  if (key) $$("[data-a]", host).find(b => b.dataset.a === key[0] && b.dataset.v === key[1])?.focus({ preventScroll: true });
  if (pr.ed) { const i = $("[data-rn]", host); i.focus({ preventScroll: true }); i.select(); i.onblur = () => prRename(true); }
}

/* Its cover, or its name on a title page. Never the script's own title page:
   that can hold a home address. */
function prPicture(p, size) {
  if (p.error) return `<span class="pr-none">Can’t be opened</span>`;
  if (p.cover) return `<img src="${esc(prPic(p.slug, p.cover, size))}" alt="">`;
  return p.script ? `<span class="pr-page"><i>${esc(p.name.toUpperCase())}</i></span>` : `<span class="pr-none">No screenplay yet</span>`;
}
const prName = (p, h) => pr.ed === p.slug + "\n" ? `<input class="pz-in pr-rn" data-rn aria-label="Name" value="${esc(p.name)}">` : `<${h}>${esc(p.name)}</${h}>`;
const prBtn = (a, p, t, c = "pz-b", label = "") => `<button type="button" class="${c}" data-a="${a}" data-v="${esc(p.slug)}"${label ? ` aria-label="${esc(label)}"` : ""}>${esc(t)}</button>`;

function prHero(p) {
  const n = p.next;
  return `<section class="pr-h"><div class="pr-pic${p.error ? " pr-bad" : ""}">${prPicture(p, "md")}</div><div class="pr-tx"><span class="pr-now">Open now</span>${prName(p, "h1")}
    ${p.error ? `<p class="pr-at">One of its files is damaged. Open a backup to replace it.</p><div class="pr-nx"></div>${prBtn("repair", p, "Open a backup", "pz-b main")}`
    : `<p class="pr-at">${esc(p.at || "No screenplay yet")}</p><div class="pr-nx"><span>Next</span><b>${esc(n.text)}</b></div><button type="button" class="pz-b main" data-a="go" data-v="${n.stage}">Go to ${PR_STAGE[n.stage]}</button>`}
    <div class="pr-ft">${prCareHtml(p)}<span class="pz-sp"></span>${prMore(p)}</div></div></section>`;
}
function prCard(p) {
  if (p.reading) return `<div class="pr-c" aria-busy="true"><span class="pr-pic"></span><h3>${esc(p.name)}</h3></div>`;
  const act = p.error ? "repair" : "open", label = p.error ? `Open a backup of ${p.name}` : `Open ${p.name}`;
  return `<div class="pr-c"><button type="button" class="pr-pic${p.error ? " pr-bad" : ""}" tabindex="-1" data-a="${act}" data-v="${esc(p.slug)}" aria-label="${esc(label)}">${prPicture(p, "thumb")}</button>${prName(p, "h3")}
    <p>${p.error ? "One of its files is damaged. Open a backup to replace it." : esc(p.next.text)}</p><div class="pr-ft">${prCareHtml(p)}</div>
    <div class="pr-ac">${prBtn(act, p, p.error ? "Open a backup" : "Open", "pz-b", label)}${prMore(p)}</div></div>`;
}

/* How safe it is: the backup being made, the last one, or that it was
   replaced and can still be put back. */
function prCare(p) {
  const run = pr.run?.slug === p.slug, back = p.last_backup_at ? prAgo(p.last_backup_at) : null;
  if (run) return { t: `Making the backup, ${pr.run.pct}%`, run };
  if (pr.busy[p.slug]) return { t: pr.busy[p.slug], run: true };
  if (p.replaced_at && !back) return { t: `Replaced ${prAgo(p.replaced_at).t}`, put: true, can: !p.error };
  return { t: back ? `Backed up ${back.t}` : "Never backed up", late: back ? back.n >= 30 : p.script, put: !!p.replaced_at, can: !p.error };
}
const prCareIn = (p, act = "Back up") => { const c = prCare(p); return `<span class="pr-bt${c.late ? " late" : ""}" role="status">${esc(c.t)}</span>${c.put ? prBtn("put", p, "Put it back", "pz-t", `Put ${p.name} back`) : ""}${c.can ? prBtn("back", p, act, "pz-t", `${act}: ${p.name}`) : ""}`; };
const prCareHtml = p => `<span class="pr-care" data-care="${esc(p.slug)}">${prCareIn(p)}</span>`;
const prCareAgain = () => $$("[data-care]").forEach(el => { const p = prOf(el.dataset.care); if (p) el.innerHTML = prCareIn(p, el.dataset.act); });

const prDoing = p => p.making === "read" ? ["It is reading its screenplay", `${p.name} is reading its screenplay. Wait for it to finish, then try again.`]
  : ["It is making takes", `${p.name} is making takes. Wait for them to finish, then try again.`];

function prMore(p) {
  const on = pr.more === p.slug + "\n", size = pr.st?.productions?.[p.slug];
  const item = (a, t, sub = "", off = false) => `<button type="button" role="menuitem" data-a="${a}" data-v="${esc(p.slug)}"${off ? " disabled" : ""}>${t}${sub ? `<small>${esc(sub)}</small>` : ""}</button>`;
  const making = pr.run?.slug === p.slug || !!pr.busy[p.slug];
  return `<span class="pr-mw"><button type="button" class="pz-b" aria-haspopup="menu" aria-expanded="${on}" aria-label="More for ${esc(p.name)}" data-a="more" data-v="${esc(p.slug)}">More</button>${on ? `<span class="pr-mn" role="menu">${item("name", "Rename")}${
    p.pictures ? item("cover", "Choose a cover") : ""}${p.error ? "" : item("copy", "Make a copy", size ? `Takes ${prGB(size)}` : "", making)}${
    item("delete", "Delete", p.active ? "Open another production first" : p.making ? prDoing(p)[0] : making ? "Wait for it to finish" : "", p.active || p.making || making)}</span>` : ""}</span>`;
}

function prStorage() {
  const s = pr.st;
  if (!s) return "";
  const row = (k, t, b = "") => s.kinds[k] ? `<li><span>${t}</span><b>${prGB(s.kinds[k])}</b>${b ? `<button type="button" class="pz-t" data-a="clear" data-v="${b}" aria-label="Delete ${t.toLowerCase()}">Delete them</button>` : ""}</li>` : "";
  const full = s.total ? Math.min(100, Math.max(1, 100 - s.free / s.total * 100)) : 0;
  return `<section class="pr-s${s.low ? " low" : ""}" id="pr-storage"><div class="pr-sh"><h2 tabindex="-1">Storage</h2><p>${s.total ? `${prGB(s.free)} free. ` : ""}Your productions use ${prGB(s.used)}</p></div>
    ${s.total ? `<div class="pr-bar" aria-hidden="true"><i style="width:${full}%"></i></div>` : ""}<ul>${row("boards", "Takes and boards")}${row("rejected", "Rejected takes", "rejected")}${row("kept", "Kept from before a replace", "kept")}${row("rest", "Everything else")}</ul></section>`;
}
function prToStorage() {
  const s = $("#pr-storage");
  if (!s) return;
  s.scrollIntoView({ block: "center" });
  $("h2", s).focus({ preventScroll: true });
}

/* ---- what a press does ---- */

function prClick(e) {
  const b = e.target.closest("[data-a]");
  if (!b || b.disabled) return;
  const v = b.dataset.v, a = b.dataset.a;
  if (a !== "more" && pr.more) { pr.more = ""; if (a !== "name") prDraw(); }
  ({ go: () => showView(v), open: () => prOpen(v), repair: () => prBackupWindow(v), back: () => prBackup(v), put: () => prPut(v),
    more: () => { pr.more = pr.more === v + "\n" ? "" : v + "\n"; prDraw(); const m = $(".pr-mn", prHost()); if (m) { m.scrollIntoView({ block: "nearest" }); $("button", m).focus({ preventScroll: true }); } },
    name: () => { pr.ed = v + "\n"; prDraw(); }, cover: () => prCover(v), copy: () => prCopy(v), delete: () => prDelete(v), clear: () => prClear(v), storage: prToStorage })[a]?.();
}
/* Up, down, Home and End through a menu's buttons. */
function prSteps(e, menu) {
  const q = $$("button:not(:disabled)", menu), i = q.indexOf(document.activeElement);
  const to = { ArrowDown: q[(i + 1) % q.length], ArrowUp: q[(i - 1 + q.length) % q.length], Home: q[0], End: q[q.length - 1] }[e.key];
  if (to) { e.preventDefault(); to.focus(); }
}
function prCloseMore(focus = false) {
  const v = pr.more.slice(0, -1);
  if (!pr.more) return;
  pr.more = ""; prDraw();
  if (focus) $$("[data-a=more]", prHost()).find(b => b.dataset.v === v)?.focus();
}
function prKey(e) {
  if (e.target.matches("[data-rn]")) {
    if (e.key === "Enter") { e.preventDefault(); prRename(true); }
    if (e.key === "Escape") { e.stopPropagation(); prRename(false); }
  } else if (pr.more) {
    if (e.key === "Escape") { e.stopPropagation(); prCloseMore(true); }
    else if (e.key === "Tab") prCloseMore(true);
    else prSteps(e, $(".pr-mn", prHost()));
  }
}
document.addEventListener("click", e => { if (pr.more && prHost() && !e.target.closest(".pr-mw")) prCloseMore(); });

// An undo reads the page again before it says so.
const prSay = (words, undo = null) => say(words, { undo: undo && (async () => { await undo(); if (activeView === "settings") await prLoad(); }) });

/* Another production is another set of everything, so the page starts again.
   What was done is said once it has. */
function prArrive(path, words) {
  try { sessionStorage.setItem("prSaid", words); } catch { /* said nowhere */ }
  location.href = path;
}
function prSaid() {
  let w = "";
  try { w = sessionStorage.getItem("prSaid") || ""; sessionStorage.removeItem("prSaid"); } catch { return; }
  if (w) prSay(w);
}
async function prOpen(slug, { path = "/settings/productions", words = "" } = {}) {
  try {
    const p = prOf(slug) || pr.menu?.projects.find(x => x.slug === slug);
    await prPost("/api/projects/activate", { slug });
    prArrive(path, words || `${p?.name || "It"} is open`);
  } catch (err) { oops(err); }
}

async function prRename(save) {
  const i = $("[data-rn]", prHost()), slug = pr.ed?.slice(0, -1), p = prOf(slug);
  if (!i || pr.ed == null) return;
  const name = i.value.trim(), was = p.name;
  i.onblur = null;
  pr.ed = null;
  const set = async n => { await prPost("/api/projects/rename", { name: n, slug }); prOf(slug).name = n; if (p.active) $("#brand-project").textContent = n; };
  if (save && name && name !== was) {
    try { await set(name); prSay("Renamed", () => set(was)); } catch (err) { oops(err); }
  }
  prDraw();
  $$("[data-a=more]", prHost()).find(b => b.dataset.v === slug)?.focus({ preventScroll: true });
}

async function prCopy(slug) {
  if (pr.busy[slug]) return;
  pr.busy[slug] = "Making a copy";
  prDraw();
  try { await prPost("/api/projects/duplicate", { slug }); prSay("Copy made"); } catch (err) { oops(err); }
  delete pr.busy[slug];
  if (prHost()) await prLoad();
}
/* It asks first: what was made in it since the replace goes. */
function prPut(slug) {
  const p = prOf(slug);
  if (!p?.replaced_at) return prSay("There is nothing to put back");
  return pzWindow(`put-back=${slug}`, `Put ${p.name} back`, `<div class="pz-wt"><h2>Put ${esc(p.name)} back?</h2></div><div class="pz-wb"><p>It goes back to how it was before it was replaced ${prAgo(p.replaced_at).t}. Anything you’ve changed in it since then is deleted. This can’t be undone.</p></div>
    <div class="pz-wf"><span class="pz-sp"></span><button type="button" class="pz-b" data-shut data-first>Keep it as it is</button><button type="button" class="pz-b main" data-f="go">Put it back</button></div>`, (box, close) => {
    $("[data-f=go]", box).onclick = () => { close(); prPutNow(slug); };
  }, prHome);
}
async function prPutNow(slug) {
  const p = prOf(slug);
  if (pr.busy[slug]) return;
  pr.busy[slug] = "Putting it back";
  prCareAgain();
  try {
    const r = await prPost("/api/projects/put-back", { slug });
    if (r.was_active) return prArrive("/settings/productions", `${r.name} is back as it was`);
    prSay(`${r.name} is back as it was`);
  } catch (err) { oops(err); }
  delete pr.busy[slug];
  if (prHost()) await prLoad(); else if (p) prCareAgain();
}

/* The browser collects the file itself, so nothing is held in this page. The
   server says how far it has got, and whether all of it went out. */
async function prBackup(slug) {
  if (pr.run) return prSay("One backup is being made already");
  const run = pr.run = { slug, pct: 0, id: Math.random().toString(36).slice(2) };
  prCareAgain();
  const a = document.createElement("a");
  a.href = `/api/projects/backup?slug=${encodeURIComponent(slug)}&run=${run.id}`;
  a.download = "";
  document.body.append(a); a.click(); a.remove();
  let words = "", quiet = 0;
  while (!words) {
    await new Promise(r => setTimeout(r, 600));
    let s = null;
    try { s = await api(`/api/projects/backup/status?run=${run.id}`); } catch { /* asked again */ }
    if (s?.state === "done") words = "Backup downloaded";
    else if (s?.state === "stopped") words = s.error || "stopped";
    else if (s?.state === "making") { quiet = 0; if (s.pct !== run.pct) { run.pct = s.pct; prCareAgain(); } }
    else if (++quiet > 40) words = "stopped";   // it never began, or the app went away
  }
  pr.run = null;
  const ok = words === "Backup downloaded";
  if (prHost()) await prLoad().catch(() => {});
  prCareAgain();
  if (ok) prSay(words); else problem("The backup didn’t finish", words === "stopped" ? "Nothing was changed. Try again." : words);
}

/* ---- windows ---- */

const prHead = (h, x = "Cancel") => `<div class="pz-wt"><h2>${esc(h)}</h2><span class="pz-sp"></span><button type="button" class="pz-b" data-shut>${x}</button></div>`;
const prHome = { home: "#settings-subnav .on" };

function prNew() {
  return pzWindow("new", "New production", `${prHead("New production")}<form><div class="pz-wb"><label class="pr-l">Name<input class="pz-in" data-first autocomplete="off" placeholder="Working title is fine"></label><p class="pr-dm" role="status"></p></div>
    <div class="pz-wf"><span class="pz-sp"></span><button type="submit" class="pz-b main" disabled>Start</button></div></form>`, box => prNaming($("form", box), $(".pr-dm", box), "It opens right away. The one you have open stays as it is.", "/settings/productions"), prHome);
}
/* One box and one button: the name of a new production. */
function prNaming(form, say, hint, path) {
  const input = $("input", form), go = $("[type=submit]", form);
  const names = () => (pr.d?.projects || pr.menu?.projects || []).map(p => p.name.toLowerCase());
  const sync = (bad = "") => {
    const n = input.value.trim(), dup = n && names().includes(n.toLowerCase());
    say.textContent = bad || (dup ? "You already have a production with this name." : hint);
    say.classList.toggle("bad", !!(bad || dup)); say.classList.remove("up");
    go.disabled = !n || !!dup;
  };
  if (!pr.d && !pr.first) api("/api/projects").then(r => { pr.menu ||= r; sync(); }).catch(() => {});
  input.oninput = () => sync();
  form.onsubmit = async e => {
    e.preventDefault();
    const name = input.value.trim();
    if (go.disabled || !name) return;
    go.disabled = true;
    try { await prPost("/api/projects", { name }); prArrive(path, `${name} is open`); } catch (err) { sync(err.message); }
  };
  sync();
}

async function prCover(slug) {
  const p = prOf(slug);
  if (!p) return;
  let pics;
  try { pics = (await api(`/api/projects/covers?slug=${encodeURIComponent(slug)}`)).pictures; } catch (err) { return oops(err); }
  if (!pics.length) return prSay("It has no approved pictures yet");
  const was = p.cover, set = c => prPost("/api/projects/cover", { slug, ...(c ? { spec_id: c.spec_id, cand_id: c.cand_id } : {}) });
  return pzWindow(`cover=${slug}`, "Choose a cover", `${prHead("Choose a cover", "Close")}<div class="pz-wb"><p class="pr-dm">From your approved pictures. Until you choose, it’s the newest one.</p><div class="pr-cv">${pics.map((c, i) =>
    `<button type="button" data-i="${i}" aria-label="Picture ${i + 1} of ${pics.length}" aria-pressed="${c.cand_id === was?.cand_id && c.spec_id === was?.spec_id}"><img src="${esc(prPic(slug, c, "thumb"))}" alt="" loading="lazy"></button>`).join("")}</div></div>`, (box, close) => {
    $("[data-shut]", box).dataset.first = "";
    $$("[data-i]", box).forEach(b => b.onclick = async () => {
      close();
      if (b.getAttribute("aria-pressed") === "true" && was.chosen) return;
      try { await set(pics[+b.dataset.i]); await prLoad(); prSay("Cover changed", () => set(was?.chosen ? was : null)); } catch (err) { oops(err); }
    });
  }, { size: "lg", ...prHome });
}

function prDelete(slug) {
  const p = prOf(slug);
  if (!p || p.active) return prSay(p ? "Open another production first" : "That production isn’t here any more");
  return pzWindow(`delete=${slug}`, `Delete ${p.name}`, `<div class="pz-wt"><h2>Delete ${esc(p.name)}?</h2></div><div class="pz-wb"><p>Its screenplay, references, breakdowns, takes and boards are deleted. This can’t be undone.</p><div class="pr-bk" data-care="${esc(slug)}" data-act="Back up first"></div>
    <label class="pr-l">Type <span class="pr-q">${esc(p.name)}</span> to delete it<input class="pz-in" data-first autocomplete="off" spellcheck="false"></label><p class="pr-be bad" role="status"></p></div>
    <div class="pz-wf"><span class="pz-sp"></span><button type="button" class="pz-b" data-shut>Keep it</button><button type="button" class="pz-b main" data-f="go" disabled>Delete it</button></div>`, (box, close) => {
    const input = $("input", box), go = $("[data-f=go]", box), care = $(".pr-bk", box);
    const sync = () => { go.disabled = input.value.trim().toLowerCase() !== p.name.trim().toLowerCase() || pr.run?.slug === slug; };
    care.innerHTML = prCareIn(p, "Back up first");
    care.onclick = e => { if (e.target.closest("[data-a=back]")) prBackup(slug); if (e.target.closest("[data-a=put]")) { close(); prPut(slug); } };
    new MutationObserver(sync).observe(care, { childList: true });
    input.oninput = sync;
    const run = async () => {
      if (go.disabled) return;
      go.disabled = true;
      try { await prPost("/api/projects/delete", { slug, confirm_name: input.value }); close(); await prLoad(); prSay(`${p.name} deleted`); }
      catch (err) { $(".pr-be", box).textContent = err.message; sync(); }
    };
    go.onclick = run;
    input.onkeydown = e => { if (e.key === "Enter") run(); };
  }, prHome);
}

function prClear(what) {
  const s = pr.st, kept = what === "kept", n = s.rejected, h = kept ? "Delete what was kept?" : `Delete ${n} rejected take${n === 1 ? "" : "s"}?`;
  return pzWindow("clear", h, `<div class="pz-wt"><h2>${h}</h2></div><div class="pz-wb"><p>${kept ? "This is how productions were before you replaced them with a backup. Once it’s gone, you can’t put them back. " : "From all your productions. None of them are on a board, and your notes are kept. "}It frees ${prGB(s.kinds[what])}.${kept ? "" : " This can’t be undone."}</p></div>
    <div class="pz-wf"><span class="pz-sp"></span><button type="button" class="pz-b" data-shut data-first>Keep them</button><button type="button" class="pz-b main" data-f="go">Delete them</button></div>`, (box, close) => {
    $("[data-f=go]", box).onclick = async () => {
      close();
      try { const r = await api("/api/storage/clear", { method: "POST", json: { what } }); pr.st = null; await prLoad(); prSay(`${prGB(r.freed)} freed`); }
      catch (err) { oops(err); }
    };
  }, prHome);
}

/* The one way to bring a backup in. The file is sent once and read; nothing
   changes until the button that says what it will do. */
async function prBackupWindow(target = null) {
  if (!pr.d && !pr.first) try { pr.d = await api("/api/projects/summary"); } catch { /* it can still be added */ }
  // Leaving the page is closing the window. The server cannot tell by itself.
  const gone = e => { if (!e.persisted && !busy && info?.token) navigator.sendBeacon("/api/projects/import/forget", new Blob([JSON.stringify({ token: info.token })], { type: "application/json" })); };
  addEventListener("pagehide", gone);
  let info = null, busy = false, stop = null, how = target == null ? "add" : "swap", which = target;
  const list = pr.first ? [] : pr.d?.projects || [];
  await pzWindow("backup", "Open a backup", `${prHead("Open a backup")}<div class="pz-wb"></div><div class="pz-wf" hidden></div>`, (box, close) => {
    const body = $(".pz-wb", box), foot = $(".pz-wf", box), shut = $("[data-shut]", box);
    shut.dataset.first = "";
    const drop = (bad = "") => {
      foot.hidden = true;
      body.innerHTML = `<div class="pr-dz"><h2>Drop the backup here</h2><p>It’s a .zip file named screenboard-backup.</p><button type="button" class="pz-b main" data-f="pick">Choose a file</button><input type="file" accept=".zip,application/zip" hidden></div><p class="pr-be${bad ? " bad" : ""}" role="status">${esc(bad)}</p>`;
      const file = $("input", body), dz = $(".pr-dz", body);
      $("[data-f=pick]", body).onclick = () => file.click();
      file.onchange = () => file.files[0] && read(file.files[0]);
      box.ondragover = e => { e.preventDefault(); dz.classList.add("on"); };
      box.ondragleave = e => { if (!box.contains(e.relatedTarget)) dz.classList.remove("on"); };
      box.ondrop = e => { e.preventDefault(); dz.classList.remove("on"); const f = e.dataTransfer.files[0]; if (f) read(f); };
    };
    const read = async f => {
      const fd = new FormData();
      fd.append("file", f);
      box.ondrop = e => e.preventDefault();
      $("[data-f=pick]", body).disabled = true;
      const say = $(".pr-be", body);
      say.classList.remove("bad"); say.textContent = `Reading ${f.name}`;
      stop = new AbortController();
      try {
        info = await api("/api/projects/import/inspect", { method: "POST", body: fd, signal: stop.signal });
        if (!box.isConnected) return forget();
        ask();
      } catch (err) {
        if (box.isConnected) drop(err.status === 422 ? `${f.name} isn’t a Screenboard backup. Nothing was changed.` : err.status ? err.message : "The file couldn’t be sent. Nothing was changed. Try again.");
      }
    };
    const ask = () => {
      const when = info.backed_up_at && new Date(info.backed_up_at);
      const opt = (v, t, d) => `<label class="pr-rd"><input type="radio" name="pr-how" value="${v}"${how === v ? " checked" : ""}><span><b>${t}</b><small>${d}</small></span></label>`;
      body.innerHTML = `<div class="pr-in"><div class="pr-hd"><b>${esc(info.name)}</b><span>${when && !isNaN(when) ? `Backed up ${when.toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric" })}, ` : ""}${prGB(info.size)}</span></div>${opt("add", "Add it as a new production", "Nothing you have changes.")}${
        list.length ? `${opt("swap", "Replace a production with it", "What’s there now is kept, so you can put it back.")}<select class="pz-sel" aria-label="Replace which one?"><option value="">Replace which one?</option>${list.map((p, i) => `<option value="${i}"${p.slug === which ? " selected" : ""}>${esc(p.name)}</option>`).join("")}</select>` : ""}</div>`;
      foot.hidden = false;
      foot.innerHTML = `<p class="pz-dim" role="status"></p><span class="pz-sp"></span><button type="button" class="pz-b main" data-f="go"></button>`;
      $$("[name=pr-how]", body).forEach(r => r.onchange = () => { how = r.value; sync(); });
      const sel = $("select", body);
      if (sel) sel.onchange = () => { which = sel.value === "" ? null : list[+sel.value].slug; sync(); };
      $("[data-f=go]", foot).onclick = run;
      sync();
      $("[name=pr-how]:checked", body).focus({ preventScroll: true });
    };
    const sync = (bad = "") => {
      const swap = how === "swap", p = swap && which != null ? list.find(x => x.slug === which) : null, sel = $("select", body), go = $("[data-f=go]", foot), say = $("p", foot);
      if (sel) sel.hidden = !swap;
      const wait = p?.making ? prDoing(p)[1] : "";
      say.textContent = busy ? "" : bad || wait || (swap && !p ? "Choose which one to replace." : "");
      say.classList.toggle("bad", !!bad && !busy);
      go.textContent = busy ? swap ? "Replacing" : "Adding" : swap ? p ? `Replace ${p.name}` : "Replace" : "Add it";
      go.disabled = busy || (swap && !p) || !!wait;
      shut.disabled = busy;
      $$("input, select", body).forEach(x => x.disabled = busy);
    };
    const run = async () => {
      const swap = how === "swap", fd = new FormData();
      fd.append("token", info.token);
      if (swap) fd.append("slug", which);
      busy = true; sync();
      try {
        const r = await api(swap ? "/api/projects/import" : "/api/projects/restore", { method: "POST", body: fd });
        info = null; busy = false;
        if (!swap) { close(); return prOpen(r.slug, { words: `${r.name} added` }); }
        if (r.was_active) return prArrive("/settings/productions", `${r.name} was replaced`);
        close();
        if (prHost()) await prLoad();
        prSay(`${r.name} was replaced`);
      } catch (err) { busy = false; sync(err.message); }
    };
    drop();
  }, { mayClose: () => !busy, ...prHome });
  const forget = () => { if (info?.token) prPost("/api/projects/import/forget", { token: info.token }).catch(() => {}); info = null; };
  removeEventListener("pagehide", gone);
  stop?.abort();
  forget();
}

/* ---- the menu under the name ---- */

function prMenuClose(focus = false) {
  const m = $("#pr-menu");
  if (!m) return;
  m.remove();
  const b = $("#brand-menu");
  b.setAttribute("aria-expanded", "false");
  if (focus) b.focus();
}
function prMenuDraw() {
  const m = $("#pr-menu");
  if (!m) return;
  const at = m.contains(document.activeElement) ? document.activeElement.dataset.m : null;
  m.innerHTML = pr.menu.projects.map((p, i) => `<button type="button" role="menuitem" data-m="${i}"${p.active ? ` class="on" aria-current="true"` : ""}${p.error && !p.active ? " disabled" : ""}><span class="th${p.cover || p.at === undefined ? "" : p.script && !p.error ? " pg" : " no"}">${
    p.cover ? `<img src="${esc(prPic(p.slug, p.cover, "thumb"))}" alt="">` : ""}</span><span class="t"><b>${esc(p.name)}</b><small>${esc(p.error ? "Can’t be opened" : p.active ? "Open now" : p.next?.text || " ")}</small></span></button>`).join("")
    + `<button type="button" role="menuitem" class="al" data-m="new">New production</button><button type="button" role="menuitem" class="al" data-m="all">All productions</button>`;
  if (at != null) $(`[data-m="${at}"]`, m)?.focus({ preventScroll: true });
}
async function prMenuOpen() {
  if (pr.first) return prNudge();
  if ($("#pr-menu")) return prMenuClose(true);
  const b = $("#brand-menu"), m = document.createElement("span");
  m.id = "pr-menu"; m.className = "pmn-m"; m.setAttribute("role", "menu");
  b.after(m);
  b.setAttribute("aria-expanded", "true");
  m.onclick = e => {
    const x = e.target.closest("[data-m]")?.dataset.m;
    if (x == null) return;
    const p = pr.menu.projects[x];
    prMenuClose(!!p?.active);
    if (x === "new") openProductions(["new", ""]);
    else if (x === "all") openProductions();
    // The same stage of the other one; what was open in it is its own.
    else if (!p.active) prOpen(p.slug, { path: activeView === "settings" ? "/settings/productions" : `/${VIEW_PATH[activeView]}` });
  };
  m.onkeydown = e => {
    if (e.key === "Escape") { e.stopPropagation(); prMenuClose(true); }
    else if (e.key === "Tab") prMenuClose(true);
    else prSteps(e, m);
  };
  try {
    // The names at once; the pictures and what is next follow.
    const quick = await api("/api/projects");
    if (!m.isConnected) return;
    pr.menu = { projects: [...quick.projects].sort((a, c) => c.active - a.active) };
    prMenuDraw();
    ($(".on", m) || $("button", m)).focus({ preventScroll: true });
    const full = await api("/api/projects/summary");
    if (!m.isConnected) return;
    pr.menu = full;
    prMenuDraw();
    if (!m.contains(document.activeElement)) ($(".on", m) || $("button", m)).focus({ preventScroll: true });
  } catch (err) { prMenuClose(); oops(err); }
}
document.addEventListener("click", e => { if (!e.target.closest(".pmn")) prMenuClose(); });

/* ---- the first screen ---- */

/* A stage was pressed before there is a production for it. */
function prNudge() {
  const say = $("#pr-first-say");
  if (!$("#pr-first input").value.trim()) { say.textContent = "Name your production first."; say.classList.add("up"); }
  $("#pr-first input").focus();
}
function prFirst() {
  pr.first = true;
  activeView = document.body.dataset.view = "settings";
  $('#tools-nav [data-view="settings"]').classList.add("active");
  $("#main").innerHTML = `<div class="pz prd"><div class="pr-m pr-1"><h1>What are you making?</h1><p>A production holds one screenplay and everything you make from it. You can add more later.</p>
    <form id="pr-first"><label>Name<input class="pz-in" autocomplete="off" placeholder="Working title is fine"></label><button type="submit" class="pz-b main lg" disabled>Start</button></form>
    <p class="pr-hint" id="pr-first-say" role="status"></p><p class="pr-else">Moving from another computer?<button type="button" class="pz-t" id="pr-first-backup">Open a backup</button></p></div></div>`;
  prOpeners();
  prNaming($("#pr-first"), $("#pr-first-say"), "Give it a name to start. You can change it any time.", "/screenplay");
  $("#pr-first-backup").onclick = () => prBackupWindow();
  document.addEventListener("click", e => {
    if (!e.target.closest("#nav button, #tools-nav button, #engine-dots button")) return;
    e.stopPropagation(); e.preventDefault();
    prNudge();
  }, true);
  updateBand();
  if (new URLSearchParams(location.search).has("backup")) prBackupWindow(); else $("#pr-first input").focus();
}
