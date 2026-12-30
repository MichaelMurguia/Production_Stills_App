"use strict";

const $ = (sel, el = document) => el.querySelector(sel);
const $$ = (sel, el = document) => [...el.querySelectorAll(sel)];


let toastTimer = null;
function toast(msg, isError = false) {
  const el = $("#toast");
  el.textContent = msg;
  el.className = "toast" + (isError ? " error" : "");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.add("hidden"), 4200);
}

function startBusy(host, label, hint = "", onCancel = null) {
  const el = document.createElement("div");
  el.className = "busy wrap";
  el.innerHTML = `
    <div class="spinner"></div>
    <span class="busy-label">${esc(label)}</span>
    ${hint ? `<span class="busy-hint">${esc(hint)}</span>` : ""}
    <span class="busy-prog mono"></span>
    <span class="elapsed">0:00</span>
    ${onCancel ? '<button class="ghost busy-cancel" title="Cancel — stops waiting for the result">Cancel</button>' : ""}
    <div class="busy-bar"></div>`;
  host.innerHTML = "";
  host.append(el);
  if (onCancel) $(".busy-cancel", el).onclick = onCancel;
  const t0 = Date.now();
  const tick = () => {
    const s = Math.floor((Date.now() - t0) / 1000);
    $(".elapsed", el).textContent = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
  };
  const timer = setInterval(tick, 1000);
  return {
    label(msg) { $(".busy-label", el).textContent = msg; },
    // NON_CANON_REVIEW R1: the phase is a sentence, the progress is
    // Courier beneath it — never one sentence carrying both.
    progress(msg) {
      const p = $(".busy-prog", el);
      p.textContent = msg || "";
      p.classList.toggle("hidden", !msg);
    },
    done() { clearInterval(timer); el.remove(); },
  };
}

/* The production this tab is showing: the first one the server names. It
   goes back with every call, and the server refuses a call about a
   production that is no longer the open one (main.PinProduction). It never
   changes while the page lives; every switch reloads the page. */
let tabProduction = "";
const tabStamp = () => tabProduction ? { "X-Production": tabProduction } : {};

async function api(path, opts = {}) {
  if (opts.json !== undefined) {
    opts.body = JSON.stringify(opts.json);
    opts.headers = { "Content-Type": "application/json", ...(opts.headers || {}) };
    delete opts.json;
  }
  opts.headers = { ...(opts.headers || {}), ...tabStamp() };
  const res = await fetch(path, opts);
  tabProduction ||= res.headers.get("X-Production") || "";
  if (res.ok) opts.onHeaders?.(res.headers);
  let data = null;
  try { data = await res.json(); } catch { /* non-JSON */ }
  if (!res.ok) {
    const said = data && data.detail;
    const err = new Error((typeof said === "string" && said) || said?.ask || `${res.status} ${res.statusText}`);
    err.status = res.status;
    err.detail = said;
    // A gateway/proxy error (Railway "Application failed to respond", a 502/504
    // on a long render) carries no app JSON detail — the app never saw it. That
    // distinguishes "the connection was cut" from a real app failure.
    err.gateway = !(data && data.detail);
    throw err;
  }
  // The one chokepoint every call passes through, so the tutorial engine
  // can know the user actually did the thing a step asked for without a
  // hook at fifty call sites (tutorial.js). Successful calls only — a
  // step waits for the act to land, not for it to be attempted.
  document.dispatchEvent(new CustomEvent("sb:api", { detail: {
    method: String(opts.method || "GET").toUpperCase(),
    path: String(path).split("?")[0],
  } }));
  return data;
}

function openCropper(imgUrl, onDone) {
  const ov = document.createElement("div");
  ov.className = "cropper";
  ov.innerHTML = `
    <div class="crop-head">
      <span>Drag a rectangle over the region to harvest as a reference</span>
      <span class="row" style="margin:0">
        <button class="primary" data-f="save" disabled>Save crop → Reference</button>
        <button class="ghost" data-f="cancel">Cancel</button>
      </span>
    </div>
    <div class="crop-stage">
      <div class="crop-wrap">
        <img src="${imgUrl}" alt="crop source" draggable="false">
        <div class="crop-box hidden"></div>
      </div>
    </div>`;
  document.body.append(ov);
  const img = $("img", ov), box = $(".crop-box", ov), wrap = $(".crop-wrap", ov);
  const saveBtn = $("[data-f=save]", ov);
  let rect = null, start = null;

  const rel = (e) => {
    const r = img.getBoundingClientRect();
    return {
      x: Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)),
      y: Math.max(0, Math.min(1, (e.clientY - r.top) / r.height)),
    };
  };
  const paint = () => {
    if (!rect) return;
    const r = img.getBoundingClientRect(), w = wrap.getBoundingClientRect();
    box.classList.remove("hidden");
    box.style.left = `${r.left - w.left + rect.x * r.width}px`;
    box.style.top = `${r.top - w.top + rect.y * r.height}px`;
    box.style.width = `${rect.w * r.width}px`;
    box.style.height = `${rect.h * r.height}px`;
  };
  wrap.addEventListener("mousedown", e => { e.preventDefault(); start = rel(e); });
  window.addEventListener("mousemove", onMove);
  window.addEventListener("mouseup", onUp);
  function onMove(e) {
    if (!start) return;
    const p = rel(e);
    rect = { x: Math.min(start.x, p.x), y: Math.min(start.y, p.y),
             w: Math.abs(p.x - start.x), h: Math.abs(p.y - start.y) };
    paint();
  }
  function onUp() {
    if (start && rect && rect.w > 0.02 && rect.h > 0.02) saveBtn.disabled = false;
    start = null;
  }
  const close = () => {
    window.removeEventListener("mousemove", onMove);
    window.removeEventListener("mouseup", onUp);
    document.removeEventListener("keydown", onKey);
    ov.remove();
  };
  function onKey(e) { if (e.key === "Escape") close(); }
  document.addEventListener("keydown", onKey);
  $("[data-f=cancel]", ov).onclick = close;
  saveBtn.onclick = () => { const r = rect; close(); onDone(r); };
}

async function cropToReference(source, imgUrl) {
  openCropper(imgUrl, async (rect) => {
    const r = await roleDialog({
      title: "Crop part of it as a reference",
      body: "The crop enters the library approved, with this single jurisdiction.",
      prefillHead: "PROP_REFERENCE",
      confirmLabel: "Create reference",
    });
    if (r === null || !r.role) return;
    try {
      const ref = await api("/api/references/crop", {
        method: "POST", json: { source, rect, role: r.role } });
      toast(`${ref.id} created from crop — approved as ${ref.role}.`);
      // The crop lands in the library, but the view that asked for it is
      // holding the reference list IT fetched, so the new plate could not
      // be ticked until you navigated away and back (user-caught
      // 2026-08-16: "I saved a crop reference of Sal's cryochamber. It did
      // not appear in the references section for me to select"). A thing
      // made to be used has to be usable where it was made.
      refreshAfterReferenceChange();
    } catch (err) { toast(err.message, true); }
  });
}

// One redraw for "the reference library changed underneath this view".
// Crop is not the only door — anything that mints a reference while a
// working view is open leaves that view's own copy of the list stale.
function refreshAfterReferenceChange() {
  refreshPanels();
  if ($("#ref-counts")) renderReferences();
}

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g,
    c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

// Role family name, tolerant of legacy underscore-sanitized records.
// The em-dash split handles "CHARACTER_LIKENESS_—_JOHN"; the family-prefix
// pass handles the fully sanitized form "CHARACTER_LIKENESS_JOHN", where
// the dash itself was replaced. Without it a person's name became a role
// FAMILY and got enumerated as a kind of reference (user 2026-08-07:
// "Every group in the library is … character likeness john").
function roleHead(role) {
  const raw = String(role || "").split("—")[0].replace(/[\s_-]+$/, "").trim().toUpperCase();
  const fams = (typeof ROLE_FAMILIES !== "undefined" ? ROLE_FAMILIES : [])
    .map(f => f.head)
    .filter(h => raw === h || raw.startsWith(h + "_"))
    .sort((a, b) => b.length - a.length);
  return fams[0] || raw;
}

// Roles auto-attached to every render — the four-anchor shelf (ruled
// 2026-08-03): three movie parameters + the board presentation parameter.
// BOARD_LAYOUT_STYLE governs assembly only — it never enters a panel render.
const AUTO_ATTACH_HEADS = ["WORLD_TEXTURE", "COLOR_PALETTE",
                           "CINEMATOGRAPHY_STYLE", "BOARD_RENDERING_STYLE"];

/* The app's own dialog (plan v3 C15) — replaces every browser prompt()/
   confirm(). Resolves to an object of field values on confirm, null on
   cancel/Escape/scrim click. Same endpoints, same rules — only the box
   belongs to the app now. */
const HEXOK = /^#[0-9a-fA-F]{6}$/;

/* PALETTE_GROUPS_PLAN — swatch helpers, module scope because both the
   review strip and the step-1 column draw ramps from the same facts. */
// Relative luminance on the sRGB values. Ties break on the hex string
// so a ramp's order never shuffles between renders.
const lumaOf = hex => {
  const h = String(hex || "").replace("#", "");
  const [r, g, b] = [0, 2, 4].map(i => parseInt(h.slice(i, i + 2), 16) || 0);
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};
const rampOrder = sws => [...sws].sort((a, b) =>
  (b.hero ? 1 : 0) - (a.hero ? 1 : 0)
  || lumaOf(b.hex) - lumaOf(a.hex)
  || (a.hex < b.hex ? -1 : a.hex > b.hex ? 1 : 0));

// A pair is ONE swatch, so it gets one band's width — split into two
// half-height stripes rather than two bands.
const bandStyle = sw => sw.pair_hex
  ? `background:linear-gradient(${esc(sw.hex)} 0 50%, ${esc(sw.pair_hex)} 50% 100%)`
  : `background:${esc(sw.hex)}`;
const band = sw =>
  `<i data-ref="${esc(sw.ref_id)}" style="flex:${sw.hero ? 2 : 1};${bandStyle(sw)}"></i>`;

// The JS twin of wizard.parse_swatch_notes: proposals write
// LANGUAGE · NAME · HEX · CITE, manual swatches write NAME · HEX · CITE,
// so the hex is found by SHAPE and the rest placed around it.
function swatchNotes(notes) {
  let parts = String(notes || "").split(" · ").map(x => x.trim());
  const hero = parts[parts.length - 1] === "HERO";
  if (hero) parts = parts.slice(0, -1);
  const hx = parts.findIndex(x => HEXOK.test(x.split(" / ")[0].trim()));
  if (hx < 0) return { language: "", name: parts[0] || "", hex: "",
                       pair_hex: null, cite: "", hero };
  const hexes = parts[hx].split(" / ").map(x => x.trim());
  return {
    language: hx >= 2 ? parts[0] : "",
    name: hx >= 1 ? parts[hx - 1] : "",
    hex: hexes[0], pair_hex: hexes[1] || null,
    cite: parts.slice(hx + 1).join(" · "), hero,
  };
}







/* STEP_SEQUENCE_SPEC §1.6/§1.7 — the step renderer, shared by every
   surface whose job is a sequence. A 46px gutter holds a two-digit Courier
   number: a label gutter says what KIND of thing a row is, a number says
   where you are in the work. Two states only, and a confirmed step dims
   but stays fully legible — it is evidence the user already ruled.
   Each surface owns where `done` is stored; the drawing is one thing. */
