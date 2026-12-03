# SPDX-License-Identifier: AGPL-3.0-or-later
"""Narrow, local-only adapter from spoken stage directions to the 3D board.

Only board: tags opt in. No shell, file writes, or arbitrary URLs are exposed.
Failures are reported to stderr without interrupting speech playback.
"""
import difflib
import json
import re
import sys
from pathlib import PurePosixPath
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


def request(base, path, payload=None):
    url = urlsplit(base)
    if url.scheme != 'http' or url.hostname not in ('127.0.0.1', 'localhost') \
            or url.username or url.password or url.path not in ('', '/') \
            or url.query or url.fragment:
        raise ValueError('Board URL must be a loopback HTTP origin')
    data = None if payload is None else json.dumps(payload).encode()
    req = Request(base.rstrip('/') + path, data=data,
                  headers={'Content-Type': 'application/json'})
    with urlopen(req, timeout=1) as response:
        body = response.read()
        return json.loads(body) if body else None


MODEL_SUFFIXES = ('.glb', '.gltf')
DECK_SUFFIX = '.pdf'
# "slide <where>": a page number or one of these relative moves.
SLIDE_MOVES = {'next': 'next', 'forward': 'next', 'previous': 'prev',
               'prev': 'prev', 'back': 'prev', 'first': 'first', 'start': 'first',
               'last': 'last', 'end': 'last'}
# Spoken verb -> stage action. "disassemble" drives the stage's explode view.
VERBS = {'disassemble': 'explode', 'assemble': 'assemble', 'hover': 'hover'}
# Jarvis: spoken versions of the hand gestures. "VERB DIR [NAME]" -> stage pose.
POSES = {'scale': ('up', 'down', 'reset'),
         'rotate': ('left', 'right', 'up', 'down', 'around', 'reset'),
         'spin': ('start', 'stop'), 'move': ('left', 'right', 'up', 'down', 'center')}


def on_stage(name, base):
    """The title of the stage item called name. A named gesture target must be
    on the stage now; the stage would otherwise fall back to the last item
    touched ("delete all my files")."""
    scene = request(base, '/state') or {}
    items = [i for i in scene.get('items', []) if isinstance(i, dict) and i.get('w') != 'ring' and i.get('title')]
    key = _squash(name)
    for item in items:
        if key and (key in _squash(item.get('title')) or key in _squash(item.get('file'))):
            return item['title']
    scores = sorted(((difflib.SequenceMatcher(None, key, _squash(i['title'])).ratio(), i['title']) for i in items),
                    reverse=True)
    if scores and scores[0][0] >= 0.6 and (len(scores) == 1 or scores[1][0] < scores[0][0] - 0.12):
        return scores[0][1]
    raise ValueError(f'Nothing called "{name}" is on the stage.')


def pose(verb, target, base):
    word, _, name = target.partition(' ')
    word = word.casefold()
    if verb == 'remove':
        op, extra, name = 'remove', {}, target
    elif verb == 'spread':
        if not word.rstrip('%').isdigit() or not 0 <= int(word.rstrip('%')) <= 100:
            raise ValueError('Spread needs a percent from 0 to 100')
        op, extra = 'spread', {'amount': int(word.rstrip('%')) / 100}
    else:
        if verb == 'spin' and word not in POSES['spin']:
            word, name = 'start', target           # "spin" or "spin NAME"
        if word not in POSES[verb]:
            raise ValueError(f'{verb.capitalize()} needs one of: {", ".join(POSES[verb])}')
        op, extra = verb, {'dir': word}
    name = name.strip()
    if len(name) > 80:
        raise ValueError('Name is too long')
    if name:
        name = on_stage(name, base)
    return {'a': 'pose', 'op': op, 'dir': extra.pop('dir', None), **extra, **({'title': name} if name else {})}


def media_paths(tree):
    """Every stageable file in the media airlock: models/, fx/, holo/, misc/."""
    yield from tree.get('items', [])
    for child in tree.get('dirs', []):
        yield from media_paths(child)


class Ambiguous(ValueError):
    """Jarvis: several files match; names lets a client offer them as choices."""
    def __init__(self, message, names):
        super().__init__(message)
        self.names = names


def _squash(text):
    return re.sub(r'[\s_-]+', '', str(text or '').casefold())


