/* The screenplay on the Scene Breakdowns page: every page to scroll, a
   button on every scene heading, search, and the scene list.
   Loaded before app.js; $, $$, esc and the rest are its globals.

   mountScript(host, {data, state, canCreate, onCreate(scene), onOpen(id), onFace(id)})
     data   GET /api/screenplay/scenes. Until the look and worlds are
            approved (`data.gate`) there is no Create to press; a
            breakdown that exists always opens.
     state  {q, who, top, sel} — kept by the caller, so the place in the
            script survives the page being drawn again */

const SCRIPT_COL = { heading: 0, action: 0, cue: 20, dialogue: 10, transition: 51 };
const SCRIPT_WIDE = { heading: 47, action: 61, cue: 38, dialogue: 36, transition: 10 };
const ARROW = d => `<svg width="16" height="16" viewBox="0 0 16 16" fill="none"
  stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="${d}"></path></svg>`;

/* The script as pages of paragraphs, and the words of each scene. The
   Screenplay page (screenplay.js) is drawn from the same. */
function scriptPages(data) {
  const scenes = data.scenes;
  /* Lines into paragraphs. An extracted draft has lost its blank lines,
     so a paragraph runs until a line stops short of the margin, and a
     line far past it was a whole paragraph already. */
  const at = new Map(scenes.map((s, i) => [s.line, i]));
  let scene = -1;
  const pages = data.pages.map(p => {
    const blocks = [];
    let last = "";
    for (const ln of p.lines) {
      if (ln.kind === "heading" && at.has(ln.i)) {
        scene = at.get(ln.i);
        // A heading typed on the same line as its first paragraph.
        const head = scenes[scene].heading;
        const rest = ln.text.startsWith(head) ? ln.text.slice(head.length).trim() : "";
        blocks.push({ kind: "heading", text: rest ? head : ln.text, i: ln.i, scene });
        if (rest) blocks.push({ kind: "action", text: rest, i: ln.i, scene });
        last = rest && ln.text;
        continue;
      }
      const cur = blocks[blocks.length - 1];
      const runsOn = cur && cur.kind === ln.kind && !/^[—–] /.test(ln.text) && (ln.kind === "dialogue"
        || (ln.kind === "action" && last.length >= 45 && last.length <= 75));
      if (runsOn) cur.text += " " + ln.text;
      else blocks.push({ kind: ln.kind, text: ln.text, i: ln.i, scene });
      last = ln.text;
    }
    return { n: p.n, blocks };
  });
  const text = scenes.map(() => []);
  pages.forEach(p => p.blocks.forEach(b => {
    if (b.scene >= 0) text[b.scene].push(b.text);
  }));
  const flat = text.map(t => t.join(" "));
  return { pages, flat, low: flat.map(t => t.toLowerCase()) };
}

/* Pages far away are only roughly placed until they are drawn, so a long
   jump lands, looks again and settles. */
function scriptJump(reel, el, lead = 0) {
  if (!el) return;
  let tries = 0;
  const step = () => {
    const off = el.getBoundingClientRect().top - reel.getBoundingClientRect().top - lead;
    if (Math.abs(off) > 1 && tries++ < 6) {
      reel.scrollTop += off;
      requestAnimationFrame(step);
    }
  };
  step();
}

