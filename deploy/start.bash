#!/usr/bin/env bash
set -eu

# Optional login: set JARVIS_PASSWORD (and optionally JARVIS_USER, default
# "jarvis") as a secret in the host's dashboard. Without it the site is open.
export JARVIS_AUTH_FILE="${JARVIS_AUTH_FILE:-/tmp/jarvis-auth.caddy}"
if [ -n "${JARVIS_PASSWORD:-}" ]; then
    if ! [[ "${JARVIS_USER:-jarvis}" =~ ^[A-Za-z0-9._-]+$ ]]; then
        echo "JARVIS_USER may use only letters, digits, dot, dash and underscore." >&2
        exit 1
    fi
    hash="$(caddy hash-password --plaintext "$JARVIS_PASSWORD")"
    printf 'basic_auth {\n\t%s %s\n}\n' "${JARVIS_USER:-jarvis}" "$hash" > "$JARVIS_AUTH_FILE"
    echo "Login required (user ${JARVIS_USER:-jarvis})."
else
    : > "$JARVIS_AUTH_FILE"
    echo "No JARVIS_PASSWORD set: anyone with the URL can use this stage." >&2
fi

python launch.py --host 127.0.0.1 --port 8794 --stt-model /opt/whisper/tiny.en --intent-model /opt/intent &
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
