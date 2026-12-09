/* SPDX-License-Identifier: AGPL-3.0-or-later */
// Jarvis timer: a five minute presenter countdown in the top-left corner.
// It sits above the stage and the PDF slides, turns red for the last 30
// seconds, flashes at 0:00 and then hides itself.
//
// Driven by the "timer" board command ({a:"timer", op:"start"|"stop"}).
// Starting it again restarts from 5:00.
(() => {
  if (new URLSearchParams(location.search).get("role") === "render") return;
  const LENGTH_MS = 5 * 60 * 1000;
  const WARN_MS = 30 * 1000;
  const FLASH_MS = 4000;

  const style = document.createElement("style");
  style.textContent = `
  #jarvis-timer { position:fixed; left:18px; top:14px; z-index:998; padding:6px 18px;
                  border-radius:999px; background:rgba(4,20,22,.72); color:#8ff0e4;
                  border:1px solid rgba(111,229,214,.45); pointer-events:none;
                  font:600 30px/1.2 "SF Mono",Menlo,Consolas,monospace;
                  font-variant-numeric:tabular-nums; letter-spacing:.04em;
                  box-shadow:0 8px 30px rgba(0,0,0,.45); transition:color .4s, border-color .4s; }
  #jarvis-timer.warn { color:#ff6b6b; border-color:rgba(255,107,107,.6); }
  #jarvis-timer.done { animation:jarvis-timer-flash .5s steps(1) infinite; }
  @keyframes jarvis-timer-flash { 50% { opacity:.15; } }`;
  document.head.append(style);

  const el = document.createElement("div");
  el.id = "jarvis-timer";
  el.setAttribute("role", "timer");
  el.setAttribute("aria-label", "Presentation timer");
  el.hidden = true;
  document.body.append(el);

  let end = 0;          // performance.now() when the countdown reaches zero
  let tick = 0;         // interval id while counting
  let hideAt = 0;       // timeout id for the post-zero flash

  function draw(left) {
    const s = Math.ceil(Math.max(0, left) / 1000);
    el.textContent = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
    el.classList.toggle("warn", left <= WARN_MS);
  }

  function update() {
    const left = end - performance.now();
    draw(left);
    if (left <= 0) {
      clearInterval(tick); tick = 0;
      el.classList.add("done");
      hideAt = setTimeout(stop, FLASH_MS);
    }
  }

  function start() {
    stop();
    end = performance.now() + LENGTH_MS;
    el.hidden = false;
    update();
    tick = setInterval(update, 200);
  }

  function stop() {
    clearInterval(tick); clearTimeout(hideAt);
    tick = hideAt = 0;
    el.hidden = true;
    el.classList.remove("warn", "done");
  }

  window.jarvisTimer = {
    command(c) { if (c.op === "start") start(); else if (c.op === "stop") stop(); },
    start, stop,
    get running() { return !!tick; },
  };
})();
