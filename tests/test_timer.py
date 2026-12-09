# SPDX-License-Identifier: AGPL-3.0-or-later
"""The presenter timer: spoken phrases, board directions and server validation."""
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
from cloud_voice import CloudVoice, handler_for, spoken_timer

spec = importlib.util.spec_from_file_location('timer_stage', ROOT / 'vendor/barehands/server.py')
stage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stage)

START = {'a': 'timer', 'op': 'start'}
STOP = {'a': 'timer', 'op': 'stop'}


class SpokenTimerTests(unittest.TestCase):
    def test_natural_phrases(self):
        cases = {
            'Start the timer.': 'board:timer start',
            'Jarvis, start a five-minute timer': 'board:timer start',
            'Hey Jarvis, start the countdown please': 'board:timer start',
            'Start a 5 minute timer': 'board:timer start',
            'Start five minutes.': 'board:timer start',
            'Set a timer': 'board:timer start',
            'Restart the timer': 'board:timer start',
            'Stop the timer.': 'board:timer stop',
            'Hide the timer': 'board:timer stop',
            'Cancel the countdown': 'board:timer stop',
            'Timer off': 'board:timer stop',
        }
        for phrase, direction in cases.items():
            with self.subTest(phrase=phrase):
                self.assertEqual(spoken_timer(phrase), direction)

    def test_other_phrases_pass_through(self):
        for phrase in ('start the presentation', 'start', 'five minutes', 'stop spinning',
                       'the timer is broken', 'I will start the timer later', 'what time is it'):
            with self.subTest(phrase=phrase):
                self.assertIsNone(spoken_timer(phrase))


class TimerCommandTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        media = Path(cls.tmp.name)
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

    def post(self, path, payload, headers=None):
        req = Request(self.base + path, data=json.dumps(payload).encode(),
                      headers={'Content-Type': 'application/json', **(headers or {})})
        try:
            with urlopen(req, timeout=5) as response:
                body = response.read()
                return response.status, json.loads(body) if body else None
        except HTTPError as error:
            with error:
                return error.status, None

    def test_board_directions(self):
        for direction in ('board:timer', 'board:timer start', 'board:timer restart'):
            self.assertEqual(command(direction, self.base), START, direction)
        for direction in ('board:timer stop', 'board:timer off', 'board:timer hide'):
            self.assertEqual(command(direction, self.base), STOP, direction)
        with self.assertRaises(ValueError):
            command('board:timer 10', self.base)

    def test_spoken_commands_queue_through_the_heartbeat(self):
        # Hands-free too: the timer is a board command, so it needs no "Jarvis".
        status, result = self.post('/voice/text', {'text': 'Start the timer.', 'mode': 'hands-free'})
        self.assertEqual((status, result['commands'], result['reply']), (200, [START], 'Timer started.'))
        status, result = self.post('/voice/text', {'text': 'timer stop'})
        self.assertEqual((status, result['commands']), (200, [STOP]))
        self.assertEqual(request(self.base, '/state', {}), [START, STOP])

    def test_server_validates_timer_commands(self):
        for cmd in (START, STOP):
            self.assertEqual(self.post('/cmd', cmd)[0], 204, cmd)
        for cmd in ({'a': 'timer'}, {'a': 'timer', 'op': 'pause'}, {'a': 'timer', 'op': ['start']}):
            self.assertEqual(self.post('/cmd', cmd)[0], 400, cmd)
        self.assertEqual(stage._CMDS, [START, STOP])


if __name__ == '__main__':
    unittest.main()
