# Motion Voice Studio

A combined [Barehands](https://github.com/jaredrhod/barehands) +
[Backtalk](https://github.com/jaredrhod/backtalk) workspace: manipulate 3D models
with your hands while talking to a Claude Code agent that shares the same stage.

## Start motion and microphone together

Requires Python 3.11 or 3.12 and Chrome on a computer with a webcam and microphone.

```sh
python3 launch.py
```

That single command starts the motion stage and browser microphone controls.
On first run it automatically prepares the voice dependencies in `.venv/`; later
runs reuse them. Open the printed address in Chrome, allow camera access, and
press **Space** (or click the voice bar at the bottom) to start listening, and
press it again to stop. While listening, just speak: each phrase is detected and
sent when you pause, so your hands stay free for gestures. Board and slide
commands run as heard; questions for Claude start with "Jarvis" ("Jarvis, what's
on the stage?"), and other talk is ignored. The stage starts without the Jarvis
ring: clap (palms together, fingers up), say "reset", or press **R** to bring it
in. A clap with no ring up keeps your models; with the ring up it resets the
stage around it. While the Jarvis ring is on the stage, listening lives inside it: the ring reads
LISTENING, HEARING or THINKING and its band pulses with your voice, and the
results appear just under it. Without the ring, a voice bar at the bottom shows a live waveform. Either way you get a card with what was heard,
what happened on the stage ("Slide 2 of 6", "Exploded view") and how long it
took, plus tappable suggestions for what to say next. Press **V** (or the
sliders button next to the voice bar) for voice settings. Microphone access is
requested only when you first talk.

**On a phone** the page is laid out mobile first: the mic bar, result card and a
swipeable row of suggestions dock along the bottom edge, you tap the mic instead
of pressing Space, settings open as a bottom sheet (with a box to type commands),
and the ring and models shrink to fit the screen. The microphone needs HTTPS (or
localhost), so open a phone through the deployed site or another HTTPS proxy.
The stage moves items by hand tracking only, so on a phone you move them by
voice or typed commands ("make it bigger", "move it left"). Use `--motion-only` to skip voice
dependencies, or `--voice` for the optional native desktop Backtalk mode.
A six-piece demo assembly is queued automatically. For model/voice work without
a webcam, append `?camera=0` to the printed stage address; gesture tracking is
disabled in that mode. Pinch-drag to move it, hold
still while carrying it to rotate, use two hands to scale, flick to throw, or
pinch empty space and drag sideways to scrub its exploded view. Tap the ring to
browse Notes and Props. See the upstream gesture guide in
`vendor/barehands/sample-notes/Getting Started/The Gestures.md`.

### Try it: a 30-second voice example

With the stage open, click the page, press **Space** once (the ring or voice bar reads
LISTENING), then say each line with a short pause:

```text
show fireball
make it bigger
rotate left
explode it halfway
put it back together
Jarvis, what's on the stage?
```

Press **Space** again to stop. Word order and common synonyms are understood
("left rotate", "slide it left", "explode it fully"), and ordinary talk is
ignored, so you can present while it listens.

- [instruction.md](instruction.md): the hands-on test checklist, with every
  supported phrase and synonym, the phrases that must do nothing, and
  troubleshooting.
- [DEMO.md](DEMO.md): a five-minute spoken demo script for an audience.

Drop your own `.glb` files or self-contained `.gltf` files into
`vendor/barehands/media/models/`. glTF files with external buffers/textures must
keep their companion files at the paths referenced by the model.

## Present slides

Export your PowerPoint (or Keynote / Google Slides) deck as PDF and drop it into
`vendor/barehands/media/slides/`. The deck shows full screen *behind* the hands,
the ring and any 3D model, so you can demo a model live over a slide. Pages are
rendered in the browser by [pdf.js](https://mozilla.github.io/pdf.js/), loaded
from the CDN on first use, the same way three.js and MediaPipe are.

| Action | Keyboard | Voice (hold Space) |
| --- | --- | --- |
| Start | **S**, or tap the PDF in the Props orb | "start the presentation", "present progress update" |
| Next / previous | → ↓ PageDown / ← ↑ PageUp (clickers work) | "next slide", "go back", "previous slide" |
| Jump | type a number, then Enter; Home / End | "go to slide three", "first slide", "last slide" |
| End | **Esc** or **S** | "end the presentation" |

Slide phrases such as "go to slide two" or "can you go to the second slide"
open the deck by themselves if no presentation is showing (the last deck used,
otherwise the first PDF in `media/slides`). With no PDF there, the reply says
where to put one. Keep only **one** stage tab open: every open tab polls the
same command queue, so a second tab can take a slide command meant for the first.

**H** hides the webcam corner preview. To show a clean slide, say `clear`. That
removes the ring and models but leaves the slide up. `show Demo assembly` brings
the model back over the current slide. These phrases are matched deterministically,
so they work without `--cloud-agent`. In agent mode Claude can also change slides
with `<<board:slide N>>`, and the stage heartbeat reports the current deck and
page under `slides`. From a terminal: `python3 tools/board.py slides`,
`python3 tools/board.py "slide next"`, `python3 tools/board.py "slides off"`.

## Cloud microphone (browser → server)

The browser now captures **your computer's microphone** and sends the recording
(or a browser-generated transcript) to the server. The cloud host needs no
microphone, speaker device, PortAudio, keyboard hook, or Kokoro installation.
Replies are read by your browser's built-in speech synthesis.

```sh
python3 launch.py --host 0.0.0.0
```

For remote access, put the server behind your **private, authenticated HTTPS
proxy** and preserve the Host header. Browsers permit camera and microphone
access only over HTTPS or localhost. This server has no built-in login; binding
to all interfaces does not add authentication. Use the proxy's secure address.
Do not expose this development server directly to the public Internet.

Press **Space** to start or stop hands-free listening. Only detected phrases are
uploaded, as 16 kHz WAV; silence never leaves the browser. The voice bar shows what was heard,
the outcome and Claude's reply as text; when a name matches several files it
offers each one as a button. If the microphone picks up no sound, it says so
instead of sending silence. Press **V** for the settings panel: transcription
method, typed fallback, Start/Stop listening, the trial log and Read replies
aloud (off by default). A single phrase is capped at 15 seconds, and turning
listening off releases the microphone. Audio is decoded and
transcribed in memory, not saved to a file. The stage, transcript, and reply are
shared by everyone accessing this single-user server, so use one private session.

Choose either transcription method:

- **Whisper on server** (default): records with MediaRecorder, uploads the audio
  after Stop, and transcribes on the cloud CPU. `base.en` downloads on first use
  into ignored `.runtime/models/`; you can select another model name or an
  existing model directory with `--stt-model` (`tiny.en` is faster but mishears
  short commands; `small.en` is more accurate if the CPU keeps up). Requires access to
  `huggingface.co` and its model-storage hosts under `*.huggingface.co` and
  `*.hf.co`. The current cloud network blocked that download; the allowlist
  additions have been saved in environment settings for review and publication.
- **Browser speech service**: uses SpeechRecognition where supported (usually
  Chrome). The browser may send audio to its own speech provider; only the
  transcript is submitted to this server. This avoids downloading Whisper, but
  depends on browser/provider support. It is an explicit opt-in choice.

Once a transcription method is available, exact board commands work without agent authentication through
transcripts or typed input: `show Demo assembly`, `hologram Demo assembly`,
`disassemble`, `assemble`, `hover`, `reset`, `clear`, plus the slide phrases above. They are deterministic board
controls, not an LLM. Other phrases report that agent mode is off.

Spoken versions of the hand gestures work the same way, with or without the
agent, on the item you name or the one you last used:

| Gesture | Say |
| --- | --- |
| Two hands = scale | "make it bigger", "make the fireball smaller", "normal size" |
| Hold still = rotate | "rotate left", "turn it to the right", "turn it around", "tilt it up", "face me" |
| Release with momentum | "spin it", "stop spinning" |
| Pinch-drag = move | "move it left / right / up / down", "move it to the center" |
| Empty pinch sideways = explode scrub | "explode it halfway", "take it apart a little", "take it apart", "put it back together" |
| Tap an open item = close | "remove it", "get rid of the fireball" |

A name has to match something on the stage, so "delete all my files" removes
nothing. See [DEMO.md](DEMO.md) for a full spoken demo script.

`show NAME` finds any file in `media/models`, `media/fx`, `media/holo`, or
`media/misc` by filename, stem, or folder path (e.g. `show fireball`,
`show misc/glass-hands`). One word of the name is enough ("brain" finds
`human_brain.glb`), and other ways of asking work without the agent: "create a
brain", "invoke the heart", "bring up the Porsche", "make the heart a hologram".
They act only when the words name a real file; anything else falls through to
gestures, then the agent. The folder decides how it renders: `holo/` as the blue
hologram, `fx/` frameless. `hologram NAME` forces the hologram look and works
only on `.glb`/`.gltf` models.

### Other wordings without an API key

A small on-device model (all-MiniLM-L6-v2, about 23 MB, downloaded on first run
into `.runtime/models/`) understands wordings the fixed phrases do not list:
"wipe everything", "take the brain apart", "I want the heart a bit larger",
"get the Porsche out of here", "kick off the slideshow". It compares what you
said with example phrases for each action in [intent.py](intent.py); to teach it
a new wording, add an example there. Nothing is sent anywhere and nothing costs
money. It also answers a few questions from the live stage: "Jarvis, what's on
the stage?", "what models do you have?", "which slide is this?", "what can you
do?".

Everyday talk ("the heart has four chambers") does nothing: hands-free speech
not addressed to "Jarvis" needs a closer match, and questions must start with
"Jarvis". On 30 wordings it had not seen it matched 29, and none of 40
presenter remarks triggered it. `--log-voice` shows the route and score of each
match (`via intent 0.83`). Turn it off with `--no-intent`.

It cannot hold a conversation ("Jarvis, explain how the heart works"); that
still needs Claude (below).

Claude conversation turns itself on when the server can reach Claude: the
launcher checks `claude auth status` (no model call, nothing printed about the
account) and the `ANTHROPIC_API_KEY` environment variable. On a computer signed
in to Claude Code, "Jarvis, explain how the heart works" goes to Claude; where
it is not (the container, for example), the fixed phrases and the intent model
handle everything. The startup line `Claude: on` / `Claude: off` says which.
Force it with `--agent on` (same as `--cloud-agent`) or `--agent off`.

```sh
python3 launch.py --agent off      # never call Claude
```

Commands and recognised questions are answered on the device first, even with
Claude on, because that takes milliseconds; Claude gets only what they do not
understand.

The Claude Agent SDK uses its supported server-side authentication (e.g. Claude
Code login or an environment-provided Anthropic credential). Never put secrets
in source files, browser JavaScript, URLs, or chat. Access to `api.anthropic.com`
is needed. Replies use `claude-sonnet-5-5`, the fast tier, so spoken answers stay
quick; pick another with a full model id, e.g. `--claude-model claude-opus-5-5`.
Aliases such as `sonnet` are rejected because they can resolve to an older
model. The SDK authentication check did not succeed in this cloud instance;
conversation has not been validated here. Cloud agent requests include the
current model catalog and scene; each turn is independent and has **no shell or
filesystem tools**. Only validated board tags can enqueue visual actions. In
cloud mode commands queue when the response is ready; browser TTS plays the reply
separately. The ring shows server processing, not browser speech playback.

The native Backtalk mode below remains available for a persistent agent session
with its original tools and spoken permission checks.

## Deploy in a container (Docker, Render)

The `Dockerfile` builds an image with Whisper `tiny.en` and the intent model
already downloaded. `deploy/start.bash` runs the launcher on localhost behind a
[Caddy](https://caddyserver.com) proxy on `$PORT`; on Render, create a Docker
web service from this repository and use `/healthz` as the health check. The
image has no Claude login, so Claude stays off and no API key is needed. Setting
`ANTHROPIC_API_KEY` on the host would turn it on and bill that key; set a
password first.

Set `JARVIS_PASSWORD` (and optionally `JARVIS_USER`, default `jarvis`) as a
secret on the host to require a login; without it **anyone with the URL can
use the stage**. Every visitor shares one stage, so keep one tab open.

On a phone, open the HTTPS address, add `?camera=0`, and tap the mic bar at
the bottom to start and stop listening (it stays visible under the ring).

## Measure the voice pipeline

The voice layer measures itself against the project targets: at least **90%
command accuracy**, and a median under **2 seconds** from speech end to command
queued. Every voice turn returns the queued commands and a timing breakdown:
decode, model load, transcribe, route, validate, and `server_ms` from request
received to queued. It also says whether the turn was **cold**, meaning it
loaded Whisper. `--log-voice` prints the same figures in the terminal.

Speed and accuracy settings:

| Flag | Effect |
| --- | --- |
| `--stt-model tiny.en` · `base.en` · `small.en` | Whisper size (default `base.en`) |
| `--stt-beam N` | Beam size 1–10 (default 3; 1 is greedy and fastest) |
| `--stt-preload` | Load Whisper at startup so the first command is not cold |

**1. Record a corpus.** With the launcher running, open
`http://127.0.0.1:8794/voice/record`. Enter a speaker ID and a noise condition.
Hold Space while reading each prompt, then download the zip. The recorder uses
the same microphone settings as the stage, and the clips never leave the
browser until you download them. Unzip each download into its own folder, for
example `unzip jarvis-corpus-2026-12-02.zip -d bench/recordings/jarvis-corpus-2026-12-02`.
`bench/recordings/` is git-ignored because these are real voices; share them
on purpose. The prompts live in `bench/prompts.json`: exact
commands, slide phrases, paraphrases, phrases that must do nothing, and
ambiguous names that must ask for clarification.

**2. Replay it.** Each command below writes JSON-lines results to
`.runtime/bench/` and prints a summary:

```sh
# Routing alone: reference transcripts, no speech recognition involved
python3 tools/voice_bench.py replay bench/prompts.json --text
# Your clips through the running launcher
python3 tools/voice_bench.py replay bench/recordings/jarvis-corpus-2026-12-02
# Compare Whisper sizes: one fresh server per model, run 1 is cold, later runs warm
python3 tools/voice_bench.py sweep bench/recordings/jarvis-corpus-2026-12-02 \
  --models tiny.en,base.en,small.en --repeat 3
python3 tools/voice_bench.py sweep … --models base.en --preload --beam 1
```

The summary gives:

- command accuracy, overall and by prompt kind;
- word error rate (WER) on your commands;
- outcomes: missed commands, wrong action, wrong target, false triggers;
- warm and cold latency, median and p95;
- the median of each server stage;
- the trials that failed, with what was heard.

**3. General WER on LibriSpeech.** Download and extract
[test-clean](https://www.openslr.org/12) (346 MB), then run:

```sh
.venv/bin/python tools/voice_bench.py librispeech LibriSpeech/test-clean --models tiny.en,base.en --limit 300
```

WER is computed after lowercasing, removing punctuation and spelling out
numbers up to twenty. Larger numbers written as digits still count as errors.

**Live trials.** In the stage, press **V** after a session and click **Download
trial log**. Each trial records:

- what was heard and the commands it produced;
- the server timing;
- the time from releasing Space to the reply;
- the time from releasing Space to the stage receiving the command.

Replay counts speech end as the moment the upload starts, because the clip is
already complete. Live trials count it as the moment capture stops.

A name that matches several files is not guessed. The reply lists the matches,
for example "gear" matches 2 media files: gear-large, gear-small. Say the full
name. Spoken names also ignore hyphens and underscores, so "show glass hands"
finds `misc/glass-hands.png`.

## Native voice agent (local desktop)

Run this on your **local computer**: Backtalk opens the microphone, speakers,
and a global push-to-talk key on the machine running Python. For a cloud server, use the browser microphone mode above instead.

Prerequisites:

- Python 3.11–3.12 and [uv](https://docs.astral.sh/uv/).
- [Claude Code](https://code.claude.com/docs/en/setup), installed and signed in
  using your own account. Agent turns use that account's usage.
- espeak-ng and PortAudio. On Debian/Ubuntu:
  `sudo apt-get install espeak-ng libportaudio2 portaudio19-dev`.
  On macOS: `brew install espeak-ng portaudio`.
- Camera and Microphone access; macOS also requires Input Monitoring for the
  terminal app. Linux needs a desktop session for the global keyboard hook.

```sh
uv sync --project vendor/backtalk
# Optional: copy voice.json.example to voice.json and choose a voice/key/model.
python3 launch.py --voice
```

First voice use downloads Whisper and Kokoro speech models (roughly 1 GB,
plus Python dependencies). The default PyTorch install can be several GB on
Linux with CUDA packages. For CPU-only machines, consult PyTorch's official
CPU wheel installation instructions before syncing. No speech API key is
required for the built-in voice. Model downloads need Hugging Face access;
hand tracking and rendering need the CDNs referenced in `stage.html`.

Hold **Home**, speak, and release. Try:

- “Show the Demo assembly as a hologram.”
- “Disassemble the model. Explain how the pieces fit.”
- “Put it back together.”
- “Highlight that model.”
- “Reset the stage.”

The spoken reply carries silent `board:` directions. They execute at the start
of the corresponding audio chunk through a local command bridge, while your
hands continue controlling the model. The ring mirrors listening, thinking and
speaking, including the voice waveform. Commands are queued until an open stage
page sends its heartbeat; a queued command is not proof it rendered.

The launcher generates `.runtime/backtalk.json`, wiring the agent's working
folder, board URL, shared state, and board vocabulary. `voice.json` is an optional
user overlay, never overwritten. Unless `voice.json` sets `model` or
`deep_model`, the agent uses `claude-sonnet-5-5`, and "switch to the deep model"
uses `claude-opus-5-5`. Push-to-talk and Backtalk's existing permission
prompts remain the defaults. The stage bridge only accepts show, hologram,
disassemble, assemble, hover, reset, clear, slides and the gesture verbs; it
cannot execute shell commands.
The Claude agent retains Backtalk's normal tools and permission checks.

Ctrl-C stops the processes started by this launcher. `--port 9000` selects a
different local port for both components. Existing servers or voice sessions
are never killed to make room for a new instance.

## Inspect or control without voice

With the launcher running:

```sh
python3 tools/board.py models
python3 tools/board.py 'show Demo assembly'
python3 tools/board.py disassemble
python3 tools/board.py assemble
python3 tools/board.py state
python3 -m unittest discover -s tests -v
```

The tests start a real ephemeral Barehands HTTP server, load the demo model,
exercise commands through the stage heartbeat, verify ordering and consumption,
and reject unsupported actions and ambiguous models. They do not simulate a
human hand or authenticate Claude. An optional browser check requires
Playwright and an installed Chromium; with the launcher running, execute
`python3 tools/browser_smoke.py --browser /path/to/chromium`. It checks the live
camera-off stage and saves `.runtime/browser-smoke.png` for visual inspection.

## Architecture and source

```text
Webcam → MediaPipe → Barehands / three.js → 3D scene
                         ↑ /cmd       ↓ /state
Microphone → Whisper → Claude agent → silent board directions
                           ↓                 ↓
                      Kokoro voice    bounded local bridge
                           ↓
                    shared ring state / waveform
```

Both upstream projects are included under `vendor/` so this repository is
self-contained. Their original docs and licenses are retained. This integration
adds a launcher, a narrow adapter in `backtalk/board.py`, a call from
`backtalk/signals.py`, camera-off startup and branding in `stage.html`, and an
original procedural demo model. Cloud mode adds `cloud_voice.py` and the browser
voice panel under `web/`; it reuses the same bounded board adapter. Upstream snapshots:

- Barehands: `eb23bed2d772f9d5a24de26fb92f46c3c76d69cf`
- Backtalk: `84b3a6cd321060cabb74aad6ebe794621cf99bd3`

Copyright © 2026 Jared Rhodenizer for the upstream projects. Distributed under
**AGPL-3.0-or-later**; see [LICENSE](LICENSE). Keep the source and attribution
available when distributing or hosting modified versions.
