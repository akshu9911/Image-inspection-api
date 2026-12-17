#!/usr/bin/env bash
# Start the service without Docker. Installs everything on the first run.
set -e
cd "$(dirname "$0")"
unset PYTHONPATH  # packages from ROS would otherwise leak into the environment

if [ ! -x .venv/bin/uvicorn ]; then
    python3 -m venv .venv
    .venv/bin/pip install -r requirements.txt
fi

echo "When you see 'Uvicorn running', open http://localhost:8000 in your browser."
echo "Keep this window open. Press Ctrl+C to stop."
exec .venv/bin/uvicorn app.main:app
