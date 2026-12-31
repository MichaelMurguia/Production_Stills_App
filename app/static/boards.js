/* Stage 05, Boards. Every approved scene has a board, and it is always
   current: this page draws it live from the approved takes, and the user
   arranges it and exports it. The export is drawn by app/sheet_render.py
   from the same numbers. */

/* layout. The same arithmetic as app/sheet.py, because a drag cannot wait
   for the server; tests/test_board_layout.py runs both and compares. */
const boLay = {
  FW: 3479, FH: 1673, X: 180, Y: 339, W: 3840, H: 2160, LIST: 672, BAND: 190,
  copy: o => JSON.parse(JSON.stringify(o)),
  // Rows without empty ones, their sizes adding up to 1.
  norm(rows) {
    rows.forEach(r => { r.cols = r.cols.filter(c => c.cells.length); });
    rows = rows.filter(r => r.cols.length);
    const share = (l, k) => { const t = l.reduce((a, o) => a + o[k], 0) || 1; l.forEach(o => { o[k] /= t; }); };
    share(rows, "h");
    rows.forEach(r => { share(r.cols, "w"); r.cols.forEach(c => share(c.cells, "h")); });
    return rows;
  },
  rects(rows) {
    const out = {};
    let y = 0;
    rows.forEach((r, ri) => {
      let x = 0;
      r.cols.forEach((c, ci) => {
        let cy = y;
        c.cells.forEach((k, ki) => { out[k.id] = { x, y: cy, w: c.w, h: r.h * k.h, ri, ci, ki }; cy += r.h * k.h; });
        x += c.w;
      });
      y += r.h;
    });
    return out;
  },
  ids: rows => rows.flatMap(r => r.cols.flatMap(c => c.cells.map(k => k.id))),
  // The part of a picture its frame shows. It grows back out when the frame
  // changes shape.
  window(crop, asp, w, h) {
    const c = crop || {}, fx = c.x || 0, fy = c.y || 0, fw = c.w || 1, fh = c.h || 1;
    let a = fw, b = a * w / (asp * h);
    if (b < fh) { b = fh; a = asp * h * b / w; }
    if (a > 1) { a = 1; b = w / (asp * h); }
    if (b > 1) { b = 1; a = asp * h / w; }
    a = Math.min(1, a); b = Math.min(1, b);
    return { x: Math.min(1 - a, Math.max(0, fx + fw / 2 - a / 2)), y: Math.min(1 - b, Math.max(0, fy + fh / 2 - b / 2)), w: a, h: b };
  },
  // How far a straightened picture is zoomed so its corners stay filled.
  turned(rot, asp) { const r = Math.abs((rot || 0) * Math.PI / 180); return Math.cos(r) + Math.max(asp, 1 / asp) * Math.sin(r); },
  frame: (r, g) => ({ w: Math.max(40, r.w * boLay.FW - g), h: Math.max(40, r.h * boLay.FH - g) }),
  // How far the whole layout shrinks so that no picture is ever enlarged.
  sharp(rows, g, crops, sizes, scale = 1) {
    const R = boLay.rects(rows);
    let k = 1;
    for (const id of Object.keys(R)) {
      const t = sizes[id];
      if (!t) continue;
      const f = boLay.frame(R[id], g), a = f.w / f.h;
      k = Math.min(k, boLay.window(crops[id], a, t.w, t.h).w * t.w / boLay.turned(crops[id]?.rotate, a) / (f.w * scale));
    }
    return k;
  },
  at(rows, id) { const r = boLay.rects(rows)[id]; return r ? { ri: r.ri, ci: r.ci, ki: r.ki } : null; },
  drop(rows, id) {
    const st = boLay.copy(rows), p = boLay.at(st, id);
    if (p) st[p.ri].cols[p.ci].cells.splice(p.ki, 1);
    return boLay.norm(st);
  },
  // Where a picture let go here would land: a row of its own between two
  // rows, or beside the picture under it, on the nearest side.
  landing(x, y, rows) {
    let yy = 0;
    const edges = [0, ...rows.map(r => yy += r.h)];
    const row = edges.findIndex(e => Math.abs(y - e) < .035);
    if (row >= 0) return { at: row };
    const R = boLay.rects(rows);
    for (const id of Object.keys(R)) {
      const r = R[id];
      if (x < r.x || x > r.x + r.w || y < r.y || y > r.y + r.h) continue;
      const u = (x - r.x) / r.w, v = (y - r.y) / r.h;
      return { to: id, side: [["l", u], ["r", 1 - u], ["t", v], ["b", 1 - v]].sort((a, b) => a[1] - b[1])[0][0] };
    }
    return { at: rows.length };
  },
  put(rows, id, where = {}) {
    const st = boLay.drop(rows, id), p = where.to && boLay.at(st, where.to);
    if (!p) {
      st.splice(Math.min(where.at ?? st.length, st.length), 0, { h: st.length ? 1 / st.length : 1, cols: [{ w: 1, cells: [{ id, h: 1 }] }] });
      return boLay.norm(st);
    }
    const r = st[p.ri], c = r.cols[p.ci], after = where.side === "r" || where.side === "b" ? 1 : 0;
    if (where.side === "l" || where.side === "r") { c.w /= 2; r.cols.splice(p.ci + after, 0, { w: c.w, cells: [{ id, h: 1 }] }); }
    else { const q = c.cells[p.ki]; q.h /= 2; c.cells.splice(p.ki + after, 0, { id, h: q.h }); }
    return boLay.norm(st);
  },
  swap(rows, a, b) {
    const st = boLay.copy(rows);
    st.forEach(r => r.cols.forEach(c => c.cells.forEach(k => { k.id = k.id === a ? b : k.id === b ? a : k.id; })));
    return st;
  },
  // The picture next to this one, that way.
  beside(rows, id, d) {
    const R = boLay.rects(rows), r = R[id], e = .002;
    let best = "", least = 99;
    if (r) for (const o of Object.keys(R)) {
      if (o === id) continue;
      const q = R[o], side = d === "l" || d === "r";
      const over = side ? Math.min(r.y + r.h, q.y + q.h) - Math.max(r.y, q.y) : Math.min(r.x + r.w, q.x + q.w) - Math.max(r.x, q.x);
      const gap = { l: r.x - q.x - q.w, r: q.x - r.x - r.w, u: r.y - q.y - q.h, d: q.y - r.y - r.h }[d];
      if (over <= e || gap < -e) continue;
      const s = gap * 10 + (side ? Math.abs(q.y - r.y) : Math.abs(q.x - r.x));
      if (s < least) { least = s; best = o; }
    }
    return best;
  },
  // One picture larger or smaller, the others giving or taking the room.
  size(rows, id, f) {
    const st = boLay.copy(rows), p = boLay.at(st, id);
    const go = (l, i, k, m) => {
      if (l.length < 2) return;
      const v = Math.min(1 - m * (l.length - 1), Math.max(m, l[i][k] * f)), rest = 1 - l[i][k];
      l.forEach((x, j) => { x[k] = j === i ? v : x[k] * (1 - v) / rest; });
    };
    go(st[p.ri].cols, p.ci, "w", Math.min(.12, 1 / st[p.ri].cols.length));
    go(st, p.ri, "h", Math.min(.14, 1 / st.length));
    go(st[p.ri].cols[p.ci].cells, p.ki, "h", Math.min(.2, 1 / st[p.ri].cols[p.ci].cells.length));
    return boLay.norm(st);
  },
  // Move the bar between two neighbours; only those two change.
  bar(rows, name, dx, dy) {
    const [kind, a, i, j] = name.split(":").map((v, n) => n ? +v : v), st = boLay.copy(rows);
    const move = (l, n, k, by, m) => {
      const both = l[n][k] + l[n + 1][k], least = Math.min(m, both / 2);
      l[n][k] = Math.min(both - least, Math.max(least, l[n][k] + by));
      l[n + 1][k] = both - l[n][k];
    };
    if (kind === "r") move(st, a, "h", dy, .14);
    if (kind === "c") move(st[a].cols, i, "w", dx, .1);
    if (kind === "s") move(st[a].cols[i].cells, j, "h", dy / st[a].h, .15);
    return st;
  },
};
/* end layout */

