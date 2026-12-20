#!/bin/sh
set -eu
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
    python3 -m venv .venv
fi
if [ ! -x .venv/bin/watchdog ]; then
    .venv/bin/python -m pip install .
fi
.venv/bin/python -m agent_watchdog demo
exec .venv/bin/python -m agent_watchdog dashboard --open --port 0
