# CLAUDE.md

Guidance for working in this repository. The user-facing guide is
[README.md](README.md); this file covers how the code fits together and the
rules to keep when changing it.

## What this is

**Motion Voice Studio** ("Jarvis") combines two upstream projects by Jared
Rhodenizer, vendored under `vendor/`:

- **Barehands** (`vendor/barehands/`): a hand-tracked glass interface. The webcam
  feeds MediaPipe, and three.js renders cards, notes, images and 3D models that
  you move with your fingers. It is a stdlib-only Python HTTP server
  (`server.py`) plus one large page (`stage.html`).
- **Backtalk** (`vendor/backtalk/`): a push-to-talk voice front end for a Claude
  Code agent (Whisper for speech-to-text, Kokoro for text-to-speech).

This repository adds the glue between them: one launcher, a bounded "board"
command adapter, a browser-microphone cloud mode, and PDF slide presentation.

## Layout

| Path | Role |
| --- | --- |
| `launch.py` | Entry point. Starts the Barehands server in-process and picks a voice mode. |
| `cloud_voice.py` | Browser-mic mode: `/voice/*` endpoints, in-memory Whisper, deterministic phrase matching, optional tool-less Claude Agent SDK call. |
| `intent.py` | On-device intent matcher: example phrases per action, all-MiniLM-L6-v2 (quantized ONNX, pinned revision) via onnxruntime/tokenizers, lazily imported. |
| `web/voice-client.js` | Browser side of cloud voice: the voice bar (Space toggles hands-free listening; an AudioWorklet speech detector cuts each phrase and uploads it as 16 kHz WAV), outcome cards, context suggestions, the **V** settings panel, live-trial timing log. Replies are spoken only if enabled. Styled with Tailwind utilities, mobile first: docked at the bottom with a tap-to-talk mic and a settings bottom sheet on phones, `sm:` (640px+) for the desktop layout anchored under the ring. |
| `web/record.html` | Corpus recorder served at `/voice/record`. Clips stay in the browser and download as a zip with `manifest.jsonl`. |
| `bench/prompts.json` | Labelled prompts (text, expected direction, kind) for the recorder and `voice_bench.py`. `bench/recordings/` is gitignored. |
| `tools/voice_bench.py` | Voice benchmark: `replay`, `sweep` (one server per Whisper model), `librispeech` (WER), `summary`. Stdlib only except `librispeech`. |
| `vendor/backtalk/backtalk/board.py` | **The board adapter.** Turns `board:` directions into validated stage commands. Shared by every mode. |
| `vendor/barehands/server.py` | Stage server: static files, the `/media` airlock, `/props`, `/state` heartbeat and `/cmd` queue. |
| `vendor/barehands/stage.html` | The stage UI (about 3k lines). Loads `/slides.js` and `/voice-client.js` at the end. |
| `vendor/barehands/slides.js` | Full-screen PDF deck backdrop using pdf.js from the CDN. |
| `vendor/barehands/media/{models,fx,holo,misc,slides}/` | Stageable files. The folder decides how a file renders. |
| `Dockerfile`, `deploy/` | Container: launcher on localhost behind Caddy on `$PORT`; `start.bash` writes an optional `basic_auth` snippet from `JARVIS_PASSWORD`. |
| `tools/make_fireball.py` | Regenerates `media/models/Fireball.gltf` (parted, animated, self-contained). |
| `DEMO.md` | Spoken demo script: what to say and what should happen. |
| `instruction.md` | Hands-on test checklist: every supported phrase and synonym, and phrases that must do nothing. |
| `tools/board.py` | CLI that sends the same bounded commands or prints `state` and `models`. |
| `tools/browser_smoke.py` | Optional Playwright check against a running launcher. |
| `tests/` | stdlib `unittest` suites (integration, cloud voice, launcher, slides). |
| `voice.json.example` | Optional user overlay for native Backtalk. `voice.json` is gitignored. |

Generated and ignored: `.runtime/` (Backtalk config, signals, Whisper models,
uv cache, smoke screenshot) and `.venv/` (cloud dependencies).

