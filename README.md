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
hold **Space** to talk; release it to send. Press **V** to show or hide the
Cloud voice panel (hidden by default). Microphone access is requested only when
you first talk. Use `--motion-only` to skip voice
dependencies, or `--voice` for the optional native desktop Backtalk mode.
A six-piece demo assembly is queued automatically. For model/voice work without
a webcam, append `?camera=0` to the printed stage address; gesture tracking is
disabled in that mode. Pinch-drag to move it, hold
still while carrying it to rotate, use two hands to scale, flick to throw, or
pinch empty space and drag sideways to scrub its exploded view. Tap the ring to
browse Notes and Props. See the upstream gesture guide in
`vendor/barehands/sample-notes/Getting Started/The Gestures.md`.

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

Hold **Space** to record and release to send; while the panel is hidden, a small
status pill shows what was heard and the reply. Press **V** to open the **Cloud
voice** panel, which has Start microphone / Stop and send, a transcript, typed
fallback, and a Read replies aloud option. Recording stops automatically
after about 30 seconds and releases the microphone. Audio is decoded and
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

`show NAME` finds any file in `media/models`, `media/fx`, `media/holo`, or
`media/misc` by filename, stem, or folder path (e.g. `show fireball`,
`show misc/glass-hands`). The folder decides how it renders: `holo/` as the blue
hologram, `fx/` frameless. `hologram NAME` forces the hologram look and works
only on `.glb`/`.gltf` models.

To enable conversational requests, configure Claude authentication **on the
server**, then start with `--cloud-agent`:

```sh
python3 launch.py --cloud-agent --host 0.0.0.0
```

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
disassemble, assemble, hover, reset and clear; it cannot execute shell commands.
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