def closest(name, paths, cutoff=0.6, margin=0.12):
    """The path whose file stem sounds most like name, if it clearly wins."""
    key = _squash(name)
    # Ties on the same name go to the 3D model, as with exact names.
    scored = sorted(((difflib.SequenceMatcher(None, key, _squash(PurePosixPath(p).stem)).ratio(),
                      PurePosixPath(p).suffix.lower() in MODEL_SUFFIXES, p) for p in paths), reverse=True)
    scored = [(score, p) for score, _, p in scored]
    if not key or not scored or scored[0][0] < cutoff:
        return None
    if len(scored) > 1 and scored[1][0] > scored[0][0] - margin and \
            _squash(PurePosixPath(scored[1][1]).stem) != _squash(PurePosixPath(scored[0][1]).stem):
        return None
    return scored[0][1]


# Jarvis: words a speaker puts around a name ("the brain model", "a 3D heart").
_ARTICLES = frozenset('a an the me my our us some that this of'.split())
_GENERIC = frozenset('model models 3d object thing one effect image picture prop on stage screen here'.split())


def _words(text):
    return [w for w in re.split(r'[^0-9a-z]+', str(text or '').casefold()) if w]


def spoken_media(text, base):
    """Jarvis: (paths, words) for files whose name holds every spoken word, so
    "brain" finds human_brain.glb and "heart" finds human_heart.glb rather than
    the similarly spelled earth.glb. A one-word slip ("brian") may match one
    name word closely and starts with the same letter ("chart" is not "heart").
    paths is empty when nothing matches; several paths mean
    the speaker must say which. Decks are excluded."""
    paths = [p for p in media_paths(request(base, '/props'))
             if PurePosixPath(p).suffix.lower() != DECK_SUFFIX]
    named = [(p, set(_words(PurePosixPath(p).stem))) for p in paths]
    spoken = [w for w in _words(text) if w not in _ARTICLES]
    for words in (spoken, [w for w in spoken if w not in _GENERIC]):
        if not words:
            continue
        hits = [p for p, stem in named if set(words) <= stem]
        if not hits and len(words) == 1 and len(words[0]) >= 4:
            scored = sorted(((max((difflib.SequenceMatcher(None, words[0], w).ratio() for w in stem
                                   if w[0] == words[0][0]), default=0), p) for p, stem in named), reverse=True)
            best = [p for score, p in scored if score >= 0.8 and score > scored[0][0] - 0.12]
            hits = best if len({PurePosixPath(p).stem.casefold() for p in best}) == 1 else []
        if hits:
            models = [p for p in hits if PurePosixPath(p).suffix.lower() in MODEL_SUFFIXES]
            if len(hits) > 1 and len(models) == 1:
                hits = models                       # same name as a flat prop: the model wins
            return hits, words
    return [], spoken


def guess_media(text, base, cutoff=0.75):
    """A media path that text plainly names (a bare "fireball", or "sure
    fireball" for a misheard "show"), else None. Stricter than find_media."""
    paths = [p for p in media_paths(request(base, '/props'))
             if PurePosixPath(p).suffix.lower() != DECK_SUFFIX]
    key = _squash(text)
    same = [p for p in paths if key in (_squash(PurePosixPath(p).stem), _squash(str(PurePosixPath(p).with_suffix(''))))]
    models = [p for p in same if PurePosixPath(p).suffix.lower() in MODEL_SUFFIXES]
    if len(models) == 1 or len(same) == 1:
        return (models or same)[0]
    if same:
        return None
    # Jarvis: a word of the name ("brain" for human_brain) beats a similar spelling.
    hits, _ = spoken_media(text, base)
    if hits:
        return hits[0] if len(hits) == 1 else None
    return closest(text, paths, cutoff)