## Run modes (`launch.py`)

All modes serve the stage at `http://127.0.0.1:8794/stage.html` (change it with
`--port`) and queue the demo model on start.

- **Default (browser mic / "cloud voice")**: on first run it creates `.venv/` from
  `requirements-cloud.txt` (pinned `faster-whisper`, `claude-agent-sdk`, `av`),
  then re-execs itself inside that venv. Wraps the stage handler with
  `cloud_voice.handler_for`.
  - `--agent auto|on|off` (default `auto`): Claude conversation. `auto` turns
    it on when `launch.claude_login()` finds `ANTHROPIC_API_KEY`,
    `CLAUDE_CODE_OAUTH_TOKEN`, or a signed-in `claude auth status` (no model
    call). `--cloud-agent` is the same as `--agent on`. With it off, the fixed
    phrases and the intent model handle everything.
  - `--host 0.0.0.0` is for running behind an authenticated HTTPS proxy only. The
    server has no login.
  - `--stt-model` selects the Whisper model (default `base.en`), `--stt-beam`
    the beam size (default 3), and `--stt-preload` loads it at startup.
  - `--no-intent` turns off the on-device intent model; `--intent-model DIR`
    points at pre-downloaded files (the container uses `/opt/intent`).
  - `--log-voice` prints each transcript and its queued commands to the
    terminal (never to a file). Use it to tell a misheard phrase from a stage bug.
  - `--claude-model` selects the agent model (default `claude-sonnet-5-5`). It
    must be a full model id; aliases are rejected. Both defaults live in
    `cloud_voice.py` (`DEFAULT_STT_MODEL`, `DEFAULT_AGENT_MODEL`).
