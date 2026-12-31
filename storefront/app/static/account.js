/* The account pages (Website: account pages, 2026-12-30). Every page works as
   plain links and forms; this adds what a page cannot say for itself. */
(() => {
  const $ = (s, r = document) => r.querySelector(s);
  const all = (s, r = document) => [...r.querySelectorAll(s)];

  // ---- a short note at the foot of the page
  let nt;
  const say = (text) => {
    let n = $(".pz-note");
    if (!n) {
      n = document.createElement("div");
      n.className = "pz-note";
      n.setAttribute("role", "status");
      document.body.append(n);
    }
    clearTimeout(nt);
    n.textContent = text;
    n.hidden = false;
    nt = setTimeout(() => { n.hidden = true; }, 4200);
  };
  const copy = async (text, said, el) => {
    try { await navigator.clipboard.writeText(text); say(said); }
    catch (e) {   // refused: select it, so it can be copied by hand
      if (el) getSelection().selectAllChildren(el);
      say("Press Ctrl+C to copy it");
    }
  };

  // ---- a button that needs its box filled in
  all("[data-needs]").forEach((b) => {
    const box = b.form.elements[b.dataset.needs];
    const set = () => { b.disabled = box.type === "email" ? !(box.value && box.checkValidity()) : !box.value.trim(); };
    box.addEventListener("input", set);
    set();
    setTimeout(set, 400);   // a browser fills it in after the page is drawn
    addEventListener("pageshow", set);
  });
  // One press sends one form.
  document.addEventListener("submit", (e) => {
    if (e.defaultPrevented) return;
    const f = e.target;
    if (f.dataset.busy) return e.preventDefault();
    f.dataset.busy = "1";
    addEventListener("pageshow", () => { delete f.dataset.busy; }, { once: true });
  });

  // ---- Send it again in 42
  all("[data-wait]").forEach((b) => {
    const word = b.textContent;
    let left = +b.dataset.wait;
    b.disabled = true;
    const tick = () => {
      if (left <= 0) { b.disabled = false; b.textContent = word; return; }
      b.textContent = `${word} in ${left--}`;
      setTimeout(tick, 1000);
    };
    tick();
  });

  // ---- things that open in place
  all("[data-more]").forEach((b) => b.addEventListener("click", () => {
    const box = document.getElementById(b.dataset.more);
    box.hidden = !box.hidden;
    if (!b.dataset.less) {           // "Have a code? Use it" gives way to the box
      b.parentElement.hidden = true;
      $("input", box).focus();
      return;
    }
    b.dataset.word ||= b.textContent;
    b.textContent = box.hidden ? b.dataset.word : b.dataset.less;
    b.setAttribute("aria-expanded", String(!box.hidden));
  }));
  all("[data-copy]").forEach((b) => b.addEventListener("click", () =>
    copy(b.dataset.copy, b.dataset.said, b.previousElementSibling)));
  all("[data-key]").forEach((b) => b.addEventListener("click", () => {
    const code = $("code", b.parentElement);
    if (!code.hidden) return copy(code.textContent, "Key copied", code);
    code.hidden = false;
    b.textContent = "Copy";
  }));

  // ---- pop-ups
  const open = (d) => {
    d.showModal();
    const i = $("input[autofocus]", d);
    if (i) i.select();
  };
  all("[data-open]").forEach((b) => b.addEventListener("click", () =>
    open(document.getElementById(b.dataset.open))));
  all("dialog").forEach((d) => {
    all("[data-shut]", d).forEach((b) => b.addEventListener("click", () => d.close()));
    d.addEventListener("mousedown", (e) => { d.dataset.out = e.target === d ? "1" : ""; });
    d.addEventListener("click", (e) => { if (e.target === d && d.dataset.out) d.close(); });
    if ("now" in d.dataset) open(d);
  });
  // Once said, a note or a refusal does not come back with the page.
  if (location.pathname === "/account" && location.search) history.replaceState(null, "", "/account");
  const said = $("[data-say]");
  if (said) say(said.dataset.say);

  // ---- the studio's newest approved panel, over the plain box
  all("[data-pic]").forEach((a) => {
    const i = new Image();
    i.alt = "";
    i.onload = () => a.append(i);
    i.src = a.dataset.pic;
  });

  // ---- is this name free?
  // provisioner.slug does the same.
  const slug = (s) => s.toLowerCase().replace(/[\s_.]+/g, "-").replace(/[^a-z0-9-]/g, "").replace(/-+/g, "-").replace(/^-|-$/g, "").slice(0, 63).replace(/-$/, "");
  all("form[data-name]").forEach((f) => {
    const box = f.elements.name, go = $("[type=submit]", f);
    const line = $(".ac-w", f) || $(".ac-w", f.parentElement);
    let t, turn = 0;
    const tell = (text, bad) => { line.textContent = text; line.classList.toggle("bad", !!bad); };
    const check = (first) => {
      clearTimeout(t);
      const mine = ++turn, name = slug(box.value);
      go.disabled = true;
      if (!box.value.trim()) return tell("");
      if (name.length < 2) return tell("Use at least 2 letters or numbers.");
      if (name === f.dataset.current) return tell("This is your address now.");
      if (first && line.textContent) { go.disabled = false; return; }  // the refusal stays read
      go.disabled = false;     // saving checks again, so a slow answer never blocks it
      tell("");
      t = setTimeout(async () => {
        try {
          const r = await fetch(`/studio/name/check?name=${encodeURIComponent(name)}&workspace_id=${f.dataset.name}`);
          if (!r.ok || mine !== turn) return;
          const d = await r.json();
          if (mine !== turn) return;
          go.disabled = !!d.problem;
          tell(d.problem === "taken" ? `${d.name} is taken. Try another.`
            : d.problem ? "Use at least 2 letters or numbers." : `${d.name} is free`, d.problem === "taken");
        } catch (e) { /* offline: saving will say */ }
      }, 350);
    };
    box.addEventListener("input", () => check());
    check(true);
  });

  // ---- building: count up, and open here by itself
  const clock = $("[data-clock]");
  if (clock) {
    const from = Date.now() - clock.dataset.clock * 1000;
    let slow = false;
    setInterval(() => {
      const s = Math.floor((Date.now() - from) / 1000);
      clock.textContent = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
      if (s >= +clock.dataset.slow && !slow) { slow = true; again(); }
    }, 1000);
  }
  // A name being typed survives the reload.
  const again = () => {
    const box = $(".ac-bl form[data-name] input[name=name]");
    const url = new URL(location.href);
    if (box && box.value.trim()) url.searchParams.set("claim", box.value.trim());
    location.replace(url);
  };
  const page = $("main[data-counts]");
  if (page) {
    const was = JSON.parse(page.dataset.counts);
    if (was.pending) {
      const order = page.dataset.order;
      const ask = async () => {
        try {
          const d = await (await fetch(order ? `/success/status?session_id=${encodeURIComponent(order)}` : "/account/status")).json();
          if (order ? d.workspace === "ACTIVE" : d.active !== was.active || d.pending + d.failed !== was.pending) return again();
        } catch (e) { /* ask again */ }
        setTimeout(ask, 8000);
      };
      setTimeout(ask, 8000);
    }
  }
  const wait = $("main[data-reload]");
  if (wait) setTimeout(() => location.reload(), wait.dataset.reload * 1000);

  // ---- the trial's price line follows the plan
  const now = $("[data-price-now]");
  if (now) {
    const set = () => { const r = $("input[name=plan]:checked"); if (r) now.textContent = r.dataset.price || now.textContent; };
    all("input[name=plan]").forEach((r) => r.addEventListener("change", set));
    addEventListener("pageshow", set);
  }

  // ---- ending: save the productions, or tick the box
  const end = $("main[data-end]");
  if (!end) return;
  const rows = all("li[data-slug]", end), tick = $("[data-tick]", end);
  const skip = $("[name=skip]", end), go = $("[data-go]", end), why = $("[data-why]", end), every = $("[data-all]", end);
  if (!skip) return;
  const st = new Map(rows.map((r) => [r.dataset.slug, "sent" in r.dataset ? "sent" : ""]));
  const queue = [];
  let timer = null;
  const draw = () => {
    rows.forEach((r) => {
      const s = st.get(r.dataset.slug);
      $(".ok", r).hidden = s !== "sent";
      $(".rn", r).hidden = s !== "going";
      $("a", r).hidden = !!s;
    });
    const left = [...st.values()].filter((s) => s !== "sent").length, n = rows.length;
    const done = n > 0 && !left;
    tick.hidden = done;
    if (done) skip.checked = false;
    if (every) every.hidden = done || !!queue.length || [...st.values()].every(Boolean);
    go.disabled = !done && !skip.checked;
    why.textContent = done ? (n > 1 ? `All ${n} are downloaded.` : "It’s downloaded.")
      : skip.checked ? "" : !n ? "Tick the box to go on without them."
      : `Download ${n === 1 ? "it" : left === n ? "all " + n : left + " more"} first, or tick the box.`;
  };
  const start = (slug) => {
    st.set(slug, "going");
    draw();
    // A download leaves this page where it is. A refusal comes back to it,
    // saying so.
    location.href = $(`li[data-slug="${CSS.escape(slug)}"] a`, end).href;
    clearTimeout(timer);
    timer = setTimeout(check, 2000);
  };
  // A download tells the page nothing, so it asks what has been sent in full.
  const check = async () => {
    try {
      const d = await (await fetch(`/studio/${end.dataset.end}/archive/status`)).json();
      for (const [slug, s] of st) {
        if (d.sent.includes(slug)) st.set(slug, "sent");
        else if (s === "going" && !d.going.includes(slug)) st.set(slug, "");   // stopped
      }
      draw();
    } catch (e) { /* ask again */ }
    const going = [...st.values()].includes("going");
    if (!going && queue.length) return start(queue.shift());
    if (going) timer = setTimeout(check, 2000);
  };
  rows.forEach((r) => $("a", r).addEventListener("click", (e) => { e.preventDefault(); start(r.dataset.slug); }));
  if (every) every.addEventListener("click", () => {
    queue.push(...rows.map((r) => r.dataset.slug).filter((s) => !st.get(s)));
    if (![...st.values()].includes("going")) start(queue.shift());
    draw();
  });
  skip.addEventListener("change", draw);
  addEventListener("pageshow", draw);
  draw();
  if (rows.length) check();
})();