def find_media(target, base, suffixes=None):
    paths = list(media_paths(request(base, '/props')))
    if suffixes:
        paths = [p for p in paths if PurePosixPath(p).suffix.lower() in suffixes]
    # Jarvis: speech has no punctuation, so "glass hands" must find glass-hands.png.
    def norm(text):
        return ' '.join(re.split(r'[\s_-]+', text.casefold())).strip()
    key = norm(target)
    # Exact match on path, path without extension, or file stem; else substring.
    exact = [p for p in paths if key in (norm(p), norm(str(PurePosixPath(p).with_suffix(''))),
                                         norm(PurePosixPath(p).stem))]
    # Jarvis: when an exact name is both a 3D model and a flat prop (Fireball.gltf
    # and fx/fireball.png), the model wins; "show fx/fireball" still reaches the image.
    models = [p for p in exact if PurePosixPath(p).suffix.lower() in MODEL_SUFFIXES]
    if len(exact) > 1 and len(models) == 1:
        exact = models
    matches = exact or [p for p in paths if key in norm(p)]
    if not matches:
        # Jarvis: speech-to-text slips ("firebar", "fire mall"): take a clearly
        # closest name, never a coin toss between two.
        close = closest(target, paths)
        matches = [close] if close else []
    if len(matches) != 1:
        kind = 'slide deck' if suffixes == (DECK_SUFFIX,) else 'media file'
        if not matches:
            raise ValueError(f'No {kind} named "{target}".')
        # Jarvis: ask which one instead of guessing, since one misheard word
        # could otherwise load the wrong prop. Same-named files are told
        # apart by folder.
        stems = [PurePosixPath(p).stem.casefold() for p in matches]
        names = sorted({PurePosixPath(p).stem if stems.count(PurePosixPath(p).stem.casefold()) == 1
                        else str(PurePosixPath(p).with_suffix('')) for p in matches})
        listed = ', '.join(names[:3]) + (f' and {len(names) - 3} more' if len(names) > 3 else '')
        raise Ambiguous(f'"{target}" matches {len(matches)} {kind}s: {listed}. Say the full name.', names)
    return matches[0]


def open_deck(path):
    return {'a': 'slides', 'op': 'open', 'src': '/media/' + path,
            'title': PurePosixPath(path).stem}


def slide_target(where):
    where = where.strip().casefold()
    if where in SLIDE_MOVES:
        return SLIDE_MOVES[where]
    if where.isdigit() and 1 <= int(where) <= 999:
        return int(where)
    raise ValueError(f'Unknown slide: {where or "(none)"}')


def command(direction, base):
    """Return None for unrelated tags; reject invalid or ambiguous actions."""
    if not direction.startswith('board:'):
        return None
    verb, _, target = direction[6:].strip().partition(' ')
    target = target.strip()
    if verb in ('show', 'hologram'):
        if not target:
            raise ValueError('Name a model or prop to show')
        path = find_media(target, base)
        if PurePosixPath(path).suffix.lower() == DECK_SUFFIX:
            if verb == 'hologram':
                raise ValueError(f'Hologram needs a 3D model, not a slide deck: {target}')
            return open_deck(path)
        cmd = {'a': 'hand', 'src': '/media/' + path, 'title': PurePosixPath(path).stem}
        if verb == 'hologram':
            if PurePosixPath(path).suffix.lower() not in MODEL_SUFFIXES:
                raise ValueError(f'Hologram needs a 3D model, not an image: {target}')
            cmd['mode'] = 'holo'
        # "show" leaves mode unset so the folder decides: holo/ renders as the
        # blue wire, fx/ renders frameless, models/ and misc/ render normally.
        return cmd
    if verb == 'slides':
        # "slides" opens the only deck; "slides NAME" picks one; "slides off" closes.
        if target.casefold() in ('off', 'close', 'end', 'stop'):
            return {'a': 'slides', 'op': 'close'}
        return open_deck(find_media(target, base, (DECK_SUFFIX,)))
    if verb == 'slide':
        return {'a': 'slides', 'op': 'go', 'to': slide_target(target)}
    if verb in VERBS:
        return {'a': VERBS[verb], **({'title': target} if target else {})}
    if verb in POSES or verb in ('spread', 'remove'):
        return pose(verb, target, base)
    if verb in ('reset', 'clear') and not target:
        return {'a': verb}
    raise ValueError(f'Unsupported board direction: {verb}')


def dispatch(directions, base):
    if not base:
        return
    for direction in directions:
        try:
            cmd = command(direction, base)
            if cmd:
                request(base, '/cmd', cmd)
        except Exception as error:
            print(f'[board] {error}', file=sys.stderr, flush=True)