- **`--motion-only`**: the stage only, with no voice dependencies.
- **`--voice`**: native desktop Backtalk. Writes `.runtime/backtalk.json` (merging
  `voice.json` with `BOARD_DISCIPLINE` and the board URL), then runs
  `uv run --project vendor/backtalk python -m backtalk.main`. Requires `uv`, the
  `claude` CLI and `vendor/backtalk/.venv`. `prepare_config` defaults `model`
  and `deep_model` to current ids (Backtalk's own defaults are older);
  `voice.json` still overrides them.

Append `?camera=0` to the stage URL to run without a webcam.

## How a command reaches the screen

```text
speech / typed text / CLI
        │
        ▼
"<<board:VERB TARGET>>" tag ──► backtalk.board.command()  (validate, resolve media)
                                        │
                                        ▼
                         stage._CMDS queue  (via POST /cmd, or appended directly)
                                        │
open stage tab ── POST /state heartbeat ┘  returns up to 8 queued commands
```

- **The heartbeat is the command channel.** The browser POSTs its scene to
  `/state` and receives queued commands in the response. A queued command does
  not prove it rendered. Without an open tab, nothing consumes the queue.
- In native mode, Backtalk's `signals.direction()` dispatches tags at the moment
  the sentence carrying them starts playing, so visuals land on the spoken word.
- In cloud mode, `CloudVoice.turn()` validates *every* tag before enqueuing *any*
  of them, then strips the tags from the reply text. It returns the queued
  `commands`, the `route` (`slide`, `direct` or `agent`) and a `timing` dict
  (decode, model load, transcribe, route, validate, `server_ms`, `cold`). Failed
  turns return the transcript and timing alongside the error, so the benchmark
  can still score speech recognition. `load_whisper`/`run_whisper` are the single
  Whisper configuration shared by live use and `voice_bench.py librispeech`.
- `stage.html` exposes `window.jarvisRing.set(state, level, label)`: while
  listening, `voice-client.js` drives the ring's state word and band from the
  microphone level, and anchors its hint, card and suggestions under the ring
  (falling back to the bottom voice bar when no ring is on the stage).
- `stage.html` fires a `jarvis:commands` event when a heartbeat delivers
  commands; `voice-client.js` uses it to time speech end → stage received.

### Board vocabulary

`show NAME`, `hologram NAME` (only `.glb`/`.gltf`), `disassemble` (the stage's
`explode`), `assemble`, `hover` (each optionally takes a title), `reset`,
`clear`, `slides [NAME]`, `slides off`, and
`slide next|previous|first|last|N`.

Spoken hand gestures, all sent as one stage action `pose` (`op` + `dir`):
`scale up|down|reset [NAME]`, `rotate left|right|up|down|around|reset [NAME]`,
`spin [NAME]` / `spin stop`, `move left|right|up|down|center [NAME]`,
`spread PERCENT [NAME]` (partial explode) and `remove [NAME]`. A NAME must match
an item in the current scene (`board.on_stage`), because the stage falls back to
the last touched item; without a NAME that fallback is the intent. The stage
glides to the new pose (`c.tw` in `stage.html`) and a hand grab cancels it.
`cloud_voice.spoken_pose` maps natural phrases ("make the fireball bigger",
"turn it around", "explode it halfway") and only fires when the phrase opens
with an action word, so hands-free chatter does not resize things.

`find_media` matches by path, path without extension, or stem, then falls back
to substring, treating spaces, hyphens and underscores alike. When an exact name
is both a 3D model and a flat prop (`models/Fireball.gltf`, `fx/fireball.png`),
the model wins. If nothing matches, `board.closest` takes a clearly nearest
name (difflib ratio ≥ 0.6 and 0.12 ahead of the next), so Whisper slips such as
"firebar" still resolve. After every rule, `CloudVoice.intent_reply` asks the intent model (`intent.py`):
names of stageable files are masked to "it", the closest example wins if it
clears `THRESHOLD` (`STRICT_THRESHOLD` for hands-free speech not addressed to
Jarvis) and beats the "none" chatter examples by `MARGIN`. `ask …` intents
become `route: "answer"` replies built from `/state` and `/props`
(`stage_answer`), only when addressed. If the model cannot load, the router
logs once and continues with rules only. The agent, if enabled, comes last.
`CloudVoice.answer` also treats "sure/so NAME" and a
bare NAME as `show` via the stricter `guess_media`, after every real command.
Before gestures, `cloud_voice.spoken_show` maps "create/invoke/summon/bring up
… NAME" (and "… a hologram") to `show`/`hologram`, but only when
`board.spoken_media` finds a file whose name holds every spoken word ("brain" →
`human_brain`), so gesture phrases still fall through.
Whisper is primed per turn with `HINT_WORDS` plus all media stems
(`CloudVoice.vocabulary`, passed as `hotwords`); benchmarks of general WER call
`run_whisper` without hints. It must match
**exactly one** file; several matches raise an error that lists them and asks for
the full name (the benchmark scores this as `clarify`).

The vocabulary is written in four places. Keep them in sync when you add or
rename a verb:

1. `VERBS` and `command()` in `vendor/backtalk/backtalk/board.py`
2. `_ALLOWED` and the `/cmd` validation in `vendor/barehands/server.py`
3. `BOARD_DISCIPLINE` in `launch.py` (native agent prompt)
4. `system_prompt` in `CloudVoice.ask_agent` and the direct-command regex in
   `CloudVoice.answer` in `cloud_voice.py`

Then update the tables in the README.

### Deterministic phrases (no agent needed)

`cloud_voice.spoken_slide()` maps natural presentation phrases ("next slide",
"go to slide three", "end the presentation", an optional "hey Jarvis" prefix) to
directions. It tolerates Whisper quirks ("slide to" → 2, "slide for" → 4).
`CloudVoice.answer()` also accepts bare verbs (`show X`, `disassemble`, and so
on). Everything else goes to the agent, or returns a 503 when agent mode is off.

## Security invariants (do not weaken)

- `board.request()` accepts only **loopback HTTP** origins with no credentials,
  path, query or fragment.
- **Media airlock** (`server.py`): `/cmd` sources must resolve inside the media
  root. Paths are resolved first, then checked for containment. A unique
  basename match may self-heal a wrong folder. Slides must be `.pdf`.
  `translate_path` applies the same rule to static `/media/` serving.
- The stage accepts only `_ALLOWED` actions. Slide `op` and `to` are bounded.
- **Cloud agent has no tools**: `tools=[]`, `allowed_tools=[]`,
  `setting_sources=[]`, `max_turns=1`, and `can_use_tool` always denies. Scene
  data and filenames are treated as data, not instructions.
- **Hands-free mode** (`X-Voice-Mode: hands-free`, or `"mode": "hands-free"` in
  `/voice/text`): speech that is neither a board command nor starts with
  "Jarvis" returns `route: "ignored"` and never reaches Claude; a segment with no
  words is ignored rather than an error. Keep this gate: an always-on mic must
  not turn audience talk into agent calls.
- The intent model runs locally and has no tools: it can only pick one of the
  board directions in `intent.EXAMPLES`, which the board adapter validates
  like any other. Keep the strict threshold and the "Jarvis" rule for
  questions in hands-free mode.
- The container is public unless `JARVIS_PASSWORD` is set; the login lives in
  Caddy, which also strips `Authorization` before the launcher.
- Cloud voice POSTs are **same-origin only** (`Origin` and `Sec-Fetch-Site`
  checks). Size limits: 8 MB of audio, 20 kB of text, 30 s of speech, 4000
  characters. One turn at a time (a lock returns 409 when busy). Audio stays in
  memory and is never written to disk.
- Never put credentials in source, browser JS or URLs. Agent authentication is
  configured on the server.
- The launcher never kills an existing server or voice session.
  `StageServer.allow_reuse_address` is disabled on Windows so a stale launcher
  can't silently share the port.

## Testing

```sh
python3 -m unittest discover -s tests -v
```

`tests/test_voice_bench.py` replays every deterministic prompt in
`bench/prompts.json` through the router, so a prompt or router change that
breaks one fails the suite. The suites start a real ephemeral Barehands server and need no network, camera
or microphone. One test skips unless the cloud dependencies are installed
(`tests/fixtures/browser-mic.webm` is a synthetic recording used to check
decoding). The suite does not simulate hands, authenticate Claude or render the
page. For a live check, start the launcher and run
`python3 tools/browser_smoke.py --browser /path/to/chromium`.

For an end-to-end speech check without a microphone, generate WAV clips with
macOS `say -o clip.wav --data-format=LEI16@16000 "next slide"`, write a
`manifest.jsonl` like the recorder's, and run `tools/voice_bench.py sweep`.
Synthetic speech checks the plumbing; accuracy claims need real speakers.

For manual checks without voice, run `python3 tools/board.py models`, then
`python3 tools/board.py 'show Demo assembly'`, then `python3 tools/board.py state`.

## Conventions

- Every source file starts with `# SPDX-License-Identifier: AGPL-3.0-or-later`
  (or the `/* */` form in JS). The project is AGPL-3.0-or-later. Keep upstream
  attribution and licenses in `vendor/`.
- Python code is stdlib-only, except the cloud dependencies (imported lazily
  inside functions, so a missing package becomes a clear `VoiceError` 503) and
  Backtalk's own `pyproject.toml`.
- Front-end libraries (three.js, MediaPipe, pdf.js, and Tailwind's Play CDN
  for `voice-client.js`) load from pinned CDN versions. There is no build step.
  Tailwind runs with preflight off so the vendor stage keeps its own styles;
  write voice UI classes mobile first (unprefixed = phone, `sm:` = desktop).
  On small screens `stage.html` scales items by `viewFit()` and centres the ring.
- Keep changes to `vendor/` narrow and mark them as integration changes (for
  example the `// Jarvis:` comments in `stage.html`). The README lists upstream
  snapshot commits. Larger edits make future upstream syncs harder.
- Board errors in native mode go to stderr and never interrupt speech playback.
- User-facing error strings are short and actionable. They are shown in the
  browser panel or toast.
