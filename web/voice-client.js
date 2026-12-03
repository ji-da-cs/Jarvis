/* SPDX-License-Identifier: AGPL-3.0-or-later */
(async () => {
  if (new URLSearchParams(location.search).get('role') === 'render') return;
  let settings;
  try {
    const response = await fetch('/voice/status');
    if (!response.ok) return;
    settings = await response.json();
  } catch { return; }

  // ---------- look ----------
  const style = document.createElement('style');
  style.textContent = `
  #jv{--glass:rgba(5,24,26,.80);--edge:rgba(94,234,212,.32);--text:#e6fffc;--muted:#9cc9c4;--ok:#34d399;--warn:#fbbf24;--rec:#fb7185;
      position:fixed;z-index:10000;left:50%;bottom:64px;transform:translateX(-50%);width:min(560px,calc(100vw - 32px));
      display:flex;flex-direction:column;align-items:center;gap:8px;font:14px/1.4 system-ui,-apple-system,sans-serif;color:var(--text);pointer-events:none}
  #jv *{box-sizing:border-box}
  #jv .jv-bar,#jv .jv-card,#jv .jv-chips button{pointer-events:auto;background:var(--glass);border:1px solid var(--edge);
      -webkit-backdrop-filter:blur(14px);backdrop-filter:blur(14px);box-shadow:0 10px 30px rgba(0,0,0,.35)}
  #jv .jv-bar{display:flex;align-items:center;gap:10px;min-height:44px;padding:6px 16px 6px 8px;border-radius:999px;cursor:pointer;
      transition:background .25s,border-color .25s,box-shadow .25s,padding .25s;max-width:100%}
  #jv .jv-mic{flex:none;width:30px;height:30px;border-radius:50%;display:grid;place-items:center;background:rgba(94,234,212,.14);color:#5eead4;transition:background .25s,color .25s}
  #jv .jv-mic svg{width:16px;height:16px}
  #jv .jv-label{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:var(--muted)}
  #jv .jv-label b{color:var(--text);font-weight:600}
  #jv kbd{font:600 11px system-ui;padding:1px 6px;border-radius:5px;border:1px solid var(--edge);color:var(--text)}
  #jv canvas{display:none;width:120px;height:26px}
  #jv .jv-time{display:none;font-variant-numeric:tabular-nums;color:#ffd5dc;font-size:13px}
  #jv[data-state=armed] .jv-bar{border-color:#5eead4;box-shadow:0 0 0 4px rgba(94,234,212,.13),0 10px 30px rgba(0,0,0,.4)}
  #jv[data-state=armed] .jv-mic{background:#5eead4;color:#04201f}
  #jv[data-state=armed] canvas,#jv[data-state=armed] .jv-time{display:block}
  #jv[data-state=armed] .jv-time{color:var(--muted)}
  #jv[data-state=armed] .jv-label{color:var(--text)}
  #jv[data-state=listening] .jv-bar{border-color:var(--rec);background:rgba(60,10,22,.86);box-shadow:0 0 0 4px rgba(251,113,133,.16),0 10px 30px rgba(0,0,0,.4)}
  #jv[data-state=listening] .jv-mic{background:var(--rec);color:#fff;animation:jv-pulse 1.1s ease-in-out infinite}
  #jv[data-state=listening] canvas,#jv[data-state=listening] .jv-time{display:block}
  #jv[data-state=listening] .jv-label{color:#ffe4e8}
  #jv[data-state=working] .jv-mic{background:rgba(94,234,212,.22)}
  #jv[data-state=working] .jv-mic svg{animation:jv-spin 1s linear infinite}
  #jv[data-state=working] .jv-label{background:linear-gradient(90deg,var(--muted) 0%,#fff 50%,var(--muted) 100%);background-size:200% 100%;
      -webkit-background-clip:text;background-clip:text;color:transparent;animation:jv-shine 1.4s linear infinite}
  @keyframes jv-pulse{50%{box-shadow:0 0 0 8px rgba(251,113,133,0)}0%{box-shadow:0 0 0 0 rgba(251,113,133,.55)}}
  @keyframes jv-spin{to{transform:rotate(360deg)}}
  @keyframes jv-shine{to{background-position:-200% 0}}
  #jv .jv-card{width:100%;border-radius:16px;padding:12px 16px;display:grid;grid-template-columns:28px 1fr;gap:2px 10px;
      opacity:0;transform:translateY(8px);transition:opacity .25s,transform .25s;pointer-events:none}
  #jv .jv-card.jv-show{opacity:1;transform:none;pointer-events:auto}
  #jv .jv-icon{grid-row:span 3;width:28px;height:28px;border-radius:50%;display:grid;place-items:center;font-weight:700;font-size:15px}
  #jv .jv-card.jv-ok .jv-icon{background:rgba(52,211,153,.18);color:var(--ok)}
  #jv .jv-card.jv-warn .jv-icon{background:rgba(251,191,36,.18);color:var(--warn)}
  #jv .jv-card.jv-note .jv-icon{background:rgba(94,234,212,.16);color:#5eead4}
  #jv .jv-title{font-weight:650;font-size:15px}
  #jv .jv-reply{color:var(--text);opacity:.92;max-height:7.2em;overflow:auto}
  #jv .jv-reply:empty,#jv .jv-heard:empty{display:none}
  #jv .jv-heard{color:var(--muted);font-size:12.5px}
  #jv .jv-chips{display:flex;flex-wrap:wrap;justify-content:center;gap:6px;transition:opacity .3s}
  #jv .jv-chips.jv-hide{opacity:0}
  #jv .jv-chips.jv-hide button{pointer-events:none}
  #jv .jv-chips button{font:inherit;font-size:13px;color:var(--text);border-radius:999px;padding:5px 12px;cursor:pointer;transition:border-color .2s,background .2s}
  #jv .jv-chips button:hover{border-color:#5eead4;background:rgba(12,52,54,.9)}
  #jv .jv-chips button.jv-pick{border-color:var(--warn)}
  #jv:hover .jv-chips.jv-hide{opacity:1}
  #jv:hover .jv-chips.jv-hide button{pointer-events:auto}
  #voice-panel{position:fixed;z-index:10000;top:16px;left:16px;width:min(340px,calc(100vw - 32px));padding:14px;background:rgba(5,24,26,.9);
      -webkit-backdrop-filter:blur(14px);backdrop-filter:blur(14px);border:1px solid rgba(94,234,212,.32);border-radius:14px;color:#e6fffc;font:14px/1.5 system-ui;pointer-events:auto}
  #voice-panel[hidden]{display:none}
  #voice-panel h2{font-size:14px;margin:0 0 4px}
  #voice-panel .sub{color:#9cc9c4;font-size:12.5px;margin:0 0 8px}
  #voice-panel button,#voice-panel input,#voice-panel select{font:inherit;border-radius:8px;padding:7px 9px;border:1px solid rgba(94,234,212,.32);background:#0c3436;color:#edffff}
  #voice-panel button{cursor:pointer}
  #voice-panel button:disabled{opacity:.5;cursor:default}
  #voice-panel form{display:flex;gap:6px;margin-top:10px}
  #voice-panel form input{min-width:0;flex:1}
  #voice-panel label{display:flex;align-items:center;gap:8px;margin-top:10px}
  #voice-panel .row{display:flex;gap:6px;margin-top:10px}
  #voice-panel p{margin:8px 0 0;color:#9cc9c4;font-size:12.5px}
  #jv .jv-hint{display:none;font-size:12.5px;letter-spacing:.2px;color:var(--muted);text-align:center;
      text-shadow:0 1px 8px rgba(0,0,0,.9);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:100%}
  #jv .jv-hint kbd{font-size:10.5px}
  #jv.jv-ringed{width:min(460px,calc(100vw - 32px));bottom:auto;gap:7px}
  #jv.jv-ringed .jv-card:not(.jv-show){display:none}
  #jv.jv-ringed .jv-card.jv-show{animation:jv-rise .22s ease-out}
  @keyframes jv-rise{from{opacity:0;transform:translateY(-6px)}}
  #jv.jv-ringed .jv-bar{display:none}
  #jv.jv-touch.jv-ringed .jv-bar{display:flex;order:1}
  #jv.jv-ringed .jv-hint{display:block;order:-2}
  #jv.jv-ringed .jv-card{order:-1}
  #jv.jv-ringed[data-state=listening] .jv-hint{color:#ffd5dc}
  @media (prefers-reduced-motion:reduce){#jv *{animation:none!important;transition:none!important}}`;
  document.head.append(style);

  const MIC = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/></svg>';
  const SPIN = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M12 3a9 9 0 1 0 9 9"/></svg>';
  const hud = document.createElement('div');
  hud.id = 'jv';
  // Phones and tablets have no Space key: the mic bar stays visible (even under
  // the ring) and the hints say "tap the mic".
  const touch = matchMedia('(pointer: coarse)').matches;
  if (touch) hud.classList.add('jv-touch');
  hud.innerHTML = `
    <div class="jv-hint" aria-hidden="true"></div>
    <div class="jv-card" role="status" aria-live="polite"><span class="jv-icon"></span><span class="jv-title"></span><span class="jv-reply"></span><span class="jv-heard"></span></div>
    <div class="jv-chips" aria-label="Suggestions"></div>
    <div class="jv-bar" role="button" tabindex="-1" aria-label="Voice: press Space or click to start or stop listening" title="Space or click: start or stop listening">
      <span class="jv-mic">${MIC}</span><span class="jv-label"></span><canvas width="240" height="52"></canvas><span class="jv-time"></span>
    </div>`;
  document.body.append(hud);
  const hint = hud.querySelector('.jv-hint');
  const bar = hud.querySelector('.jv-bar'), micIcon = hud.querySelector('.jv-mic'), label = hud.querySelector('.jv-label');
  const wave = hud.querySelector('canvas'), clock = hud.querySelector('.jv-time'), chipsBox = hud.querySelector('.jv-chips');
  const card = hud.querySelector('.jv-card'), cardIcon = card.querySelector('.jv-icon'), cardTitle = card.querySelector('.jv-title');
  const cardReply = card.querySelector('.jv-reply'), cardHeard = card.querySelector('.jv-heard');

  // Settings and fallbacks live in the V panel, out of the presenter's way.
  const panel = document.createElement('section');
  panel.id = 'voice-panel';
  panel.hidden = true;
  panel.setAttribute('aria-label', 'Voice settings');
  panel.innerHTML = `<h2>Voice</h2>
    <p class="sub">${settings.agent ? `Commands and Claude (${settings.agent_model})` : 'Board commands only'} · Whisper ${settings.stt_model}</p>
    <label>Transcription <select id="voice-source"><option value="server">Whisper on this server</option><option value="browser">Browser speech service</option></select></label>
    <label><input id="voice-speak" type="checkbox"> Read replies aloud</label>
    <form><input aria-label="Type a command" placeholder="Type: next slide" maxlength="4000" required><button type="submit">Send</button></form>
    <div class="row"><button id="voice-record" type="button">Start listening</button><button id="voice-log" type="button" disabled>Trial log (0)</button></div>
    <p id="voice-status" role="status" aria-live="polite">Press Space (or click the voice bar) to start or stop listening. Press V to close.</p>`;
  document.body.append(panel);
  const record = panel.querySelector('#voice-record'), status = panel.querySelector('#voice-status');
  const form = panel.querySelector('form'), input = form.querySelector('input'), send = form.querySelector('button');
  const source = panel.querySelector('#voice-source'), speak = panel.querySelector('#voice-speak');
  const logButton = panel.querySelector('#voice-log');
  // Per-viewer preference only; works without storage.
  try { speak.checked = localStorage.getItem('jarvis.speak') === '1'; } catch {}
  speak.addEventListener('change', () => { try { localStorage.setItem('jarvis.speak', speak.checked ? '1' : '0'); } catch {} });

  // ---------- state ----------
  // Hands-free: Space turns listening on and off. While on, the page finds
  // each spoken phrase itself and sends only that phrase; silence never
  // leaves the browser. Board commands run as heard; anything else reaches
  // Claude only when it starts with "Jarvis".
  let engine = null, recognition = null, starting = false, busy = false, pending = null;
  let idleTimer, chipTimer, noteTimer, lastModel = null;
  const listening = () => !!engine || !!recognition;
  const setState = (state, text) => {
    hud.dataset.state = state;
    micIcon.innerHTML = state === 'working' ? SPIN : MIC;
    label.innerHTML = text;
    // Under the ring, its status word already says LISTENING; the hint says what to do.
    hint.innerHTML = state === 'armed' && text === armedLabel()
      ? (settings.agent ? 'Say a command, or “Jarvis, …” to ask' : 'Say a command') + ' · ' + (touch ? 'tap the mic to stop' : '<kbd>Space</kbd> stops')
      : text;
    record.textContent = listening() || starting ? 'Stop listening' : 'Start listening';
  };
  const armedLabel = () => settings.agent ? 'Listening · say a command or “Jarvis, …”' : 'Listening · say a command';
  const rest = () => {
    if (busy) return;
    clearTimeout(noteTimer);
    setState(listening() ? 'armed' : 'idle', listening() ? armedLabel() : (touch ? 'Tap the mic to start listening' : 'Press <kbd>Space</kbd> to start listening'));
  };
  const note = (text, ms = 2600) => {  // a brief line in the bar, then back to rest
    if (busy) return;
    setState(listening() ? 'armed' : 'idle', text);
    clearTimeout(noteTimer); noteTimer = setTimeout(rest, ms);
  };
  const hideCardLater = ms => { clearTimeout(idleTimer); idleTimer = setTimeout(() => card.classList.remove('jv-show'), ms); };
  const showCard = (kind, title, reply = '', heard = '', ms = 7000) => {
    card.className = `jv-card jv-${kind} jv-show`;
    cardIcon.textContent = kind === 'ok' ? '✓' : kind === 'warn' ? '!' : 'i';
    cardTitle.textContent = title; cardReply.textContent = reply; cardHeard.textContent = heard;
    hideCardLater(ms);
  };
  const message = text => { status.textContent = text; };  // mirrored in the V panel

  // ---------- suggestions ----------
  const slides = () => window.jarvisSlides?.state?.() || null;
  function suggestions() {
    const deck = slides();
    if (deck) return ['next slide', 'previous slide', deck.pages >= 3 && deck.page !== 3 ? 'go to slide 3' : 'first slide', 'end the presentation'];
    if (lastModel) return ['make it bigger', 'rotate left', 'explode it halfway', 'remove it'];
    const start = ['show fireball', 'start the presentation', settings.agent ? 'Jarvis, what can you do?' : 'show Demo assembly'];
    return window.jarvisRing?.el?.() ? start : ['reset', ...start];  // reset brings the ring back
  }
  function showChips(list = suggestions(), pick = false, ms = 9000) {
    chipsBox.replaceChildren(...list.map(text => {
      const chip = document.createElement('button');
      chip.type = 'button'; chip.textContent = text; if (pick) chip.className = 'jv-pick';
      chip.addEventListener('click', () => { chip.blur(); sendText(text, 'chip'); });
      return chip;
    }));
    chipsBox.classList.remove('jv-hide');
    clearTimeout(chipTimer); chipTimer = setTimeout(() => chipsBox.classList.add('jv-hide'), ms);
  }

  // ---------- what a command did, in words ----------
  const MOVES = {next: 'Next slide', prev: 'Previous slide', first: 'First slide', last: 'Last slide'};
  function describe(cmd) {
    switch (cmd.a) {
      case 'hand': return cmd.mode === 'holo' ? `Hologram · ${cmd.title}` : `Showing ${cmd.title}`;
      case 'explode': return 'Exploded view';
      case 'assemble': return 'Reassembled';
      case 'hover': return 'Highlighted';
      case 'reset': return 'Stage reset';
      case 'clear': return 'Stage cleared';
      case 'pose': {
        const on = cmd.title ? ` · ${cmd.title}` : '';
        const words = {scale: {up: 'Bigger', down: 'Smaller', reset: 'Normal size'},
          rotate: {left: 'Rotated left', right: 'Rotated right', up: 'Tilted up', down: 'Tilted down',
                   around: 'Turned around', reset: 'Facing forward'},
          spin: {start: 'Spinning', stop: 'Holding still'},
          move: {left: 'Moved left', right: 'Moved right', up: 'Moved up', down: 'Moved down', center: 'Centered'}};
        if (cmd.op === 'spread') return `Exploded ${Math.round(cmd.amount * 100)}%${on}`;
        if (cmd.op === 'remove') return `Removed${on || ' the last item'}`;
        return (words[cmd.op]?.[cmd.dir] || 'Done') + on;
      }
      case 'slides': return cmd.op === 'open' ? `Presenting ${cmd.title}` : cmd.op === 'close' ? 'Presentation ended'
        : MOVES[cmd.to] || `Slide ${cmd.to}`;
      default: return 'Done';
    }
  }
  const quote = text => text ? `Heard “${text.replace(/[.!?]+$/, '')}”` : '';

  // ---------- live-trial timing ----------
  // Speech end = the last loud moment of the phrase (the end detector then
  // waits ~0.8 s of quiet, which is part of the measured latency). The replay
  // benchmark uses upload start. Trials stay in this tab until downloaded.
  const trials = [];
  window.jarvisVoice = {trials};
  logButton.addEventListener('click', () => {
    const blob = new Blob(trials.map(t => JSON.stringify(t) + '\n'), {type: 'application/x-ndjson'});
    const link = Object.assign(document.createElement('a'), {href: URL.createObjectURL(blob),
      download: `jarvis-trials-${new Date().toISOString().replace(/[:.]/g, '-')}.jsonl`});
    link.click(); setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  });
  // The stage fires jarvis:commands when a heartbeat delivers queued commands.
  const nextStageCommand = (since, wait) => new Promise(resolve => {
    if (since.at != null) return resolve(since.at);
    const done = setTimeout(() => resolve(null), wait);
    addEventListener('jarvis:commands', () => { clearTimeout(done); resolve(performance.now()); }, {once: true});
  });

  // ---------- one turn ----------
  async function submit(path, body, headers, kind, shown, end) {
    busy = true; send.disabled = true;
    setState('working', shown ? `“${shown}”` : 'Transcribing…');
    chipsBox.classList.add('jv-hide');
    message('Processing on the server…');
    end ??= performance.now();
    const stage = {at: null};  // a heartbeat can deliver before the response arrives
    const onStage = () => { stage.at ??= performance.now(); };
    addEventListener('jarvis:commands', onStage);
    const trial = {at: new Date().toISOString(), input: kind, upload_bytes: body.size ?? body.length};
    try {
      const response = await fetch(path, {method: 'POST', headers, body});
      const data = await response.json();
      const answered = performance.now();
      const took = `${((answered - end) / 1000).toFixed(1)} s`;
      Object.assign(trial, {status: response.status, transcript: data.transcript ?? null, reply: data.reply ?? null,
        error: data.error ?? null, route: data.route ?? null, commands: data.commands ?? [], timing: data.timing ?? {},
        speech_end_to_response_ms: Math.round(answered - end)});
      trials.push(trial); if (trials.length > 1000) trials.shift();
      logButton.disabled = false; logButton.textContent = `Trial log (${trials.length})`;
      const heard = [quote(data.transcript), took].filter(Boolean).join(' · ');
      const commands = data.commands || [];
      busy = false;
      if (data.route === 'ignored') {
        removeEventListener('jarvis:commands', onStage);
        if (data.transcript) note(`Ignored “${data.transcript.replace(/[.!?]+$/, '')}”`);
        return;
      }
      if (!response.ok) {
        removeEventListener('jarvis:commands', onStage);
        showCard('warn', data.error || 'Voice request failed.', '', heard, 9000);
        message(data.error || 'Voice request failed.');
        showChips(data.choices?.length ? data.choices : suggestions(), !!data.choices?.length, 12000);
        return;
      }
      commands.filter(c => c.a === 'hand').forEach(c => { lastModel = c.title; });
      if (commands.some(c => c.a === 'clear' || c.a === 'reset' || (c.a === 'pose' && c.op === 'remove'))) lastModel = null;
      const title = commands.length ? commands.map(describe).join(' · ') : (data.route === 'agent' ? 'Claude' : data.route === 'answer' ? 'Jarvis' : 'Nothing to do');
      // Claude's replies and the stage answers are spoken; fixed commands carry boilerplate.
      const said = data.route === 'agent' || data.route === 'answer' ? data.reply || '' : '';
      showCard(commands.length ? 'ok' : 'note', title, said, heard);
      message(`${title}${said ? ' — ' + said : ''} (${heard})`);
      if (said && speak.checked && 'speechSynthesis' in window) {
        speechSynthesis.cancel(); speechSynthesis.speak(new SpeechSynthesisUtterance(said));
      }
      if (!commands.length) { removeEventListener('jarvis:commands', onStage); showChips(); return; }
      nextStageCommand(stage, 3000).then(async at => {
        removeEventListener('jarvis:commands', onStage);
        trial.speech_end_to_stage_ms = at == null ? null : Math.round(at - end);
        if (at == null) {
          showCard('warn', `${title}, but the stage did not pick it up`, 'Keep this tab in front, and open only one stage tab.', heard, 9000);
          return;
        }
        if (commands.some(c => c.a === 'slides' && c.op !== 'close')) {
          await new Promise(r => setTimeout(r, 450));  // slides load asynchronously
          const deck = slides();
          if (deck) cardTitle.textContent = `${deck.title} · slide ${deck.page} of ${deck.pages}`;
        }
        showChips();
      });
    } catch {
      removeEventListener('jarvis:commands', onStage);
      showCard('warn', 'Cannot reach the Jarvis server.', 'Check that launch.py is still running.', '', 9000);
      message('Cannot reach the Jarvis server.');
    } finally {
      busy = false; send.disabled = false;
      if (hud.dataset.state === 'working') rest();  // keep a note() that is showing
      // A phrase that ended while the last one was processing goes next.
      if (pending) { const next = pending; pending = null; next(); }
    }
  }
  const sendText = (text, kind) => {
    if (busy || !text.trim()) return;
    submit('/voice/text', JSON.stringify({text: text.trim()}), {'Content-Type': 'application/json'}, kind, text.trim());
  };
  const queue = run => { if (busy) pending = run; else run(); };

  // ---------- speech detection (Whisper path) ----------
  // Raw audio is tapped in an AudioWorklet and cut into 20 ms blocks. A phrase
  // starts after 60 ms above the noise floor and ends after 0.8 s of quiet;
  // 0.4 s before the onset is kept so the first syllable is not clipped.
  const WORKLET = 'class JvTap extends AudioWorkletProcessor{process(i){const c=i[0]&&i[0][0];if(c)this.port.postMessage(c.slice(0));return true}}registerProcessor("jv-tap",JvTap);';
  const BLOCK = 0.02, PRE = 20, START = 3, END = 40, KEEP = 10, MIN = 12, MAX = 750;
  async function startEngine() {
    const stream = await navigator.mediaDevices.getUserMedia({audio: {echoCancellation: true, noiseSuppression: true, autoGainControl: true}, video: false});
    let ctx;
    try {
      ctx = new AudioContext();
      await ctx.audioWorklet.addModule(URL.createObjectURL(new Blob([WORKLET], {type: 'text/javascript'})));
    } catch (error) { stream.getTracks().forEach(t => t.stop()); ctx?.close(); throw error; }
    const src = ctx.createMediaStreamSource(stream), tap = new AudioWorkletNode(ctx, 'jv-tap'), mute = ctx.createGain();
    mute.gain.value = 0;
    src.connect(tap).connect(mute).connect(ctx.destination);
    const size = Math.round(ctx.sampleRate * BLOCK);
    const e = {stream, ctx, tap, rate: ctx.sampleRate, block: new Float32Array(size), fill: 0, pre: [], seg: null,
               floor: 0.004, loud: 0, quiet: 0, spoken: 0, lastLoud: 0, peak: 0, since: performance.now(), segStart: 0,
               levels: new Array(36).fill(0), warned: false};
    tap.port.onmessage = ({data}) => {
      for (let i = 0; i < data.length;) {
        const n = Math.min(data.length - i, size - e.fill);
        e.block.set(data.subarray(i, i + n), e.fill); e.fill += n; i += n;
        if (e.fill === size) { onBlock(e, e.block.slice()); e.fill = 0; }
      }
    };
    return e;
  }
  function onBlock(e, block) {
    let sum = 0; for (const v of block) sum += v * v;
    const rms = Math.sqrt(sum / block.length);
    e.peak = Math.max(e.peak, rms);
    e.level = rms;
    e.levels.push(Math.min(1, rms * 6)); e.levels.shift();
    // Do not hear our own spoken reply.
    const talking = speak.checked && window.speechSynthesis?.speaking;
    const startAt = Math.max(0.012, e.floor * 3), stayAt = Math.max(0.008, e.floor * 2);
    if (!e.seg) {
      if (talking) { e.pre = []; e.loud = 0; return; }
      e.pre.push(block); if (e.pre.length > PRE) e.pre.shift();
      if (rms > startAt) {
        if (++e.loud >= START) {
          e.seg = e.pre; e.pre = []; e.spoken = e.loud; e.quiet = 0;
          e.lastLoud = performance.now(); e.segStart = performance.now();
          if (!busy) setState('listening', 'Hearing you…');
        }
      } else { e.loud = 0; e.floor = e.floor * 0.97 + rms * 0.03; }
      if (!e.warned && performance.now() - e.since > 6000 && e.peak < 0.003) {
        e.warned = true;
        showCard('warn', 'No sound is reaching the microphone',
          'Allow Chrome in System Settings → Privacy & Security → Microphone, and check the input device.', '', 12000);
      }
      return;
    }
    e.seg.push(block);
    if (rms > stayAt) { e.quiet = 0; e.spoken++; e.lastLoud = performance.now(); } else e.quiet++;
    if (e.quiet >= END || e.seg.length >= MAX) {
      const blocks = e.seg.slice(0, e.seg.length - Math.max(0, e.quiet - KEEP)), spoken = e.spoken, end = e.lastLoud;
      e.seg = null; e.loud = 0;
      if (spoken < MIN) { rest(); return; }  // a click or a cough
      const wav = encodeWav(blocks, e.rate);
      if (!busy) setState('working', 'Transcribing…');
      queue(() => submit('/voice/audio', wav, {'Content-Type': 'audio/wav', 'X-Voice-Mode': 'hands-free'}, 'hands-free', '', end));
    }
  }
  function encodeWav(blocks, rate) {
    const total = blocks.reduce((n, b) => n + b.length, 0), ratio = rate / 16000;
    const out = Math.floor(total / ratio), pcm = new Int16Array(out);
    const all = new Float32Array(total); let at = 0;
    for (const b of blocks) { all.set(b, at); at += b.length; }
    for (let i = 0; i < out; i++) {  // linear resample to 16 kHz, what Whisper expects
      const x = i * ratio, j = Math.floor(x), f = x - j, v = all[j] * (1 - f) + (all[j + 1] ?? all[j]) * f;
      pcm[i] = Math.max(-1, Math.min(1, v)) * 0x7fff;
    }
    const head = new DataView(new ArrayBuffer(44)), w = (o, t) => [...t].forEach((c, k) => head.setUint8(o + k, c.charCodeAt(0)));
    w(0, 'RIFF'); head.setUint32(4, 36 + pcm.byteLength, true); w(8, 'WAVE'); w(12, 'fmt ');
    head.setUint32(16, 16, true); head.setUint16(20, 1, true); head.setUint16(22, 1, true);
    head.setUint32(24, 16000, true); head.setUint32(28, 32000, true); head.setUint16(32, 2, true); head.setUint16(34, 16, true);
    w(36, 'data'); head.setUint32(40, pcm.byteLength, true);
    return new Blob([head, pcm], {type: 'audio/wav'});
  }
  function stopEngine() {
    if (!engine) return;
    engine.tap.port.onmessage = null;
    engine.stream.getTracks().forEach(t => t.stop());
    engine.ctx.close().catch(() => {});
    engine = null;
  }

  // ---------- waveform ----------
  function draw() {
    if (!listening()) return;
    const g = wave.getContext('2d'), levels = engine ? engine.levels
      : Array.from({length: 36}, (_, i) => 0.08 + 0.06 * Math.sin(performance.now() / 200 + i / 3));
    g.clearRect(0, 0, wave.width, wave.height);
    g.fillStyle = hud.dataset.state === 'listening' ? '#ffd5dc' : '#5eead4';
    const w = wave.width / levels.length;
    levels.forEach((v, i) => {
      const h = Math.max(4, v * wave.height);
      g.beginPath(); g.roundRect(i * w + w * .2, (wave.height - h) / 2, w * .6, h, 3); g.fill();
    });
    const from = engine?.seg ? engine.segStart : (engine?.since ?? performance.now());
    const secs = (performance.now() - from) / 1000;
    clock.textContent = engine?.seg ? secs.toFixed(1) + ' s' : `${Math.floor(secs / 60)}:${String(Math.floor(secs % 60)).padStart(2, '0')}`;
    requestAnimationFrame(draw);
  }

  // ---------- on / off ----------
  async function startListening() {
    if (listening() || starting) return;
    if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
      showCard('warn', 'The microphone needs HTTPS or localhost.', 'Open the secure address.', '', 10000); return;
    }
    card.classList.remove('jv-show');
    if (source.value === 'browser') return startRecognition();
    starting = true; setState('armed', 'Opening the microphone…');
    try { engine = await startEngine(); }
    catch (error) {
      const blocked = error.name === 'NotAllowedError' || error.name === 'SecurityError';
      showCard('warn', blocked ? 'Microphone blocked' : 'Cannot start the microphone',
        blocked ? 'Allow it from the icon left of the address bar, then ' + (touch ? 'tap the mic again.' : 'press Space again.') : error.message, '', 12000);
    } finally { starting = false; rest(); }
    if (engine) { showChips(suggestions(), false, 6000); draw(); }
  }
  function startRecognition() {
    const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!Recognition) { showCard('warn', 'This browser has no speech service.', 'Choose Whisper in the V panel.', '', 9000); return; }
    recognition = new Recognition();
    Object.assign(recognition, {lang: 'en-US', continuous: true, interimResults: false});
    recognition.onresult = event => {
      for (let i = event.resultIndex; i < event.results.length; i++) {
        if (!event.results[i].isFinal) continue;
        const text = event.results[i][0].transcript.trim(), end = performance.now();
        if (text) queue(() => submit('/voice/text', JSON.stringify({text, mode: 'hands-free'}),
          {'Content-Type': 'application/json'}, 'browser', text, end));
      }
    };
    recognition.onerror = event => { if (event.error !== 'no-speech') showCard('warn', `Browser speech: ${event.error}`, 'Try Whisper in the V panel.', '', 9000); };
    // Chrome ends a continuous session after a pause; keep it alive while on.
    recognition.onend = () => { if (recognition) try { recognition.start(); } catch { recognition = null; rest(); } };
    try { recognition.start(); rest(); draw(); showChips(suggestions(), false, 6000); }
    catch (error) { recognition = null; showCard('warn', error.message, '', '', 9000); }
  }
  function stopListening() {
    stopEngine();
    if (recognition) { const r = recognition; recognition = null; r.onend = null; r.abort(); }
    rest();
  }
  const toggle = () => (listening() || starting ? stopListening() : startListening());

  // ---------- input ----------
  bar.addEventListener('click', () => { bar.blur(); toggle(); });
  record.addEventListener('click', () => { record.blur(); toggle(); });
  source.addEventListener('change', () => {
    message(source.value === 'browser'
      ? 'The browser may send audio to its speech provider; only the transcript reaches this server.'
      : 'Only detected phrases are sent to this server, and they are not saved.');
    if (listening()) { stopListening(); startListening(); }
  });
  // Buttons do not swallow Space, so clicking anything never breaks the toggle.
  const typing = event => event.target.closest?.('input:not([type=checkbox]), textarea, select, [contenteditable]');
  addEventListener('keydown', event => {
    if (typing(event) || event.ctrlKey || event.metaKey || event.altKey || event.repeat) return;
    if (event.code === 'KeyV') { panel.hidden = !panel.hidden; return; }
    if (event.code !== 'Space') return;
    event.preventDefault();
    toggle();
  }, true);
  form.addEventListener('submit', event => {
    event.preventDefault();
    sendText(input.value, 'typed'); input.value = ''; input.blur();
  });
  window.addEventListener('pagehide', stopListening);

  // ---------- the ring ----------
  // While the Jarvis ring is on the stage, listening lives inside it: the
  // ring's status word and band show the state, and the hint, result card and
  // suggestions sit just under it. With no ring (after "clear"), the voice
  // bar at the bottom takes over.
  const RING_WORDS = {armed: ['listening', 'LISTENING'], listening: ['listening', 'HEARING'], working: ['thinking', 'THINKING']};
  function frame() {
    const ring = window.jarvisRing, el = ring?.el?.();
    const [rs, word] = RING_WORDS[hud.dataset.state] || [];
    const level = engine ? engine.level || 0 : recognition ? 0.04 + 0.03 * Math.sin(performance.now() / 200) : 0;
    ring?.set(rs || null, level, word || null);
    if (el) {
      const r = el.getBoundingClientRect(), half = Math.min(210, innerWidth / 2 - 16);
      // The ring's canvas carries a glow margin; the visible band ends ~12% in.
      const below = r.bottom + 2;
      const h = hud.offsetHeight;
      hud.classList.add('jv-ringed');
      hud.style.left = Math.max(half + 16, Math.min(innerWidth - half - 16, r.left + r.width / 2)) + 'px';
      // Keep clear of the stage's gesture help line along the bottom edge.
      hud.style.top = (below + h < innerHeight - 64 ? below : Math.max(8, r.top - h - 6)) + 'px';
    } else if (hud.classList.contains('jv-ringed')) {
      hud.classList.remove('jv-ringed'); hud.style.left = ''; hud.style.top = '';
    }
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);

  rest();
  showChips(suggestions(), false, 10000);
})();
