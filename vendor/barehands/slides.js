/* SPDX-License-Identifier: AGPL-3.0-or-later */
// Jarvis slides: present a PDF deck (e.g. PowerPoint exported as PDF) as a
// full-screen backdrop on the stage. Hands and 3D models stay on top, so a
// model can be demoed live over a slide. The ring and its orbs hide while a
// deck shows (the voice HUD falls back to its bottom bar) and return when it
// closes. Pages render in the browser with
// pdf.js from the CDN, the same way three.js and MediaPipe already arrive.
//
// Driven by the "slides" board command ({a:"slides", op:"open"|"go"|"close"}),
// by the keyboard, and by tapping a PDF in the Props orb.
(() => {
  if (new URLSearchParams(location.search).get("role") === "render") return;
  const PDFJS = "https://cdn.jsdelivr.net/npm/pdfjs-dist@4.10.38/build/";

  const style = document.createElement("style");
  style.textContent = `
  #slides { position:fixed; inset:0; z-index:0; background:#000; display:none; }
  #slides canvas { position:absolute; left:50%; top:50%; transform:translate(-50%,-50%);
                   opacity:0; transition:opacity .28s ease; }
  #slides canvas.on { opacity:1; }
  #slides-badge { position:fixed; right:18px; top:14px; z-index:998; padding:4px 12px;
                  border-radius:999px; background:rgba(4,20,22,.72); color:#8ff0e4;
                  border:1px solid rgba(111,229,214,.45); font:13px "SF Mono",Menlo,monospace;
                  pointer-events:none; transition:opacity .6s; }
  body.slides-on #slides { display:block; }
  body.slides-on #hint { display:none; }
  /* the ring and its orbs (Notes, Props) step aside for the deck */
  body.slides-on .ringcard, body.slides-on .card.orb { display:none; }
  /* the webcam shrinks to a corner preview so the presenter still sees themself */
  body.slides-pip #cam { inset:auto; right:18px; bottom:18px; width:min(20vw,280px);
                         height:auto; aspect-ratio:16/9; z-index:1; border-radius:12px;
                         border:1px solid rgba(111,229,214,.45); opacity:.92;
                         box-shadow:0 8px 30px rgba(0,0,0,.6); }
  body.slides-on.pip-off #cam { opacity:0; }`;
  document.head.append(style);

  const root = document.createElement("div");
  root.id = "slides";
  root.setAttribute("aria-label", "Presentation");
  const badge = document.createElement("div");
  badge.id = "slides-badge";
  badge.setAttribute("role", "status");
  badge.hidden = true;
  const cam = document.getElementById("cam");
  (cam || document.body.firstChild).after(root);
  document.body.append(badge);

  let lib = null;                 // pdf.js module, loaded on first use
  let deck = null;                // { src, title, doc, pages }
  let page = 1;
  let cache = new Map();          // page -> rendered canvas at the current size
  let showing = null;             // canvas currently on screen
  let typed = "";                 // digits typed for "3 Enter" = go to slide 3
  let badgeTimer = 0;

  function say(text, ms = 2600) {
    badge.textContent = text;
    badge.hidden = false;
    badge.style.opacity = "1";
    clearTimeout(badgeTimer);
    if (ms) badgeTimer = setTimeout(() => { badge.style.opacity = "0.35"; }, ms);
  }
  const counter = () => `${deck.title} · ${page} / ${deck.pages}`;

  // Showing the deck always brings the webcam corner preview with it, on
  // every open (first or reopen), and again whenever the camera (re)starts.
  function present(on) {
    document.body.classList.toggle("slides-on", on);
    document.body.classList.toggle("slides-pip", on && !!(cam && cam.srcObject));
    if (!on) document.body.classList.remove("pip-off");   // H hides it for this showing only
  }
  cam?.addEventListener("loadedmetadata", () => {
    if (document.body.classList.contains("slides-on")) present(true);
  });

  async function loadLib() {
    if (!lib) {
      lib = await import(PDFJS + "pdf.min.mjs");
      lib.GlobalWorkerOptions.workerSrc = PDFJS + "pdf.worker.min.mjs";
    }
    return lib;
  }

  async function render(n) {
    if (cache.has(n)) return cache.get(n);
    const doc = deck.doc;
    const pg = await doc.getPage(n);
    const base = pg.getViewport({ scale: 1 });
    const fit = Math.min(innerWidth / base.width, innerHeight / base.height);
    const dpr = Math.min(devicePixelRatio || 1, 2);
    const vp = pg.getViewport({ scale: fit * dpr });
    const canvas = document.createElement("canvas");
    canvas.width = Math.floor(vp.width);
    canvas.height = Math.floor(vp.height);
    canvas.style.width = `${Math.floor(vp.width / dpr)}px`;
    canvas.style.height = `${Math.floor(vp.height / dpr)}px`;
    await pg.render({ canvasContext: canvas.getContext("2d"), viewport: vp }).promise;
    if (deck && deck.doc === doc) cache.set(n, canvas);
    return canvas;
  }

  async function show(n) {
    if (!deck) return;
    page = Math.min(deck.pages, Math.max(1, n));
    const want = page, doc = deck.doc;
    say(counter());
    const canvas = await render(want);
    if (!deck || deck.doc !== doc || page !== want) return;   // superseded
    if (canvas !== showing) {
      const old = showing;
      showing = canvas;
      root.append(canvas);
      requestAnimationFrame(() => canvas.classList.add("on"));
      if (old) {
        old.classList.remove("on");
        setTimeout(() => { if (old !== showing) old.remove(); }, 320);
      }
    }
    // warm the neighbours so the next move is instant
    [want + 1, want - 1].filter(k => k >= 1 && k <= deck.pages)
      .forEach(k => render(k).catch(() => {}));
  }

  async function open(src, title) {
    if (deck && deck.src === src) {
      present(true);
      return show(page);
    }
    say(`opening ${title || "slides"}…`, 0);
    try {
      const pdf = await loadLib();
      const doc = await pdf.getDocument({ url: src }).promise;
      if (deck) deck.doc.destroy();
      deck = { src, doc, pages: doc.numPages,
               title: title || decodeURIComponent(src.split("/").pop()).replace(/\.pdf$/i, "") };
      cache = new Map();
      root.replaceChildren();
      showing = null;
      present(true);
      await show(1);
    } catch (error) {
      console.error("[slides]", error);
      say("could not open the slide deck (the first load needs internet for pdf.js)", 5000);
    }
  }

  function close() {
    present(false);
    if (deck) say(`${deck.title} closed`, 1500);
    setTimeout(() => { if (!document.body.classList.contains("slides-on")) badge.hidden = true; }, 1600);
  }

  async function go(to) {
    if (!deck || !document.body.classList.contains("slides-on")) {
      // Jarvis: "go to slide 3" with nothing showing opens the deck first
      // (the last one used, else the first PDF in the airlock), then jumps.
      const src = deck ? deck.src : await firstDeck().then(
        p => p && "/media/" + p.split("/").map(encodeURIComponent).join("/")).catch(() => null);
      if (!src) return say("no PDF in media/slides yet", 3000);
      await open(src, deck && deck.src === src ? deck.title : undefined);
      if (!deck || !document.body.classList.contains("slides-on")) return;
      if (to === "next" || to === "prev" || to === "first") return;   // opened on slide 1
    }
    const n = to === "next" ? page + 1 : to === "prev" ? page - 1
            : to === "first" ? 1 : to === "last" ? deck.pages : Number(to);
    if (n > deck.pages && to === "next") return say(`${counter()} · end of deck`);
    if (n < 1 && to === "prev") return say(`${counter()} · first slide`);
    if (!(n >= 1 && n <= deck.pages)) return say(`${counter()} · no slide ${to}`);
    return show(n).catch(error => { console.error("[slides]", error); say("could not render that slide", 3000); });
  }

  // The first deck in the airlock, for the S key and a bare "slides" command.
  async function firstDeck() {
    const tree = await (await fetch("/props", { cache: "no-store" })).json();
    const all = [];
    (function walk(d) { (d.items || []).forEach(p => all.push(p)); (d.dirs || []).forEach(walk); })(tree);
    return all.find(p => /\.pdf$/i.test(p));
  }

  // Commands run in arrival order: an "open" is still loading pdf.js and the
  // document when a "slide 3" from the same heartbeat (or reply) arrives.
  let queue = Promise.resolve();
  function command(c) {
    queue = queue.then(() => {
      if (c.op === "open" && c.src) return open(c.src, c.title);
      if (c.op === "go") return go(c.to);
      if (c.op === "close") return close();
    }).catch(error => console.error("[slides]", error));
  }

  const move = to => command({ op: "go", to });
  addEventListener("keydown", async e => {
    if (e.target.closest?.("input, textarea, select, button, [contenteditable]")) return;
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const on = document.body.classList.contains("slides-on");
    if (e.code === "KeyS" && !e.repeat) {
      if (on) return command({ op: "close" });
      if (deck) return command({ op: "open", src: deck.src, title: deck.title });
      const p = await firstDeck().catch(() => null);
      if (p) command({ op: "open", src: "/media/" + p.split("/").map(encodeURIComponent).join("/") });
      else say("no PDF in media/slides yet", 3000);
      return;
    }
    if (!on) return;
    const k = e.key;
    if (/^[0-9]$/.test(k)) { typed = (typed + k).slice(-3); say(`go to slide ${typed}…`, 0); return; }
    if (k === "Enter" && typed) { const n = +typed; typed = ""; move(n); e.preventDefault(); return; }
    typed = "";
    if (["ArrowRight", "ArrowDown", "PageDown", "n", "N"].includes(k)) move("next");
    else if (["ArrowLeft", "ArrowUp", "PageUp", "Backspace"].includes(k)) move("prev");
    else if (k === "Home") move("first");
    else if (k === "End") move("last");
    else if (k === "Escape") command({ op: "close" });
    else if (k === "h" || k === "H") document.body.classList.toggle("pip-off");
    else return;
    e.preventDefault();
  });

  let resizeTimer = 0;
  addEventListener("resize", () => {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(() => {
      if (!deck) return;
      cache = new Map();
      root.replaceChildren();
      showing = null;
      if (document.body.classList.contains("slides-on")) show(page);
    }, 200);
  });

  window.jarvisSlides = {
    command,
    // Reported in the stage heartbeat so voice agents can see the slide.
    state: () => deck && document.body.classList.contains("slides-on")
      ? { title: deck.title, src: deck.src, page, pages: deck.pages } : null,
  };
})();
