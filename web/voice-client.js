/* SPDX-License-Identifier: AGPL-3.0-or-later */
(async () => {
  if (new URLSearchParams(location.search).get('role') === 'render') return;
  let settings;
  try {
    const response = await fetch('/voice/status');
    if (!response.ok) return;
    settings = await response.json();
  } catch { return; }
  const style = document.createElement('style');
  style.textContent = `#voice-panel{position:fixed;z-index:10000;top:16px;left:16px;width:min(350px,calc(100vw - 48px));padding:14px;background:#082426ed;border:1px solid #5eaaa7;border-radius:12px;color:#d9ffff;font:14px/1.5 system-ui;pointer-events:auto}#voice-panel button,#voice-panel input{font:inherit;border-radius:6px;padding:8px;border:1px solid #528987;background:#103a3c;color:#edffff}#voice-panel button{cursor:pointer}#voice-panel button:disabled{opacity:.5;cursor:wait}#voice-panel form{display:flex;gap:6px;margin-top:8px}#voice-panel input{min-width:0;flex:1}#voice-panel p{margin:8px 0 0}#voice-panel label{display:block;margin-top:8px}#voice-reply{max-height:130px;overflow:auto}#voice-panel[hidden],#voice-toast[hidden]{display:none}#voice-toast{position:fixed;z-index:10000;bottom:24px;left:50%;transform:translateX(-50%);max-width:min(560px,calc(100vw - 48px));padding:8px 14px;background:#082426ed;border:1px solid #5eaaa7;border-radius:999px;color:#d9ffff;font:14px/1.4 system-ui;pointer-events:none}#voice-live{position:fixed;z-index:10001;top:18px;left:50%;transform:translateX(-50%);display:flex;align-items:center;gap:10px;padding:9px 16px;background:#2a0a12f2;border:1px solid #fb7185;border-radius:999px;color:#ffe4e8;font:600 15px/1.2 system-ui;pointer-events:none;box-shadow:0 0 28px #fb718566}#voice-live[hidden]{display:none}#voice-live i{width:12px;height:12px;border-radius:50%;background:#fb7185;animation:voice-pulse 1s ease-in-out infinite}@keyframes voice-pulse{50%{opacity:.3;transform:scale(.7)}}#voice-live b{display:block;width:110px;height:8px;border-radius:4px;background:#ffffff26;overflow:hidden}#voice-live b span{display:block;height:100%;width:0;background:linear-gradient(90deg,#34d399,#fde047,#fb7185)}#voice-live em{font-style:normal;font-variant-numeric:tabular-nums;opacity:.85}`;
  document.head.append(style);
  const panel = document.createElement('section');
  panel.id = 'voice-panel';
  panel.hidden = true;
  panel.setAttribute('aria-label', 'Cloud voice controls');
  const toast = document.createElement('div');
  toast.id = 'voice-toast';
  toast.hidden = true;
  toast.setAttribute('role', 'status');
  toast.setAttribute('aria-live', 'polite');
  document.body.append(toast);
  // Recording badge: pulsing dot, live input level and elapsed time, so the
  // presenter can see the microphone is actually hearing them.
  const live = document.createElement('div');
  live.id = 'voice-live';
  live.hidden = true;
  live.setAttribute('aria-hidden', 'true');
  live.innerHTML = '<i></i><span></span><b><span></span></b><em>0.0 s</em>';
  document.body.append(live);
  const liveLabel = live.querySelector(':scope > span');
  const levelBox = live.querySelector('b');
  const level = live.querySelector('b span');
  const clock = live.querySelector('em');
  let meter = null, loudest = 0;
  const showLive = (source, label) => {
    hideLive();
    live.hidden = false; liveLabel.textContent = label; loudest = 0;
    const begin = performance.now();
    let ctx, analyser, data;
    if (source) {
      try {
        ctx = new AudioContext(); analyser = ctx.createAnalyser(); analyser.fftSize = 512;
        ctx.createMediaStreamSource(source).connect(analyser); data = new Uint8Array(analyser.fftSize);
      } catch { analyser = null; }
    }
    levelBox.style.display = analyser ? 'block' : 'none';
    meter = {ctx};
    const tick = () => {
      if (analyser) {
        analyser.getByteTimeDomainData(data);
        let sum = 0; for (const v of data) sum += (v - 128) ** 2;
        const rms = Math.sqrt(sum / data.length) / 128;
        loudest = Math.max(loudest, rms);
        level.style.width = Math.min(100, rms * 400) + '%';
      }
      clock.textContent = ((performance.now() - begin) / 1000).toFixed(1) + ' s';
      meter.raf = requestAnimationFrame(tick);
    };
    tick();
  };
  function hideLive() {
    if (!meter) return;
    cancelAnimationFrame(meter.raf); meter.ctx?.close().catch(() => {}); meter = null; live.hidden = true;
  }
  // Below this peak level the recording is silence: a muted or blocked mic.
  const SILENT = 0.015;
  panel.innerHTML = `<strong>Cloud voice</strong> <span>${settings.agent ? '· Agent' : '· Board commands'}</span>
    <label>Transcription <select id="voice-source" aria-label="Transcription method"><option value="server">Whisper on server</option><option value="browser">Browser speech service</option></select></label>
    <p><button id="voice-record" type="button">Start microphone</button></p>
    <p id="voice-status" role="status" aria-live="polite">Hold Space to talk (up to ${settings.max_seconds}s). Press V to hide this panel.</p>
    <form><input aria-label="Voice command or agent message" placeholder="Or type: next slide" maxlength="4000" required><button type="submit">Send</button></form>
    <label><input id="voice-speak" type="checkbox" checked> Read replies aloud</label>
    <p id="voice-reply" aria-live="polite"></p>
    <p><button id="voice-log" type="button" disabled>Download trial log (0)</button></p>`;
  document.body.append(panel);
  const record = panel.querySelector('#voice-record');
  const status = panel.querySelector('#voice-status');
  const reply = panel.querySelector('#voice-reply');
  const form = panel.querySelector('form');
  const input = form.querySelector('input');
  const send = form.querySelector('button');
  let recorder, recognition, stream, timer, toastTimer, busy = false, starting = false, pttHeld = false, chunks = [];
  // Live-trial timing. Speech end = the moment capture is asked to stop
  // (Space released, Stop clicked or the 30 s limit); the replay benchmark
  // uses upload start, when its clip is already complete. Trials stay in this
  // tab's memory until you download them.
  let speechEnd = null;
  const markEnd = () => { speechEnd ??= performance.now(); };
  const trials = [];
  const logButton = panel.querySelector('#voice-log');
  window.jarvisVoice = {trials};
  const download = () => {
    const blob = new Blob(trials.map(t => JSON.stringify(t) + '\n'), {type: 'application/x-ndjson'});
    const link = Object.assign(document.createElement('a'), {href: URL.createObjectURL(blob),
      download: `jarvis-trials-${new Date().toISOString().replace(/[:.]/g, '-')}.jsonl`});
    link.click(); setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  };
  logButton.addEventListener('click', download);
  // The stage fires jarvis:commands when a heartbeat delivers queued commands.
  const nextStageCommand = (since, wait) => new Promise(resolve => {
    if (since.at != null) return resolve(since.at);
    const done = setTimeout(() => resolve(null), wait);
    addEventListener('jarvis:commands', () => { clearTimeout(done); resolve(performance.now()); }, {once: true});
  });
  const source = panel.querySelector('#voice-source');
  const resetRecord = () => { record.textContent = 'Start microphone'; record.disabled = busy; send.disabled = busy; source.disabled = false; };
  source.addEventListener('change', () => message(source.value === 'browser' ? 'Browser speech may send audio to its provider; only the transcript reaches this server.' : 'Audio is uploaded to this server when you stop recording.'));
  const capturing = () => starting || busy || !!recognition || recorder?.state === 'recording';
  // While the panel is hidden, status messages surface in a small pill that fades after capture ends.
  const hideToastLater = () => {
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { if (capturing()) hideToastLater(); else toast.hidden = true; }, 4000);
  };
  const message = text => {
    status.textContent = text;
    if (!panel.hidden) return;
    toast.textContent = text; toast.hidden = false; hideToastLater();
  };
  const release = () => { clearTimeout(timer); hideLive(); stream?.getTracks().forEach(t => t.stop()); stream = null; };
  async function submit(path, body, type, input) {
    if (busy) return;
    busy = true; record.disabled = true; send.disabled = true;
    message('Processing on the server…');
    const sent = performance.now();
    const end = input === 'typed' ? sent : (speechEnd ?? sent);
    speechEnd = null;
    // A heartbeat can deliver the command before the response arrives.
    const stage = {at: null};
    const onStage = () => { stage.at ??= performance.now(); };
    addEventListener('jarvis:commands', onStage);
    const trial = {at: new Date().toISOString(), input, upload_bytes: body.size ?? body.length};
    try {
      const response = await fetch(path, {method: 'POST', headers: {'Content-Type': type}, body});
      const data = await response.json();
      const answered = performance.now();
      Object.assign(trial, {status: response.status, transcript: data.transcript ?? null, reply: data.reply ?? null,
        error: data.error ?? null, route: data.route ?? null, commands: data.commands ?? [], timing: data.timing ?? {},
        speech_end_to_response_ms: Math.round(answered - end)});
      if (data.commands_queued) {
        nextStageCommand(stage, 3000).then(at => {
          trial.speech_end_to_stage_ms = at == null ? null : Math.round(at - end);
          removeEventListener('jarvis:commands', onStage);
        });
      } else removeEventListener('jarvis:commands', onStage);
      trials.push(trial); if (trials.length > 1000) trials.shift();
      logButton.disabled = false; logButton.textContent = `Download trial log (${trials.length})`;
      if (!response.ok) throw new Error(data.error || 'Voice request failed.');
      reply.textContent = data.reply;
      const seconds = ` · ${((answered - end) / 1000).toFixed(1)} s`;
      message(`Heard: ${data.transcript}${seconds}` + (panel.hidden && data.reply ? ` — ${data.reply}` : ''));
      if (data.reply && panel.querySelector('#voice-speak').checked && 'speechSynthesis' in window) {
        speechSynthesis.cancel();
        speechSynthesis.speak(new SpeechSynthesisUtterance(data.reply));
      }
    } catch (error) { removeEventListener('jarvis:commands', onStage); message(error.message); }
    finally { busy = false; record.disabled = false; send.disabled = false; }
  }
  const stopCapture = () => {
    if (recognition || recorder?.state === 'recording') markEnd();
    if (recognition) recognition.stop();
    else if (recorder?.state === 'recording') { recorder.stop(); record.disabled = true; }
  };
  async function startCapture(ptt) {
    if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
      message('Microphone access requires HTTPS (or localhost). Use the secure server address.'); return;
    }
    if (source.value === 'browser') {
      const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
      if (!Recognition) { message('Browser transcription is unavailable. Choose Whisper or type below.'); return; }
      if ('speechSynthesis' in window) speechSynthesis.cancel();
      speechEnd = null;
      recognition = new Recognition(); recognition.lang = 'en-US'; recognition.interimResults = false;
      recognition.onresult = event => {
        const text = event.results[0][0].transcript;
        markEnd();  // the browser may end the utterance itself on silence
        submit('/voice/text', JSON.stringify({text}), 'application/json', 'browser');
      };
      recognition.onerror = event => message('Browser speech: ' + event.error + '. Try server transcription or type below.');
      recognition.onend = () => { recognition = null; clearTimeout(timer); hideLive(); resetRecord(); };
      try {
        recognition.start(); showLive(null, ptt ? 'Listening · release Space to send' : 'Listening');
        record.textContent = 'Stop listening'; send.disabled = true; source.disabled = true;
        message(ptt ? 'Listening… release Space to send.' : 'Listening via browser speech service…');
        timer = setTimeout(() => { if (recognition) { markEnd(); recognition.stop(); } }, settings.max_seconds * 1000 - 500);
      } catch (error) { recognition = null; resetRecord(); message(error.message); }
      return;
    }
    if (!window.MediaRecorder) { message('Audio recording is unavailable in this browser. You can type below.'); return; }
    starting = true; record.disabled = true;
    try {
      if ('speechSynthesis' in window) speechSynthesis.cancel();
      stream = await navigator.mediaDevices.getUserMedia({audio: {echoCancellation: true, noiseSuppression: true}, video: false});
      const mimeType = ['audio/webm;codecs=opus', 'audio/mp4', 'audio/ogg;codecs=opus'].find(t => MediaRecorder.isTypeSupported(t));
      if (!mimeType) throw new Error('No supported recording format. You can type below.');
      recorder = new MediaRecorder(stream, {mimeType});
      chunks = [];
      recorder.ondataavailable = event => { if (event.data.size) chunks.push(event.data); };
      recorder.onerror = () => { release(); message('Microphone recording failed. Try again.'); record.textContent = 'Start microphone'; record.disabled = false; send.disabled = false; };
      recorder.onstop = () => {
        const blob = new Blob(chunks, {type: mimeType});
        const silent = meter && levelBox.style.display !== 'none' && loudest < SILENT;
        release(); source.disabled = false; record.textContent = 'Start microphone';
        if (silent) { speechEnd = null; record.disabled = false; send.disabled = false;
          message('No sound reached the microphone. Allow Chrome in macOS System Settings → Privacy & Security → Microphone, and check the input device.'); }
        else if (blob.size) submit('/voice/audio', blob, mimeType, 'whisper');
        else { message('Nothing recorded. Try again.'); record.disabled = false; send.disabled = false; }
      };
      source.disabled = true;
      speechEnd = null;
      recorder.start();
      showLive(stream, ptt ? 'Recording · release Space to send' : 'Recording · click Stop and send');
      record.textContent = 'Stop and send'; record.disabled = false; send.disabled = true;
      message(ptt ? 'Recording… release Space to send.' : 'Recording… Your audio is sent only after you stop.');
      timer = setTimeout(() => { if (recorder?.state === 'recording') { markEnd(); recorder.stop(); } }, settings.max_seconds * 1000 - 500);
      // Space was released while the microphone was still opening.
      if (ptt && !pttHeld) stopCapture();
    } catch (error) { release(); source.disabled = false; message(error.message); record.disabled = false; send.disabled = false; }
    finally { starting = false; }
  }
  record.addEventListener('click', () => {
    if (busy || starting) return;
    if (recognition || recorder?.state === 'recording') stopCapture();
    else startCapture(false);
  });
  const typing = event => event.target.closest?.('input, textarea, select, button, [contenteditable]');
  addEventListener('keydown', event => {
    if (typing(event) || event.ctrlKey || event.metaKey || event.altKey) return;
    if (event.code === 'KeyV' && !event.repeat) {
      panel.hidden = !panel.hidden;
      if (!panel.hidden) { toast.hidden = true; clearTimeout(toastTimer); }
      return;
    }
    if (event.code !== 'Space') return;
    event.preventDefault();
    if (event.repeat || pttHeld || capturing()) return;
    pttHeld = true;
    startCapture(true);
  });
  addEventListener('keyup', event => {
    if (event.code !== 'Space' || !pttHeld) return;
    event.preventDefault();
    pttHeld = false;
    stopCapture();
  });
  addEventListener('blur', () => { if (pttHeld) { pttHeld = false; stopCapture(); } });
  form.addEventListener('submit', event => {
    event.preventDefault();
    if (busy || starting || recognition || recorder?.state === 'recording' || !input.value.trim()) return;
    submit('/voice/text', JSON.stringify({text: input.value.trim()}), 'application/json', 'typed');
  });
  window.addEventListener('pagehide', () => { if (recorder) recorder.onstop = null; if (recognition) { recognition.onresult = null; recognition.abort(); } release(); });
})();