const BO_INK = {
  dark: { bg: "#131418", ink: "#e8e5dd", dim: "#a9a69e", line: "#d8a24a" },
  paper: { bg: "#ece4d2", ink: "#28221a", dim: "#5f5545", line: "#a6763a" },
  tech: { bg: "#101216", ink: "#e2e6eb", dim: "#a2abb6", line: "#5ea0d0" },
};
const BO_SIZES = [["4K screen", 3840, 2160], ["4K cinema", 4096, 2304], ["Print", 4500, 2400]];
// What one change can touch. They are saved, undone and redone together.
const BO_KEEP = ["rows", "gutter", "style", "show", "crops", "kept"];
const bo = { list: [], b: null, sel: "", drag: null, saving: null, more: false, bad: null, turn: 0, was: {}, limit: false };
const boHost = () => activeView === "assembly" ? $("#bo") : null;
const boPc = v => `${(v * 100).toFixed(3)}%`;
const boSnap = b => boLay.copy(Object.fromEntries(BO_KEEP.map(k => [k, b[k]])));
const boPast = b => bo.was[b.id] ||= { past: [], next: [] };
const boName = (b, id) => `${id} ${b.panels[id]?.name || ""}`.trim();
const boSrc = (t, size) => `/api/specs/${encodeURIComponent(t.spec_id)}/candidates/${encodeURIComponent(t.candidate_id)}/image?v=${t.pixels || 0}&size=${size}`;
const boSizes = b => Object.fromEntries(Object.entries(b.panels).filter(([, p]) => p.take).map(([id, p]) => [id, p.take]));
const boSharp = (b, rows = b.rows, scale = 1) => boLay.sharp(rows, b.gutter, b.crops, boSizes(b), scale);
// A change may not make the rest of the board shrink.
const boFits = (b, rows) => boSharp(b, rows) >= Math.min(.999, boSharp(b) - .004);

/* ---- what is missing, and the state of a board ---- */

function boNeed(b, id) {
  const p = b.panels[id];
  if (!p || p.state === "none") return { say: "No picture yet", go: "Render it" };
  if (p.state === "pick") return p.waiting === 1 ? { say: "1 picture to approve", go: "Review it" }
    : { say: `${p.waiting} pictures to choose from`, go: "Choose one" };
  if (p.state === "old") return { say: "Its description changed after you approved this picture.", on: "Description changed", go: "Render again", keep: true };
  return null;
}
const boIds = b => boLay.ids(b.rows).sort();
const boMissing = b => boIds(b).filter(id => boNeed(b, id));
const boOff = b => { const on = boIds(b); return Object.keys(b.panels).filter(id => !on.includes(id) && !(["PALETTE", "MATERIALS"].includes(id) && b.panels[id].state !== "ok")); };
function boState(b) {
  const n = boMissing(b).length;
  if (n || !b.rows.length) return [n === 1 ? "1 picture to go" : `${n} pictures to go`, ""];
  if (!b.locked) return ["Breakdown open for changes", ""];
  if (!b.exports.length) return ["Ready to export", "bo-ok"];
  return b.changed ? ["Changed since the last export", ""] : ["Exported", "bo-ok"];
}

/* ---- the board, as percentages of its page, so it draws at any size ---- */

function boPage(b, size = BO_SIZES[0]) {
  const scale = Math.min(size[1] / boLay.W, size[2] / boLay.H), pad = (size[1] / scale - boLay.W) / 2;
  const list = b.style === "tech" && b.show.panel_list;
  const bands = b.style === "dark" ? [] : [b.show.swatches && b.swatches, b.show.materials && b.materials].filter(x => x && x.length);
  return { scale, x: boLay.X + pad, W: size[1] / scale + (list ? boLay.LIST : 0), H: boLay.H + boLay.BAND * bands.length, list, bands };
}
function boFrames(b, pg, rows = b.rows) {
  const R = boLay.rects(rows), k = boSharp(b, rows, pg.scale), g = b.gutter;
  const ox = pg.x + (1 - k) * boLay.FW / 2, oy = boLay.Y + (1 - k) * boLay.FH / 2;
  const of = r => { const f = boLay.frame(r, g); return { l: ox + (r.x * boLay.FW + g / 2) * k, t: oy + (r.y * boLay.FH + g / 2) * k, w: f.w * k, h: f.h * k }; };
  return { k, R, of, ox, oy, box: f => `left:${boPc(f.l / pg.W)};top:${boPc(f.t / pg.H)};width:${boPc(f.w / pg.W)};height:${boPc(f.h / pg.H)}` };
}
function boImg(crop, asp, t) {
  const v = boLay.window(crop, asp, t.w, t.h), rot = crop?.rotate || 0;
  return `left:${boPc(-v.x / v.w)};top:${boPc(-v.y / v.h)};width:${boPc(1 / v.w)};height:${boPc(1 / v.h)}`
    + (rot ? `;transform-origin:${boPc(v.x + v.w / 2)} ${boPc(v.y + v.h / 2)};transform:rotate(${rot}deg) scale(${boLay.turned(rot, asp).toFixed(4)})` : "");
}

