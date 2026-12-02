#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"

port=${1:-}
if [[ ! $port =~ ^[0-9]{1,5}$ ]] || (( 10#$port < 1024 || 10#$port > 65535 )); then
    echo "Usage: bash deploy.sh <web port, 1024-65535>" >&2
    exit 2
fi
port=$((10#$port))
if [[ ! -f frontend/dist/index.html ]]; then
    echo "frontend/dist/index.html is missing. Use the release bundle or build the frontend first." >&2
    exit 1
fi

mkdir -p .deploy
exec 9>.deploy/lock
if ! flock -n 9; then
    echo "Another ECG deployment is in progress." >&2
    exit 1
fi

state=.deploy/ecg.pid
log=.deploy/ecg.log
python=.venv/bin/python

healthy() {
    "$python" -c 'from http.client import HTTPConnection; import sys; conn = HTTPConnection("127.0.0.1", int(sys.argv[1]), timeout=1); conn.request("GET", "/api/v1/health"); sys.exit(conn.getresponse().status != 200)' "$port" >/dev/null 2>&1
}

if [[ -s $state ]]; then
    read -r old_pid old_port < "$state" || true
    if [[ $old_pid =~ ^[1-9][0-9]*$ && -r /proc/$old_pid/cmdline ]] &&
        [[ $(readlink "/proc/$old_pid/cwd" || true) == "$PWD" ]] &&
        grep -zFxq 'backend.app.production:app' "/proc/$old_pid/cmdline"; then
        if [[ $old_port == "$port" ]] && healthy; then
            printf 'ECG is already running on port %s (PID %s).
' "$port" "$old_pid"
            exit 0
        fi
        printf 'ECG already has a process on port %s (PID %s). Log: %s
' "$old_port" "$old_pid" "$log" >&2
        exit 1
    fi
fi

if ! python3 - "$port" <<'PYPORT'
import socket
import sys

with socket.socket() as server:
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(("0.0.0.0", int(sys.argv[1])))
PYPORT
then
    printf 'Cannot bind port %s. Check that the assigned web port is free.
' "$port" >&2
    exit 1
fi

if [[ -d wheels ]]; then
    pip_wheels=(wheels/pip-*.whl)
    if [[ ! -f ${pip_wheels[0]} || ! -f requirements-server.txt ]]; then
        echo "The offline dependency bundle is incomplete." >&2
        exit 1
    fi
    python3 -m venv --without-pip .venv
    PYTHONPATH="$PWD/${pip_wheels[0]}" "$python" -m pip --isolated --disable-pip-version-check \
        install --no-index --find-links wheels -r requirements-server.txt
else
    python3 -m venv .venv
    "$python" -m pip --disable-pip-version-check install -r backend/requirements.txt
fi

PYTHONUNBUFFERED=1 PYTHONUTF8=1 nohup "$python" -m uvicorn backend.app.production:app \
    --host 0.0.0.0 --port "$port" --no-access-log </dev/null >>"$log" 2>&1 9>&- &
service_pid=$!

for ((attempt = 0; attempt < 30; attempt++)); do
    if ! kill -0 "$service_pid" 2>/dev/null; then
        break
    fi
    if healthy; then
        printf '%s %s
' "$service_pid" "$port" > "$state"
        printf 'ECG is running on port %s (PID %s). Log: %s/%s
' "$port" "$service_pid" "$PWD" "$log"
        exit 0
    fi
    sleep 1
done

kill "$service_pid" 2>/dev/null || true
tail -n 30 "$log" >&2
exit 1
