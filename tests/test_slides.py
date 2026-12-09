# SPDX-License-Identifier: AGPL-3.0-or-later
"""Slide decks: PDFs in the media airlock, driven by voice and board commands."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from http.server import ThreadingHTTPServer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'vendor/backtalk'))
from backtalk.board import command, request
from cloud_voice import CloudVoice, handler_for, spoken_slide

spec = importlib.util.spec_from_file_location('slides_stage', ROOT / 'vendor/barehands/server.py')
stage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stage)


class SpokenSlideTests(unittest.TestCase):
    def test_natural_phrases(self):
        cases = {
            'Next slide.': 'board:slide next',
            'Jarvis, next slide please': 'board:slide next',
            'Go back': 'board:slide previous',
            'Previous slide!': 'board:slide previous',
            'Go to slide three.': 'board:slide 3',
            'Slide 4': 'board:slide 4',
            'Jump to slide number twelve': 'board:slide 12',
            'Go to slide to': 'board:slide 2',
            'First slide': 'board:slide first',
            'Go to the last slide': 'board:slide last',
            'Start the presentation.': 'board:slides',
            'Open slides progress update': 'board:slides progress update',
            'Present progress update': 'board:slides progress update',
            'End the presentation': 'board:slides off',
            # Whisper's clipped "end" (heard live in a voice run).
            'And the presentation.': 'board:slides off',
            'Close slides': 'board:slides off',
            'Go to the second slide.': 'board:slide 2',
            'Can you go to slide two?': 'board:slide 2',
            "Let's go to slide four": 'board:slide 4',
            'Goto slide two': 'board:slide 2',
            'Go to slide twenty-two.': 'board:slide 22',
            'Turn to page forty': 'board:slide 40',
        }
        for phrase, direction in cases.items():
            with self.subTest(phrase=phrase):
                self.assertEqual(spoken_slide(phrase), direction)

    def test_other_phrases_pass_through(self):
        for phrase in ('show Demo assembly', 'disassemble', 'what is on slide three of the deck',
                       'go to slide banana', 'next week we ship', 'slide 1000',
                       'go to slide twenty banana'):
            with self.subTest(phrase=phrase):
                self.assertIsNone(spoken_slide(phrase))


class SlideDeckTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        media = Path(cls.tmp.name)
        (media / 'slides').mkdir()
        (media / 'slides' / 'Progress update.pdf').write_bytes(b'%PDF-1.4\n%%EOF\n')
        (media / 'models').mkdir()
        (media / 'models' / 'Demo assembly.gltf').write_text('{}')
        cls.media = patch.object(stage, 'media_root', return_value=media.resolve())
        cls.media.start()
        cls.voice = CloudVoice(stage, 0)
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

    def setUp(self):
        stage._CMDS.clear()

    def post(self, path, payload):
        req = Request(self.base + path, data=json.dumps(payload).encode(),
                      headers={'Content-Type': 'application/json'})
        try:
            with urlopen(req, timeout=5) as response:
                body = response.read()
                return response.status, json.loads(body) if body else None
        except HTTPError as error:
            with error:
                return error.status, None

    def test_props_lists_decks_and_serves_the_pdf(self):
        self.assertIn('slides/Progress update.pdf', request(self.base, '/props')['dirs'][1]['items'])
        with urlopen(self.base + '/media/slides/Progress%20update.pdf', timeout=5) as response:
            self.assertEqual(response.headers['Content-Type'], 'application/pdf')
            # A deck replaced under the same name must not be served from cache.
            self.assertEqual(response.headers['Cache-Control'], 'no-cache')
            self.assertTrue(response.read().startswith(b'%PDF'))

    def test_board_directions(self):
        opened = {'a': 'slides', 'op': 'open', 'src': '/media/slides/Progress update.pdf',
                  'title': 'Progress update'}
        self.assertEqual(command('board:slides', self.base), opened)
        self.assertEqual(command('board:slides progress', self.base), opened)
        # "show" on a deck presents it rather than staging a card
        self.assertEqual(command('board:show Progress update', self.base), opened)
        self.assertEqual(command('board:slide next', self.base), {'a': 'slides', 'op': 'go', 'to': 'next'})
        self.assertEqual(command('board:slide 3', self.base)['to'], 3)
        self.assertEqual(command('board:slides off', self.base), {'a': 'slides', 'op': 'close'})
        for bad in ('board:slide banana', 'board:slide 0', 'board:slides missing',
                    'board:hologram Progress update'):
            with self.subTest(direction=bad), self.assertRaises(ValueError):
                command(bad, self.base)

    def test_spoken_commands_queue_through_the_heartbeat(self):
        for text in ('Start the presentation.', 'Next slide.', 'Go to slide five', 'End the presentation'):
            status, result = self.post('/voice/text', {'text': text})
            self.assertEqual((status, result['commands_queued']), (200, 1), text)
        self.assertEqual(request(self.base, '/state', {}), [
            {'a': 'slides', 'op': 'open', 'src': '/media/slides/Progress update.pdf',
             'title': 'Progress update'},
            {'a': 'slides', 'op': 'go', 'to': 'next'},
            {'a': 'slides', 'op': 'go', 'to': 5},
            {'a': 'slides', 'op': 'close'}])

    def test_slide_phrases_without_a_deck_explain_where_to_put_one(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / 'models').mkdir()
            with patch.object(stage, 'media_root', return_value=Path(folder).resolve()):
                for text in ('Go to slide two.', 'Next slide', 'Start the presentation'):
                    req = Request(self.base + '/voice/text', data=json.dumps({'text': text}).encode(),
                                  headers={'Content-Type': 'application/json'})
                    with self.assertRaises(HTTPError) as caught:
                        urlopen(req, timeout=5)
                    with caught.exception as error:
                        self.assertEqual(error.code, 404, text)
                        self.assertIn('media/slides', json.load(error)['error'])
                # Ending a presentation stays harmless with no deck.
                status, result = self.post('/voice/text', {'text': 'End the presentation'})
                self.assertEqual((status, result['commands_queued']), (200, 1))
        self.assertEqual(stage._CMDS, [{'a': 'slides', 'op': 'close'}])

    def test_server_validates_slide_commands(self):
        good = [{'a': 'slides', 'op': 'go', 'to': 'prev'},
                {'a': 'slides', 'op': 'close'},
                {'a': 'slides', 'op': 'open', 'src': 'slides/Progress update.pdf'}]
        for cmd in good:
            self.assertEqual(self.post('/cmd', cmd)[0], 204, cmd)
        self.assertEqual(stage._CMDS[-1]['src'], '/media/slides/Progress update.pdf')
        bad = [{'a': 'slides', 'op': 'delete'},
               {'a': 'slides', 'op': 'go', 'to': 'sideways'},
               {'a': 'slides', 'op': 'go', 'to': True},
               {'a': 'slides', 'op': 'open', 'src': 'models/Demo assembly.gltf'},
               {'a': 'slides', 'op': 'open', 'src': '../../../secret.pdf'},
               {'a': 'slides', 'op': 'open'}]
        for cmd in bad:
            self.assertEqual(self.post('/cmd', cmd)[0], 400, cmd)
        self.assertEqual(len(stage._CMDS), len(good))


if __name__ == '__main__':
    unittest.main()