/* `live`: the board being worked on, with names, needs and handles. */
function boFace(b, { size, live = false, img = "md" } = {}) {
  const pg = boPage(b, size), F = boFrames(b, pg), S = BO_INK[b.style], u = n => `${(n / pg.W * 100).toFixed(3)}cqw`;
  const n = b.name.length, big = n <= 46 ? 104 : Math.max(60, Math.min(92, 92 * 58 / n)), room = 1 - 2 * pg.x / pg.W;
  const line = (cls, st, top, px, words, wide, color) => `<p class="${cls}" style="${st};top:${boPc(top / pg.H)};font-size:${u(px)};max-width:${boPc(room * wide)}${color ? `;color:${color}` : ""}">${esc(words)}</p>`;
  const side = `left:${boPc(pg.x / pg.W)}`, end = `right:${boPc(pg.x / pg.W)}`, ids = Object.keys(F.R).sort();
  const cells = ids.map(id => {
    const f = F.of(F.R[id]), p = b.panels[id] || {}, need = boNeed(b, id);
    const cls = `bf-c${p.take ? "" : " no"}${need && p.take && live ? " rev" : ""}${live && bo.sel === id ? " on" : ""}`;
    const said = need ? need.on || need.say : "";
    return `<div class="${cls}" style="${F.box(f)}"${live ? ` data-c="${esc(id)}" role="button" tabindex="0" aria-pressed="${bo.sel === id}" aria-label="${esc(boName(b, id) + (need ? `. ${need.say}` : ""))}"` : ""}>${
      p.take ? `<img src="${boSrc(p.take, img)}" alt="" draggable="false" style="${boImg(b.crops[id], f.w / f.h, p.take)}">` : ""}${
      b.style === "tech" ? `<span class="bf-n">${esc(id)}</span>` : ""}${
      live && need ? `<span class="bo-need"><b>${esc(id)}</b>${esc(said)}</span>` : ""}${
      live ? `<span class="bo-nm">${esc(boName(b, id))}</span>` : ""}</div>`;
  }).join("");
  const cell = boLay.FW / 6;
  const bands = pg.bands.map((band, r) => band.map((s, i) => `<div class="bf-s" style="left:${boPc((pg.x + i * cell) / pg.W)};top:${boPc((2062 + r * boLay.BAND) / pg.H)};width:${boPc((cell - 12) / pg.W)};font-size:${u(50)}"><i style="${
    s.hex ? `background:${esc(s.hex)}` : `background:url('/api/references/${encodeURIComponent(s.id)}/image?size=md') center/cover`}"></i><span>${esc(s.name)}</span></div>`).join("")).join("");
  const step = Math.min(172, (boLay.FH - 6) / Math.max(ids.length, 1));
  const list = pg.list ? ids.map((id, i) => `<div class="bf-r${step > 150 ? "" : " one"}" style="left:${boPc((pg.x + boLay.FW + 56) / pg.W)};top:${boPc((345 + i * step) / pg.H)};width:${boPc(560 / pg.W)};font-size:${u(Math.min(50, step * .62))};border-color:${S.dim}"><b>${esc(id)}</b><span>${esc(b.panels[id]?.name || "")}</span></div>`).join("") : "";
  return `<div class="bf${b.style === "tech" ? " bf-grid" : ""}" style="aspect-ratio:${pg.W}/${pg.H};background-color:${S.bg};color:${S.ink}">${
    line("bf-t", side, 72, big, b.name.toUpperCase(), 1)}${line("bf-t", side, 228, 56, b.production.toUpperCase(), .36, S.dim)}${
    b.heading ? line("bf-t", end, 228, 56, b.heading, .6, S.dim) : ""}<i class="bf-l" style="${side};${end};top:${boPc(312 / pg.H)};background:${S.line}"></i>${cells}${bands}${list}${
    live ? `<div class="bo-hds"></div><div class="bo-gh" hidden></div>` : ""}</div>`;
}

/* ---- opening the page ---- */

async function renderAssembly() {
  const turn = ++bo.turn, late = () => turn !== bo.turn || activeView !== "assembly";
  while (bo.saving) await bo.saving;
  if (late()) return;
  if (!$("#bo")) {
    $("#main").innerHTML = `<section class="view pz bo" id="bo"></section>`;
    const host = $("#bo");
    host.addEventListener("click", boClick);
    host.addEventListener("change", boChange);
    host.addEventListener("input", boInput);
    host.addEventListener("keydown", boKey);
    host.addEventListener("pointerdown", boDown);
    host.addEventListener("pointermove", boMove);
    host.addEventListener("pointerup", boUp);
    host.addEventListener("pointercancel", () => boQuit());
  }
  let list;
  try { list = await api("/api/boards"); }
  catch { if (!late()) notLoaded($("#bo"), renderAssembly); return; }
  if (late()) return;
  // A change that could not be saved is still here, and still on the page.
  const mine = bo.bad && bo.bad.b;
  bo.list = mine ? list.map(b => b.id === mine.id ? mine : b) : list;
  bo.b = [uiGet("asmSpec", ""), baseOf(uiGet("asmSpec", ""))].map(id => bo.list.find(b => b.id === id)).find(Boolean) || null;
  bo.list.forEach(boReady);
  if (bo.b && !boLay.ids(bo.b.rows).includes(bo.sel)) bo.sel = "";
  if (!bo.b) bo.sel = "";
  uiSet("asmSpec", bo.b ? bo.b.id : "");
  if (!bo.b?.exports.some(x => x.id === uiGet("drilledBoard", ""))) uiSet("drilledBoard", "");
  syncUrl(false);
  boOpeners();
  boDraw();
}
// The pictures kept although their description changed, so that keeping one
// can be undone like any other change.
function boReady(b) {
  if (b.kept) return;
  b.kept = Object.fromEntries(Object.entries(b.panels).filter(([, p]) => p.kept).map(([id, p]) => [id, p.take.candidate_id]));
  b.onServer = b.kept;
}
function boOpeners() {
  for (const k of Object.keys(MODAL_OPENERS)) if (k === "export" || k.startsWith("crop-")) delete MODAL_OPENERS[k];
  if (!bo.b) return;
  MODAL_OPENERS.export = () => { if (!boStop(bo.b)) boExport(); };
  for (const id of boIds(bo.b)) if (bo.b.panels[id].take) MODAL_OPENERS[`crop-${id}`] = () => { bo.sel = id; boDraw(); boCrop(); };
}
const boStop = b => boMissing(b).length > 0 || !b.locked || !b.rows.length;
function boOpen(id) {
  uiSet("asmSpec", id); uiSet("drilledBoard", "");
  bo.sel = "";
  scrollTo(0, 0);
  return showView("assembly");
}

/* ---- every change goes through here, so every change can be undone ---- */

function boEdit(make, sel) {
  const b = bo.b, was = boSnap(b), h = boPast(b), change = make(b);
  if (!change) return;
  Object.assign(b, change);
  h.past = [...h.past, was].slice(-50);
  h.next = [];
  if (sel !== undefined) bo.sel = sel;
  boSettle(b);
  boSave();
}
function boStep(back) {
  const b = bo.b, h = boPast(b), [from, to] = back ? [h.past, h.next] : [h.next, h.past];
  if (!from.length) return;
  to.push(boSnap(b));
  Object.assign(b, from.pop());
  if (!boLay.ids(b.rows).includes(bo.sel)) bo.sel = "";
  boSettle(b);
  boSave();
}
function boSettle(b) {
  for (const [id, p] of Object.entries(b.panels)) {
    if (p.state === "ok" && p.kept && !b.kept[id]) Object.assign(p, { state: "old", kept: false });
    else if (p.state === "old" && b.kept[id]) Object.assign(p, { state: "ok", kept: true });
  }
  if (b.exports.length) b.changed = true;      // until the server has compared them
  boOpeners();
  boDraw();
}