function seqStep({ n, id = "", label, meta = "", verbs = "", body = "",
                   done = false, frozen = false, frozenWhy = "" }) {
  // Two ways a step is done. A TICK is advisory — the user saying "I have
  // read this" — and is theirs to take back. FROZEN is the app stating a
  // fact: an approved take was rendered from this, so it is settled and
  // cannot be edited (user ruling 2026-08-16). A frozen step therefore
  // offers no Confirm and no way to unconfirm — the way back is
  // withdrawing the approval, which is an act on the take, not the step.
  done = done || frozen;
  return `
  <section class="step${+n % 2 === 0 ? " step-band" : ""}${done ? " step-done" : ""}"
           data-step="${esc(id || n)}">
    <span class="step-num mono">${n}</span>
    <div class="step-main">
      <div class="step-head">
        <span class="step-label mono">${label}</span>
        ${meta ? `<span class="step-meta mono">${meta}</span>` : ""}
        <span class="step-acts">
          ${frozen && id ? `<span class="step-confirmed step-settled mono" title="${esc(frozenWhy
             || "SETTLED BY AN APPROVED TAKE")}">✓ SETTLED</span>` : ""}
          ${done && id && !frozen ? `<button type="button" class="step-confirmed mono" data-unconfirm="${esc(id)}"
             title="Unconfirm — this step needs you again">✓ CONFIRMED</button>` : ""}
          ${verbs}
          ${id && !done ? `<button type="button" class="verb" data-confirm="${esc(id)}"
             title="Mark this step confirmed. Advisory — it never blocks the act.">Confirm</button>` : ""}
        </span>
      </div>
      ${frozen && id ? `<div class="step-frozen mono">${esc(frozenWhy
         || "SETTLED BY AN APPROVED TAKE")}</div>` : ""}
      ${body ? `<div class="step-content">${body}</div>` : ""}
    </div>
  </section>`;
}


function modal({ title, body = "", fields = [], confirmLabel = "Confirm",
                danger = false, custom = "", mount = null,
                extraLabel = "", extraDanger = false, mayClose = null }) {
  return new Promise(resolve => {
    const ov = document.createElement("div");
    ov.className = "modal-scrim";
    ov.innerHTML = `
      <div class="modal${custom ? " modal-custom" : ""}" role="dialog" aria-modal="true">
        ${custom || `<div class="modal-title">${esc(title)}</div>`}
        ${custom ? "" : body ? `<p class="modal-body">${esc(body)}</p>` : ""}
        ${fields.map((f, i) => `
          <label class="modal-field">${esc(f.label)}
            ${f.textarea
              ? `<textarea data-mf="${i}" placeholder="${esc(f.placeholder || "")}">${esc(f.value || "")}</textarea>`
              : f.color
              ? `<span class="mf-color${HEXOK.test((f.value || "").trim()) ? "" : " is-unset"}">
                   <input type="text" data-mf="${i}" value="${esc(f.value || "")}" placeholder="${esc(f.placeholder || "")}">
                   <input type="color" data-mfc="${i}" value="${HEXOK.test((f.value || "").trim()) ? esc(f.value.trim()) : "#000000"}"
                          title="Pick a color — the hex beside it follows" aria-label="${esc(f.label)} picker">
                 </span>`
              : `<input type="text" data-mf="${i}" value="${esc(f.value || "")}" placeholder="${esc(f.placeholder || "")}">`}
            ${f.hint ? `<span class="hint">${esc(f.hint)}</span>` : ""}
            ${(f.recall || []).length ? `<span class="mf-recall">${
              f.recall.map(rc => `<button type="button" class="text-act" data-mfr="${i}"
                title="Use this brief again">${esc(rc)}</button>`).join("")}</span>` : ""}
          </label>`).join("")}
        ${custom ? "" : `<div class="modal-actions">
          ${extraLabel ? `<button class="${extraDanger ? "danger" : "ghost"}"
            data-mf="extra" style="margin-right:auto">${esc(extraLabel)}</button>` : ""}
          <button class="ghost" data-mf="cancel">Cancel</button>
          <button class="${danger ? "danger" : "primary"}" data-mf="ok">${esc(confirmLabel)}</button>
        </div>`}
      </div>`;
    document.body.append(ov);
    const done = val => { window.removeEventListener("keydown", onKey, true); ov.remove(); resolve(val); };
    // mayClose() lets a pop-up with unsaved work ask first, whichever way
    // it is being closed; the browser's Back asks it too (modalsFollowUrl).
    ov._mayClose = mayClose;
    const quit = () => { if (!mayClose || mayClose()) done(null); };
    const collect = () => Object.fromEntries(
      fields.map((f, i) => [f.name, $(`[data-mf="${i}"]`, ov).value.trim()]));
    // A recalled value fills its own field — recall, never constraint (R3).
    $$("[data-mfr]", ov).forEach(b => b.onclick = () => {
      const t = $(`[data-mf="${b.dataset.mfr}"]`, ov);
      t.value = b.textContent.trim();
      t.focus();
    });
    // A colour field is two views of ONE value: the hex is what gets
    // collected, the picker is a way to reach it (user 2026-08-06). Each
    // follows the other, and a half-typed hex never resets the picker.
    $$("[data-mfc]", ov).forEach(pick => {
      const txt = $(`[data-mf="${pick.dataset.mfc}"]`, ov);
      const mark = () => pick.closest(".mf-color")
        .classList.toggle("is-unset", !HEXOK.test(txt.value.trim()));
      pick.oninput = () => { txt.value = pick.value.toUpperCase(); mark(); };
      txt.oninput = () => {
        const v = txt.value.trim();
        if (HEXOK.test(v)) pick.value = v;
        mark();
      };
    });
    const onKey = e => {
      // Only the one on top answers: a picture or a question opened from
      // here closes by itself.
      if ($$(".modal-scrim").pop() !== ov
          || !$("#lightbox").classList.contains("hidden")) return;
      if (e.key === "Escape") { e.stopPropagation(); quit(); }
      // Enter on a button presses THAT button. Taken here, it confirmed
      // while Cancel had the focus.
      else if (e.key === "Enter" && e.target.closest?.("button")) return;
      else if (!custom && e.key === "Enter" && e.target.tagName !== "TEXTAREA") { e.preventDefault(); done(collect()); }
    };
    window.addEventListener("keydown", onKey, true);
    ov.addEventListener("mousedown", e => { if (e.target === ov) quit(); });
    if (custom) {
      // A custom body brings its own verbs; the shell supplies only the
      // overlay, Esc and backdrop dismissal (PALETTE_GROUPS_PLAN §2).
      if (mount) mount(ov, done);
      // Focus the dialog itself, not its first button: focusing × paints
      // the amber focus ring on the one control that is not the point.
      // A window that names where to start gets that.
      const dlg = $(".modal", ov);
      dlg.tabIndex = -1;
      ($("[data-first]", dlg) || dlg).focus({ preventScroll: true });
      return;
    }
    $("[data-mf=cancel]", ov).onclick = () => done(null);
    $("[data-mf=ok]", ov).onclick = () => done(collect());
    // A destructive act inside an edit modal (R17): resolves with a
    // sentinel; the caller runs its own confirm before acting.
    const extra = $("[data-mf=extra]", ov);
    if (extra) extra.onclick = () => done({ __extra: true });
    const first = $("input, textarea", ov);
    (first || $("[data-mf=ok]", ov)).focus();
  });
}
const askConfirm = async (title, body, confirmLabel = "Confirm", danger = false) =>
  (await modal({ title, body, confirmLabel, danger })) !== null;

// Revision identity (one board per unit, 2026-08-13) — mirrors
// app/revisions.py. Prefer server-sent revision fields when present;
// the regex is the client's fallback.
// Whole-word containment: "shop" must not match "workshop". One copy —
// the locations table and the required-object matcher both need it, and
// two copies of a matching rule is how two surfaces start disagreeing
// about what counts as a match.
const wordIn = (needle, hay) => !!needle && new RegExp(
  `(?<![a-z0-9])${needle.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}(?![a-z0-9])`).test(hay);

// Words that name nothing. A group really is called "P02 SHACK IN THE
// MEADOW", and "the" clears three letters — without this, every object
// containing the word "the" matches it.
// The server owns this list (app/validation.py) and ships it in
// /api/settings as `name_stopwords` — one stoplist, not two (adversarial
// review F10: the client had a copy and the server had none, and a
// divergence is a panel silently matching or missing a reference). The
// literal below is the boot fallback for the moments before settings land;
// `adoptNameStopwords` replaces it with the server's.
let NAME_STOPWORDS = new Set([
  "the", "and", "for", "with", "from", "into", "its", "his", "her", "their",
  "that", "this", "over", "under", "onto", "off",
]);

function adoptNameStopwords(settings) {
  const list = settings && settings.name_stopwords;
  if (Array.isArray(list) && list.length) NAME_STOPWORDS = new Set(list);
}

// The words of a name worth matching on. Under three letters matches half
// the script. Module scope for the same reason wordIn is: FOUR surfaces
// were asking "does this phrase name that thing" with four different
// rules, and they disagreed (2026-08-16).
// Both sides of a name comparison get the same normalisation, or the
// difference between how a breakdown writes a thing and how its plate is
// filed becomes a missed match. Two real ones from the user's own board:
// "Sal's eyes" vs the card SAL CRAFT (possessive), and "closing
// cryochamber" vs the group SAL'S CRYO-CHAMBER (hyphen).
const normName = s => String(s).toLowerCase()
  .replace(/['’]s\b/g, "")     // possessive: sal's -> sal
  .replace(/['’]/g, "")        // any other apostrophe closes up
  .replace(/-/g, "");          // cryo-chamber -> cryochamber

const nameWords = n => normName(n)
  .split(/[^a-z0-9]+/).filter(w => w.length >= 3 && !NAME_STOPWORDS.has(w));

// Does this phrase name that thing? The whole name wins outright; failing
// that, any of the name's own words appearing whole-word in the phrase.
//
// Deliberately NOT the stricter distinctive-word rule used for SUBJECT
// IDENTITIES in generate.py. There, a shared word must refuse: putting
// one McGuire's traits on the other writes a wrong fact into the prompt.
// Here the answer only decides which plates are OFFERED and pre-ticked,
// where the two failures are not symmetric — an extra plate is visible in
// step 04 and one click to untick, a missing one is invisible and renders
// a stranger's face. "Sal's eyes" matched nothing because "sal" is shared
// by SAL CRAFT and SAL'S CRYO-CHAMBER, which are a person and his prop,
// not two people (user-caught 2026-08-16).
const namesPhrase = (obj, name) => {
  const o = normName(obj), n = normName(name);
  if (!o || !n) return false;
  // Word-bounded BOTH ways. A bare substring test let the group "SOD"
  // match the object "sodium vapour lamp" — the same failure wordIn was
  // written for ("shop" must not match "workshop"), reintroduced by the
  // whole-name shortcut sitting in front of it.
  if (wordIn(n, o) || wordIn(o, n)) return true;
  return nameWords(n).some(w => wordIn(w, o));
};

// The server says which is which: DECK_R2 can be a breakdown's own name.
const baseOf = id => (barScenes || []).find(s => s.specification_id === id)?.base_id
  || String(id).replace(/_R\d+$/, "");
const revOf = s => Number(s?.revision || 1);

/* F5 (SETTINGS_FIRST_RUN_PLAN) — the Authenticate modal: icon, name, one
   key field, Test & save, and a deep link to the provider's key page.
   Pasted keys live here now. */
const AUTH_PROVIDERS = {
  openai: { name: "OpenAI", icon: "openai", field: "openai_api_key", test: "openai",
            link: "https://platform.openai.com/api-keys", linkText: "platform.openai.com/api-keys" },
  gemini: { name: "Google Gemini", icon: "gemini-color", field: "gemini_api_key", test: "gemini",
            link: "https://aistudio.google.com/apikey", linkText: "aistudio.google.com/apikey" },
  anthropic: { name: "Anthropic Claude", icon: "claude-color", field: "anthropic_api_key", test: "anthropic",
               link: "https://console.anthropic.com/settings/keys", linkText: "console.anthropic.com/settings/keys" },
  // fal has no dark mark in the icon set — the Courier initials tile is
  // the stated fallback (P3). Its key lands at the connector endpoint,
  // which syncs the catalog as its own proof-of-key.
  fal: { name: "fal.ai", icon: null, connector: "fal",
         link: "https://fal.ai/dashboard/keys", linkText: "fal.ai/dashboard/keys" },
};

function authModal(key) {
  const P = AUTH_PROVIDERS[key];
  if (!P) return;
  // Connector-grammar modal (user ruling 2026-08-04): the modal is the
  // anchor — it never auto-opens anything (the focus-stealing tab read
  // as "no modal appeared"). The provider's console CANNOT be iframed
  // (frame-ancestors DENY on every auth page, by design) and none of
  // these providers offer OAuth-for-API-keys, so the chain states the
  // real steps and the user opens the key page when ready. Save/Test
  // re-render in place — no page reload, ever.
  return new Promise(resolve => {
    // User 2026-08-20: "Test & save" was one button doing two things and
    // it read as a single confusing act. Two acts now — Test answers and
    // stays open, Save closes.
    const ov = document.createElement("div");
    ov.className = "modal-scrim";
    ov.innerHTML = `
      <div class="modal auth-modal" role="dialog" aria-modal="true">
        <div class="auth-head">
          <span class="cred-tile">${P.icon
            ? `<img class="prov-ico" src="/provider-icons/${P.icon}.png" alt="" onerror="this.parentNode.textContent='${esc(P.name.slice(0, 3).toUpperCase())}'">`
            : esc(P.name.slice(0, 3).toUpperCase())}</span>
          <div class="modal-title" style="margin:0">${esc(P.name)}</div>
        </div>
        <div class="fr-chain" style="margin:0 0 14px">
          <span class="fr-chip">OPEN THE KEY PAGE</span><span class="fr-arrow">&rarr;</span>
          <span class="fr-chip">SIGN IN &amp; CREATE A KEY</span><span class="fr-arrow">&rarr;</span>
          <span class="fr-chip">PASTE IT HERE</span>
        </div>
        <p style="margin:0 0 14px"><button class="ghost" data-mf="console">Open ${esc(P.name)}'s key page &nbsp;&#8599;</button></p>
        <label class="modal-field">API key
          <input type="password" data-mf="key" placeholder="paste the key">
        </label>
        ${P.note ? `<p class="wv-tag" style="margin:0 0 12px">${esc(P.note)}</p>` : ""}
        <p class="cred-form-foot" style="margin:0 0 14px">SAVES TO THIS STUDIO ONLY${P.test ? ` · TEST CALLS ${esc(P.name.toUpperCase())} AND STORES NOTHING` : ""} · THE PAGE UPDATES IN PLACE — NO RELOAD</p>
        <div class="busy busy-inline" data-mf="state" aria-live="polite"></div>
        <div class="modal-actions">
          <button class="ghost" data-mf="cancel">Cancel</button>
          ${P.test ? `<button class="ghost" data-mf="test">Test</button>` : ""}
          <button class="primary" data-mf="ok">${P.connector ? "Connect" : "Save"}</button>
        </div>
      </div>`;
    document.body.append(ov);
    const done = v => { ov.remove(); resolve(v); };
    // User-initiated only — the modal keeps focus until YOU reach for
    // the console.
    $("[data-mf=console]", ov).onclick = () =>
      window.open(P.link, "_blank", "noopener");
    ov.addEventListener("mousedown", e => { if (e.target === ov) done(null); });
    // The act takes seconds — it saves, then calls the provider for real
    // — and it used to give nothing back: no disabled state, no label
    // change, no line of text (user-caught 2026-08-16: "you click the
    // button, long delay, no feedback"). It also stayed clickable, so a
    // second click fired the whole pair again.
    const ok = $("[data-mf=ok]", ov), cancel = $("[data-mf=cancel]", ov);
    const stateEl = $("[data-mf=state]", ov);
    const okLabel = ok.innerHTML;
    let busy = false;
    // A3: `.busy` inline — same spinner, same phase-as-a-sentence, same
    // Courier progress as the block form, rendered under the act that
    // fired it. Elapsed appears only AFTER three seconds: before that it
    // is noise, and the whole reason it exists is telling a slow call
    // from a hung one.
    const say = (msg, kind = "") => {
      stateEl.className = `busy busy-inline${kind ? " " + kind : ""}`;
      stateEl.innerHTML = kind === "work"
        ? `<span class="spinner"></span><span class="busy-label">${esc(msg)}</span>`
          + `<span class="elapsed"></span>`
        : `<span class="busy-label">${esc(msg)}</span>`;
    };
    // Elapsed seconds, because a provider call that takes eight seconds
    // and one that has hung look identical without them.
    let tick = null, t0 = 0;
    // `which` is the button actually doing the work — without it a Test
    // relabelled SAVE to "Testing…", which is the wrong button entirely
    // (found in use, 2026-08-20).
    const setBusy = (on, label, which = null) => {
      const btn = which || ok;
      busy = on;
      ok.disabled = on;
      // Cancel stays LIVE. Disabling it locked the modal whenever the
      // provider was slow — worse than the silence it replaced. The key
      // is already saved by the time the test runs, so leaving mid-test
      // costs nothing but the verification.
      if (which) btn.disabled = on;
      btn.innerHTML = on ? esc(label) : (which ? "Test" : okLabel);
      clearInterval(tick);
      if (!on) { tick = null; return; }
      t0 = Date.now();
      tick = setInterval(() => {
        const el = $(".elapsed", stateEl);
        const secs = Math.round((Date.now() - t0) / 1000);
        if (el) el.textContent = secs >= 3 ? `${secs}s` : "";
      }, 1000);
    };
    // The scrim will not dismiss mid-flight — an accidental click should
    // not end an act you are waiting on. Cancel still will, deliberately.
    ov.addEventListener("mousedown", e => {
      if (e.target === ov && !busy) done(null);
    }, true);
    cancel.onclick = () => {
      if (busy) toast("Stopped waiting — nothing was saved.");
      clearInterval(tick);
      done(null);
    };
    // Test needs the key stored to call with it, so it saves first and
    // the foot line says so. It never closes: the whole point is to read
    // the answer and then decide.
    const testBtn = $("[data-mf=test]", ov);
    if (testBtn) testBtn.onclick = async () => {
      if (busy) return;
      const k = $("[data-mf=key]", ov).value.trim();
      if (!k) { say("Paste the key first.", "bad"); return; }
      const label = testBtn.innerHTML;
      testBtn.disabled = true;
      try {
        setBusy(true, "Testing…", testBtn);
        say(`A live call to ${P.name} — a few seconds.`, "work");
        // Nothing is stored. Testing used to save first, which made a
        // credential EXIST before the user agreed to keep it: the
        // first-run walkthrough advanced on Test, and Cancel left the key
        // behind (user 2026-08-20).
        await api("/api/settings/test", {
          method: "POST", json: { provider: P.test, key: k } });
        setBusy(false, "", testBtn);
        // What Test proves and what it does not (user, 2026-08-21). The
        // test is deliberately a models call, so it spends nothing — but
        // that means it passes on an account with no credit, and this
        // said "the key works" three seconds before the read died on
        // 429/insufficient_quota. Claiming more than was measured is the
        // one thing this product does not do.
        say(`${P.name} accepted the key — it is authentic. This does not `
            + `prove the account has credit; a run is what proves that. `
            + `Save to close.`, "ok");
      } catch (err) {
        setBusy(false, "", testBtn);
        // 400 = "That is not a valid key." — a sentence already.
        say(err.status === 400 ? err.message : `${P.name} refused it: ${err.message}`, "bad");
      } finally {
        testBtn.disabled = false;
        clearInterval(tick);
      }
    };

    $("[data-mf=ok]", ov).onclick = async () => {
      if (busy) return;
      const k = $("[data-mf=key]", ov).value.trim();      if (!k) { say("Paste the key first.", "bad"); return; }
      try {
        if (P.connector) {
          setBusy(true, "Syncing…");
          say(`Sending the key to ${P.name} and syncing its models…`, "work");
          const pub = await api(`/api/connectors/${P.connector}/key`, { method: "POST", json: { key: k } });
          if (pub.status !== "SYNCED") {
            setBusy(false);
            say(`${pub.label}: ${pub.status} — ${pub.last_error?.detail || "see the row"}`, "bad");
            return;
          }
          toast(`${pub.label}: ${pub.model_count} models synced.`);
        } else {
          // Save is a local write and nothing else — it is fast, and it
          // closes. Testing is the other button, by choice.
          setBusy(true, "Saving…");
          say("Saving the key to this studio…", "work");
          await api("/api/settings", { method: "POST", json: { [P.field]: k } });
          toast(`${P.name} key saved.`);
        }
        say("Done.", "ok");
        clearInterval(tick);
        done(true);
        renderSettings();
      } catch (err) {
        // In the modal, not only a toast: the toast can be missed and the
        // user is looking here.
        setBusy(false);
        say(err.message, "bad");
      }
    };
    $("[data-mf=key]", ov).focus();
  });
}

async function addCustomEngineModal() {
  const r = await modal({
    title: "Add your own image engine",
    body: "The endpoint must speak the OpenAI Images API (images.generate / images.edit). The key is stored in settings.json and leaves this machine only to call this endpoint.",
    fields: [
      { name: "label", label: "Name", placeholder: "e.g. local SDXL, studio ComfyUI" },
      { name: "base_url", label: "Base URL", placeholder: "https://api.example.com/v1" },
      { name: "model", label: "Model", placeholder: "the model id this endpoint expects" },
      { name: "api_key", label: "API key" },
      // C9 — an endpoint you host is the only one whose prompt limit
      // anyone here knows. Stated, it becomes a gate readable before a
      // render; unstated, nothing is checked, which is the honest
      // default because nobody has said.
      { name: "prompt_limit", label: "Prompt limit (characters)",
        placeholder: "leave blank if it has none, or you do not know" },
    ],
    confirmLabel: "Add engine",
  });
  if (r === null) return;
  try {
    await api("/api/settings/engines", { method: "POST", json: r });
    toast(`${r.label} added — it now appears in every Model dropdown.`);
    renderSettings();
  } catch (err) { toast(err.message, true); }
}

/* F4 — the provider marquee: ~16 tiles, duplicated for a seamless ~36s
   loop, mask-faded at the edges. Icons are the LobeHub static set served
   locally from /provider-icons/ — never hotlinked. */
const MARQUEE_PROVIDERS = [
  // Tile names follow mock 18a (re-exported with SETTINGS_CONTROL_PANEL,
  // 2026-08-05): the developer's name, not the product's.
  ["openai", "OpenAI"], ["claude-color", "Anthropic"], ["gemini-color", "Google"],
  ["meta-color", "Meta"], ["mistral-color", "Mistral"], ["deepseek-color", "DeepSeek"],
  ["qwen-color", "Qwen"], ["xai", "xAI"], ["nvidia-color", "NVIDIA"],
  ["aws-color", "Amazon"], ["cohere-color", "Cohere"], ["perplexity-color", "Perplexity"],
  ["minimax-color", "MiniMax"], ["moonshot", "Moonshot"], ["nousresearch", "Nous"],
  ["liquid", "Liquid"],
];

function buildProviderMarquee(host) {
  if (!host) return;
  const tile = ([slug, name]) =>
    `<span class="mq-tile"><img src="/provider-icons/${slug}.png" alt="" onerror="this.remove()">${esc(name)}</span>`;
  const seq = MARQUEE_PROVIDERS.map(tile).join("");
  host.innerHTML = `<div class="mq-track">${seq}${seq}</div>`;
}

/* Inline rename (PRODUCTIONS_PLAN A5, canonical): a label the user owns is
   renamed in place — the label becomes an input at the same position and
   type size, pre-filled and selected; Enter commits, Esc reverts, blur
   commits. Never a dialog, never a separate edit screen. `save(name)`
   persists and may return the canonical name. */
function inlineRename(el, save) {
  if (el.querySelector("input")) return;
  const current = el.textContent.trim();
  const input = document.createElement("input");
  input.type = "text";
  input.className = "inline-rename";
  input.value = /untitled/i.test(current) ? "" : current;
  input.placeholder = "name this production…";
  el.textContent = "";
  el.append(input);
  input.focus();
  input.select();
  let settled = false;
  const finish = text => {
    if (settled) return;
    settled = true;
    el.textContent = text;
  };
  const commit = async () => {
    const name = input.value.trim();
    if (!name || name === current) return finish(current);
    try { finish((await save(name)) || name); }
    catch (err) { toast(err.message, true); finish(current); }
  };
  input.onkeydown = e => {
    if (e.key === "Escape") finish(current);
    else if (e.key === "Enter") { e.preventDefault(); commit(); }
  };
  input.onblur = commit;
}
async function copyText(text, what = "Prompt") {
  try {
    await navigator.clipboard.writeText(text);
    toast(`${what} copied — ${text.length.toLocaleString()} chars.`);
  } catch {
    toast("Clipboard unavailable — select the text and copy manually.", true);
  }
}

// Reading view (canonical, design review 2026-07-30): the app dialog holding
// one scrollable Courier document with an identity line — a copied prompt
// must not lose its context. For prompts, logs, raw JSON; never for forms.
function promptOverlay(title, text, identity = "") {
  const ov = document.createElement("div");
  ov.className = "modal-scrim";
  ov.innerHTML = `
    <div class="modal prompt-full" role="dialog" aria-modal="true">
      <div class="modal-title">${esc(title)}</div>
      ${identity ? `<div class="reading-id">${esc(identity)}</div>` : ""}
      <pre class="prompt-full-pre">${esc(text)}</pre>
      <div class="modal-actions">
        <button class="ghost" data-mf="copy">Copy</button>
        <button class="primary" data-mf="ok">Close</button>
      </div>
    </div>`;
  document.body.append(ov);
  const done = () => { window.removeEventListener("keydown", onKey, true); ov.remove(); };
  const onKey = e => { if (e.key === "Escape") { e.stopPropagation(); done(); } };
  window.addEventListener("keydown", onKey, true);
  ov.addEventListener("mousedown", e => { if (e.target === ov) done(); });
  $("[data-mf=copy]", ov).onclick = () => copyText(text);
  $("[data-mf=ok]", ov).onclick = done;
  $("[data-mf=ok]", ov).focus();
}

/* Role picker (planning session 2026-07-30): the role vocabulary is finite
   and load-bearing, and every title the user could want already exists in a
   list the app maintains — so the picker offers both instead of a blank box. */
const ROLE_FAMILIES = [
  { head: "SCENE_REFERENCE", desc: "anchors a whole scene or composition — what promotion usually creates", kind: "scene", titled: true },
  { head: "LOCATION_GEOMETRY", desc: "a place's geometry and camera, light excluded — light studies anchor to these", kind: "scene", titled: true },
  { head: "CHARACTER_LIKENESS", desc: "a named character's face and build — never costume or lighting", kind: "CHARACTER", titled: true },
  { head: "VEHICLE_GEOMETRY", desc: "exact vehicle geometry", kind: "VEHICLE", titled: true },
  { head: "PROP_REFERENCE", desc: "a prop or device", kind: "PROP", titled: true },
  { head: "WORLD_TEXTURE", desc: "the world's condition — wear, patina, entropy; auto-attached to every render", kind: "style", titled: false },
  { head: "COLOR_PALETTE", desc: "the film's color language — hue, value key, saturation; auto-attached to every render", kind: "style", titled: false },
  { head: "CINEMATOGRAPHY_STYLE", desc: "light behaviour, lens and framing — never palette; auto-attached to every render", kind: "style", titled: false },
  { head: "BOARD_RENDERING_STYLE", desc: "how boards are PRESENTED — medium and finish only, nothing about the film; auto-attached to every render", kind: "style", titled: false },
  { head: "BOARD_LAYOUT_STYLE", desc: "board assembly grammar — gates Assembly, never enters a panel render", kind: "style", titled: false },
];

// Controls facets are semi-finite per family: seeded as toggle chips,
// free-typing stays possible for odd cases. Notes stay free text — they
// are provenance prose, not vocabulary.
const CONTROL_SUGGESTIONS = {
  CHARACTER_LIKENESS: ["face", "hair", "build", "age"],
  VEHICLE_GEOMETRY: ["proportions", "panels", "stance", "details"],
  PROP_REFERENCE: ["form", "scale", "materials"],
  SCENE_REFERENCE: ["composition", "content", "light", "palette"],
  LOCATION_GEOMETRY: ["geometry", "layout", "camera"],
};

let _roleCtx = null;  // {refs, subjects, locations} — fetched once per session view
async function roleContext() {
  if (_roleCtx) return _roleCtx;
  const [refs, subjects, locs] = await Promise.all([
    api("/api/references").catch(() => []),
    api("/api/subjects").catch(() => []),
    api("/api/screenplay/locations").catch(() => ({ locations: [] })),
  ]);
  return _roleCtx = { refs, subjects, locations: (locs.locations || []).map(l => l.location) };
}

// Suggestions per family: existing groups first (same title = same bench
// checkbox), then canonical names from cast cards / screenplay locations.
function titleSuggestions(head, ctx, extras = []) {
  const fam = ROLE_FAMILIES.find(f => f.head === head);
  const out = [];
  const seen = new Set();
  const add = (value, note) => {
    const v = String(value || "").trim().toUpperCase();
    if (v && !seen.has(v)) { seen.add(v); out.push({ value: v, note }); }
  };
  const groups = {};
  for (const r of ctx.refs) {
    if (roleHead(r.role) !== head) continue;
    const suffix = String(r.role).split("—")[1]?.trim();
    if (suffix) groups[suffix.toUpperCase()] = (groups[suffix.toUpperCase()] || 0) + 1;
  }
  Object.entries(groups).forEach(([t, n]) =>
    add(t, `joins existing group (${n} image${n > 1 ? "s" : ""})`));
  extras.forEach(x => add(x, "from this panel"));
  if (fam && ["CHARACTER", "VEHICLE", "PROP"].includes(fam.kind)) {
    ctx.subjects.filter(s => s.kind === fam.kind)
      .forEach(s => add(s.name, "from cast & subjects"));
  }
  if (fam && fam.kind === "scene") {
    ctx.locations.slice(0, 10).forEach(l => add(l, "from the screenplay"));
  }
  return out.slice(0, 10);
}

/* The role dialog: family dropdown with plain-language jobs, title with
   click-to-fill sourced suggestions, live uppercase, assembled preview.
   Resolves {role, title, ...extra field values} or null. */
function roleDialog({ title, body = "", prefillHead = "SCENE_REFERENCE",
                      prefillTitle = "", extras = [], fields = [],
                      confirmLabel = "Confirm" }) {
  return new Promise(async resolve => {
    const ctx = await roleContext();
    const ov = document.createElement("div");
    ov.className = "modal-scrim";
    ov.innerHTML = `
      <div class="modal" role="dialog" aria-modal="true">
        <div class="modal-title">${esc(title)}</div>
        ${body ? `<p class="modal-body">${esc(body)}</p>` : ""}
        <label class="modal-field">Role — the single job this image does
          <select data-rf="head">
            ${ROLE_FAMILIES.map(f => `<option value="${f.head}" ${f.head === prefillHead ? "selected" : ""} title="${esc(f.desc)}">${f.head} — ${esc(f.desc.split("—")[0].trim())}</option>`).join("")}
          </select>
        </label>
        <label class="modal-field" data-rf="title-wrap">Title
          <input type="text" data-rf="title" value="${esc(prefillTitle.toUpperCase())}" placeholder="name it after the subject or object so panels pre-check it">
          <span class="role-suggest" data-rf="suggest"></span>
        </label>
        ${fields.map((f, i) => `
          <label class="modal-field">${esc(f.label)}
            ${f.type === "file"
              ? `<input type="file" data-mf="${i}" accept="image/*">`
              : `<input type="text" data-mf="${i}" value="${esc(f.value || "")}" placeholder="${esc(f.placeholder || "")}">`}
            ${f.name === "controls" ? `<span class="role-suggest" data-rf="ctl-chips"></span>` : ""}
            ${f.hint ? `<span class="hint">${esc(f.hint)}</span>` : ""}
          </label>`).join("")}
        <div class="role-preview" data-rf="preview"></div>
        <div class="modal-actions">
          <button class="ghost" data-mf="cancel">Cancel</button>
          <button class="primary" data-mf="ok">${esc(confirmLabel)}</button>
        </div>
      </div>`;
    document.body.append(ov);
    const headSel = $("[data-rf=head]", ov);
    const titleIn = $("[data-rf=title]", ov);
    const famOf = () => ROLE_FAMILIES.find(f => f.head === headSel.value);
    const assembled = () => {
      const fam = famOf();
      const t = titleIn.value.trim();
      return fam.titled && t ? `${headSel.value} — ${t}` : headSel.value;
    };
    const ctlIdx = fields.findIndex(f => f.name === "controls");
    const syncCtlChips = () => {
      const host = $("[data-rf=ctl-chips]", ov);
      if (!host || ctlIdx < 0) return;
      const input = $(`[data-mf="${ctlIdx}"]`, ov);
      const current = input.value.split(",").map(s => s.trim().toLowerCase()).filter(Boolean);
      // Multi-select facets are .set, never .on — amber fill is reserved
      // for single-choice chips (design review 2026-07-30b).
      host.innerHTML = (CONTROL_SUGGESTIONS[headSel.value] || []).map(cName =>
        `<button type="button" class="vchip${current.includes(cName) ? " set" : ""}" data-ctl="${cName}">${cName}</button>`).join("");
      $$("[data-ctl]", host).forEach(b => {
        b.onclick = () => {
          const tokens = input.value.split(",").map(s => s.trim()).filter(Boolean);
          const i = tokens.findIndex(t => t.toLowerCase() === b.dataset.ctl);
          if (i >= 0) tokens.splice(i, 1); else tokens.push(b.dataset.ctl);
          input.value = tokens.join(", ");
          syncCtlChips();
        };
      });
    };
    const sync = () => {
      const fam = famOf();
      $("[data-rf=title-wrap]", ov).classList.toggle("hidden", !fam.titled);
      $("[data-rf=suggest]", ov).innerHTML = fam.titled
        ? titleSuggestions(headSel.value, ctx, extras).map(s =>
            `<button type="button" class="vchip" data-fill="${esc(s.value)}" title="${esc(s.note)}">${esc(s.value)}</button>`).join("")
        : "";
      $$("[data-fill]", ov).forEach(b => {
        b.onclick = () => { titleIn.value = b.dataset.fill; sync(); };
      });
      syncCtlChips();
      syncPreview();
    };
    // The preview earns its place only when it differs from what was typed —
    // a preview that repeats the input is noise (design review 2026-07-30b).
    const syncPreview = () => {
      const show = famOf().titled && titleIn.value.trim();
      const pv = $("[data-rf=preview]", ov);
      pv.classList.toggle("hidden", !show);
      pv.textContent = show ? assembled() : "";
    };
    if (ctlIdx >= 0) $(`[data-mf="${ctlIdx}"]`, ov)?.addEventListener("input", syncCtlChips);
    titleIn.addEventListener("input", () => {
      const pos = titleIn.selectionStart;
      titleIn.value = titleIn.value.toUpperCase();
      titleIn.setSelectionRange(pos, pos);
      syncPreview();
    });
    headSel.addEventListener("change", sync);
    sync();
    const done = val => { window.removeEventListener("keydown", onKey, true); ov.remove(); resolve(val); };
    const collect = () => {
      const fam = famOf();
      if (fam.titled && !titleIn.value.trim()) { titleIn.focus(); return undefined; }
      const out = { role: assembled(), title: titleIn.value.trim() };
      fields.forEach((f, i) => {
        const el = $(`[data-mf="${i}"]`, ov);
        out[f.name] = f.type === "file" ? (el.files[0] || null) : el.value.trim();
      });
      return out;
    };
    const onKey = e => {
      if (e.key === "Escape") { e.stopPropagation(); done(null); }
      else if (e.key === "Enter" && e.target.closest?.("button")) return;
      else if (e.key === "Enter" && e.target.tagName !== "TEXTAREA") {
        e.preventDefault();
        const v = collect(); if (v !== undefined) done(v);
      }
    };
    window.addEventListener("keydown", onKey, true);
    ov.addEventListener("mousedown", e => { if (e.target === ov) done(null); });
    $("[data-mf=cancel]", ov).onclick = () => done(null);
    $("[data-mf=ok]", ov).onclick = () => { const v = collect(); if (v !== undefined) done(v); };
    (famOf().titled ? titleIn : $("[data-mf=ok]", ov)).focus();
  });
}

const askText = async (title, label, opts = {}) => {
  const r = await modal({
    title, body: opts.body || "",
    // `textarea` passes through: a description is a sentence or two and
    // a trait list is one per line — both are unreadable in a one-line
    // input, which is what they got until 2026-09-12.
    fields: [{ name: "v", label, value: opts.value || "",
               textarea: !!opts.textarea,
               placeholder: opts.placeholder || "", hint: opts.hint || "" }],
    confirmLabel: opts.confirmLabel || "Confirm", danger: !!opts.danger,
  });
  return r === null ? null : r.v;
};

/* --------------------------------------------------------------- lightbox */

const lb = {
  items: [], index: 0, zoomed: false,
  panX: 0, panY: 0, dragging: false, startX: 0, startY: 0,
};

function openLightbox(items, index = 0) {
  lb.items = items;
  lb.index = index;
  const wasOpen = !$("#lightbox").classList.contains("hidden");
  $("#lightbox").classList.remove("hidden");
  lbShow();
  if (!wasOpen) modalOpened($("#lightbox"), "image", () => {
    $("#lightbox").classList.add("hidden"); lb.items = []; });
}

function closeLightbox() {
  $("#lightbox").classList.add("hidden");
  lb.items = [];
  modalClosed($("#lightbox"));
}

// The lightbox opens at the md tier (a few hundred KB) for a fast fit-view and
// pulls the raw 20–40 MB full image only when the user zooms to 100% (user
// 2026-08-09: loading full on open was slow and sometimes stalled). Only our
// image endpoints take ?size=; anything else loads unchanged.
const lbSize = (s, sz) => /\/image(\?v=\d+)?$/.test(String(s || "")) ? `${s}${s.includes("?") ? "&" : "?"}size=${sz}` : s;

// The picture on screen, at full size, as a file.
async function lbDownload(btn) {
  const item = lb.items[lb.index], src = String(item.src).replace(/([?&])size=\w+/, "$1size=full");
  btn.disabled = true;
  btn.textContent = "Downloading";
  try {
    const res = await fetch(src);
    if (!res.ok) throw new Error(`The picture could not be read (${res.status})`);
    const blob = await res.blob(), url = URL.createObjectURL(blob);
    const ext = { "image/jpeg": "jpg", "image/svg+xml": "svg" }[blob.type] || blob.type.split("/")[1] || "png";
    const name = String(item.caption || "").replace(/[\\/:*?"<>|\s]+/g, " ").trim().slice(0, 80) || "picture";
    const a = Object.assign(document.createElement("a"), { href: url, download: `${name}.${ext}` });
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
  } catch (err) { btn.title = err.message; toast(`Not downloaded. ${err.message}`, true); }
  finally { btn.disabled = false; btn.textContent = "Download"; }
}

function lbShow() {
  const item = lb.items[lb.index];
  if (!item) return;
  lb.zoomed = false; lb.panX = lb.panY = 0; lb.atFull = false;
  lb.full = item.src;
  const img = $("#lb-img");
  const stage = $(".lb-stage");
  stage.classList.remove("zoomed");
  img.style.transform = "";
  img.onload = null;
  img.src = lbSize(item.src, "md");
  // B10: the same fact travels with the picture into the lightbox.
  $("#lb-caption").textContent = `${item.caption}${
    item.grammar ? `  ·  GRAMMAR — ${item.grammar}` : ""}  ·  ${
    lb.index + 1}/${lb.items.length}`;
  const setZoomLabel = () => {
    $("#lb-zoom").textContent = img.naturalWidth
      ? `${img.naturalWidth}×${img.naturalHeight} — fit (click for 100%)`
      : "";
  };
  img.complete ? setZoomLabel() : (img.onload = setZoomLabel);
  // The md tier paints immediately (2026-08-09: loading the raw 20-40MB
  // file on open was slow and sometimes stalled), and then the FULL image
  // is fetched behind it and swapped in when it has decoded — so the
  // lightbox always ends at full size without ever waiting to open
  // (user 2026-08-15: "I do not get the full sized image"). Zoom no
  // longer has to be the way you reach it.
  const full = lb.full;
  if (full && lbSize(full, "md") !== full) {
    const pre = new Image();
    pre.onload = () => {
      // the viewer may have stepped to another take while this loaded
      if (lb.full !== full) return;
      img.src = full;
      lb.atFull = true;
      setZoomLabel();
    };
    pre.src = full;
  }
  $(".lb-prev").style.visibility = lb.items.length > 1 ? "visible" : "hidden";
  $(".lb-next").style.visibility = lb.items.length > 1 ? "visible" : "hidden";
}

function lbStep(delta) {
  if (lb.items.length < 2) return;
  lb.index = (lb.index + delta + lb.items.length) % lb.items.length;
  lbShow();
}

function lbApplyPan() {
  $("#lb-img").style.transform = `translate(${lb.panX}px, ${lb.panY}px)`;
}

function initLightbox() {
  const box = $("#lightbox");
  const stage = $(".lb-stage", box);
  const img = $("#lb-img");

  $(".lb-close", box).onclick = closeLightbox;
  $(".lb-get", box).onclick = e => lbDownload(e.currentTarget);
  $(".lb-prev", box).onclick = () => lbStep(-1);
  $(".lb-next", box).onclick = () => lbStep(1);
  box.addEventListener("click", e => { if (e.target === stage) closeLightbox(); });

  img.addEventListener("click", () => {
    if (lb.moved) { lb.moved = false; return; }
    lb.zoomed = !lb.zoomed;
    stage.classList.toggle("zoomed", lb.zoomed);
    if (lb.zoomed) {
      // center the 100% view on the stage
      const zoomIn = () => {
        lb.panX = Math.min(0, (stage.clientWidth - img.naturalWidth) / 2);
        lb.panY = Math.min(0, (stage.clientHeight - img.naturalHeight) / 2);
        lbApplyPan();
        $("#lb-zoom").textContent = `${img.naturalWidth}×${img.naturalHeight} — 100% (drag to pan, click to fit)`;
      };
      // Pull the real pixels only now — the fit view was the md tier.
      if (!lb.atFull && lb.full && lbSize(lb.full, "md") !== lb.full) {
        lb.atFull = true;
        $("#lb-zoom").textContent = "loading full resolution…";
        img.onload = () => { img.onload = null; if (lb.zoomed) zoomIn(); };
        img.src = lb.full;
      } else zoomIn();
    } else {
      img.style.transform = "";
      $("#lb-zoom").textContent = `${img.naturalWidth}×${img.naturalHeight} — fit (click for 100%)`;
    }
  });

  img.addEventListener("mousedown", e => {
    if (!lb.zoomed) return;
    e.preventDefault();
    lb.dragging = true;
    lb.moved = false;
    lb.startX = e.clientX - lb.panX;
    lb.startY = e.clientY - lb.panY;
    stage.classList.add("panning");
  });
  window.addEventListener("mousemove", e => {
    if (!lb.dragging) return;
    const nx = e.clientX - lb.startX, ny = e.clientY - lb.startY;
    if (Math.abs(nx - lb.panX) + Math.abs(ny - lb.panY) > 3) lb.moved = true;
    lb.panX = nx; lb.panY = ny;
    lbApplyPan();
  });
  window.addEventListener("mouseup", () => {
    lb.dragging = false;
    stage.classList.remove("panning");
  });

  window.addEventListener("keydown", e => {
    if (box.classList.contains("hidden")) return;
    if (e.key === "Escape") closeLightbox();
    else if (e.key === "ArrowLeft") lbStep(-1);
    else if (e.key === "ArrowRight") lbStep(1);
  });
}

/* ------------------------------------------------------------- navigation */

const views = { status: renderStatus, screenplay: renderScreenplay, wizard: renderWizard,
                references: renderReferences, specs: renderSpecs, boards: renderBoards,
                assembly: renderAssembly,
                projects: () => renderSettings("productions"),
                settings: renderSettings };
const STAGE_ORDER = ["screenplay", "wizard", "specs", "boards", "assembly"];
let activeView = "status";

// Tabs never lock (user, 2026-12-27: "Never lock tabs. Just keep them
// empty."). A stage with nothing in it opens and says so; its acts keep
// their own gates.
let _bandState = null;  // last /api/state

/* Persistent UI state (user ruling 2026-08-02): every toggle and
   selection survives refresh and view switches. Namespaced per
   production so switching productions keeps each one's workbench as it
   was left. localStorage — device-local working state, not canon. */
let _activeSlug = "";
let _uiState = {};
const _uiKey = () => `sbUI:${_activeSlug}`;
function uiLoad(slug) {
  _activeSlug = slug || "";
  try { _uiState = JSON.parse(localStorage.getItem(_uiKey()) || "{}"); }
  catch { _uiState = {}; }
}
const uiGet = (k, d) => (k in _uiState ? _uiState[k] : d);
function uiSet(k, v) {
  _uiState[k] = v;
  try { localStorage.setItem(_uiKey(), JSON.stringify(_uiState)); } catch { /* full/blocked */ }
}

/* The cached Scene Scan follows the same per-production rule — an
   un-namespaced copy once leaked one film's locations and cast into
   another's Locations table and casting chips. */
function wizACache() {
  try { return JSON.parse(localStorage.getItem(`wizardAnalysis:${_activeSlug}`) || "null"); }
  catch { return null; }
}
function wizACacheSet(a) {
  try { localStorage.setItem(`wizardAnalysis:${_activeSlug}`, JSON.stringify(a)); }
  catch { /* full/blocked */ }
}

/* Page-text overrides (debug tool, user request 2026-08-03): exact-text →
   replacement pairs, install-level on the server, applied to every render.
   Alt-click in text-edit mode rewrites the clicked text via the standard
   modal; "clear" in Settings → Debug tools removes everything. */
let _textOverrides = {};
let _toRaf = 0;
// Server-declared (owner installs only). Until /api/settings has been
// seen this stays false, so nothing debug-shaped ever flashes for
// customers.
let _debugTools = false;
const textEditMode = () =>
  _debugTools && localStorage.getItem("sbTextEdit") === "1";

async function loadTextOverrides() {
  try { _textOverrides = (await api("/api/debug/text-overrides")).overrides || {}; }
  catch { _textOverrides = {}; }
}

function applyTextOverrides(root) {
  if (!Object.keys(_textOverrides).length) return;
  const w = document.createTreeWalker(root || document.body, NodeFilter.SHOW_TEXT);
  for (let n = w.nextNode(); n; n = w.nextNode()) {
    const trimmed = n.textContent.trim();
    if (trimmed && Object.prototype.hasOwnProperty.call(_textOverrides, trimmed)
        && _textOverrides[trimmed] !== trimmed) {
      n.textContent = n.textContent.replace(trimmed, _textOverrides[trimmed]);
    }
  }
}

// Re-renders happen constantly; re-apply after DOM changes, debounced to a
// frame. Replaced text no longer matches any key, so this cannot loop.
new MutationObserver(() => {
  if (_toRaf) return;
  _toRaf = requestAnimationFrame(() => { _toRaf = 0; applyTextOverrides(); });
}).observe(document.documentElement, { childList: true, subtree: true });

function updateTextEditChip() {
  let chip = document.getElementById("text-edit-chip");
  if (!textEditMode()) { chip?.remove(); return; }
  if (!chip) {
    chip = document.createElement("div");
    chip.id = "text-edit-chip";
    chip.className = "text-edit-chip mono";
    chip.textContent = "TEXT EDIT ON";
    chip.title = "Alt-click any text to rewrite it · turn it off in Settings → Debug tools";
    document.body.append(chip);
  }
}

document.addEventListener("click", async e => {
  if (!textEditMode() || !e.altKey) return;
  e.preventDefault();
  e.stopPropagation();
  let node = null;
  const range = document.caretRangeFromPoint?.(e.clientX, e.clientY);
  if (range?.startContainer?.nodeType === Node.TEXT_NODE) node = range.startContainer;
  if (!node?.textContent?.trim()) {
    node = [...(e.target.childNodes || [])]
      .find(n => n.nodeType === Node.TEXT_NODE && n.textContent.trim());
  }
  const current = node?.textContent.trim();
  if (!current) return toast("No editable text there — Alt-click directly on words.", true);
  // If this text is already a rewrite, edit against its ORIGINAL so one
  // key per string exists and "clear" restores cleanly.
  const key = Object.keys(_textOverrides)
    .find(k => _textOverrides[k] === current) || current;
  const vals = await modal({
    title: "Rewrite page text",
    body: "Applies everywhere this exact text appears and survives refresh. "
          + "Workbench copy on this install only — never production data.",
    fields: [{ name: "text", label: "Text", textarea: true, value: current }],
    confirmLabel: "Rewrite",
  });
  if (vals === null) return;
  const next = vals.text;
  if (!next || next === key) delete _textOverrides[key];
  else _textOverrides[key] = next;
  try {
    await api("/api/debug/text-overrides", { method: "PUT",
      json: { overrides: _textOverrides } });
    if (node && node.textContent.trim() === current) {
      node.textContent = node.textContent.replace(current, next || key);
    }
    applyTextOverrides();
    toast(next && next !== key ? "Text rewritten — applies everywhere it appears."
                               : "Rewrite removed — original text restored on next render.");
  } catch (err) { toast(err.message, true); }
}, true);

for (const navSel of ["#nav", "#tools-nav"]) {
  $(navSel).addEventListener("click", e => {
    const btn = e.target.closest("button[data-view]");
    if (!btn) return;
    const view = btn.dataset.view;
    showView(view);
  });
}

bindBar();

const NO_MODEL_SENTENCE = "Everything past the screenplay runs on an AI "
  + "model, and none is connected yet.";
/* The dev loop blanks stored credentials so a mis-click cannot spend, and
   the app then looked exactly like an install with no key — so it sent
   the user to Settings to add the key already sitting there saved (user,
   2026-09-01: "I added key and cant access the screenplay tab"). A gate
   names the condition it is ACTUALLY enforcing. */
const KEYS_SUPPRESSED_SENTENCE = "Your key is saved, but this dev session "
  + "is hiding it so a mis-click cannot spend. Restart with "
  + "`.\\dev.bat --keys` to let renders through.";
const noModelSentence = () =>
  _bandState?.capability?.keys_suppressed
    ? KEYS_SUPPRESSED_SENTENCE : NO_MODEL_SENTENCE;
/* A stage with nothing in it yet: one label, and the way to the stage that
   fills it. Every tab opens; an empty one is only empty (user, 2026-12-27). */
const EMPTY_FROM = { script: ["screenplay", "Screenplay"],
                     specs: ["wizard", "Production Design"],
                     boards: ["specs", "Breakdowns"],
                     assembly: ["boards", "Panels"] };
const stageEmpty = (label, stage) =>
  `<div class="panel mini mono" data-f="stage-empty">${esc(label)} &middot;
   <button type="button" class="text-act" data-f="to-stage">${EMPTY_FROM[stage][1]} ↗</button></div>`;
const bindStageEmpty = (host, stage) => {
  $("[data-f=to-stage]", host).onclick = () => showView(EMPTY_FROM[stage][0]);
};

function useTemplate(id) {
  const main = $("#main");
  main.replaceChildren($(`#${id}`).content.cloneNode(true));
  return main;
}

/* Model selectors state their gate (user ruling 2026-08-01): only engines
   with a configured key are listed; with none, the selector itself says
   so instead of offering models that cannot run. Returns whether any
   engine is ready.

   C7 (CONNECTORS_UI_PLAN): enabled connector models join every selector,
   grouped by capability (never by seller); each option states refs,
   ceiling and price — a name is not enough. A failing connector's models
   STAY listed and fail loudly at render — never a silent substitution.
   A search button beside the select opens the picker (search the enabled
   set first, escalate the same query to the full catalog). */


/* R16 (CANONIZATION_PASS): the mock engine is reachable but never a
   peer of a paid engine — in every dropdown it renders LAST, after a
   disabled Courier divider, in --ink-faint. */
const MOCK_OPT = s => (s.engines || {}).mock?.configured
  ? `<option disabled class="opt-debug">&mdash; DEBUG &mdash;</option>`
    + `<option value="mock" class="opt-debug">MOCK ENGINE &middot; no cost</option>`
  : "";

/* Research passes (Scene Scan, breakdown draft, bible draft) list
   NARRATIVE homes only — never image engines. The connectors rewrite let
   or:/fal: image ids leak into these selects, where every pick was a
   server-side 422 (F6 fix, 2026-08-04). */
async function fillNarrativeSelect(sel) {
  if (!sel) return false;
  let s = {};
  try { s = await api("/api/settings"); } catch { /* stated below */ }
  const eng = s.engines || {};
  const usable = [], failed = [];
  const put = (id, label) =>
    (eng[id]?.last_test?.ok === false ? failed : usable).push([id, label]);
  if (eng.gemini?.configured) put("gemini", "Gemini (research pass)");
  if (eng.openai?.configured)
    put("openai", `ChatGPT — ${s.openai_chat_model || s.openai_chat_model_default || "gpt-5.6"}`);
  if (eng.anthropic?.configured)
    put("anthropic", `Anthropic — ${s.anthropic_model || "Claude"}`);
  if (s.openrouter_narrative_ready)
    usable.push(["openrouter", `OpenRouter — ${s.openrouter_narrative_model}`]);
  if (!usable.length && eng.mock?.configured) {
    // Only the debug engine exists: it may serve, quarantined, alone.
    sel.disabled = false;
    sel.innerHTML = MOCK_OPT(s);
    sel.value = "mock";
    return true;
  }
  if (!usable.length) {
    sel.innerHTML = failed.length
      ? `<option value="">KEY FAILED ITS TEST</option>`
      : `<option value="">NO NARRATIVE MODEL</option>`;
    sel.disabled = true;
    sel.title = failed.length
      ? "Every configured key failed its last test — retest or replace it in Settings."
      : "Narrative passes need an OpenAI, Gemini or Anthropic key, or the OpenRouter connection.";
    return false;
  }
  const prev = sel.value;
  sel.disabled = false;
  sel.innerHTML = usable.map(([v, l]) => `<option value="${esc(v)}">${esc(l)}</option>`).join("")
    + failed.map(([v, l]) =>
      `<option value="${esc(v)}" disabled>${esc(l)} — KEY FAILED ITS TEST</option>`).join("")
    + MOCK_OPT(s);
  if (prev && (usable.some(([v]) => v === prev) || prev === "mock")) sel.value = prev;
  else if (usable.some(([v]) => v === s.narrative_provider))
    sel.value = s.narrative_provider;  // the Settings role is the default
  return true;
}


/* The engine picker (mock 16e): search at the top, capability on every
   row, escalation to the full catalog as the last row. Three rules: a
   name is not enough; the limit that bites is amber at the point of
   choice; never a silent substitution. */

/* Deep links (user 2026-08-12): every stage AND its selection is a plain
   shareable path — /panels/SPEC-0001, /boards/SPEC-0001/BOARD-0002,
   /panels/SPEC-0001/P03. An old /boards/SPEC-0001/arrange opens the
   board. Internal view names
   predate the stage renames; the URL speaks the product's words and
   these tables translate. The server serves index.html for any non-API
   path, so a pasted link boots straight into the addressed room. */
const VIEW_PATH = { status: "status", screenplay: "screenplay",
  wizard: "production-design", specs: "breakdowns", boards: "panels",
  assembly: "boards", references: "reference", projects: "productions",
  settings: "settings" };
const PATH_VIEW = Object.fromEntries(
  Object.entries(VIEW_PATH).map(([v, p]) => [p, v]));

let _routePanel = "";  // /panels/<spec>/<panel> — scroll target, one shot

function applyRoute(pathname) {
  const segs = pathname.split("/").filter(Boolean).map(decodeURIComponent);
  const view = PATH_VIEW[segs[0] || ""];
  if (!view) return null;
  const sel = segs[1] || "";
  const sub = segs[2] || "";
  if (view === "specs") uiSet("openSpec", sel);
  if (view === "boards" && sel) {
    uiSet("boardSpec", sel);
    _routePanel = sub;
  }
  // The address decides here too: /boards is the grid, whatever was open.
  if (view === "assembly") {
    uiSet("asmSpec", sel);
    uiSet("drilledBoard", sub === "arrange" ? "" : sub);
  }
  // Every page has an address (user 2026-10-17): Production Design's tabs
  // and item pages, and the settings tabs, ride in the path too.
  if (view === "wizard") _pdRoute = pdRouteFrom(segs.slice(1));
  if (view === "settings" && sel) uiSet("settingsTab", sel);
  return view;
}

/* Where Production Design should open; its addresses are read and written
   in production_design.js. */
let _pdRoute = null;

function currentPath() {
  const enc = encodeURIComponent;
  let path = "/" + (VIEW_PATH[activeView] || "status");
  const sel = activeView === "specs" ? uiGet("openSpec", "")
    : activeView === "boards" ? uiGet("boardSpec", "")
    : activeView === "assembly" ? uiGet("asmSpec", "") : "";
  if (sel) {
    path += "/" + enc(sel);
    if (activeView === "assembly") {
      const board = uiGet("drilledBoard", "");
      if (board) path += "/" + enc(board);
    }
  }
  if (activeView === "wizard" && $("#pz")) path += pdPathNow();
  if (activeView === "settings" && uiGet("settingsTab", "")) path += "/" + enc(uiGet("settingsTab", ""));
  return path;
}

// Keep the address honest after any selection change. replace by default
// (selection refinement); push for a genuine navigation step.
function syncUrl(push = false) {
  const p = currentPath();
  if (location.pathname === p) return;
  history[push ? "pushState" : "replaceState"](null, "", p + location.search);
  _routedPath = p;
}

window.addEventListener("popstate", () => {
  // Back with a modal open closes the modal and nothing else.
  if (modalsFollowUrl()) return;
  if (location.pathname === _routedPath) return;
  const v = applyRoute(location.pathname);
  if (!v) return;
  // Within Production Design a step back is a tab or an item, not a
  // fresh render of the whole stage.
  if (v === "wizard" && activeView === "wizard" && _pdRoute) {
    const r = _pdRoute; _pdRoute = null;
    _routedPath = location.pathname;
    return pdOpen(r.tab, r.id, { push: false });
  }
  showView(v, { push: false });
});

/* Every modal has an address (user 2026-10-17: "every page and modal
   needs a unique url" — reported as "went into the color swatch modal
   and could not go back"). Every modal in this app is a `.modal-scrim`
   appended to <body>, so one observer covers them all: opening pushes
   `?m=<name>` onto the page's address, closing steps back off it, and
   the browser's Back closes the top modal the way its own Escape does.
   The name comes from the modal's title, so it reads as what is open.
   A modal registered in MODAL_OPENERS also reopens from a pasted link. */
const _modals = [];
let _modalBacking = 0;      // history.back() calls of our own, in flight
let _routedPath = "";
const MODAL_OPENERS = {};
function modalName(ov) {
  if (ov.dataset.url) return ov.dataset.url;
  const t = $(".modal-title, .sv-title", ov)?.textContent || "";
  return t.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 60) || "dialog";
}
function modalParam() { return _modals.map(m => m.name).join("~"); }
function modalUrl() {
  const m = modalParam();
  return location.pathname + (m ? "?m=" + encodeURIComponent(m) : "");
}
function modalOpened(ov, name = modalName(ov), close = null) {
  _modals.push({ ov, name, close });
  history.pushState({ sbModal: _modals.length }, "", modalUrl());
}
function modalClosed(ov) {
  const i = _modals.findIndex(m => m.ov === ov);
  if (i < 0) return;
  const top = i === _modals.length - 1;
  _modals.splice(i, 1);
  if (ov._closedByBack) { ov._closedByBack = false; return; }
  if (top && history.state?.sbModal === i + 1) { _modalBacking++; history.back(); }
  else history.replaceState(history.state, "", modalUrl());
}
function modalsFollowUrl() {
  if (_modalBacking) { _modalBacking--; return true; }
  const want = (new URLSearchParams(location.search).get("m") || "").split("~").filter(Boolean).length;
  if (_modals.length <= want) return false;
  while (_modals.length > want) {
    const m = _modals[_modals.length - 1];
    if (m.ov._mayClose && !m.ov._mayClose()) {
      // It stays open and asks, so it keeps its address.
      history.pushState({ sbModal: _modals.length }, "", modalUrl());
      return true;
    }
    m.ov._closedByBack = true;
    if (m.close) { m.close(); modalClosed(m.ov); continue; }
    // The modal's own Escape, so whatever it does on close still happens
    // (the palette modal sends its controls home).
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    if (m.ov.isConnected) m.ov.dispatchEvent(new MouseEvent("mousedown", { bubbles: true }));
    if (m.ov.isConnected) m.ov.remove();
    if (_modals.includes(m)) modalClosed(m.ov);
  }
  return true;
}
new MutationObserver(muts => muts.forEach(mu => {
  mu.addedNodes.forEach(n => { if (n.classList?.contains("modal-scrim")) modalOpened(n); });
  mu.removedNodes.forEach(n => { if (n.classList?.contains("modal-scrim")) modalClosed(n); });
})).observe(document.body, { childList: true });
// A pasted link: reopen what can be reopened, and drop what cannot, so
// the address never claims a modal that is not on screen.
function modalFromUrl() {
  const first = (new URLSearchParams(location.search).get("m") || "").split("~")[0];
  if (!first || _modals.length) return;
  history.replaceState(null, "", location.pathname);
  MODAL_OPENERS[first]?.();
}

