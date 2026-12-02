# SPDX-License-Identifier: AGPL-3.0-or-later
import importlib.util
import json
from pathlib import Path
import sys
import threading
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from http.server import ThreadingHTTPServer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'vendor/backtalk'))
import cloud_voice
from cloud_voice import CloudVoice, handler_for, MAX_AUDIO

spec = importlib.util.spec_from_file_location('voice_stage', ROOT / 'vendor/barehands/server.py')
stage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stage)


class CloudVoiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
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

    def setUp(self):
        stage._CMDS.clear()

    def post(self, path, data, content_type='application/json', headers=None):
        req = Request(self.base + path, data=data,
                      headers={'Content-Type': content_type, **(headers or {})})
        try:
            response = urlopen(req, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            return response.status, json.load(response)

    @unittest.skipUnless(importlib.util.find_spec('faster_whisper'), 'Install requirements-cloud.txt for the real audio decoder check')
    def test_actual_browser_webm_decodes_without_audio_hardware(self):
        seen = {}

        class Recognizer:
            def transcribe(self, pcm, **kwargs):
                if len(pcm) < 1000:
                    raise AssertionError('Recording did not decode into PCM audio')
                seen.update(kwargs)
                return [SimpleNamespace(text='disassemble')], None
        timing = {}
        with patch.object(self.voice, 'model', Recognizer()):
            text = self.voice.transcribe((ROOT / 'tests/fixtures/browser-mic.webm').read_bytes(), timing)
        self.assertEqual(text, 'disassemble')
        self.assertEqual((seen['beam_size'], seen['vad_filter']), (3, True))
        # A loaded model is a warm turn; every stage is timed.
        self.assertFalse(timing['cold'])
        self.assertGreater(timing['audio_s'], 0)
        for key in ('decode_ms', 'model_load_ms', 'transcribe_ms'):
            self.assertGreaterEqual(timing[key], 0)

    def test_uploaded_audio_reaches_transcriber_and_board(self):
        with patch.object(self.voice, 'transcribe', return_value='show Demo assembly') as transcribe:
            code, result = self.post('/voice/audio', b'recorded-audio', 'audio/webm;codecs=opus')
        self.assertEqual(code, 200)
        self.assertEqual(transcribe.call_args.args[0], b'recorded-audio')
        self.assertEqual(result['transcript'], 'show Demo assembly')
        # The benchmark scores the queued commands and the per-stage timing.
        self.assertEqual(result['route'], 'direct')
        self.assertEqual(result['commands'], stage._CMDS)
        self.assertEqual((result['timing']['stt_model'], result['timing']['beam_size']), ('base.en', 3))
        self.assertGreaterEqual(result['timing']['server_ms'], result['timing']['route_ms'])
        self.assertNotIn('<<', result['reply'])
        self.assertEqual(stage._CMDS[0]['src'], '/media/models/Demo assembly.gltf')
        self.assertEqual((stage.HERE / 'state/state').read_text(), 'idle')

    def test_typed_fallback_and_unknown_model(self):
        code, result = self.post('/voice/text', b'{"text":"disassemble"}')
        self.assertEqual((code, result['commands_queued']), (200, 1))
        stage._CMDS.clear()
        code, _ = self.post('/voice/text', b'{"text":"show absent-model"}')
        self.assertEqual(code, 400)
        self.assertEqual(stage._CMDS, [])

    def test_failed_turn_still_reports_transcript_and_timing(self):
        with patch.object(self.voice, 'transcribe', return_value='show absent-model'):
            code, result = self.post('/voice/audio', b'recorded-audio', 'audio/webm')
        self.assertEqual(code, 400)
        self.assertEqual(result['transcript'], 'show absent-model')
        self.assertIn('No media file named', result['error'])
        self.assertIn('server_ms', result['timing'])
        self.assertEqual(stage._CMDS, [])

    def test_spoken_names_match_hyphenated_files(self):
        code, result = self.post('/voice/text', b'{"text":"show glass hands"}')
        self.assertEqual(code, 200)
        self.assertEqual(result['commands'][0]['src'], '/media/misc/glass-hands.png')

    def test_preload_loads_the_model_once_in_the_background(self):
        calls = []
        voice = CloudVoice(stage, 0, beam_size=1)
        with patch.object(cloud_voice, 'load_whisper', side_effect=lambda name: calls.append(name) or object()):
            voice.preload().join(5)
            voice.load_model()
        self.assertEqual(calls, ['base.en'])
        self.assertIsNotNone(voice.model)

    def test_recorder_page_and_prompts_are_served(self):
        with urlopen(self.base + '/voice/record', timeout=5) as response:
            self.assertIn('text/html', response.headers['Content-Type'])
            self.assertIn(b'Jarvis corpus recorder', response.read())
        with urlopen(self.base + '/voice/prompts.json', timeout=5) as response:
            self.assertTrue(json.load(response)['prompts'])
        with self.assertRaises(HTTPError):
            urlopen(self.base + '/voice/../cloud_voice.py', timeout=5)

    def test_hands_free_ignores_chatter_but_runs_commands(self):
        hands_free = {'X-Voice-Mode': 'hands-free'}
        with patch.object(self.voice, 'transcribe', return_value='As you can see, it works.'):
            code, result = self.post('/voice/audio', b'audio', 'audio/webm', hands_free)
        self.assertEqual((code, result['route'], result['commands']), (200, 'ignored', []))
        with patch.object(self.voice, 'transcribe', return_value='Jarvis, disassemble.'):
            code, result = self.post('/voice/audio', b'audio', 'audio/webm', hands_free)
        self.assertEqual((code, result['commands']), (200, [{'a': 'explode'}]))
        # A segment with no words is not an error in hands-free mode.
        with patch.object(self.voice, 'transcribe', side_effect=cloud_voice.VoiceError('No speech detected. Try again.')):
            code, result = self.post('/voice/audio', b'audio', 'audio/webm', hands_free)
        self.assertEqual((code, result['route']), (200, 'ignored'))
        self.assertEqual(stage._CMDS, [{'a': 'explode'}])

    def test_hands_free_sends_only_addressed_speech_to_claude(self):
        asked = []
        voice = CloudVoice(stage, 0, agent=True)
        voice.base = self.base
        async def ask(text):
            asked.append(text)
            return 'Here is the stage.'
        with patch.object(voice, 'ask_agent', ask):
            self.assertEqual(voice.turn(text='what a great model', hands_free=True)['route'], 'ignored')
            self.assertEqual(voice.turn(text='Hey Jarvis, what is on the stage?', hands_free=True)['route'], 'agent')
        self.assertEqual(asked, ['Hey Jarvis, what is on the stage?'])

    def test_spoken_gestures_target_only_items_on_the_stage(self):
        code, result = self.post('/voice/text', b'{"text":"make it bigger"}')
        self.assertEqual((code, result['route'], result['commands']),
                         (200, 'pose', [{'a': 'pose', 'op': 'scale', 'dir': 'up'}]))
        stage._CMDS.clear()
        # A name must match something on the stage, never fall back to the last item.
        code, result = self.post('/voice/text', b'{"text":"delete all my files"}')
        self.assertEqual(code, 400)
        self.assertIn('Nothing called "all my files"', result['error'])
        self.assertEqual(stage._CMDS, [])
        self.post('/state', json.dumps({'items': [{'title': 'Fireball', 'file': 'models/Fireball.gltf'}]}).encode())
        try:
            code, result = self.post('/voice/text', b'{"text":"rotate the fireball to the left"}')
            self.assertEqual(result['commands'], [{'a': 'pose', 'op': 'rotate', 'dir': 'left', 'title': 'fireball'}])
        finally:
            self.post('/state', b'{}')
        stage._CMDS.clear()

    def test_no_agent_fallback_is_explicit(self):
        code, result = self.post('/voice/text', b'{"text":"Explain the model"}')
        self.assertEqual(code, 503)
        self.assertIn('Agent mode is off', result['error'])

    def test_cross_origin_requests_rejected(self):
        code, _ = self.post('/voice/text', b'{"text":"clear"}',
                            headers={'Origin': 'https://other.example'})
        self.assertEqual(code, 403)
        self.assertEqual(stage._CMDS, [])

    def test_reject_malformed_json_and_unsupported_audio(self):
        for data in (b'[1]', b'null', b'{', b'{"text":22}'):
            code, _ = self.post('/voice/text', data)
            self.assertEqual(code, 400)
        code, _ = self.post('/voice/audio', b'x', 'text/plain')
        self.assertEqual(code, 415)

    def test_busy_requests_are_rejected_without_changing_state(self):
        self.voice.lock.acquire()
        try:
            code, _ = self.post('/voice/text', b'{"text":"assemble"}')
        finally:
            self.voice.lock.release()
        self.assertEqual(code, 409)

    def test_audio_upload_size_limit(self):
        # Advertise a large recording; handler rejects before reading it.
        req = Request(self.base + '/voice/audio', data=b'x',
                      headers={'Content-Type': 'audio/webm',
                               'Content-Length': str(MAX_AUDIO + 1)})
        with self.assertRaises(HTTPError) as caught:
            urlopen(req, timeout=5)
        self.assertEqual(caught.exception.code, 413)

    def test_agent_uses_pinned_model_and_status_reports_models(self):
        captured = {}

        class AssistantMessage:
            content = [type('TextBlock', (), {'text': '<<board:assemble>>Done.'})()]

        async def query(prompt, options):
            captured['prompt'] = json.loads(prompt)
            yield AssistantMessage()

        sdk = SimpleNamespace(query=query, PermissionResultDeny=object,
                              ClaudeAgentOptions=lambda **kw: captured.update(options=kw))
        voice = CloudVoice(stage, 0, agent=True, agent_model='claude-test-model-1')
        voice.base = self.base
        with patch.dict(sys.modules, {'claude_agent_sdk': sdk}):
            result = voice.turn(text='Could you rebuild the model for me')
        self.assertEqual(captured['options']['model'], 'claude-test-model-1')
        self.assertEqual(captured['options']['tools'], [])
        self.assertEqual(captured['prompt']['request'], 'Could you rebuild the model for me')
        self.assertEqual((result['reply'], result['commands_queued']), ('Done.', 1))
        self.assertEqual(stage._CMDS, [{'a': 'assemble'}])
        with urlopen(self.base + '/voice/status', timeout=5) as response:
            status = json.load(response)
        # Agent mode is off on the shared server, so no Claude model is advertised.
        self.assertEqual((status['stt_model'], status['agent_model']), ('base.en', None))
        self.assertEqual(status['beam_size'], 3)

    def test_bad_agent_actions_do_not_partially_execute(self):
        with patch.object(self.voice, 'answer', return_value='<<board:disassemble>><<board:show missing>>Here.'):
            code, _ = self.post('/voice/text', b'{"text":"request"}')
        self.assertEqual(code, 400)
        self.assertEqual(stage._CMDS, [])


if __name__ == '__main__':
    unittest.main()
