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
  // Tailwind (Play CDN, pinned, no build step) styles the voice HUD and panel.
  // Mobile first: unprefixed classes are the phone layout; sm: (640px and up)
  // is the desktop one. Preflight is off so the stage keeps its own base styles.
  await new Promise(resolve => {
    if (window.tailwind) return resolve();
    const script = Object.assign(document.createElement('script'), {src: 'https://cdn.tailwindcss.com/3.4.17'});
    script.onload = script.onerror = resolve;
    document.head.append(script);
  });
  if (window.tailwind) tailwind.config = {
    corePlugins: {preflight: false},
    theme: {extend: {
      colors: {jv: {glass: 'rgba(5,24,26,.8)', sheet: 'rgba(5,24,26,.94)', edge: 'rgba(94,234,212,.32)', ink: '#e6fffc',
                    muted: '#9cc9c4', ok: '#34d399', warn: '#fbbf24', rec: '#fb7185', teal: '#5eead4', deep: '#0c3436'}},
      keyframes: {'jv-pulse': {'0%': {boxShadow: '0 0 0 0 rgba(251,113,133,.55)'}, '50%': {boxShadow: '0 0 0 8px rgba(251,113,133,0)'}},
                  'jv-shine': {to: {backgroundPosition: '-200% 0'}},
                  'jv-rise': {from: {opacity: '0', transform: 'translateY(-6px)'}}},
      animation: {'jv-pulse': 'jv-pulse 1.1s ease-in-out infinite', 'jv-shine': 'jv-shine 1.4s linear infinite',
                  'jv-rise': 'jv-rise .22s ease-out'},
    }},
  };
  else console.warn('Jarvis: Tailwind did not load; the voice controls are unstyled.');

  const GLASS = 'border border-solid border-jv-edge bg-jv-glass backdrop-blur-[14px] shadow-[0_10px_30px_rgba(0,0,0,.35)]';
  const FONT = '[font-family:system-ui,-apple-system,sans-serif]';
  // Phones: a docked strip along the bottom edge (safe-area aware), full width.
  // sm+: a centred column above the stage's help line. .jv-ringed (sm+ only)
  // anchors it under the ring; the JS sets left/top.
  const HUD = `group fixed inset-x-0 bottom-0 z-[10000] flex flex-col items-center gap-2 px-3 pt-2
    pb-[max(12px,env(safe-area-inset-bottom))] text-[15px] leading-snug text-jv-ink pointer-events-none ${FONT}
    sm:inset-x-auto sm:left-1/2 sm:bottom-16 sm:w-[min(560px,calc(100vw-32px))] sm:-translate-x-1/2 sm:px-0 sm:pb-0 sm:text-sm
    [&.jv-ringed]:bottom-auto [&.jv-ringed]:w-[min(460px,calc(100vw-32px))] [&.jv-ringed]:gap-[7px]
    [&_*]:box-border [&_kbd]:rounded-[5px] [&_kbd]:border [&_kbd]:border-solid [&_kbd]:border-jv-edge [&_kbd]:px-1.5
    [&_kbd]:py-px [&_kbd]:text-[11px] [&_kbd]:font-semibold [&_kbd]:text-jv-ink
    motion-reduce:[&_*]:!animate-none motion-reduce:[&_*]:!transition-none`;
  const HINT = `hidden max-w-full truncate text-center text-[12.5px] tracking-[.2px] text-jv-muted
    [text-shadow:0_1px_8px_rgba(0,0,0,.9)] group-[.jv-ringed]:block group-[.jv-ringed]:-order-2
    group-data-[state=listening]:text-[#ffd5dc]`;
  const CARD = `${GLASS} pointer-events-none grid w-full grid-cols-[28px_1fr] gap-x-2.5 gap-y-0.5 rounded-2xl px-4 py-3
    opacity-0 translate-y-2 transition duration-300 [&.jv-show]:pointer-events-auto [&.jv-show]:opacity-100
    [&.jv-show]:translate-y-0 group-[.jv-ringed]:-order-1 group-[.jv-ringed]:[&:not(.jv-show)]:hidden
    group-[.jv-ringed]:[&.jv-show]:animate-jv-rise`;
  const ICON = 'row-span-3 grid h-7 w-7 place-items-center rounded-full text-[15px] font-bold';
  const ICON_KIND = {ok: 'bg-[rgba(52,211,153,.18)] text-jv-ok', warn: 'bg-[rgba(251,191,36,.18)] text-jv-warn',
                     note: 'bg-[rgba(94,234,212,.16)] text-jv-teal'};
  // Phones: one swipeable row (no hover to bring hidden chips back, so they stay).
  const CHIPS = `pointer-events-auto flex w-full flex-nowrap justify-start gap-1.5 overflow-x-auto pb-0.5
    [scrollbar-width:none] [&::-webkit-scrollbar]:hidden transition-opacity duration-300
    sm:pointer-events-none sm:flex-wrap sm:justify-center sm:overflow-visible [&.jv-hide]:opacity-0
    [&.jv-hide_button]:pointer-events-none group-hover:[&.jv-hide]:opacity-100 group-hover:[&.jv-hide_button]:pointer-events-auto`;
  const CHIP = `${GLASS} pointer-events-auto shrink-0 cursor-pointer touch-manipulation whitespace-nowrap rounded-full px-3.5 py-2
    text-sm text-jv-ink [font-family:inherit] transition-colors hover:border-jv-teal hover:bg-[rgba(12,52,54,.9)]
    [&.jv-pick]:border-jv-warn sm:px-3 sm:py-[5px] sm:text-[13px]`;
  const ROW = `flex w-full items-center gap-2 sm:w-auto sm:max-w-full group-[.jv-ringed]:order-1
    group-[.jv-ringed:not(.jv-touch)]:hidden`;
  const BAR = `${GLASS} pointer-events-auto flex min-h-[52px] min-w-0 flex-1 cursor-pointer touch-manipulation select-none
    items-center gap-2.5 rounded-full py-1.5 pl-2 pr-4 transition-[background,border-color,box-shadow] duration-300
    sm:min-h-[44px] sm:flex-none
    group-data-[state=armed]:border-jv-teal group-data-[state=armed]:shadow-[0_0_0_4px_rgba(94,234,212,.13),0_10px_30px_rgba(0,0,0,.4)]
    group-data-[state=listening]:border-jv-rec group-data-[state=listening]:bg-[rgba(60,10,22,.86)]
    group-data-[state=listening]:shadow-[0_0_0_4px_rgba(251,113,133,.16),0_10px_30px_rgba(0,0,0,.4)]`;
  const MIC_DOT = `grid h-10 w-10 flex-none place-items-center rounded-full bg-[rgba(94,234,212,.14)] text-jv-teal
    transition-colors duration-300 sm:h-[30px] sm:w-[30px] [&_svg]:h-[18px] [&_svg]:w-[18px] sm:[&_svg]:h-4 sm:[&_svg]:w-4
    group-data-[state=armed]:bg-jv-teal group-data-[state=armed]:text-[#04201f]
    group-data-[state=listening]:animate-jv-pulse group-data-[state=listening]:bg-jv-rec group-data-[state=listening]:text-white
    group-data-[state=working]:bg-[rgba(94,234,212,.22)] group-data-[state=working]:[&_svg]:animate-spin`;
  const LABEL = `min-w-0 flex-1 truncate text-jv-muted sm:flex-none [&_b]:font-semibold [&_b]:text-jv-ink
    group-data-[state=armed]:text-jv-ink group-data-[state=listening]:text-[#ffe4e8]
    group-data-[state=working]:animate-jv-shine group-data-[state=working]:bg-[linear-gradient(90deg,#9cc9c4_0%,#fff_50%,#9cc9c4_100%)]
    group-data-[state=working]:bg-[length:200%_100%] group-data-[state=working]:bg-clip-text group-data-[state=working]:text-transparent`;
  const WAVE = 'hidden h-[26px] w-16 flex-none sm:w-[120px] group-data-[state=armed]:block group-data-[state=listening]:block';
  const CLOCK = `hidden flex-none text-[13px] tabular-nums text-[#ffd5dc] group-data-[state=armed]:block
    group-data-[state=armed]:text-jv-muted group-data-[state=listening]:block`;
  const ROUND = `${GLASS} pointer-events-auto grid h-[52px] w-[52px] flex-none cursor-pointer touch-manipulation place-items-center
    rounded-full p-0 text-jv-muted transition-colors hover:text-jv-ink sm:h-11 sm:w-11 [&_svg]:h-5 [&_svg]:w-5`;

  const MIC = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/></svg>';
  const SPIN = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M12 3a9 9 0 1 0 9 9"/></svg>';
  const GEAR = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0"/><circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="18" r="2"/></svg>';
  const hud = document.createElement('div');
  hud.id = 'jv';
  hud.className = HUD;
  // Phones and tablets have no Space key: the mic bar stays visible (even under
  // the ring), the hints say "tap the mic", and a button opens the settings.
  const touch = matchMedia('(pointer: coarse)').matches;
  const wide = matchMedia('(min-width: 640px)');   // Tailwind's sm
  if (touch) hud.classList.add('jv-touch');
  hud.innerHTML = `
    <div class="jv-hint ${HINT}" aria-hidden="true"></div>
    <div class="jv-card ${CARD}" role="status" aria-live="polite"><span class="${ICON}"></span><span class="text-[15px] font-[650]"></span><span class="max-h-[7.2em] overflow-auto opacity-90 empty:hidden"></span><span class="text-[12.5px] text-jv-muted empty:hidden"></span></div>
    <div class="jv-chips ${CHIPS}" aria-label="Suggestions"></div>
    <div class="${ROW}">
      <div class="jv-bar ${BAR}" role="button" tabindex="-1" aria-label="Voice: ${touch ? 'tap' : 'press Space or click'} to start or stop listening" title="Space or click: start or stop listening">
        <span class="${MIC_DOT}">${MIC}</span><span class="${LABEL}"></span><canvas class="${WAVE}" width="240" height="52"></canvas><span class="${CLOCK}"></span>
      </div>
      <button type="button" class="jv-gear ${ROUND}" aria-label="Voice settings" aria-expanded="false" aria-controls="voice-panel" title="Voice settings (V)">${GEAR}</button>
    </div>`;
  document.body.append(hud);
  const hint = hud.querySelector('.jv-hint'), gear = hud.querySelector('.jv-gear');
  const bar = hud.querySelector('.jv-bar'), micIcon = bar.firstElementChild, label = micIcon.nextElementSibling;
  const wave = hud.querySelector('canvas'), clock = wave.nextElementSibling, chipsBox = hud.querySelector('.jv-chips');
  const card = hud.querySelector('.jv-card'), [cardIcon, cardTitle, cardReply, cardHeard] = card.children;

  // Settings and fallbacks: a bottom sheet on phones, a corner card on desktop.
  const CTRL = `rounded-lg border border-solid border-jv-edge bg-jv-deep px-3 py-2.5 text-base text-[#edffff]
    [font-family:inherit] sm:px-2.5 sm:py-[7px] sm:text-sm`;
  const BTN = `${CTRL} cursor-pointer touch-manipulation disabled:cursor-default disabled:opacity-50`;
  const FIELD = 'mt-3 flex items-center gap-2 sm:mt-2.5';
  const panel = document.createElement('section');
  panel.id = 'voice-panel';
  panel.hidden = true;
  panel.className = `fixed inset-x-0 bottom-0 z-[10001] max-h-[85vh] overflow-y-auto rounded-t-2xl border border-solid
    border-jv-edge bg-jv-sheet p-4 pb-[max(16px,env(safe-area-inset-bottom))] text-[15px] leading-normal text-jv-ink
    shadow-[0_-12px_40px_rgba(0,0,0,.5)] backdrop-blur-[14px] ${FONT} [&_*]:box-border
    sm:inset-x-auto sm:bottom-auto sm:left-4 sm:top-4 sm:w-[min(340px,calc(100vw-32px))] sm:rounded-[14px] sm:p-3.5
    sm:text-sm sm:shadow-none`;
  panel.setAttribute('aria-label', 'Voice settings');
  panel.innerHTML = `<div class="flex items-start justify-between gap-3">
      <div><h2 class="m-0 text-base sm:text-sm">Voice</h2>
      <p class="mb-2 mt-1 text-[13px] text-jv-muted sm:text-[12.5px]">${settings.agent ? `Commands and Claude (${settings.agent_model})` : 'Board commands only'} · Whisper ${settings.stt_model}</p></div>
      <button type="button" id="voice-close" class="${BTN} !px-3 leading-none" aria-label="Close voice settings">✕</button></div>
    <label class="${FIELD} flex-wrap">Transcription <select id="voice-source" class="${CTRL} min-w-0 flex-1"><option value="server">Whisper on this server</option><option value="browser">Browser speech service</option></select></label>
    <label class="${FIELD}"><input id="voice-speak" type="checkbox" class="h-5 w-5 accent-jv-teal sm:h-4 sm:w-4"> Read replies aloud</label>
    <form class="mt-3 flex gap-2 sm:mt-2.5 sm:gap-1.5"><input class="${CTRL} min-w-0 flex-1" aria-label="Type a command" placeholder="Type: next slide" maxlength="4000" enterkeyhint="send" required><button type="submit" class="${BTN}">Send</button></form>
    <div class="mt-3 grid grid-cols-2 gap-2 sm:mt-2.5 sm:flex sm:gap-1.5"><button id="voice-record" type="button" class="${BTN}">Start listening</button><button id="voice-log" type="button" class="${BTN}" disabled>Trial log (0)</button></div>
    <p id="voice-status" class="mb-0 mt-2 text-[13px] text-jv-muted sm:text-[12.5px]" role="status" aria-live="polite">${touch
      ? 'Tap the mic to start or stop listening.'
      : 'Press Space (or click the voice bar) to start or stop listening. Press V to close.'}</p>`;
  document.body.append(panel);
  const record = panel.querySelector('#voice-record'), status = panel.querySelector('#voice-status');
  const form = panel.querySelector('form'), input = form.querySelector('input'), send = form.querySelector('button');
  const source = panel.querySelector('#voice-source'), speak = panel.querySelector('#voice-speak');
  const logButton = panel.querySelector('#voice-log');
  const showPanel = open => {
    panel.hidden = !open; gear.setAttribute('aria-expanded', String(open));
    if (open && !touch) source.focus({preventScroll: true});
  };
  gear.addEventListener('click', () => { gear.blur(); showPanel(panel.hidden); });
  panel.querySelector('#voice-close').addEventListener('click', () => showPanel(false));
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
    card.classList.add('jv-show');
    cardIcon.className = `${ICON} ${ICON_KIND[kind]}`;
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
      chip.type = 'button'; chip.textContent = text; chip.className = CHIP + (pick ? ' jv-pick' : '');
      chip.addEventListener('click', () => { chip.blur(); sendText(text, 'chip'); });
      return chip;
    }));
    chipsBox.classList.remove('jv-hide');
    clearTimeout(chipTimer); if (!touch) chipTimer = setTimeout(() => chipsBox.classList.add('jv-hide'), ms);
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
    if (event.code === 'KeyV') { showPanel(panel.hidden); return; }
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
    if (el && wide.matches) {   // phones keep the HUD docked at the bottom edge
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
