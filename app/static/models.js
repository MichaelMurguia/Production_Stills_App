/* Settings, Models (2026-12-30): the model used for text, the one used for
   images, and the accounts they go through. Which model is in use, and
   whether it can run, is worked out by the server (app/model_choice.py).
   Loaded before app.js; its helpers are globals. */

const MD_ACC = [
  { k: "openrouter", n: "OpenRouter", s: "One sign-in for models from many companies", ini: "OR", g: "ti", bill: "openrouter.ai/activity", site: "openrouter.ai" },
  { k: "openai", n: "OpenAI", s: "ChatGPT, GPT Image", ico: "openai", g: "ti", keys: "platform.openai.com/api-keys", bill: "platform.openai.com/usage", site: "platform.openai.com" },
  { k: "gemini", n: "Google", s: "Gemini, Nano Banana", ico: "gemini-color", g: "ti", keys: "aistudio.google.com/apikey", bill: "aistudio.google.com/usage", site: "aistudio.google.com" },
  { k: "anthropic", n: "Anthropic", s: "Claude", ico: "claude-color", g: "t", keys: "console.anthropic.com/settings/keys", bill: "console.anthropic.com/settings/billing", site: "console.anthropic.com" },
  { k: "fal", n: "fal.ai", s: "Image models from many companies", ini: "FAL", g: "i", keys: "fal.ai/dashboard/keys", bill: "fal.ai/dashboard/billing", site: "fal.ai" },
];
const MD_GIVES = { ti: "Text and images", t: "Text only", i: "Images only" };
const MD_JOBS = {
  text: { t: "Text model", d: "Used to read the screenplay and write breakdowns and descriptions", need: "OpenRouter, OpenAI, Google or Anthropic", stop: "Nothing can be read or written until this is fixed.", field: "narrative_provider" },
  image: { t: "Image model", d: "Used for every new take. You can switch on any take", need: "OpenRouter, OpenAI, Google or fal.ai", stop: "No takes can be made until this is fixed.", field: "preferred_provider" },
};
/* Who makes a model: the name to say, and its picture or its letters. */
const MD_BY = {
  openai: ["OpenAI", "openai"], google: ["Google", "gemini-color"], anthropic: ["Anthropic", "claude-color"], qwen: ["Qwen", "qwen-color"], alibaba: ["Qwen", "qwen-color"],
  "x ai": ["xAI", "xai"], xai: ["xAI", "xai"], nvidia: ["NVIDIA", "nvidia-color"], microsoft: ["Microsoft", "", "MS"], "black forest labs": ["Black Forest Labs", "", "BFL"], bytedance: ["ByteDance", "", "BD"], "bytedance seed": ["ByteDance", "", "BD"],
  ideogram: ["Ideogram", "", "ID"], recraft: ["Recraft", "", "RC"], stability: ["Stability", "", "ST"], hidream: ["HiDream", "", "HD"], "fal community": ["fal.ai community", "", "FAL"],
};
const md = { d: null, more: false, q: "", f: { r: true }, cat: null, extra: [], want: null, note: 0, shown: 0 };
const mdHost = () => $("#md");
const mdRuns = s => s === "ok" || s === "no_network";
const mdAcc = k => MD_ACC.find(a => a.k === k) || { k, n: md.d?.own.find(o => `custom:${o.id}` === k)?.name || "Your own server", ini: "YOU", g: "i", own: true };
const mdBy = d => { const k = String(d || "").toLowerCase().replace(/[-_]+/g, " ").trim(); return MD_BY[k] || [k.replace(/\b\w/g, c => c.toUpperCase()), "", k.split(" ").map(w => w[0]).join("").slice(0, 3).toUpperCase()]; };
const mdIcon = (ico, ini) => `<span class="md-ic">${ico ? `<img src="/provider-icons/${ico}.png" alt="">` : esc(ini || "")}</span>`;
const mdModelIcon = m => {
  if (m.by) { const b = mdBy(m.by); return mdIcon(b[1], b[2]); }
  const a = mdAcc(m.account);
  // Through OpenRouter the text model is still ChatGPT.
  return /^ChatGPT/.test(m.name) ? mdIcon("openai") : mdIcon(a.ico, m.id === "mock" ? "–" : a.ini);
};
const mdSize = px => px >= 3840 ? "Up to 4K" : px >= 2048 ? "Up to 2K" : px ? "Up to 1K" : "Size not listed";
const mdVia = m => m.account.startsWith("custom:") ? "On your own server" : m.id === "mock" ? "Free, for testing" : `Through ${mdAcc(m.account).n}`;
const mdB = (a, t, { v = "", c = "", off = false, label = "" } = {}) => `<button type="button" class="pz-b${c ? " " + c : ""}" data-a="${a}" data-v="${esc(v)}"${label ? ` aria-label="${esc(label)}"` : ""}${off ? " disabled" : ""}>${esc(t)}</button>`;
const mdOut = `<svg width="15" height="15" viewBox="0 0 15 15" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M5 1H1v13h13v-4M8 1h6v6M14 1L6 9"></path></svg>`;
const mdWhen = iso => {
  const t = new Date(iso);
  if (!iso || isNaN(t)) return "";
  const day = d => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime(), gone = Math.round((day(new Date()) - day(t)) / 864e5);
  const at = t.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  return `${gone === 0 ? "Today" : gone === 1 ? "Yesterday" : t.toLocaleDateString([], { month: "short", day: "numeric", ...(gone > 300 ? { year: "numeric" } : {}) })}, ${at}`;
};