/* One save at a time. A change made during a save is sent after it, and the
   newest state always wins, so quick changes are never lost. */
function boSave() {
  if (bo.saving) { bo.more = true; return bo.saving; }
  const b = bo.b;
  bo.bad = null;
  bo.saving = (async () => {
    const ready = b.missing.length;
    try {
      do {
        bo.more = false;
        const sent = boSnap(b), had = b.onServer, keep = id => `/api/specs/${encodeURIComponent(b.id)}/board-keeps/${id}`;
        for (const [id, cid] of Object.entries(sent.kept)) if (!had[id]) await api(keep(id), { method: "PUT", json: { candidate_id: cid } });
        for (const id of Object.keys(had)) if (!sent.kept[id]) await api(keep(id), { method: "DELETE" });
        b.onServer = sent.kept;
        const { kept, ...change } = sent;
        const got = await api(`/api/boards/${encodeURIComponent(b.id)}`, { method: "PUT", json: { ...change, rev: b.rev } });
        b.rev = got.rev;
        if (!bo.more) Object.assign(b, got);
      } while (bo.more);
    } catch (err) { bo.bad = { b, clash: err.status === 409, say: err.status && !err.gateway ? err.message : "The app couldn’t be reached. Keep this page open." }; if (err.offline) whenBack("board", () => bo.bad && boSave()); }
    bo.saving = null;
    if (ready !== b.missing.length) updateBand();
    boDraw();
  })();
  boTools();
  return bo.saving;
}
addEventListener("beforeunload", e => { if (bo.saving || bo.bad) e.preventDefault(); });
// Back from another window: show what was approved there.
document.addEventListener("visibilitychange", () => {
  if (!document.hidden && boHost() && !bo.drag && !bo.saving && !bo.bad && !_modals.length) renderAssembly();
});

/* ---- drawing ---- */

function boDraw() {
  const host = boHost();
  if (!host || bo.drag || bo.gutter != null) return;
  const on = document.activeElement, key = host.contains(on) ? ["a", "i", "c"].map(k => on.dataset[k] ?? "") : null;
  const b = bo.b;
  if (!b) host.innerHTML = bo.list.length ? boGrid() : `<main class="bo-m"><div class="bo-em"><h2>No boards yet</h2><p>A board is one picture sheet for a scene, made from its approved panels. Each approved scene breakdown gets one here by itself.</p><button type="button" class="pz-b main lg" data-a="breakdowns">Go to Scene Breakdowns</button></div></main>`;
  else {
    if (!$(".bo-w", host) || host.dataset.id !== b.id) {
      host.dataset.id = b.id;
      host.innerHTML = `<div class="pz-bar bo-bar"></div><main class="bo-m"><div class="bo-w"><div class="bo-l"><div class="bo-st"></div><div class="bo-tl"></div><p class="bo-hint" role="status"></p></div><div class="bo-r"></div></div></main>`;
    }
    boBar(); boStage(); boTools(); boSide();
  }
  if (key && !host.contains(document.activeElement)) {
    const same = $$("[data-a],[data-c]", host).find(e => !e.disabled && ["a", "i", "c"].every((k, n) => (e.dataset[k] ?? "") === key[n]));
    (same || (bo.sel && $(`[data-c="${bo.sel}"]`, host)) || $(".bo-r button:not(:disabled)", host))?.focus({ preventScroll: true });
  }
  boViewer();
}
const boGrid = () => `<div class="pz-bar bo-bar"><h2 class="bo-h">Boards</h2><span class="bo-say">One picture sheet for each scene, made from its approved panels</span></div>
  <main class="bo-m"><div class="bo-g">${bo.list.map(b => { const [say, cls] = boState(b); return `<button type="button" class="bo-cd" data-a="open" data-i="${esc(b.id)}">${boFace(b, { img: "thumb" })}<b>${esc(b.name)}</b><span class="${cls}">${say}</span></button>`; }).join("")}</div></main>`;
function boBar() {
  const b = bo.b, [say, cls] = boState(b);
  $(".bo-bar", boHost()).innerHTML = `<button type="button" class="pz-b bo-bk" data-a="all">All boards</button><select class="sw-sel" data-a="scene" aria-label="Scene">${
    bo.list.map(x => `<option value="${esc(x.id)}"${x === b ? " selected" : ""}>${esc(x.name)}</option>`).join("")}</select><span class="pz-sp"></span><span class="bo-say ${cls}">${say}</span><button type="button" class="pz-b main bo-ex" data-a="export"${boStop(b) ? " disabled" : ""}>Export</button>`;
}
function boStage() {
  const st = $(".bo-st", boHost()), pg = boPage(bo.b);
  st.className = `bo-st ${bo.b.style}`;
  st.style.setProperty("--r", (pg.W / pg.H).toFixed(4));
  st.innerHTML = boFace(bo.b, { live: true });
  boBars(bo.b.rows);
}
// Move what is drawn, without drawing the pictures again.
function boPlace(rows, up = null) {
  const b = bo.b, pg = boPage(b), F = boFrames(b, pg, rows), st = $(".bo-st", boHost());
  for (const e of $$(".bf-c", st)) {
    const id = e.dataset.c, t = b.panels[id]?.take;
    let f = F.of(F.R[id]);
    if (up?.id === id) {
      $(".bo-gh", st).style.cssText = F.box(f);
      const own = boFrames(b, pg).of(boLay.rects(b.rows)[id]), w = Math.min(own.w, 900), h = w * own.h / own.w;
      f = { l: pg.x + up.x * boLay.FW - w / 2, t: boLay.Y + up.y * boLay.FH - h / 2, w, h };
    }
    e.style.cssText = F.box(f);
    const img = $("img", e);
    if (img) img.style.cssText = boImg(b.crops[id], f.w / f.h, t);
    e.classList.toggle("up", up?.id === id);
  }
  $(".bo-gh", st).hidden = !up;
  st.classList.toggle("mv", !!up);
  if (!up) boBars(rows);
}
function boBars(rows) {
  const b = bo.b, pg = boPage(b), F = boFrames(b, pg, rows), half = b.gutter / 2 * F.k, out = [];
  const add = (l, t, w, h, dir, name) => {
    const f = F.of({ x: l, y: t, w, h });
    out.push(`<div class="bo-hd ${dir}" data-h="${name}" style="${dir === "v"
      ? `left:calc(${boPc((f.l - half) / pg.W)} - 13px);top:${boPc(f.t / pg.H)};width:26px;height:${boPc(f.h / pg.H)}`
      : `top:calc(${boPc((f.t - half) / pg.H)} - 13px);left:${boPc(f.l / pg.W)};height:26px;width:${boPc(f.w / pg.W)}`}"><i></i></div>`);
  };
  let y = 0;
  rows.forEach((r, ri) => {
    let x = 0;
    if (ri) add(0, y, 1, r.h, "h", `r:${ri - 1}:0:0`);
    r.cols.forEach((c, ci) => {
      if (ci) add(x, y, c.w, r.h, "v", `c:${ri}:${ci - 1}:0`);
      let cy = y;
      c.cells.forEach((k, ki) => { if (ki) add(x, cy, c.w, r.h * k.h, "h", `s:${ri}:${ci}:${ki - 1}`); cy += r.h * k.h; });
      x += c.w;
    });
    y += r.h;
  });
  $(".bo-hds", boHost()).innerHTML = out.join("");
}
function boTools() {
  const host = boHost(), b = bo.b, tl = host && $(".bo-tl", host);
  if (!tl || !b) return;
  const h = boPast(b), saved = bo.bad?.b === b ? "Not saved" : bo.saving ? "Saving" : "Every change is saved";
  // The slider in the user's hand is not replaced while it is being moved.
  if (!$("[data-a=gutter]", tl)) tl.innerHTML = `<button type="button" class="pz-b" data-a="undo">Undo</button><button type="button" class="pz-b" data-a="redo">Redo</button><button type="button" class="pz-b" data-a="arrange">Arrange for me</button><label>Style <select class="pz-sel" data-a="style"><option value="dark">Dark</option><option value="paper">Paper</option><option value="tech">Technical</option></select></label><label class="bo-sp">Spacing <input type="range" min="0" step="6" data-a="gutter" aria-label="Space between pictures"></label><span class="pz-sp"></span><span class="bo-say bo-sv" role="status"></span>`;
  $("[data-a=undo]", tl).disabled = !h.past.length;
  $("[data-a=redo]", tl).disabled = !h.next.length;
  $("[data-a=style]", tl).value = b.style;
  const g = $("[data-a=gutter]", tl);
  g.max = Math.max(120, b.gutter);
  if (bo.gutter == null) g.value = b.gutter;
  $(".bo-sv", tl).textContent = saved;
  boHint();
}
function boHint() {
  const d = bo.drag, p = $(".bo-hint", boHost());
  const say = d?.limit ? "That’s as large as the picture stays sharp." : d?.moved ? "Let go to place it in the dashed frame." : "Drag a picture to move it. Drag the bar between two to resize them.";
  if (p && p.dataset.say !== say) { p.dataset.say = say; p.innerHTML = `<span class="dk">${say}</span><span class="ph">Tap a picture to move, resize or crop it.</span>`; }
}

