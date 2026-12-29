#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
[ -f .env ] || cp .env.example .env
.venv/bin/python -m pip install -r requirements.txt
echo 'Chat: http://127.0.0.1:8064'
exec .venv/bin/python -m uvicorn app:app --host 127.0.0.1 --port 8064
