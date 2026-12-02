#!/usr/bin/env bash
set -eu

python launch.py --host 127.0.0.1 --port 8794 --stt-model /opt/whisper/tiny.en &
jarvis_pid=$!
caddy run --config deploy/Caddyfile --adapter caddyfile &
proxy_pid=$!

stop_services() {
    kill "$proxy_pid" "$jarvis_pid" 2>/dev/null || true
    wait "$proxy_pid" "$jarvis_pid" 2>/dev/null || true
}
trap stop_services EXIT
trap 'exit 0' TERM INT
wait -n "$jarvis_pid" "$proxy_pid"