const boThumb = (b, id) => { const t = b.panels[id]?.take; return `<span class="th${t ? "" : " no"}">${t ? `<img src="${boSrc(t, "thumb")}" alt="">` : ""}</span>`; };
const boArrow = turn => `<svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="2" style="transform:rotate(${turn}deg)" aria-hidden="true"><path d="M1 9h15M10 3l6 6-6 6"></path></svg>`;
const boSame = (a, b) => JSON.stringify(boLay.ids(a)) === JSON.stringify(boLay.ids(b)) && Object.entries(boLay.rects(a)).every(([id, r]) => { const q = boLay.rects(b)[id]; return ["x", "y", "w", "h"].every(k => Math.abs(r[k] - q[k]) < 1e-6); });

function boSide() {
  const b = bo.b, need = boMissing(b), ids = boIds(b), off = boOff(b), out = [];
  if (!b.locked) out.push(`<section class="bo-nt"><b>The breakdown is open for changes</b><p>Approve it again to export this board.</p><button type="button" class="pz-b" data-a="breakdown">Open the breakdown</button></section>`);
  if (bo.bad?.b === b) out.push(`<section class="bo-nt bad" role="alert"><b>Your last change isn’t saved</b><p>${esc(bo.bad.say)}</p><button type="button" class="pz-b" data-a="${bo.bad.clash ? "reload" : "again"}">${bo.bad.clash ? "Load the newer board" : "Try again"}</button></section>`);
  if (bo.sel) out.push(boPicked(b, bo.sel));
  else if (need.length) {
    out.push(`<section><h2>${need.length === 1 ? "1 picture to go" : `${need.length} pictures to go`}</h2>${need.map((id, n) => {
      const x = boNeed(b, id);
      return `<div class="bo-i nd">${boThumb(b, id)}<div><b>${esc(boName(b, id))}</b><p>${x.say}</p></div><div class="ac"><button type="button" class="pz-b${n ? "" : " main"}" data-a="panel" data-i="${esc(id)}">${x.go}</button>${
        x.keep ? `<button type="button" class="pz-b" data-a="keep" data-i="${esc(id)}">Keep it</button>` : ""}</div></div>`;
    }).join("")}${need.length < ids.length ? `<button type="button" class="pz-t" data-a="leave">${need.length === 1 ? "Leave it off this board" : `Leave these ${need.length} off this board`}</button>` : ""}</section>`);
  } else if (b.locked && ids.length) out.push(`<section><h2>Every picture is in</h2><p>Choose one on the board to crop, resize or move it.</p></section>`);
  if (off.length) out.push(`<section><h2>Not on this board</h2>${off.map(id => `<div class="bo-i">${boThumb(b, id)}<b>${esc(boName(b, id))}</b><button type="button" class="pz-b" data-a="add" data-i="${esc(id)}" aria-label="Add ${esc(boName(b, id))}">Add</button></div>`).join("")}</section>`);
  if (b.exports.length) out.push(`<section><h2>Exported</h2>${b.changed ? "<p>The board has changed since.</p>" : ""}${b.exports.map(x => `<div class="bo-i xp"><div><b>${esc(tlWhen(x.at))}</b><p>${boFile(x)}</p></div><button type="button" class="pz-t" data-a="view" data-i="${esc(x.id)}" aria-label="Open the board exported ${esc(tlWhen(x.at))}">Open</button></div>`).join("")}</section>`);
  $(".bo-r", boHost()).innerHTML = out.join("");
}
const boFile = x => `${esc(x.format.toUpperCase())}, ${x.w} × ${x.h}`;
function boPicked(b, id) {
  const p = b.panels[id], x = boNeed(b, id), big = boLay.size(b.rows, id, 1.14), small = boLay.size(b.rows, id, .88);
  const full = boSame(big, b.rows), soft = !full && !boFits(b, big);
  const moves = [["l", "Move left", 180], ["r", "Move right", 0], ["u", "Move up", 270], ["d", "Move down", 90]];
  return `<section class="bo-p" aria-label="Selected picture"><div class="bo-ph"><div><small>${esc(id)}</small><h2>${esc(p.name)}</h2></div><button type="button" class="pz-t" data-a="done">Done</button></div>${
    x ? `<p>${x.say}</p><div class="bo-bs"><button type="button" class="pz-b main" data-a="panel" data-i="${esc(id)}">${x.go}</button>${x.keep ? `<button type="button" class="pz-b" data-a="keep" data-i="${esc(id)}">Keep it</button>` : ""}</div>` : ""}
    <div class="bo-bs"><button type="button" class="pz-b" data-a="larger"${full || soft ? " disabled" : ""}>Larger</button><button type="button" class="pz-b" data-a="smaller"${boSame(small, b.rows) ? " disabled" : ""}>Smaller</button></div>${
    full || soft ? `<p>${soft ? "This is as large as the picture stays sharp." : "It already fills the board."}</p>` : ""}
    <div class="bo-mv"><span>Move</span>${moves.map(([d, say, turn]) => `<button type="button" class="pz-b" data-a="move" data-i="${d}" aria-label="${say}"${boLay.beside(b.rows, id, d) ? "" : " disabled"}>${boArrow(turn)}</button>`).join("")}</div>
    <div class="bo-tx">${p.take ? `<button type="button" class="pz-t" data-a="crop">Crop</button><button type="button" class="pz-t" data-a="whole">See the whole picture</button>` : ""}<button type="button" class="pz-t" data-a="panel" data-i="${esc(id)}">Open in Panels</button><button type="button" class="pz-t" data-a="takeoff"${boIds(b).length < 2 ? " disabled" : ""}>Take off this board</button></div></section>`;
}

