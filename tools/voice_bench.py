#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Benchmark the Jarvis voice pipeline (the progress report's evaluation plan).

  replay       send labelled clips, or their reference text, through a running server
  sweep        start one server per Whisper model and replay the same clips through each
  librispeech  word error rate on LibriSpeech with the live Whisper settings
  summary      score result files against the targets: >= 90% command accuracy and
               a median under 2 s from speech end to command queued

Speech end in replay is the moment the upload starts, because the clip is already
complete. The live trial log in the V panel uses the moment capture stops. Both
end when the server has queued the commands. Results are JSON lines, one per trial.
"""
import argparse
import json
import math
import os
from pathlib import Path
import re
import signal
import socket
import statistics
import subprocess
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'vendor' / 'backtalk'))
from backtalk.board import command  # noqa: E402  (stdlib-only adapter)

OUT = ROOT / '.runtime' / 'bench'
TARGET_ACCURACY = 0.90
TARGET_MEDIAN_MS = 2000
AUDIO_TYPES = {'.webm': 'audio/webm', '.ogg': 'audio/ogg', '.m4a': 'audio/mp4',
               '.mp4': 'audio/mp4', '.wav': 'audio/wav'}
DETERMINISTIC = ('exact', 'gesture', 'slide', 'unsupported', 'ambiguous')

# ---------- scoring ----------
WORDS = ('zero one two three four five six seven eight nine ten eleven twelve thirteen '
         'fourteen fifteen sixteen seventeen eighteen nineteen twenty').split()


def normalize(text):
    """Lowercase words without punctuation; 0-20 spelled out so "slide 2" == "slide two"."""
    text = re.sub(r"[^\w\s']", ' ', (text or '').casefold().replace('-', ' ').replace('_', ' '))
    return [WORDS[int(w)] if w.isdigit() and int(w) <= 20 else w for w in text.split()]


def word_errors(reference, hypothesis):
    """(substitutions + deletions + insertions, reference length)."""
    ref, hyp = normalize(reference), normalize(hypothesis)
    row = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        prev, row[0] = row[0], i
        for j, h in enumerate(hyp, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (r != h))
    return row[-1], len(ref)


def expected_command(expect, base):
    """Manifest expect -> command dict, None (must queue nothing) or 'clarify'."""
    if expect in (None, '', 'none'):
        return None
    if expect == 'clarify':
        return 'clarify'
    return command(expect if expect.startswith('board:') else 'board:' + expect, base)


def action_of(cmd):
    return (cmd.get('a'), cmd.get('op'))


def outcome(expect, status, data):
    cmds = data.get('commands') or []
    if status == 409:
        return 'busy'
    if expect == 'clarify':
        if cmds:
            return 'false_trigger'
        return 'correct' if status == 400 and ' matches ' in (data.get('error') or '') else 'missed'
    if expect is None:
        return 'false_trigger' if cmds else 'correct'
    if not cmds:
        return 'missed'
    if cmds == [expect]:
        return 'correct'
    if expect in cmds:
        return 'extra_commands'
    return 'wrong_target' if action_of(cmds[0]) == action_of(expect) else 'wrong_action'


# ---------- HTTP ----------
def post(base, path, body, content_type, timeout=180):
    req = Request(base + path, data=body, headers={'Content-Type': content_type})
    start = time.perf_counter()
    try:
        response = urlopen(req, timeout=timeout)
    except HTTPError as error:
        response = error
    with response:
        raw = response.read()
        elapsed = round((time.perf_counter() - start) * 1000, 1)
        try:
            data = json.loads(raw) if raw else {}
        except ValueError:
            data = {'error': raw[:200].decode(errors='replace')}
        return response.status, data, elapsed


def get_json(base, path, timeout=5):
    with urlopen(base + path, timeout=timeout) as response:
        return json.load(response)


def drain(base):
    # Act as the stage heartbeat so replayed commands do not pile up for a tab
    # opened later. Skipped with --watch, when a real stage tab consumes them.
    for _ in range(50):
        status, data, _ = post(base, '/state', b'{}', 'application/json', timeout=5)
        if status != 200 or not data:
            return


# ---------- corpus ----------
def load_manifest(path):
    path = Path(path)
    if path.is_dir():
        path = path / 'manifest.jsonl'
    if path.suffix == '.json':
        # bench/prompts.json itself: no audio, so only --text replay applies.
        return [{'id': p['id'], 'reference': p['text'], 'expect': p['expect'], 'kind': p['kind']}
                for p in json.loads(path.read_text())['prompts']]
    clips = []
    for number, line in enumerate(path.read_text().splitlines(), 1):
        if not line.strip():
            continue
        clip = json.loads(line)
        if 'reference' not in clip:
            raise SystemExit(f'{path}:{number}: every clip needs a "reference" transcript')
        if clip.get('clip'):
            clip['path'] = str((path.parent / clip['clip']).resolve())
        clips.append(clip)
    if not clips:
        raise SystemExit(f'{path} has no clips')
    return clips


def replay(base, clips, *, text=False, repeat=1, watch=False, out=None, label=None):
    status = get_json(base, '/voice/status')
    model = label or ('text' if text else status.get('stt_model'))
    if not watch:
        drain(base)
    results = []
    for run in range(1, repeat + 1):
        for clip in clips:
            try:
                expect = expected_command(clip.get('expect'), base)
            except ValueError as error:
                raise SystemExit(f'Clip {clip.get("id")}: expect {clip.get("expect")!r} is invalid here: {error}')
            if text or not clip.get('path'):
                body = json.dumps({'text': clip['reference']}).encode()
                code, data, client_ms = post(base, '/voice/text', body, 'application/json')
                mode = 'text'
            else:
                audio = Path(clip['path'])
                kind = clip.get('mime') or AUDIO_TYPES.get(audio.suffix.lower(), 'audio/webm')
                for _ in range(20):  # another turn (a live user) may hold the lock
                    code, data, client_ms = post(base, '/voice/audio', audio.read_bytes(), kind)
                    if code != 409:
                        break
                    time.sleep(0.5)
                mode = 'audio'
            timing = data.get('timing') or {}
            row = {'run': run, 'model': model, 'beam_size': timing.get('beam_size', status.get('beam_size')),
                   'mode': mode, 'id': clip.get('id'), 'clip': clip.get('clip'),
                   'speaker': clip.get('speaker'), 'condition': clip.get('condition'),
                   'kind': clip.get('kind'), 'reference': clip['reference'], 'expect': clip.get('expect'),
                   'status': code, 'transcript': data.get('transcript'), 'error': data.get('error'),
                   'route': data.get('route'), 'commands': data.get('commands') or [],
                   'outcome': outcome(expect, code, data), 'cold': bool(timing.get('cold')),
                   'client_ms': client_ms, 'timing': timing}
            if mode == 'audio':
                row['word_errors'], row['ref_words'] = word_errors(clip['reference'], data.get('transcript'))
            results.append(row)
            if out:
                with open(out, 'a') as handle:
                    handle.write(json.dumps(row) + '\n')
            mark = '✓' if row['outcome'] == 'correct' else '✗'
            print(f"{mark} {model} run {run} {clip.get('id')}: heard {row['transcript']!r} "
                  f"-> {row['outcome']} ({client_ms:.0f} ms{', cold' if row['cold'] else ''})", flush=True)
            if not watch:
                drain(base)
    return results


# ---------- sweep ----------
def free_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def start_server(model, beam, preload, agent, log):
    port = free_port()
    argv = [sys.executable, str(ROOT / 'launch.py'), '--port', str(port), '--stt-model', model,
            '--stt-beam', str(beam)] + (['--stt-preload'] if preload else []) + \
           (['--cloud-agent'] if agent else [])
    process = subprocess.Popen(argv, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
    base = f'http://127.0.0.1:{port}'
    started = time.perf_counter()
    while time.perf_counter() - started < 900:  # first run may build .venv
        if process.poll() is not None:
            raise SystemExit(f'Server for {model} exited with {process.returncode}; see {log.name}')
        try:
            status = get_json(base, '/voice/status', timeout=2)
            if not preload or status.get('model_loaded'):
                return process, base, round(time.perf_counter() - started, 1)
        except (URLError, OSError, ValueError):
            pass
        time.sleep(0.5)
    stop_server(process)
    raise SystemExit(f'Server for {model} did not start; see {log.name}')


def stop_server(process):
    if process.poll() is None:
        process.send_signal(signal.SIGINT if os.name != 'nt' else signal.SIGTERM)
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def sweep(args):
    clips = load_manifest(args.manifest)
    OUT.mkdir(parents=True, exist_ok=True)
    out = args.out or OUT / f'sweep-{time.strftime("%Y%m%d-%H%M%S")}.jsonl'
    for model in args.models.split(','):
        with open(OUT / f'server-{model.replace("/", "_")}.log', 'w') as log:
            print(f'Starting a server with {model} (beam {args.beam}'
                  f'{", preload" if args.preload else ""})…', flush=True)
            process, base, ready = start_server(model, args.beam, args.preload, args.cloud_agent, log)
            print(f'  ready in {ready} s at {base}', flush=True)
            try:
                replay(base, clips, repeat=args.repeat, out=out,
                       label=f'{model}' + ('+preload' if args.preload else ''))
            finally:
                stop_server(process)
    print(f'\nResults: {out}\n')
    summarize([out])


# ---------- LibriSpeech ----------
def librispeech(args):
    sys.path.insert(0, str(ROOT))
    try:
        from faster_whisper.audio import decode_audio
        from cloud_voice import load_whisper, run_whisper, VoiceError
    except ImportError:
        raise SystemExit('Run this with the voice environment: .venv/bin/python tools/voice_bench.py librispeech …')
    utterances = []
    for transcript in sorted(Path(args.directory).rglob('*.trans.txt')):
        for line in transcript.read_text().splitlines():
            utt, _, words = line.partition(' ')
            audio = transcript.parent / f'{utt}.flac'
            if audio.exists():
                utterances.append((utt, audio, words))
    if not utterances:
        raise SystemExit(f'No LibriSpeech *.trans.txt files under {args.directory}')
    utterances = utterances[:args.limit] if args.limit else utterances
    OUT.mkdir(parents=True, exist_ok=True)
    out = args.out or OUT / f'librispeech-{time.strftime("%Y%m%d-%H%M%S")}.jsonl'
    for name in args.models.split(','):
        start = time.perf_counter()
        try:
            model = load_whisper(name)
        except VoiceError as error:
            raise SystemExit(f'{name}: {error}')
        load_s = time.perf_counter() - start
        edits = words = 0
        audio_s = spent = 0.0
        for n, (utt, audio, reference) in enumerate(utterances, 1):
            pcm = decode_audio(str(audio), sampling_rate=16000)
            start = time.perf_counter()
            hypothesis = run_whisper(model, pcm, args.beam)
            took = time.perf_counter() - start
            e, w = word_errors(reference, hypothesis)
            edits, words, audio_s, spent = edits + e, words + w, audio_s + len(pcm) / 16000, spent + took
            with open(out, 'a') as handle:
                handle.write(json.dumps({'model': name, 'beam_size': args.beam, 'utt': utt,
                                         'reference': reference, 'transcript': hypothesis,
                                         'word_errors': e, 'ref_words': w,
                                         'audio_s': round(len(pcm) / 16000, 2),
                                         'transcribe_ms': round(took * 1000, 1)}) + '\n')
            if n % 50 == 0:
                print(f'  {name}: {n}/{len(utterances)} WER so far {edits / words:.1%}', flush=True)
        print(f'{name} (beam {args.beam}): WER {edits / words:.2%} over {len(utterances)} utterances, '
              f'real-time factor {spent / audio_s:.3f}, model load {load_s:.1f} s', flush=True)
    print(f'Results: {out}')


# ---------- summary ----------
def percentile(values, q):
    values = sorted(values)
    # Nearest rank: the smallest value with at least q of the trials at or below it.
    return values[max(0, math.ceil(q * len(values)) - 1)] if values else None


def fmt_ms(value):
    return '–' if value is None else f'{value / 1000:.2f} s'


def summarize(paths):
    rows = [json.loads(line) for p in paths for line in Path(p).read_text().splitlines() if line.strip()]
    groups = {}
    for row in rows:
        if 'outcome' in row:
            groups.setdefault((row['model'], row.get('beam_size'), row['mode']), []).append(row)
    for (model, beam, mode), trials in groups.items():
        trials = [t for t in trials if t['outcome'] != 'busy']
        print(f'== {model} · beam {beam} · {mode} replay · {len(trials)} trials')
        det = [t for t in trials if t.get('kind') in DETERMINISTIC]
        for name, subset in (('all prompts', trials), ('without paraphrases', det)):
            if subset:
                correct = sum(t['outcome'] == 'correct' for t in subset)
                ok = 'meets' if correct / len(subset) >= TARGET_ACCURACY else 'below'
                print(f'  command accuracy ({name}): {correct}/{len(subset)} = '
                      f'{correct / len(subset):.1%} ({ok} the 90% target)')
        kinds = sorted({t.get('kind') or '?' for t in trials})
        for kind in kinds:
            subset = [t for t in trials if (t.get('kind') or '?') == kind]
            correct = sum(t['outcome'] == 'correct' for t in subset)
            print(f'    {kind:<12} {correct}/{len(subset)}')
        counts = {}
        for t in trials:
            counts[t['outcome']] = counts.get(t['outcome'], 0) + 1
        print('  outcomes: ' + ', '.join(f'{k} {v}' for k, v in sorted(counts.items())))
        audio = [t for t in trials if 'word_errors' in t]
        if audio:
            edits, words = sum(t['word_errors'] for t in audio), sum(t['ref_words'] for t in audio)
            print(f'  command WER: {edits / max(words, 1):.1%} ({edits} errors / {words} words)')
        for label, subset in (('warm', [t for t in trials if not t['cold']]),
                              ('cold', [t for t in trials if t['cold']])):
            if not subset:
                continue
            latency = [t['client_ms'] for t in subset]
            median = statistics.median(latency)
            line = (f'  {label} speech end -> queued: median {fmt_ms(median)}, p95 '
                    f'{fmt_ms(percentile(latency, 0.95))} (n={len(subset)})')
            if label == 'warm':
                line += ' meets the 2 s target' if median < TARGET_MEDIAN_MS else ' misses the 2 s target'
            print(line)
            parts = []
            for key in ('decode_ms', 'model_load_ms', 'transcribe_ms', 'route_ms', 'validate_ms'):
                values = [t['timing'][key] for t in subset if key in t.get('timing', {})]
                if values:
                    parts.append(f"{key[:-3]} {statistics.median(values):.0f}")
            if parts:
                print('    server median ms: ' + ', '.join(parts))
        wrong = [t for t in trials if t['outcome'] != 'correct']
        for t in wrong[:8]:
            print(f"    ✗ {t['id']}: heard {t['transcript']!r}, expected {t['expect']!r}, "
                  f"got {t['outcome']}" + (f" ({t['error'][:60]}{'…' if len(t['error']) > 60 else ''})"
                                           if t.get('error') else ''))
        if len(wrong) > 8:
            print(f'    … {len(wrong) - 8} more in the results file')
        print()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('replay', help='Replay clips through a running launcher')
    p.add_argument('manifest', help='Corpus folder or manifest.jsonl from /voice/record, '
                                    'or bench/prompts.json with --text')
    p.add_argument('--url', default='http://127.0.0.1:8794')
    p.add_argument('--text', action='store_true', help='Send reference transcripts: tests routing alone')
    p.add_argument('--repeat', type=int, default=1)
    p.add_argument('--watch', action='store_true', help='Leave commands for an open stage tab to show')
    p.add_argument('--out')
    p = sub.add_parser('sweep', help='Start a server per Whisper model and replay through each')
    p.add_argument('manifest')
    p.add_argument('--models', default='tiny.en,base.en,small.en')
    p.add_argument('--beam', type=int, default=3)
    p.add_argument('--preload', action='store_true', help='Load Whisper before the first clip')
    p.add_argument('--cloud-agent', action='store_true', help='Also score paraphrases through Claude')
    p.add_argument('--repeat', type=int, default=3, help='Run 1 holds the cold turn; later runs are warm')
    p.add_argument('--out')
    p = sub.add_parser('librispeech', help='WER on LibriSpeech (run with .venv/bin/python)')
    p.add_argument('directory', help='Extracted LibriSpeech folder, e.g. LibriSpeech/test-clean')
    p.add_argument('--models', default='tiny.en,base.en')
    p.add_argument('--beam', type=int, default=3)
    p.add_argument('--limit', type=int, help='First N utterances only')
    p.add_argument('--out')
    p = sub.add_parser('summary', help='Summarise result files')
    p.add_argument('results', nargs='+')
    args = parser.parse_args(argv)
    if args.command == 'replay':
        OUT.mkdir(parents=True, exist_ok=True)
        out = args.out or OUT / f'replay-{time.strftime("%Y%m%d-%H%M%S")}.jsonl'
        replay(args.url.rstrip('/'), load_manifest(args.manifest), text=args.text,
               repeat=args.repeat, watch=args.watch, out=out)
        print(f'\nResults: {out}\n')
        summarize([out])
    elif args.command == 'sweep':
        sweep(args)
    elif args.command == 'librispeech':
        librispeech(args)
    else:
        summarize(args.results)


if __name__ == '__main__':
    main()
