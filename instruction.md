# Testing Jarvis voice

How to test the voice layer by hand, and what to say. [DEMO.md](DEMO.md) is
the polished walkthrough for an audience. This page is the checklist for trying
everything and spotting what breaks.

## 1. Start it

```sh
cd "Jarvis"
python3.12 launch.py --cloud-agent --log-voice --stt-preload
```

- `--cloud-agent` lets Claude answer questions that start with "Jarvis". Without it, Claude still turns on by itself when this computer is signed in to Claude Code (`claude auth status`).
- `--log-voice` prints every phrase Jarvis heard, and what it did, in the
  terminal.
- `--stt-preload` loads the speech model at start, so the first command is
  not slow.

Open <http://127.0.0.1:8794/stage.html?camera=0> in Chrome. Remove `?camera=0`
to use hand gestures too. Keep only one stage tab open.

The stage starts without the Jarvis ring. To bring it in, clap (palms together,
fingers up, hands apart first), say "reset", or press **R**. Without the ring,
listening shows in the voice bar at the bottom instead.

## 2. Turn listening on and off

1. Click once on an empty part of the page.
2. Press **Space** once; do not hold it. Allow the microphone the first time.
3. The ring's centre (or the bottom voice bar) changes from **ACTIVE** to **LISTENING**. While you speak
   it reads **HEARING**, then **THINKING**.
4. Speak one command, then pause for about a second. Each pause sends the
   phrase.
5. Press **Space** again to stop. The ring returns to **ACTIVE**.

Each result appears under the ring: what happened, what was heard, and how long
it took. The buttons below the result are suggestions you can click.

**On a phone** (HTTPS address only; the microphone is blocked on plain HTTP):

1. The mic bar, result card and suggestions sit along the bottom edge. Swipe the
   suggestions sideways to see them all.
2. Tap the mic to start listening and tap it again to stop. The bar turns red while
   it hears you.
3. The sliders button next to the bar opens settings as a sheet from the bottom:
   type a command there if speaking is not practical, then close it with ✕.
4. After "reset" or a clap, the ring is centred and small enough to fit the screen.
   Turn the phone sideways and the page switches to the desktop layout.

## 3. What to say

Word order is free ("rotate left" and "left rotate" both work), and "it" means
the item you last used. You can name an item instead: "make the fireball
bigger".

### Show things

| Say | Result |
| --- | --- |
| "show fireball" | The 3D fireball, with a comet tail |
| "show Demo assembly" | The six-part demo model |
| "hologram Demo assembly" | A blue hologram copy |
| "show glass hands" | An image card |
| "fireball" (on its own) | Shows the fireball |
| "create a brain", "invoke the heart", "summon the skull", "bring up the Porsche", "can I see the earth", "load the brain model" | Shows that model. Also: spawn, conjure, display, open, fetch, "give me", "pull up", "I want to see", "where is" |
| "brain", "heart" (on its own) | A word of the file name is enough: `human_brain`, `human_heart` |
| "make the heart a hologram", "show me a hologram of the brain" | A blue hologram copy |
| "create a human" | Asks which one (brain, heart or skull) |
| "create a chart" | Nothing: no file is called that |
| "wipe everything", "take the brain apart", "get the Porsche out of here" | Understood by the on-device intent model (the terminal shows `via intent`) |
| "Jarvis, what's on the stage?", "Jarvis, what models do you have?" | A short answer in the card, built from the stage |
| "the heart has four chambers" (hands-free) | Nothing: talk is not a command |
| "clear" / "reset" | Empties the stage / brings the ring back |

### Size

| Say any of | Result |
| --- | --- |
| "make it bigger", "bigger", "larger", "enlarge it", "zoom in", "increase the size" | About 1.4 times bigger |
| "make it smaller", "smaller", "shrink it", "reduce it", "zoom out" | About 1.4 times smaller |
| "normal size", "original size", "reset the size" | Back to the original size |

### Rotate