async function showView(name, { push = true } = {}) {
  // Own keys only — #toString would otherwise "exist" via the prototype,
  // dispatch garbage, and persist a view name that renders nothing.
  if (!Object.hasOwn(views, name)) name = "status";
  // BAND_CONDENSE B2: tools are not stages — the band condenses while a
  // tool view is open. Keyed here in the one router chokepoint, so boot
  // restores (persistent UI state) and both nav bars stay in sync free.
  document.body.classList.toggle("tool-mode",
    ["status", "references", "projects", "settings"].includes(name));
  // The active view is addressable from CSS so a surface can own its
  // measure (§1.11: the workbench is authored at 1920 with fixed rails;
  // every other view keeps the standing 1560px measure).
  document.body.dataset.view = name;
  // The redrawn screens wear sb.css; the others keep styles.css alone.
  $("#main").classList.toggle("sb", ["specs", "boards", "wizard", "assembly"].includes(name));
  activeView = name;
  uiSet("view", name);
  $("#scene-bar").hidden = !["specs", "boards"].includes(name);
  syncUrl(push);
  _roleCtx = null;  // suggestion sources refresh per navigation
  $$("#tools-nav button").forEach(b => b.classList.toggle("active", b.dataset.view === name));
  // Fire and forget — the band must never block the view. On a narrow
  // screen it then slides to the stage you are on.
  Promise.resolve(updateBand()).then(() => {
    const nav = $("#nav"), on = $(`#nav [data-view="${activeView}"]`);
    if (on) nav.scrollLeft = on.offsetLeft - nav.offsetLeft - 65;
  });
  _routedPath = location.pathname;
  try { await views[name](); }
  catch (err) { toast(err.message, true); }
  _routedPath = location.pathname;
  modalFromUrl();
  // Navigation is the other half of the tutorial engine's event surface
  // (tutorial.js): a step can wait for the user to reach a view, and a
  // trigger can fire on arrival. Emitted after the render, so anything
  // the step anchors to already exists.
  document.dispatchEvent(new CustomEvent("sb:view", { detail: { view: name } }));
}

/* The band is the pipeline's state, refreshed on every navigation:
   subline per stage from stage_summary, top border --ok complete /
   --accent current / --bad blocked / --line not reached, HERE on the
   viewed stage, engine dots from credentials. */
/* A long-lived tab is a time capsule: the SPA re-renders from in-memory
   JS while the studio updates beneath it (user-hit three times 2026-08-05,
   and again on 2026-08-15 — "it says live but there are no changes
   live"). A mismatch is STATED, never auto-reloaded: reloading is the
   user's act, mid-work. */
function showUpdateBarIfStale(h) {
  const boot = window.SB_BOOT_VERSION;
  const stale = boot && h && h.version && h.version !== boot;
  let bar = document.getElementById("update-bar");
  if (!stale) { bar?.remove(); return; }
  if (bar) return;
  bar = document.createElement("div");
  bar.id = "update-bar";
  bar.className = "update-bar mono";
  bar.innerHTML = `THIS TAB IS ON ${esc(boot)} — THE STUDIO NOW SERVES ${esc(h.version)}. `
    + `<button class="text-act mono" onclick="location.reload()">RELOAD TO GET IT</button>`;
  // D8 ruling: below the band — the product's map is not pushed down
  // for a condition that is not about the production.
  const nav = document.querySelector("nav#nav");
  if (nav) {
    nav.insertAdjacentElement("afterend", bar);
    bar.style.top = `${nav.offsetHeight}px`;
  } else {
    document.body.prepend(bar);
  }
}

/* The check used to ride on navigation alone, so a tab parked on one
   panel never noticed a release — which is precisely the tab someone has
   open while a fix is being shipped for them. It now also runs on a timer
   and whenever the tab is brought back to the front, which is when a
   long-lived tab is most likely to be out of date. */
function watchForUpdates() {
  const check = () => api("/api/healthz").then(showUpdateBarIfStale).catch(() => {});
  setInterval(check, 60000);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) check();
  });
  check();
}


async function updateBand() {
  let state, settings;
  try {
    [state, settings] = await Promise.all([api("/api/state"), api("/api/settings")]);
  } catch { return; }

  $("#brand-project").textContent = (state.project || "").toUpperCase();

  adoptNameStopwords(settings);
  _debugTools = !!settings.debug_tools;
  updateTextEditChip();

  // A long-lived tab is a time capsule: the SPA re-renders from in-memory
  // JS while the studio updates beneath it (user-hit three times,
  // 2026-08-05). Every navigation compares the server's version to the
  // one this tab booted with; a mismatch is STATED, never auto-reloaded —
  // reloading is the user's act, mid-work.
  api("/api/healthz").then(showUpdateBarIfStale).catch(() => {});

  // C8 — one square per ROLE, not per provider: can this app do its two
  // jobs right now? Worst state among everything each role needs.
  const roles = settings.roles || {};
  const ROLE_TITLES = {
    ok: "OK", warn: "DEGRADED — STILL RUNS",
    bad: "BLOCKED", none: "NOT CONFIGURED",
  };
  $("#engine-dots").innerHTML = [
    ["narrative", "NARRATIVE", "Narrative & content evaluation"],
    ["image", "IMAGE", "Image generation"],
  ].map(([k, lab, full]) => {
    const st = roles[k] || "none";
    return `<span class="edot ${st}" title="${esc(full)} — ${ROLE_TITLES[st]}. Configure in Settings → AI & engines."><i></i>${lab}</span>`;
  }).join("");

  // R7 (CANONIZATION_PASS): notification = ONE filled square dot in the
  // severity color — --bad for errors, --hold for holds. Two conditions
  // never stack; the worse one wins.
  api("/api/activity?limit=10").then(rows => {
    const btn = $('#tools-nav button[data-view="status"]');
    if (!btn) return;
    const err = rows.some(r => r.kind === "error");
    const hold = (state.blocking || []).some(b => b.kind === "HOLD");
    btn.classList.toggle("has-err", err);
    btn.classList.toggle("has-hold", !err && hold);
  }).catch(() => {});

  const ss = state.stage_summary || {};
  const pd = ss.production_design || {}, bd = ss.breakdowns || {},
        pn = ss.panels || {}, bo = ss.boards || {};
  const subs = {
    screenplay: ss.screenplay ? ss.screenplay.file : "not uploaded",
    wizard: { noscript: "nothing yet", first: "not started", building: "in progress" }[pd.phase]
      || (pd.left ? `${pd.left} left to do` : "ready"),
    specs: (bd.locked || bd.drafts)
      ? `${bd.locked} locked · ${bd.drafts} draft${bd.drafts === 1 ? "" : "s"}${bd.blocked ? ` · ${bd.blocked} blocked` : ""}`
      : "no sheets yet",
    boards: pn.candidates ? `${pn.approved} approved of ${pn.candidates}` : "no takes yet",
    assembly: bo.total ? `${bo.ready} of ${bo.total} ready` : "none yet",
  };
  // The view named "boards" is STAGE 04, Panels. The view named "assembly"
  // is stage 05, Boards. That collision produced a real deadlock, found in
  // the first user test (2026-08-23: "Approved a panel, 5 did not unlock"):
  // stage 04 read `bo.assembled` — the count of assembled BOARDS, which is
  // stage 05's OUTPUT — so 04 was never complete, the frontier never
  // advanced past it, and 05 rendered LOCKED however many panels were
  // approved. The only way out was to click the locked cell, whose
  // popover finds nothing outstanding and quietly lets you through.
  //
  // Stage 04 is complete when a PANEL is approved. `pn`, not `bo`.
  const complete = {
    screenplay: !!ss.screenplay,
    wizard: !!pd.bible_saved,
    specs: (bd.locked || 0) > 0,
    boards: (pn.approved || 0) > 0,
    assembly: (bo.exported || 0) > 0,
  };
  const BLOCK_STAGE = { dashboard: "screenplay", references: "wizard", wizard: "wizard",
                        specs: "specs", boards: "boards" };
  const blocked = new Set((state.blocking || [])
    .filter(b => b.kind !== "CARE")  // advisories never mark a stage blocked
    // A row may NAME the stage it blocks (server `stage`). Needed since
    // the KEY row: its action is "settings", which no stage maps to, and
    // the `|| "specs"` fallback would have painted stage 03 red for a
    // missing credential.
    .flatMap(b => b.stages?.length ? b.stages
      : [b.stage
        || (b.kind === "CITE" ? "screenplay" : BLOCK_STAGE[b.action] || "specs")]));
  // TRIAGE §2 Q3: the same two words in both cells, because it is the same
  // missing thing — that repetition is the point.
  const noEngine = new Set((state.blocking || [])
    .filter(b => b.kind === "KEY").flatMap(b => b.stages || []));
  const frontier = STAGE_ORDER.find(s => !complete[s]) || "assembly";

  _bandState = state;
  /* Uploading a draft spends nothing; the read spends.
     THIS UNLOCKED THE TAB AND NOTHING ELSE (2026-09-01): the Status lead, the screenplay
     form's file input and POST /api/screenplay's 423 still refuse the
     upload without a model. Listed in app/PRODUCT_RULES.md → "The dev
     key-guard". */
  for (const stage of STAGE_ORDER) {
    const btn = $(`#nav button[data-view="${stage}"]`);
    if (!btn) continue;
    $(".stage-sub", btn).textContent = subs[stage] || "";
    const isHere = activeView === stage;
    const isCurrent = isHere || (!STAGE_ORDER.includes(activeView) && stage === frontier && !isHere);
    btn.classList.toggle("here", isHere);
    btn.classList.toggle("s-cur", isCurrent);
    btn.classList.toggle("s-bad", !isCurrent && blocked.has(stage));
    btn.classList.toggle("s-ok", !isCurrent && !blocked.has(stage) && complete[stage]);
    // TRIAGE §2 Q3 (2026-08-18): a red cell with no reason is exactly the
    // defect gate-readable-as-state exists to prevent. Two words in the
    // chip slot that already exists — no new colour.
    let why = $(".no-engine-chip", btn);
    if (noEngine.has(stage)) {
      if (!why) {
        why = document.createElement("span");
        why.className = "no-engine-chip mono";
        /* "ENGINE" is our word, not the user's (2026-09-01). What is
           missing is an AI MODEL, which is what Settings calls it, what
           the store sells, and what the person reading the band actually
           has to go and get.

           This chip is TRUE while the dev key-guard is on, even with a
           key saved — no model can run in that process. It reading NO AI
           MODEL beside a Settings row reading KEY SAVED is not a
           contradiction; it is two halves of one fact, and the remedy is
           `.\dev.bat --keys`. Four sessions were spent on that
           confusion; CLAUDE.md → "The dev key-guard" holds the map. */
        why.textContent = "NO AI MODEL";
        $(".stage-top", btn)?.append(why);
      }
      why.title = noModelSentence();
    } else why?.remove();
  }
}

/* -------------------------------------------------------------- dashboard */

const BLOCK_VERBS = { HOLD: "Review", GAP: "Add", KEY: "Connect",
                      CITE: "Review", CARE: "Backup" };

// Gate stated before it is hit (user ruling 2026-08-01): a breakdown draws
// its rendering language, environments and subjects from the bible, so
// Create Breakdown never appears before Production Design is complete —
// a de-emphasized tag states the unmet condition instead.
const PD_LOCK_TAG = `<span class="pd-lock mono" title="Breakdowns draw their rendering language, environments and subjects from the Art Direction Bible — complete Production Design first.">COMPLETE PRODUCTION DESIGN</span>`;

// Machine IDs inside prose render in Courier (design system: data vs voice).
const monoIds = safeText => safeText.replace(
  /\b((?:CAND|REF|BOARD|OBJ)-\d+|[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+|P\d{2})\b/g,
  '<span class="mono-id">$1</span>');

async function renderStatus() {
  useTemplate("tpl-status");
  const [state, recent] = await Promise.all([
    api("/api/state"),
    api("/api/activity?limit=8").catch(() => []),
  ]);

  const specCounts = { APPROVED: 0, DRAFT: 0, REVIEWED: 0, REJECTED: 0 };
  state.specs.forEach(s => { specCounts[s.status] = (specCounts[s.status] || 0) + 1; });

  $("#dash-cards").innerHTML = [
    ["Approved references", state.references.approved],
    ["Provisional references", state.references.provisional],
    ["Approved specs", specCounts.APPROVED],
    ["Draft specs", specCounts.DRAFT + (specCounts.REVIEWED || 0)],
  ].map(([lbl, num]) => `<div class="card"><div class="num">${num}</div><div class="lbl">${lbl}</div></div>`).join("");

  // The lead is a presentation of the first BLOCKER — advisories are never
  // promoted (review 2026-08-01 §9). With nothing blocking, it carries the
  // next stage verb instead.
  const blockers = state.blocking.filter(b => b.kind !== "CARE");
  const advisories = state.blocking.filter(b => b.kind === "CARE");
  const first = blockers[0];
  // U2 (HARNESS_AUDIT): the lead is a promotion, not a copy. The
  // promoted blocker leaves the list below and the count excludes it —
  // one fact, one place, one act. (The upload lead promotes the
  // screenplay blocker the same way.)
  // Rows for a stage not yet reached (`ahead`) are future work, not
  // errors — listed once their stage arrives (user 2026-10-04).
  const rest = (first ? blockers.slice(1) : blockers).filter(b => !b.ahead);
  const next = state.next || { text: "Upload the screenplay", action: "screenplay" };
  const action = next.action === "dashboard" ? "screenplay" : next.action;
  const lead = $("#dash-next");
  /* The verb IS the form — but only where the form can be used. Since the
     user's 2026-08-18 ruling the upload is locked until a model is
     connected, so a lead reading "Upload the screenplay" above a disabled
     control would be naming an act the studio refuses. With no engine the
     lead falls through to the promoted blocker, which is the credential.

     ONE OF THREE PLACES that refuse the upload without a credential; the
     others are the screenplay form (`noEngine`, look for the up-gate) and
     `POST /api/screenplay`, which answers 423. Change one and the app
     disagrees with itself. The 2026-09-01 amendment unlocked stage 01's
     TAB and stopped there, so the stage is reachable and these three
     still refuse — see CLAUDE.md → "The dev key-guard", Known open. */
  const canUpload = state.capability ? !!state.capability.any_credential : true;
  if (!state.screenplay && canUpload) {
    // The verb IS the form (user ruling 2026-08-01): never a button whose
    // only job is to reach another button. The upload happens right here;
    // the side column and the blocking list stay untouched.
    lead.innerHTML = `
      <div class="next-label">DO THIS NEXT</div>
      <div class="next-text">Upload the screenplay</div>
      <form id="status-screenplay-form" class="row" style="margin-top:10px">
        <input type="file" accept=".pdf,.fdx,.txt,.fountain,.html,.htm" required>
        <button type="submit" class="primary hidden" data-reveal>Process World Visualization</button>
      </form>
      <p class="mini">PDF · FDX · FOUNTAIN · TXT · HTML</p>
      <p class="mini world-consent">${WORLD_CONSENT}</p>`;
    bindScreenplayUpload($("#status-screenplay-form"), state.capability);
  } else {
    lead.innerHTML = `
      <div class="next-label">DO THIS NEXT</div>
      <div class="next-row">
        <div style="flex:1;min-width:0">
          <div class="next-text">${monoIds(esc(next.text))}</div>
        </div>
        <button class="primary" data-f="go">${esc(first ? BLOCK_VERBS[first.kind] || "Open" : "Open")}</button>
      </div>`;
    $("[data-f=go]", lead).onclick = () => showView(action);
  }

  // Everything that stops the next render, as structured rows (kind badge,
  // text, resolving jump). The panel hides entirely when nothing blocks.
  const blocking = $("#dash-missing");
  if (rest.length || advisories.length) {
    blocking.classList.remove("hidden");
    const row = b => {
      const i = state.blocking.indexOf(b);
      return `
        <div class="block-row">
          <span class="block-kind ${esc(b.kind)}">${esc(b.kind)}</span>
          <span class="block-text" title="${esc(b.detail || "")}">${monoIds(esc(b.text))}${
            b.sub ? `<span class="block-sub mono">${esc(b.sub)}</span>` : ""}</span>
          <button class="block-act" data-block="${i}">${esc(BLOCK_VERBS[b.kind] || "Open")}</button>
        </div>`;
    };
    // TRIAGE §2 Q1 (2026-08-18): one row survives a production switch, and
    // a reader who fixes it once must never see it filed as this
    // production's fault. One scope needs no label, so a normal install's
    // list is unchanged — the production head is drawn only when an
    // install row is present.
    const scoped = rows => {
      const inst = rows.filter(b => b.scope === "install");
      const prod = rows.filter(b => b.scope !== "install");
      if (!inst.length) return prod.map(row).join("");
      return `<div class="block-scope mono">THIS STUDIO — TRUE IN EVERY PRODUCTION</div>`
        + inst.map(row).join("")
        + (prod.length
          ? `<div class="block-scope mono">${esc((state.project || "THIS PRODUCTION").toUpperCase())}</div>`
            + prod.map(row).join("")
          : "");
    };
    blocking.innerHTML =
      (rest.length
        ? `<h2>Blocking — ${rest.length} more</h2>`
          + scoped(rest)
        : `<h2>Advisory</h2>`)
      + (advisories.length && rest.length
        ? `<div class="advisory-label">ADVISORY</div>` : "")
      + advisories.map(row).join("");
    $$("[data-block]", blocking).forEach(btn => {
      btn.onclick = () => {
        const a = state.blocking[+btn.dataset.block].action;
        showView(a === "dashboard" ? "screenplay" : a || "status");
      };
    });
  } else {
    blocking.classList.add("hidden");
  }

  // Timestamps in the viewer's own timezone (user ruling 2026-08-01) —
  // the log records UTC; the reader lives somewhere.
  const localTime = ts => {
    const d = new Date(ts);
    return isNaN(d) ? (ts || "").slice(11, 16)
      : d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false });
  };
  $("#dash-recent").innerHTML = recent.length
    ? recent.map(e => `
        <div class="recent-row${e.kind === "error" ? " error" : ""}">
          <span class="recent-ts" title="${esc(e.ts || "")}">${esc(localTime(e.ts))}</span>
          <span class="recent-text">${monoIds(esc(e.text))}</span>
        </div>`).join("")
    : `<p class="mini mono">NO ACTIVITY YET</p>`;

  $("#dash-prohibited").innerHTML =
    state.prohibited_inventions.map(p => `<li>${esc(p)}</li>`).join("") ||
    `<li class="mini mono">NONE RECORDED</li>`;
}

function openSheet(specId) {
  uiSet("openSpec", specId);
  showView("specs");
}

/* References beside the screenplay (2026-10-17): any documents, several
   at once. Each row says how much of it is new to a read; a file that only
   repeats the screenplay says so. The screenplay wins. */
async function paintStoryRefs() {
  const host = $("#story-refs-list");
  if (!host) return;
  const s = await api("/api/story-refs").catch(() => ({ items: [] }));
  host.innerHTML = (s.items || []).length ? s.items.map(r => `
    <div class="story-ref">
      <span class="story-ref-name">${esc(r.name)}</span>
      <span class="story-ref-n mono">${r.new_chars ? `${Math.round(r.new_chars / 1000) || 1}K NEW` : "ALREADY IN THE SCREENPLAY"}</span>
      <button type="button" class="text-act" data-ref-rm="${esc(r.id)}">Remove</button>
    </div>`).join("") : `<p class="cd-nodesc">NONE</p>`;
  $$("[data-ref-rm]", host).forEach(b => b.onclick = async () => {
    try { await api(`/api/story-refs/${encodeURIComponent(b.dataset.refRm)}`, { method: "DELETE" }); }
    catch (err) { toast(err.message, true); }
    paintStoryRefs();
  });
  const input = $("#story-refs-file");
  const btn = $("#story-refs-btn");
  if (btn) btn.onclick = () => input?.click();
  if (input && !input.dataset.bound) {
    input.dataset.bound = "1";
    input.onchange = async () => {
      if (!input.files.length) return;
      const fd = new FormData();
      [...input.files].forEach(f => fd.append("files", f));
      input.value = "";
      try {
        const out = await api("/api/story-refs", { method: "POST", body: fd });
        (out.refused || []).forEach(m => toast(m, true));
        if ((out.added || []).length) toast(`${out.added.length} added`);
      } catch (err) { toast(err.message, true); }
      paintStoryRefs();
    };
  }
}

async function renderScreenplay() {
  /* Ask first, paint once.

     The template carries a side rail with a Current screenplay panel and
     a Replace panel, and with no screenplay the Replace panel is removed
     — nothing exists to replace. That removal used to happen AFTER these
     three fetches, so arriving at the stage painted a full rail and then
     took half of it away again (user, 2026-08-31: "this section on the
     right flashes on then goes away. janky").

     A stage cannot state a fact it is about to retract. The previous view
     stays up for the ~80ms this takes, which is what every other tab
     already does, and the screenplay stage arrives in its settled form.
     A failed fetch now leaves the old view and an error rather than a
     half-painted new one. */
  const [state, analysis, citations] = await Promise.all([
    api("/api/state"),
    api("/api/wizard/analysis").catch(() => ({})),
    api("/api/screenplay/citation-report").catch(() => ({ missing: [] })),
  ]);
  useTemplate("tpl-screenplay");
  paintStoryRefs();

  const sp = state.screenplay;

  if (!sp) {
    // No screenplay is not a blank page (bug 2026-08-01: arriving here
    // from Status's Add button found a headline over nothing and an
    // upload buried in a side panel called "Replace"). The main column
    // becomes the upload, and Replace hides — nothing exists to replace.
    const mainPanel = $("#dash-locations").closest(".panel");
    mainPanel.innerHTML = `
      <div class="stage-kicker">STAGE 01 OF 5</div>
      <h3 class="stage-headline">Upload the screenplay</h3>
      <form id="screenplay-form-main" class="row">
        <input type="file" accept=".pdf,.fdx,.txt,.fountain,.html,.htm" required>
        <button type="submit" class="primary hidden" data-reveal>Process World Visualization</button>
      </form>
      <p class="mini">PDF · FDX · FOUNTAIN · TXT · HTML</p>
      <p class="mini world-consent">${WORLD_CONSENT}</p>`;
    bindScreenplayUpload($("#screenplay-form-main"), state.capability);
    $("#screenplay-form").closest(".panel").classList.add("hidden");
  }

  if (sp) {
    const up = (sp.uploaded_at || "").slice(0, 16).replace("T", " ");
    $("#dash-screenplay").innerHTML = `
      <p style="margin-top:0"><span class="badge APPROVED">CURRENT</span></p>
      <p class="scr-file">${esc(sp.file)}</p>
      <div class="fact"><span>SIZE</span><b>${(sp.size / 1048576).toFixed(2)} MB</b></div>
      <div class="fact"><span>SHA256</span><b>${esc((sp.sha256 || "").slice(0, 8))}</b></div>
      <div class="fact"><span>UPLOADED</span><b>${esc(up)}</b></div>
      <div class="fact" data-f="read"><span>READ</span><b>—</b></div>
      <div class="row" style="margin-top:10px">
        <button class="ghost" data-f="read-script" title="Open the original uploaded file in a new tab — yours to read, never sent to a model">Open screenplay</button>
      </div>`;
    $("[data-f=read-script]").onclick = () =>
      window.open("/api/screenplay/file", "_blank");
  } else {
    $("#dash-screenplay").innerHTML = `<p class="mini mono">NO SCREENPLAY YET</p>`;
  }

  // Downstream counts: everything hanging off this file. The list
  // carries each breakdown's row count, so none has to be opened here.
  const specMetas = state.specs || [];
  const citedRows = specMetas.reduce((n, s) => n + (s.evidence_count || 0), 0);
  const langs = (analysis.design_worlds || []).length;
  $("#scr-downstream").innerHTML = sp ? `
    <div class="fact-head">DOWNSTREAM OF THIS FILE</div>
    <div class="dsrow"><span>Design languages</span><b>${langs}</b></div>
    <div class="dsrow"><span>Breakdowns</span><b>${specMetas.length}</b></div>
    <div class="dsrow"><span>Cited evidence rows</span><b>${citedRows}</b></div>
    <div class="dsrow"><span>Approved panels</span><b>${(state.stage_summary?.panels || {}).approved ?? 0}</b></div>` : "";

  /* NO ROUTE BUTTON HERE (user-directed 2026-09-14).

     There was one: "Review the read on Prod. Design", added 2026-08-31
     to replace a button that removed itself after seven seconds. The
     timer was the real fault and it is still fixed. The button was the
     wrong repair — the numbered pipeline band at the top of every view
     IS the navigation, and 02 PROD. DESIGN is one click away from here
     at all times. A second route to the same place, under a block of
     counts, is a control competing with the band that already does it. */

  if (sp) renderLocations(state, langs, readIsOfOtherDraft(analysis, sp));

  // Citation report — report-only by canon rule: broken citations are
  // presented for the director's review, never auto-resolved.
  const missing = citations.missing || [];
  const cit = $("#scr-citations");
  if (missing.length) {
    cit.classList.remove("hidden");
    cit.innerHTML = `
      <h2>Broken citations — ${missing.length}</h2>
      ${missing.map(m => `
        <div class="block-row">
          <span class="block-kind CITE">CITE</span>
          <span class="block-text"><span class="mono-id">${esc(m.spec_id)}</span> ${esc(m.panel_id)}/${esc(m.object_id)} — ${esc(m.object)} · <span class="mini">"${esc(m.quote.slice(0, 90))}${m.quote.length > 90 ? "…" : ""}"</span></span>
          <button class="block-act" data-spec="${esc(m.spec_id)}">Review</button>
        </div>`).join("")}`;
    $$("[data-spec]", cit).forEach(btn => { btn.onclick = () => openSheet(btn.dataset.spec); });
  }

  bindScreenplayUpload($("#screenplay-form"), state.capability);

  // A read in flight survives leaving the view and coming back — it is
  // the longest thing the app does, and losing sight of it is the whole
  // complaint this surface answers.
  if (theRead.on) theRead.mount();
  syncScreenplayStage();
}

/* Stage 01 shows NOTHING but the read while the read is running (user,
   2026-08-31: "do not show this panel until the script is read", and the
   same of the side panels).

   Every number on this stage is about to change — 17 locations, 0
   languages, 0 breakdowns — and a page of counts that are true for the
   next forty seconds is a page that has to be re-read afterwards to know
   which of it still holds. One thing is happening; the stage shows that
   thing. */
function syncScreenplayStage() {
  // `arming` covers the gap between "a read is about to start" and
  // `theRead.begin()` — two round trips during which `on` is false and
  // the stage would otherwise paint itself visible and then hide.
  const reading = theRead.arming
               || (theRead.on && theRead.phase !== "found"
                              && theRead.phase !== "failed");
  // On <body>, so it is already true when the stage renders. Hiding
  // after the fact is what made the side rail flash.
  if (reading) document.body.dataset.reading = "1";
  else delete document.body.dataset.reading;
}

/* And back, once. A 220ms fade — the plan's duration for a layer opening
   — and ONLY on the transition out of a read. §2.5 forbids entrance
   animations on load, which is a different thing: arriving at a stage
   that is already read shows it immediately, with no fade at all. */
function revealScreenplayStage() {
  delete document.body.dataset.reading;
  if (activeView !== "screenplay") return;
  for (const el of $$(".dash-main > .panel, .dash-side")) {
    if (el.id === "read-live") continue;
    el.classList.add("stage-in");
    el.addEventListener("animationend", () => el.classList.remove("stage-in"),
                        { once: true });
  }
}

// One upload path for every screenplay form (Status lead, the stage's
// empty state, and Replace). Success lands on the Screenplay stage to
// show what the read found.
/* The button says "Upload & start the read" and, until 2026-08-20, only
   uploaded (user-caught). The read IS the Scene Scan — the pass that
   finds design languages, environments, locations and cast — so the verb
   now performs it.

   Two guards, both deliberate:

   - **Only a FIRST read.** A production that already has an analysis is
     not re-scanned, because a re-run overwrites curated design languages,
     environments and subjects — the same reason `Name the acts` is not a
     re-scan. Replacing a draft therefore uploads and stops, which is what
     `Upload a new draft` says it does.
   - **Only with an engine.** The read is a model call; with none it is
     not attempted, and the upload is gated on a credential anyway. */
/* A run ladder — phases across the top, results filling in beneath.

   Built 2026-08-28 so two acts that had nothing (the script inventory)
   or one spinner (the design plan) get the treatment the Bible draft
   already had: you can see what is being done and what came back.

   The rule it inherits from `theBible`, and the reason that one is worth
   copying: it NEVER invents progress. Where a phase is one model call,
   its comment says so — "one call. No per-section progress exists, so
   none is shown" — and the ladder shows a clock rather than a bar
   creeping toward a number nobody measured. A fake progress bar is a
   record describing an intention, which is the fault this project has
   spent a week removing from three other surfaces.

   So: a row fills when its REAL value lands, and a phase nobody can see
   inside says so in words. */
const runLadder = {
  create(host, { title, phases, rows }) {
    if (!host) return null;
    const t0 = Date.now();
    host.innerHTML = `<div class="rd rl">
      <div class="rd-head">
        <h3 class="stage-headline">${esc(title)}</h3>
        <span class="rd-meta mono"><span data-f="clock">00:00</span></span>
      </div>
      <div class="rd-phase rl-phase mono">${phases.map((p, i) =>
        `<span data-p="${esc(p.key)}"><b>${String(i + 1).padStart(2, "0")}</b> ${esc(p.label)}
           <i class="rl-bar"></i></span>`).join("")}</div>
      <p class="rd-note mono" data-f="note"></p>
      <div class="rl-rows">${rows.map(r =>
        `<div class="rl-row" data-r="${esc(r.key)}">
           <span class="rl-lab">${esc(r.label)}</span>
           <span class="rl-val mono">—</span>
         </div>`).join("")}</div>
    </div>`;
    const el = host.firstElementChild;
    const order = phases.map(p => p.key);
    const clock = setInterval(() => {
      const s = Math.round((Date.now() - t0) / 1000);
      const c = $("[data-f=clock]", el);
      if (c) c.textContent = String(Math.floor(s / 60)).padStart(2, "0")
        + ":" + String(s % 60).padStart(2, "0");
    }, 1000);
    return {
      phase(key, note = "") {
        const at = order.indexOf(key);
        $$(".rd-phase span", el).forEach((s, i) => {
          s.classList.toggle("done", i < at);
          s.classList.toggle("now", i === at);
        });
        const n = $("[data-f=note]", el);
        n.textContent = note;
        n.classList.toggle("hidden", !note);
      },
      /* A row's value is whatever actually came back. `null` leaves it at
         the em dash — a phase that produced nothing says nothing rather
         than claiming a zero it did not measure. */
      set(key, value) {
        const r = $(`.rl-row[data-r="${key}"] .rl-val`, el);
        if (r && value !== null && value !== undefined) {
          r.textContent = String(value);
          r.closest(".rl-row").classList.add("in");
        }
      },
      done(note = "") {
        clearInterval(clock);
        $$(".rd-phase span", el).forEach(s => {
          s.classList.add("done"); s.classList.remove("now");
        });
        const n = $("[data-f=note]", el);
        n.textContent = note;
        n.classList.toggle("hidden", !note);
      },
      fail(msg) {
        clearInterval(clock);
        $$(".rd-phase span", el).forEach(s => s.classList.remove("now"));
        const n = $("[data-f=note]", el);
        n.textContent = msg;
        n.classList.remove("hidden");
        el.classList.add("rl-failed");
      },
      dismiss() { clearInterval(clock); host.innerHTML = ""; },
    };
  },
};


/* ================================================== the read, as it happens
   The model's read is ONE call. It cannot report per-scene progress, and a
   bar that implied otherwise would be the exact species of confident
   fiction this product exists to prevent.

   So the live feedback is the LOCAL parse — real sluglines, real cue
   lines, real counts, from GET /api/screenplay/digest — walked scene by
   scene while the model works. Every word on this surface is measured
   from the file. The model's own phase says plainly that it has nothing
   to report, because it has nothing to report.

   Amber discipline: exactly one amber in this panel, ever — the bar of
   the scene being read right now. Done bars are --ok, like every other
   meter in the app. */
