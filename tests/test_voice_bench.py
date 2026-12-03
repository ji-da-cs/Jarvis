# SPDX-License-Identifier: AGPL-3.0-or-later
"""The voice benchmark: scoring rules, and replay against a real ephemeral server."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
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
from cloud_voice import CloudVoice, handler_for
import voice_bench as bench

spec = importlib.util.spec_from_file_location('bench_stage', ROOT / 'vendor/barehands/server.py')
stage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stage)


class ScoringTests(unittest.TestCase):
    def test_word_errors_ignore_case_punctuation_and_spoken_numbers(self):
        self.assertEqual(bench.word_errors('go to slide two', 'Go to slide 2.'), (0, 4))
        self.assertEqual(bench.word_errors('show glass hands', 'Show glass-hands!'), (0, 3))
        self.assertEqual(bench.word_errors('next slide', 'next side'), (1, 2))
        self.assertEqual(bench.word_errors('disassemble', 'this assemble'), (2, 1))
        self.assertEqual(bench.word_errors('assemble', None), (1, 1))

    def test_outcomes(self):
        show = {'a': 'hand', 'src': '/media/models/a.glb', 'title': 'a'}
        other = {'a': 'hand', 'src': '/media/models/b.glb', 'title': 'b'}
        self.assertEqual(bench.outcome(show, 200, {'commands': [show]}), 'correct')
        self.assertEqual(bench.outcome(show, 200, {'commands': [other]}), 'wrong_target')
        self.assertEqual(bench.outcome(show, 200, {'commands': [{'a': 'explode'}]}), 'wrong_action')
        self.assertEqual(bench.outcome(show, 200, {'commands': [show, {'a': 'hover'}]}), 'extra_commands')
        self.assertEqual(bench.outcome(show, 503, {'error': 'Agent mode is off'}), 'missed')
        self.assertEqual(bench.outcome(None, 503, {}), 'correct')
        self.assertEqual(bench.outcome(None, 200, {'commands': [show]}), 'false_trigger')
        self.assertEqual(bench.outcome('clarify', 400, {'error': '"gear" matches 2 media files: a, b.'}), 'correct')
        self.assertEqual(bench.outcome('clarify', 200, {'commands': [show]}), 'false_trigger')
        # Slide moves share an action but differ in target.
        self.assertEqual(bench.outcome({'a': 'slides', 'op': 'go', 'to': 2}, 200,
                                       {'commands': [{'a': 'slides', 'op': 'go', 'to': 'next'}]}), 'wrong_target')

    def test_percentile_is_nearest_rank(self):
        self.assertEqual(bench.percentile(list(range(1, 101)), 0.95), 95)
        self.assertEqual(bench.percentile([7], 0.95), 7)
        self.assertIsNone(bench.percentile([], 0.5))


class ReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        media = Path(cls.tmp.name)
        cls.tmp_media = media
        for name, data in {'models/Demo assembly.gltf': b'{}', 'fx/fireball.png': b'png',
                           'misc/glass-hands.png': b'png', 'slides/Progress update.pdf': b'%PDF-1.4\n%%EOF\n',
                           'models/gear-small.glb': b'glb', 'models/gear-large.glb': b'glb'}.items():
            (media / name).parent.mkdir(parents=True, exist_ok=True)
            (media / name).write_bytes(data)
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

    def replay(self, clips, **kwargs):
        with contextlib.redirect_stdout(io.StringIO()):
            return bench.replay(self.base, clips, **kwargs)

    def test_every_deterministic_prompt_routes_correctly(self):
        clips = [c for c in bench.load_manifest(ROOT / 'bench/prompts.json')
                 if c['kind'] in bench.DETERMINISTIC]
        results = self.replay(clips, text=True)
        wrong = [(r['id'], r['outcome'], r['error']) for r in results if r['outcome'] != 'correct']
        self.assertEqual(wrong, [])
        # Replay drains the queue itself, so nothing waits for a stage tab.
        self.assertEqual(stage._CMDS, [])

    def test_paraphrases_are_missed_without_the_agent(self):
        clips = [c for c in bench.load_manifest(ROOT / 'bench/prompts.json') if c['kind'] == 'paraphrase']
        self.assertTrue(all(r['outcome'] == 'missed' for r in self.replay(clips, text=True)))

    def test_ambiguous_names_ask_instead_of_guessing(self):
        [result] = self.replay([{'id': 'gear', 'reference': 'show gear', 'expect': 'clarify',
                                 'kind': 'ambiguous'}], text=True)
        self.assertEqual(result['outcome'], 'correct')
        self.assertIn('gear-large, gear-small. Say the full name.', result['error'])
        # The response offers each match as a command the page can resend.
        code, data, _ = bench.post(self.base, '/voice/text', b'{"text":"show gear"}', 'application/json')
        self.assertEqual((code, data['choices']), (400, ['show gear-large', 'show gear-small']))

    def test_same_name_prefers_the_3d_model(self):
        model = self.tmp_media / 'models' / 'fireball.glb'
        model.write_bytes(b'glb')
        try:
            show = lambda t: bench.post(self.base, '/voice/text', json.dumps({'text': t}).encode(), 'application/json')[1]
            self.assertEqual(show('show fireball')['commands'][0]['src'], '/media/models/fireball.glb')
            self.assertEqual(show('show fx/fireball')['commands'][0]['src'], '/media/fx/fireball.png')
        finally:
            model.unlink()

    def test_misheard_names_and_free_word_order(self):
        def say(text):
            return bench.post(self.base, '/voice/text', json.dumps({'text': text}).encode(), 'application/json')[1]
        # Whisper slips heard live: "firebar", "Fire Mall", a "show" heard as "sure", a bare name.
        for heard in ('show firebar', 'Show Fire Mall', 'Sure, fireball.', 'Fireball',
                      'show, fireball, show, fireball, and show, fireball'):
            self.assertEqual(say(heard)['commands'][0]['src'], '/media/fx/fireball.png', heard)
        self.assertIn('error', say('show fire mode'))
        self.assertEqual(say('Left rotate.')['commands'], [{'a': 'pose', 'op': 'rotate', 'dir': 'left'}])
        self.assertEqual(say('explode it fully')['commands'], [{'a': 'explode'}])
        self.assertEqual(say('explode it half')['commands'][0]['amount'], 0.5)
        self.assertEqual(say('slide it to the right')['commands'][0]['dir'], 'right')
        self.assertEqual(say('this one is bigger than the last')['error'][:16], 'Agent mode is of')
        stage._CMDS.clear()

    def test_show_synonyms_and_name_words(self):
        models = [self.tmp_media / 'models' / n for n in ('earth.glb', 'human_heart.glb', 'human_brain.glb')]
        for model in models:
            model.write_bytes(b'glb')
        def say(text, **extra):
            return bench.post(self.base, '/voice/text', json.dumps({'text': text, **extra}).encode(),
                              'application/json')[1]
        try:
            # A word of the file name wins over a similar spelling: "heart" is not earth.glb.
            for heard, src in (('heart', 'human_heart'), ('create a brain', 'human_brain'),
                               ('Jarvis, invoke the heart', 'human_heart'), ('bring up the earth', 'earth'),
                               ('can I see the brain model', 'human_brain'), ('brian', 'human_brain')):
                self.assertEqual(say(heard)['commands'][0]['src'], f'/media/models/{src}.glb', heard)
            holo = say('make the heart a hologram')['commands'][0]
            self.assertEqual((holo['src'], holo['mode']), ('/media/models/human_heart.glb', 'holo'))
            # A shared word asks which file; words that name no file do nothing.
            self.assertEqual(sorted(say('create a human')['choices']), ['show human_brain', 'show human_heart'])
            self.assertEqual(say('create a chart', mode='hands-free')['route'], 'ignored')
            # Gestures keep their meaning.
            self.assertEqual(say('make it bigger')['commands'], [{'a': 'pose', 'op': 'scale', 'dir': 'up'}])
        finally:
            for model in models:
                model.unlink()
            stage._CMDS.clear()

    def test_whisper_hears_the_board_vocabulary(self):
        words = self.voice.vocabulary()
        for name in ('fireball', 'glass hands', 'Demo assembly', 'halfway', 'Jarvis'):
            self.assertIn(name, words)

    def test_audio_replay_scores_speech_and_writes_results(self):
        with tempfile.TemporaryDirectory() as folder:
            corpus = Path(folder)
            (corpus / 's1-quiet-next.webm').write_bytes(b'audio')
            (corpus / 'manifest.jsonl').write_text(json.dumps(
                {'clip': 's1-quiet-next.webm', 'id': 'next', 'reference': 'next slide',
                 'expect': 'board:slide next', 'kind': 'slide', 'mime': 'audio/webm'}) + '\n')
            out = corpus / 'results.jsonl'
            # Whisper "mishears" the clip; the trial must count both errors.
            with patch.object(self.voice, 'transcribe', return_value='next side'):
                [result] = self.replay(bench.load_manifest(corpus), out=out)
            self.assertEqual((result['mode'], result['outcome']), ('audio', 'missed'))
            self.assertEqual((result['word_errors'], result['ref_words']), (1, 2))
            self.assertEqual(json.loads(out.read_text())['id'], 'next')
            report = io.StringIO()
            with contextlib.redirect_stdout(report):
                bench.summarize([out])
            self.assertIn('command WER: 50.0%', report.getvalue())
            self.assertIn('below the 90% target', report.getvalue())


if __name__ == '__main__':
    unittest.main()
