# SPDX-License-Identifier: AGPL-3.0-or-later
"""Exercise the public launcher, including reuse of its managed Python."""
import json
import os
from pathlib import Path
import queue
import re
import subprocess
import sys
import threading
import tempfile
import unittest
from unittest.mock import patch
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import launch


class ModelSelectionTests(unittest.TestCase):
    def test_defaults_pin_speech_and_claude_models(self):
        args = launch.parse_args([])
        self.assertEqual((args.stt_model, args.claude_model), ('base.en', 'claude-sonnet-5-5'))
        args = launch.parse_args(['--cloud-agent', '--claude-model', 'claude-opus-5-5',
                                  '--stt-model', 'small.en'])
        self.assertEqual((args.stt_model, args.claude_model), ('small.en', 'claude-opus-5-5'))

    def test_agent_defaults_to_auto_and_cloud_agent_means_on(self):
        self.assertEqual(launch.parse_args([]).agent, 'auto')
        self.assertEqual(launch.parse_args(['--cloud-agent']).agent, 'on')
        self.assertEqual(launch.parse_args(['--agent', 'off']).agent, 'off')
        with self.assertRaises(SystemExit), patch('sys.stderr'):
            launch.parse_args(['--agent', 'on', '--motion-only'])

    def test_claude_login_detection(self):
        clean = {k: v for k, v in launch.os.environ.items()
                 if k not in ('ANTHROPIC_API_KEY', 'CLAUDE_CODE_OAUTH_TOKEN')}
        def status(out):
            return patch.object(launch.subprocess, 'run',
                                return_value=launch.subprocess.CompletedProcess([], 0, stdout=out))
        with patch.dict(launch.os.environ, clean, clear=True), \
                patch.object(launch.shutil, 'which', return_value='/bin/claude'):
            with status('{"loggedIn": true, "authMethod": "claude.ai"}'):
                self.assertEqual(launch.claude_login(), 'Claude Code login (claude.ai)')
            with status('{"loggedIn": false}'):
                self.assertIsNone(launch.claude_login())
            with status('not json'):
                self.assertIsNone(launch.claude_login())
        with patch.dict(launch.os.environ, clean, clear=True), \
                patch.object(launch.shutil, 'which', return_value=None):
            self.assertIsNone(launch.claude_login())           # the container: no claude CLI
        with patch.dict(launch.os.environ, {**clean, 'ANTHROPIC_API_KEY': 'x'}, clear=True):
            self.assertEqual(launch.claude_login(), 'ANTHROPIC_API_KEY')

    def test_claude_model_aliases_are_rejected(self):
        for alias in ('sonnet', 'claude-sonnet', 'Claude Sonnet'):
            with self.assertRaises(SystemExit), patch('sys.stderr'):
                launch.parse_args(['--claude-model', alias])

    def test_native_config_defaults_models_but_voice_json_wins(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with patch.object(launch, 'ROOT', root):
                cfg = json.loads(launch.prepare_config(8794).read_text())
                self.assertEqual((cfg['model'], cfg['deep_model']),
                                 ('claude-sonnet-5-5', 'claude-opus-5-5'))
                (root / 'voice.json').write_text('{"model": "claude-haiku-5-5"}')
                cfg = json.loads(launch.prepare_config(8794).read_text())
                self.assertEqual((cfg['model'], cfg['deep_model']),
                                 ('claude-haiku-5-5', 'claude-opus-5-5'))


class LauncherTests(unittest.TestCase):
    def test_default_launch_starts_motion_and_microphone_on_one_server(self):
        python = ROOT / '.venv' / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
        if not python.exists():
            self.skipTest('Managed cloud dependencies are not installed')
        ready = subprocess.run([str(python), '-c',
                                'import faster_whisper, claude_agent_sdk'], capture_output=True)
        if ready.returncode:
            self.skipTest('Managed cloud dependencies are not installed')
        process = subprocess.Popen([sys.executable, str(ROOT / 'launch.py'), '--port', '0'],
                                   cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   text=True)
        output = queue.Queue()
        threading.Thread(target=lambda: output.put(process.stdout.readline()), daemon=True).start()
        try:
            line = output.get(timeout=20)
            match = re.search(r'(http://127.0.0.1:\d+)/stage.html', line)
            self.assertIsNotNone(match, line)
            base = match.group(1)
            with urlopen(base + '/voice/status', timeout=5) as response:
                self.assertTrue(json.load(response)['enabled'])
            with urlopen(base + '/stage.html', timeout=5) as response:
                self.assertIn(b'/voice-client.js', response.read())
            with urlopen(base + '/voice-client.js', timeout=5) as response:
                self.assertIn(b'getUserMedia', response.read())
            req = Request(base + '/voice/text', data=b'{"text":"disassemble"}',
                          headers={'Content-Type': 'application/json'})
            with urlopen(req, timeout=5) as response:
                self.assertEqual(json.load(response)['commands_queued'], 1)
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
            process.stdout.close()
            process.stderr.close()


if __name__ == '__main__':
    unittest.main()