/* ---- addresses: ?connect=anthropic, ?account=openai, /more?q=flux ---- */

const MD_KEYS = ["q", "connected", "set", "signin", "connect", "account"];
function mdRouteFrom(rest, search) {
  const p = new URLSearchParams(search);
  md.more = rest === "more";
  md.q = md.more ? p.get("q") || "" : "";
  md.want = { connected: p.get("connected") || "", set: (p.get("set") || "").split(",").filter(Boolean), failed: p.get("signin") === "failed",
    open: ["connect", "account"].map(k => [k, p.get(k)]).find(x => x[1]) };
}
const mdQuery = () => (md.more && md.q.trim() ? [["q", md.q.trim()]] : []);

/* Every "Open Settings" and "Connect a model" comes here, and opens on the
   account that needs fixing when there is one. */
async function openModels(kind = "") {
  uiSet("settingsTab", "models");
  Object.assign(md, { more: false, want: { fix: kind || "any" } });
  await showView("settings");
}

/* ---- the page ---- */

async function renderModels() {
  const want = md.want || {};
  md.want = null;
  const host = mdHost();
  host.onclick = mdClick;
  host.oninput = mdFind;
  MODAL_OPENERS.text = () => mdChoose("text");
  MODAL_OPENERS.image = () => mdChoose("image");
  MODAL_OPENERS.own = mdOwn;
  MODAL_OPENERS.connect = k => mdConnect(k);
  MODAL_OPENERS.account = k => mdManage(k);
  await mdLoad();
  if (!host.isConnected) return;
  md.failed = !!want.failed;
  if (md.more) await mdCatalog();
  if (!host.isConnected) return;
  mdDraw();
  if (want.connected) mdConnected(want.connected, want.set);
  else if (want.failed && !md.d.first) mdSay("The sign-in didn’t finish. OpenRouter sent you back without connecting", null, true);
  else if (want.open) MODAL_OPENERS[want.open[0]](want.open[1]);
  else if (want.fix && !md.d.first) {
    const bad = (want.fix === "any" ? ["text", "image"] : [want.fix]).map(j => md.d[j]).find(m => ["refused", "gone"].includes(m.state) && MD_ACC.some(a => a.k === m.account && a.keys));
    if (bad) mdConnect(bad.account);
  }
}
const mdLoad = async () => { md.d = await api("/api/models"); };
/* After anything here changes: this page, and the lights in the header. */
async function mdRefresh() {
  await mdLoad();
  if (!mdHost()) return;
  mdDraw();
  updateBand();
}

function mdDraw() {
  const host = mdHost(), at = document.activeElement?.closest?.("#md [data-a]"), key = at && [at.dataset.a, at.dataset.v];
  host.innerHTML = md.more ? mdMoreHtml() : mdHomeHtml();
  $("#set-storage").hidden = md.more;
  if (md.more) mdRows();
  if (key) $$("[data-a]", host).find(b => b.dataset.a === key[0] && b.dataset.v === key[1])?.focus({ preventScroll: true });
}

function mdHomeHtml() {
  const d = md.d, runs = d.images.filter(m => mdRuns(m.state));
  const accs = [...MD_ACC, ...d.own.map(o => ({ ...mdAcc(`custom:${o.id}`), k: `custom:${o.id}`, s: o.model }))].filter(a => !d.first || a.k !== "openrouter");
  return `<div class="md-m">${d.first ? `<section class="md-1"><h1>Connect a model to start</h1><p>You need one to read your screenplay and one to make pictures. You connect an account of your own, and that company charges you for what you use.</p>
    ${md.failed ? `<div class="md-al" role="alert"><b>The sign-in didn’t finish</b><p>OpenRouter sent you back without connecting. Nothing was saved or charged.</p></div>` : ""}
    <div class="md-or"><div><h2>OpenRouter</h2><p>The quickest way. One sign-in covers both, with models from many companies, and there is no key to copy.</p></div><button type="button" class="pz-b main lg" id="md-signin" data-a="connect" data-v="openrouter">Sign in with OpenRouter</button></div></section>`
    : `<section class="md-js">${mdJob("text")}${mdJob("image")}</section>`}
    <section class="md-s"><div class="md-sh"><h2>${d.first ? "Or use an account you already have" : "Accounts"}</h2>${d.first ? "" : "<p>Each company charges you for what you use</p>"}</div>
      <ul class="md-ac" id="md-accounts">${accs.map(mdAccount).join("")}
        <li>${mdIcon("", "+")}<div class="nm"><b>${d.own.length ? "Another server of your own" : "Your own server"}</b><span>A model you run or rent yourself</span></div><span class="gv">Images only</span><span class="md-st no"></span>${mdB("own", "Connect", { label: "Connect your own server" })}</li></ul></section>
    ${runs.length ? `<section class="md-s"><div class="md-sh"><h2>Your image models</h2><p>The ones you can pick for a take</p><span class="pz-sp"></span>${mdB("more", "Find more")}</div><ul class="md-my">${runs.map(m =>
      `<li>${mdModelIcon(m)}<div><b>${esc(m.name)}</b><span>${esc(m.old ? "Being retired" : m.id === d.image.id ? "In use" : m.refs ? mdVia(m) : "Can’t use reference pictures")}</span></div></li>`).join("")}</ul></section>` : ""}</div>`;
}

