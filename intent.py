# SPDX-License-Identifier: AGPL-3.0-or-later
"""On-device intent matcher: a small sentence-embedding model, no API key.

Each board action has example phrases. A spoken phrase is embedded and matched
to the closest example, so wordings that the fixed rules in cloud_voice.py do
not list ("clean everything off the stage") still reach the right action. A
"none" group of everyday talk, a score threshold and a margin keep chatter from
moving anything. Names of stageable files are replaced with "it" before
matching and returned separately, so "take the brain apart" matches "take it
apart" and targets the brain.

Nothing is trained: to teach a new wording, add an example below. The model is
all-MiniLM-L6-v2 (quantized ONNX, about 23 MB), pinned to a revision and run
with onnxruntime and tokenizers, which faster-whisper already installs. They
are imported lazily so the rest of the project stays stdlib-only.
"""
import math
from pathlib import Path
import re
import threading

ROOT = Path(__file__).resolve().parent
MODEL_REPO = 'Xenova/all-MiniLM-L6-v2'
MODEL_REVISION = '751bff37182d3f1213fa05d7196b954e230abad9'
MODEL_FILES = ('onnx/model_quantized.onnx', 'tokenizer.json')

# Accept the best intent only when it is this similar (cosine) to one of its
# examples and this far ahead of the closest everyday-talk example. Hands-free
# speech not addressed to "Jarvis" uses the strict threshold, because an
# always-on mic hears talk. Measured on 30 unseen commands and 40 presenter
# remarks: 29/30 matched, 0/40 triggered under the strict threshold.
THRESHOLD = 0.55
STRICT_THRESHOLD = 0.68
MARGIN = 0.03

