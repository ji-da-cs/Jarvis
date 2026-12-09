# Jarvis voice demo

A five-minute spoken walkthrough of the voice layer. Each line is something to
say, and what the stage should do. Read it top to bottom; every step builds on
the one before.

## Before you start

1. Start the launcher:

   ```sh
   python3.12 launch.py --cloud-agent --stt-preload
   ```

2. Open <http://127.0.0.1:8794/stage.html> in Chrome. Allow the camera, or add
   `?camera=0` to the address to demo voice without hand tracking.
3. Keep one stage tab open, and put a PDF in `vendor/barehands/media/slides/` for
   the slides part.
4. Click the page once, then press **Space**. The voice bar turns teal: Jarvis is
   listening. You do not hold anything. Speak, pause, and each phrase is sent
   on its own. Press **Space** again to stop listening.

The card above the bar shows what was heard, what happened and how long it
took. The buttons under it suggest what to say next; you can click them too.

## The script

### 0. Start the clock

| Say | What should happen |
| --- | --- |
| "start the timer" | A 5:00 countdown appears top left. It stays over the slides, turns red at 0:30, flashes at 0:00 and hides |

Say "stop the timer" to remove it early.

### 1. Bring something on stage

| Say | What should happen |
| --- | --- |
| "clear" | The stage empties. Card: **Stage cleared** |
| "show fireball" | The 3D fireball appears, flames swirling and embers orbiting |

### 2. Do every hand gesture by voice

| Say | Same as the gesture | What should happen |
| --- | --- | --- |
| "make it bigger" | Two hands apart | It grows about 1.4 times |
| "make it bigger" | | It grows again |
| "rotate left" | Hold still and turn | It turns a quarter left |
| "turn it around" | | It turns to show its back |
| "face me" | | It turns back to face you |
| "spin it" | Release with momentum | It keeps spinning |
| "stop spinning" | | It holds still |
| "move it left" | Pinch and drag | It glides left |
| "move it to the center" | | It glides back to the middle |
| "explode it halfway" | Empty pinch, drag sideways | The flames spread halfway out |
| "take it apart" | | Fully exploded |
| "put it back together" | | Reassembled |
| "normal size" | | Back to its original size |

### 3. Switch models

| Say | What should happen |
| --- | --- |
| "show Demo assembly" | The six-part demo model appears next to the fireball |
| "make the fireball smaller" | Only the fireball shrinks: a name picks the item |
| "disassemble" | The demo model's six parts fly apart |
| "assemble" | They come back together |
| "hologram Demo assembly" | A blue hologram copy appears |
| "remove it" | The last item you used fades away |
| "get rid of the fireball" | The fireball fades away |

### 4. Present slides

| Say | What should happen |
| --- | --- |
| "start the presentation" | The deck opens full screen. Card: **slide 1 of N** |
| "next slide" | Slide 2 |
| "go to slide three" | Slide 3 |
| "go back" | Slide 2 |
| "end the presentation" | The deck closes |

### 5. Talk to Claude (needs `--cloud-agent`)

Questions start with "Jarvis", so talking to your audience never reaches Claude.

| Say | What should happen |
| --- | --- |
| "Jarvis, what's on the stage?" | Claude describes the scene as text in the card, with no action |
| "Jarvis, what can you do?" | Claude lists what it can control |
| "Jarvis, show me something that looks like fire" | Claude chooses a prop and shows it |

### 6. Show that it ignores chatter

| Say | What should happen |
| --- | --- |
| "As you can see, the pieces fit together nicely." | Nothing changes. The bar briefly shows **Ignored "…"** |
| "This one is bigger than the last." | Nothing changes. It is a remark, not a command |
| "Delete all my files." | Nothing is removed. Card: **Nothing called "all my files" is on the stage** |

Press **Space** to stop listening. The microphone is released.

## If something goes wrong

| What you see | What to do |
| --- | --- |
| No teal bar after Space | Click the page once, then press Space again |
| "No sound is reaching the microphone" | Allow Chrome in System Settings → Privacy & Security → Microphone, then restart Chrome |
| The wrong words in the card | Speak a little slower and pause after each phrase |
| "…but the stage did not pick it up" | Bring the stage tab to the front and close any second stage tab |
| "Agent mode is off" | Restart with `--cloud-agent` for the Claude steps |

To save the session's timings, press **V** and click **Trial log**.
