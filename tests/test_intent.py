# SPDX-License-Identifier: AGPL-3.0-or-later
"""The on-device intent matcher: matching rules with a stand-in embedder, the
voice router against a real ephemeral server, and (when downloaded) the model."""
import importlib.util
import json
import math
from pathlib import Path
import re
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from http.server import ThreadingHTTPServer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'vendor/backtalk'))
sys.path.insert(0, str(ROOT / 'tools'))
import intent
from cloud_voice import CloudVoice, handler_for
import voice_bench as bench

spec = importlib.util.spec_from_file_location('intent_stage', ROOT / 'vendor/barehands/server.py')
stage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stage)

VOCAB = sorted({w for texts in intent.EXAMPLES.values() for t in texts for w in re.findall(r"[a-z0-9']+", t.lower())})


def bag_of_words(texts):
    """Stand-in embedder: word counts over the example vocabulary."""
    out = []
    for text in texts:
        words = re.findall(r"[a-z0-9']+", text.lower())
        out.append([float(words.count(v)) for v in VOCAB] + [0.001])
    return out


class MatchTests(unittest.TestCase):
    def setUp(self):
        self.model = intent.Intent(embed=bag_of_words)

    def test_names_become_it_and_are_returned(self):
        action, score, names = self.model.match('take the brain apart', {'human', 'brain'})
        self.assertEqual((action, names), ('disassemble', ['brain']))
        self.assertAlmostEqual(score, 1.0, places=2)
        # Generic words after a name fold into it: "the demo model" -> "it".
        self.assertEqual(self.model.match('bring up the demo model', {'demo', 'assembly'})[:1], ('show',))

    def test_everyday_talk_does_nothing(self):
        for talk in ('I think we should move on', 'good morning everyone', 'delete all my files'):
            self.assertIsNone(self.model.match(talk, {'brain'}), talk)

    def test_hands_free_needs_a_closer_match(self):
        loose = 'make it bigger right now please sure'  # 0.655 with bag of words
        self.assertEqual(self.model.match(loose)[0], 'scale up')
        self.assertIsNone(self.model.match(loose, strict=True))

    def test_unit_vectors(self):
        self.assertAlmostEqual(math.fsum(x * x for x in intent._unit([3.0, 4.0])), 1.0)


class RouterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        media = Path(cls.tmp.name)
        for name, data in {'models/Demo assembly.gltf': b'{}', 'fx/fireball.png': b'png',
                           'models/human_brain.glb': b'glb'}.items():
            (media / name).parent.mkdir(parents=True, exist_ok=True)
            (media / name).write_bytes(data)
        cls.media = patch.object(stage, 'media_root', return_value=media.resolve())
        cls.media.start()
        cls.voice = CloudVoice(stage, 0, intent=intent.Intent(embed=bag_of_words))
        (stage.HERE / 'state').mkdir(exist_ok=True)
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), handler_for(stage, cls.voice))
        cls.base = f'http://127.0.0.1:{cls.server.server_port}'
        cls.voice.base = cls.base
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()
        cls.media.stop()
        cls.tmp.cleanup()

    def tearDown(self):
        stage._CMDS.clear()

    def say(self, text, **extra):
        return bench.post(self.base, '/voice/text', json.dumps({'text': text, **extra}).encode(),
                          'application/json')

    def test_wordings_outside_the_rules(self):
        code, data, _ = self.say('wipe the board')
        self.assertEqual((code, data['route'], data['commands']), (200, 'intent', [{'a': 'clear'}]))
        self.assertIn('intent_score', data)
        code, data, _ = self.say('put the fireball on the stage')
        self.assertEqual(data['commands'][0]['src'], '/media/fx/fireball.png')

    def test_questions_are_answered_from_the_stage(self):
        code, data, _ = self.say('Jarvis, what models do you have')
        self.assertEqual((code, data['route'], data['commands']), (200, 'answer', []))
        self.assertEqual(data['reply'], 'I can show Demo assembly and human brain.')
        stage._STATE = b'{}'
        code, data, _ = self.say('what is on the stage')
        self.assertEqual(data['reply'], 'The stage is empty.')
        stage._STATE = json.dumps({'slides': {'title': 'Deck', 'page': 2, 'pages': 5},
                                   'items': [{'type': 'widget', 'w': 'ring', 'title': 'JARVIS'},
                                             {'type': 'model', 'title': 'human_brain'}]}).encode()
        try:
            code, data, _ = self.say('what is on the stage')
            self.assertEqual(data['reply'], 'On the stage: human brain, over slide 2 of 5 of Deck.')
        finally:
            stage._STATE = b'{}'
        # Hands-free, a question must be addressed to Jarvis.
        code, data, _ = self.say('what models do you have', mode='hands-free')
        self.assertEqual(data['route'], 'ignored')

    def test_rules_still_come_first(self):
        code, data, _ = self.say('make it bigger')
        self.assertEqual(data['route'], 'pose')

    def test_missing_model_falls_back_to_the_rules(self):
        def broken(texts):
            raise intent.IntentUnavailable('no network')
        voice = self.voice.intent
        self.voice.intent = intent.Intent(embed=broken)
        try:
            with patch('sys.stderr'):
                code, data, _ = self.say('wipe the board')
            self.assertEqual(code, 503)
            self.assertIsNone(self.voice.intent)
        finally:
            self.voice.intent = voice


def cached_model():
    """Folder of the downloaded model, or None (tests never download)."""
    try:
        from huggingface_hub import try_to_load_from_cache
    except ImportError:
        return None
    paths = [try_to_load_from_cache(intent.MODEL_REPO, name, cache_dir=str(ROOT / '.runtime' / 'models'),
                                    revision=intent.MODEL_REVISION) for name in intent.MODEL_FILES]
    if not all(isinstance(p, str) for p in paths):
        return None
    return Path(paths[1]).parent


@unittest.skipUnless(cached_model(), 'intent model not downloaded (run launch.py once)')
class ModelTests(unittest.TestCase):
    def test_unseen_wordings_and_chatter(self):
        model = intent.Intent(source=cached_model())
        names = {'human', 'brain', 'heart', 'earth', 'porsche', 'skull'}
        for said, action in (('take the brain apart', 'disassemble'), ('wipe everything', 'clear'),
                             ('I want the heart a bit larger', 'scale up'), ('flip the brain over', 'rotate around'),
                             ('get the porsche out of here', 'remove'), ('kick off the slideshow', 'slides')):
            self.assertEqual(model.match(said, names)[0], action, said)
        for talk in ('the heart has four chambers', 'we will take questions at the end',
                     'the earth rotates once a day', 'I love the porsche design'):
            self.assertIsNone(model.match(talk, names, strict=True), talk)
