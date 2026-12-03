#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Start motion tracking and browser microphone controls together."""
import argparse
import importlib.util
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import threading
from http.server import ThreadingHTTPServer

from cloud_voice import DEFAULT_AGENT_MODEL, DEFAULT_BEAM, DEFAULT_STT_MODEL

ROOT = Path(__file__).resolve().parent
BARE = ROOT / 'vendor' / 'barehands'
BACK = ROOT / 'vendor' / 'backtalk'
# Native Backtalk ships older model ids; voice.json still overrides these.
NATIVE_DEEP_MODEL = 'claude-opus-5-5'

BOARD_DISCIPLINE = '''You share a live 3D stage controlled by the user's hands.
For requested board actions, put one of these silent tags BEFORE a spoken
sentence: <<board:show Demo assembly>>, <<board:hologram Demo assembly>>,
<<board:disassemble>>, <<board:assemble>>, <<board:hover>>, <<board:reset>>,
<<board:clear>>. Show accepts a unique filename/stem from any media subfolder
(models, fx, holo, misc); hologram accepts only .glb/.gltf models.
disassemble/assemble/hover optionally accept a title. PDF slide decks in
media/slides present full screen: <<board:slides>> (or <<board:slides NAME>>),
<<board:slide next>>, <<board:slide previous>>, <<board:slide first>>,
<<board:slide last>>, <<board:slide N>>, and <<board:slides off>>. Spoken
versions of the hand gestures act on NAME (an item on the stage) or the item
last touched: <<board:scale up|down|reset NAME>>,
<<board:rotate left|right|up|down|around|reset NAME>>, <<board:spin NAME>>,
<<board:spin stop>>, <<board:move left|right|up|down|center NAME>>,
<<board:spread PERCENT NAME>> (explode partway, 0-100) and <<board:remove NAME>>.
Never invent other tags.
Tags execute when their accompanying sentence starts playing. Always include a
spoken sentence after a tag. Board actions only affect this local visual stage.
For available models and props read vendor/barehands/media or GET /props at board_url.
For scene context GET /state at board_url using a read-only tool. Do not claim
that an action succeeded without checking the current scene; a closed stage tab
cannot consume commands. Gestures independently move, rotate, scale and explode
models. Do not edit files to manipulate the scene. Other agent tools retain their
normal permission checks. Do not change permission_mode or access credentials.
'''


class StageServer(ThreadingHTTPServer):
    # On Windows SO_REUSEADDR lets a second server bind a port that is already
    # in use, so requests silently reach whichever stale launcher answers.
    allow_reuse_address = os.name != 'nt'


def prepare_config(port):
    runtime = ROOT / '.runtime'
    runtime.mkdir(exist_ok=True)
    # User config is an optional overlay. Never overwrite the user's source file.
    user = ROOT / 'voice.json'
    cfg = json.loads(user.read_text()) if user.exists() else {}
    cfg.update(agent_dir=str(ROOT), barehands_state_dir=str(BARE / 'state'),
               board_url=f'http://127.0.0.1:{port}', signals_dir=str(runtime))
    cfg['discipline_append'] = (cfg.get('discipline_append', '') + '\n' +
                                BOARD_DISCIPLINE).replace('at board_url',
                                f'at http://127.0.0.1:{port}')
    cfg.setdefault('model', DEFAULT_AGENT_MODEL)
    cfg.setdefault('deep_model', NATIVE_DEEP_MODEL)
    cfg.setdefault('permission_mode', 'ask')
    cfg.setdefault('greeting', 'Motion and voice online. Hold {ptt_key} to talk.')
    path = runtime / 'backtalk.json'
    path.write_text(json.dumps(cfg, indent=2))
    return path