function mountScript(host, opts) {
  const { data, state } = opts;
  const scenes = data.scenes;
  const plural = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;
  const nice = s => s.toLowerCase().replace(/(^|[\s-])([a-z])/g, (m, a, b) => a + b.toUpperCase())
    .replace(/\bGrm\b/g, "GRM");

  const { pages, flat, low } = scriptPages(data);

  const tens = Math.ceil(pages.length / 10);
  const group = k => {
    const a = pages[k * 10].n;
    return [a, pages[Math.min(pages.length, k * 10 + 10) - 1].n];
  };
  const say = {};
  scenes.forEach(s => s.speakers.forEach(n => { say[n] = (say[n] || 0) + 1; }));
  const people = Object.entries(say).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));

  const pageHtml = p => `<section class="sheet full" data-page="${p.n}"
      aria-label="Page ${p.n}">${data.paged ? `<span class="pg-n">${p.n}.</span>` : ""}
    <div class="body">${p.blocks.map((b, i) => {
      const gap = !i ? 0 : b.kind === "heading" ? 1.26
        : p.blocks[i - 1].kind === "cue" ? 0 : .63;
      const head = b.kind === "heading" && scenes[b.scene]?.line === b.i;
      return `<div class="ln" style="padding-left:${SCRIPT_COL[b.kind]}ch;margin-top:${gap}em"
        ${head ? `data-scene="${b.scene}"` : ""}><span class="el${head ? " tag" : ""}"
        style="max-width:${SCRIPT_WIDE[b.kind]}ch">${esc(b.text)}</span>${
        head ? `<button type="button" class="bd" data-act="${b.scene}"></button>` : ""}</div>`;
    }).join("")}</div></section>`;

  host.innerHTML = `<div class="vw">
    <nav class="tnav" aria-label="Script pages">${Array.from({ length: tens }, (_, k) => {
      const [a, b] = group(k);
      return `<button type="button" class="tens" data-ten="${k}"
        aria-label="Pages ${a} to ${b}"><span class="sheet"><span class="lines"
        style="top:9%"></span><span class="lines" style="bottom:9%"></span><span
        class="num">${a}–${b}</span></span></button>`;
    }).join("")}</nav>
    <div class="mid"><div class="reel" role="region" tabindex="0"
        aria-label="The screenplay"><div class="fit">${pages.map(pageHtml).join("")}</div></div>
      <div class="turn" role="group" aria-label="Turn pages">
        <button type="button" data-turn="-1" aria-label="Previous page">${ARROW("M2 11l6-6 6 6")}</button>
        <b aria-live="polite"></b>
        <button type="button" data-turn="1" aria-label="Next page">${ARROW("M2 5l6 6 6-6")}</button>
      </div></div>
    <div class="side"><div class="find">
        <input type="search" aria-label="Search the script" placeholder="Search the script">
        <select aria-label="Character"><option value="">Every character</option>${
          people.map(([n, c]) => `<option value="${esc(n)}">${esc(nice(n))}, ${
            plural(c, "scene")}</option>`).join("")}</select></div>
      <h3 aria-live="polite"></h3><ul></ul></div></div>`;

  const reel = $(".reel", host), fit = $(".fit", host), list = $("ul", host);
  const search = $(".find input", host), who = $(".find select", host);
  const sheets = $$(".full", host), tags = $$("[data-scene]", host);
  const blocks = $$(".ln .el", host);
  const words = pages.flatMap(p => p.blocks.map(b => b.text));
  let page = 0, marked = [], busy = false;

  // ---- moving about
  const goTo = (el, lead = 0) => scriptJump(reel, el, lead);
  const goScene = i => goTo(tags[i], 60);
  // A phone shows the list without the pages (sb.css, 720 and under).
  const paperless = () => !reel.clientHeight;
  const here = () => {
    if (paperless()) return page;
    const y = reel.getBoundingClientRect().top + 260;
    let a = 0, b = sheets.length - 1;
    while (a < b) {
      const m = (a + b + 1) >> 1;
      if (sheets[m].getBoundingClientRect().top <= y) a = m; else b = m - 1;
    }
    return a;
  };

  // ---- the list
  const query = () => search.value.trim().toLowerCase().replace(/\s+/g, " ");
  const found = () => {
    const q = query(), filtered = q.length > 1 || !!who.value;
    if (!filtered && paperless()) return { filtered, hits: scenes.map((s, i) => i), all: true };
    if (!filtered) {
      const [a, b] = group(Math.floor(page / 10));
      return { filtered, hits: scenes.map((s, i) => i)
        .filter(i => scenes[i].page >= a && scenes[i].page <= b) };
    }
    return { filtered, hits: scenes.map((s, i) => i).filter(i =>
      (!who.value || scenes[i].speakers.includes(who.value))
      && (q.length < 2 || low[i].includes(q))) };
  };
  const snippet = i => {
    const q = query();
    if (q.length < 2) return "";
    const k = low[i].indexOf(q, scenes[i].heading.length);
    if (k < 0) return "";
    const a = flat[i].lastIndexOf(" ", Math.max(0, k - 26)) + 1;
    const b = flat[i].indexOf(" ", k + q.length + 28);
    return `… ${flat[i].slice(a, b < 0 ? undefined : b)} …`;
  };
  let gate = data.gate.can_break_down;
  const can = s => !!s.spec_id || gate;
  const verb = s => (s.spec_id ? "Open" : "Create breakdown");
  const off = s => (!s.spec_id && (busy || !opts.canCreate) ? " disabled" : "");
  const drawList = () => {
    const { filtered, hits, all } = found();
    const k = Math.floor(page / 10), [a, b] = group(k);
    $("h3", host).textContent = !hits.length
      ? (filtered ? "Nothing found" : "No new scene on these pages")
      : filtered || all || hits.length === scenes.length ? plural(hits.length, "scene")
      : `${data.paged ? (a === b ? `Page ${a}` : `Pages ${a} to ${b}`) + ", " : ""}${hits.length} of ${plural(scenes.length, "scene")}`;
    list.innerHTML = hits.map(i => {
      const s = scenes[i], t = snippet(i);
      return `<li><button type="button" class="hit" data-go="${i}"${
        i === state.sel ? ' aria-current="true"' : ""}><b>${esc(s.heading)}</b><span
        class="d">${s.spec_id ? "Breakdown" : ""}</span><span class="pn">${
        data.paged ? s.page : ""}</span>${t ? `<span class="sn">${esc(t)}</span>` : ""}</button>
        ${can(s) ? `<button type="button" class="hit-act" data-act="${i}"${off(s)}
        aria-label="${s.spec_id ? "Open" : "Create"} breakdown, ${esc(s.heading)}">${verb(s)}</button>` : ""}${
        gate && s.faceless.length ? `<button type="button" class="hit-mi" data-face="${s.faceless[0].id}">${esc(noPicture(s))}</button>` : ""}</li>`;
    }).join("");
    const lit = new Set(hits.map(i => pages.findIndex(p => p.n === scenes[i].page))
      .map(n => Math.floor(n / 10)));
    $$(".tens", host).forEach((t, n) => {
      t.classList.toggle("dim", filtered && !lit.has(n));
      if (n === k) t.setAttribute("aria-current", "true");
      else t.removeAttribute("aria-current");
    });
  };
  const drawPage = force => {
    const n = here();
    if (n === page && !force) return;
    const was = Math.floor(page / 10);
    page = n;
    $(".turn b", host).textContent = data.paged ? pages[n].n : "";
    const k = Math.floor(n / 10);
    if (k !== was || force) {
      const t = $(`[data-ten="${k}"]`, host), nav = t.parentNode;
      if (t.offsetTop < nav.scrollTop + nav.offsetTop
          || t.offsetTop + t.offsetHeight > nav.offsetTop + nav.scrollTop + nav.clientHeight)
        nav.scrollTop = t.offsetTop - nav.offsetTop - 60;
      if (!found().filtered || force) drawList();
      else $$(".tens", host).forEach((x, i) => (i === k
        ? x.setAttribute("aria-current", "true") : x.removeAttribute("aria-current")));
    }
  };

  // ---- the words that match, marked where they stand
  const mark = () => {
    const q = query();
    marked.forEach(i => { blocks[i].textContent = words[i]; });
    marked = [];
    if (q.length < 2) return;
    words.forEach((w, i) => {
      const l = w.toLowerCase();
      if (!l.includes(q)) return;
      marked.push(i);
      let html = "", from = 0, k;
      while ((k = l.indexOf(q, from)) >= 0) {
        html += `${esc(w.slice(from, k))}<mark>${esc(w.slice(k, k + q.length))}</mark>`;
        from = k + q.length;
      }
      blocks[i].innerHTML = html + esc(w.slice(from));
    });
  };

  // ---- the buttons on the headings
  const tag = () => tags.forEach((row, i) => {
    const s = scenes[i], b = $(".bd", row);
    $(".tag", row).classList.toggle("on", !!s.spec_id);
    row.classList.toggle("open", !!s.spec_id && s.spec_id === state.open);
    b.classList.toggle("on", !!s.spec_id);
    b.textContent = verb(s);
    b.disabled = !!off(s);
    b.hidden = !can(s);
    b.setAttribute("aria-label", `${s.spec_id ? "Open" : "Create"} breakdown, ${s.heading}`);
  });

  host.onclick = e => {
    const act = e.target.closest("[data-act]"), go = e.target.closest("[data-go]");
    const ten = e.target.closest("[data-ten]"), turn = e.target.closest("[data-turn]");
    const face = e.target.closest("[data-face]");
    if (face) opts.onFace(face.dataset.face);
    else if (act) {
      const s = scenes[+act.dataset.act];
      if (s.spec_id) opts.onOpen(s.spec_id); else opts.onCreate(s);
    } else if (go) {
      state.sel = +go.dataset.go;
      $$(".hit", list).forEach(h => (h === go ? h.setAttribute("aria-current", "true")
        : h.removeAttribute("aria-current")));
      goScene(state.sel);
    } else if (ten) goTo(sheets[+ten.dataset.ten * 10]);
    else if (turn) goTo(sheets[Math.max(0, Math.min(sheets.length - 1, page + +turn.dataset.turn))]);
  };
  let wait = 0;
  const look = () => {
    state.q = search.value; state.who = who.value;
    mark(); drawList();
    const { filtered, hits } = found();
    if (!filtered || !hits.length) return;
    const first = query().length > 1 && !who.value && marked.length
      ? blocks[marked[0]] : tags[hits[0]];
    goTo(first, 60);
  };
  search.oninput = () => { clearTimeout(wait); wait = setTimeout(look, 120); };
  who.onchange = look;
  let tick = 0;
  reel.addEventListener("scroll", () => {
    if (tick) return;
    tick = requestAnimationFrame(() => {
      tick = 0;
      state.top = reel.scrollTop / (state.zoom || 1);
      drawPage();
    });
  }, { passive: true });

  // The page keeps its 61 letters a line and is shown smaller instead.
  let paper = !paperless();
  const size = () => {
    if (!reel.isConnected) { sizer.disconnect(); return; }
    if (paper === paperless()) { paper = !paper; drawList(); }
    const w = reel.clientWidth;
    if (!w) return;
    const z = Math.min(1, (w - 84) / 757), top = state.top || 0;
    if (Math.abs(z - (state.zoom || 0)) > .002 || !fit.style.zoom) {
      state.zoom = z;
      fit.style.zoom = z;
      fit.style.margin = w < 940 ? "0" : "0 auto";
      reel.scrollTop = top * z;
    }
  };
  const sizer = new ResizeObserver(size);
  sizer.observe(reel);

  if (state.q) search.value = state.q;
  if (state.who && say[state.who]) who.value = state.who;
  size();
  tag(); mark();
  if (state.top) reel.scrollTop = state.top * (state.zoom || 1);
  drawPage(true);

  return {
    scenes, paged: data.paged,
    goLine: line => { const i = scenes.findIndex(s => s.line === line);
      if (i >= 0) { state.sel = i; goScene(i); drawList(); } },
    find: q => { search.value = q; look(); },
    // The scenes again, after a breakdown is made or deleted.
    covered: now => {
      const at = Object.fromEntries(now.scenes.map(s => [s.line, s]));
      gate = now.gate.can_break_down;
      scenes.forEach(s => Object.assign(s, { spec_id: at[s.line]?.spec_id || null, faceless: at[s.line]?.faceless || [] }));
      tag(); drawList();
    },
    open: id => { state.open = id; tag(); },
    busy: on => { busy = on; tag(); drawList(); },
  };
}
