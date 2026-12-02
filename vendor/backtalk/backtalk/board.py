# SPDX-License-Identifier: AGPL-3.0-or-later
"""Narrow, local-only adapter from spoken stage directions to the 3D board.

Only board: tags opt in. No shell, file writes, or arbitrary URLs are exposed.
Failures are reported to stderr without interrupting speech playback.
"""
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
    """A named gesture target must be on the stage now; the stage would
    otherwise fall back to the last item touched ("delete all my files")."""
    def norm(text):
        return ' '.join(re.split(r'[\s_-]+', str(text or '').casefold())).strip()
    scene = request(base, '/state') or {}
    items = [i for i in scene.get('items', []) if isinstance(i, dict) and i.get('w') != 'ring']
    key = norm(name)
    if not any(key in norm(i.get('title')) or key in norm(i.get('file')) for i in items):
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
        on_stage(name, base)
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