/* ---- doing ---- */

const boActs = {
  open: id => boOpen(id),
  all: () => boOpen(""),
  breakdowns: () => { uiSet("openSpec", ""); return showView("specs"); },
  breakdown: () => { uiSet("openSpec", bo.b.id); return showView("specs"); },
  panel: async id => { while (bo.saving) await bo.saving; return toRender(bo.b.id, id); },
  again: () => boSave(),
  reload: () => { delete bo.was[bo.b.id]; bo.bad = null; return renderAssembly(); },
  undo: () => boStep(true),
  redo: () => boStep(false),
  arrange: async () => {
    const b = bo.b;
    try {
      const { rows } = await api(`/api/boards/${encodeURIComponent(b.id)}/arrange`, { method: "POST", json: { ids: boIds(b) } });
      if (bo.b === b && !boSame(rows, b.rows)) boEdit(() => ({ rows }), "");
    } catch (err) { oops(err, "It wasn’t arranged"); }
  },
  done: () => { const id = bo.sel; bo.sel = ""; boDraw(); $(`[data-c="${id}"]`, boHost())?.focus({ preventScroll: true }); },
  larger: () => boEdit(b => ({ rows: boLay.size(b.rows, bo.sel, 1.14) })),
  smaller: () => boEdit(b => ({ rows: boLay.size(b.rows, bo.sel, .88) })),
  move: d => boEdit(b => { const o = boLay.beside(b.rows, bo.sel, d); return o && { rows: boLay.swap(b.rows, bo.sel, o) }; }),
  keep: id => boEdit(b => ({ kept: { ...b.kept, [id]: b.panels[id].take.candidate_id } })),
  leave: () => boEdit(b => ({ rows: boMissing(b).reduce((r, id) => boLay.drop(r, id), b.rows) }), ""),
  takeoff: () => boEdit(b => ({ rows: boLay.drop(b.rows, bo.sel) }), ""),
  // Beside the largest picture, on its longer side.
  add: id => boEdit(b => {
    const R = boLay.rects(b.rows), to = Object.keys(R).sort((p, q) => R[q].w * R[q].h - R[p].w * R[p].h)[0], r = R[to];
    return { rows: boLay.put(b.rows, id, to ? { to, side: r.w * boLay.FW / (r.h * boLay.FH) > 1.5 ? "r" : "b" } : {}) };
  }, id),
  crop: () => boCrop(),
  whole: () => openLightbox([{ src: boSrc(bo.b.panels[bo.sel].take, "full").replace(/&size=full$/, ""), name: boName(bo.b, bo.sel) }]),
  export: () => boExport(),
  view: id => { uiSet("drilledBoard", id); history.pushState({ boView: 1 }, "", currentPath()); _routedPath = location.pathname; boViewer(true); },
};
function boClick(e) {
  const a = e.target.closest("[data-a]");
  if (a && !a.disabled && a.matches("button")) return boActs[a.dataset.a]?.(a.dataset.i);
  const c = e.target.closest("[data-c]");
  // A mouse or pen chose it already, on the way up. This is a finger, or a
  // screen reader.
  if (c && e.pointerType !== "mouse" && e.pointerType !== "pen") boPick(c.dataset.c);
}
const boPick = id => { bo.sel = bo.sel === id ? "" : id; boDraw(); };
function boChange(e) {
  const a = e.target.dataset.a, v = e.target.value;
  if (a === "scene") return boOpen(v);
  if (a === "style") return boEdit(() => ({ style: v }));
  if (a === "gutter") { const from = bo.gutter ?? bo.b.gutter; bo.b.gutter = from; bo.gutter = null; if (+v !== from) boEdit(() => ({ gutter: +v })); else boDraw(); }
}
function boInput(e) {
  if (e.target.dataset.a !== "gutter") return;
  bo.gutter ??= bo.b.gutter;
  bo.b.gutter = +e.target.value;
  boPlace(bo.b.rows);
}
function boKey(e) {
  const c = e.target.closest("[data-c]");
  if (c && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); boPick(c.dataset.c); }
}
document.addEventListener("keydown", e => {
  if (!boHost() || _modals.length) return;
  if (e.key === "Escape") {
    if (uiGet("drilledBoard", "")) boShut();
    else if (bo.drag) boQuit();
    else if (bo.sel) boActs.done();
  } else if (bo.b && !bo.drag && (e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") { e.preventDefault(); boStep(!e.shiftKey); }
});

/* ---- dragging ---- */

function boPoint(e) {
  const r = $(".bo-st .bf", boHost()).getBoundingClientRect(), pg = boPage(bo.b), F = boFrames(bo.b, pg);
  return { x: ((e.clientX - r.left) / r.width * pg.W - F.ox) / (boLay.FW * F.k), y: ((e.clientY - r.top) / r.height * pg.H - F.oy) / (boLay.FH * F.k), px: e.clientX, py: e.clientY };
}
function boDown(e) {
  const st = e.target.closest(".bo-st");
  if (!st || e.button || bo.drag) return;
  const h = e.target.closest("[data-h]"), c = e.target.closest("[data-c]");
  if (!h && !c) { if (bo.sel) boPick(bo.sel); return; }
  if (e.pointerType === "touch" && c) return;      // a finger scrolls the page
  e.preventDefault();
  c?.focus({ preventScroll: true });
  try { st.setPointerCapture(e.pointerId); } catch { /* gone already */ }
  const p = boPoint(e);
  bo.drag = h ? { bar: h.dataset.h, x0: p.x, y0: p.y, rows: bo.b.rows } : { id: c.dataset.c, x0: p.px, y0: p.py };
}
function boMove(e) {
  const d = bo.drag, b = bo.b;
  if (!d) return;
  const p = boPoint(e);
  if (d.bar) {
    const rows = boLay.bar(b.rows, d.bar, p.x - d.x0, p.y - d.y0);
    d.limit = !boFits(b, rows);
    if (!d.limit) { d.rows = rows; boPlace(rows); }
  } else {
    if (!d.moved && Math.abs(p.px - d.x0) + Math.abs(p.py - d.y0) < 6) return;
    if (boIds(b).length < 2) return;
    d.moved = true;
    const in1 = v => Math.min(1, Math.max(0, v));
    d.where = boLay.landing(in1(p.x), in1(p.y), boLay.drop(b.rows, d.id));
    boPlace(boLay.put(b.rows, d.id, d.where), { id: d.id, x: p.x, y: p.y });
  }
  boHint();
}
function boUp() {
  const d = bo.drag;
  if (!d) return;
  bo.drag = null;
  if (d.bar) { if (boSame(d.rows, bo.b.rows)) boDraw(); else boEdit(() => ({ rows: d.rows })); }
  else if (!d.moved) boPick(d.id);
  else { const rows = boLay.put(bo.b.rows, d.id, d.where); if (boSame(rows, bo.b.rows)) boDraw(); else boEdit(() => ({ rows }), d.id); }
}
function boQuit() { if (bo.drag) { bo.drag = null; boDraw(); } }

/* ---- windows ---- */

const boWindow = (url, label, html, mount, { cls, home, mayClose = null }) => popUp({ url, label, bare: "pzw", mayClose, home, mount: (box, close) => {
  box.innerHTML = `<div class="pz bo pz-win ${cls}">${html}</div>`;
  $$("[data-shut]", box).forEach(x => { x.onclick = () => { if (!mayClose || mayClose()) close(); }; });
  mount(box, close);
} });

function boCrop() {
  const b = bo.b, id = bo.sel, t = b.panels[id]?.take;
  if (!t) return;
  const f = boLay.frame(boLay.rects(b.rows)[id], b.gutter), asp = f.w / f.h, most = boLay.window(null, asp, t.w, t.h), was = b.crops[id];
  const v0 = boLay.window(was, asp, t.w, t.h), c = { w: v0.w, cx: v0.x + v0.w / 2, cy: v0.y + v0.h / 2, rot: was?.rotate || 0 };
  // The closest it can go before it would be enlarged at the size it is drawn.
  const least = () => Math.min(most.w, Math.max(.02, f.w * boSharp(b) * boLay.turned(c.rot, asp) / t.w));
  const seen = () => { const h = Math.min(1, c.w * t.w / (asp * t.h)); return { x: Math.min(1 - c.w, Math.max(0, c.cx - c.w / 2)), y: Math.min(1 - h, Math.max(0, c.cy - h / 2)), w: c.w, h }; };
  const hold = () => { const v = seen(); c.cx = v.x + v.w / 2; c.cy = v.y + v.h / 2; };
  return boWindow(`crop-${id}`, `Crop ${boName(b, id)}`, `<div class="pz-wt"><h2>Crop ${esc(boName(b, id))}</h2></div><div class="pz-wb"><div class="bo-cr" tabindex="0" role="group" aria-label="The picture. The arrow keys move it."><div class="bo-cf"><img src="${boSrc(t, "md")}" alt="" draggable="false"><span><img src="${boSrc(t, "md")}" alt="" draggable="false"></span></div></div>
    <div class="bo-cc"><label>Zoom <input type="range" min="0" max="100" data-first data-f="zoom"></label><label>Straighten <input type="range" min="-10" max="10" step="0.5" data-f="turn"></label><button type="button" class="pz-t" data-f="reset">Reset</button><span role="status"></span></div></div>
    <div class="pz-wf"><span class="pz-sp"></span><button type="button" class="pz-b" data-shut>Cancel</button><button type="button" class="pz-b main" data-f="save">Save crop</button></div>`, (box, close) => {
    const stage = $(".bo-cr", box), frame = $(".bo-cf", box), zoom = $("[data-f=zoom]", box), turn = $("[data-f=turn]", box);
    const draw = () => {
      c.w = Math.min(most.w, Math.max(least(), c.w));
      hold();
      const r = stage.getBoundingClientRect(), wide = Math.min(760, r.width * .8, r.height * .84 * asp);
      frame.style.cssText = `width:${wide}px;height:${wide / asp}px`;
      $$("img", box).forEach(i => { i.style.cssText = boImg({ ...seen(), rotate: c.rot }, asp, t); });
      const play = most.w - least();
      zoom.value = play < 1e-4 ? 0 : Math.round((most.w - c.w) / play * 100);
      zoom.disabled = play < .01;
      turn.value = c.rot;
      $("[role=status]", box).textContent = play < .01 ? "This picture is already as close as it stays sharp." : c.w <= least() + .002 ? "As close as it stays sharp." : "Drag the picture to choose what shows.";
    };
    zoom.oninput = () => { c.w = most.w - zoom.value / 100 * (most.w - least()); draw(); };
    turn.oninput = () => { c.rot = +turn.value; draw(); };
    $("[data-f=reset]", box).onclick = () => { Object.assign(c, { w: most.w, cx: .5, cy: .5, rot: 0 }); draw(); };
    let from = null;
    stage.onpointerdown = e => { if (e.button) return; e.preventDefault(); try { stage.setPointerCapture(e.pointerId); } catch { /* gone already */ } from = { x: e.clientX, y: e.clientY, cx: c.cx, cy: c.cy }; };
    stage.onpointermove = e => {
      if (!from) return;
      // The picture turns with its frame, so a drag is measured along it.
      const v = seen(), r = frame.getBoundingClientRect(), a = c.rot * Math.PI / 180, z = boLay.turned(c.rot, asp);
      const dx = (e.clientX - from.x) / z, dy = (e.clientY - from.y) / z;
      c.cx = from.cx - (dx * Math.cos(a) + dy * Math.sin(a)) / r.width * v.w;
      c.cy = from.cy - (dy * Math.cos(a) - dx * Math.sin(a)) / r.height * v.h;
      draw();
    };
    stage.onpointerup = stage.onpointercancel = () => { from = null; };
    stage.onkeydown = e => {
      const by = { ArrowLeft: [1, 0], ArrowRight: [-1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] }[e.key];
      if (!by) return;
      e.preventDefault();
      const v = seen();
      c.cx += by[0] * v.w * .02; c.cy += by[1] * v.h * .02;
      draw();
    };
    $("[data-f=save]", box).onclick = () => {
      const v = seen(), plain = !c.rot && Math.abs(v.w - most.w) < 1e-4 && Math.abs(v.x + v.w / 2 - .5) < 1e-3 && Math.abs(v.y + v.h / 2 - .5) < 1e-3;
      close();
      boEdit(x => { const crops = { ...x.crops }; if (plain) delete crops[id]; else crops[id] = { ...v, rotate: c.rot }; return JSON.stringify(crops) === JSON.stringify(x.crops) ? null : { crops }; });
      Promise.resolve(bo.saving).then(() => bo.bad || say("Crop saved"));
    };
    const size = new ResizeObserver(() => { if (stage.isConnected) draw(); else size.disconnect(); });
    size.observe(stage);
    requestAnimationFrame(draw);
  }, { cls: "bo-cw", home: "[data-a=crop]" });
}

function boExport() {
  const b = bo.b, x = { format: "png", size: BO_SIZES[0], busy: false, bad: "" };
  return boWindow("export", "Export board", `<div class="pz-wt"><h2>Export board</h2><span class="pz-sp"></span><button type="button" class="pz-b" data-shut data-first>Close</button></div><div class="pz-wb"><div class="bo-xg"><div class="bo-xf"></div><form></form></div></div><div class="pz-wf"><p class="bo-red" role="alert"></p><span class="pz-sp"></span><button type="button" class="pz-b main bo-ex" data-f="go"></button></div>`, (box, close) => {
    const form = $("form", box), go = $("[data-f=go]", box);
    const pick = (name, v, on, h, sub, type = "radio") => `<label><input type="${type}" name="${name}" value="${v}"${on ? " checked" : ""}><span>${h}${sub ? ` <small>${sub}</small>` : ""}</span></label>`;
    const real = s => { const p = boPage(b, s); return `${Math.round(p.W * p.scale)} × ${Math.round(p.H * p.scale)}`; };
    const draw = () => {
      const on = document.activeElement, was = form.contains(on) ? [on.name, on.value] : null;
      $(".bo-xf", box).innerHTML = boFace(b, { size: x.size });
      form.innerHTML = `${b.style === "dark" ? "" : `<fieldset><legend>Also show</legend>${pick("show", "swatches", b.show.swatches, "Colors", "", "checkbox")}${
        b.style === "tech" ? pick("show", "panel_list", b.show.panel_list, "Panel list", "", "checkbox") : ""}${b.materials.length ? pick("show", "materials", b.show.materials, "Material samples", "", "checkbox") : ""}</fieldset>`}
        <fieldset><legend>File</legend>${pick("bofile", "png", x.format === "png", "Picture", "PNG, for slides and messages")}${pick("bofile", "pdf", x.format === "pdf", "Document", "PDF, for printing")}</fieldset>
        <fieldset><legend>Size</legend>${BO_SIZES.map((s, i) => pick("bosize", i, s === x.size, s[0], real(s))).join("")}</fieldset>`;
      if (was) $$("input", form).find(i => i.name === was[0] && i.value === was[1])?.focus();
      state();
    };
    const state = () => {
      $$("fieldset", form).forEach(f => { f.disabled = x.busy; });
      $("[data-shut]", box).disabled = go.disabled = x.busy;
      go.innerHTML = x.busy ? `<i class="pz-ring s"></i>Making the file` : x.bad ? "Try again" : "Export";
      $(".bo-red", box).textContent = x.bad ? `The file wasn’t made. ${x.bad}` : "";
    };
    form.onsubmit = e => e.preventDefault();
    form.onchange = ({ target: i }) => {
      if (i.name === "show") boEdit(y => ({ show: { ...y.show, [i.value]: i.checked } }));
      if (i.name === "bofile") x.format = i.value;
      if (i.name === "bosize") x.size = BO_SIZES[i.value];
      draw();
    };
    go.onclick = async () => {
      x.busy = true; x.bad = "";
      state();
      try {
        // What is exported is what is saved.
        if (bo.bad?.b === b) await boSave();
        while (bo.saving) await bo.saving;
        if (bo.bad?.b === b) throw new Error(bo.bad.say);
        const made = await api(`/api/specs/${encodeURIComponent(b.id)}/assemble`, { method: "POST", json: { width: x.size[1], height: x.size[2], format: x.format } });
        await boFetch(b.id, made.candidate_id, made.format);
        updateBand();
        x.busy = false;
        close();
        say("Exported. The file is in your Downloads folder");
        if (boHost()) renderAssembly();
      } catch (err) {
        x.busy = false; x.bad = err.status || !(err instanceof TypeError) ? err.message : "The app couldn’t be reached.";
        if (box.isConnected) state();
      }
    };
    draw();
  }, { cls: "bo-xw", home: "[data-a=export]", mayClose: () => !x.busy });
}
async function boFetch(id, boardId, format) {
  const res = await fetch(`/api/boards/${encodeURIComponent(id)}/exports/${encodeURIComponent(boardId)}`, { headers: tabStamp() });
  if (!res.ok) throw new Error("The file could not be read. It is listed under Exported.");
  const url = URL.createObjectURL(await res.blob());
  const name = (bo.list.find(b => b.id === id)?.name || boardId).replace(/[\\/:*?"<>|\s]+/g, " ").trim().slice(0, 80);
  const a = Object.assign(document.createElement("a"), { href: url, download: `${name}.${format}` });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}

/* An export opens as the file that was made, never as a new drawing. */
function boShut() {
  if (history.state?.boView) return history.back();
  uiSet("drilledBoard", "");
  syncUrl(false);
  $(".bo-z", boHost())?.remove();
}
function boViewer(focus = false) {
  const host = boHost(), b = bo.b, x = b?.exports.find(y => y.id === uiGet("drilledBoard", "")), was = $(".bo-z", host);
  if (!x) {
    if (!was) return;
    was.remove();
    return $(`[data-a=view][data-i="${was.dataset.i}"]`, host)?.focus({ preventScroll: true });
  }
  if (was?.dataset.i === x.id) return;
  was?.remove();
  const z = Object.assign(document.createElement("div"), { className: "bo-z", tabIndex: -1 });
  z.dataset.i = x.id;
  z.setAttribute("role", "dialog"); z.setAttribute("aria-modal", "true"); z.setAttribute("aria-label", "Exported board");
  const file = `/api/specs/${encodeURIComponent(x.spec_id)}/candidates/${encodeURIComponent(x.id)}/image?size=${innerWidth > 1000 ? "full" : "md"}`;
  z.innerHTML = `<header><p><b>Exported ${esc(tlWhen(x.at).replace(/^(To|Ye)/, s => s.toLowerCase()))}</b> <span class="pz-dim">${boFile(x)}</span></p><button type="button" class="pz-b" data-v="get">Download</button><button type="button" class="pz-b" data-v="del">Delete</button><button type="button" class="pz-b" data-v="shut">Close</button></header><div><img src="${file}" alt="${esc(b.name)}"></div>`;
  host.append(z);
  const get = $("[data-v=get]", z), del = $("[data-v=del]", z), shut = $("[data-v=shut]", z);
  shut.onclick = boShut;
  get.onclick = async () => {
    get.disabled = true;
    try { await boFetch(b.id, x.id, x.format); say("Downloaded again"); }
    catch (err) { oops(err, "It wasn’t downloaded"); }
    get.disabled = false;
  };
  del.onclick = async () => {
    if (!(await askConfirm({ title: "Delete this export?", text: "The board stays as it is. This can’t be undone.", yes: "Delete it", no: "Keep it" }))) return;
    del.disabled = true;
    try { await api(`/api/boards/${encodeURIComponent(b.id)}/exports/${encodeURIComponent(x.id)}`, { method: "DELETE" }); }
    catch (err) { del.disabled = false; return oops(err, "It wasn’t deleted"); }
    say("Export deleted");
    boShut();
    if (!history.state?.boView) renderAssembly();
  };
  z.onkeydown = e => {
    if (e.key !== "Tab") return;
    const all = $$("button:not(:disabled)", z), end = all[e.shiftKey ? 0 : all.length - 1];
    if (document.activeElement === end || document.activeElement === z) { e.preventDefault(); all[e.shiftKey ? all.length - 1 : 0].focus(); }
  };
  if (focus || !host.contains(document.activeElement)) shut.focus({ preventScroll: true });
}