const theRead = {
  // `arming` is true between "a read is about to start" and begin() — see
  // syncScreenplayStage. Cleared by begin(), fail() and finish() so it can
  // never outlive the read it announced.
  arming: false,
  on: false, phase: "", engine: "", t0: 0, scenes: [], obs: [], at: -1,
  said: [], found: null, error: "", walk: null, clock: null, dwell: 900,

  async begin(engine, preview = false) {
    this.arming = false;          // the read it announced has begun
    this.on = true; this.phase = "parse"; this.engine = engine || "the model";
    this.preview = !!preview;
    this.t0 = Date.now(); this.at = -1; this.said = []; this.found = null;
    this.error = "";
    const d = await api("/api/screenplay/digest").catch(() => null);
    this.scenes = (d && d.scenes) || [];
    this.obs = (d && d.observations) || [];
    /* Ten seconds, not sixty (user-directed 2026-08-31).
       The walk is a replay: the parse is local, deterministic and already
       finished before the first row appears, so its pace was always a
       choice. A minute made the surface the slow part of a read whose
       real cost is the model call running behind it. */
    this.dwell = Math.max(160, Math.min(700, 10000 / Math.max(1, this.scenes.length)));
    if (activeView === "screenplay") { this.mount(); syncScreenplayStage(); }
    this.clock = setInterval(() => this.tickClock(), 1000);
    this.step();
  },

  step() {
    if (!this.on || this.phase !== "parse") return;
    this.at += 1;
    if (this.at >= this.scenes.length) {
      // The parse is done. In a real read the model is still working; in a
      // preview there is no model, and saying "MODEL" would be the one
      // thing this surface exists not to do.
      this.phase = this.preview ? "previewed" : "model";
      if (this.preview) { this.said = this.obs.slice(); this.stopTimers(); }
      this.paint();
      return;
    }
    // Reveal an observation as the scenes that prove it go by.
    const due = Math.round((this.at + 1) / Math.max(1, this.scenes.length) * this.obs.length);
    while (this.said.length < Math.min(due, this.obs.length))
      this.said.push(this.obs[this.said.length]);
    this.paint();
    /* And no two rows the same length (user-directed 2026-08-31: "vary
       the timing of each row"). Every scene sitting for an identical
       interval is the tell that made this read as manufactured — a real
       pass over a script does not tick. ±45%, so the rhythm is uneven
       without any row being too quick to read. */
    const jitter = this.dwell * (0.55 + Math.random() * 0.9);
    this.walk = setTimeout(() => this.step(), Math.round(jitter));
  },

  tickClock() { const el = $("#rd-clock"); if (el) el.textContent = this.elapsed(); },

  elapsed() {
    const s = Math.max(0, Math.round((Date.now() - this.t0) / 1000));
    return String(Math.floor(s / 60)).padStart(2, "0") + ":"
      + String(s % 60).padStart(2, "0");
  },

  finish(analysis) {
    this.arming = false;
    this.stopTimers();
    this.phase = "found"; this.found = analysis || {};
    const langs = (this.found.design_worlds || []).length;
    const subj = (this.found.subjects || []).length;
    toast(`Read: ${langs} design language(s), ${subj} subject(s)`);

    /* Straight to the end state (user-directed 2026-08-31: "it still has
       a 7 second display before final state transition. That needs to go
       away").

       The panel used to hold for seven seconds after the answer landed,
       first showing a summary and a route, then — once both moved
       somewhere permanent — showing nothing at all. A pause with nothing
       in it is just a pause. The work is done; the stage that holds the
       result is what should be on screen.

       Order matters twice here. `on` goes false BEFORE the repaint, or
       renderScreenplay remounts the very panel this is removing. And the
       stage is repainted BEFORE it is revealed, because underneath a
       read the stage still holds the pre-read view — on a first upload,
       the upload form — and unhiding that for a frame would show the
       user the thing they just finished doing. */
    this.on = false;
    document.body.dataset.readBusy = "0";
    if (activeView === "screenplay") {
      // Guarded: this replaces #main, and a read can finish while the
      // user is on another stage. Unguarded it painted the screenplay
      // template over whatever they had navigated to.
      renderScreenplay().then(revealScreenplayStage).catch(() => {
        $("#read-live")?.remove();
        revealScreenplayStage();
      });
    } else {
      $("#read-live")?.remove();
      revealScreenplayStage();
    }
  },

  fail(msg) {
    this.arming = false;          // never outlive the read it announced
    this.stopTimers(); this.phase = "failed"; this.error = msg || "";
    this.paint();
    // A failed read must not leave the stage empty behind its own error
    // panel — the inventory is still true, and it is the only thing left
    // to act on.
    revealScreenplayStage();
  },

  /* An engine failure is never just "the read failed" — canon says a
     blocker states its condition and links to where it is resolved, and
     these conditions do not share a resolution.

     Learned the hard way (user, 2026-08-21): a key that authenticated
     fine, on an account with no credit, came back 429/insufficient_quota.
     That matched nothing here, so the panel said "THE READ DID NOT
     FINISH" and stopped — while the app was holding a message that said
     exactly what was wrong and where to fix it. */
  diagnose() {
    const e = this.error || "";
    const E = this.engine.toUpperCase();
    if (/\b401\b|invalid[_ ]?api[_ ]?key|incorrect api key|unauthoriz/i.test(e))
      return { kind: "auth", line: E + " REFUSED THE KEY IT WAS GIVEN" };
    if (/insufficient_quota|credit[_ ]balance|no credits remaining|exceeded your current quota|billing/i.test(e))
      return { kind: "quota",
               line: E + " — THE ACCOUNT HAS NO CREDIT LEFT" };
    if (/rate[_ ]?limit|\b429\b|too many requests/i.test(e))
      return { kind: "rate",
               line: E + " IS RATE-LIMITING THIS KEY" };
    return { kind: "other", line: "THE READ DID NOT FINISH" };
  },

  refused() { return this.diagnose().kind === "auth"; },

  stopTimers() {
    clearTimeout(this.walk); clearInterval(this.clock);
    this.walk = this.clock = null;
    // A lock that survives its reason is how an app becomes unusable.
    document.body.dataset.readBusy = "0";
  },

  dismiss() {
    this.stopTimers(); this.on = false;
    document.body.dataset.readBusy = "0";
    const h = $("#read-live"); if (h) h.remove();
    revealScreenplayStage();
  },

  /* ---- markup ---------------------------------------------------- */

  mount() {
    if (!this.on) return;
    /* Stage 01 only (user, 2026-08-21: "Reading the Draft panel was
       copied to the Prod Design tab — remove"). Reading the draft is a
       stage 01 fact, and a panel that follows the user to the next stage
       is not progress there, it is a leftover. The Scene Scan reports
       through its own busy line, where it always did. */
    const main = $(".dash-main");
    if (!main) return;
    let host = $("#read-live");
    if (!host) {
      host = document.createElement("div");
      host.id = "read-live"; host.className = "panel rd";
      main.prepend(host);
    }
    host.innerHTML = this.html();
    this.paint();
  },

  html() {
    const rows = this.scenes.map(sc =>
      '<div class="rd-row" data-n="' + sc.n + '">'
      + '<span class="rd-n">' + String(sc.n).padStart(2, "0") + "</span>"
      + '<span class="rd-slug">' + esc(sc.heading) + "</span>"
      + '<span class="rd-bar"><i></i></span>'
      + "</div>").join("");
    return `
      <div class="rd-head">
        <h3 class="stage-headline">Reading the draft</h3>
        <span class="rd-meta mono"><b>${esc(this.engine.toUpperCase())}</b>
          · <span id="rd-clock">00:00</span></span>
      </div>
      <div class="rd-phase mono">
        <span data-p="parse">PARSE</span><span data-p="model">MODEL</span><span data-p="found">FOUND</span>
      </div>
      <div id="rd-busy"></div>
      <p class="rd-note mono" id="rd-note"></p>
      <div class="rd-body">
        <div class="rd-ladder" id="rd-ladder">${rows
          || '<p class="mini mono">NO SCENE HEADINGS FOUND</p>'}</div>
        <div class="rd-page" id="rd-page"></div>
      </div>
      <div class="rd-ticker" id="rd-ticker"></div>`;
  },

  paint() {
    const host = $("#read-live");
    if (!host) return;

    $$(".rd-phase span", host).forEach(el => {
      const p = el.dataset.p;
      el.classList.toggle("now", p === this.phase
        || (this.phase === "failed" && p === "model"));
      el.classList.toggle("done",
        (p === "parse" && this.phase !== "parse")
        || (p === "model" && this.phase === "found"));
    });

    /* The model half is a single call that can run for minutes, and it
       used to be reported by a static line of text — so a surface whose
       whole job is to look alive went still at exactly the point the user
       had least idea what was happening. This is the app's own `.busy`
       component, not a new one. */
    const busy = $("#rd-busy", host);
    if (busy) {
      /* The way out of the hold, beside the thing it stops. Navigation is
         locked while the model runs (user-directed 2026-08-31), and a
         hold with no exit is a trap — a model call can run for minutes
         and the app is not entitled to the whole of that.

         It rides the busy row rather than the ticker below, which is
         hundreds of scene rows long: an escape under the fold is not an
         escape. `.busy-cancel` is the app's existing vocabulary for
         exactly this, down to the "stops waiting for the result" phrasing.

         And it stops the APP waiting, not the read: the answer saves
         server-side whether anything is watching, and finish() still
         toasts when it lands. */
      busy.innerHTML = this.phase === "model"
        // `wrap` is required, not decorative: .busy-bar is flex-basis 100%
        // and without wrapping it squeezes the label to one word per line.
        ? '<div class="busy wrap"><span class="spinner"></span>'
          + '<span class="busy-label">Scoping production needs</span>'
          + '<button type="button" class="ghost busy-cancel" data-f="rd-dismiss"'
          + ' title="Stops the app waiting, and gives the stages back. The read'
          + ' itself keeps going and its answers still save — you are told when'
          + ' they land.">Stop waiting</button>'
          + '<span class="busy-bar"></span></div>'
        : "";
    }
    // Nothing else in the app offers to start work while a read is
    // spending money on this one.
    document.body.dataset.readBusy = this.phase === "model" ? "1" : "0";

    const note = $("#rd-note", host);
    if (note) {
      if (this.phase === "parse")
        note.textContent = this.scenes.length + " SCENES PARSED";
      else if (this.phase === "model")
        // "ONE CALL" was not true and this surface exists to be exact
        // about spend: `/api/wizard/analyze` makes the read AND a cheaper
        // faction self-check pass whose failure degrades silently. Two.
        // Either way the point stands — neither reports progress from
        // inside, which is why there is a sweep here and not a bar.
        note.textContent = this.engine.toUpperCase() + " IS READING";
      else if (this.phase === "previewed")
        note.textContent = "PREVIEW ONLY · NO MODEL CALLED";
      else if (this.phase === "found") note.textContent = "THE READ IS IN.";
      else {
        // Do NOT shout a provider's error back at the user. Uppercasing a
        // 200-character 401 body — URL, masked key and all — was the first
        // thing this panel did on its first real failure, and it made the
        // one sentence that mattered ("the key was refused") the hardest
        // to find. The verbatim message goes below, in its own voice.
        note.textContent = this.diagnose().line;
      }
      note.classList.toggle("bad", this.phase === "failed");
    }

    $$(".rd-row", host).forEach(row => {
      const n = +row.dataset.n, bar = $("i", row);
      const done = n <= this.at || this.phase === "found" || this.phase === "model";
      const now = n === this.at + 1 && this.phase === "parse";
      row.classList.toggle("done", done && !now);
      row.classList.toggle("now", now);
      if (now) { bar.style.transitionDuration = this.dwell + "ms"; bar.style.width = "100%"; }
      else if (done) { bar.style.transitionDuration = "0ms"; bar.style.width = "100%"; }
      if (now) row.scrollIntoView({ block: "nearest" });
    });

    const page = $("#rd-page", host);
    const sc = this.scenes[Math.max(0, this.at)];
    if (page && sc) {
      // The snapshot is the script's own text, set the way a script is
      // set: cue lines indented, action flush left. Nothing rewritten.
      const lines = (sc.snapshot || []).map(l => {
        const t = l.trim();
        const cue = t && t === t.toUpperCase() && t.length <= 34;
        return '<span class="' + (cue ? "rd-cue" : "rd-action") + '">' + esc(t) + "</span>";
      }).join("");
      const who = (sc.speakers || []).length
        ? '<div class="rd-with">WITH ' + esc(sc.speakers.join(" · ")) + "</div>" : "";
      page.innerHTML = '<div class="rd-slugline">' + esc(sc.heading) + "</div>"
        + who + lines;
    }

    const tick = $("#rd-ticker", host);
    if (tick) {
      tick.innerHTML = this.said.slice(-4).map(o =>
        '<p class="rd-obs mono">' + esc(o) + "</p>").join("");
      // Nothing on finish. The summary and its route both moved to the
      // stage, where they persist; repeating them here for seven seconds
      // was the version that put a primary action on a timer.

      if (this.phase === "previewed") {
        tick.insertAdjacentHTML("beforeend",
          '<p class="rd-done-row"><button class="ghost" data-f="rd-dismiss">Close preview</button></p>');
      }
      if (this.phase === "failed") {
        tick.insertAdjacentHTML("beforeend",
          '<p class="rd-raw">' + esc(this.error || "no reason given") + "</p>"
          + '<p class="rd-done-row">'
          + (this.refused()
              ? '<button class="primary" data-f="rd-settings">Connect a working key</button>'
              : "")
          + '<button class="ghost" data-f="rd-dismiss">Dismiss</button></p>');
        const go = $("[data-f=rd-settings]", host);
        if (go) go.onclick = () => { this.dismiss(); showView("settings"); };
      }
      // All of them: the busy row's now, as well as the ticker's.
      $$("[data-f=rd-dismiss]", host).forEach(x => { x.onclick = () => this.dismiss(); });
    }
  },
};

/* A replaced draft is not re-read (that would overwrite curated work), so
   the read can describe an older draft. Reads before 2026-08-31 carry no
   sha, only a filename. */
/* A field typed by hand survives a re-run (wizard.merge_analysis reads
   `hand_edited`). Only fields in wizard.HAND_EDITABLE are honoured. */
function markHandEdited(a, field, on = true) {
  const s = new Set(a.hand_edited || []);
  if (on) s.add(field); else s.delete(field);
  a.hand_edited = [...s];
}

function readIsOfOtherDraft(a, sp) {
  if (!a || !sp) return false;
  if (a.screenplay_sha256 && sp.sha256) return a.screenplay_sha256 !== sp.sha256;
  return !!(a.screenplay && sp.file) && a.screenplay !== sp.file;
}

/* The header and the pipeline band are both sticky (~137px together, more
   when the band wraps). A jump to a section must land below them — the
   old fixed 80px put every step title under the band. */
function stickyBottom() {
  return $("nav#nav")?.getBoundingClientRect().bottom || 0;
}

async function startTheRead() {
  try {
    const have = await api("/api/wizard/analysis").catch(() => ({}));
    if (have && (have.design_worlds || have.subjects || have.analyzed_at)) {
      /* No re-scan of a curated production — but the click that brought us
         here was "Process World Visualization", and that click is the
         consent for the build (user 2026-10-04: "my build is not working
         like that" — the read was skipped, so the build it starts never
         ran). Build from the read this production already has. */
      await api("/api/world/build", { method: "POST" }).catch(err =>
        toast(`The world build did not start: ${err.message}`, true));
      return;
    }
    const s = await api("/api/settings");
    const cap = s.capability?.narrative;
    if (!cap?.usable) return;
    // The read takes minutes and used to report itself with one toast at
    // each end. Between them the app looked idle over the most expensive
    // thing it does (user, 2026-08-20). theRead runs the local parse as
    // live feedback for the duration.
    const engine = s.narrative_provider || cap.engines?.[0] || "the model";
    await theRead.begin(engine);
    try {
      const a = await api("/api/wizard/analyze", { method: "POST", json: {} });
      theRead.finish(a);
      if (activeView === "wizard") renderWizard();
      updateBand();
    } catch (err) {
      theRead.fail(err.message);
      throw err;
    }
  } catch (err) {
    toast(`The read did not finish: ${err.message}`, true);
  } finally {
    /* `arming` must never outlive this call. There are two early returns
       ABOVE begin() — an analysis already exists, or no model is usable —
       and on those paths nothing would ever clear it, so the stage would
       stay hidden for the life of the page. Worse than the flash it was
       added to stop. If begin() never ran, the stage is shown again. */
    const began = theRead.on;
    theRead.arming = false;
    if (!began) syncScreenplayStage();
  }
}

/* "Nobody has said": the read is TOLD to answer UNSTATED when the
   screenplay does not fix a period (mirrors wizard._NO_PERIOD). Module
   scope since 2026-10-16 — the Time and place dialog is opened from
   outside Production Design's renderer, and it threw a ReferenceError
   there while it lived inside it. */
const wizNoPeriod = v =>
  ["", "UNSTATED", "UNKNOWN", "N/A", "NONE"].includes(String(v || "").trim().toUpperCase());

/* Time and Place, asked at the click that starts the world build
   (user 2026-10-16: "Need to enter General Time and Place as soon as you
   hit the generate button" — the "US airplane" renders came from a build
   that knew neither). Pre-filled from what the director said, then from
   the read's guess; both are required. Resolves true once saved. */
async function askTimePlace() {
  const [iv, a] = await Promise.all([
    api("/api/wizard/interview").catch(() => ({})),
    api("/api/wizard/analysis").catch(() => ({})),
  ]);
  const pick = k => {
    const said = String(iv[k] || "").trim();
    if (said) return said;
    const g = String(a[k] || "").trim();
    return wizNoPeriod(g) ? "" : g;
  };
  let period = pick("period"), place = pick("place");
  for (;;) {
    const v = await modal({ title: "Time and place", confirmLabel: "Continue", fields: [
      { name: "period", label: "Time", value: period,
        hint: '"200 years into the future", or "The 1930s", or "A long time ago in a galaxy far far..."' },
      { name: "place", label: "Place", value: place,
        hint: '"An invented country, no real flags", or "Rural Ohio", or "A Mars colony"' },
    ] });
    if (v === null) return false;
    period = v.period; place = v.place;
    if (period && place) break;
    toast("Time and place are both needed", true);
  }
  try {
    await api("/api/wizard/interview", { method: "PUT", json: { period, place } });
    return true;
  } catch (err) { toast(`Not saved — ${err.message}`, true); return false; }
}

function bindScreenplayUpload(form, cap = null) {
  // Gate readable as state: the verb stays disabled, with the condition
  // stated, until a file is actually chosen — and, since the user's
  /* 2026-08-18 ruling, until an AI model is connected. The read starts
     the moment the draft lands and the read needs an engine, so taking
     the file first would be accepting work the studio cannot begin.

     TWO of three — the Status lead gates on the same fact, and
     `POST /api/screenplay` answers 423. The server is the one that
     matters; these two exist so the refusal reads as state before it is
     hit rather than as an error after. See CLAUDE.md → "The dev
     key-guard" for the full map and for what the 2026-09-01 amendment
     left unfinished. */
  const input = $('input[type="file"]', form);
  const submit = $('button[type="submit"]', form);
  const noEngine = cap ? !cap.any_credential : false;
  if (noEngine) {
    input.disabled = true;
    form.insertAdjacentHTML("afterend",
      `<p class="up-gate mono">NO AI MODEL ·
       <button type="button" class="text-act" data-f="up-gate-go">Connect one ↗</button></p>`);
    form.parentElement.querySelector("[data-f=up-gate-go]").onclick =
      () => showView("settings");
  }
  const sync = () => {
    // First run: the verb does not exist until there is a file for it to
    // act on (user 2026-10-04). Replace keeps its stated disabled button.
    if ("reveal" in submit.dataset)
      submit.classList.toggle("hidden", noEngine || !input.files.length);
    submit.disabled = noEngine || !input.files.length;
    submit.title = noEngine
      ? "Connect an AI model first — Settings → AI & engines"
      : input.files.length ? "" : "Choose a screenplay file first";
  };
  input.addEventListener("change", sync);
  sync();
  /* The upload takes seconds — the file goes up, the server extracts its
     text, and every quote the breakdowns cite is re-checked against the
     new draft — and it used to do all of that behind a button that did
     not change (user, 2026-08-30: "it should have a progress indicator
     as soon as I click"). A control that takes a press and then says
     nothing is a control people press twice.

     The ladder appears on the CLICK, before anything is awaited. The
     send is one opaque call, so it shows a clock and says so rather than
     a bar creeping toward a number nobody measured; the rows fill from
     the answer when it lands. */
  let upBusy = form.parentElement.querySelector(".up-busy");
  if (!upBusy) {
    upBusy = document.createElement("div");
    upBusy.className = "up-busy";
    form.after(upBusy);
  }
  form.addEventListener("submit", async e => {
    e.preventDefault();
    const file = $('input[type="file"]', form).files[0];
    if (!file) return;
    // The upload starts the read and the world build: Time and Place first.
    if (!(await askTimePlace())) return;
    submit.disabled = true;
    input.disabled = true;
    const mb = (file.size / 1048576).toFixed(2);
    const lad = runLadder.create(upBusy, {
      title: "Reading the screenplay",
      phases: [{ key: "send", label: "SEND" }, { key: "read", label: "EXTRACT" },
               { key: "check", label: "CHECK CITATIONS" }],
      rows: [{ key: "file", label: "File" },
             { key: "chars", label: "Characters of text extracted" },
             { key: "checked", label: "Cited quotes re-checked" },
             { key: "missing", label: "Quotes the new draft no longer has" }],
    });
    lad.set("file", `${file.name} · ${mb} MB`);
    lad.phase("send", "");
    const fd = new FormData();
    fd.append("file", file);
    try {
      lad.phase("read", "");
      const rec = await api("/api/screenplay", { method: "POST", body: fd });
      const cc = rec.citation_check;
      lad.phase("check", "");
      lad.set("chars", (rec.text_chars || 0).toLocaleString());
      lad.set("checked", cc ? cc.quotes_checked : null);
      lad.set("missing", cc ? cc.missing : null);
      lad.done(cc && cc.missing
        ? `${cc.missing} OF ${cc.quotes_checked} CITED QUOTES MISSING`
        : "UPLOADED");
      toast(cc && cc.missing
        ? `Draft uploaded — ${cc.missing} of ${cc.quotes_checked} cited quote(s) missing`
        : "Draft uploaded");
      /* Before the view renders, not after: the stage must never draw the
         panels a read is about to hide.

         Setting the attribute alone did not survive. `showView` renders
         the stage, which calls `syncScreenplayStage()`, which DELETES
         the flag whenever `theRead.on` is false — and `startTheRead`
         makes two round trips (/wizard/analysis, /settings) before
         `begin()` sets it, while the render needs one. The stage flashed
         fully visible, which is the exact thing this line claims to
         prevent. `arming` is the read saying "I am about to begin", and
         `syncScreenplayStage` honours it. */
      theRead.arming = true;
      document.body.dataset.reading = "1";
      showView("screenplay");
      startTheRead();
    } catch (err) {
      // The ladder keeps its rows and states the failure in place — a
      // gate ("connect a model first") is the commonest answer here and
      // it must not vanish with the panel.
      lad.fail(err.message);
      toast(err.message, true);
      submit.disabled = false;
      input.disabled = false;
      input.value = "";   // or re-choosing the same file fires no `change`
    }
  });
}

// One finder-list scaffold (plan P4/R2): the screenplay coverage table and
// the wizard's read-locations list render through this single code path —
// Courier search over a scrolling row host, plus the shared verbs (Draft a
// Breakdown prefills the breakdown prompt; Open Breakdown jumps to it).
function buildLocFinder(host, cfg) {
  host.innerHTML = `
    ${cfg.head || ""}
    ${cfg.gate || ""}
    <input type="text" data-f="loc-search" class="loc-search" placeholder="${cfg.placeholder || "search locations…"}">
    ${cfg.tabs ? `<div class="loc-tabs" role="tablist" data-f="loc-tabs"></div>` : ""}
    <div class="loc-scroll"${cfg.maxHeight ? ` style="max-height:${cfg.maxHeight}px"` : ""}>
      ${cfg.headRow || ""}
      <div data-f="loc-list"></div>
    </div>
    ${cfg.footer || ""}`;
  const go = $("[data-f=loc-gate-go]", host);
  if (go) go.onclick = () => $('.panel.step[data-step="4"]')
    ?.scrollIntoView({ behavior: "smooth", block: "start" });
  const draw = () => {
    const q = $("[data-f=loc-search]", host).value;
    if (cfg.tabs) $("[data-f=loc-tabs]", host).innerHTML = cfg.tabs(q.trim().toUpperCase());
    $("[data-f=loc-list]", host).innerHTML = cfg.rows(q.trim().toUpperCase(), q);
    $$(".loc-draft", host).forEach(btn => {
      btn.onclick = () => {
        goToScript(btn.dataset.line ? { line: +btn.dataset.line }
                                    : { location: btn.dataset.loc });
      };
    });
    $$("[data-open]", host).forEach(btn => {
      btn.onclick = () => openSheet(btn.dataset.open);
    });
    cfg.onDraw?.(draw);
  };
  $("[data-f=loc-search]", host).addEventListener("input", draw);
  draw();
}

async function renderLocations(state = null, langs = 0, older = false) {
  const host = $("#dash-locations");
  if (!host) return;
  let data;
  try { data = await api("/api/screenplay/locations"); }
  catch { return; }
  if (!data.available) {
    host.innerHTML = `<p class="mini">${esc(data.reason || "location map unavailable")}</p>`;
    return;
  }
  const readFact = $("[data-f=read] b");
  if (readFact) readFact.textContent =
    `${langs} LANGUAGE${langs === 1 ? "" : "S"}${older ? " (OLDER DRAFT)" : ""} · ${data.locations.length} `
    + `LOC${data.locations.length === 1 ? "" : "S"}`;

  // Canonical coverage meter (plan v3 Part A.3): 4 segments; filled = --ok;
  // a single amber first segment means thin — inference will be spent here.
  const meter = d => `<span class="loc-meter${d === 1 ? " thin" : ""}" title="how much the script describes — thin coverage spends inference budget faster">`
    + [1, 2, 3, 4].map(i => `<i class="${i <= d ? "on" : ""}"></i>`).join("") + `</span>`;

  const heldBySpec = {};
  for (const b of (state?.blocking || [])) {
    if (b.kind === "HOLD" && b.spec_id) {
      const m = b.text.match(/^(\d+)/);
      heldBySpec[b.spec_id] = m ? +m[1] : 1;
    }
  }
  const pdReady = !!state?.stage_summary?.production_design?.bible_saved;
  const sheetCell = l => {
    if (!l.sheet) return pdReady
      ? `<button class="text-act loc-draft" data-loc="${esc(l.location)}">Create breakdown</button>`
      : PD_LOCK_TAG;
    const held = heldBySpec[l.sheet.spec_id];
    return `<span class="loc-sheet">
      <span class="badge ${l.sheet.locked ? "LOCKED" : "DRAFT"}">${l.sheet.locked ? "LOCKED" : esc(l.sheet.status)}</span>
      <button class="loc-open${held ? " held" : ""}" data-open="${esc(l.sheet.spec_id)}">${held ? `${held} held row${held > 1 ? "s" : ""}` : "Open breakdown"}</button>
    </span>`;
  };

  // Scrollable, searchable, expandable: every location, every scene under
  // it, each scene draftable as its own SCENE breakdown.
  const expanded = new Set();
  buildLocFinder(host, {
    head: `<div class="loc-head">
      <span class="f-label">Locations · ${data.locations.length}</span>
      <span class="mini mono">${data.scene_count} SCENES</span></div>`,
    headRow: `<div class="loc-row loc-headrow"><span>SCENE HEADING</span><span>SCENES</span><span>DETAIL</span><span>SHEET</span></div>`,
    placeholder: "search locations and scenes…",
    rows: (needle, q) => {
      const list = data.locations.filter(l =>
        !needle || l.location.includes(needle) ||
        (l.scene_list || []).some(s => s.heading.toUpperCase().includes(needle)));
      const rowHtml = l => {
        const open = expanded.has(l.location) ||
          (needle && !l.location.includes(needle));  // scene-only hits auto-expand
        const sceneRows = open ? (l.scene_list || [])
          .filter(s => !needle || s.heading.toUpperCase().includes(needle) || l.location.includes(needle))
          .map(s => `
            <div class="scene-row">
              <span class="loc-slug" style="color:var(--ink-dim)">${esc(s.heading)}</span>
              ${pdReady ? `<button class="text-act loc-draft" data-line="${s.line}">Create breakdown</button>` : PD_LOCK_TAG}
            </div>`).join("") : "";
        return `
          <div class="loc-row" data-exp="${esc(l.location)}" style="cursor:pointer" title="click to ${open ? "collapse" : "list"} this location's scenes">
            <span class="loc-slug">${open ? "▾" : "▸"} ${esc(l.int_ext)}. ${esc(l.location)}</span>
            <span class="loc-scenes">${l.scenes}</span>
            ${meter(l.detail)}
            ${sheetCell(l)}
          </div>${sceneRows}`;
      };
      const empty = `<p class="mini mono">NO MATCH FOR "${esc(q)}"</p>`;
      // Environment grouping (plan P7): the read's verbatim slugline
      // assignments — the same buckets as the wizard's finder list, zero
      // fuzzy matching. No environments = the flat table it always was.
      const envs = (wizACache()
        ?.environments || []).filter(e => (e.name || "").trim());
      if (!envs.length) return list.map(rowHtml).join("") || empty;
      const assignedTo = {};
      envs.forEach(e => (e.locations || []).forEach(l => { assignedTo[l] = e.name; }));
      const buckets = [
        ...envs.map(e => ({ name: e.name, rows: list.filter(l => assignedTo[l.location] === e.name) })),
        { name: "UNASSIGNED", rows: list.filter(l => !assignedTo[l.location]) },
      ].filter(b => b.rows.length);
      return buckets.map(b =>
        `<div class="loc-group">${esc(b.name.toUpperCase())} — ${b.rows.length}</div>`
        + b.rows.map(rowHtml).join("")).join("") || empty;
    },
    onDraw: draw => {
      $$("[data-exp]", host).forEach(row => {
        row.onclick = (e) => {
          if (e.target.closest("button")) return;  // actions win over expand
          const key = row.dataset.exp;
          expanded.has(key) ? expanded.delete(key) : expanded.add(key);
          draw();
        };
      });
    },
  });
}

/* ---------------------------------------------------- productions library */

// The Screenboard Library (PRODUCTIONS_PLAN A2): a production is the top
// of the content hierarchy, so it gets its own view — Settings keeps only
// install-level configuration. Switching reloads so every view re-reads
// the newly active production. '' is the legacy root layout.
// Productions is a TAB of Settings now (user 2026-08-16), not a view of
// its own: both are "this install", and one of them was in the header
// while the other was a page. This fills the tab; renderSettings calls it.
async function renderProjectsView() {

  // Care line escalation (PRODUCTIONS_PLAN A4): faint under 14 days,
  // --hold to 29, --bad at 30+ — and never a blocker anywhere.
  const careLine = p => {
    if (!p.last_backup_at) return { text: "NEVER BACKED UP", cls: "" };
    const d = p.days_since_backup ?? 0;
    const text = d === 0 ? "BACKED UP TODAY"
      : `BACKED UP ${d} DAY${d === 1 ? "" : "S"} AGO`;
    return { text, cls: d >= 30 ? "care-bad" : d >= 14 ? "care-hold" : "" };
  };

  const mbs = n => n >= 1048576 ? `${(n / 1048576).toFixed(1)} MB`
    : `${Math.max(1, Math.round(n / 1024))} KB`;

  const renderCards = async () => {
    const pr = await api("/api/projects/summary");
    $("#prod-count").textContent =
      `${pr.projects.length} PRODUCTION${pr.projects.length === 1 ? "" : "S"} · 1 OPEN`;
    $("#prod-cards").innerHTML = pr.projects.map(p => {
      const care = careLine(p);
      const stale = (p.days_since_backup ?? -1) >= 30;
      const clear = p.next?.kicker === "ALL STAGES CLEAR";
      return `
      <div class="panel prod-card ${p.active ? "open" : ""}" data-card="${esc(p.slug)}">
        <div class="prod-card-head">
          <span class="prod-name" data-name="${esc(p.slug)}">${esc(p.name)}</span>
          ${p.active ? '<span class="prod-open mono">OPEN</span>' : ""}
          <span class="prod-slug mono">${p.slug ? esc(p.slug) : "root layout"}</span>
        </div>
        <div class="prod-band">${(p.reach || []).map(r =>
          `<span class="${r.state === "ok" ? "r-ok" : r.state === "bad" ? "r-bad" : ""}">${esc(r.label)}</span>`).join("")}
        </div>
        <div class="prod-counts">${esc(p.counts || "")}</div>
        <div>
          <div class="prod-next-k ${clear ? "clear" : ""}">${esc(p.next?.kicker || "DO THIS NEXT")}</div>
          <div class="prod-next ${clear ? "prod-next-clear mono" : ""}">${monoIds(esc(p.next?.text || ""))}</div>
        </div>
        <div class="prod-foot">
          <span class="prod-care mono ${care.cls}">${esc(care.text)}</span>
          <span class="prod-actions">
            <button class="ghost ${stale ? "urgent" : ""}" data-backup="${esc(p.slug)}" title="Download this production as one zip — screenplay, bible, references, sheets, boards, approvals. API keys are never included.">${stale ? "Back up now" : "Back up"}</button>
            <button class="ghost" data-safety="${esc(p.slug)}" title="Download the safety copy taken automatically before this production's last import. There is one only if an import has happened; it is how you undo one.">Pre-import copy</button>
            ${p.active ? "" : `<button class="ghost" data-slug="${esc(p.slug)}" title="Open this production — the current one keeps everything and stays on the shelf.">Open</button>`}
            <button class="ghost" data-rename="${esc(p.slug)}" title="Renames in place — Enter commits, Esc reverts.">Rename</button>
            <button class="ghost" data-more="${esc(p.slug)}" title="Duplicate or delete this production">&hellip;</button>
          </span>
        </div>
        <div data-busy="${esc(p.slug)}"></div>
      </div>`;
    }).join("");

    $$("#prod-cards [data-slug]").forEach(b => b.onclick = async () => {
      try {
        await api("/api/projects/activate", { method: "POST", json: { slug: b.dataset.slug } });
        location.reload();
      } catch (err) { toast(err.message, true); }
    });
    // A backup is a server-side zip of a whole production, and on a large
    // one the wait is real — it used to be a bare location.href with nothing
    // on screen (user 2026-08-06). Streaming it through fetch lets the wait
    // state itself in the canon .busy vocabulary and counts the bytes.
    // The safety copy taken before an import was written to the volume and
    // was unreachable — the endpoint's own docstring says so, because it
    // was added to fix exactly that and the UI half was never built
    // (adversarial review F9). Insurance you cannot collect is not
    // insurance. Simple download: it is one file that already exists, so
    // there is nothing to pack and nothing to stream.
    $$("#prod-cards [data-safety]").forEach(b => b.onclick = async () => {
      const slug = b.dataset.safety;
      b.disabled = true;
      try {
        const res = await fetch(
          `/api/projects/safety-zip?slug=${encodeURIComponent(slug)}`);
        if (res.status === 404) {
          toast("No safety copy");
          return;
        }
        if (!res.ok) throw new Error((await res.text()) || `failed (${res.status})`);
        const fname = /filename="([^"]+)"/.exec(
          res.headers.get("Content-Disposition") || "")?.[1] || "pre-import.zip";
        const url = URL.createObjectURL(await res.blob());
        const a = document.createElement("a");
        a.href = url; a.download = fname;
        document.body.append(a); a.click(); a.remove();
        setTimeout(() => URL.revokeObjectURL(url), 5000);
        toast(`${fname} downloaded`);
      } catch (err) { toast(err.message, true); }
      finally { b.disabled = false; }
    });

    $$("#prod-cards [data-backup]").forEach(b => b.onclick = async () => {
      const slug = b.dataset.backup;
      const card = b.closest(".prod-card");
      const busy = startBusy($("[data-busy]", card), "Packing the production…");
      $$(".prod-actions button", card).forEach(x => x.disabled = true);
      try {
        const res = await fetch(`/api/projects/backup?slug=${encodeURIComponent(slug)}`);
        if (!res.ok) throw new Error((await res.text()) || `backup failed (${res.status})`);
        const total = Number(res.headers.get("Content-Length") || 0);
        const fname = /filename="([^"]+)"/.exec(
          res.headers.get("Content-Disposition") || "")?.[1] || "screenboard-backup.zip";
        const chunks = [];
        let got = 0;
        const reader = res.body.getReader();
        for (;;) {
          const { done, value } = await reader.read();
          if (done) break;
          chunks.push(value);
          got += value.length;
          busy.label("Downloading the backup…");
          busy.progress(total ? `${mbs(got)} OF ${mbs(total)}`.toUpperCase()
                              : `${mbs(got)}`.toUpperCase());
        }
        const a = document.createElement("a");
        a.href = URL.createObjectURL(new Blob(chunks, { type: "application/zip" }));
        a.download = fname;
        document.body.append(a);
        a.click();
        a.remove();
        setTimeout(() => URL.revokeObjectURL(a.href), 5000);
        toast(`${fname} downloaded — ${mbs(got)}.`);
      } catch (err) {
        toast(err.message, true);
      } finally {
        busy.done();
        renderCards();  // pick up the fresh last-backup stamp
      }
    });
    $$("#prod-cards [data-rename]").forEach(b => b.onclick = () => {
      const slug = b.dataset.rename;
      const nameEl = $(`#prod-cards [data-name="${CSS.escape(slug)}"]`);
      const isOpen = !!nameEl?.closest(".prod-card.open");
      if (nameEl) inlineRename(nameEl, async name => {
        const r = await api("/api/projects/rename", { method: "POST", json: { name, slug } });
        toast(`Production named "${r.name}".`);
        if (isOpen) $("#brand-project").textContent = r.name.toUpperCase();
        return r.name;
      });
    });
    $$("#prod-cards [data-more]").forEach(b => b.onclick = e => {
      e.stopPropagation();
      cardMenu(b, pr.projects.find(p => p.slug === b.dataset.more), renderCards);
    });
  };

  // The ⋯ menu: duplicate and delete. Delete is typed-name confirmed —
  // it destroys a screenplay, a library and every board.
  const cardMenu = (btn, p, refresh) => {
    $$(".card-menu").forEach(m => m.remove());
    const menu = document.createElement("div");
    menu.className = "card-menu";
    menu.innerHTML = `
      <button class="proj-item" data-act="dup">Duplicate</button>
      <button class="proj-item" data-act="imp">Import backup&hellip;</button>
      <button class="proj-item danger-act" data-act="del" ${p.active ? "disabled" : ""}
        ${p.active ? 'title="The open production cannot be deleted — open another first."' : ""}>Delete&hellip;</button>`;
    btn.closest(".prod-actions").appendChild(menu);
    const close = () => menu.remove();
    setTimeout(() => document.addEventListener("click", close, { once: true }));
    $('[data-act="dup"]', menu).onclick = async () => {
      try {
        const r = await api("/api/projects/duplicate", { method: "POST", json: { slug: p.slug } });
        toast(`"${r.name}" added to the shelf.`);
        refresh();
      } catch (err) { toast(err.message, true); }
    };
    // Import sets an existing production to the version in a zip — the
    // destructive twin of restore, which only ever made a NEW production
    // (user 2026-08-06). The zip is read before the warning is written, so
    // the modal names what is actually in it rather than guessing.
    $('[data-act="imp"]', menu).onclick = () => {
      const inp = document.createElement("input");
      inp.type = "file";
      inp.accept = ".zip,application/zip";
      // The input MUST be in the document before click(): a DETACHED file
      // input's click() is silently ignored — no picker, no error, no
      // feedback of any kind (user 2026-08-06). Every other file field in
      // this app is markup that already lives in the page, which is why
      // this was the first place it bit.
      inp.className = "hidden";
      document.body.append(inp);
      inp.oncancel = () => inp.remove();
      inp.onchange = async () => {
        const f = inp.files[0];
        inp.remove();
        if (!f) return;
        const look = new FormData();
        look.append("file", f);
        let info;
        try {
          info = await api("/api/projects/import/inspect", { method: "POST", body: look });
        } catch (err) { return toast(err.message, true); }
        const when = (info.backed_up_at || "").slice(0, 10);
        const vals = await modal({
          title: `Import a backup into "${p.name}"?`,
          body: `That zip holds "${info.name}" — ${info.files} files, `
            + `${mbs(info.bytes)}${when ? `, backed up ${when}` : ""}. `
            + "Importing replaces this production's screenplay, bible, reference "
            + "library, breakdowns, boards and approval log with what the zip "
            + "carries; anything here that the zip does not contain is removed. "
            + `"${p.name}" keeps its own name and its place on the shelf. A safety `
            + "copy of the current state is saved beside the production first, but "
            + "it is not a download — back up now if you want one in hand. Type the "
            + "production's name to confirm.",
          fields: [{ name: "confirm", label: "Production name", placeholder: p.name }],
          confirmLabel: "Import and replace", danger: true,
        });
        if (vals === null) return;
        const card = $(`#prod-cards [data-card="${CSS.escape(p.slug)}"]`);
        const busy = startBusy($("[data-busy]", card), "Importing the backup…");
        const fd = new FormData();
        fd.append("file", f);
        fd.append("slug", p.slug);
        fd.append("confirm_name", vals.confirm);
        try {
          const r = await api("/api/projects/import", { method: "POST", body: fd });
          toast(`"${r.name}" set to the version from "${r.imported_from}" — `
                + `${r.files} files`);
          if (r.was_active) return location.reload();
          refresh();
        } catch (err) {
          toast(err.message, true);
        } finally { busy.done(); }
      };
      inp.click();
    };
    $('[data-act="del"]', menu).onclick = async () => {
      if (p.active) return;
      const vals = await modal({
        title: `Delete "${p.name}"?`,
        body: "This destroys its screenplay, reference library, breakdowns and every board. There is no undo — a backup zip is the only way back. Type the production's name to confirm.",
        fields: [{ name: "confirm", label: "Production name", placeholder: p.name }],
        confirmLabel: "Delete production", danger: true,
      });
      if (vals === null) return;
      try {
        await api("/api/projects/delete", { method: "POST",
          json: { slug: p.slug, confirm_name: vals.confirm } });
        toast(`"${p.name}" deleted.`);
        refresh();
      } catch (err) { toast(err.message, true); }
    };
  };

  $("#proj-restore").addEventListener("submit", async e => {
    e.preventDefault();
    const f = $("#proj-zip").files[0];
    if (!f) return toast("Choose a backup zip first.", true);
    const fd = new FormData();
    fd.append("file", f);
    try {
      const r = await api("/api/projects/restore", { method: "POST", body: fd });
      toast(`"${r.name}" restored as a new production (${r.slug})`);
      $("#proj-zip").value = "";
      renderCards();
    } catch (err) { toast(err.message, true); }
  });
  $("#proj-new").addEventListener("submit", async e => {
    e.preventDefault();
    const name = $("#proj-name").value.trim();
    if (!name) return toast("Give the production a name first.", true);
    try {
      await api("/api/projects", { method: "POST", json: { name } });
      toast(`${name} created — switching…`);
      location.reload();
    } catch (err) { toast(err.message, true); }
  });
  await renderCards();
}