# Intent -> example phrases. "it" stands for any named model. Keys are board
# directions (without "board:"), "ask ..." for spoken answers, or "none".
EXAMPLES = {
    'show': ['show it', 'show me it', 'bring it up', 'put it on the stage', 'let me see it',
             'can I see it', 'create it', 'make it appear', 'open it', 'load it', 'display it',
             'I want to see it', 'pull it up', 'give me it', 'bring out it', 'summon it',
             'add it to the stage', 'put it up please', 'get it on screen'],
    'hologram': ['make it a hologram', 'show it as a hologram', 'turn it into a hologram',
                 'hologram it', 'project it as a hologram', 'give me a hologram of it',
                 'make a holographic version of it'],
    'disassemble': ['take it apart', 'explode it', 'break it apart', 'show me the pieces',
                    'pull it apart', 'blow it apart',
                    'separate the parts', 'split it into pieces', 'show the exploded view',
                    'show me what is inside', 'open it up'],
    'assemble': ['put it back together', 'assemble it', 'rebuild it', 'close it up',
                 'put the pieces back', 'join the parts together', 'collapse it back',
                 'make it whole again'],
    'spread 50': ['explode it halfway', 'take it apart a little', 'spread it out a bit',
                  'partially explode it', 'open it half way'],
    'scale up': ['make it bigger', 'enlarge it', 'zoom in', 'make it larger', 'grow it',
                 'increase the size', 'I need it bigger', 'scale it up', 'blow it up a bit',
                 'it is too small'],
    'scale down': ['make it smaller', 'shrink it', 'zoom out', 'reduce the size', 'scale it down',
                   'it is too big', 'make it tiny', 'decrease the size'],
    'scale reset': ['normal size', 'original size', 'reset the size', 'back to its normal size'],
    'rotate left': ['rotate it left', 'turn it to the left', 'spin it left a bit', 'rotate counterclockwise'],
    'rotate right': ['rotate it right', 'turn it to the right', 'rotate clockwise', 'turn it right a bit'],
    'rotate up': ['tilt it up', 'rotate it upwards', 'tip it up'],
    'rotate down': ['tilt it down', 'rotate it downwards', 'tip it forward'],
    'rotate around': ['turn it around', 'show me the back', 'flip it around', 'let me see the other side',
                      'rotate it 180 degrees'],
    'rotate reset': ['face me', 'straighten it', 'reset the rotation', 'face the front'],
    'spin start': ['spin it', 'make it spin', 'keep it rotating', 'start spinning', 'set it spinning'],
    'spin stop': ['stop spinning', 'stop the rotation', 'hold it still', 'freeze it', 'stop turning'],
    'move left': ['move it left', 'slide it to the left', 'push it left', 'shift it to the left side'],
    'move right': ['move it right', 'slide it to the right', 'push it right', 'shift it to the right side'],
    'move up': ['move it up', 'raise it', 'lift it higher', 'push it up'],
    'move down': ['move it down', 'lower it', 'drop it lower', 'push it down'],
    'move center': ['move it to the center', 'center it', 'put it in the middle', 'bring it to the middle'],
    'remove': ['remove it', 'get rid of it', 'delete it', 'close it', 'take it away', 'dismiss it',
               'throw it away', 'I am done with it', 'get it out of here', 'take it off the stage',
               'make it go away'],
    'clear': ['clear the stage', 'wipe the board', 'remove everything',
              'get rid of everything', 'empty the stage', 'clear everything away', 'start with a clean stage'],
    'reset': ['reset the stage', 'bring the ring back', 'start over', 'reset everything',
              'go back to the start screen'],
    'slides': ['start the presentation', 'open the slides', 'begin the slideshow', 'show the deck',
               'let us start presenting', 'put the slides up'],
    'slide next': ['next slide', 'go to the next slide', 'move on to the next slide', 'advance the slide',
                   'next page please', 'forward one slide'],
    'slide previous': ['previous slide', 'go back a slide', 'back one slide', 'the slide before', 'last slide please go back'],
    'slide first': ['first slide', 'go to the first slide', 'back to the beginning of the deck'],
    'slide last': ['last slide', 'go to the final slide', 'jump to the end of the deck'],
    'slides off': ['end the presentation', 'close the slides', 'stop presenting', 'hide the slides',
                   'exit the slideshow', 'we are done with the slides'],
    'ask scene': ['what is on the stage', 'what is showing', 'what am I looking at', 'what is on screen right now',
                  'which models are on the stage', 'what do we have up'],
    'ask models': ['what models do you have', 'what can you show', 'list the models', 'which models are available',
                   'what can I look at', 'what objects do you know'],
    'ask slide': ['which slide is this', 'what slide are we on', 'what page is this', 'how many slides are there'],
    'ask help': ['what can you do', 'help', 'how do I use you', 'what commands do you know', 'what should I say'],
    'none': ['I think we should move on', 'thanks that is all', 'what is the weather like today',
             'this one is bigger than the last', 'let me tell you about our project', 'good morning everyone',
             'as you can see here', 'that is interesting', 'any questions', 'okay so', 'hello',
             'we built this over the semester', 'the heart pumps blood through the body',
             'I am not sure about that', 'can everyone hear me', 'let me think', 'so the next thing is',
             'delete all my files', 'send an email', 'what time is it', 'tell me a joke',
             'the results were better than expected', 'how are you'],
}

NAME_STOP = frozenset('the and for with you your our this that its not are was what can how why jarvis'.split())
# Said around a name ("the demo model", "the fireball effect"): folded into the "it".
ARTICLES = frozenset('the a an this that my our'.split())
GENERIC = frozenset('model models 3d object thing one effect image picture prop'.split())


class IntentUnavailable(Exception):
    """The intent model could not be loaded (not downloaded, no network, or missing packages)."""


def fetch(target=None):
    """Download the pinned model files; returns the folder that holds them."""
    try:
        from huggingface_hub import hf_hub_download
    except ImportError as error:
        raise IntentUnavailable('Install requirements-cloud.txt for the intent model.') from error
    folder = None
    for name in MODEL_FILES:
        kwargs = {'local_dir': str(target)} if target else {'cache_dir': str(ROOT / '.runtime' / 'models')}
        path = Path(hf_hub_download(MODEL_REPO, name, revision=MODEL_REVISION, **kwargs))
        folder = path.parent.parent if name.startswith('onnx/') else path.parent
    return folder