/* One of the two models in use, and what it needs. */
function mdJob(job) {
  const J = MD_JOBS[job], m = md.d[job], can = md.d[`${job}s`].filter(x => mdRuns(x.state) && x.id !== m.id && x.id !== "mock" && !x.old), via = mdVia(m);
  const acc = m.account ? mdAcc(m.account) : null, own = acc?.own;
  let w = "", d = "", c = "", b = [mdB("choose", "Change", { v: job, label: `Change the ${job} model` })];
  if (m.state === "none") {
    [w, d, c] = ["Nothing chosen yet", can.length ? "Choose one to go on." : `Connect ${J.need} below.`, "need"];
    b = can.length ? [mdB("choose", "Choose one", { v: job, c: "main" })] : [];
  } else if (m.state === "refused" || m.state === "gone") {
    const bad = m.state === "refused";
    [w, d, c] = bad ? ["Its key was refused", J.stop, "bad"] : ["Its account isn’t connected", own ? "Connect your own server again, or choose another." : `Connect ${acc.n} again, or choose another.`, ""];
    b = [own ? mdB(bad ? "manage" : "own", bad ? "See the server" : "Connect it", { v: m.account, c: "main" })
      : mdB("connect", bad && acc.keys ? "Use a new key" : bad ? "Sign in again" : `Connect ${acc.n}`, { v: m.account, c: "main" })];
    if (can.length) b.push(mdB("use", `Use ${can[0].name} instead`, { v: `${job}|${can[0].id}` }));
  } else if (m.state === "off") [w, d] = ["Key saved, but off in this session", "Start the app with .\\dev.bat --keys to use it."];
  else if (m.state === "unlisted" || m.old) {
    [w, d, c] = m.old ? ["This model is being retired", "It may stop working soon. Choose another before your next takes.", "need"]
      : ["This model is no longer offered", J.stop.replace("until this is fixed", "until you choose another"), "bad"];
    b = [mdB("choose", "Choose another", { v: job, c: "main" })];
  } else if (job === "image" && !m.refs) [w, d] = ["It can’t use your reference pictures", "People and vehicles may not match."];
  return `<div class="md-j${c ? " " + c : ""}" data-j="${job}"><h2>${J.t}</h2><p class="d">${J.d}</p>${m.id ? `<div class="md-cu">${mdModelIcon(m)}<div><b>${esc(m.name)}</b><span>${esc(via)}${job === "image" && m.id !== "mock" ? `. ${mdSize(m.px)}` : ""}</span></div></div>` : ""}${
    w ? `<div class="md-w" role="status"><b>${w}</b><p>${esc(d)}</p></div>` : ""}<div class="rw">${b.join("")}</div></div>`;
}
const MD_STATE = { ok: ["Connected", "ok"], refused: ["Key refused", "bad"], no_network: ["No connection", "wt"], off: ["Off in this session", "wt"], gone: ["", "no"] };
function mdAccount(a) {
  const s = md.d.accounts[a.k] || { state: "gone", uses: [] }, st = MD_STATE[s.state], off = s.state === "gone";
  return `<li data-acc="${esc(a.k)}">${mdIcon(a.ico, a.ini)}<div class="nm"><b>${esc(a.n)}</b><span>${esc(a.s)}</span></div><span class="gv">${MD_GIVES[a.g]}</span><span class="md-st ${st[1]}">${s.state === "ok" && s.uses.length ? "In use" : st[0]}</span>${
    mdB(off ? "connect" : "manage", off ? "Connect" : "Manage", { v: a.k, label: `${off ? "Connect" : "Manage"} ${a.n}` })}</li>`;
}

function mdClick(e) {
  const b = e.target.closest("[data-a]");
  if (!b || b.disabled) return;
  const v = b.dataset.v;
  ({ choose: () => mdChoose(v), connect: () => mdConnect(v), manage: () => mdManage(v), own: () => mdOwn(), more: mdOpenMore,
    use: () => { const [job, ...id] = v.split("|"); mdPick(job, md.d[`${job}s`].find(m => m.id === id.join("|"))); },
    home: () => { md.more = false; md.q = ""; mdDraw(); syncUrl(true); scrollTo(0, 0); },
    filter: () => { md.f[v] = !md.f[v]; mdDraw(); }, clear: () => { md.f = {}; md.q = ""; mdDraw(); syncUrl(); },
    add: () => mdAdd(v, true), remove: () => mdAdd(v, false), sample: () => mdSample(v),
  })[b.dataset.a]?.();
}

function mdSay(words, undo = null, bad = false) {
  $("#md-note")?.remove();
  clearTimeout(md.note);
  const n = document.createElement("div");
  n.id = "md-note"; n.className = "pz";
  n.innerHTML = `<div class="pz-note${bad ? " err" : ""}" role="status">${esc(words)}${undo ? ` <button type="button" class="pz-t">Undo</button>` : ""}</div>`;
  document.body.append(n);
  if (undo) $("button", n).onclick = async () => {
    n.remove();
    try { await undo(); await mdRefresh(); mdSay("Put back"); } catch (err) { mdSay(err.message, null, true); }
  };
  md.note = setTimeout(() => n.remove(), undo ? 8000 : 4000);
}