def ensure_cloud_python():
    """Reuse or prepare the cloud environment, then run this same launcher."""
    import importlib.metadata
    try:
        ready = all(importlib.metadata.version(name) == version for name, version in (
            ('faster-whisper', '1.2.1'), ('claude-agent-sdk', '0.2.168'), ('av', '16.1.0')))
    except importlib.metadata.PackageNotFoundError:
        ready = False
    if ready:
        return
    python = ROOT / '.venv' / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    check = [str(python), '-c',
             'import importlib.metadata as m; assert all(m.version(n)==v for n,v in '
             '[("faster-whisper","1.2.1"),("claude-agent-sdk","0.2.168"),("av","16.1.0")])']
    if not python.exists() or subprocess.run(check, capture_output=True).returncode:
        print('Preparing microphone dependencies (first run only)…', flush=True)
        uv = shutil.which('uv')
        if uv:
            if not python.exists():
                subprocess.run([uv, 'venv', str(ROOT / '.venv')], check=True)
            subprocess.run([uv, 'pip', 'install', '--python', str(python),
                            '-r', str(ROOT / 'requirements-cloud.txt')], check=True,
                           env={**os.environ, 'UV_CACHE_DIR': os.environ.get(
                               'UV_CACHE_DIR', str(ROOT / '.runtime' / 'uv-cache'))})
        else:
            if not python.exists():
                subprocess.run([sys.executable, '-m', 'venv', str(ROOT / '.venv')], check=True)
            subprocess.run([str(python), '-m', 'ensurepip', '--upgrade'], check=True)
            subprocess.run([str(python), '-m', 'pip', 'install',
                            '-r', str(ROOT / 'requirements-cloud.txt')], check=True)
    argv = [str(python), str(ROOT / 'launch.py'), *sys.argv[1:]]
    if os.name == 'nt':
        # Windows execv spawns a detached child and exits, so the terminal
        # returns while the server keeps running and Ctrl-C never reaches it.
        try:
            sys.exit(subprocess.call(argv))
        except KeyboardInterrupt:
            sys.exit(0)
    os.execv(str(python), argv)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--voice', action='store_true', help='Use native desktop Backtalk instead of the browser microphone')
    modes.add_argument('--motion-only', action='store_true', help='Disable microphone controls and skip voice dependencies')
    modes.add_argument('--cloud-voice', action='store_true', help='Compatibility alias: browser microphone is enabled by default')
    parser.add_argument('--port', type=int, default=8794)
    parser.add_argument('--host', default='127.0.0.1', help='Use 0.0.0.0 behind an authenticated HTTPS proxy')
    parser.add_argument('--agent', choices=('auto', 'on', 'off'), default='auto',
                        help='Claude conversation for browser voice: auto (on when this computer is signed in '
                             'to Claude Code or ANTHROPIC_API_KEY is set), on, or off')
    parser.add_argument('--cloud-agent', action='store_true', help='Same as --agent on')
    parser.add_argument('--stt-model', default=DEFAULT_STT_MODEL,
                        help='Whisper model name (tiny.en, base.en, small.en, medium.en) or local model directory')
    parser.add_argument('--stt-beam', type=int, default=DEFAULT_BEAM,
                        help='Whisper beam size, 1 (greedy, fastest) to 10')
    parser.add_argument('--stt-preload', action='store_true',
                        help='Load the Whisper model at startup so the first command is not cold')
    parser.add_argument('--claude-model', default=DEFAULT_AGENT_MODEL,
                        help='Full Claude model id for --cloud-agent replies (not an alias like "sonnet")')
    parser.add_argument('--log-voice', action='store_true',
                        help='Print each transcript and its board commands to this terminal')
    parser.add_argument('--no-intent', action='store_true',
                        help='Turn off the on-device intent model (fixed phrases only)')
    parser.add_argument('--intent-model', default=None,
                        help='Folder holding the intent model files (default: download into .runtime/models)')
    args = parser.parse_args(argv)
    if args.cloud_agent:
        args.agent = 'on'
    if args.agent == 'on' and (args.voice or args.motion_only):
        parser.error('--cloud-agent requires browser microphone mode')
    if not 1 <= args.stt_beam <= 10:
        parser.error('--stt-beam must be between 1 and 10')
    if not re.fullmatch(r'claude-[a-z0-9.-]+', args.claude_model) or \
            args.claude_model.count('-') < 2:
        parser.error('--claude-model needs a full model id such as claude-sonnet-5-5')
    args.cloud_voice = not args.voice and not args.motion_only
    return args


def claude_login():
    """How this computer can reach Claude without a prompt, or None. Uses an
    API key or token from the environment, else `claude auth status`, which
    reads the local login and makes no model call. Never prints the account."""
    if os.environ.get('ANTHROPIC_API_KEY'):
        return 'ANTHROPIC_API_KEY'
    if os.environ.get('CLAUDE_CODE_OAUTH_TOKEN'):
        return 'CLAUDE_CODE_OAUTH_TOKEN'
    claude = shutil.which('claude')
    if not claude:
        return None
    try:
        status = json.loads(subprocess.run([claude, 'auth', 'status', '--json'], capture_output=True,
                                           text=True, timeout=15).stdout)
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None
    return f"Claude Code login ({status.get('authMethod') or 'signed in'})" if status.get('loggedIn') is True else None