/* --------------------------------------------------------------- settings */

/* What the volume holds (user 2026-08-07, after a studio filled its disk
   and a paid render died mid-write). Two facts in two voices: the phase
   in prose, the measurements in Courier. --hold when it is getting tight,
   --bad when a render would already be refused; otherwise no colour at
   all, because a healthy disk is not news. */
async function renderStorage() {
  const host = $("#storage-body");
  if (!host) return;
  let s;
  try { s = await api("/api/storage"); }
  catch { host.innerHTML = '<p class="mini">storage could not be read</p>'; return; }
  if (!host.isConnected) return;   // they left Settings while it measured
  if (!s.total) {
    host.innerHTML = '<p class="mini mono">VOLUME NOT MEASURABLE</p>';
    $("#storage-cond").textContent = "";
    return;
  }
  const mb = n => n >= (1 << 30) ? `${(n / (1 << 30)).toFixed(1)} GB`
    : n >= (1 << 20) ? `${Math.round(n / (1 << 20))} MB`
    : `${Math.max(1, Math.round(n / (1 << 10)))} KB`;
  const pct = Math.min(100, Math.round((s.used / s.total) * 100));
  // A render is refused below this — the same number the server guards on.
  const tight = s.free < 350 * 1024 * 1024;
  const state = tight ? "bad" : s.low ? "hold" : "";
  $("#storage-cond").textContent = tight
    ? "A RENDER WOULD BE REFUSED"
    : s.low ? "GETTING TIGHT" : "";
  // R6 (canon pass 2026-08-10): the coverage meter is the project's only
  // meter — a capacity is a Courier number line whose colour carries its
  // state. The number a user would read aloud is the thing on screen.
  // DENSITY rule 5 (ruled 2026-08-18): a status word becomes a compound
  // fact where the reader's next question is obvious. Nobody reads
  // "14.2 / 40 GB" and stops there — they are asking how many more takes
  // fit. A 4K take is 20–40 MB; the headroom is stated at the pessimistic
  // end so the number is never a promise the disk cannot keep.
  const takes = Math.floor(s.free / (40 * 1024 * 1024));
  host.innerHTML = `
    <p class="stor-line mono ${state}">FREE ${mb(s.free)} OF ${mb(s.total)} · ${pct}% USED${
      takes > 0 ? ` · ROOM FOR ~${takes} MORE 4K TAKE${takes === 1 ? "" : "S"}`
        : " · NOT ENOUGH FOR ANOTHER 4K TAKE"}</p>
    <div class="stor-rows">${(s.breakdown || []).map(r => `
      <div class="stor-row"><span>${esc(r.kind)}</span>
        <span class="mono">${mb(r.bytes)}</span></div>`).join("")
      || '<p class="mini mono">NOTHING STORED YET</p>'}</div>`;
}

/* The tutorial CMS (tutorial-admin.js) is fetched the first time its tab
   is opened and never on a customer's studio — the tab does not exist
   there. The runtime half (tutorial.js) ships to everyone. */
let _tutAdminLoad = null;
function openTutorialAdmin() {
  const host = $("#tut-admin");
  if (!host) return;
  const v = encodeURIComponent(window.SB_BOOT_VERSION || "dev");
  _tutAdminLoad ||= new Promise((resolve, reject) => {
    const s = document.createElement("script");
    s.src = `/tutorial-admin.js?v=${v}`;
    s.onload = resolve;
    s.onerror = () => {
      _tutAdminLoad = null;
      reject(new Error("The tutorial editor could not be loaded."));
    };
    document.head.append(s);
  });
  _tutAdminLoad
    .then(() => window.TutorialAdmin.render(host))
    .catch(err => { host.innerHTML = `<p class="mini">${esc(err.message)}</p>`; });
}

async function renderSettings(openTab = "") {
  useTemplate("tpl-settings");
  renderStorage();
  renderProjectsView();

  // FTUE stays put (user 2026-08-16): Productions reads FIRST in the tab
  // strip because it is the widest thing on the page — which production
  // am I in — but a first visit still lands on AI & engines, because with
  // no key nothing else in the app can run. Order and default are two
  // different decisions and this is the one place they meet.
  const rememberedTab0 = openTab || uiGet("settingsTab", "");
  const rememberedTab = ["debug", "tutorials"].includes(rememberedTab0) && !_debugTools
    ? "" : rememberedTab0;
  if (rememberedTab) {
    const btn = $(`#settings-subnav button[data-sub="${CSS.escape(rememberedTab)}"]`);
    if (btn) {
      $$("#settings-subnav button").forEach(b => b.classList.toggle("active", b === btn));
      $$("[data-subview]").forEach(v =>
        v.classList.toggle("hidden", v.dataset.subview !== rememberedTab));
    }
  }
  $("#settings-subnav").addEventListener("click", e => {
    const btn = e.target.closest("button[data-sub]");
    if (!btn) return;
    uiSet("settingsTab", btn.dataset.sub);
    syncUrl(true);
    $$("#settings-subnav button").forEach(b => b.classList.toggle("active", b === btn));
    $$("[data-subview]").forEach(v =>
      v.classList.toggle("hidden", v.dataset.subview !== btn.dataset.sub));
    if (btn.dataset.sub === "tutorials") openTutorialAdmin();
  });
  if (rememberedTab === "tutorials") openTutorialAdmin();

  const settings = await api("/api/settings");
  _debugTools = !!settings.debug_tools;
  if (!_debugTools) {
    // Debug tools and the tutorial CMS exist only on the owner's installs
    // — the tabs and their subviews are removed outright, never merely
    // hidden. (The tutorial RUNTIME ships to everyone; only authoring is
    // gated.)
    for (const sub of ["debug", "tutorials"]) {
      $(`#settings-subnav button[data-sub="${sub}"]`)?.remove();
      $(`[data-subview="${sub}"]`)?.remove();
    }
  }

  // User-added engines render inside the §02 credential list (C2).
  const customs = settings.custom_engines || [];

  // C1 (CONNECTORS_UI_PLAN) — §01, the two AI roles. The recommendation
  // is a bordered ink-dim Courier chip plus one sentence of reason —
  // never amber, never unexplained. With no key it renders as the gate
  // grammar, never a preselected broken default.
  const engAll = settings.engines || {};
  let cxRows = [], cxStats = { total: 0, enabled: 0 }, catalogAll = [];
  try {
    const cxState = await api("/api/connectors");
    cxRows = cxState.connectors; cxStats = cxState.stats;
    catalogAll = (await api("/api/connectors/catalog?scope=all")).records;
  } catch { /* rows render NOT CONNECTED */ }

  // F1 (SETTINGS_FIRST_RUN_PLAN) — the two lives. Before a credential
  // exists the page is a setup form; after one exists it is a control
  // panel. A dropdown is never an error message.
  // Server-declared (generate.capability, 2026-08-18). This was a fourth
  // copy of "does this install have a credential", and a copy of that
  // question is how a keyless studio showed a control panel here and a
  // setup form elsewhere.
  /* An install whose keys this process is merely REFUSING TO LOOK AT is
     not a first-run install. The dev loop blanks stored credentials so a
     mis-click cannot spend, `any_credential` goes false, and this page
     flipped to the setup form — so the user met "Connect to many models"
     and a row of Authenticate buttons for an account they had already
     connected, and connected it again (2026-09-01, twice).

     Yesterday's fix taught the CONTROL PANEL's rows to say a key is
     hidden. It never showed, because this flag sends the whole page to
     the other branch first. Configured-or-suppressed is the honest
     question: has this install got credentials, whatever this process
     can see of them. */
  const engSupp = Object.values(settings.engines || {})
    .some(e => e && e.suppressed);
  const anyCred = !!settings.capability?.any_credential || engSupp;
  $("#settings-firstrun").classList.toggle("hidden", anyCred);
  $("#settings-steady").classList.toggle("hidden", !anyCred);
  if (!anyCred) renderFirstRun();

  function renderFirstRun() {
    $("#fr-connect").onclick = async () => {
      try {
        const { url } = await api("/api/connectors/openrouter/auth");
        location.href = url;
      } catch (err) { toast(err.message, true); }
    };
    buildProviderMarquee($("#fr-marquee"));
    const ACCOUNTS = [
      { key: "openai", name: "OpenAI", icon: "openai" },
      { key: "gemini", name: "Google Gemini", icon: "gemini-color" },
      { key: "anthropic", name: "Anthropic Claude", icon: "claude-color" },
    ];
    $("#fr-accounts").innerHTML = ACCOUNTS.map(a => `
      <div class="cred-row fr-row">
        <span class="cred-tile"><img class="prov-ico" src="/provider-icons/${a.icon}.png" alt="" onerror="this.parentNode.textContent='${esc(a.name.slice(0, 3).toUpperCase())}'"></span>
        <span class="cred-id"><span class="cred-name">${esc(a.name)}</span></span>
        <span class="cred-acts"><button class="ghost" data-auth="${a.key}">Authenticate</button></span>
      </div>`).join("") + `
      <div class="cred-row fr-row">
        <span class="cred-tile plus">+</span>
        <span class="cred-id"><span class="cred-name">Your own endpoints</span>
          <span class="cred-meta">ADD ANY API KEY</span></span>
        <span class="cred-acts"><button class="text-act" data-auth="custom">Add model</button></span>
      </div>`;
    $$("#fr-accounts [data-auth]").forEach(b => {
      b.onclick = () => b.dataset.auth === "custom"
        ? addCustomEngineModal() : authModal(b.dataset.auth);
    });
  }

  if (anyCred) {
  const cxStatus = Object.fromEntries(cxRows.map(r => [r.id, r.status]));
  const usableProvider = pid => {
    if (pid.startsWith("or:")) return cxStatus.openrouter === "SYNCED";
    if (pid.startsWith("fal:")) return cxStatus.fal === "SYNCED";
    const e = engAll[pid];
    return !!(e?.configured && e?.last_test?.ok !== false);
  };
  // Role 01 — narrative & content evaluation. Four possible homes now
  // (F6 backend, 2026-08-04): the OpenAI key (default), the Gemini key,
  // the Anthropic key, or the OpenRouter connector.
  const nSel = $("#role-narrative");
  const nDefault = settings.openai_chat_model_default;
  const nCur = settings.openai_chat_model || nDefault;
  const oaiConfigured = !!engAll.openai?.configured;
  const nUsable = [];
  if (oaiConfigured) {
    nUsable.push(["openai", `ChatGPT — ${nCur}`]);
    nUsable.push(["openai:__custom", "ChatGPT — custom model id…"]);
  }
  if (engAll.gemini?.configured) nUsable.push(["gemini", "Gemini (research pass)"]);
  if (engAll.anthropic?.configured && engAll.anthropic?.last_test?.ok !== false)
    nUsable.push(["anthropic", `Anthropic — ${settings.anthropic_model}`]);
  if (settings.openrouter_narrative_ready)
    nUsable.push(["openrouter", `OpenRouter — ${settings.openrouter_narrative_model}`]);
  if (!nUsable.length) {
    // F1: a dropdown is never an error message — the withheld-verb tag
    // states the unmet condition instead of a disabled control.
    nSel.closest(".role-sel").innerHTML =
      `<p class="wv-tag">NEEDS A KEY OR THE OPENROUTER CONNECTION</p>`;
  } else {
    nSel.innerHTML = nUsable.map(([v, l]) =>
      `<option value="${esc(v)}">${esc(l)}</option>`).join("");
    nSel.value = nUsable.some(([v]) => v === settings.narrative_provider)
      ? settings.narrative_provider : nUsable[0][0];
    // P1 — a live role wears one --ok square inside the field; the words
    // about what runs where belong to first run and the modal.
    nSel.closest(".role-sel").classList.add("live");
    nSel.onchange = async () => {
      let v = nSel.value;
      const json = {};
      if (v === "openai:__custom") {
        const r = await modal({
          title: "Narrative model id",
          body: "The exact OpenAI model id this install should use for every screenplay read, draft and rewrite.",
          fields: [{ name: "id", label: "Model id", placeholder: nDefault }],
          confirmLabel: "Use this model",
        });
        if (r === null || !r.id.trim()) { nSel.value = settings.narrative_provider || "openai"; return; }
        json.openai_chat_model = r.id.trim() === nDefault ? "" : r.id.trim();
        v = "openai";
      }
      json.narrative_provider = v;
      try {
        await api("/api/settings", { method: "POST", json });
        toast(`Narrative runs on ${nSel.options[nSel.selectedIndex]?.textContent || v}.`);
        renderSettings();
      } catch (err) { toast(err.message, true); }
    };
  }

  // Role 02 — image generation: the STARTING engine (preferred_provider).
  const iSel = $("#role-image");
  const usableProviders = Object.keys(settings.providers).filter(usableProvider);
  if (!usableProviders.length) {
    iSel.closest(".role-sel").innerHTML =
      `<p class="wv-tag">NO IMAGE ENGINE YET</p>`;
  } else {
    iSel.innerHTML = usableProviders.map(v =>
      `<option value="${esc(v)}">${esc(settings.providers[v])}</option>`).join("");
    iSel.value = usableProviders.includes(settings.preferred_provider)
      ? settings.preferred_provider : usableProviders[0];
    iSel.closest(".role-sel").classList.add("live");
    iSel.onchange = async () => {
      try {
        await api("/api/settings", { method: "POST", json: { preferred_provider: iSel.value } });
        toast(`Starting engine: ${settings.providers[iSel.value]}.`);
      } catch (err) { toast(err.message, true); }
    };
  }

  // SETTINGS_CONTROL_PANEL P1 — one credential list, all rows equal. A
  // connected row carries Courier machine facts, its state square and
  // text acts; a row that isn't connected carries nothing but its name
  // and Authenticate — no status chip for something that hasn't
  // happened. Failing states stay: they are machine facts.
  const stamp = t => (t || "").slice(0, 16).replace("T", " ");
  const mark = kind => `<span class="cred-mark ${kind}"></span>`;
  const keyState = pid => {
    const e = engAll[pid] || {};
    /* A PASS never outlives the credential it tested (2026-08-26). The
       result is stored and persists; the key can stop being visible to
       this process without the file changing — the dev loop blanks stored
       keys unless `--keys` is passed, and does it by making the process
       unable to see them rather than by editing anything. So this row
       read SYNCED beside an engine holding no key, and every call failed.
       The user read the screen correctly and the screen was wrong. */
    if (e.last_test?.stale) return ["bad", `NO KEY HERE — LAST TEST ${stamp(e.last_test.at)}`];
    if (e.last_test?.ok) return ["ok", "SYNCED"];
    if (e.last_test && !e.last_test.ok) return ["bad", `KEY FAILED ${stamp(e.last_test.at)}`];
    if (e.source === "env") return ["hold", "ENV VAR — UNTESTED"];
    return ["hold", "KEY SET — UNTESTED"];
  };
  const keyActs = pid => [["Replace", "replace"],
    ...((engAll[pid] || {}).source === "env" ? [] : [["Disconnect", "disconnect-key"]])];
  const cxState = r => ({
    SYNCED: ["ok", "SYNCED"],
    REJECTED: ["bad", `401 — REJECTED ${stamp(r.last_error?.at)}`],
    NO_NETWORK: ["hold", "NO NETWORK"],
  })[r.status];
  const cxActs = st => ({
    SYNCED: [["Refresh", "refresh"], ["Disconnect", "disconnect"]],
    REJECTED: [["Reconnect", "auth"], ["Disable models", "disable-all"]],
    NO_NETWORK: [],
  })[st] || [];

  const orRow = cxRows.find(r => r.id === "openrouter") || { status: "NOT_CONNECTED" };
  const falRow = cxRows.find(r => r.id === "fal") || { status: "NOT_CONNECTED" };
  const credRows = [
    { key: "openrouter", tile: "ORT", name: "OpenRouter",
      connected: orRow.status !== "NOT_CONNECTED",
      account: "https://openrouter.ai/settings/keys",
      facts: (orRow.identity ? `${esc(orRow.identity)} · ` : "")
        + "SCOPED KEY",
      state: cxState(orRow), actions: cxActs(orRow.status) },
    { key: "openai", tile: "OAI", icon: "openai", name: "OpenAI",
      connected: !!engAll.openai?.configured,
      account: "https://platform.openai.com/api-keys",
      facts: esc([settings.openai_api_key_hint || settings.openai_env_key_hint,
        (n => n && `${n} IMAGE MODEL${n === 1 ? "" : "S"}`)(Object.keys(settings.providers)
          .filter(v => v === "openai" || v.startsWith("openai:")).length)].filter(Boolean).join(" · ")),
      state: keyState("openai"), actions: keyActs("openai") },
    { key: "gemini", tile: "GGL", icon: "gemini-color", name: "Google Gemini",
      connected: !!engAll.gemini?.configured,
      account: "https://aistudio.google.com/apikey",
      facts: esc(settings.gemini_api_key_hint || ""),
      state: keyState("gemini"), actions: keyActs("gemini") },
    { key: "anthropic", tile: "ANT", icon: "claude-color", name: "Anthropic Claude",
      connected: !!settings.anthropic_api_key_set,
      account: "https://console.anthropic.com/settings/keys",
      facts: esc(settings.anthropic_api_key_hint || ""),
      state: keyState("anthropic"), actions: keyActs("anthropic") },
    { key: "fal", tile: "FAL", name: "fal.ai",
      connected: falRow.status !== "NOT_CONNECTED",
      account: "https://fal.ai/dashboard/keys",
      facts: esc(falRow.key_hint || ""),
      state: cxState(falRow), actions: cxActs(falRow.status) },
    { key: "custom", tile: "+", name: "Your own endpoints", custom: true,
      facts: "ADD ANY API KEY", actions: [["Add model", "add-custom"]] },
  ];

  $("#cred-list").innerHTML = credRows.map(r => {
    // P3 — a third-party service rides its real brand icon; Courier
    // initials are the stated fallback (and ORT stands: no dark mark).
    const tileHtml = r.custom
      ? `<span class="cred-tile plus">+</span>`
      : r.icon
        ? `<span class="cred-tile"><img class="prov-ico" src="/provider-icons/${r.icon}.png" alt="" onerror="this.parentNode.textContent='${esc(r.tile)}'"></span>`
        : `<span class="cred-tile">${esc(r.tile)}</span>`;
    /* A row whose key IS on disk but which this process is refusing to
       look at must not offer Authenticate. The dev loop blanks stored
       credentials so a mis-click cannot spend, and it does it by making
       the process unable to see them rather than by editing the file —
       so this row rendered exactly like an install with no key, and the
       user added theirs again and again (2026-09-01: "my api key is not
       saving. If I add the key and save it — everything still says NO
       ENGINE"). It was saving every time. */
    const supp = (engAll[r.key] || {}).suppressed;
    if (supp && !r.connected && !r.custom) return `
    <div class="cred-row bare" data-cred="${esc(r.key)}">
      ${tileHtml}
      <span class="cred-id"><span class="cred-name">${esc(r.name)}</span></span>
      <span class="cred-state">${mark("hold")}<span class="cred-stat mono"
        >KEY SAVED &mdash; HIDDEN BY THIS DEV SESSION</span></span>
      <span class="cred-acts"><span class="cred-fix mono"
        >RESTART WITH <b>.\\dev.bat --keys</b></span></span>
    </div>
    <div class="cred-expand hidden" data-expand="${esc(r.key)}"></div>`;
    if (!r.connected && !r.custom) return `
    <div class="cred-row bare" data-cred="${esc(r.key)}">
      ${tileHtml}
      <span class="cred-id"><span class="cred-name">${esc(r.name)}</span></span>
      <span class="cred-state"></span>
      <span class="cred-acts"><button class="ghost" data-act="auth">Authenticate</button></span>
    </div>
    <div class="cred-expand hidden" data-expand="${esc(r.key)}"></div>`;
    const chips = r.custom ? customs.map(e =>
      `<button class="cchip" data-cid="${esc(e.id)}">${esc((e.label || e.id).toUpperCase().slice(0, 14))}</button>`).join(" ") : "";
    return `
    <div class="cred-row" data-cred="${esc(r.key)}">
      ${tileHtml}
      <span class="cred-id">
        <span class="cred-name">${esc(r.name)}</span>
        ${r.facts || chips ? `<span class="cred-meta">${r.facts}${chips ? " " + chips : ""}</span>` : ""}
      </span>
      <span class="cred-state">${r.state ? mark(r.state[0]) + esc(r.state[1]) : ""}</span>
      <span class="cred-acts">${r.account ? `<a class="text-act" href="${esc(r.account)}" target="_blank" rel="noopener" title="Open this provider's account — manage the key, usage and billing">Account ↗</a>` : ""}${(r.actions || []).map(([l, a]) =>
        `<button class="text-act" data-act="${esc(a)}">${esc(l)}</button>`).join(" ")}</span>
    </div>
    <div class="cred-expand hidden" data-expand="${esc(r.key)}"></div>`;
  }).join("");
  $$("#cred-list .cred-row").forEach(row => {
    const key = row.dataset.cred;
    $$("button[data-act]", row).forEach(btn => {
      btn.onclick = () => credAction(key, btn.dataset.act, row);
    });
    $$("button.cchip", row).forEach(ch => {
      ch.onclick = () => expandCustomChip(ch.dataset.cid, row);
    });
  });

  async function credAction(key, act, row) {
    if (act === "auth" || act === "replace") {
      // One grammar for every credential: OpenRouter's true OAuth goes
      // straight to their authorisation page; everyone else gets the
      // connector-grammar Authenticate modal.
      if (key === "openrouter") {
        try {
          const { url } = await api("/api/connectors/openrouter/auth");
          location.href = url;
        } catch (err) { toast(err.message, true); }
      } else authModal(key);
    } else if (act === "disconnect-key") {
      const field = { openai: "openai_api_key", gemini: "gemini_api_key",
                      anthropic: "anthropic_api_key" }[key];
      if (!field || !(await askConfirm(`Disconnect ${key}`,
        "The key is deleted from settings.json on this machine. Work it generated keeps its records.",
        "Disconnect", true))) return;
      try { await api("/api/settings", { method: "POST", json: { [field]: "" } }); }
      catch (err) { toast(err.message, true); }
      renderSettings();
    } else if (act === "add-custom") {
      addCustomEngineModal();
    } else if (act === "refresh") {
      try {
        const r = await api(`/api/connectors/${key}/refresh`, { method: "POST" });
        toast(`${r.label}: ${r.model_count} models synced.`);
      } catch (err) { toast(err.message, true); }
      renderSettings();
    } else if (act === "disconnect") {
      if (!(await askConfirm(`Disconnect ${key}`,
        "The credential is forgotten. Your synced catalog and enabled models are kept — they render again when you reconnect.",
        "Disconnect", true))) return;
      try { await api(`/api/connectors/${key}/disconnect`, { method: "POST" }); }
      catch (err) { toast(err.message, true); }
      renderSettings();
    } else if (act === "disable-all") {
      const mine = catalogAll.filter(m => m.connector === key && m.enabled);
      for (const m of mine) {
        try { await api("/api/connectors/enable", { method: "POST", json: { id: m.id, on: false } }); }
        catch { /* stated on rerender */ }
      }
      toast(`${mine.length} model${mine.length === 1 ? "" : "s"} disabled for now.`);
      renderSettings();
    }
  }

  // SETTINGS_CONTROL_PANEL P1 — the catalog is one line of counts. The
  // stat tiles were furniture; the counts are the required information.
  // A deprecated-but-enabled count is a failing state and stays, in
  // --bad, only when it is nonzero.
  const lastSync = cxRows.map(r => r.last_sync).filter(Boolean).sort().pop();
  const ago = t => {
    const m = Math.max(1, Math.round((Date.now() - Date.parse(t)) / 60000));
    if (m < 60) return `${m} MIN AGO`;
    const h = Math.round(m / 60);
    return h < 48 ? `${h} H AGO` : `${Math.round(h / 24)} D AGO`;
  };
  $("#models-facts").innerHTML =
    `${cxStats.enabled || 0} ENABLED · ${cxStats.total || 0} IN CATALOG · `
    + (lastSync ? `SYNCED ${esc(ago(lastSync))}` : "NO CATALOG SYNCED")
    + (cxStats.deprecated_enabled
      ? ` · <span class="m-bad">${cxStats.deprecated_enabled} ENABLED BUT DEPRECATED UPSTREAM</span>`
      : "");
  const catBtn = $("#open-catalog");
  if (cxStats.total) {
    catBtn.classList.remove("hidden");
    catBtn.onclick = () => renderCatalogBrowser();
  }

  // C5 — the model browser: grouped by what they can do, not by who
  // sells them. Reference capability is the product's first hard filter,
  // so it is the first thing the layout expresses. C6 — imagery is the
  // typographic tile plus the witnessed test frame, never vendor samples.
  const DEVTILES = { "openai": "OAI", "google": "GGL", "black forest labs": "BFL",
    "bytedance": "BDN", "ideogram": "IDG", "recraft": "RCF", "stability": "STB",
    "higgsfield": "HGS", "qwen": "QWN", "krea": "KRA", "microsoft": "MSF",
    "x-ai": "XAI", "xai": "XAI", "nvidia": "NVD", "hidream": "HDR" };
  const devTile = d => DEVTILES[(d || "").toLowerCase()]
    || ((d || "").split(/[\s-]+/).filter(Boolean).map(w => w[0]).join("").slice(0, 3).toUpperCase() || "???");
  // P3 (SETTINGS_CONTROL_PANEL) — wherever a third-party service appears
  // it rides its real brand icon; Courier initials are the stated
  // fallback for developers with no dark mark in the local set.
  const PROV_ICONS = { openai: "openai", google: "gemini-color",
    anthropic: "claude-color", qwen: "qwen-color", "x-ai": "xai", xai: "xai",
    nvidia: "nvidia-color", meta: "meta-color", deepseek: "deepseek-color",
    mistral: "mistral-color", moonshot: "moonshot", minimax: "minimax-color",
    cohere: "cohere-color", perplexity: "perplexity-color",
    nousresearch: "nousresearch", "liquid ai": "liquid", amazon: "aws-color" };
  const devTileHtml = d => {
    const ico = PROV_ICONS[(d || "").toLowerCase()];
    return ico
      ? `<img class="prov-ico" src="/provider-icons/${ico}.png" alt="" onerror="this.parentNode.textContent='${esc(devTile(d))}'">`
      : esc(devTile(d));
  };
  const badges = m => {
    const b = [];
    if (m.status !== "active") b.push(`<span class="cbadge bad">DEPRECATED UPSTREAM</span>`);
    if (!m.supported) b.push(`<span class="cbadge dhold">UNSUPPORTED SHAPE</span>`);
    if (m.supported && m.status === "active") {
      b.push(m.refs ? `<span class="cbadge ok">REFS ≤${m.max_refs}</span>`
                    : `<span class="cbadge hold">NO REFERENCES</span>`);
      if ((m.max_px || 0) >= 3840) b.push(`<span class="cbadge dim">4K NATIVE</span>`);
      else if (m.max_px) b.push(`<span class="cbadge accent">${m.max_px >= 2048 ? "2K" : "1K"} MAX</span>`);
      if (m.price_per_image) b.push(`<span class="cbadge dim">$${esc(m.price_per_image)}/IMG</span>`);
      else b.push(`<span class="cbadge dline">NO PRICE</span>`);
    }
    return b.join("");
  };
  const catState = uiGet("catalogFilters", null) || { q: "", refs: true, fourk: false, priced: false };

  function renderCatalogBrowser() {
    const host = $("#catalog-host");
    const f = catState;
    const hits = catalogAll.filter(m =>
      (!f.refs || m.refs)
      && (!f.fourk || (m.max_px || 0) >= 3840)
      && (!f.priced || m.price_per_image)
      && (!f.q || `${m.label} ${m.developer} ${m.provider_model_id}`.toLowerCase().includes(f.q.toLowerCase())));
    const groups = [
      ["ANCHORS REFERENCES", hits.filter(m => m.refs)],
      ["STYLE STUDIES ONLY", hits.filter(m => !m.refs)],
    ];
    const row = m => `
      <div class="cat-row${m.status !== "active" && m.enabled ? " dep-on" : ""}${!m.supported ? " unsup" : ""}">
        ${m.preview
          ? `<img class="cat-thumb" src="${esc(m.preview)}" alt="" title="Witnessed test frame — rendered through your key">`
          : m.enabled && m.supported
            ? `<button class="cred-tile cat-prevbtn" data-prev="${esc(m.id)}" title="Render a test frame — ${m.price_per_image ? `~$${esc(m.price_per_image)}` : "engine rate"}, billed to your key">${devTileHtml(m.developer)}</button>`
            : `<span class="cred-tile">${devTileHtml(m.developer)}</span>`}
        <span class="cat-id">
          <span class="cat-name">${esc(m.label)}</span>
          <span class="cat-meta">${esc((m.developer || "").toUpperCase())} · VIA ${esc(m.connector.toUpperCase())} · ${esc(m.provider_model_id)}${!m.supported ? " · PARAMETER SHAPE NOT YET MAPPED" : ""}</span>
        </span>
        <span class="cat-badges">${badges(m)}</span>
        <span class="cat-enable">${!m.supported
          ? `<span class="cat-noten">NOT ENABLEABLE</span>`
          : `<button class="cat-en${m.enabled ? " on" : ""}" data-mid="${esc(m.id)}">${m.enabled ? "✓ ENABLED" : "ENABLE"}</button>`}</span>
      </div>`;
    host.innerHTML = `
      <div class="cat-wrap">
        <div class="cat-bar">
          <input id="cat-q" placeholder="Search ${cxStats.total} models…" value="${esc(f.q)}">
          <label class="cat-f${f.refs ? " on" : ""}"><input type="checkbox" id="cat-refs"${f.refs ? " checked" : ""}> Anchors references</label>
          <label class="cat-f${f.fourk ? " on" : ""}"><input type="checkbox" id="cat-4k"${f.fourk ? " checked" : ""}> 4K native only</label>
          <label class="cat-f${f.priced ? " on" : ""}"><input type="checkbox" id="cat-pr"${f.priced ? " checked" : ""}> Price published</label>
          <span class="cat-showing">SHOWING ${hits.length}</span>
          <button class="text-act" id="cat-close">Close</button>
        </div>
        ${groups.map(([title, rows]) => rows.length ? `
          <div class="cat-group-head"><span class="cat-group-title">${title}</span></div>
          ${rows.map(row).join("")}` : "").join("")}
        ${!hits.length ? `<p class="mini mono" style="padding:16px 4px">NO MATCH IN ${cxStats.total} MODELS</p>` : ""}
      </div>`;
    $("#cat-q").oninput = e => {
      f.q = e.target.value; uiSet("catalogFilters", f); renderCatalogBrowser();
      const q = $("#cat-q"); q.focus(); q.setSelectionRange(q.value.length, q.value.length);
    };
    $("#cat-refs").onchange = e => { f.refs = e.target.checked; uiSet("catalogFilters", f); renderCatalogBrowser(); };
    $("#cat-4k").onchange = e => { f.fourk = e.target.checked; uiSet("catalogFilters", f); renderCatalogBrowser(); };
    $("#cat-pr").onchange = e => { f.priced = e.target.checked; uiSet("catalogFilters", f); renderCatalogBrowser(); };
    $("#cat-close").onclick = () => { $("#catalog-host").innerHTML = ""; };
    $$(".cat-prevbtn", host).forEach(btn => {
      btn.onclick = async () => {
        const m = catalogAll.find(x => x.id === btn.dataset.prev);
        const cost = m.price_per_image ? `~$${m.price_per_image}` : "the engine's rate";
        if (!(await askConfirm(`Render a test frame with ${m.label}`,
          `One standardised prompt through your own key (${cost} — billed to you). The result becomes this model's preview.`,
          "Render"))) return;
        btn.textContent = "…";
        btn.disabled = true;
        try {
          const r = await api("/api/connectors/preview", { method: "POST", json: { id: m.id } });
          m.preview = r.preview;
          toast(`${m.label}: test frame rendered`);
        } catch (err) { toast(err.message, true); }
        renderCatalogBrowser();
      };
    });
    $$(".cat-en", host).forEach(btn => {
      btn.onclick = async () => {
        const m = catalogAll.find(x => x.id === btn.dataset.mid);
        try {
          await api("/api/connectors/enable", { method: "POST",
            json: { id: m.id, on: !m.enabled } });
          m.enabled = !m.enabled;
          const st = await api("/api/connectors");
          cxStats = st.stats;
          toast(m.enabled ? `${m.label} enabled` : `${m.label} disabled`);
        } catch (err) { toast(err.message, true); }
        renderCatalogBrowser();
      };
    });
  }

  function expandCustomChip(cid, row) {
    const e = customs.find(x => x.id === cid);
    if (!e) return;
    const box = $(`.cred-expand[data-expand="custom"]`);
    box.classList.remove("hidden");
    const t = engAll[`custom:${cid}`]?.last_test;
    box.innerHTML = `
      <div class="cred-form">
        <p class="cred-form-kicker">${esc((e.label || e.id).toUpperCase())} — YOUR ENDPOINT</p>
        <p class="mini">${esc(e.model)} · ${esc(e.base_url)} · key ${esc(e.key_hint)}${
          e.prompt_limit ? ` · PROMPTS UP TO ${e.prompt_limit.toLocaleString()} CHARACTERS`
                         : " · NO STATED PROMPT LIMIT"}${
          t ? ` · LAST TEST ${t.ok ? "PASS" : "FAIL"} ${esc(stamp(t.at))}` : ""}</p>
        <div class="row" style="margin-top:8px">
          <button class="ghost" data-f="t">Test</button>
          <button class="danger" data-f="d">Remove</button>
          <button class="ghost" data-f="x">Close</button>
        </div>
      </div>`;
    $("[data-f=t]", box).onclick = async () => {
      try {
        const r = await api("/api/settings/test", { method: "POST", json: { provider: `custom:${cid}` } });
        toast(`${cid} connection OK — ${r.model}`);
      } catch (err) { toast(err.message, true); }
      renderSettings();
    };
    $("[data-f=d]", box).onclick = async () => {
      if (!(await askConfirm(`Remove engine ${cid}`,
        "Its key is deleted from settings and it leaves every Model dropdown. Candidates it generated keep their records.",
        "Remove", true))) return;
      try {
        await api(`/api/settings/engines/${encodeURIComponent(cid)}`, { method: "DELETE" });
        toast(`${cid} removed.`);
      } catch (err) { toast(err.message, true); }
      renderSettings();
    };
    $("[data-f=x]", box).onclick = () => box.classList.add("hidden");
  }

  }  // end steady-state wiring (F1)

  // Debug tools (user request 2026-08-03): the mock engine and page-text
  // edit mode. Both state exactly what they are; neither touches canon.
  const mockBox = $("#dbg-mock");
  if (mockBox) {
    mockBox.checked = !!settings.engines?.mock?.configured;
    const mockState = () => {
      $("#dbg-mock-state").textContent = mockBox.checked
        ? "ON" : "";
    };
    mockState();
    mockBox.onchange = async () => {
      try {
        await api("/api/settings", { method: "POST",
                                     json: { debug_mock: mockBox.checked } });
        mockState();
        toast(mockBox.checked ? "Mock engine on" : "Mock engine off");
      } catch (err) { mockBox.checked = !mockBox.checked; toast(err.message, true); }
    };
    /* Preview the read (owner tools only). The parse half needs no engine
       — it is the same GET /api/screenplay/digest the real read walks — so
       the animation and the copy can be checked without spending anything.
       It stops where the model would take over rather than faking that
       phase, because a preview that invented the model's half would be a
       lie told by the one surface built to avoid telling them. */
    const rp = $("#dbg-read-preview");
    if (rp) rp.onclick = async () => {
      const st = $("#dbg-read-state");
      const d = await api("/api/screenplay/digest").catch(() => null);
      if (!d || !d.available || !d.scenes.length) {
        st.textContent = "NO SCREENPLAY PARSED";
        return;
      }
      st.textContent = "";
      showView("screenplay");
      setTimeout(() => theRead.begin("preview — no model called", true), 400);
    };
    const te = $("#dbg-textedit");
    te.checked = textEditMode();
    te.onchange = () => {
      localStorage.setItem("sbTextEdit", te.checked ? "1" : "0");
      updateTextEditChip();
      toast(te.checked ? "Text edit mode on" : "Text edit mode off");
    };
    const count = () => {
      const n = Object.keys(_textOverrides).length;
      $("#dbg-text-count").textContent =
        n ? `${n} REWRITE${n > 1 ? "S" : ""} ACTIVE` : "NO REWRITES YET";
    };
    count();
    // Publishing is what makes an edit real for anyone but this install
    // (user 2026-08-23). The local file is a scratchpad — never in
    // backups, wiped by a volume replacement — so a rewrite that is not
    // published reaches nobody, and the button says which of the two
    // outcomes happened rather than reporting success either way.
    $("#dbg-text-publish").onclick = async () => {
      try {
        const r = await api("/api/debug/text-overrides/publish", { method: "POST" });
        if (r.published) {
          toast(`${r.count} edit(s) written to source`);
        } else {
          // Not a failure: it is the honest answer on a hosted studio, and
          // the payload is what someone commits by hand.
          await promptOverlay(
            "Publish needs a commit — this install cannot write its own source",
            JSON.stringify(r.overrides, null, 2),
            "SAVE AS app/content/ui_text.json, COMMIT, DEPLOY");
        }
      } catch (err) { toast(err.message, true); }
    };

    $("#dbg-text-clear").onclick = async () => {
      if (!(await askConfirm("Clear all text edits",
          "Every rewritten string on this install returns to its original text.",
          "Clear edits", true))) return;
      try {
        await api("/api/debug/text-overrides", { method: "DELETE" });
        _textOverrides = {};
        count();
        toast("Text edits cleared");
        showView("settings");
      } catch (err) { toast(err.message, true); }
    };
  }
}