/* ---- choosing ---- */

const mdSave = json => api("/api/settings", { method: "POST", json });
async function mdPick(job, m, extra = {}) {
  const J = MD_JOBS[job], was = md.d[job].id, chat = md.d.openai_text === md.d.openai_text_default ? "" : md.d.openai_text;
  try { await mdSave({ [J.field]: m.id, ...extra }); await mdRefresh(); } catch (err) { return mdSay(err.message, null, true); }
  mdSay(`${J.t} is now ${md.d[job].name}`, was ? () => mdSave({ [J.field]: was, ...("openai_chat_model" in extra ? { openai_chat_model: chat } : {}) }) : null);
}
function mdChoose(job) {
  const text = job === "text", cur = md.d[job], list = md.d[`${job}s`].filter(m => m.id !== "mock" || md.d.images.length === 1 || cur.id === "mock" || !text);
  if (cur.id && !list.some(m => m.id === cur.id)) list.unshift(cur);
  const row = m => {
    const on = m.id === cur.id, off = !mdRuns(m.state) && !on;
    const say = on ? "In use" : m.state === "refused" ? "Key refused" : m.state === "off" ? "Off in this session" : m.old ? "Being retired" : m.price ? `About $${m.price} a picture` : "";
    return `<button type="button" class="${on ? "on" : ""}" data-id="${esc(m.id)}" aria-pressed="${on}"${off ? " disabled" : ""}>${mdModelIcon(m)}<span class="nm"><b>${esc(m.name)}</b><span>${text ? "" : m.refs ? "" : "Can’t use reference pictures. "}${esc(mdVia(m))}${text || m.id === "mock" ? "" : `. ${mdSize(m.px)}`}</span></span><em>${esc(say)}</em></button>`;
  };
  const other = text && mdRuns(md.d.accounts.openai.state) ? `<button type="button" data-id="*">${mdIcon("openai")}<span class="nm"><b>Another OpenAI model…</b><span>Use its model ID</span></span><em></em></button>` : "";
  return pzWindow(job, text ? "Choose a text model" : "Choose an image model", `${pzTop(text ? "Choose a text model" : "Choose an image model")}<div class="pz-wb md-pk">${list.map(row).join("")}${other}</div>
    <div class="pz-wf"><p class="pz-dim">${text ? "Used from the next thing you ask for" : "Takes you already have don’t change"}</p><span class="pz-sp"></span><button type="button" class="pz-t" data-f="far">${text ? "Connect another account" : "Find more image models"}</button></div>`, (box, close) => {
    $("[data-shut]", box).dataset.first = "";
    $$("[data-id]", box).forEach(b => b.onclick = () => {
      close();
      if (b.dataset.id === "*") return setTimeout(mdTextId, 60);
      if (b.dataset.id !== cur.id) mdPick(job, list.find(m => m.id === b.dataset.id));
    });
    $("[data-f=far]", box).onclick = () => { close(); setTimeout(() => text ? $("#md-accounts")?.scrollIntoView({ block: "center" }) : mdOpenMore(), 60); };
  }, { home: `#md [data-a=choose][data-v=${job}]` });
}
function mdTextId() {
  return pzWindow("text-id", "Another OpenAI model", `${pzTop("Another OpenAI model")}<div class="pz-wb"><label><span>Model ID</span><input class="pz-in" data-first autocomplete="off" spellcheck="false" placeholder="${esc(md.d.openai_text_default)}" value="${esc(md.d.openai_text === md.d.openai_text_default ? "" : md.d.openai_text)}"></label></div>
    <div class="pz-wf"><p class="pz-dim">Leave it empty for ${esc(md.d.openai_text_default)}</p><span class="pz-sp"></span><button type="button" class="pz-b main" data-f="go">Use it</button></div>`, (box, close) => {
    const go = () => { const id = $("input", box).value.trim(); close(); mdPick("text", { id: "openai" }, { openai_chat_model: id === md.d.openai_text_default ? "" : id }); };
    $("[data-f=go]", box).onclick = go;
    $("input", box).onkeydown = e => { if (e.key === "Enter") go(); };
  }, { home: "#md [data-a=choose]" });
}

/* ---- connecting ---- */

/* The key goes to the server and nowhere else: it is checked there, and
   saved only when it works and this window is still open. */
