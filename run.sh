#!/usr/bin/env bash
# Quick start: create venv, install deps, run the API with autoreload.
set -e
cd "$(dirname "$0")"
python3 -m venv .venv
source .venv/bin/activate
pip install -q -r requirements.txt
echo "Open http://127.0.0.1:8000/docs"
uvicorn app.main:app --reload