def main():
    args = parse_args()
    if args.cloud_voice:
        try:
            ensure_cloud_python()
        except (OSError, subprocess.CalledProcessError) as error:
            print(f'Microphone dependency setup failed: {error}. Check network access and Python venv support, then rerun launch.py.', file=sys.stderr)
            return 1
    if args.voice:
        missing = ('Install uv, then run: uv sync --project vendor/backtalk' if not shutil.which('uv') else
                   'Install Claude Code and sign in on this computer first' if not shutil.which('claude') else
                   'Install voice dependencies: uv sync --project vendor/backtalk'
                   if not (BACK / '.venv').is_dir() else None)
        if missing:
            print(f'launch.py: {missing}', file=sys.stderr)
            return 2
    spec = importlib.util.spec_from_file_location('barehands_server', BARE / 'server.py')
    stage = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(stage)
    (BARE / 'state').mkdir(exist_ok=True)
    handler = stage.Handler
    if args.cloud_voice:
        sys.path.insert(0, str(BACK))
        from cloud_voice import CloudVoice, handler_for
        from intent import Intent
        # auto: Claude when this computer can reach it, else the on-device model alone.
        login = claude_login() if args.agent == 'auto' else None
        args.cloud_agent = args.agent == 'on' or bool(login)
        cloud = CloudVoice(stage, args.port, model=args.stt_model, agent=args.cloud_agent,
                           agent_model=args.claude_model, log=args.log_voice,
                           beam_size=args.stt_beam,
                           intent=None if args.no_intent else Intent(source=args.intent_model))
        handler = handler_for(stage, cloud)
    try:
        server = StageServer((args.host, args.port), handler)
    except OSError as error:
        print(f'Port {args.port} is unavailable ({error.strerror or error}). Another launcher may '
              'still be running; stop it or choose --port.', file=sys.stderr)
        return 1
    if args.cloud_voice:
        cloud.base = f'http://127.0.0.1:{server.server_port}'
    stage._CMDS.append({'a': 'hand', 'src': '/media/models/Demo assembly.gltf',
                        'title': 'Demo assembly'})
    print(f'Motion stage: http://127.0.0.1:{server.server_port}/stage.html', flush=True)
    print('Open in Chrome and allow the camera. Ctrl-C stops this launcher.', flush=True)
    if args.cloud_voice:
        print('Microphone controls ready: hold Space on the same page to talk (V shows the panel). HTTPS is required for remote access.', flush=True)
        print(f'Speech model: {args.stt_model} (beam {args.stt_beam})', flush=True)
        print(f'Claude: on, {args.claude_model}' + (f' (found {login})' if login else '') if args.cloud_agent else
              'Claude: off' + (' (not signed in; run `claude auth login` or set ANTHROPIC_API_KEY, then restart)'
                               if args.agent == 'auto' else '') +
              (' · the on-device intent model handles other wordings' if not args.no_intent else ''), flush=True)
        if args.stt_preload:
            cloud.preload()
        if cloud.intent:
            threading.Thread(target=cloud.load_intent, daemon=True).start()
    voice = None
    try:
        if args.voice:
            cfg = prepare_config(args.port)
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            voice = subprocess.Popen(['uv', 'run', '--project', str(BACK),
                                      'python', '-m', 'backtalk.main'], cwd=BACK,
                                     env={**os.environ, 'BACKTALK_CONFIG': str(cfg)})
            result = voice.wait()
            if result:
                print(f'Voice exited with status {result}. See vendor/backtalk/logs.',
                      file=sys.stderr)
            return result
        server.serve_forever()
    except KeyboardInterrupt:
        return 0
    finally:
        if voice is not None and voice.poll() is None:
            voice.terminate()
            try:
                voice.wait(timeout=5)
            except subprocess.TimeoutExpired:
                voice.kill()
                voice.wait()
        if args.voice:
            server.shutdown()
        server.server_close()


if __name__ == '__main__':
    sys.exit(main())