async function mdConnect(k) {
  if (k === "openrouter") {
    try { location.href = (await api("/api/connectors/openrouter/auth")).url; } catch (err) { mdSay(err.message, null, true); }
    return;
  }
  const a = MD_ACC.find(x => x.k === k && x.keys);
  if (!a) return;
  const again = (md.d.accounts[k] || {}).state !== "gone", title = `${again ? "New key for" : "Connect"} ${a.n}`;
  let open = true, busy = false;
  const stop = new AbortController();
  await pzWindow(`connect=${k}`, title, `<div class="pz-wt"><h2>${title}</h2><span class="pz-sp"></span><button type="button" class="pz-b" data-shut>Cancel</button></div>
    <div class="pz-wb md-co"><ol><li><b>Make a key on ${a.n}’s site</b><p>Sign in there, create a new key and copy it. A key is a long password that lets this app use your account.</p><a class="pz-b" href="https://${a.keys}" target="_blank" rel="noopener">Open ${a.site}${mdOut}</a></li>
      <li><label><b>Paste it here</b><input class="pz-in" type="password" autocomplete="off" data-first></label><p class="km" role="status"></p></li></ol></div>
    <div class="pz-wf"><p class="pz-dim">Kept in this app only, and sent only to ${a.n}.</p><span class="pz-sp"></span><button type="button" class="pz-b main" data-f="go" disabled>Connect</button></div>`, (box, close) => {
    const input = $("input", box), go = $("[data-f=go]", box), say = $(".km", box);
    const tell = (t, bad = false) => { say.textContent = t; say.classList.toggle("bad", bad); };
    const sync = () => { go.disabled = busy || !input.value.trim(); go.textContent = busy ? "Checking" : "Connect"; };
    input.oninput = () => { tell(""); sync(); };
    const run = async () => {
      const key = input.value.trim();
      if (busy || !key) return;
      if (/\s/.test(key)) return tell("That isn’t a key. A key has no spaces.", true);
      busy = true; sync(); tell(`Checking with ${a.n}. This is free.`);
      try {
        await api("/api/settings/test", { method: "POST", json: { provider: k, key }, signal: stop.signal });
        if (!open) return;
        const r = await api("/api/models/connect", { method: "POST", json: { account: k, key } });
        input.value = "";
        md.d = r.page;
        if (mdHost()) { mdDraw(); updateBand(); }
        if (open) mdConnectedIn(box, close, k, r.set);
      } catch (err) {
        if (!open) return;
        busy = false; sync();
        tell(err.status === 400 ? `${a.n} refused this key. Copy it again, all of it.` : err.status === 422 ? err.message : `Couldn’t reach ${a.n}. Check your connection, then try again.`, true);
        input.focus();
      }
    };
    go.onclick = run;
    input.onkeydown = e => { if (e.key === "Enter") { e.preventDefault(); run(); } };
  }, { home: `#md [data-v="${k}"]` });
  open = false;
  stop.abort();
}
/* What connecting did: which models are in use now. */
function mdConnectedHtml(k, set) {
  const a = mdAcc(k), d = md.d, name = j => `<p>Your ${j} model is <b>${esc(d[j].name)}</b>.</p>`;
  const lines = set.map(name);
  if (set.length || !d.text.id || !d.image.id) ["text", "image"].forEach(j => { if (!d[j].id) lines.push(`<p>You still need ${j === "text" ? "a text" : "an image"} model.</p>`); });
  if (!lines.length) lines.push("<p>Your models haven’t changed. Use <b>Change</b> to switch to one of these.</p>");
  return `<div class="pz-wt"><h2>Connected</h2></div><div class="pz-wb md-ok"><p class="big">${esc(a.n)} is connected</p>${lines.join("")}${a.site ? `<p class="q">A key can work even when the account has no credit. If takes stop, add credit at ${a.site}.</p>` : ""}</div>
    <div class="pz-wf"><span class="pz-sp"></span><button type="button" class="pz-b main" data-f="done">Done</button></div>`;
}
function mdConnectedIn(box, close, k, set) {
  $(".pz-win", box).innerHTML = mdConnectedHtml(k, set);
  const b = $("[data-f=done]", box);
  // Its models are the user's to add, so that is where Done goes.
  b.onclick = () => { close(); if (k === "fal" && !md.more) setTimeout(mdOpenMore, 60); else if (md.more) mdCatalog().then(mdDraw); };
  b.focus();
}
const mdConnected = (k, set) => pzWindow("connected", "Connected", "", (box, close) => mdConnectedIn(box, close, k, set), { home: "#md [data-a=manage]" });

/* ---- managing ---- */