/* ----------------------------------------------------------- setup wizard */


/* The swatch viewer and its helpers live at MODULE scope (2026-08-08):
   the Reference page consolidates the same swatches into the same ramps,
   and one viewer serving both pages is the standing contract. The two
   page-specific facts ride opts: `refresh` (which view to re-render) and
   `onRescan` (absent where no engine picker exists — the Rescan act only
   renders where its precondition is met). */
    const swBlock = (hex, pair) => pair
      ? `<span class="sw-pair"><i style="background:${esc(hex)}"></i><i style="background:${esc(pair)}"></i></span>`
      : `<span class="sw-tile" style="background:${esc(hex)}"></span>`;

    // Repaint every element that shows this reference — a colour appears
    // in the strip ramp and, while it is open, in the viewer too.
    const paintSwatch = (refId, hex, pair) => {
      $$(`[data-ref="${CSS.escape(refId)}"]`).forEach(el => {
        if (el.tagName === "I" && el.parentElement.classList.contains("sw-ramp")) {
          el.setAttribute("style", `flex:${el.style.flex || 1};`
            + bandStyle({ hex, pair_hex: pair }));
        }
      });
      $$(`.sv-row[data-ref="${CSS.escape(refId)}"]`).forEach(row => {
        $(".sv-chip", row).outerHTML =
          `<span class="sv-chip">${swBlock(hex, pair)}</span>`;
        $(".sv-hex", row).textContent = hex + (pair ? " · " + pair : "");
        row.dataset.hex = hex;
        row.dataset.pair = pair || "";
      });
    };

    // D8 still holds: a verdict is a per-reference status record with a
    // reason. The group bar and the viewer footer run those records in
    // sequence — they are not a new kind of verdict.
    const verdictFor = (refId, status) =>
      api(`/api/references/${refId}/status`, { method: "POST",
        json: { status, reason: status === "REJECTED"
          ? "swatch proposal rejected in review" : "" } });

    /* ONE statement of what a swatch IS — a name, a colour, and an
       optional value-key pair — shared by adding one and editing one.
       They were two forms: this modal, and an inline row in the palette
       column that could not state a pair at all and left a filled colour
       chip on screen looking like a swatch nobody had added. */
    const swatchFields = ({ name = "", hex = "", pair = "", editing } = {}) => [
      // A colour whose name no longer describes it is worse than an
      // unnamed one (user 2026-08-22), and a repaint is exactly when
      // the name stops being true.
      { name: "name", label: "Name", value: name,
        placeholder: "e.g. oxide rust", maxlength: 48,
        hint: editing ? "Leave it as it is to keep the current name."
                      : "Optional — the hex names it otherwise." },
      { name: "hex", label: "Color", value: hex, placeholder: "#8A4B2E",
        color: true },
      { name: "pair", label: "Value-key pair", value: pair,
        placeholder: "leave empty for one flat color", color: true,
        hint: "The same hue at the opposite value key — renders as two halves." },
    ];

    const recolorSwatch = async (refId, hex, pair, swName = "",
                                refresh = () => {}) => {
      const vals = await modal({
        title: "Edit this swatch",
        body: "Edits the swatch where it stands — it keeps its id, its design "
          + "language and its place in this review.",
        fields: swatchFields({ name: swName, hex, pair: pair || "",
                               editing: true }),
        confirmLabel: "Save swatch",   // not "Repaint" — it renames too
      });
      if (vals === null) return null;
      const rec = await api(`/api/references/${refId}/swatch`,
        { method: "POST", json: { hex: vals.hex, pair_hex: vals.pair,
                                  name: (vals.name || "").trim() } });
      paintSwatch(refId, rec.hex, rec.pair_hex);
      toast(`${refId} is now ${(vals.name || "").trim() || rec.hex} ${rec.hex}.`);
      refresh();
      return rec;
    };

    // ---- the swatch viewer -------------------------------------------
    // Opened from a ramp; holds every per-colour fact and verb. `group` is
    // live — the viewer mutates it and the caller re-renders from it, so
    // the strip and the viewer never disagree about what is left.
    // The viewer takes a LIST of groups: one for a ramp click, all of them
    // for Review all. `approved` swaps the verbs — Approve is meaningless
    // on a swatch that already is, and Reject there means demote out of
    // canon (which is NOT the row's ×: that deletes the reference).
    const openSwatchViewer = (groups, opts = {}) => {
      const { focusRef = null, onChange = () => {}, approved = false,
              refresh = () => {}, onRescan = null } = opts;
      const many = groups.length > 1;
      const count = () => groups.reduce((n, g) => n + g.swatches.length, 0);
      const groupOf = refId => groups.find(g =>
        g.swatches.some(sw => sw.ref_id === refId));

      const rows = g => rampOrder(g.swatches).map(sw => `
        <div class="sv-row${sw.hero ? " is-hero" : ""}" data-ref="${esc(sw.ref_id)}"
             data-hex="${esc(sw.hex)}" data-pair="${esc(sw.pair_hex || "")}"
             data-name="${esc(sw.name || "")}">
          <span class="sv-chip">${swBlock(sw.hex, sw.pair_hex)}</span>
          <span class="sv-id">
            <span class="sv-name">${esc(sw.name)}${
              sw.hero ? '<span class="sw-hero">HERO</span>' : ""}</span>
            <span class="sv-hex mono">${esc(sw.hex)}${
              sw.pair_hex ? " · " + esc(sw.pair_hex) : ""}</span>
            ${sw.cite ? `<span class="sv-cite">&ldquo;${esc(sw.cite)}&rdquo;</span>` : ""}
          </span>
          <span class="sv-acts">
            <button class="text-act" data-f="rc">Edit</button>
            <button class="text-act" data-f="rj"${approved
              ? ' title="Demote out of canon — a status record with a reason, not a deletion"'
              : ' title="Drop this colour from the palette — the rest approve together"'
              }>Reject</button>
          </span>
        </div>`).join("");

      const section = g => {
        const hero = g.swatches.find(sw => sw.hero);
        return `<div class="sv-group">
          ${many ? `<p class="sw-ramp-label sv-grouphead">
            <span class="lang">${esc(g.language.toUpperCase())}</span>
            <span class="n">${g.swatches.length}</span>
            <span class="hero${hero ? "" : " open"}">${
              hero ? `HERO ${esc(hero.hex)}` : "OPEN"}</span></p>` : ""}
          <div class="sv-rampwrap">
            <div class="sw-ramp sv-ramp">${rampOrder(g.swatches).map(sw =>
              `<i data-ref="${esc(sw.ref_id)}" class="${sw.hero ? "is-hero" : ""}"
                  style="flex:${sw.hero ? 2 : 1};${bandStyle(sw)}"
                  title="Make this the hero"></i>`).join("")}</div>
            ${many ? "" : '<p class="sv-note mono">HERO — THE COLOR SPLASHED THROUGH THIS FACTION\u2019S SETS, COSTUMES AND PROPS</p>'}
          </div>
          <div class="sv-rows">${rows(g)}</div>
        </div>`;
      };

      const draw = () => {
        const n = count();
        const state = approved ? "APPROVED" : "PROPOSED, NOT CANON";
        return `<div class="sv${many ? " sv-many" : ""}">
          <div class="sv-head">
            <span class="sv-title">${esc(many
              ? `${groups.length} design languages` : groups[0].language)}</span>
            <span class="sv-sub mono">${n} SWATCH${n === 1 ? "" : "ES"} · ${state}</span>
            ${many || !onRescan ? "" : `<button class="text-act sv-rescan" data-f="rescan"
              title="Ask for the colors this design language is still missing">Rescan this language</button>`}
            <button class="sv-x" data-f="x" title="Close">&times;</button>
          </div>
          ${many ? '<p class="sv-note mono sv-note-top">HERO — THE COLOR SPLASHED THROUGH THAT FACTION\u2019S SETS, COSTUMES AND PROPS</p>' : ""}
          <div class="sv-body">${groups.map(section).join("")}</div>
          <div class="sv-foot">
            ${approved ? "" : `<button class="primary" data-f="ap-all">${
              many ? `Approve all ${groups.length} palettes` : "Approve palette"}</button>
            <button class="text-act" data-f="rj-all">${
              many ? `Reject all ${n}` : "Reject the group"}</button>`}
            <span class="sv-footnote mono">A LANGUAGE'S SWATCHES APPROVE AS ONE PALETTE</span>
            ${approved && !many ? `<button class="text-act sv-remove" data-f="rm-group"
              title="Delete these references for good — the ramp row no longer carries this act">Remove group</button>` : ""}
          </div>
        </div>`;
      };

      return modal({
        custom: draw(),
        mount: (ov, done) => {
          const wire = () => {
            const drop = refId => {
              const g = groupOf(refId);
              if (g) g.swatches = g.swatches.filter(s => s.ref_id !== refId);
              for (let k = groups.length - 1; k >= 0; k--) {
                if (!groups[k].swatches.length) groups.splice(k, 1);
              }
              onChange();
              if (!count()) return done(null);
              // A rejected hero leaves the group OPEN — the user chooses a
              // hero, the app never guesses one after the fact.
              $(".sv", ov).outerHTML = draw();
              wire();
            };
            $("[data-f=x]", ov).onclick = () => done(null);
            $$(".sv-ramp i", ov).forEach(b => b.onclick = async () => {
              const refId = b.dataset.ref;
              const g = groupOf(refId);
              if (!g || g.swatches.find(s => s.ref_id === refId)?.hero) return;
              try {
                await api(`/api/references/${refId}/hero`, { method: "POST" });
              } catch (err) { return toast(err.message, true); }
              // Single-valued within its OWN language only — the server
              // clears the rest of that language, never another's.
              g.swatches.forEach(s => { s.hero = s.ref_id === refId; });
              onChange();
              $(".sv", ov).outerHTML = draw();
              wire();
              refresh();
            });
            $$(".sv-row", ov).forEach(row => {
              const refId = row.dataset.ref;
              $("[data-f=rc]", row).onclick = async () => {
                try {
                  const rec = await recolorSwatch(refId, row.dataset.hex,
                    row.dataset.pair, row.dataset.name, refresh);
                  if (!rec) return;
                  const sw = groupOf(refId)?.swatches.find(s => s.ref_id === refId);
                  if (sw) {
                    sw.hex = rec.hex; sw.pair_hex = rec.pair_hex;
                    if (rec.name) sw.name = rec.name;
                  }
                  onChange();
                } catch (err) { toast(err.message, true); }
              };
              $("[data-f=rj]", row).onclick = async () => {
                try { await verdictFor(refId, "REJECTED"); drop(refId); }
                catch (err) { toast(err.message, true); }
              };
            });
            const sweepAll = async status => {
              for (const g of [...groups]) {
                for (const sw of [...g.swatches]) {
                  try { await verdictFor(sw.ref_id, status); }
                  catch (err) { toast(err.message, true); break; }
                  g.swatches = g.swatches.filter(s => s.ref_id !== sw.ref_id);
                }
              }
              if (status === "APPROVED") refresh();
              onChange();
              done(null);
            };
            // R4 — a destructive act is only offered where its object can
            // be read in full. The ramp row lost its ×; this is the only
            // place the whole group is visible at once.
            const rmBtn = $("[data-f=rm-group]", ov);
            if (rmBtn) rmBtn.onclick = async () => {
              const ids = groups[0].swatches.map(sw => sw.ref_id);
              if (!(await askConfirm(`Remove ${ids.length} reference${
                ids.length === 1 ? "" : "s"}?`,
                `Every swatch in ${groups[0].language} is deleted from the reference `
                + "library and from future generations. Each removal is logged. "
                + "This cannot be undone.", `Remove ${ids.length}`, true))) return;
              try {
                for (const id of ids) await api(`/api/references/${id}`, { method: "DELETE" });
                toast(`${ids.length} references removed.`);
              } catch (err) { return toast(err.message, true); }
              onChange();
              done(null);
            };
            const rescanBtn = $("[data-f=rescan]", ov);
            if (rescanBtn) rescanBtn.onclick = async () => {
              const lang = groups[0].language;
              let r;
              try {
                r = await onRescan(lang, $(".sv-foot", ov));
              } catch (err) { return toast(err.message, true); }
              if (!r) return;
              const found = r.groups.reduce((t, g) => t + g.swatches.length, 0);
              toast(found
                ? `${found} more proposed for ${lang}`
                : "Nothing more found");
              onChange();
              done(null);
            };
            const apAll = $("[data-f=ap-all]", ov);
            if (apAll) apAll.onclick = () => sweepAll("APPROVED");
            const rjAll = $("[data-f=rj-all]", ov);
            if (rjAll) rjAll.onclick = () => sweepAll("REJECTED");
          };
          wire();
          if (focusRef) {
            const row = $(`.sv-row[data-ref="${CSS.escape(focusRef)}"]`, ov);
            if (row) {
              row.classList.add("is-focus");
              row.scrollIntoView({ block: "nearest" });
            }
          }
        },
      });
    };


/* Process World Visualization (user 2026-10-04). The upload's click is the
   consent: the read, then the Art Direction Bible, then small thumbnails
   of every design language, environment and character, all server-side
   (app/world_build.py). This line stands beside every button that starts
   it, so the cost of the click is read before it is made. */
const WORLD_CONSENT = "Can take up to an hour";


/* ------------------------------------------------------------- references */

// Role → shelf mapping: STYLE rides on every render; SCENES ride when a
// board covers their scene; SUBJECTS ride when their subject is on a panel.
const STYLE_HEADS = ["WORLD_TEXTURE", "COLOR_PALETTE", "CINEMATOGRAPHY_STYLE",
                     "BOARD_RENDERING_STYLE", "BOARD_LAYOUT_STYLE"];
const SCENE_HEADS = ["SCENE_REFERENCE", "LOCATION_GEOMETRY"];
const bucketOfRef = r => STYLE_HEADS.includes(roleHead(r.role)) ? "STYLE"
  : SCENE_HEADS.includes(roleHead(r.role)) ? "SCENE" : "SUBJECT";

// One ref-card, used by every shelf (anatomy per mock 4c).
/* E0 (RULE_PASS_2 E, ruled 2026-08-18): both rows drew with an em-dash
   and nothing else on every style anchor — two of six text rows saying
   nothing, drawn as structure. Never pad to three: a row with no
   jurisdiction is not drawn, and a plate with neither states it once. */
/* E2: `APPROVED ON SUPPLY` is a different fact from `APPROVED` — a
   captured entry and an authored one must not look identical (B6). */
const statusWord = r => r.status === "APPROVED" && r.status_reason === "ON SUPPLY"
  ? "APPROVED ON SUPPLY" : r.status;

function jurisRows(controls, notControls) {
  const on = (controls || []).filter(Boolean);
  const off = (notControls || []).filter(Boolean);
  if (!on.length && !off.length) {
    return `<div class="juris-none">NO JURISDICTION SET</div>`;
  }
  return (on.length ? `<div class="juris ok">CONTROLS ${esc(on.join(" · "))}</div>` : "")
    + (off.length ? `<div class="juris bad">NOT ${esc(off.join(" · "))}</div>` : "");
}

function buildRefCard(r, lbItems, i) {
  const isAutoAttach = AUTO_ATTACH_HEADS.includes(roleHead(r.role));
  const card = document.createElement("div");
  card.className = `ref-card ${r.status}`;
  const usage = r.status === "REJECTED"
    ? `<div class="juris bad">REJECTED ${esc((r.rejected_at || r.added_at || "").slice(5, 10).replace("-", " "))}${r.status_reason ? ` — ${esc(r.status_reason.toUpperCase())}` : ""}</div>
       <div class="meta">QUARANTINED</div>`
    : isAutoAttach
      ? `<div class="meta">AUTO-ATTACHED · ALL RENDERS</div>`
      : (r.used_in ? `<div class="meta">USED IN ${r.used_in} RENDER${r.used_in > 1 ? "S" : ""}</div>` : "");
  card.innerHTML = `
    <img src="/api/references/${r.id}/image?size=thumb" alt="${esc(r.id)}" loading="lazy">
    <div class="body">
      <div><span class="badge ${r.status}">${statusWord(r)}</span> <b>${esc(r.id)}</b></div>
      <div class="role">${esc(r.role)}</div>
      ${jurisRows(r.controls, r.does_not_control)}
      ${r.notes ? `<div class="meta">${esc(r.notes)}</div>` : ""}
      ${usage}
    </div>
    <div class="actions"></div>`;
  $("img", card).onclick = () => openLightbox(lbItems, i);
  const actions = $(".actions", card);
  if (r.status !== "APPROVED") {
    const b = document.createElement("button");
    b.className = "primary"; b.textContent = "Approve";
    b.onclick = () => setRefStatus(r.id, "APPROVED");
    actions.append(b);
  } else {
    const cr = document.createElement("button");
    cr.className = "ghost"; cr.textContent = "Crop";
    cr.title = "Harvest a region of this image (e.g. one cell of a master board) as a new reference with its own narrow role";
    cr.onclick = () => cropToReference(
      { type: "reference", id: r.id }, `/api/references/${r.id}/image`);
    actions.append(cr);
  }
  // User-caught 2026-08-24: "I cant edit and change Dark Ship refference
  // type." A tester filed a spaceship as CHARACTER_LIKENESS — the role the
  // walkthrough named — and nothing in the app could take it back. The
  // PATCH endpoint existed and no screen had ever called it, so the role
  // chosen at intake was permanent for the life of the reference.
  //
  // Re-scoping is not rejecting. REJECTED is a judgement on the IMAGE, and
  // a misfiled image was never the problem.
  {
    const rs = document.createElement("button");
    rs.className = "text-act"; rs.textContent = "Edit";
    rs.title = "Edit what this image GOVERNS — its role and jurisdiction. "
             + "The picture, its approval and its place in the library are "
             + "untouched.";
    rs.onclick = async () => {
      const res = await roleDialog({
        title: `Edit ${r.id}`,
        body: "The image does not change and its approval stands. What "
            + "changes is the job it does in future renders — a reference "
            + "controls only its own scope, so this is the whole of its "
            + "authority.",
        prefillHead: roleHead(r.role) || "SCENE_REFERENCE",
        prefillTitle: (String(r.role).split("—")[1] || "").trim(),
        confirmLabel: "Change role",
        // Jurisdiction facets belonged to the OLD family — "face, hair,
        // build" makes no sense once this is a vehicle. Shown prefilled
        // rather than silently carried or silently cleared, because both
        // of those are surprises the user finds out about in a render.
        fields: [
          { name: "controls", label: "Controls",
            value: (r.controls || []).join(", "),
            placeholder: "comma-separated — what this image DOES govern" },
          { name: "does_not_control", label: "Does not control",
            value: (r.does_not_control || []).join(", "),
            placeholder: "comma-separated — what it explicitly does not" },
        ],
      });
      if (!res) return;
      const split = v => String(v || "").split(",").map(x => x.trim()).filter(Boolean);
      try {
        await api(`/api/references/${r.id}/rescope`, {
          method: "POST",
          json: { role: res.role, controls: split(res.controls),
                  does_not_control: split(res.does_not_control) },
        });
        toast(`${r.id} now governs ${res.role}.`);
        renderReferences();
      } catch (err) { toast(err.message, true); }
    };
    actions.append(rs);
  }
  if (r.status !== "REJECTED") {
    const b = document.createElement("button");
    b.className = "danger"; b.textContent = "Reject";
    b.onclick = async () => {
      const reason = await askText(`Reject ${r.id}`, "Reason",
        { hint: "recorded on the card and in the rejection history; the file is quarantined from the pipeline — Reinstate undoes it",
          confirmLabel: "Reject", danger: true });
      if (reason !== null) setRefStatus(r.id, "REJECTED", reason);
    };
    actions.append(b);
  } else {
    const b = document.createElement("button");
    b.className = "ghost"; b.textContent = "Reinstate as provisional";
    b.onclick = () => setRefStatus(r.id, "PROVISIONAL");
    actions.append(b);
  }
  const del = document.createElement("button");
  del.className = "danger"; del.textContent = "Delete";
  del.title = "Permanently delete this image and its record — journaled in the approval log";
  del.onclick = async () => {
    if (!(await askConfirm(`Delete ${r.id} forever`,
      `${r.role}\nRemoved from the library and from future generations — past candidates keep their own records. This cannot be undone.`,
      "Delete forever", true))) return;
    try {
      await api(`/api/references/${r.id}`, { method: "DELETE" });
      toast(`${r.id} permanently deleted.`);
      renderReferences();
    } catch (err) { toast(err.message, true); }
  };
  actions.append(del);
  return card;
}

/* ---------------------------------------------- subject cards (the shelf) */

const SUBJECT_ROLE_OF = {
  CHARACTER: "CHARACTER_LIKENESS", VEHICLE: "VEHICLE_GEOMETRY", PROP: "PROP_REFERENCE" };

// Screenplay-read recommendations not yet cast — shared by the SUBJECTS
// shelf and wizard step 4 (casting is a door into the same shelf).
function uncastRecommendations(subjects) {
  const analysis = wizACache();
  const have = new Set(subjects.map(s => s.name.toLowerCase()));
  return (analysis?.subjects || [])
    .filter(r => r.name && !have.has(String(r.name).toLowerCase()));
}

// One subject card, two hosts (SUBJECTS shelf + wizard step 4). Anatomy per
// mock 5a: Courier name · bordered kind badge · CAST badge · editable
// identity text · photo mosaic with a + drop slot · Courier facts line.
function buildSubjectCard(s, refs, onChange, opts = {}) {
  const refById = Object.fromEntries(refs.map(r => [r.id, r]));
  const imgs = (s.ref_ids || []).map(id => refById[id]).filter(Boolean)
    .filter(r => r.status !== "REJECTED");
  const lbItems = imgs.map(r => ({
    src: `/api/references/${r.id}/image`, caption: `${s.name} — ${r.id}` }));
  const role = SUBJECT_ROLE_OF[s.kind] || "REFERENCE";
  const used = imgs.reduce((n, r) => Math.max(n, r.used_in || 0), 0);
  const card = document.createElement("div");
  card.className = "subj-card";
  card.dataset.sid = s.id;
  card.innerHTML = `
    <div class="subj-head">
      <span class="subj-name">${esc(s.name.toUpperCase())}</span>
      <span class="kind-badge">${esc(s.kind)}</span>
      <span class="cast-badge cast">CAST</span>
      <button class="danger" data-f="del" title="Remove this title card (its reference images stay in the library)">×</button>
    </div>
    <div class="subj-identity" data-f="identity" title="Identity text — rides in every prompt this subject appears in. Click to edit.">${
      s.subtitle ? esc(s.subtitle) : `<span class="mini mono">NO IDENTITY TEXT</span>`}</div>
    ${(s.traits || []).length ? `<div class="subj-traits mini">${esc(s.traits.join(" "))}</div>` : ""}
    <div class="subj-imgs" data-f="imgs"><button type="button" class="subj-slot" data-f="add-photos" title="Add reference photos to ${esc(s.name.toUpperCase())} — choose them, look at them, then attach. Each becomes an approved ${esc(role)} — ${esc(s.name.toUpperCase())} reference.">+</button></div>
    <div class="subj-facts">${imgs.length} PHOTO${imgs.length === 1 ? "" : "S"} · ${esc(role)} — ${esc(s.name.toUpperCase())}${
      used ? ` · USED IN ${used} RENDER${used === 1 ? "" : "S"}` : ""}${
      opts.viewLink ? ` · <button type="button" class="text-act" data-f="view">VIEW IN REFERENCE</button>` : ""}</div>`;
  const imgHost = $("[data-f=imgs]", card);
  const slot = $(".subj-slot", card);
  imgs.forEach((r, i) => {
    const wrap = document.createElement("span");
    wrap.className = "subj-img";
    wrap.innerHTML = `<img src="/api/references/${esc(r.id)}/image?size=thumb" loading="lazy" alt="${esc(r.id)}">
      <button title="Permanently delete ${esc(r.id)}">×</button>`;
    $("img", wrap).onclick = () => openLightbox(lbItems, i);
    $("button", wrap).onclick = async () => {
      if (!(await askConfirm(`Delete ${r.id} forever`,
        "This cannot be undone.", "Delete forever", true))) return;
      try {
        await api(`/api/references/${r.id}`, { method: "DELETE" });
        toast(`${r.id} deleted.`);
        onChange?.();
      } catch (err) { toast(err.message, true); }
    };
    imgHost.insertBefore(wrap, slot);
  });
  // The + used to BE a file input, so the OS picker arrived over the app
  // the instant it was touched — the jarring the user photographed
  // (2026-08-16). It opens the same tray casting uses: choose, look at
  // what you chose, then attach.
  $("[data-f=add-photos]", card).onclick = () => photoTrayModal(s, onChange);
  $("[data-f=identity]", card).onclick = async () => {
    const v = await askText(`Identity — ${s.name.toUpperCase()}`, "Identity text",
      { value: s.subtitle || "",
        hint: "one line of who or what this is — it rides in every prompt this subject appears in",
        confirmLabel: "Save" });
    if (v === null || v === (s.subtitle || "")) return;
    try {
      await api(`/api/subjects/${s.id}`, { method: "PUT", json: { subtitle: v } });
      toast(`${s.name} identity updated.`);
      onChange?.();
    } catch (err) { toast(err.message, true); }
  };
  $("[data-f=del]", card).onclick = async () => {
    if (!(await askConfirm(`Remove ${s.name}'s title card`,
      "Its reference images stay in the library.", "Remove card", true))) return;
    try {
      await api(`/api/subjects/${s.id}`, { method: "DELETE" });
      toast(`${s.name} removed.`);
      onChange?.();
    } catch (err) { toast(err.message, true); }
  };
  if (opts.viewLink) $("[data-f=view]", card).onclick = () => showView("references");
  return card;
}

// The unanchored register (canon pass R4, mock au-ref-register): a place
// with no reference has nothing to judge, so it is a ROW in a labelled
// table, not a card with an empty well — a card is for a thing with a
// picture. The register is the SCENES shelf's unfinished business and
// sits beneath its card grid. Locations stay DELIBERATELY not castable:
// subjects ride per panel appearance, places ride per scene coverage.
function buildUnanchoredRegister(locs) {
  const envOf = l => {
    const a = wizACache();
    const hit = (a?.environments || []).find(e =>
      (e.locations || []).some(x =>
        String(x).toUpperCase() === String(l.location).toUpperCase()));
    return hit?.name || "";
  };
  const reg = document.createElement("div");
  reg.className = "loc-register";
  reg.innerHTML = `
    <div class="loc-reg-head">
      <span class="mono loc-reg-label">UNANCHORED · FROM THE SCREENPLAY'S SCENE HEADINGS</span>
    </div>
    <div class="loc-reg-row loc-reg-cols mono">
      <span>PLACE</span><span>SCENES</span><span>ENVIRONMENT</span><span></span>
    </div>
    ${locs.map(l => `
    <div class="loc-reg-row">
      <span class="loc-reg-place">${esc(l.location)}</span>
      <span class="mono">${l.scenes || 0}</span>
      <span class="mono loc-reg-env">${esc(envOf(l).toUpperCase())}</span>
      <span class="loc-reg-act"><button type="button" class="text-act" data-loc="${esc(l.location)}">Add reference</button></span>
    </div>`).join("")}`;
  reg.onclick = e => {
    const b = e.target.closest("[data-loc]");
    if (b) addReferenceDialog({ head: "LOCATION_GEOMETRY", title: b.dataset.loc });
  };
  return reg;
}

/* Casting from OUTSIDE stage 02 (the Reference / Subjects shelf).

   The cast screen lives inside `renderWizard`'s closure, so the id to
   open is left here and picked up when that stage renders. It is
   consumed on read: a reload after casting opens the roster, not a card
   the user has since moved on from. */
let castArriving = null;

async function castSubject(rec) {
  try {
    const made = await api("/api/subjects", { method: "POST", json: {
      name: rec.name, kind: rec.kind || "CHARACTER",
      subtitle: rec.subtitle || "", traits: rec.traits || [],
      description: rec.description || "",
      source: "screenplay analysis" } });
    castArriving = made.id;
    await showView("wizard");
    window.scrollTo({ top: 0 });
    return made;
  } catch (err) { toast(err.message, true); }
}

function buildUncastCard(rec) {
  const card = document.createElement("div");
  card.className = "subj-card uncast";
  card.innerHTML = `
    <div class="subj-head">
      <span class="subj-name">${esc(String(rec.name || "").toUpperCase())}</span>
      <span class="kind-badge">${esc(rec.kind || "CHARACTER")}</span>
      <span class="cast-badge uncast">UNCAST</span>
    </div>
    <div class="subj-identity">${esc(rec.subtitle || "NO CARD YET")}</div>
    <div><button type="button" class="ghost" data-f="cast">Cast this subject</button></div>`;
  // One gesture here too — it casts and opens that subject's own screen
  // on stage 02, which is where its picture is made.
  $("[data-f=cast]", card).onclick = () => castSubject(rec);
  return card;
}

// The photo tray, shared by casting and by an existing card (user
// 2026-08-16: "finish casting modal"). Files are CHOSEN and shown before
// anything uploads, which is the whole difference from a bare file input:
// the picker becomes something you reached for rather than something that
// happened to you, and what it picked is visible before it is written.
//
// `onAttach(files, say)` is the only thing the two callers disagree
// about — casting creates the card first and then attaches; an existing
// card just attaches.
function photoTray(host, { onPicked = null } = {}) {
  host.innerHTML = `<label class="subj-slot" title="Choose photos — nothing uploads yet">+
      <input type="file" accept="image/*" multiple data-f="files" class="hidden">
    </label>`;
  const fileIn = $("[data-f=files]", host);
  let picked = [];
  fileIn.onchange = () => {
    picked = [...fileIn.files];
    $$(".cast-thumb", host).forEach(t => t.remove());
    picked.forEach(f => {
      const img = document.createElement("img");
      img.className = "cast-thumb";
      img.src = URL.createObjectURL(f);
      img.alt = f.name;
      img.title = f.name;
      host.prepend(img);
    });
    onPicked?.(picked);
  };
  return { files: () => picked };
}

