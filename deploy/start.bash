#!/usr/bin/env bash
set -eu

: "${JARVIS_PASSWORD_HASH:?Set JARVIS_PASSWORD_HASH to a bcrypt hash before starting the demo}"
if [[ ! $JARVIS_PASSWORD_HASH =~ ^\$2[aby]\$[0-9]{2}\$[./A-Za-z0-9]{53}$ ]]; then
    echo 'JARVIS_PASSWORD_HASH must be a bcrypt hash.' >&2
    exit 1
fi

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