function mdManage(k) {
  const a = mdAcc(k), of = () => md.d.accounts[k], own = md.d.own.find(o => `custom:${o.id}` === k);
  if (!of() || of().state === "gone") return a.own ? mdOwn() : mdConnect(k);
  let note = "", busy = false;
  const cid = k === "openrouter" || k === "fal";
  return pzWindow(`account=${k}`, a.n, `${pzTop(a.n)}<div class="pz-wb"></div><div class="pz-wf md-mf"></div>`, (box, close) => {
    $("[data-shut]", box).dataset.first = "";
    const draw = () => {
      const s = of(), used = s.uses.map(u => `${u.name} for ${u.job === "text" ? "text" : "images"}`).join(", ");
      const checked = s.state === "off" ? "Not in this session" : !s.tested || !s.at ? "Not checked yet" : `${mdWhen(s.at)}. ${s.state === "refused" ? "The key was refused" : s.state === "no_network" ? "No connection" : "It works"}`;
      $(".pz-wb", box).innerHTML = `<dl class="md-dl"><dt>Used for</dt><dd>${esc(used || "Nothing right now")}</dd>${own ? `<dt>Address</dt><dd>${esc(own.address)}</dd><dt>Model</dt><dd>${esc(own.model)}</dd>` : ""}<dt>Key</dt><dd>${
        s.state === "refused" ? "Refused" : s.outside ? "Set outside the app" : k === "openrouter" ? "Signed in" : s.ends ? `Ends in <span class="md-key">${esc(s.ends)}</span>` : "Saved"}</dd><dt>Last checked</dt><dd role="status">${esc(note || checked)}</dd></dl>`;
      const free = !s.outside && s.state !== "off";
      $(".md-mf", box).innerHTML = `${s.state === "off" ? "" : `<button type="button" class="pz-b" data-f="check">${busy ? "Checking" : "Check it now"}</button>`}${
        free && !own ? `<button type="button" class="pz-b" data-f="new">${a.keys ? "Use a new key" : "Sign in again"}</button>` : ""}${
        a.bill ? `<a class="pz-b" href="https://${a.bill}" target="_blank" rel="noopener">See charges</a>` : ""}<span class="pz-sp"></span>${free ? `<button type="button" class="pz-t" data-f="off">Disconnect</button>` : ""}`;
      const on = (f, go) => { const b = $(`[data-f=${f}]`, box); if (b) b.onclick = go; };
      on("check", async () => {
        if (busy) return;
        busy = true; note = `Checking with ${a.n}`; draw();
        let bad = "";
        try {
          const r = cid ? await api(`/api/connectors/${k}/refresh`, { method: "POST" }) : await api("/api/settings/test", { method: "POST", json: { provider: k } });
          if (r.status === "NO_NETWORK") bad = "net";
        } catch (err) { bad = err.status === 400 ? "key" : "net"; }
        try { await mdRefresh(); } catch { /* the page keeps what it had */ }
        busy = false; note = bad === "net" ? `Couldn’t reach ${a.n}. Try again` : "";
        if (box.isConnected) { draw(); $("[data-f=check]", box)?.focus(); }
      });
      on("new", () => { close(); setTimeout(() => mdConnect(k), 60); });
      on("off", () => { close(); setTimeout(() => mdDisconnect(k), 60); });
    };
    draw();
  }, { home: `#md [data-v="${k}"]` });
}
function mdDisconnect(k) {
  const a = mdAcc(k), uses = md.d.accounts[k].uses, both = uses.length > 1;
  const stop = !uses.length ? "" : both ? `${esc(uses[0].name)} and ${esc(uses[1].name)} are in use. Choose others, or nothing new can be made. `
    : `${esc(uses[0].name)} is in use. Choose another, or ${uses[0].job === "text" ? "nothing new can be read or written" : "no takes can be made"}. `;
  return pzWindow("disconnect", `Disconnect ${a.n}`, `<div class="pz-wt"><h2>Disconnect ${esc(a.n)}?</h2></div><div class="pz-wb"><p>${stop}The key is deleted from this app. Your work stays.</p></div>
    <div class="pz-wf"><span class="pz-sp"></span><button type="button" class="pz-b" data-shut data-first>Keep it</button><button type="button" class="pz-b main" data-f="go">Disconnect</button></div>`, (box, close) => {
    $("[data-f=go]", box).onclick = async () => {
      close();
      const field = { openai: "openai_api_key", gemini: "gemini_api_key", anthropic: "anthropic_api_key" }[k];
      try {
        if (field) await mdSave({ [field]: "" });
        else if (a.own) await api(`/api/settings/engines/${encodeURIComponent(k.slice(7))}`, { method: "DELETE" });
        else await api(`/api/connectors/${k}/disconnect`, { method: "POST" });
        await mdRefresh();
        mdSay("Disconnected");
      } catch (err) { mdSay(err.message, null, true); }
    };
  }, { home: "#md [data-a=manage]" });
}

/* ---- your own server ---- */

async function mdOwn() {
  let open = true, busy = false;
  const field = (f, t, { cls = "", hold = "", type = "text" } = {}) => `<label class="${cls}">${t}<input class="pz-in" data-i="${f}" type="${type}" autocomplete="off" spellcheck="false" placeholder="${hold}"></label>`;
  await pzWindow("own", "Connect your own server", `<div class="pz-wt"><h2>Connect your own server</h2><span class="pz-sp"></span><button type="button" class="pz-b" data-shut>Cancel</button></div>
    <div class="pz-wb md-ow"><p class="w2">For image models you run yourself or rent. The server has to accept requests in OpenAI’s image format.</p>${field("label", "Name", { cls: "w2", hold: "Studio workstation" })}${field("base_url", "Address", { cls: "w2", hold: "https://" })}${
      field("model", "Model name on the server")}${field("api_key", "Key", { type: "password" })}${field("prompt_limit", "Longest description it takes, in characters", { hold: "Leave empty if you’re not sure" })}</div>
    <div class="pz-wf"><p class="md-owm" role="status"></p><span class="pz-sp"></span><button type="button" class="pz-b main" data-f="go">Connect</button></div>`, (box, close) => {
    const go = $("[data-f=go]", box), say = $(".md-owm", box);
    const now = () => Object.fromEntries($$("[data-i]", box).map(i => [i.dataset.i, i.value.trim()]));
    const sync = (bad = "") => {
      const v = now(), url = /^https?:\/\/\S+/.test(v.base_url), full = v.label && url && v.model && v.api_key;
      const num = !v.prompt_limit || /^\d+$/.test(v.prompt_limit);
      say.textContent = busy ? "Checking the server" : bad || (v.base_url && !url && !/^https?:?\/{0,2}$/.test(v.base_url) ? "The address starts with https:// or http://" : !num ? "The longest description is a number" : full ? "" : "Fill in the first four to connect.");
      say.classList.toggle("bad", !!bad && !busy);
      go.disabled = busy || !full || !num; go.textContent = busy ? "Checking" : "Connect";
    };
    box.oninput = () => sync();
    $("[data-i=label]", box).dataset.first = "";
    const run = async () => {
      if (go.disabled) return;
      const v = now(), post = json => api("/api/settings/engines", { method: "POST", json });
      busy = true; sync();
      try {
        await post({ ...v, check: true });
        if (!open) return;
        const r = await post(v);
        md.d = r.page;
        close();
        if (mdHost()) { mdDraw(); updateBand(); }
        mdSay(`${v.label} is connected${r.set.includes("image") ? `. Image model is now ${md.d.image.name}` : ""}`);
      } catch (err) {
        busy = false;
        if (open) sync(err.status === 400 ? `${v.label} refused this key.` : err.status === 409 ? "There is already a server with this name." : err.status === 422 ? err.message : `Couldn’t reach ${v.label}. Check the address, then try again.`);
      }
    };
    go.onclick = run;
    box.onkeydown = e => { if (e.key === "Enter" && e.target.matches("input")) run(); };
    sync();
  }, { home: "#md [data-a=own]" });
  open = false;
}

