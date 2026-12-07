#!/usr/bin/env bash
set -e
echo "=== DukaanMitra setup (Mac/Linux) ==="
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
[ -f .env ] || cp .env.example .env
echo "Done. Edit .env, then run: ./start.sh"