async function photoTrayModal(s, onDone) {
  const role = SUBJECT_ROLE_OF[s.kind] || "REFERENCE";
  const ov = document.createElement("div");
  ov.className = "modal-scrim";
  ov.innerHTML = `
    <div class="modal photos-modal" role="dialog" aria-modal="true">
      <div class="modal-title">Add photos — ${esc(s.name.toUpperCase())}</div>
      <p class="hint">Each becomes an approved
        <span class="mono">${esc(role)} — ${esc(s.name.toUpperCase())}</span>
        reference, grouped under this exact name. Choose them here; nothing
        uploads until you attach.</p>
      <div class="cast-thumbs" data-f="thumbs"></div>
      <div class="busy busy-inline" data-f="state" aria-live="polite"></div>
      <div class="modal-actions">
        <button class="ghost" data-f="cancel">Cancel</button>
        <button class="primary" data-f="ok" disabled>Attach</button>
      </div>
    </div>`;
  document.body.append(ov);
  const ok = $("[data-f=ok]", ov), stateEl = $("[data-f=state]", ov);
  const say = (msg, kind = "") => {
    stateEl.className = `busy busy-inline${kind ? " " + kind : ""}`;
    stateEl.innerHTML = kind === "work"
      ? `<span class="spinner"></span><span class="busy-label">${esc(msg)}</span>`
      : `<span class="busy-label">${esc(msg)}</span>`;
  };
  let busy = false;
  const close = () => ov.remove();
  $("[data-f=cancel]", ov).onclick = close;
  ov.addEventListener("mousedown", e => { if (e.target === ov && !busy) close(); });

  const tray = photoTray($("[data-f=thumbs]", ov), {
    onPicked: fs => {
      ok.disabled = !fs.length;
      ok.textContent = fs.length
        ? `Attach ${fs.length} photo${fs.length === 1 ? "" : "s"}` : "Attach";
    },
  });

  ok.onclick = async () => {
    const files = tray.files();
    if (!files.length || busy) return;
    busy = true; ok.disabled = true;
    try {
      for (let i = 0; i < files.length; i++) {
        say(`Attaching photo ${i + 1} of ${files.length}…`, "work");
        const fd = new FormData();
        fd.append("file", files[i]);
        await api(`/api/subjects/${s.id}/reference`, { method: "POST", body: fd });
      }
      toast(`${files.length} reference${files.length === 1 ? "" : "s"} added to ${s.name}.`);
      close();
      onDone?.();
    } catch (err) {
      // Some may already be in. Say so rather than implying none are.
      busy = false; ok.disabled = false;
      say(err.message, "bad");
    }
  };
}

/* THE CASTING MODAL IS RETIRED (2026-09-12).

   It existed because casting used to write the card on click with no
   chance to look at what the read proposed (user, 2026-08-16: "it should
   open in a modal"). CAST_CHARACTER_SCREEN answers that need better: the
   subject's own SCREEN holds the same words with the picture beside
   them, so the modal became a form standing in front of a screen built
   for the same job — asking again for a name, a kind, a role line, a
   profile and traits the read had already proposed.

   User, 2026-09-12: "character cards still open this prior to
   generation. What you just implemented is a replacement."

   Every door now goes through `castInto` (on stage 02) or `castSubject`
   (from the Reference shelf), both of which cast and open that subject's
   screen. `photoTray` survives — `photoTrayModal` is the Attach door. */

// Ask the screenplay something about ONE panel (user 2026-08-16: "a Scan
// Screenplay button that will rescan for information. A modal will pop up
// asking for information to scan for which the AI will use to get better
// info. In that modal, an Open Screenplay button will open the screenplay
// in a new tab").
//
// The ask leads, because a narrow question is the whole point — a second
// full re-draft is what the breakdown already had. Findings come back as a
// proposal: each carries the VERBATIM line it came from, so accepting one
// is reading evidence rather than trusting a model, and nothing changes
// until you accept. Every quote was checked against the text server-side;
// anything the screenplay did not literally say was dropped before it got
// here, and the count of drops is stated rather than hidden.
function scanScreenplayDialog({ specId, panelId, has, accept, acceptBrief = null,
                                brief = "" }) {
  const ov = document.createElement("div");
  ov.className = "modal-scrim sb";
  const back = document.activeElement;
  ov.innerHTML = `
    <div class="modal scan-modal" role="dialog" aria-modal="true" aria-label="Refine with AI">
      <div class="modal-title">Refine ${esc(panelId)} with AI</div>
      <p class="modal-body">Add your notes. The AI rereads the scene and suggests changes for you to accept or skip.</p>
      <textarea data-f="ask" rows="4" aria-label="Your notes" placeholder="Your notes"></textarea>
      <div class="modal-actions">
        <button class="ghost" data-f="open-sp"
          title="Open the screenplay in a new tab to read or copy from it">Open screenplay ↗</button>
        <span style="flex:1"></span>
        <button class="ghost" data-f="cancel">Cancel</button>
        <button class="primary" data-f="go">Get suggestions</button>
      </div>
      <div data-f="busy"></div>
      <div data-f="out"></div>
    </div>`;
  document.body.append(ov);
  const close = () => { document.removeEventListener("keydown", onKey); ov.remove();
    if (back?.isConnected) back.focus({ preventScroll: true }); };
  const onKey = e => { if (e.key === "Escape") close(); };
  document.addEventListener("keydown", onKey);
  ov.addEventListener("click", e => { if (e.target === ov) close(); });
  $("[data-f=cancel]", ov).onclick = close;
  $("[data-f=open-sp]", ov).onclick = () =>
    window.open("/api/screenplay/file", "_blank", "noopener");
  const ask = $("[data-f=ask]", ov);
  ask.focus();

  const out = $("[data-f=out]", ov);
  const go = $("[data-f=go]", ov);
  go.onclick = async () => {
    go.disabled = true;
    out.innerHTML = "";
    const busy = startBusy($("[data-f=busy]", ov),
      `Re-reading the screenplay for ${panelId}…`,
      "one text call — no image is generated");
    try {
      const r = await api(`/api/specs/${specId}/panels/${panelId}/scan`, {
        method: "POST", json: { ask: ask.value },
      });
      busy.done();
      const src = r.anchor?.matched
        ? `THE SCREENPLAY SCENE${r.anchor.location
            ? ` · ${esc(String(r.anchor.location).toUpperCase())}` : ""}`
        : "THE SHEET&rsquo;S OWN SCENE PROSE — THE SCREENPLAY SCENE WAS NOT LOCATED";
      const head = `<div class="mini mono">READ ${src} · ${esc(r.model || "")}${
        r.unverified_dropped
          ? ` · ${r.unverified_dropped} CLAIMED THE SCRIPT AND COULD NOT SHOW IT` : ""}</div>`;
      // Provenance is the whole trust model, so it is drawn, not implied:
      // a screenplay proposal shows the line it came from, a direction
      // proposal says plainly that it came from you.
      const findHtml = (f, i) => `
        <div class="scan-find" data-i="${i}">
          <span class="scan-from mono ${f.from === "screenplay" ? "sp" : "dir"}">${
            f.from === "screenplay" ? "From the script" : "From your notes"}</span>
          <div class="scan-detail">${esc(f.detail)}</div>
          ${f.quote ? `<blockquote class="scan-quote">${esc(f.quote)}</blockquote>` : ""}
          ${f.object ? `<button type="button" class="ghost" data-add="${esc(f.object)}"
            data-quote="${esc(f.quote)}">+ ${esc(f.object)}</button>`
            : `<span class="mini mono">Context only</span>`}
        </div>`;
      const briefHtml = (r.brief && acceptBrief && r.brief.trim() !== String(brief).trim())
        ? `<div class="scan-brief">
             <span class="scan-from mono dir">Suggested description</span>
             <div class="scan-detail">${esc(r.brief)}</div>
             ${r.brief_reason ? `<p class="mini">${esc(r.brief_reason)}</p>` : ""}
             <button type="button" class="ghost" data-f="use-brief">Use this description</button>
           </div>` : "";
      if (!briefHtml && !r.finds.length) {
        out.innerHTML = `<div class="report"><b>No suggestions</b>
          <p class="mini">${esc(r.note || "The scene and what you said did not add anything this panel is missing.")}</p>
          ${head}</div>`;
        go.disabled = false;
        return;
      }
      out.innerHTML = `<div class="report">${head}
        ${briefHtml}
        <div class="scan-finds">${r.finds.map(findHtml).join("")}</div>
        ${r.note ? `<p class="mini">${esc(r.note)}</p>` : ""}</div>`;

      const useBrief = $("[data-f=use-brief]", out);
      if (useBrief) useBrief.onclick = async () => {
        useBrief.disabled = true;
        try { await acceptBrief(r.brief); useBrief.textContent = "✓ Description updated"; }
        catch (err) { useBrief.disabled = false; toast(err.message, true); }
      };

      $$("[data-add]", out).forEach(b => b.onclick = async () => {
        b.disabled = true;
        const prev = b.textContent;
        try {
          // The quote travels WITH the object: a screenplay-sourced object
          // is SCRIPT_EXPLICIT evidence against that line, a directed one
          // is USER_DIRECTED. Which it is was decided server-side.
          const added = await accept(b.dataset.add, b.dataset.quote || "", !!r.anchor?.matched);
          b.textContent = added ? `✓ ${b.dataset.add}` : "Already included";
        } catch (err) {
          b.textContent = prev;
          b.disabled = false;
          toast(err.message, true);
        }
      });
      const already = has().map(x => String(x).toLowerCase());
      $$("[data-add]", out).forEach(b => {
        if (already.includes(b.dataset.add.toLowerCase())) {
          b.disabled = true;
          b.textContent = `Already included · ${b.dataset.add}`;
        }
      });
      go.disabled = false;
      go.textContent = "Get more suggestions";
    } catch (err) {
      busy.done();
      out.innerHTML = `<div class="report fail">${esc(err.message)}</div>`;
      go.disabled = false;
    }
  };
}



// Adding to the library is a dialog now (the intake row moved behind the
// button per ONE_LIBRARY_PLAN D2) — the vocabulary picker plus a file field.
// Callable from anywhere (user 2026-08-14: supply a reference right on the
// panels screen): `approve` skips the provisional step — deliberately
// supplying a reference for a named object IS the review — and `onDone`
// lets the calling view refresh itself instead of the library.
async function addReferenceDialog(prefill = {}, { approve = false, onDone = null } = {}) {
  const r = await roleDialog({
    title: "Add reference",
    body: approve
      ? "One image, one job. It enters the library APPROVED — you are supplying it deliberately; reject it later in Reference if it disappoints."
      : "One image, one job. It enters the library provisional; approve it to make it a canon anchor.",
    prefillHead: prefill.head || "CHARACTER_LIKENESS",
    prefillTitle: prefill.title || "",
    fields: [
      { name: "file", label: "Image", type: "file" },
      { name: "controls", label: "Controls", placeholder: "comma-separated — or click the chips" },
      { name: "does_not_control", label: "Does not control", placeholder: "e.g. costume, lighting, camera angle" },
      { name: "notes", label: "Notes", placeholder: "provenance — where it came from, what it anchors" },
    ],
    confirmLabel: approve ? "Add & approve" : "Add to library",
  });
  if (r === null) return;
  if (!r.file) { toast("Pick an image file.", true); return; }
  const fd = new FormData();
  fd.append("file", r.file);
  fd.append("role", r.role);
  fd.append("controls", r.controls || "");
  fd.append("does_not_control", r.does_not_control || "");
  fd.append("notes", r.notes || "");
  try {
    let ref = await api("/api/references", { method: "POST", body: fd });
    if (approve) {
      ref = await api(`/api/references/${ref.id}/status`,
        { method: "POST", json: { status: "APPROVED" } });
    }
    toast(`${ref.id} added as ${ref.role} (${approve ? "approved" : "provisional"}).`);
    if (onDone) onDone(ref); else renderReferences();
  } catch (err) { toast(err.message, true); }
}


const SHELVES = [
  { key: "STYLE", name: "STYLE", ride: "RIDES ALONG — EVERY RENDER, AUTOMATICALLY",
    note: "", count: n => `${n.total} ANCHOR${n.total === 1 ? "" : "S"} · ${n.roles} ROLE${n.roles === 1 ? "" : "S"}` },
  { key: "SUBJECT", name: "SUBJECTS", ride: "RIDES ALONG — WHEN ITS SUBJECT APPEARS ON A PANEL",
    note: "",
    count: n => `${n.cast} CAST · ${n.uncast} UNCAST` },
  { key: "SCENE", name: "SCENES", ride: "RIDES ALONG — WHEN A BOARD COVERS ITS SCENE",
    note: "",
    count: n => `${n.total} ANCHOR${n.total === 1 ? "" : "S"}` },
];

async function renderReferences() {
  useTemplate("tpl-references");
  _roleCtx = null;  // fresh groups after every library change
  const [refs, subjects, locData] = await Promise.all([
    api("/api/references"), api("/api/subjects"),
    // The screenplay's own location register — deterministic slugline
    // parse, no model. A place the script names belongs in this library's
    // search even before anyone photographs it (user 2026-08-08).
    api("/api/screenplay/locations").catch(() => ({ locations: [] }))]);
  const screenplayLocs = locData.available ? (locData.locations || []) : [];

  const st = { APPROVED: 0, PROVISIONAL: 0, REJECTED: 0 };
  refs.forEach(r => { st[r.status] = (st[r.status] || 0) + 1; });
  $("#ref-counts").innerHTML = `
    <span class="stat ok"><i></i>${st.APPROVED} APPROVED</span>
    <span class="stat hold"><i></i>${st.PROVISIONAL} PROVISIONAL</span>
    <span class="stat bad"><i></i>${st.REJECTED} QUARANTINED</span>`;

  $("#ref-add-btn").onclick = addReferenceDialog;

  const q = renderReferences.q ??= { v: "" };
  const search = $("#ref-search");
  search.value = q.v;
  search.addEventListener("input", () => { q.v = search.value; drawShelves(); });

  const matches = r => {
    const needle = q.v.trim().toUpperCase();
    if (!needle) return true;
    return [r.id, r.role, r.notes || "", (r.controls || []).join(" ")]
      .some(x => String(x).toUpperCase().includes(needle));
  };
  const matchesSubj = s => {
    const needle = q.v.trim().toUpperCase();
    if (!needle) return true;
    return [s.name, s.kind || "", s.subtitle || "", (s.traits || []).join(" ")]
      .some(x => String(x).toUpperCase().includes(needle));
  };
  const envOfLoc = (() => {
    const a = wizACache();
    const map = {};
    (a?.environments || []).forEach(e =>
      (e.locations || []).forEach(l => { map[String(l).toUpperCase()] = e.name; }));
    return loc => map[String(loc).toUpperCase()] || "";
  })();
  const matchesLoc = l => {
    const needle = q.v.trim().toUpperCase();
    if (!needle) return true;
    return [l.location, envOfLoc(l.location)]
      .some(x => String(x).toUpperCase().includes(needle));
  };

  const drawShelves = () => {
    const host = $("#ref-shelves");
    host.innerHTML = "";
    for (const shelf of SHELVES) {
      const section = document.createElement("div");
      section.className = "shelf";
      let countText, fill;
      if (shelf.key === "SUBJECT") {
        // Subject cards ARE this shelf. Subject-role refs not linked to a
        // card — and quarantined ones the mosaic hides — keep the ref-card
        // presentation so their governance stays visible.
        const cast = subjects.filter(matchesSubj);
        const uncast = uncastRecommendations(subjects).filter(matchesSubj);
        const linked = new Set(subjects.flatMap(s => s.ref_ids || []));
        const loose = refs.slice().reverse().filter(r =>
          bucketOfRef(r) === "SUBJECT" && matches(r) &&
          (!linked.has(r.id) || r.status === "REJECTED"));
        countText = shelf.count({ cast: cast.length, uncast: uncast.length });
        fill = grid => {
          grid.classList.add("subj-grid");
          cast.forEach(s => grid.append(buildSubjectCard(s, refs, renderReferences)));
          uncast.forEach(rec => grid.append(buildUncastCard(rec)));
          const lb = loose.map(r => ({
            src: `/api/references/${r.id}/image`,
            caption: `${r.id} — ${r.role} (${r.status})` }));
          loose.forEach((r, i) => grid.append(buildRefCard(r, lb, i)));
        };
      } else {
        const shelfRefs = refs.slice().reverse()
          .filter(r => bucketOfRef(r) === shelf.key && matches(r));
        const roleCount = new Set(shelfRefs.map(r => roleHead(r.role))).size;
        // The SCENES twin of the uncast pattern (user 2026-08-08): the
        // screenplay names places the library holds nothing for, and the
        // search said NOTHING instead of "not yet anchored". A location is
        // anchored when a SCENE-shelf ref's titled-role suffix matches it
        // — the panel matcher's own two-way containment, so this shelf and
        // the panel pre-check can never disagree.
        let unanchored = [];
        if (shelf.key === "SCENE" && screenplayLocs.length) {
          const norm = v => String(v).toUpperCase().trim();
          const twoWay = (a, b) => {
            const x = norm(a), y = norm(b);
            return !!x && !!y && (x.includes(y) || y.includes(x));
          };
          const sceneAnchors = refs.filter(r =>
            bucketOfRef(r) === "SCENE" && r.status !== "REJECTED");
          const anchorNames = sceneAnchors.map(r =>
            String(r.role).split("—")[1]?.trim() || "");
          unanchored = screenplayLocs.filter(l =>
            !anchorNames.some(nm => twoWay(nm, l.location)));
        }
        const shownUnanchored = unanchored.filter(matchesLoc);
        countText = shelf.count({ total: shelfRefs.length, roles: roleCount })
          + (unanchored.length
             ? ` · ${unanchored.length} LOCATION${unanchored.length === 1 ? "" : "S"} UNANCHORED`
             : "");
        // A design language is one swatch (PALETTE_GROUPS, extended to this
        // shelf 2026-08-08): 19 swatch cards said in a wall what three
        // ramps say in a strip. Quarantined swatches keep the card, like
        // the SUBJECTS shelf's rule — governance stays visible.
        const isSwatch = r => roleHead(r.role) === "COLOR_PALETTE"
          && !!swatchNotes(r.notes).hex && r.status !== "REJECTED";
        const swatchRefs = shelf.key === "STYLE" ? shelfRefs.filter(isSwatch) : [];
        const cardRefs = shelfRefs.filter(r => !swatchRefs.includes(r));
        if (swatchRefs.length) {
          // R5: the shelf states groups and swatches (mock au-ref-style-shelf).
          const langs = new Set(swatchRefs.map(r => swatchNotes(r.notes).language)
            .filter(Boolean));
          countText = `${langs.size || 1} GROUP${langs.size === 1 ? "" : "S"} · `
            + `${swatchRefs.length} SWATCHES`
            + (cardRefs.length ? ` · ${cardRefs.length} PLATES` : "");
        }
        fill = grid => {
          if (swatchRefs.length) {
            const byLang = new Map();
            const rows = [];
            for (const r of swatchRefs) {
              const sw = { ...swatchNotes(r.notes), ref_id: r.id,
                           approved: r.status === "APPROVED" };
              if (!sw.language) {
                rows.push({ label: sw.name || r.id, swatches: [sw] });
                continue;
              }
              if (!byLang.has(sw.language)) {
                const row = { label: sw.language, swatches: [] };
                byLang.set(sw.language, row);
                rows.push(row);
              }
              byLang.get(sw.language).swatches.push(sw);
            }
            // R5 (canon pass, mock au-ref-style-shelf): the ramps ARE the
            // shelf — name and count above, Open group beneath; plates
            // live behind the viewer each group already opens.
            const strip = document.createElement("div");
            strip.className = "pal-shelf pal-shelf-is-shelf";
            rows.forEach(row => {
              const ordered = rampOrder(row.swatches);
              const pend = row.swatches.filter(sw => !sw.approved).length;
              const el = document.createElement("div");
              el.className = "pal-row";
              el.innerHTML = `
                <p class="sw-ramp-label">
                  <span class="lang">${esc(row.label.toUpperCase())}</span>
                  <span class="hero mono${pend ? " prov" : ""}">${pend
                    ? `${pend} PROVISIONAL` : row.swatches.length}</span>
                </p>
                <div class="sw-ramp">${ordered.map(sw =>
                  `<i data-ref="${esc(sw.ref_id)}" style="flex:${sw.hero ? 2 : 1};${bandStyle(sw)}"></i>`).join("")}</div>
                <button type="button" class="text-act pal-open">Open group</button>`;
              const open = e => {
                const hit = e.target.closest?.("i");
                openSwatchViewer([{ language: row.label, swatches: row.swatches }],
                  { focusRef: hit?.dataset.ref,
                    approved: row.swatches.every(sw => sw.approved),
                    refresh: renderReferences, onChange: () => {} })
                  .then(renderReferences);
              };
              $(".sw-ramp", el).style.cursor = "pointer";
              $(".sw-ramp", el).onclick = open;
              $(".pal-open", el).onclick = open;
              strip.append(el);
            });
            grid.before(strip);
          }
          // Quarantined swatches keep their cards, below, under a stated
          // label — a verdict happens where the proposal is.
          const isQuarantinedSwatch = r => roleHead(r.role) === "COLOR_PALETTE"
            && !!swatchNotes(r.notes).hex && r.status === "REJECTED";
          const qRefs = shelf.key === "STYLE"
            ? cardRefs.filter(isQuarantinedSwatch) : [];
          const plainRefs = cardRefs.filter(r => !qRefs.includes(r));
          const lb = plainRefs.map(r => ({
            src: `/api/references/${r.id}/image`,
            caption: `${r.id} — ${r.role} (${r.status})` }));
          plainRefs.forEach((r, i) => grid.append(buildRefCard(r, lb, i)));
          if (qRefs.length) {
            const q_ = document.createElement("div");
            q_.className = "shelf-quarantine";
            q_.innerHTML = `<div class="mono loc-reg-label">QUARANTINED · AWAITING A VERDICT</div>
              <div class="ref-grid" data-f="qgrid"></div>`;
            const qlb = qRefs.map(r => ({
              src: `/api/references/${r.id}/image`,
              caption: `${r.id} — ${r.role} (${r.status})` }));
            qRefs.forEach((r, i) => $("[data-f=qgrid]", q_).append(buildRefCard(r, qlb, i)));
            grid.after(q_);
          }
          if (shownUnanchored.length)
            grid.after(buildUnanchoredRegister(shownUnanchored));
        };
      }
      section.innerHTML = `
        <div class="shelf-head">
          <span class="shelf-name">${shelf.name}</span>
          <span class="shelf-ride">${esc(shelf.ride)}</span>
          ${shelf.note ? `<span class="hint">${esc(shelf.note)}</span>` : ""}
          <span class="shelf-count">${countText}</span>
        </div>
        <div class="ref-grid" data-f="shelf-grid"></div>`;
      const grid = $("[data-f=shelf-grid]", section);
      fill(grid);
      if (!grid.children.length && !$(".pal-shelf", section))
        grid.innerHTML = `<p class="mini mono" style="grid-column:1/-1">${q.v ? "NO MATCH" : "NOTHING YET"}</p>`;
      host.append(section);
    }
  };
  drawShelves();
}

// Opens the library on one thing, by name. Back returns to where you were.
function openReference(name) {
  (renderReferences.q ??= { v: "" }).v = name;
  return showView("references");
}

async function setRefStatus(id, status, reason = "") {
  try {
    await api(`/api/references/${id}/status`, { method: "POST", json: { status, reason } });
    toast(`${id} → ${status}${status === "REJECTED" ? " (quarantined)" : ""}.`);
    renderReferences();
  } catch (err) { toast(err.message, true); }
}

/* ------------------------------------------------------------------ specs */


/* Scene Breakdowns (2026-12-28): the script on top, and below it either
   the list or the breakdown that is open. Never both. */
const scriptPlace = {};        // production -> where its script was left
let drafting = null;           // the scene being read into a breakdown
let scriptView = null;         // the mounted viewer, while the page is up

// Spec IDs are made from the place: CAPS_WITH_UNDERSCORES, the next
// version number that is free.
function newSpecId(place, taken) {
  const slugSpecId = raw => raw.toUpperCase().replace(/\s+/g, "_")
    .replace(/[^A-Z0-9._-]/g, "").replace(/_{2,}/g, "_");
  const base = slugSpecId(place).replace(/^[_.-]+|[_.-]+$/g, "").slice(0, 40) || "SCENE";
  const used = new Set(taken.map(x => x.toUpperCase()));
  let n = 1, id;
  do id = `${base}_V${String(n++).padStart(3, "0")}`; while (used.has(id));
  return id;
}

async function renderSpecs(openId = null) {
  useTemplate("tpl-specs");
  const page = $("#main .view");
  openSheetNow = scriptView = null;
  // The script takes a moment. The bar and the panels do not wait for it.
  const want = drafting || sessionStorage.getItem("scriptAt") ? ""
    : openId || uiGet("openSpec", "") || "";
  underScript(want ? "sheet" : "list");
  drawBar();
  const listed = api("/api/specs").then(list => {
    barScenes = list;
    if (page.isConnected) drawBar();
    return list;
  });
  const opened = listed.then(async list => {
    if (!want || !page.isConnected || !list.some(x => x.specification_id === want)) return false;
    await openSpecEditor(want, { arrive: true });
    return true;
  });
  const [state, script, specs] = await Promise.all([
    api("/api/state").catch(() => null), api("/api/screenplay/scenes"),
    listed, fillNarrativeSelect($("#spec-model"))]);
  if (!page.isConnected) return;
  const mode = $("#spec-mode");
  mode.value = uiGet("specMode", "CANON_EXTRACTION");
  mode.onchange = () => uiSet("specMode", mode.value);

  // Why nothing can be created, said once beside Mode and Model. Reading
  // the script and opening what exists never wait for it.
  const noBible = !state?.stage_summary?.production_design?.bible_saved;
  const noModel = $("#spec-model").disabled;
  const why = $("#spec-why");
  const say = (text, label, go) => {
    why.hidden = false;
    why.innerHTML = `<span class="mono">${esc(text)}</span>
      <button type="button" class="verb">${esc(label)}</button>`;
    $("button", why).onclick = go;
  };
  if (noBible) say("NEEDS THE ART DIRECTION BIBLE", "Production Design",
                   () => showView("wizard"));
  else if (noModel) say("NO AI MODEL", "Connect a model",
                        () => showView("settings"));

  // It is drawn above the panels, so they are kept where they are.
  const sheetAt = () => $("#spec-editor").getBoundingClientRect().top, was = sheetAt();
  if (script.available) {
    const key = tabProduction;
    scriptView = mountScript($("#spec-script"), {
      data: script, state: scriptPlace[key] ||= {}, canCreate: !noBible && !noModel,
      onOpen: id => openSpecEditor(id), onCreate: draftScene });
  } else {
    $("#spec-script").innerHTML = stageEmpty("NO SCREENPLAY YET", "script");
    bindStageEmpty($("#spec-script"), "script");
  }

  if (openSheetNow) {
    pointScript(openSheetNow, true);
    drawSheet(openSheetNow);
    scrollBy({ top: sheetAt() - was, behavior: "instant" });
  }
  if (await opened) return;
  if (!page.isConnected) return;
  prepareNext = null;
  if (want) { uiSet("openSpec", ""); syncUrl(); drawBar(); }
  listSpecs(specs);
  if (drafting) { showDrafting(); return; }

  // "Create breakdown" on Screenplay and Production Design lands here,
  // with the script at that scene, or at a location's first scene.
  const hint = JSON.parse(sessionStorage.getItem("scriptAt") || "null");
  sessionStorage.removeItem("scriptAt");
  if (hint && scriptView) {
    uiSet("openSpec", "");
    syncUrl();
    if (hint.location) scriptView.find(hint.location);
    const at = scriptView.scenes.find(s => (hint.location
      ? s.location === hint.location : s.line === hint.line));
    if (at) scriptView.goLine(at.line);
    drawBar();
  }
}

function goToScript(at) {
  sessionStorage.setItem("scriptAt", JSON.stringify(at));
  showView("specs");
}

// One of three things sits under the script.
function underScript(what) {
  $("#spec-list")?.classList.toggle("hidden", what !== "list");
  $("#spec-reading")?.classList.toggle("hidden", what !== "reading");
  if (what !== "sheet") $("#spec-editor")?.replaceChildren();
}

function listSpecs(specs) {
  underScript("list");
  const tbody = $("#spec-table tbody");
  $("#spec-count").textContent = specs.length || "";
  tbody.innerHTML = specs.length ? "" :
    `<tr><td colspan="6" class="mini mono">NO BREAKDOWNS YET</td></tr>`;
  for (const s of specs) {
    const tr = document.createElement("tr"), held = withdrawFirst(s.approved, "delete");
    tr.innerHTML = `
      <td><b>${esc(s.specification_id)}</b></td>
      <td>${esc(s.subject)}</td>
      <td class="mini">${esc(s.mode)}</td>
      <td>${s.panel_count}</td>
      <td><span class="badge ${s.status}">${s.status}</span>${s.locked ? ' <span class="badge LOCKED">LOCKED</span>' : ""}</td>
      <td style="white-space:nowrap">
        <button class="ghost" data-f="open">Open</button>
        <!-- B4: Delete is not this row's primary verb — the confirm dialog
           carries the danger at length. -->
        <button class="ghost" data-f="del" title="Permanently delete this breakdown and its candidates"${held ? " disabled" : ""}>Delete</button>${
          held ? `<div class="mini" style="white-space:normal">${esc(held)}</div>` : ""}
      </td>`;
    $("[data-f=open]", tr).onclick = () => openSpecEditor(s.specification_id, { move: true });
    $("[data-f=del]", tr).onclick = async () => {
      const warn = s.locked
        ? `${s.specification_id} is APPROVED and LOCKED. Deleting it anyway removes all its candidate images, its notes and its board layout. Refused automatically if it has any approved candidates or boards.`
        : `All of ${s.specification_id}'s candidate images, its notes and its board layout are removed with it. This cannot be undone.`;
      if (!(await askConfirm(`Delete ${s.specification_id} forever`, warn,
        "Delete forever", true))) return;
      try {
        const r = await api(`/api/specs/${s.specification_id}`, { method: "DELETE" });
        forgetSheet(s.specification_id);
        toast(`${r.deleted} deleted — ${r.candidates_removed} candidate record(s), ${r.images_removed} image(s) removed.`);
        refreshSpecs();
      } catch (err) { toast(err.message, true); }
    };
    tbody.append(tr);
  }
}

// The list and the script's buttons, after one is made, changed or
// deleted. The script itself stays where it is.
async function refreshSpecs(show = true) {
  const [specs, script] = await Promise.all([api("/api/specs"),
                                             api("/api/screenplay/scenes")]);
  barScenes = specs;
  drawBar();
  if (!$("#spec-list")) return;
  scriptView?.covered(Object.fromEntries(script.scenes.map(s => [s.line, s.spec_id])));
  if (show) listSpecs(specs);
  return specs;
}

function closeBreakdown() {
  uiSet("openSpec", "");
  syncUrl(true);
  openSheetNow = null;
  drawBar();
  scriptView?.open(null);
  refreshSpecs().catch(err => toast(err.message, true));
}

function toSheetTop(el, smooth = true) {
  const head = $("header"), top = (getComputedStyle(head).position === "sticky"
    ? head.offsetHeight : 0) + $("nav#nav").offsetHeight + $("#scene-bar").offsetHeight + 16;
  scrollTo({ top: scrollY + el.getBoundingClientRect().top - top,
    behavior: smooth && !matchMedia("(prefers-reduced-motion: reduce)").matches
      ? "smooth" : "auto" });
}

function showDrafting() {
  underScript("reading");
  drawBar();
  scriptView?.busy(true);
  $("#spec-reading [data-f=what]").textContent = drafting.page
    ? `${drafting.heading}, page ${drafting.page}` : drafting.heading;
  toSheetTop($("#spec-reading"));
}

async function draftScene(scene) {
  if (drafting) return;
  const mode = $("#spec-mode").value, provider = $("#spec-model").value;
  drafting = scene;
  $("#spec-failed").hidden = true;
  uiSet("openSpec", "");
  syncUrl(true);
  scriptView?.open(null);
  showDrafting();
  try {
    const taken = (await api("/api/specs")).map(s => s.specification_id);
    const spec = await api("/api/specs/autofill", { method: "POST", json: {
      specification_id: newSpecId(scene.location, taken),
      mode, board_type: "SCENE", provider,
      prompt: `${scene.heading} — a scene board for this single scene. Extract `
        + "the set, dressing, props and atmosphere the script gives this scene.",
      scene_line: scene.line, scene_heading: scene.heading } });
    drafting = null;
    toast(`${spec.specification_id} drafted: ${spec.panels.length} panels, `
          + `${spec.evidence_ledger.length} evidence rows`);
    updateBand();
    if (!$("#spec-list")) return;        // they went to another page
    scriptView?.busy(false);
    // Opened while they waited, another breakdown stays where it is.
    const elsewhere = !!uiGet("openSpec", "");
    await refreshSpecs(false);
    if (!elsewhere) await openSpecEditor(spec.specification_id);
  } catch (err) {
    drafting = null;
    if (!$("#spec-list")) { toast(err.message, true); return; }
    scriptView?.busy(false);
    underScript("list");
    const box = $("#spec-failed");
    box.hidden = false;
    $("[data-f=why]", box).textContent = err.message;
    toSheetTop(box);
  }
}


/* ----------------------------------------------------------------- boards */

// Aspect catalog comes from settings (film-format names + per-engine
// support); this is only the offline fallback if the payload is missing.
const ASPECT_FALLBACK = ["21:9", "16:9", "3:2", "4:3", "1:1", "3:4", "2:3", "9:16"]
  .map(id => ({ id, label: id, value: (([w, h]) => w / h)(id.split(":").map(Number)), engines: [] }));
// UNCANONIZED — 2026-08-16 — rendering style catalogue (user-directed).
// A rendering style is HOW a panel is drawn: medium, mark, finish. It is
// NOT mood, light or cinematography — those are set elsewhere, and the
// modal says so at the top, because "medium & finish" as a free-text box
// was collecting all four.
//
// `value` is the phrase written into #wiz-medium and therefore into the
// bible's Rendering Language section, so each one reads as a directive a
// render can follow, not as a label. `not` follows the SETS/NOT grammar
// the style-anchor columns already use.
/* Retired 2026-08-22 — these two libraries now live in
   docs/RENDERING_STYLES.md and docs/WORLD_TEXTURE_STYLES.md, parsed by
   app/style_docs.py, the same way cinematography has since 2026-08-16.
   Empty here on purpose: a fallback copy of a document is the second list
   that ruling forbids, and it would be the stale one.

   PLATES stays: a plate is drawn artwork keyed by style name, not
   authored prose, so it cannot live in a markdown document. */
const RENDER_STYLES = [];
const TEXTURE_STYLES = [];
const STYLE_PLATES = {"Production Painting": "markPaint", "Hand-Drawn Cartoon": "markCartoon", "Black & White Sketch": "markSketch", "3D Rendered Cartoon": "markRender3d", "Photo Real": "markPhoto", "Industrial Design": "markIndustrial", "Ink & Wash": "markInkWash", "Gouache & Watercolor": "markGouache", "Technical Blueprint": "markBlueprint", "Rendered Illustration": "markRendered", "Pristine": "texPristine", "Lived-In": "texLivedIn", "Weathered": "texWeathered", "Decayed": "texDecayed", "Industrial Grime": "texIndustrial"};

// The eight cinematography grammars live in docs/CINEMATOGRAPHY_STYLES.md
// and are READ from it (user ruling 2026-08-16), never copied — the
// document is the source of truth the user maintains, so editing it
// updates the picker and there is never a second list to keep in step.
// Populated by loadCinemaStyles(); empty until it resolves.
const CINEMA_STYLES = [];

