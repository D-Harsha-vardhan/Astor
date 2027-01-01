#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q -r requirements.txt
(.venv/bin/python examples/demo_server.py &)
sleep 1
python3 -c "import webbrowser; webbrowser.open('http://127.0.0.1:8772')" || true
wait
