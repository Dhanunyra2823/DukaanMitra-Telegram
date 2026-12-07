#!/usr/bin/env bash
source .venv/bin/activate
python check_setup.py || true
python bot.py