| Say any of | Result |
| --- | --- |
| "rotate left", "left rotate", "turn left", "twist it left", "rotate counterclockwise" | Turns left and holds there |
| "rotate right", "turn right", "rotate clockwise" | Turns right |
| "tilt it up" / "tilt it down" | Tips forward or back |
| "turn it around", "flip it", "show me the back" | Half turn |
| "face me", "straighten it", "reset the rotation" | Faces forward again |
| "spin it" / "stop spinning", "hold still" | Keeps spinning / stops |

The fireball's tail shows which way it faces, so each turn is easy to see.

### Move

| Say any of | Result |
| --- | --- |
| "move it left", "move left", "go left", "slide it left", "push it left", "left" | Glides left |
| "move it right", "drag it right", "shift it right" | Glides right |
| "move it up" / "move it down" | Glides up / down |
| "center it", "move it to the center", "bring it to the middle" | Back to the middle |

### Explode

| Say any of | Result |
| --- | --- |
| "explode it a little", "take it apart slightly" | 25% apart |
| "explode it half", "explode it halfway", "explode it 50 percent" | 50% apart |
| "explode it 30 percent" (any number up to 100) | That much apart |
| "explode it mostly" | 75% apart |
| "explode it fully", "completely", "all the way", "explode it", "take it apart", "disassemble" | Fully apart |
| "put it back together", "assemble", "reassemble it" | Back together |

### Remove

| Say any of | Result |
| --- | --- |
| "remove it", "delete it", "get rid of it", "throw it away" | The item fades away |
| "get rid of the fireball" | That item only |

### Slides (needs a PDF in `vendor/barehands/media/slides/`)

| Say | Result |
| --- | --- |
| "start the presentation" | Opens the deck |
| "next slide", "go back", "go to slide three", "first slide", "last slide" | Changes slide |
| "end the presentation" | Closes the deck |

### Claude (start with "Jarvis")

| Say | Result |
| --- | --- |
| "Jarvis, what's on the stage?" | Claude answers as text |
| "Jarvis, what can you do?" | A list of what it controls |
| "Jarvis, make the fireball twice as big" | Claude uses the same commands |

## 4. Things that should do nothing

These check that talking to an audience is safe.

| Say | Expected |
| --- | --- |
| "As you can see, the pieces fit together nicely." | `Ignored "…"` under the ring |
| "This one is bigger than the last." | Ignored: a remark, not a command |
| "I think we should move on." | Ignored |
| "Delete all my files." | "Nothing called … is on the stage": nothing removed |

## 5. When Jarvis mishears

Whisper sometimes hears "show fireball" as "show firebar", "Fire Mall" or
"Sure, fireball". Jarvis handles these:

- **The name list.** Whisper is told the command words and every file name
  before it listens, which prevents most slips.
- **Close names.** "firebar", "Fire Mall" and "Fire bone" still find
  Fireball when nothing else is close.
- **One-word slips.** "brian" finds human_brain, because it is close to one
  word of the name and starts with the same letter ("chart" never finds heart).
- **"Sure"/"So" + name.** These are treated as "show" when the rest names a
  file.

If the card shows the wrong words, check the terminal: the `[voice] heard '…'`
line shows exactly what Whisper produced. Speak a little slower, and pause
after the last word. If one name keeps failing, tell us the exact line from the
terminal so the matching can be tuned.

## 6. Troubleshooting

| Problem | Fix |
| --- | --- |
| The ring stays on ACTIVE after Space | Click the page first, then press Space |
| "No sound is reaching the microphone" | System Settings → Privacy & Security → Microphone → enable Chrome, then restart Chrome |
| "…but the stage did not pick it up" | Bring the stage tab to the front and close any other stage tab |
| "Agent mode is off" | Sign in with `claude auth login`, then restart (or restart with `--cloud-agent`) |
| Nothing happens at all | Check the terminal for `[voice]` lines. None means the browser sent nothing |

## 7. Save results

Press **V** and click **Trial log** to download every phrase from the session:
what was heard, what ran, and the timings. For repeatable measurements, see
"Measure the voice pipeline" in the [README](README.md).