def onnx_embedder(source=None):
    """A function list[str] -> list of unit vectors, backed by the ONNX model.
    source is a folder holding MODEL_FILES; None downloads into .runtime/models."""
    try:
        import numpy as np
        import onnxruntime
        from tokenizers import Tokenizer
    except ImportError as error:
        raise IntentUnavailable('Install requirements-cloud.txt for the intent model.') from error
    try:
        folder = Path(source) if source else fetch()
        tokenizer = Tokenizer.from_file(str(folder / 'tokenizer.json'))
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = 2
        session = onnxruntime.InferenceSession(str(folder / MODEL_FILES[0]), options,
                                               providers=['CPUExecutionProvider'])
    except IntentUnavailable:
        raise
    except Exception as error:
        raise IntentUnavailable(f'Intent model unavailable: {error}') from error
    tokenizer.enable_padding()
    tokenizer.enable_truncation(64)
    inputs = {i.name for i in session.get_inputs()}

    def embed(texts):
        batch = tokenizer.encode_batch(list(texts))
        ids = np.array([e.ids for e in batch], dtype=np.int64)
        mask = np.array([e.attention_mask for e in batch], dtype=np.int64)
        feed = {'input_ids': ids, 'attention_mask': mask}
        if 'token_type_ids' in inputs:
            feed['token_type_ids'] = np.zeros_like(ids)
        hidden = session.run(None, feed)[0]
        # Mean pooling over real tokens, then unit length (sentence-transformers recipe).
        summed = (hidden * mask[..., None]).sum(axis=1) / np.maximum(mask.sum(axis=1, keepdims=True), 1)
        summed /= np.maximum(np.linalg.norm(summed, axis=1, keepdims=True), 1e-9)
        return summed.tolist()
    return embed


def _unit(vector):
    norm = math.sqrt(sum(x * x for x in vector)) or 1.0
    return [x / norm for x in vector]


def _words(text):
    return re.findall(r"[a-z0-9']+", text.casefold())


class Intent:
    """Match a phrase to the closest board action. embed defaults to the ONNX model."""

    def __init__(self, embed=None, source=None):
        self.embed = embed
        self.source = source
        self.lock = threading.Lock()
        self.table = None           # [(intent, unit vector)]

    def load(self):
        with self.lock:
            if self.table is None:
                if self.embed is None:
                    self.embed = onnx_embedder(self.source)
                pairs = [(intent, text) for intent, texts in EXAMPLES.items() for text in texts]
                vectors = self.embed([text for _, text in pairs])
                self.table = [(intent, _unit(v)) for (intent, _), v in zip(pairs, vectors)]
        return self

    def match(self, phrase, names=(), strict=False):
        """(intent, score, name_words) or None. names: words of stageable file
        names; those spoken are taken out and the rest is matched."""
        self.load()
        words = _words(phrase)
        name_set = {n for n in names if len(n) >= 3 and n not in NAME_STOP}
        found = [w for w in words if w in name_set]
        if not words or len(words) > 16:
            return None
        masked = []
        for w in words:
            if w in name_set:
                while masked and masked[-1] in ARTICLES:
                    masked.pop()
                if not masked or masked[-1] != 'it':
                    masked.append('it')
            elif masked and masked[-1] == 'it' and w in GENERIC and found:
                continue
            else:
                masked.append(w)
        vector = _unit(self.embed([' '.join(masked)])[0])
        best = {}
        for intent, example in self.table:
            score = sum(a * b for a, b in zip(vector, example))
            if score > best.get(intent, -1):
                best[intent] = score
        top, score = max(best.items(), key=lambda kv: kv[1])
        # The margin is kept from everyday talk only: when two actions are close
        # ("take it apart" vs "apart a little") the better one is still useful.
        if top == 'none' or score < (STRICT_THRESHOLD if strict else THRESHOLD) \
                or score - best.get('none', -1) < MARGIN:
            return None
        return top, round(score, 3), found