/* ---- more image models ---- */

const MD_FL = [["r", "Match your reference pictures"], ["z", "4K"], ["p", "Price listed"], ["on", "Added"]];
const MD_PAGE = 40;
async function mdOpenMore() {
  md.more = true; md.q = ""; md.cat = null;
  uiSet("settingsTab", "models");
  syncUrl(true);
  mdDraw(); scrollTo(0, 0);
  await mdCatalog();
  if (mdHost() && md.more) mdDraw();
}
async function mdCatalog() {
  try { md.cat = (await api("/api/connectors/catalog?scope=all")).records; }
  catch (err) { md.cat = []; mdSay(err.message, null, true); }
  md.extra = [];
}
const mdLabel = m => String(m.label).replace(/^[^:]{2,30}: /, "");
function mdHits() {
  const q = md.q.trim().toLowerCase(), f = md.f;
  return [...(md.cat || []), ...md.extra].filter(m => m.supported && (!q || `${m.label} ${mdBy(m.developer)[0]} ${m.provider_model_id}`.toLowerCase().includes(q))
    && (!f.r || m.refs) && (!f.z || m.max_px >= 3840) && (!f.p || m.price_per_image) && (!f.on || m.enabled));
}
function mdMoreHtml() {
  return `<div class="md-bh"><button type="button" class="pz-b bk" data-a="home" data-v=""><svg class="ar" width="18" height="14" viewBox="0 0 18 14" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M17 7H2M8 1L2 7l6 6"></path></svg>Models</button><h2>More image models</h2><span class="pz-sp"></span><input class="pz-in" type="search" placeholder="Find a model" aria-label="Find a model" value="${esc(md.q)}"></div>
    <div class="md-m"><div class="md-fl" role="group" aria-label="Show only">${MD_FL.map(([k, t]) => `<button type="button" data-a="filter" data-v="${k}" aria-pressed="${!!md.f[k]}">${t}</button>`).join("")}<span role="status"></span></div><ul class="md-ca"></ul><div data-f="end"></div></div>`;
}
/* The list, a screenful at a time: there are hundreds. */
function mdRows() {
  const host = mdHost(), list = $(".md-ca", host), end = $("[data-f=end]", host), count = $(".md-fl span", host);
  if (!md.cat) { count.textContent = "Getting the list"; return; }
  const all = md.cat.filter(m => m.supported), hits = mdHits(), narrow = md.q.trim() || md.f.z || md.f.p || md.f.on;
  const n = c => `${c} model${c === 1 ? "" : "s"}`;
  count.textContent = !narrow && md.f.r ? `${hits.length} of ${n(all.length)}` : n(hits.length);
  list.innerHTML = ""; md.shown = 0;
  const later = md.cat.length - all.length;
  const more = () => {
    list.insertAdjacentHTML("beforeend", hits.slice(md.shown, md.shown + MD_PAGE).map(mdRow).join(""));
    md.shown += MD_PAGE;
    if (md.shown >= hits.length) end.innerHTML = hits.length && later ? `<p class="md-lt">${later} more can’t be used here yet.</p>` : "";
  };
  md.watch?.disconnect();
  if (!md.cat.length) { end.innerHTML = `<div class="md-no"><h1>Nothing to show yet</h1><p>Connect OpenRouter or fal.ai to see their image models.</p><div class="md-two">${mdB("connect", "Sign in with OpenRouter", { v: "openrouter" })}${mdB("connect", "Connect fal.ai", { v: "fal" })}</div></div>`; return; }
  if (!hits.length) { end.innerHTML = `<div class="md-no"><h1>Nothing found</h1><p>${md.q.trim() ? `No model matches “${esc(md.q.trim())}” with these choices.` : "No model matches all of these choices."}</p>${mdB("clear", "Show every model")}</div>`; return; }
  end.innerHTML = "";
  more();
  md.watch = new IntersectionObserver(es => { if (es.some(x => x.isIntersecting) && md.shown < hits.length) { more(); md.watch.unobserve(end); md.watch.observe(end); } }, { rootMargin: "600px" });
  md.watch.observe(end);
}
function mdRow(m) {
  const b = mdBy(m.developer), a = mdAcc(m.connector), ok = mdRuns(md.d.accounts[m.connector].state), name = mdLabel(m), price = m.price_per_image;
  return `<li data-m="${esc(m.id)}"><span class="md-pc">${m.preview ? `<img class="sm" src="${esc(m.preview)}" alt="Sample picture made with ${esc(name)}">` : mdIcon(b[1], b[2])}</span><div class="nm"><b>${esc(name)}</b><span>${esc(b[0] === a.n ? `Through ${a.n}` : `${b[0]}, through ${a.n}`)}</span>${m.status !== "active" ? `<span class="wn">Being retired</span>` : ""}</div>
    <span class="fx"><b class="${m.refs ? "" : "no"}">${m.refs ? "Matches your reference pictures" : "Can’t use your reference pictures"}</b><span>${mdSize(m.max_px)}</span></span><span class="pr">${price ? `About $${esc(price)} a picture` : "Price not listed"}</span>
    <span class="ac">${m.enabled && ok && !m.preview ? `<button type="button" class="pz-t" data-a="sample" data-v="${esc(m.id)}"${md.making === m.id ? " disabled" : ""}>${md.making === m.id ? "Making a sample" : `Make a sample${price ? `, $${esc(price)}` : ""}`}</button>` : ""}${
      !ok ? mdB("connect", `Connect ${a.n}`, { v: m.connector }) : mdB(m.enabled ? "remove" : "add", m.enabled ? "Remove" : "Add", { v: m.id, label: `${m.enabled ? "Remove" : "Add"} ${name}` })}</span></li>`;
}
const mdRowAgain = id => { const li = $$(".md-ca li", mdHost() || document).find(x => x.dataset.m === id), m = mdFindModel(id); if (!li || !m) return; const had = li.contains(document.activeElement); li.outerHTML = mdRow(m); if (had) $$(".md-ca li").find(x => x.dataset.m === id)?.querySelector(".pz-b")?.focus({ preventScroll: true }); };
const mdFindModel = id => [...md.cat, ...md.extra].find(m => m.id === id);
let mdWait = 0;
function mdFind(e) {
  if (e.target.type !== "search") return;
  md.q = e.target.value;
  clearTimeout(mdWait);
  mdWait = setTimeout(async () => {
    if (!mdHost() || !md.more) return;
    mdRows(); syncUrl();
    // Not in the saved list: ask fal.ai, whose list is longer.
    const q = md.q.trim();
    if (q.length < 3 || [...md.cat, ...md.extra].some(m => `${m.label} ${m.provider_model_id}`.toLowerCase().includes(q.toLowerCase())) || !mdRuns(md.d.accounts.fal.state)) return;
    try {
      const got = (await api(`/api/connectors/catalog?scope=all&q=${encodeURIComponent(q)}`)).records.filter(m => !mdFindModel(m.id));
      if (got.length && md.q.trim() === q && md.more && mdHost()) { md.extra.push(...got.map(m => ({ ...m, enabled: false }))); mdRows(); }
    } catch { /* what is here is still shown */ }
  }, 220);
}
async function mdEnable(m, on) {
  await api("/api/connectors/enable", { method: "POST", json: { id: m.id, on, record: m } });
  m.enabled = on;
  await mdLoad();
  if (mdHost() && md.more) md.f.on ? mdRows() : mdRowAgain(m.id);
  updateBand();
}
async function mdAdd(id, on) {
  const m = mdFindModel(id), name = mdLabel(m), had = md.d.image.id;
  if (!on && had === id) return mdSay("This is your image model. Choose another first");
  try {
    await mdEnable(m, on);
    // The first one added is the image model, when there was none.
    if (on && !had) {
      if (md.d.image.id !== id) { await mdSave({ preferred_provider: id }); await mdLoad(); updateBand(); }
      return mdSay(`Image model is now ${name}`);
    }
    mdSay(on ? `You can pick ${name} for any take now` : `${name} removed`, () => mdEnable(m, !on));
  } catch (err) { mdSay(err.message, null, true); }
}
async function mdSample(id) {
  const m = mdFindModel(id), name = mdLabel(m), who = mdAcc(m.connector).n, price = m.price_per_image;
  if (!price) {
    let yes = false;
    await pzWindow("sample", "Make a sample", `<div class="pz-wt"><h2>Make a sample with ${esc(name)}?</h2></div><div class="pz-wb"><p>The price isn’t listed. ${esc(who)} charges you for one picture.</p></div><div class="pz-wf"><span class="pz-sp"></span><button type="button" class="pz-b" data-shut data-first>Cancel</button><button type="button" class="pz-b main" data-f="go">Make a sample</button></div>`,
      (box, close) => { $("[data-f=go]", box).onclick = () => { yes = true; close(); }; }, { home: "#md input" });
    if (!yes) return;
  }
  if (md.making) return mdSay("One sample is being made already");
  md.making = id; mdRowAgain(id);
  try {
    m.preview = (await api("/api/connectors/preview", { method: "POST", json: { id } })).preview;
    mdSay(`Sample made${price ? `. About $${price} charged by ${who}` : ""}`);
  } catch (err) { mdSay(err.message, null, true); }
  md.making = ""; mdRowAgain(id);
}