// The switch (user 2026-08-16: "we need to evaluate the output — so we
// need to be able to roll this back"). OFF by default, so a render is
// byte-identical to before until it is thrown; throwing it back stops the
// grammar riding the next render, and every take already made under it
// keeps its own record of having done so. The consequence is stated here
// rather than discovered in the output.
async function saveCineSetting(patch) {
  try { return await api("/api/cinematography/setting",
                         { method: "PUT", json: patch }); }
  catch (err) { toast(err.message, true); }
}

/* The RENDERS switch that stood here is retired (user, 2026-08-22:
   "there should be no switch on the panels in the Production Design tab.
   That sets the default. It should be over-rideable on the panel render
   tab.").

   It was an off-by-default toggle deciding whether a chosen grammar's
   image-model prompt reached renders at all — built in 2026-08-16 so the
   feature could be evaluated and rolled back, which it was. What it left
   behind was a third lever: a production default, a global on/off, and a
   per-panel override, where the middle one silently decided whether the
   other two meant anything. Two levers now. Production Design sets the
   default; the panel's Grammar select overrides it or refuses it. */

/* Three anchors, three documents, one loader (2026-08-22). World texture
   and rendering style used to be arrays in this file — five and nine
   options carrying a one-line description and a prompt fragment of about
   sixty characters, against 1,200 for a cinematography grammar. They were
   exactly the "second list to keep in step" the 2026-08-16 ruling was
   written against: adding a texture meant editing the client. */
const STYLE_DOCS = {
  cinematography: "docs/CINEMATOGRAPHY_STYLES.md",
  texture: "docs/WORLD_TEXTURE_STYLES.md",
  rendering: "docs/RENDERING_STYLES.md",
};

async function loadStyleLibrary(library, into) {
  if (into.length) return into;
  let d;
  try {
    d = await api(`/api/styles/${library}`);
  } catch (err) {
    /* Never swallow this. The styles are READ from a document, so "none"
       is a real possible answer and a silently empty picker cannot be
       told apart from a broken fetch (user, 2026-08-21). */
    toast(`Could not load the ${library} styles: ${err.message} — they are `
          + `read from ${STYLE_DOCS[library]}.`, true);
    into.failed = true;
    return into;
  }
  for (const st of d.styles || []) {
    into.push({
      ...st,
      // the shared picker's vocabulary, mapped onto the document's
      desc: st.description,
      not: (st.avoid || []).slice(0, 3).join(" · "),
      // A plate is drawn artwork keyed by style NAME — it cannot live in a
      // markdown document, so it is looked up rather than parsed. A style
      // the document adds simply has no plate until one is drawn.
      plate: STYLE_PLATES[st.name] || undefined,
      rich: true,
    });
  }
  return into;
}

/* A2 — the framings, from docs/CAMERA_RECIPES.md. Loaded once, like the
   style libraries, and for the same reason: the document is the source of
   truth and a list here would be the second one to keep in step.

   Its own array rather than a fourth STYLE_DOCS entry, because it answers
   a different question. The style libraries say what a look is FOR; this
   says how the shot is taken — focal length, aperture, focus. */
const CAMERA_RECIPES = [];
async function loadCameraRecipes() {
  if (CAMERA_RECIPES.length) return CAMERA_RECIPES;
  try {
    const d = await api("/api/camera-recipes");
    CAMERA_RECIPES.push(...(d.recipes || []));
  } catch (err) {
    /* Same rule as the style libraries: never swallow it. An empty
       picker and a failed fetch look identical, and this one decides the
       lens a render is made at. */
    toast(`Could not load the camera recipes: ${err.message} — they are `
          + `read from docs/CAMERA_RECIPES.md.`, true);
    CAMERA_RECIPES.failed = true;
  }
  return CAMERA_RECIPES;
}
const recipeByKey = k => CAMERA_RECIPES.find(r => r.key === String(k || ""));

const loadCinemaStyles = () => loadStyleLibrary("cinematography", CINEMA_STYLES);
const loadTextureStyles = () => loadStyleLibrary("texture", TEXTURE_STYLES);
const loadRenderStyles = async () => {
  const out = await loadStyleLibrary("rendering", RENDER_STYLES);
  /* Style 1 is the HOUSE slot. adoptHouseStyle() replaces its words and
     its plate with this production's own captured style once a Bible and
     approved panels exist, so the card shows what this film is drawn in
     rather than a shipped default. The document says so in its Purpose
     section; carrying the marker by position rather than by name keeps
     the client from holding a second copy of a style's title. */
  if (out.length && out[0].key !== "house") {
    out[0].docKey = out[0].key;
    out[0].key = "house";
  }
  return out;
};



// UNCANONIZED — 2026-08-16 — style plates (user-directed: "you get the
// words with an associated example image of the style").
//
// These are DIAGRAMS, not photographs. We cannot ship stock imagery, and
// a generated sample would be one engine's opinion of the style rather
// than the style — so each plate draws the one thing its axis is about:
// for light, a lit form and where its shadow falls; for medium, the MARK
// on the surface. Hard stops only, tokens only — canon forbids gradients,
// and a lighting diagram that needed one would be describing a photo
// rather than a behaviour. `Add your own` is how a real picture gets in.
const PLATE = {
  // ---- light behaviour: one form, one ground, the source moved around it
  lightNatural: `<circle cx="34" cy="30" r="15" fill="#2b3037"/><path d="M34 15a15 15 0 0 1 0 30z" fill="#6b7278"/><ellipse cx="42" cy="47" rx="12" ry="3" fill="#23272c"/>`,
  lightHard: `<circle cx="34" cy="30" r="15" fill="#15181b"/><path d="M34 15a15 15 0 0 1 0 30z" fill="#eceef0"/><path d="M40 47h22l-6 4H36z" fill="#15181b"/>`,
  lightChiaro: `<circle cx="34" cy="30" r="15" fill="#0f1114"/><path d="M45 20a15 15 0 0 1 2 12l-6-2z" fill="#eceef0"/><ellipse cx="38" cy="47" rx="14" ry="3" fill="#0f1114"/>`,
  lightHighKey: `<circle cx="34" cy="30" r="15" fill="#e0e2e4"/><path d="M25 20a15 15 0 0 0-4 12l7-2z" fill="#9aa1a8"/><ellipse cx="35" cy="47" rx="9" ry="2" fill="#23272c"/>`,
  lightOvercast: `<circle cx="34" cy="30" r="15" fill="#9aa1a8"/><ellipse cx="34" cy="47" rx="6" ry="2" fill="#2b3037"/>`,
  lightPractical: `<circle cx="34" cy="30" r="15" fill="#23272c"/><path d="M34 15a15 15 0 0 1 11 5l-11 10z" fill="#9aa1a8"/><circle cx="52" cy="16" r="4" fill="#eceef0"/><circle cx="52" cy="16" r="8" fill="none" stroke="#6b7278"/>`,
  lightBacklit: `<circle cx="34" cy="30" r="15" fill="#0f1114" stroke="#eceef0" stroke-width="2"/><path d="M8 12h52v3H8z" fill="#6b7278"/><ellipse cx="34" cy="47" rx="15" ry="3" fill="#0f1114"/>`,
  // ---- medium: the mark left on the surface
  markPaint: `<path d="M10 18h20l-4 6H8zM32 18h26l-5 6H28zM8 28h24l-5 6H6zM34 28h22l-4 6H30zM12 38h22l-5 6H10zM36 38h20l-4 6H32z" fill="#6b7278"/>`,
  markCartoon: `<rect x="10" y="14" width="22" height="16" fill="#6b7278" stroke="#eceef0" stroke-width="2"/><circle cx="46" cy="36" r="11" fill="#2b3037" stroke="#eceef0" stroke-width="2"/>`,
  markSketch: `<g stroke="#9aa1a8"><path d="M10 44L28 14M16 44L34 14M22 44L40 14M28 44L46 14"/><path d="M34 44L52 14M40 44L58 14"/></g><g stroke="#6b7278"><path d="M10 30h48"/></g>`,
  markRender3d: `<circle cx="34" cy="29" r="16" fill="#2b3037"/><path d="M34 13a16 16 0 0 1 14 8l-14 8z" fill="#9aa1a8"/><path d="M48 21a16 16 0 0 1 1 12l-15-4z" fill="#6b7278"/><ellipse cx="34" cy="48" rx="14" ry="3" fill="#23272c"/>`,
  markPhoto: `<g fill="#6b7278"><rect x="8" y="12" width="52" height="34"/></g><g fill="#0f1114"><rect x="8" y="12" width="52" height="2"/><rect x="8" y="20" width="52" height="1"/><rect x="8" y="30" width="52" height="1"/><rect x="8" y="41" width="52" height="5"/></g><rect x="20" y="22" width="14" height="14" fill="#eceef0"/>`,
  markIndustrial: `<rect x="12" y="16" width="32" height="22" fill="none" stroke="#eceef0" stroke-width="1.5"/><path d="M44 16l10-6v22l-10 6z" fill="none" stroke="#eceef0" stroke-width="1.5"/><path d="M12 44h32" stroke="#6b7278"/><path d="M12 41v6M44 41v6" stroke="#6b7278"/>`,
  markInkWash: `<rect x="10" y="16" width="26" height="20" fill="#2b3037"/><g stroke="#eceef0" stroke-width="1.5" fill="none"><rect x="10" y="16" width="26" height="20"/><path d="M40 14v32M40 14h18M40 46h18"/></g>`,
  markGouache: `<path d="M10 15h18l3 9-4 8H9l-2-9z" fill="#6b7278"/><path d="M32 20h16l4 10-3 9H30l-1-10z" fill="#9aa1a8"/><path d="M14 36h14l2 8H12z" fill="#2b3037"/>`,
  // Continuous tone stepped through the plate palette's own greys, with
  // one sharp specular and a soft shape behind: modelling, finish and
  // falloff, which is all this style claims.
  markRendered: `<rect x="6" y="18" width="16" height="18" fill="#23272c"/>\
<circle cx="36" cy="30" r="15" fill="#2b3037"/><circle cx="36" cy="30" r="11" fill="#6b7278"/>\
<circle cx="38" cy="27" r="6" fill="#9aa1a8"/><circle cx="40" cy="25" r="1.8" fill="#eceef0"/>\
<ellipse cx="36" cy="48" rx="14" ry="3" fill="#23272c"/>`,
  markBlueprint: `<g stroke="#2b3037"><path d="M8 14h52M8 22h52M8 30h52M8 38h52M8 46h52M14 10v40M26 10v40M38 10v40M50 10v40"/></g><rect x="20" y="18" width="24" height="16" fill="none" stroke="#eceef0" stroke-width="1.5"/><path d="M20 42h24M20 39v6M44 39v6" stroke="#eceef0"/>`,
  // ---- world texture
  texPristine: `<rect x="10" y="14" width="48" height="32" fill="#6b7278"/>`,
  texLivedIn: `<rect x="10" y="14" width="48" height="32" fill="#6b7278"/><g fill="#2b3037"><rect x="16" y="20" width="10" height="3"/><rect x="34" y="30" width="14" height="2"/><rect x="22" y="38" width="8" height="2"/></g>`,
  texWeathered: `<rect x="10" y="14" width="48" height="32" fill="#2b3037"/><g fill="#6b7278"><rect x="10" y="14" width="18" height="12"/><rect x="34" y="22" width="16" height="10"/><rect x="14" y="34" width="12" height="8"/><rect x="44" y="36" width="10" height="6"/></g>`,
  texDecayed: `<rect x="10" y="14" width="48" height="32" fill="#15181b"/><g fill="#6b7278"><path d="M10 14h14l-3 10-8 2z"/><path d="M40 18h18v9l-12 3z"/><path d="M16 34h10l4 8H14z"/></g><g stroke="#2b3037"><path d="M24 14l6 32M42 14l-4 32"/></g>`,
  texIndustrial: `<rect x="10" y="14" width="48" height="32" fill="#2b3037"/><g fill="#6b7278"><rect x="10" y="14" width="48" height="4"/><rect x="10" y="42" width="48" height="4"/></g><g stroke="#15181b"><path d="M22 18v24M34 18v24M46 18v24"/></g>`,
};

// Real example images drop in over the diagram as they are made (user
// 2026-08-16: "you and i will generate images for this UI"). The manifest
// lists only the keys that HAVE a picture, so the page never asks for one
// that does not exist — and a key with no picture yet still shows its
// diagram rather than a hole.
let PLATE_SHOTS = null;
const loadPlateShots = () => PLATE_SHOTS ??= fetch("/style-plates/index.json")
  .then(r => r.ok ? r.json() : {}).then(m => (PLATE_SHOTS = m || {}), () => (PLATE_SHOTS = {}));

function stylePlate(key, shot, alt = "") {
  const body = PLATE[key];
  if (!body && !shot) return "";
  const file = (PLATE_SHOTS && !PLATE_SHOTS.then) ? PLATE_SHOTS[key] : null;
  const src = shot || (file ? `/style-plates/${file}` : "");
  // A real picture opens full size, the same as the photographed frames
  // beside it (user, 2026-08-22: "the one on the left does not expand if
  // I click on it"). `data-lb` is what the picker binds the lightbox to,
  // and this image never carried one — so the production's OWN captured
  // plate, the single most interesting picture in the modal, was the one
  // frame you could not look at. The drawn diagram gets none: an SVG at
  // 68x56 has no full size to open.
  return (body ? `<svg class="rs-plate" viewBox="0 0 68 56" aria-hidden="true"
    fill="none" stroke-width="1" vector-effect="non-scaling-stroke">${body}</svg>` : "")
    + (src ? `<img class="rs-shot" src="${esc(src)}" alt="${esc(alt)}"
         data-lb="${esc(src)}">` : "");
}

// The picker, shared by every anchor whose answer comes from a known
// vocabulary (rendering style 2026-08-16; cinematography the same day,
// user: "We need the same style picker for cinematography"). Selection is
// an ink keyline, never amber — a chosen look is STATE; amber stays with
// the one primary action (Use this). Free text survives: these were text
// boxes, and a catalogue that cannot say "something else" is a smaller
// field than the one it replaced.
// A production that has been rendering for weeks already HAS a rendering
// style, and it is not a phrase we wrote (user 2026-08-16: "we should
// capture my style and make it the Production Painting style"). Its
// authority is the saved bible's Rendering Language, which has ridden
// every prompt, and its truest example is a panel it actually produced.
// So the first card in the catalogue stops being generic and becomes
// THIS production's, with a real take as its plate.
async function adoptHouseStyle() {
  const card = RENDER_STYLES.find(x => x.key === "house");
  if (!card || card._adopted) return;
  let h;
  try { h = await api("/api/bible/house-style"); } catch { return; }
  if (!h?.has_bible) return;
  card._adopted = true;
  // The card must SHOW the style, not describe the fact that it was
  // captured (user-caught 2026-08-16: "the production painting card does
  // not contain the description of the rendering style"). The bible's own
  // words are the description; where they came from is a footnote.
  if (h.words) {
    card.value = h.words;
    card.desc = (h.lines || []).join(" · ") || h.words;
    // B6: first line, with a hairline under it. "Position alone does not
    // disclose" — so it names what kind of thing this card is.
    card.source = "FROM THIS PRODUCTION — ITS BIBLE AND ITS APPROVED PANELS";
  }
  if (h.plate) card.shot = h.plate;
}

// B4 (RULE_PASS 2026-08-16): three things that reward reading, behind one
// door. Seven text roles is a document rendered as a cell, and nobody
// reads an essay inside a grid. The key question leads — it keeps its
// emphasis by being FIRST, not by being italic (B5 refuses italic
// outright: the system has two voices and they are families, not slants).
function openGrammarReader(st) {
  const ov = document.createElement("div");
  ov.className = "modal-scrim";
  ov.innerHTML = `
    <div class="modal rs-prompt-modal" role="dialog" aria-modal="true">
      <div class="modal-title">${esc(st.name)}</div>
      <p class="rs-sub mono">${esc(st.subtitle || "")}</p>
      <p class="rs-q">${esc(st.question || "")}</p>
      <p class="rs-principle"><b>Operating principle</b> ${esc(st.principle || "")}</p>
      <p class="rs-read-k mono">IMAGE-MODEL PROMPT</p>
      <pre class="rs-prompt-text mono">${esc(st.prompt || "")}</pre>
      <div class="modal-actions">
        <button class="ghost" data-f="copy">Copy the prompt</button>
        <button class="ghost" data-f="close">Close</button>
      </div>
    </div>`;
  document.body.append(ov);
  const close = () => ov.remove();
  $("[data-f=close]", ov).onclick = close;
  ov.addEventListener("click", e => { if (e.target === ov) close(); });
  $("[data-f=copy]", ov).onclick = async () => {
    try { await navigator.clipboard.writeText(st.prompt || ""); toast("Prompt copied."); }
    catch { toast("Could not copy", true); }
  };
}

// B1 (RULE_PASS 2026-08-16): ONE card, two lives, one function. The
// catalogue cell and the chosen card were two drawings of the same thing
// and were already drifting — the fix is not to reconcile them but to
// stop having two. Same reading order at both scales: PICTURE first and
// largest, at its own ratio, then the name, then the words.
//
// B4: four text roles, not seven. Canon's cards carry two or three; seven
// is a document rendered as a cell, which is why the description wrapped
// to a column an inch wide. The key question, the operating principle and
// the full prompt reward reading, and nobody reads inside a grid cell —
// they move behind `Read the grammar`.
//
// B6: a generated entry and an authored one must not look identical.
// Provenance is the FIRST line with a hairline under it; position alone
// does not disclose.
function styleCard(st, { chosen = false } = {}) {
  const shots = st.rich ? plateShots(plateKey(st)).slice(0, 3) : [];
  // B3: never pad to three. A reserved shape is forbidden unless it states
  // the blocker that keeps it empty, and a dashed cell states nothing.
  const drawn = st.plate || st.shot
    ? `<span class="rs-frame">${stylePlate(st.plate, st.shot, st.name)}</span>` : "";
  const picture = st.rich
    ? (shots.length
        ? `<span class="rs-frames" data-n="${shots.length}">${shots.map((src, i) =>
            `<span class="rs-cell"><img class="rs-thumb" src="${esc(src)}"
               alt="${esc(st.name)} reference frame ${i + 1}"
               data-lb="${esc(src)}"></span>`).join("")}</span>`
        /* A rich style with no photographed frames falls back to its drawn
           plate (user, 2026-08-22: "we lost the images on World Texture").
           Making texture and rendering document-backed set `rich`, which
           routed them down the frames path — and that path had no fallback,
           so five textures and nine rendering styles silently traded a
           diagram they HAD for a placeholder saying they had nothing.
           B3 still holds: this is not padding to three, it is the picture
           that already existed. The placeholder is for a style with
           neither. */
        : drawn || `<span class="rs-nof mono">REFERENCE FRAMES — NOT YET IN THE LIBRARY</span>`)
    : drawn;
  return `
    ${st.source ? `<span class="rs-src mono">${esc(st.source)}</span>
                   <span class="rs-seam"></span>` : ""}
    ${picture}
    <span class="rs-name">${esc(st.name)}</span>
    <span class="rs-desc">${esc(st.rich ? st.description : st.desc)}</span>
    ${st.rich && (st.films || []).length
      ? `<span class="rs-films">${esc(st.films.slice(0, 5).join(", "))}</span>` : ""}
    ${st.rich
      ? `<button type="button" class="text-act rs-prompt-link" data-prompt="${esc(st.key)}">Read the grammar</button>`
      : `<span class="rs-not mono">NOT ${esc(String(st.not).toUpperCase())}</span>`}`;
}

// The manifest may name one picture for a key or several — a style plate
// is one image, a cinematography grammar is three frames.
/* Which catalogue entry a stored anchor value IS.

   One rule, one place. The picker's own `sync()` had it and the anchor
   hero grew a second copy that matched slightly differently — the
   classic two-implementations drift, and it showed as cards wearing the
   wrong picture (user, 2026-08-31: "the anchors are not showing the
   correct preview images, which makes me wonder if they are properly
   selected at all"). They were selected correctly; the card was looking
   them up wrong.

   Exact value first. Then the captured house entry by prefix, because
   its value is re-derived from the bible on every open and a bible that
   gained a line would otherwise stop recognising its own answer. */
function styleFor(styles, value) {
  const v = String(value || "").trim();
  if (!v) return null;
  const head = t => String(t).slice(0, 110);
  return styles.find(x => x.value === v)
    || styles.find(x => x.key === "house" && x.value
         && (v.startsWith(head(x.value)) || x.value.startsWith(head(v))))
    || null;
}

/* Its picture, in the order the catalogue card itself uses: a
   photographed frame, else the drawn plate, else nothing.

   The card inlines the plate as an <svg>; the hero paints a
   background-image and needs a URL, so the same markup goes over as a
   data URI rather than being drawn a second way. `drawn` says which came
   back, because a 68x56 diagram cropped to `cover` is not the diagram.

   Before this the hero looked at photographs only, so every style whose
   plate is drawn rather than shot — five of the ten board renderings —
   showed the "nothing here" hatching while being correctly chosen. That
   is what read as a wrong picture. */
function styleArt(st) {
  if (!st) return null;
  const shots = plateShots(plateKey(st));
  if (shots.length) return { src: shots[0], drawn: false };
  // The house card's picture is a panel this production approved, carried
  // on `shot` rather than in the manifest.
  if (st.shot) return { src: st.shot, drawn: false };
  const body = PLATE[st.plate];
  if (!body) return null;
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 68 56"`
    + ` fill="none" stroke-width="1">${body}</svg>`;
  return { src: "data:image/svg+xml," + encodeURIComponent(svg), drawn: true };
}

/* A style's identity in the plate manifest.

   Rendering slot 0 is the HOUSE slot: the client renames that style's
   key to "house" and keeps the document's own key on `docKey`. The
   manifest, written against the documents, still files its photographs
   under the original — so asking for them by `key` returned nothing, and
   the first rendering style in the catalogue was the one style that
   could never show its photograph. In the picker cell as well as on the
   anchor card. */
const plateKey = st => st.docKey || st.key;

function plateShots(key) {
  const m = (PLATE_SHOTS && !PLATE_SHOTS.then) ? PLATE_SHOTS[key] : null;
  const shots = m ? (Array.isArray(m) ? m : [m]).map(f => `/style-plates/${f}`) : [];
  // This production's own example, drawn from its story (2026-10-17),
  // leads; the app's template frames follow as the fallback.
  const own = PROD_PLATES.plates?.[key];
  return own ? [own, ...shots] : shots;
}

/* Style anchor examples drawn from this production's story — one moment
   per anchor, every style applied to it (anchor_plates.py). Loaded with
   Production Design and again after a build or a redo. */
let PROD_PLATES = { plates: {}, moments: {} };
async function loadProdPlates() {
  try { PROD_PLATES = await api("/api/anchor-plates"); }
  catch { PROD_PLATES = { plates: {}, moments: {} }; }
}


// C7 (RULE_PASS_2 C, 2026-08-18): the options truncated mid-definition
// (`SCENE — one screenplay scene, slugli⌄`). The 260px cap is canon R10,
// deliberately set, so the option text is what gives — the definitions are
// already in the control's own title. An option reads as its value.
const BOARD_TYPES = [
  { value: "SCENE", label: "SCENE",
    hint: "one screenplay scene, one time of day for every panel" },
  { value: "LOCATION", label: "LOCATION",
    hint: "a place across times — time of day is chosen per panel" },
  { value: "ASSET", label: "ASSET",
    hint: "a prop, vehicle or character — neutral presentation, no scene heading" },
  { value: "LIGHTING_STUDY", label: "LIGHTING STUDY",
    hint: "derived from an approved panel — geometry locked, only light varies" },
  { value: "MASTER", label: "MASTER",
    hint: "presentation grammar — four panels, neutral, no scene heading" },
];
/* ONE definition of the vocabulary, read by both selects. The intake's
   title named three of the five and the sheet editor's named all five,
   which is the drift this file has been bitten by before — and the
   intake, where a sheet is MADE, was the one missing them. */
const boardTypeTitle = lead => lead + " " + BOARD_TYPES
  .map(t => `${t.label}: ${t.hint}.`).join(" ");
const TIMES_OF_DAY = ["DAWN", "MORNING", "DAY", "AFTERNOON", "DUSK", "EVENING", "NIGHT"];

// Camera & composition vocabulary (user 2026-08-09) — [value, label]. Values
// match store.CAMERA_FIELDS; the model-facing phrasing lives server-side in
// generate.CAMERA_*_PHRASING. Reused by the sheet editor, the panels workbench,
// and the bible-default card.
const CAMERA_ANGLES = [["EYE_LEVEL", "Eye level"], ["LOW", "Low — looks up"],
  ["HIGH", "High — looks down"], ["BIRDS_EYE", "Bird's-eye — top-down"],
  ["WORMS_EYE", "Worm's-eye — straight up"]];
const CAMERA_LENSES = [["18MM", "18mm"], ["24MM", "24mm"], ["35MM", "35mm"],
  ["50MM", "50mm"], ["85MM", "85mm"], ["135MM", "135mm"]];
const CAMERA_TILTS = [["LEVEL", "Level"], ["DUTCH", "Dutch — tilted"]];
// The azimuth axis (2026-08-13): which face of the subject the camera sees.
// No baseline — unset means the model chooses (mirrors store.CAMERA_FIELDS).
const CAMERA_ORIENTATIONS = [["FRONT", "Front"],
  ["THREE_QUARTER_FRONT", "3/4 front"], ["SIDE", "Side — profile"],
  ["THREE_QUARTER_REAR", "3/4 rear"], ["REAR", "Rear"]];
const SHOT_SCALES = [["AERIAL", "Aerial"], ["EXTREME_WIDE", "Extreme wide"],
  ["WIDE", "Wide"], ["MEDIUM", "Medium"], ["CLOSE", "Close"],
  ["EXTREME_CLOSE", "Extreme close"], ["MACRO", "Macro"], ["MICRO", "Micro"]];
const CAMERA_AXES = [
  { key: "camera_angle", f: "angle", label: "Angle", opts: CAMERA_ANGLES },
  // `unset` keeps orientation clearable even on the defaults card, which
  // renders with no blank option — the other axes always carry a value
  // there, this one legitimately has none.
  { key: "camera_orientation", f: "orient", label: "View",
    opts: CAMERA_ORIENTATIONS, unset: "— free —" },
  { key: "camera_lens", f: "lens", label: "Lens", opts: CAMERA_LENSES },
  { key: "camera_tilt", f: "tilt", label: "Tilt", opts: CAMERA_TILTS },
  { key: "scale", f: "scale", label: "Shot", opts: SHOT_SCALES },
];
// Pre-2026-08-10 lens words map onto a focal length so old settings still show.
const _LEGACY_LENS = { WIDE: "24MM", NORMAL: "50MM", TELEPHOTO: "135MM" };
const lensValue = v => _LEGACY_LENS[String(v || "").toUpperCase()] || String(v || "").toUpperCase();
// Pre-enum autofill shot words map onto the canon scale so drafted panels
// show their real value instead of "— production default —" (a save persists the
// migrated form). Mirrors store.LEGACY_SCALE.
const _LEGACY_SCALE = { FULL_BODY: "WIDE", DETAIL: "EXTREME_CLOSE" };
const scaleValue = v => _LEGACY_SCALE[String(v || "").toUpperCase()] || String(v || "").toUpperCase();


const cinemaByKey = k => CINEMA_STYLES.find(x => x.key === String(k || ""));


/* The first option is the framing the scene calls for, by name. The rest are
   the ones this cinematography uses, then every other: a framing outside the
   style is a choice, so it is offered and labelled, never hidden. */

/* What the note under the framing says (A3.2 and A3.3).

   Two facts, both of which the app knew and neither of which it said:

   WHY this row — written by the pass that read the scene, so a director
   can argue with the choice instead of overruling it blind.

   That the row FIGHTS its grammar, where it does. Not silently resolved
   and not refused: choosing an epic environmental wide under a
   subjective grammar is a decision. What is not a decision is the app
   knowing the two disagree and saying nothing, which is exactly how a
   production-wide 24mm sat under a selective-focus grammar for two
   days. */
function framingNote(panel, cam) {
  const pick = String(panel?.camera_recipe || "");
  const st = cinemaByKey(cam?.cinematography);
  const out = [];
  if (!cam?.override && recipeByKey(pick) && st?.recipes?.length && !st.recipes.includes(pick))
    out.push(`${recipeByKey(pick).name} is not a ${st.name} framing`);
  const why = String(panel?.camera_recipe_why || "").trim();
  if (why && !pick) out.push(why);
  return out.map(esc).join(" ");
}

// Engine options come from settings (built-ins plus user-added custom
// engines) so every Model dropdown stays in sync with Settings.
// Engine dropdowns offer only what can actually run (user rulings
// 2026-08-02): unconfigured engines are omitted entirely; a configured
// key that FAILED its test lists disabled with the reason; with nothing
// usable the select itself states the fix.
const providerUsable = (settings, v) => {
  const e = settings.engines?.[v];
  return !!e?.configured && e.last_test?.ok !== false;
};
// Does this engine hand the reference IMAGES to the image model, or only
// words about them? Server-declared (generate.sends_plates) so the two can
// never drift; a missing flag means yes, which is true of every engine
// that speaks the OpenAI Images API.
const sendsPlates = (settings, provider) => {
  const m = (settings.provider_meta || {})[provider];
  if (!m) return true;
  if ("plates" in m) return !!m.plates;
  if ("refs" in m) return !!m.refs;
  return true;
};


// Promote an approved render into the reference library. The dialog knows
// where the take came from: role prefilled, title suggested from the panel
// context and its required objects — most promotions are confirm-and-done.
async function promoteDialog(specId, c) {
  let panel = null;
  try { panel = (await api(`/api/specs/${specId}`)).spec.panels
    .find(p => p.id === c.panel_id) || null; } catch { /* prefill only */ }
  const prefillTitle = [c.panel_id, panel?.title || panel?.purpose || ""]
    .filter(Boolean).join(" ").replace(/[^\w\s-]/g, "").trim().slice(0, 48);
  const r = await roleDialog({
    title: "Save as a reference",
    body: "New takes can match this picture. Give it the name of a reference you have, and it joins that one.",
    prefillHead: "SCENE_REFERENCE",
    prefillTitle,
    extras: panel ? (panel.required_objects || []).slice(0, 4) : [],
    fields: [
      { name: "notes", label: "Notes", placeholder: "e.g. which screenplay scene this anchors" },
      { name: "controls", label: "Controls", placeholder: "comma-separated, optional" },
    ],
    confirmLabel: "Save",
  });
  if (r === null || !r.role) return;
  try {
    const ref = await api(`/api/specs/${specId}/candidates/${c.candidate_id}/promote`,
      { method: "POST", json: { role: r.role, notes: r.notes, controls: r.controls } });
    toast(`Saved to Reference as ${ref.id}`);
    // If the title names a cast/subject card, link the reference to it so
    // the card mosaic and the library stay one view of the same canon.
    try {
      const subjects = await api("/api/subjects");
      const match = subjects.find(s => s.name.toUpperCase() === r.title.toUpperCase());
      if (match) {
        await api(`/api/subjects/${match.id}/link`, { method: "POST", json: { ref_id: ref.id } });
        toast(`${ref.id} also linked to ${match.name}'s card.`);
      }
    } catch { /* the promotion itself already succeeded */ }
  } catch (err) { toast(err.message, true); }
}

/* ------------------------------------------------------------------ start */

// Production switcher (PRODUCTIONS_PLAN M4): switching is navigation, so
// it lives on the production name itself. Every row previews where that
// production stands — switching is an informed move — and the create gap
// closes here: + New production is always one click away.
(() => {
  const sub = $("#brand-project");
  sub.classList.add("brand-switch");
  sub.title = "Switch production";
  let menu = null;
  const close = () => { menu?.remove(); menu = null; };
  document.addEventListener("click", e => {
    if (menu && !e.target.closest(".proj-menu") && e.target !== sub) close();
  });
  sub.onclick = async () => {
    if (sub.querySelector("input")) return;  // mid-rename
    if (menu) { close(); return; }
    const pr = await api("/api/projects/summary");
    menu = document.createElement("div");
    menu.className = "proj-menu";
    menu.innerHTML = `<div class="pm-head mono">SWITCH PRODUCTION</div>`
      + pr.projects.map(p => `
      <button class="proj-item ${p.active ? "open" : ""}" data-slug="${esc(p.slug)}" ${p.active ? "disabled" : ""}>
        <span class="pm-row">
          <span class="pm-name">${esc(p.name.toUpperCase())}</span>
          ${p.active ? '<span class="pm-chip open mono">OPEN</span>'
            : p.backup_chip ? `<span class="pm-chip stale mono">${esc(p.backup_chip)}</span>` : ""}
        </span>
        <span class="pm-sub mono">${esc(p.preview || "")}</span>
      </button>`).join("")
      + `<div class="pm-div"></div>
         <button class="text-act pm-new">+ New production</button>
         <button class="text-act proj-manage">Manage productions…</button>`;
    $(".brand").appendChild(menu);
    $$(".proj-item:not([disabled])", menu).forEach(b => b.onclick = async () => {
      try {
        await api("/api/projects/activate", { method: "POST", json: { slug: b.dataset.slug } });
        location.reload();
      } catch (err) { toast(err.message, true); }
    });
    // Never a form in the menu — navigate to the library with the name
    // field ready to type into.
    $(".pm-new", menu).onclick = async () => {
      close();
      await showView("projects");
      $("#proj-name")?.focus();
    };
    $(".proj-manage", menu).onclick = () => { close(); showView("projects"); };
  };
})();

// Header rename (PRODUCTIONS_PLAN M5): the canonical inline rename —
// the same helper as the library cards. The pencil reveals on hover but
// stays in the accessibility tree for keyboard and touch.
$("#brand-rename").onclick = () =>
  inlineRename($("#brand-project"), async name => {
    const r = await api("/api/projects/rename", { method: "POST", json: { name } });
    toast(`Production named "${r.name}".`);
    return r.name.toUpperCase();
  });

initLightbox();

// First run (PRODUCTIONS_PLAN M6): with no productions and nothing in the
// root layout, the app opens on naming the show — the pipeline band waits
// until there is a production to stand in.
async function boot() {
  // Debug page-text rewrites load first so the first render is already
  // corrected; fire-and-forget chip for text-edit mode.
  loadTextOverrides().then(() => applyTextOverrides());
  updateTextEditChip();
  watchForUpdates();
  let first = false;
  try {
    const pr = await api("/api/projects");
    first = pr.first_run;
    uiLoad(pr.active || "");
  } catch { uiLoad(""); /* boot anyway */ }
  if (!first) {
    // Deep-link support: a pasted path (/panels/SPEC-0001, /boards/…)
    // outranks the remembered view; "/" reopens exactly where the app
    // was left. Legacy #view hashes still land, then read as paths.
    const routed = applyRoute(location.pathname);
    const stored = uiGet("view", "status");
    const hashView = location.hash.slice(1).split("/")[0];
    showView(routed
      || (Object.hasOwn(views, hashView) ? hashView
        : Object.hasOwn(views, stored) ? stored : "status"),
      { push: false });
    return;
  }
  $("#nav").classList.add("hidden");
  useTemplate("tpl-firstrun");
  $("#firstrun-form").addEventListener("submit", async e => {
    e.preventDefault();
    const name = $("#firstrun-name").value.trim();
    if (!name) return toast("Give the production a name first.", true);
    try {
      await api("/api/projects", { method: "POST", json: { name } });
      location.reload();
    } catch (err) { toast(err.message, true); }
  });
  $("#firstrun-restore").onclick = () => $("#firstrun-zip").click();
  $("#firstrun-zip").addEventListener("change", async () => {
    const f = $("#firstrun-zip").files[0];
    if (!f) return;
    const fd = new FormData();
    fd.append("file", f);
    try {
      const r = await api("/api/projects/restore", { method: "POST", body: fd });
      await api("/api/projects/activate", { method: "POST", json: { slug: r.slug } });
      location.reload();
    } catch (err) { toast(err.message, true); }
  });
  $("#firstrun-name").focus();
}

boot();
